"""Dragontorc (Hewson, 1985, 48K) - engine 'dragontorc': the figures on Layer 2, the scenery on the ULA. Facts and
decisions: games/dragontorc.md; hooks: asm/dragontorc_hooks.asm; every game address: docs/sites/dragontorc.json.

One plotter draws trees and figures alike from a slot (HL) holding a graphic's address: parts of 8-pixel columns, ORed
into the screen or cleared from it by the mode byte. The hook at the twelve CALL sites that can plot a figure sends a
figure's plot (a slot at or above local.slots.figures) into a 1-bit figure plane paged over the screen, runs the game's
own plot there, and writes the pixels that changed to Layer 2 in the figure's colour (one per kind of figure) or
transparent. The scenery's plots go to the ULA as before. The play-area clear also clears the plane and Layer 2; the
figure cell painter's stores are skipped. The game reads the screen only in that plotter's read-modify-write, and the
plot's registers and variables do not depend on the screen, so the game's state is the original's.
"""
import collections
import copy
import hashlib
import os

from . import enginekit, hooklib, hwaddr as HW, sitetable

T = sitetable.load('dragontorc')
PLOT = T.site('plotter.entry')
CALLS = {T.site('local.call.' + n): n for n in (
    'objects.erase', 'objects.draw', 'maroc.erase', 'maroc.draw', 'disc.plot', 'bolt.draw', 'bolt.erase',
    'rise.erase', 'rise.draw', 'soul.erase', 'soul.draw', 'soul.end')}
CLEAR, CLEAR_BODY = T.site('screen.clear'), T.site('local.clear.body')
INK, PAPER, ATTR_NEXT = T.site('local.attr.ink_store'), T.site('local.attr.paper_load'), T.site('local.attr.next')
ATTR_STOP = ATTR_NEXT + 3                       # after the LD A,(nn) that follows: A converges there
MODE, VY, VX = T.site('local.var.mode'), T.site('local.var.y'), T.site('local.var.x')
FIG_LO = T.site('local.slots.figures')
TAIL_ADDR = T.site('start.tail')
PUBLISHER = 'Hewson, 1985'

ROM_ORG = 0x386E                # alt ROM image 1: free ($FF) in the 48K ROM from here to 0x3D00
ALT_PAGE = 24                   # the alt ROM image's page (bank 12)
L2_BANK, L2_PAGE, PLANE_PAGE, PLANE_BANK = 16, 32, 38, 19
SLOT2_PAGE = 10
TRANSP = 0xE3
SHOWN, PAGE = 0x1000, 0x2000   # not-address: the shown copy's offset in the plane page; an 8K page's size
SCREEN, PLANE_END = HW.SCREEN, HW.SCREEN + SHOWN     # slot 2's window: the plane, then its shown copy
ROW_TOP, ROWS_END = 16, 128
CMP = tuple(hooklib.CMP)        # all registers but R, T, MEMPTR: the game never reads R (survey: exec.game_reads_r false)
DEAD = 64                       # bytes below the final SP that may differ: the hook's and the plot's pushes

# one colour per kind of figure (Layer 2 RRRGGGBB); slots by the recording, the rest white (games/dragontorc.md)
# (kind, first and end slot as offsets from local.slots.figures, colour)
KINDS = (('Maroc', 8, 24, 0xFF), ('projected soul', 24, 28, 0x1F), ('disc', 32, 34, 0x1F), ('orb', 34, 36, 0xE7),
         ('question mark, shield', 80, 84, 0x1C), ('bolt', 86, 90, 0x1F), ('fire', 124, 128, 0xE0),
         ('goblin', 128, 132, 0x1C), ('sparks', 218, 226, 0xFC), ('servant', 292, 304, 0xE7))
NCOL = 152                      # the hooks' colour table: slots local.slots.figures .. + 2 x NCOL
DEFAULT_COLOUR = 0xFF
SEQUELS = {CLEAR + 2: CLEAR, INK + 1: INK}      # the original's next instruction after a short displaced one


def load_profile():
    return enginekit.load_profile('dragontorc')


def is_figure(slot):
    return slot >= FIG_LO


def colour(slot):
    for _n, lo, hi, c in KINDS:
        if FIG_LO + lo <= slot < FIG_LO + hi:
            return c
    return DEFAULT_COLOUR


class Patch:
    name = 'Dragontorc figures -> Layer 2 (figure plane under the game\'s own plotter), scenery on the ULA (altrom)'

    def __init__(self, prof=None, rom_code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = self.syms['setup']
        self.hook_page_data = b''
        self.uses_printer_buffer = False
        self.tail_addr = TAIL_ADDR
        self.max_tail = 256
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[PAGE:HW.SCREEN])
        page[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        hp, hc = self.syms['h_plot'], self.syms['h_clear']
        self.sites = [(a, b'\xCD' + PLOT.to_bytes(2, 'little'), b'\xCD' + hp.to_bytes(2, 'little')) for a in sorted(CALLS)]
        self.sites += [(CLEAR, T.expected('screen.clear')[:3], b'\xC3' + hc.to_bytes(2, 'little')),
                       (INK, T.expected('local.attr.ink_store')[:3], b'\xC3' + ATTR_NEXT.to_bytes(2, 'little')),
                       (PAPER, T.expected('local.attr.paper_load')[:3], b'\xC3' + ATTR_NEXT.to_bytes(2, 'little'))]
        self.extra_banks = {}

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dragontorc patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - HW.SCREEN:a - HW.SCREEN + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %04X (%s, expected %s)' % (a, cur.hex(), old.hex()))
        if any(ram[TAIL_ADDR - HW.SCREEN:TAIL_ADDR - HW.SCREEN + 256]):
            raise ValueError('printer buffer is not empty in this snapshot (tail site)')
        for a, old, new in self.sites:
            ram[a - HW.SCREEN:a - HW.SCREEN + len(new)] = new
        B = HW.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:B]), bytes(ram[B:2 * B]), bytes(ram[2 * B:])
        l2 = bytes([TRANSP]) * B
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192), L2_BANK: l2, L2_BANK + 1: l2, L2_BANK + 2: l2,
                            PLANE_BANK: bytes(B)}


# ---------------------------------------------------------------------------------------------------------------------
# The machines of one event: the original over the live replay memory, the patched one with the alt ROM, MMU slots 0
# and 2 and the Next RAM pages the hooks use (Layer 2 and the figure plane), each write kept apart.
# ---------------------------------------------------------------------------------------------------------------------

class _Ov:
    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= HW.SCREEN:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _PMem:
    """The patched machine. pages: {page: bytearray(8192)} the models' Layer 2 and plane; writes to them go to pov."""

    def __init__(self, get, alt, psite, pages):
        self.get, self.alt, self.psite, self.pages = get, alt, psite, pages
        self.ov, self.pov, self.romw = {}, {}, 0
        self.mmu0, self.mmu2 = 0xFF, SLOT2_PAGE

    def _page(self, a):
        if a < PAGE and self.mmu0 != 0xFF:
            return self.mmu0, a
        if SCREEN <= a < SCREEN + PAGE and self.mmu2 != SLOT2_PAGE:
            return self.mmu2, a - SCREEN
        return None

    def __getitem__(self, a):
        pg = self._page(a)
        if pg is not None:
            v = self.pov.get(pg)
            if v is not None:
                return v
            p = self.pages.get(pg[0])
            return p[pg[1]] if p is not None else 0
        if a < HW.SCREEN:
            return self.alt[a]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        pg = self._page(a)
        if pg is not None:
            self.pov[pg] = v
        elif a < HW.SCREEN:
            self.romw += 1
        else:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _Next:
    """NextRegs and ports the hooks use; time in 3.5 MHz T across speed changes."""

    def __init__(self, mem, sim, speed=0):
        self.mem, self.sim, self.nr, self.sel = mem, sim, {7: speed}, 0
        self.ports, self.real, self.t0 = [], 0.0, sim.registers[25]

    def _mult(self):
        return (1, 2, 4, 8)[self.nr[7] & 3]

    def now(self):
        return self.real + (self.sim.registers[25] - self.t0) / self._mult()

    def nextreg(self, reg, v):
        if reg == 7:
            self.real, self.t0 = self.now(), self.sim.registers[25]
        elif reg == 0x50:
            self.mem.mmu0 = v
        elif reg == 0x52:
            self.mem.mmu2 = v
        else:
            self.ports.append(('nr', reg, v))
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == HW.PORT_NEXT_REG_DATA and self.sel == 7:
            s = self.nr[7] & 3
            return s << 4 | s
        if port == HW.PORT_NEXT_REG_SELECT:
            return self.sel
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == HW.PORT_NEXT_REG_SELECT:
            self.sel = value
        elif port == HW.PORT_NEXT_REG_DATA:
            self.nextreg(self.sel, value)
        else:
            self.ports.append((port, value))


class _OPorts:
    def __init__(self):
        self.ports = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.ports.append((port, value))


def _run(sim, stop, sp=None, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[PAGE:HW.SCREEN] = patch.page
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


class Model:
    """What the build's Layer 2 and figure plane must hold: pages {page: bytearray}."""

    def __init__(self):
        self.pages = {L2_PAGE + k: bytearray([TRANSP]) * 8192 for k in range(6)}
        self.pages[PLANE_PAGE] = bytearray(8192)

    def plane(self, a):
        return self.pages[PLANE_PAGE][a - SCREEN]

    def copy(self):
        m = Model.__new__(Model)
        m.pages = {k: bytearray(v) for k, v in self.pages.items()}
        return m


def _xy(a):
    """plane address (0x4000-0x4FFF) -> (x of its first pixel, row)."""
    o = a - SCREEN
    return (o & 31) * 8, ((o >> 5) & 0xC0) | ((o >> 8) & 7) | ((o >> 2) & 0x38)


def expected_after(model, plane_writes, col):
    """{(page, offset): value} the plot must leave: the plane bytes, their shown copy and Layer 2's changed pixels."""
    out = {}
    pl = model.pages[PLANE_PAGE]
    for a, v in plane_writes.items():
        old = pl[a - SCREEN]
        out[(PLANE_PAGE, a - SCREEN)] = v
        out[(PLANE_PAGE, a - SCREEN + SHOWN)] = v
        ch = old ^ v
        if not ch:
            continue
        x, y = _xy(a)
        for k in range(8):
            if ch & (0x80 >> k):
                out[(L2_PAGE + (y >> 5), (y & 31) << 8 | (x + k))] = col if v & (0x80 >> k) else TRANSP
    return out


def event(patch, pc, get, R, model, alt, psite, speed=0, oracle=True):
    """Original and patched from the same state at a site to the common resume point. -> (failures, info dict).
    The model is brought to what the patched build must hold afterwards."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    fl, info = [], collections.Counter()
    sp0 = R[12]
    if pc in CALLS:
        stop, ssp = pc + 3, sp0
    elif pc == CLEAR:
        stop, ssp = CLEAR_BODY, sp0
    else:
        stop, ssp = ATTR_STOP, sp0
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    op = _OPorts()
    so.set_tracer(op)
    if not _run(so, stop, ssp):
        fl.append('original did not reach the resume point')
        return fl, info
    p = _PMem(get, alt, psite, model.pages)
    sp = machine(Sim, p, list(R), 'p')
    nx = _Next(p, sp, speed)
    install(sp, nx.nextreg)
    sp.set_tracer(nx)
    try:
        reached = _run(sp, stop, ssp)
    except Exception as x:                      # a broken hook running away (a negative control)
        fl.append('hook crashed: %s' % str(x)[:80])
        return fl, info
    if not reached:
        fl.append('hook did not reach the resume point')
        return fl, info
    info['T original'] = so.registers[25] - R[25]
    info['time patched'] = nx.now()
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if nx.nr[7] != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, nx.nr[7]))
    if p.mmu0 != 0xFF or p.mmu2 != SLOT2_PAGE:
        fl.append('MMU not restored (slot 0 %02X, slot 2 %02X)' % (p.mmu0, p.mmu2))
    if op.ports or nx.ports:
        fl.append('port or NextReg writes %s %s' % (op.ports[:3], nx.ports[:3]))
    top = sp.registers[12]
    fig = pc in CALLS and is_figure(R[6] << 8 | R[7])
    for a in sorted(set(o.ov) | set(p.ov)):
        if top - DEAD <= a < top:
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if fig and SCREEN <= a < HW.ATTR:
            if a in p.ov:
                fl.append('figure plot wrote the screen at %04X' % a)
                break
            info['screen bytes left to Layer 2'] += vo != get(a)
            continue
        if pc in (INK, PAPER) and HW.ATTR <= a < HW.PRINTER_BUFFER:
            if a in p.ov:
                fl.append('figure cell colour written at %04X' % a)
                break
            info['attribute writes skipped'] += 1
            continue
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    want = {}
    if fig:
        info['figure plots'] += 1
        q = _Ov(lambda a: model.plane(a) if SCREEN <= a < PLANE_END else get(a))
        s3 = machine(Sim, q, list(R), 'q')
        s3.set_tracer(_OPorts())
        if oracle and not _run(s3, stop, ssp):
            fl.append('oracle plot did not return')
        bad = [i for i in CMP if s3.registers[i] != so.registers[i]]
        if bad:
            fl.append('the plot\'s registers depend on the screen (%s)' % bad[:3])
        pw = {a: v for a, v in q.ov.items() if SCREEN <= a < PLANE_END}
        if any(not SCREEN <= a < PLANE_END and q.ov[a] != o.ov.get(a, get(a)) for a in q.ov if not top - DEAD <= a < top):
            fl.append('the plot\'s memory depends on the screen')
        want = expected_after(model, pw, colour(R[6] << 8 | R[7]))
        info['pixels to Layer 2'] += sum(1 for k in want if k[0] != PLANE_PAGE)
    elif pc == CLEAR:
        info['clears'] += 1
        for k in range(8192):
            want[(PLANE_PAGE, k)] = 0
        for y in range(ROW_TOP, ROWS_END):
            for x in range(256):
                want[(L2_PAGE + (y >> 5), (y & 31) << 8 | x)] = TRANSP
    elif pc in CALLS:
        info['scenery plots'] += 1
    nbad = 0
    for key in set(want) | set(p.pov):
        exp = want.get(key, model.pages[key[0]][key[1]] if key[0] in model.pages else 0)
        got = p.pov.get(key, model.pages[key[0]][key[1]] if key[0] in model.pages else 0)
        if exp != got:
            nbad += 1
            if nbad == 1:
                first = 'page %d +%04X: expected %02X, got %02X' % (key[0], key[1], exp, got)
    if nbad:
        fl.append(('Layer 2 or figure plane bytes wrong', '%d bytes, first %s' % (nbad, first)))
    for (pg, off), v in want.items():           # the model follows the expected result, right or wrong
        model.pages[pg][off] = v
    return fl, info


# ---------------------------------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX on the original; an event at every patched site (registers, memory, the plane, Layer 2 against
    the oracle); jumps into patched instructions counted. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    SITE = set(CALLS) | {CLEAR, INK, PAPER}      # every site the engine needs, applied or not (a missing one fails)
    INTER = {a + k for a, old, new in patch.sites for k in range(1, len(new))}
    cnt = collections.Counter()
    states = []

    class H:
        write_filter = set(psite)

        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.model = Model()

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            c['segments'] += 1

        def on_desync(h, *a):
            h.fail('replay desynchronised', a[:2])

        def on_frame(h, n):
            h.frame = n
            if progress and n % 1000 == 0:
                progress(n, c)

        def fail(h, k, info=()):
            c[k + '!'] += 1
            if len(ex[k]) < 5:
                ex[k].append((h.frame,) + tuple(info))

        def get(h, a):
            m = h.mem
            return m.m[a] if hasattr(m, 'm') else m[a]

        def on_write(h, a, v, pc, mem):
            h.fail('game wrote a patch site', ('%04X' % a, '%04X' % pc))

        def before(h, pc):
            if pc in SITE:
                cnt[pc] += 1
                kind = CALLS.get(pc) or {CLEAR: 'clear', INK: 'attr ink', PAPER: 'attr paper'}[pc]
                c['hooks %s' % kind] += 1
                if collect and (pc == CLEAR or (pc in CALLS and c['hooks %s' % kind] % 53 == 1)) and len(states) < collect:
                    states.append((pc, list(h.R), bytes(h.get(a) for a in range(65536)), h.model.copy()))
                fl, info = event(patch, pc, h.get, h.R, h.model, alt, psite)
                c.update(info)
                c['hook time over the original, 3.5 MHz T'] += int(info['time patched'] - info['T original'])
                del c['time patched'], c['T original']
                for k in fl:
                    k, det = k if isinstance(k, tuple) else (k, None)
                    h.fail('%s: %s' % (kind, k), (det,) if det else ())
            elif pc in INTER:
                cnt[pc] += 1

    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop)
    for a in INTER:
        if cnt[a] != (cnt[SEQUELS[a]] if a in SEQUELS else 0):
            c['jump into a patched instruction (%04X)!' % a] += 1
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------------------------------
# Unit cases: what the recording does not reach (sites, slots, edges, speeds), from its own states
# ---------------------------------------------------------------------------------------------------------------------

def _seeded(model, seed):
    """A model with figure pixels already on show (the plane and Layer 2 agreeing), so erases and overlaps are tested."""
    import random
    rnd = random.Random(seed)
    m = model.copy()
    pl = m.pages[PLANE_PAGE]
    for o in range(0x1000):
        y = ((o >> 5) & 0xC0) | ((o >> 8) & 7) | ((o >> 2) & 0x38)
        if not ROW_TOP <= y < ROWS_END or not 2 <= o & 31 < 30:
            continue
        v = rnd.getrandbits(8) & rnd.getrandbits(8)
        pl[o] = pl[o + SHOWN] = v
        x = (o & 31) * 8
        for k in range(8):
            m.pages[L2_PAGE + (y >> 5)][(y & 31) << 8 | (x + k)] = rnd.choice((0xFF, 0x1F, 0xE0)) if v & (0x80 >> k) else TRANSP
    return m


def unit_tests(patch, states):
    """Every CALL site (the three the recording misses included), both sides of the figure-slot boundary, a slot past
    the colour table, x and y at the plotter's clipping edges, both modes, all four CPU speeds, a plane already holding
    figures; the clear with Layer 2 full. Each case: the event's own checks against the oracle."""
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    plots = [s for s in states if s[0] in CALLS][:3]
    clears = [s for s in states if s[0] == CLEAR][:2]
    n = 0
    for pc0, R, mem, model in plots:
        slot0 = R[6] << 8 | R[7]
        for pc in sorted(CALLS):
            for slot in (slot0, FIG_LO - 2, FIG_LO, FIG_LO + 2 * NCOL + 1 if slot0 >= FIG_LO else slot0):
                for x, y in ((120, 60), (0, 40), (7, 111), (224, 112), (231, 250), (232, 60), (0x1F8, 30), (60, 200)):
                    for mode in (0, 1):
                        n += 1
                        m = bytearray(mem)
                        m[pc:pc + 3] = b'\xCD' + PLOT.to_bytes(2, 'little')
                        g = mem[slot0] | mem[slot0 + 1] << 8
                        m[slot], m[slot + 1] = g & 255, g >> 8        # the slot holds the recorded graphic
                        m[VX], m[VX + 1], m[VY], m[MODE] = x & 255, x >> 8, y, mode
                        R2 = list(R)
                        R2[24], R2[6], R2[7] = pc, slot >> 8, slot & 255
                        md = _seeded(model, n) if n % 3 else model.copy()
                        fl, info = event(patch, pc, m.__getitem__, R2, md, alt, psite, speed=n % 4)
                        k = 'plot case'
                        c[k + (' FAIL!' if fl else ' ok')] += 1
                        c['  figure plot cases'] += info['figure plots']
                        c['  scenery plot cases'] += info['scenery plots']
                        if fl and c['  example'] < 3:
                            c['  example'] += 1
                            c['  %04X slot %04X x %d y %d mode %d: %s' % (pc, slot, x, y, mode, fl[:2])] += 1
    for pc0, R, mem, model in clears:
        for speed in range(4):
            md = _seeded(model, speed + 7)
            fl, info = event(patch, CLEAR, mem.__getitem__, list(R), md, alt, psite, speed=speed)
            c['clear case' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 3:
                c['  example'] += 1
                c['  clear speed %d: %s' % (speed, fl[:2])] += 1
    return c


def _broken(patch, sym, off, new):
    q = copy.copy(patch)
    a = patch.syms[sym] + off - PAGE
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_site = copy.copy(patch)
    no_site.sites = [s for s in patch.sites if s[0] != T.site('local.call.objects.draw')]
    no_attr = copy.copy(patch)
    no_attr.sites = [s for s in patch.sites if s[0] != INK]
    return [('figures left to the ULA (slot test never true)', _broken(patch, 'neg_all', 0, b'\0\0')),
            ('figure plot not paged to the plane', _broken(patch, 'neg_map', 0, b'\0\0\0\0')),
            ('plot hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', 1, b'\0\0\0')),
            ('shown copy not updated', _broken(patch, 'neg_shown', 0, b'\0')),
            ('set pixels written transparent', _broken(patch, 'neg_col', 0, b'\0')),
            ('clear leaves Layer 2 black, not transparent', _broken(patch, 'neg_clear', 1, b'\0')),
            ('object draw site not applied', no_site),
            ('cell painter ink store not skipped', no_attr)]


# ---------------------------------------------------------------------------------------------------------------------
# Build and auto
# ---------------------------------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def _neg(args):
    name, q, rzx, stop, states = args
    keys = sorted(k for k, v in verify(q, rzx, stop=stop)[0].items() if k.endswith('!'))
    keys += sorted(k for k in unit_tests(q, states[:4]) if k.endswith('FAIL!'))
    return name, keys


NEG_STOP = 1500                 # frames a broken build is replayed (play starts near frame 290)


def auto(a, z80, name, out, say):
    """nexclash.py auto: plain and Layer 2 builds, boot-checked; with --rzx the replay proof, the unit cases and the
    broken builds (counted with runchecks.negatives)."""
    import concurrent.futures
    from . import runchecks
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    say('Game      : %s' % name)
    say('Engine    : dragontorc (one plotter for scenery and figures; figures on Layer 2 through a figure plane, '
        'scenery on the ULA, figure cell colours skipped)')
    os.makedirs(out, exist_ok=True)
    ok, patch = build(z80, out, name, say)
    rzxs = list(getattr(a, 'rzx', None) or [])
    if not rzxs:
        say('Verify    : not requested; boot evidence only')
    quick = getattr(a, 'quick', None)
    states = []
    for r in rzxs:
        c, ex, got = verify(patch, r, stop=quick, collect=12 if not states else 0)
        states += got
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['figure plots']:
            fails['no figure plot reached: nothing verified'] = 1
        ok = ok and not fails
        runchecks.measured(runchecks.RUN, 'replay events %s' % os.path.basename(r),
                           sum(v for k, v in c.items() if k.startswith('hooks ')), failures=sum(fails.values()))
        say('Verify    : %s  %d frames: %s hook events (%d figure plots, %d scenery plots, %d clears, %d attribute '
            'stores), %d pixels to Layer 2, %d screen bytes left to Layer 2, %d attribute writes skipped; hook time '
            '%+d T at 3.5 MHz (%.2f frames) -> %s' % (
                os.path.basename(r), c['frames'], sum(v for k, v in c.items() if k.startswith('hooks ')), c['figure plots'],
                c['scenery plots'], c['clears'], c['hooks attr ink'] + c['hooks attr paper'], c['pixels to Layer 2'],
                c['screen bytes left to Layer 2'], c['attribute writes skipped'], c['hook time over the original, 3.5 MHz T'],
                c['hook time over the original, 3.5 MHz T'] / 69888, 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        say('            sites: %s' % ', '.join('%s %d' % (k[6:], v) for k, v in sorted(c.items()) if k.startswith('hooks ')))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    if rzxs:
        u = unit_tests(patch, states)
        ufail = {k: v for k, v in u.items() if k.endswith('FAIL!')}
        ok = ok and not ufail and bool(u.get('plot case ok')) and bool(u.get('clear case ok'))
        runchecks.measured(runchecks.RUN, 'unit cases', u.get('plot case ok', 0) + u.get('clear case ok', 0) + sum(ufail.values()),
                           failures=sum(ufail.values()))
        say('Units     : %s' % ', '.join('%s %d' % (k.strip(), v) for k, v in sorted(u.items())))
        negs = negative_patches(patch)
        stop = min(x for x in (quick, NEG_STOP) if x)
        with concurrent.futures.ProcessPoolExecutor(min(len(negs), os.cpu_count() or 1)) as pool:
            res = list(pool.map(_neg, [(n, q, rzxs[0], stop, states) for n, q in negs]))
        outcomes = {n: bool(keys) for n, keys in res}
        runchecks.negatives(runchecks.RUN, outcomes)
        missed = [n for n, v in outcomes.items() if not v]
        ok = ok and not missed
        say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit cases)%s' % (
            len(res) - len(missed), len(res), os.path.basename(rzxs[0]), stop, '; MISSED %s' % missed if missed else ''))
        for n, keys in res:
            say('            %s: %s' % (n, ', '.join(keys)[:160] or 'NOT CAUGHT'))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)
