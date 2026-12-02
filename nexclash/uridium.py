"""Uridium (Hewson Consultants, 1985, 48K) - engine 'uridium': every moving figure as hardware sprites.
Facts, feasibility and design: games/uridium.md; hooks: asm/uridium_hooks.asm.

The game redraws its playfield every update from a display list whose cells point at 8-byte tiles; figures are
composed into dynamic tiles by two composers (0x9D74 masked, 0x9E17 through the bit-reversal table) and the
Manta's shots are display-list entries that write three screen bytes. The build removes the figure's AND/XOR
from the composers and the shots' stores (same timing), makes each figure's 4-bit patterns from the pairs the
composer pops, and shows the queued sprites at the copier's step into row 8, while the beam is outside the
playfield, so the figures change in the same frame as the scenery.
"""
import collections
import json
import os

from . import enginekit

RECORD = 'uridium'
ROM_ORG = 0x386E
ALT_PAGE = 24                   # the alt ROM image's source page (bank 12)
STATE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, at slot 3 inside the hooks
TAIL_ADDR = 0x5B26              # the game's dead stack, written before read in both recordings (scan, games/uridium.md)
T1, T2, KIND, PEND = 0x7000, 0x7400, 0x7800, 0x7900
V_SPD, V_N, V_OLDN, V_SET, V_NF, V_DROP = 0x7E00, 0x7E01, 0x7E02, 0x7E03, 0x7E04, 0x7E05
SPX0, SPY0 = 32 + 3 * 8, 32 + 5 * 8
DLROW0 = 0xD702
SHOTPAT, PAL_SHOT = 127, 6
_HERE = os.path.dirname(os.path.abspath(__file__))

SITES = {   # addr: (original, new opcode, hook symbol, kind)
    0xA03E: ('cd639d', 0xCD, 'e_obj', 'object'),
    0x9DE6: ('327f9d', 0xC3, 'e_man', 'manta'),
    0x9719: ('d909f9', 0xC3, 'e_row', 'row'),
    0x8FAA: ('210058', 0xC3, 'e_cls', 'clear'),
}
# data sites: the figure part of the two composers and the shots' stores, same length and timing
DATA = {}
for _a in (0x9D8A, 0x9D91, 0x9D98, 0x9D9F, 0x9DA6, 0x9DAD, 0x9DB4, 0x9DBA):      # AND B / XOR C -> NOP NOP
    DATA[_a] = ('a0a9', '0000')
for _a in (0x9E32, 0x9E3D, 0x9E48, 0x9E53, 0x9E5E, 0x9E69, 0x9E74, 0x9E7E):      # AND (HL) / XOR (HL) -> CP (HL)
    DATA[_a] = ('a6', 'be')
    DATA[_a + 2] = ('ae', 'be')
for _a in (0x9713, 0x9715, 0x9717):                                               # LD (HL),A / D / A -> CP (HL)
    DATA[_a] = ({0x9715: '72'}.get(_a, '77'), 'be')
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
KINDS = {0xAA: 1, 0x86: 2, 0x98: 3, 0xA1: 4, 0x8F: 5}      # descriptor low byte -> palette offset (7: others)
KIND_NAMES = {1: 'Manta', 2: 'wave fighter', 3: 'X fighter', 4: 'small object', 5: 'explosion', 6: 'shot', 7: 'other'}
# palette (RRRGGGBB) per offset 0-7, index 1; index 2 is black. The owner picks (~/nxc-test/Uridium colours).
COLOURS = [0x00, 0xFF, 0xE3, 0xE4, 0xF4, 0xFC, 0x1F, 0x1F]
# registers compared after a hook: all but R (15; the game runs no LD A,R in play), T, MEMPTR; F, A' and F'
# (1, 16, 17) after the composers (their AND/XOR left out: the flags they set and the last line's byte, which
# the composer's EX AF,AF' keeps in AF', are rewritten before they are read; games/uridium.md "Build"); H, L
# (6, 7) after the continuations (dead at 0xA041 and 0xA0B6: loaded before any read)
CMP = [i for i in list(range(0, 24)) + [26, 27] if i != 15]
CMP_FIG = [i for i in CMP if i not in (1, 6, 7, 16, 17)]


def load_profile():
    return enginekit.load_profile(RECORD)


def is_uridium(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


def tables():
    """T1 (4 x 256): byte v -> pattern byte k = nibbles 1 where v's bits 7-2k, 6-2k are set; T2 the same with 2."""
    t1 = bytearray(1024)
    for k in range(4):
        for v in range(256):
            t1[k * 256 + v] = (v >> (7 - 2 * k) & 1) << 4 | (v >> (6 - 2 * k) & 1)
    return bytes(t1), bytes(2 * b for b in t1)


def kind_table():
    return bytes((KINDS.get(v, 7) << 4) for v in range(256))


class UridiumPatch:
    name = 'Uridium figures -> hardware sprites (altrom + state page; composers and shots keep the scenery only)'

    def __init__(self, prof=None, colours=None, page_override=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(page_override or h['page'])
        setup = bytearray(bytes.fromhex(h['setup']))
        cols = colours or COLOURS
        o = self.syms['setup_end'] - 0xD000 - 128 - 8          # the colours table sits before the shot pattern
        setup[o:o + 8] = bytes(cols)
        self.colours = list(cols)
        self.stub_extra = bytes(setup)
        self.setup_call = 0xD000
        page = bytearray(0x1E40 + 26)
        page[:len(self.page_code)] = self.page_code
        if 0x6000 + len(self.page_code) > T1:
            raise ValueError('state page code reaches the tables')
        t1, t2 = tables()
        page[T1 - 0x6000:T1 - 0x6000 + 1024] = t1
        page[T2 - 0x6000:T2 - 0x6000 + 1024] = t2
        page[KIND - 0x6000:KIND - 0x6000 + 256] = kind_table()
        self.hook_page_data = bytes(page)
        self.uses_printer_buffer = True         # the game's stack (0x5B26-0x5B7F) and figure descriptors (0x5B7E-)
        self.keep_printer_buffer = True         # live there: NEXLOAD's bytes must not stay (ENGINE_TEMPLATES 5)
        self.tail_addr = TAIL_ADDR
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[0x2000:0x4000])
        altpage[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        self.sites = []
        for a, (old, op, sym, kind) in SITES.items():
            self.sites.append((a, bytes.fromhex(old), bytes([op]) + self.syms[sym].to_bytes(2, 'little')))
        for a, (old, new) in DATA.items():
            self.sites.append((a, bytes.fromhex(old), bytes.fromhex(new)))
        self.extra_banks = {}

    def banks(self):
        return {12: self.page + bytes(8192)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Uridium patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new
        snap.banks[5] = bytes(ram[0:16384])
        snap.banks[2] = bytes(ram[16384:32768])
        snap.banks[0] = bytes(ram[32768:49152])
        self.extra_banks = self.banks()


def state_page(patch):
    p = bytearray(8192)
    p[:len(patch.hook_page_data)] = patch.hook_page_data
    return p


def build(z80, out, name, say=print, colours=None):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = UridiumPatch(colours=colours)
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------
# the patched machine, the original and the model (the original with the data sites only)
# ---------------------------------------------------------------------------------------------

RESUME = {0xA03E: 0xA041, 0x9DE6: 0xA0B6, 0x9719: 0x971C, 0x8FAA: 0x8FAD}
CMP_EV = {0xA03E: CMP_FIG, 0x9DE6: CMP_FIG,
          # at 0x971C the copier's set is active and the main set (registers 18-23 here) waits for its EXX: A, F,
          # and the main B, C, H, L (18, 19, 22, 23) are dead there (0x971D POP HL, 0x971F POP BC; asm e_row)
          0x9719: [i for i in CMP if i not in (0, 1, 18, 19, 22, 23)],
          0x8FAA: CMP}
DYN = (0xD390, 0xD600)          # the dynamic tiles: the only bytes the model's composers write differently


class _Ov:
    """64K view of the live memory; writes stay in ov; writes below 0x4000 are counted and dropped."""

    def __init__(self, get, psite=None):
        self.get, self.ov, self.romw, self.psite = get, {}, 0, psite or {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, every site patched, the state page at 0x6000 when NR 0x53 = 21."""

    def __init__(self, get, alt, psite, nm, state):
        _Ov.__init__(self, get, psite)
        self.alt, self.nm, self.state = alt, nm, state

    def __getitem__(self, a):
        if a < 0x4000:
            return self.alt[a]
        if 0x6000 <= a < 0x8000 and self.nm.nr.get(0x53) == STATE:
            return self.state[a - 0x6000]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if 0x6000 <= a < 0x8000 and self.nm.nr.get(0x53) == STATE:
            self.state[a - 0x6000] = v
        else:
            _Ov.__setitem__(self, a, v)


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page
    return alt


def _nm():
    """The Next model (hooklib.NextModel with the sprite palette), not yet bound to a simulator."""
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator

    class NM(NextModel):
        def nextreg(self, reg, v):
            NextModel.nextreg(self, reg, v)
            if reg == 0x40:
                self.palidx = v
            elif reg == 0x41:
                self.pal[self.palidx] = v
                if not self.nr.get(0x43, 0) & 0x80:
                    self.palidx = (self.palidx + 1) & 255
    nm = NM(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[0x53], nm.nr[0x52], nm.nr[0x43], nm.nr[0x15] = 11, 10, 0x20, 0
    nm.pal, nm.palidx = bytearray(256), 0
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


def setup_machine(patch):
    """The Next model and state page as the stub leaves them: the setup run once."""
    from skoolkit.simulator import Simulator
    nm = _nm()
    mem = bytearray(65536)
    mem[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    sim = Simulator(mem, {'SP': 0xFFF0, 'PC': 0xD000})
    _bind(nm, sim)
    mem[0xFFF0], mem[0xFFF1] = 0xFE, 0xFF
    _run(sim, 0xFFFE, 200000)
    nm.set_speed(0)
    return nm, state_page(patch)


# ---------------------------------------------------------------------------------------------
# truth: the figure the original composer draws (0x00 and 0xFF scenery), the sprites the build shows
# ---------------------------------------------------------------------------------------------

def figure_truth(get, R, stop):
    """{(x, y): 1 ink / 2 black} of the figure the original code from this state draws (sprite coordinates),
    from two runs with every cell on a 0x00 and on a 0xFF tile."""
    from skoolkit.simulator import Simulator
    out = {}
    runs = []
    for val in (0, 0xFF):
        ov = _Ov(get)
        for k in range(8):
            ov[0x4000 + k] = val
        for r in range(16):
            for c in range(26):
                a = DLROW0 + r * 96 + 6 * (c // 2) + 2 * (c % 2)
                ov[a], ov[a + 1] = 0x00, 0x40
        before = dict(ov.ov)
        sim = Simulator(ov, {})
        sim.registers[:] = R
        if not _run(sim, stop):
            return None
        runs.append((ov, before))
    cells = {}
    for (ov, before), which in zip(runs, (0, 1)):
        for a in range(DLROW0, DLROW0 + 16 * 96, 2):
            if (a - DLROW0) % 96 >= 0x4C or (a - DLROW0) % 6 == 4:
                continue
            p = ov[a] | ov[a + 1] << 8
            if p != 0x4000:
                r, o = divmod(a - DLROW0, 96)
                c = 2 * (o // 6) + (o % 6) // 2
                cells.setdefault((r, c), [None, None])[which] = bytes(ov[p + i] for i in range(8))
    for (r, c), (f0, f1) in cells.items():
        if f0 is None or f1 is None:
            continue
        for l in range(8):
            for b in range(8):
                m = 0x80 >> b
                v0, v1 = f0[l] & m, f1[l] & m
                v = 1 if v0 else (2 if not v1 else 0)
                if v:
                    out[(SPX0 + 8 * c + b, SPY0 + 8 * r + l)] = v
    return out


def sprite_pixels(nm, attrs):
    """{(x, y): nibble} of 4-bit sprites given as attribute lists (non-zero nibbles), sprite coordinates."""
    out = {}
    for a in attrs:
        x = a[0] + (a[2] & 1) * 256
        y = a[1] + (a[4] & 1) * 256
        p = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        base = p * 128
        for j in range(16):
            for k in range(8):
                v = nm.pattern[base + j * 8 + k]
                if v >> 4:
                    out[(x + 2 * k, y + j)] = v >> 4
                if v & 15:
                    out[(x + 2 * k + 1, y + j)] = v & 15
    return out


def shot_truth(get):
    """[(x, y)] of the shots the display list holds (sprite coordinates of their first line), as the copier draws
    them: row-end slot chains of 0x970F nodes."""
    out = []
    for r in range(16):
        a = 0xD754 + 96 * r
        for _ in range(16):
            w = get(a) | get(a + 1) << 8
            if w != 0x970F:
                break
            node = get(a + 2) | get(a + 3) << 8
            s = get(node) | get(node + 1) << 8
            o = s - 0x4000
            out.append((32 + (o & 31) * 8, 32 + (((o >> 8) & 7) | ((o >> 2) & 0x38) | ((o >> 5) & 0xC0))))
            a = node + 6
    return out


def pend(state, n0, n1):
    o = PEND - 0x6000
    return [list(state[o + 5 * i:o + 5 * i + 5]) for i in range(n0, n1)]


# ---------------------------------------------------------------------------------------------
# one event: the original, the model and the patched code from the same state to the common resume point
# ---------------------------------------------------------------------------------------------

def event(patch, pc, get, R, nm, state, alt, psite, dsite, c):
    """-> failures. The Next model and the state page carry on (the build's own state)."""
    from .simpool import machine
    Sim = _rw()
    stop = RESUME[pc]
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop):
        return ['original did not reach the resume point']
    md = None
    if pc in (0xA03E, 0x9DE6, 0x9719):                     # the model: the data sites only
        md = _Ov(get, dsite)
        sm = machine(Sim, md, list(R), 'c')
        sm.set_tracer(_NoPorts())
        if not _run(sm, stop):
            return ['model did not reach the resume point']
        for a in set(o.ov) | set(md.ov):
            if o.ov.get(a, get(a)) != md.ov.get(a, get(a)) and not (DYN[0] <= a < DYN[1] or 0x4000 <= a < 0x5800):
                fl.append('model differs from the original outside the dynamic tiles at %04X' % a)
                break
    p = _OvP(get, alt, psite, nm, state)
    sp = machine(Sim, p, list(R), 'p')
    _bind(nm, sp)
    speed = nm.nr.get(7, 0)
    nm.c.clear()
    t0, to0 = nm.now(), so.registers[25] - (so.registers[25] - R[25])
    try:
        ok = _run(sp, stop)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    if not ok:
        return ['hook did not reach the resume point']
    if nm.c.get('upload into a shown pattern!'):
        fl.append('pattern upload into a shown sprite')
    for i in CMP_EV[pc]:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(0x53) != 11:
        fl.append('slot 3 not given back')
    ref = md if md is not None else o
    top = sp.registers[12]
    for a in set(ref.ov) | set(p.ov):
        if _dead(a, top):
            continue
        vr, vp = ref.ov.get(a, get(a)), p.ov.get(a, get(a))
        if vr != vp:
            fl.append('memory %04X: model %02X, patched %02X' % (a, vr, vp))
            break
    c['events ' + SITES[pc][3]] += 1
    c['T original ' + SITES[pc][3]] += so.registers[25] - R[25]
    c['T patched ' + SITES[pc][3]] += int(nm.now() - t0)
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original, the model and the patched code from the same
    state; every figure's sprites against the original composer's pixels; every render's shots against the display
    list; every commit (sprites shown = the render's queue, in the beam window). -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    dsite = {a + k: v for a, (old, new) in DATA.items() for k, v in enumerate(bytes.fromhex(new))}
    nm, state = setup_machine(patch)
    st = {'frame': 0, 'isr_frame': None}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        m = sim.memory
        if pc == 0x97F9:
            st['isr_frame'] = st['frame']
            c['updates'] += 1
            return
        get = m.__getitem__
        R = list(sim.registers)
        if R[26]:
            fail('interrupts on at a hook site', (pc,))
        if pc == 0x9719:
            hl = (R[22] << 8 | R[23]) + (R[18] << 8 | R[19])     # HL' + BC': the next row's start
            commit = (hl & 0xFFFF) == 0xDA00
            if not commit:                                       # cheap rows: the hook's test path only
                c['row steps'] += 1
                if c['row steps'] % 15:
                    return
        n0 = state[V_N - 0x6000]
        nfig, set0 = n0, state[V_SET - 0x6000]
        if collect and len(states[pc]) < collect and (pc != 0x9719 or commit):
            states[pc].append((list(R), bytes(m[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
        if pc in (0xA03E, 0x9DE6):
            truth = figure_truth(get, R, RESUME[pc])
        fl = event(patch, pc, get, R, nm, state, alt, psite, dsite, c)
        for f in fl:
            fail(f.split(':')[0], (pc, f))
        if pc in (0xA03E, 0x9DE6):
            n1 = state[V_N - 0x6000]
            at = pend(state, n0, n1)
            shown = sprite_pixels(nm, at)
            if truth is None:
                fail('figure truth run did not end', (pc,))
            elif not at and state[V_DROP - 0x6000]:
                c['figures left out'] += 1
            elif shown != truth:
                d = set(shown.items()) ^ set(truth.items())
                fail('sprite pixels differ from the original figure', (pc, len(d), sorted(d)[:3]))
            else:
                c['figure pixels compared'] += len(truth)
                c['figures checked'] += 1
                k = KINDS.get(get(sim.registers[8] << 8 | sim.registers[9]), 7)
                if any(a[2] >> 4 != k for a in at):
                    fail('figure palette is not its kind', (pc, k))
        elif pc == 0x9719 and commit:
            n = state[V_OLDN - 0x6000]
            q = pend(state, 0, n)
            vis = [i for i in range(128) if nm.attrs[i][3] & 0x80]
            want = sorted(shot_truth(get))
            got = sorted((a[0] + (a[2] & 1) * 256, a[1] + (a[4] & 1) * 256) for a in q
                         if (a[3] & 63) * 2 + (a[4] >> 6 & 1) == SHOTPAT)
            if n != nfig + len(want) or want != got:
                fail('commit: shot sprites differ from the display list', (len(want), len(got)))
            else:
                c['shots checked'] += len(want)
            if vis != list(range(n)) or any(nm.attrs[i] != q[i] for i in range(n)):
                fail('commit: shown sprites are not the queue', (n, vis[:5]))
            elif state[V_N - 0x6000] or state[V_SET - 0x6000] == set0:
                fail('commit: the next render\'s queue not started')
            elif not nm.nr.get(0x15, 0) & 1:
                fail('commit: sprite layer off')
            else:
                c['commits checked'] += 1
                c['max sprites shown'] = max(c['max sprites shown'], n)
            if st['isr_frame'] is not None:
                t = (st['frame'] - st['isr_frame']) * 69888 + sim.registers[25]
                if not 51968 < t < 93184 - 2000:
                    fail('commit outside the beam window', (t,))
                else:
                    c['commits in the beam window'] += 1
        elif pc == 0x8FAA:
            if nm.nr.get(0x15, 1) & 1:
                fail('screen clear left the sprites on')
            else:
                c['clears checked'] += 1
        c['drops'] = state[V_DROP - 0x6000]

    n, err = rzx.trace(rzx_path, set(SITES) | {0x97F9}, on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases (paths the recordings do not reach) and negative controls
# ---------------------------------------------------------------------------------------------

RUNTIME = ((PEND, PEND + 320), (0x7E00, 0x7E5A))       # the state page's run-time bytes (the rest is the build's)


def _case(patch, pc, R, mem, stt, attrs, speed=0, poke=None):
    """One event from a captured state; -> (failures, state page after, Next model)."""
    nm, state = setup_machine(patch)
    for lo, hi in RUNTIME:                  # only the run-time bytes of the captured state: the code and tables
        state[lo - 0x6000:hi - 0x6000] = stt[lo - 0x6000:hi - 0x6000]      # are the patch's own (CLAUDE.md rule)
    for k, v in (poke or {}).items():
        state[k - 0x6000] = v
    for i, a in enumerate(attrs):
        nm.attrs[i] = list(a)
    nm.nr[0x15] = 1
    nm.set_speed(speed)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    dsite = {a + k: v for a, (old, new) in DATA.items() for k, v in enumerate(bytes.fromhex(new))}
    c = collections.Counter()
    fl = event(patch, pc, mem.__getitem__, R, nm, state, alt, psite, dsite, c)
    return fl, state, nm


def unit_tests(patch, states):
    """-> Counter; failures end in 'FAIL!'."""
    u = collections.Counter()

    def check(name, ok):
        u[name + (' ok' if ok else ' FAIL!')] += 1
    for pc in (0xA03E, 0x9DE6):
        for R, mem, stt, attrs in states.get(pc, [])[:3]:
            for speed in range(4):                      # every incoming speed: restored on the way out
                fl, st2, nm = _case(patch, pc, R, mem, stt, attrs, speed)
                check('figure hook at speed %d' % speed, not fl)
            n = stt[V_N - 0x6000]                       # no pattern room: left out, counted, nothing queued
            fl, st2, nm = _case(patch, pc, R, mem, stt, attrs, 0, {V_NF: 8})
            check('figure with no pattern room left out', not fl and st2[V_N - 0x6000] == n and st2[V_DROP - 0x6000] == stt[V_DROP - 0x6000] + 1)
            fl, st2, nm = _case(patch, pc, R, mem, stt, attrs, 0, {V_N: 64})   # the queue full
            check('figure with the queue full left out', not fl and st2[V_N - 0x6000] == 64)
            if pc == 0xA03E:                            # two rows (clipped at the bottom): sprites still the composer's
                R2 = list(R)
                R2[0] = 2
                truth = figure_truth(mem.__getitem__, R2, RESUME[pc])
                fl, st2, nm = _case(patch, pc, R2, mem, stt, attrs)
                shown = sprite_pixels(nm, pend(st2, stt[V_N - 0x6000], st2[V_N - 0x6000]))
                check('object of two rows', not fl and truth is not None and shown == truth)
    for R, mem, stt, attrs in states.get(0x8FAA, [])[:2] + states.get(0x9719, [])[:0]:
        allon = [[0, 0, 0, 0xC0, 0x80] for _ in range(128)]          # every sprite shown: the clear turns them off
        fl, st2, nm = _case(patch, 0x8FAA, R, mem, stt, allon)
        check('screen clear with every sprite shown', not fl and not nm.nr.get(0x15, 1) & 1)
    for R, mem, stt, attrs in states.get(0x9719, [])[:2]:
        m2 = bytearray(mem)                                         # a shot spliced into row 3 (as 0x7F4E does)
        slot, node = 0xD754 + 3 * 96, 0xFE10
        old = m2[slot:slot + 4]
        m2[slot:slot + 4] = bytes([0x0F, 0x97, node & 255, node >> 8])
        m2[node:node + 8] = bytes([0x4A, 0x48, 0x4A, 0x49, 0x4A, 0x4A]) + bytes(old[:2])
        fl, st2, nm = _case(patch, 0x9719, R, bytes(m2), stt, attrs)
        n = st2[V_OLDN - 0x6000]
        got = [(a[0] + (a[2] & 1) * 256, a[1] + (a[4] & 1) * 256) for a in pend(st2, 0, n)
               if (a[3] & 63) * 2 + (a[4] >> 6 & 1) == SHOTPAT]
        check('commit with a shot spliced in', not fl and sorted(shot_truth(bytes(m2).__getitem__)) == sorted(got) and got)
        allon = [[1, 2, 3, 0xC0, 0x80] for _ in range(128)]          # a commit after more sprites than it queues
        fl, st2, nm = _case(patch, 0x9719, R, mem, stt, allon, 0, {V_OLDN: 128})
        n = st2[V_OLDN - 0x6000]
        vis = [i for i in range(128) if nm.attrs[i][3] & 0x80]
        check('commit hides every sprite past its queue', not fl and vis == list(range(n)))
    return u


def _broken(patch, what):
    import copy
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    syms = {k: int(v, 16) for k, v in h['syms'].items()}

    def put(key, org, addr, new):
        b = bytearray(bytes.fromhex(h[key]))
        b[addr - org:addr - org + len(new)] = new
        h[key] = b.hex().upper()
    if what == 'objects not made':
        put('rom', ROM_ORG, syms['neg_obj'], b'\x00\x00\x00')
    elif what == 'Manta not made':
        put('rom', ROM_ORG, syms['neg_man'], b'\x00\x00\x00')
    elif what == 'commit on no row':
        put('rom', ROM_ORG, syms['neg_row'] + 1, b'\xD9')
    elif what == 'clear leaves the sprites on':
        put('rom', ROM_ORG, syms['neg_cls'] + 3, b'\x01')
    elif what == 'shots not queued':
        put('page', 0x6000, syms['neg_shots'], b'\x00\x00\x00')
    elif what == 'commit shows nothing':
        put('page', 0x6000, syms['neg_commit'], b'\xAF\x00\x00')
    p = UridiumPatch(prof=prof, colours=patch.colours)
    if what == 'composers still draw the figures':
        p.sites = [s for s in p.sites if s[0] not in DATA]
    if what == 'Manta not reversed':
        q = bytearray(bytes.fromhex(prof['hooks']['page']))
        i = q.find(bytes([0x26, 0xD6]))                 # LD H,REVH in cpair
        q[i + 1] = 0x70                                  # T1's first page: not the reversal table
        p = UridiumPatch(prof=prof, colours=patch.colours, page_override=q.hex())
    return p


NEGATIVES = ('objects not made', 'Manta not made', 'Manta not reversed', 'commit on no row', 'clear leaves the sprites on',
             'shots not queued', 'commit shows nothing', 'composers still draw the figures')


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=6)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['commits checked']:
        fails['no figure or commit reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    missed = []
    if first:
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            if not ({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq)):
                missed.append(nname)
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(NEGATIVES) - len(missed), len(NEGATIVES)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames, %d updates, %d figures (%d pixels), %d shots, %d commits (%d in the beam window), '
        '%d clears, max %d sprites, %d left out -> %s' % (
            os.path.basename(r), c['frames'], c['updates'], c['figures checked'], c['figure pixels compared'],
            c['shots checked'], c['commits checked'], c['commits in the beam window'], c['clears checked'],
            c['max sprites shown'], c['drops'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : uridium (figures from the composers and the shots as sprites, shown at the copier\'s row 8)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
