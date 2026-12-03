"""Stormlord (Hewson Consultants, 1989, 48K) - engine 'stormlord': every object the play-area redraw plots becomes
hardware sprites; the ULA keeps the scenery, panel and text. Facts and decisions: games/stormlord.md; hooks:
asm/stormlord_hooks.asm (the design is in its header); the colour sheet, atlas and palettes: stormlord_paint.py.

The redraw 0x8CDA draws the play area row by row each update and plots the objects through one dispatch (0x9792 CALL
nnnn, the operand loaded from the table at 0x97A1 by type). The table points at the hooks: each makes the object's
sprites, then runs the original plotter with D = 0xF0 (its lines go to the ROM, its other effects stay). Each row's
sprites are shown as the redraw finishes the row and the last redraw's hidden as the game clears their rows; the
three CALL 0x8CDA finish both. Two looks: the default (the game's colour, no black box) and Enhanced colours (the
owner's painting). The slot copier 0xEFA9 records which graphic each type-0 slot holds.
"""
import collections
import json
import os

from . import enginekit
from . import stormlord_paint as sp

RECORD = 'stormlord'
ROM_ORG = 0x386E
ALT_PAGE = 24                   # the alt ROM image's source page (bank 12)
STATE = 21                      # z80tonex.STUB_PAGE_HI: hook_page_data, at slot 3 inside the hooks
ATLAS = 32                      # the atlas's pages 32-43 (banks 16-21), at slot 2 inside a plot hook
TAIL_ADDR = 0x5E00              # the start-up tail: a buffer the game writes before it reads, from the tape start
                                # (0x5B00-0x6737) and in the four-level recording (0x5E00-0x67FF) (scan, games/stormlord.md)
DISPATCH, RET_PLOT, OPERAND = 0x9792, 0x9795, 0x9793
TABLE = 0x97A1
PLOTTERS = (0xDA90, 0xDB68, 0xDBB0)
TAB1, BANKS, ORI, ITEM, COLRGB, YTAB = 0x7000, 0x7400, 0x7700, 0x7780, 0x77C0, 0x7800
V_P, V_N, V_OLDN, V_DROP, V_ENH, V_HIDE, SLOTSRC = 0x7E01, 0x7E02, 0x7E03, 0x7E09, 0x7E0C, 0x7E0D, 0x7E18
_HERE = os.path.dirname(os.path.abspath(__file__))

SITES = {   # addr: (original, new opcode or None for data, hook symbol(s), kind)
    0x97A1: ('90da68dbb0db', None, ('e_t0', 'e_t1', 'e_t2'), 'table'),
    0x882F: ('cdda8c', 0xCD, 'e_d1', 'draw'),
    0xF0E7: ('cdda8c', 0xCD, 'e_d2', 'draw'),
    0x71AC: ('cdda8c', 0xCD, 'e_d3', 'draw'),
    0x8D1A: ('cd4aff', 0xCD, 'e_r1', 'row clear'),
    0x8D52: ('cd4aff', 0xCD, 'e_r2', 'row clear'),
    0x70EA: ('21ff5a', 0xC3, 'e_cls', 'clear'),
    0xC705: ('210058', 0xC3, 'e_clp', 'play-area clear'),
    0xEFA9: ('f5d9ed73f88d', 0xC3, 'e_fill', 'slot copier'),
}
WRAPS = {0x882F: (0x8CDA, 0x8832, 'c_d1'), 0xF0E7: (0x8CDA, 0xF0EA, 'c_d2'), 0x71AC: (0x8CDA, 0x71AF, 'c_d3')}
PLAIN = {0x70EA: 0x70ED, 0xC705: 0xC708, 0xEFA9: 0xEFAF,       # the original's next instruction after the site;
         0x8D1A: 0xFF4A, 0x8D52: 0xFF4A}                       # the row hooks: the CALL's target, the same return
ROWS = (0x8D1A, 0x8D52)
NR_DUE = 0x7F                   # NextReg 0x7F: the row hooks' test (the next sprite to hide's y, less 1)
CLIP_D = 0xDB44                 # the clipped plot's LD DE,nn operand high byte: D, stored at 0xDB2A and read at 0xDB42
                                # by the same call (the only reader), so the patched D (0xF0) there is dead
INTERIORS = tuple(a + k for a, s in SITES.items() if s[1] is not None for k in range(1, len(s[0]) // 2))
SEQUELS = {0xEFAA: 0xEFA9, 0xEFAB: 0xEFA9}      # the original's own next instructions inside the copier's site
# registers dead at the plot's return to 0x9795 (LD HL,0xFF49; INC (HL); POP DE) and AF' (games/stormlord.md "AF'"):
# D (4), H (6), L (7), A' (16), F' (17); R (15): the game has no LD A,R
CMP_PLOT = [i for i in list(range(0, 24)) + [26, 27] if i not in (4, 6, 7, 15, 16, 17)]
CMP = [i for i in list(range(0, 24)) + [26, 27] if i != 15]
CMP_WRAP = [i for i in CMP if i not in (6, 7)]          # H, L: loaded at every resume point (games/stormlord.md)
CMP_ROW = [i for i in CMP if i not in (0, 1)]           # A, F: dead at 0xFF4A's entry (asm/stormlord_hooks.asm ROWHK)
COLOURS = 'docs/profiles/stormlord_colours.json'       # the Enhanced set's map: the owner's painting, imported
RECOLOUR = {'game': 'stormlord', 'output': 'sprites', 'colours': COLOURS, 'clear': True,
            'note': 'Stormlord: keys %04X canonical source byte (@%02X: an item\'s ink attribute), bit 0 the left '
                    'pixel; indices into the sheet palette (stormlord_paint.py). The map is the Enhanced colours set.'}


def load_profile():
    return enginekit.load_profile(RECORD)


def is_stormlord(snap):
    try:
        return enginekit.signature_matches(snap, load_profile(), '48K')
    except FileNotFoundError:
        return False


def tab1():
    """TAB1: byte -> 4 pattern bytes (2 pixels each, left in the high nibble), ink 1."""
    t = bytearray()
    for b in range(256):
        for k in range(4):
            t.append((b >> (7 - 2 * k) & 1) << 4 | (b >> (6 - 2 * k) & 1))
    return bytes(t)


def reference_dir():
    """<reference>/stormlord ($NEXCLASH_REFERENCE, else ../specnext/reference; nexclash/common.py)."""
    from . import common
    return os.path.join(common.reference_dir(), RECORD)


def load_colours(path=None):
    from . import coloursheet, recolour
    p = recolour.build_colours_path(path or os.path.join(_HERE, '..', COLOURS))
    return coloursheet.load(p) if os.path.isfile(p) else {}


def _mem(z80):
    from skoolkit.snapshot import Snapshot
    return [0] * 16384 + list(Snapshot.get(z80).ram())


class StormlordPatch:
    name = 'Stormlord objects -> hardware sprites (altrom + state page + atlas, the plotters run off screen)'

    def __init__(self, mem, layout, cmap=None, enhanced=False, prof=None):
        """mem: 64K of the build's start (the tape start); layout: the sheet's layout (reference file); cmap: the
        Enhanced colours' map (default: docs/profiles/stormlord_colours.json); enhanced: the look the build starts in."""
        self.prof = prof or load_profile()
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.enhanced = bool(enhanced)
        self.cmap = load_colours() if cmap is None else cmap
        self.sheet = sp.Sheet(layout, mem)
        self.atlas, btab, palenh = self.sheet.atlas(self.cmap)
        self.palette = palenh if self.enhanced else sp.default_palette()
        setup = bytearray(bytes.fromhex(h['setup']))
        for sym, pal in (('paldef', sp.default_palette()), ('palenh', palenh)):
            o = self.syms[sym] - 0xD000
            setup[o:o + 256] = pal
        self.stub_extra = bytes(setup)
        self.setup_call = 0xD000
        page = bytearray(0x1E40 + 26)
        page[:len(self.page_code)] = self.page_code
        if 0x6000 + len(self.page_code) > TAB1:
            raise ValueError('state page code reaches the tables')
        page[TAB1 - 0x6000:TAB1 - 0x6000 + 1024] = tab1()
        page[BANKS - 0x6000:BANKS - 0x6000 + 768] = btab
        page[ORI - 0x6000:ORI - 0x6000 + 128] = sp.ori_table(mem)
        page[ITEM - 0x6000:ITEM - 0x6000 + 64] = bytes(sp.ITEMS.get(n, 0xFF) for n in range(64))
        page[COLRGB - 0x6000:COLRGB - 0x6000 + 16] = bytes(sp.COLOURS16)
        page[V_ENH - 0x6000] = 1 if self.enhanced else 0
        self.hook_page_data = bytes(page)
        self.uses_printer_buffer = False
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
            old = bytes.fromhex(old)
            if op is None:
                new = b''.join(self.syms[s].to_bytes(2, 'little') for s in sym)
            else:
                new = bytes([op]) + self.syms[sym].to_bytes(2, 'little') + old[3:]
            self.sites.append((a, old, new))
        self.hookmap = {p: self.syms['e_t%d' % k] for k, p in enumerate(PLOTTERS)}
        self.extra_banks = {}

    def banks(self):
        """{bank: bytes} the build adds: the alt ROM image (12) and the atlas (16-21)."""
        out = {12: self.page + bytes(8192)}
        for k in range(6):
            out[16 + k] = self.atlas[16384 * k:16384 * (k + 1)]
        return out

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
        self.extra_banks = self.banks()


def state_page(patch):
    p = bytearray(8192)
    p[:len(patch.hook_page_data)] = patch.hook_page_data
    return p


def slot_sources(sheet, get):
    """{slot k: (n, o)} for the six type-0 slots as memory holds them (shift 0 of each matched to a large graphic)."""
    out = {}
    for k in range(1, 7):
        a = (0x7F + k) * 256
        rows = [[get(a + 4 * r + x // 8) >> (7 - x % 8) & 1 for x in range(24)] for r in range(16)]
        if not any(map(any, rows)):
            continue
        for n in range(1, 0x31):
            nat = sheet.bits(n)
            if rows == nat:
                out[k] = (n, 0)
                break
            if rows == [sp.mirror_row(r, 24) for r in nat]:
                out[k] = (n, 1)
                break
    return out


def orientation(sheet, get, n):
    """0 when graphic n lies in RAM as on the tape, 1 mirrored, None neither (or n not a graphic)."""
    if not 1 <= n <= 0x30:
        return 0
    a = sp.GFX1 + 48 * n
    live = [[get(a + 3 * r + x // 8) >> (7 - x % 8) & 1 for x in range(24)] for r in range(16)]
    nat = sheet.bits(n)
    if live == nat:
        return 0
    if live == [sp.mirror_row(r, 24) for r in nat]:
        return 1
    return None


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
    """The patched machine: alt ROM below 0x4000, site bytes patched, the state page at 0x6000 when NR 0x53 = 21,
    an atlas page at 0x4000 when NR 0x52 names one."""

    def __init__(self, get, alt, psite, nm, state, atlas):
        _Ov.__init__(self, get)
        self.alt, self.psite, self.nm, self.state, self.atlas = alt, psite, nm, state, atlas
        self.statew = 0

    def __getitem__(self, a):
        if a < 0x4000:
            return self.alt[a]
        if a < 0x6000:
            pg = self.nm.nr.get(0x52, 10)
            if ATLAS <= pg < ATLAS + 12:
                return self.atlas[(pg - ATLAS) * 8192 + a - 0x4000]
        if 0x6000 <= a < 0x8000 and self.nm.nr.get(0x53) == STATE:
            return self.state[a - 0x6000]
        v = self.psite.get(a)
        if v is not None:
            return v
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < 0x4000:
            self.romw += 1
        elif a < 0x6000 and ATLAS <= self.nm.nr.get(0x52, 10) < ATLAS + 12:
            self.romw += 1                          # (an atlas write: never)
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


def _nm(speed=0, palette=None):
    """A Next model (hooklib.NextModel with the sprite palette) not yet bound to a simulator."""
    from .hooklib import NextModel
    from skoolkit.simulator import Simulator

    class NM(NextModel):
        def write_port(self, regs, port, value, *x):
            if port & 255 == 0x5B and (self.pidx >> 7) in self.shown4():
                self.c['upload into a shown 4-bit pattern!'] += 1
            NextModel.write_port(self, regs, port, value, *x)

        def shown4(self):
            return {(a[3] & 63) * 2 + (a[4] >> 6 & 1) for a in self.attrs if a[3] & 0x80}

        def nextreg(self, reg, v):
            NextModel.nextreg(self, reg, v)
            if reg == 0x40:
                self.palidx = v
            elif reg == 0x41:
                self.pal[self.palidx] = v
                if not self.nr.get(0x43, 0) & 0x80:
                    self.palidx = (self.palidx + 1) & 255
    nm = NM(Simulator(bytearray(65536), {}), speed=speed)
    nm.nr[0x53], nm.nr[0x52], nm.nr[0x43] = 11, 10, 0x20
    nm.sel = NR_DUE                                 # port 0x243B where the setup and every hook leave it
    nm.pal, nm.palidx = bytearray(palette or bytes(256)), 0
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


def plot_truth(ov):
    """{(x, y)} ink pixels of the original plot's writes on a blank screen."""
    out = set()
    for a, v in ov.items():
        if 0x4000 <= a < 0x5800:
            x, y = screen_xy(a)
            for k in range(8):
                if v & (0x80 >> k):
                    out.add((x + k, y))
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


def place(grid, x0, y0, fn):
    """grid (rows of values, 0 = nothing) at screen (x0, y0) -> {(x, y): fn(value)} on the screen."""
    out = {}
    for r, row in enumerate(grid):
        for c, v in enumerate(row):
            if v and 0 <= x0 + c < 256 and 0 <= y0 + r < 192:
                out[(x0 + c, y0 + r)] = fn(v)
    return out


def expected(patch, enhanced, op, get, R, slots_model, nm):
    """What a plot's sprites must show: {(x, y): (value, palette offset)} (default) or {(x, y): RGB} (Enhanced);
    None when the verifier cannot tell the source (then only the default rules are checked)."""
    sheet, cmap = patch.sheet, patch.cmap
    a, d, e = R[0], R[4], R[5]
    ix = R[8] << 8 | R[9]
    col = get(ix + 4)
    pal = colour_of(col)
    y0 = d - 16
    rgb16 = lambda c: sp.cs.palette_rgb([sp.COLOURS16[c]])[0]
    black = (0, 0, 0)
    if op == 0xDB68:
        n = a & 0x3F
        o = orientation(sheet, get, n)
        if o is None:
            return None
        x0 = 8 * (((e - 0x40) & 0x7C) >> 2)
        if enhanced and not (n <= 0x18 and col != 0x47):
            return place(sheet.painted(cmap, n, o), x0, y0, lambda v: sheet.pal[v])
        g = sheet.shape(n, o)
        if enhanced:
            return place(g, x0, y0, lambda v: rgb16(pal) if v == 1 else black)
        return place(g, x0, y0, lambda v: (v, pal))
    if not enhanced:
        return None                                 # types 0 and 2: the plotted ink (plot_event's truth)
    if op == 0xDA90:
        src = slots_model.get(a & 7)
        if src is None:
            return None
        n, o = src
        x0 = 8 * ((e - 0x40) >> 2 if e >= 0x40 else -((0x40 - e + 3) >> 2)) + 2 * (e & 3)
        v = (col & 7) if n in sp.ITEMS else None
        return place(sheet.painted(cmap, n, o, v), x0, y0, lambda q: sheet.pal[q])
    r, s = a & 15, e & 3
    x0 = 8 * (((e - 0x40) & 0x7C) >> 2)
    return place(sheet.small_painted(cmap, r, s), x0, y0, lambda q: sheet.pal[q])


def shown_rgb(nm, px):
    """sprite_pixels -> {(x, y): RGB} through the model's sprite palette."""
    return {xy: sp.cs.palette_rgb([nm.pal[16 * b + v]])[0] for xy, (v, b) in px.items()}


# ---------------------------------------------------------------------------------------------
# events
# ---------------------------------------------------------------------------------------------

def plot_event(patch, R, get, nm, state, alt, psite):
    """At 0x9792 (the dispatch CALL): original, original on a blank screen, patched, each to 0x9795.
    -> (failures, truth ink pixels, slots written, original plotter)"""
    from .simpool import machine
    Sim = _rw()
    fl = []
    op = get(OPERAND) | get(OPERAND + 1) << 8
    if op not in patch.hookmap:
        return ['dispatch to %04X, not a plotter' % op], set(), [], op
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
    p = _OvP(get, alt, ps, nm, state, patch.atlas)
    spm = machine(Sim, p, list(R), 'p')
    _bind(nm, spm)
    n0 = state[V_N - 0x6000]
    half = state[V_P - 0x6000]
    speed = nm.nr.get(7, 0)
    try:
        reached = _run(spm, RET_PLOT)
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]], set(), [], op
    if not reached:
        return ['hook did not return'], set(), [], op
    for i in CMP_PLOT:
        if so.registers[i] != spm.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], spm.registers[i]))
    if nm.nr.get(7, 0) != speed:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(0x53) != 11 or nm.nr.get(0x52) != 10:
        fl.append('slots left on pages %s / %s' % (nm.nr.get(0x52), nm.nr.get(0x53)))
    if nm.sel != NR_DUE:
        fl.append('port 0x243B left on NextReg %02X' % nm.sel)
    top = spm.registers[12]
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
    return fl, plot_truth(ob.ov), list(range(half + n0, half + n1)), op


def wrap_entry(patch, pc, R, get, nm, state, alt, psite):
    """A wrapped CALL: both run to the routine's entry; the patched one left its continuation as the return."""
    from .simpool import machine
    Sim = _rw()
    target, resume, sym = WRAPS[pc]
    fl = []
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    _run(so, target)
    p = _OvP(get, alt, psite, nm, state, patch.atlas)
    spm = machine(Sim, p, list(R), 'p')
    _bind(nm, spm)
    if not _run(spm, target, 2000):
        return ['entry did not reach %04X' % target]
    for i in CMP:
        if so.registers[i] != spm.registers[i]:
            fl.append('entry register %d' % i)
    s1 = so.registers[12]
    if p.ov.get(s1, 0) | p.ov.get(s1 + 1, 0) << 8 != patch.syms[sym]:
        fl.append('the routine does not return to the wrapper')
    for a in set(o.ov) | set(p.ov):
        if a in (s1, s1 + 1):
            continue
        if o.ov.get(a, get(a)) != p.ov.get(a, get(a)):
            fl.append('entry memory %04X' % a)
            break
    return fl


def wrap_exit(patch, site, R, get, nm, state, alt, psite):
    """At the resume point after the original routine's RET: the patched machine from the wrapper's continuation."""
    from .simpool import machine
    Sim = _rw()
    fl = []
    target, resume, sym = WRAPS[site]
    p = _OvP(get, alt, psite, nm, state, patch.atlas)
    s1 = (R[12] - 2) & 0xFFFF
    c = patch.syms[sym]
    p.ov[s1], p.ov[s1 + 1] = c & 255, c >> 8          # the word the patched routine returned through
    regs = list(R)
    regs[24] = c
    spm = machine(Sim, p, regs, 'p')
    _bind(nm, spm)
    speed = nm.nr.get(7, 0)
    if not _run(spm, resume, 100000):
        return ['wrapper did not reach %04X' % resume]
    for i in CMP_WRAP:
        if R[i] != spm.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, R[i], spm.registers[i]))
    if nm.nr.get(7, 0) != speed or nm.nr.get(0x53) != 11:
        fl.append('left speed %s / slot 3 page %s' % (nm.nr.get(7), nm.nr.get(0x53)))
    if nm.sel != NR_DUE:
        fl.append('port 0x243B left on NextReg %02X' % nm.sel)
    top = spm.registers[12]
    for a, v in p.ov.items():
        if _dead(a, top):
            continue
        if v != get(a):
            fl.append('memory %04X: %02X, original %02X' % (a, v, get(a)))
            break
    return fl


def plain_event(patch, pc, R, get, nm, state, alt, psite):
    """A site that jumps to a hook and back (the clears, the slot copier): both to the original's next instruction;
    the row hooks: both to 0xFF4A's entry, the same return on the stack."""
    from .simpool import machine
    Sim = _rw()
    fl = []
    stop = PLAIN[pc]
    o = _Ov(get)
    so = machine(Sim, o, list(R), 'o')
    so.set_tracer(_NoPorts())
    _run(so, stop)
    p = _OvP(get, alt, psite, nm, state, patch.atlas)
    spm = machine(Sim, p, list(R), 'p')
    _bind(nm, spm)
    speed = nm.nr.get(7, 0)
    try:
        if not _run(spm, stop, 20000):
            return ['hook did not reach %04X' % stop]
    except Exception as x:
        return ['hook crashed: %s' % str(x)[:80]]
    for i in (CMP_ROW if pc in ROWS else CMP):
        if so.registers[i] != spm.registers[i]:
            fl.append('register %d: original %02X, patched %02X' % (i, so.registers[i], spm.registers[i]))
    if nm.nr.get(7, 0) != speed or nm.nr.get(0x53) != 11:
        fl.append('speed or slot 3 not restored')
    if nm.sel != NR_DUE:
        fl.append('port 0x243B left on NextReg %02X' % nm.sel)
    top = spm.registers[12]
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
    """Replay the RZX (C simulator); an event at every site: plots (registers, memory, no screen write, the sprites
    against the plotted ink, the default shape or the painting, by the build's look; the sprite shown at once), the
    row hooks (registers but the dead A, F at 0xFF4A; the last redraw's sprites hidden by 0xFF4A's own rule; NextReg
    0x7F exact), the redraw wrappers (the shown set), the clears (all hidden), the slot copier (its record against
    the copied bytes); port 0x243B left on NextReg 0x7F after every hook. -> (Counter, examples[, states])"""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    nm = nm or _nm(palette=patch.palette)
    state = state_page(patch)
    states = []
    enh = patch.enhanced
    m = {'frame': 0, 'new': [], 'old': [], 'hidden': set(), 'shown': 0, 'slots': None, 'hptr': 0}
    INTER = set(INTERIORS)
    RES = {v[1]: k for k, v in WRAPS.items()}
    pcs = {DISPATCH} | set(SITES) - {TABLE} | set(RES) | INTER

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((m['frame'],) + tuple(info))

    def on_frame_end(sim):
        m['frame'] += 1
        if progress and m['frame'] % 2000 == 0:
            progress(m['frame'], c)

    def visible_want():
        return {s for s, y in m['old'] if s not in m['hidden']} | set(m['new'][:m['shown']])

    def check_shown(where):
        got = {n for n, *_ in nm.visible()}
        if where == 'plot':
            c['shown at plot checked'] += 1
        if got != visible_want():
            fail('shown set at %s' % where, (sorted(got)[:4], sorted(visible_want())[:4]))
        else:
            c['shown sets checked'] += 1

    def due_check():
        """NextReg 0x7F after a row hook or a commit: the last redraw's next sprite to hide, its y less 1 (0 for 0),
        else 0xFF (a row hook that only tested hid nothing, so the value it left is still exact)."""
        want = max(m['old'][m['hptr']][1], 1) - 1 if m['hptr'] < len(m['old']) else 0xFF
        got = nm.nr.get(NR_DUE, 0)
        if got != want:
            fail('row test (NextReg 0x7F)', (got, want))
        else:
            c['row tests checked'] += 1

    def on_pc(pc, sim):
        R = list(sim.registers)
        mem = sim.memory
        get = mem.__getitem__
        if m['slots'] is None:                      # the recording's start: the slots it already holds
            m['slots'] = slot_sources(patch.sheet, get)
            for k, (n, o) in m['slots'].items():
                state[SLOTSRC - 0x6000 + k] = n | o << 7
        if pc == DISPATCH:
            c['plot'] += 1
            if collect and len(states) < collect and c['plot'] % 211 == 7:
                states.append((R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs]))
            fl, truth, slots, op = plot_event(patch, R, get, nm, state, alt, psite)
            for k in fl:
                fail('plot %04X: %s' % (op, k))
            kind = PLOTTERS.index(op) if op in PLOTTERS else -1
            c['plot type %d' % kind] += 1
            for s in slots:
                m['new'].append(s)
            m['shown'] = len(m['new'])              # each shown as it is plotted
            check_shown('plot')
            if not slots:
                if truth:
                    fail('plot %04X with pixels, no sprite' % op, (state[V_DROP - 0x6000],))
                return
            got = sprite_pixels(nm, slots)
            ix = R[8] << 8 | R[9]
            want = expected(patch, enh, op, get, R, m['slots'], nm)
            if want is None and enh:
                c['plots with no known source (default rules)'] += 1
            if not enh or want is None:
                ink = {xy for xy, (v, b) in got.items() if v == 1}
                if want is None:
                    want0 = {xy: (1, colour_of(get(ix + 4))) for xy in truth}
                    if enh:
                        want0 = {xy: sp.cs.palette_rgb([sp.COLOURS16[colour_of(get(ix + 4))]])[0] for xy in truth}
                        got0 = {xy: v for xy, v in shown_rgb(nm, got).items()}
                        ok = got0 == want0
                    else:
                        ok = got == want0
                else:
                    ok = got == want and ink == truth
                if not ok:
                    fail('plot %04X sprite != expected' % op, (get(ix + 1), get(ix + 2), get(ix + 3)))
                else:
                    c['sprite pixels compared'] += len(got)
            else:
                gotr = shown_rgb(nm, got)
                if gotr != want:
                    miss = [xy for xy in want if gotr.get(xy) != want[xy]][:3]
                    fail('plot %04X painted sprite != the painting' % op, (get(ix + 1), get(ix + 2), get(ix + 3), miss))
                else:
                    c['painted pixels compared'] += len(gotr)
        elif pc in WRAPS:
            kind = SITES[pc][3]
            c[kind] += 1
            if kind == 'draw':
                pass
            for k in wrap_entry(patch, pc, R, get, nm, state, alt, psite):
                fail('%s: %s' % (kind, k))
        elif pc in RES:
            site = RES[pc]
            kind = SITES[site][3]
            c[kind + ' done'] += 1
            for k in wrap_exit(patch, site, R, get, nm, state, alt, psite):
                fail('%s done: %s' % (kind, k))
            if kind == 'draw':
                m['hidden'] |= {s for s, y in m['old']}
                m['shown'] = len(m['new'])
                check_shown('redraw end')
                c['commits checked'] += 1
                c['max sprites shown'] = max(c['max sprites shown'], len(m['new']))
                ytab = state[YTAB - 0x6000:YTAB - 0x6000 + 128]
                m['old'] = [(s, ytab[s]) for s in m['new']]
                m['new'], m['hidden'], m['shown'], m['hptr'] = [], set(), 0, 0
                due_check()
        elif pc in ROWS:
            c['row clear'] += 1
            for k in plain_event(patch, pc, R, get, nm, state, alt, psite):
                fail('row clear: %s' % k)
            d = R[4]                                # the game's 0xFF4A rule: its list in draw order, up to the
            while m['hptr'] < len(m['old']) and m['old'][m['hptr']][1] <= d:     # first one not yet due
                m['hidden'].add(m['old'][m['hptr']][0])
                m['hptr'] += 1
            check_shown('row clear')
            due_check()
        elif pc in PLAIN:
            kind = SITES[pc][3]
            c[kind] += 1
            if pc == 0xEFA9:
                k_ = R[6] - 0x7F
                n = R[0] & 0x3F
            for k in plain_event(patch, pc, R, get, nm, state, alt, psite):
                fail('%s: %s' % (kind, k))
            if pc == 0xEFA9:
                o = orientation(patch.sheet, get, n)
                if 1 <= k_ <= 7:
                    rec = state[SLOTSRC - 0x6000 + k_]
                    want = n | ((o or 0) << 7)
                    if rec != want:
                        fail('slot copier record', (k_, rec, want))
                    else:
                        c['slot records checked'] += 1
                    m['slots'][k_] = (n, o or 0)
            else:
                m['hidden'] |= {s for s, y in m['old']}
                m['hidden'] |= set(m['new'])
                if nm.visible():
                    fail('%s left sprites shown' % kind)
                if collect and c[kind] <= 2:
                    states.append((R, bytes(mem[0:65536]), bytes(state), [list(a) for a in nm.attrs], pc))
        elif pc in INTER:
            cnt[pc] += 1
            if pc not in SEQUELS:
                fail('jump into a patched instruction (%04X)' % pc)
        if pc in SEQUELS.values():
            cnt[pc] += 1
        if nm.c.get('upload into a shown 4-bit pattern!'):
            fail('upload into a shown pattern')
            nm.c['upload into a shown 4-bit pattern!'] = 0

    cnt = collections.Counter()
    frames, desync = rzx.trace(rzx_path, pcs, on_pc, stop=stop, on_frame_end=on_frame_end)
    for a, site in SEQUELS.items():
        if cnt[a] != cnt[site]:
            fail('jump into a patched instruction (%04X)' % a, (cnt[a], cnt[site]))
    c['frames'] = m['frame']
    if desync:
        fail('replay desynchronised', (desync[:120],))
    c['objects left out (no slot)'] = state[V_DROP - 0x6000]
    return (c, dict(ex), states) if collect else (c, dict(ex))


# ---------------------------------------------------------------------------------------------
# unit tests: plot cases the recording may not reach (both looks, every speed), the clears and the slot copier from
# every state with every sprite shown, a full half
# ---------------------------------------------------------------------------------------------

RUNTIME = ((YTAB, YTAB + 128), (0x7E00, 0x7E5A))       # the state page's run-time bytes (the rest is the build's)


def own_state(patch, stt):
    """A captured state page with the patch's own code and tables: only the run-time bytes carried over (a whole
    copy would put the good build's code back under a negative control: CLAUDE.md, Smash TV)."""
    st = state_page(patch)
    for lo, hi in RUNTIME:
        st[lo - 0x6000:hi - 0x6000] = stt[lo - 0x6000:hi - 0x6000]
    st[V_ENH - 0x6000] = patch.hook_page_data[V_ENH - 0x6000]
    return st


def _plot_case(patch, R, mem, stt, attrs, typ, frame, x, y, col, speed, alt, psite, fill=0, src=None):
    m = bytearray(mem)
    ix = R[8] << 8 | R[9]
    m[ix + 1], m[ix + 2], m[ix + 3], m[ix + 4] = x, y, typ << 6 | frame, col
    m[OPERAND:OPERAND + 2] = PLOTTERS[typ].to_bytes(2, 'little')
    R2 = list(R)
    R2[0], R2[4], R2[5], R2[24] = frame, y, x, DISPATCH
    nm = _nm(speed, patch.palette)
    for k in range(128):
        nm.attrs[k] = list(attrs[k])
    state = own_state(patch, stt)
    state[V_N - 0x6000] = fill
    slots = {}
    if typ == 0 and src is not None:                # a slot the copier filled: its bytes and its record
        n, o = src
        g = patch.sheet.bits(n)
        if o:
            g = [sp.mirror_row(r, 24) for r in g]
        base = (0x7F + frame) * 256
        for sh in range(4):
            for r in range(16):
                v = int(''.join(map(str, g[r])) + '00000000', 2) >> (2 * sh)
                m[base + 64 * sh + 4 * r:base + 64 * sh + 4 * r + 4] = v.to_bytes(4, 'big')
        state[SLOTSRC - 0x6000 + frame] = n | o << 7
        slots[frame] = src
    fl, truth, slots_w, op = plot_event(patch, R2, m.__getitem__, nm, state, alt, psite)
    if fill + (1 if typ == 2 else 2) > 64:
        if slots_w:
            fl.append('a full half took the object')
        return fl
    if not slots_w:
        return fl + ['no sprite']
    got = sprite_pixels(nm, slots_w)
    want = expected(patch, patch.enhanced, op, m.__getitem__, R2, slots, nm)
    if want is None:
        want = {xy: (1, colour_of(col)) for xy in truth}
        if patch.enhanced:
            fl += [] if shown_rgb(nm, got) == {xy: sp.cs.palette_rgb([sp.COLOURS16[colour_of(col)]])[0] for xy in truth} \
                else ['fallback sprite != the plot']
        elif got != want:
            fl.append('sprite != plot (%d / %d pixels)' % (len(got), len(want)))
    elif patch.enhanced:
        if shown_rgb(nm, got) != want:
            fl.append('painted sprite != painting')
    elif got != want:
        fl.append('sprite != expected (%d / %d pixels)' % (len(got), len(want)))
    return fl


def _due(ys, hide):
    return max(ys[hide], 1) - 1 if hide < len(ys) else 0xFF


def _row_case(patch, R, mem, stt, ys, hide, d, speed, alt, psite, site=0x8D1A):
    """A row hook from a captured state: the last redraw's sprites at ys (draw order), the first `hide` already hidden,
    every sprite shown, NextReg 0x7F as the hooks leave it; D = d. -> failures"""
    nm = _nm(speed, patch.palette)
    for k in range(128):
        nm.attrs[k] = [10, 10, 0, 0xC0 | (k >> 1), 0x80]
    state = own_state(patch, stt)
    old = state[V_P - 0x6000] ^ 64
    for i, y in enumerate(ys):
        state[YTAB - 0x6000 + old + i] = y
    state[V_OLDN - 0x6000], state[V_HIDE - 0x6000] = len(ys), hide
    nm.nr[NR_DUE] = _due(ys, hide)
    R2 = list(R)
    R2[4], R2[24] = d, site
    fl = plain_event(patch, site, R2, mem.__getitem__, nm, state, alt, psite)
    j = hide
    while j < len(ys) and ys[j] <= d:
        j += 1
    hidden = set(range(128)) - {n for n, *_ in nm.visible()}
    if hidden != {old + i for i in range(hide, j)}:
        fl.append('hid %s, not %s' % (sorted(hidden)[:4], [old + i for i in range(hide, j)][:4]))
    if state[V_HIDE - 0x6000] != j or nm.nr.get(NR_DUE) != _due(ys, j):
        fl.append('left %d / NextReg 0x7F %02X, not %d / %02X' % (state[V_HIDE - 0x6000], nm.nr.get(NR_DUE, 0), j, _due(ys, j)))
    return fl


def unit_tests(patch, states):
    c = collections.Counter()
    alt = _alt(patch)
    psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
    plots = [s for s in states if len(s) == 4][:3]
    for n_, (R, mem, stt, attrs) in enumerate(plots):
        cases = []
        for x in (0x35, 0x37, 0x3B, 0x3F, 0x40, 0x42, 0x7D, 0xB3, 0xB4, 0xB9, 0xBF):     # type 0: both clip edges
            cases.append((0, 1 + x % 6, x, 0x60, (0x19 + x % 7, x & 1)))
        for y in (0, 8, 16, 0x8F, 0x9F, 0xC8, 0xF8):
            cases.append((0, 3, 0x80, y, (0x28, y & 1)))
        for f in (1, 2, 0x13, 0x20, 0x2C, 0x53, 0x66):                                  # type 1, the 8-bit frame index
            cases.append((1, f, 0x60 + f % 16 * 4, 0x50, None))
        for x in (0x41, 0x42, 0x43, 0x44, 0xBB):
            cases.append((2, 1 + x % 11, x, 0x40, None))
        for k, (typ, f, x, y, src) in enumerate(cases):
            for col in ((0x47, 0x42) if typ == 1 and f <= 0x18 else (0x40 | k % 8,)):   # Stormlord's flash too
                fl = _plot_case(patch, R, mem, stt, attrs, typ, f, x, y, col, (k + n_) % 4, alt, psite, src=src)
                key = 'plot type %d' % typ
                c[key + (' FAIL!' if fl else ' ok')] += 1
                if fl and c['  example'] < 4:
                    c['  example'] += 1
                    c['  %s f=%02X x=%02X y=%02X: %s' % (key, f, x, y, fl[:2])] += 1
        for fill in (62, 63, 64):                                                        # the half full
            fl = _plot_case(patch, R, mem, stt, attrs, 0, 1, 0x80, 0x60, 0x47, 0, alt, psite, fill)
            c['full half (%d)' % fill + (' FAIL!' if fl else ' ok')] += 1
    # the clears and the slot copier from captured states with every sprite shown (hooklib.hide_cases' rule)
    hides = [(R[:24] + [pc] + R[25:], mem, stt, attrs, pc) for R, mem, stt, attrs in plots[:2]
             for pc in (0x70EA, 0xC705)]
    hides += [s for s in states if len(s) == 5][:4]
    for R, mem, stt, attrs, pc in hides:
        for speed in range(4):
            nm = _nm(speed, patch.palette)
            for k in range(128):
                nm.attrs[k] = [10, 10, 0, 0xC0 | (k >> 1), 0x80]
            fl = plain_event(patch, pc, R, mem.__getitem__, nm, own_state(patch, stt), alt, psite)
            if nm.visible():
                fl.append('sprites left shown')
            c['%s hook' % SITES[pc][3] + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 4:
                c['  example'] += 1
                c['  hide %04X: %s' % (pc, fl[:2])] += 1
    for R, mem, stt, attrs in plots[:2]:            # the row hooks: y 0, a row's bound exactly, none left, a full half
        for k, (ys, hide, d) in enumerate((([0, 16, 16, 40], 0, 16), ([0, 16, 16, 40], 0, 15), ([16, 16, 40], 1, 39),
                                           ([16, 40], 0, 40), ([40, 200], 2, 160), ([], 0, 16), ([24] * 64, 3, 32),
                                           ([24] * 64, 0, 23), ([200, 8], 0, 160))):
            for site in ROWS:
                fl = _row_case(patch, R, mem, stt, ys, hide, d, k % 4, alt, psite, site)
                c['row hook' + (' FAIL!' if fl else ' ok')] += 1
                if fl and c['  example'] < 4:
                    c['  example'] += 1
                    c['  row %s hide %d D %d: %s' % (ys[:3], hide, d, fl[:2])] += 1
    for R, mem, stt, attrs in plots[:2]:                                                # the slot copier
        for n, mirrored, k, iff in ((0x19, 0, 1, 0), (0x27, 1, 3, 1), (0x2E, 1, 6, 0), (0x1E, 0, 2, 1)):
            m = bytearray(mem)
            g = patch.sheet.bits(n)
            if mirrored:
                for r in range(16):
                    v = int(''.join(map(str, sp.mirror_row(g[r], 24))), 2)
                    m[sp.GFX1 + 48 * n + 3 * r:sp.GFX1 + 48 * n + 3 * r + 3] = v.to_bytes(3, 'big')
            R2 = list(R)
            R2[0], R2[6], R2[7], R2[24], R2[26] = n, 0x7F + k, 0, 0xEFA9, iff
            state = own_state(patch, stt)
            nm = _nm(k % 4, patch.palette)
            fl = plain_event(patch, 0xEFA9, R2, m.__getitem__, nm, state, alt, psite)
            if state[SLOTSRC - 0x6000 + k] != n | mirrored << 7:
                fl.append('recorded %02X, not %02X' % (state[SLOTSRC - 0x6000 + k], n | mirrored << 7))
            c['slot copier hook' + (' FAIL!' if fl else ' ok')] += 1
            if fl and c['  example'] < 4:
                c['  example'] += 1
                c['  copier %02X: %s' % (n, fl[:2])] += 1
    if not plots:
        c['no plot state captured FAIL!'] += 1
    return c


def _broken(patch, sym, new, page=False):
    import copy
    q = copy.copy(patch)
    if page:
        a = patch.syms[sym] - 0x6000
        b = bytearray(patch.hook_page_data)
        b[a:a + len(new)] = new
        q.hook_page_data = bytes(b)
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
    out = [('type-0 plot makes no sprite', _broken(patch, 'neg_t0', b'\0\0\0')),
           ('plotted sprites never shown', _broken(patch, 'neg_show', b'\0\0\0', page=True)),     # NEXTREG 0x38,A
           ('row test never hides', _broken(patch, 'neg_r1', b'\0\0')),
           ('rows never hide the last redraw', _broken(patch, 'neg_rh', b'\0\0\0\0', page=True)),
           ('main-loop commit skipped', _broken(patch, 'neg_c1', b'\0\0\0')),
           ('screen clear leaves the sprites', _broken(patch, 'neg_cls', b'\0\0\0')),
           ('play-area clear leaves the sprites', _broken(patch, 'neg_clp', b'\0\0\0')),
           ('slot copier not recorded', _broken(patch, 'neg_fill', b'\0\0\0')),
           ('table not patched', no_table)]
    if patch.enhanced:
        bad = copy.copy(patch)
        b = bytearray(patch.hook_page_data)
        for k in range(sp.NPAT):                    # every painted pattern one palette bank on
            if b[BANKS - 0x6000 + k]:
                b[BANKS - 0x6000 + k] = (b[BANKS - 0x6000 + k] + 0x10) & 0xF0
        bad.hook_page_data = bytes(b)
        out += [('painted patterns in the wrong bank', bad),
                ('Stormlord\'s flash ignored', _broken(patch, 'neg_flash', b'\0\0\0', page=True))]
    return out


# ---------------------------------------------------------------------------------------------
# build, auto, recolour, the .nxc
# ---------------------------------------------------------------------------------------------

def patch_for(z80, enhanced=False, cmap=None, layout=None):
    layout = layout or sp.layout_path(os.path.dirname(os.path.abspath(z80)))
    return StormlordPatch(_mem(z80), layout, cmap, enhanced)


def build(z80, out, name, say=print, enhanced=False, cmap=None):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    plain = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, plain, TAIL_ADDR, True, quiet=True)
    bad = check(plain, z80, None, (conv[1], conv[1] + len(conv[2])))
    say('Plain     : %s  %s  boot %s' % (os.path.basename(plain), md5(plain), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    patch = patch_for(z80, enhanced, cmap)
    spr = os.path.join(out, name + ('_sprites_enhanced.nex' if enhanced else '_sprites.nex'))
    conv = zt.convert(z80, spr, TAIL_ADDR, True, quiet=True, patch=patch)
    bad2 = check(spr, z80, patch, (conv[1], conv[1] + len(conv[2])))
    say('Sprites   : %s  %s  boot %s' % (os.path.basename(spr), md5(spr), 'OK' if not bad2 else 'MISMATCH %s' % str(bad2[:3])[:200]))
    return not bad and not bad2, patch


def _verify_look(patch, r, quick, say, look):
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
    say('Units %-4s: %s; negative controls: %d of %d caught' % (
        look, ', '.join('%s %d' % (k, v) for k, v in sorted(u.items()) if not k.startswith('  ')), len(negs) - len(missed), len(negs)))
    say('Verify %-3s: %s  %d frames, %d plots (types %d / %d / %d), %d redraws, %d commits, %d shown sets, %d slot records, '
        '%d sprite pixels, %d painted pixels, max %d sprites, %d left out -> %s' % (
            look, os.path.basename(r), c['frames'], c['plot'], c['plot type 0'], c['plot type 1'], c['plot type 2'],
            c['draw'], c['commits checked'], c['shown sets checked'], c['slot records checked'],
            c['sprite pixels compared'], c['painted pixels compared'], c['max sprites shown'],
            c['objects left out (no slot)'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : stormlord (the redraw\'s objects as sprites, the plotters run off screen; default + Enhanced colours)')
    ok, patch = build(z80, out, name, say)
    ok2, epatch = build(z80, out, name, say, enhanced=True)
    ok = ok and ok2
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {},
            'colours': {'Enhanced': {'default': name + '_sprites_enhanced.nex'}}}     # the menu's "Enhanced colours" line
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        ok = _verify_look(patch, r, quick, say, 'def') and ok
        ok = _verify_look(epatch, r, quick, say, 'enh') and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


# recolour (docs/COLOURS.md RECOLOUR): the map changes only the atlas (banks 16-21), the bank table in the state
# page and the Enhanced palette in the setup (bank 10): banks the game never reads.
def nex_peek(nex):
    from . import recolour as rc
    return rc.nex_peek(nex)


def colour_identity(peek):
    return sp.identity(peek, sp.layout_path(reference_dir()))


def _mem_of(nex):
    from . import recolour as rc
    peek = rc.nex_peek(nex)
    return [peek(a) if a >= 0x4000 else 0 for a in range(65536)]


def recolour(nex, cmap, layout=None):
    """The build with colour map cmap (the Enhanced set's); the look the build starts in is kept. Only banks 10
    (setup palettes, state page tables) and 16-21 (the atlas) are rewritten; a .nex that is not a Stormlord sprite
    build (its sites) is refused."""
    from . import recolour as rc
    from . import z80tonex as zt
    try:
        banks = rc.banks(nex)
    except ValueError:
        raise ValueError('not a .nex')
    if any(b not in banks for b in (5, 2, 0, 10, 12, 16, 17, 18, 19, 20, 21)):
        raise ValueError('not a Stormlord sprite build (banks)')
    mem = _mem_of(nex)
    prof = load_profile()
    syms = {k: int(v, 16) for k, v in prof['hooks']['syms'].items()}
    for a, (old, op, sym, kind) in SITES.items():
        want = (b''.join(syms[s].to_bytes(2, 'little') for s in sym) if op is None
                else bytes([op]) + syms[sym].to_bytes(2, 'little'))
        if bytes(mem[a:a + len(want)]) != want:
            raise ValueError('not a Stormlord sprite build: site %04X' % a)
    for a, (old, op, sym, kind) in SITES.items():           # the original bytes, for the tables (ORI etc.)
        o = bytes.fromhex(old)
        mem[a:a + len(o)] = o
    b10 = banks[10]
    enhanced = b10[0x2000 + V_ENH - 0x6000] == 1
    patch = StormlordPatch(mem, layout or sp.layout_path(reference_dir()), dict(cmap or {}), enhanced, prof)
    new10 = bytearray(b10)
    new10[0x1000:0x1000 + len(patch.stub_extra)] = patch.stub_extra
    new10[0x2000:0x2000 + len(patch.hook_page_data)] = patch.hook_page_data
    new = {10: bytes(new10)}
    new.update({b: d for b, d in patch.banks().items() if b != 12})
    out, changed = rc.splice(nex, new)
    del zt
    return out, {'banks changed': changed, 'look': 'Enhanced colours' if enhanced else 'default',
                 'map entries': len(cmap or {})}


# ---------------------------------------------------------------------------------------------
# the owner's command: an edited sheet -> the colours, the two builds, the .nxc
# ---------------------------------------------------------------------------------------------

TAP = 'Stormlord (1989)(Hewson Consultants).tap'
TAP_MD5 = '2f34877d8d4d06c7003f51a7766fdd37'
SCREEN_OFFSET = 215
VERSION = '1.1'


PROOF = {}          # the .nxc's PRF1 lines (replay, pace): set from games/stormlord.md's results


def _nxc_runner(tool):
    """argv -> the packager's output lines: TOOL (the nxc repository's tools/nxc.py, the packager the published patches
    are made with) when given, else the copy vendored as nexclash/nxc.py."""
    from . import nxcout
    zx0 = nxcout.zx0_dir()
    if not tool:
        from . import nxc
        nxc.ZX0_DIR = zx0
        return lambda argv: nxcout._run(nxc, argv)
    import subprocess
    import sys

    def run(argv):
        p = subprocess.run([sys.executable, tool] + argv, capture_output=True, text=True,
                           env=dict(os.environ, NXC_ZX0_DIR=zx0, PYTHONDONTWRITEBYTECODE='1'))
        if p.returncode:
            raise RuntimeError('%s %s: %s' % (tool, argv[0], (p.stderr or p.stdout).strip()[-400:]))
        return p.stdout.splitlines()
    return run


def make_nxc(ref_dir, build_dir, out, tool=None, proof=None, patch_by='Jon Attree'):
    """OUT.nxc from the two sprite builds (the default and the Enhanced colours set) and the TOSEC tape, as 1.0 was
    made: TAP1 from the tape with the start state, the loading picture while patching (build_screen), the cheats of
    stormlord.pok; then both builds rebuilt from it and compared byte for byte. -> the packager's lines."""
    import hashlib
    run = _nxc_runner(tool)
    tap = os.path.join(ref_dir, TAP)
    if hashlib.md5(open(tap, 'rb').read()).hexdigest() != TAP_MD5:
        raise ValueError('%s is not the TOSEC tape (MD5 %s)' % (tap, TAP_MD5))
    base = os.path.join(build_dir, 'stormlord_sprites.nex')
    enh = os.path.join(build_dir, 'stormlord_sprites_enhanced.nex')
    t1, t2, bare = out + '.1', out + '.2', out + '.bare'
    argv = ['make', base, tap, '--start', os.path.join(ref_dir, 'stormlord.z80'), '-o', t1, '--file', TAP,
            '--title', 'Stormlord', '--publisher', 'Hewson Consultants, 1989', '--patch-version', VERSION,
            '--patch-by', patch_by, '--colours', 'Enhanced=%s' % enh]
    for k, v in (PROOF if proof is None else proof).items():
        argv += ['--proof', '%s=%s' % (k, v)]
    try:
        lines = run(argv)
        lines += run(['set', t1, tap, 'build_screen', str(SCREEN_OFFSET), '-o', t2])
        lines += run(['import-pok', t2, os.path.join(ref_dir, 'stormlord.pok'), tap, '-o', out])
        for want, extra in ((base, []), (enh, ['--colours', 'Enhanced'])):
            run([out, tap, '--bare', '-o', bare] + extra)
            if open(bare, 'rb').read() != open(want, 'rb').read():
                raise ValueError('%s does not rebuild %s' % (out, want))
    finally:
        for t in (t1, t2, bare):
            if os.path.exists(t):
                os.remove(t)
    return lines


def from_sheet(png, ref_dir, out, leave_out=(), tool=None, check=3000, say=print):
    """The owner's command: EDITED.png (its layout beside it) -> the colours (strict import), both builds, a check of
    the Enhanced build against the painting over the first CHECK frames of stormlord_gameover.rzx, and the test copy's
    .nxc in out. -> (MD5 of the default build, of the Enhanced build, of the .nxc)"""
    import hashlib
    from . import coloursheet
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    z80 = os.path.join(ref_dir, 'stormlord.z80')
    here = sp.layout_path(os.path.dirname(os.path.abspath(png)))
    layout = here if os.path.exists(here) else sp.layout_path(ref_dir)
    cmap = sp.import_sheet(png, layout, _mem(z80), leave_out=leave_out)
    os.makedirs(out, exist_ok=True)
    coloursheet.save(cmap, os.path.join(out, 'stormlord_colours.json'), RECOLOUR['note'])
    say('Colours   : %d graphics bytes painted (%s)' % (len(cmap), os.path.join(out, 'stormlord_colours.json')))
    ok, patch = build(z80, out, 'stormlord', say, cmap=cmap)
    ok2, epatch = build(z80, out, 'stormlord', say, enhanced=True, cmap=cmap)
    if not (ok and ok2):
        raise RuntimeError('a build failed its boot check')
    for f in ('stormlord.nex', 'stormlord_sprites.nex', 'stormlord_sprites_enhanced.nex'):    # automap off, as every build
        p = os.path.join(out, f)
        d = zt.automap_off(open(p, 'rb').read())
        open(p, 'wb').write(d)
    rec = os.path.join(ref_dir, 'stormlord_gameover.rzx')
    if check and os.path.exists(rec):
        c = verify(epatch, rec, stop=check)[0]
        bad = {k: v for k, v in c.items() if k.endswith('!')}
        say('Check     : Enhanced colours, %d frames of %s, %d painted pixels compared -> %s' % (
            c['frames'], os.path.basename(rec), c['painted pixels compared'], 'IDENTICAL' if not bad else 'FAILED %s' % bad))
        if bad or not c['painted pixels compared']:
            raise RuntimeError('the Enhanced build does not show the painting')
    nxcp = os.path.join(out, 'Stormlord (1989)(Hewson Consultants).nxc')
    make_nxc(ref_dir, out, nxcp, tool)
    res = (md5(os.path.join(out, 'stormlord_sprites.nex')), md5(os.path.join(out, 'stormlord_sprites_enhanced.nex')), md5(nxcp))
    say('Builds    : default %s, Enhanced colours %s' % res[:2])
    say('Patch     : %s  %s' % (nxcp, res[2]))
    return res


if __name__ == '__main__':
    import argparse
    ap = argparse.ArgumentParser(prog='python -m nexclash.stormlord')
    sub = ap.add_subparsers(dest='cmd')
    a1 = sub.add_parser('enhanced', help='an edited colour sheet -> the colours, both builds and the test copy\'s .nxc')
    a1.add_argument('sheet', help='the edited Stormlord_PAINTING_SPRITES.png (its layout json beside it)')
    a1.add_argument('-o', '--out', required=True, help='the folder for the .nxc, the builds and the colours')
    a1.add_argument('--ref', default=reference_dir(), help='the reference files (the tape, stormlord.z80, stormlord.pok)')
    a1.add_argument('--leave-out', action='append', default=[], metavar='X,Y',
                    help='a sheet pixel to leave as delivered (decided by hand; repeatable)')
    a1.add_argument('--nxc-tool', help='the nxc repository\'s tools/nxc.py, the packager the published patches are made '
                    'with (default: the copy in this repository)')
    a1.add_argument('--check', type=int, default=3000, help='frames of stormlord_gameover.rzx the Enhanced build is checked '
                    'over (0: none)')
    a = ap.parse_args()
    if a.cmd == 'enhanced':
        try:
            from_sheet(a.sheet, a.ref, a.out, leave_out={tuple(int(v) for v in p.split(',')) for p in a.leave_out},
                       tool=a.nxc_tool, check=a.check)
        except sp.SheetError as e:
            raise SystemExit('The sheet cannot be used (nothing was built):\n' + str(e))
    else:
        ap.print_help()
