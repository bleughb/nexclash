"""Jason's Gem (48K) - engine 'jasons_gem': every moving figure as hardware sprites over the game's own screen.
Facts and design: games/jasons_gem.md; hooks: asm/jasons_gem_hooks.asm; the game's places: docs/sites/jasons_gem.json
(no game address stands in this module).

Overlay: the game's plotters still draw the screen as the original (no store changed). Hooks at the three callers of
the overwrite plotter and at the six calls of the XOR plotter show each figure as sprites; the screen clear hides them.
Overwrite figures are solid (paper inside the outline in the paper colour), the XOR pair see-through as the original.
Memory: every byte the hooks write is in the hook page (the stub bank's upper 8K page), mapped at slot 0 only inside the
hooks; the game's RAM holds the site patches and constant entry stubs only. An interrupt inside a hook lands on the page's
0x0038 (p_isr): marked pending, R left as it was; the stub's exit runs the ROM handler there (s_pend), so none is lost
and R counts it as the original does.
Verify: at every hook site the original code and the patched code from the same recorded state (registers, memory),
and the sprites against a model of the figure made here from the graphic bytes (pixels, colours, depth); the stubs and
the ROM unchanged, slot 0 given back; a unit case takes an interrupt inside each kind of hook against the original
taking it at the hook's return (every register, R included, and memory).
"""
import collections
import json
import os

from . import hwaddr, runchecks, sitetable, visiblecheck
from .hooklib import CMP_R as CMP

IFF_REG = 26                    # not-address: SkoolKit's IFF register index

T = sitetable.load('jasons_gem')
S = T.site

RAM = hwaddr.BANK_SIZE
SCREEN, SCREEN_SIZE = hwaddr.SCREEN, hwaddr.SCREEN_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin (stub bank)
STUB = S('scratch.area')
STUB_LEN = 1536                 # not-address: bytes of scratch.area (the hook source's SCRATCH_LEN)
PAGE = 21                       # not-address: z80tonex.STUB_PAGE_HI (hook_page_data), slot 0 inside the hooks
ROMPG = 0xFF                    # not-address: MMU value for the ROM
PAGE8K = 8192                   # not-address
IM1 = 0x38                      # not-address: the IM 1 interrupt address (ROM handler; the hook page's p_isr)
SPR_X, SPR_16, SPR_8, SPR_32, SPR_SPARE, NSPR = 0, 2, 8, 20, 24, 26     # not-address: sprite numbers (hook source)
N16, N8, N32 = 6, 12, 2
PALBASE = 0x10                  # not-address: sprite palette entries of the 16 Spectrum colours
INK, PAPER, TRANS = PALBASE + 7, PALBASE + 1, 0xE3      # not-address: palette indices (cell colour 0x0F everywhere)
# CMP: every register, R included (the hooks keep R: rin / rout; not T, MEMPTR)

E8, E16, E32, EX, CLR = (S('local.fig8.entry'), S('local.fig16.entry'), S('local.fig32.entry'),
                         S('local.xor.entry'), S('screen.clear'))
XCALLS = tuple(S('local.xor.call%d' % i) for i in range(1, 7))
POS8, BIT8, GFX8 = S('local.fig8.pos'), S('local.fig8.bit'), S('local.fig8.gfx')
POS16, BIT16, GFX16 = S('local.fig16.pos'), S('local.fig16.bit'), S('local.fig16.gfx')
POS32, BIT32, GFX32 = S('local.fig32.pos'), S('local.fig32.bit'), S('local.fig32.gfx')
XAPOS, XAGFX = S('local.xor.a.pos'), S('local.xor.a.gfx')
ENTRY = {E8: 'fig8', E16: 'fig16', E32: 'fig32', CLR: 'clear'}
KIND = dict(ENTRY)
KIND.update({a: 'xor' for a in XCALLS})
INTERIORS = tuple(a + k for a in KIND for k in (1, 2))
SEQUELS = {E16 + 1: E16, E16 + 2: E16 + 1, CLR + 1: CLR, CLR + 2: CLR + 1}   # one-byte PUSHes inside the patched sites


def _profile_path():
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', 'jasons_gem.json')


def load_profile():
    with open(_profile_path(), encoding='utf-8') as f:
        return json.load(f)


def is_jasons_gem(snap):
    return T.accepts(snap)


class _View:
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)


class Patch:
    name = "Jason's Gem: the figures as hardware sprites over the game's own screen (overlay, RAM stubs)"
    uses_printer_buffer = True          # the game keeps its figure records in 0x5B00-0x5BFF
    keep_printer_buffer = True
    setup_call = SETUP_ORG

    def __init__(self, prof=None, page_override=None, stubs_override=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.stubs = bytes.fromhex(stubs_override or h['stubs'])
        self.page = bytes.fromhex(page_override or h['page'])
        self.hook_page_data = self.page
        self.stub_extra = bytes.fromhex(h['setup'])
        if self.syms['stubs'] != STUB or len(self.stubs) > STUB_LEN:
            raise ValueError('the stubs are not assembled into scratch.area')
        if self.syms['page'] != 0 or len(self.page) > PAGE8K:
            raise ValueError('the hook page is not assembled at slot 0 in one 8K page')
        self.tail_addr = None
        jp = lambda t: b'\xC3' + t.to_bytes(2, 'little')
        call = lambda t: b'\xCD' + t.to_bytes(2, 'little')
        hook = {E8: 'e_f8', E16: 'e_f16', E32: 'e_f32', CLR: 'e_clr'}
        names = {E8: 'local.fig8.entry', E16: 'local.fig16.entry', E32: 'local.fig32.entry', CLR: 'screen.clear'}
        self.sites = [(a, T.expected(names[a])[:3], jp(self.syms[hook[a]])) for a in hook]
        self.sites += [(a, T.expected('local.xor.call%d' % (i + 1))[:3], call(self.syms['e_x'])) for i, a in enumerate(XCALLS)]
        self.extra_banks = {}
        self.psite = {a + k: b for a, old, new in self.sites for k, b in enumerate(new)}

    def apply(self, snap):
        if snap.is128:
            raise ValueError("Jason's Gem patch expects the 48K snapshot")
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram))
        if bad:
            raise ValueError("not the Jason's Gem dump: site %s holds %s, expected %s" % (bad[0][0], bad[0][2], bad[0][1]))
        for a, old, new in self.sites:
            if bytes(ram[a - RAM:a - RAM + len(old)]) != old:
                raise ValueError('original bytes differ at %04X' % a)
        if any(ram[STUB - RAM:STUB - RAM + STUB_LEN]):
            raise ValueError('scratch.area is not free (zero) in this dump')
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        ram[STUB - RAM:STUB - RAM + len(self.stubs)] = self.stubs
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:RAM]), bytes(ram[RAM:2 * RAM]), bytes(ram[2 * RAM:])


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, None, True, quiet=True, keep_printer_buffer=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    bad += check(plain, z80, None, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    bad2 += check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])), nexload=True)
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


# ---------------------------------------------------------------------------------------------------------------------
# the figure model (made here from the graphic bytes, not from the hooks)
# ---------------------------------------------------------------------------------------------------------------------

def screen_xy(addr):
    o = addr - SCREEN
    return (o & 31) * 8, (o >> 8 & 7) | (o >> 2 & 0x38) | (o >> 5 & 0xC0)


def bit_x(c):
    for k in range(8):
        if c & (0x80 >> k):
            return k
    return 8


def rows_of(kind, m, R=None):
    """-> (rows [16 lists of bytes], screen address, start bit, solid) as the caller hands them to its plotter."""
    w = lambda a: m[a] | m[a + 1] << 8
    if kind == 'fig8':
        g = w(GFX8)
        return [[m[g + r]] for r in range(16)], w(POS8), m[BIT8], True
    if kind == 'fig16':
        g = w(GFX16)
        return [[m[g + 16 * (r >> 3) + 8 * k + (r & 7)] for k in range(2)] for r in range(16)], w(POS16), m[BIT16], True
    if kind == 'fig32':
        return [[m[GFX32 + 32 * (r >> 3) + 8 * k + (r & 7)] for k in range(4)] for r in range(16)], w(POS32), m[BIT32], True
    de, hl = R[4] << 8 | R[5], R[6] << 8 | R[7]
    return [[m[de + 2 * r + k] for k in range(2)] for r in range(16)], hl, 0x80, False


def figure_pixels(rows, addr, bit, solid):
    """-> {(x, y): palette index}: ink pixels, and with solid the paper pixels inside the outline (ink somewhere left
    and right in the row and above and below in the column)."""
    wid = 8 * len(rows[0])
    ink = [[bool(rows[r][c >> 3] & 0x80 >> (c & 7)) for c in range(wid)] for r in range(16)]
    x0, y0 = screen_xy(addr)
    x0 += bit_x(bit)
    out = {}
    for r in range(16):
        for c in range(wid):
            if ink[r][c]:
                out[(x0 + c, y0 + r)] = INK
            elif solid and any(ink[r][:c]) and any(ink[r][c + 1:]) and any(ink[i][c] for i in range(r)) \
                    and any(ink[i][c] for i in range(r + 1, 16)):
                out[(x0 + c, y0 + r)] = PAPER
    return out


def sprite_pixels(nm, ids):
    """-> ({(x, y): index} the given sprites show (8-bit patterns), problems)."""
    out, bad = {}, []
    for i in ids:
        a = nm.attrs[i]
        if not a[3] & 0x80:
            continue
        if a[2] & 0xFE or a[3] & 0x40:
            bad.append('sprite %d attribute form %02X %02X' % (i, a[2], a[3]))
        x, y = a[0] | (a[2] & 1) << 8, a[1]
        base = (a[3] & 63) * 256
        for r in range(16):
            for c in range(16):
                v = nm.pattern[base + r * 16 + c]
                if v != TRANS:
                    out[(x - 32 + c, y - 32 + r)] = v
    return out, bad


class Model:
    """What the sprites should be: slots by calling site in first-use order, the XOR objects' shown places."""

    def __init__(self):
        self.tabs = {'fig8': [], 'fig16': [], 'fig32': []}
        self.xs = [None, None]
        self.frame = []                 # this frame's figures: (logical sprite ids, pixel set)
        self.img = {}                   # shown figures: logical sprite ids -> {(x, y): palette index}
        self.order = list(range(NSPR))  # hardware number -> logical sprite: the last drawn on top

    def slot(self, kind, key):
        t, n, base, per = {'fig8': (self.tabs['fig8'], N8, SPR_8, 1), 'fig16': (self.tabs['fig16'], N16, SPR_16, 1),
                           'fig32': (self.tabs['fig32'], N32, SPR_32, 2)}[kind]
        if key not in t:
            if len(t) >= n:
                return None
            t.append(key)
        i = t.index(key)
        return list(range(base + per * i, base + per * i + per))


def shown(nm, n=NSPR):
    return sum(1 for i in range(n) if nm.attrs[i][3] & 0x80)


# ---------------------------------------------------------------------------------------------------------------------
# machines
# ---------------------------------------------------------------------------------------------------------------------

_PSIM = []
_PG = [0]                       # writes below this address land (0x2000 while the hook page is at slot 0, else none)


def paged_simulator():
    """SkoolKit Simulator whose writes below 0x4000 land only in slot 0 while the hook page is there (_PG); the ROM
    drops them as the Next does (the XOR plotter XORs past 0xFFFF into the ROM). Built once per process."""
    if not _PSIM:
        import re
        import types
        import skoolkit.simulator as sm
        src = open(sm.__file__).read()
        new, n = re.subn(r'\b(\w+) > 0x3FFF', r'(\1 > 0x3FFF or \1 < _PG[0])', src)
        if not n:
            raise RuntimeError('SkoolKit simulator.py has no "> 0x3FFF" write guard: check requirements.txt')
        mod = types.ModuleType('sim_jg_paged')
        mod.__dict__.update({'__name__': 'sim_jg_paged', '_PG': _PG})
        exec(compile(new, 'sim_jg_paged', 'exec'), mod.__dict__)
        _PSIM.append(mod.Simulator)
    return _PSIM[0]


class PagedNM(object):
    """Mixin for hooklib.NextModel: slot 0 is the hook page while NR 0x50 selects PAGE, the ROM otherwise. The bound
    simulator's memory 0x0000-0x1FFF is swapped at each switch (the page kept in self.page)."""

    def nextreg(self, reg, v):
        if reg == hwaddr.NR_MMU0:
            cur, mem = self.nr.get(reg, ROMPG), self.sim.memory
            if v == PAGE and cur != PAGE:
                self.rom_lo = bytes(mem[0:PAGE8K])
                mem[0:PAGE8K] = self.page
            elif v != PAGE and cur == PAGE:
                self.page[:] = mem[0:PAGE8K]
                mem[0:PAGE8K] = self.rom_lo
            if v not in (PAGE, ROMPG):
                self.c['slot 0 given another page!'] += 1
            _PG[0] = PAGE8K if v == PAGE else 0
        self._base_nextreg(reg, v)


def _nm():
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator
    cls = type('JGNextModel', (PagedNM, NextModel), {'_base_nextreg': NextModel.nextreg})
    nm = cls(Simulator(bytearray(65536), {}), speed=0)
    nm.nr[hwaddr.NR_MMU0] = ROMPG
    nm.page = bytearray(PAGE8K)
    return nm


def _bind(nm, sim):
    from .z80n import install
    from skoolkit.simutils import T as TREG
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[TREG]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _run(sim, stop, sp=None, limit=2000000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _flat(mem, regs, slot, paged=False):
    from . import simpool
    from skoolkit.simulator import Simulator
    if paged:
        _PG[0] = 0
    return simpool.machine(paged_simulator() if paged else Simulator, mem, regs, slot)


SETUP_SP = 0xFFF0               # not-address: the verifier's own stack for the setup run


def _run_irq(sim, nm, stop, sp, after, c, limit=2000000):
    """_run with one IM 1 interrupt taken after `after` instructions in the hook page, interrupts on (negative: after -after
    instructions with the page at slot 0 wherever they are, the stub's own included: before and inside R's latch) (as the Z80
    takes it: PC pushed, IFF off, R one on, PC = 0x0038). Counts the ROM handler's runs (PC 0x0038 with the ROM at slot 0)."""
    from skoolkit.simutils import IFF
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = inpage = 0
    pending = True
    while R[24] != stop or R[12] != sp:
        if R[24] == IM1 and nm.nr.get(hwaddr.NR_MMU0) == ROMPG:
            c['ROM interrupt handler runs'] += 1
        if pending and nm.nr.get(hwaddr.NR_MMU0) == PAGE and (R[24] < PAGE8K or after < 0):
            inpage += 1
            if inpage > abs(after) and R[IFF]:
                pending = False
                s2 = (R[12] - 2) & 0xFFFF
                mem[s2], mem[(s2 + 1) & 0xFFFF] = R[24] & 255, R[24] >> 8
                R[12], R[24], R[IFF] = s2, IM1, 0
                R[15] = R[15] & 0x80 | (R[15] + 1) & 0x7F
                c['interrupts taken in the hook page'] += 1
                continue
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    c['IFF on after the hook'] += R[IFF] & 1
    return True


def setup_machine(patch):
    """The Next model as the loader stub's setup call leaves it (its page = the hook page as built), and the stub area
    as built (constant code)."""
    from skoolkit.simulator import Simulator
    nm = _nm()
    mem = bytearray(65536)
    mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
    sim = Simulator(mem, {'SP': SETUP_SP, 'PC': SETUP_ORG})
    _bind(nm, sim)
    mem[SETUP_SP], mem[SETUP_SP + 1] = 0xFE, 0xFF
    _run(sim, 0xFFFE, None, 200000)       # not-address: SETUP_SP's pushed return address
    nm.set_speed(0)
    nm.c.clear()
    nm.page = bytearray(PAGE8K)
    nm.page[:len(patch.page)] = patch.page
    stub = bytearray(STUB_LEN)
    stub[:len(patch.stubs)] = patch.stubs
    return nm, stub


def event(patch, pc, m, R, nm, stub, model, c, depth=True, irq=None):
    """One hook site from the recorded state (m, R): -> failures. Updates nm (its hook page), and model as the run goes
    on; the stubs must come back unchanged. irq: take an IM 1 interrupt after that many instructions in the hook page
    (unit case): the ROM handler must run once, at the ROM, and the hook carry on."""
    fl = []
    sp = R[12]
    kind = KIND[pc]
    if kind == 'xor':
        stop, stop_sp = pc + 3, sp
    else:
        stop, stop_sp = m[sp] | m[sp + 1] << 8, (sp + 2) & 0xFFFF
    so = _flat(bytearray(m), R, 'o')
    if not _run(so, stop, stop_sp):
        return ['original did not return']
    if irq is not None:                     # the original takes the interrupt at the hook's return (the latest point)
        from skoolkit.simutils import IFF
        ro_ = so.registers
        s2 = (ro_[12] - 2) & 0xFFFF
        so.memory[s2], so.memory[(s2 + 1) & 0xFFFF] = ro_[24] & 255, ro_[24] >> 8
        ro_[12], ro_[24], ro_[IFF] = s2, IM1, 0
        ro_[15] = ro_[15] & 0x80 | (ro_[15] + 1) & 0x7F
        if not _run(so, stop, stop_sp):
            return ['original did not return from the interrupt']
    ro, mo = list(so.registers), bytes(so.memory[:65536])
    pm = bytearray(m)
    for a, v in patch.psite.items():
        pm[a] = v
    pm[STUB:STUB + STUB_LEN] = stub
    sp_ = _flat(pm, R, 'p', paged=True)
    _bind(nm, sp_)
    speed = nm.nr.get(7, 0) & 3
    attrs0 = [list(a) for a in nm.attrs]
    if irq is None:
        ok = _run(sp_, stop, stop_sp)
    else:
        ok = _run_irq(sp_, nm, stop, stop_sp, irq, c)
    if nm.nr.get(hwaddr.NR_MMU0) != ROMPG:
        fl.append('slot 0 not given back')
        nm.nextreg(hwaddr.NR_MMU0, ROMPG)
    if not ok:
        return fl + ['patched code did not return']
    rp, pmem = list(sp_.registers), bytearray(sp_.memory[:65536])
    if pmem[STUB:STUB + STUB_LEN] != stub:
        fl.append('hook wrote the game RAM stubs')
    if pmem[:RAM] != m[:RAM]:
        fl.append('hook wrote the ROM')
    diff = [(i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i]]
    if diff:
        fl.append('registers differ %s' % diff[:4])
        if any(i == 15 for i, a, b in diff):
            c['R add %s %d' % (kind, (ro[15] - rp[15]) & 0x7F)] += 1
    if (nm.nr.get(7, 0) & 3) != speed:
        fl.append('speed not restored')
    lo = max(RAM, sp - (64 if irq is None else 128))
    pmem[lo:sp] = mo[lo:sp]                 # the stack below the entry SP is dead (deeper with the interrupt's)
    pmem[STUB:STUB + STUB_LEN] = mo[STUB:STUB + STUB_LEN]
    if irq is not None:                     # the ROM handler ran once: the frame counter one on (both sides)
        fr = lambda b: b[hwaddr.FRAMES] | b[hwaddr.FRAMES + 1] << 8 | b[hwaddr.FRAMES + 2] << 16
        c['frame counter one on'] += (fr(pmem) - fr(m)) & 0xFFFFFF == 1
    for a, v in patch.psite.items():
        pmem[a] = mo[a]
    if pmem[RAM:] != mo[RAM:]:
        d = [a for a in range(RAM, 65536) if pmem[a] != mo[a]]
        fl.append('memory differs at %d bytes from %04X' % (len(d), d[0]))
    for k in list(nm.c):
        if k.endswith('!'):
            fl.append(k)
    nm.c.clear()
    if kind == 'clear':
        if shown(nm):
            fl.append('sprites left shown at the screen clear')
        model.xs, model.img = [None, None], {}
        c['clears checked'] += 1
        return fl
    rows, addr, bit, solid = rows_of(kind, m, R)
    if kind == 'xor':
        hl, de = R[6] << 8 | R[7], R[4] << 8 | R[5]
        w = lambda a: m[a] | m[a + 1] << 8
        ob = 0 if (hl, de) == (w(XAPOS), w(XAGFX)) else 1
        ids = [SPR_X + ob]
        if model.xs[ob] == (hl, de):
            model.xs[ob], want = None, None
            c['xor erases'] += 1
        else:
            model.xs[ob] = (hl, de)
            want = figure_pixels(rows, addr, bit, solid)
    else:
        ids = model.slot(kind, m[sp] | m[sp + 1] << 8)
        if ids is None:
            c['figures left out (table full)'] += 1
            if nm.attrs != attrs0:
                fl.append('sprites changed for a figure left out')
            return fl
        want = figure_pixels(rows, addr, bit, solid)
    fid = tuple(ids)
    if want is not None and not SCREEN <= addr < SCREEN + SCREEN_SIZE:
        want = None                         # drawn outside the pixel area: no sprite
        c['figures off the screen'] += 1
    if want is None:
        model.img.pop(fid, None)
    else:
        model.img[fid] = want
        for i in ids:                       # drawn last: in front
            model.order.remove(i)
            model.order.append(i)
    hw = {lg: h for h, lg in enumerate(model.order)}
    used = set()
    for f, img in model.img.items():
        hs = [hw[lg] for lg in f]
        used |= set(hs)
        got, bad = sprite_pixels(nm, hs)
        fl += bad
        if got != img:
            wrong = sum(1 for q in img if got.get(q) != img[q]) + len(set(got) - set(img))
            fl.append('sprite pixels differ (%d wanted, %d shown, %d wrong)' % (len(img), len(got), wrong))
            if f == fid and solid and any(v == PAPER and q not in got for q, v in img.items()):
                fl.append('holes inside a figure')
    stray = [h for h in range(128) if h not in used and nm.attrs[h][3] & 0x80]
    if stray:
        fl.append('sprites shown that no figure owns %s' % stray[:4])
    c['%s checked' % kind] += 1
    if want:                              # visible colour cells: every cell holding a figure pixel
        for cx, cy in {(x >> 3, y >> 3) for x, y in want if 0 <= x < 256 and 0 <= y < 192}:
            a = SCREEN + SCREEN_SIZE + 32 * cy + cx
            c['visible colour cells checked'] += 1
            c['visible colour cells holding a figure colour'] += pmem[a] != m[a]
            c['attribute bytes the original plot wrote'] += mo[a] != m[a]
    if want:
        c['figure pixels compared'] += len(want)
        c['paper pixels compared'] += sum(1 for v in want.values() if v == PAPER)
    if depth and want:                      # depth on the hardware numbers the hooks gave (their own ORD table)
        o = patch.syms['ORD']
        ordv = list(nm.page[o:o + NSPR])
        real = lambda f: [ordv.index(lg) for lg in f if lg in ordv]
        mine, me = set(want), real(fid)
        for f0, px0 in model.frame:
            if f0 == fid or f0 not in model.img or not (px0 & mine):
                continue
            c['overlaps checked'] += 1
            r0 = real(f0)
            if me and r0 and min(me) < max(r0):
                fl.append('front/back swapped (a figure drawn later is behind one drawn earlier)')
                break
        model.frame = [(f0, p0) for f0, p0 in model.frame if f0 != fid] + [(fid, mine)]
    c['max sprites shown'] = max(c['max sprites shown'], shown(nm))
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None, first_fail=False, seek=4):
    """Replay the RZX (the original); at every hook site the original and the patched code from the same state.
    stop: the frames every site is checked over; after them the replay goes on (all sites still checked, state kept)
    until each site kind has `seek` checks (sites that first run late), or the recording ends.
    -> (Counter, examples, states)."""
    from . import rzx
    from skoolkit.simutils import IFF
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    nm, stub = setup_machine(patch)
    model = Model()
    st = {'frame': 0, 'seq': None}
    seen = collections.Counter()

    class Caught(Exception):
        pass

    class Done(Exception):
        pass

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))
        if first_fail:
            raise Caught()

    def on_frame_end(sim):
        st['frame'] += 1
        model.frame = []
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)
        if stop and st['frame'] >= stop:
            c['frames'] = st['frame']
            if all(seen[k] >= seek for k in ('fig8', 'fig16', 'fig32', 'xor', 'clear')):
                raise Done()

    def on_pc(pc, sim):
        if pc in INTERIORS:
            if SEQUELS.get(pc) != st['seq']:
                fail('jump into a patched instruction', (pc,))
            st['seq'] = pc if pc in SEQUELS else None
            return
        st['seq'] = pc
        m = bytes(sim.memory[0:65536])
        R = list(sim.registers)
        kind = KIND[pc]
        seen[kind] += 1
        if stop and st['frame'] >= stop:
            c['checked after the quick window'] += 1
        c['IFF on at %s' % kind] += R[IFF] & 1
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), m))
        for f in event(patch, pc, m, R, nm, stub, model, c):
            fail(f.split(' (')[0].split(' %')[0].split(' at ')[0][:60], (pc, f))

    try:
        n, err = rzx.trace(rzx_path, set(KIND) | set(INTERIORS), on_pc, on_frame_end=on_frame_end)
        c['frames'] = n
        if err:
            fail('replay desynchronised', (err[:80],))
    except (Caught, Done):
        pass
    return c, ex, states


# ---------------------------------------------------------------------------------------------------------------------
# unit cases (paths the recording does not reach) and negative controls
# ---------------------------------------------------------------------------------------------------------------------

def _first(states, kinds):
    for pc, lst in states.items():
        if KIND[pc] in kinds and lst:
            return pc, lst[0]
    return None, None


def unit_tests(patch, states):
    """-> Counter; failures end in 'FAIL!'."""
    u = collections.Counter()

    def check(name, ok):
        u[name + (' ok' if ok else ' FAIL!')] += 1
    for pc, lst in states.items():
        for R, m in lst[:2]:
            for speed in range(4):          # every incoming speed: given back on the way out
                nm, stub = setup_machine(patch)
                nm.set_speed(speed)
                fl = event(patch, pc, m, R, nm, stub, Model(), collections.Counter())
                check('%s hook at speed %d' % (KIND[pc], speed), not fl)
    pc, s = _first(states, ('clear',))
    if s:
        R, m = s
        nm, stub = setup_machine(patch)
        for i in range(NSPR):
            nm.attrs[i] = [40, 40, 0, 0x80 | i, 0]
        c = collections.Counter()
        fl = event(patch, pc, m, R, nm, stub, Model(), c)
        check('screen clear with every sprite shown', not fl and c['clears checked'] == 1)
    pc, s = _first(states, ('fig8',))
    if s:
        R, m = s
        nm, stub = setup_machine(patch)
        model = Model()
        sp = R[12]
        for i in range(N8):                 # every entry taken by other calling sites
            key = 0x100 + 2 * i             # not-address: made-up return addresses
            model.tabs['fig8'].append(key)
            o = patch.syms['T8'] + 2 * i
            nm.page[o], nm.page[o + 1] = key & 255, key >> 8
        c = collections.Counter()
        fl = event(patch, pc, m, R, nm, stub, model, c)
        drop = nm.page[patch.syms['V_DROP']]
        check('figure with no free entry left out', not fl and c['figures left out (table full)'] == 1 and drop == 1)
    px, sx = _first(states, ('xor',))
    p8, s8 = _first(states, ('fig8',))
    if sx and s8:
        Rx, mx = sx
        R8, m8 = s8
        nm, stub = setup_machine(patch)
        model = Model()
        c = collections.Counter()
        fl = event(patch, px, mx, Rx, nm, stub, model, c)
        fl2 = event(patch, px, mx, Rx, nm, stub, model, c)
        check('XOR call twice at one place: shown, then hidden', not fl and not fl2 and c['xor erases'] == 1 and not shown(nm))
        fl = event(patch, px, mx, Rx, nm, stub, model, c)
        hl = Rx[6] << 8 | Rx[7]
        m2 = bytearray(m8)                  # the 8 x 16 figure moved onto the XOR object, drawn after it
        m2[POS8], m2[POS8 + 1], m2[BIT8] = hl & 255, hl >> 8, 0x80
        fl2 = event(patch, p8, bytes(m2), R8, nm, stub, model, c)
        check('figure drawn later in front (overlap case)', not fl and not fl2 and c['overlaps checked'] >= 1)
    for pc, lst in sorted(states.items()):  # an IM 1 interrupt inside the hook page, early and late in the hook
        if not lst:
            continue
        R, m = lst[0]
        if not R[IFF_REG] & 1:
            continue
        for after in (-1, -2, -3, 3, 400):
            nm, stub = setup_machine(patch)
            c = collections.Counter()
            fl = event(patch, pc, m, R, nm, stub, Model(), c, irq=after)
            ok = not fl and c['interrupts taken in the hook page'] == 1 and c['ROM interrupt handler runs'] == 1 \
                and c['IFF on after the hook'] == 1 and c['frame counter one on'] == 1
            check('%s hook: an interrupt inside it runs the ROM handler once' % KIND[pc], ok)
    return u


def _broken(patch, what):
    s = patch.syms
    b = bytearray(patch.page)

    def put(sym, new, off=0):
        a = s[sym] + off
        b[a:a + len(new)] = new
    if what == '8 x 16 figures not made':
        put('neg_f8', b'\x00\x00\x00')
    elif what == '16 x 16 figures not made':
        put('neg_f16', b'\x00\x00\x00')
    elif what == '32 x 16 figures not made':
        put('neg_f32', b'\x00\x00\x00')
    elif what == 'XOR objects not made':
        put('neg_fx', b'\x00\x00\x00')
    elif what == 'XOR erase leaves the sprite':
        put('neg_xh', b'\x00\x00\x00')
    elif what == 'screen clear leaves the sprites':
        put('neg_clr', b'\x00\x00\x00')
    elif what == 'speed left at 28 MHz':
        put('spd_f8', b'\x00\x00\x00', 1)
    elif what == 'holes inside a figure':
        for p in ('P8', 'P16', 'P32'):
            put(p, b'\x00', 5)
    elif what == 'front/back swapped':
        put('neg_top', b'\x00\x00\x00')     # no move to the top: the first-use order stays
    elif what == 'interrupt inside a hook not handled':
        put('neg_isr', b'\xC9\x00\x00')     # RET at the page's 0x0038: no handler, interrupts left off
    elif what == 'interrupt moves R':
        assert b[s['p_isr'] + 10] == 0xD6                       # SUB ISR_K -> one less: R one on after the interrupt
        put('p_isr', bytes([b[s['p_isr'] + 11] - 1]), 11)
    return Patch(prof=patch.prof, page_override=b.hex())


NEGATIVES = ('8 x 16 figures not made', '16 x 16 figures not made', '32 x 16 figures not made', 'XOR objects not made',
             'XOR erase leaves the sprite', 'screen clear leaves the sprites', 'speed left at 28 MHz',
             'holes inside a figure', 'front/back swapped', 'interrupt inside a hook not handled',
             'interrupt moves R')


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not any(c['%s checked' % k] for k in ('fig8', 'fig16', 'fig32', 'xor')):
        fails['no figure reached: nothing verified'] = 1
    u = unit_tests(patch, states)
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        res = {}
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=quick, first_fail=True)[0]
            uq = unit_tests(q, states)
            res[nname] = bool({k for k, v in cq.items() if k.endswith('!')} or any(k.endswith('FAIL!') for k in uq))
        runchecks.negatives(runchecks.RUN, res)
        visiblecheck.report(runchecks.RUN, 'at every figure plot, each colour cell holding a figure pixel: the build\'s '
                            'attribute byte after the hook against the byte before the plot (and the original\'s), the '
                            'sprite layer over every figure pixel', c['visible colour cells checked'],
                            c['visible colour cells holding a figure colour'], c['attribute bytes the original plot wrote'],
                            '' if c['attribute bytes the original plot wrote'] else
                            'the figures have no colour of their own in the original: both plotters write pixel bytes '
                            'only (0 attribute writes over every plot), so a figure shows in the ink of the cell it is in')
        missed = [k for k, v in res.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught%s' % (len(NEGATIVES) - len(missed), len(NEGATIVES),
                                               ' (missed: %s)' % ', '.join(missed) if missed else ''))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    say('Verify    : %s  %d frames (%d checks after the quick window), fig8 %d, fig16 %d, fig32 %d, xor %d (%d erases), '
        'clears %d, %d figure pixels (%d paper), visible colour cells %d (figure colour %d, original %d), '
        '%d overlaps, max %d sprites, %d left out, IFF on %s -> %s' % (
            os.path.basename(r), c['frames'], c['checked after the quick window'], c['fig8 checked'], c['fig16 checked'],
            c['fig32 checked'], c['xor checked'], c['xor erases'], c['clears checked'], c['figure pixels compared'],
            c['paper pixels compared'], c['visible colour cells checked'],
            c['visible colour cells holding a figure colour'], c['attribute bytes the original plot wrote'],
            c['overlaps checked'], c['max sprites shown'], c['figures left out (table full)'],
            {k[10:]: v for k, v in c.items() if k.startswith('IFF on')}, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say("Engine    : jasons_gem (figures as sprites over the game's own screen)")
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
