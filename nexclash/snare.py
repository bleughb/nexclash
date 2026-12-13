"""Snare (Holburn Software, 128K) engine 'snare'. Additive module: reachable only through is_snare().
Facts, design and results: games/snare.md.

The game draws every figure with one record-driven plotter (one call site; C = the record's index, the record's fields
are copied to seven bytes first). A hook at the plotter's entry turns the figures that move (three types) into hardware
sprites, one slot per record, 4-bit patterns cached by graphic address, ink = one palette index per type. Every other
type is drawn by the game's own plotter on the ordinary screen. A figure that changes from sprite to screen has its
sprite hidden first; one that changes from screen to sprite has its screen footprint blanked by the game's own plotter.
The skull's dissolve effect reads its picture from the screen, so its entry draws the figure there at the source
position and hides the sprite. The hooks live in free RAM of the game's own pages; the start-up tail keeps its place.

Documented exceptions: the register R is not compared (the game reads it as a random source and for its border
effect, never as a value the hook could change in a way that matters); at the plotter's return the registers AF BC DE HL
IX and the shadow set are dead (the continuation reloads them), so only SP, IY, I, IM and the interrupt flags are
compared there.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr, sitetable
from .detectors import is_snare  # noqa: F401  (the engine's detector lives with the others)

ENGINE = 'snare'
T = sitetable.load(ENGINE)
S = T.site
TAIL_ADDR = S('start.tail')
A_PLOT, A_BEGIN, A_EXIT, A_DISS = S('plotter.entry'), S('local.loop.begin'), S('local.loop.exit'), S('local.dissolve.entry')
FLD, LIST, GFX = S('local.plot.fields'), S('local.record.list'), S('local.gfx.table')
CODE_AT, DATA_AT = S('scratch.area'), S('local.scratch.data')
PRIVATE = (S('local.plot.scratch'), S('local.plot.scratch') + 1, S('local.plot.vector'), S('local.plot.vector') + 1)
SPRITE_TYPES = (0, 2, 4)                        # not-address: the game's figure types that move
NPAT = 128                                      # not-address: sprite slots and cached patterns
LOOP = {A_BEGIN: 3, A_EXIT: 4, A_DISS: 3}       # not-address: bytes the hook replaces at each site
SCREEN_END = hwaddr.SCREEN + 6912
# registers compared at the plotter's return: SP, IY, I, IM, interrupt flags (the rest is dead there; R is excluded)
CMP_PLOT = (10, 11, 12, 13, 14, 24, 26, 27)     # not-address: simulator register indices
CMP = tuple(hooklib.CMP)
WINDOW, WINDOW_LEN = 4000, 400                  # not-address: frames: a differential window every WINDOW, WINDOW_LEN long


def load_profile():
    return enginekit.load_profile(ENGINE)


class PlainPatch:
    """The plain .nex: no hooks."""
    name = 'Snare plain conversion'
    stub_extra = b''
    setup_call = None
    hook_page_data = b''
    extra_banks = {}
    uses_printer_buffer = False
    keep_printer_buffer = True         # the game keeps data in 0x5B00-0x5BFF: the stub restores it after NEXLOAD
    tail_addr = TAIL_ADDR
    sites = []

    def apply(self, snap):
        snap.port1ffd = 4       # with 7FFD bit 4 set, as in play, the ROM is the 48K ROM, as on a 128K Spectrum


class Patch(PlainPatch):
    name = 'Snare 128K: moving figures -> hardware sprites (hooks in free RAM)'

    def __init__(self, prof=None, mutate=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.code = bytearray.fromhex(h['code'])
        self.data = bytearray.fromhex(h['data'])
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        if mutate:
            mutate(self)
        self.sites = []
        self.replays = {}

    def sym(self, name):
        return self.syms[name]

    def filled(self, peek):
        """The hook code with the bytes the three loop sites replace (replayed by the hook) taken from the game's own."""
        code = bytearray(self.code)
        for site, sym in ((A_BEGIN, 're_begin'), (A_EXIT, 're_exit'), (A_DISS, 're_dis')):
            n = LOOP[site]
            old = peek(site, n)
            at = self.syms[sym] - CODE_AT
            code[at:at + n] = old
            self.replays[site] = old
        return code

    def entry(self, pc):
        return self.syms[{A_PLOT: 'h_plot', A_BEGIN: 'h_begin', A_EXIT: 'h_exit', A_DISS: 'h_diss'}[pc]]

    def apply(self, snap):
        if not snap.is128:
            raise ValueError('Snare expects a 128K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        peek = lambda a, n: bytes(ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + n])
        data = self.data
        code = self.filled(peek)
        plot_old = peek(A_PLOT, 4)
        if plot_old[:2] != b'\xDD\x21':
            raise ValueError('unexpected code at the plotter entry (%s)' % plot_old.hex())
        self.sites = [(A_PLOT, plot_old, b'\xC3' + self.syms['h_plot'].to_bytes(2, 'little') + b'\x00')]
        for site, sym in ((A_BEGIN, 'h_begin'), (A_EXIT, 'h_exit'), (A_DISS, 'h_diss')):
            n = LOOP[site]
            self.sites.append((site, self.replays[site], (b'\xC3' + self.syms[sym].to_bytes(2, 'little')
                                                          + b'\x00' * n)[:n]))
        ram[CODE_AT - hwaddr.SCREEN:CODE_AT - hwaddr.SCREEN + len(code)] = code
        ram[DATA_AT - hwaddr.SCREEN:DATA_AT - hwaddr.SCREEN + len(data)] = data
        for a, old, new in self.sites:
            ram[a - hwaddr.SCREEN:a - hwaddr.SCREEN + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])         # not-address: size, mask or offset
        snap.banks[2] = bytes(ram[16384:32768])     # not-address: size, mask or offset
        snap.banks[0] = bytes(ram[32768:49152])     # not-address: size, mask or offset
        snap.port1ffd = 4


# ---- the Next-side state the hooks write --------------------------------------------------------------------------

class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(16384)             # not-address: size, mask or offset
        self.patptr = 0
        self.other = []

    def copy(self):
        q = NextState()
        q.nr = dict(self.nr)
        q.attr = [list(a) for a in self.attr]
        q.pat = bytearray(self.pat)
        q.patptr = self.patptr
        return q

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def out(self, port, val):
        if port == hwaddr.PORT_SPRITE_SLOT:
            self.patptr = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port & 0xFF == 0x5B:
            self.pat[self.patptr & 0x3FFF] = val
            self.patptr += 1
        else:
            self.other.append((port, val))

    def visible(self):
        return [i for i in range(128) if self.attr[i][3] & 0x80]

    def shown(self, i):
        """-> (x, y, rows of (pixel -> palette index)) of sprite i, in screen coordinates, or None."""
        a = self.attr[i]
        if not a[3] & 0x80:
            return None
        base = (a[3] & 0x3F) * 256 + (128 if a[4] & 0x40 else 0)
        px = {}
        for j in range(16):
            for k in range(16):
                b = self.pat[base + j * 8 + k // 2]
                v = (b >> 4) if k % 2 == 0 else (b & 15)
                if v:
                    px[(k, j)] = v
        return (a[0] + (a[2] & 1) * 256 - 32, a[1] + (a[4] & 1) * 256 - 32, px)


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def _machine(Sim, mem, regs, ns, slot):
    from .simpool import machine
    from . import z80n
    sim = machine(Sim, mem, regs, slot, copy=True)

    class Tr:
        def read_port(self, regs_, port):
            return 0xFF

        def write_port(self, regs_, port, value, *x):
            ns.out(port, value)
    sim.set_tracer(Tr())
    z80n.install(sim, ns.nextreg)
    return sim


def _run(sim, stop, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---- what the game's graphic is -----------------------------------------------------------------------------------

def graphic_of(mem):
    """The 33-byte graphic the plotter would draw for the fields in memory: -> (address, bytes) or None (ROM pointer)."""
    t, f, an = mem[FLD + 4], mem[FLD + 5], mem[FLD + 6]
    p = GFX + t * 8 + f * 2
    g = mem[p] | mem[p + 1] << 8
    if not g:
        return None
    g += 33 * an
    return g, bytes(mem[g:g + 33])


def figure_xy(mem):
    return mem[FLD + 1] * 8 + 2 * mem[FLD + 3], mem[FLD] * 8 + 2 * mem[FLD + 2]


def expect_sprite(mem):
    """-> None when the fields' figure is not a sprite type, else (x, y, {pixel: colour index} or {} when blank)."""
    t = mem[FLD + 4]
    if t not in SPRITE_TYPES:
        return None
    g = graphic_of(mem)
    x, y = figure_xy(mem)
    px = {}
    if g:
        col = SPRITE_TYPES.index(t) + 1
        for j in range(16):
            for k in range(16):
                if g[1][1 + j * 2 + k // 8] >> (7 - k % 8) & 1:
                    px[(k, j)] = col
    return x, y, px


# ---- one event: the original and the hook from one state ----------------------------------------------------------

def _exit_of(patch, pc, mem, R):
    if pc == A_PLOT:
        return mem[R[12]] | mem[R[12] + 1] << 8
    return pc + LOOP[pc]


def event(patch, pc, mem, R, ns, Sim, hook_mem, st):
    """Original and hook from the same state (mem = the game's memory; hook_mem = the same with the hook area and
    screen as the hook's own history left them). -> (failures, the hook's memory after, original memory after, ns)."""
    fails = []
    idx = R[3]
    stop = _exit_of(patch, pc, mem, R)
    so = _machine(Sim, mem, list(R), NextState(), 'o')
    so.registers[24] = pc
    if not _run(so, stop, 3000):
        fails.append('original did not reach its exit')
    o_after = bytearray(so.memory)
    pre = expect_sprite(mem) if pc == A_PLOT and idx < NPAT else None
    if pc == A_PLOT and idx >= NPAT and mem[FLD + 4] in SPRITE_TYPES:
        st['mover beyond the sprite slots (screen)'] += 1
    ns2 = ns.copy()
    sp = _machine(Sim, hook_mem, list(R), ns2, 'p')
    sp.registers[24] = patch.entry(pc)
    if not _run(sp, stop):
        fails.append('hook did not reach its exit')
    p_after = bytearray(sp.memory)
    if pc == A_PLOT:
        st['hook T'] += sp.registers[25] - R[25]
        st['original T'] += so.registers[25] - R[25]
    if pc == A_PLOT:
        bad = [k for k in CMP_PLOT if so.registers[k] != sp.registers[k]]
    else:
        bad = [k for k in CMP if k != 24 and so.registers[k] != sp.registers[k]]
    if bad:
        fails.append(('registers', bad[:6]))
    low = sp.registers[12]
    own = (CODE_AT, CODE_AT + len(patch.code), DATA_AT, DATA_AT + len(patch.data))
    diff = [a for a in _diff(o_after, p_after) if not (low - 64 <= a < low) and not (own[0] <= a < own[1])
            and not (own[2] <= a < own[3])]
    if pc == A_PLOT:
        rest = [a for a in diff if not hwaddr.SCREEN <= a < SCREEN_END]
        rest = [a for a in rest if a not in PRIVATE]      # the plotter's own scratch: not read outside it
        if rest:
            fails.append(('memory', rest[0], o_after[rest[0]], p_after[rest[0]]))
        if pre is not None:
            st['sprite events'] += 1
            sh = ns2.shown(idx)
            if pre[2] and (sh is None or (sh[0], sh[1]) != pre[:2] or sh[2] != pre[2]):
                fails.append(('sprite differs', idx, None if sh is None else sh[:2], pre[:2]))
            if not pre[2] and sh is not None:
                fails.append(('blank figure still shown', idx))
        else:
            st['screen events'] += 1
            wrote = [a for a in range(hwaddr.SCREEN, SCREEN_END) if o_after[a] != mem[a] or p_after[a] != hook_mem[a]]
            wrote = [a for a in wrote if mem[a] == hook_mem[a] and o_after[a] != p_after[a]]
            if wrote:
                fails.append(('screen differs for a screen figure', wrote[0]))
            if idx < NPAT and ns2.shown(idx) is not None:
                fails.append(('sprite left shown under a screen figure', idx))
    else:
        diff = [a for a in diff if not hwaddr.SCREEN <= a < SCREEN_END and a not in PRIVATE]
        if diff:
            fails.append(('memory', diff[0], o_after[diff[0]], p_after[diff[0]]))
        if pc == A_DISS:
            ix = R[8] << 8 | R[9]
            i = (ix - LIST) // 16
            want = draw_on(Sim, mem, R, i, dissolve_fields(mem, R, hook_mem[patch.syms['look'] + i] if i < NPAT else 0), hook_mem)
            got = {a: p_after[a] for a in range(hwaddr.SCREEN, SCREEN_END) if p_after[a] != hook_mem[a]}
            if i < NPAT and mem[ix + 5] in SPRITE_TYPES:
                st['dissolve figures'] += 1
                if not want or any(got.get(a) != v for a, v in want.items()) or any(a not in want for a in got):
                    fails.append(('the skull is not drawn on the screen at its source', i))
                if ns2.shown(i) is not None or p_after[patch.syms['state'] + i] != 2:
                    fails.append(('the skull sprite is still shown', i))
        if pc == A_BEGIN:
            if ns2.nr.get(0x15) != 1 or ns2.visible():
                fails.append('loop begin: sprites not on and clear')
        if pc == A_EXIT:
            if ns2.nr.get(0x15) != 0 or ns2.visible():
                fails.append('loop exit: sprites not off and clear')
    return fails, p_after, o_after, ns2


def seed(patch, Sim, hm, ns, R, drawn):
    """A window that starts mid-level: the hook's state for the figures the game had drawn by then, as its own plots
    left it (a sprite shown for each sprite figure; a figure that left through the dissolve is marked as on the screen)."""
    for idx, (x, y, f) in sorted(drawn.items()):
        if f is None:
            hm[patch.syms['state'] + idx] = 2
            continue
        saved = bytes(hm[FLD:FLD + 7])
        hm[FLD:FLD + 7] = f
        regs = list(R)
        regs[3] = idx
        regs[12] = (R[12] - 2) & 0xFFFF
        hm[regs[12]] = 0
        hm[regs[12] + 1] = 0
        sp = _machine(Sim, hm, regs, ns, 'p')
        sp.registers[24] = patch.entry(A_PLOT)
        _run(sp, 0)
        hm[:] = sp.memory
        hm[FLD:FLD + 7] = saved


def dissolve_fields(mem, R, look):
    """The seven plotter fields the skull's effect draws at its source position: DE = y:x, IX = the record, look = the
    frame * 8 + anim the hook last drew for it (the picture on the game's own screen is that one, not the record's now)."""
    ix = R[8] << 8 | R[9]
    d, e = R[4], R[5]
    return [d >> 3, e >> 3, (d & 7) >> 1, (e & 7) >> 1, mem[ix + 5], look >> 3 & 3, look & 7]


def find_look(Sim, mem, R, i):
    """frame * 8 + anim whose picture the game's plotter would leave exactly as the screen shows at the source (the
    figure was shown as a sprite before the window began, so the hook's own record of it is missing); the record's
    own values when nothing matches."""
    ix = R[8] << 8 | R[9]
    f0 = dissolve_fields(mem, R, mem[ix + 6] << 3 | mem[ix + 7])
    x, y = f0[1] * 8 + 2 * f0[3], f0[0] * 8 + 2 * f0[2]

    def image(m):
        out = []
        for yy in range(y, min(y + 16, 192)):
            row = hwaddr.SCREEN + ((yy & 7) << 8) + (((yy >> 3) & 7) << 5) + ((yy >> 6) << 11)
            out.append(bytes(m[row + x // 8:row + (x + 15) // 8 + 1]))
        return out
    target = image(mem)
    base = bytearray(mem)
    base[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE] = bytes(hwaddr.SCREEN_SIZE)
    for fr in range(4):
        for an in range(8):
            w = draw_on(Sim, mem, R, i, f0[:5] + [fr, an], base)
            m2 = bytearray(base)
            for k, v in w.items():
                m2[k] = v
            if image(m2) == target:
                return fr << 3 | an
    return mem[ix + 6] << 3 | mem[ix + 7]


def clear_box(mem, x, y):
    """A shown sprite leaves nothing on the screen: zero the pixels of its 16 x 16 box."""
    for yy in range(y, min(y + 16, 192)):
        row = hwaddr.SCREEN + ((yy & 7) << 8) + (((yy >> 3) & 7) << 5) + ((yy >> 6) << 11)
        for cx in range(x // 8, (x + 15) // 8 + 1):
            if cx < 32:
                mem[row + cx] = 0


def draw_on(Sim, mem, R, idx, fields, base=None):
    """The game's own plotter on a copy of mem with the fields set -> {screen address: byte} it wrote."""
    m = bytearray(mem)
    if base is not None:
        m[hwaddr.SCREEN:SCREEN_END] = base[hwaddr.SCREEN:SCREEN_END]
    pre = bytes(m)
    m[FLD:FLD + 7] = bytes(fields)
    regs = list(R)
    regs[3] = idx
    regs[12] = (R[12] - 2) & 0xFFFF
    m[regs[12]] = 0
    m[regs[12] + 1] = 0
    sim = _machine(Sim, m, regs, NextState(), 'c')
    sim.registers[24] = A_PLOT
    _run(sim, 0)
    return {a: sim.memory[a] for a in range(hwaddr.SCREEN, SCREEN_END) if sim.memory[a] != pre[a]}


def _diff(a, b):
    return [i for i in range(len(a)) if a[i] != b[i]] if a != b else []


# ---- the replay ---------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, shot=None):
    """Replay the original; inside each window, at every hook site run original and hook from the same state and
    compare; the hook's own memory (its area, the screen as the sprites leave it) carries over from event to event.
    -> (Counter, examples[, states])."""
    from . import rzx as RZ
    c = collections.Counter()
    ex = collections.defaultdict(list)
    Sim = _rw()
    st = c
    areas = list(range(CODE_AT, CODE_AT + len(patch.code))) + list(range(DATA_AT, DATA_AT + len(patch.data)))
    box = {'area0': None, 'base': 0, 'frame': 0, 'hm': None, 'ns': NextState(), 'last': None, 'ps': None, 'sp': None}
    states = []
    drawn = {}
    pcs = {A_PLOT, A_BEGIN, A_EXIT, A_DISS}
    patched = set()
    for a, old, new in patch.sites:
        patched.update(range(a + 1, a + len(new)))

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((box['frame'],) + tuple(info))

    def in_window(f):
        return (f - box['base']) % WINDOW < WINDOW_LEN       # from each level's start, so every level is covered

    def near(mem, x, y):
        """Records whose 16 x 16 footprint touches the byte: (index, type, x, y, shown by the hook)."""
        out = []
        for i in range(152):
            r = LIST + 16 * i
            if mem[r] == 0xFF:
                break
            fx, fy = mem[r + 2] * 8 + 2 * mem[r + 4], mem[r + 1] * 8 + 2 * mem[r + 3]
            if fx - 8 < x + 8 and x < fx + 16 and fy - 8 < y + 1 and y < fy + 16:
                out.append((i, mem[r + 5], fx, fy, i < NPAT and box['ns'].shown(i) is not None))
        return out[:6]

    def screen_check(mem, ps):
        """The screen the hook leaves, outside the sprites' boxes, equals the game's own."""
        s0 = hwaddr.SCREEN
        if bytes(mem[s0:SCREEN_END]) == bytes(ps[s0:SCREEN_END]):
            return
        boxes = []
        for i in box['ns'].visible():
            sh = box['ns'].shown(i)
            boxes.append((sh[0], sh[1]))
        bad = 0
        first = None
        for a in _diff(mem[s0:SCREEN_END], ps[s0:SCREEN_END]):
            if a < hwaddr.SCREEN_SIZE:
                y = (a >> 8 & 7) | (a >> 5 & 7) << 3 | (a >> 11 & 3) << 6
                x = (a & 31) * 8
                h = 1
            else:
                y = (a - hwaddr.SCREEN_SIZE) // 32 * 8
                x = (a & 31) * 8
                h = 8
            if not any(bx - 8 < x + 8 and x < bx + 24 and by - 8 < y + h and y < by + 24 for bx, by in boxes):
                if h == 8:
                    c['attribute cells the original painted outside a sprite (colour residue)'] += 1
                    continue
                bad += 1
                first = first or (hex(s0 + a), x, y, boxes[:3], near(mem, x, y), mem[s0 + a], ps[s0 + a])
        c['screen checks'] += 1
        if bad:
            fail('screen differs outside the sprites', (bad, first))

    def on_pc(pc, sim):
        R, M = sim.registers, sim.memory
        if pc in patched:
            c['jump into a patched instruction!'] += 1
            return
        if pc == A_PLOT:
            c['plots'] += 1
            if R[3] < NPAT:                  # where the game's own screen last had each sprite figure drawn
                if M[FLD + 4] in SPRITE_TYPES:
                    drawn[R[3]] = (M[FLD + 1] * 8 + 2 * M[FLD + 3], M[FLD] * 8 + 2 * M[FLD + 2], bytes(M[FLD + k] for k in range(7)))
                else:
                    drawn.pop(R[3], None)
        if pc in (A_BEGIN, A_EXIT):
            drawn.clear()
        if pc == A_DISS:                     # the effect leaves the figure's picture on the screen at the record's position
            ix = R[8] << 8 | R[9]
            i = (ix - LIST) // 16
            if i < NPAT and M[ix + 5] in SPRITE_TYPES:
                drawn[i] = (M[ix + 2] * 8 + 2 * M[ix + 4], M[ix + 1] * 8 + 2 * M[ix + 3], None)
        if pc == A_BEGIN:
            box['base'] = box['frame']
        if not (in_window(box['frame']) or pc in (A_BEGIN, A_DISS)):
            if pc == A_EXIT:
                box['hm'] = None
            return
        mem = bytearray(M)
        if box['hm'] is None or pc == A_BEGIN:
            box['hm'] = bytearray(mem)
            box['hm'][CODE_AT:CODE_AT + len(patch.code)] = patch.filled(lambda a, n: bytes(mem[a:a + n]))
            box['hm'][DATA_AT:DATA_AT + len(patch.data)] = patch.data
            box['ns'] = NextState()
            box['ps'] = bytearray(mem)
            for x, y, _ in drawn.values():   # a window that starts mid-level: the sprites never drew these on the hook's screen
                clear_box(box['ps'], x, y)
            seed(patch, Sim, box['hm'], box['ns'], list(R), drawn)
        hm = box['hm']
        # the game's own writes since the last event reach the hook's memory (everything but its area and the screen
        # its sprites replaced): the hook's image of the game is the original's with the hook area from its own run
        keep = bytes(hm[CODE_AT:CODE_AT + len(patch.code)]), bytes(hm[DATA_AT:DATA_AT + len(patch.data)])
        ps = box['ps']
        last = box['last']
        if last is not None:
            for a in _diff(last[hwaddr.SCREEN:SCREEN_END], mem[hwaddr.SCREEN:SCREEN_END]):
                ps[hwaddr.SCREEN + a] = mem[hwaddr.SCREEN + a]      # the game's non-plot screen writes
        hm[:] = mem
        hm[hwaddr.SCREEN:SCREEN_END] = ps[hwaddr.SCREEN:SCREEN_END]
        hm[CODE_AT:CODE_AT + len(patch.code)] = keep[0]
        hm[DATA_AT:DATA_AT + len(patch.data)] = keep[1]
        kind = {A_PLOT: 'plot', A_BEGIN: 'begin', A_EXIT: 'exit', A_DISS: 'dissolve'}[pc]
        c[kind] += 1
        if pc == A_DISS:
            i = ((R[8] << 8 | R[9]) - LIST) // 16
            if i < NPAT and mem[(R[8] << 8 | R[9]) + 5] in SPRITE_TYPES:       # the figure is a shown sprite by now
                if hm[patch.syms['state'] + i] != 1:       # shown before the window began: the hook's record of it is missing
                    hm[patch.syms['state'] + i] = 1
                    hm[patch.syms['look'] + i] = find_look(Sim, mem, R, i)
                box['ns'].attr[i] = [0, 0, 0, 0xC0, 0x80]
                fl = dissolve_fields(mem, R, hm[patch.syms['look'] + i])
                clear_box(hm, fl[1] * 8 + 2 * fl[3], fl[0] * 8 + 2 * fl[2])
        if collect and len(states) < collect and c[kind] in (1, 500) or (collect and pc == A_DISS):
            states.append((kind, pc, list(R), bytearray(mem), bytearray(hm), box['ns'].copy()))
        f, p_after, o_after, ns2 = event(patch, pc, mem, R, box['ns'], Sim, hm, st)
        for x in f:
            fail(kind, (x,))
        box['hm'] = p_after
        box['ns'] = ns2
        box['last'] = o_after
        ps2 = bytearray(ps)
        ps2[hwaddr.SCREEN:SCREEN_END] = p_after[hwaddr.SCREEN:SCREEN_END]
        box['ps'] = ps2
        if pc == A_PLOT:
            screen_check(o_after, ps2)
        c['most sprites'] = max(c['most sprites'], len(ns2.visible()))
        if pc == A_EXIT or (pc == A_DISS and not in_window(box['frame'])):
            box['hm'] = None            # a dissolve outside a window stands alone: nothing of it may carry to a later window
            box['last'] = None

    def on_frame(sim):
        box['frame'] += 1
        if box['frame'] % 16 == 0:                  # the survey found the hook's areas untouched: they stay as at the start
            now = bytes(sim.memory[a] for a in areas)
            if box['area0'] is None:
                box['area0'] = now
            c['area checks'] += 1
            if now != box['area0']:
                fail('the game wrote the hook area')
        c['frames'] = box['frame']
        if (box['frame'] - box['base']) % WINDOW == WINDOW_LEN and box['hm'] is not None:
            box['hm'] = None
            box['last'] = None
        if progress and box['frame'] % 2000 == 0:
            progress(box['frame'])

    n, err = RZ.trace(rzx_path, pcs, on_pc, stop, on_frame_end=on_frame)
    if err:
        fail('replay desync', (err[:80],))
    c['hook T per plot'] = int(c['hook T'] / max(1, c['plot']))
    c['original T per plot'] = int(c['original T'] / max(1, c['plot']))
    return (c, ex, states) if collect else (c, ex)


# ---- unit cases and negative controls -----------------------------------------------------------------------------

def _case(patch, Sim, state, setfields=None, idx=None, shown=None):
    kind, pc, R, mem, hm, ns = state
    mem = bytearray(mem)
    hm = bytearray(hm)
    R = list(R)
    if setfields:
        for k, v in enumerate(setfields):
            mem[FLD + k] = v
            hm[FLD + k] = v
    if idx is not None:
        R[3] = idx
    hm[CODE_AT:CODE_AT + len(patch.code)] = patch.filled(lambda a, n: bytes(mem[a:a + n]))
    return event(patch, pc, mem, R, ns, Sim, hm, collections.Counter())[0]


def unit_tests(patch, states, neg=None):
    out = collections.Counter()
    Sim = _rw()
    plots = [s for s in states if s[0] == 'plot']
    if not plots:
        out['unit cases: none!'] += 1
        return out
    base = plots[0]
    kinds = {s[0] for s in states}
    for kind in ('begin', 'exit', 'dissolve'):
        if kind in kinds:
            s = [x for x in states if x[0] == kind][0]
            f = event(patch, s[1], s[3], s[2], s[5], Sim, s[4], collections.Counter())[0]
            out['kind %s' % kind] += 1
            if f:
                out['kind %s!' % kind] += 1
    # synthetic fields: every sprite type, the corners of the play area, blank and animated graphics
    n = 0
    for t in SPRITE_TYPES:
        for fr in (0, 1, 3):
            for an in (0, 1, 7):
                for col, row, xs, ys in ((0, 0, 0, 0), (29, 21, 3, 3), (15, 11, 1, 2)):
                    f = _case(patch, Sim, base, [row, col, ys, xs, t, fr, an], idx=5)
                    n += 1
                    if f:
                        out['fields!'] += 1
                        out['  fields %s: %s' % ((t, fr, an, col, row), str(f)[:100])] += 1
    out['fields cases'] = n
    for t in (1, 3, 8, 12):                         # screen types: the game's own plotter, bit for bit
        f = _case(patch, Sim, base, [3, 4, 1, 1, t, 0, 0], idx=5)
        out['screen type cases'] += 1
        if f:
            out['screen type!'] += 1
    if neg is not None:
        for name, mut in neg.items():
            bad = Patch(mutate=mut)
            bad.sites = patch.sites
            n_f = 0
            for s in plots[:1]:
                for t in SPRITE_TYPES:
                    n_f += len(_case(bad, Sim, s, [5, 6, 1, 1, t, 0, 0], idx=5))
            out['negative %s: %s' % (name, 'detected' if n_f else 'MISSED')] += 1
    return out


def _find(code, pattern, nth=0):
    i = -1
    for _ in range(nth + 1):
        i = bytes(code).index(pattern, i + 1)
    return i


def negative_patches(patch):
    """Broken copies of the hook code: a sprite x written to the y register; a wrong palette index; the 9th x bit lost."""
    def x_to_y(p):
        i = _find(p.code, bytes([0xED, 0x92, 0x35]))
        p.code[i + 2] = 0x36

    def colour(p):
        t = p.syms['tcol'] - CODE_AT
        p.code[t] = 3

    def attr_visible(p):
        i = _find(p.code, bytes([0xED, 0x92, 0x38]))
        p.code[i + 2] = 0x3A
    return {'x written to y': x_to_y, 'wrong palette index': colour, 'visible bit never set': attr_visible}


def negative_real(patch, rzx_path, stop=2000):
    """The same broken copies over the real recording's first frames: (name, failure count)."""
    out = []
    for name, mut in negative_patches(patch).items():
        bad = Patch(mutate=mut)
        bad.sites = patch.sites
        bad.syms = dict(patch.syms)
        cc, ex = verify(bad, rzx_path, stop=stop)
        out.append((name, sum(v for k, v in cc.items() if k.endswith('!'))))
    return out


def boot_check(nex, z80, patch=None):
    """Boot the .nex through the tail's restore, with and without NEXLOAD: every register and every RAM byte is the
    snapshot's own (patched sites included) except the start-up tail's own bytes, which stay below the game's SP."""
    from . import z80tonex as zt, nextboot
    bad = []
    s = zt.Z80Snapshot(z80)
    p = copy.deepcopy(patch)
    p.apply(s)
    ram = s.banks[5] + s.banks[2] + s.banks[0]
    tail_end = TAIL_ADDR + len(zt.build_tail(s, TAIL_ADDR, None, False)[0])
    for nexload in (False, True):
        try:
            st = nextboot.boot(nex, s.pc, nexload=nexload, sysrom=nextboot.system_rom3()[0])
        except (ValueError, RuntimeError) as e:
            bad.append((nexload, 'boot never reached the game start', str(e)[:100]))
            continue
        R, mem = st['R'], st['mem']
        w = lambda h, lo: R[h] * 256 + R[lo]
        got = {'BC': w(2, 3), 'DE': w(4, 5), 'HL': w(6, 7), 'AF': w(0, 1), 'IX': w(8, 9), 'IY': w(10, 11), 'SP': R[12]}
        exp = {'BC': s.bc, 'DE': s.de, 'HL': s.hl, 'AF': s.a * 256 + s.f, 'IX': s.ix, 'IY': s.iy, 'SP': s.sp}
        bad += [(nexload, 'register', k, got[k], exp[k]) for k in exp if got[k] != exp[k]]
        diffs = [a for a in range(hwaddr.SCREEN, 0x10000) if mem[a] != ram[a - hwaddr.SCREEN] and not TAIL_ADDR <= a < tail_end]
        if diffs:
            bad.append((nexload, 'RAM differs', len(diffs), ['%04X' % a for a in diffs[:6]]))
    return bad


def auto(a, z80, name, out, say):
    from . import runchecks, z80tonex as zt
    say('Game      : %s' % name)
    say('Engine    : %s (moving figures -> sprites; everything else stays on the ULA)' % ENGINE)
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch()
    zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, patch=pp)
    bad = boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch)
    bad2 = boot_check(spr, z80, patch)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    ok = not bad and not bad2
    states = []
    outcomes = {}
    for r in list(a.rzx or []):
        cc, ex, st = verify(patch, r, stop=getattr(a, 'quick', None), collect=8)
        states += st
        fails = {k: v for k, v in cc.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames; plots %d (sprite %d, screen %d), begin %d, exit %d, dissolve %d; screen checks %d; '
            'most sprites %d; hook %d T per plot against %d -> %s' % (
                os.path.basename(r), cc['frames'], cc['plot'], cc['sprite events'], cc['screen events'], cc['begin'],
                cc['exit'], cc['dissolve'], cc['screen checks'], cc['most sprites'], cc['hook T per plot'],
                cc['original T per plot'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:200]))
    if states:
        u = unit_tests(patch, states, negative_patches(patch))
        uf = {k: v for k, v in u.items() if k.endswith('!')}
        ok = ok and not uf
        say('Unit      : %s -> %s' % (', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith(('negative', '  '))),
                                     'PASS' if not uf else 'FAIL %s' % uf))
        nn = {k: v for k, v in u.items() if k.startswith('negative')}
        say('Negative  : %d of %d detected  %s' % (sum(1 for k in nn if k.endswith('detected')), len(nn),
                                                   [k for k in nn if not k.endswith('detected')]))
        ok = ok and all(k.endswith('detected') for k in nn)
        outcomes = {k.replace('negative ', '').replace(': detected', ''): k.endswith('detected') for k in nn}
    if a.rzx:
        nr = negative_real(patch, list(a.rzx)[0], stop=min(getattr(a, 'quick', None) or 2000, 2000))
        miss = [n for n, k in nr if not k]
        ok = ok and not miss
        for n, k in nr:
            outcomes['real recording: %s' % n] = bool(k)
        say('Negative  : %s  real recording, %d of %d detected %s' % (os.path.basename(list(a.rzx)[0]), len(nr) - len(miss), len(nr), miss))
    if a.rzx and states:
        runchecks.negatives(runchecks.RUN, outcomes)
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
