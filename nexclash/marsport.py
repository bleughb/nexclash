"""Marsport (48K) - engine 'marsport': the figures as hardware sprites over the game's own screen (overlay). Facts and
decisions: games/marsport.md; hooks: asm/marsport_hooks.asm; the game's places: docs/sites/marsport.json (no game
address stands in this module).

The game composes a frame in a back buffer and copies it to the screen. The drawers run unchanged, so every buffer and
screen byte is the original's. Three record hooks keep each masked draw (the two object loops in mode 0, the player
loop), the erase and the player restore drop them, and the commit hook after the copier's second call shows every
recorded figure as 16x16 4-bit sprites in draw order (later draws in higher sprites, in front), solid inside its
outline: every pixel inside the mask that the buffer still holds as the figure drew it, ink pixels in the ink and paper
pixels in the paper of the screen cell they are on (owner rule 2026-12-21: not see-through); a pattern cache keeps an
unchanged tile's pattern. The show routine's wipe path hides every sprite. Each site jumps to a 3-byte entry in a stub block in RAM the game never uses;
the stub maps the hook page at slot 0 with interrupts off and gives the caller's IFF back.

The verify replays the ORIGINAL: at every hook site the original against the patched code (registers but R, memory
outside the stub block, speed, MMU, ports); at every record site the figure's data and inside pixels by running the
original's loop over a zeroed and a filled buffer; at every commit the sprite layer against the owned pixels (shape,
colour, the original's screen) and the draw order (the top sprite at each pixel is the latest figure owning it).
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable, visiblecheck
from .build import rom48

ENGINE = 'marsport'
T = sitetable.load(ENGINE)
S = T.site
COM = S('local.copy.commit')
SHOW = S('local.show')
OA = S('local.object.aligned')
OH = S('local.object.half')
PL = S('local.player.draw')
ER = S('local.object.erase')
PR = S('local.player.restore')
MODE = S('local.var.mode')
SHOWF = S('local.var.show')
BUF = S('buffer.base')
BUF_END = BUF + S('buffer.size')
STUB = S('scratch.area')
SIZE_V = S('local.var.size')
LINEB = 34                                       # not-address: buffer bytes a pixel line
LINES = 80                                       # not-address: pixel lines in the play area
RAM = hwaddr.BANK_SIZE
OUTLINE_TOGGLE = 'Outline off'                           # the NXC menu name (at most 25 characters); ON = the outline gone
OUTLINE_WHAT = ('the paper-colour outline round each figure removed: the figures solid inside their mask only, as '
                'the original draws them')
HPAGE = 24                                       # not-address: the hook page (asm HPAGE)
CPAGE = 25                                       # not-address: the second hook page (asm CPAGE)
RPAGE = 26                                       # not-address: the upper half of Sinclair's ROM, for the alternate ROM
ROM_REGS = 0x386E                                # not-address: the ROM's unused bytes: the start-up's register block
CMP = list(hooklib.CMP)                          # every register but R: the game does not read R (A1, survey)
FAST = 6.5                                       # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T = 69888                                  # not-address: T a 48K frame
T_LINE = 224                                     # not-address: T a video line (48K)
NLINES = 312                                     # not-address: video lines a 48K frame
WINDOW_TOL = (0.99, 1.02)                        # the window's time over the original's with no figure: padded exactly
WINDOW_MAX = 3.0                                 # with figures: never under 0.99; the outline commit may run past the
#                                                  original's span (1.43 seen; 2.5 when every tile uploads, as after a
#                                                  room change): the pass's own wait absorbs it (pacerun passes 1.00 /
#                                                  1.01), so the upper bound only catches a commit left at 3.5 MHz (8.5)
DEAD = 64                                        # stack bytes below SP a hook may leave different
XWRAP_SPAN = 10500                               # not-address: frames the X8 control replays
STALE = 50                                       # frames with sprites shown and no commit
SITE_ENTRY = {'local.object.aligned': 'e_oa', 'local.object.half': 'e_oh', 'local.player.draw': 'e_pl',
              'local.object.erase': 'e_er', 'local.player.restore': 'e_pr', 'local.show': 'e_sh'}
SITES = {   # addr: (kind, resume)
    OA: ('record object', OA + 4), OH: ('record object half', OH + 4), PL: ('record player', PL + 4),
    ER: ('erase', ER + 3), PR: ('player restore', PR + 3), SHOW: ('show', SHOW + 3), COM: ('commit', COM + 3)}
INTERIORS = {OA + 3: OA, OH + 3: OH, PL + 3: PL, ER + 1: ER, ER + 2: ER, PR + 1: PR, PR + 2: PR, SHOW + 1: SHOW,
             SHOW + 2: SHOW, COM + 1: COM, COM + 2: COM}
LOOP_END = {OA: S('local.object.aligned') + 0x2F, OH: S('local.object.half') + 0x78, PL: S('local.player.draw') + 0x1F}
PALETTE = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
COLOUR_NOTE = ('per pixel, the ink (ink pixels) or the paper (paper pixels inside the outline) of the screen colour cell it is '
               'on, with BRIGHT, at the commit: the colour the original shows there (the figures have no colour of their own)')


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_marsport(snap):
    return T.accepts(snap)


def _view(ram):
    class View:
        machine = '48K'
        memory = bytes(RAM) + bytes(ram)
    return View


def nib(attr):
    """An attribute -> the 4-bit pixel of its ink (palette offset 0): ink + 8 x BRIGHT, black is 8 (0 is transparent)."""
    v = (attr & 7) | (8 if attr & 0x40 else 0)
    return v or 8


def nib_paper(attr):
    """An attribute -> the 4-bit pixel of its paper, as nib."""
    v = (attr >> 3 & 7) | (8 if attr & 0x40 else 0)
    return v or 8


class Patch:
    name = 'Marsport: the figures as hardware sprites over the game\'s own screen (overlay, RAM stubs, hook page at slot 0)'
    hook_page_data = b''
    uses_printer_buffer = True          # the player block's copy lives in the printer buffer
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, outline=True):
        h = (prof or load_profile())['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stubs = bytes.fromhex(h['stubs'])
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.stub_extra[self.syms['pal'] - self.setup_call:][:16] != bytes(PALETTE):
            raise ValueError('the setup\'s palette is not PALETTE')
        if self.syms['stubs'] != STUB:
            raise ValueError('the stubs are not assembled at scratch.area')
        self.page = bytearray(8192)
        code = bytes.fromhex(h['page'])
        self.page[:len(code)] = code
        self.outline = outline          # the NXC option (ON by default; the toggle "Figure outlines off" clears it)
        self.page[self.syms['v_outl']] = int(outline)
        self.page2 = bytearray(8192)
        code = bytes.fromhex(h['page2'])
        self.page2[:len(code)] = code
        self.tail_addr = None
        # Sinclair's ROM as the build's own (alternate ROM image 1). The snapshot stands in BASIC's PAUSE and goes on through the
        # ROM's statement loop, which NextZXOS's 48K ROM does not have there (a reset at the first key); and that ROM's interrupt
        # routine calls 0x386E, in the slot the commit keeps its page in with interrupts on
        self.slot1, self.altrom = (RPAGE, ROM_REGS), (ROM_REGS, ROM_REGS + 20)          # not-address: the register block's bytes
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        self.sites = [(S(n), T.expected(n)[:3], jp(self.syms[e])) for n, e in SITE_ENTRY.items()]
        self.sites.append((COM, T.expected('local.copy.commit')[:3], b'\xCD' + self.syms['e_cp'].to_bytes(2, 'little')))
        self.extra_banks = {}
        self._mk()

    def _mk(self):
        self.psite = {}
        for a, old, new in self.sites:
            for k, b in enumerate(new):
                self.psite[a + k] = b
        for k, b in enumerate(self.stubs):
            self.psite[STUB + k] = b

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Marsport patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_view(ram))
        if bad:
            raise ValueError('not the Marsport dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        ram[STUB - RAM:STUB - RAM + len(self.stubs)] = self.stubs
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])
        self.extra_banks = {HPAGE // 2: bytes(self.page) + bytes(self.page2), RPAGE // 2: rom48()[8192:16384] + bytes(8192)}      # not-address: the ROM's upper half


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
class State:
    """What persists between hooks: the hook page, the stub block, the Next's registers, sprite attributes, patterns."""
    def __init__(self, patch):
        self.code = bytearray(patch.page)
        self.code2 = bytearray(patch.page2)
        self.stub = {}
        self.nr = {7: 0, 0x50: 255, 0x51: 255, 0x15: 1}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)               # not-address: the Next's sprite pattern memory
        self.slot = self.bi = self.pi = 0
        self.sel = 0
        self.ports = []
        self.real = 0.0
        self.pbytes = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x57:
            a = self.attr[self.slot]
            a[self.bi] = val
            self.bi += 1
            if self.bi == 5 or (self.bi == 4 and not a[3] & 0x40):
                self.slot, self.bi = (self.slot + 1) & 0x7F, 0
        elif port & 0xFF == 0x5B:
            self.pat[self.pi & 0x3FFF] = val
            self.pi += 1
            self.pbytes += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.slot, self.bi = val & 0x7F, 0
            self.pi = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        elif port != hwaddr.PORT_NEXT_REG_DATA:
            self.ports.append((port & 0xFF, val))

    def shown(self):
        return [s for s in range(128) if self.attr[s][3] & 0x80]

    def layer(self, problems=None, top=None):
        """{(x, y): 4-bit pixel} the sprites show on the screen; later slots on top (top: {(x, y): that slot})."""
        out = {}
        if not self.nr.get(0x15, 0) & 1:
            return out
        for n, (a0, a1, a2, a3, a4) in enumerate(self.attr):
            if not a3 & 0x80:
                continue
            if not (a3 & 0x40 and a4 & 0x80) or a2 & 0x0E or a4 & 0x3F:
                if problems is not None:
                    problems.append('not a plain 4-bit sprite')
                continue
            x, y = a0 + (a2 & 1) * 256 - 32, a1 - 32
            base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
            for j in range(16):
                for k in range(16):
                    v = self.pat[base + j * 8 + k // 2]
                    v = v >> 4 if k % 2 == 0 else v & 15
                    if v and 0 <= y + j < 192 and 0 <= x + k < 256:
                        out[(x + k, y + j)] = (a2 >> 4) * 16 + v
                        if top is not None:
                            top[(x + k, y + j)] = n
        return out


class _Ov:
    """64K view of the live memory; writes stay in ov."""
    def __init__(self, get, psite=None):
        self.get, self.ov, self.psite, self.romw = get, {}, psite or {}, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: the hook page at slot 0 while NR 0x50 maps it, the sites and stubs patched."""
    def __init__(self, get, patch, st):
        _Ov.__init__(self, get, patch.psite)
        self.patch, self.st = patch, st
        self.ov.update(st.stub)

    def __getitem__(self, a):
        if a < 0x2000 and self.st.nr.get(0x50, 255) == HPAGE:
            return self.st.code[a]
        if 0x2000 <= a < RAM and self.st.nr.get(0x51, 255) == CPAGE:   # not-address: slot 1's start
            return self.st.code2[a - 0x2000]                             # not-address: slot 1's start
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x2000 and self.st.nr.get(0x50, 255) == HPAGE:
            self.st.code[a] = v
        elif 0x2000 <= a < RAM and self.st.nr.get(0x51, 255) == CPAGE:   # not-address: slot 1's start
            self.st.code2[a - 0x2000] = v                                # not-address: slot 1's start
        else:
            _Ov.__setitem__(self, a, v)


class _Ports:
    def __init__(self, st=None):
        self.st, self.ports = st, []

    def read_port(self, regs, port):
        if self.st is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            if self.st.sel in (0x1E, 0x1F):     # the video line from the replay's T count (the window's wait ends)
                line = regs[25] // T_LINE % NLINES
                return line >> 8 & 1 if self.st.sel == 0x1E else line & 0xFF
            return self.st.nr.get(self.st.sel, 0) & (3 if self.st.sel == 7 else 0xFF)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.st is not None:
            self.st.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _rw():
    from .sk import rw_simulator
    return rw_simulator()


def _run(sim, stop, stop_sp, limit=3000000, st=None):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    real = 0.0
    while n == 0 or R[24] != stop or R[12] != stop_sp:
        t = R[25]
        fast = st is not None and st.nr.get(7, 0) == 3
        ops[mem[R[24]]]()
        real += (R[25] - t) / FAST if fast else R[25] - t
        n += 1
        if n > limit:
            return False
    if st is not None:
        st.real = real
    return True


def _stub_area(a):
    return STUB <= a < STUB + 72


def event(patch, pc, get, R, st):
    """The original's and the patched code from this state to the site's resume point. -> (failures, the original's
    view after it, hook real T at 3.5 MHz minus the original's)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    stop, stop_sp = SITES[pc][1], R[12]
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'mp-o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, stop, stop_sp):
        fl.append('original did not reach the end of the site')
    p = _OvP(get, patch, st)
    sp = machine(Sim, p, list(R), 'mp-p')
    install(sp, st.nextreg)
    sp.set_tracer(_Ports(st))
    n0 = len(st.ports)
    speed = st.nr.get(7, 0)
    want = exit_speed(patch, pc, st.code, get, speed)
    try:
        reached = _run(sp, stop, stop_sp, st=st)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], o, 0
    if not reached:
        return fl + ['hook did not reach the end of the site'], o, 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %04X, patched %04X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if st.nr.get(7, 0) != want:
        fl.append('speed not restored: entered at %d, left at %d (want %d)' % (speed, st.nr.get(7, 0), want))
    if st.nr.get(0x50, 255) != 255 or st.nr.get(0x51, 255) != 255:
        fl.append('MMU not restored')
    if po.ports != st.ports[n0:]:
        fl.append('port writes differ %s %s' % (po.ports[:3], st.ports[n0:][:3]))
    del st.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - DEAD <= a < top or _stub_area(a):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X: original %02X, patched %02X' % (a, o.ov.get(a, get(a)), p.ov.get(a, get(a))))
            break
    st.stub = {a: v for a, v in p.ov.items() if _stub_area(a)}
    st.t_orig = so.registers[25] - R[25]
    return fl, o, st.real - st.t_orig


def _loop_over(pc, get, R, fill):
    """The draw starting at a record site run by the original's loop over a buffer of fill bytes -> {address: byte} of
    the buffer bytes it wrote, or None."""
    from .simpool import machine
    o = _Ov(get)
    for a in range(BUF - LINEB, BUF_END + LINEB):
        o.ov[a] = fill
    base = set(o.ov)
    sim = machine(_rw(), o, list(R), 'mp-f')
    sim.set_tracer(_Ports())
    if not _run(sim, LOOP_END[pc], R[12] if pc == PL else R[12] + 2):    # the object loops pop the data pointer
        return None
    return {a: v for a, v in o.ov.items() if a in base}


def _pixels(byts, want):
    out = set()
    for a, v in byts.items():
        off = a - BUF
        y, c = off // LINEB, off % LINEB
        if c >= 32 or not 0 <= y < LINES:
            continue
        for b in range(8):
            if (v >> (7 - b) & 1) == want:
                out.add((c * 8 + b, y))
    return out


def exit_speed(patch, pc, code, get, speed):
    """The CPU speed a hook must leave: the show routine's full copy opens the pace window (28 MHz until the commit), the
    commit closes it (the speed latched when it opened); every other hook the incoming speed."""
    win = code[patch.syms['v_win']]
    if pc == SHOW and not get(SHOWF) & 0x10:
        return 3 if not win else speed
    if pc == COM and win:
        return code[patch.syms['v_wspd']]
    return speed


def figure_pixels(pc, get, R):
    """The data and inside pixels of the draw starting at a record site: the original's loop run over a zeroed buffer
    (mask AND 0, then OR data: the data pixels) and over a filled one (mask OR data: a 0 is a paper pixel inside the
    mask). -> (data, inside) sets of (x, y) on the screen (shown columns and play-area lines only), or None."""
    z = _loop_over(pc, get, R, 0)
    f = _loop_over(pc, get, R, 0xFF)
    if z is None or f is None:
        return None
    data = _pixels(z, 1)
    return data, data | _pixels(f, 0)


def screen_bit(get, x, y):
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3
    return get(a) >> (7 - (x & 7)) & 1


def attr_at(get, x, y):
    return get(hwaddr.ATTR + (y >> 3) * 32 + (x >> 3))


def owned(get, live, counts=None, outline=False):
    """The expected sprite layer: {(x, y): (4-bit pixel, the sequence number of the latest figure owning it)}. Each live
    figure in draw order owns the pixels inside its mask that the original's screen still shows as it drew them (ink
    where its data is 1, paper where 0): a later draw stays in front (Default 3); ink in the cell's ink, paper in its paper."""
    out, kind = {}, {}
    twice = mixed = 0
    figs = [(f[0], 'o', f) for f in live['obj']] + [(f[0], 'p', f) for f in live['pl']]
    ring = 0
    for seq, k, (_, data, inside) in sorted(figs, key=lambda f: f[0]):
        mine = set()
        for (x, y) in inside:
            bit = screen_bit(get, x, y)
            if bit == ((x, y) in data):
                a = attr_at(get, x, y)
                if (x, y) in out:
                    twice += 1
                    mixed += kind[(x, y)] != k
                out[(x, y)] = (nib(a) if bit else nib_paper(a), seq)
                kind[(x, y)] = k
                mine.add((x, y))
        if outline:                 # the option: the owned pixels' 4 neighbours that it does not own, in the cell's paper
            for (x, y) in mine:
                for p in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if p not in mine and 0 <= p[0] < 256 and 0 <= p[1] < LINES:
                        ring += out.get(p, (0, -1))[1] != seq
                        out[p] = (nib_paper(attr_at(get, *p)), seq)
                        kind[p] = k
    if counts is not None:
        counts['pixels owned by two figures or more (draw order checked there)'] += twice
        counts['of those, a player figure and an object (the tables merged)'] += mixed
        counts['outline pixels (paper, option on)'] += ring
    return out


def commit_check(get, st, live, c, fail, syms):
    """The sprite layer against the live figures' owned pixels (shape, colour, the original's screen) and the draw order."""
    probs = []
    top = {}
    lay = st.layer(probs, top)
    for p in probs[:1]:
        fail('commit: ' + p)
    want = owned(get, live, c, outline=bool(st.code[syms['v_outl']]))
    c['layer checks'] += 1
    c['sprite pixels compared'] += len(set(want) | set(lay))
    c['most sprites on show'] = max(c['most sprites on show'], len(st.shown()))
    miss = set(want) - set(lay)
    extra = set(lay) - set(want)
    if miss:
        fail('commit: figure pixels with no sprite pixel', (len(miss), sorted(miss)[:3]))
    if extra:
        fail('commit: sprite pixels where no figure pixel is', (len(extra), sorted(extra)[:3]))
    bad = [(x, y) for (x, y), v in lay.items() if (x, y) in want and v != want[(x, y)][0]]
    if bad:
        fail('commit: sprite colour is not the cell\'s ink or paper', (len(bad), bad[:3]))
    paper = sum(1 for (x, y) in lay if not screen_bit(get, x, y))
    c['sprite paper pixels (solid inside the outline)'] += paper
    tags = st.code[syms['v_sfig']:syms['v_sfig'] + 256]
    order = [(x, y) for (x, y), n in top.items() if (x, y) in want and
             tags[2 * n] | tags[2 * n + 1] << 8 != want[(x, y)][1] & 0xFFFF]
    if order:
        fail('commit: the top sprite is not the latest figure there (draw order)', (len(order), order[:3]))
    cells = {(x >> 3, y >> 3) for (x, y) in lay}
    c['visible: cells checked'] += len(cells)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording (the original); every hook site against the patched code; every commit: commit_check.
    -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = []
    cnt = collections.Counter()
    v = {'frame': 0, 'st': State(patch), 'last_commit': 0, 'live': {'obj': [], 'pl': []}, 'real': 0.0, 'seq': 0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((v['frame'],) + tuple(info))

    def on_frame_end(sim):
        v['frame'] += 1
        if v['st'].shown() and v['frame'] - v['last_commit'] > STALE:
            c['frames with sprites shown and no commit for %d frames' % STALE] += 1
        if progress and v['frame'] % 2000 == 0:
            progress(v['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        get = m.__getitem__
        R = list(sim.registers)
        if pc in INTERIORS:
            cnt[pc] += 1
            return
        kind = SITES[pc][0]
        c[kind] += 1
        st = v['st']
        if collect and sum(1 for x in states if x[0] == pc) < collect and c[kind] % 5 == 1:
            states.append((pc, R, bytes(m[0:65536]), bytes(st.code), bytes(st.code2)))
        elif collect and pc == SHOW and not get(SHOWF) & 0x10 and c['full copies'] % 7 == 3 and \
                sum(1 for x in states if x[0] == pc and not x[2][SHOWF] & 0x10) < collect:
            states.append((pc, R, bytes(m[0:65536]), bytes(st.code), bytes(st.code2)))     # window cases
        if pc == SHOW and not get(SHOWF) & 0x10:
            c['full copies'] += 1
        if pc in (OA, OH, PL):
            v['seq'] += 1                       # the hook's sequence number: every record call
            if pc == PL or get(MODE) == 0:
                px = figure_pixels(pc, get, R)
                if px is None:
                    fail('figure model did not reach the loop end')
                else:
                    v['live']['pl' if pc == PL else 'obj'].append((v['seq'],) + px)
            else:
                c['object draws in other modes (stay ULA)'] += 1
        elif pc == ER:
            v['live']['obj'] = []
        elif pc == PR:
            v['live']['pl'] = []
        pb = st.pbytes
        fl, o, t = event(patch, pc, get, R, st)
        c['real T the hooks add (3.5 MHz), ' + kind] += t
        v['real'] += t
        for k in fl:
            fail('%s: %s' % (kind, k.split(':')[0] if k.startswith(('memory', 'register')) else k), (k,))
        c['pattern bytes uploaded'] += st.pbytes - pb
        if pc == COM:
            v['last_commit'] = v['frame']
            commit_check(o.__getitem__, st, v['live'], c, fail, patch.syms)
        elif pc == SHOW and get(SHOWF) & 0x10:
            c['wipes'] += 1
            if st.shown():
                fail('sprites left shown on the wipe path', (len(st.shown()),))
        if fl:
            nr = st.nr
            v['st'] = State(patch)              # on from a clean state: one fault is not counted at every later check
            v['st'].nr = nr
            q = patch.syms['v_seq']
            v['st'].code[q:q + 2] = (v['seq'] & 0xFFFF).to_bytes(2, 'little')
        c['figures not shown (hook table full or too large)'] = st.code[patch.syms['v_lost']]

    pcs = set(SITES) | set(INTERIORS)
    n, err = RZ.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    if n:
        ex['pace: real time the hooks add, % of the frames replayed (model at 6.5 x for 28 MHz)'] = [
            round(100.0 * v['real'] / (FRAME_T * n), 2)]
    for a in INTERIORS:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---- cases the recording may not reach, the broken builds ------------------------------------------------------------
def _site_run(patch, pc, R, mem, code, speed, shown=False, mem_set=None, code2=None):
    st = State(patch)
    st.code[:] = code
    if code2 is not None:
        st.code2[:] = code2
        k = patch.syms['CACHE'] - patch.syms['page2']
        st.code2[:k] = patch.page2[:k]                  # the patch's own tables (a control's)
    st.code[:patch.syms['code_end']] = patch.page[:patch.syms['code_end']]   # the patch's own code (a control's)
    st.nr[7] = speed
    if shown:
        for k in range(8):
            st.attr[k] = [40, 40, 0, 0xC0 | k >> 1, 0x80 | (k & 1) << 6]
        st.code[patch.syms['v_shown']] = 8
    m = bytearray(mem)
    for a, b in (mem_set or {}).items():
        m[a] = b
    R2 = list(R)
    R2[24] = pc
    fl, o, t = event(patch, pc, m.__getitem__, R2, st)
    return fl, st


def unit_tests(patch, states):
    """Every hook site entered at each CPU speed from captured states (exit speed, same result); the wipe hide from
    captured show states with the wipe flag set and every sprite shown (hooklib.hide_cases)."""
    c = collections.Counter()
    by = collections.defaultdict(list)
    for pc, R, mem, code, code2 in states:
        by[pc].append((R, mem, code, code2))
    for pc, lst in by.items():
        R, mem, code, code2 = lst[0]

        def run(site, clock):
            want = exit_speed(patch, site, code, mem.__getitem__, clock)
            fl, st = _site_run(patch, site, R, mem, code, clock, code2=code2)
            ex = st.nr.get(7, 0)
            for k in fl:
                c['%s at clock %d: %s FAIL!' % (SITES[site][0], clock, k[:60])] += 1
            # the matrix wants the incoming clock back: the window hooks leave the speed exit_speed names instead
            return clock if ex == want else (clock + 1) & 3, (sorted(st.layer().items()), [tuple(a) for a in st.attr])
        k, rows = hooklib.every_site([pc], run)
        c.update(k)
    cases = [(R, mem, code, code2) for pc, R, mem, code, code2 in states if pc == SHOW]

    def run_hide(pc, case, speed):
        R, mem, code, code2 = case
        fl, st = _site_run(patch, pc, R, mem, code, speed, shown=True, mem_set={SHOWF: mem[SHOWF] | 0x10}, code2=code2)
        return fl, st.shown()
    if cases:
        c.update(hooklib.hide_cases(cases, {SHOW: 'wipe'}, run_hide))
    c.update(window_cases(patch, states))
    for pc, var in ((ER, 'v_nobj'), (PR, 'v_npl')):     # the drops, from captured states with figures recorded
        for R, mem, code, code2 in by.get(pc, [])[:2]:
            code = bytearray(code)
            code[patch.syms[var]] = 2
            fl, st = _site_run(patch, pc, R, mem, bytes(code), 0, code2=code2)
            ok = not fl and st.code[patch.syms[var]] == 0
            c['%s drops the recorded figures %s' % (SITES[pc][0], 'ok' if ok else 'FAIL!')] += 1
    return c


class _OvN(_Ov):
    """The patched machine under hooklib.NextModel (its NextRegs map the hook pages): for the window's timing."""
    def __init__(self, get, patch, code, code2):
        _Ov.__init__(self, get, patch.psite)
        self.code, self.code2, self.nr = code, code2, {}

    def __getitem__(self, a):
        if a < 0x2000 and self.nr.get(0x50, 255) == HPAGE:
            return self.code[a]
        if 0x2000 <= a < RAM and self.nr.get(0x51, 255) == CPAGE:   # not-address: slot 1's start
            return self.code2[a - 0x2000]                             # not-address: slot 1's start
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x2000 and self.nr.get(0x50, 255) == HPAGE:
            self.code[a] = v
        elif 0x2000 <= a < RAM and self.nr.get(0x51, 255) == CPAGE:   # not-address: slot 1's start
            self.code2[a - 0x2000] = v                                # not-address: slot 1's start
        else:
            _Ov.__setitem__(self, a, v)


def window_time(patch, R, mem, code, code2, fast=FAST, limit=3000000):
    """The show routine's full copy (its entry to its RET) on the original at 3.5 MHz and on the build under the Next
    model (the window: the copy at 28 MHz, the commit, the wait on the modelled video line). -> (original T, build real
    T at 3.5 MHz), or None."""
    from .simpool import machine
    R = list(R)
    R[24] = SHOW
    stop, sp0 = mem[R[12]] | mem[R[12] + 1] << 8, R[12] + 2
    so = machine(_rw(), _Ov(mem.__getitem__), list(R), 'mp-wo')
    so.set_tracer(_Ports())
    if not _run(so, stop, sp0, limit):
        return None
    t_o = so.registers[25] - R[25]
    m = _OvN(mem.__getitem__, patch, bytearray(code), bytearray(code2))
    sp = machine(_rw(), m, list(R), 'mp-wp')
    nm = hooklib.NextModel(sp, speed=0, fast=fast)
    m.nr = nm.nr
    t0 = nm.now()
    n = 0
    while n == 0 or sp.registers[24] != stop or sp.registers[12] != sp0:
        sp.opcodes[m[sp.registers[24]]]()
        n += 1
        if n > limit:
            return None
    return t_o, nm.now() - t0


def window_cases(patch, states):
    """The pace window from captured show states (full copies): the build's time from the show routine's entry to its RET
    over the original's must lie in WINDOW_TOL (padded to the original's time, at 6.5 x and 8 x for 28 MHz)."""
    c = collections.Counter()
    for pc, R, mem, code, code2 in states:
        if pc != SHOW or mem[SHOWF] & 0x10:
            continue
        code = bytearray(code)
        code[:patch.syms['code_end']] = patch.page[:patch.syms['code_end']]
        code[patch.syms['v_outl']] = patch.page[patch.syms['v_outl']]
        code[patch.syms['v_win']] = 0
        code2 = bytearray(code2)
        k = patch.syms['CACHE'] - patch.syms['page2']
        code2[:k] = patch.page2[:k]
        empty = bytearray(code)                     # the same moment with no live figure: the commit has nothing to do
        empty[patch.syms['v_nobj']] = empty[patch.syms['v_npl']] = 0
        for name, cd, lo, hi in (('figures', code, WINDOW_TOL[0], WINDOW_MAX), ('no figure', empty) + WINDOW_TOL):
            for fast in (FAST, 8.0):
                r = window_time(patch, R, mem, cd, code2, fast)
                if r is None:
                    c['window: the build did not reach the show routine\'s end FAIL!'] += 1
                    continue
                q = r[1] / r[0]
                c['window cases'] += 1
                key = 'window: worst build time over the original\'s, %s (x 1000)' % name
                c[key] = max(c[key], round(1000 * q))
                if not lo <= q <= hi:
                    c['window: build time %.3f of the original\'s, %s (outside %s) FAIL!' % (q, name, (lo, hi))] += 1
    return c


def _broken(patch, sym, new, skip=0):
    q = copy.copy(patch)
    a = patch.syms[sym] + skip
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = page
    return q


def negative_patches(patch):
    no_com = copy.copy(patch)
    no_com.sites = [s for s in patch.sites if s[0] != COM]
    no_com._mk()
    out = patch.syms['out'].to_bytes(2, 'little')
    return [('sprites never committed', no_com),
            ('sprites one pixel right', _broken(patch, 'spr.neg_x', b'\x01\x21\x00')),
            ('colour not the cell\'s', _broken(patch, 'pix.ipn', b'\x58')),
            # the outline option on, but the outline plane never ORed in: the figure merges with the scenery
            ('outline missing', _broken(patch, 'pix.neg', b'\x00')),
            ('holes inside a figure (see-through: data pixels only)', _broken(_broken(patch, 'pos.ins', b'\x7A\x00\x00\x00'), 'build.f', b'\x7E\x00\x00', skip=1)),
            ('erase leaves the objects', _broken(patch, 'do_er.neg', bytes(4))),
            ('hook leaves the CPU at 28 MHz', _broken(patch, 'out', b'\xC9')),
            ('wipe leaves the sprites', _broken(patch, 'do_sh.neg', b'\xC3' + out + b'\x00')),
            # X8 cleared: an object at x 248 or more shows at the left edge; the recording's first such object is
            # drawn at frame 10,387 (B1's 40,000-frame run), so this control runs to XWRAP_SPAN
            ('objects drawn at x of 248 or more wrap to the left', _broken(patch, 'spr.neg_x', b'\xAF\x00\x00', skip=8),
             XWRAP_SPAN),
            # depth: every inside pixel owned, the buffer not asked (the back figure over the front one and the scenery)
            ('depth ignored (back figure in front)', _broken(_broken(patch, 'pos.bb', b'\x3E\xFF', skip=1), 'build.fb', b'\x3E\xFF\x00')),
            # the pace controls (caught by window_cases): no wait, so the game runs fast; the hook work at 3.5 MHz, slow
            ('pace window never waits', _broken(patch, 'wait.neg', b'\x21\x00\x00')),
            ('hook work at 3.5 MHz (pace)', _broken(patch, 'body', b'\x00', skip=20))]


def auto(a, z80, name, out, say):
    from . import z80tonex as zt
    from . import nextboot
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    say('Game      : %s' % name)
    say('Engine    : marsport (the figures as sprites over the unchanged screen, RAM stubs, hook page at slot 0)')
    plain = os.path.join(str(out), name + '.nex')
    zt.convert(str(z80), plain, None, True, quiet=True, keep_printer_buffer=True)          # it brings Sinclair's ROM too (z80tonex.plain_patch)
    _pc, t0, tn = nextboot.tail_of(plain)
    bad = nextboot.check(plain, str(z80), tail=(t0, t0 + tn))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(str(out), name + '_sprites.nex')
    zt.convert(str(z80), spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    _pc, t0, tn = nextboot.tail_of(spr)
    bad2 = nextboot.check(spr, str(z80), patch, tail=(t0, t0 + tn))
    say('Tail      : %d bytes at 0x%04X (below the stack); stubs %d bytes at 0x%04X (scratch.area)' % (tn, t0, len(patch.stubs), STUB))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    say('Colours   : %s' % COLOUR_NOTE)
    # the NXC option (owner, 2026-12-21): the paper outline round each figure, ON by default; the toggle turns it off:
    # the base build with the option byte cleared (docs/NXC_PATCHES.md 1)
    offp = Patch(outline=False)
    offf = os.path.join(str(out), name + '_nooutline.nex')
    zt.convert(str(z80), offf, None, True, quiet=True, patch=offp, keep_printer_buffer=True)
    b0, b1 = open(spr, 'rb').read(), open(offf, 'rb').read()
    ndiff = sum(1 for x, y in zip(b0, b1) if x != y) if len(b0) == len(b1) else -1
    say('Toggle    : "%s" %s  %s  %s' % (OUTLINE_TOGGLE, os.path.basename(offf), md5(offf),
                                         'the base with 1 byte changed (the option byte)' if ndiff == 1 else
                                         'NOT one byte from the base (%d)' % ndiff))
    ok = ok and ndiff == 1
    import json
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=os.path.basename(spr), plain=os.path.basename(plain), colours={},
                       toggles={OUTLINE_TOGGLE: dict(logic=False, what=OUTLINE_WHAT, default=os.path.basename(offf),
                                                     loading=None, colours={})}, other=[]), f, indent=1)
    neg_out = {}
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=3)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['layer checks'] or not c['sprite pixels compared']:
            fails['no figure committed: nothing verified'] = 1
        visiblecheck.report(runchecks.RUN, 'the screen colour cells under every sprite at every commit, read on the '
                            'original after its copy; the build leaves every attribute the original\'s',
                            c['visible: cells checked'], 0, 0,
                            'the figures have no colour of their own: no drawer writes an attribute (the show routine '
                            'copies the buffer\'s attribute rows), so no cell holds a figure colour in the original')
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        oc = verify(offp, r, stop=min(quick or 2000, 2000))[0]     # the toggle's own state: outline off
        fails.update({'outline off: ' + k: v for k, v in oc.items() if k.endswith('!')})
        say('Toggle    : outline off verified over %d frames, %d commits, %d sprite pixels, outline pixels %d' % (
            oc['frames'], oc['commit'], oc['sprite pixels compared'], oc['outline pixels (paper, option on)']))
        negs = negative_patches(patch)
        for neg in negs:
            nm, q = neg[:2]
            span = neg[2] if len(neg) > 2 else min(quick or 2000, 2000)
            if quick and quick < span:              # the unbroken build clean over the control's own frames too
                oc = verify(patch, r, stop=span)[0]
                if any(k.endswith('!') for k in oc):
                    fails['unbroken build fails over the %d frames of control "%s"' % (span, nm)] = 1
            nc = verify(q, r, stop=span)[0]
            if any(k.endswith('!') for k in nc) or any(k.endswith('!') for k in unit_tests(q, states)):
                neg_out[nm] = True
            elif neg_out.get(nm) is not True:
                neg_out[nm] = False
        say('Units     : %d cases%s' % (sum(v for k, v in u.items() if not k.startswith('  ')),
                                         '' if not any(k.endswith('!') for k in u) else ' (failures %s)' % [k for k in u if k.endswith('!')][:3]))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d commits, %d object records, %d player records, %d layer checks, '
            '%d sprite pixels, most sprites %d -> %s' % (
                os.path.basename(str(r)), c['frames'], c['commit'], c['record object'] + c['record object half'],
                c['record player'], c['layer checks'], c['sprite pixels compared'], c['most sprites on show'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k in sorted(c):
            if not k.endswith('!') and k not in ('frames',):
                say('            %s: %s' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    if neg_out:
        runchecks.negatives(runchecks.RUN, neg_out)
        missed = sorted(nm for nm, v in neg_out.items() if v is not True)
        say('Negatives : %d of %d caught%s' % (len(neg_out) - len(missed), len(neg_out),
                                               '; not caught: %s' % ', '.join(missed) if missed else ''))
        ok = ok and not missed
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
