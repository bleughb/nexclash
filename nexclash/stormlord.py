"""Stormlord (Hewson Consultants, 1989, 48K) - engine 'stormlord': every object the play-area redraw plots becomes
hardware sprites; the ULA keeps the scenery, panel and text. Facts and decisions: games/stormlord.md; hooks:
asm/stormlord_hooks.asm (the design is in its header).

The redraw 0x8CDA draws the play area row by row each update and plots the objects through one dispatch (0x9792 CALL
nnnn, the operand loaded from the table at 0x97A1 by type). The table points at the hooks: each makes the object's
sprites from the graphic the original would plot, then runs the original plotter with D = 0xF0 (its lines go to the
ROM, its other effects stay). The three CALL 0x8CDA wrap the redraw: at its end the sprites of this redraw are shown
and the last ones hidden (two halves of 64 slots). The screen and play-area clears hide all sprites.
"""
import collections
import os

from . import enginekit

RECORD = 'stormlord'
ROM_ORG = 0x386E
ALT_PAGE = 24                   # the alt ROM image's source page (bank 12)
STATE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, at slot 3 inside the hooks
TAIL_ADDR = 0x5E00              # the start-up tail: a buffer the game writes before it reads, from the tape start
                                # (0x5B00-0x6737) and in the four-level recording (0x5E00-0x67FF) (scan, games/stormlord.md)
DISPATCH, RET_PLOT, OPERAND = 0x9792, 0x9795, 0x9793
TABLE = 0x97A1
PLOTTERS = (0xDA90, 0xDB68, 0xDBB0)
TAB1, TAB2 = 0x7000, 0x7400
V_P, V_N, V_OLDN, V_DROP = 0x7E01, 0x7E02, 0x7E03, 0x7E09
_HERE = os.path.dirname(os.path.abspath(__file__))

SITES = {   # addr: (original, new opcode or None for data, hook symbol(s), kind)
    0x97A1: ('90da68dbb0db', None, ('e_t0', 'e_t1', 'e_t2'), 'table'),
    0x882F: ('cdda8c', 0xCD, 'e_d1', 'draw'),
    0xF0E7: ('cdda8c', 0xCD, 'e_d2', 'draw'),
    0x71AC: ('cdda8c', 0xCD, 'e_d3', 'draw'),
    0x70EA: ('21ff5a', 0xC3, 'e_cls', 'clear'),
    0xC705: ('210058', 0xC3, 'e_clp', 'play-area clear'),
}
RESUME = {0x882F: (0x8832, 'c_d1'), 0xF0E7: (0xF0EA, 'c_d2'), 0x71AC: (0x71AF, 'c_d3'),
          0x70EA: (0x70ED, None), 0xC705: (0xC708, None)}
CLIP_D = 0xDB44                 # the clipped plot's LD DE,nn operand high byte: D, stored at 0xDB2A and read at 0xDB42
                                # by the same call (the only reader), so the patched D (0xF0) there is dead
INTERIORS = tuple(a + k for a, s in SITES.items() if s[1] is not None for k in (1, 2))
# registers dead at the plot's return to 0x9795 (LD HL,0xFF49; INC (HL); POP DE) and AF' (games/stormlord.md "AF'"):
# D (4), H (6), L (7), A' (16), F' (17); R (15): the game has no LD A,R
CMP_PLOT = [i for i in list(range(0, 24)) + [26, 27] if i not in (4, 6, 7, 15, 16, 17)]
CMP = [i for i in list(range(0, 24)) + [26, 27] if i != 15]
CMP_DRAW = [i for i in CMP if i not in (6, 7)]          # H, L: loaded at the resume point (0x8832, 0xF0EA, 0x71B3)


def load_profile():
    return enginekit.load_profile(RECORD)


def is_stormlord(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


def tables():
    """TAB1, TAB2 as the setup writes them: byte -> 4 pattern bytes (2 pixels each, left in the high nibble)."""
    t1, t2 = bytearray(), bytearray()
    for b in range(256):
        for k in range(4):
            hi, lo = b >> (7 - 2 * k) & 1, b >> (6 - 2 * k) & 1
            t1.append(hi << 4 | lo)
            t2.append((1 if hi else 2) << 4 | (1 if lo else 2))
    return bytes(t1), bytes(t2)


class StormlordPatch:
    name = 'Stormlord objects -> hardware sprites (altrom + state page, the plotters run off screen)'

    def __init__(self, prof=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = 0xD000
        self.hook_page_data = self.page_code
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        if 0x6000 + len(self.page_code) > TAB1:
            raise ValueError('state page code reaches the tables')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:0x4000])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []
        for a, (old, op, sym, kind) in SITES.items():
            if op is None:
                new = b''.join(self.syms[s].to_bytes(2, 'little') for s in sym)
            else:
                new = bytes([op]) + self.syms[sym].to_bytes(2, 'little')
            self.sites.append((a, bytes.fromhex(old), new))
        self.hookmap = {p: self.syms['e_t%d' % k] for k, p in enumerate(PLOTTERS)}
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Stormlord patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        op = ram[OPERAND - 0x4000] | ram[OPERAND + 1 - 0x4000] << 8      # a snapshot taken mid-game: the operand
        if op in self.hookmap:                                            # the game loaded from the table
            ram[OPERAND - 0x4000:OPERAND - 0x4000 + 2] = self.hookmap[op].to_bytes(2, 'little')
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        self.extra_banks = {12: self.page + bytes(8192)}


def state_page(patch):
    """The state page as the setup leaves it: code, tables, zero variables."""
    p = bytearray(8192)
    p[:len(patch.page_code)] = patch.page_code
    t1, t2 = tables()
    p[TAB1 - 0x6000:TAB1 - 0x6000 + 1024] = t1
    p[TAB2 - 0x6000:TAB2 - 0x6000 + 1024] = t2
    return p


# ---------------------------------------------------------------------------------------------
# machines
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below 0x4000 (the ROM) are dropped."""

    def __init__(self, get, blank=False):
        self.get, self.ov, self.blank, self.romw = get, {}, blank, 0

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        if self.blank and 0x4000 <= a < 0x5800:
            return 0
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched, the state page at 0x6000 when NR 0x53 = 21."""

    def __init__(self, get, alt, psite, nm, state):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.nm, self.state = alt, psite, nm, state
        self.statew = 0

    def __getitem__(self, a):
        if a < 0x4000:
            return self.alt[a]
        if 0x6000 <= a < 0x8000 and self.nm.nr.get(0x53) == STATE:
            return self.state[a - 0x6000]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:
            self.romw += 1
        elif 0x6000 <= a < 0x8000 and self.nm.nr.get(0x53) == STATE:
            self.state[a - 0x6000] = v
            self.statew += 1
        else:
            self.ov[a] = v


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page
    return alt


def _nm(speed=0):
    """A Next model (hooklib.NextModel) not yet bound to a simulator."""
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    nm = NextModel(Simulator(bytearray(65536), {}), speed=speed)
    nm.nr[0x53] = 11
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[T]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


class _NoPorts:
    def __init__(self):
        self.ports = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port, value))


def _dead(a, top):
    """a is dead stack: within 64 bytes below the live SP (the game's stack starts at 0x0000: modulo 64K)."""
    return 0 < (top - a) & 0xFFFF <= 64


def _run(sim, stop, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


# ---------------------------------------------------------------------------------------------
# truth: what the original plot draws, and what the sprites show
# ---------------------------------------------------------------------------------------------

def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def plot_truth(ov, solid):
    """{(x, y): 1 ink / 2 paper} from the original plot's writes on a blank screen."""
    out = {}
    for a, v in ov.items():
        if 0x4000 <= a < 0x5800:
            x, y = screen_xy(a)
            for k in range(8):
                if v & (0x80 >> k):
                    out[(x + k, y)] = 1
                elif solid:
                    out[(x + k, y)] = 2
    return out


def sprite_pixels(nm, slots):
    """{(x, y): (value, palette offset)} of the 4-bit sprites in slots (shown or not), on the screen."""
    out = {}
    for s in slots:
        a0, a1, a2, a3, a4 = nm.attrs[s]
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = nm.pattern[(base + j * 8 + k) & 0x3FFF]
                for h, v in ((0, b >> 4), (1, b & 15)):
                    xx, yy = x + 2 * k + h, y + j
                    if v and 0 <= xx < 256 and 0 <= yy < 192:
                        out[(xx, yy)] = (v, a2 >> 4)
    return out


def colour_of(c):
    """Palette offset for the object's colour byte (IX+4): ink + 8 BRIGHT."""
    return (c & 7) | (8 if c & 0x40 else 0)


# ---------------------------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------------------------

def plot_event(patch, R, get, nm, state, alt, psite):
    """At 0x9792 (the dispatch CALL): original, original on a blank screen, patched, each to 0x9795.
    -> (failures, truth, slots written, original plotter)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    op = get(OPERAND) | get(OPERAND + 1) << 8
    if op not in patch.hookmap:
        return ['dispatch to %04X, not a plotter' % op], {}, [], op
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, RET_PLOT):
        fl.append('original did not return')
    ob = _Ov(get, blank=True)
    sb = machine(Sim, ob, list(R), 'b')
    sb.set_tracer(_NoPorts())
    _run(sb, RET_PLOT)
    ps = dict(psite)
    h = patch.hookmap[op]
    ps[OPERAND], ps[OPERAND + 1] = h & 255, h >> 8
    p = _OvP(get, alt, ps, nm, state)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    n0 = state[V_N - 0x6000]
    half = state[V_P - 0x6000]
    speed = nm.nr.get(7, 0)
    try:
        reached = _run(sp, RET_PLOT)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], {}, [], op
    if not reached:
        return ['hook did not return'], {}, [], op
    for i in CMP_PLOT:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(0x53) != 11:
        fl.append('slot 3 left on page %s' % nm.nr.get(0x53))
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if a in (OPERAND, OPERAND + 1, CLIP_D) or 0x4000 <= a < 0x5800 and a not in p.ov:
            continue
        if _dead(a, top):
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if 0x4000 <= a < 0x5B00:
            fl.append('patched wrote the screen at %04X' % a)
            break
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    n1 = state[V_N - 0x6000]
    slots = list(range(half + n0, half + n1))
    return fl, plot_truth(ob.ov, op == 0xDB68), slots, op


def resume_event(patch, pc, R, get, nm, state, alt, psite):
    """A draw site (CALL 0x8CDA -> CALL e_dN): run both to 0x8CDA. -> failures"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    _run(so, 0x8CDA)
    p = _OvP(get, alt, psite, nm, state)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    if not _run(sp, 0x8CDA, 2000):
        return ['draw entry did not reach 0x8CDA']
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('draw entry register %d' % i)
    s1 = so.registers[12]
    want = patch.syms[RESUME[pc][1]]
    if p.ov.get(s1, 0) | p.ov.get(s1 + 1, 0) << 8 != want:
        fl.append('draw entry: the redraw does not return to the commit')
    for a in set(o.ov) | set(p.ov):
        if a in (s1, s1 + 1):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('draw entry memory %04X' % a)
            break
    return fl


def commit_event(patch, site, R, get, nm, state, alt, psite):
    """After the redraw's RET (the original at the resume point): the patched machine from the commit.
    -> failures"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    resume, sym = RESUME[site]
    p = _OvP(get, alt, psite, nm, state)
    s1 = (R[12] - 2) & 0xFFFF
    c = patch.syms[sym]
    p.ov[s1], p.ov[s1 + 1] = c & 255, c >> 8          # the word the patched redraw returned through
    regs = list(R)
    regs[24] = c
    sp = machine(Sim, p, regs, 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    if not _run(sp, resume, 100000):
        return ['commit did not reach %04X' % resume]
    for i in CMP_DRAW:
        if R[i] != sp.registers[i]:
            fl.append('commit register %d: original %02X, patched %02X' % (i, R[i], sp.registers[i]))
    if nm.nr.get(7, 0) != speed or nm.nr.get(0x53) != 11:
        fl.append('commit left speed %s / slot 3 page %s' % (nm.nr.get(7), nm.nr.get(0x53)))
    top = sp.registers[12]
    for a, v in p.ov.items():
        if _dead(a, top):
            continue
        if v != get(a):
            fl.append('commit memory %04X: %02X, original %02X' % (a, v, get(a)))
            break
    return fl


def hide_event(patch, pc, R, get, nm, state, alt, psite):
    from .simpool import machine
    Sim = _rw()
    fl = []
    stop = RESUME[pc][0]
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    _run(so, stop)
    p = _OvP(get, alt, psite, nm, state)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    try:
        if not _run(sp, stop, 20000):
            return ['hide hook did not reach %04X' % stop]
    except Exception as x:
        return ['hide hook crashed: %s' % str(x)[:80]]
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored')
    if nm.visible():
        fl.append('%d sprites left shown' % len(nm.visible()))
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if _dead(a, top):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('memory %04X' % a)
            break
    return fl


# ---------------------------------------------------------------------------------------------
# verify: the C replay with events at the sites
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, nm=None):
    """Replay the RZX (C simulator); an event at every site: plots (registers, memory, no screen write, the sprite
    pixels and colour against the original plot on a blank screen), the redraw's entry and commit (the shown set =
    this redraw's sprites), the clears (all hidden). -> (Counter, examples[, states])"""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    nm = nm or _nm()
    state = state_page(patch)
    states = []
    cur = {'truth': {}, 'slots': [], 'frame': 0, 'draw': None}
    INTER = set(INTERIORS)
    RES = {v[0]: k for k, v in RESUME.items() if v[1]}
    pcs = {DISPATCH} | set(RESUME) | set(RES) | INTER

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((cur['frame'],) + tuple(info))

    def on_frame_end(sim):
        cur['frame'] += 1
        if progress and cur['frame'] % 2000 == 0:
            progress(cur['frame'], c)

    def on_pc(pc, sim):
        R = list(sim.registers)
        mem = sim.memory
        get = mem.__getitem__
        if pc == DISPATCH:
            c['plot'] += 1
            if collect and len(states) < collect and c['plot'] % 211 == 7:
                states.append((R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, truth, slots, op = plot_event(patch, R, get, nm, state, alt, psite)
            for k in fl:
                fail('plot %04X: %s' % (op, k))
            kind = PLOTTERS.index(op) if op in PLOTTERS else -1
            c['plot type %d' % kind] += 1
            if not slots:
                if truth:
                    fail('plot %04X with pixels, no sprite' % op, (state[V_DROP - 0x6000],))
                return
            got = sprite_pixels(nm, slots)
            ix = R[8] << 8 | R[9]
            pal = colour_of(get(ix + 4))
            want = {xy: (v, pal) for xy, v in truth.items()}
            if got != want:
                miss = [xy for xy in want if got.get(xy) != want[xy]][:3]
                extra = [xy for xy in got if xy not in want][:3]
                fail('plot %04X sprite != plot' % op, (get(ix + 1), get(ix + 2), get(ix + 3), miss, extra))
            else:
                c['sprite pixels compared'] += len(got)
            cur['truth'].update(truth)
            cur['slots'] += slots
        elif pc in RESUME:
            kind = SITES[pc][3]
            c[kind] += 1
            if kind == 'draw':
                cur['slots'], cur['draw'] = [], pc
                for k in resume_event(patch, pc, R, get, nm, state, alt, psite):
                    fail(k)
            else:
                for k in hide_event(patch, pc, R, get, nm, state, alt, psite):
                    fail('%s: %s' % (kind, k))
                if collect and c[kind] <= 2:
                    states.append((R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs], pc))
        elif pc in RES:
            site = RES[pc]
            c['commit'] += 1
            for k in commit_event(patch, site, R, get, nm, state, alt, psite):
                fail(k)
            shown = {n for n, *_ in nm.visible()}
            if shown != set(cur['slots']):
                fail('shown sprites != this redraw\'s', (sorted(shown)[:4], sorted(cur['slots'])[:4]))
            else:
                c['commits checked'] += 1
            c['sprites shown (sum)'] += len(shown)
            c['max sprites shown'] = max(c['max sprites shown'], len(shown))
            cur['slots'], cur['truth'] = [], {}
        elif pc in INTER:
            fail('jump into a patched instruction (%04X)' % pc)
        if nm.c.get('upload into a shown pattern!'):
            fail('upload into a shown pattern')
            nm.c['upload into a shown pattern!'] = 0

    frames, desync = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = cur['frame']
    if desync:
        fail('replay desynchronised', (desync[:120],))
    c['objects left out (no slot)'] = state[V_DROP - 0x6000]
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# unit tests: plot cases the recording may not reach, the clears at every speed, a full half
# ---------------------------------------------------------------------------------------------

def _plot_case(patch, R, mem, stt, attrs, typ, frame, x, y, col, speed, alt, psite, fill=0):
    m = bytearray(mem)
    ix = R[8] << 8 | R[9]
    m[ix + 1], m[ix + 2], m[ix + 3], m[ix + 4] = x, y, typ << 6 | frame, col
    m[OPERAND:OPERAND + 2] = PLOTTERS[typ].to_bytes(2, 'little')
    R2 = list(R)
    R2[0], R2[4], R2[5], R2[24] = frame, y, x, DISPATCH
    nm = _nm(speed)
    for k in range(128):
        nm.attrs[k] = list(attrs[k])
    state = bytearray(stt)
    state[V_N - 0x6000] = fill
    fl, truth, slots, op = plot_event(patch, R2, m.__getitem__, nm, state, alt, psite)
    if fill + (1 if typ == 2 else 2) > 64:
        if slots:
            fl.append('a full half took the object')
        return fl
    if not slots:
        return fl + ['no sprite']
    got = sprite_pixels(nm, slots)
    want = {xy: (v, colour_of(col)) for xy, v in truth.items()}
    if got != want:
        fl.append('sprite != plot (%d / %d pixels)' % (len(got), len(want)))
    return fl


def unit_tests(patch, states):
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    plots = [s for s in states if len(s) == 4][:3]
    for n, (R, mem, stt, attrs) in enumerate(plots):
        cases = []
        for x in (0x35, 0x37, 0x3B, 0x3F, 0x40, 0x42, 0x7D, 0xB3, 0xB4, 0xB9, 0xBF):     # type 0: both clip edges
            cases.append((0, 1 + x % 6, x, 0x60))
        for y in (0, 8, 16, 0x8F, 0x9F, 0xC8, 0xF8):
            cases.append((0, 3, 0x80, y))
        for f in (1, 2, 0x13, 0x20, 0x2C, 0x53, 0x66):                                  # type 1, the 8-bit frame index
            cases.append((1, f, 0x60 + f % 16 * 4, 0x50))
        for x in (0x41, 0x42, 0x43, 0x44, 0xBB):
            cases.append((2, 1 + x % 11, x, 0x40))
        for k, (typ, f, x, y) in enumerate(cases):
            col = 0x40 | k % 8
            fl = _plot_case(patch, R, mem, stt, attrs, typ, f, x, y, col, (k + n) % 4, alt, psite)
            key = 'plot type %d' % typ
            c[key + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 4:
                c['  example'] += 1
                c['  %s f=%02X x=%02X y=%02X: %s' % (key, f, x, y, fl[:2])] += 1
        for fill in (62, 63, 64):                                                        # the half full
            fl = _plot_case(patch, R, mem, stt, attrs, 0, 1, 0x80, 0x60, 0x47, 0, alt, psite, fill)
            c['full half (%d)' % fill + (' FAIL!' if fl else ' ok')] += 1
    # the clears from captured states with every sprite shown, whether or not the recording reached them
    # (CLAUDE.md: hide-type hooks; hooklib.hide_cases): each clear site entered from the first two plot states
    hides = [(R[:24] + [pc] + R[25:], mem, stt, attrs, pc) for R, mem, stt, attrs in plots[:2]
             for pc in RESUME if SITES[pc][3] != 'draw']
    hides += [s for s in states if len(s) == 5][:4]
    for R, mem, stt, attrs, pc in hides:
        for speed in range(4):
            nm = _nm(speed)
            for k in range(128):
                nm.attrs[k] = [10, 10, 0, 0xC0 | (k >> 1), 0x80]          # every sprite shown
            fl = hide_event(patch, pc, R, mem.__getitem__, nm, bytearray(stt), alt, psite)
            c['%s hook' % SITES[pc][3] + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 4:
                c['  example'] += 1
                c['  hide %04X: %s' % (pc, fl[:2])] += 1
    if not plots:
        c['no plot state captured FAIL!'] += 1
    return c


def _broken(patch, sym, new, page=False):
    import copy
    q = copy.copy(patch)
    if page:
        a = patch.syms[sym] - 0x6000
        b = bytearray(patch.page_code)
        b[a:a + len(new)] = new
        q.page_code = q.hook_page_data = bytes(b)
    else:
        a = patch.syms[sym] - 0x2000
        b = bytearray(patch.page)
        b[a:a + len(new)] = new
        q.page = bytes(b)
    return q


def negative_patches(patch):
    import copy
    no_table = copy.copy(patch)
    no_table.sites = [s for s in patch.sites if s[0] != TABLE]
    no_table.hookmap = {p: p for p in PLOTTERS}
    return [('type-0 plot makes no sprite', _broken(patch, 'neg_t0', b'\0\0\0')),
            ('commit never shows', _broken(patch, 'neg_show', b'\0\0\0\0', page=True)),
            ('main-loop commit skipped', _broken(patch, 'neg_c1', b'\0\0\0')),
            ('screen clear leaves the sprites', _broken(patch, 'neg_cls', b'\0\0\0')),
            ('play-area clear leaves the sprites', _broken(patch, 'neg_clp', b'\0\0\0')),
            ('table not patched', no_table)]


# ---------------------------------------------------------------------------------------------
# build and auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = StormlordPatch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : stormlord (the redraw\'s objects as sprites, the plotters run off screen)')
    ok, patch = build(z80, out, name, say)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=12)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['plot'] or not c['commits checked']:
            fails['no plot or commit reached: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nname, q in negs:
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d plots (types %d / %d / %d), %d redraws, %d commits checked, %d sprite pixels, '
            'max %d sprites, %d objects left out -> %s' % (
                os.path.basename(r), c['frames'], c['plot'], c['plot type 0'], c['plot type 1'], c['plot type 2'],
                c['draw'], c['commits checked'], c['sprite pixels compared'], c['max sprites shown'],
                c['objects left out (no slot)'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
