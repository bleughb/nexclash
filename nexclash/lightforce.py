"""Light Force (Faster Than Light, 1986, 48K): every masked figure as hardware sprites.

The game's plotter still draws each figure into its back buffer; the hook at its masked branch notes the figure.
At the screen update's copy the hook shows the noted figures as sprites, runs the game's own restore so the buffer
holds the scenery alone, runs the game's copier at 28 MHz and waits out the copier's time. The game's memory is the
original's after every update but for the display file. See asm/lightforce_hooks.asm and games/lightforce.md.
"""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
from . import enginekit, hooklib, simpool, z80tonex as zt

CMP = tuple(hooklib.CMP_R)
HOOK_PAGE, ROM_PAGE, BACKUP_PAGE = 24, 25, 26
# site: (original bytes, new opcode, hook symbol, kind, where the original and the hook meet again)
SITES = {0x9A74: ('CD4BD2', 0xCD, 'h_copy', 'copy', 0x9A77),
         0xD959: ('2A08D8', 0xC3, 'h_plot', 'plot', 0xD95C),
         0xD24B: ('3A04B6', 0xC3, 'h_menu', 'menu', 0xD24E)}
# the build with the original graphics: the same CALL, to the hook that only reads the in-game menu's keys
STOCK_SITES = {0x9A74: ('CD4BD2', 0xCD, 'h_stock', 'stock', 0xD24B)}
INTERIORS = (0x9A75, 0x9A76, 0xD95A, 0xD95B, 0xD24C, 0xD24D)
SIGNATURE = {
    0x9A73: 'F3CD4BD2CDB5DDCDC2A7CD619F',
    0xA7C2: 'C325DC',
    0xD24B: '3A04B6FE063A03B630063CFE183801AF',
    0xD2A8: 'DDE5E5D5C5F52A785C2322785CCD',
    0xD80C: 'DDE53203D8ED4306D82204D82100002201D8CB47',
    0xD86B: '21B1B5CBBE23CBBE7E87573A04D892E603C43EDB',
    0xD951: '3A03D8CB47C207DA2A08D83AB2B54F3A04D8E60328010CDDE5DD21A0AF',
    0xDA07: '2A08D83A04D8E603200F3A03D8CB47280BFE01CAACDADDE1C9DDE1C9',
    0xDBBE: 'E5DDE15E2356237E32DEDB3207DCED44C62032E6DB320EDC',
    0xDC25: '21A0AF0E007E23B62819E52346235E16002323237BCB3BCB3BCB3B835F1910FD0C18E279A7280AE12BF5CDBEDBF13D18F321000022A0AFC9',
    0xDE99: '2600292911BC621911AFB5EDA0EDA0EDA07E12C9',
}
PLOT, COPIER, UPDATE_RET, RESTORED = 0xD80C, 0xD24B, 0x9A77, 0x9A7D
LIST, TABLE = 0xAFA0, 0x62BC
ATTR_BUF, PIX_BUF = 0xE500, 0xE800
GROUND = 0x30                   # design line 4: a cell with no colour of its own takes yellow paper
WINDOW = (8, 255, 8, 191)       # what the game's copier fills, and the sprite clip window (setup)
MAXF, MAXP = 48, 96
T_LINE = 224
PUBLISHER = 'Faster Than Light, 1986'
DECISIONS = {'figures': 'every masked figure a sprite, 4 bits a pixel, built from the game\'s graphic, mask and colour bytes',
             'scenery': 'ULA; ground installations, HUD and text unchanged', 'depth': 'plot order, later over earlier',
             'colours': 'the figure\'s own; cells with no colour of their own: yellow', 'mask': 'exact',
             'pace': 'original: the copier\'s time kept by a pace window'}


def load_profile():
    return enginekit.load_profile('lightforce')


def _mem48(snap):
    banks = getattr(snap, 'banks', None)
    return bytes(16384) + banks[5] + banks[2] + banks[0] if banks is not None else bytes(snap.memory)


def is_lightforce(snap):
    if getattr(snap, 'is128', False) or getattr(snap, 'machine', '48K') != '48K':
        return False
    try:
        mem = _mem48(snap)
        return all(mem[a:a + len(v) // 2] == bytes.fromhex(v) for a, v in SIGNATURE.items())
    except (TypeError, IndexError, KeyError):
        return False


def _bank(a):
    return (5, a - 0x4000) if a < 0x8000 else (2, a - 0x8000) if a < 0xC000 else (0, a - 0xC000)


class Patch:
    name = 'Light Force: every masked figure a hardware sprite'
    uses_printer_buffer = False
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000
    tail_addr = 0x5F00          # 0x5F00-0x60DF: zero in the snapshot and the tape, untouched in the recording
    max_tail = 0x1E0

    def __init__(self, source=None, stock=False, lang='en'):
        from .build import rom48
        self.source = str(source) if source else None
        self.stock, self.lang = bool(stock), lang
        if stock:                               # no sprite is ever shown: nothing to set up
            self.name = 'Light Force: the original graphics, with the in-game menu'
            self.setup_call = None
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = bytes.fromhex(h['page'])
        self.ven = bytes.fromhex(h['ven'])
        self.stub_extra = b'' if stock else bytes.fromhex(h['setup'])
        lo, hi = self.syms['ven'], self.syms['ven_end']
        rom = rom48()
        if set(rom[lo:hi]) != {0xFF}:
            raise ValueError('the veneers would overwrite ROM code')
        self.slot1 = (ROM_PAGE, self.syms['regblock'])
        self.altrom = self.altrom0 = (lo, hi)
        self.ram = bytearray(8192)
        self.ram[:len(self.code)] = self.code
        for sym, art in zip(('HOME_ART', 'OPTIONS_ART'), menu_art(lang)):
            at = self.syms[sym] - 0x2000
            if len(art) > 0x380 or any(self.ram[at:at + 0x380]):
                raise ValueError('the in-game menu\'s picture does not fit at %s' % sym)
            self.ram[at:at + len(art)] = art
        self.sites = [(a, bytes.fromhex(old), bytes((op,)) + zt.w16(self.syms[sym]))
                      for a, (old, op, sym, kind, res) in (STOCK_SITES if stock else SITES).items()]
        self._banks()

    def _banks(self):
        """Page 24: code and state, mapped while a hook runs. Page 25: the source of the alt ROM bytes lo..hi."""
        from .build import rom48
        lo, hi = self.altrom
        self.ram[lo - 0x2000:hi - 0x2000] = self.ven
        self.page = bytearray(rom48()[0x2000:0x4000])
        self.page[lo - 0x2000:hi - 0x2000] = self.ven
        # bank 13: page 26 is where the in-game menu keeps the screen while it is up
        self.extra_banks = {HOOK_PAGE // 2: bytes(self.ram) + bytes(self.page), BACKUP_PAGE // 2: bytes(16384)}

    def apply(self, snap):
        if not is_lightforce(snap):
            raise ValueError('Not the supported Light Force release')
        banks = {i: bytearray(snap.banks[i]) for i in snap.banks}
        for a, old, new in self.sites:
            b, at = _bank(a)
            if bytes(banks[b][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[b][at:at + len(new)] = new
        words = translation(_mem48(snap), self.lang)
        for a, old, new in words:
            b, at = _bank(a)
            banks[b][at:at + len(new)] = new
        if words:                               # the start state is the title, already drawn in the release's words
            for a, v in title_redrawn(snap, words).items():
                b, at = _bank(a)
                banks[b][at] = v
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in banks)


def build(source, destination):
    p = Patch(source)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------

class View:
    """64K as the patched game sees it: game RAM, Sinclair's ROM with the veneers, the hook page when mapped."""
    def __init__(self, mem, patch, page):
        self.mem = bytearray(mem)
        self.patch, self.page = patch, page
        self.model = None
        self.romw = 0
        self.other = bytearray(8192)            # what is NOT at 0xC000 now: page 26, or the game's while the menu is up

    def swap(self):
        self.mem[0xC000:0xE000], self.other = self.other, self.mem[0xC000:0xE000]

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(65536)))
        if a >= 0x4000 or a < 0x2000:
            return self.mem[a]
        if self.model.nr.get(0x51, 255) == HOOK_PAGE:
            return self.page[a - 0x2000]
        return self.patch.page[a - 0x2000]

    def __setitem__(self, a, v):
        if a >= 0x4000:
            self.mem[a] = v
        elif a >= 0x2000 and self.model.nr.get(0x51, 255) == HOOK_PAGE:
            self.page[a - 0x2000] = v
        else:
            self.romw += 1


class Model(hooklib.NextModel):
    """hooklib's Next with the sprite state kept between hooks, and the upload check at a 4-bit pattern's size."""
    def __init__(self, sim, st, speed=0):
        super().__init__(sim, speed)
        self.real = st.real                     # the time of day: the line counter's phase differs from hook to hook
        self.nr[0x51] = 255
        self.nr[0x15] = st.layer
        self.nr[0x52], self.nr[0x56] = 10, 0    # a 48K game in a .nex: bank 5 at 0x4000, bank 0 at 0xC000
        self.pattern, self.attrs = st.pattern, st.attrs
        self._shown = None
        self.io = []
        self.uploads = set()
        self.keyboard = None                    # f(high byte of the port) -> the half-row, for the in-game menu's cases
        self.view = None

    def read_port(self, regs, port):
        if port & 255 == 0xFE and self.keyboard is not None:
            return self.keyboard(port >> 8)
        return super().read_port(regs, port)

    def nextreg(self, reg, v):
        if reg == 0x56 and (v == BACKUP_PAGE) != (self.nr.get(0x56) == BACKUP_PAGE):
            self.view.swap()                    # the menu's copy of the screen goes to page 26, not over the game
        if reg == 0x56:
            self.nr[0x56] = v
        return super().nextreg(reg, v)

    def shown4(self):
        if not self.nr.get(0x15, 0) & 1:
            return set()
        return {(a[3] & 63) << 1 | (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80}

    def write_port(self, regs, port, v, *args):
        if port & 255 == 0x5B:
            p = self.pidx >> 7
            if p not in self.uploads:
                self.uploads.add(p)
                if p in self.shown4():
                    self.c['upload into a pattern on show!'] += 1
            self.pattern[self.pidx] = v
            self.pidx = (self.pidx + 1) & 0x3FFF
            self.c['pattern bytes'] += 1
        elif port in (0x243B, 0x253B, 0x303B) or port & 255 == 0x57:
            super().write_port(regs, port, v, *args)
        else:
            self.io.append((port, v))


class State:
    """What persists between hooks: the hook page, the sprite attributes and patterns, the layer switch."""
    def __init__(self, patch):
        self.page = bytearray(patch.ram)
        self.pattern = bytearray(16384)
        self.attrs = [[0] * 5 for _ in range(128)]
        self.layer = 0
        self.real = 0.0                         # real time so far, 3.5 MHz T (the video line follows it)


def _rw():
    from .dizzy6 import _rw_simulator
    return _rw_simulator()


def run_hook(patch, st, mem, regs, stop_pc, stop_sp=None, speed=0, limit=3000000, view=None, on=None, keyboard=None):
    """Run the patched code from regs to stop_pc (and stop_sp). -> (registers, view, model, real T at 3.5 MHz).
    view: go on in an earlier run's memory. on: {pc: f(registers, view)} called before the instruction there.
    keyboard: what the keyboard's half-rows read (keys()), none held without it."""
    v = view or View(mem, patch, st.page)
    s = simpool.machine(_rw(), v, list(regs), 'lightforce-hook')
    m = Model(s, st, speed)
    v.model = m
    m.view = v
    m.keyboard = keyboard
    R = s.registers
    t0 = m.now()
    n = 0
    ops = s.opcodes
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        if on and R[24] in on:
            on[R[24]](R, v)
        ops[v[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('hook did not reach %04X (at %04X)' % (stop_pc, R[24]))
    st.real = m.now()
    st.layer = m.nr.get(0x15, 0)
    return list(R), v, m, m.now() - t0


# ---- the expected picture, read from the game's own data ------------------------------------------------------------

def list_length(mem):
    """Entries in the game's save list (DC25's own walk)."""
    a, n = LIST, 0
    while (mem[a] | mem[a + 1]) and n < 255:
        w, h = mem[a + 2], mem[a + 3]
        a += 6 + (w or 256) * (h + (h >> 3))
        n += 1
    return n


def sprite_colours(a, pairs, ground=GROUND):
    """A graphic cell's attribute -> (ink, paper) as sprite colours, by the plotter's rule DA46."""
    n1, r1, n2, r2 = pairs
    if a == n1:
        a = r1
    elif a == n2:
        a = r2
    elif a & 0xF8 == 0x38:
        a = ground | (a & 7)
    b = 8 if a & 0x40 else 0
    ink, paper = a & 7, a >> 3 & 7
    return (ink | b) if ink else 0, (paper | b) if paper else 0


def figure(mem):
    """The figure the plotter is about to draw at D959 -> (x, y of its first cell on the screen, [(dx, dy, colour)]),
    or None when the game draws nothing (an odd position) or the build leaves it to the ULA (a mask of another size)."""
    gid, mid = mem[0xD807], mem[0xD806]
    xl, yt, wplot = mem[0xD804], mem[0xD805], mem[0xB5B2]
    skip = mem[0xD801] | mem[0xD802] << 8
    if xl & 3:
        return None
    ge, me = TABLE + 4 * gid, TABLE + 4 * mid
    gp, rows, w = mem[ge] | mem[ge + 1] << 8, mem[ge + 2] & 0x7F, mem[ge + 3] & 0x7F
    mp, mrows, mw = mem[me] | mem[me + 1] << 8, mem[me + 2] & 0x7F, mem[me + 3] & 0x7F
    if (rows, w) != (mrows, mw) or not 0 < rows < 7 or not 0 < w < 7:
        return None
    pairs = (mem[0xDA4B], mem[0xDA4F], mem[0xDA53], mem[0xDA57])
    x = 2 * ((xl - 64) & 0xFF) + (4 if wplot != w else 0)
    y = 8 + yt
    # Cut at the top, the masked plotter lowers its height and starts at line 0, but still from the figure's FIRST
    # row (DA23 takes the data pointers as they are; D801 is not used by it): only the first B5B1 / 8 rows are drawn.
    shown = min(rows, mem[0xB5B1] >> 3) if skip else rows
    key = (bytes(mem[gp:gp + rows * 9 * w]), bytes(mem[mp:mp + rows * 8 * w]), rows, w, pairs, shown)
    px = _FIG.get(key)
    if px is None:
        px = []
        for r in range(shown):
            for c in range(w):
                ink, paper = sprite_colours(mem[gp + r * 9 * w + c], pairs)
                for i in range(8):
                    g = mem[gp + r * 9 * w + w + i * w + c]
                    m = mem[mp + (r * 8 + i) * w + c]
                    for b in range(8):                  # DA81: buffer = (buffer AND mask) OR graphic
                        if g & (128 >> b):
                            px.append((8 * c + b, 8 * r + i, ink))
                        elif not m & (128 >> b):
                            px.append((8 * c + b, 8 * r + i, paper))
        if len(_FIG) < 4000:
            _FIG[key] = px
    return x, y, px


_FIG = {}


def expected_layer(figs):
    """Figures in plot order -> {(x, y): colour}: later over earlier, inside the window."""
    x0, x1, y0, y1 = WINDOW
    out = {}
    for f in figs:
        if f is None:
            continue
        fx, fy, px = f
        for dx, dy, v in px:
            x, y = fx + dx, fy + dy
            if x0 <= x <= x1 and y0 <= y <= y1:
                out[(x, y)] = v
    return out


_PAT = {}


def sprite_layer(st, problems=None):
    """The sprite layer the hardware state gives -> {(x, y): colour}, inside the clip window; sprite 127 on top."""
    x0, x1, y0, y1 = WINDOW
    out = {}
    if not st.layer & 1:
        return out
    for n, a in enumerate(st.attrs):
        if not a[3] & 0x80:
            continue
        if problems is not None and (a[2] & 0xFE or not a[3] & 0x40 or a[4] & 0xBF != 0x80):
            problems.append('sprite %d: attributes %s are not a plain 4-bit sprite' % (n, a))
        p = (a[3] & 63) << 8 | (128 if a[4] & 0x40 else 0)
        raw = bytes(st.pattern[p:p + 128])
        px = _PAT.get(raw)
        if px is None:
            px = [(c, r, v) for r in range(16) for c in range(16)
                  for v in ((raw[r * 8 + c // 2] >> 4) if not c & 1 else (raw[r * 8 + c // 2] & 15),) if v != 8]
            if len(_PAT) < 4000:
                _PAT[raw] = px
        sx, sy = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        for c, r, v in px:
            x, y = sx + c, sy + r
            if x0 <= x <= x1 and y0 <= y <= y1:
                out[(x, y)] = v
    return out


_COPY = {}


def copier_map(mem):
    """Which buffer byte the game's copier puts at each display file byte, for this state's scroll position
    (B603, B604): learned from the copier itself, run twice on a buffer of tags. -> [index into E500-FFFF or None]"""
    from skoolkit.simulator import Simulator
    key = (mem[0xB603], mem[0xB604])
    got = _COPY.get(key)
    if got is None:
        res = []
        for shift, fill in ((0, 0x00), (8, 0xFF)):
            m = bytearray(mem)
            m[ATTR_BUF:0x10000] = bytes((j >> shift) & 255 for j in range(0x10000 - ATTR_BUF))
            m[0x4000:0x5B00] = bytes((fill,)) * 0x1B00
            m[0x5D00:0x5D02] = b'\x00\x00'                    # the return address: 0x0000
            s = simpool.machine(Simulator, list(m), None, 'lightforce-copier')
            s.registers[24], s.registers[12] = COPIER, 0x5D00
            n = 0
            while s.registers[24] != 0 and n < 200000:
                s.opcodes[s.memory[s.registers[24]]]()
                n += 1
            res.append(bytes(s.memory[0x4000:0x5B00]))
        lo, hi = res
        got = [None if h == 0xFF else (l | h << 8) for l, h in zip(lo, hi)]
        _COPY[key] = got
    return got


# ---- the replay proof ------------------------------------------------------------------------------------------------

def _patched(mem, patch):
    p = bytearray(mem)
    for a, old, new in patch.sites:
        p[a:a + len(new)] = new
    return p


def _regs_differ(want, got):
    return [i for i in CMP if (bool(want[i]) != bool(got[i]) if i == 26 else want[i] != got[i])]


def _step_r(r, n=1):
    return (r & 0x80) | ((r + n) & 0x7F)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original recording. At every changed site the hook runs on a copy of the original's state:
    - D959 (a masked figure) and D24B (a copy outside the update): every register with R and all 48K RAM against the
      original instruction's effect (D24B: but 32 bytes of dead stack); the sprite layer off after D24B;
    - 9A74 (the update's copy): every register with R against the original's copier call; all 48K RAM against it,
      but the buffer, which must be the original's after ITS restore (9A7D), the display file, which must be the game's
      copier applied to that buffer, and 32 bytes of dead stack; then both run on to 9A7D, where all RAM but the
      display file is the original's again; the sprite layer against the figures the original plotted since its last
      copy, drawn by an independent reading of the game's graphic, mask and colour bytes.
    The CPU speed, the MMU, port writes and ROM writes are checked at every hook, and the time each update's hooks
    add against the original's (the pace)."""
    from .rzx import trace
    from skoolkit.cmiosimulator import CMIOSimulator       # the original's time on a 48K: memory contention included
    c = Counter()
    examples = defaultdict(list)
    states = []
    st = State(patch)
    figs = []
    pace = {'sum': 0.0, 'n': 0, 'abs': 0.0}
    frame = [0]

    def on_frame_end(sim):
        frame[0] += 1

    def fail(key, detail):
        c[key + '!'] += 1
        if len(examples[key]) < 4:
            examples[key].append(detail)

    def common(kind, pc, model, v):
        if model.nr.get(0x51) != 255:
            fail('MMU not restored', {'pc': hex(pc)})
        if model.nr[7] != 0:
            fail('clock differs', {'pc': hex(pc), 'value': model.nr[7]})
        if model.io:
            fail('extra port writes', {'pc': hex(pc), 'io': model.io[:4]})
        if v.romw:
            fail('hook wrote the ROM', {'pc': hex(pc), 'writes': v.romw})
        for k, n in model.c.items():
            if k.endswith('!'):
                fail(k[:-1], {'pc': hex(pc), 'n': n})
        c['pattern bytes uploaded'] += model.c['pattern bytes']
        c['hooks'] += 1
        c['hooks ' + kind] += 1
        c['R comparisons'] += 1

    def ram_differs(expected, actual, kind, pc, key='48K RAM differs'):
        if actual != expected:
            bad = [a + 0x4000 for a, (x, y) in enumerate(zip(expected, actual)) if x != y]
            fail(key, {'pc': hex(pc), 'kind': kind, 'count': len(bad), 'addresses': [hex(x) for x in bad[:8]]})
        c['48K bytes compared'] += len(expected)

    def on_pc(pc, sim):
        if pc in INTERIORS:
            fail('jump into a changed instruction', {'pc': hex(pc)})
            return
        regs = list(sim.registers)
        mem = bytes(sim.memory)
        old, op, sym, kind, resume = SITES[pc]
        if pc == COPIER and (mem[regs[12]] | mem[(regs[12] + 1) & 0xFFFF] << 8) == UPDATE_RET:
            return                                              # the update's copy: its event is the CALL at 9A74
        if mem[pc:pc + 3] != bytes.fromhex(old):
            fail('site bytes changed', {'pc': hex(pc)})
            return
        if collect and sum(1 for x in states if x[0] == pc) < collect and (kind != 'copy' or list_length(mem)):
            states.append((pc, regs, mem))
        pm = _patched(mem, patch)
        st.real = float(frame[0] * 69888 + regs[25])            # the hook starts where the original is in its frame
        if kind in ('plot', 'copy') and regs[26]:
            fail('interrupts on at an update hook', {'pc': hex(pc)})
        if kind != 'copy':
            want = list(regs)
            want[24], want[15] = resume, _step_r(regs[15])
            if kind == 'plot':
                want[7], want[6] = mem[0xD808], mem[0xD809]     # LD HL,(D808)
                t_orig = 16
            else:
                want[0] = mem[0xB604]                           # LD A,(B604)
                t_orig = 13
            got, v, model, t = run_hook(patch, st, pm, regs, resume)
            bad = _regs_differ(want, got)
            if bad:
                fail('registers differ', {'pc': hex(pc), 'reg': bad[:6], 'orig': [want[i] for i in bad[:6]], 'got': [got[i] for i in bad[:6]]})
            expected = bytearray(pm[0x4000:])
            actual = bytearray(v.mem[0x4000:])
            if kind == 'menu':
                sp = regs[12]
                expected[sp - 32 - 0x4000:sp - 0x4000] = actual[sp - 32 - 0x4000:sp - 0x4000]
                if st.layer & 1:
                    fail('sprite layer left on at a copy outside the update', {'pc': hex(pc)})
                c['copies outside the update'] += 1
            else:
                figs.append(figure(mem))
                c['figures'] += 1
            ram_differs(expected, actual, kind, pc)
            pace['sum'] += t - t_orig
            common(kind, pc, model, v)
            return
        # ---- the update's copy
        sp = regs[12]
        ref = simpool.machine(CMIOSimulator, list(mem), regs, 'lightforce-ref')
        R = ref.registers
        n = 0
        while n == 0 or R[24] != UPDATE_RET or R[12] != sp:
            ref.opcodes[ref.memory[R[24]]]()
            n += 1
        want = list(R)
        ref_copy = bytes(ref.memory[0x4000:0x10000])
        t_orig = R[25] - regs[25]
        while R[24] != RESTORED or R[12] != sp:
            ref.opcodes[ref.memory[R[24]]]()
        want2 = list(R)
        ref_rest = bytes(ref.memory[0x4000:0x10000])
        cmap = copier_map(mem)
        buf0 = mem[ATTR_BUF:]
        if any(ref_copy[i] != (buf0[j] if j is not None else mem[0x4000 + i]) for i, j in enumerate(cmap)):
            fail('copier model disagrees with the original copy', {'pc': hex(pc)})
        got, v, model, t = run_hook(patch, st, pm, regs, UPDATE_RET, sp)
        bad = _regs_differ(want, got)
        if bad:
            fail('registers differ', {'pc': hex(pc), 'reg': bad[:6], 'orig': [want[i] for i in bad[:6]], 'got': [got[i] for i in bad[:6]]})
        actual = bytearray(v.mem[0x4000:])
        expected = bytearray(ref_copy)
        for a, old_, new in patch.sites:
            expected[a - 0x4000:a - 0x4000 + len(new)] = new
        expected[sp - 32 - 0x4000:sp - 0x4000] = actual[sp - 32 - 0x4000:sp - 0x4000]
        buf1 = ref_rest[ATTR_BUF - 0x4000:]
        expected[ATTR_BUF - 0x4000:] = buf1                      # the scenery alone: the original after its restore
        for i, j in enumerate(cmap):
            if j is not None:
                expected[i] = buf1[j]
        ram_differs(expected, actual, kind, pc)
        c['display bytes compared'] += sum(j is not None for j in cmap)
        # the sprite layer against the figures the original drew
        n_list = list_length(mem)
        if n_list != len(figs):
            c['copies where the game\'s list and the plots since the last copy differ'] += 1
        shown = [f for f in (figs[-n_list:] if n_list else [])]
        problems = []
        layer, model_layer = sprite_layer(st, problems), expected_layer(shown)
        if not st.layer & 1:
            fail('sprite layer off after the update\'s copy', {'pc': hex(pc)})
        for p in problems[:2]:
            fail('unexpected sprite attributes', {'pc': hex(pc), 'what': p})
        if layer != model_layer:
            diff = [k for k in set(layer) | set(model_layer) if layer.get(k) != model_layer.get(k)]
            fail('sprite layer differs from the figures', {'pc': hex(pc), 'pixels': len(diff), 'figures': len(shown),
                                                             'ex': [(k, layer.get(k), model_layer.get(k)) for k in sorted(diff)[:6]]})
        c['sprite pixels compared'] += len(model_layer)
        c['figures compared'] += sum(f is not None for f in shown)
        c['copies'] += 1
        nspr = sum(1 for a in st.attrs if a[3] & 0x80)
        c['most sprites on show'] = max(c['most sprites on show'], nspr)
        del figs[:]
        common(kind, pc, model, v)
        # pace: the update's hooks against the original instructions they replace
        pace['sum'] += t - t_orig
        pace['n'] += 1
        pace['abs'] = max(pace['abs'], abs(pace['sum']))
        pace.setdefault('first', frame[0])
        pace['last'] = frame[0]
        # on to the game's own restore: all RAM but the display file is the original's again
        got2, v, model, t2 = run_hook(patch, st, None, got, RESTORED, sp, view=v)
        bad = _regs_differ(want2, got2)
        if bad:
            fail('registers differ after the game\'s restore', {'pc': hex(pc), 'reg': bad[:6]})
        actual = bytearray(v.mem[0x5B00:])
        expected = bytearray(ref_rest[0x1B00:])
        for a, old_, new in patch.sites:
            expected[a - 0x5B00:a - 0x5B00 + len(new)] = new
        expected[sp - 32 - 0x5B00:sp - 0x5B00] = actual[sp - 32 - 0x5B00:sp - 0x5B00]
        ram_differs(expected, actual, kind, pc, 'RAM differs after the game\'s restore')
        c['updates back at the original\'s RAM'] += 1
        if progress and c['copies'] % 200 == 0:
            progress(c)

    frames, err = trace(str(rzx_path), set(SITES) | set(INTERIORS), on_pc, stop, on_frame_end=on_frame_end)
    c['frames'] = frames
    if err:
        fail('recording desynced', err)
    if pace['n']:
        # The pace window counts in sixteenths of a line, so an update can be a few T out either way. What is judged is
        # the mean: a quarter of a line an update (an update is about 1,070 lines) fails. The furthest point is reported.
        drift = pace['sum'] / pace['n'] / T_LINE
        c['pace: mean lines an update gains (+) or loses (-), x1000'] = int(round(-drift * 1000))
        c['pace: furthest from the original at any copy, lines x10'] = int(round(pace['abs'] / T_LINE * 10))
        if pace['n'] > 1 and pace['last'] > pace['first']:
            period = (pace['last'] - pace['first']) * 312 / (pace['n'] - 1)
            c['pace: lines an update in the original'] = int(round(period))
            c['pace: build faster (+) or slower (-) than the original, parts per million'] = int(round(-drift / period * 1e6))
        if abs(drift) > 0.25:
            fail('pace drifts', {'lines an update': round(drift, 3)})
    return (c, dict(examples), states) if collect else (c, dict(examples))


# ---- unit tests: what the recording does not reach --------------------------------------------------------------------

# Masked pairs (graphic, mask) the recording draws, the one pair it never draws, and the three masks it never uses
# (paired below with a graphic of the same size, to run the build's path for their sizes).
PAIRS = [(0x01, 0x02), (0x04, 0x05), (0x06, 0x07), (0x08, 0x09), (0x0A, 0x0B), (0x0C, 0x0D), (0x0F, 0x10), (0x14, 0x15),
         (0x16, 0x17), (0x1B, 0x17), (0x1C, 0x17), (0xB8, 0xB9), (0xBA, 0xBB), (0x0E, 0x11), (0x7E, 0x7F), (0x7B, 0x7D),
         (0x7C, 0x7D), (0xBC, 0xB2), (0xC1, 0xCB), (0xC2, 0xB2), (0xC3, 0xC9), (0xC4, 0xCA), (0x12, 0x13)]
UNSEEN_MASKS = (0xAF, 0xB0, 0xB1)
STACK = 0x5D40


def _entry(mem, n):
    e = TABLE + 4 * n
    return mem[e] | mem[e + 1] << 8, mem[e + 2] & 0x7F, mem[e + 3] & 0x7F, mem[e + 2] & 0x80


def unit_pairs(mem):
    out = list(PAIRS)
    for m in UNSEEN_MASKS:
        _, rows, w, _ = _entry(mem, m)
        g = next((n for n in range(256) if n != m and not _entry(mem, n)[3] and _entry(mem, n)[1:3] == (rows, w)
                  and _entry(mem, n)[0] and (n, m) not in out), None)
        if g is not None:
            out.append((g, m))
    return out


def _call(mem, addr, regs, limit=600000):
    """The original code: CALL addr with these registers on a copy of mem -> (memory, registers)."""
    from skoolkit.simulator import Simulator
    m = list(mem)
    r = list(regs)
    r[12] = STACK - 2
    m[STACK - 2] = m[STACK - 1] = 0
    r[24] = addr
    s = simpool.machine(Simulator, m, r, 'lightforce-call')
    R = s.registers
    n = 0
    while R[24] != 0 or R[12] != STACK:
        s.opcodes[s.memory[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('original routine %04X did not return' % addr)
    return bytes(s.memory), list(R)


def _plot_regs(regs, kind, g, m, l, h):
    r = list(regs)
    r[0], r[2], r[3], r[6], r[7] = kind, g, m, h, l
    return r


def _screen_pixels(mem):
    """The display file inside the window -> {(x, y): (bit, attribute)}"""
    x0, x1, y0, y1 = WINDOW
    out = {}
    for y in range(y0, y1 + 1):
        row = 0x4000 + ((y & 0xC0) << 5) + ((y & 7) << 8) + ((y & 0x38) << 2)
        arow = 0x5800 + (y >> 3) * 32
        for cx in range(x0 >> 3, (x1 >> 3) + 1):
            b, a = mem[row + cx], mem[arow + cx]
            for k in range(8):
                out[(cx * 8 + k, y)] = (b >> (7 - k) & 1, a)
    return out


def _clean(mem, regs, fill):
    """A state with an empty save list (the game's own restore run), the buffer's pixels all `fill`, its attributes
    all the ground colour."""
    m, _ = _call(mem, 0xDC25, regs)
    m = bytearray(m)
    m[ATTR_BUF:PIX_BUF] = bytes((GROUND,)) * (PIX_BUF - ATTR_BUF)
    m[PIX_BUF:0x10000] = bytes((fill,)) * (0x10000 - PIX_BUF)
    return bytes(m)


def truth(mem, regs, plots):
    """What the ORIGINAL shows for these plots over a plain yellow ground, read off its own screen: the plots run on a
    buffer of clear pixels and on one of set pixels, each copied to the screen by the game's copier. A pixel is a
    figure's where the two screens agree; its colour is the screen's.
    -> ({(x, y): sprite colour}, {(x, y): the pixel's bit}, memory after the copy)"""
    scr = []
    for fill in (0x00, 0xFF):
        m = _clean(mem, regs, fill)
        for p in plots:
            m, _ = _call(m, PLOT, _plot_regs(regs, *p))
        m, _ = _call(m, COPIER, regs)
        scr.append(_screen_pixels(m))
        if fill == 0:
            first = m
    out, bits = {}, {}
    for xy, (bit, a) in scr[0].items():
        if scr[1][xy][0] == bit:
            c = a & 7 if bit else a >> 3 & 7
            out[xy] = (c | (8 if a & 0x40 else 0)) if c else 0
            bits[xy] = bit
    return out, bits, first


def _at_d959(mem, regs, p):
    """The original plotter up to D959 for this plot -> (x, y of the figure's first cell on the screen,
    {(cell column, cell row): (ink, paper)} by the figure's own cells), or None when it draws no figure."""
    from skoolkit.simulator import Simulator
    mm = list(mem)
    r = _plot_regs(regs, *p)
    r[12], r[24] = STACK - 2, PLOT
    mm[STACK - 2] = mm[STACK - 1] = 0
    s = simpool.machine(Simulator, mm, r, 'lightforce-call')
    R = s.registers
    for _ in range(600000):
        if R[24] == 0 and R[12] == STACK:
            return None
        if R[24] == 0xD959:
            f = figure(s.memory)
            if f is None:
                return None
            gp, rows, w, _ = _entry(s.memory, s.memory[0xD807])
            pairs = tuple(s.memory[q] for q in (0xDA4B, 0xDA4F, 0xDA53, 0xDA57))
            return f[0], f[1], {(c, rr): sprite_colours(s.memory[gp + rr * 9 * w + c], pairs)
                                for rr in range(rows) for c in range(w)}
        s.opcodes[s.memory[R[24]]]()
    return None


def patched_plots(patch, mem, regs, plots, st=None, clean=True, speed=0, pokes=None):
    """The BUILD: the same plots through the changed plotter, then the update's copy. -> (state, view, problems)
    pokes: the four colour bytes at C4D9 for each plot."""
    st = st or State(patch)
    m = _clean(mem, regs, 0x00) if clean else mem
    pm = _patched(m, patch)
    bad = []
    v = None
    for i, p in enumerate(plots):
        if pokes:
            pm[0xC4D9:0xC4DD] = pokes[i]
        r = _plot_regs(regs, *p)
        r[12], r[24] = STACK - 2, PLOT
        pm[STACK - 2] = pm[STACK - 1] = 0
        got, v, model, t = run_hook(patch, st, pm, r, 0, STACK, speed=speed, view=v)
        bad += [k for k in model.c if k.endswith('!')] + (['hook wrote the ROM'] if v.romw else [])
        pm = v.mem
    r = list(regs)
    r[12], r[24] = STACK, 0x9A74
    got, v, model, t = run_hook(patch, st, pm, r, UPDATE_RET, STACK, speed=speed, view=v)
    bad += [k for k in model.c if k.endswith('!')] + (['hook wrote the ROM'] if v.romw else [])
    if model.nr[7] != speed:
        bad.append('clock not restored')
    if model.nr.get(0x51) != 255:
        bad.append('MMU not restored')
    return st, v, bad


def unit_cases(mem):
    """(name, type, graphic, mask, L, H) for every pair at the positions the recording never has."""
    out = []
    for g, m in unit_pairs(mem):
        _, rows, w, _ = _entry(mem, g)
        if not rows or not w:
            continue
        for name, px, yt in (('aligned', 120, 80), ('shifted 4', 124, 80), ('odd position', 122, 80), ('left edge', 8, 0),
                             ('hidden column', 0, 80), ('right edge', 256 - 8 * w, 184 - 8 * rows), ('one column over', 264 - 8 * w, 80),
                             ('bottom cut', 120, 176), ('top cut, whole row', 120, -8), ('top cut, part row', 124, -4),
                             ('top cut, two rows', 120, -16), ('below the area', 120, 200)):
            l, h = 64 + 2 * w + px // 2, (320 - yt - 4 * rows) // 2
            if 0 <= l < 256 and 0 <= h < 256:
                out.append((name, 0, g, m, l, h))
        l, h = 64 + 2 * w + 60, (320 - 80 - 4 * rows) // 2
        out.append(('mirrored', 0x80, g, m, l, h))
        out.append(('second colour table', 2, g, m, l, h))
    return out


def unit_tests(patch, states, neg=True):
    """1. Every hook from captured states at the four incoming clocks and five R phases: registers with R, the clock,
          the MMU (the ABI matrix).
       2. The copy outside the update with every sprite on show: the layer goes off (hooklib.hide_cases).
       3. Every masked pair, the unseen ones included, at positions the recording never has (edges, the three ways the
          plotter cuts a figure, the 4-pixel shift, the positions where the game draws nothing, mirrored, the second
          colour table): the sprite layer against what the ORIGINAL shows over a plain ground (truth()), the screen
          against the ground alone, the rest of RAM against the original's.
       4. Guards: figures noted before the game emptied its list are not shown; the note list filling up; the pattern
          cache changing generation, and running out of room."""
    from skoolkit.simulator import Simulator
    c = Counter()

    def bad(key, detail=None):
        c[key + '!'] += 1
        if detail is not None and c['  example'] < 6:
            c['  example'] += 1
            c['  %s: %s' % (key, str(detail)[:160])] += 1
    # 1. the ABI matrix
    for pc, regs, mem in states:
        old, op, sym, kind, resume = SITES[pc]
        pm = _patched(mem, patch)
        for speed in range(4):
            for refresh in (0, 1, 127, 128, 255):
                rr = list(regs)
                rr[15] = refresh
                sp = rr[12]
                ref = simpool.machine(Simulator, list(mem), rr, 'lightforce-unit')
                n = 0
                while n == 0 or ref.registers[24] != resume or ref.registers[12] != (sp if kind == 'copy' else ref.registers[12]):
                    ref.opcodes[ref.memory[ref.registers[24]]]()
                    n += 1
                st = State(patch)
                got, v, model, t = run_hook(patch, st, pm, rr, resume, sp if kind == 'copy' else None, speed=speed)
                if _regs_differ(ref.registers, got):
                    bad('ABI: registers differ', (kind, speed, refresh, _regs_differ(ref.registers, got)))
                if model.nr[7] != speed:
                    bad('ABI: incoming clock not restored', (kind, speed))
                if model.nr.get(0x51) != 255:
                    bad('ABI: MMU not restored', (kind, speed))
                c['ABI cases'] += 1
    # 2. hide
    menu = [s for s in states if SITES[s[0]][3] == 'menu']

    def hide(pc, state, speed):
        _, regs, mem = state
        st = State(patch)
        st.layer = 1
        for a in st.attrs:
            a[:] = [40, 40, 0, 0xC0, 0x80]
        got, v, model, t = run_hook(patch, st, _patched(mem, patch), regs, SITES[pc][4], speed=speed)
        return ([] if model.nr[7] == speed else ['clock']), ([] if not st.layer & 1 else list(range(128)))
    if menu:
        c.update(hooklib.hide_cases(menu, {COPIER: 'copy outside the update'}, hide))
    # 3. positions and pairs against the original
    base = next((s for s in states if SITES[s[0]][3] == 'copy'), None)
    if base is None:
        c['no captured update: the position, pair and guard cases did not run!'] += 1
        return c
    _, regs, mem = base
    ground, _ = _call(_clean(mem, regs, 0x00), COPIER, regs)
    ground = _screen_pixels(ground)
    for name, kind, g, m, l, h in unit_cases(mem):
        try:
            want, bits, after = truth(mem, regs, [(kind, g, m, l, h)])
        except AssertionError:                  # 82/AF shifted: the ORIGINAL plotter never returns (48 wide, shifted)
            c['position cases the original itself does not return from'] += 1
            continue
        st, v, problems = patched_plots(patch, mem, regs, [(kind, g, m, l, h)])
        got = sprite_layer(st)
        tag = '%s %02X/%02X' % (name, g, m)
        for p in problems:
            bad('position: ' + p, tag)
        if set(got) != set(want):
            diff = set(got) ^ set(want)
            bad('position: the sprites\' shape differs from the original\'s figure', (tag, len(diff), len(want), sorted(diff)[:3]))
        else:
            at = _at_d959(_clean(mem, regs, 0x00), regs, (kind, g, m, l, h))
            if at is None or at[0] % 8 == 0:        # on the cell grid: the original's own screen colours
                wrong = [k for k in want if got[k] != want[k]]
            else:                                   # half a cell across: the original colours by SCREEN cell, so half of
                fx, fy, cells = at                  # each figure cell takes its neighbour's colours. The build keeps the
                wrong = [k for k in want            # figure's own (design line 4): ink or paper as the original's pixel says
                         if got[k] != cells.get(((k[0] - fx) // 8, (k[1] - fy) // 8), (None, None))[0 if bits[k] else 1]]
                c['position cases half a cell across (colours by the figure\'s own cells)'] += 1
            if wrong:
                bad('position: sprite colours differ from the original\'s figure', (tag, len(wrong), len(want), sorted(wrong)[:3]))
        if _screen_pixels(v.mem) != ground:
            bad('position: the figure is still on the ULA', tag)
        a, b = bytearray(after[0x5B00:ATTR_BUF]), bytearray(v.mem[0x5B00:ATTR_BUF])
        for s_, old_, new in patch.sites:
            if s_ < ATTR_BUF:
                a[s_ - 0x5B00:s_ - 0x5B00 + len(new)] = new
        a[STACK - 48 - 0x5B00:STACK - 0x5B00] = b[STACK - 48 - 0x5B00:STACK - 0x5B00]
        if a != b:
            diff = [i + 0x5B00 for i in range(len(a)) if a[i] != b[i]]
            bad('position: game memory differs', (tag, len(diff), [hex(x) for x in diff[:6]]))
        c['position cases'] += 1
        c['position cases with a figure on show'] += bool(want)
        c['position pixels compared'] += len(want)
    # 4. guards. The expected picture is figure()'s reading of the ORIGINAL at D959 (the cases above and the replay
    # check that reading); what these cases prove is WHICH figures are on show.
    def original_figs(plots, pokes=None):
        figs, m = [], _clean(mem, regs, 0x00)
        for i, p in enumerate(plots):
            mm = list(m)
            if pokes:
                mm[0xC4D9:0xC4DD] = pokes[i]
            r = _plot_regs(regs, *p)
            r[12], r[24] = STACK - 2, PLOT
            mm[STACK - 2] = mm[STACK - 1] = 0
            sim = simpool.machine(Simulator, mm, r, 'lightforce-call')
            R = sim.registers
            while R[24] != 0 or R[12] != STACK:
                if R[24] == 0xD959:
                    figs.append(figure(sim.memory))
                sim.opcodes[sim.memory[R[24]]]()
            m = bytes(sim.memory)
        if len(figs) != len(plots) or None in figs:
            raise AssertionError('a guard case\'s figure is not drawn by the original')
        return figs

    def grid(pair, n, dx, dy, per_row):
        g, m = pair
        _, rows, w, _ = _entry(mem, g)
        return [(0, g, m, 64 + 2 * w + (16 + dx * (i % per_row)) // 2, (320 - (16 + dy * (i // per_row)) - 4 * rows) // 2)
                for i in range(n)]

    def check(name, st, problems, want):
        got = sprite_layer(st)
        for q in problems:
            bad('guard: %s: %s' % (name, q))
        if got != want:
            diff = [k for k in set(got) | set(want) if got.get(k) != want.get(k)]
            bad('guard: %s: the wrong figures are on show' % name, (len(diff), len(got), len(want)))
        c['guard cases'] += 1
    small, bullet, big = (0x7B, 0x7D), (0x7E, 0x7F), PAIRS[1]
    # 4a. a figure noted before the game emptied its list elsewhere (9A4E) is not shown
    st = State(patch)
    p1, p2 = grid(small, 6, 16, 16, 12)[0::5]
    pm = _patched(_clean(mem, regs, 0x00), patch)
    r = _plot_regs(regs, *p1)
    r[12], r[24] = STACK - 2, PLOT
    pm[STACK - 2] = pm[STACK - 1] = 0
    got, v, model, t = run_hook(patch, st, pm, r, 0, STACK)
    v.mem[LIST] = v.mem[LIST + 1] = 0
    st, v, problems = patched_plots(patch, bytes(v.mem), regs, [p2], st=st, clean=False)
    check('a figure from before the game emptied its list', st, problems, expected_layer(original_figs([p2])))
    # 4b. more figures in one update than the note list holds (the game's own list has room for them): the notes
    # start again, the earlier figures are not shown
    plots = grid(small, MAXF + 3, 16, 16, 12)
    st, v, problems = patched_plots(patch, mem, regs, plots)
    check('more figures than the note list holds', st, problems, expected_layer(original_figs(plots)[MAXF:]))
    # 4c. more sprites than the note list holds
    plots = grid(bullet, 45, 32, 16, 7)
    st, v, problems = patched_plots(patch, mem, regs, plots)
    check('more sprites than the note list holds', st, problems, expected_layer(original_figs(plots)[(MAXP - 8) // 2:]))
    # 4d. the pattern cache changes generation: four figures of four patterns in four new colourings at every
    # update. Every update shows all four, and no pattern on show is ever written (Model: 'upload into ... on show').
    gp = _entry(mem, big[0])[0]
    colouring = lambda k: bytes((mem[gp], 0x41 + k % 7, 0xFF, k // 7 & 0xFF))
    st, gens = State(patch), []
    for u in range(12):
        plots = grid(big, 4, 40, 40, 4)
        pokes = [colouring(4 * u + i) for i in range(4)]
        st, v, problems = patched_plots(patch, mem, regs, plots, st=st, pokes=pokes)
        check('cache generation, update %d' % u, st, problems, expected_layer(original_figs(plots, pokes)))
        gens.append(st.page[patch.syms['v_gen'] - 0x2000])
    c['guard: cache generation changes'] = sum(x != y for x, y in zip(gens, gens[1:]))
    if c['guard: cache generation changes'] < 2:
        bad('guard: the cache never changed generation twice', gens)
    # 4e. no room: 44 one-pattern figures in 44 new colourings at each of three updates, more keys than a generation
    # holds, and the other generation may still be on show. The figures shown are the first n noted, the rest are
    # left out whole; no pattern on show is written.
    st, shown_n = State(patch), []
    for u in range(3):
        plots = grid(small, 44, 16, 16, 12)
        pokes = [colouring(100 + 44 * u + i) for i in range(44)]
        st, v, problems = patched_plots(patch, mem, regs, plots, st=st, pokes=pokes)
        figs = original_figs(plots, pokes)
        got = sprite_layer(st)
        n = next((n for n in range(44, -1, -1) if got == expected_layer(figs[:n])), None)
        for q in problems:
            bad('guard: no room: %s' % q, u)
        if n is None:
            bad('guard: no room: the figures on show are not the first noted', u)
        shown_n.append(n)
        c['guard cases'] += 1
    c['guard: figures left out for want of room'] = sum(44 - n for n in shown_n if n is not None)
    if shown_n[0] != 44 or not c['guard: figures left out for want of room']:
        bad('guard: no room: the case did not run out of room as designed', shown_n)
    return c


def negative_patches(patch):
    """Deliberately broken builds: each must fail the replay or the unit tests."""
    import copy
    out = {}

    def mutate(name, sym, off, new, ven=False):
        b = copy.deepcopy(patch)
        if ven:
            at = b.syms[sym] - b.syms['ven'] + off
            v = bytearray(b.ven)
            v[at:at + len(new)] = new
            b.ven = bytes(v)
        else:
            at = b.syms[sym] - 0x2000 + off
            b.ram[at:at + len(new)] = new
        b._banks()
        out[name] = b
    s = patch.syms
    code = bytes(patch.ram)
    rp, rc = code[s['neg_rp'] - 0x2000 + 1], code[s['neg_rc'] - 0x2000 + 1]
    mutate('R off by one after a figure', 'neg_rp', 1, bytes(((rp + 1) & 0xFF,)))
    mutate('R off by one after the copy', 'neg_rc', 1, bytes(((rc + 1) & 0xFF,)))
    mutate('clock left at 28 MHz', 'neg_spd', 1, bytes.fromhex('3E0300'))
    mutate('no wait: the update runs short', 'neg_wait', 0, bytes(6))
    mutate('the game\'s list not put back', 'neg_head', 0, bytes(3))
    mutate('figures from before the list was emptied shown', 'neg_stale', 0, bytes(2))
    mutate('sprites of the last update not hidden', 'neg_hide', 0, bytes(4))
    mutate('sprite one pixel to the right', 'neg_x', 1, bytes((33,)))
    mutate('second half of a pattern pair not selected', 'neg_n6', 1, bytes((0,)))
    mutate('wrong colour for uncoloured cells', 'neg_gnd', 1, bytes((0x28,)))
    mutate('cache generation taken while on show', 'neg_age', 1, bytes((0,)))
    mutate('layer left on at a copy outside the update', 'neg_menu', 3, bytes((1,)), ven=True)
    return out


def run_negative(b, rzx, stop, states):
    """-> the broken build's failure keys: the replay's, else the unit tests'."""
    try:
        c, ex = verify(b, rzx, stop=stop)
        keys = sorted(k for k in c if k.endswith('!'))
        if not keys:
            keys = sorted('unit: ' + k for k in unit_tests(b, states) if k.endswith('!') and not k.startswith('  '))
        return keys
    except Exception as e:                  # noqa: BLE001 - a broken hook that runs off into data is caught too
        return ['exception ' + type(e).__name__]


# ---- the recipe: what the build maps for export -----------------------------------------------------------------------

BLOCKS = (0xA3, 0xB5, 0xBC, 0xC1, 0xC2, 0xC3, 0xC4, 0xCE, 0xBE, 0xBF, 0xC0, 0xCC, 0xCD)   # ground stamps seen in play
FONT = (0x60E0, 472)
# text slots: (id, label, feature, first byte of the glyph codes, bytes with the terminator). A string with a position
# code inside it is not a slot and is left out.
TEXT = [('title', 'Title', 'menu-text', 0xAD8A, 31), ('main-menu', 'Main menu', 'menu-text', 0xADAF, 66),
        ('joystick-menu', 'Joystick menu', 'menu-text', 0xAE56, 66), ('keys-menu', 'Redefine keys', 'menu-text', 0xAEBF, 66),
        ('level-1', 'Level 1 intro', 'game-text', 0xB613, 28), ('level-2', 'Level 2 intro', 'game-text', 0xB62F, 30),
        ('level-3', 'Level 3 intro', 'game-text', 0xB64D, 29), ('level-4', 'Level 4 intro', 'game-text', 0xB66A, 29),
        ('message-1', 'Message 1', 'game-text', 0xB6C1, 14), ('message-2', 'Message 2', 'game-text', 0xB6CF, 17),
        ('message-3', 'Message 3', 'game-text', 0xB6E0, 15), ('message-4', 'Message 4', 'game-text', 0xB6EF, 11),
        ('message-5', 'Message 5', 'game-text', 0xB6FA, 12), ('message-6', 'Message 6', 'game-text', 0xB706, 11),
        ('message-7', 'Message 7', 'game-text', 0xB711, 14), ('message-8', 'Message 8', 'game-text', 0xB71F, 13),
        ('end-title', 'End of game title', 'game-text', 0x9C18, 12), ('end-waves', 'Waves line', 'game-text', 0x9C8D, 12),
        ('end-centres', 'Control centres line', 'game-text', 0x9C9F, 32), ('end-score', 'Your score', 'game-text', 0x9CF9, 24),
        ('end-hiscore', 'Hi-score', 'game-text', 0x9D28, 28), ('end-no-hiscore', 'Not a hi-score', 'game-text', 0x9D49, 30),
        ('end-life', 'Life given', 'game-text', 0x9DBD, 11), ('name-prompt', 'Name prompt', 'game-text', 0xAB80, 16),
        ('name-refused', 'Name refused', 'game-text', 0xAB90, 15)]
GLYPHS = ''.join(chr(i) for i in range(32, 91))

# ---- a second language: the game's own strings, in their own slots ---------------------------------------------------

TEXT_END = 0x5E
TEXT_SHA = '56a576b5634a6df6e97c1f3b4be20a88259ce40237c4efdf7d385e7c50f41d20'    # every slot of TEXT as the release has it
# fields of fixed length inside strings that carry a position code (not slots: a translation is exactly as long):
# (id, first byte, bytes)
FIXED = [('last-score', 0x9C41, 53), ('bonus-life', 0x9CCA, 10), ('no-life', 0x9CDD, 7), ('table-name', 0xAA52, 8),
         ('table-score', 0xAA5D, 7)]
FIXED_SHA = 'e6aafb72bf6618dd10b831f180408fdf9c2a5d80461e9515428b33a6f229adb3'
# Spanish: this build's own wording (2026-12-07), not a release's: upper case, as the game's 59 glyphs allow, with no
# accents and no enye. A slot not named keeps the release's text. '+' is the game's line break; a run of '#' is where
# the game writes a number, kept at the release's offset. Not translated: the score line (L, HI) and the names on the
# joystick menu.
SPANISH = {
    'title': 'LIGHTFORCE+  BUSCA + VENGANZA!',
    'main-menu': 'J  PARA   +JOYSTICK  +K  PARA   +TECLADO   +ENTER PARA+EMPEZAR   ',
    'keys-menu': 'IZQDA...  +DCHA ...  +ARRIBA..  +ABAJO...  +FUEGO...  +          ',
    'level-1': ' CINTURON+    DE+ASTEROIDES',
    'level-2': 'ORBITANDO+EL PLANETA+  SELVA',
    'level-3': 'ATACANDO+  BASES+ORBITALES',
    'level-4': 'ORBITANDO+EL PLANETA+ HELADO',
    'message-1': 'ELIMINA GRUPO',
    'message-2': 'BONUS GRUPO ####',
    'message-3': 'CENTRO CONTROL',
    'message-4': 'VIDA EXTRA',
    'message-5': 'BUSCA VIDA',
    'message-6': 'VIDA BONUS',
    'message-7': 'BUSCA ESCUDO',
    'message-8': 'ESCUDO LISTO',
    'end-waves': '## OLEADAS+',
    'end-centres': ' = ######++  CENTROS+CONTROL =+',
    'end-score': 'PUNTUACION+##########++',
    'end-hiscore': 'BIEN HECHO+  ES UN+  RECORD',
    'end-no-hiscore': ' QUE PENA+ NO ES UN+  RECORD',
    'end-life': 'VIDA EXTRA',
    'name-prompt': 'ESCRIBE NOMBRE',
    'name-refused': 'NO ES RECORD',
    'last-score': 'ULTIMA VEZ+##########++  CENTROS+CONTROL =+VIDA EXTRA',
    'bonus-life': 'VIDA BONUS',
    'no-life': 'NINGUNA',
    'table-name': 'NOMB NIV',
    'table-score': ' PUNTOS',
}
LANGUAGES = {'es': ('Spanish', SPANISH)}        # code: (the .nxc's name for it, its strings); English is the game's own


def translation(mem, lang):
    """-> [(address, the release's bytes there, lang's)] for every string lang changes; none for English. Refuses a game
    whose slots do not hold the release's text, a string longer than its slot, a glyph the game's font lacks, and a
    number field anywhere but where the release has it."""
    if lang == 'en':
        return []
    name, words = LANGUAGES[lang]
    if hashlib.sha256(b''.join(bytes(mem[at:at + n]) for _i, _l, _f, at, n in TEXT)).hexdigest() != TEXT_SHA:
        raise ValueError('The text is not the supported Light Force release\'s')
    if hashlib.sha256(b''.join(bytes(mem[at:at + n]) for _i, at, n in FIXED)).hexdigest() != FIXED_SHA:
        raise ValueError('The text is not the supported Light Force release\'s')
    slots = {sid: (at, n) for sid, _l, _f, at, n in TEXT}
    fixed = {sid: (at, n) for sid, at, n in FIXED}
    out = []
    for sid, text in words.items():
        at, n = slots.get(sid) or fixed[sid]
        old, new = bytes(mem[at:at + n]), text.encode('ascii') + (b'' if sid in fixed else bytes((TEXT_END,)))
        if len(new) > n or (sid in fixed and len(new) != n) or any(not 32 <= b <= 90 for b in text.encode('ascii')):
            raise ValueError('%s: %s does not fit its slot or the game\'s font' % (name, sid))
        if [i for i, b in enumerate(old) if b == 0x23] != [i for i, b in enumerate(new) if b == 0x23]:
            raise ValueError('%s: %s moves a number field' % (name, sid))
        out.append((at, old[:len(new)], new))
    return out


TITLE_FROM, TITLE_TO = 0xAD84, 0xADF4          # the title panel's inline print ... after the menu's copy to the screen


def title_redrawn(snap, words):
    """The start state is the title screen with its two panels already printed, so a language's strings alone would
    leave the release's words on show until the game next draws them. The game's own code from AD84 (the title panel's
    print, then the menu's, then the copy to the screen at ADF1) is run on a copy of the start state with the strings of
    `words` (translation()) in place. -> {address: byte} for what that changes in the screen and the back buffer.
    Checked each time: the same code with the release's own strings gives the start state's picture back byte for
    byte, and neither run changes anything else but the stack bytes under SP."""
    from skoolkit.simulator import Simulator
    from .build import rom48
    base = bytearray(_mem48(snap))
    base[:0x4000] = rom48()
    if bytes(base[TITLE_FROM:TITLE_FROM + 3]) != bytes.fromhex('CD48A8') or bytes(base[0xADF1:TITLE_TO]) != bytes.fromhex('CD4BD2'):
        raise ValueError('The title code is not the supported Light Force release\'s')

    def run(mem):
        sim = Simulator(list(mem), {'PC': TITLE_FROM, 'SP': snap.sp, 'IX': snap.ix, 'IY': snap.iy})
        n = 0
        while sim.registers[24] != TITLE_TO:
            sim.opcodes[sim.memory[sim.registers[24]]]()
            n += 1
            if n > 400000:
                raise ValueError('The title code did not come back (at %04X)' % sim.registers[24])
        got = sim.memory
        inside = lambda a: 0x4000 <= a < 0x5B00 or a >= 0xE500 or snap.sp - 32 <= a < snap.sp
        if any(got[a] != mem[a] and not inside(a) for a in range(0x4000, 65536)):
            raise ValueError('The title code changes more than the screen and the back buffer')
        return {a: got[a] for a in range(0x4000, 65536) if got[a] != mem[a] and not snap.sp - 32 <= a < snap.sp}
    if run(base):
        raise ValueError('The title code does not give the start state\'s own picture back')
    mem = bytearray(base)
    for a, _old, new in words:
        mem[a:a + len(new)] = new
    return run(mem)


# ---- the in-game menu (asm/pause; docs/PAUSE-MENU.md): its two pictures, and a keyboard for its cases ---------------

# (the title, Home's three lines, Options' title, the two trainers' lines, back, resume): keys as the runtime reads them
MENU_TEXT = {'en': ('LIGHT FORCE', 'GAME PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
                    ('3 INFINITE LIVES', '4 IMMUNITY'), '1  BACK', 'ENTER  RESUME'),
             'es': ('LIGHT FORCE', 'JUEGO EN PAUSA', 'ENTER   CONTINUAR', '2       OPCIONES', 'OPCIONES',
                    ('3 VIDAS INFINITAS', '4 INMUNIDAD'), '1  VOLVER', 'ENTER  CONTINUAR')}
MENU_STATE = ((8, 25), (11, 25))                # where Options prints each trainer's ON / OFF (row, column; 4 cells)


def menu_screen(font, title, lines):
    """A screen in the shared menu's layout (a panel; the title on row 4; each (row, text, attribute) from column 3).
    -> (packed as runtime.inc's draw reads it: a byte below 128 = that many + 1 literal bytes follow, 128 or more =
    the next byte (it & 127) + 1 times; the 6,912 bytes)."""
    scr = bytearray(6912)
    for row in range(2, 22):
        scr[6144 + row * 32 + 1:6144 + row * 32 + 31] = bytes((0o17,)) * 30
    for row, text, attr in [(4, title, 0o16)] + list(lines):
        for i, ch in enumerate(text):
            col = 3 + i
            scr[6144 + row * 32 + col] = attr
            for j in range(8):
                y = row * 8 + j
                scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col] = font[(ord(ch) - 32) * 8 + j]
    out = bytearray()
    i = 0
    while i < 6912:
        n = 1
        while n < 128 and i + n < 6912 and scr[i + n] == scr[i]:
            n += 1
        if n >= 3:
            out += bytes((127 + n, scr[i]))
            i += n
            continue
        j = i + 1
        while j < 6912 and j - i < 128 and not (j + 2 < 6912 and scr[j] == scr[j + 1] == scr[j + 2]):
            j += 1
        out += bytes((j - i - 1,)) + scr[i:j]
        i = j
    return bytes(out), bytes(scr)


_ART = {}


def menu_pictures(lang):
    """-> ((Home packed, its 6,912 bytes), (Options packed, its bytes)) with lang's labels."""
    if lang not in _ART:
        font = (Path(__file__).resolve().parent.parent / 'asm' / 'pause' / 'art' / 'menu-font.bin').read_bytes()
        title, paused, resume, options, head, trainers, back, resume2 = MENU_TEXT[lang]
        _ART[lang] = (menu_screen(font, title, [(7, paused, 0o15), (13, resume, 0o17), (15, options, 0o17)]),
                      menu_screen(font, head, [(8 + 3 * i, t, 0o17) for i, t in enumerate(trainers)]
                                  + [(17, back, 0o17), (19, resume2, 0o17)]))
    return _ART[lang]


def menu_art(lang):
    return tuple(packed for packed, _scr in menu_pictures(lang))


def unpack(packed):
    """runtime.inc's draw, in Python: -> the bytes a packed picture gives."""
    out = bytearray()
    i = 0
    while i < len(packed):
        n = (packed[i] & 127) + 1
        if packed[i] & 128:
            out += bytes((packed[i + 1],)) * n
            i += 2
        else:
            out += packed[i + 1:i + 1 + n]
            i += 1 + n
    return bytes(out)


KEYS = {'g': (0xFD, 4), 'h': (0xBF, 4), 'enter': (0xBF, 0), '1': (0xF7, 0), '2': (0xF7, 1), '3': (0xF7, 2), '4': (0xF7, 3)}
# G + H, Options, both trainers on, resume: each entry lasts 64 reads of a half-row (the runtime's loops read on)
MENU_SCRIPT = (('g', 'h'), (), ('2',), (), ('3',), (), ('4',), (), ('enter',))


def keys(script, hold=64):
    """A keyboard for run_hook: each entry of script (the keys held) lasts `hold` reads of a half-row; then none."""
    n = [0]

    def read(high):
        k = n[0] // hold
        n[0] += 1
        v = 0xFF
        for key in (script[k] if k < len(script) else ()):
            row, bit = KEYS[key]
            if high == row:
                v &= ~(1 << bit) & 0xFF
        return v
    return read


def menu_tests(z80, states):
    """The in-game menu and the build with the original graphics, from the captured updates (9A74):
       1. original graphics, no key: every register with R, the stack and all RAM as the game's own CALL leaves them, at
          five R phases; the control: with the hook's R constant off by one the same case must differ.
       2. G alone, H alone (both builds): the hook ends as with no key.
       3. G + H, then 2, 3, 4, ENTER on a scripted keyboard (both builds, each language's pictures): Home and Options
          are the engine's two pictures, the two trainers' bytes become the POKEs', and the hook ends as it does with
          no key: registers with R, all RAM but the trainers' bytes (the screen and the byte the runtime borrows
          included), the sprites, the MMU and every register the run with no key leaves.
       4. each language: the same code and hooks; its page differs from the English one only in the two pictures; each
          picture unpacks to 6,912 bytes."""
    from skoolkit.simulator import Simulator
    import copy
    c = Counter()

    def bad(key, detail=None):
        c[key + '!'] += 1
        if detail is not None and c['  example'] < 6:
            c['  example'] += 1
            c['  %s: %s' % (key, str(detail)[:160])] += 1
    copies = [x for x in states if x[0] == 0x9A74]
    if not copies:
        c['no captured update: the in-game menu\'s cases did not run!'] += 1
        return c
    pokes = {a: new for t in TRAINERS.values() for a, (_old, new) in t.items()}

    def reference(mem, rr, stock):
        ref = simpool.machine(Simulator, list(mem), list(rr), 'lightforce-unit')
        n = 0
        while n == 0 or (ref.registers[24] != COPIER if stock else (ref.registers[24] != UPDATE_RET or ref.registers[12] != rr[12])):
            ref.opcodes[ref.memory[ref.registers[24]]]()
            n += 1
        return ref

    def run(patch, mem, rr, keyboard=None, on=None):
        st = State(patch)
        got, v, model, _t = run_hook(patch, st, _patched(mem, patch), rr, COPIER if patch.stock else UPDATE_RET,
                                     None if patch.stock else rr[12], keyboard=keyboard, on=on, limit=6000000)
        return got, v, model, st

    def ram(v, patch, skip=()):
        m = bytearray(v.mem[0x4000:])
        for a in skip:
            m[a - 0x4000] = 0
        return bytes(m)
    stock = Patch(z80, stock=True)
    # 1
    for _pc, regs, mem in copies:
        for refresh in (0, 1, 127, 128, 255):
            rr = list(regs)
            rr[15] = refresh
            ref = reference(mem, rr, True)
            got, v, model, _st = run(stock, mem, rr)
            if _regs_differ(ref.registers, got):
                bad('original graphics: registers differ', (refresh, _regs_differ(ref.registers, got)))
            want = bytearray(ref.memory[0:65536])
            for a, _old, new in stock.sites:
                want[a:a + len(new)] = new
            if bytes(want[0x4000:]) != ram(v, stock):
                bad('original graphics: RAM differs', refresh)
            if model.nr.get(0x51) != 255 or v.romw:
                bad('original graphics: the page left mapped, or a write to ROM', refresh)
            c['original graphics: update cases, no key'] += 1
    broken = copy.deepcopy(stock)
    at = broken.syms['neg_rs'] - 0x2000 + 1
    broken.ram[at] = (broken.ram[at] + 1) & 0xFF
    broken._banks()
    _pc, regs, mem = copies[0]
    if _regs_differ(reference(mem, regs, True).registers, run(broken, mem, regs)[0]):
        c['original graphics: an R off by one caught'] += 1
    else:
        bad('original graphics: an R off by one is not caught')
    # 2, 3
    for lang in ['en'] + sorted(LANGUAGES):
        home, options = (scr for _packed, scr in menu_pictures(lang))
        masked = bytearray(options)
        cells = [6144 + r * 32 + col + i for r, col in MENU_STATE for i in range(4)]
        cells += [(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | (col + i)
                  for r, col in MENU_STATE for i in range(4) for y in range(r * 8, r * 8 + 8)]
        for patch in (Patch(z80, lang=lang), Patch(z80, stock=True, lang=lang)):
            what = '%s, %s' % ('original graphics' if patch.stock else 'sprites', lang)
            got0, v0, model0, st0 = run(patch, mem, regs)
            if lang == 'en':
                for held in ('g', 'h'):
                    got, v, model, _st = run(patch, mem, regs, keys([(held,)] * 8))
                    if _regs_differ(got0, got) or ram(v, patch) != ram(v0, patch):
                        bad('in-game menu: one key alone changes the hook', (what, held))
                    c['in-game menu: one key alone, cases'] += 1
            seen = {}

            def at_home(_r, view):
                seen.setdefault('home', bytes(view.mem[0x4000:0x5B00]))

            def at_options(_r, view):
                seen.setdefault('options', bytes(view.mem[0x4000:0x5B00]))
            got, v, model, st = run(patch, mem, regs, keys(MENU_SCRIPT),
                                    {patch.syms['home']: at_home, patch.syms['pz_keys']: at_options})
            if seen.get('home') != home:
                bad('in-game menu: Home is not its picture', what)
            shown = bytearray(seen.get('options') or bytes(6912))
            for i in cells:
                shown[i] = masked[i] = 0
            if bytes(shown) != bytes(masked):
                bad('in-game menu: Options is not its picture', what)
            if any(v.mem[a] != b for a, b in pokes.items()):
                bad('in-game menu: the trainers\' bytes are not the POKEs\'', what)
            if _regs_differ(got0, got):
                bad('in-game menu: registers differ after it', (what, _regs_differ(got0, got)))
            if ram(v, patch, pokes) != ram(v0, patch, pokes):
                bad('in-game menu: RAM differs after it', what)
            if st.attrs != st0.attrs or st.pattern != st0.pattern or st.layer != st0.layer:
                bad('in-game menu: the sprites differ after it', what)
            if any(model.nr.get(k) != x for k, x in model0.nr.items()) or model.nr.get(0x56) != 0 or model.nr.get(0x52) != 10:
                bad('in-game menu: a register or the MMU is not put back', (what, [hex(k) for k, x in model0.nr.items() if model.nr.get(k) != x]))
            c['in-game menu: opened, both trainers switched on, resumed: cases'] += 1
    broken = copy.deepcopy(Patch(z80))
    at = broken.syms['neg_pz'] - 0x2000
    broken.ram[at:at + 3] = bytes(3)
    broken._banks()
    seen = {}
    run(broken, mem, regs, keys(MENU_SCRIPT), {broken.syms['home']: lambda _r, _v: seen.setdefault('home', 1)})
    if seen:
        bad('in-game menu: a hook that never calls it is not noticed')
    else:
        c['in-game menu: a hook that never calls it caught'] += 1
    # 4
    base = Patch(z80)
    lo, hi = base.syms['HOME_ART'] - 0x2000, base.syms['OPTIONS_ART'] - 0x2000 + 0x380
    for lang in sorted(LANGUAGES):
        for stock_ in (False, True):
            p, q = Patch(z80, stock=stock_, lang=lang), Patch(z80, stock=stock_)
            if p.sites != q.sites or p.ven != q.ven or [i for i in range(8192) if p.ram[i] != q.ram[i] and not lo <= i < hi]:
                bad('language %s: the code or the hooks differ from the English build\'s' % lang)
        c['language builds compared with the English ones'] += 2
        one, two = zt.Z80Snapshot(str(z80)), zt.Z80Snapshot(str(z80))
        Patch(z80).apply(one)
        Patch(z80, lang=lang).apply(two)
        slots = [(at, at + n) for _i, _l, _f, at, n in TEXT] + [(at, at + n) for _i, at, n in FIXED]
        for bank, first in ((5, 0x4000), (2, 0x8000), (0, 0xC000)):
            for i in range(16384):
                a = first + i
                if one.banks[bank][i] != two.banks[bank][i] and not (a < 0x5B00 or a >= 0xE500 or any(lo_ <= a < hi_ for lo_, hi_ in slots)):
                    bad('language %s: a byte outside the text slots and the title\'s picture differs' % lang, hex(a))
                    break
        c['language %s: game bytes that differ from the English build\'s (text slots, the title as drawn)' % lang] = sum(
            x != y for bank in (5, 2, 0) for x, y in zip(one.banks[bank], two.banks[bank]))
    for lang in MENU_TEXT:
        for packed, scr in menu_pictures(lang):
            if unpack(packed) != scr or len(scr) != 6912:
                bad('in-game menu: a picture does not unpack to its 6,912 bytes', lang)
            c['in-game menu: pictures unpacked'] += 1
    return c



def _spans(start, length):
    """An address range -> spans, one per 16K bank."""
    out = []
    while length > 0:
        bank, off = _bank(start)
        n = min(length, 16384 - off)
        out.append(dict(bank=bank, offset=off, length=n))
        start, length = start + n, length - n
    return out


def _merge(spans):
    out = []
    for s in spans:
        if out and out[-1]['bank'] == s['bank'] and out[-1]['offset'] + out[-1]['length'] == s['offset']:
            out[-1]['length'] += s['length']
        else:
            out.append(dict(s))
    return out


def features(mem):
    """a.nxcr_features: where the game's own graphics, font and text are in the build's banks, read from this
    snapshot's tables. Everything is access 'preview': no edit has been put through the Workbench for this game."""
    def mono(kind, label, file, ptr, rows, w, graphic):
        spans = []
        for r in range(rows):
            spans += _spans(ptr + r * 9 * w + w, 8 * w) if graphic else _spans(ptr + r * 8 * w, 8 * w)
        return dict(label=label, kind=kind, access='preview', file=file, codec='nxcr.mono@1',
                    params=dict(width=8 * w, height=8 * rows), spans=_merge(spans))
    figs, masks, seen = {}, {}, set()
    for g, m in PAIRS:
        gp, rows, w, _ = _entry(mem, g)
        mp, mrows, mw, _ = _entry(mem, m)
        if not rows or not w or (rows, w) != (mrows, mw):
            continue
        figs['figure-%02x' % g] = mono('sprites', 'Figure %02X, %d x %d' % (g, 8 * w, 8 * rows), 'figure-%02x.png' % g, gp, rows, w, True)
        if m not in seen:
            seen.add(m)
            masks['mask-%02x' % m] = mono('masks', 'Mask %02X, %d x %d' % (m, 8 * w, 8 * rows), 'mask-%02x.png' % m, mp, rows, w, False)
    stamps = {}
    for g in BLOCKS:
        gp, rows, w, is_mask = _entry(mem, g)
        if rows and w and not is_mask and 'figure-%02x' % g not in figs:
            stamps['stamp-%02x' % g] = mono('tiles', 'Ground stamp %02X, %d x %d' % (g, 8 * w, 8 * rows), 'stamp-%02x.png' % g, gp, rows, w, True)
    text = defaultdict(dict)
    for tid, label, feature, start, n in TEXT:
        body = mem[start:start + n]
        if body[-1] == 0x5E and all(32 <= b <= 90 for b in body[:-1]):
            text[feature]['text-' + tid] = dict(label=label, kind='menus' if feature == 'menu-text' else 'text', access='preview', file='text-%s.txt' % tid,
                                                 codec='nxcr.text-slot@1', params=dict(glyphs=GLYPHS, first=32, end='terminator', terminator=0x5E),
                                                 spans=_spans(start, n), notes='+ starts a new line; # prints one digit of a number')
    for code, (lname, words) in LANGUAGES.items():       # the same slots, with that language chosen
        for tid, label, feature, start, n in TEXT:
            if tid in words and 'text-' + tid in text[feature]:
                text[code]['text-%s-%s' % (tid, code)] = dict(
                    text[feature]['text-' + tid], label='%s (%s)' % (label, lname), file='text-%s-%s.txt' % (tid, code))
    font = dict(label='Game font, codes 32 to 90', kind='fonts', access='preview', file='font.png', codec='nxcr.mono@1',
                params=dict(width=8, height=FONT[1]), spans=_spans(*FONT))
    src = 'nexclash/lightforce.py: features'
    out = {
        'figures': dict(label='Ship, aliens, shots and explosions', binding='base', effect='display', categories=['sprites', 'masks', 'animations'],
                        description='%d figure graphics and %d masks from the game\'s figure table at 0x62BC, shown as hardware sprites. '
                                    'Each sheet is the pixel rows only; a graphic\'s colour bytes sit before each cell row and are not in the sheet. '
                                    'In a mask a clear bit is the figure. Which pictures follow which in an animation is not decoded.' % (len(figs), len(masks)),
                        source=src, verification='Export a sheet and compare it with the figure in play; preview only, not edited through the Workbench.',
                        mapped={**figs, **masks}),
        'font': dict(label='Game font', binding='base', effect='display', categories=['fonts'],
                     description='59 glyphs of 8 by 8, codes 32 to 90, used by the menu and every message. Codes 35 to 39 hold a second set of the digits 5 to 9.',
                     source=src, verification='Export the sheet and read the glyphs from top to bottom; preview only.', mapped={'font': font}),
        'menu-text': dict(label='Menu text', binding='base', effect='display', categories=['menus', 'text'],
                          description='The title and menu strings, each ended by code 94. The position code before each string is outside the slot.',
                          source=src, verification='Export and compare with the menu screens; preview only.', mapped=dict(text['menu-text'])),
        'game-text': dict(label='Messages and end-of-game text', binding='base', effect='display', categories=['text'],
                          description='Level intros, in-game messages and end-of-game lines. Strings with a position code inside them are not mapped.',
                          source=src, verification='Export and compare with the messages in play; preview only.', mapped=dict(text['game-text'])),
        'pause-menu': dict(label='In-game menu', binding='base', effect='input',
                           description='G and H together in play: the shared NexClash menu. ENTER resumes; Options switches Infinite lives '
                                       'and Immunity on and off in the running game. In every build: sprites or the original graphics, '
                                       'each language (its labels are that language\'s).',
                           source='asm/pause; asm/lightforce_hooks.asm', verification='Open it in play, switch each trainer on and off, resume.'),
        'ground-stamps': dict(label='Ground installations', binding='base', effect='display', categories=['tiles'],
                              description='%d ground stamps the game draws into the scenery from the same table; they stay on the ULA.' % len(stamps),
                              source=src, verification='Export a sheet and compare it with the installation in play; preview only.', mapped=stamps),
        'loading-screen': dict(label='Loading screen', binding='base', effect='display', categories=['title'],
                               description='On the original tape only (its fourth block). This build starts from a snapshot and carries no loading '
                                           'screen: nothing mapped.', source='games/lightforce.md', verification='None: not mapped.'),
        'level-layout': dict(label='Level layout', binding='base', effect='logic', categories=['maps', 'playfields'],
                             description='Present in the game (records near 0xB687) and not decoded: nothing mapped. The playfield itself is a '
                                         'scrolling back buffer built at run time.', source='games/lightforce.md',
                             verification='None: not mapped.'),
        'hud': dict(label='Score line', binding='base', effect='display', categories=['hud'],
                    description='The top row, printed through the ROM and never touched by the build: nothing mapped.', source='games/lightforce.md',
                    verification='None: not mapped.'),
        'sound': dict(label='Beeper effects', binding='base', effect='audio', categories=['sfx'],
                      description='Five effects, table at 0xDDA1, played by the foreground loop; unchanged by the build and not mapped.',
                      source='games/lightforce.md', verification='None: not mapped.'),
    }
    for code, (lname, words) in LANGUAGES.items():
        out['text-' + code] = dict(label='%s text' % lname, binding=lname, effect='display', categories=['menus', 'text'],
                                   description='%d of the game\'s strings in %s, in the release\'s own slots: this build\'s wording, upper case '
                                               'without accents (the game\'s font has 59 glyphs). %d of them are fields of fixed length inside '
                                               'strings that carry a position code: translated, not mapped. The score line and the joystick '
                                               'names stay as released.' % (len(words), lname, sum(i in words for i, _a, _n in FIXED)),
                                   source='nexclash/lightforce.py: %s' % lname.upper(),
                                   verification='Choose %s on the patch menu and compare each screen with the export; preview only.' % lname,
                                   mapped=dict(text[code]))
    return {k: v for k, v in out.items() if 'mapped' not in v or v['mapped']}


# ---- the .nxc: its trainers, and the release tapes it accepts ------------------------------------------------------------

# The game's two known POKEs, each byte as {address: (the game's, the trainer's)}. No patch site covers one.
# Infinite lives: 9F15 DEC (HL) with HL = B580, the lives, becomes NOP. Immunity: 9A80 LD A,(B57F): INC A: JP Z becomes
# XOR A: LD (B57F),A: JP NZ, so every update begins with the hit flag cleared; a touch still runs 9F15, so with
# Immunity alone B580 falls below zero while the score line, redrawn only after a death, keeps its 5.
TRAINERS = {'Infinite lives': {0x9F15: (0x35, 0x00)},
            'Immunity': {0x9A80: (0x3A, 0xAF), 0x9A81: (0x7F, 0x32), 0x9A82: (0xB5, 0x7F), 0x9A83: (0x3C, 0xB5), 0x9A84: (0xCA, 0xC2)}}
TRAINERS_TRIED = ('Each played on this build in OverSpec 0.8 (headless), the ship flown into the enemies without firing. '
                  'Chosen on the patch menu (the .nex the patch gives from the tape): no trainer, the five lives go and the '
                  'game ends; Infinite lives, the ship is destroyed and the count stays 5; Immunity, never destroyed, and '
                  'the count falls unseen on every touch (the score line keeps its 5); both, never destroyed, count 5. '
                  'Switched on in the in-game menu (G and H, Options) in each of the four builds: never destroyed, count 5; '
                  'switched off there, the game\'s own bytes are back. Both start off.')
NOTES = ('Keys: K, your five keys (left, right, up, down, fire), ENTER, then fire. In play G and H together open the '
         'in-game menu: ENTER resumes, 2 Options (the two trainers, live). Turn Colour clash fix off for original graphics. '
         'English and Spanish work with the fix on or off. Spanish is this patch\'s own wording, in '
         'the game\'s own font (upper case, no accents); the score line and the joystick names stay English.')
# Release tapes that hold this game: (the name TOSEC gives it, SHA-256), the recipe's first. A tape gives the patch its
# key and most of the start state; the start state is the recording's own (the title screen, after the game has set
# itself up), so what the game made after loading is not on any tape: 16,243 to 16,910 bytes, carried in that tape's
# own table. nxc.py's usual limit is 8,192 ("is the tape encrypted or packed?"); these are neither: 28,139 to 30,630
# bytes come straight from each. Not accepted: the Speedlock 4 tape, [a].tzx, [a2].tzx, [a5].tzx and Sinclair User's
# covertape, whose loaders decode what they load.
TAPES = (('Light Force (1986)(Faster Than Light).tzx', 'a2f055e414c9c15190daf964c56d20d9889b702beec4dbfbd169c1e6e951e766'),
         ('Light Force (1986)(Faster Than Light).tap', '2547cdac17587c92b71529f546bcac239423de47f4544e16c51fb534541f8599'),
         ('Light Force (1986)(Faster Than Light)[a].tap', '44c1096ed38c9f981a5e450564084fddeefea3908c06fe9286bf86ff97fbb8dc'),
         ('Light Force (1986)(Faster Than Light)[a3].tzx', '1b7588836cd31d7eddffcff5c44240d95cb79175b642b10a34daf6066db10a53'),
         ('Light Force (1986)(Faster Than Light)[a4].tzx', '00f0838cbc7cf1a9fa98358f6eb801c7528572806bbaecce5ebdda1851d28163'),
         ('Light Force (1986)(Faster Than Light)[cr Pche].tzx', '8d49735d7a6a5325ff621530ac471a41b4ec29ce6c86c32cab2231dcc65a8fbc'),
         ('Light Force (1986)(Rack-It)[re-release].tzx', '05b2ac49323743fc1ea62b9e9b84a4e133c1fb2b7a27886eda6798fd2dcc0a98'),
         ('Light Force (1986)(Rack-It)[a][re-release].tzx', '08c1a802348740a395179e531ff19fd3a101ddbd1567e1eb040a36745d1808bc'))
TAPE_RESIDUAL = 17408
LOADING = '971a4d2291f8ae868b012a16cd05448d3c4ae9deb152910b99365d9997cd739a'   # the loading picture, 6,912 bytes, as a tape holds it


def _pok():
    """TRAINERS as a .pok (bank 8: a 48K address; the game's own byte last)."""
    out = []
    for name, pokes in TRAINERS.items():
        out.append('N' + name)
        ads = sorted(pokes)
        out += ['%s 8 %d %d %d' % ('Z' if ad == ads[-1] else 'M', ad, pokes[ad][1], pokes[ad][0]) for ad in ads]
    return '\n'.join(out + ['Y', ''])


def _loading(tape, nxc):
    """-> the offset in the tape file of the loading picture, or None: the first 6,912 bytes of its largest data block."""
    try:
        at, n = max(nxc.tape_blocks(tape, nxc.kind_of_name('t.tzx' if tape[:7] == b'ZXTape!' else 't.tap')), key=lambda b: b[1])
    except (nxc.Wrong, ValueError):
        return None
    return at + 1 if n > 6913 and hashlib.sha256(tape[at + 1:at + 6913]).hexdigest() == LOADING else None


def package(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=()):
    """The .nxc: nxcout.make's for the start snapshot, then the two trainers (off unless chosen), "untested on a Next"
    in its proof, and every release tape of TAPES found beside --tape (or beside the snapshot) as one more file it
    accepts. Each is checked before it is kept: applied to the patch it gives the sprite build byte for byte, and with
    a trainer chosen the same build but for that trainer's bytes. With a tape the recipe names the tape (--tape's, else
    the first found), which is what a player has, and maps its loading picture where the tape holds one as it is."""
    from . import nxc, nxcout
    dst = Path(nxcout.make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs))
    game, want = Path(z80).read_bytes(), Path(spr).read_bytes()
    mem = _mem48(zt.Z80Snapshot(str(z80)))
    for tname, pokes in TRAINERS.items():
        bad = [ad for ad, (old, _new) in pokes.items() if mem[ad] != old]
        if bad:
            raise ValueError('%s: the game\'s byte at %s is not the one the trainer replaces' % (tname, ', '.join('%04X' % x for x in bad)))
    f = dst.read_bytes()
    if not nxc.trainers(f):                                 # a --pok or GAME.pok beside the snapshot has the say
        f = nxc.import_pok(f, game, _pok())
        f = nxc.set_field(f, game, 'cheats_source', 'the archive POKEs for the release, each checked against the game\'s code')
        f = nxc.set_field(f, game, 'trainers_played', TRAINERS_TRIED)
    f = nxc.set_field(f, game, 'hardware', 'Untested on a physical Next.')
    f = nxc.set_field(f, game, 'notes', NOTES)
    base = nxc.nex_banks(want)
    builds = {}
    ours = [n for _flags, n, _p in nxc.trainers(f) if n in TRAINERS]
    for tname in ours:
        builds[tname] = nxc.apply(f, game=game, chosen=(tname,))
        exp = {b: bytearray(v) for b, v in base.items()}
        for ad, (old, new) in TRAINERS[tname].items():
            bank, off = {1: (5, 0x4000), 2: (2, 0x8000), 3: (0, 0xC000)}[ad >> 14]
            if exp[bank][ad - off] != old:
                raise ValueError('%s: the build\'s byte at %04X is not the game\'s' % (tname, ad))
            exp[bank][ad - off] = new
        if {b: bytes(v) for b, v in exp.items()} != nxc.nex_banks(builds[tname]):
            raise ValueError('the trainer %s changes more than its own bytes' % tname)
    # every other choice the menu offers (the original graphics, each language with either): its build, and each
    # trainer's own bytes on top of it
    profile = getattr(a, 'nxc_language_profile', None)
    choices = []
    if profile:
        choices.append((dict(colours='Original graphics'), Path(profile['stock']).read_bytes()))
        for lname, item in profile['translations'].items():
            choices += [(dict(language=lname, **({'colours': colour} if colour else {})), Path(ref).read_bytes())
                        for colour, ref in item['builds'].items()]
    for kw, ref in choices:
        if nxc.apply(f, game=game, **kw) != ref:
            raise ValueError('with %s the .nxc does not give that build' % kw)
        for tname in ours:
            exp = {b: bytearray(v) for b, v in nxc.nex_banks(ref).items()}
            for ad, (_old, new) in TRAINERS[tname].items():
                bank, off = {1: (5, 0x4000), 2: (2, 0x8000), 3: (0, 0xC000)}[ad >> 14]
                exp[bank][ad - off] = new
            if {b: bytes(v) for b, v in exp.items()} != nxc.nex_banks(nxc.apply(f, game=game, chosen=(tname,), **kw)):
                raise ValueError('with %s the trainer %s changes more than its own bytes' % (kw, tname))
    sha = lambda b: hashlib.sha256(b).hexdigest()
    known = {s: n for n, s in TAPES}
    given = [Path(t) for t in (getattr(a, 'tape', None) or [])]
    if len(given) > 1:
        raise ValueError('Light Force: one --tape, the release the recipe names; other releases are found beside it')
    found = []
    if given:
        if sha(given[0].read_bytes()) not in known:
            raise ValueError('--tape %s is not a release this engine knows (TAPES in nexclash/lightforce.py)' % given[0].name)
        found.append((given[0], given[0].read_bytes()))
    folder = given[0].parent if given else Path(z80).parent
    for tname, s256 in TAPES:
        t = folder / tname
        if t.is_file():
            data = t.read_bytes()
            if sha(data) == s256 and all(data != d for _p, d in found):
                found.append((t, data))
    for _path, data in found:
        tname = known[sha(data)]
        f = nxc.add_target(f, game, data, nxc.kind_of_name(tname.lower()), dict(file=tname, title='Light Force'), TAPE_RESIDUAL)
        if nxc.apply(f, game=data) != want:
            raise ValueError('applied to %s the .nxc does not give the sprite build' % tname)
        for trainer, build in builds.items():
            if nxc.apply(f, game=data, chosen=(trainer,)) != build:
                raise ValueError('applied to %s with %s the .nxc does not give the snapshot\'s build' % (tname, trainer))
        for kw, ref in choices:
            if nxc.apply(f, game=data, **kw) != ref:
                raise ValueError('applied to %s with %s the .nxc does not give that build' % (tname, kw))
    if nxc.apply(f, game=game) != want:
        raise ValueError('applied to the start snapshot the .nxc no longer gives the sprite build')
    dst.write_bytes(f)
    say('            trainers: %s (off unless chosen; each changes only its own bytes)' % (', '.join(ours) or 'those of the .pok given'))
    if choices:
        say('            also offers: the original graphics; %s; each with either graphics, checked with every accepted file and each trainer'
            % ', '.join(profile['translations']))
    if found:
        first = found[0][1]
        a.nxcr_media = [str(found[0][0])]                    # the recipe names what a player has: the tape
        at = _loading(first, nxc)
        if at is not None and isinstance(getattr(a, 'nxcr_features', None), dict):
            tid = 'target-%d' % nxc.check_key(f, first).target['index']
            a.nxcr_features['loading-screen'] = dict(
                label='Loading screen', binding='base', effect='display', categories=['loading-screens'],
                description='The tape\'s loading picture: the first 6,912 bytes of its main block (byte %d of %s). The build starts at the '
                            'title screen and does not show it. Mapped for export from the player\'s tape; preview only.' % (at, known[sha(first)]),
                source='nexclash/lightforce.py: LOADING', verification='Load the tape and compare the picture.',
                mapped={'loading-screen': dict(label='Loading screen', kind='loading-screens', access='preview', file='loading-screen.png',
                                               codec='nxc.spectrum-loading-screen@1',
                                               params=dict(source='first-original', offset=at, sha256={tid: LOADING}), spans=[])})
        say('            also accepts %d tape(s): %s; each gives the sprite build byte for byte (%d bytes in all)'
            % (len(found), ', '.join(known[sha(d)] for _p, d in found), len(f)))
    else:
        say('            accepts the start snapshot only: no release tape (TAPES) was given with --tape or found beside the snapshot')
    return str(dst)


# ---- nexclash.py auto ---------------------------------------------------------------------------------------------------

NEG_STOP = 1500
# the builds: (file suffix, the original graphics, language). The first is the .nxc's default.
VARIANTS = (('_sprites', False, 'en'), ('_stock', True, 'en'), ('_sprites_es', False, 'es'), ('_stock_es', True, 'es'))


def boot_check(nex, z80, patch):
    """Booted with the converter's loader and with NEXLOAD: every register with R and all 48K RAM against the patched
    snapshot, but the start-up tail's own bytes (and the printer buffer NEXLOAD overwrites). -> problems."""
    from . import nextboot
    s = zt.Z80Snapshot(str(z80))
    patch.apply(s)
    size = len(zt.build_tail(s, 0x8000, patch.slot1, True)[0])
    tail = patch.tail_addr
    want = {0: s.a, 1: s.f, 2: s.bc >> 8, 3: s.bc & 255, 4: s.de >> 8, 5: s.de & 255, 6: s.hl >> 8, 7: s.hl & 255,
            8: s.ix >> 8, 9: s.ix & 255, 10: s.iy >> 8, 11: s.iy & 255, 12: s.sp, 14: s.i, 15: s.r, 16: s.a_, 17: s.f_,
            18: s.bc_ >> 8, 19: s.bc_ & 255, 20: s.de_ >> 8, 21: s.de_ & 255, 22: s.hl_ >> 8, 23: s.hl_ & 255, 26: s.iff1, 27: s.im}
    bad = []
    for nexload in (False, True):
        st = nextboot.boot(str(nex), s.pc, nexload=nexload)
        bad += [('register', nexload, i, v, st['R'][i]) for i, v in want.items()
                if (bool(st['R'][i]) != bool(v) if i == 26 else st['R'][i] != v)]
        for a in range(0x4000, 65536):
            if tail <= a < tail + size or (nexload and 0x5B00 <= a < 0x5C00):
                continue
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else 0
            if st['mem'][a] != s.banks[bank][a & 16383]:
                bad.append(('RAM', nexload, hex(a), s.banks[bank][a & 16383], st['mem'][a]))
    return bad


def _replay(z80, rzx, stop, collect):
    got = verify(Patch(z80), rzx, stop=stop, collect=collect)
    return got if collect else (got[0], got[1], [])


def _negative(z80, name, rzx, stop, states):
    return name, run_negative(negative_patches(Patch(z80))[name], rzx, stop, states)


def auto(a, z80, name, out, say):
    """nexclash.py auto: the plain build and the sprite build, each boot-checked; with --rzx the replay proof of each
    recording, the unit tests and the broken builds."""
    import concurrent.futures, os
    from . import nextboot, runchecks
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    snap = zt.Z80Snapshot(str(z80))
    a.nxcr_features = features(_mem48(snap))
    a.tape_packager = package
    md5 = lambda p: hashlib.md5(Path(p).read_bytes()).hexdigest()
    say('Game      : Light Force (Faster Than Light, 1986, 48K)')
    say('Engine    : lightforce; every masked figure as 4-bit hardware sprites built from the game\'s own graphic, mask and '
        'colour bytes; scenery, ground installations, score line and text on the ULA; original pace; G+H in play: the in-game menu')
    ok = True
    plain = out / (name + '.nex')
    conv = zt.convert(str(z80), str(plain), Patch.tail_addr, True, quiet=True)
    bad = nextboot.check(str(plain), str(z80), None, (conv[1], conv[1] + len(conv[2])))
    ok = ok and not bad
    say('Plain     : %s  %s  boot %s  (tail 0x%04X)' % (plain.name, md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200], Patch.tail_addr))
    nex = out / (name + '_sprites.nex')
    zt.convert(str(z80), str(nex), patch=Patch(z80), quiet=True)
    bad = boot_check(nex, z80, Patch(z80))
    ok = ok and not bad
    say('Sprites   : %s  %s' % (nex.name, md5(nex)))
    say('Boot      : %s' % ('simulated, OK (registers with R, all 48K RAM; converter loader and NEXLOAD)'
                            if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    # the original graphics with the in-game menu, and each language's two builds: the .nxc's other choices
    other = {}
    for suffix, stock, lang in VARIANTS[1:]:
        f = out / (name + suffix + '.nex')
        zt.convert(str(z80), str(f), patch=Patch(z80, stock=stock, lang=lang), quiet=True)
        bad = boot_check(f, z80, Patch(z80, stock=stock, lang=lang))
        ok = ok and not bad
        other[(stock, lang)] = f
        say('%-10s: %s  %s  boot %s  (%s%s, the in-game menu)' % (
            'Original' if stock and lang == 'en' else LANGUAGES[lang][0], f.name, md5(f), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200],
            'the original graphics' if stock else 'sprites', '' if lang == 'en' else ', ' + LANGUAGES[lang][0]))
    (out / (name + '_outputs.json')).write_text(json.dumps(dict(default=nex.name, plain=plain.name, colours={}), indent=1))
    a.nxc_language_profile = dict(stock=str(other[(True, 'en')]), translations={
        lname: dict(code=code, builds={None: str(other[(False, code)]), 'Original graphics': str(other[(True, code)])})
        for code, (lname, _words) in LANGUAGES.items()})
    rzxs = []
    for r in list(getattr(a, 'rzx', None) or []):
        from skoolkit.rzxplay import parse_rzx
        from skoolkit.snapshot import Snapshot as SS
        from . import rzx as RZ
        nsnap = sum(1 for b in parse_rzx(r) if isinstance(b.obj, SS))
        if nsnap > 1:
            s2 = out / (Path(r).stem + '_stripped.rzx')
            RZ.strip(r, str(s2))
            say('RZX       : %s had %d autosave snapshots -> %s' % (Path(r).name, nsnap - 1, s2.name))
            r = str(s2)
        rzxs.append(r)
    if rzxs:
        quick = getattr(a, 'quick', None)
        with concurrent.futures.ProcessPoolExecutor(min(len(rzxs), os.cpu_count() or 1)) as pool:
            done = list(pool.map(_replay, [z80] * len(rzxs), rzxs, [quick] * len(rzxs), [2 if i == 0 else 0 for i in range(len(rzxs))]))
        states = []
        for path, (c, ex, got) in zip(rzxs, done):
            states += got
            fail = {k: v for k, v in c.items() if k.endswith('!')}
            ok = ok and not fail
            say('Verify    : %s %d frames%s: %d hooks (%d figures, %d update copies, %d other copies), %d R comparisons, '
                '%d figures and %d sprite pixels against the game\'s data, %d display bytes, %d updates back at the original\'s RAM, '
                'pace %+.3f lines an update: %s' % (
                    Path(path).name, c['frames'], ' (stop %d)' % quick if quick else '', c['hooks'], c['hooks plot'], c['hooks copy'],
                    c['hooks menu'], c['R comparisons'], c['figures compared'], c['sprite pixels compared'], c['display bytes compared'],
                    c['updates back at the original\'s RAM'], c['pace: mean lines an update gains (+) or loses (-), x1000'] / 1000,
                    'IDENTICAL' if not fail else 'FAILED %s' % fail))
            say('            most sprites on show %d, pattern bytes uploaded %d; pace %+d parts per million (an update is %d lines), '
                'furthest from the original\'s time at any copy %.1f lines'
                % (c['most sprites on show'], c['pattern bytes uploaded'],
                   c['pace: build faster (+) or slower (-) than the original, parts per million'], c['pace: lines an update in the original'],
                   c['pace: furthest from the original at any copy, lines x10'] / 10))
            for k, v in ex.items():
                say('            %s: %s' % (k, str(v)[:400]))
        counts = unit_tests(Patch(z80), states)
        fail = {k: v for k, v in counts.items() if k.endswith('!')}
        ok = ok and not fail and bool(counts.get('ABI cases')) and bool(counts.get('position cases'))
        say('Unit      : %s: %s' % ('PASSED' if not fail else 'FAILED', {k: v for k, v in counts.items()}))
        mc = menu_tests(z80, states)
        fail = {k: v for k, v in mc.items() if k.endswith('!')}
        ok = ok and not fail and bool(mc.get('in-game menu: opened, both trainers switched on, resumed: cases'))
        say('Menu      : %s: %s' % ('PASSED' if not fail else 'FAILED', {k: v for k, v in mc.items()}))
        names = list(negative_patches(Patch(z80)))
        stop = min(x for x in (quick, NEG_STOP) if x)
        with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
            neg = list(pool.map(_negative, [z80] * len(names), names, [rzxs[0]] * len(names), [stop] * len(names), [states] * len(names)))
        missed = [n for n, keys in neg if not keys]
        ok = ok and not missed
        # counted (lesson negative-control-must-reach-path): every control runs the replay and then the unit cases, so
        # none can pass for want of data; the in-game menu's two controls are its own cases'
        outcomes = {n: bool(keys) for n, keys in neg}
        outcomes['the original-graphics hook\'s R off by one'] = bool(mc.get('original graphics: an R off by one caught'))
        outcomes['a hook that never calls the in-game menu'] = bool(mc.get('in-game menu: a hook that never calls it caught'))
        runchecks.negatives(runchecks.RUN, outcomes)
        say('Negatives : %d of %d broken builds caught (%s, %d frames, then the unit tests)%s' % (
            len(neg) - len(missed), len(neg), Path(rzxs[0]).name, stop, '; MISSED %s' % missed if missed else ''))
        for n, keys in neg:
            say('            %s: %s' % (n, ', '.join(keys)[:150] or 'NOT CAUGHT'))
    else:
        say('Verify    : not requested; boot evidence only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)
