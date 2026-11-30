"""Cauldron II: the differential check (PLAYBOOK 6).

The original replays its recording on the C simulator (rzx.trace). At every hooked routine (a plot, a clipped
plot, the attribute read, the room clear, the screen clear) the machine is copied: the original routine runs to
its caller's return in one simulator, the build's code in a Next model (MMU pages, the alt ROM image, Z80N,
sprite ports) in another. Registers (R excepted: the game never reads it), memory and the hook's state are
compared. The Next model keeps the work page, the pattern pages and the sprite hardware from event to event.

Reference, independent of the hooks:
- figures: every plot's own screen change (new XOR old) toggles its key (graphic, sprite X, y); the key's pixels
  are the bits it changed. After a draw, the sprites the hook wrote must show exactly those pixels, each in the
  colour of its pixel of the graphic (kind colour or colour map); after an erase they must be hidden. Every
  500 frames the whole sprite layer is compared with every live figure.
- attributes: a model delta D (the original's attribute XOR the build's screen does not have): each plot's own
  attribute change goes into D, other writers of a cell set it to 0. The work page's delta must equal D; the
  build's 0xDFEE must return what the original's does (the registers compare does that).
Other writers of the screen are traced: a pixel write into a live figure, or an attribute write into a cell
with D != 0, outside a hooked routine is counted (and fails the run: the overlay assumes none).
"""
import collections

from skoolkit.simutils import A, B, C, D as RD, E, H, L, SP, PC, IFF

from . import cauldron_2 as cc
from .hooklib import CMP

GAME_PAGES = {2: 10, 3: 11, 4: 4, 5: 5, 6: 0, 7: 1}
HOOK_LO, HOOK_HI = cc.ROM_ORG, 0x3D00
CLIP_Y = 32                         # the sprite clip window starts at the play area (setup: NR 0x19)
PANEL_Y = 32                        # a plot at y < 32 is the panel's: left to the screen, no sprite
STACK_FLOOR = 0xFF01 + 26           # the IM 2 table ends at 0xFF00; the handler takes 26 bytes below SP
# screen writers outside the hooked routines: PC -> (register pair of the address, kind)
WRITERS = {0xD4D9: ('HL', 'tile'), 0xD2B2: ('HL', 'row clear'), 0xD4BA: ('HL', 'text attribute'),
           0xD4EE: ('DE', 'attribute copy'), 0xD2A1: ('HL', 'attribute clear'), 0xD2A3: ('DE', 'attribute clear'),
           0xD15A: ('HL', 'panel attribute'), 0xD05E: ('HL', 'room fade pixel clear'),
           0xD07D: ('HL', 'room fade attribute fill')}
COVERED = {0xD049: 'room fade attribute clear'}   # the play area's attributes to 0 just before the hook at 0xD051


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


class Next:
    """The Next a hook sees: 8K pages through the MMU, the alt ROM image in slots 0-1, NextRegs, sprites."""

    def __init__(self, patch):
        from .nextboot import alt_image
        self.alt = bytes(alt_image(patch))
        self.pages = {}
        for b, data in patch.extra_banks.items():
            self.pages[2 * b] = bytearray(data[:8192])
            self.pages[2 * b + 1] = bytearray(data[8192:])
        self.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
        self.nr = {7: 0}
        self.sel = 0
        self.pattern = bytearray(16384)
        self.pidx = 0
        self.attrs = [[0] * 5 for _ in range(128)]
        self.aidx = self.abyte = 0
        self.touched = set()            # sprites whose attributes were written in this event
        self._shown = set()
        self.c = collections.Counter()

    def nextreg(self, reg, v):
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = v
        elif reg == 0x34:
            self.aidx = v & 127
        elif 0x35 <= reg <= 0x39:
            self.attrs[self.aidx][reg - 0x35] = v
            self.touched.add(self.aidx)
        self.nr[reg] = v

    def read_port(self, regs, port):
        if port == 0x253B:
            if self.sel == 7:
                s = self.nr[7] & 3
                return s << 4 | s
            return self.nr.get(self.sel, 0)
        if port == 0x243B:
            return self.sel
        self.c['hook port read %04X!' % port] += 1
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)
        elif port == 0x303B:
            self.pidx = (value & 63) << 8 | (128 if value & 128 else 0)
            self.aidx, self.abyte = value & 127, 0
            self._shown = self.shown_slots()
        elif port & 255 == 0x5B:
            slot = self.pidx >> 8
            if slot in self._shown:
                self.c['pattern upload into a shown slot!'] += 1
            self.pattern[self.pidx] = value
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes uploaded'] += 1
        elif port & 255 == 0x57:
            n = self.aidx
            self.attrs[n][self.abyte] = value
            self.touched.add(n)
            self.abyte += 1
            if self.abyte == 4 and not self.attrs[n][3] & 0x40:
                self.attrs[n][4] = 0
                self.abyte = 5
            if self.abyte == 5:
                self.aidx, self.abyte = (n + 1) & 127, 0
        else:
            self.c['hook port write %04X!' % port] += 1

    def shown_slots(self):
        return {a[3] & 63 for a in self.attrs if a[3] & 0x80}

    def visible(self, n):
        return bool(self.attrs[n][3] & 0x80)

    def sprite_pixels(self, n, out):
        """Opaque pixels of sprite n inside the screen -> out {(x, y): palette index}; bad shapes counted."""
        a = self.attrs[n]
        if not a[3] & 0x80:
            return
        if not a[3] & 0x40 or not a[4] & 0x80 or a[2] & 0xFE or a[4] & 0x3E:
            self.c['sprite %d not a plain 4-bit sprite!' % n] += 1
            return
        p = (a[3] & 63) << 1 | (a[4] >> 6 & 1)
        x0 = (a[0] | (a[2] & 1) << 8) - 32
        y0 = (a[1] | (a[4] & 1) << 8) - 32
        pat = self.pattern[p * 128:p * 128 + 128]
        for i in range(256):
            v = pat[i >> 1] >> (0 if i & 1 else 4) & 15
            if not v:
                continue
            x, y = x0 + (i & 15), y0 + (i >> 4)
            if 0 <= x < 256 and CLIP_Y <= y < 192:
                out.setdefault((x, y), []).append(v)

    def delta(self, a):
        return self.pages[cc.WP][cc.DELTA + a - 0x5800]


class OMem:
    """The original: live memory under an overlay of this event's writes."""

    def __init__(self, get):
        self.get, self.ov = get, {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.ov[a] = v

    def __len__(self):
        return 65536


class PMem:
    """The build: the Next model's MMU over the live memory; the screen's attributes are the original's XOR the
    model delta (what the build's screen holds); writes to game RAM in an overlay."""

    def __init__(self, get, nx, psite, dm):
        self.get, self.nx, self.psite, self.dm = get, nx, psite, dm
        self.ov, self.romw, self.wpw = {}, 0, set()

    def __getitem__(self, a):
        s = a >> 13
        m = self.nx.mmu[s]
        if m == 0xFF:
            return self.nx.alt[a]
        if m != GAME_PAGES.get(s):
            return self.nx.pages[m][a & 0x1FFF]
        v = self.ov.get(a)
        if v is not None:
            return v
        v = self.psite.get(a)
        if v is not None:
            return v
        v = self.get(a)
        if 0x5800 <= a < 0x5B00:
            v ^= self.dm[a - 0x5800]
        return v

    def __setitem__(self, a, v):
        s = a >> 13
        m = self.nx.mmu[s]
        if m == 0xFF:
            self.romw += 1
        elif m != GAME_PAGES.get(s):
            self.nx.pages[m][a & 0x1FFF] = v
            if m == cc.WP:
                self.wpw.add(a & 0x1FFF)
        else:
            self.ov[a] = v

    def __len__(self):
        return 65536


class _Ports:
    def __init__(self):
        self.out = []

    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        self.out.append((port & 0xFF, value))


def _run(sim, ret, sp_end, limit=400000, check=None):
    """Run until PC == ret with SP == sp_end; a HALT runs on (the interrupt is the replay's). False on a runaway."""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while not (R[PC] == ret and R[SP] == sp_end):
        if mem[R[PC]] == 0x76:
            R[PC] = (R[PC] + 1) & 0xFFFF
            continue
        if check is not None and HOOK_LO <= R[PC] < HOOK_HI:
            check(R)
        ops[mem[R[PC]]]()
        n += 1
        if n > limit:
            return False
    return True


def stop_point(kind, get, R):
    sp = R[SP]
    w = lambda a: get(a) | get((a + 1) & 0xFFFF) << 8
    if kind == 'clipped plot':
        return w(sp + 2), (sp + 4) & 0xFFFF
    if kind == 'room fade':                 # the CALL 0xD8B0 at 0xD051, to its return
        return 0xD054, sp
    return w(sp), (sp + 2) & 0xFFFF


def plot_key(kind, get, R):
    """(graphic, sprite X, y) of the plot that starts here."""
    if kind == 'clipped plot':
        g = get((R[SP] + 1) & 0xFFFF)
        return g, 2 * R[E] + 8, R[RD]
    return R[A], ((2 * R[E]) & 255) + 32, R[RD]


def event(patch, kind, pc, get, R, nx, psite, dm, stats=None):
    """One hooked routine, original and build from the same state. -> (failures, original's writes {a: (old, new)},
    build's game-RAM writes {a: new})."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    ret, sp_end = stop_point(kind, get, R)
    fl = []
    o = OMem(get)
    so = machine(Sim, o, list(R), 'o')
    po = _Ports()
    so.set_tracer(po)
    if not _run(so, ret, sp_end):
        fl.append('original did not return')
    p = PMem(get, nx, psite, dm)
    sp = machine(Sim, p, list(R), 'p')
    install(sp, nx.nextreg)
    sp.set_tracer(nx)
    nx.touched = set()
    speed = nx.nr.get(7, 0)
    low = [0x10000]

    def check(Rg):
        if Rg[SP] < low[0]:
            low[0] = Rg[SP]
    try:
        reached = _run(sp, ret, sp_end, check=check)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], {}, {}
    if not reached:
        return ['hook did not return'], {}, {}
    if stats is not None and low[0] < 0x10000:
        stats['lowest SP in a hook'] = min(stats.get('lowest SP in a hook', 0x10000), low[0])
    if low[0] < STACK_FLOOR and low[0] != 0x10000 and R[SP] >= 0xFF00:
        fl.append('stack room: SP %04X in a hook leaves the interrupt under 26 bytes' % low[0])
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, build %02X' % (i, so.registers[i], sp.registers[i]))
            break
    if p.romw:
        fl.append('hook wrote the ROM')
    if nx.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, nx.nr.get(7, 0)))
    if nx.mmu != [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]:
        fl.append('MMU left changed: %s' % nx.mmu)
        nx.mmu = [0xFF, 0xFF, 10, 11, 4, 5, 0, 1]
    top = sp.registers[SP]
    for a in set(o.ov) | set(p.ov):
        if 0 < (top - a) & 0xFFFF <= 64:   # the dead stack below the live SP (the routines' own pushes)
            continue
        if 0x5800 <= a < 0x5B00:
            continue                        # the attribute model below
        vo = o.ov.get(a, get(a))
        vp = p.ov.get(a, get(a))
        if vo != vp:
            fl.append('memory: %04X original %02X, build %02X' % (a, vo, vp))
            break
    # the attribute model: D = original XOR the build's screen, per cell
    cells = {a for a in o.ov if 0x5800 <= a < 0x5B00} | {a for a in p.ov if 0x5800 <= a < 0x5B00}
    for a in cells:
        on = o.ov.get(a, get(a))
        pn = p.ov.get(a, get(a) ^ dm[a - 0x5800])
        dm[a - 0x5800] = on ^ pn
    for off in p.wpw:
        if off < 0x300:
            cells.add(0x5800 + off)
    for a in cells:
        if nx.delta(a) != dm[a - 0x5800]:
            fl.append('delta: %04X work page %02X, model %02X' % (a, nx.delta(a), dm[a - 0x5800]))
            break
    writes = {a: (get(a), v) for a, v in o.ov.items()}
    return fl, writes, p.ov


# ---------------------------------------------------------------------------------------------
# The replay
# ---------------------------------------------------------------------------------------------

def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


class Figures:
    """The reference: live keys and their pixels from the original's own screen changes."""

    def __init__(self, get):
        self.live = {}                      # key -> {screen address: mask}
        self.kinds = None
        self.cmap = None

    def toggle(self, key, writes):
        L = self.live.get(key)
        was = L is not None
        L = dict(L or {})
        for a, (old, new) in writes.items():
            if 0x4000 <= a < 0x5800 and old != new:
                m = L.get(a, 0) ^ old ^ new
                if m:
                    L[a] = m
                else:
                    L.pop(a, None)
        if was:
            self.live.pop(key)
            return 'erase', L               # what is left of it after its erase (should be nothing)
        self.live[key] = L
        return 'draw', L

    def pixels(self, key, get, kinds, cmap, c=None):
        """The figure's pixels inside its own box, each in its colour. A plot whose box runs past column 31 (the
        plain plotter only) wraps its last bytes into other screen lines: those stay the screen's, as the original."""
        g, X, y0 = key
        x0 = X - 32
        w, rows, _ = cc.graphics_entry(get, g)
        out = {}
        for a, m in self.live.get(key, {}).items():
            x, y = screen_xy(a)
            for k in range(8):
                if m >> (7 - k) & 1:
                    ix, iy = x + k - x0, y - y0
                    if 0 <= ix < 8 * w and 0 <= iy < rows:
                        out[(x + k, y)] = cc.pixel_colour(get, g, ix, iy, kinds, cmap)
                    elif c is not None:
                        c['wrapped plot pixels left to the screen'] += 1
        return out


def verify(patch, rzx_path, stop=None, progress=None, collect=0, every=500):
    """-> (Counter, examples[, states]). Failure keys end in '!'."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    sites = {a: s for a, s in cc.SITES.items() if s[2] is not None or s[3] in ('room clear', 'screen clear')}
    kind_of = {0xDF6A: 'plot', 0xDEF2: 'clipped plot', 0xDFEE: 'attribute read', 0xD3C5: 'room clear',
               0xCF5F: 'screen clear', 0xD051: 'room fade'}
    st = {'frame': 0, 'nx': None, 'dm': bytearray(768), 'figs': None, 'get': None, 'kinds': None, 'stats': {}}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def start(sim):
        m = sim.memory
        st['get'] = lambda a: m[a & 0xFFFF]
        if st['nx'] is None:
            nx = st['nx'] = Next(patch)
            st['kinds'] = cc.kind_colours(st['get'])
            st['figs'] = Figures(st['get'])
            c['segments'] += 1

    def on_pc(pc, sim):
        if st['get'] is None:
            start(sim)
        m = sim.memory
        st['get'] = lambda a: m[a & 0xFFFF]
        get, R, nx, dm, figs = st['get'], list(sim.registers), st['nx'], st['dm'], st['figs']
        if pc in COVERED:
            a = R[H] << 8 | R[L]
            if 0x5800 <= a < 0x5B00:
                dm[a - 0x5800] = 0
            return
        if pc in WRITERS:
            reg, wk = WRITERS[pc]
            a = R[H] << 8 | R[L] if reg == 'HL' else R[RD] << 8 | R[E]
            if 0x4000 <= a < 0x5800:
                for key, Lm in figs.live.items():
                    if a in Lm:
                        fail('%s writes over a live figure' % wk, (hex(a), key))
                        Lm.pop(a)
                        break
            elif 0x5800 <= a < 0x5B00:
                if dm[a - 0x5800]:
                    fail('%s writes a painted attribute cell' % wk, (hex(a),))
                    dm[a - 0x5800] = 0
            return
        kind = kind_of[pc]
        c[kind] += 1
        key = plot_key(kind, get, R) if kind in ('plot', 'clipped plot') else None
        if collect and len(states[kind]) < collect and c[kind] % 53 == 1:
            states[kind].append((R, bytes(get(a) for a in range(65536)), bytes(dm)))
        fl, writes, pov = event(patch, kind, pc, get, R, nx, psite, dm, st['stats'])
        for k in fl:
            fail('%s: %s' % (kind, k.split(':')[0]), (key, k))
        if kind == 'plot' and key[2] < PANEL_Y:
            c['%s in the panel (left to the screen)' % kind] += 1
            if nx.touched:
                fail('a panel plot wrote sprites', (key,))
        elif kind in ('plot', 'clipped plot'):
            what, left = figs.toggle(key, writes)
            c['%s %s' % (kind, what)] += 1
            if what == 'erase' and left:
                c['erase left pixels of its figure (overwritten between draw and erase)'] += 1
            check_figure(key, what)
        elif kind in ('room clear', 'screen clear', 'room fade'):
            # the screen clear wipes every figure; the room clear blacks out the play area (rows 4-23: its figures
            # no longer show, and the room is drawn over them next). The panel's plots are never figures.
            figs.live.clear()
            live_cells = sum(cc.geometry(*cc.graphics_entry(get, k[0])[:2])[2] for k in figs.live)
            shown = sum(1 for n in range(128) if nx.visible(n))
            if shown != live_cells:
                fail('%s left %d sprites shown, live figures need %d' % (kind, shown, live_cells))
        for k, v in nx.c.items():
            if k.endswith('!'):
                fail(k[:-1])
        nx.c = collections.Counter({k: v for k, v in nx.c.items() if not k.endswith('!')})

    def check_figure(key, what):
        nx, get = st['nx'], st['get']
        touched = sorted(nx.touched)
        if what == 'draw':
            got = {}
            for n in touched:
                nx.sprite_pixels(n, got)
            want = st['figs'].pixels(key, get, st['kinds'], patch.cmap, c)
            gotc = {p: v[-1] for p, v in got.items()}
            if gotc != want:
                miss = sorted(set(want) - set(gotc))[:3]
                extra = sorted(set(gotc) - set(want))[:3]
                wrong = sorted(p for p in set(want) & set(gotc) if want[p] != gotc[p])[:3]
                fail('figure != its sprites', (key, 'missing', miss, 'extra', extra, 'colour', wrong))
            else:
                c['sprite pixels compared'] += len(want)
        else:
            for n in touched:
                if nx.visible(n):
                    fail('erase left a sprite shown', (key, n))
                    break
        live_cells = sum(cc.geometry(*cc.graphics_entry(get, k[0])[:2])[2] for k in st['figs'].live)
        shown = sum(1 for n in range(128) if nx.visible(n))
        if shown != live_cells:
            fail('sprites shown %d, live figures need %d' % (shown, live_cells), (key, what))

    def full_check(sim):
        st['frame'] += 1
        if progress and st['frame'] % 1000 == 0:
            progress(st['frame'], c)
        if st['nx'] is None or st['frame'] % every:
            return
        nx, get, figs = st['nx'], st['get'], st['figs']
        got = {}
        for n in range(128):
            nx.sprite_pixels(n, got)
        want = {}
        for key in figs.live:
            for p, v in figs.pixels(key, get, st['kinds'], patch.cmap).items():
                want.setdefault(p, set()).add(v)
        c['full checks'] += 1
        if set(got) != set(want) or any(not set(got[p]) <= want[p] for p in got):
            fail('sprite layer != live figures', (len(got), len(want)))
        else:
            c['full-check pixels'] += len(got)
        dm = st['dm']
        if any(nx.delta(0x5800 + i) != dm[i] for i in range(768)):
            fail('work page delta != model')

    pcs = list(kind_of) + list(WRITERS) + list(COVERED)
    frames, err = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=full_check)
    c['frames'] = frames
    if err:
        fail('replay desynchronised', (err[:80],))
    c['lowest SP in a hook'] = st['stats'].get('lowest SP in a hook', 0)
    if st['nx'] is not None:
        c['table overflows'] = st['nx'].pages[cc.WP][cc.NOVER] | st['nx'].pages[cc.WP][cc.NOVER + 1] << 8
        if c['table overflows']:
            fail('figure table overflowed')
    return (c, dict(ex), dict(states)) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# Unit cases: what the recordings do not reach (every graphic, the screen edges, the four CPU speeds, a full figure
# table, the pattern cache running out, the attribute XOR past 0x5AFF, the attribute read with a delta, the clears
# with sprites shown). Each case runs the game's own shifter 0xE047 first, then the plot as the game calls it.
# ---------------------------------------------------------------------------------------------

def _call(mem, pc, regs, sp, limit=2000000):
    """Run the game's own routine pc on mem (a bytearray, written) to its return. -> registers."""
    from skoolkit.simulator import Simulator
    sim = Simulator(mem, {})
    R = sim.registers
    R[:] = regs
    R[SP] = sp - 2
    mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
    R[PC] = pc
    n = 0
    while not (R[PC] == 0xFFF0 and R[SP] == sp):
        if mem[R[PC]] == 0x76:
            R[PC] += 1
            continue
        sim.opcodes[mem[R[PC]]]()
        n += 1
        if n > limit:
            raise RuntimeError('game routine %04X ran away' % pc)
    return list(R)


def plot_case(patch, mem, R0, nx, dm, g, x, y, path, speed, c, tag):
    """Draw then erase graphic g at pixel (x, y) through the plain plotter ('plot') or the clipped body
    ('clipped plot'), in machine state (mem, R0). Checks both events and the sprites. -> failures."""
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    get = lambda a: mem[a & 0xFFFF]
    sp = R0[SP] & 0xFFFF
    if sp < 0xFF40:
        sp = 0xFFE0
    xe = (x // 2) & 255 if path == 'plot' else (x // 2 + 12) & 255
    r = list(R0)
    r[A], r[RD], r[E], r[H], r[L] = g, y, xe, 0x5E, 0xA1
    r = _call(mem, 0xE047, r, sp)                          # the game's shifter: the buffer and B, C
    r[A], r[RD], r[E], r[H], r[L] = g, y, xe, 0x5E, 0xA1
    fl = []
    figs = Figures(get)
    kinds = cc.kind_colours(get)
    for step in ('draw', 'erase'):
        R = list(r)
        R[PC] = 0xDF6A if path == 'plot' else 0xDEF2
        if path == 'plot':
            R[SP] = sp - 2
            mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
        else:                                               # DEE2 pushed AF, then the clipped body
            R[SP] = sp - 4
            mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
            mem[sp - 4], mem[sp - 3] = R[1], g
        nx.nr[7] = speed
        f, writes, pov = event(patch, path, R[PC], get, R, nx, psite, dm)
        fl += ['%s %s: %s' % (tag, step, k) for k in f]
        for a, (old, new) in writes.items():
            mem[a] = new                                    # the original's result: the state the next step sees
        for a in [a for a in range(0x5800, 0x5B00) if dm[a - 0x5800]]:
            pass
        key = plot_key(path, get, R) if path == 'plot' else (g, 2 * xe + 8, y)
        if path == 'plot' and y < PANEL_Y:
            if nx.touched:
                fl.append('%s: a panel plot wrote sprites' % tag)
            continue
        what, left = figs.toggle(key, writes)
        if what == 'draw':
            got = {}
            for n in nx.touched:
                nx.sprite_pixels(n, got)
            gotc = {p: v[-1] for p, v in got.items()}
            want = figs.pixels(key, get, kinds, patch.cmap)
            if gotc != want:
                fl.append('%s: sprites != figure (%d / %d pixels)' % (tag, len(gotc), len(want)))
            c['unit sprite pixels'] += len(want)
        elif any(nx.visible(n) for n in range(128)):
            fl.append('%s: erase left a sprite shown' % tag)
    return fl


def unit_tests(patch, states, quick=False):
    """-> Counter; failures end in '!'."""
    import random
    c = collections.Counter()
    st = states.get('plot') or states.get('clipped plot')
    if not st:
        c['no captured plot state: unit cases not run!'] += 1
        return c
    R0, mem0, dm0 = st[0]
    get0 = lambda a: mem0[a]
    gfx = cc.graphics(get0)
    rnd = random.Random(1)
    fails = []

    def run(tag, fn):
        f = fn()
        c['%s cases' % tag] += 1
        if f:
            c['%s FAIL!' % tag] += 1
            if len(fails) < 8:
                fails.append(f[:2])

    gl = range(len(gfx)) if not quick else range(0, len(gfx), 7)
    # every graphic, both plotters, at the screen's edges, each CPU speed in turn
    for g in gl:
        w, rows, _ = gfx[g]
        spots = [(0, 32, 'clipped plot'), (256 - 8 * w, 191 - rows, 'plot'), (2 * rnd.randrange(0, 100), 40 + rnd.randrange(0, 140 - rows), 'plot'),
                 (-16, 60, 'clipped plot'), (248 - 2 * (g % 4), 100, 'clipped plot'), (60, 24, 'clipped plot'), (100, 185, 'clipped plot')]
        for k, (x, y, path) in enumerate(spots):
            mem = bytearray(mem0)
            nx = Next(patch)
            dm = bytearray(dm0)
            run('plot %s' % path, lambda: plot_case(patch, mem, R0, nx, dm, g, x, y, path, (g + k) % 4, c,
                                                   'g%d %s x%d y%d' % (g, path, x, y)))
    # the attribute XOR past 0x5AFF (a tall painted figure at the bottom), and a panel figure
    for g, x, y in ((31, 100, 180), (80, 40, 175), (116, 200, 189), (1, 72, 19), (54, 8, 13)):
        mem = bytearray(mem0)
        run('plot attribute edge', lambda: plot_case(patch, mem, R0, Next(patch), bytearray(dm0), g, x, y, 'plot', 3, c,
                                                     'edge g%d x%d y%d' % (g, x, y)))
    # a full figure table: 16 figures, then a 17th (the table starts again)
    def full_table():
        mem = bytearray(mem0)
        nx = Next(patch)
        dm = bytearray(dm0)
        fl = []
        for i in range(17):
            fl += plot_case_draw_only(patch, mem, R0, nx, dm, 116 + (i % 3), 16 + 12 * i, 40 + 8 * (i % 10))
        over = nx.pages[cc.WP][cc.NOVER]
        if over != 1:
            fl.append('table full: %d restarts, expected 1' % over)
        if sum(1 for n in range(128) if nx.visible(n)) != cc.geometry(*gfx[116 + 16 % 3][:2])[2]:
            fl.append('table full: sprites shown after the restart')
        return fl
    run('figure table full', full_table)
    # the pattern cache running out: 80 graphics drawn and erased, then drawn again
    def cache_out():
        mem = bytearray(mem0)
        nx = Next(patch)
        dm = bytearray(dm0)
        fl = []
        for g in list(range(23, 103)):
            fl += plot_case(patch, mem, R0, nx, dm, g, 80, 60, 'plot', g % 4, c, 'cache g%d' % g)
        return fl
    run('pattern cache flush', cache_out)
    # the attribute read with a delta in place: random cells, random deltas
    def reads():
        fl = []
        psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        for i in range(40):
            mem = bytearray(mem0)
            nx = Next(patch)
            dm = bytearray(768)
            cell = rnd.randrange(0, 768)
            v = rnd.randrange(1, 256)
            dm[cell] = v
            nx.pages[cc.WP][cc.DELTA + cell] = v
            a = 0x5800 + cell
            third, rowcol = cell >> 8, cell & 255
            scr = 0x4000 | third << 11 | rnd.randrange(8) << 8 | rowcol
            R = list(R0)
            R[H], R[L] = scr >> 8, scr & 255
            R[PC] = 0xDFEE
            sp = 0xFFE0
            R[SP] = sp - 2
            mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
            nx.nr[7] = i % 4
            f, _, _ = event(patch, 'attribute read', 0xDFEE, lambda q: mem[q & 0xFFFF], R, nx, psite, dm)
            fl += ['read %04X: %s' % (a, k) for k in f]
        return fl
    run('attribute read with a delta', reads)
    # the clears with every figure table entry shown
    for kind, pc in (('room clear', 0xD3C5), ('screen clear', 0xCF5F), ('room fade', 0xD051)):
        def clear(kind=kind, pc=pc):
            mem = bytearray(mem0)
            nx = Next(patch)
            dm = bytearray(dm0)
            fl = []
            for i in range(16):
                fl += plot_case_draw_only(patch, mem, R0, nx, dm, 44 + i % 3, 20 + 12 * i, 50 + 7 * i)
            for i in range(768):
                if rnd.random() < 0.2:
                    v = rnd.randrange(1, 256)
                    dm[i] ^= v
                    nx.pages[cc.WP][cc.DELTA + i] ^= v
            if kind == 'room fade':         # as the game reaches it: 0xD049 has just cleared the play area's attributes
                for i in range(0x80, 0x300):
                    mem[0x5800 + i] = 0
                    dm[i] = 0
            psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
            R = list(R0)
            R[PC] = pc
            sp = 0xFFE0
            R[SP] = sp - 2
            mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
            nx.nr[7] = 1
            f, _, _ = event(patch, kind, pc, lambda q: mem[q & 0xFFFF], R, nx, psite, dm)
            fl += ['%s: %s' % (kind, k) for k in f]
            if any(nx.visible(n) for n in range(128)):
                fl.append('%s left sprites shown' % kind)
            if nx.pages[cc.WP][cc.NOVER] or any(nx.pages[cc.WP][cc.LIVE + 8 * i] != 0xFF for i in range(16)):
                fl.append('%s left figure entries' % kind)
            return fl
        run(kind + ' with 16 figures shown', clear)
    for f in fails:
        c['  example: %s' % str(f)[:200]] += 1
    return c


def plot_case_draw_only(patch, mem, R0, nx, dm, g, x, y):
    """One draw (no erase), the original's result left in mem: building a table for a case."""
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    get = lambda a: mem[a & 0xFFFF]
    sp = 0xFFE0
    xe = (x // 2) & 255
    r = list(R0)
    r[A], r[RD], r[E], r[H], r[L] = g, y, xe, 0x5E, 0xA1
    r = _call(mem, 0xE047, r, sp)
    r[A], r[RD], r[E], r[H], r[L] = g, y, xe, 0x5E, 0xA1
    r[PC] = 0xDF6A
    r[SP] = sp - 2
    mem[sp - 2], mem[sp - 1] = 0xF0, 0xFF
    f, writes, _ = event(patch, 'plot', 0xDF6A, get, r, nx, psite, dm)
    for a, (old, new) in writes.items():
        mem[a] = new
    return ['draw g%d: %s' % (g, k) for k in f]


def negative_patches(patch):
    """Broken builds the checks must catch."""
    import copy
    out = []

    def broken(name, sym, new, off=0):
        q = copy.copy(patch)
        a = patch.syms[sym] + off - 0x2000
        page = bytearray(patch.page)
        page[a:a + len(new)] = new
        q.page = bytes(page)
        out.append((name, q))
    broken('clipped erase never hides', 'neg_ehk', b'\0\0\0')
    broken('plain erase never hides', 'neg_ehp', b'\0\0\0')
    broken('attribute XOR into the wrong delta row', 'neg_dlt', bytes([0xC6, 0xA0 - 0x58 + 1]))
    broken('attribute read ignores the delta', 'neg_rd', b'\0')
    broken('clears forget no figure', 'neg_clr', b'\0\0\0')
    broken('an erase taken for a draw', 'neg_era', b'\0\0\0')
    broken('a draw never shown', 'neg_show', b'\xC9\0\0')
    broken('pattern upload skipped', 'neg_up', b'\0\0')
    broken('sprites at y 0', 'neg_y', b'\x7A')
    broken('hidden sprites stay shown', 'neg_hid', b'\xD3\x5B')
    broken('speed left at 28 MHz', 'neg_spo', b'\0\0\0')
    q = copy.copy(patch)
    q.sites = [s for s in patch.sites if s[0] != 0xDFEE]
    out.append(('attribute read site not applied', q))
    return out
