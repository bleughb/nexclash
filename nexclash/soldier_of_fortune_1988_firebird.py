"""Soldier of Fortune (1988, 48K) - engine 'soldier_of_fortune_1988_firebird'. Facts and decisions:
games/soldier_of_fortune_1988_firebird.md; hooks: asm/soldier_of_fortune_1988_firebird_hooks.asm; sites:
docs/sites/soldier_of_fortune_1988_firebird.json.

Stage B1: the overlay (card patch.xor-overlay-keep-ula). The plotters XOR the figures onto the screen exactly as the
original; one plot runs from the list dispatch (local.list.dispatch) to the next list loop head (local.list.next) with
interrupts off. The dispatch hook saves the screen window at the figure's address, the loop head hook XORs it with the
screen (the toggled bits are the figure's ink) and shows them as 4-bit sprites in the entry's ink colour; the scene
entry (every pass redraws the scenery) and the clear hide them. The hooks map their own Next page at slot 4 and run on
its stack: the plotters and the renderer use SP as a data pointer, so no hook writes the game's stack.

verify(): replays the original; at every hook site it runs the original and the patched code (slot 4 paging and the
Next's sprite side modelled) from the same state to the resume point and compares registers, memory and the page map;
after each plot the sprites on show must be exactly the pixels every plot of the pass toggled.
"""
import collections
import copy
import os

from . import enginekit, hooklib, hwaddr, sitetable, tailplace, visiblecheck

NAME = 'soldier_of_fortune_1988_firebird'
T = sitetable.load(NAME)
S = T.site
CMP = tuple(i for i in hooklib.CMP_R if i != 15)     # all but R (refresh), T, MEMPTR
RSP, RPC, RT = 12, 24, 25
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24                   # not-address: Next page of alt ROM image 1
HK_PAGE, LO_PAGE = 26, 4        # not-address: the hooks' RAM page, slot 4's own page in a 48K game
HK_BANK = HK_PAGE // 2
SLOT4 = 4 * 0x2000              # not-address: where slot 4 starts in the CPU's view
TABLE_OFF = 0x400               # not-address: byte -> four pattern bytes, offset in the hook page
V_OVF = 0x08                    # not-address: figures past the cap (hook page offset, 16 bits)
V_N, V_USED = 0x03, 0x04        # not-address: figures and sprites in use (hook page offsets)
SPR_N, MAXFIG = 6, 21           # not-address: sprites a figure, figures a pass (as the hook source)
FRAME_T = 69888                 # not-address: T-states of a 48K frame
VIS_METHOD = ('at every frame end, the colour cells under the shown figure sprite pixels, read in the modelled '
              'colour map of the build (fill stores sent to ROM dropped; every plot run whole to prove it) against the map with no figure fills; same count on the original')
SPEED_T = 300                   # not-address: T at the game clock of one speed switch in and out

# site name: (hook symbol, resume: offsets from the site, or 'ix' = the entry's plotter (JP (IX)), kind)
HOOKS = {
    'local.list.dispatch': ('e_disp', 'ix', 'start'),
    'local.list.next': ('e_next', (3,), 'end'),
    'local.scene.entry': ('e_scene', (4,), 'hide'),
    'local.clear.pixels': ('e_clear', (3,), 'hide'),
    'local.text.cell': ('e_text', (4,), 'cut'),
}
HK = {S(n): dict(name=n, sym=h[0], resume=h[1], kind=h[2], orig=T.expected(n)[:3]) for n, h in HOOKS.items()}
INTERIORS = tuple(a + k for a in HK for k in (1, 2))
DISPATCH, LISTNEXT, SCENE, CLEAR, TEXT = (S(n) for n in HOOKS)
TEXT_STORE = TEXT + 7                       # not-address: the printer's LD (DE),A, 7 bytes into local.text.cell
# The figure-cell colour fills: the OR operand that makes D an attribute row (last byte of attr.writer and of
# local.attr.writer4) becomes 0x18, so the fill stores land in ROM (dropped) and the cells keep the scenery's colour.
COLOUR = tuple((S(n) + 7, 0x58, 0x18) for n in ('attr.writer', 'local.attr.writer4'))   # not-address: operand values
# fill store PC -> the operand site that makes its address (local.attr.fill: LD (DE),A at +3; fill4: +2 +4 +6 +8)
FILLS = dict([(S('local.attr.fill') + 3, COLOUR[0][0])] + [(S('local.attr.fill4') + k, COLOUR[1][0]) for k in (2, 4, 6, 8)])
ATTR_N = 768                                # not-address: attribute cells


def load_profile():
    return enginekit.load_profile(NAME)


def _operands_ok(snap):
    """The variables the hooks name are the operands the game's own code uses (proof by bytes, not by a listing)."""
    w = lambda a: sitetable.read(snap, a, 1)[0] | sitetable.read(snap, a + 1, 1)[0] << 8
    return (w(LISTNEXT + 1) == S('local.var.list_ptr') and w(DISPATCH + 2) == S('local.var.list_ptr')
            and w(SCENE + 2) == S('local.var.scene_sp') and w(TEXT + 2) == S('local.var.text_pos')
            and all(sitetable.read(snap, a, 1)[0] == old for a, old, _new in COLOUR)
            and w(S('plotter.entry') + 0x1E) == S('local.var.fig_attr')          # not-address: the clipped plotter's LD A,(nn)
            and w(S('local.plot4.entry') + 0x10) == S('local.var.fig_attr'))     # not-address: the 4-wide plotter's LD A,(nn)


def is_soldier_of_fortune_1988_firebird(snap):
    """The unpatched game: every site of the table, and the variables' operands. A SkoolKit snapshot says '48K' in
    .machine; a z80tonex one has only .is128."""
    try:
        if getattr(snap, 'machine', None) is None:
            ok = not getattr(snap, 'is128', True) and not [m for m in T.check(snap) if m[0] != 'machine']
        else:
            ok = T.accepts(snap)
        return ok and _operands_ok(snap)
    except (KeyError, IndexError, TypeError, AttributeError, ValueError):
        return False


V_TJP, V_NJP = 0x16, 0x18      # not-address: the text and list loop hooks' path vectors (hook page offsets)


def hook_page(syms):
    """The hooks' RAM page as the build holds it: state zero (no figure shown, no plot pending: both path vectors on
    their fast paths), the byte -> pattern bytes table."""
    page = bytearray(0x2000)
    page[V_TJP:V_TJP + 2] = syms['t_fast'].to_bytes(2, 'little')
    page[V_NJP:V_NJP + 2] = syms['n_fast'].to_bytes(2, 'little')
    for b in range(256):
        for k in range(4):
            page[TABLE_OFF + 4 * b + k] = (b >> (7 - 2 * k) & 1) << 4 | (b >> (6 - 2 * k) & 1)
    return bytes(page)


class Patch:
    name = 'Soldier of Fortune: figures as hardware sprites over the XOR figures (overlay, altrom hooks, own page)'
    uses_printer_buffer = True          # the game reads printer buffer bytes before writing them (rom_paths)
    keep_printer_buffer = True
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory

    def __init__(self, prof=None, rom_code=None, drop=()):
        from .build import rom48
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = rom_code or bytes.fromhex(h['rom'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        if self.regblock + 20 > 0x3D00:
            raise ValueError('ROM hooks too long')
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        page = bytearray(rom[0x2000:hwaddr.BANK_SIZE])
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.hkpage = hook_page(self.syms)
        self.sites = [(a, h['orig'], b'\xC3' + self.syms[h['sym']].to_bytes(2, 'little'))
                      for a, h in HK.items() if h['name'] not in drop]
        self.colour_sites = [] if 'colour' in drop else [(a, bytes([o]), bytes([n])) for a, o, n in COLOUR]
        self.extra_banks = {}

    def apply(self, snap):
        if not is_soldier_of_fortune_1988_firebird(snap):
            raise ValueError('Not the supported Soldier of Fortune snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        n = hwaddr.BANK_SIZE
        for a, old, new in self.sites + self.colour_sites:
            if bytes(ram[a - n:a - n + len(old)]) != old:
                raise ValueError('unexpected code at 0x%04X' % a)
        for a, old, new in self.sites + self.colour_sites:
            ram[a - n:a - n + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        self.info = tailplace.place(self, snap, keep_printer_buffer=True)    # card patch.tail-restore: no free place
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192), HK_BANK: self.hkpage + bytes(8192)}


class PlainPatch(tailplace.PlainAltrom):
    """The plain build: no hooks, the same tail placement, the printer buffer kept."""
    uses_printer_buffer = True


# ---------------------------------------------------------------------------------------------
# The Next side and one hook event
# ---------------------------------------------------------------------------------------------

def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return list(alt)


class HW:
    """NextRegs (0x07 speed, 0x34-0x39 sprite attributes, 0x40/0x41 palette, 0x19 clip, 0x15), the NextReg select
    and data ports, the pattern port behind port 0x303B (4-bit patterns: slot * 256 + half * 128)."""
    def __init__(self):
        self.nr = {}
        self.sel = 0
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(0x4000)            # not-address: 16K of pattern memory
        self.patp = 0
        self.pal = {}
        self.clip = [0, 255, 0, 191]
        self.clip_i = 0
        self.ports = collections.Counter()

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val
        elif reg == 0x41:
            self.pal[self.nr.get(0x40, 0)] = val
        elif reg == 0x1C and val & 2:
            self.clip_i = 0
        elif reg == 0x19:
            self.clip[self.clip_i & 3] = val
            self.clip_i += 1

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            return self.nr.get(self.sel, 0)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xFF == 0x5B:                     # not-address: the pattern port's low byte
            self.pat[self.patp % len(self.pat)] = value
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (value & 0x3F) * 256 + (128 if value & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = value
        else:
            self.ports[port] += 1

    def pixels(self, i):
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return set()
        if not (a3 & 0x40 and a4 & 0x80):
            return None
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        x1, x2, y1, y2 = self.clip
        out = set()
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                for n, v in ((0, b >> 4), (1, b & 15)):
                    xx = x + 2 * k + n
                    if v and x1 <= xx <= x2 and y1 <= y + j <= y2:
                        out.add((xx, y + j))
        return out

    def shown(self):
        """-> (ink pixels of every visible sprite, sprites that are not a visible 4-bit pattern, {ink colour index: n})"""
        out, bad = set(), 0
        if not self.nr.get(0x15, 0) & 1:
            return out, bad
        for i in range(128):
            q = self.pixels(i)
            if q is None:
                bad += 1
            else:
                out |= q
        return out, bad

    def colours(self):
        return {(self.attr[i][2] >> 4) for i in range(128) if self.attr[i][3] & 0x80}


class _Paged:
    """Slot 4 paging of the patched machine: NEXTREG 0x54 swaps 8K pages in and out of memory; other NextRegs go to HW."""
    def __init__(self, mem, hkpage, hw):
        self.mem, self.hw = mem, hw
        self.pages = {HK_PAGE: list(hkpage)}
        self.cur = LO_PAGE
        self.bad = []

    def nextreg(self, reg, val):
        if reg != hwaddr.NR_MMU0 + 4:
            if hwaddr.NR_MMU0 <= reg < hwaddr.NR_MMU0 + 8:
                self.bad.append('slot %d mapped!' % (reg - hwaddr.NR_MMU0))
            self.hw.nextreg(reg, val)
            return
        self.pages[self.cur] = self.mem[SLOT4:SLOT4 + 0x2000]
        if val not in self.pages:
            self.bad.append('page %d not modelled!' % val)
            self.pages[val] = [0] * 0x2000
        self.mem[SLOT4:SLOT4 + 0x2000] = self.pages.pop(val)
        self.cur = val


class _Quiet:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(sim, stops, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[RPC] not in stops:
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def run_setup(patch, mem, regs, hw):
    """The start-up code the loader stub runs once (palette, sprites hidden, clip window, sprites on)."""
    from skoolkit.simulator import Simulator
    from . import simpool, z80n
    m = list(mem)
    m[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra     # not-address: the stub's setup origin
    m[0xFF00:0xFF02] = [0xF0, 0xFF]     # not-address: simulator-only return address to a stop
    r = list(regs)
    r[RPC], r[RSP] = 0xD000, 0xFF00     # not-address: simulator-only start and stack
    sim = simpool.machine(Simulator, m, r, slot='sf_s', copy=True)
    z80n.install(sim, hw.nextreg)
    sim.set_tracer(hw)
    return _run(sim, {0xFFF0}, 20000)   # not-address: simulator-only stop


def event(patch, addr, mem, regs, hwst, alt):
    """One hook call from the original's state; hwst = {'hw': HW, 'page': the hook page}. -> (failures, info)"""
    from skoolkit.simulator import Simulator
    from . import simpool, z80n
    h = HK[addr]
    stops = {regs[8] << 8 | regs[9]} if h['resume'] == 'ix' else {addr + r for r in h['resume']}
    o = simpool.machine(Simulator, list(mem), list(regs), slot='sf_o', copy=True)
    o.set_tracer(_Quiet())
    if not _run(o, stops):
        return ['original did not reach the resume point!'], {}
    pm = list(mem)
    pm[0:hwaddr.SCREEN] = alt
    for a, _old, new in patch.sites + patch.colour_sites:
        pm[a:a + len(new)] = new
    p = simpool.machine(Simulator, pm, list(regs), slot='sf_p', copy=True)
    hw = hwst['hw']
    pg = _Paged(p.memory, hwst['page'], hw)
    speed = hw.nr.get(7, 0)
    z80n.install(p, pg.nextreg)
    p.set_tracer(hw)
    try:
        reached = _run(p, stops | {0x10000})
    except Exception as e:                      # a broken hook running away (a negative control)
        return ['hook crashed (%s)!' % str(e)[:60]], {}
    if not reached:
        return ['patched did not reach the resume point!'], {}
    fails = list(pg.bad)
    if pg.cur != LO_PAGE:
        return fails + ['page map not restored!'], {}
    hwst['page'] = pg.pages[HK_PAGE]
    for i in CMP:
        if o.registers[i] != p.registers[i]:
            fails.append('register %d!' % i)
    if hw.nr.get(7, 0) != speed:
        fails.append('speed not restored!')
    om, pmm = o.memory, p.memory
    if list(pmm[0:hwaddr.SCREEN]) != alt:
        fails.append('hook wrote the ROM!')
    skip = {a + k for a, _o, new in patch.sites + patch.colour_sites for k in range(len(new))}
    for a in range(hwaddr.SCREEN, 0x10000):
        if om[a] != pmm[a] and a not in skip:
            fails.append('memory 0x%04X!' % a)
            break
    return fails, {'t_o': o.registers[RT] - regs[RT], 't_p': p.registers[RT] - regs[RT]}


def plot_diff(patch, mem, regs, c):
    """The colour sites' proof, one whole plot (dispatch -> list loop head) on the original code and with the colour
    operands, from the same state (no hooks: the hook events are compared apart). The pixels and all other memory must
    be equal, the cell differences only cells the original's fill changed. The clipped plotter leaves the fill's row
    byte in D' (bit 6 clear): both machines then run in lockstep until D'/D agree again; nothing else may differ.
    -> failures"""
    from skoolkit.simulator import Simulator
    from . import simpool
    if not patch.colour_sites:
        return []
    o = simpool.machine(Simulator, list(mem), list(regs), slot='sf_do', copy=True)
    pm = list(mem)
    for a, _old, new in patch.colour_sites:
        pm[a] = new[0]
    p = simpool.machine(Simulator, pm, list(regs), slot='sf_dp', copy=True)
    o.set_tracer(_Quiet())
    p.set_tracer(_Quiet())
    if not (_run(o, {LISTNEXT}) and _run(p, {LISTNEXT})):
        return ['plot did not reach the list loop head!']
    c['plot differentials (colour sites)'] += 1
    skip = {a for a, _o, _n in patch.colour_sites}
    fails = []
    om, pmm = o.memory, p.memory
    diff = [a for a in range(hwaddr.SCREEN, 0x10000) if om[a] != pmm[a] and a not in skip]
    attr = range(hwaddr.ATTR, hwaddr.ATTR + ATTR_N)
    if any(a not in attr for a in diff):
        fails.append('plot with the colour sites changed memory other than cells!')
    if any(om[a] == mem[a] for a in diff):
        fails.append('a cell differs that the original fill did not change!')
    c['cells the build leaves unpainted (plot differentials)'] += len(diff)
    R1, R2 = o.registers, p.registers
    d = [i for i in CMP if R1[i] != R2[i]]
    if d:
        if d != [20]:                       # not-address: register index of D'
            return fails + ['registers %s differ after the plot!' % d]
        c['plots leaving D\' differing (lockstep)'] += 1
        for _n in range(200000):
            o.opcodes[om[R1[RPC]]]()
            p.opcodes[pmm[R2[RPC]]]()
            d = [i for i in CMP if R1[i] != R2[i]]
            if not d:
                break
            if not set(d) <= {4, 20}:       # not-address: D and D' register indexes
                return fails + ['D\' difference reached registers %s!' % d]
        else:
            return fails + ['D\' difference never settled!']
        if any(om[a] != pmm[a] for a in range(hwaddr.SCREEN, 0x10000) if a not in skip and a not in attr):
            fails.append('D\' difference reached memory!')
    return fails


def _pixels(before, after):
    """Screen pixels (x, y) whose bit differs between two 6144-byte pixel maps."""
    out = set()
    for i, (b0, b1) in enumerate(zip(before, after)):
        d = b0 ^ b1
        if d:
            y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
            x = (i & 31) * 8
            for k in range(8):
                if d >> (7 - k) & 1:
                    out.add((x + k, y))
    return out


def _ink(attr_byte):
    return (attr_byte & 7) | (8 if attr_byte & 0x40 else 0)


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

def verify(patch, rzx_path, stop=None, collect=0, progress=None, plotdiff=True):
    """plotdiff: run every plot whole on the original and with the colour sites (plot_diff); the negative controls
    leave it off (time)."""
    from . import simrun
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    sites = {a for a, _o, _n in patch.sites}
    psite = {a + k for a, _o, new in patch.sites + patch.colour_sites for k in range(len(new))}
    inter = set(INTERIORS)
    st = {'sim': None, 'frame': 0, 'last': None, 'figs': [], 'before': None, 'fx': 0, 'ready': False,
          'ink': set(), 'colours': set(), 'raw': None, 'vattr': None, 'nattr': None}
    hwst = {'hw': HW(), 'page': list(patch.hkpage)}
    states = []
    SCR = (hwaddr.SCREEN, hwaddr.SCREEN + hwaddr.SCREEN_SIZE)
    ATT = (hwaddr.ATTR, hwaddr.ATTR + ATTR_N)
    # the build's operand per fill store: 0x18 with the colour sites (stores land in ROM), 0x58 without
    op_of = {a: o for a, o, _n in COLOUR}
    op_of.update({a: new[0] for a, _o, new in patch.colour_sites})
    fill_shift = {pc: (op_of[site] - 0x58) << 8 for pc, site in FILLS.items()}     # not-address: the original operand

    def visible_cells(raw):
        """At a frame end: the colour cells under the shown figure pixels; how many differ from the colour map with no
        figure fills, in the original (raw) and in the build (vattr)."""
        cells = {(y >> 3) * 32 + (x >> 3) for x, y in st['ink'] if 0 <= x < 256 and 0 <= y < 192}
        va, na = st['vattr'], st['nattr']
        c['visible colour cells checked'] += len(cells)
        orig = [i for i in cells if raw[ATT[0] + i] != na[i]]
        c['visible colour cells holding a figure colour, original'] += len(orig)
        if orig and len(ex['original figure-colour cells (frame, cell, original, no fills)']) < 5:
            ex['original figure-colour cells (frame, cell, original, no fills)'].append(
                (st['frame'], orig[0], raw[ATT[0] + orig[0]], na[orig[0]]))
        bad = sum(va[i] != na[i] for i in cells)
        c['visible colour cells holding a figure colour, build'] += bad
        if bad:
            fail('visible colour cells hold a figure colour!', (bad,))

    def raw_of(mem):
        return mem.m if hasattr(mem, 'm') else mem

    def fail(k, info=()):
        c[k] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def sprites_check(where):
        want = set().union(*st['figs']) if st['figs'] else set()
        got, bad = hwst['hw'].shown()
        if bad:
            fail('sprite not a visible 4-bit pattern!', (where,))
        if got != want:
            fail('%s: sprite pixels differ from the plotted figures!' % where, (len(want), len(got), sorted(want ^ got)[:3]))
        else:
            c['sprite pixels compared'] += len(got)
        if hwst['hw'].colours() - st['colours'] and got:
            fail('%s: a sprite colour is not a shown figure\'s ink!' % where)

    class H:
        read_filter = (0, sites | inter | set(HK) | set(range(*ATT)))

        def on_sim(self, sim):
            st['sim'] = sim
            c['segments'] += 1

        def on_read(self, a, pc, mem):
            if ATT[0] <= a < ATT[1]:
                va = st['vattr']
                if va is not None and a != pc and va[a - ATT[0]] != raw_of(mem)[a]:
                    fail('game read a cell colour the build has different at 0x%04X!' % pc, (hex(a),))
                return
            if a != pc:
                return
            sim = st['sim']
            if a in inter:
                fail('jump into a patched instruction (0x%04X)!' % a)
                return
            key = (a, st['frame'], sim.registers[RT])
            if key == st['last']:
                return
            st['last'] = key
            raw = raw_of(mem)
            regs0 = list(sim.registers)
            st['raw'] = raw
            if not st['ready']:
                st['ready'] = True
                st['vattr'] = list(raw[ATT[0]:ATT[1]])
                st['nattr'] = list(raw[ATT[0]:ATT[1]])
                if not run_setup(patch, raw, regs0, hwst['hw']):
                    fail('setup did not return!')
            h = HK[a]
            kind = h['kind']
            # the original's side: what must be on show
            if kind == 'start':
                st['before'] = bytes(raw[SCR[0]:SCR[1]])
                st['attr'] = raw[S('local.var.fig_attr')]
                st['de'] = regs0[4] << 8 | regs0[5]
                c['plots'] += 1
                if plotdiff:
                    for k in plot_diff(patch, list(raw), regs0, c):
                        fail('plot differential: ' + k)
            elif kind == 'end' and st['before'] is not None:
                fig = _pixels(st['before'], bytes(raw[SCR[0]:SCR[1]]))
                st['before'] = None
                if SCR[0] <= st['de'] < SCR[1] and len(st['figs']) < MAXFIG:
                    st['figs'].append(fig)
                    st['colours'].add(_ink(st['attr'] & 0x7F))
                    c['plots shown as sprites'] += 1
                else:
                    c['plots left to the ULA (off the pixel area or past the cap)'] += 1
                    if fig:
                        fail('a plot left to the ULA toggled pixels!')
                st['ink'] = set().union(*st['figs']) if st['figs'] else set()
            elif kind == 'hide':
                st['figs'], st['ink'], st['colours'] = [], set(), set()
                st['before'] = None
            if a not in sites:
                return
            c['hook ' + h['name']] += 1
            mem0 = list(raw)
            if collect and len(states) < collect and kind in ('start', 'end') and c['hook ' + h['name']] % 37 == 3:
                states.append((h['name'], mem0, regs0, copy.deepcopy(hwst)))
            f, info = event(patch, a, mem0, regs0, hwst, alt)
            if info:
                tp, to = info['t_p'], info['t_o']
                wall = SPEED_T + max(0, tp - to - SPEED_T) / 8.0
                c['T extra worst ' + h['name']] = max(c['T extra worst ' + h['name']], int(wall))
                c['T extra sum ' + h['name']] += int(wall)
                st['fx'] += wall
            if kind in ('end', 'hide'):
                sprites_check(h['name'])
            for k in f:
                fail('%s: %s' % (h['name'], k))

        def on_write(self, a, v, pc, mem):
            if a in psite:
                fail('game wrote a patch site!', (hex(a), hex(pc)))
                return
            if st['vattr'] is not None and (ATT[0] <= a < ATT[1] or pc in FILLS):
                if pc in FILLS:                     # the build's store address for this fill
                    t = a + fill_shift[pc]
                    c['figure colour fill stores'] += 1
                    if a >= ATT[1]:
                        fail('a fill store past the colour cells (0x%04X)!' % a)
                    if ATT[0] <= t < ATT[1]:
                        st['vattr'][t - ATT[0]] = v
                    elif t >= hwaddr.SCREEN:
                        fail('a fill store the build sends into RAM (0x%04X)!' % t)
                    else:
                        c['figure colour fill stores sent into ROM (dropped)'] += 1
                else:
                    st['vattr'][a - ATT[0]] = v
                    st['nattr'][a - ATT[0]] = v
                return
            if pc == TEXT_STORE and st['figs'] and st['before'] is None and SCR[0] <= a < SCR[1]:
                i = a - SCR[0]          # the printer replaces the byte: its figure pixels leave the picture
                y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
                x = (i & 31) * 8
                gone = {(x + k, y) for k in range(8)}
                if gone & st['ink']:
                    c['text printer bytes over shown figure pixels (cut from the sprites)'] += 1
                    st['figs'] = [f - gone for f in st['figs']]
                    st['ink'] = set().union(*st['figs'])
                return
            if st['ink'] and st['before'] is None and SCR[0] <= a < SCR[1]:
                i = a - SCR[0]
                y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
                x = (i & 31) * 8
                old = raw_of(mem)[a]
                d = old ^ v
                if d and any(d >> (7 - k) & 1 and (x + k, y) in st['ink'] for k in range(8)):
                    c['other writes over a shown figure\'s pixels at 0x%04X' % pc] += 1

        def on_desync(self, *a):
            fail('replay desynchronised!', a[:1])

        def on_frame(self, n):
            st['frame'] = n
            if progress and n % 500 == 0:
                progress(n)
            if st['ready']:
                c['frame-end sprite checks'] += 1
                sprites_check('frame end')
                if st['raw'] is not None:
                    visible_cells(st['raw'])
                c['extra T frame max'] = max(c['extra T frame max'], int(st['fx']))
                c['extra T sum'] += int(st['fx'])
                st['fx'] = 0

    c['frames'] = simrun.play_rzx(rzx_path, H(), stop=stop)
    pg = hwst['page']
    c['figures past the cap (hook counter)'] = pg[V_OVF] | pg[V_OVF + 1] << 8
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# unit tests and negative controls
# ---------------------------------------------------------------------------------------------

def _scr_addr(x, y):
    return hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x >> 3


def _plot_case(patch, alt, start, end, de, shape, speed, attr, hwst=None, n_before=0):
    """A synthetic plot: the dispatch hook at screen address de, the shape's bytes XORed in, the loop head hook.
    -> (failures, the toggled pixels, hwst)"""
    _nm, mem, regs, _h = start
    _nm2, mem2, regs2, _h2 = end
    if hwst is None:
        hwst = {'hw': HW(), 'page': list(patch.hkpage)}
        run_setup(patch, mem, regs, hwst['hw'])
    hwst['hw'].nr[7] = speed
    if n_before:                            # earlier figures of the pass (their sprites shown)
        hwst['page'][V_N], hwst['page'][V_USED] = n_before, n_before * SPR_N
    m = list(mem)
    r = list(regs)
    r[4], r[5] = de >> 8, de & 0xFF
    m[S('local.var.fig_attr')] = attr
    r[RPC] = DISPATCH
    f, _i = event(patch, DISPATCH, m, r, hwst, alt)
    before = bytes(m[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE])
    m2 = list(mem2)
    m2[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE] = list(before)
    m2[S('local.var.fig_attr')] = attr
    for (dx, dy), v in shape.items():
        y0 = ((de >> 5 & 0xC0) | (de >> 8 & 7) | (de >> 2 & 0x38)) + dy
        if y0 > 191:
            continue
        a = (_scr_addr(0, y0) & 0xFF00) | ((_scr_addr(0, y0) + (de & 0x1F) + dx) & 0xFF)   # not-address: the low byte wraps as the plotters' INC E
        m2[a] ^= v
    after = bytes(m2[hwaddr.SCREEN:hwaddr.SCREEN + hwaddr.SCREEN_SIZE])
    r2 = list(regs2)
    r2[RPC] = LISTNEXT
    f2, _i = event(patch, LISTNEXT, m2, r2, hwst, alt)
    return f + f2, _pixels(before, after), hwst


def unit_tests(patch, states, neg=None):
    """Cases the recording does not reach: figures at the screen's edges and bottom, every speed, the cap, the clear and
    the scene entry with sprites shown (hooklib.hide_cases' rule: hide hooks tested from shown sprites). FAIL! keys fail."""
    c = collections.Counter()
    alt = _alt(patch)
    starts = [s for s in states if s[0] == 'local.list.dispatch']
    ends = [s for s in states if s[0] == 'local.list.next']
    if not starts or not ends:
        c['no captured states FAIL!'] += 1
        return c
    st0, en0 = starts[0], ends[0]

    def note(name, fails):
        c[name + ' cases'] += 1
        if fails:
            c[name + ' FAIL!'] += 1
            if c['  example'] < 3:
                c['  example'] += 1
                c['  %s: %s' % (name, fails[:2])] += 1

    shape = {(dx, dy): (0x5A ^ (dx * 37 + dy * 11)) & 0xFF for dx in range(4) for dy in range(24)}
    for speed in range(4):
        for (x, y) in ((24, 16), (0, 0), (200, 100), (224, 120), (120, 170), (64, 184), (8, 191)):   # col + 3 <= 31: the plotters clip at the game window
            for attr in (0x45, 0x02, 0x47, 0x00):
                f, want, hw = _plot_case(patch, alt, st0, en0, _scr_addr(x, y), shape, speed, attr)
                got, bad = hw['hw'].shown()
                want = {(px, py) for px, py in want if px <= 255}
                if bad or got != want:
                    f = f + ['sprite pixels differ (%d wanted, %d shown)' % (len(want), len(got))]
                if got and hw['hw'].colours() != {_ink(attr)}:
                    f = f + ['colour %s, expected %d' % (hw['hw'].colours(), _ink(attr))]
                note('plot at the screen edges and bottom', f)
    # a second figure in the same pass keeps the first one's sprites
    f, w1, hw = _plot_case(patch, alt, st0, en0, _scr_addr(40, 60), shape, 0, 0x45)
    f2, w2, hw = _plot_case(patch, alt, st0, en0, _scr_addr(160, 90), shape, 0, 0x46, hwst=hw)
    if hw['hw'].shown()[0] != (w1 | w2):
        f2 = f2 + ['two figures: sprites differ']
    note('two figures in one pass', f + f2)
    # the text cut: a printed cell over shown figures takes their pixels in its 8 bytes away (and nothing else)
    def byte_pixels(b):
        i = b - hwaddr.SCREEN
        y = (i >> 5 & 0xC0) | (i >> 8 & 7) | (i >> 2 & 0x38)
        return {((i & 31) * 8 + k, y) for k in range(8)}

    def text_at(hw, cell, speed):
        m, r = list(st0[1]), list(st0[2])
        r[RPC] = TEXT
        m[S('local.var.text_pos')], m[S('local.var.text_pos') + 1] = cell & 0xFF, cell >> 8
        hw['hw'].nr[7] = speed
        return event(patch, TEXT, m, r, hw, alt)[0]
    for speed in range(4):
        for (cx, cy, two) in ((5, 7, False), (6, 8, False), (7, 9, True), (20, 2, False), (6, 10, True), (21, 13, True)):
            f, w1, hw = _plot_case(patch, alt, st0, en0, _scr_addr(40, 60), shape, speed, 0x45)
            want = set(w1)
            if two:
                f2, w2, hw = _plot_case(patch, alt, st0, en0, _scr_addr(52, 70), shape, speed, 0x46, hwst=hw)
                f, want = f + f2, want | w2
            cell = _scr_addr(cx * 8, cy * 8)
            f3 = text_at(hw, cell, speed)
            for rr in range(8):
                want -= byte_pixels(cell + rr * 256)
            got, bad = hw['hw'].shown()
            if bad or got != want:
                f3 = f3 + ['text cut: %d wanted, %d shown' % (len(want), len(got))]
            note('text cell over shown figures', f + f3)
        hw = {'hw': HW(), 'page': list(patch.hkpage)}
        run_setup(patch, st0[1], st0[2], hw['hw'])
        f = text_at(hw, _scr_addr(48, 64), speed)
        note('text cell with no figure shown (fast path)', f + (['sprite shown'] if hw['hw'].shown()[0] else []))
    # the cap: a pass already holding MAXFIG figures leaves the next to the ULA (counted)
    hw0 = {'hw': HW(), 'page': list(patch.hkpage)}
    run_setup(patch, st0[1], st0[2], hw0['hw'])
    f, w, hw = _plot_case(patch, alt, st0, en0, _scr_addr(40, 60), shape, 1, 0x45, hwst=hw0, n_before=MAXFIG)
    ovf = hw['page'][V_OVF] | hw['page'][V_OVF + 1] << 8
    vis = [i for i in range(128) if hw['hw'].attr[i][3] & 0x80]
    note('figure past the cap left to the ULA', f + ([] if ovf == 1 and not vis else ['overflow %d, sprites %s' % (ovf, vis[:4])]))
    # off the pixel area: nothing shown
    f, w, hw = _plot_case(patch, alt, st0, en0, hwaddr.ATTR + 5, {}, 2, 0x45)
    note('figure address off the pixel area', f + ([] if not hw['hw'].shown()[0] else ['sprite shown']))
    # hide hooks from shown sprites
    for name, addr in (('scene entry', SCENE), ('clear', CLEAR)):
        for speed in range(4):
            f, w, hw = _plot_case(patch, alt, st0, en0, _scr_addr(40, 60), shape, speed, 0x45)
            f2, w2, hw = _plot_case(patch, alt, st0, en0, _scr_addr(100, 120), shape, speed, 0x43, hwst=hw)
            if not hw['hw'].shown()[0]:
                f = f + ['nothing shown before the hide']
            r = list(st0[2])
            r[RPC] = addr
            f3, _i = event(patch, addr, list(st0[1]), r, hw, alt)
            if hw['hw'].shown()[0] or hw['page'][V_N] or hw['page'][V_USED]:
                f3 = f3 + ['sprites left shown']
            note('%s hides every figure sprite' % name, f + f2 + f3)
    # the setup stub
    hw = HW()
    ok = run_setup(patch, st0[1], st0[2], hw) and hw.clip == [0, 255, 0, 191] and hw.nr.get(0x15, 0) & 1 \
        and hw.nr.get(0x4B) == 0 and hw.pal.get(16 * 5 + 1) == 0x16 and not any(a[3] & 0x80 for a in hw.attr)
    note('setup stub (palette, clip, enable, sprites hidden)', [] if ok else ['setup state wrong'])
    return c


def _broken(patch, sym, old, new):
    q = copy.copy(patch)
    code = bytearray(patch.rom_code)
    o = patch.syms[sym] - ROM_ORG
    if bytes(code[o:o + len(old)]) != old:
        raise ValueError('negative control %s: bytes %s, expected %s' % (sym, bytes(code[o:o + len(old)]).hex(), old.hex()))
    code[o:o + len(new)] = new
    q.rom_code = bytes(code)
    page = bytearray(patch.page)
    page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(code)] = code
    q.page = bytes(page)
    return q


def negative_patches(patch):
    """Broken builds the controls run: each must be DETECTED (verify or unit tests fail)."""
    out = []
    for nm, site in (('dispatch not hooked (no sprites)', 'local.list.dispatch'),
                     ('scene entry not hooked (old sprites stay)', 'local.scene.entry'),
                     ('text printer not hooked (figures stay over the text)', 'local.text.cell')):
        q = copy.copy(patch)
        q.sites = [s for s in patch.sites if s[0] != S(site)]
        out.append((nm, q))
    q = copy.copy(patch)
    q.colour_sites = []
    out.append(('figure-cell colour fills left in (colour clash)', q))
    out.append(('text cut skipped (figures stay over the text)', _broken(patch, 'neg_text', b'\xCD', b'\0\0\0')))
    out.append(('sprites one row low', _broken(patch, 'neg_y', b'\xC6\x20', b'\xC6\x21')))
    out.append(('list loop hook leaves the CPU at 28 MHz', _broken(patch, 'neg_spd', b'\xED\x92\x07', b'\0\0\0')))
    out.append(('clear leaves the sprites', _broken(patch, 'neg_clear', b'\xCD', b'\0\0\0')))
    out.append(('scene entry leaves the sprites', _broken(patch, 'neg_scene', b'\xCD', b'\0\0\0')))
    return out


# ---------------------------------------------------------------------------------------------
# build and auto
# ---------------------------------------------------------------------------------------------

def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch(True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = tailplace.boot_check(plain, z80, pp) + tailplace.boot_check(plain, z80, pp, nexload=True)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = tailplace.boot_check(spr, z80, patch) + tailplace.boot_check(spr, z80, patch, nexload=True)
    say(tailplace.line(patch.tail_place))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    from . import runchecks
    say('Game      : %s' % name)
    say('Engine    : %s (overlay: the XOR figures stay on the ULA, each plot\'s toggled pixels shown as sprites)' % NAME)
    ok, patch = build(z80, out, name, say)
    rzx = list(a.rzx or [])
    if not rzx:
        say('Verify    : no recording: build only, nothing verified')
    for r in rzx:
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=16)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 600, 600), plotdiff=False)[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states)):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        runchecks.measured(runchecks.RUN, 'hook events compared with the original code and the plotted figures',
                           sum(v for k, v in c.items() if k.startswith('hook ')), sum(v for k, v in c.items() if k.endswith('!')))
        vis = (c['visible colour cells checked'], c['visible colour cells holding a figure colour, build'],
               c['visible colour cells holding a figure colour, original'])
        visiblecheck.report(runchecks.RUN, VIS_METHOD, vis[0], vis[1], vis[2])
        say('Visible   : %s: %d cells checked, %d hold a figure colour, the original %d' % ((VIS_METHOD,) + vis))
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        if not c['plots shown as sprites'] or not c['sprite pixels compared']:
            fails['no figure shown or compared: nothing verified!'] = 1
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if k.endswith('cases')), len(negs) - len(missed), len(negs)))
        fr = max(c['frames'], 1)
        for nm in HOOKS:
            n = c['hook ' + nm]
            if n:
                say('Pace      : %s: %d calls (%.2f a frame), extra at the game clock %.0f T a call, worst %d T' % (
                    nm, n, n / fr, c['T extra sum ' + nm] / n, c['T extra worst ' + nm]))
        say('Pace      : extra T a frame: mean %.0f, worst %d (frame %d T)' % (c['extra T sum'] / fr, c['extra T frame max'], FRAME_T))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d plots (%d as sprites), %d sprite pixels compared, %d frame-end checks -> %s' % (
            os.path.basename(str(r)), c['frames'], c['plots'], c['plots shown as sprites'], c['sprite pixels compared'],
            c['frame-end sprite checks'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if k.startswith(('other writes', 'figures past', 'plots left', 'text printer', 'figure colour', 'plot differ',
                             'cells the build', 'plots leaving')):
                say('            %s: %d' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
