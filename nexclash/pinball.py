"""Pinball Wizard (CP Software, 1983, 16K) - engine 'pinball': the ball and the four flippers as hardware sprites. Facts and design:
games/pinball.md; hooks: asm/pinball_hooks.asm; the game's places: docs/sites/pinball.json (no game address stands in this module).

The screen is the game's collision map, so the game goes on drawing its ball and flippers there, and the sprites lie exactly over
them. The ball moves a pixel a step; its sprite, 21 pixels with a one-pixel outline, moves at the end of each step, and what a step
adds lies under the outline until then. The ball so keeps one colour over every cell of the table.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'pinball'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP)                 # not R: the game never reads it (the survey replayed the whole recording)

PASS, NEW, NEXT, GONE = S('main.loop'), S('local.ball.new'), S('local.next.ball'), S('local.ball.gone')
ERASE, DRAW, DELAY, REST = S('local.flipper.erase'), S('local.flipper.draw'), S('local.delay'), S('local.flipper.rest')
TAIL = 0x8C00                           # not-address: the start-up tail: RAM the 16K game never touches, past the hooks' tables
STEPS = {S('local.moved.right'): 'right', S('local.moved.left'): 'left', S('local.moved.up'): 'up', S('local.moved.down'): 'down'}
STORES = [S('local.store.%s' % d) for d in STEPS.values()]
EDGE = S('local.ball.edge')
RAM = hwaddr.BANK_SIZE
CODE, PATTERNS, NPAT = 0x8000, 0x8200, 9     # not-address: the hooks' place, the build's tables (asm)
PLACES = PATTERNS + 256 * NPAT               # not-address: 256 bytes a pattern
DATA_END = PLACES + 32                       # not-address: 16 places of 2 bytes
NCALL = 6                               # calls of the flippers' drawing, and of their erasing

# the ball: the 12 edge pixels as the game's list has them, in a box of 5 x 5; its inside is full
RIM = ((4, 2), (4, 3), (3, 4), (2, 4), (1, 4), (0, 3), (0, 2), (0, 1), (1, 0), (2, 0), (3, 0), (4, 1))
DISC = {(x, y) for x in range(5) for y in range(5)} - {(0, 0), (4, 0), (0, 4), (4, 4)}
POSES = ('gfx.table', 'local.gfx.left_rest', 'local.gfx.right_raised', 'local.gfx.right_rest')     # as the hooks number them

# One fixed colour a figure (owner default): ball and flippers dark white, their lines black. Pattern values are RRRGGGBB.
WHITE, BLACK, CLEAR = 0xB6, 0x00, 0xE3
NEXT8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)   # ink + 8 x bright

COLOURS = 'docs/profiles/pinball_colours.json'
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': True,
            'note': 'Pinball Wizard: graphic byte -> 8 colours (0 = the default, else ink + 8 x bright); the ball: rows BALL0-BALL4'}
scenery_map = scenerypaint.ula_map      # the table's cells as shown; its source is the tile map map.cells


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot has no machine field)."""
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)


def is_pinball(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        return not snap.is128 and not T.check(_View(snap.banks[5] + snap.banks[2] + snap.banks[0]))
    return T.accepts(snap)


# ---- the pictures -----------------------------------------------------------------------------------------------------

def flipper(peek, pose, k):
    """Flipper k (0, 1) of a pose: (left column, top row, columns, rows, {(x, y): (graphic byte address, bit, ink)})."""
    a = S(POSES[pose])
    cells = []
    for c in range(4):
        q = a + 32 + 8 * k + 2 * c                      # not-address: the cells' screen addresses follow the picture
        hi, lo = peek(q), peek(q + 1)
        cells.append((lo & 31, hi & 24 | lo >> 5))
    x0, y0 = min(x for x, _ in cells), min(y for _, y in cells)
    px = {}
    for c, (x, y) in enumerate(cells):
        for j in range(8):
            for b in range(8):
                g = a + 8 * c + j
                px[8 * (x - x0) + b, 8 * (y - y0) + j] = (g, b, peek(g) >> (7 - b) & 1)
    return x0, y0, max(x for x, _ in cells) - x0 + 1, max(y for _, y in cells) - y0 + 1, px


def solid(ink, w, h):
    """The pixels the ink encloses."""
    todo, out = [(-1, -1)], {(-1, -1)}
    while todo:
        x, y = todo.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= q[0] <= w and -1 <= q[1] <= h and q not in out and q not in ink:
                out.add(q)
                todo.append(q)
    return {(x, y) for x in range(w) for y in range(h)} - out - set(ink)


def flipper_values(peek, pose, cmap=()):
    """{(x, y): pattern value} of a pose's flipper: its black lines and what they enclose."""
    _, _, w, h, px = flipper(peek, pose, 0)
    ink = {p for p, (_, _, on) in px.items() if on}
    out = {p: BLACK for p in ink}
    out.update({p: WHITE for p in solid(ink, 8 * w, 8 * h)})
    for p in out:
        e = cmap.get('%04X' % px[p][0]) if cmap and p in px else None
        if e and e[2][px[p][1]]:
            out[p] = NEXT8[e[2][px[p][1]]]
    return out


def ball_values(cmap=(), ring=True, dark=False):
    """The ball in its box of 7 x 7: the game's 21 pixels and the outline, up, down, left and right of them. dark: black in a
    white outline, the ink the original gives it on most of the table (NXC option)."""
    out = {(x + 1, y + 1): BLACK if dark else WHITE for x, y in DISC}
    for x, y in list(out) if ring else ():
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            out.setdefault(q, WHITE if dark else BLACK)
    for x, y in out if cmap else ():
        e = cmap.get('BALL%d' % (y - 1))
        if e and 1 <= x <= 5 and e[2][x - 1]:
            out[x, y] = NEXT8[e[2][x - 1]]
    return out


def tables(peek, cmap=(), ring=True, dark=False):
    """The build's tables at 0x8200: 9 patterns, then x, y of the 16 flipper sprites (pose, flipper, half)."""
    pats, places = [ball_values(cmap, ring, dark)], bytearray()
    for pose in range(4):
        x0, y0, w, h, _ = flipper(peek, pose, 0)
        v = flipper_values(peek, pose, cmap)
        dx, dy = (16, 0) if w == 3 else (0, 16)          # not-address: the second half
        pats += [{(x - dx * k, y - dy * k): c for (x, y), c in v.items() if (x // 16 if dx else y // 16) == k} for k in (0, 1)]
        for f in (0, 1):
            x, y = flipper(peek, pose, f)[:2]
            for k in (0, 1):
                places += bytes((8 * x + 32 + dx * k & 255, 8 * y + 32 + dy * k))
    return b''.join(bytes(v.get((x, y), CLEAR) for y in range(16) for x in range(16)) for v in pats) + bytes(places)


# ---- painting -----------------------------------------------------------------------------------------------------------

def load_colours():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    return coloursheet.load(p if os.path.isabs(p) else os.path.join(rc.HERE, p))


def paint_bytes():
    return {S(n) + k for n in POSES for k in range(32)}


def check_colours(peek, cmap):
    known = paint_bytes()
    for key, e in cmap.items():
        if key.startswith('BALL'):
            continue
        a = int(key, 16)
        if a not in known:
            raise ValueError('paint entry %s is no figure graphic' % key)
        if peek(a) != e[0]:
            raise ValueError('paint entry %s was made for byte %02X, the game has %02X' % (key, e[0], peek(a)))


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity)."""
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'graphic-byte-1',
            'inputs': hashlib.md5(bytes(peek(a) for a in sorted(paint_bytes()))).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info). Only the pattern table changes."""
    from . import recolour as rc
    peek, banks, p = rc.nex_peek(nex), rc.banks(nex), Patch(cmap={})
    for a, _, new in p.sites:
        if bytes(peek(a + k) for k in range(len(new))) != new:
            raise ValueError('not a Pinball Wizard sprite build: site %04X' % a)
    check_colours(peek, cmap)
    bank = bytearray(banks[2])
    lo = PATTERNS - 2 * RAM
    ring = bytes(bank[lo:lo + 256]) != tables(peek, {}, False)[:256]            # not-address: the ball's pattern
    dark = bytes(bank[lo:lo + 256]) == tables(peek, {}, True, True)[:256]       # not-address: the ball's pattern
    new = tables(peek, cmap, ring, dark)
    bank[lo:lo + len(new)] = new
    out, changed = rc.splice(nex, {2: bytes(bank)})
    return out, {'banks changed': changed, 'graphic bytes painted': len(cmap)}


def sheets(peek, stem, colours=None):
    """The painting sheet: the ball and the four poses. STEM_PAINTING_SPRITES.png and its layout."""
    from . import coloursheet
    comps = []

    def add(name, w, h, px, entries):
        comps.append({'group': name, 'count': 1, 'parts': [{'id': name, 'size': 8, 'w': w, 'h': h, 'dx': 0, 'dy': 0, 'dmir': 0,
                                                            'pixels': px, 'entries': entries}]})
    add('ball', 5, 5, [(x, y, 'BALL%d' % y, x, 1, 7) for x, y in sorted(DISC)], {'BALL%d' % y: [0, 0] for y in range(5)})
    for pose, name in enumerate(('left raised', 'left rest', 'right raised', 'right rest')):
        _, _, w, h, px = flipper(peek, pose, 0)
        add(name, 8 * w, 8 * h, [(x, y, '%04X' % a, b, on, 0) for (x, y), (a, b, on) in sorted(px.items())],
            {'%04X' % a: [peek(a), 0] for a, _, _ in px.values()})
    return coloursheet.write(comps, stem + '_PAINTING_SPRITES.png', stem + '_PAINTING_SPRITES_layout.json', coloursheet.palette_rgb(list(NEXT8)),
                             colours=colours, unique=True, paint_clear=True, identity=colour_identity(peek))


# ---- the patch ----------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Pinball Wizard: ball and flippers -> hardware sprites over the game\'s own (hooks in RAM a 16K game never uses)'

    def __init__(self, ring=True, cmap=None, skip=(), ram_code=None, ball=True, delay=None, dark=False):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(ram_code or bytes.fromhex(h['ram']))
        if not ball:                                     # the original's see-through look: the ball's sprite never shown
            k = code.index(b'\xED\x91\x38\x80')
            code[k + 3] = 0
        self.ram_code, self.ring, self.cmap, self.skip, self.dark = bytes(code), ring, cmap, skip, dark
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.uses_printer_buffer, self.keep_printer_buffer, self.tail_addr = False, True, TAIL
        self.hook_page_data, self.extra_banks = b'', {}
        s, w = self.syms, lambda v: v.to_bytes(2, 'little')
        JP, CALL = b'\xC3', b'\xCD'
        site = lambda name, op, sym: (S(name), T.expected(name)[:3], op + w(s[sym]))
        self.sites = [site('local.next.ball', JP, 'b_new'), site('local.ball.new', CALL, 'b_new'),
                      site('local.ball.gone', CALL, 'b_sprite_off'), site('local.plunger.draw_call', CALL, 'b_pull')]
        self.sites += [site('local.draws.call%d' % (k + 1), CALL, 'f_draw') for k in range(NCALL)]
        self.sites += [site('local.erases.call%d' % (k + 1), CALL, 'f_erase') for k in range(NCALL)]
        self.sites += [site('local.moved.%s' % d, JP, 'b_%s' % d) for d in ('right', 'left', 'up', 'down')]
        self.sites.append((DELAY, T.expected('local.delay')[:2], bytes((6, DELAY_B if delay is None else delay))))
        self.sites = [v for v in self.sites if v[0] not in skip]

    def apply(self, snap):
        if snap.is128:
            raise ValueError('the Pinball Wizard patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Pinball Wizard dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        orig = bytes(RAM) + bytes(ram)
        peek = orig.__getitem__
        self.orig = orig
        if CODE + len(self.ram_code) > PATTERNS:
            raise ValueError('the hooks reach the tables')
        if any(orig[CODE:DATA_END]):
            raise ValueError('the hooks\' place is not empty')
        cmap = load_colours() if self.cmap is None else self.cmap
        check_colours(peek, cmap)
        self.tables = tables(peek, cmap, self.ring, self.dark)
        self.own = [(a, bytes(new)) for a, _, new in self.sites]
        for a, old, new in self.sites + [(CODE, bytes(len(self.ram_code)), self.ram_code), (PATTERNS, bytes(len(self.tables)), self.tables)]:
            if orig[a:a + len(old)] != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))


DELAY_B = 63                            # of the game's 64: 130 T less in each of a pass's six delays, what the steps' hooks take


def build(z80, out, name, say, patch=None, label=None):
    """One .nex and its two boot checks -> (path, clean?)."""
    from . import z80tonex as zt
    from .nextboot import check
    path = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, path, TAIL, True, quiet=True, patch=patch, keep_printer_buffer=True)
    tail = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, tail)
    say('%-10s: %s  %s  boot %s' % (label or ('Plain' if patch is None else 'Sprites'), os.path.basename(path),
                                     hashlib.md5(open(path, 'rb').read()).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return path, not bad



# ---- the original and the build side by side ------------------------------------------------------------------------------

RT, RPC, RSP = 25, 24, 12               # not-address: SkoolKit register indexes: T, PC, SP
STACK = 32                              # not-address: bytes below SP a hook may leave different


class _Keys:
    """The keyboard of the original's machine: the values the recording last gave for each port."""
    def __init__(self, held):
        self.held = held

    def read_port(self, regs, port):
        return self.held.get(port >> 8, 0xFF) if port & 1 == 0 else 0xFF

    def write_port(self, regs, port, value, *x):
        pass


class _Nm(hooklib.NextModel):
    def __init__(self, sim, held):
        self.held = held
        hooklib.NextModel.__init__(self, sim)

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        return self.held.get(port >> 8, 0xFF) if port & 1 == 0 else 0xFF


def ball_box(m):
    """(x, y) of the ball's box, from its edge list; None when the list is no ball."""
    pts = []
    for k in range(12):
        hi, lo, bit = m[EDGE + 3 * k], m[EDGE + 3 * k + 1], m[EDGE + 3 * k + 2]
        if bit not in (1, 2, 4, 8, 16, 32, 64, 128):
            return None
        pts.append((8 * (lo & 31) + 7 - bit.bit_length() + 1, (hi & 24) << 3 | (lo & 0xE0) >> 2 | hi & 7))
    x, y = pts[0][0] - RIM[0][0], pts[0][1] - RIM[0][1]
    return (x, y) if [(x + a & 255, y + b) for a, b in RIM] == [(a, b) for a, b in pts] else None


def lit(m, x, y):
    return m[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3] >> (7 - (x & 7)) & 1


class Rig:
    """One pass of the original and of the build from the same state, with the same keys."""

    def __init__(self, patch):
        from .build import rom48
        from .sk import _rw_simulator
        self.patch, self.held = patch, {}
        self.o = _rw_simulator()(bytearray(0x10000), {})
        self.o.set_tracer(_Keys(self.held))
        self.sim = _rw_simulator()(bytearray(0x10000), {})
        self.nm = _Nm(self.sim, self.held)
        rom = bytes(rom48())
        self.o.memory[:RAM] = self.sim.memory[:RAM] = rom
        m, org = self.sim.memory, patch.setup_call
        self.code = [(CODE, patch.ram_code), (PATTERNS, patch.tables)] + patch.own
        m[org:org + len(patch.stub_extra)] = patch.stub_extra
        for a, d in self.code:
            m[a:a + len(d)] = d
        hooklib.call(self.sim, org, {RSP: 0xFFE0})      # not-address: a stack for the start-up
        self.time = [0, 0]
        self.low = 0

    def load(self, mem, regs):
        m, keep = self.sim.memory, bytes(self.sim.memory[CODE:DATA_END])
        self.o.memory[RAM:] = mem[RAM:]
        m[RAM:] = mem[RAM:]
        for a, d in self.patch.own:
            m[a:a + len(d)] = d
        m[CODE:DATA_END] = keep
        for sim in (self.o, self.sim):
            for i, v in enumerate(regs):
                sim.registers[i] = v
        self.nm.t_last = regs[RT]

    def show(self):
        """The sprites a state needs that the build did not see come about (the verify's start): the ball and the flippers' poses."""
        m, s = self.sim.memory, self.patch.syms
        box = ball_box(m)
        if box:
            x, y = box[0] + 31, box[1] + 31
            m[s['bx']], m[s['by']] = box[0] + 1, y & 255
            self.nm.attrs[0] = [x & 255, y & 255, x >> 8, 0x80 if self.patch.ram_code.count(b'\xED\x91\x38\x80') else 0, 0]
        for pose in range(4):
            x0, y0, w, h, px = flipper(self.patch.orig.__getitem__, pose, 0)
            on = all(lit(m, 8 * x0 + x, 8 * y0 + y) for (x, y), (_, _, i) in px.items() if i)
            m[s['state'] + pose] = 0x81 if on else 1
            for k in range(4):
                self.nm.attrs[1 + 4 * pose + k][3] = (0x80 if on else 0) | 1 + 2 * pose + (k & 1)
        self.nm._shown = None

    def parted(self, mem, sp):
        """Did the recording leave the last pass as the pass played here did (system variables and stack aside)?"""
        a, b = self.o.memory, hwaddr.SYSVARS
        return bytes(a[RAM:b]) != mem[RAM:b] or bytes(a[b + 0xB6:sp - STACK - 64]) != mem[b + 0xB6:sp - STACK - 64]     # not-address: 0xB6 bytes of system variables

    def covered(self, a, bit):
        """Is the pixel (screen address, bit) under an opaque pixel of the ball's sprite?"""
        q = self.nm.attrs[0]
        x = 8 * (a & 31) + 8 - bit.bit_length() - (q[0] + 256 * (q[2] & 1) - 32)
        y = ((a >> 8 & 24) << 3 | (a & 0xE0) >> 2 | a >> 8 & 7) - (q[1] - 32)
        return q[3] & 0x80 and 0 <= x < 16 and 0 <= y < 16 and self.nm.pattern[16 * y + x] != CLEAR

    def one(self, sim, stop, watch=False, limit=400000):
        """To the next arrival at stop (-> least SP, uncovered ball pixels) or None."""
        R, ops, m, n, least, bare = sim.registers, sim.opcodes, sim.memory, 0, 0xFFFF, 0
        stores = STORES if watch else ()
        while True:
            pc = R[RPC]
            if pc in stop and n:
                return least, bare
            if pc in stores and not self.covered(R[6] << 8 | R[7], m[(R[8] << 8 | R[9]) + 2]):
                bare += 1
            ops[m[pc]]()
            least = min(least, R[RSP])
            n += 1
            if n > limit:
                return None

    def both(self, mem, regs, stop=None, speed=0):
        """-> ([failure], did the original come back?)"""
        self.load(mem, regs)
        nm = self.nm
        nm.nr[7] = speed
        stop = stop or (PASS,)
        a = self.one(self.o, stop)
        if a is None:
            return [], False
        t0 = nm.now()
        b = self.one(self.sim, stop, watch=True)
        if b is None:
            return ['the build never came back'], True
        out, O, P = [], self.o.registers, self.sim.registers
        if not speed:
            self.time[0] += O[RT] - regs[RT]
            self.time[1] += nm.now() - t0
        self.low = max(self.low, a[0] - b[0])
        diff = [i for i in CMP + [RPC] if O[i] != P[i]]
        if diff:
            out.append('registers differ: %s' % [(i, O[i], P[i]) for i in diff])
        om, pm = bytearray(self.o.memory[RAM:CODE]), self.sim.memory
        sp = O[RSP]
        for lo, hi in [(sp - STACK, sp)] + [(x, x + len(d)) for x, d in self.patch.own]:
            om[lo - RAM:hi - RAM] = pm[lo:hi]
        if om != pm[RAM:CODE]:
            d = [i + RAM for i in range(len(om)) if om[i] != pm[i + RAM]]
            out.append('memory or screen differs: %d bytes, %s' % (len(d), ['%04X' % x for x in d[:6]]))
        if any(pm[DATA_END:0x10000]) != any(self.o.memory[DATA_END:0x10000]):
            out.append('the build writes outside its place')
        if nm.nr[7] != speed:
            out.append('speed not given back')
        if b[1]:
            out.append('a new edge pixel of the ball shown beside its sprite: %d' % b[1])
        return out, True

    def look(self, c):
        """The sprites against the game's own picture in the build's screen memory. -> [failure]"""
        m, nm, bad = self.sim.memory, self.nm, []
        q = nm.attrs[0]
        box = ball_box(m)
        if q[3] & 0x80 and box:
            x, y = q[0] + 256 * (q[2] & 1) - 31, q[1] - 31
            if (x, y) != box:
                bad.append('the ball\'s sprite beside the ball: %s, %s' % ((x, y), box))
            drawn = sum(lit(m, x + a & 255, y + b) for a, b in DISC if 0 <= y + b < 192)
            c['ball pixels compared'] += len(DISC)
            if drawn != len(DISC):
                c['passes with a ball the game drew with gaps'] += 1
            c['balls shown'] += 1
            for a, b in RIM:                             # the cells the ball's ink takes its colour from in the original
                at = m[hwaddr.ATTR + 32 * (y + b >> 3) + ((x + a & 255) >> 3)]
                c['ball pixels the original shows in a cell colour'] += at & 7 != 7
        for pose in range(4):
            x0, y0, w, h, px = flipper(self.patch.orig.__getitem__, pose, 0)
            for f in (0, 1):
                x0, y0 = flipper(self.patch.orig.__getitem__, pose, f)[:2]
                shown = [nm.attrs[1 + 4 * pose + 2 * f + k] for k in (0, 1)]
                on = [a[3] & 0x80 for a in shown]
                gap = sum(not lit(m, 8 * x0 + x, 8 * y0 + y) for (x, y), (_, _, i) in px.items() if i)
                c['flippers compared'] += 1
                if bool(on[0]) != bool(on[1]) or (on[0] and gap) or (not on[0] and not gap):
                    bad.append('a flipper\'s sprites and its picture differ: pose %d, %d, shown %s, %d pixels missing' % (pose, f, bool(on[0]), gap))
                if on[0] and [(a[0], a[1]) for a in shown][0] != (8 * x0 + 32 & 255, 8 * y0 + 32):
                    bad.append('a flipper\'s sprite in another place')
        return bad


def verify(patch, rzx_path, stop=None, collect=0, progress=None, step=1):
    """Replay the original; from its state at every pass (0x7012) the original and the build play one pass side by side with the keys
    the recording last gave: registers, all memory and the whole screen equal (the build adds sprites, it changes no pixel), each
    pixel the ball's steps add under the sprite when it is stored, and at the end the sprites exactly over ball and flippers.
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    rig, st = Rig(patch), {'frame': 0, 'n': 0, 'live': False}
    reads = {S('local.keys.read%d' % k) + 2 for k in range(1, 11)}

    def fail(k, info=''):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((st['frame'], info))

    def on_pc(pc, sim):
        R = sim.registers
        if pc in reads:                                  # right after IN A,(C)
            rig.held[R[2]] = R[0]
            return
        mem, regs = bytes(sim.memory), list(R)
        st['n'] += 1
        if st['n'] % step:
            return
        if not st['live'] or step > 1 or rig.parted(mem, regs[RSP]):       # another key or an interrupt: the recording went on elsewhere
            rig.load(mem, regs)
            rig.show()
            st['live'] = True
            c['passes taken up anew'] += 1
        if collect and len(states) < collect and st['n'] % 61 == 5 and ball_box(mem):
            states.append((mem, regs, dict(rig.held)))
        f, back = rig.both(mem, regs, speed=st['n'] >> 6 & 3)
        c['passes'] += 1
        c['passes that wait for a key (not compared)'] += not back
        if not back:
            st['live'] = False
        for x in f + (rig.look(c) if back else []):
            fail(x.split(':')[0], x)

    def frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 5000 == 0:
            progress(st['frame'], c)
    fc, err = RZ.trace(rzx_path, {PASS} | set(reads), on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        fail('replay stopped: %s' % err)
    c['frames'] = fc
    c['deepest hook stack'] = rig.low
    if rig.low > STACK:
        fail('hook stack too deep', rig.low)
    if rig.time[0]:
        c['pace of the passes, 1/1000'] = int(1000 * rig.time[0] / rig.time[1])
        if c['passes'] > 200 and not 985 <= c['pace of the passes, 1/1000'] <= 1015:
            fail('the passes do not take the original\'s time', c['pace of the passes, 1/1000'])
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def _start(patch, state):
    rig = Rig(patch)
    rig.held.update(state[2])
    rig.load(state[0], state[1])
    rig.show()
    return rig, state[0], list(state[1])


def _go(rig, mem, regs, pc, stop, c, look=True, speed=0, ret=None):
    """From pc to the address stop in both machines (ret: a way back put on the stack first). -> the original's state after it"""
    regs = list(regs)
    regs[RPC] = pc
    if ret is not None:
        mem, regs[RSP] = bytearray(mem), regs[RSP] - 2
        mem[regs[RSP]], mem[regs[RSP] + 1] = ret & 255, ret >> 8
    c['cases'] += 1
    f, back = rig.both(bytes(mem), regs, (stop,), speed)
    if not back:
        c['the original never came to the end of the case!'] += 1
    for x in f + (rig.look(c) if look and back else []):
        c[x.split(':')[0] + '!'] += 1
    return bytes(rig.o.memory), list(rig.o.registers)


def step_unit(patch, states):
    """A ball on an empty table, drawn at one side and moved a pixel at a time to the other: right, left, down, up."""
    c = collections.Counter()
    rig, first, r0 = _start(patch, states[0])
    for name, x, y, n in (('right', 20, 100, 236), ('left', 250, 100, 246), ('down', 70, 180, 170), ('up', 130, 20, 170)):      # not-address: places, steps
        mem = bytearray(first)
        mem[hwaddr.SCREEN:hwaddr.ATTR] = bytes(hwaddr.ATTR - hwaddr.SCREEN)
        mem[S('local.ball.start_x')], mem[S('local.ball.start_y')] = x, y
        rig.load(bytes(mem), r0)
        mem, regs = _go(rig, bytes(mem), r0, NEW, NEW + 3, c, False)
        moved = 0
        for k in range(n):
            before = ball_box(rig.o.memory)
            mem, regs = _go(rig, mem, regs, S('local.step.%s' % name), PASS, c, False, k & 3, PASS)
            box = ball_box(rig.o.memory)
            moved += box != before
            q = rig.nm.attrs[0]
            if box is None or (q[0] + 256 * (q[2] & 1) - 31, q[1] - 31) != box or not q[3] & 0x80:
                c['the ball\'s sprite beside the ball!'] += 1
        c['steps %s' % name] = moved
        if moved < n * 3 // 4:
            c['the ball hardly moved %s!' % name] = 1
    return c


def flipper_unit(patch, states):
    """The flippers raised and dropped by every order of the two keys, over the ball's own play."""
    c = collections.Counter()
    for st in states[:4]:
        rig, mem, regs = _start(patch, st)
        for left, right in ((1, 0), (1, 1), (0, 1), (0, 0), (1, 1), (0, 0), (0, 1), (1, 0)):
            rig.held[0xFB], rig.held[0xDF] = 0xBE if left else 0xBF, 0xBE if right else 0xBF
            for k in range(3):
                mem, regs = _go(rig, mem, regs, PASS, PASS, c, True, k)
    return c


def plunger_unit(patch, states):
    """The plunger pulled line by line (found by looking at single frames: no pass of the main loop runs while the key is held): the
    game draws the ball inside the plunger's picture, and the sprite must lie over it at every step."""
    c = collections.Counter()
    for k, st in enumerate(states[:3]):
        rig, mem, regs = _start(patch, st)
        mem, regs = _go(rig, mem, regs, NEXT, PASS, c, False, 0, PASS)              # a new ball on the plunger
        x, y = ball_box(mem)
        for n in range(16):                              # not-address: the lines it can be pulled
            m, line = bytearray(mem), y + n
            a = hwaddr.SCREEN | (line & 0xC0) << 5 | (line & 7) << 8 | (line & 0x38) << 2 | x >> 3
            at = S('local.plunger.at')
            m[at], m[at + 1] = a & 255, a >> 8
            regs[6], regs[7] = a >> 8, a & 255
            mem, regs = _go(rig, bytes(m), regs, S('local.plunger.draw_call'), S('local.plunger.next'), c, False, n & 3)
            q, screen = rig.nm.attrs[0], rig.sim.memory
            c['plunger steps'] += 1
            if not q[3] & 0x80 or any(not lit(screen, q[0] + 256 * (q[2] & 1) - 31 + i, q[1] - 31 + j) for i, j in DISC):
                c['the ball\'s sprite not over the ball in the plunger!'] += 1
    return c


def lost_unit(patch, states):
    """The ball lost: its sprite goes when its pixels are erased, the flippers go to rest; then a new ball."""
    c = collections.Counter()
    for k, st in enumerate(states):
        rig, mem, regs = _start(patch, st)
        mem, regs = _go(rig, mem, regs, S('local.ball.erase'), GONE + 3, c, True, k & 3)
        if rig.nm.attrs[0][3] & 0x80:
            c['the lost ball still shown!'] += 1
        mem, regs = _go(rig, mem, regs, NEXT, PASS, c, True, k & 3, PASS)
        if not rig.nm.attrs[0][3] & 0x80:
            c['the new ball not shown!'] += 1
    return c


def unit_tests(patch, states, neg=None):
    c = collections.Counter()
    if not states:
        c['no state collected!'] = 1
        return c
    for name, u in (('steps', step_unit(patch, states)), ('flippers', flipper_unit(patch, states)), ('plunger', plunger_unit(patch, states)), ('lost ball', lost_unit(patch, states))):
        c['%s: cases' % name] = u['cases']
        c.update({'%s: %s' % (name, k): v for k, v in u.items() if k.endswith('!')})
    return c


def negative_patches(patch):
    """[(what is broken, build)]: each must fail the unit cases or the replay."""
    ram = patch.ram_code

    def swap(old, new):
        if ram.count(old) != 1:
            raise ValueError('negative control: %s found %d times' % (old.hex(), ram.count(old)))
        return ram.replace(old, new)
    P = lambda **k: Patch(cmap={}, **k)     # noqa: E731
    out = [('the sprite left behind on a step %s' % d, P(skip=(a,))) for a, d in STEPS.items()]
    return out + [('the lost ball kept', P(skip=(GONE,))), ('the ball hangs in the air over the pulled plunger', P(skip=(S('local.plunger.draw_call'),))), ('a new ball not placed', P(skip=(NEXT,))),
                  ('the ball without the outline that hides its next edge', P(ring=False)),
                  ('no ball sprite', P(ball=False)),
                  ('a flipper\'s old pose kept', P(skip=(S('local.erases.call2'),))),
                  ('a flipper\'s new pose not shown', P(skip=(S('local.draws.call4'),))),
                  ('x stops at 255', P(ram_code=swap(b'\xED\x91\x37\x01', b'\xED\x91\x37\x00'))),
                  ('another flag left after a step', P(ram_code=swap(b'\x3E\x07\xFE\x07', b'\x3E\x07\xFE\x06'))),
                  ('the delay cut to a third', P(delay=20))]


VIS_METHOD = ('the edge pixels of the ball at the end of every pass of the replay: in the original each shows its cell\'s colour; a pixel of the '
              'build counts when the ball\'s sprite does not cover it (also at the moment it is stored)')


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['passes']:
        fails['no pass reached: nothing verified'] = 1
    say('Verify    : %s  %d frames, %d passes (%d waiting for a key), ball shown in %d, %d flippers compared -> %s' % (
        os.path.basename(r), c['frames'], c['passes'], c['passes that wait for a key (not compared)'], c['balls shown'], c['flippers compared'],
        'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    say('Pace      : %.3f of the original over the passes; hook stack %d bytes' % (c['pace of the passes, 1/1000'] / 1000, c['deepest hook stack']))
    if not first:
        return not fails
    vis = 12 * c['balls shown'], sum(v for k, v in c.items() if k.startswith(('a new edge pixel', 'the ball\'s sprite'))), c['ball pixels the original shows in a cell colour']
    vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
    say('Visible   : %d edge pixels checked, %d not under the sprite, %d in a cell\'s colour in the original -> %s' % (*vis, vc['status']))
    if vc['status'] != 'pass':
        fails['visible colour cells'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('!')})
    say('Unit      : %s' % ', '.join('%s %d' % kv for kv in sorted(u.items())))
    d = Patch(dark=True)
    _applied(d)
    fails.update({'%s: %s' % (DARK_BALL, k): v for k, v in step_unit(d, states).items() if k.endswith('!')} if states else {})
    outcome = {}
    for name, q in negative_patches(patch):
        _applied(q)
        k = [k for k, v in unit_tests(q, states).items() if k.endswith('!')] if states else []
        if not k:
            k = [k for k in verify(q, r, stop=min(quick or 3000, 3000))[0] if k.endswith('!')]
        outcome[name] = bool(k)
        say('Negative  : %s: %s' % (name, 'caught (%s)' % k[0] if k else 'MISSED'))
    runchecks.negatives(runchecks.RUN, outcome)
    if not all(outcome.values()):
        fails['negative control missed'] = 1
    if fails:
        say('Failed    : %s' % str(fails)[:600])
    return not fails


_SNAP = []


def _applied(p):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(_SNAP[0]))
    return p


SEE_THROUGH = 'Original see-through'
DARK_BALL = 'Black ball, white edge'


def auto(a, z80, name, out, say):
    _SNAP[:] = [z80]
    say('Game      : %s' % name)
    say('Engine    : pinball (ball and flippers as sprites over the game\'s own drawing)')
    ok = build(z80, out, name, say)[1]
    patch = Patch()
    ok = build(z80, out, name + '_sprites', say, patch)[1] and ok
    ok = build(z80, out, name + '_nooutline', say, Patch(ring=False), 'Toggle')[1] and ok
    ok = build(z80, out, name + '_seethrough', say, Patch(ball=False), 'Toggle')[1] and ok
    ok = build(z80, out, name + '_blackball', say, Patch(dark=True), 'Toggle')[1] and ok
    toggles = figoutline.toggle(name + '_nooutline.nex')
    toggles[SEE_THROUGH] = {'logic': False, 'what': 'the ball as the game draws it, in the colours of the table', 'default': name + '_seethrough.nex',
                            'loading': None, 'colours': {}}
    toggles[DARK_BALL] = {'logic': False, 'what': 'the ball black with a 1-pixel white edge, best seen on the white and yellow cells', 'default': name + '_blackball.nex',
                          'loading': None, 'colours': {}}
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles}, f, indent=1)
    rz = list(a.rzx or [])
    if not rz:
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv):
    """python -m nexclash.pinball sheet SPRITE_BUILD.nex STEM: the painting sheet of the build's own game memory."""
    from . import recolour as rc
    if len(argv) != 3 or argv[0] != 'sheet':
        raise SystemExit(_main.__doc__)
    print('%d figures' % sheets(rc.nex_peek(open(argv[1], 'rb').read()), argv[2]))


if __name__ == '__main__':
    import sys
    _main(sys.argv[1:])
