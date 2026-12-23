"""Video Pool (Oxford Computer Publishing, 1985, 48K) engine 'video_pool': the seven balls and the aim cross as hardware sprites over the
untouched table. Facts and design: games/video_pool.md; hooks: asm/video_pool_hooks.asm; sites: docs/sites/video_pool.json (cards
patch.preserve-r, patch.restore-speed, patch.iff-safe-read).

The game shows a ball with an XOR draw and takes it away with a second one at the same place. In the build that drawer stores nothing; a
hook at its entry switches an entry (ball, x, y) of a list on or off, as the XOR did, and the entry's sprites with it. A ball in the panel
stays the game's own blue drawing: there the drawer keeps its stores. The pictures are made
at build time from the snapshot's own graphics: index 1 the ball in its one fixed colour, 3 a 1-pixel outline; the digit is a gap in the
ball, as in the game. The generic boot check applies (48K).
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, playercolour, recolour as rc, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'video_pool'
T = sitetable.load(ENGINE)
S = T.site
IRQ, DRAW, CROSS = S('irq.handler'), S('plotter.entry'), S('local.aim.cross')
WRITE, BALL, AIM, GFX, HOOKS = S('plotter.write'), S('local.ball.x'), S('local.cross.x'), S('gfx.table'), S('local.hooks')
TAIL = S('start.tail')
TABLE, ROW = S('local.table.clear'), S('local.table.row') + 1
PANEL_END = 40                          # not-address: a ball that starts above this line stands in the panel, on the ULA
WIPED = 13                              # not-address: length of a whole-screen clear, done in the hook
WHOLE = (S('screen.clear'), S('local.clear.end'), S('local.clear.intro'))
LINES = (S('local.line.first') + 2, S('local.line.next') + 3, S('local.line.last') + 2)
MOVE = S('local.move.first') + 3
FIRSTS = {MOVE: 'e_move', S('local.rack.first') + 1: 'e_lift', S('local.aim.first'): 'e_xlift'}
CALLED = dict(FIRSTS)
CALLED[ROW] = 'e_row'
JUMPS = {IRQ: 'e_int', DRAW: 'e_draw', CROSS: 'e_xdraw', WHOLE[0]: 'e_ca', WHOLE[1]: 'e_cb', WHOLE[2]: 'e_cc'}
STORES = {WRITE + k: 0xAE if k in (2, 7, 12) else 0x77 for k in (2, 3, 7, 8, 12, 13)}         # not-address: XOR (HL) and LD (HL),A of the ball drawer
N_ENT, CROSS_N = 17, 7                  # not-address: as in the asm
BANK_N = hwaddr.BANK_SIZE
FRAME, LINE_T, LINES_N, TOP_T = 69888, 224, 312, 14336      # not-address: 48K: T a frame, a line, lines, the interrupt to the first picture line

# The figures: (name, paint key, RRRGGGBB). One fixed colour each, the palette row is its place here; the same bytes as asm figpal.
# Agent-chosen but the cue ball's, provisional.
KINDS = (('the cue ball', 'cue_ball', 0xB6), ('ball 1', 'ball_1', 0x02), ('ball 2', 'ball_2', 0xA0), ('ball 3', 'ball_3', 0x02),
         ('ball 4', 'ball_4', 0xA0), ('ball 5', 'ball_5', 0x02), ('ball 6', 'ball_6', 0xA0), ('the aim cross', 'cross', 0x1C))
OUTLINE = 0x00                          # not-address: black
_row = lambda c: bytes([0, c, 0, OUTLINE]) + bytes(12)
FIGPAL = b''.join(_row(k[2]) for k in KINDS) + _row(0xB6) * 8
COLOURS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', ENGINE + '_colours.json')
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            'note': 'one fixed colour a figure (RRRGGGBB for all eight pixels): %s' % ', '.join(k[1] for k in KINDS)}
PAINT_KEYS = {k[1]: 16 * i + 1 for i, k in enumerate(KINDS)}        # not-address: places in FIGPAL
STUB_BANK, SETUP_AT = 10, 0x1000        # not-address: the loader stub's bank, the setup code's place in it
scenery_map = scenerypaint.ula_map      # the table stays on the screen as the game draws it: its cells are its map
GAME_COLOUR = 0x00                      # not-address: black, the cue ball's ink on the table


def figpal(cmap=None):
    """FIGPAL with a colour map's figures changed."""
    pal = bytearray(FIGPAL)
    for k, e in (cmap or {}).items():
        if k not in PAINT_KEYS:
            raise ValueError('no figure %r (figures: %s)' % (k, ', '.join(PAINT_KEYS)))
        c = set(e[2])
        if len(c) != 1 or not 0 <= min(c) <= 255:
            raise ValueError('%s: one colour (0-255) for the whole figure, got %s' % (k, sorted(c)))
        if min(c):                      # 0: the default
            pal[PAINT_KEYS[k]] = min(c)
    return bytes(pal)


def load_colours():
    """The build's colour map ({} = FIGPAL)."""
    from . import coloursheet
    return coloursheet.load(rc.build_colours_path(COLOURS))


def colour_identity(peek):
    """What a paint file's keys mean: the balls of the game whose unpatched code these bytes are."""
    d = hashlib.md5()
    for k in ('main.loop', 'local.line.first', 'gfx.table'):
        n = len(T.expected(k)) if T.expected(k) else 336                        # not-address: seven balls of 48 bytes
        d.update(bytes(peek(S(k) + i) for i in range(n)))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'figure, one RRRGGGBB colour (1)', 'inputs': d.hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build with the figures' colours of cmap ({}: the defaults)."""
    b = rc.banks(nex)
    prof = load_profile()['hooks']
    setup = bytes.fromhex(prof['setup'])
    k = int(prof['syms']['figpal'], 16) - int(prof['syms']['setup'], 16)
    if STUB_BANK not in b:
        raise ValueError('not a Video Pool sprite build (bank %d)' % STUB_BANK)
    new = bytearray(b[STUB_BANK])
    have = bytearray(new[SETUP_AT:SETUP_AT + len(setup)])
    have[k:k + len(FIGPAL)] = FIGPAL
    if bytes(have) != setup:
        raise ValueError('not this version\'s Video Pool sprite build (its start-up code differs)')
    new[SETUP_AT + k:SETUP_AT + k + len(FIGPAL)] = figpal(cmap)
    out, changed = rc.splice(nex, {STUB_BANK: bytes(new)})
    return out, {'banks changed': changed}


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(BANK_N) + bytes(ram)


def is_video_pool(snap):
    return T.accepts(snap)


# ---- the pictures --------------------------------------------------------------------------------------------------------

def ball_ink(m, n):
    """{(x, y)} the ink of ball n (0 the cue ball), from its place."""
    a = GFX + 48 * n                            # not-address: 16 lines of 3 bytes
    return {(8 * i + b, j) for j in range(16) for i in range(3) for b in range(8) if m[a + 3 * j + i] & 0x80 >> b}


def cross_ink():
    """{(x, y)} the aim cross round its centre: five short lines (0x9371)."""
    return {(1, 0), (2, 0), (-2, 0), (-1, 0), (0, -2), (0, -1), (0, 1), (0, 2)}


def solid(ink, outline=True):
    """{(x, y): 1 the figure / 3 its outline}: the pixels outside the shape that touch it above, below, left or right; the digit in a ball is
    a gap in its shape and stays open (the drawing's own), with no line inside it."""
    d = dict.fromkeys(ink, 1)
    if outline:
        edge = figoutline.outline(ink)
        x0, x1, y0, y1 = min(x for x, y in ink) - 1, max(x for x, y in ink) + 1, min(y for x, y in ink) - 1, max(y for x, y in ink) + 1
        out, todo = set(), [(x0, y0)]
        while todo:                             # what is outside: reached from a corner without crossing the ink
            p = todo.pop()
            if p in out or p in ink or not (x0 <= p[0] <= x1 and y0 <= p[1] <= y1):
                continue
            out.add(p)
            todo += [(p[0] + a, p[1] + b) for a, b in figoutline.NEAR4]
        d.update(dict.fromkeys(edge & out, 3))
    return d


def _pattern(d, tx, ty):
    return bytes(d.get((tx + 2 * k, ty + j), 0) << 4 | d.get((tx + 2 * k + 1, ty + j), 0) for j in range(16) for k in range(8))


def patterns(m, outline=True, solidf=solid):
    """The ten pattern halves: seven balls and the cross, then the outline right of and under a ball's 16 x 16 (the same for all)."""
    balls = [solidf(ball_ink(m, n), outline) for n in range(7)]          # (the cross keeps its line: green, it stands on the green too)
    out = [_pattern(d, -1, -1) for d in balls] + [_pattern(solidf(cross_ink()), -7, -7)]
    right, foot = {_pattern(d, 15, -1) for d in balls}, {_pattern(d, -1, 15) for d in balls}
    if len(right) != 1 or len(foot) != 1 or any(_pattern(d, 15, 15) != bytes(128) for d in balls):
        raise ValueError('the balls are not the known ones: their outlines differ')
    return b''.join(out + [right.pop(), foot.pop()])


# ---- the build -----------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Video Pool: balls and aim cross -> hardware sprites, switched as the game\'s XOR draws switch them'

    def __init__(self, hooks=True, code=None, outline=True, cmap=None, leave=(), solidf=solid, stores=False, game_colour=False):
        self.hooks, self.outline, self.leave, self.solidf, self.stores = hooks, outline, leave, solidf, stores
        self.uses_printer_buffer, self.keep_printer_buffer = False, False
        self.tail_addr, self.hook_page_data, self.extra_banks, self.sites = TAIL, b'', {}, []
        self.pal, self.stub_extra, self.setup_call, self.syms, self.code = FIGPAL, b'', None, {}, b''
        if not hooks:
            return
        prof = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in prof['syms'].items()}
        self.code = code or bytes.fromhex(prof['hooks'])
        pal = bytearray(figpal(load_colours() if cmap is None else cmap))
        if game_colour:
            pal[1] = GAME_COLOUR
        self.pal = bytes(pal)
        setup = bytes.fromhex(prof['setup'])
        o = self.syms['figpal'] - self.syms['setup']
        if setup[o:o + len(FIGPAL)] != FIGPAL:
            raise ValueError('asm figpal differs from FIGPAL (the fixed colours)')
        self.setup = setup[:o] + self.pal + setup[o + len(FIGPAL):]
        self.stub_extra = self.setup + bytes(1280)          # not-address: the patterns' place, filled by apply()
        self.setup_call = self.syms['setup']

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Video Pool must be a 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Video Pool dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if not self.hooks:
            return
        if any(ram[HOOKS - BANK_N:HOOKS - BANK_N + len(self.code)]):
            raise ValueError('the hooks\' place is not empty')
        self.pats = patterns(bytes(BANK_N) + bytes(ram), self.outline, self.solidf)
        self.stub_extra = self.setup + self.pats
        jp = lambda n, op: bytes([op]) + self.syms[n].to_bytes(2, 'little')
        self.sites = [(HOOKS, bytes(len(self.code)), self.code)]
        for a, n in JUMPS.items():
            if n not in self.leave:
                self.sites.append((a, None, jp(n, 0xC3) + (b'\x00' if a == CROSS else b'')))
        for a, n in CALLED.items():
            if n not in self.leave:
                if a in FIRSTS and ram[a - BANK_N] != 0xCD:
                    raise ValueError('no CALL at %04X' % a)
                self.sites.append((a, None, jp(n, 0xCD)))
        if not self.stores:
            for a, op in STORES.items():
                if ram[a - BANK_N] != op:
                    raise ValueError('no store at %04X' % a)
                self.sites.append((a, bytes([op]), b'\x00'))
        self.sites = [(a, bytes(ram[a - BANK_N:a - BANK_N + len(new)]), new) for a, _o, new in self.sites]
        for a, _o, new in self.sites:
            ram[a - BANK_N:a - BANK_N + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:BANK_N]), bytes(ram[BANK_N:2 * BANK_N]), bytes(ram[2 * BANK_N:])


class PlainPatch(Patch):
    name = 'Video Pool plain conversion'

    def __init__(self):
        Patch.__init__(self, hooks=False)


# ---- machines ------------------------------------------------------------------------------------------------------------

IRQ_END = S('local.irq.end')
CMP = list(hooklib.CMP_R)
MAX_CLEARANCE = 96                      # not-address: stack bytes below SP a hook may leave different


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


class Ns:
    """The Next side that lasts: sprite attributes, patterns, NextRegs, the hooks' own memory, the list the game's draws make."""

    def __init__(self, patch):
        self.attrs = [[0] * 5 for _ in range(128)]
        self.pattern = bytearray(16384 // 128 * 128)        # not-address: 16K of patterns
        self.pattern[:len(patch.pats)] = patch.pats
        self.nr, self.code, self.true = {7: 0}, bytearray(patch.code), []

    def copy(self):
        q = Ns.__new__(Ns)
        q.attrs, q.pattern, q.nr, q.code, q.true = [list(a) for a in self.attrs], bytearray(self.pattern), dict(self.nr), bytearray(self.code), list(self.true)
        return q


class _Nm(hooklib.NextModel):
    """NextModel; a sprite written while the beam is on a line it leaves or comes to is torn."""

    def __init__(self, sim, ns, t=0, **kw):
        self.torn, self.palw, self.old = 0, 0, None
        hooklib.NextModel.__init__(self, sim, t_line=LINE_T, lines=LINES_N, **kw)
        self.real = float((t - TOP_T) % FRAME)
        self.attrs, self.pattern, self.nr = ns.attrs, ns.pattern, ns.nr

    def nextreg(self, reg, v):
        self.palw += reg in (0x40, 0x41, 0x43, 0x44)
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if not port & 1:
            return 0xBF
        return 0 if port & 0xFF == 0x1F else hooklib.NextModel.read_port(self, regs, port)

    def _attr(self, n, k, v):
        if k == 0:
            self.old = n, list(self.attrs[n]), self.line()
        hooklib.NextModel._attr(self, n, k, v)
        if k == 4 and self.old and self.old[0] == n and self.old[1] != self.attrs[n]:
            for a in (self.old[1], self.attrs[n]):
                base = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128
                if a[3] & 0x80 and any(0 <= x - (a[1] - 32) < 16 and x < 192 and any(self.pattern[base + 8 * (x - a[1] + 32) + i] for i in range(8))
                                       for x in (self.old[2], self.line())):
                    self.torn += 1


class _Ports:
    def read_port(self, regs, port):
        return 0xBF if not port & 1 else 0 if port & 0xFF == 0x1F else 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(sim, stop, limit=400000, seen=None):               # not-address: instruction budget
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    for _ in range(limit):
        pc = R[24]
        if stop(R):
            return True
        if seen:
            seen(pc, R, mem)
        if mem[pc] == 0x76:
            return False                        # a wait for the interrupt is no part of an event
        ops[mem[pc]]()
    return False


def silent(mem):
    """The original with its ball drawer's stores left out."""
    p = bytearray(mem)
    for a in STORES:
        p[a] = 0
    return p


def with_sites(patch, mem, ns):
    p = bytearray(mem)
    for a, _old, new in patch.sites:
        p[a:a + len(new)] = new
    p[HOOKS:HOOKS + len(ns.code)] = ns.code
    return p


def switch(lst, e):
    """The list after a draw of e = (number, x, y): off if it is on, else on."""
    lst.remove(e) if e in lst else lst.append(e)


def apply_seen(lst, pc, R, mem):
    """What the original's instruction at pc does to the list of figures on the screen."""
    if pc == DRAW:
        if mem[BALL + 1] >= PANEL_END:
            switch(lst, (R[0], mem[BALL], mem[BALL + 1]))
    elif pc == CROSS:
        switch(lst, (CROSS_N, mem[AIM], mem[AIM + 1]))
    elif pc == ROW:                             # H = the line of the cells just cleared: a ball goes with the cells its middle stands in
        lst[:] = [e for e in lst if e[2] > R[6]]
    elif pc in WHOLE:
        lst[:] = []


SEEN = {DRAW, CROSS, ROW} | set(WHOLE)


def picture(patch, m, lst):
    """{(x, line): RRRGGGBB} the sprites of a list must show."""
    out = {}
    for n, x, y in lst:
        d = solid(cross_ink()) if n == CROSS_N else solid(ball_ink(m, n), patch.outline)
        for (a, b), v in d.items():
            if 0 <= x + a < 256 and 0 <= y + b < 192:
                out[x + a, y + b] = patch.pal[16 * n + v]
    return out


def sprite_pixels(ns, pal):
    out = {}
    for a in ns.attrs:
        if not a[3] & 0x80:
            continue
        X, Y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
        base, row = ((a[3] & 63) << 1 | a[4] >> 6 & 1) * 128, 16 * (a[2] >> 4)
        four = a[3] & 0x40 and a[4] & 0x80 and not a[2] & 14
        for j in range(16):
            for i in range(16):
                b = ns.pattern[base + j * 8 + (i >> 1)]
                v = b & 15 if i & 1 else b >> 4
                x, y = (X + i) % 512 - 32, (Y + j) % 512 - 32
                if v and 0 <= x < 256 and 0 <= y < 192:
                    out[x, y] = pal[row + v] if four else -1
    return out


def entries(patch, ns, table):
    """[(number, x, y)] switched on in one of the hooks' two tables, and those that wait."""
    o = patch.syms[table] - HOOKS
    rows = [ns.code[o + 4 * i:o + 4 * i + 4] for i in range(N_ENT)]
    return [(r[0] & 7, r[1] - 1, r[2]) for r in rows if r[0] & 0x80]


def shadow(mem, inks, lst):
    """The screen without the list's figures: the XOR undone."""
    p = bytearray(mem)
    for n, x, y in lst:
        for a, b in inks[n]:
            c, l = x + a, y + b
            if 0 <= c < 256 and 0 <= l < 192:
                p[hwaddr.SCREEN | (l & 0xC0) << 5 | (l & 7) << 8 | (l & 0x38) << 2 | c >> 3] ^= 0x80 >> (c & 7)
    return p


def _diffs(x, y, step=256):
    """Addresses from the screen up where x and y differ (compared a block at a time)."""
    out = []
    for b in range(hwaddr.SCREEN, 0x10000, step):
        if x[b:b + step] != y[b:b + step]:
            out += [a for a in range(b, b + step) if x[a] != y[a]]
    return out


def event(patch, mem, R, ns, speed=0, stop=None):
    """From R to stop (default: the return of the routine R stands in): the original with its ball drawer silent, and the build, from the same
    state. mem: the original's memory, its screen without the figures. -> ([failures], info)"""
    from .simpool import machine
    f, sp0 = [], R[12]
    stop = stop or (lambda q: q[12] == sp0 + 2)
    start = list(ns.true)
    so = machine(_rw(), silent(mem), list(R), 'o', copy=True)
    so.set_tracer(_Ports())
    n = [0]
    crossing = [False]

    def seen(pc, q, m):
        if pc in SEEN:
            n[0] += pc in (DRAW, CROSS)
            if pc == DRAW:                      # a ball in the panel goes to the screen in both
                for a, op in STORES.items():
                    m[a] = op if m[BALL + 1] < PANEL_END else 0
            apply_seen(ns.true, pc, q, m)
            if pc == CROSS:                     # the cross's lines go to the screen in the original only
                crossing[0] = True
    if not _run(so, stop, seen=seen):
        return ['the original did not come to its end'], None
    sp = machine(_rw(), with_sites(patch, mem, ns), list(R), 'p', copy=True)
    ns.nr[7] = speed
    nm = _Nm(sp, ns, t=R[25], speed=speed)
    t0 = nm.now()
    try:
        ok = _run(sp, stop)
    except Exception as e:                      # a model failure is a failure of the case
        return ['patched code raised %s' % str(e)[:80]], None
    if not ok:
        return ['the build did not come to its end'], None
    ro, rp, pa = so.registers, sp.registers, sp.memory
    ns.code[:] = pa[HOOKS:HOOKS + len(ns.code)]
    bad = [(i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i]]
    if bad:
        f.append(('registers', bad[:5]))
    oa = bytearray(so.memory)
    if patch.stores is False and any(pa[a] for a in STORES):
        f.append('the drawer keeps its stores after a ball in the panel')
    if crossing[0]:                             # take the cross's own pixels out of the original's screen again
        inks = {CROSS_N: cross_ink()}
        a = [e for e in start if e[0] == CROSS_N]
        b = [e for e in ns.true if e[0] == CROSS_N]
        oa = shadow(oa, inks, [e for e in b if e not in a] + [e for e in a if e not in b])
    if ns.nr[7] != speed:
        f.append(('speed not restored', ns.nr[7]))
    if nm.palw:
        f.append('a sprite colour changed in play')
    if nm.torn:
        f.append(('a sprite changed while the beam is on it', nm.torn))
    if nm.c['pattern bytes']:
        f.append('a pattern sent in play')
    o = patch.syms['V_LOST'] - HOOKS
    if ns.code[o] != 1:
        f.append(('no place in the list', ns.code[o]))
    sites = {a + i for a, _o, new in patch.sites for i in range(len(new))}
    md = [a for a in _diffs(oa, pa) if a not in sites and not 0 < (sp0 - a) & 0xFFFF <= MAX_CLEARANCE]
    if md:
        f.append(('memory or screen differs', len(md), ['%04X' % a for a in md[:4]]))
    have, hw = sorted(entries(patch, ns, 'ENT')), sorted(entries(patch, ns, 'HWT'))
    if have != sorted(ns.true):
        f.append(('the list is not the game\'s', have, sorted(ns.true)))
    late = ns.code[patch.syms['V_LATE'] - HOOKS] == 2
    half = second_half(R, mem)
    if half and [e for e in start if e not in ns.true and e not in hw]:
        f.append('a ball blinks: off between the two halves of its move')
    if have != hw and not late and not half:
        f.append(('what is on show is not the list', hw, have))
    if n[0] or start != ns.true or late:
        want, got = picture(patch, mem, hw), sprite_pixels(ns, patch.pal)
        if not overlapping(hw) and want != got or {k for k in want} != {k for k in got}:
            f.append(('sprite pixels', len([k for k in set(want) | set(got) if want.get(k) != got.get(k)])))
    return f, {'draws': n[0], 't': nm.now() - t0 - (ro[25] - R[25]), 't_old': ro[25] - R[25], 'late': late, 'cells': {(y >> 3) * 32 + (x >> 3) for _n, X, Y in ns.true for x in (X, X + 14) for y in (Y, Y + 14) if x < 256 and y < 192},
               'held': sum(1 for a in range(hwaddr.ATTR, hwaddr.PRINTER_BUFFER) if oa[a] != pa[a])}


def second_half(R, mem):
    """Whether the state stands at the first half of a move that a second one follows at once: not when the ball was just potted."""
    return R[24] in FIRSTS and not (R[24] == MOVE and mem[(R[8] << 8 | R[9]) + 13 & 0xFFFF] & 0x20)        # not-address: IX + 13, the ball's flags, bit 5


def on_show(ns):
    """[(number, x, y)] of the balls and the cross the sprites show, from their attributes alone (a ball: its first sprite)."""
    out = []
    for a in ns.attrs:
        p = (a[3] & 63) << 1 | a[4] >> 6 & 1
        if a[3] & 0x80 and p <= CROSS_N:
            o = 25 if p == CROSS_N else 31      # not-address: the picture's place in its pattern, see the hooks
            x, y = a[0] | (a[2] & 1) << 8, a[1] | (a[4] & 1) << 8
            out.append((p, x - o, y - o))
    return sorted(out)


def overlapping(lst):
    return any(abs(a[1] - b[1]) < 17 and abs(a[2] - b[2]) < 17 for i, a in enumerate(lst) for b in lst[:i])            # not-address: a ball with its outline


# ---- the replay ----------------------------------------------------------------------------------------------------------

PCS = {IRQ: 'interrupt', IRQ_END: 'end', DRAW: 'draw', CROSS: 'cross', TABLE: 'table cleared'}
PCS.update({a: 'screen cleared' for a in WHOLE})
PCS.update({a: 'lift' for a in FIRSTS})
INNER = (24, 72, 232, 144)              # not-address: the table's middle, where nothing but balls and words is drawn


def left_over(mem):
    """Pixels set in the table's middle (mem: the screen without the figures)."""
    n = 0
    for y in range(INNER[1], INNER[3]):
        o = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        n += sum(bin(v).count('1') for v in mem[o + INNER[0] // 8:o + INNER[2] // 8])
    return n


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original (C simulator). Every interrupt is one event: the original with its ball drawer silent and the build run it whole from
    the same state; so does every draw, clear and first half of a move outside the interrupt, and the draws of an interrupt that waits for others.
    -> (Counter, examples[, states])"""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    ns, st = Ns(patch), {'frame': 0, 'inside': False, 'skip': 0, 'wrong': 0, 'sum': 0, 'lo': 10 ** 9, 'hi': -10 ** 9}
    inks = None

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_pc(pc, sim):
        nonlocal inks
        kind = PCS[pc]
        if kind == 'end':
            st['inside'] = False
            return
        if st['inside']:
            return
        if kind in ('draw', 'cross') and st['skip']:
            st['skip'] = 0
            return
        R, mem = list(sim.registers), bytearray(sim.memory[0:0x10000])
        if inks is None:
            inks = {n: ball_ink(mem, n) for n in range(7)}
            inks[CROSS_N] = cross_ink()
        mem = shadow(mem, inks, ns.true)
        before = ns.copy()
        stop_at = None
        if kind == 'lift':
            stop_at = lambda q, a=pc + 3: q[24] == a
            st['skip'] = 1
        elif pc in WHOLE:                       # the clear goes on into a new screen and its waits: the hook alone
            stop_at = lambda q, a=pc + WIPED: q[24] == a
        fl, info = event(patch, mem, R, ns, stop=stop_at)
        if kind == 'interrupt' and info is None and fl == ['the original did not come to its end']:
            ns.__dict__.update(before.__dict__)             # it waits for other interrupts: its draws one by one
            fl, info = event(patch, mem, R, ns, stop=lambda q: q[24] == IRQ + 3)
            kind = 'interrupt that waits'
        elif kind == 'interrupt':
            st['inside'] = True
        c[kind] += 1
        if info:
            if collect and (info['draws'] or kind not in ('interrupt', 'interrupt that waits')):
                key = 'kept %s %d' % (kind, min(info['draws'], 14) // 3)
                if c[key] < collect:
                    c[key] += 1
                    states.append((kind, R, bytes(mem), before, pc))
            c['draws'] += info['draws']
            c['most draws in an interrupt'] = max(c['most draws in an interrupt'], info['draws'] if kind == 'interrupt' else 0)
            c['most figures on show'] = max(c['most figures on show'], len(ns.true))
            c['put off to the next interrupt'] += info['late']
            if info['draws']:
                c['events with draws'] += 1
                c['visible colour cells checked'] += len(info['cells'])
                c['visible colour cells holding a figure colour'] += info['held']
                c['visible colour cells the original shows a figure in'] += len(info['cells'])
            if kind == 'interrupt':
                st['lo'], st['hi'], st['sum'] = min(st['lo'], info['t']), max(st['hi'], info['t']), st['sum'] + info['t']
                end = R[25] + info['t_old']
                c['interrupts longer than a frame, original'] += end >= FRAME
                c['interrupts longer than a frame, build'] += end + info['t'] >= FRAME
                if c['interrupt'] % 16 == 1:
                    c['most pixels left in the table'] = max(c['most pixels left in the table'], left_over(mem))
        for k in fl:
            fail('%s: %s' % (kind, k[0] if isinstance(k, tuple) else k), k[1:] if isinstance(k, tuple) else ())

    def frame_end(sim):
        """At every frame's end, with a draw in it or not: what the sprites show against the figures the original's screen holds. The one
        grace: a draw put off because the beam stood on it, to the next interrupt."""
        st['frame'] += 1
        same = on_show(ns) == sorted(ns.true)
        st['wrong'] = 0 if same else st['wrong'] + 1
        c['frames looked at'] += 1
        off = ns.code[patch.syms['V_LATE'] - HOOKS] == 2
        c['frames with a draw put off'] += off and not same
        if st['wrong'] > 1 or not same and not off:
            fail('on show at a frame\'s end is not what the original shows', (on_show(ns), sorted(ns.true)))
    fc, err = RZ.trace(rzx_path, PCS, on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        c['replay stopped: %s!' % err] += 1
    c['frames'] = fc
    if c['interrupt']:
        c['interrupt T over the original: mean'] = int(st['sum'] / c['interrupt'])
        c['interrupt T over the original: least'], c['interrupt T over the original: most'] = int(st['lo']), int(st['hi'])
    c['figures left at the end'] = len(ns.true)
    if progress:
        progress(fc, c)
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- cases the recording may not reach -----------------------------------------------------------------------------------


def _event(patch, st, ns, speed):
    kind, R, mem, _ns, pc = st
    if kind == 'interrupt that waits':
        return event(patch, bytearray(mem), list(R), ns, speed, stop=lambda q: q[24] == IRQ + 3)[0]
    stop = (lambda q: q[24] == pc + 3) if kind == 'lift' else (lambda q: q[24] == pc + WIPED) if pc in WHOLE else None
    return event(patch, bytearray(mem), list(R), ns, speed, stop)[0]


def _draw_state(mem, n, x, y, t, iff, pc=DRAW):
    m, R = bytearray(mem), [0] * 30
    sp = S('local.spare.stack')
    m[sp], m[sp + 1] = 0x34, 0x12               # not-address: a return address of the case's own
    at = AIM if n == CROSS_N else BALL
    m[at], m[at + 1] = x, y
    R[0], R[12], R[24], R[25], R[26], R[27], R[15] = n, sp, CROSS if n == CROSS_N else pc, t, iff, 2, 0x9A
    return m, R


def draw_cases(patch, mem, every=1):
    """Every ball and the cross at many places, the edges with them, at many places of the beam, inside and outside the interrupt; what is
    put off is shown at the next interrupt; then the same draw again takes it away."""
    c = collections.Counter()
    places = [(0, 0), (1, 20), (100, 80), (113, 91), (241, 169), (240, 175), (57, 40), (200, 120)]              # not-address: places on the screen
    k = 0
    for n in range(8):
        for x, y in places:
            if n == CROSS_N:
                x, y = max(x, 8), max(y, 8)
            for line in (0, y + 1, y + 9, y + 30, 230):                         # not-address: lines of the beam
                k += 1
                if k % every:
                    continue
                iff, ns = k & 1, Ns(patch)
                t = (TOP_T + LINE_T * line + 37 * k) % FRAME
                for turn in range(2):
                    c['draw cases'] += 1
                    m, R = _draw_state(mem, n, x, y, t, iff)
                    fl, info = event(patch, m, R, ns, k >> 1 & 3)
                    if info and info['late']:
                        c['draws put off'] += 1
                        R[12], R[24], R[25], R[26] = S('local.spare.stack'), IRQ, 0, 0
                        f2, info = event(patch, m, R, ns, k >> 1 & 3, stop=lambda q: q[24] == IRQ + 3)
                        fl += f2 + (['still not shown after an interrupt'] if info and (info['late'] or sorted(entries(patch, ns, 'ENT')) != sorted(entries(patch, ns, 'HWT'))) else [])
                    if turn and shown(ns):
                        fl.append('sprites left after the second draw')
                    for f in fl:
                        c['draw case: %s!' % (f[0] if isinstance(f, tuple) else f)] += 1
    return c


def potted_cases(patch, mem):
    """Every ball potted, no draw after it: off the table when its one draw returns. The same ball moved: still there between the halves."""
    c, flags = collections.Counter(), S('local.spare.stack') + 0x40         # not-address: a place for the ball's flags
    for n in range(7):
        for speed in hooklib.CLOCKS:
            for bit in (0x20, 0):
                ns = Ns(patch)
                m, R = _draw_state(mem, n, 1, 165, 0, 0)                    # not-address: a pocket
                event(patch, m, R, ns)
                m, R = _draw_state(mem, n, 1, 165, FRAME - 500, 0, MOVE)    # not-address: a moment under the picture
                R[8], R[9] = flags >> 8, flags & 0xFF
                m[flags + 13] = bit                                         # not-address: the ball's flags
                c['potted cases'] += 1
                fl = event(patch, m, R, ns, speed, stop=lambda q: q[24] == MOVE + 3)[0]
                if bool(on_show(ns)) != (not bit):
                    fl.append('a potted ball still on show' if bit else 'a moved ball gone between the halves')
                for f in fl:
                    c['potted case: %s!' % (f[0] if isinstance(f, tuple) else f)] += 1
    return c


def shown(ns):
    return sum(1 for a in ns.attrs if a[3] & 0x80)


def clear_cases(patch, mem, run=None):
    """Every clear with balls all over the screen: all go."""
    c = collections.Counter()
    for pc in (TABLE,):
        for speed in hooklib.CLOCKS:
            ns = Ns(patch)
            for n in range(12):
                m, R = _draw_state(mem, n % 7, 20 + 17 * n, 20 if n & 3 == 3 else 64 + 7 * n, 0, 0)
                event(patch, m, R, ns)
            m, R = _draw_state(mem, 0, 0, 0, 0, 1, pc)
            c['clear cases'] += 1
            fl = event(patch, m, R, ns, speed)[0]
            for f in fl:
                c['clear case: %s!' % (f[0] if isinstance(f, tuple) else f)] += 1
    return c


def setup_case(patch):
    """The start-up code: palette, patterns, clip window, sprites on, none shown."""
    from .simpool import machine
    m, at = bytearray(0x10000), patch.syms['setup']
    m[at:at + len(patch.stub_extra)] = patch.stub_extra
    R = [0] * 30
    R[12], R[24] = S('local.spare.stack') - 0x1000, at      # not-address: a stack under the code
    sp0 = R[12]
    sim = machine(_rw(), m, R, 'p', copy=True)
    log = []

    class Nm(hooklib.NextModel):
        def nextreg(self, reg, v):
            log.append((reg, v))
            hooklib.NextModel.nextreg(self, reg, v)
    nm = Nm(sim)
    for a in nm.attrs:
        a[3] = 0x80
    if not _run(sim, lambda q: q[12] == sp0 + 2):
        return ['the start-up code does not return']
    bad = []
    if bytes(v for r, v in log if r == 0x41) != patch.pal:
        bad.append('start-up: palette')
    if bytes(nm.pattern[:len(patch.pats)]) != patch.pats:
        bad.append('start-up: patterns')
    if (0x15, 1) not in log or (0x4B, 0) not in log or [v for r, v in log if r == 0x19] != [0, 255, 0, 191]:
        bad.append('start-up: order, see-through colour or clip window')
    if any(a[3] & 0x80 for a in nm.attrs):
        bad.append('start-up: a sprite left on')
    return bad


def unit_tests(patch, states, neg=None, every=1):
    """The collected events again at the four speeds, made-up draws and clears, every hide hook with balls shown, the start-up code."""
    c = collections.Counter()
    for st in states:
        for speed in hooklib.CLOCKS:
            c['cases'] += 1
            for k in _event(patch, st, st[3].copy(), speed):
                c['%s at speed %d: %s!' % (st[0], speed, k[0] if isinstance(k, tuple) else k)] += 1
    if not states:
        return c
    mem = states[-1][2]

    def run(pc, st, speed):
        ns = Ns(patch)
        for n in range(10):
            m, R = _draw_state(st[2], n % 7, 24 * n, 20 if n & 1 else 100, 0, 0)
            event(patch, m, R, ns)
        m, R = _draw_state(st[2], 0, 0, 0, FRAME - 500, 1, pc)                  # not-address: a moment under the picture
        fl = event(patch, m, R, ns, speed, stop=lambda q: q[24] == pc + WIPED)[0]
        return [k[0] if isinstance(k, tuple) else k for k in fl], [i for i, a in enumerate(ns.attrs) if a[3] & 0x80]
    h = hooklib.hide_cases(states, {a: 'screen cleared %04X' % a for a in WHOLE}, run)
    c.update(h)
    c['hide cases'] = sum(v for k, v in h.items() if k.endswith(' ok') or k.endswith(' FAIL!'))
    c.update(draw_cases(patch, mem, every))
    c.update(clear_cases(patch, mem))
    c.update(potted_cases(patch, mem))
    for k in setup_case(patch):
        c[k + '!'] += 1
    return c


# ---- negative controls ---------------------------------------------------------------------------------------------------

def _diagonal(ink, outline=True):
    d = solid(ink, outline)
    for x, y in [q for q, v in d.items() if v == 1]:
        for a, b in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            d.setdefault((x + a, y + b), 3)
    return d


def _filled(ink, outline=True):
    d = solid(ink, outline)
    for y in {b for _a, b in d}:
        row = [a for a, b in d if b == y]
        for x in range(min(row), max(row)):
            d.setdefault((x, y), 1)
    return d


NEGATIVES = ('the drawer still writes to the screen', 'a ball in another ball\'s colour', 'speed left at 28 MHz', 'R one short', 'written under the beam',
             'the first half of a move not known', 'a potted ball stays until the next draw', 'a ball in the panel is a sprite', 'a cleared table keeps its balls', 'a cleared screen keeps its balls', 'put off and never shown',
             'the outline under a ball missing', 'diagonal outline pixel', 'the digit filled')


def negative_patches(patch):
    code = bytes.fromhex(load_profile()['hooks']['hooks'])

    def rom(old, new, times=1):
        if code.count(old) != times:
            raise ValueError('negative control: %s found %d times' % (old.hex(), code.count(old)))
        return Patch(code=code.replace(old, new))

    def uncalled(which, more=None):
        """The build with calls of `late` at the interrupt's start left out, R the same: CALL NZ becomes a JP NZ to the next instruction."""
        out, at = bytearray(code), [i for i in range(len(code) - 2) if code[i:i + 3] == call]
        if len(at) != 2:
            raise ValueError('negative control: %d calls of late' % len(at))
        for i in [at[k] for k in which] + ([more] if more is not None else []):
            out[i:i + 3] = b'\xC2' + (HOOKS + i + 3).to_bytes(2, 'little')
        return Patch(code=bytes(out))
    speed = b'\xED\x92\x07'
    call = b'\xC4' + patch.syms['late'].to_bytes(2, 'little')
    clr = b'\xED\x44\xC6' + bytes([code[code.index(b'\xED\x44\xC6') + 3]])
    potted = code.index(b'\xC2' + patch.syms['e_gone'].to_bytes(2, 'little'))       # the way out for a ball just potted
    make = {'the drawer still writes to the screen': lambda: Patch(stores=True),
            'a ball in another ball\'s colour': lambda: rom(b'\x78\x87\x87\x87\x87\xB4', b'\x78\x87\x87\x87\xB7\xB4'),
            'speed left at 28 MHz': lambda: rom(speed, bytes(3), code.count(speed)),
            'R one short': lambda: rom(clr, clr[:3] + bytes([clr[3] - 1]), code.count(clr)),
            'written under the beam': lambda: rom(b'\xFE\x15\xC9', b'\xFE\x00\xC9'),
            'the first half of a move not known': lambda: Patch(leave=('e_lift', 'e_move')),
            'a potted ball stays until the next draw': lambda: uncalled((1,), potted),
            'a ball in the panel is a sprite': lambda: rom(b'\xFE' + bytes([PANEL_END]), b'\xFE\x00', 4),
            'a cleared table keeps its balls': lambda: Patch(leave=('e_row',)),
            'a cleared screen keeps its balls': lambda: Patch(leave=('e_ca', 'e_cb', 'e_cc')),
            'put off and never shown': lambda: uncalled((0,)),
            'the outline under a ball missing': lambda: rom(b'\x7A\xC6\x10\x57', b'\x7A\xC6\x30\x57'),
            'diagonal outline pixel': lambda: Patch(solidf=_diagonal), 'the digit filled': lambda: Patch(solidf=_filled)}
    return [(n, make[n]()) for n in NEGATIVES]


def _applied(p, z80):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(z80))
    return p


# ---- the run -------------------------------------------------------------------------------------------------------------

VIS_METHOD = ('at every interrupt and draw of the replay: the colour cells of the build after it against the original\'s; cells checked = the cells '
              'the balls on show stand in; original = the cells the original shows a ball in')


def boot_check(nex, z80, patch=None):
    from . import nextboot
    tail = (TAIL, TAIL + 0x100)                 # not-address: the start-up tail's place
    return nextboot.check(nex, z80, patch, tail=tail)


def rom_paths(a, out, name, runtime, say):
    """The generic check of every ROM byte the game uses in the recordings, and of the start-up tail (nextboot.rom_paths). -> passed"""
    import glob
    from . import nextboot
    nexes = sorted(glob.glob(os.path.join(glob.escape(out), glob.escape(name) + '*.nex')))
    res = nextboot.rom_paths(nexes, list(a.rzx), stop=getattr(a, 'quick', None), z80=runtime)
    status, why, cov = runchecks.rom_paths(res, list(a.rzx), nexes)
    runchecks.add(runchecks.RUN, 'rom_paths', status, why, coverage=cov)
    say('ROM paths : ROM model %s: %s' % (nextboot.rom_model(), status))
    for n in nexes:
        for x in res[n][1]:
            say('            ' + x)
    return status == 'pass'


def _convert(z80, path, patch):
    from . import z80tonex as zt
    zt.convert(z80, path, TAIL, True, quiet=True, patch=patch)
    data = zt.automap_off(open(path, 'rb').read())
    with open(path, 'wb') as f:
        f.write(data)


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : %s (seven balls and the aim cross -> 4-bit sprites in one fixed colour each with a 1-pixel outline; table, panel, gauge and '
        'text on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain, spr = os.path.join(out, name + '.nex'), os.path.join(out, name + '_sprites.nex')
    ok, pp, patch = True, PlainPatch(), Patch()
    toggles, options = {}, []
    todo = [('Plain     ', plain, pp, None), ('Sprites   ', spr, patch, None)]
    todo += [('Toggle    ', os.path.join(out, '%s_%s.nex' % (name, x)), Patch(**kw), mod)
             for mod, x, kw in ((figoutline, 'nooutline', {'outline': False}), (playercolour, 'gamecolour', {'game_colour': True}))]
    for label, path, p, mod in todo:
        _convert(z80, path, p)
        bad = boot_check(path, z80, p)
        if mod and os.path.getsize(path) != os.path.getsize(spr):
            bad.append('another length than the default build')
        ok = ok and not bad
        say('%s: %s%s  %s  boot %s' % (label, '"%s"  ' % mod.MENU if mod else '', os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
        if mod:
            toggles.update(mod.toggle(os.path.basename(path)))
            options.append((mod.MENU, p))
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={}, toggles=toggles, other=[]), f, indent=1)
    outcomes, quick = {}, getattr(a, 'quick', None)
    for r in list(a.rzx or []):
        cc, ex, states = verify(patch, r, stop=quick, collect=1)
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails and cc['draws'] > 0
        say('Verify    : %s  %d frames; interrupts %d (and %d that wait for others), draws %d, most in one interrupt %d; events outside: %d draws, %d first '
            'halves, %d table, %d screen clears; frames looked at %d, %d of them with a draw put off; most figures on show %d; put off to the next interrupt %d; left at the end %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['interrupt'], cc['interrupt that waits'], cc['draws'], cc['most draws in an interrupt'], cc['draw'] + cc['cross'],
                cc['lift'], cc['table cleared'], cc['screen cleared'], cc['frames looked at'], cc['frames with a draw put off'], cc['most figures on show'], cc['put off to the next interrupt'],
                cc['figures left at the end'], 'IDENTICAL' if not fails and cc['draws'] else 'FAILED %s' % (fails or 'no draw reached')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
        say('            interrupt time over the original (no memory waits in the simulator: the original draws into slow memory, some 200 T a ball more): mean '
            '%d T, least %d, most %d; interrupts longer than a frame: original %d, build %d' % (
                cc['interrupt T over the original: mean'], cc['interrupt T over the original: least'], cc['interrupt T over the original: most'],
                cc['interrupts longer than a frame, original'], cc['interrupts longer than a frame, build']))
        vis = (cc['visible colour cells checked'], cc['visible colour cells holding a figure colour'], cc['visible colour cells the original shows a figure in'])
        vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2], '')
        ok = ok and vc.get('status') != 'fail'
        say('Visible   : method %s; cells checked %d; still a figure colour %d; original %d' % ((VIS_METHOD,) + vis))
        u = unit_tests(patch, states)
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf and u['cases'] > 0
        say('Unit      : %d cases (collected events x 4 speeds), %d hide cases, %d draw cases (%d put off), %d clear cases, %d potted cases -> %s' % (
            u['cases'], u['hide cases'], u['draw cases'], u['draws put off'], u['clear cases'], u['potted cases'], 'PASS' if not uf else 'FAIL %s' % str(uf)[:600]))
        for menu, p in options:
            co, _ = verify(p, r, stop=min(quick or 1500, 1500))
            cf = {k: v for k, v in co.items() if k.endswith('!')}
            ok = ok and not cf and co['draws'] > 0
            say('Option    : %s: %d frames, %d draws -> %s' % (menu, co['frames'], co['draws'], 'IDENTICAL' if not cf else 'FAILED %s' % cf))
        few = list({s[0]: s for s in states}.values())          # one event of each kind
        for n, p in negative_patches(patch):
            _applied(p, z80)
            nc, _ = verify(p, r, stop=min(quick or 400, 400))
            k = sum(v for kk, v in nc.items() if kk.endswith('!'))
            if not k:
                k = sum(v for kk, v in unit_tests(p, few, every=3).items() if kk.endswith('!'))
            got = bool(k) if nc['draws'] else None
            outcomes[n] = True if outcomes.get(n) or got else got if outcomes.get(n) is None else outcomes[n]
            say('Negative  : %s: %d failures -> %s' % (n, k, 'caught' if k else 'MISSED' if outcomes[n] is not None else 'never reached'))
    if a.rzx:
        runchecks.negatives(runchecks.RUN, outcomes)
        ok = rom_paths(a, out, name, z80, say) and ok
    else:
        say('Verify    : no recording: build only (a rebuild; the verify recipe replays the recording)')
    ok = ok and all(outcomes.values())
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
