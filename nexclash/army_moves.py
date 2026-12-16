"""Army Moves (Dinamic / Imagine, 1987, 128K, both parts): clash removal by a Layer 2 figure overlay.

The ULA bitmap stays the original's byte for byte; the attributes shown come from the clean buffer;
figures' ink goes on a double-buffered Layer 2 in plot order. See asm/army_moves_hooks.asm.
"""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
from . import enginekit, hooklib, nxb, simpool, z80tonex as zt
from .detectors import is_army_moves as is_army_moves

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'docs/profiles/army_moves.json'
SOURCE_MD5 = '9c14e2564e3f9956ff6ff973dac77537'
CMP = tuple(hooklib.CMP_R)
IMAGE_OFFSET = 0x6A0            # stored code image: bank offset = address - 0x8000 + this
W1, W2 = 1, 2
# site: (address, original CALL target, hook symbol, kind). Part 1 lives in bank 2 and image bank 4, part 2 in image bank 6.
CALLS = {W1: {0xA26F: (0xA3D4, 'h_plot1', 'plot'), 0x9EA5: (0xA462, 'h_rest1', 'rest'), 0x9EC7: (0xA462, 'h_copy1', 'copy'), 0x9F5B: (0xA460, 'h_show', 'show')},
         W2: {0xA26F: (0xA3D4, 'h_plot1', 'plot'), 0x9DDB: (0xA462, 'h_rest2', 'rest'), 0x9DFD: (0xA462, 'h_copy2', 'copy'), 0x9EF4: (0xA460, 'h_show', 'show')}}
ATTR_OPERAND = {W1: 0x9EBC, W2: 0x9DF2}
CLS = 0xBA63
IMAGE_END = 0xA200
# Enhanced only: (site, original bytes, hook, where the original and the hook meet, kind)
ENH_SITES = [(0xB944, bytes.fromhex('21B2B9'), 'h_tile', None, 'jp'), (0xB93F, bytes.fromhex('21BEB9'), 'h_clr', None, 'jp'),
             (0xB164, bytes.fromhex('2A36B7'), 'h_strip', 0xB167, 'jp'), (0xA5DB, bytes.fromhex('CD07A6'), 'h_flip', 0xA5DE, 'jp'),
             (0xA77F, bytes.fromhex('3A72A7'), 'h_scrl', 0xA782, 'jp'), (0xA809, bytes.fromhex('3A72A7'), 'h_scrr', 0xA80C, 'jp')]
FILL = 0xBA84
RESERVE_TOP_PAGE = 73
A_FIRST = 60
IMAGE_BANK = {W1: 4, W2: 6}
DECISIONS = {'figures': 'original bitmap on the ULA; figure ink in its own colour on Layer 2, in plot order',
             'scenery': 'keeps its own attributes', 'pace': 'original; hlib_pace K windows', 'outline': 'none',
             'enhanced': 'a colour set from the player\'s own Spec256 sets on a full-screen double-buffered Layer 2; menu option, off by default',
             'painted scenery': 'both parts\' backdrops behind Enhanced colours\' play area, from the .nxb picture pack beside the patch, read once at start-up; a toggle that needs Enhanced, off by default'}


LOAD_SCREEN = 'army_moves_loading.scr'    # the tape's 6,912-byte screen, beside the snapshot: game data, never in this repo
LOAD_MD5 = '288afbcde9dafeb403db600468753e1b'
PUBLISHER = 'Imagine / Dinamic, 1987'
# Enhanced (rework "enhanced", NEXCLASH_ARMY_MOVES_ENHANCED=1): the player's own Spec256 sets and the Spec256 palette
# (army_moves_art.PAL_NAME) beside the snapshot, under these names; army_moves_art turns them into the colour tables at
# build time. Game data and an unlicensed palette, never in this repo.
ENH_ENV = 'NEXCLASH_ARMY_MOVES_ENHANCED'
SET_MD5 = {1: 'cff317d26df3749cc3916b3fc22ac671', 2: 'b8f4aa91ed6d84333e56dcc94c43a758'}
NEG_STOP = 900                            # frames of the first recording each deliberately broken build replays
NEG_CAPTURE_STOP = 5000                    # 'capture not repaired' needs the game's next screen capture

# Painted scenery: the two parts' backdrops in the .nxb picture pack beside the patch (docs/formats/NXB.md), read once
# at start-up by the shared reader in the pack page (asm/army_moves_hooks.asm "Painted scenery"), into the pages the
# Enhanced code shows them from. Entry kind 0, number 1 or 2 (the part), codec PACK_CODEC: 256 x 128, a byte a pixel,
# Enhanced colours' Layer 2 palette numbers.
PACK_BANK, PACK_PAGE = 37, 74             # the reader's page: its code, the pack's path (INF1 nxb=... 37:1024), its state
PACK_GAME_ID = 'army-moves-1987'          # nxc-common catalogue/zx-spectrum.json
PACK_FITS = 'army-moves.backdrops.1'      # what the patch accepts: these two entries in this codec
PACK_CODEC = 'nxc.layer2-256x128@1'
PACK_SYSTEM = 'spectrum-next'
PACK_TOGGLE = 'Painted scenery'
BD_PAGE = {W1: 52, W2: 56}                # where each part's backdrop is shown from (army_moves_art.BD_PAGE)
BD_LEN = 32768
BD_PAGES = set(range(52, 60))
BD_WHAT = {W1: 'the sky and its clouds', W2: 'the jungle'}
# Each tested alone in the simulator (games/army_moves.md): part 1's code in bank 2 and its stored copy in bank 4.
TRAINERS = '''NInfinite lives
M 8 33067 0 0
Z 4 51147 0 0
NImmunity
M 8 35741 175 0
M 8 35742 50 0
M 8 35743 209 0
M 8 35744 254 0
M 4 53821 175 0
M 4 53822 50 0
M 4 53823 209 0
Z 4 53824 254 0
Y
'''


def _profile_path():
    return PROFILE


def load_profile():
    return enginekit.load_profile('army_moves')


class Patch:
    name = 'Army Moves 128K: clash removed by a Layer 2 figure overlay'
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000

    def __init__(self, source=None, enabled=True, enhanced=False, painted=False, art=None, reserve=False, shown=None,
                 pack_path=None):
        """painted: Painted scenery's line on (pk_on in the pack page). shown: {part: its 32,768 bytes}, the backdrops
        the set-up has read from the pack (the model's: the replay starts from what the reader leaves). pack_path: a test
        build's pack path, written into the reader's page (a release build leaves it to the loader)."""
        self.source = str(source) if source else None
        self.enabled = enabled
        self.enhanced = enhanced
        self.painted = painted
        self.shown = dict(shown or {}) if (enhanced and painted) else {}
        self.pack_path = pack_path
        self.art = art
        self.reserve = reserve or enhanced or painted
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.code = bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.slot1 = (25, self.syms['regblock'])
        self.altrom = self.altrom0 = (0x2800, 0x3D00)
        from .build import rom48
        self.ram = bytearray(rom48()[0x2000:0x4000])
        self.ram[0x800:0x800 + len(self.code)] = self.code
        self.ram[0x1E00:0x2000] = bytes(512)
        self.ram[self.syms['V_BACK'] - 0x2000] = 16
        self.ram[self.syms['V_PART'] - 0x2000] = 1
        self.ram[self.syms['V_RECT'] - 0x2000:self.syms['V_RECT'] - 0x2000 + 2] = (0x2700).to_bytes(2, 'little')
        self.ram[0x700:0x800] = bytes(256)
        self.ram[0x1C00:0x1D00] = bytes(256)
        self.ram[self.syms['V_K2'] - 0x2000] = 121 if enhanced else 119
        # The backdrop is on wherever a part has one: V_BDP1 / V_BDP2 stay 0 (none) until the set-up has read that
        # part's picture from the pack. Only Enhanced's code reads them.
        self.ram[self.syms['V_BDT'] - 0x2000] = 1
        if enhanced:
            self.ram[self.syms['V_ENH'] - 0x2000] = 1
            self.ram[0:len(art['tables'][1])] = art['tables'][1]
            self.ram[0x300:0x300 + len(art['tables'][2])] = art['tables'][2]
            self.ram[0x600:0x610] = art['zxtab'][:16]
            st = bytearray(self.stub_extra)
            st[self.syms['setup_enh'] - self.setup_call + 1] = 1
            at = self.syms['e_ula'] - self.setup_call
            st[at:at + 16] = art['ula']
            at = self.syms['e_palette'] - self.setup_call
            st[at:at + 512] = art['l2pal']
            self.stub_extra = bytes(st)
        self.sites = []
        self.world_sites = {W1: [], W2: []}
        self.site_info = {}
        if enabled:
            for world in (W1, W2):
                for a, (target, sym, kind) in CALLS[world].items():
                    self.world_sites[world].append((a, b'\xcd' + zt.w16(target), b'\xcd' + zt.w16(self.syms[sym])))
                    self.site_info[(world, a)] = (target, sym, kind)
                a = ATTR_OPERAND[world]
                self.world_sites[world].append((a, b'\xf0\x69', b'\xc0\x77'))
            self.cls_site = (CLS, b'\x3a\x8f\x5c', b'\xc3' + zt.w16(self.syms['h_cls']))
            self.fill_site = (FILL, b'\xe5\xd1\x13', b'\xc3' + zt.w16(self.syms['h_fill']))
            self.enh_sites = []
            self.enh_info = {}
            if enhanced:
                for a, old, sym, stop, kind in ENH_SITES:
                    new = bytes((old[0],)) + zt.w16(self.syms[sym]) if old[0] in (0xCD, 0xC3) and kind == 'call' else b'\xc3' + zt.w16(self.syms[sym])
                    if old[0] == 0xCD:
                        new = b'\xc3' + zt.w16(self.syms[sym])
                    self.enh_sites.append((a, old, new))
                    self.enh_info[a] = (stop, sym)
            self.sites = self.world_sites[W1] + [self.cls_site, self.fill_site] + self.enh_sites
        self._banks()

    def _banks(self):
        # Hidden ROM (page 25): tiny entry and return veneers only. Code and writable state: page 24.
        from .build import rom48
        self.page = bytearray(rom48()[0x2000:0x4000])
        for name in ('h_plot1', 'h_rest1', 'h_rest2', 'h_copy1', 'h_copy2', 'h_show', 'h_fill', 'h_cls', 'h_tile', 'h_clr', 'h_strip', 'h_flip', 'h_scrl', 'h_scrr'):
            at = self.syms[name] - 0x2000
            self.page[at:at + 4] = self.ram[at:at + 4]
        for i in range(len(self.code) - 4):
            if self.code[i:i + 4] == bytes.fromhex('ed9151ff'):
                at = 0x800 + i + 4
                self.page[at:at + 7] = self.ram[at:at + 7]
        self.extra_banks = {12: bytes(self.ram) + bytes(self.page)}
        if self.reserve:
            art = self.art
            top = (art['top_page'] if art else RESERVE_TOP_PAGE) // 2
            if art and min(art['pages']) < 52:
                raise ValueError('asset pages below the listed banks')
            if top >= PACK_BANK:
                raise ValueError('the Enhanced set reaches the pack page\'s bank')
            pages = {p: b for p, b in (art['pages'] if (art and self.enhanced) else {}).items() if p not in BD_PAGES}
            for bank in range(26, top + 1):
                self.extra_banks[bank] = pages.get(2 * bank, bytes(8192)) + pages.get(2 * bank + 1, bytes(8192))
            self.extra_banks[PACK_BANK] = bytes(self.pack_page()) + bytes(8192)

    def pack_page(self):
        """The reader's page (PACK_PAGE): the shared reader with this build's pack IDs, pk_on = the Painted scenery
        line, and a test build's path."""
        code = bytes.fromhex(load_profile()['hooks']['pack'])
        page = nxb.reader_page(code, self.syms, 0xE000, (PACK_GAME_ID, PACK_FITS, PACK_CODEC), self.pack_path)
        page[self.syms['pk_on'] - 0xE000] = 1 if self.painted else 0
        return page

    def apply(self, snap):
        if not is_army_moves(snap):
            raise ValueError('Not the supported Army Moves 128K release (MD5 %s)' % SOURCE_MD5)
        banks = {i: bytearray(snap.banks[i]) for i in range(8)}
        for a, old, new in self.sites if self.enabled else []:
            at = a - 0x8000
            if bytes(banks[2][at:at + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            banks[2][at:at + len(new)] = new
        if self.enabled:
            for world in (W1, W2):
                b = banks[IMAGE_BANK[world]]
                for a, old, new in self.world_sites[world]:
                    if a >= IMAGE_END:
                        continue    # the plot code is never swapped
                    at = a - 0x8000 + IMAGE_OFFSET
                    if bytes(b[at:at + len(old)]) != old:
                        raise ValueError('Original bytes differ in world %d image at %04X' % (world, a))
                    b[at:at + len(new)] = new
        snap.banks = type(snap.banks)((i, bytes(banks[i])) for i in range(8))


def build(source, destination, enabled=True):
    p = Patch(source, enabled)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


class View:
    """64K view of the game RAM + the Next pages the hook can map, per the model's MMU."""
    def __init__(self, mem, patch, page, pages):
        self.mem = bytearray(mem)
        self.patch, self.page, self.pages = patch, page, pages
        self.model = None
        self.world_patched = {}

    def __len__(self):
        return 65536

    def _map(self, a):
        s = a >> 13
        return self.model.nr.get(0x50 + s, (255, 255, 10, 11, 4, 5, 0, 1)[s])

    def __getitem__(self, a):
        if isinstance(a, slice):
            return bytes(self[i] for i in range(*a.indices(65536)))
        m = self._map(a)
        if a < 0x4000:
            if m == 255:
                if a >= 0x2000:
                    return self.patch.page[a - 0x2000]
                return self.mem[a]
            if m == 24:
                return self.page[a - 0x2000]
            return self.pages[m][a & 8191]
        if m in self.pages:
            return self.pages[m][a & 8191]
        return self.mem[a]

    def __setitem__(self, a, v):
        m = self._map(a)
        if a < 0x4000:
            if m == 24:
                self.page[a - 0x2000] = v
            elif m != 255:
                self.pages[m][a & 8191] = v
            return
        if m in self.pages:
            self.pages[m][a & 8191] = v
            return
        self.mem[a] = v


class Model(hooklib.NextModel):
    def __init__(self, sim, speed=0, line=0):
        super().__init__(sim, speed, line=line, lines=311, t_line=228)
        self.nr.update({0x50 + i: p for i, p in enumerate((255, 255, 10, 11, 4, 5, 0, 1))})
        self.nr[1] = 0x32
        self.io = []

    def write_port(self, regs, port, v, *args):
        if port in (0x243B, 0x253B) or port & 255 == 0x6B:
            return super().write_port(regs, port, v, *args)
        self.io.append((port, v))


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


class State:
    """What persists between hooks: the hook page, the L2 pages, the NextRegs that matter."""
    def __init__(self, patch):
        self.page = bytearray(patch.ram)
        self.pages = {p: bytearray(b'\xff' * 8192) for p in list(range(32, 48))}
        self.pages.update({p: bytearray(8192) for p in range(48, 52)})
        if patch.enhanced:
            self.pages.update({p: bytearray(b) for p, b in patch.art['pages'].items() if p not in BD_PAGES})
            self.pages.update({p: bytearray(8192) for p in BD_PAGES})     # the .nex's: the pack fills them
        for w, pic in patch.shown.items():                                # what the set-up read from the pack
            for i in range(4):
                self.pages[BD_PAGE[w] + i] = bytearray(pic[i * 8192:(i + 1) * 8192])
            self.page[patch.syms['V_BDP1' if w == W1 else 'V_BDP2'] - 0x2000] = BD_PAGE[w]
        self.nr = {0x12: 16, 0x69: 0, 0x17: 0}
        self.line = 0


def run_hook(patch, st, mem, regs, stop_pc, stop_sp=None, limit=8000000, speed=0):
    Sim = _rw()
    v = View(mem, patch, st.page, st.pages)
    s = simpool.machine(Sim, v, list(regs), 'army-hook')
    m = Model(s, speed, st.line)
    m.nr.update(st.nr)
    v.model = m
    n = 0
    R = s.registers
    while n == 0 or R[24] != stop_pc or (stop_sp is not None and R[12] != stop_sp):
        s.opcodes[v[R[24]]]()
        n += 1
        if n > limit:
            raise AssertionError('hook did not terminate at %04X' % R[24])
    st.line = m.line()
    for k in (0x12, 0x69, 0x17):
        if k in m.nr:
            st.nr[k] = m.nr[k]
    return list(R), v, m


class Overlay:
    """The expected picture, by an independent reading of the game's own plot state."""
    def __init__(self):
        self.back = {}
        self.front = {}
        self.fresh = False
        self.n = 0

    def plot(self, mem, part):
        if self.fresh:
            self.back = {}
            self.fresh = False
            self.n = 0
        self.n += 1
        blk = 0xA208
        row0, rows, col, cols, k = mem[blk], mem[blk + 1], mem[blk + 2], mem[blk + 3], mem[blk + 4]
        if not rows:
            return
        w = mem[blk - 5]
        n = w // 2
        src = mem[0xB736] | mem[0xB737] << 8
        shift = mem[0xB735] & 1
        paint = mem[0xA36C] != 0xC9
        figure = part == W1 and 0xC000 <= src < 0xD400
        attr = mem[0x5C8F] if paint else mem[0x77C1]
        ink = (attr & 7) | (8 if attr & 0x40 else 0)
        draw = paint or figure
        for r in range(rows):
            g = list(mem[src + r * w + i] for i in range(n))
            m = list(mem[src + r * w + n + i] for i in range(n))
            if shift:
                gg = [0] * (n + 1)
                mm = [0] * (n + 1)
                prev = 0
                for i in range(n):
                    gg[i] = (prev << 4 | g[i] >> 4) & 255
                    prev = g[i] & 15
                gg[n] = (prev << 4) & 255
                prev = 15
                for i in range(n):
                    mm[i] = (prev << 4 | m[i] >> 4) & 255
                    prev = m[i] & 15
                mm[n] = (prev << 4 | 15) & 255
                g, m = gg, mm
            y = row0 + r + 16
            for c in range(cols):
                gb, mb = g[k + c], m[k + c]
                x0 = (col + 1 + c) * 8
                for b in range(8):
                    xy = (x0 + b, y)
                    if gb & (128 >> b):
                        if draw:
                            self.back[xy] = ink
                        else:
                            self.back.pop(xy, None)
                    elif not mb & (128 >> b):
                        if draw:
                            self.back[xy] = 254
                        else:
                            self.back.pop(xy, None)


def _flat(sim):
    m = sim.memory
    return bytes(16384) + bytes(m.memory[1]) + bytes(m.memory[2]) + bytes(m.memory[3])


def world_of(mem):
    if mem[0x9EC7:0x9ECA] == b'\xcd\x62\xa4':
        return W1
    if mem[0x9DFD:0x9E00] == b'\xcd\x62\xa4':
        return W2
    return None


def verify(patch, rzx_path, stop=None, collect=0, progress=None, compare_every=1):
    """Replay the original; at every changed CALL run the hook on a copy of the state and compare
    with the original's run to its return (or the body entry): every register with R, all 48K RAM
    except the attributes the copy shows, B740 and the dead stack the original's call chain wrote.
    The Layer 2 picture is compared with an independent model at every publication."""
    from .rzx import trace
    from skoolkit.simulator import Simulator
    c = Counter()
    examples = defaultdict(list)
    states = []
    st = State(patch)
    ov = Overlay()
    fronts = {}

    def fail(key, detail):
        c[key + '!'] += 1
        if len(examples[key]) < 5:
            examples[key].append(detail)
    pcs = {a for w in (W1, W2) for a in CALLS[w]} | {CLS, FILL}
    enh = EnhModel(patch) if patch.enhanced else None
    if enh:
        pcs |= set(patch.enh_info)

    def on_pc(pc, sim):
        mem = _flat(sim)
        regs = list(sim.registers)
        w = world_of(mem)
        info = patch.site_info.get((w, pc)) if w else None
        if enh and pc in patch.enh_info:
            stop, sym = patch.enh_info[pc]
            if collect and sum(1 for x in states if x[0] == pc) < collect:
                states.append((pc, list(regs), bytes(mem), w))
            patched = bytearray(mem)
            for a, o, new in patch.world_sites[w or W1] + [patch.cls_site, patch.fill_site] + patch.enh_sites:
                patched[a:a + len(new)] = new
            ref = simpool.machine(Simulator, list(mem), regs, 'am-ref')
            sp = regs[12]
            if stop is None:            # the hook runs the body whole: to the caller
                stop = mem[sp] | mem[sp + 1] << 8
                sp += 2
            n = 0
            while n == 0 or ref.registers[24] != stop or ref.registers[12] != sp:
                ref.opcodes[ref.memory[ref.registers[24]]]()
                n += 1
            got, v, model = run_hook(patch, st, patched, regs, stop, sp)
            for i in CMP:
                if (bool(ref.registers[i]) != bool(got[i])) if i == 26 else ref.registers[i] != got[i]:
                    fail('registers differ', {'pc': hex(pc), 'reg': i, 'orig': ref.registers[i], 'got': got[i], 'sym': sym})
            expected = bytearray(ref.memory[0x4000:0x10000])
            actual = bytearray(v.mem[0x4000:0x10000])
            for a, o, new in patch.world_sites[w or W1] + [patch.cls_site, patch.fill_site] + patch.enh_sites:
                expected[a - 0x4000:a - 0x4000 + len(new)] = new
            for a in range(sp - 32, sp):
                expected[a - 0x4000] = actual[a - 0x4000]
            if actual != expected:
                bad = [a + 0x4000 for a, (x, y) in enumerate(zip(expected, actual)) if x != y]
                fail('48K RAM differs', {'pc': hex(pc), 'sym': sym, 'count': len(bad), 'addresses': [hex(x) for x in bad[:8]]})
            if model.nr[0x51] != 255 or model.nr[0x50] != 255 or model.nr[0x53] != 11:
                fail('MMU not restored', {'pc': hex(pc), 'sym': sym})
            if model.nr[7] != 0:
                fail('clock differs', {'pc': hex(pc), 'sym': sym})
            enh.event(sym, mem, w)
            c['hooks'] += 1
            c['hooks ' + sym] += 1
            c['R comparisons'] += 1
            return
        if pc in (CLS, FILL):
            old = (b'\x3a\x8f\x5c' if pc == CLS else b'\xe5\xd1\x13')
            if mem[pc:pc + 3] != old:
                fail('original changed a screen site', {'pc': hex(pc)})
            patched = bytearray(mem)
            for a, o, new in patch.world_sites[w or W1] + [patch.cls_site, patch.fill_site] + patch.enh_sites:
                patched[a:a + len(new)] = new
            stop = 0xBA66 if pc == CLS else 0xBA87
            ref = simpool.machine(Simulator, list(mem), regs, 'am-ref')
            n = 0
            while ref.registers[24] != stop:
                ref.opcodes[ref.memory[ref.registers[24]]]()
                n += 1
            got, v, model = run_hook(patch, st, patched, regs, stop)
            for i in CMP:
                if (bool(ref.registers[i]) != bool(got[i])) if i == 26 else ref.registers[i] != got[i]:
                    fail('registers differ', {'pc': hex(pc), 'reg': i, 'orig': ref.registers[i], 'got': got[i]})
            hl = regs[7] | regs[6] << 8
            if enh:
                enh.screen(pc, hl, regs, mem, w)
            if model.nr[0x53] != 11 or model.nr[0x50] != 255:
                fail('MMU not restored', {'pc': hex(pc)})
            if pc == CLS or 0x4000 <= hl < 0x5B00:
                if st.nr.get(0x69) != 0:
                    fail('overlay not hidden', {'pc': hex(pc)})
            c['screen hooks'] += 1
            c['R comparisons'] += 1
            return
        if not info:
            return
        target, sym, kind = info
        call = bytes((0xCD, target & 255, target >> 8))
        if mem[pc:pc + 3] != call:
            fail('site bytes changed', {'pc': hex(pc)})
            return
        if collect and sum(1 for x in states if x[0] == pc and x[3] == w) < collect:
            states.append((pc, regs, mem, w))
        patched = bytearray(mem)
        for a, old, new in patch.world_sites[w] + [patch.cls_site, patch.fill_site] + patch.enh_sites:
            patched[a:a + len(new)] = new
        if kind == 'copy' and not getattr(patch, 'attr_broken', False):
            patched[0xB740:0xB742] = b'\xc0\x77'
        ref = simpool.machine(Simulator, list(mem), regs, 'am-ref')
        ret = (pc + 3) & 0xFFFF
        if kind == 'show':
            # The build's screen: a cell painted at the last copy shows the clean colour; the hook must put it back.
            for i in range(416):
                if st.page[patch.syms['V_CAP'] - 0x2000] and mem[0x69F0 + i] != mem[0x77C0 + i]:
                    if mem[0x5840 + i] != mem[0x69F0 + i]:
                        fail('capture: a painted cell was overwritten on the screen', {'pc': hex(pc), 'cell': i})
                    patched[0x5840 + i] = mem[0x77C0 + i]
            ref.opcodes[mem[pc]]()
            got, v, model = run_hook(patch, st, patched, regs, target)
        else:
            sp = regs[12]
            n = 0
            R = ref.registers
            while n == 0 or R[24] != ret or R[12] != sp:
                ref.opcodes[ref.memory[R[24]]]()
                n += 1
            if kind == 'plot':
                ov.plot(mem, w)
            got, v, model = run_hook(patch, st, patched, regs, ret, sp)
        for i in CMP:
            if (bool(ref.registers[i]) != bool(got[i])) if i == 26 else ref.registers[i] != got[i]:
                fail('registers differ', {'pc': hex(pc), 'reg': i, 'orig': ref.registers[i], 'got': got[i], 'sym': sym})
        expected = bytearray(ref.memory[0x4000:0x10000])
        actual = bytearray(v.mem[0x4000:0x10000])
        for a, old, new in patch.world_sites[w] + [patch.cls_site, patch.fill_site] + patch.enh_sites:
            expected[a - 0x4000:a - 0x4000 + len(new)] = new
        # The stack below SP: the original's call chain wrote it, the hook's ran on its own stack.
        sp = regs[12]
        for a in range(sp - 32, sp):
            expected[a - 0x4000] = actual[a - 0x4000]
        if kind == 'copy':
            expected[0xB740 - 0x4000:0xB742 - 0x4000] = b'\xc0\x77'
            # Attributes shown: the clean buffer's, every byte.
            want = mem[0x77C0:0x77C0 + 416]
            shown = bytes(actual[0x5840 - 0x4000:0x5840 - 0x4000 + 416])
            if want != shown:
                fail('copy attributes are not the clean buffer', {'pc': hex(pc)})
            expected[0x5840 - 0x4000:0x5840 - 0x4000 + 416] = shown
        if actual != expected:
            bad = [a + 0x4000 for a, (x, y) in enumerate(zip(expected, actual)) if x != y]
            fail('48K RAM differs', {'pc': hex(pc), 'sym': sym, 'count': len(bad), 'addresses': [hex(x) for x in bad[:8]]})
        if model.nr[0x51] != 255 or model.nr[0x50] != 255 or model.nr.get(0x53, 11) != 11:
            fail('MMU not restored', {'pc': hex(pc)})
        if model.nr[7] != 0:
            fail('clock differs', {'pc': hex(pc), 'value': model.nr[7]})
        if enh:
            enh.hook(kind, mem, w, v, st, c, fail)
            if kind in ('plot', 'copy', 'rest', 'show'):
                c['hooks'] += 1
                c['hooks ' + kind] += 1
                c['48K bytes compared'] += 49152
                c['R comparisons'] += 1
            return
        if model.io:
            fail('extra game I/O', {'pc': hex(pc), 'io': model.io[:4]})
        if kind == 'rest':
            ov.fresh = True  # a restore wipes the work buffer
        c['hooks'] += 1
        c['hooks ' + kind] += 1
        c['48K bytes compared'] += 49152
        c['R comparisons'] += 1
        if kind == 'copy' and not enh:
            c['publications'] += 1
            # Front buffer against the independent model, and against the bitmap the copy wrote.
            front = st.nr[0x12]
            work = v.mem
            if st.nr[0x69] != 0x80:
                fail('overlay not on after publish', {})
            lit = 0
            picture = {}
            for y in range(16, 120):
                page = st.pages[front * 2 + (y >> 5)]
                row = (y & 31) << 8
                seg = page[row + 8:row + 248]
                if seg.count(255) == 240:
                    continue
                for xb, val in enumerate(seg):
                    if val != 255 and val != 254:
                        picture[(xb + 8, y)] = val
            want = {} if ov.fresh else {xy: val for xy, val in ov.back.items() if val != 254}
            if picture != want:
                diff = [k for k in set(picture) | set(want) if picture.get(k) != want.get(k)]
                fail('overlay differs from the model', {'pc': hex(pc), 'count': len(diff), 'ex': [(k, picture.get(k), want.get(k)) for k in sorted(diff)[:8]], 'n_pic': len(picture), 'n_want': len(want), 'pub': c['publications'], 'nplots': ov.n, 'part': w, 'V_PART': st.page[patch.syms['V_PART'] - 0x2000]})
            c['overlay pixels compared'] += len(picture)
            # Every pixel lit on Layer 2 is a set bit of the bitmap the copy wrote (screen row, work row).
            ref_mem = ref.memory
            for (x, y), val in picture.items():
                if not ov.fresh and not ref_mem[0x5DC0 + (y - 16) * 30 + (x - 8) // 8] & (128 >> (x & 7)):
                    fail('overlay pixel over a clear bitmap bit', {'x': x, 'y': y, 'pub': c['publications'], 'nplots': ov.n, 'val': val})
                    break
            ov.front = want
            ov.fresh = True
        if progress and c['hooks'] % 500 == 0:
            progress(c)
    frames, err = trace(str(rzx_path), pcs, on_pc, stop)
    c['frames'] = frames
    if err:
        fail('recording desynced', err)
    return (c, dict(examples), states) if collect else (c, dict(examples))


OPERANDS = (b'\xf0\x69',)


def SCREEN_SITES(patch):
    return [patch.cls_site, patch.fill_site]


def _patched_mem(patch, mem, w):
    out = bytearray(mem)
    for a, old, new in patch.world_sites[w] + SCREEN_SITES(patch) + (patch.enh_sites if patch.enhanced else []):
        out[a:a + len(new)] = new
    return out


def unit_tests(patch, states, neg=True):
    """Every hook at the four incoming clocks, both IFF values and eight R phases: registers with R and the clock the
    caller had; the MMU restored. The negative R control is in negative_patches, run by replay."""
    from skoolkit.simulator import Simulator
    c = Counter()
    for pc, regs, mem, w in states:
        if patch.enhanced and pc in patch.enh_info:
            target, sym = patch.enh_info[pc]
            for speed in range(4):
                for iff in (0, 1):
                    for refresh in (0, 127, 128, 255):
                        rr = list(regs)
                        rr[15] = refresh
                        rr[26] = iff
                        ref = simpool.machine(Simulator, list(mem), rr, 'unit-ref')
                        sp = rr[12]
                        if patch.enh_info[pc][0] is None:
                            target = mem[sp] | mem[sp + 1] << 8
                            sp += 2
                        n = 0
                        while n == 0 or ref.registers[24] != target or ref.registers[12] != sp:
                            ref.opcodes[ref.memory[ref.registers[24]]]()
                            n += 1
                        st = State(patch)
                        got, v, model = run_hook(patch, st, _patched_mem(patch, mem, w), rr, target, sp, speed=speed)
                        if any((bool(ref.registers[i]) != bool(got[i])) if i == 26 else ref.registers[i] != got[i] for i in CMP):
                            c['ABI registers differ!'] += 1
                        if model.nr[7] != speed:
                            c['incoming clock not restored!'] += 1
                        if model.nr[0x51] != 255 or model.nr[0x50] != 255 or model.nr.get(0x53, 11) != 11:
                            c['MMU not restored!'] += 1
                        c['ABI cases'] += 1
            continue
        target, sym, kind = patch.site_info[(w, pc)]
        ret = (pc + 3) & 0xFFFF
        for speed in range(4):
            for iff in (0, 1):
                for refresh in (0, 1, 126, 127, 128, 129, 254, 255):
                    rr = list(regs)
                    rr[15] = refresh
                    rr[26] = iff
                    ref = simpool.machine(Simulator, list(mem), rr, 'unit-ref')
                    if kind in ('cell', 'show'):
                        ref.opcodes[mem[pc]]()
                        stop, sp = target, None
                    else:
                        sp = rr[12]
                        n = 0
                        while n == 0 or ref.registers[24] != ret or ref.registers[12] != sp:
                            ref.opcodes[ref.memory[ref.registers[24]]]()
                            n += 1
                        stop = ret
                    st = State(patch)
                    got, v, model = run_hook(patch, st, _patched_mem(patch, mem, w), rr, stop, sp, speed=speed)
                    if any((bool(ref.registers[i]) != bool(got[i])) if i == 26 else ref.registers[i] != got[i] for i in CMP):
                        c['ABI registers differ!'] += 1
                    if model.nr[7] != speed:
                        c['incoming clock not restored!'] += 1
                    if model.nr[0x51] != 255 or model.nr[0x50] != 255:
                        c['MMU not restored!'] += 1
                    c['ABI cases'] += 1
    return c


def negative_patches(patch):
    """Deliberately broken builds: every one must fail the replay."""
    import copy
    out = {}

    def mutate(name, old, new, count=0):
        b = copy.deepcopy(patch)
        code = bytes(b.ram[0x800:0x800 + len(b.code)])
        i = code.find(old) if not count else list(_finds(code, old))[count]
        if i < 0:
            raise ValueError('negative %s: pattern not found' % name)
        b.ram[0x800 + i:0x800 + i + len(new)] = new
        b._banks()
        out[name] = b
    mutate('R off by one', bytes((0x3E, 0x100 - 21, 0xCD)), bytes((0x3E, 0x100 - 20)))
    mutate('clock left at 28 MHz', bytes.fromhex('3A303EED9207'), bytes.fromhex('3E0300ED9207'))
    mutate('x off by one column', bytes.fromhex('FD7E023C'), bytes.fromhex('FD7E0200'))
    mutate('wrong ink', bytes.fromhex('E607CB70'), bytes.fromhex('E603CB70'))
    mutate('MMU slot 0 left mapped', bytes.fromhex('ED9150FFDDE1C9'), bytes.fromhex('00000000DDE1C9'))
    mutate('stale figures never cleared', bytes.fromhex('3A373EB7C8AF'), bytes.fromhex('3A373EB7C9AF'))
    mutate('overlay never published', bytes.fromhex('ED926900') if False else bytes.fromhex('ED916980'), bytes.fromhex('ED916900'))
    mutate('overlay not hidden', bytes.fromhex('ED916900'), bytes.fromhex('ED916980'))
    mutate('capture not repaired', bytes.fromhex('7E0200'[:2] + '02'), bytes.fromhex('0000'))
    if patch.enhanced:
        out.pop('MMU slot 0 left mapped')
        mutate('MMU slot 0 left mapped', bytes.fromhex('ED91530BED9150FF'), bytes.fromhex('ED91530B00000000'))
        for name in ('x off by one column', 'wrong ink', 'overlay not hidden', 'capture not repaired', 'stale figures never cleared'):
            out.pop(name)

        def ret_at(name, sym):
            b = copy.deepcopy(patch)
            b.ram[b.syms[sym] - 0x2000] = 0xC9
            b._banks()
            out[name] = b
        ret_at('colour figures never drawn', 'e_plot')
        ret_at('picture never restored', 'e_ready')
        ret_at('scrolling zone not rebuilt', 'e_zone')
        ret_at('backdrop not laid at scene start', 'e_bdall')
        ret_at('scene clear not followed', 'e_fillc')
        ret_at('capture not followed', 'e_capture')
        ret_at('scenery tiles not followed', 'e_tile')
        b = copy.deepcopy(patch)
        b.ram[b.syms['V_BDT'] - 0x2000] ^= 1
        b._banks()
        out['Backdrop line ignored'] = b
        b = copy.deepcopy(patch)
        b.art = dict(b.art)
        b.art['pages'] = dict(b.art['pages'])
        for k in b.art['pages']:
            if k >= A_FIRST:
                page = bytearray(b.art['pages'][k])
                for i in range(len(page)):
                    if page[i] not in (0, 254, 255):
                        page[i] = page[i] ^ 1 or 1
                b.art['pages'][k] = bytes(page)
        b.art_model = patch.art
        out['colour table wrong'] = b
        for sym in ('h_scrl', 'h_tile', 'h_strip', 'h_flip'):
            b = copy.deepcopy(patch)
            b.enh_sites = [t if b.enh_info[t[0]][1] != sym else (t[0], t[1], t[1]) for t in b.enh_sites]
            out['%s site left out' % sym] = b
    b = copy.deepcopy(patch)
    for w in (W1, W2):
        b.world_sites[w] = [t if not (t[1][:2] in OPERANDS) else (t[0], t[1], t[1]) for t in b.world_sites[w]]
    b.attr_broken = True
    out['clash left: work attributes shown'] = b
    return out


def _finds(code, old):
    i = code.find(old)
    while i >= 0:
        yield i
        i = code.find(old, i + 1)


def run_negative(b, rzx, stop):
    c, ex = verify(b, rzx, stop=stop)
    return {k: v for k, v in c.items() if k.endswith('!')}


def loading_nex(nex, screen):
    """A built .nex -> the same with the loading screen in the NEX file (header byte 10 = 2), as the published .nxc."""
    if len(screen) != 6912 or nex[10] != 0:
        raise ValueError('Expected a .nex without a screen and a 6,912-byte loading screen')
    head = bytearray(nex[:512])
    head[10] = 2
    return bytes(head) + screen + nex[512:]


def find_screen(z80):
    """The original loading screen beside the snapshot, or None. A different file there is refused."""
    path = Path(z80).resolve().parent / LOAD_SCREEN
    if not path.is_file():
        return None
    data = path.read_bytes()
    if hashlib.md5(data).hexdigest() != LOAD_MD5:
        raise ValueError('%s is not the original loading screen (MD5 %s)' % (LOAD_SCREEN, LOAD_MD5))
    return data


def boot_check(nex, z80, patch):
    """Booted with and without NEXLOAD's printer buffer: every register with R and all 48K RAM against the patched
    snapshot, except the start-up tail's own bytes (and the printer buffer NEXLOAD overwrites). -> problems."""
    from . import nextboot
    s = zt.Z80Snapshot(str(z80))
    patch.apply(s)
    size = len(zt.build_tail(s, 0x8000, patch.slot1, True)[0])
    tail = zt.choose_tail_addr(s, size, None, False)[0]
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
            bank = 5 if a < 0x8000 else 2 if a < 0xC000 else s.port7ffd & 7
            if st['mem'][a] != s.banks[bank][a & 16383]:
                bad.append(('RAM', nexload, hex(a), s.banks[bank][a & 16383], st['mem'][a]))
    return bad


_ART = {}


def find_art(z80):
    """The colour tables from the two Spec256 sets and the Spec256 palette beside the snapshot (army_moves_art), or None
    without them. A set or palette that is not the expected file is refused. A rebuild from a recipe's export
    (IMPORTED) puts its plots, tiles and colours in place of the sets'."""
    key = str(Path(z80).resolve())
    if key not in _ART:
        _ART[key] = _find_art(z80)
    art = _ART[key]
    return _imported_art(art) if (art and IMPORTED) else art


def set_paths(z80):
    from . import army_moves_art as A
    d = Path(z80).resolve().parent
    return {pt: d / A.SETS[pt] for pt in A.SETS}


def _find_art(z80):
    from . import army_moves_art as A
    d = Path(z80).resolve().parent
    paths = set_paths(z80)
    if not all(p.is_file() for p in paths.values()) or not (d / A.PAL_NAME).is_file():
        return None
    for pt, p in paths.items():
        if hashlib.md5(p.read_bytes()).hexdigest() != SET_MD5[pt]:
            raise ValueError('%s is not the expected Spec256 set (MD5 %s)' % (p.name, SET_MD5[pt]))
    return A.compile_assets(str(z80), str(d), str(ROOT / 'docs/profiles/army_moves_records.json'))


# ---------------------------------------------------------------------------------------------
# The picture pack (.nxb) and the recipe's assets both ways
# ---------------------------------------------------------------------------------------------
# A rebuild from a recipe's export: NEXCLASH_ASSETS_FROM names the folder the assets were exported into (each under its
# recipe file name, the recipe beside them as recipe.nxcr); auto reads them back into IMPORTED, and the builds and the
# pack are made from them instead of from the Spec256 sets. Exported and read back unchanged, they give the same builds
# and pack byte for byte.
IMPORTED = {}


def record_id(w, p, kind):
    return 'part-%d-%s-%04x' % (w, 'plot' if kind == 'plot' else 'tile', p)


def _imported_art(art):
    """art with the recipe export's plots, tiles and colours in place (IMPORTED)."""
    art = dict(art)
    pages = dict(art['pages'])
    built = {w: {p: dict(r) for p, r in b.items()} for w, b in art['built'].items()}
    for w in (W1, W2):
        for p, r in built[w].items():
            data = IMPORTED.get(record_id(w, p, r['kind']))
            if data is None:
                continue
            if len(data) != len(r['stream']):
                raise ValueError('%s: %d bytes, the record %d' % (record_id(w, p, r['kind']), len(data), len(r['stream'])))
            r['stream'] = bytes(data)
            pg = bytearray(pages[r['page']])
            pg[r['off']:r['off'] + len(data)] = data
            pages[r['page']] = bytes(pg)
    if 'enhanced-palette' in IMPORTED:
        art['l2pal'] = bytes(IMPORTED['enhanced-palette'])
    if 'ula-colours' in IMPORTED:
        art['ula'] = bytes(IMPORTED['ula-colours'])
    art.update(pages=pages, built=built)
    return art


def backdrops(art):
    """{part: its 32,768 bytes}: the recipe export's (IMPORTED) in a rebuild, else the Spec256 sets'."""
    if 'backdrops' in IMPORTED:
        return {w: bytes(v[0]) for w, v in IMPORTED['backdrops'].items()}
    return {w: b''.join(art['pages'][BD_PAGE[w] + i] for i in range(4)) for w in (W1, W2)}


def picture_pack(z80, art):
    """-> (the .nxb's bytes, [what each entry is made from], {part: its picture}). Kind 0, number 1 and 2: part 1's
    and part 2's backdrops, each 256 x 128 bytes of Enhanced colours' Layer 2 palette numbers (PACK_CODEC)."""
    from . import army_moves_art as A
    pics = backdrops(art)
    if sorted(pics) != [W1, W2] or any(len(v) != BD_LEN for v in pics.values()):
        raise ValueError('a backdrop for each part, 32,768 bytes each')
    made = []
    for w in (W1, W2):
        if 'backdrops' in IMPORTED:
            src = [dict(file=IMPORTED['backdrops'][w][1], sha256=IMPORTED['backdrops'][w][2])]
        else:
            pal = Path(z80).resolve().parent / A.PAL_NAME
            src = [dict(file=p.name, sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (set_paths(z80)[w], pal)]
        made.append(dict(key=nxb.key(nxb.KIND_PLACE, w), kind=nxb.KIND_PLACE, number=w,
                         what='part %d\'s backdrop (%s), behind Enhanced colours\' play area' % (w, BD_WHAT[w]),
                         **{'from': src}))
    entries = {nxb.key(nxb.KIND_PLACE, w): pics[w] for w in (W1, W2)}
    data, made = nxb.build(PACK_SYSTEM, PACK_GAME_ID, PACK_FITS, PACK_CODEC, entries, made)
    return data, made, pics


def import_recipe(folder):
    """IMPORTED from a recipe's export in folder -> how many assets were read back."""
    import json
    import os
    from . import recipe_codecs
    doc = json.load(open(os.path.join(folder, 'recipe.nxcr')))
    every = dict(doc['assets'], **doc.get('pending_assets', {}))
    IMPORTED.clear()
    keep = lambda d: {k: a for k, a in d.items() if a['codec'] not in ('nxc.trainers@1', 'nxc.spectrum-loading-screen@1')}
    got = recipe_codecs.import_folder(dict(doc, assets=keep(doc['assets'])), folder)
    pics = {}
    for key, value in got.items():
        a = every[key]
        if a['codec'] == PACK_CODEC:
            path = os.path.join(folder, a['file'])
            w = int(a['params']['key'], 16) & 0xFFFF
            pics[w] = (value, a['file'], hashlib.sha256(open(path, 'rb').read()).hexdigest())
        else:
            IMPORTED[key] = value
    if pics:
        IMPORTED['backdrops'] = pics
    _ART.clear()
    return len(got)


def recipe(f, patch, art, screen_sha, pack_name, pack_made):
    """What the .nxcr says beyond what nxcr.create reads from the patch: -> dict(descriptions, declarations, pending,
    coverage). f: the finished .nxc (its options' stream numbers name the views); patch: an Enhanced build's Patch (its
    symbols and stub); art: the art it was built from; screen_sha: the loading screen's SHA-256; pack_name: the .nxb's
    file name beside the patch; pack_made: what each of its entries is made from (nxb.build)."""
    from . import nxc
    syms = patch.syms
    stream = {e['name'].decode('ascii'): e['stream'] for e in nxc.sets(f)}
    enh, scen = stream['Enhanced'], stream[PACK_TOGGLE]
    span = lambda bank, offset, length: dict(bank=bank, offset=offset, length=length)
    pal_at = 0x1000 + syms['e_palette'] - patch.setup_call         # bank 10: the stub at 0xC000, the set-up at 0xD000
    ula_at = 0x1000 + syms['e_ula'] - patch.setup_call
    pal = [dict(span=span(10, pal_at, 512), first=0)]
    shown = lambda page, off, length: span(page // 2, (page & 1) * 8192 + off, length)
    art_assets = {'enhanced-palette': dict(
        label='Enhanced colours\' Layer 2 palette: 256 colours (the Spec256 palette at 9 bits, 0 see-through, 254 and '
              '255 the plot\'s opaque black and its ink, unused entries the 16 Spectrum colours)', kind='palettes',
        access='editable', file='enhanced-palette.png', codec='nxc.next-palette@1', params=dict(colours=256),
        spans=[span(10, pal_at, 512)])}
    for w in (W1, W2):
        for p, r in sorted(art['built'][w].items()):
            n = len(r['stream'])
            plot = r['kind'] == 'plot'
            width = r['nb'] * 8 if plot else 8
            art_assets[record_id(w, p, r['kind'])] = dict(
                label='Part %d %s at $%04X' % (w, 'plot' if plot else 'tile', p), kind='sprites' if plot else 'tiles',
                access='editable', file=record_id(w, p, r['kind']) + '.png', codec='nxc.indexed-blocks@1',
                params=dict(width=width, height=n // width, runs=[dict(w=width, h=n // width, rows=1, cols=1)],
                            palettes=pal, transparent=0, ink_markers=True),
                spans=[shown(r['page'], r['off'], n)],
                notes='Stored colour indices. Index 0 skips a pixel, 254 is opaque black and 255 requests the current '
                      'game ink, shown in white. Tile bytes are shown eight pixels across in source order.')
    descriptions = {
        'Enhanced': 'The Spec256 conversion\'s colours on every figure and all the scenery: the jeep, the red bridge, '
                    'helicopters and jets, the soldier, parrots and palms, on a full-screen double-buffered Layer 2 '
                    'over the unchanged ULA. The panel in greens (the ULA\'s palette), its digits brighter than the '
                    'conversion\'s. Figures keep a black mask edge against the scenery. The colour of every plot '
                    '(part-N-plot-*) and scenery tile (part-N-tile-*), the palette (enhanced-palette) and the ULA\'s '
                    'colours (ula-colours) are assets here; the record tables in the hook page (bank 12, TAB1 / TAB2) '
                    'and the Spectrum colours\' places (ZXTAB) are made from them. The backdrops are Painted '
                    'scenery\'s. Off by default.',
        PACK_TOGGLE: 'The parts\' backdrops behind Enhanced colours\' play area (part 1\'s sky gradient and clouds, '
                     'part 2\'s dark jungle behind the palms, as the Spec256 sets give them), read once at start-up '
                     'from the .nxb picture pack beside the patch (part-1-backdrop, part-2-backdrop) into pages 52 to '
                     '59. Sets pk_on in the pack page (bank %d, 0x%04X) from 0 to 1. Needs Enhanced colours, whose '
                     'full-screen Layer 2 is what shows them. Without the pack, or with another, Enhanced plays on '
                     'black as before. Off by default.' % (PACK_BANK, syms['pk_on']),
    }
    hook = lambda label, effect, binding, text, mapped=None: dict(
        label=label, effect=effect, binding=binding, description=text,
        verification='Replayed against the original game\'s recordings at every hook (nexclash army_moves.verify): '
                     'every register with R and all 48K RAM, and the Layer 2 picture against an independent model; '
                     'unit tests on the hooks\' ABI and the pack reader.', **({'mapped': mapped} if mapped else {}))
    sites = lambda w: ', '.join('0x%04X' % a for a in sorted(CALLS[w]))
    enh_sites = ', '.join('0x%04X (%s)' % (a, sym) for a, _, sym, _, _ in ENH_SITES)
    declarations = {
        'hook-overlay': hook('Figures\' ink on Layer 2', 'display', 'base',
                             'The plot, restore, copy and show calls (part 1 %s; part 2 %s) go through the hooks in '
                             'the hook page (bank 12, mapped at 0x2000 while they run; entry veneers in page 25, the '
                             'hidden ROM): each figure\'s ink is drawn on a double-buffered Layer 2 (banks 16 to 21) '
                             'in the game\'s own plot order, over the unchanged bitmap. The copy\'s attribute operand '
                             '(0x%04X, 0x%04X: F0 69 -> C0 77) shows the clean buffer\'s attributes, so the scenery '
                             'keeps its own colours; the screen clear (0x%04X) and the fill (0x%04X) are followed.'
                             % (sites(W1), sites(W2), ATTR_OPERAND[W1], ATTR_OPERAND[W2], CLS, FILL)),
        'hook-enhanced': hook('Enhanced colours\' hooks', 'display', 'Enhanced',
                              'The scenery tiles, the clear, the strip, the flip and both scrolls (%s) go to the '
                              'Enhanced code, which draws every plot and tile in the Spec256 colours from the tables '
                              '(the Enhanced set turns V_ENH on and writes the tables, the palette and the ULA\'s '
                              'colours).' % enh_sites, art_assets),
        'setup': hook('Set-up (0xD000, the start-up stub)', 'other', 'base',
                      'Before the game starts: Layer 2 set up (the overlay\'s 16 Spectrum colours, both buffers '
                      'see-through); with Enhanced its palette (enhanced-palette), the ULA\'s colours (ula-colours) '
                      'and clean pages; then, with Painted scenery, the pack read (below).'),
        'pack-reader': hook('Painted scenery: the pack reader', 'display', PACK_TOGGLE,
                            'The shared .nxb reader (asm/lib/nxb_reader.asm) in the pack page (bank %d\'s lower page), '
                            'called once from the set-up: part 2\'s entry read into pages 52-55 and copied to 56-59, '
                            'then part 1\'s into 52-55, each checked (CRC-32, 32,768 bytes); V_BDP1 / V_BDP2 in the '
                            'hook page name a part\'s pages only once they hold its picture. Nothing is read in play.'
                            % PACK_BANK),
        'loading-screen': hook('Loading screen', 'display', 'base', 'The release\'s own loading screen, shown while '
                               'the patch applies.', {'loading-screen': dict(
                                   label='Loading screen', kind='loading-screens', access='editable',
                                   file='loading-screen.png', codec='nxc.spectrum-loading-screen@1',
                                   params=dict(source='nex-ula', sha256={'target-0': screen_sha}), spans=[])}),
        'cheats': hook('Cheats', 'logic', 'base', 'From the archive .pok for this 128K release, part 1, each tested '
                       'alone in the simulator: Infinite lives (33067 = 0, and in the stored part 1), Immunity '
                       '(35741-35744, and in the stored part 1). All off by default (trainer-table).',
                       {'trainer-table': dict(label='Cheats: each one\'s POKEs (bank, offset, value)', kind='trainers',
                                              access='editable', file='trainer-table.csv', codec='nxc.trainers@1',
                                              params={}, spans=[])}),
    }
    pending = {'ula-colours': dict(
        label='Enhanced colours\' ULA palette: the 16 colours under the panel and on the menus (the Spec256 panel\'s '
              'greens, its digits brighter), a byte each as NextReg 0x41 takes them', kind='palettes',
        view='set-%d' % enh, access='editable', owner=enh, file='ula-colours.png', codec='nxc.next-palette-8@1',
        params=dict(colours=16), spans=[span(10, ula_at, 16)])}
    for m in pack_made:
        w = m['number']
        pending['part-%d-backdrop' % w] = dict(
            label='Part %d backdrop (%s): 256 x 128, Enhanced colours\' palette numbers' % (w, BD_WHAT[w]),
            kind='playfields', view='set-%d-%d' % (min(enh, scen), max(enh, scen)), access='editable', owner=scen,
            file='part-%d-backdrop.png' % w, codec=PACK_CODEC, requires=['nxcr.pack-entry@1'], spans=[],
            params=dict(pack=pack_name, key='0x%08X' % m['key'], offset=m['offset'], length=m['length'],
                        crc32=m['crc32'], sources=m['from'], width=256, height=128, palette=span(10, pal_at, 512),
                        shown='rows 16 to 119 of the screen, columns 8 to 247, behind the scenery'))

    def coverage(sets, cov):
        names = {s['name'] for s in sets}
        cov = dict(cov, trainers='complete', options='complete', **{'loading-screens': 'complete'})
        if 'Enhanced' in names:
            cov.update(sprites='complete', tiles='complete', palettes='complete')
        if PACK_TOGGLE in names:
            cov.update(playfields='complete')
        return cov
    return dict(descriptions=descriptions, declarations=declarations, pending=pending, coverage=coverage)


# ---------------------------------------------------------------------------------------------
# The set-up's pack read on a model Next with a card (the shared reader's own code)
# ---------------------------------------------------------------------------------------------

class SetupRun(object):
    """The stub's set-up (0xD000 to its RET) on a SkoolKit Simulator: the stub page at slot 6, slot 7 the stub's upper
    page until the set-up maps the pack page; slots 4 to 7 paged (8K pages: the hook page, pages 52-59, the pack page
    as the build lists them); NextReg; the esxDOS calls on a card, as nexclash.nxbreader.Machine models them (F_OPEN,
    F_SEEK, F_READ, F_CLOSE, and the ROM, the alternate ROM and the interrupts each call must find)."""
    SLOTS = {0x54: 0x8000, 0x55: 0xA000, 0x56: 0xC000, 0x57: 0xE000}

    def __init__(self, patch, card, pack_page=None):
        from skoolkit.simulator import Simulator
        from . import nxbreader, z80n
        self._esx = nxbreader.Machine.esx
        m = [0] * 65536
        stub = bytearray(8192)
        stub[0x1000:0x1000 + len(patch.stub_extra)] = patch.stub_extra
        m[0xC000:0xE000] = stub
        self.sim = Simulator(m, {'SP': zt.STUB_SP})
        self.m, self.R = m, self.sim.registers
        self.nr = {0x07: 0, 0x0A: 0x01, 0x8C: 0x80, 0x50: 0xFF, 0x51: 0xFF, 0x54: 4, 0x55: 5, 0x56: zt.STUB_PAGE_LO,
                   0x57: zt.STUB_PAGE_HI}
        self.pages = {24: bytes(patch.ram), PACK_PAGE: bytes(pack_page if pack_page is not None else patch.pack_page())}
        self.pages.update({p: bytes(8192) for p in BD_PAGES})
        self.sel, self.card, self.files, self.calls, self.bad = 0, card, {}, [], []
        z80n.install(self.sim, self.nextreg)
        self.sim.set_tracer(self)

    def nextreg(self, reg, val):
        if reg in self.SLOTS:
            base, old = self.SLOTS[reg], self.nr[reg]
            self.pages[old] = bytes(self.m[base:base + 8192])
            self.m[base:base + 8192] = self.pages.get(val, bytes(8192))
        self.nr[reg] = val

    def page(self, p):
        for reg, base in self.SLOTS.items():
            if self.nr[reg] == p:
                return bytes(self.m[base:base + 8192])
        return self.pages.get(p, bytes(8192))

    def read_port(self, registers, port):
        return self.nr.get(self.sel, 0) if port == 0x253B else 0xFF

    def write_port(self, registers, port, value, *x):
        if port == 0x243B:
            self.sel = value
        elif port == 0x253B:
            self.nextreg(self.sel, value)

    def esx(self):
        return self._esx(self)

    def run(self, limit=60000000):
        """The set-up to its RET. -> T-states it took (its own; the card calls cost none here)."""
        R, m = self.R, self.m
        stop = 0x0005
        sp = (R[12] - 2) & 0xFFFF
        m[sp], m[sp + 1] = stop, 0
        R[12], R[24] = sp, Patch.setup_call
        R[26] = 0
        before = {k: self.nr[k] for k in (0x07, 0x54, 0x55, 0x56, 0x57)}
        t0, n, ops = R[25], 0, self.sim.opcodes
        while R[24] != stop:
            if R[24] == 0x0008 and self.nr[0x0A] & 0x10:
                self.esx()
                continue
            ops[m[R[24]]]()
            n += 1
            if n > limit:
                raise RuntimeError('the set-up did not return (PC %04X)' % R[24])
        if R[12] != (sp + 2) & 0xFFFF:
            self.bad.append('the set-up\'s stack not given back')
        after = {k: self.nr[k] for k in before}
        if after != before:
            self.bad.append('slots or the speed not given back: %s' % {k: (before[k], v) for k, v in after.items() if v != before[k]})
        if self.nr[0x0A] & 0x10:
            self.bad.append('the DivMMC automap left on')
        self.instructions = n
        return R[25] - t0


def setup_cases(patch, pics, pack_data, mutate=None):
    """The set-up's pack read through every path, on the shared reader's own code: -> (Counter (failures end in '!'),
    {case: (T-states, instructions, card calls)}). patch: an Enhanced build with Painted scenery on and a test path;
    pics: {part: picture}; pack_data: the pack."""
    import copy
    c = Counter()
    path = patch.pack_path
    page = patch.pack_page()
    if mutate:
        mutate(page, patch.syms)
    timing = {}

    def card_with(data):
        return {path: data} if data is not None else {}

    def entries_of(data):
        return {k: nxb.entry(data, k) for k, *_ in nxb.table(data)}

    def run(name, pt, card, want, pg=None):
        mc = SetupRun(pt, card, page if pg is None else pg)
        t = mc.run()
        got = {}
        hook = mc.page(24)
        for w in (W1, W2):
            v = hook[pt.syms['V_BDP1' if w == W1 else 'V_BDP2'] - 0x2000]
            if v:
                got[w] = (v, b''.join(mc.page(v + i) for i in range(4)))
        ok = not mc.bad and sorted(got) == sorted(want) and all(got[w] == (BD_PAGE[w], pics[w]) for w in want)
        c[name + (' ok' if ok else '!')] += 1
        if not ok:
            c['%s: %s, parts %s' % (name, mc.bad[:2], sorted(got)) + '!'] += 1
        timing[name] = (t, mc.instructions, len(mc.calls))
        return mc
    hdr = nxb.header(pack_data)
    every = entries_of(pack_data)
    k1, k2 = nxb.key(0, W1), nxb.key(0, W2)

    def spoilt(k):
        at, n, _ = nxb.find(pack_data, k)
        bad = bytearray(pack_data)
        bad[at + n // 2] ^= 0x20
        return bytes(bad)
    write = lambda es, game_id=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC: nxb.write(
        None, hdr['target_system'], game_id, fits, codec, es)
    run('the pack: both parts', patch, card_with(pack_data), [W1, W2])
    run('part 1\'s entry spoilt: part 2 only', patch, card_with(spoilt(k1)), [W2])
    run('part 2\'s entry spoilt: part 1 only', patch, card_with(spoilt(k2)), [W1])
    run('no pack at the path', patch, {}, [])
    run('another game\'s pack (game_id)', patch, card_with(write(every, game_id='another-game-1986')), [])
    run('another fit', patch, card_with(write(every, fits='army-moves.backdrops.2')), [])
    run('another codec', patch, card_with(write(every, codec='nxc.layer2-320x256-zx0@1')), [])
    run('part 1 alone in the pack', patch, card_with(write({k1: every[k1]})), [W1])
    run('part 2\'s entry one byte short: part 1 only', patch, card_with(write({k1: every[k1], k2: every[k2][:-1]})), [W1])
    run('part 1\'s entry one byte long: part 2 only', patch, card_with(write({k1: every[k1] + b'\0', k2: every[k2]})), [W2])
    run('a damaged header', patch, card_with(pack_data[:100] + bytes([pack_data[100] ^ 1]) + pack_data[101:]), [])
    off = copy.copy(patch)
    off.painted = False
    pg = bytearray(page)
    pg[patch.syms['pk_on'] - 0xE000] = 0
    mc = run('Painted scenery off, the pack there', off, card_with(pack_data), [], pg)
    c['no card call with Painted scenery off' + (' ok' if not mc.calls else '!')] += 1
    nopath = bytearray(page)
    nopath[nxb.READER_PATH:nxb.READER_PATH + nxb.PATH_AREA] = bytes(nxb.PATH_AREA)
    mc = run('no path (a loader that knows no packs)', patch, card_with(pack_data), [], nopath)
    c['no card call without a path' + (' ok' if not mc.calls else '!')] += 1
    plain = copy.copy(patch)
    plain.enhanced = False
    plain.stub_extra = bytes(Patch(patch.source, reserve=True, painted=True).stub_extra)
    mc = run('Painted scenery on without Enhanced', plain, card_with(pack_data), [])
    c['no card call without Enhanced' + (' ok' if not mc.calls else '!')] += 1
    return c, timing


def setup_negatives(patch, pics, pack_data):
    """Readers with one fault in Army Moves' own job: each must fail setup_cases. -> {name: caught}."""
    s = patch.syms
    out = {}

    def at(label, old, new, offset=0):
        def mutate(page, syms):
            i = syms[label] - 0xE000 + offset
            j = bytes(page).find(old, i, i + 96)
            if j < 0:
                raise ValueError('negative at %s: pattern not found' % label)
            page[j:j + len(new)] = new
        return mutate
    cases = {
        'pk_on not read': at('nxb_job', bytes.fromhex('B7C8'), bytes(2)),                         # OR A / RET Z
        'part 2 not copied to its pages': at('nxb_job', bytes.fromhex('EDB0'), bytes(2)),           # LDIR
        'V_BDP2 set though part 2 failed': at('nxb_job', bytes.fromhex('3827'), bytes(2)),          # JR C,.w1
        'part 1 not read, V_BDP1 set': at('nxb_job', b'\xCD' + s['pk_read'].to_bytes(2, 'little') + b'\xD8', bytes(4), 40),
        'the length not checked': at('pk_read', bytes.fromhex('ED52C2'), bytes.fromhex('ED52000000')),     # SBC / JP NZ
    }
    for name, mutate in cases.items():
        try:
            c, _ = setup_cases(patch, pics, pack_data, mutate)
            out[name] = any(k.endswith('!') for k in c)
        except Exception as e:                    # a reader that crashes is caught too
            out[name] = 'crashed: %s' % str(e)[:80]
    return out


def _patch(z80, mode, pack_path=None):
    """mode 'default' (the published default: banks reserved to Enhanced's top, the pack page), 'painted' (the default
    with Painted scenery's line on: what its toggle changes), 'enhanced' (no backdrop: Painted scenery off, or no pack)
    or 'enhanced_painted' (both lines on, the model's pack read whole at start-up)."""
    if mode in ('default', 'painted'):
        return Patch(z80, reserve=True, painted=mode == 'painted', pack_path=pack_path)
    art = find_art(z80)
    painted = mode == 'enhanced_painted'
    return Patch(z80, art=art, enhanced=True, painted=painted, shown=backdrops(art) if painted else None,
                 pack_path=pack_path)


def _negative(z80, name, rzx, stop, mode='default'):
    """One deliberately broken build's replay (a process of its own): -> (name, its failure keys)."""
    return name, sorted(run_negative(negative_patches(_patch(z80, mode))[name], rzx, stop))


def _verify(z80, mode, path, quick, whole=None):
    """One replay in a process of its own: -> (mode, path, Counter, examples, states). whole: the recording with its
    separate starts, replayed from each one's own snapshot when the first start's replay desyncs."""
    c, ex, *got = verify(_patch(z80, mode), path, stop=quick, collect=1 if mode == 'enhanced_painted' else 0)
    if whole and [k for k in c if k.endswith('!')] == ['recording desynced!']:
        c, ex, *got = verify(_patch(z80, mode), whole, stop=quick, collect=1 if mode == 'enhanced_painted' else 0)
        c['replayed from each start\'s own snapshot'] += 1
    return mode, path, c, dict(ex), got[0] if got else []


def auto(a, z80, name, out, say):
    """nexclash.py auto: the sprite build (the overlay), with the loading screen when it is beside the snapshot, each
    boot-checked; with --rzx the replay proof, the ABI cases and the broken builds. With NEXCLASH_ARMY_MOVES_ENHANCED=1
    and the Spec256 sets and palette beside the snapshot it also writes Enhanced, the default and Enhanced with Painted
    scenery's line on, and the picture pack (<name>.nxb) with the parts' backdrops; the replay runs on the default, on
    Enhanced (no backdrop) and on Enhanced with the pack read, and the pack reader's cases run on a model card. The
    pace, soak, flicker and real loader proofs are the review run's (games/army_moves.md "Evidence")."""
    import concurrent.futures, json, os, tempfile
    from skoolkit.rzxplay import parse_rzx
    from skoolkit.snapshot import Snapshot
    from . import rzx as RZ
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    if not getattr(a, 'publisher', None):
        a.publisher = PUBLISHER
    if not getattr(a, 'pok', None):
        trainers = out / (name + '_verified.pok')
        trainers.write_text(TRAINERS)
        a.pok = str(trainers)
    say('Game      : Army Moves (Imagine / Dinamic, 1987, 128K, both parts)')
    say('Engine    : army_moves; original bitmap and scenery attributes on the ULA, figures\' ink on a double-buffered Layer 2; original pace')
    ok = True
    given = os.environ.get('NEXCLASH_ASSETS_FROM')
    if given:
        say('Assets    : %d read back from the recipe\'s export in %s: the builds and the pack made from them' % (
            import_recipe(given), given))
    pack_path = getattr(a, 'pack_path', None) or os.environ.get('NEXCLASH_PACK_PATH') or None
    modes = [('default', ('Sprites', 'Loading'), '_sprites'), ('painted', ('Painted', 'Painted ld'), '_painted')]
    vmodes = ['default']
    if os.environ.get(ENH_ENV):
        if find_art(z80) is None:
            from . import army_moves_art as A
            say('Enhanced  : %s=1 but the Spec256 sets and palette (%s) are not beside the snapshot' % (ENH_ENV, ', '.join(list(A.SETS.values()) + [A.PAL_NAME])))
            say('Result    : FAILED')
            return False
        modes += [('enhanced', ('Enhanced', 'Enh load'), '_enhanced'),
                  ('enhanced_painted', ('Enh+paint', 'Enh+p load'), '_enhanced_painted')]
        vmodes = ['default', 'enhanced', 'enhanced_painted']
    if pack_path:
        say('Pack path : %s, written into every build (a test build)' % pack_path)
    screen = find_screen(z80)
    if screen is None:
        say('Loading   : no %s beside the snapshot: builds without the loading screen' % LOAD_SCREEN)
    nexes = []
    for mode, (label, llabel), suffix in modes:
        nex = out / (name + suffix + '.nex')
        zt.convert(str(z80), str(nex), patch=_patch(z80, mode, pack_path), quiet=True)
        nexes.append((label, nex, mode))
        if screen is not None:
            loading = out / (name + suffix + '_loading.nex')
            loading.write_bytes(loading_nex(nex.read_bytes(), screen))
            nexes.append((llabel, loading, mode))
    for label, nex, mode in nexes:
        bad = boot_check(nex, z80, _patch(z80, mode, pack_path))
        ok = ok and not bad
        say('%-10s: %s  %s' % (label, nex.name, hashlib.md5(nex.read_bytes()).hexdigest()))
        say('Boot      : %s' % ('simulated, OK (registers with R, all 48K RAM; converter loader and NEXLOAD)' if not bad else 'MISMATCH %s' % str(bad[:3])[:300]))
    if os.environ.get(ENH_ENV):
        art = find_art(z80)
        pack, made, pics = picture_pack(z80, art)
        (out / (name + '.nxb')).write_bytes(pack)
        json.dump(dict(file=name + '.nxb', game_id=PACK_GAME_ID, fits=PACK_FITS, codec=PACK_CODEC,
                       sha256=hashlib.sha256(pack).hexdigest(), size=len(pack),
                       entries=[dict(m, key='0x%08X' % m['key']) for m in made]),
                  open(out / (name + '_pack.json'), 'w'), indent=1)
        say('Pack      : %s  %d bytes, %d pictures, SHA-256 %s  (%s, fits %s)' % (
            name + '.nxb', len(pack), len(made), hashlib.sha256(pack).hexdigest(), PACK_CODEC, PACK_FITS))
        pt = _patch(z80, 'enhanced_painted', pack_path or 'c:/nxc/Army Moves/Army Moves.nxb')
        c, timing = setup_cases(pt, pics, pack)
        fail = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fail
        say('Pack read : %d set-up cases on a model card, the shared reader\'s own code: %s' % (
            sum(c.values()), 'PASS' if not fail else 'FAIL %s' % fail))
        t, n, calls = timing['the pack: both parts']
        t0 = timing['Painted scenery off, the pack there'][0]
        say('            the read at start-up: %d instructions, %d T-states more than with the line off (%.1f ms at 28 MHz, '
            'card time apart), %d card calls; nothing is read in play' % (n, t - t0, (t - t0) / 28e3, calls))
        neg = setup_negatives(pt, pics, pack)
        missed = [k for k, v in neg.items() if v is not True]
        ok = ok and not missed
        say('            negative controls: %d of %d readers with a fault caught%s' % (
            len(neg) - len(missed), len(neg), '; MISSED %s' % missed if missed else ''))
    states, replayed = [], []
    with tempfile.TemporaryDirectory(prefix='army_moves_') as temp:
        wholes = {}
        for path in list(getattr(a, 'rzx', None) or []):
            first = path
            if sum(isinstance(b.obj, Snapshot) for b in parse_rzx(path)) > 1:
                # autosaves, or separate starts (p1cheat: test pokes between them): the first start replayed whole; if
                # it desyncs at the next start, each segment from its own snapshot, as the ROM path check replays it
                first = str(Path(temp) / Path(path).name)
                RZ.strip(path, first)
                wholes[first] = path
            replayed.append(first)
        jobs = [(m, p) for p in replayed for m in vmodes]
        if jobs:
            with concurrent.futures.ProcessPoolExecutor(min(len(jobs), os.cpu_count() or 1)) as pool:
                done = list(pool.map(_verify, [z80] * len(jobs), [m for m, _ in jobs], [p for _, p in jobs],
                                     [getattr(a, 'quick', None)] * len(jobs), [wholes.get(p) for _, p in jobs]))
            for mode, path, c, ex, got in done:
                states += got
                fail = {k: v for k, v in c.items() if k.endswith('!')}
                ok = ok and not fail
                say('Verify    : %s (%s%s) %d frames, %d hooks, %d R comparisons, %d Layer 2 pictures, %d pixels: %s' % (
                    Path(path).name, mode, ', each start from its own snapshot' if c.get('replayed from each start\'s own snapshot') else '',
                    c['frames'], c['hooks'], c['R comparisons'], c['publications'],
                    c.get('overlay pixels compared', 0) + c.get('Enhanced pixels compared', 0),
                    'IDENTICAL' if not fail else str(fail)))
                for k, v in ex.items():
                    say('            %s: %s' % (k, v))
        vmode = vmodes[-1]
        if states:
            counts = unit_tests(_patch(z80, vmode), states)
            fail = {k: v for k, v in counts.items() if k.endswith('!')}
            ok = ok and not fail
            say('Unit      : %s' % dict(counts))
            names = list(negative_patches(_patch(z80, vmode)))
            stops = [NEG_CAPTURE_STOP if n == 'capture not repaired' else NEG_STOP for n in names]
            with concurrent.futures.ProcessPoolExecutor(min(len(names), os.cpu_count() or 1)) as pool:
                done = list(pool.map(_negative, [z80] * len(names), names, [replayed[0]] * len(names), stops, [vmode] * len(names)))
            missed = [n for n, keys in done if not keys]
            ok = ok and not missed
            say('Negatives : %d of %d broken builds caught%s' % (len(done) - len(missed), len(done), '; MISSED %s' % missed if missed else ''))
        elif not replayed:
            say('Verify    : not requested; boot evidence only')
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return bool(ok)


def pg_row(st, bank, y):
    return st.pages[bank * 2 + (y >> 5)][(y & 31) * 256 + 8:(y & 31) * 256 + 248]


class EnhModel:
    """The expected Enhanced picture, independent of the hooks' rectangles and rings: what a pass must show is the clean
    picture when the pass begins plus that pass's plots in order, from the game's own state and the colour tables."""
    def __init__(self, patch):
        self.patch = patch
        self.art = getattr(patch, 'art_model', patch.art)
        self.c = bytearray(b'\xff' * (128 * 256))
        self.s = bytearray(128 * 256)
        self.pic = None
        self.panel = bytearray(b'\xff' * (192 * 256))
        self.ring = 0
        self.bdon = False
        self.zdirty = False
        self.src, self.flip = 0, 0
        self.fresh = True
        self.l2on = False
        self.bd = patch.shown
        self.back_after_publish = None
        self.part = W1
        self.zx = self.art['zxtab']

    def bdpixel(self, y, x):
        pic = self.bd.get(self.part)
        return pic[y * 256 + x] if pic else 0

    def begin(self):
        if self.zdirty:
            self.zone()
            self.zdirty = False
        if self.fresh:
            self.pic = bytearray(self.c)
            self.fresh = False

    def zone(self):
        for y in range(88, 120):
            for x in range(240):
                v = self.s[(y * 256) + 8 + (x + self.ring) % 240]
                self.c[y * 256 + 8 + x] = v if v else self.bdpixel(y, 8 + x)

    def scene(self):
        if not self.bdon:
            self.bdon = True
            for y in range(16, 120):
                for x in range(8, 248):
                    self.c[y * 256 + x] = self.bdpixel(y, x)

    def record(self, p):
        return self.art['built'][self.part].get(p)

    def tile(self, mem):
        self.part_of(mem)
        table = mem[0xB937] | mem[0xB938] << 8
        rows, cols, y0, col = mem[0xB73C], mem[0xB73E], mem[0xB734], mem[0xB735]
        clean = table == 0xAF74
        if clean:
            self.scene()
        if cols >= 31:
            return
        p = mem[0xB736] | mem[0xB737] << 8
        flip = 0
        if p == 0xA62A:
            p, flip = self.src, self.flip
        r = self.record(p)
        self.draw(clean, r['stream'] if r else None, flip, rows, cols, y0, col)

    def clear(self, mem):
        self.part_of(mem)
        table = mem[0xB937] | mem[0xB938] << 8
        rows, cols, y0, col = mem[0xB73C], mem[0xB73E], mem[0xB734], mem[0xB735]
        clean = table == 0xAF74
        if clean:
            self.scene()
        if cols >= 31:
            return
        self.draw(clean, None, 0, rows, cols, y0, col)

    def draw(self, clean, st, flip, rows, cols, y0, col):
        w = cols * 8
        for r in range(rows):
            for i in range(w):
                v = 0
                if st is not None:
                    k = r * w + (w - 1 - i if flip else i)
                    v = st[k] if k < len(st) else 0
                    v = 0 if v in (0, 254) else self.zx[7] if v == 255 else v
                if clean:
                    y, x = (y0 + r + 16) & 255, 8 + col * 8 + i
                    if self.part == W1 and y >= 88:
                        self.s[y * 256 + 8 + ((x - 8 + self.ring) % 240)] = v
                        self.zdirty = True
                    elif y < 128:
                        self.c[y * 256 + x] = v if v else self.bdpixel(y, x)
                else:
                    y, x = (y0 + r) & 255, col * 8 + i
                    if y >= 192:
                        continue
                    self.panel[y * 256 + x] = v if v else 255
                    if 16 <= y < 120 and v:
                        self.c[y * 256 + x] = v

    def part_of(self, mem):
        self.part = W1 if mem[0x9EC8:0x9ECA] == b'\x62\xa4' else W2

    def event(self, sym, mem, w):
        if sym == 'h_tile':
            self.tile(mem)
        elif sym == 'h_clr':
            self.clear(mem)
        elif sym == 'h_strip':
            p = mem[0xB736] | mem[0xB737] << 8
            if p != 0xA62A:
                self.src, self.flip = p, 0
        elif sym == 'h_flip':
            self.src, self.flip = mem[0xB736] | mem[0xB737] << 8, 1
        elif sym == 'h_scrl':
            self.ring = (self.ring + 4) % 240
            self.zdirty = True
        elif sym == 'h_scrr':
            self.ring = (self.ring - 4) % 240
            self.zdirty = True

    def screen(self, pc, hl, regs, mem, w):
        if pc == CLS or hl == 0x4000 or (0x4000 <= hl < 0x5800):
            self.panel = bytearray(b'\xff' * (192 * 256))
            for y in range(16, 120):
                pass
            self.l2on = False
        if pc != CLS and hl == 0x6B90:
            self.ring = 0
            self.bdon = False
            self.zdirty = False
            for y in range(16, 120):
                self.c[y * 256 + 8:y * 256 + 248] = b'\xff' * 240
                if y >= 88:
                    self.s[y * 256 + 8:y * 256 + 248] = bytes(240)

    def plot(self, mem):
        self.part_of(mem)
        blk = 0xA208
        row0, rows, col, cols, k = mem[blk], mem[blk + 1], mem[blk + 2], mem[blk + 3], mem[blk + 4]
        if not rows:
            return
        self.begin()
        w = mem[blk - 5]
        n = w // 2
        src = mem[0xB736] | mem[0xB737] << 8
        skip = (row0 - mem[0xB734]) & 255
        p = (src - 2 - skip * w) & 0xFFFF
        shift = mem[0xB735] & 1
        paint = mem[0xA36C] != 0xC9
        attr = mem[0x5C8F] if paint else mem[0x77C1]
        ink = self.zx[(attr & 7) | (8 if attr & 0x40 else 0)]
        r = self.record(p)
        if r is None:
            # the plain figure, in its ink, with a black mask
            for row in range(rows):
                g = [mem[src + row * w + i] for i in range(n)]
                m = [mem[src + row * w + n + i] for i in range(n)]
                if shift:
                    g2, m2, prev = [0] * (n + 1), [0] * (n + 1), 0
                    for i in range(n):
                        g2[i] = (prev << 4 | g[i] >> 4) & 255
                        prev = g[i] & 15
                    g2[n] = (prev << 4) & 255
                    prev = 15
                    for i in range(n):
                        m2[i] = (prev << 4 | m[i] >> 4) & 255
                        prev = m[i] & 15
                    m2[n] = (prev << 4 | 15) & 255
                    g, m = g2, m2
                y = row0 + row + 16
                for c in range(cols):
                    gb, mb = g[k + c], m[k + c]
                    x0 = (col + 1 + c) * 8
                    for b in range(8):
                        if gb & (128 >> b):
                            self.pic[y * 256 + x0 + b] = ink
                        elif not mb & (128 >> b):
                            self.pic[y * 256 + x0 + b] = 0
            return
        stride = r['nb'] * 8
        st = r['stream']
        sx = k * 8 - (4 if shift else 0)
        pad = 0
        if sx < 0:
            pad, sx = 4, 0
        count = min(cols * 8 - pad, stride - sx)
        dx = (col + 1) * 8 + pad
        for row in range(rows):
            y = row0 + row + 16
            base = (skip + row) * stride + sx
            for i in range(count):
                v = st[base + i]
                if v == 0:
                    continue
                if v == 254:
                    self.pic[y * 256 + dx + i] = self.bdpixel(y, dx + i) if r.get('hole') else 0
                else:
                    self.pic[y * 256 + dx + i] = ink if v == 255 else v

    def capture(self, mem, front):
        for y in range(16, 120):
            page = front[y >> 5]
            for xb in range(1, 31):
                a = 0x4000 | ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | xb
                byte = mem[a]
                at = mem[0x5800 + (y >> 3) * 32 + xb]
                br = 8 if at & 0x40 else 0
                ink, paper = self.zx[(at & 7) | br], self.zx[((at >> 3) & 7) | br]
                for b in range(8):
                    x = xb * 8 + b
                    v = page[(y & 31) * 256 + x]
                    if self.l2on and v not in (0, 254, 255):
                        pass
                    else:
                        v = ink if byte & (128 >> b) else paper
                    self.c[y * 256 + x] = v
        self.zdirty = False
        self.fresh = True

    def hook(self, kind, mem, w, v, st, c, fail):
        self.part_of(mem)
        if kind == 'plot':
            self.plot(mem)
        elif kind == 'rest':
            self.fresh = True
        elif kind == 'show':
            bank = st.nr[0x12]
            other = 19 if bank == 16 else 16
            self.capture(v.mem, {i: st.pages[bank * 2 + i] for i in range(4)})
        elif kind == 'copy':
            self.begin()
            bank = st.nr[0x12]
            self.l2on = True
            bad = 0
            first = None
            for y in range(16, 120):
                page = st.pages[bank * 2 + (y >> 5)]
                got = page[(y & 31) * 256 + 8:(y & 31) * 256 + 248]
                want = self.pic[y * 256 + 8:y * 256 + 248]
                if got != want:
                    for x, (a, b) in enumerate(zip(got, want)):
                        if a != b:
                            bad += 1
                            if first is None:
                                first = (x + 8, y, a, b)
            if bad:
                y0 = first[1]
                pg = st.pages[bank * 2 + (y0 >> 5)]
                fail('Enhanced picture differs from the model', {'count': bad, 'first': first, 'pub': c['publications'], 'part': self.part, 'bank': bank,
                     'got': list(pg[(y0 & 31) * 256 + 8:(y0 & 31) * 256 + 24]), 'want': list(self.pic[y0 * 256 + 8:y0 * 256 + 24]), 'ring': self.ring,
                     'cv': list(self.c[y0 * 256 + 8:y0 * 256 + 16]), 'vs': st.page[self.patch.syms['V_S'] - 0x2000], 'cpage': list(st.pages[44 + (y0 >> 5)][(y0 & 31) * 256 + 8:(y0 & 31) * 256 + 16]),
                     'rows_c_eq_model': sum(1 for y in range(16, 120) if st.pages[44 + (y >> 5)][(y & 31) * 256 + 8:(y & 31) * 256 + 248] == self.c[y * 256 + 8:y * 256 + 248]),
                     'got_eq_c': sum(1 for y in range(16, 120) if pg_row(st, bank, y) == st.pages[44 + (y >> 5)][(y & 31) * 256 + 8:(y & 31) * 256 + 248]),
                     'pic_eq_c': sum(1 for y in range(16, 120) if self.pic[y * 256 + 8:y * 256 + 248] == self.c[y * 256 + 8:y * 256 + 248]),
                     'zn': st.page[0x1E59], 'zd': st.page[0x1E58], 'full': st.page[0x1E57]})
            pb = 0
            for bk in (16, 19):
                for y in list(range(0, 16)) + list(range(120, 192)):
                    page = st.pages[bk * 2 + (y >> 5)]
                    if page[(y & 31) * 256:(y & 31) * 256 + 256] != self.panel[y * 256:y * 256 + 256]:
                        pb += 1
            if pb:
                fail('Enhanced panel differs from the model', {'rows': pb, 'pub': c['publications']})
            if not (v.model.nr.get(0x69, 0) & 0x80 if hasattr(v, 'model') and v.model else True):
                fail('overlay not on', {'pub': c['publications']})
            c['publications'] += 1
            c['Enhanced pictures compared'] += 1
            c['Enhanced pixels compared'] += 240 * 104
            self.fresh = True
