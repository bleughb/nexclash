"""The Sacred Armour of Antiriad (48K) - engine 'the_sacred_armour_of_antiriad'. Facts and decisions:
games/the_sacred_armour_of_antiriad.md; hooks: asm/the_sacred_armour_of_antiriad_hooks.asm; sites:
docs/sites/the_sacred_armour_of_antiriad.json.

Stage B1: the attribute shadow (patch.attribute-shadow, paged form). The game's logic reads the colour cells its
figure painter writes and no CPU memory is free, so the original colour map (the shadow, S) lives at offset 0x1800 of
a Next page that a hook maps at slot 2 only for the instructions that must see it: the readers read S, the painter
and its restore run whole on S, the scenery writers store to both maps, the colour convert and the colour animation
run on S and then on the visible map (M). The visible map keeps scenery colours only. Sprites (B1, second half): every figure draw also builds its 16 x 16 tiles as hardware sprites (4-bit patterns, graphic g
exactly, one colour per draw kind), per record (IX) groups; the erase and the room copy switch them off.

verify(): replays the original; at every hook site it runs the original and the patched code (paged memory model)
from the same state to the resume point and compares registers, memory outside the colour map, S against the
original's map (S must equal it), the page mapping after the hook; M is kept as its own model from hook to hook.
Outside the hooks any colour-map write fails; a read of a cell where M differs from S is counted per reader PC.
"""
import collections
import os

from . import enginekit, hooklib, hwaddr, sitetable, tailplace
from .detectors import is_the_sacred_armour_of_antiriad      # noqa: F401  (the registry's detector)

NAME = 'the_sacred_armour_of_antiriad'
T = sitetable.load(NAME)
S = T.site
ROM_ORG = 0x386E                # not-address: the alt ROM image's free span starts here
ALT_PAGE = 24
SH_PAGE, ULA_PAGE, LO_PAGE = 26, 10, 4      # not-address: Next pages: the shadow, slot 2's own, slot 4's own
SH_BANK = SH_PAGE // 2
ATTR, ATTR_N = hwaddr.ATTR, hwaddr.ATTR_SIZE
SH_OFF = ATTR - 0x4000          # not-address: the map's offset inside an 8K page of slot 2
RSP, RPC = 12, 24
DEAD = 64                       # not-address: stack bytes below SP a hook may leave different (its pushes and calls)

# site name: (patch offset, patch length, hook symbol, resume: 'ret' (the return address on the stack at entry) or
#             offsets from the site's address, kind)
HOOKS = {
    'local.attr.rd_bgtest': (0, 4, 'e_bgt', (4,), 'reader'),
    'local.attr.rd_c31a': (0, 5, 'e_r1a', (5,), 'reader'),
    'local.attr.rd_c3a9': (0, 5, 'e_ra9', (5,), 'reader'),
    'local.attr.rd_c3b3': (0, 4, 'e_rb3', (4, S('local.attr.hit_c3b3') - S('local.attr.rd_c3b3')), 'reader'),
    'local.attr.rd_c60f': (0, 3, 'e_r0f', (3,), 'reader'),
    'local.attr.rd_c61a': (0, 4, 'e_r1b', (4, 5), 'reader'),
    'local.attr.rd_c624': (0, 5, 'e_r24', (5,), 'reader'),
    'local.attr.paint': (0, 3, 'e_pnt', 'ret', 'painter'),
    'local.attr.unpaint': (0, 3, 'e_unp', 'ret', 'painter'),
    'local.attr.cpir': (0, 3, 'e_cpir', 'ret', 'convert'),
    'local.attr.anim': (0, 3, 'e_anim', 'ret', 'animation'),
    'local.attr.tile': (0, 4, 'e_tile', (4,), 'writer'),
    'local.attr.roomcopy': (6, 5, 'e_room', (11,), 'writer'),
    'local.attr.hud1': (0, 4, 'e_hd1', (4,), 'writer'),
    'local.attr.hud2': (0, 5, 'e_hd2', (5,), 'writer'),
    'local.attr.hud3': (0, 3, 'e_hd3', (3,), 'writer'),
    'local.attr.hud4': (0, 3, 'e_hd4', (3,), 'writer'),
    'local.attr.hud5': (0, 3, 'e_hd5', (3,), 'writer'),
    'local.attr.hud6': (0, 3, 'e_hd6', (3,), 'writer'),
    'local.attr.rect': (0, 4, 'e_rect', (4,), 'writer'),
    'local.attr.fill': (0, 3, 'e_fill', (3,), 'writer'),
    'local.attr.plane': (0, 3, 'e_plane', (3,), 'writer'),
    'local.attr.table': (3, 4, 'e_tab', (0, 7), 'writer'),
    'local.fig.draw_mask': (0, 3, 'e_dm', (3,), 'figure'),
    'local.fig.draw_or': (0, 3, 'e_do', (3,), 'figure'),
    'local.fig.draw_xor': (0, 3, 'e_dx', (3,), 'figure'),
    'local.fig.erase': (0, 3, 'e_er', (4,), 'figure'),
    'local.fig.killall': (0, 3, 'e_ka', (3,), 'figure'),
}
CALLOP = {'local.fig.draw_mask': 0xCD, 'local.fig.draw_or': 0xCD, 'local.fig.draw_xor': 0xC4}   # CALL / CALL NZ sites: the JP form is the default
SPR_PAGE_OFF = 0x100            # not-address: the sprite code's offset in the shadow page (seen at 0x8100 through slot 4)
TABLE_OFF = 0x800               # not-address: the byte -> four pattern bytes table's offset in that page
OWN_N = 128                     # not-address: sprites (4-bit patterns) the owner table covers
V_OVF, V_TILES = 0xD4, 0xD6     # not-address: the sprite code's counters, offsets in the shadow page
HK = {}
for _n, (_o, _len, _sym, _res, _kind) in HOOKS.items():
    _a = S(_n) + _o
    HK[_a] = dict(name=_n, orig=T.expected(_n)[_o:_o + _len], n=_len, sym=_sym, kind=_kind,
                  resume=_res if _res == 'ret' else tuple(S(_n) + r for r in _res))
INTERIORS = tuple(a + k for a, h in HK.items() for k in range(1, h['n']))
# the original's colour-map stores and reads that the hooks above take over (PCs inside the hooked spans)
PAINT_SPAN = (S('local.attr.paint'), S('local.attr.paint') + 0x3A)          # not-address: painter + restore length
CPIR_SPAN = (S('local.attr.cpir'), S('local.attr.cpir') + 10)               # not-address: the convert's length
ANIM_SPAN = (S('local.attr.anim'), S('local.attr.anim') + 0x3A)             # not-address: animation + its SET 6 call
COSMETIC = (T.site('local.cosmetic.dissolve'), T.site('local.cosmetic.copy'))   # death dissolve, scanner copy: noise reads


def load_profile():
    return enginekit.load_profile(NAME)


def _shadow_bank_of(patch):
    """The shadow page as the build holds it at start (the colour map region is filled per event)."""
    return patch.extra_banks[SH_BANK][:0x2000]


def _shadow_bank(snap, spr=b''):
    page = bytearray(hwaddr.BANK_SIZE)
    page[0:OWN_N] = b'\xff' * OWN_N                       # every sprite free
    page[SPR_PAGE_OFF:SPR_PAGE_OFF + len(spr)] = spr
    for b in range(256):                                    # a source byte as eight 1-bit pixels: four bytes of two 4-bit pixels
        for k in range(4):
            page[TABLE_OFF + 4 * b + k] = (b >> (7 - 2 * k) & 1) << 4 | (b >> (6 - 2 * k) & 1)
    page[SH_OFF:SH_OFF + ATTR_N] = snap.banks[5][SH_OFF:SH_OFF + ATTR_N]
    return bytes(page)


class Patch:
    name = 'Sacred Armour of Antiriad: colour map shadowed in a Next page, figures as hardware sprites (altrom hooks)'
    uses_printer_buffer = True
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
        self.spr = bytes.fromhex(h['spr'])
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
        self.sites = [(a, h['orig'], (bytes([CALLOP.get(h['name'], 0xC3)]) + self.syms[h['sym']].to_bytes(2, 'little')).ljust(h['n'], b'\0'))
                      for a, h in HK.items() if h['name'] not in drop]
        self.extra_banks = {}

    def apply(self, snap):
        if not is_the_sacred_armour_of_antiriad(snap):
            raise ValueError('Not the supported Sacred Armour of Antiriad snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(old)])
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - hwaddr.BANK_SIZE:a - hwaddr.BANK_SIZE + len(new)] = new
        n = hwaddr.BANK_SIZE
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])
        shadow = _shadow_bank(snap, self.spr)
        self.tail_addr = tailplace.FALLBACK      # card patch.tail-restore: no free memory, the tail's bytes go back
        enginekit.restore_tail(self, snap)       # before the game starts
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192), SH_BANK: shadow[0x0000:0x2000] + bytes(8192)}


class PlainPatch(tailplace.PlainAltrom):
    """The plain build: no hooks, the same tail restore."""
    uses_printer_buffer = True

    def apply(self, snap):
        self.tail_addr = tailplace.FALLBACK
        enginekit.restore_tail(self, snap)
        self.extra_banks = {self.PAGE // 2: self.page + bytes(8192)}


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:hwaddr.BANK_SIZE] = patch.page
    return alt


class _Paged:
    """Slot 2 and slot 4 paging of the patched machine: NEXTREG 0x52 / 0x54 swaps 8K pages in and out of memory."""
    def __init__(self, mem, shadow, m_attr):
        self.mem = mem
        self.pages = {SH_PAGE: shadow}
        mem[ATTR:ATTR + ATTR_N] = m_attr
        self.cur = {2: ULA_PAGE, 4: LO_PAGE}
        self.bad = []

    hw = None

    def nextreg(self, reg, val):
        slot = reg - hwaddr.NR_MMU0
        if slot not in (2, 4):
            if self.hw is not None:
                self.hw.nextreg(reg, val)
            else:
                self.bad.append('nextreg 0x%02X' % reg)
            return
        lo = slot * 0x2000
        self.pages[self.cur[slot]] = self.mem[lo:lo + 0x2000]
        if val not in self.pages:
            self.bad.append('page %d not modelled' % val)
            self.pages[val] = [0] * 0x2000
        self.mem[lo:lo + 0x2000] = self.pages.pop(val)
        self.cur[slot] = val


class HW:
    """The Next's sprite side as the hooks drive it: NextRegs 0x34-0x39 (attributes), 0x40/0x41 (palette), the clip window,
    the pattern port 0x5B behind port 0x303B (4-bit patterns: slot * 256 + half * 128). Also the port tracer."""
    def __init__(self):
        self.nr = {}
        self.attr = [[0] * 5 for _ in range(128)]
        self.pat = bytearray(hwaddr.BANK_SIZE * 2)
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
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % len(self.pat)] = value
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (value & 0x3F) * 256 + (128 if value & 0x80 else 0)
        else:
            self.ports[port] += 1

    def pixels(self, i):
        """Ink pixels (screen coordinates, inside the clip window) of sprite i, or None when it is not a visible 4-bit sprite."""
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
                    c = 2 * k + n
                    xx = x + c
                    if v and x1 <= xx <= x2 and y1 <= y + j <= y2:
                        out.add((xx, y + j))
        return out

    def shown(self):
        out, bad = set(), 0
        for i in range(128):
            q = self.pixels(i)
            if q is None:
                bad += 1
            else:
                out |= q
        return out, bad


def figure_pixels(mem, hl, de, b, c):
    """The figure's own pixels: graphic g (b bytes a row, c rows at de, the low byte wraps) at screen address hl, inside the clip window."""
    y = (hl >> 8 & 0x18) << 3 | (hl & 0xE0) >> 2 | (hl >> 8 & 7)
    x0 = (hl & 31) * 8
    out = set()
    for r in range(c):
        for j in range(b):
            v = mem[(de & 0xFF00) | ((de + r * b + j) & 0xFF)]
            for k in range(8):
                if v >> (7 - k) & 1 and x0 + 8 * j + k <= 255 and y + r <= 191:
                    out.add((x0 + 8 * j + k, y + r))
    return out


def run_setup(patch, mem, regs, hw):
    """The start-up code the loader stub runs once (palette, sprites off, clip, enable)."""
    from skoolkit.simulator import Simulator
    from . import simpool, z80n
    m = list(mem)
    m[0xD000:0xD000 + len(patch.stub_extra)] = patch.stub_extra
    m[0xFF00:0xFF02] = [0xF0, 0xFF]
    r = list(regs)
    r[RPC], r[RSP] = 0xD000, 0xFF00
    sim = simpool.machine(Simulator, m, r, slot='sa_s', copy=True)
    z80n.install(sim, hw.nextreg)
    sim.set_tracer(hw)
    return _run(sim, {0xFFF0}, 20000)


def _run(sim, stops, limit=400000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[RPC] not in stops:
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False
    return True


def event(patch, addr, mem, regs, m_attr, alt, hwst):
    """One hook call from the original's state (mem, regs) with the visible map model m_attr and the Next's sprite state
    hwst = {'hw': HW, 'page': the shadow page's bytes}. -> (failures list, new visible map)."""
    from skoolkit.simulator import Simulator
    from . import simpool, z80n
    h = HK[addr]
    if h['resume'] == 'ret':
        sp = regs[RSP]
        stops = {mem[sp] | mem[(sp + 1) & 0xFFFF] << 8}
    else:
        stops = set(h['resume'])
    o = simpool.machine(Simulator, list(mem), list(regs), slot='sa_o', copy=True)
    if not _run(o, stops):
        return ['original did not reach the resume point!'], m_attr
    pm = list(mem)
    pm[0:0x4000] = alt
    for a, _old, new in patch.sites:
        pm[a:a + len(new)] = new
    p = simpool.machine(Simulator, pm, list(regs), slot='sa_p', copy=True)
    shadow = list(hwst['page'])
    shadow[SH_OFF:SH_OFF + ATTR_N] = mem[ATTR:ATTR + ATTR_N]
    pg = _Paged(p.memory, shadow, m_attr)
    pg.hw = hwst['hw']
    z80n.install(p, pg.nextreg)
    p.set_tracer(pg.hw)
    stops_p = stops | {0x10000}
    if not _run(p, stops_p):
        return ['patched did not reach the resume point!'], m_attr
    fails = list(pg.bad)
    if pg.cur != {2: ULA_PAGE, 4: LO_PAGE}:
        fails.append('page map not restored!')
        return fails, m_attr
    sh = pg.pages[SH_PAGE]
    hwst['page'] = list(sh)
    om, pmm = o.memory, p.memory
    for i in hooklib.CMP_R:
        if i == 15:
            continue
        if o.registers[i] != p.registers[i]:
            fails.append('register %d!' % i)
    sp = o.registers[RSP]
    skip = {a + k for a, _o, new in patch.sites for k in range(len(new))}
    for a in range(0x4000, 0x10000):
        if ATTR <= a < ATTR + ATTR_N or 1 <= ((sp - a) & 0xFFFF) <= DEAD or a in skip:
            continue
        if om[a] != pmm[a]:
            fails.append('memory 0x%04X!' % a)
            break
    if sh[SH_OFF:SH_OFF + ATTR_N] != om[ATTR:ATTR + ATTR_N]:
        fails.append('shadow differs from the original map!')
    return fails, pmm[ATTR:ATTR + ATTR_N]


def figure_check(h, mem, regs, hwst, exp, c):
    """After a figure hook (or a room copy): the sprites on show are exactly the live figures' own pixels."""
    name = h['name']
    ix = regs[8] << 8 | regs[9]
    if name in ('local.fig.draw_mask', 'local.fig.draw_or', 'local.fig.draw_xor'):
        if name == 'local.fig.draw_xor' and regs[1] & 0x40:
            return []                               # CALL NZ not taken: no draw
        exp[ix] = figure_pixels(mem, regs[6] << 8 | regs[7], regs[4] << 8 | regs[5], regs[2], regs[3])
        c['sprite plots'] += 1
    elif name == 'local.fig.erase':
        exp.pop(ix, None)
    else:                                           # killall, room copy
        exp.clear()
    want = set().union(*exp.values()) if exp else set()
    got, bad = hwst['hw'].shown()
    c['figures live (sum)'] += len(exp)
    c['sprites live (max)'] = max(c['sprites live (max)'], sum(1 for i in range(128) if hwst['hw'].attr[i][3] & 0x80))
    c['sprite pixels (sum)'] += len(got)
    fails = []
    if bad:
        fails.append('sprite not a visible 4-bit pattern!')
    if got != want:
        fails.append('sprite pixels differ from the figures own pixels (%d missing, %d extra)!' % (len(want - got), len(got - want)))
    return fails


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    from . import simrun
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = list(_alt(patch))
    sites = {a for a, _o, _n in patch.sites}
    st = {'m': None, 'frame': 0, 'mem': None, 'regs': None, 'last': None, 'in': None}
    hwst = {'hw': HW(), 'page': None}
    exp = {}
    allowed = set()
    for a, h in HK.items():
        if h['resume'] != 'ret':
            allowed.update(range(a, a + h['n']))
    for lo, hi in (PAINT_SPAN, CPIR_SPAN, ANIM_SPAN):
        allowed.update(range(lo, hi))

    class H:
        read_filter = (ATTR + ATTR_N, sites)

        def on_sim(self, sim):
            st['sim'] = sim

        def on_read(self, a, pc, mem):
            if a == pc and a in sites:
                sim = st['sim']
                key = (a, sim.registers[25])
                if key == st['last']:
                    return
                st['last'] = key
                raw = mem.m if hasattr(mem, 'm') else mem
                if st['m'] is None:
                    st['m'] = list(raw[ATTR:ATTR + ATTR_N])
                    hwst['page'] = list(_shadow_bank_of(patch))
                    if not run_setup(patch, raw, sim.registers, hwst['hw']):
                        c['setup did not return!'] += 1
                c['hook ' + HK[a]['name']] += 1
                regs0 = list(sim.registers)
                mem0 = list(raw)
                f, st['m'] = event(patch, a, mem0, regs0, st['m'], alt, hwst)
                if HK[a]['kind'] == 'figure' or HK[a]['name'] == 'local.attr.roomcopy':
                    f += figure_check(HK[a], mem0, regs0, hwst, exp, c)
                for k in f:
                    c[HK[a]['name'] + ': ' + k] += 1
                    if len(ex[k]) < 5:
                        ex[k].append((st['frame'], hex(a)))
            elif ATTR <= a < ATTR + ATTR_N and a != pc and st['m'] is not None:
                raw = mem.m if hasattr(mem, 'm') else mem
                if raw[a] != st['m'][a - ATTR]:
                    k = 'read of a figure-painted cell at 0x%04X' % pc
                    if pc not in allowed and not any(lo <= pc < lo + 0x60 for lo in COSMETIC):
                        k += '!'
                    c[k] += 1

        def on_write(self, a, v, pc, mem):
            if ATTR <= a < ATTR + ATTR_N and st['m'] is not None and pc not in allowed:
                c['colour write outside the hooks at 0x%04X!' % pc] += 1

        def on_frame(self, n):
            st['frame'] = n
            if progress and n % 500 == 0:
                progress(n)

    c['frames'] = simrun.play_rzx(rzx_path, H(), stop=stop)
    if hwst['page']:
        pgb = hwst['page']
        c['sprite tiles built'] = pgb[V_TILES] | pgb[V_TILES + 1] << 8
        c['sprite lookups beyond 128 sprites or a 255-byte figure!'] = pgb[V_OVF]
        c['sprites live at the end'] = sum(1 for i in range(OWN_N) if pgb[i] != 0xFF)
        if not c['sprite lookups beyond 128 sprites or a 255-byte figure!']:
            del c['sprite lookups beyond 128 sprites or a 255-byte figure!']
    return c, dict(ex)


def unit_tests(patch, states, neg=()):
    return collections.Counter({'unit tests: stage B2': 0})


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    pp = PlainPatch(True)
    zt.convert(z80, plain, None, True, quiet=True, patch=pp, keep_printer_buffer=True)
    bad = enginekit.restored_boot_check(plain, z80, pp)
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = Patch()
    spr = os.path.join(out, name + '_sprites.nex')
    zt.convert(z80, spr, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    bad2 = enginekit.restored_boot_check(spr, z80, patch)
    say('Tail      : %d bytes at 0x%04X put back from the alt ROM before the game starts (tail restore)' % (patch.tail_restore_bytes, patch.tail_addr))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : the_sacred_armour_of_antiriad (colour map shadowed in a Next page; figures as hardware sprites)')
    ok, patch = build(z80, out, name, say)
    for r in list(a.rzx or []):
        c, ex = verify(patch, r, stop=getattr(a, 'quick', None))
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        ok = ok and not fails
        say('Verify    : %s  %d frames, %s -> %s' % (os.path.basename(str(r)), c['frames'], ', '.join(
            '%s %d' % (k, v) for k, v in sorted(c.items()) if k.startswith('hook ')), 'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in sorted(c.items()):
            if k.startswith('read of') or k.startswith('sprite') or k.startswith('figures'):
                say('            %s: %d' % (k, v))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:220]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
