"""Dustin (Dinamic, 1987, 48K) - engine 'dustin': every walking figure as hardware sprites.
Facts and design: games/dustin.md; hooks: asm/dustin_hooks.asm; the game's places: docs/sites/dustin.json ("register": true;
no game address stands in this module).

The game draws its figures back to front into a back buffer with one masked plotter, draws the scenery that stands in front
of a figure again after it, copies the buffer to the screen and puts the scenery saved under the figures back. All of that
still runs. The hooks note each figure and each piece of front scenery; at the copy the saved scenery is written back first
(the game writes the same bytes again), the copy shows the room alone, and the noted figures become 4-bit sprites. Their
patterns are made here, once, from the game's own graphics and masks (figure_pixels): the lines stay black and thin, the
body the mask covers gets one fixed colour a figure type (TYPES), gaps stay see-through, and the surround the mask clears
becomes a 1-pixel outline (up, down, left, right) in one colour. The copy runs at 28 MHz and pays for the hooks' time.
"""
import collections
import json
import os

from . import enginekit, figoutline, hwaddr, runchecks, scenerypaint, sitetable

ENGINE = 'dustin'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x3920                # not-address: free bytes of the 48K ROM above 0x3900-0x391F, which the game reads (0x9A28)
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PBANKS = (13, 14)               # the figures' patterns: pages 26-29, at slot 1 while a pass's sprites are made
NR_MMU1 = hwaddr.NR_MMU0 + 1
REV, FIGS, OBJS, FTAB, FTAB_END = 0x1200, 0x1300, 0x1380, 0x1400, 0x1E00    # not-address: state page offsets
V_N, V_NO, V_PREV, V_DROP, V_DEBT = 0x1E04, 0x1E05, 0x1E07, 0x1E09, 0x1E44    # not-address: state page offsets
PAGE_LEN = 0x1E60               # not-address: size of the state page's used part (the hooks' stack is above it)
XOFF, YOFF = 32, 56             # sprite coordinates of the back buffer's first pixel (screen line 24)
BUF_ROWS, MAXSPR, MAXFIG = 128, 64, 16
SPECTRUM = [0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF]
#   RRRGGGBB, sprite palette indices 1-15: the Spectrum colours (bit 3 bright, 8 = black)

# ---- the colours: one fixed colour a figure type, by graphic number, and one outline colour (owner, 2026-12-22) ----
BLACK, CYAN, YELLOW, WHITE = 8, 5, 6, 7         # palette indices
OUTLINE = WHITE                                 # the 1-pixel outline of every figure: change it here
TYPES = {                                       # name: (graphic numbers, body colour)
    'dustin': (tuple(range(0, 8)) + (32, 33, 34), WHITE),
    'guard': (tuple(range(11, 19)) + (38,), CYAN),
    'other': ((8, 9, 10) + tuple(range(19, 32)) + (35, 36, 37, 40), YELLOW),
    'shot': ((39,), BLACK),
}
TYPE_OF = {n: t for t, (ns, c) in TYPES.items() for n in ns}
NGFX = 41                                       # graphics in the table

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'dustin_colours.json')     # a painting read back; none yet: the fixed colours
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/dustin_colours.json', 'clear': False,
            'note': 'Dustin colour map (docs/COLOURS.md): key = graphics byte (hex address, check = its value), bit = pixel; a '
                    'painted pixel of a figure (line or body) takes the Spectrum colour given, the rest keep the figure type\'s.'}
scenery_map = scenerypaint.ula_map

FIG, OBJ, PLAY, FIRST, MESSAGE = (S('local.figure.call'), S('local.object.call'), S('local.copy.play'), S('local.copy.first'),
                                  S('local.copy.message'))
ROOM, FADE = S('local.room.call'), S('local.fade.jump')
BUF, SAVEP, NUMBER, GFX, SIZES, OBJTAB = (S('buffer.base'), S('local.save.ptr'), S('local.figure.number'), S('gfx.table'),
                                          S('local.size.list'), S('local.object.table'))
COMPOSER, PLOTTER, FADE_IN = S('local.composer'), S('plotter.entry'), S('local.fade.entry')
SITES = {       # addr: (hook symbol, kind, opcode)
    FIG: ('e_fig', 'figure', 0xCD), OBJ: ('e_obj', 'scenery', 0xC3), PLAY: ('e_copy', 'copy', 0xCD),
    FIRST: ('e_copy', 'copy', 0xCD), MESSAGE: ('e_copy', 'copy', 0xCD), ROOM: ('e_room', 'room', 0xCD), FADE: ('e_fade', 'fade', 0xC3),
}
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
CMP = [i for i in range(24) if i not in (14, 15)] + [26, 27]    # every register but I and R (nothing in the game reads R), T and MEMPTR


def load_profile():
    return enginekit.load_profile(ENGINE)


def is_dustin(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the figures: the game's graphics and masks -> pixels -> sprite tiles
# ---------------------------------------------------------------------------------------------

def _w(peek, a):
    return peek(a) | peek(a + 1) << 8


def size_of(peek, n):
    """(columns, rows) of graphic n in cells."""
    a = SIZES
    while peek(a):
        if peek(a) == n:
            return peek(a + 1), peek(a + 2)
        a += 5
    return 3, 5


def raw(peek, n):
    """(columns, rows, ink pixels {(x, y): (graphics byte address, bit)}, mask pixels) of graphic n, as stored."""
    c, r = size_of(peek, n)
    g, k = _w(peek, GFX + 4 * n), _w(peek, GFX + 4 * n + 2)
    ink, mask = {}, {}
    for y in range(8 * r):
        for x in range(8 * c):
            i, b = y * c + x // 8, 7 - x % 8
            if peek(g + i) >> b & 1:
                ink[x, y] = (g + i, x % 8)
            if not peek(k + i) >> b & 1:
                mask[x, y] = (g + i, x % 8)
    return c, r, ink, mask


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    d = json.load(open(p))
    return d.get('map', d) if isinstance(d, dict) else {}


def figure_pixels(peek, n, cmap=None, outline=True):
    """{(x, y): palette index} of graphic n: ink black, the body its type's colour, the outline OUTLINE; the outline can lie one
    pixel outside the graphic's box. A shape of ink alone (the shot) has no body pixel."""
    c, r, ink, mask = raw(peek, n)
    body, ring = figoutline.trim(ink, mask)
    col = TYPES[TYPE_OF[n]][1]
    out = {p: OUTLINE for p in ring} if outline else {}
    for p in body:
        v = BLACK if p in ink else col
        a, bit = ink.get(p) or mask.get(p)
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][bit]:
            v = e[2][bit]
        out[p] = v
    return out


def tiles(pix):
    """Pixels -> [(dx, dy, 128 pattern bytes)]: strips of 16 lines from the top, 16-pixel tiles from each strip's left pixel."""
    out = []
    left = dict(pix)
    while left:
        y0 = min(y for x, y in left)
        strip = {p: v for p, v in left.items() if p[1] < y0 + 16}
        for p in strip:
            del left[p]
        while strip:
            x0 = min(x for x, y in strip)
            t = bytearray(128)
            for (x, y), v in list(strip.items()):
                if x < x0 + 16:
                    i = (y - y0) * 8 + (x - x0) // 2
                    t[i] |= v << (0 if (x - x0) & 1 else 4)
                    del strip[x, y]
            out.append((x0, y0, bytes(t)))
    return out


def make_tables(peek, cmap=None, outline=True):
    """-> (the figure table for the state page, the two pattern banks)."""
    ptr, body = bytearray(128), bytearray()
    pats, index = [], {}
    for n in range(NGFX):
        w = 8 * size_of(peek, n)[0]
        ts = tiles(figure_pixels(peek, n, cmap, outline))
        a = FTAB + 128 + len(body)
        ptr[2 * n:2 * n + 2] = a.to_bytes(2, 'little')
        body.append(len(ts))
        for dx, dy, t in ts:
            i = index.setdefault(t, len(index))
            if i == len(pats):
                pats.append(t)
            page, at = PBANKS[0] * 2 + i // 64, PAGE + i % 64 * 128
            body += bytes([dx & 255, (w - 16 - dx) & 255, dy & 255, page]) + at.to_bytes(2, 'little')
    if FTAB + 128 + len(body) > FTAB_END or len(pats) > 64 * 2 * len(PBANKS):
        raise ValueError('figure tables too long: %d bytes, %d patterns' % (len(body), len(pats)))
    b = b''.join(pats)
    b += bytes(len(PBANKS) * hwaddr.BANK_SIZE - len(b))
    return bytes(ptr + body), {k: b[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE] for i, k in enumerate(PBANKS)}


def colour_identity(peek):
    import hashlib
    h = hashlib.md5()
    for n in range(NGFX):
        c, r, ink, mask = raw(peek, n)
        h.update(repr((c, r, sorted(ink), sorted(mask))).encode())
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'dustin-gfx-1: %04X graphics byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Dustin figures -> hardware sprites (alt ROM + state page; the game draws and saves as before)'

    def __init__(self, prof=None, colours=None, outline=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline = outline
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code = bytes.fromhex(h['rom'])
        self.page_code = bytes.fromhex(h['page'])
        self.stub_extra = bytes.fromhex(h['setup'])
        self.setup_call = SETUP_ORG
        self.uses_printer_buffer = True
        self.keep_printer_buffer = True         # the game's variables live there
        self.tail_addr = None
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[PAGE:RAM])
        altpage[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, kind, op) in SITES.items()]
        self.extra_banks = {}
        self.pattern_banks = {}
        self.hook_page_data = b''

    def prepare(self, peek):
        """The state page and the pattern banks from the game's graphics."""
        page = bytearray(PAGE_LEN)
        if len(self.page_code) > 0x1000:        # not-address: the first table's offset
            raise ValueError('state page code reaches the tables')
        page[:len(self.page_code)] = self.page_code
        page[REV:REV + 256] = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))
        tab, self.pattern_banks = make_tables(peek, self.cmap, self.outline)
        page[FTAB:FTAB + len(tab)] = tab
        self.hook_page_data = bytes(page)
        self.extra_banks = {12: self.page + bytes(PAGE)}
        self.extra_banks.update(self.pattern_banks)
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Dustin patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])

        class View:             # the converter's snapshot has no machine field: the table reads this 48K view
            machine = '48K'
            memory = bytes(RAM) + bytes(ram)
        bad = T.check(View)
        if bad:
            raise ValueError('not the Dustin dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        self.prepare(View.memory.__getitem__)
        for a, old, new in self.sites:
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern banks and the state page's figure table. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have = banks(nex)
    peek = nex_peek(nex)
    p = Patch(colours=cmap)
    for a, old, new in p.sites:
        if bytes(peek(a + k) for k in range(3)) != new:
            raise ValueError('patch site 0x%04X does not hold this build\'s hook' % a)
    p.prepare(peek)
    if have.get(12) != p.extra_banks[12]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    b, off = STATE // 2, (STATE & 1) * PAGE
    page = bytearray(have[b])
    n = FTAB_END - FTAB
    page[off + FTAB:off + FTAB + n] = p.hook_page_data[FTAB:FTAB_END]
    new = dict(p.pattern_banks)
    new[b] = bytes(page)
    out, changed = splice(nex, new)
    return out, {'banks changed': changed}


def _convert(z80, path, patch, say, label):
    import hashlib
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    span = (conv[1], conv[1] + len(conv[2]))
    bad = check(path, z80, patch, span) + check(path, z80, patch, span, nexload=True)
    say('%s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    ok = _convert(z80, os.path.join(out, name + '.nex'), None, say, 'Plain     ')
    patch = Patch()
    ok = _convert(z80, os.path.join(out, name + '_sprites.nex'), patch, say, 'Sprites   ') and ok
    ok = _convert(z80, os.path.join(out, name + '_nooutline.nex'), Patch(outline=False), say, 'No outline') and ok
    return ok, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM; state page at slot 0, patterns at slot 1 inside the hooks)
# ---------------------------------------------------------------------------------------------

class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped."""

    def __init__(self, get, psite=None, fill=None):
        self.get, self.ov, self.romw, self.psite, self.fill = get, {}, 0, psite or {}, fill or {}

    def __getitem__(self, a):
        for d in (self.ov, self.psite, self.fill):
            v = d.get(a)
            if v is not None:
                return v
        return self.get(a)

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    def __init__(self, get, m):
        _Ov.__init__(self, get, m.psite)
        self.m = m

    def __getitem__(self, a):
        if a < RAM:
            m = self.m
            if a < PAGE:
                return m.state[a] if m.nm.nr.get(hwaddr.NR_MMU0) == STATE else m.alt[a]
            pg = m.nm.nr.get(NR_MMU1, 0xFF)
            return m.alt[a] if pg == 0xFF else m.pats[(pg - PBANKS[0] * 2) * PAGE + a - PAGE]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE and self.m.nm.nr.get(hwaddr.NR_MMU0) == STATE:
            self.m.state[a] = v
        else:
            _Ov.__setitem__(self, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _run(sim, stop, sp=None, limit=900000):
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n = 0
    while R[24] != stop or (sp is not None and R[12] != sp):
        ops[mem[R[24]]]()
        n += 1
        if n > limit:
            return False
    return True


def _rw():
    from .sk import _rw_simulator
    return _rw_simulator()


STUB_SP = 0xFFF0                # not-address: the stack of the verifier's own machine for the setup run


class Machine:
    """The patched Next beside the original: its registers and sprites (nm), state page, patterns, alt ROM."""

    def __init__(self, patch):
        from .build import rom48
        from .hooklib import NextModel
        from skoolkit.simulator import Simulator
        self.patch = patch
        self.alt = bytearray(rom48())
        self.alt[PAGE:RAM] = patch.page
        self.pats = b''.join(patch.pattern_banks[k] for k in PBANKS)
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}
        self.state = bytearray(PAGE)
        self.state[:PAGE_LEN] = patch.hook_page_data
        mem = bytearray(65536)
        mem[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        nm = self.nm = NextModel(Simulator(mem, {}), speed=0)
        nm.nr[hwaddr.NR_MMU0] = nm.nr[NR_MMU1] = 0xFF
        sim = Simulator(mem, {'SP': STUB_SP, 'PC': SETUP_ORG})
        self.bind(sim)
        mem[STUB_SP], mem[STUB_SP + 1] = 0xFE, 0xFF
        if not _run(sim, STUB_SP + 0xE, None, 200000):     # not-address: the return word above
            raise ValueError('setup does not return')
        nm.set_speed(0)

    def bind(self, sim):
        from .z80n import install
        from skoolkit.simutils import T as TREG
        nm = self.nm
        nm.real = nm.now()
        nm.sim, nm.R = sim, sim.registers
        nm.t_last = sim.registers[TREG]
        install(sim, nm.nextreg)
        sim.set_tracer(nm)

    def sprites(self):
        """{(buffer x, y): palette index} the visible sprites show; a higher number in front (NR 0x15 bit 6 = 0)."""
        out = {}
        nm = self.nm
        for a in nm.attrs if nm.nr.get(0x15, 0) & 0x41 == 1 else ():
            if a[3] & 0x80:
                x, y = a[0] + (a[2] & 1) * 256 - XOFF, a[1] - YOFF
                base = ((a[3] & 63) * 2 + (a[4] >> 6 & 1)) * 128
                for j in range(16):
                    for k in range(16):
                        v = nm.pattern[base + j * 8 + k // 2]
                        v = v >> 4 if k % 2 == 0 else v & 15
                        if v:
                            out[x + (15 - k if a[2] & 8 else k), y + j] = v
        return out

    def shown(self):
        return sum(1 for a in self.nm.attrs if a[3] & 0x80)


# ---------------------------------------------------------------------------------------------
# truth: what the original draws, from two runs over an empty and a full buffer
# ---------------------------------------------------------------------------------------------

_TRUTH = {}


def truth(get, R, pc, key):
    """({(x, y)} pixels set, {(x, y)} pixels cleared) by the original's routine at pc, wherever the buffer was 0 and 1. key: what
    the drawing depends on (the routine reads nothing else of the live game: the graphics are never written)."""
    if key in _TRUTH:
        return _TRUTH[key]
    from .simpool import machine
    if pc == OBJ:
        stop, sp = _w(get, R[12]), (R[12] + 2) & 0xFFFF
    else:
        stop, sp = pc + 3, R[12]
    got = []
    for fillv in (0x00, 0xFF):
        o = _Ov(get, None, {a: fillv for a in range(BUF, BUF + 32 * BUF_ROWS)})
        s = machine(_rw(), o, list(R), 't%d' % fillv)
        s.set_tracer(_NoPorts())
        if not _run(s, stop, sp):
            return None
        pts = set()
        for a, v in o.ov.items():
            if BUF <= a < BUF + 32 * BUF_ROWS and v != fillv:
                d = v ^ fillv
                i = a - BUF
                pts |= {(i % 32 * 8 + b, i // 32) for b in range(8) if d >> (7 - b) & 1}
        got.append(pts)
    _TRUTH[key] = tuple(got)
    return _TRUTH[key]


class Canvas:
    """The sprites this pass should show, kept apart from the hooks: figures laid in draw order, front scenery taken out."""

    def __init__(self, patch, peek):
        self.pix = {}
        self.fig = {}
        self.patch, self.peek = patch, peek
        self.clear()

    def clear(self):
        self.px = {}            # what the sprites show
        self.owned = {}         # what the original's figures show: 1 ink, 0 cleared, else absent
        self.added = set()      # outline pixels the original has none of (its mask ends there): in front of what is behind
        self.trimmed = set()    # cleared by the front figure's mask, left out by the 1-pixel outline: what is behind shows
        self.n = 0

    def pixels(self, num):
        """Graphic (bit 6 mirrored) -> (box width, {(x, y): palette index})."""
        if num not in self.pix:
            n = num & 63
            w = 8 * size_of(self.peek, n)[0]
            p = figure_pixels(self.peek, n, self.patch.cmap, self.patch.outline)
            if num & 0x40:
                p = {(w - 1 - x, y): v for (x, y), v in p.items()}
            self.pix[num] = p
        return self.pix[num]

    def figure(self, num, x, y, t):
        x &= 0xFE
        mine = {(x + i, y + j): v for (i, j), v in self.pixels(num).items()}
        self.px.update(mine)
        if t:
            self.added -= t[0] | t[1]
            self.trimmed = (self.trimmed - set(mine)) | ((t[0] | t[1]) - set(mine))
            self.added |= {p for p, v in mine.items() if v == OUTLINE and p not in t[0] and p not in t[1]}
            self.owned.update({p: 0 for p in t[1]})
            self.owned.update({p: 1 for p in t[0]})
        self.n += 1

    def scenery(self, t):
        for p in t[0] | t[1]:
            self.px.pop(p, None)
            self.owned.pop(p, None)
            self.added.discard(p)
            self.trimmed.discard(p)


# ---------------------------------------------------------------------------------------------
# the differential check at each hook site
# ---------------------------------------------------------------------------------------------

def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def save_list(get):
    """The save-under entries, newest first: [(x, y, columns, rows, data address)]."""
    a, out = _w(get, SAVEP), []
    while _w(get, a + 4) and len(out) < 40:
        out.append((get(a + 2), get(a + 3), get(a), get(a + 1), _w(get, a + 4)))
        a += 6
    return out


def clean_buffer(get):
    """The back buffer with every saved piece of scenery put back."""
    b = bytearray(get(BUF + i) for i in range(32 * BUF_ROWS))
    for x, y, c, r, a in save_list(get):
        w = c + (1 if x & 7 else 0)
        for j in range(8 * r):
            i = (y + j) * 32 + x // 8
            for k in range(w):
                if i + k < len(b):
                    b[i + k] = get(a)
                a += 1
    return b


def _line_addr(get, y):
    return _w(get, S('local.line.table') + 2 * y)


def event(m, pc, get, R, c, canvas=None):
    """-> failures. The patched machine m carries on (the build's own state). canvas None: no history, only the hook."""
    from .simpool import machine
    kind = SITES[pc][1]
    fl = []
    if kind == 'fade':
        stop, sp = FADE_IN, R[12]
    elif kind == 'scenery':
        stop, sp = _w(get, R[12]), (R[12] + 2) & 0xFFFF
    else:
        stop, sp = pc + 3, R[12]
    o = _Ov(get)
    so = machine(_rw(), o, list(R), 'o')
    so.set_tracer(_NoPorts())
    if not _run(so, stop, sp):
        return ['original did not reach the return']
    p = _OvP(get, m)
    sp_ = machine(_rw(), p, list(R), 'p')
    m.bind(sp_)
    nm = m.nm
    speed = nm.nr.get(7, 0)
    nm.events = []
    up0 = nm.c['upload into a shown pattern!']
    drop0 = m.state[V_DROP]
    t0 = nm.now()
    try:
        if not _run(sp_, stop, sp):
            return ['hook did not reach the return']
    except Exception as x:      # noqa: BLE001 - a crash is a finding
        return ['hook crashed: %s' % str(x)[:80]]
    c['events ' + kind] += 1
    c['T original ' + kind] += so.registers[25] - R[25]
    c['T patched ' + kind] += int(nm.now() - t0)
    for i in CMP:
        if so.registers[i] != sp_.registers[i]:
            fl.append('register %d at %s: original %02X, patched %02X' % (i, SITES[pc][0], so.registers[i], sp_.registers[i]))
    if p.romw != o.romw:
        fl.append('writes below the RAM: original %d, patched %d' % (o.romw, p.romw))
    if nm.nr.get(7, 0) & 3 != speed & 3:
        fl.append('speed not restored: %d -> %d' % (speed, nm.nr.get(7, 0)))
    if nm.nr.get(hwaddr.NR_MMU0) != 0xFF or nm.nr.get(NR_MMU1) != 0xFF:
        fl.append('slot 0 or 1 not given back')
    if nm.c['upload into a shown pattern!'] != up0:
        fl.append('pattern uploaded while shown')
    if m.state[V_DROP] != drop0:
        fl.append('left out: %d' % (m.state[V_DROP] - drop0 & 255))
    top = sp_.registers[12]
    screen = {}
    for ad in set(o.ov) | set(p.ov):
        if _dead(ad, top):
            continue
        vo, vp = o[ad], p[ad]
        if kind == 'copy' and (BUF <= ad < BUF + 32 * BUF_ROWS):
            continue                    # the scenery written back early: checked below, whole
        if kind == 'copy' and hwaddr.SCREEN <= ad <= hwaddr.SCREEN_END:
            screen[ad] = (vo, vp)
        elif vo != vp:
            fl.append('memory %04X: original %02X, patched %02X' % (ad, vo, vp))
            break
    if kind == 'copy':
        fl += _copy_check(m, get, p, screen, c, canvas)
    elif kind in ('room', 'fade'):
        if m.shown():
            fl.append('%s: %d sprites left visible' % (kind, m.shown()))
        c['%ss checked' % kind] += 1
    return fl


def _copy_check(m, get, p, screen, c, canvas):
    fl = []
    clean = clean_buffer(get)
    for i, v in enumerate(clean):
        if p[BUF + i] != v:
            fl.append('buffer %04X: %02X, the saved scenery %02X' % (BUF + i, p[BUF + i], v))
            break
    rows = [_line_addr(get, y) for y in range(BUF_ROWS)]
    for y, a in enumerate(rows):
        if any(p[a + i] != clean[y * 32 + i] for i in range(32)):
            fl.append('screen line %d is not the clean room' % y)
            break
    got = m.sprites()
    c['copies checked'] += 1
    c['max sprites shown'] = max(c['max sprites shown'], m.shown())
    if canvas is None:
        return fl
    if got != canvas.px:
        a, b = set(got.items()), set(canvas.px.items())
        fl.append('sprite pixels differ: %d shown, %d expected; first extra %s missing %s' % (
            len(got), len(canvas.px), sorted(a - b)[:3], sorted(b - a)[:3]))
    c['sprite pixels compared'] += len(canvas.px)
    # the picture: the original's screen against the room with the sprites over it, pixel by pixel
    bad = 0
    for x, y in set(got) | set(canvas.owned):
        if not (0 <= x < 256 and 0 <= y < BUF_ROWS):
            continue
        b = 7 - x % 8
        orig = get(BUF + y * 32 + x // 8) >> b & 1
        room = clean[y * 32 + x // 8] >> b & 1
        v, own = got.get((x, y)), canvas.owned.get((x, y))
        if v is None:                   # the original's mask cleared or drew here, no sprite pixel: must look the same or be trimmed
            c['pixels of the mask outside body and outline'] += 1
            if own == 1:
                bad += 1
        elif (x, y) in canvas.trimmed:
            c['pixels of a back figure in the trimmed surround'] += 1
        elif (x, y) in canvas.added:
            c['outline pixels outside the mask'] += 1
            if v != OUTLINE:
                bad += 1
        elif own is None:
            bad += 1
        elif (v == BLACK) != (own == 1) and not m.patch.cmap:
            bad += 1
        c['picture pixels compared'] += 1
        if v is None and orig != room:
            c['pixels where the original blanks the room and the build does not'] += 1
    if bad:
        fl.append('picture: %d pixels of a line or body differ from the original' % bad)
    # colour cells: the build writes none
    for x, y in {(x // 8, y // 8) for x, y in canvas.px if 0 <= x < 256 and 0 <= y < BUF_ROWS}:
        ad = hwaddr.ATTR + 32 * (y + (YOFF - 32) // 8) + x
        c['visible colour cells checked'] += 1
        if p[ad] != get(ad):
            c['visible colour cells holding a figure colour'] += 1
            fl.append('colour cell %04X changed' % ad)
    return fl


def replay(patch_or_machine, canvas, pc, get, R, c):
    """One site of a replay: the canvas first (what the original draws), then the hook."""
    m = patch_or_machine
    kind = SITES[pc][1]
    fl = []
    if kind == 'figure':
        num = get(NUMBER)
        key = ('f', num, R[5] & 0xFE, R[4])
        t = truth(get, R, pc, key)
        if t is None:
            return ['the original plotter did not return']
        fl += figure_check(canvas, num, R[5], R[4], t, c)
        canvas.figure(num, R[5], R[4], t)
        c['graphic %02d' % (num & 63)] += 1
    elif kind == 'scenery':
        t = truth(get, R, pc, ('o', R[0], R[5] & 0xFE, R[4]))
        if t is None:
            return ['the original scenery drawing did not return']
        canvas.scenery(t)
    elif kind in ('room', 'fade'):
        canvas.clear()
    fl += event(m, pc, get, R, c, canvas)
    if kind == 'copy':
        c['figures in one copy, most'] = max(c['figures in one copy, most'], canvas.n)
        canvas.clear()
    return fl


def figure_check(canvas, num, x, y, t, c):
    """The figure's lines and body against what the original's plotter sets and clears. Every pixel it sets is black in the
    sprite, every black or body pixel is one it sets or clears (ink the mask leaves out of its cleared area is XORed there)."""
    pix = {((x & 0xFE) + i, y + j): v for (i, j), v in canvas.pixels(num).items()}
    inside = lambda q: 0 <= q[0] < 256 and 0 <= q[1] < BUF_ROWS     # noqa: E731
    c['figures checked'] += 1
    c['figure pixels compared'] += len(pix)
    if canvas.patch.cmap:
        return []
    ink, cleared = t
    black = {q for q, v in pix.items() if v == BLACK and inside(q)}
    body = {q for q, v in pix.items() if v != BLACK and inside(q)}
    lost = ink - black
    extra = black - ink - cleared
    over = body & ink
    if lost or over or extra:
        return ['figure %d: %d drawn pixels lost, %d covered, %d black pixels the original never touches' % (
            num, len(lost), len(over), len(extra))]
    return []


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the RZX (the original); at every site the original and the patched code from the same state.
    -> (Counter, examples, states)."""
    from . import rzx
    c = collections.Counter()
    ex = collections.defaultdict(list)
    states = collections.defaultdict(list)
    st = {'frame': 0, 'm': None, 'canvas': None, 'pass': 0}

    def fail(k, info=()):
        c[k + '!'] += 1
        if len(ex[k]) < 5:
            ex[k].append((st['frame'],) + tuple(info))

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'], c)

    def on_pc(pc, sim):
        get = sim.memory.__getitem__
        R = list(sim.registers)
        if st['m'] is None:
            if not patch.hook_page_data:
                patch.prepare(get)
            st['m'], st['canvas'] = Machine(patch), Canvas(patch, bytes(sim.memory[0:65536]).__getitem__)
        if collect and len(states[pc]) < collect:
            states[pc].append((list(R), bytes(sim.memory[0:65536])))
        for f in replay(st['m'], st['canvas'], pc, get, R, c):
            fail(f.split(':')[0][:60], (pc, f[:200]))

    n, err = rzx.trace(rzx_path, set(SITES), on_pc, stop=stop, on_frame_end=on_frame_end)
    c['frames'] = n
    if err:
        fail('replay desynchronised', (err[:80],))
    return c, ex, states


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def _draw_state(R, mem, num, x, y):
    """A captured state at the plotter's CALL, set up to draw another graphic: registers as the game's own code sets them."""
    mem = bytearray(mem)
    get = mem.__getitem__
    n = num & 63
    cols, rows = size_of(get, n)
    g, k = _w(get, GFX + 4 * n), _w(get, GFX + 4 * n + 2)
    R = list(R)
    if num & 0x40:              # the game's mirrored copies, made where it makes them
        rev = lambda v: int('{:08b}'.format(v)[::-1], 2)        # noqa: E731
        for src, dst in ((g, T.site('local.mirror.graphic')), (k, T.site('local.mirror.mask'))):
            for r in range(8 * rows):
                for i in range(cols):
                    mem[dst + r * cols + i] = rev(mem[src + r * cols + cols - 1 - i])
        g, k = T.site('local.mirror.graphic'), T.site('local.mirror.mask')
    mem[NUMBER] = num
    R[2], R[3], R[4], R[5] = rows, cols, y, x
    R[8], R[9], R[10], R[11] = g >> 8, g & 255, k >> 8, k & 255
    return R, bytes(mem)


def _object_state(R, mem, num, x, y):
    R = list(R)
    R[0], R[4], R[5] = num, y, x
    return R, mem


def unit_tests(patch, states):
    """What the recording does not reach: every graphic both ways round, random crowds with scenery in front, all four speeds,
    the hides with every sprite shown."""
    import random
    u = collections.Counter()
    ok = lambda name, fl: u.update({'%s %s' % (name, 'ok' if not fl else 'FAIL!'): 1}) or (fl and u.setdefault('why ' + str(fl[0])[:150], 1))     # noqa: E731
    figs, copies = states.get(FIG, []), states.get(PLAY, [])
    if not figs or not copies:
        return u
    R0, mem0 = figs[0]
    RC, memc = copies[0]
    canvas = Canvas(patch, bytes(mem0).__getitem__)
    c = collections.Counter()
    for num in [n | b for n in range(NGFX) for b in (0, 0x40)]:
        R, mem = _draw_state(R0, mem0, num, 90, 40)
        t = truth(mem.__getitem__, R, FIG, ('f', num, 90, 40))
        ok('every graphic against the original plotter', ['no return'] if t is None else figure_check(canvas, num, 90, 40, t, c))
    rnd = random.Random(1987)
    # an empty save list: the clean buffer is the live one, so the sprite layer is judged alone
    empty = bytearray(memc)
    a = _w(empty.__getitem__, SAVEP)
    empty[a:a + 6] = bytes(6)
    empty = bytes(empty)
    objs = states.get(OBJ, [])
    for k in range(24):
        m = Machine(patch)
        m.nm.set_speed(k % 4)
        canvas.clear()
        fl = []
        c = collections.Counter()
        placed = [(rnd.randrange(8, 200), rnd.randrange(0, 84)) for _ in range(3)]
        for f in range(rnd.randrange(1, 8)):
            num = rnd.randrange(NGFX) | rnd.choice((0, 0x40))
            x, y = rnd.randrange(8, 200), rnd.randrange(2, 84)
            R, mem = _draw_state(R0, mem0, num, x, y)
            canvas.figure(num, x, y, None)
            fl += event(m, FIG, mem.__getitem__, R, c)
            for q in range(rnd.randrange(3)):
                b, (ox, oy) = rnd.randrange(1, 15) | rnd.choice((0, 0x80)), rnd.choice(placed)
                ox, oy = (ox, oy) if k % 2 else (max(0, x + rnd.randrange(-20, 20)), max(0, min(60, y + rnd.randrange(-16, 30))))
                w, h = empty[OBJTAB + 6 * ((b & 127) - 1) + 4], empty[OBJTAB + 6 * ((b & 127) - 1) + 5]
                if ox + 8 * w > 255 or oy + 8 * h > BUF_ROWS:
                    continue
                Rb, memb = _object_state(*(objs[0] if objs else (R0, mem0)), b, ox, oy)
                if not objs:
                    u['scenery case without a captured call'] += 1
                t = truth(memb.__getitem__, Rb, OBJ, ('o', b, ox & 0xFE, oy)) if objs else None
                if t:
                    canvas.scenery(t)
                    fl += event(m, OBJ, memb.__getitem__, Rb, c)
                    u['scenery drawn over a crowd'] += 1
        canvas.owned = {}
        fl += event(m, PLAY, empty.__getitem__, list(RC), c, None)
        got = m.sprites()
        if got != canvas.px:
            fl.append('crowd %d: %d pixels shown, %d expected, first %s' % (k, len(got), len(canvas.px), sorted(set(got.items()) ^ set(canvas.px.items()))[:3]))
        ok('random crowd, speed %d' % (k % 4), fl)
    for pc in (ROOM, FADE, FIRST, MESSAGE):
        for R, mem in states.get(pc, [])[:2]:
            m = Machine(patch)
            for s in range(MAXSPR):
                m.nm.attrs[s] = [40, 90, 0, 0xC0, 0x80]
            m.nm._shown = None
            m.state[V_PREV] = MAXSPR
            fl = event(m, pc, mem.__getitem__, list(R), collections.Counter())
            ok('%s with every sprite shown' % SITES[pc][0], fl or (['%d left' % m.shown()] if m.shown() else []))
    return u


NEGATIVES = {   # name: (block, symbol, bytes)
    'figures not noted': ('rom', 'neg_fig', b'\x00\x00\x00'),
    'scenery not put back before the copy': ('rom', 'neg_pre', b'\x00\x00\x00'),
    'sprites not shown after the copy': ('rom', 'neg_post', b'\x00\x00\x00'),
    'a new room leaves the sprites': ('rom', 'neg_room', b'\x00\x00\x00'),
    'front scenery never cut out': ('page', 'h_cuts.neg_cut', b'\x18'),
    'outline drawn thick': None,
}


def _broken(patch, what):
    import copy
    if NEGATIVES[what] is None:
        q = Patch(prof=patch.prof, colours=patch.cmap, outline=patch.outline)
        base = q.prepare

        def prepare(peek):
            base(peek)
            t = bytearray(q.pattern_banks[PBANKS[0]])
            t[:128] = bytes(v or OUTLINE * 0x11 for v in t[:128])
            q.pattern_banks[PBANKS[0]] = bytes(t)
            return q
        q.prepare = prepare
        return q
    block, sym, new = NEGATIVES[what]
    prof = copy.deepcopy(patch.prof)
    h = prof['hooks']
    b = bytearray(bytes.fromhex(h[block]))
    o = int(h['syms'][sym], 16) - (ROM_ORG if block == 'rom' else 0)
    b[o:o + len(new)] = new
    h[block] = b.hex().upper()
    return Patch(prof=prof, colours=patch.cmap, outline=patch.outline)


def negative_patches(patch):
    return [(n, _broken(patch, n)) for n in NEGATIVES]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def seek_states(rzx_path, pcs, n=2):
    """States at the first n calls of each pc over the whole recording (no checks: the original only)."""
    from . import rzx
    states = collections.defaultdict(list)

    def on_pc(pc, sim):
        if len(states[pc]) < n:
            states[pc].append((list(sim.registers), bytes(sim.memory[0:65536])))

    rzx.trace(rzx_path, set(pcs), on_pc)
    return states


def _verify_rec(patch, r, quick, say, first):
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['figures checked'] or not c['copies checked']:
        fails['no figure or copy reached: nothing verified'] = 1
    missing = [pc for pc in SITES if not states.get(pc)]
    if missing:
        more = seek_states(r, missing)
        for pc in missing:
            states[pc] = more.get(pc, [])
        say('Seek      : not reached in the window, taken from the whole recording for the unit cases: %s' % ', '.join(
            '%04X (%d)' % (pc, len(states[pc])) for pc in missing))
    u = unit_tests(patch, states)
    why = [k[4:] for k in u if k.startswith('why ')]
    u = {k: v for k, v in u.items() if not k.startswith('why ')}
    fails.update({k: v for k, v in u.items() if k.endswith('FAIL!')})
    if first:
        from . import visiblecheck
        visiblecheck.report(runchecks.RUN, 'the screen attribute byte of every cell under a sprite pixel after each copy, build '
                            'against original', c['visible colour cells checked'], c['visible colour cells holding a figure colour'], 0,
                            'figures paint no colour cells in the original: the plotter writes the back buffer only and the cells '
                            'are set once a room, so a figure shows in the colours of the room\'s cells')
        outcome = {}
        for nname, q in negative_patches(patch):
            cq = verify(q, r, stop=min(quick or 1500, 1500))[0]
            uq = unit_tests(q, states)
            outcome[nname] = bool([k for k in cq if k.endswith('!')] or [k for k in uq if k.endswith('FAIL!')])
        clean = not fails
        runchecks.negatives(runchecks.RUN, outcome if clean else {k: None for k in outcome},
                            why='' if clean else 'the build itself fails its verify: the controls do not count')
        missed = [k for k, v in outcome.items() if not v]
        if missed:
            fails['negative controls not caught: %s' % ', '.join(missed)] = len(missed)
        say('Negative  : %d of %d caught' % (len(outcome) - len(missed), len(outcome)))
    say('Unit      : %s' % ', '.join('%s %d' % (k, v) for k, v in sorted(u.items())))
    for w in why[:5]:
        say('            %s' % w)
    say('Verify    : %s  %d frames, %d figures (%d pixels), %d front scenery, %d copies (%d sprite pixels, %d picture pixels), %d room '
        'and %d fade hides, max %d sprites, %d figures -> %s' % (
            os.path.basename(r), c['frames'], c['figures checked'], c['figure pixels compared'], c['events scenery'],
            c['copies checked'], c['sprite pixels compared'], c['picture pixels compared'], c['rooms checked'], c['fades checked'],
            c['max sprites shown'], c['figures in one copy, most'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for kind in ('figure', 'scenery', 'copy', 'room'):
        n = c['events ' + kind]
        if n:
            say('            T a call, %s: original %d, build %d' % (kind, c['T original ' + kind] // n, c['T patched ' + kind] // n))
    for k in sorted(c):
        if 'mask' in k or 'blanks' in k or k.startswith('visible'):
            say('            %s: %d' % (k, c[k]))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:220]))
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : dustin (figures noted at the one plotter call, shown as sprites after the copy of the clean room)')
    ok, patch = build(z80, out, name, say)
    outs = {'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': figoutline.toggle(name + '_nooutline.nex')}
    json.dump(outs, open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    for i, r in enumerate(list(a.rzx or [])):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
