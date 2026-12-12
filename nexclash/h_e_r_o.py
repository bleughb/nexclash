"""H.E.R.O. (Activision, 1984, 48K) - engine 'h_e_r_o': the moving figures as hardware sprites over the game's own XOR
pixels (overlay). Facts and decisions: games/h_e_r_o.md; hooks: asm/h_e_r_o_hooks.asm; the places: docs/sites/h_e_r_o.json.

Every figure is a 16-pixel-wide image (2 bytes a row) that the game XORs onto the screen with one plotter, from 22 CALL
sites, or with the hero plotter (one CALL, 24 rows, the old and the new image). A hook at each CALL names the site by its
return address, shows or hides the figure's sprites, and goes on into the game's own plotter, so every screen byte stays the
original's (the laser and the walls read pixels). The wall-gated plotter (the hero walking in and out) draws only into cells
without bit 7: the hero stays on the ULA there and its sprites are hidden. The cell painters of the converted figures lose
their store (nothing tests those colours: only >= 8 and bit 7), so a figure has one colour of its own.
"""
import collections
import copy
import os

from . import enginekit, hooklib, hwaddr, runchecks, sitetable
from .detectors import is_h_e_r_o  # noqa: F401  (the registry's detector)

ENGINE = 'h_e_r_o'
T = sitetable.load(ENGINE)
S = T.site
CMP = tuple(hooklib.CMP)        # all but R (no LD A,R anywhere in the game's memory), T, MEMPTR

ROM_ORG = 0x386E                # not-address: the free span of the 48K ROM: the alt ROM image's hook base
ALT_PAGE = 24
TAIL_ADDR = hwaddr.PRINTER_BUFFER
NSPR = 16                       # not-address: sprites used: 8 slots of two
ENT_N, ENT_STRIDE, ENT_COL = 4, 16, 9           # not-address: creature records, their size, the colour byte
PLOTTER, PLOT_HERO, PLOT_GATED = S('plotter.entry'), S('local.plot.hero'), S('local.plot.gated')
PLOT_LEN, HERO_LEN, GATED_LEN = 0x40, 0x90, 0x80    # not-address: the plotters' sizes, to tell their writes
CLEARS = (S('screen.clear'), S('local.clear.play'))
ENT_TABLE, HERO_NEW = S('local.entity.table'), S('local.hero.new_screen')
GHOST = S('local.hero.ghost')
HERO_ROWS = 24                  # not-address: the hero image's rows
# the CALL sites of the one-image plotter: name -> (action, slot, palette offset). Actions: 0 hide a slot, 1 show a slot,
# 2 show a creature (slot from its record, palette from the record's colour byte), 3 hide a creature.
# Palette offsets (design line 4: one colour a figure type): the hero cyan (5, what the game's painter gives its cells),
# the miner yellow (6, the top cell of its painter), the chaser white (7), the blast bright white (15).
HERO, MINER, CHASER, BLAST = 0, 6, 5, 7
CALLS = {
    'hero_erase_cut': (0, HERO, 0), 'hero_draw_start': (1, HERO, 5), 'hero_erase_exit': (0, HERO, 0),
    'hero_draw_exit': (1, HERO, 5), 'hero_erase_leave': (0, HERO, 0), 'ent_draw_first': (2, 0, 0),
    'ent_erase': (3, 0, 0), 'ent_draw': (2, 0, 0), 'miner_draw_first': (1, MINER, 6), 'miner_erase': (0, MINER, 0),
    'miner_draw': (1, MINER, 6), 'ent_erase_dead': (3, 0, 0), 'ent_erase_burst': (3, 0, 0), 'ent_draw_burst': (2, 0, 0),
    'chaser_draw_first': (1, CHASER, 7), 'chaser_erase': (0, CHASER, 0), 'chaser_draw': (1, CHASER, 7),
    'hero_draw_land': (1, HERO, 5), 'blast_draw_first': (1, BLAST, 15), 'blast_erase': (0, BLAST, 0),
    'blast_draw': (1, BLAST, 15), 'hero_draw_place': (1, HERO, 5),
}
GATED = ('gated_old', 'gated_new', 'gated_row_a', 'gated_row_b')
COLOUR_NAMES = {'hero': 'cyan', 'miner': 'yellow', 'chaser': 'white', 'blast': 'bright white',
                'creatures': 'each its own colour byte (record offset 9)'}
# the painters whose stores go: site name, offset of the patched byte(s), the new bytes
PAINTERS = {'local.paint.hero': (2, b'\x00\x00'), 'local.paint.creature': (3, b'\x00'), 'local.paint.blast_a': (1, b'\x00'),
            'local.paint.blast_b': (2, b'\x00'), 'local.paint.miner': (0, b'\xC9')}
KIND_OF = {'hero_erase_cut': 'hero erase', 'hero_draw_start': 'hero draw', 'hero_erase_exit': 'hero erase',
           'hero_draw_exit': 'hero draw', 'hero_erase_leave': 'hero erase', 'hero_draw_land': 'hero draw',
           'hero_draw_place': 'hero draw'}


def load_profile():
    return enginekit.load_profile(ENGINE)


def call_sites():
    """[(name, address, action, slot, palette)] in table order."""
    return [(n, S('local.call.' + n), a, s, p) for n, (a, s, p) in CALLS.items()]


def kind_of(name):
    if name in KIND_OF:
        return KIND_OF[name]
    return name.split('_')[0] + (' draw' if CALLS[name][0] in (1, 2) else ' erase')


class HeroPatch:
    name = 'H.E.R.O. figures -> hardware sprites over the XOR figures (altrom, stateless, painter stores removed)'

    def __init__(self, prof=None, rom_code=None):
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        code = bytearray(rom_code if rom_code is not None else bytes.fromhex(h['rom']))
        sites = call_sites()
        tab = self.syms['tab'] - ROM_ORG
        if len(code) - tab != 1 + 5 * len(sites):
            raise ValueError('the hook table holds %d bytes, the call sites need %d' % (len(code) - tab, 1 + 5 * len(sites)))
        code[tab] = len(sites)
        for i, (n, a, act, slot, pal) in enumerate(sites):
            code[tab + 1 + 5 * i:tab + 6 + 5 * i] = bytes((a + 3 & 255, a + 3 >> 8, act, slot, pal))
        self.rom_code = bytes(code)
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = hwaddr.SCREEN + 0x9000    # not-address: the loader stub's own setup origin, outside game memory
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
        page = bytearray(rom[0x2000:0x4000])  # not-address: a test value
        page[ROM_ORG - 0x2000:ROM_ORG - 0x2000 + len(self.rom_code)] = self.rom_code
        self.page = bytes(page)
        self.sites = []             # (address, original bytes, new bytes)
        s = self.syms
        for n, a, act, slot, pal in sites:
            self.sites.append((a, T.expected('local.call.' + n)[:3], b'\xCD' + s['h_plot'].to_bytes(2, 'little')))
        self.sites.append((S('local.call.hero_plot'), T.expected('local.call.hero_plot')[:3],
                           b'\xCD' + s['h_hero'].to_bytes(2, 'little')))
        for n in GATED:
            self.sites.append((S('local.call.' + n), T.expected('local.call.' + n)[:3],
                               b'\xCD' + s['h_gate'].to_bytes(2, 'little')))
        for a, sym in zip(CLEARS, ('e_cls', 'e_play')):
            nm = 'screen.clear' if a == CLEARS[0] else 'local.clear.play'
            self.sites.append((a, T.expected(nm)[:3], b'\xC3' + s[sym].to_bytes(2, 'little')))
        for nm, (off, new) in PAINTERS.items():
            self.sites.append((S(nm) + off, T.expected(nm)[off:off + len(new)], new))
        self.extra_banks = {}

    def apply(self, snap):
        if not is_h_e_r_o(snap):
            raise ValueError('Not the supported H.E.R.O. snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        for a, old, new in self.sites:
            cur = bytes(ram[a - 0x4000:a - 0x4000 + len(old)])  # not-address: a test value
            if cur != old:
                raise ValueError('unexpected code at %d (%s, expected %s)' % (a, cur.hex(), old.hex()))
        for a, old, new in self.sites:
            ram[a - 0x4000:a - 0x4000 + len(new)] = new  # not-address: a test value
        snap.banks[5] = bytes(ram[0:16384])  # not-address: a test value
        snap.banks[2] = bytes(ram[16384:32768])  # not-address: a test value
        snap.banks[0] = bytes(ram[32768:49152])  # not-address: a test value
        self.extra_banks = {ALT_PAGE // 2: self.page + bytes(8192)}


def hook_of(patch):
    """{site address: (kind, hook symbol, the address the run is compared at, action, slot, palette)}."""
    s, out = patch.syms, {}
    for n, a, act, slot, pal in call_sites():
        out[a] = (kind_of(n), 'h_plot', PLOTTER, act, slot, pal)
    out[S('local.call.hero_plot')] = ('hero plot', 'h_hero', PLOT_HERO, 1, HERO, 5)
    for n in GATED:
        out[S('local.call.' + n)] = ('gated hero', 'h_gate', PLOT_GATED, 0, HERO, 0)
    out[CLEARS[0]] = ('clear', 'e_cls', CLEARS[0] + 3, 4, 0, 0)
    out[CLEARS[1]] = ('play clear', 'e_play', CLEARS[1] + 3, 4, 0, 0)
    return out


# ---- the Next side ---------------------------------------------------------------------------------------------------
class NextState:
    def __init__(self):
        self.nr = {}
        self.attr = [[0, 0, 0, 0, 0] for _ in range(128)]
        self.pat = bytearray(16384)  # not-address: a test value
        self.patp = 0
        self.ports = []
        self.sel = 0

    def nextreg(self, reg, val):
        self.nr[reg] = val
        if 0x35 <= reg <= 0x39:
            self.attr[self.nr.get(0x34, 0) & 0x7F][reg - 0x35] = val

    def port(self, port, val):
        if port & 0xFF == 0x5B:
            self.pat[self.patp % 16384] = val  # not-address: a test value
            self.patp += 1
        elif port == hwaddr.PORT_SPRITE_SLOT:
            self.patp = (val & 0x3F) * 256 + (128 if val & 0x80 else 0)
        elif port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = val
        else:
            self.ports.append((port & 0xFF, val))

    def visible(self, i):
        return bool(self.attr[i][3] & 0x80)

    def pixels(self, i, out=None):
        """Ink pixels of a visible 4-bit sprite in ULA coordinates, inside the screen."""
        out = set() if out is None else out
        a0, a1, a2, a3, a4 = self.attr[i]
        if not a3 & 0x80:
            return out
        if not (a3 & 0x40 and a4 & 0x80):
            out.add('not a 4-bit sprite')
            return out
        x = a0 + (a2 & 1) * 256 - 32
        y = a1 + (a4 & 1) * 256 - 32
        base = (a3 & 0x3F) * 256 + (128 if a4 & 0x40 else 0)
        for j in range(16):
            for k in range(8):
                b = self.pat[base + j * 8 + k]
                for nib, dx in ((b >> 4, 0), (b & 15, 1)):
                    if nib and 0 <= y + j < 192 and 0 <= x + 2 * k + dx < 256:
                        out.add((x + 2 * k + dx, y + j))
        return out

    def palette(self, i):
        return self.attr[i][2] >> 4


def screen_xy(a):
    return ((a & 31) * 8, ((a >> 5) & 0xC0) | ((a >> 8) & 7) | ((a >> 2) & 0x38))


def layer_pixels(layer):
    out = set()
    for a, m in layer.items():
        x, y = screen_xy(a)
        for k in range(8):
            if m >> (7 - k) & 1:
                out.add((x + k, y))
    return out


def image_pixels(get, hl, shift, de, rows):
    """The pixels of one plot: rows of 16 pixels from de, at the screen address hl and shift."""
    x0, y0 = screen_xy(hl)
    out = set()
    for r in range(rows):
        y = y0 + r
        if y >= 192:
            break
        v = get(de + 2 * r) << 8 | get(de + 2 * r + 1)
        for k in range(16):
            if v >> (15 - k) & 1 and x0 + shift + k < 256:
                out.add((x0 + shift + k, y))
    return out


def expected_sprites(get, hl, shift, de, rows, slot, pal):
    """[(attributes, 128 pattern bytes)] for the slot's two sprites: None = hidden."""
    x, y = screen_xy(hl)
    x += shift
    out = []
    for h in range(2):
        n = max(0, min(16, rows - 16 * h))
        if h and not n:
            out.append(None)
            continue
        pat = bytearray()
        for r in range(16):
            v = (get(de + 32 * h + 2 * r) << 8 | get(de + 32 * h + 2 * r + 1)) if r < n else 0
            for k in range(0, 16, 2):
                pat.append((0x10 if v >> (15 - k) & 1 else 0) | (1 if v >> (14 - k) & 1 else 0))
        out.append(([(x + 32) & 255, y + 16 * h + 32, pal << 4 | (x + 32) >> 8, 0xC0 | 2 * slot + h, 0x80], bytes(pat)))
    return out


# ---- one event: the original and the patched code from the same state to the common point -----------------------------
class _Ov:
    """64K view of the live memory; writes stay in ov."""

    def __init__(self, get):
        self.get = get
        self.ov = {}

    def __getitem__(self, a):
        v = self.ov.get(a)
        return self.get(a) if v is None else v

    def __setitem__(self, a, v):
        if a >= 0x4000:  # not-address: a test value
            self.ov[a] = v

    def __len__(self):
        return 65536


class _OvP(_Ov):
    """The patched machine: alt ROM below 0x4000, site bytes patched."""

    def __init__(self, get, alt, psite):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.romw = alt, psite, 0

    def __getitem__(self, a):
        if a < 0x4000:  # not-address: a test value
            return self.alt[a]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:  # not-address: a test value
            self.romw += 1
        else:
            self.ov[a] = v


class _Ports:
    def __init__(self, ns=None, ports=None):
        self.ns, self.ports = ns, ports

    def read_port(self, regs, port):
        if self.ns is not None and port == hwaddr.PORT_NEXT_REG_DATA:
            return self.ns.nr.get(self.ns.sel, 0) & (3 if self.ns.sel == 7 else 0xFF)
        return 0xFF

    def write_port(self, regs, port, value, *x):
        if self.ns is not None:
            self.ns.port(port, value)
        else:
            self.ports.append((port & 0xFF, value))


def _run(sim, stop, limit=300000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while n == 0 or R[24] != stop:
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _alt(patch):
    from .build import rom48
    alt = bytearray(rom48())
    alt[0x2000:0x4000] = patch.page  # not-address: a test value
    return alt


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


def event(patch, pc, get, R, ns, alt, psite, stop):
    """-> (failures, hook T 28 MHz patched minus original, lowest SP the hook reached)."""
    from .simpool import machine
    from .z80n import install
    Sim = _rw()
    fl = []
    ports = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'hero-o')
    so.set_tracer(_Ports(ports=ports))
    if not _run(so, stop):
        fl.append('original did not reach the plotter')
    p = _OvP(get, alt, psite)
    sp = machine(Sim, p, list(R), 'hero-p')
    install(sp, ns.nextreg)
    sp.set_tracer(_Ports(ns=ns))
    n0 = len(ns.ports)
    speed = ns.nr.get(7, 0)
    try:
        reached = _run(sp, stop)
    except Exception as x:                     # a broken hook running away (a negative control)
        return ['hook crashed: %s' % str(x)[:80]], 0
    if not reached:
        return fl + ['hook did not reach the plotter'], 0
    for i in CMP:
        if so.registers[i] != sp.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], sp.registers[i]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if ns.nr.get(7, 0) != speed:
        fl.append('speed not restored: entered at %d, left at %d' % (speed, ns.nr.get(7, 0)))
    if ports != ns.ports[n0:]:
        fl.append('port writes differ %s %s' % (ports[:3], ns.ports[n0:][:3]))
    del ns.ports[n0:]
    top = sp.registers[12]
    for a in set(o.ov) | set(p.ov):
        if top - 64 <= a < top:                 # dead stack below the live SP
            continue
        vo, vp = o.ov.get(a, get(a)), p.ov.get(a, get(a))
        if vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (a, vo, vp))
            break
    return fl, sp.registers[25] - so.registers[25]


def plot_args(get, R):
    """The plot's inputs the hook reads from the registers (A rows, B shift, HL, DE) or the hero's variables."""
    return R[0], R[2], R[6] << 8 | R[7], R[4] << 8 | R[5]


def want(kind, act, slot, pal, get, R):
    """What the hook must leave in the slot's two sprites (independent of the asm): None hides. -> [..2] or None."""
    if act == 4 or act in (0, 3):
        return None
    if kind == 'hero plot':
        if get(GHOST):                          # a gated draw is on the screen: the hero is the game's
            return None
        w = lambda a: get(a) | get(a + 1) << 8
        return expected_sprites(get, w(HERO_NEW), get(HERO_NEW + 2), w(HERO_NEW + 8), HERO_ROWS, slot, pal)
    rows, shift, hl, de = plot_args(get, R)
    if act == 2:
        ix = R[8] << 8 | R[9]
        n = (ix - ENT_TABLE) // ENT_STRIDE
        if ix < ENT_TABLE or (ix - ENT_TABLE) % ENT_STRIDE or n >= ENT_N:
            return None
        e = get(ix + ENT_COL)
        slot, pal = n + 1, (e & 7) | (e & 0x40) >> 3
    return expected_sprites(get, hl, shift, de, rows, slot, pal)


def slot_of(act, R):
    if act == 2 or act == 3:
        ix = R[8] << 8 | R[9]
        n = (ix - ENT_TABLE) // ENT_STRIDE
        if ix >= ENT_TABLE and not (ix - ENT_TABLE) % ENT_STRIDE and n < ENT_N:
            return n + 1
        return None
    return None


def verify(patch, rzx_path, stop=None, every=1, progress=None, collect=0):
    """Replay the RZX on the original. An event at every patched CALL and clear; every slot's XOR pixels against its
    sprites at every frame interrupt; the cell painters' writes and the attribute readers audited. -> (Counter, examples)."""
    from .simrun import play_rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    hooks = hook_of(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    SITE = set(hooks)
    inter = set()
    for a, old, new in patch.sites:
        for k in range(1, len(new)):
            inter.add(a + k)
    painter = {S(n) + off + k for n, (off, new) in PAINTERS.items() for k in range(len(new))}
    # an attribute painter's byte is a write the game no longer makes; a gated hero draw leaves the figure on the ULA
    plot_range = [(PLOTTER, PLOT_LEN), (PLOT_HERO, HERO_LEN), (PLOT_GATED, GATED_LEN)]
    cnt = collections.Counter()
    states = []

    class H:
        write_filter = set(range(0x4000, 0x5B00)) | set(psite)  # not-address: a test value
        read_filter = (0, set(range(0x5800, 0x5B00)))  # not-address: a test value

        def __init__(h):
            h.R = h.mem = None
            h.frame = 0
            h.reset()

        def reset(h):
            h.ns = NextState()
            h.lay = collections.defaultdict(dict)       # slot -> {screen address: mask} of its XOR ink on the ULA
            h.cur = None
            h.exp = {}                                  # slot -> (pal) of the last show
            h.ula = False                               # the hero is the game's (a gated draw) until the next show
            h.painting = None

        def on_sim(h, sim):
            h.R, h.mem = sim.registers, sim.memory
            h.reset()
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

        def on_read(h, a, pc, mem):
            if a != pc:
                cnt['attr read at %04X' % pc] += 1

        def on_write(h, a, v, pc, mem):
            if a in psite:
                h.fail('game wrote a patch site', (a,))
                return
            if a >= 0x5800:  # not-address: a test value
                if pc in painter:                       # the painter's store: its class must not change what readers see
                    old = h.get(a)
                    c['painter writes'] += 1
                    if (old >= 8) != (v >= 8) or (old ^ v) & 0x80:
                        h.fail('a painter changes a cell the readers tell apart', (pc, a, old, v))
                return
            old = h.get(a)
            if h.cur is not None and any(lo <= pc < lo + n for lo, n in plot_range):
                d = old ^ v
                if d:
                    L = h.lay[h.cur]
                    L[a] = L.get(a, 0) ^ d
                    if not L[a]:
                        del L[a]
            else:
                for i, L in h.lay.items():
                    if a in L:                          # scenery (laser strips) written over a figure byte: the sprite covers it
                        c['other writes over figure pixels (sprite covers them)'] += 1

        def on_interrupt(h, sim, prev_pc):
            if any(lo <= prev_pc < lo + n for lo, n in plot_range):
                c['frame checks skipped (inside a plotter)'] += 1
                return
            if any(h.get(h.R[12] + 2 * k) | h.get(h.R[12] + 2 * k + 1) << 8 in [a + 3 for a in SITE] for k in range(0)):
                return
            h.compare()

        def before(h, pc):
            if pc in SITE:
                kind, sym, stop_at, act, slot, pal = hooks[pc]
                c[kind] += 1
                cnt[pc] += 1
                R = h.R
                if kind == 'clear' or kind == 'play clear':
                    h.lay.clear()
                    h.ula = False
                    h.cur = None
                elif kind == 'gated hero':
                    h.cur = 0
                    h.ula = True
                else:
                    s = slot_of(act, R) if act in (2, 3) else slot
                    h.cur = s
                    if s is not None and act in (1, 2):
                        h.ula = (h.ula and s != 0) or (kind == 'hero plot' and bool(h.get(GHOST)))
                    if act in (2, 3) and s is None:
                        h.fail('creature call with an IX that is no record', (pc, R[8] << 8 | R[9]))
                if collect and len(states) < collect and cnt[pc] % 97 == 1 and kind not in ('clear', 'play clear'):
                    states.append((list(R), bytes(h.get(a) for a in range(65536))))
                if every == 1 or c['events'] % every == 0:
                    ns = h.ns
                    fl, t = event(patch, pc, h.get, R, ns, alt, psite, stop_at)
                    c['hook T (28 MHz, patched minus original)'] += t
                    for k in fl:
                        h.fail('%s: %s' % (kind, k))
                    h.check_event(pc, kind, act, slot, pal)
                c['events'] += 1
                if kind != 'gated hero' and kind not in ('clear', 'play clear') and h.cur is not None:
                    h.ns_last = h.cur
            elif pc in inter:
                cnt[pc] += 1
                h.fail('jump into a patched instruction (%04X)' % pc)
            elif pc in PLOT_ENDS:
                h.cur = None

        def check_event(h, pc, kind, act, slot, pal):
            """The sprites after the hook against the independent expectation."""
            ns, R = h.ns, h.R
            if kind in ('clear', 'play clear'):
                for i in range(128):
                    if ns.visible(i):
                        h.fail('%s left sprite %d shown' % (kind, i))
                return
            if kind == 'gated hero':
                s = 0
                want_sp = None
            else:
                s = slot_of(act, R) if act in (2, 3) else slot
                if s is None:
                    return
                want_sp = want(kind, act, slot, pal, h.get, R)
                if act in (1, 2):
                    h.exp[s] = (want_sp[0][0][2] >> 4) if want_sp else None
            for k in range(2):
                i = 2 * s + k
                w = want_sp[k] if want_sp else None
                if w is None:
                    if ns.visible(i):
                        h.fail('%s: sprite %d left shown' % (kind, i))
                else:
                    if ns.attr[i] != w[0]:
                        h.fail('%s: sprite %d attributes %s, expected %s' % (kind, i, ns.attr[i], w[0]))
                    elif bytes(ns.pat[i * 256:i * 256 + 128]) != w[1]:
                        h.fail('%s: sprite %d pattern differs' % (kind, i))
                    else:
                        c['sprites checked'] += 1

        def compare(h):
            c['frame checks'] += 1
            seen = set()
            for s in range(NSPR // 2):
                truth = layer_pixels(h.lay.get(s, {}))
                got = ns_pixels = h.ns.pixels(2 * s) | h.ns.pixels(2 * s + 1)
                if s == 0 and h.ula:
                    c['hero frames left to the ULA'] += 1
                    if got:
                        h.fail('hero sprite shown while the hero is the game\'s')
                    continue
                if truth != got:
                    h.fail('slot %d ink != sprite' % s, (sorted(truth - got)[:3], sorted(got - truth, key=str)[:3], len(truth), len(got)))
                else:
                    c['sprite pixels compared'] += len(got)
                    if got:
                        seen.add(s)
                for k in range(2):
                    if h.ns.visible(2 * s + k):
                        pl = h.ns.palette(2 * s + k)
                        if h.exp.get(s) is not None and pl != h.exp[s]:
                            h.fail('slot %d palette %d, expected %s' % (s, pl, h.exp[s]))
            for i in range(NSPR, 128):
                if h.ns.visible(i):
                    h.fail('sprite %d shown' % i)
            c['most slots on show'] = max(c['most slots on show'], len(seen))

    PLOT_ENDS = ()
    h = H()
    c['frames'] = play_rzx(rzx_path, h, stop=stop, keep_snapshots=True)
    for a, n in cnt.items():
        if isinstance(a, str) and a.startswith('attr read at '):
            c['attribute readers'] += 1
            ex['attribute reader'].append(a[-4:])
    for a in inter:
        if cnt[a]:
            c['jump into a patched instruction (%04X)!' % a] += 1
    for pc in SITE:
        if not cnt[pc]:
            c['sites not reached'] += 1
            ex['not reached'].append('%04X' % pc)
    return (c, dict(ex), states) if collect else (c, dict(ex))


def unit_tests(patch, states):
    """Every action, shift, row count, edge position, creature record and unreached site at the hooks, from states the
    recording reached: registers and memory as the original's (event), the sprites as expected."""
    c = collections.Counter()
    alt = _alt(patch)
    hooks = hook_of(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    plots = [a for a, h in hooks.items() if h[1] == 'h_plot']
    for si, (R0, mem) in enumerate(states[:4]):
        for pc in plots:
            kind, sym, stop_at, act, slot, pal = hooks[pc]
            for rows in (1, 10, 12, 16, 17, 24, 32):
                for shift, hl in ((0, 0x4000), (7, 0x4A5C), (3, 0x57FF - 31), (5, 0x401E), (1, 0x50E0 + 3)):  # not-address: a test value
                    for rec in (0, 1, 3):
                        m = bytearray(mem)
                        R = list(R0)
                        R[0], R[2], R[6], R[7] = rows, shift, hl >> 8, hl & 255
                        de = 0x6A00 + 64 * (rows & 3)  # not-address: a test value
                        R[4], R[5] = de >> 8, de & 255
                        ix = ENT_TABLE + ENT_STRIDE * rec
                        R[8], R[9] = ix >> 8, ix & 255
                        m[ix + ENT_COL] = (rec * 3 + shift) & 0x47
                        R[24] = pc
                        R[12] = 0x7500 - 2 * (rows & 7)  # not-address: a test value
                        for k in range(2 * 32):                 # an image with a pattern in it
                            m[de + k] = (k * 37 + si * 11 + rows) & 255
                        ns = NextState()
                        ns.nr[7] = (shift + rows) % 4              # entered at each CPU speed in turn
                        for k in range(NSPR):
                            ns.attr[k] = [9, 9, 0, 0xC0 | k, 0x80]     # shown before: a hide must hide it
                        fl, _t = event(patch, pc, m.__getitem__, R, ns, alt, psite, stop_at)
                        w = want(kind, act, slot, pal, m.__getitem__, R)
                        s = slot_of(act, R) if act in (2, 3) else slot
                        bad = list(fl)
                        for k in range(2):
                            ww = w[k] if w else None
                            i = 2 * s + k if s is not None else None
                            if i is None:
                                continue
                            if ww is None and ns.visible(i):
                                bad.append('sprite %d left shown' % i)
                            if ww is not None and (ns.attr[i] != ww[0] or bytes(ns.pat[i * 256:i * 256 + 128]) != ww[1]):
                                bad.append('sprite %d differs' % i)
                        key = 'plot hook %s' % ('hides' if act in (0, 3) else 'shows')
                        c[key + (' FAIL!' if bad else ' ok')] += 1
                        if bad and c['  example'] < 3:
                            c['  example'] += 1
                            c['  %s %04X rows=%d shift=%d: %s' % (key, pc, rows, shift, bad[:2])] += 1
                        if act in (1, 3) and rec:
                            break
                        if act in (0,):
                            break
    for pc, h in hooks.items():
        if h[1] == 'h_plot':
            continue
        for si, (R0, mem) in enumerate(states[:4]):
            for variant in range(3):
                m = bytearray(mem)
                R = list(R0)
                R[24] = pc
                R[12] = 0x7500 - 2 * variant  # not-address: a test value
                if h[1] == 'h_hero':
                    hl = (0x4000, 0x4A5C, 0x501F)[variant]  # not-address: a test screen address
                    m[HERO_NEW], m[HERO_NEW + 1], m[HERO_NEW + 2] = hl & 255, hl >> 8, variant * 3
                    m[HERO_NEW + 8], m[HERO_NEW + 9] = 0x00, 0x6A
                    for k in range(48):
                        m[0x6A00 + k] = (k * 29 + si) & 255  # not-address: a test image buffer
                ns = NextState()
                ns.nr[7] = variant
                for k in range(NSPR):
                    ns.attr[k] = [9, 9, 0, 0xC0 | k, 0x80]
                fl, _t = event(patch, pc, m.__getitem__, R, ns, alt, psite, h[2])
                bad = list(fl)
                if h[1] == 'h_hero':
                    w = want(h[0], h[3], h[4], h[5], m.__getitem__, R)
                    for k in range(2):
                        i = k
                        if w[k] is None and ns.visible(i):
                            bad.append('sprite %d left shown' % i)
                        if w[k] is not None and (ns.attr[i] != w[k][0] or bytes(ns.pat[i * 256:i * 256 + 128]) != w[k][1]):
                            bad.append('sprite %d differs' % i)
                elif h[1] == 'h_gate':
                    bad += ['sprite %d left shown' % k for k in (0, 1) if ns.visible(k)]
                    if not any(ns.visible(k) for k in range(2, NSPR)) and si == 0 and variant == 0:
                        pass
                else:
                    bad += ['sprite %d left shown' % k for k in range(NSPR) if ns.visible(k)]
                key = '%s hook' % h[0]
                c[key + (' FAIL!' if bad else ' ok')] += 1
                if bad and c['  example'] < 3:
                    c['  example'] += 1
                    c['  %s %04X: %s' % (key, pc, bad[:2])] += 1
    return c


def _broken(patch, sym, new):
    q = copy.copy(patch)
    a = patch.syms[sym] - 0x2000
    page = bytearray(patch.page)
    page[a:a + len(new)] = new
    q.page = bytes(page)
    return q


def negative_patches(patch):
    no_hero = copy.copy(patch)
    no_hero.sites = [s for s in patch.sites if s[0] != S('local.call.hero_plot')]
    return [('hide does not hide', _broken(patch, 'neg_hide', b'\0\0\0')),
            ('clear leaves the sprites', _broken(patch, 'neg_cls', b'\0\0\0')),
            ('play clear leaves the sprites', _broken(patch, 'neg_play', b'\0\0\0')),
            ('sprite y corrupted', _broken(patch, 'neg_y', b'\x4B')),
            ('ink lost in the pattern upload', _broken(patch, 'neg_pix', b'\x3E\x00')),
            ('hero call not patched', no_hero)]


def build(z80, out, name, say=print):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = HeroPatch()
    spr = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(z80, spr, None, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : h_e_r_o (one XOR plotter, sprites over the XOR figures, painter stores removed)')
    ok, patch = build(z80, out, name, say)
    say('Colours   : %s' % ', '.join('%s %s' % (k, v) for k, v in COLOUR_NAMES.items()))
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=quick, collect=6)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        if not c['frame checks'] or not c['sprites checked']:
            fails['no figure shown: nothing verified'] = 1
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
        negs = negative_patches(patch)
        missed = []
        for nm, q in negs:
            nc = verify(q, r, stop=min(quick or 1500, 1500))[0]
            if not any(k.endswith('!') for k in nc) and not any(k.endswith('FAIL!') for k in unit_tests(q, states[:2])):
                missed.append(nm)
        runchecks.negatives(runchecks.RUN, {nm: nm not in missed for nm, _q in negs})
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Units     : %s; negative controls: %d of %d caught' % (
            ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
        ok = ok and not fails
        say('Verify    : %s  %d frames, %d segments, %d hook events, %d frame checks, %d sprite pixels, %d painter writes, '
            '%d attribute readers -> %s' % (
                os.path.basename(str(r)), c['frames'], c['segments'], c['events'], c['frame checks'],
                c['sprite pixels compared'], c['painter writes'], c['attribute readers'],
                'IDENTICAL' if not fails else 'FAILED %s' % fails))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:240]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
