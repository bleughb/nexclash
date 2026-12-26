"""Tir Na Nog (Gargoyle Games, 48K) - engine 'tir_na_nog': the player, the Sidhe and every object as hardware sprites.
Facts and design: games/tir_na_nog.md; hooks: asm/tir_na_nog_hooks.asm; the game's places: docs/sites/tir_na_nog.json (no
game address stands in this module).

The game composes a back buffer (34 bytes a line, 64 lines), copies it to the screen each pass, erases the figures from it
and draws them again. The build turns the four figure stores into NOP (the buffer keeps the scenery) and makes, from the
game's own picture table, 4-bit sprite patterns of every picture: its lines, its inside and a 1-pixel outline, each an entry of the
palette. The lines have the ink of the view and the other two its paper, as in the original (black on yellow in the open land).
A figure drawn is put on a list with its patterns in the half of the pattern memory that is not on show; the list
is shown just before each window copy, while the copy can stay ahead of the beam. The hardware mirror bit gives the other
facing.
"""
import collections
import hashlib
import json
import os

from . import enginekit, figoutline, hwaddr, joystick, runchecks, scenerypaint, seethrough, sitetable
from .hooklib import CMP_R as CMP   # noqa: F401  every register but T and MEMPTR, R too

ENGINE = 'tir_na_nog'
T = sitetable.load(ENGINE)
S = T.site
_HERE = os.path.dirname(os.path.abspath(__file__))

ROM_ORG = 0x386E                # not-address: free bytes of the 48K ROM, alt ROM image 1
ALT_PAGE = 24                   # not-address: the alt ROM image's source page (bank 12)
STATE = 21                      # not-address: z80tonex.STUB_PAGE_HI, mapped at slot 0 inside the hooks
PAGE = 0x2000                   # not-address: size of an 8K page
RAM = hwaddr.BANK_SIZE
SETUP_ORG = 0xD000              # not-address: the loader stub's setup origin
PBANKS = tuple(range(16, 24))   # the pictures' patterns, at slot 1 while a figure is sent
NR_MMU1 = hwaddr.NR_MMU0 + 1
FTAB, STAGE, PSITES = 0x0800, 0x1C00, 0x1D40    # not-address: state page offsets
V_DROP, V_N, V_SHOWN, V_HALF, V_SHALF, V_ERASE = 0x1E02, 0x1E03, 0x1E04, 0x1E05, 0x1E06, 0x1E07     # not-address: state page offsets
PAGE_LEN = 0x1E10               # not-address: the state page's used part
STRIDE, LINES, TOP = 34, 64, 64     # not-address: back buffer bytes a line, window lines, screen line of its line 0

# ---- the colours: three palette entries of every figure, in the view's own colours; the hook `ground` writes these three only ----
LINE, INSIDE, OUTLINE = 1, 2, 3
PAINT = [0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0xE0, 0x1C, 0xFC, 0xFF]    # RRRGGGBB, entries 4-15, for painting: no hook writes them
RGB = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)     # the Spectrum's colours, bright from 8
LAND_COLOURS = 0x30             # not-address: the open land's colour cells: black on yellow
KINDS = {'player': (1, 20), 'sidhe': (180, 186)}      # name: (first picture, last); every other picture: object
PARTS = {'body': LINE, 'inside': INSIDE, 'outline': OUTLINE}    # what a paint file's "figures" section changes
WINDOW_CELLS = hwaddr.ATTR + 8 * 32     # not-address: the window's colour cells: 8 rows
SKYLINES = range(207, 214)      # pictures as wide as the screen: land, drawn by another routine, never a figure
NPIC = 231                      # the table's places; the game's object list follows it
NPTR = 256                      # a picture number is a byte
# Paper that belongs to the body although the lines round it are open: (x0, y0, x1, y1); a row is filled from its first line
# pixel in the box to its last. The raised feet of 6, 13, 15, 17 and 185, the arm and hand of 13, the chest and arms of 19, the
# idol 178 and the robed figure 177.
SPANS = {6: [(17, 43, 24, 49)], 13: [(15, 43, 22, 49), (20, 23, 23, 25), (22, 26, 27, 29)], 15: [(0, 46, 6, 52)], 17: [(0, 48, 6, 54)],
         19: [(0, 8, 31, 18), (4, 19, 8, 28), (22, 19, 27, 28), (10, 19, 21, 25)], 185: [(17, 27, 24, 33)],
         177: [(0, 0, 15, 39)], 178: [(0, 0, 15, 31)]}
LAND = tuple(range(26, 31)) + (84, 198, 199)     # parts of the land drawn by XOR over it: the moving eyes and mouth of a drawn face,
#                                                 falling water, an eye in a wall: no sprites, the game draws them as before
NOTCHED = range(95, 101)        # the reaching hand: a one-pixel notch in its ragged edge is body
HOLLOW = (197,)                 # a frame round an opening: what it encloses shows the land

JOY = 'keys:right=X,left=Z,up=SHIFT,down=S,fire=2'     # the option: joystick 1 presses the game's keys (core 3.01.10 and later)

COLOURS = os.path.join(_HERE, '..', 'docs', 'profiles', 'tir_na_nog_colours.json')    # a painting read back; none yet
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': 'docs/profiles/tir_na_nog_colours.json', 'clear': False,
            'roles': dict(banks=PBANKS, body=LINE, inside=INSIDE, outline=OUTLINE),
            'note': 'Tir Na Nog colour map (docs/COLOURS.md): key = picture byte (hex address, check = its value), bit = pixel; a '
                    'painted pixel of a figure takes the palette entry given (4-15 for painting), the rest keep the view\'s colours. "figures": '
                    '{"*", kind or kind:picture: {"body", "inside", "outline": entry}}, outline 0: none.'}
scenery_map = scenerypaint.ula_map

GFX, DATA, BUF = S('gfx.table'), S('local.gfx.data'), S('buffer.base')
BUF_END = BUF + STRIDE * LINES
FRAME, MASKS, CLOAKOP = S('local.player.frame'), S('local.player.masktable'), S('local.player.cloakop')
PSAVE, OSAVE = (S('local.player.save'), S('local.player.save') + 240), (S('local.object.save'), BUF)      # not-address: 240 = 48 lines x 5 bytes
COPIER = S('copier.entry')
STORES = {S('plotter.write'): 0x77, S('local.object.store0'): 0x77, S('local.object.store1'): 0x12, S('local.object.store2'): 0x12}
SAVES, LOAD, ROM_SAVE, ROM_LOAD = (S('local.save.header'), S('local.save.body')), S('local.load.rom'), S('local.rom.save'), S('local.rom.load')
SITES = {                       # address: (hook, kind, opcode)
    S('local.player.draw'): ('e_player', 'player', 0xC3), S('local.object.draw'): ('e_object', 'object', 0xC3),
    S('local.copy.pass'): ('e_show', 'show', 0xCD), S('local.copy.newview'): ('e_view', 'show', 0xCD),
    S('local.sky.call'): ('e_new', 'new', 0xCD), S('local.fill.call'): ('e_fill', 'fill', 0xCD),
    S('local.menu.clear'): ('e_menu', 'menu', 0xC3),
    S('local.view.start'): ('e_ground', 'ground', 0xCD), S('local.flash.start'): ('e_flash', 'ground', 0xCD),
    SAVES[0]: ('e_save', 'tape', 0xCD), SAVES[1]: ('e_save', 'tape', 0xCD), LOAD: ('e_load', 'tape', 0xCD),
}
HOOKED = ('local.player.draw', 'local.object.draw', 'local.copy.pass', 'local.copy.newview', 'local.sky.call', 'local.fill.call',
          'local.menu.clear', 'local.view.start', 'local.flash.start', 'local.save.header', 'local.save.body', 'local.load.rom')
STOPS = {S('local.copy.pass'): S('local.copy.pass') + 3, S('local.copy.newview'): S('local.copy.newview') + 3, S('local.sky.call'): S('local.sky.entry'),
         S('local.view.start'): S('local.view.start') + 3, S('local.flash.start'): S('local.flash.start') + 3,
         S('local.fill.call'): S('local.fill.entry'), S('local.menu.clear'): S('local.menu.next')}    # where both meet; a plot: its return
NEWVIEW = S('local.copy.newview')
INTERIORS = tuple(a + k for a in SITES for k in (1, 2))
VISIBLE_METHOD = ('per figure drawn, the window colour cells its lines touch: a cell holds a figure colour when the build\'s back '
                  'buffer (copied to the ULA) changed under the figure; the original\'s figures take the view\'s one colour pair')


def view_rgb(cell):
    """The figures' three colours on a view with these colour cells: its ink, its paper, its paper."""
    bright = cell >> 3 & 8
    return [RGB[bright + (cell & 7)]] + 2 * [RGB[bright + (cell >> 3 & 7)]]


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    machine = '48K'

    def __init__(self, mem):
        self.memory = bytes(mem)


def is_tir_na_nog(snap):
    return T.accepts(snap)


# ---------------------------------------------------------------------------------------------
# the pictures: the game's table -> pixels -> sprite tiles
# ---------------------------------------------------------------------------------------------

def picture(peek, n):
    """(width, height, address, facing bit) of picture n, or None (the table's empty places)."""
    e = GFX + 4 * n
    h, w = peek(e + 2) & 127, peek(e + 3) & 127
    if not h or not w:
        return None
    return 8 * w, 8 * h, DATA + (peek(e) | peek(e + 1) << 8), peek(e + 3) >> 7


def ink(peek, n):
    """{(x, y): (picture byte address, bit)} of picture n."""
    w, h, a, _ = picture(peek, n)
    b = w // 8
    return {(8 * c + k, y): (a + y * b + c, k) for y in range(h) for c in range(b) for k in range(8) if peek(a + y * b + c) >> (7 - k) & 1}


def body(peek, n):
    """The opaque pixels: the lines and the paper they enclose; for the player only what his mask picture covers (the gaps
    between his arms and his sides are enclosed too); SPANS where the lines of a body part are open."""
    from . import figmask
    w, h, _, _ = picture(peek, n)
    line = set(ink(peek, n))
    out = set(line)
    if n not in HOLLOW:
        mask = set(ink(peek, peek(MASKS + n))) if kind_of(n) == 'player' else None
        for r in figmask._regions({(x, y) for x in range(w) for y in range(h)} - line - figmask._open(w, h, line)):
            if mask is None or 2 * len(r & mask) >= len(r):
                out |= r
    for x0, y0, x1, y1 in SPANS.get(n, ()):
        for y in range(y0, y1 + 1):
            xs = [x for x in range(x0, x1 + 1) if (x, y) in line]
            out |= {(x, y) for x in range(min(xs), max(xs) + 1)} if xs else set()
    if n in NOTCHED:
        out |= {(x, y) for x, y in figoutline.outline(out) if sum((x + i, y + j) in out for i, j in figoutline.NEAR4) >= 3}
    return out


def kind_of(n):
    return next((k for k, (a, b) in KINDS.items() if a <= n <= b), 'object')


def parts(cmap, n):
    """The palette entries of picture n's lines, inside and outline: the view's, or a paint file's "figures" section."""
    out = dict(PARTS)
    for k in ('*', kind_of(n), '%s:%d' % (kind_of(n), n)):
        for part, v in ((cmap or {}).get('figures') or {}).get(k, {}).items():
            if part not in PARTS or type(v) is not int or not (part != 'outline') <= v <= 15:
                raise ValueError('figures %s: %s %r' % (k, part, v))
            out[part] = v
    return out


def figure_pixels(peek, n, cmap=None):
    """{(x, y): palette index} of picture n with its outline, as the table faces it."""
    lines, solid = ink(peek, n), body(peek, n)
    w, h, base, _ = picture(peek, n)
    part = parts(cmap, n)
    out = {p: part['outline'] for p in figoutline.outline(solid)}       # 0: none, its room stays
    for x, y in solid:
        v = part['body' if (x, y) in lines else 'inside']
        a = base + y * (w // 8) + x // 8
        e = (cmap or {}).get('%04X' % a)
        if e and e[0] == peek(a) and e[2][x % 8]:
            v = e[2][x % 8]
        out[x, y] = v
    return out


def tiles(pix):
    """Pixels -> [(x, y)] of 16 x 16 tiles: strips of 16 lines from the top, tiles from each strip's left pixel."""
    out, left = [], set(pix)
    while left:
        y0 = min(y for _, y in left)
        strip = {p for p in left if p[1] < y0 + 16}
        left -= strip
        while strip:
            x0 = min(x for x, _ in strip)
            out.append((x0, y0))
            strip = {p for p in strip if p[0] >= x0 + 16}
    return out


def pattern(pix, x0, y0):
    t = bytearray(128)
    for y in range(16):
        for x in range(16):
            t[y * 8 + x // 2] |= pix.get((x0 + x, y0 + y), 0) << (0 if x & 1 else 4)
    return bytes(t)


def make_tables(peek, cmap=None, outline=True, layout=None):
    """-> (the picture table for the state page, {bank: pattern bytes}). A picture's patterns stand in one 8K page. The
    tiles are cut with the outline in both builds, so the option changes pattern bytes only."""
    ptr, recs, pages = bytearray(2 * NPTR), bytearray(), [bytearray()]
    for n in range(NPIC):
        p = picture(peek, n)
        if p is None or n in SKYLINES:
            continue
        pix = {} if n in LAND else figure_pixels(peek, n, cmap)
        ts = tiles(pix)
        if not outline:
            solid = body(peek, n)
            pix = {k: v for k, v in pix.items() if k in solid}
        if len(pages[-1]) + 128 * len(ts) > PAGE:
            pages.append(bytearray())
        at = PAGE + len(pages[-1])
        if layout is not None and ts:
            first = ((len(pages) - 1) * PAGE + len(pages[-1])) // 128
            layout['%s:%d' % (kind_of(n), n)] = ('at', [(x, y, first + i) for i, (x, y) in enumerate(ts)])
        ptr[2 * n:2 * n + 2] = (FTAB + 2 * NPTR + len(recs)).to_bytes(2, 'little')
        if n in LAND:                           # the hook looks at bit 0 only
            recs += b'\1'
            continue
        recs += bytes([p[3] << 7, p[0], len(ts), PBANKS[0] * 2 + len(pages) - 1]) + at.to_bytes(2, 'little')
        for x, y in ts:
            if not (0 <= x + 1 < 128 and 0 <= y + 1 < 128):
                raise ValueError('picture %d: tile at %d,%d' % (n, x, y))
            recs += bytes([x + 1, y + 1])
            pages[-1] += pattern(pix, x, y)
    if FTAB + len(ptr) + len(recs) > STAGE or len(pages) > 2 * len(PBANKS):
        raise ValueError('picture tables too long: %d bytes, %d pages' % (len(recs), len(pages)))
    b = b''.join(bytes(p) + bytes(PAGE - len(p)) for p in pages)
    b += bytes(len(PBANKS) * hwaddr.BANK_SIZE - len(b))
    return bytes(ptr + recs), {k: b[i * hwaddr.BANK_SIZE:(i + 1) * hwaddr.BANK_SIZE] for i, k in enumerate(PBANKS)}


def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    from . import coloursheet
    d = json.load(open(p))
    return dict(coloursheet.load(p) if 'entries' in d else {}, **({'figures': d['figures']} if d.get('figures') else {}))


def colour_identity(peek):
    h = hashlib.md5()
    for n in range(NPIC):
        p = picture(peek, n)
        if p:
            h.update(bytes(peek(p[2] + i) for i in range(p[0] // 8 * p[1])))
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'tir_na_nog-gfx-1: %04X picture byte, bit = pixel',
            'inputs': h.hexdigest(), 'geometry': None}


# ---------------------------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------------------------

class Patch:
    name = 'Tir Na Nog figures -> hardware sprites (alt ROM + state page; figure stores off)'

    def __init__(self, prof=None, colours=None, outline=True, solid=True):
        self.prof = prof or load_profile()
        self.cmap = load_colours() if colours is None else colours
        self.outline, self.solid = outline, solid
        h = self.prof['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.rom_code, self.page_code = bytes.fromhex(h['rom']), bytes.fromhex(h['page'])
        if len(self.page_code) > FTAB:
            raise ValueError('state page code reaches the tables')
        setup = bytearray(bytes.fromhex(h['setup']))
        o = self.syms['colours'] - SETUP_ORG
        setup[o:o + 16] = bytes([0] + view_rgb(LAND_COLOURS) + PAINT)
        self.stub_extra, self.setup_call = bytes(setup), SETUP_ORG
        self.uses_printer_buffer = True         # the game keeps what is under the player there
        self.keep_printer_buffer = True
        self.regblock = ROM_ORG + len(self.rom_code)
        self.slot1 = (ALT_PAGE, self.regblock)
        self.altrom = (ROM_ORG, self.regblock + 20)
        from .build import rom48
        rom = rom48()
        if any(b != 0xFF for b in rom[ROM_ORG:self.regblock + 20 + 95]):
            raise ValueError('alt ROM hook range is not free ($FF) in the 48K ROM')
        altpage = bytearray(rom[PAGE:RAM])
        altpage[ROM_ORG - PAGE:ROM_ORG - PAGE + len(self.rom_code)] = self.rom_code
        self.page = bytes(altpage)
        keep = set() if solid else {S('local.object.draw'), S('local.object.store0'), S('local.object.store1'), S('local.object.store2')}
        self.sites = [(a, None, bytes([op]) + self.syms[sym].to_bytes(2, 'little')) for a, (sym, _, op) in SITES.items() if a not in keep]
        self.sites += [(a, bytes([old]), b'\x00') for a, old in STORES.items() if a not in keep]
        self.old = {S(n): T.expected(n)[:3] for n in HOOKED}
        self.hook_page_data, self.pattern_banks, self.extra_banks = b'', {}, {}

    def prepare(self, peek):
        """The state page and the pattern banks from the game's pictures."""
        self.base, self.figures = peek, {}      # the pictures as the build saw them; the check's own drawings of them
        page = bytearray(PAGE_LEN)
        page[:len(self.page_code)] = self.page_code
        tab, self.pattern_banks = make_tables(peek, self.cmap, self.outline)
        page[FTAB:FTAB + len(tab)] = tab
        page[V_SHALF] = 64                      # the first list goes to slots 0-63
        own = b''.join((a + k).to_bytes(2, 'little') + bytes([STORES.get(a) or self.old[a][k], b]) for a, _, new in self.sites for k, b in enumerate(new))
        if PSITES + len(own) >= V_DROP - 2:
            raise ValueError('too many patched bytes')
        page[PSITES:PSITES + len(own)] = own
        self.hook_page_data = bytes(page)
        self.extra_banks = {12: self.page + bytes(PAGE)}
        self.extra_banks.update(self.pattern_banks)
        return self

    def apply(self, snap):
        if snap.is128:
            raise ValueError('Tir Na Nog patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        mem = bytes(RAM) + bytes(ram)
        bad = T.check(_View(mem))
        if bad:
            raise ValueError('not the Tir Na Nog dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        if not self.hook_page_data:
            self.prepare(mem.__getitem__)
        for a, old, new in self.sites:
            if old is not None and mem[a:a + len(old)] != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5] = bytes(ram[:RAM])
        snap.banks[2] = bytes(ram[RAM:2 * RAM])
        snap.banks[0] = bytes(ram[2 * RAM:])
        from . import tailplace
        self.tail_info = tailplace.place(self, snap, keep_printer_buffer=True)


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), laid out as make_tables() lays them: tiles on no grid."""
    from .recolour import nex_peek
    out = {}
    make_tables(nex_peek(nex), layout=out)
    return out


def recolour(nex, cmap):
    """A build's bytes with another colour map: the pattern banks only. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek = banks(nex), nex_peek(nex)
    p = Patch(colours=cmap)
    if any(bytes(peek(a + k) for k in range(len(new))) != new for a, _, new in p.sites if a not in STORES and a != S('local.object.draw')):
        raise ValueError('not a Tir Na Nog sprite build of this version')
    p.prepare(peek)
    if have.get(12) != p.extra_banks[12]:
        raise ValueError('alt ROM image / hook code differs from this version\'s')
    if have.get(PBANKS[0]) == Patch(colours={}, outline=False).prepare(peek).pattern_banks[PBANKS[0]]:
        p = Patch(colours=cmap, outline=False).prepare(peek)
    out, changed = splice(nex, p.pattern_banks)
    return out, {'banks changed': changed}


def _convert(z80, path, patch, say, label):
    from . import tailplace
    from . import z80tonex as zt
    from .nextboot import check
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch, keep_printer_buffer=True)
    if patch is None:
        span = (conv[1], conv[1] + len(conv[2]))
        bad = check(path, z80, None, span) + check(path, z80, None, span, nexload=True)
    else:
        bad = tailplace.boot_check(path, z80, patch) + tailplace.boot_check(path, z80, patch, nexload=True)
    say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), hashlib.md5(open(path, 'rb').read()).hexdigest(),
                                    'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return not bad


def build(z80, out, name, say=print):
    at = lambda s: os.path.join(out, name + s + '.nex')
    ok = _convert(z80, at(''), None, say, 'Plain')
    patch = Patch()
    ok = _convert(z80, at('_sprites'), patch, say, 'Sprites') and ok
    from . import tailplace
    say(tailplace.line(patch.tail_info))
    ok = _convert(z80, at('_seethrough'), Patch(solid=False), say, 'See-through') and ok
    opt = joystick.parse(JOY)
    with joystick.building(opt):
        ok = _convert(z80, at('_joystick'), Patch(), say, 'Joystick') and ok
    from skoolkit.snapshot import Snapshot
    bad = joystick.nex_check(at('_joystick'), Snapshot.get(str(z80)).pc, opt)
    if bad:
        say('Joystick  : %s' % bad)
        ok = False
    return ok, patch


# ---------------------------------------------------------------------------------------------
# machines: the original and the patched game (alt ROM, sites; state page at slot 0, patterns at slot 1 inside the hooks)
# ---------------------------------------------------------------------------------------------

RT, RPC, RSP, RIFF = 25, 24, 12, 26     # not-address: SkoolKit register indexes
INT_LINE = 248                  # the raster line of the 48K frame interrupt (line 0: the picture's first)


class _Ov:
    """64K view of the live memory; writes stay in ov; writes below the RAM are counted and dropped. fill: the back buffer
    reads as this value."""

    def __init__(self, get, psite=None, fill=None):
        self.get, self.ov, self.romw, self.psite, self.fill = get, {}, 0, psite or {}, fill

    def __getitem__(self, a):
        v = self.ov.get(a)
        if v is None:
            v = self.psite.get(a)
        if v is not None:
            return v
        return self.fill if self.fill is not None and BUF <= a < BUF_END else self.get(a)

    def __setitem__(self, a, v):
        if a >= RAM:
            self.ov[a] = v
        else:
            self.romw += 1

    def __len__(self):
        return 65536


class _OvP(_Ov):
    def __init__(self, get, rig):
        _Ov.__init__(self, get, rig.psite)
        self.rig = rig

    def __getitem__(self, a):
        if a < RAM:
            nr = self.rig.nm.nr
            if a < PAGE:
                return self.rig.state[a] if nr.get(hwaddr.NR_MMU0) == STATE else self.rig.alt[a]
            p = nr.get(NR_MMU1, 0xFF)
            return self.rig.alt[a] if p == 0xFF else self.rig.patch.pattern_banks[p // 2][(p & 1) * PAGE + a - PAGE]
        return _Ov.__getitem__(self, a)

    def __setitem__(self, a, v):
        if a < PAGE and self.rig.nm.nr.get(hwaddr.NR_MMU0) == STATE:
            self.rig.state[a] = v
        else:
            _Ov.__setitem__(self, a, v)


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _nm():
    """The Next model with the sprite palette's writes kept in nm.pal (index -> RRRGGGBB) and the clip window in nm.clip."""
    from skoolkit.simulator import Simulator
    from .hooklib import NextModel
    nm = NextModel(Simulator(bytearray(65536), {}))
    nm.nr[hwaddr.NR_MMU0], nm.nr[NR_MMU1] = 0xFF, 0xFF
    nm.pal, nm.clip, inner, at = {}, [], nm.nextreg, [0]

    def nextreg(reg, v):
        if reg == 0x40:
            at[0] = v
        elif reg == 0x41 and nm.nr.get(0x43, 0) & 0x70 == 0x20:
            nm.pal[at[0]] = v
            at[0] = (at[0] + 1) & 255
        elif reg == 0x1C and v & 2:
            nm.clip = []
        elif reg == 0x19:
            nm.clip.append(v)
        inner(reg, v)
    nm.nextreg = nextreg
    polled = nm.read_port

    def read_port(regs, port):                  # a wait for a line: each look a line later, so that a replay stays quick
        if port == hwaddr.PORT_NEXT_REG_DATA and nm.sel == 0x1F:
            nm.real += nm.t_line
        return polled(regs, port)
    nm.read_port = read_port
    return nm


def _bind(nm, sim):
    from .z80n import install
    nm.real = nm.now()
    nm.sim, nm.R = sim, sim.registers
    nm.t_last = sim.registers[RT]
    install(sim, nm.nextreg)
    sim.set_tracer(nm)


def _dead(a, top):
    return 0 < (top - a) & 0xFFFF <= 64


def _run(sim, stop, inject=None, limit=2000000):
    """Run to stop; inject: one IM 1 interrupt accepted before the first instruction inject(sim) is true for. -> (there, taken)"""
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    n, took = 0, False
    while R[RPC] != stop:
        if inject and not took and R[RIFF] and inject(sim):
            sp = (R[RSP] - 2) & 0xFFFF
            mem[sp], mem[(sp + 1) & 0xFFFF] = R[RPC] & 255, R[RPC] >> 8
            R[RSP], R[RPC], R[RIFF], took = sp, 0x0038, 0, True
            R[15] = R[15] & 0x80 | (R[15] + 1) & 0x7F       # the fetch of the interrupt itself
        ops[mem[R[RPC]]]()
        n += 1
        if n > limit:
            return False, took
    return True, took


class Rig:
    """The patched side: the hook state page and the Next (patterns, attributes) persist between events."""

    def __init__(self, patch, mem):
        from . import simpool
        from .build import rom48
        from .sk import _rw_simulator
        self.patch, self.simpool, self.RW = patch, simpool, _rw_simulator()
        if not patch.hook_page_data:
            patch.prepare(mem.__getitem__)
        self.alt = bytearray(rom48())
        self.alt[PAGE:RAM] = patch.page
        self.state = bytearray(PAGE)
        self.state[:PAGE_LEN] = patch.hook_page_data
        self.psite = {a + k: b for a, _, new in patch.sites for k, b in enumerate(new)}
        self.nm = _nm()
        self.pend = []                          # (first sprite, end, {pixel: index}) of each figure listed, by the check
        self.clean = None                       # the back buffer before the list's first figure
        self.cut = set()                        # the buffer bytes the original clears round the player (his mask is wider)
        self.cost = {}
        self.last_t = 0
        m = bytearray(mem)
        m[SETUP_ORG:SETUP_ORG + len(patch.stub_extra)] = patch.stub_extra
        m[0xFFF0:0xFFF2] = bytes(2)             # not-address: the verifier's own stack for the start-up run
        sim = self.RW(m, {})
        _bind(self.nm, sim)
        sim.registers[RSP], sim.registers[RPC] = 0xFFF0, SETUP_ORG      # not-address: the same
        _run(sim, 0)
        self.nm.events[:] = []
        self.start = [self.nm.pal.get(i) for i in range(1, 16)]
        now = mem[WINDOW_CELLS]                 # the run may begin in a view of another colour than the start-up's
        self.nm.pal.update(zip((LINE, INSIDE, OUTLINE), view_rgb(now)))

    def run(self, get, regs, pc, stop, speed=None, inject=None, via=None):
        p = _OvP(get, self)
        sim = self.simpool.machine(self.RW, p, list(regs), slot='p')
        if speed is not None:
            self.nm.nr[7] = speed
        _bind(self.nm, sim)
        self.nm.real = float(regs[RT] % 69888 + INT_LINE * 224)     # the raster line the original is on
        sim.registers[RPC] = pc
        t0 = self.nm.now()
        if via is not None:                     # the copy: the line it starts on, the sprites on show from there
            _run(sim, via)
            self.copy_line = self.nm.line()
        there, took = _run(sim, stop, inject)
        self.last_t = self.nm.now() - t0
        return there, took, p, sim


def _orig(get, regs, pc, stop, fill=None, inject=None):
    from skoolkit.simulator import Simulator
    from . import simpool
    o = _Ov(get, fill=fill)
    sim = simpool.machine(Simulator, o, list(regs), slot='o')
    sim.set_tracer(_NoPorts())
    sim.registers[RPC] = pc
    there, took = _run(sim, stop, inject)
    return there, took, o, sim


def sprite_pixels(e, nm):
    """{(x, y): palette index} of one sprite's opaque pixels (index 0 see-through: NEXTREG 0x4B = 0)."""
    x = (e[0] | (e[2] & 1) << 8)
    x -= 512 if x >= 480 else 0
    y = e[1] | (e[4] & 1) << 8
    n = (e[3] & 63) << 1 | (e[4] >> 6 & 1)
    pat = nm.pattern[n * 128:n * 128 + 128]
    out = {}
    for r in range(16):
        for c in range(16):
            v = pat[r * 8 + c // 2] >> (0 if c & 1 else 4) & 15
            if v:
                out[x - 32 + (15 - c if e[2] & 8 else c), y - 32 + r] = (e[2] & 0xF0) + v
    return out


def inside(px, clip=(0, 255, TOP, TOP + LINES - 1)):
    return {k: v for k, v in px.items() if clip[0] <= k[0] <= clip[1] and clip[2] <= k[1] <= clip[3]}


def listed(rig, n0, n1):
    px = {}
    for i in range(n0, n1):
        px.update(sprite_pixels(rig.state[STAGE + 5 * i:STAGE + 5 * i + 5], rig.nm))
    return px


def shown(nm):
    """The sprites on show, composed as the Next does: sprite 127 on top unless NEXTREG 0x15 bit 6 turns the order."""
    out = {}
    order = list(nm.attrs)
    if nm.nr.get(0x15, 0) & 0x40:
        order.reverse()
    for a in order:
        if a[3] & 0x80:
            out.update(sprite_pixels(a, nm))
    return inside(out, nm.clip) if len(nm.clip) == 4 else out


def lines_drawn(get, R, pc, stop):
    """The screen pixels the original's own plotter draws lines on: its code run with the back buffer reading 0."""
    o = _orig(get, R, pc, stop, fill=0)[2]
    return {((a - BUF) % STRIDE * 8 + k, TOP + (a - BUF) // STRIDE) for a, v in o.ov.items() if BUF <= a < BUF_END and (a - BUF) % STRIDE < 32
            for k in range(8) if v >> (7 - k) & 1}


def expected(patch, n, x, y, turned):
    """The figure by the build's own rule, drawn here a second time: {(x, y): index} inside the window."""
    peek = patch.base
    if n not in patch.figures:
        pix = figure_pixels(peek, n, patch.cmap)
        if not patch.outline:
            solid = body(peek, n)
            pix = {k: v for k, v in pix.items() if k in solid}
        patch.figures[n] = picture(peek, n)[0], {k: v for k, v in pix.items() if v}       # an outline painted 0 is see-through
    w, pix = patch.figures[n]
    return inside({(x + (w - 1 - px if turned else px), y + py): v for (px, py), v in pix.items()})


# ---------------------------------------------------------------------------------------------
# verify
# ---------------------------------------------------------------------------------------------

def figure_at(get, R, kind):
    """(picture, x, y, facing bit now, cloaked) of the figure about to be drawn."""
    if kind == 'player':
        n = get(FRAME)
        w = get(GFX + 4 * n + 3) & 127
        x, y = (104, TOP + 11) if n == 20 else (120 if w == 2 else 112, TOP + 3)
        return n, x, y, get(GFX + 4 * n + 3) >> 7, get(CLOAKOP) == 0
    ix = R[8] << 8 | R[9]
    x = R[4] << 8 | R[5]
    n = get(ix + 11)
    return n, 4 * (x - 65536 if x >> 15 else x), TOP + get(ix + 9), get(GFX + 4 * n + 3) >> 7, False


def event(rig, pc, get, R, c, speed=None):
    """One hook from the live state: original and patched to the meeting point, compared. -> faults"""
    kind = SITES[pc][1]
    stop = STOPS.get(pc)
    if stop is None:                            # a plot: until its routine returns
        sp = R[RSP] + (0 if kind == 'player' else 4)
        stop = get(sp & 0xFFFF) | get((sp + 1) & 0xFFFF) << 8
    st, nm = rig.state, rig.nm
    n0, erase = st[V_N], st[V_ERASE]
    there1, _, o, so = _orig(get, R, pc, stop)
    there2, _, p, sp_ = rig.run(get, R, pc, stop, speed, via=COPIER if kind == 'show' else None)
    fl = []
    if not there1 or not there2:
        fl.append('no return (%s %s)' % (there1, there2))
    ro, rp = so.registers, sp_.registers
    cost = rig.cost.setdefault(kind, [0, 0.0, 0.0, 0])
    extra = rig.last_t - (ro[RT] - R[RT])
    cost[0] += 1
    cost[1] += extra
    cost[2] = max(cost[2], extra)
    fl += ['register %d %02X/%02X' % (i, ro[i], rp[i]) for i in CMP if ro[i] != rp[i]]
    if ro[RIFF] != rp[RIFF]:
        fl.append('interrupts %s/%s' % (ro[RIFF], rp[RIFF]))
    if p.romw:
        fl.append('hook wrote the ROM')
    if nm.nr.get(NR_MMU1) != 0xFF or nm.nr.get(hwaddr.NR_MMU0) != 0xFF:
        fl.append('slots 0 and 1 not given back')
    plot = kind in ('player', 'object')
    for a in set(o.ov) | set(p.ov):
        if o[a] != p[a] and not _dead(a, ro[RSP]) and not (plot and BUF <= a < BUF_END):
            if a not in STORES:
                fl.append('memory %04X %02X/%02X' % (a, o[a], p[a]))
    land = kind == 'object' and rig.patch.solid and get((R[8] << 8 | R[9]) + 11) in LAND
    if land:                                    # drawn, and erased, by the game's own plotter
        if any(o[a] != p[a] for a in range(BUF, BUF_END)):
            fl.append('a picture of the land is not drawn as in the original')
        if st[V_N] != n0:
            fl.append('a picture of the land is on the list')
        rig.cut |= {((a - BUF) % STRIDE, TOP + (a - BUF) // STRIDE) for a in o.ov if BUF <= a < BUF_END}
        c['land pictures checked'] += 1
    elif kind == 'player' and get(CLOAKOP) == 0:       # invisible: his shape cleared by the game's own loop
        if any(o[a] != p[a] for a in range(BUF, BUF_END)):
            fl.append('the invisible player is not cut out as in the original')
    elif plot and any(p[a] != get(a) for a in range(BUF, BUF_END)):
        fl.append('buffer written')
    if land:
        pass
    elif kind == 'object' and erase:
        if st[V_N] != n0 or nm.c['pattern bytes'] != rig.__dict__.get('sent', nm.c['pattern bytes']):
            fl.append('the erase put a figure on the list')
        c['erase plots checked'] += 1
    elif plot:
        n, x, y, now, cloak = figure_at(get, R, kind)
        turned = now != picture(rig.patch.base, n)[3]
        px = listed(rig, n0, st[V_N])
        want = {} if cloak else expected(rig.patch, n, x, y, turned)
        got = inside(px)
        if got != want:
            fl.append('figure %d differs from its picture in %d pixels' % (n, len({k for k in set(got) | set(want) if got.get(k) != want.get(k)})))
        drawn = lines_drawn(get, R, pc, stop)
        lines = {k for k, v in got.items() if v == LINE} if not rig.patch.cmap else {k for k in got if k in drawn}
        if lines != drawn:
            fl.append('figure %d: %d line pixels differ from what the original draws' % (n, len(lines ^ drawn)))
        cost[3] += 128 * (st[V_N] - n0)
        cells = {(px_ >> 3, y_ >> 3) for px_, y_ in drawn}
        c['visible cells checked'] += len(cells)
        c['visible cells original'] += len(cells)
        c['visible cells figure'] += not cloak and len({((a - BUF) % STRIDE, (TOP + (a - BUF) // STRIDE) >> 3) for a in range(BUF, BUF_END) if p[a] != get(a)})
        if rig.clean is None:
            rig.clean = bytes(get(a) for a in range(BUF, BUF_END))
        rig.pend.append(px)
        if kind == 'player':
            f = _orig(get, R, pc, stop, fill=0xFF)[2]
            rig.cut |= {((a - BUF) % STRIDE, TOP + (a - BUF) // STRIDE) for a, v in f.ov.items() if BUF <= a < BUF_END and v != 0xFF}
        c[kind + 's checked'] += 1
        c['cloaked players checked'] += cloak
        c['line pixels compared'] += len(drawn)
        c['most sprites'] = max(c['most sprites'], st[V_N])
    elif kind == 'show':
        want = {}
        for px in rig.pend:
            want.update(px)
        want, got = inside(want), shown(nm)
        if got != want:
            fl.append('sprites on show differ from the figures listed: %d / %d pixels' % (len(got), len(want)))
        if rig.pend:
            boxed = {(x >> 3, y) for x, y in want} | rig.cut
            late = [a for a in range(BUF, BUF_END) if get(a) != rig.clean[a - BUF] and (a - BUF) % STRIDE < 32
                    and ((a - BUF) % STRIDE, TOP + (a - BUF) // STRIDE) not in boxed]
            if late:
                fl.append('the buffer changed beside the figures after they were drawn: %d bytes, first %04X' % (len(late), late[0]))
        line = rig.copy_line
        if 36 <= line < 128:
            fl.append('the copy starts at line %d' % line)
        if pc != NEWVIEW and not 129 <= nm.line() <= 250:
            fl.append('the pass goes on at line %d' % nm.line())
        c['copies that waited'] += line == 128
        c['new views checked'] += pc == NEWVIEW
        c['new views with figures'] += pc == NEWVIEW and bool(rig.pend)
        c['copies checked'] += 1
        for v in want.values():
            c['colour %02X' % nm.pal[v]] += 1
        cells = {get(WINDOW_CELLS + i) for i in range(256)}     # not-address: 8 rows of 32
        want = [view_rgb(v) + PAINT for v in cells]
        if len(want) != 1 or [nm.pal.get(i) for i in range(1, 16)] != want[0]:
            fl.append('the figures have not the colours of the view: cells %s' % sorted(cells))
        if rig.start != view_rgb(LAND_COLOURS) + PAINT:
            fl.append('sprite palette at the start differs')
        c['copies with the cells %02X' % min(cells)] += 1
        if not nm.burst_ok():
            fl.append('attributes not in one burst')
    elif kind == 'ground':
        c['view colours checked'] += 1
    else:
        if kind == 'menu' and shown(nm):
            fl.append('sprites on show in the menu')
        if st[V_N] or st[V_ERASE]:
            fl.append('the list is not empty')
        rig.pend, rig.clean, rig.cut = [], None, set()
        c[kind + ' checked'] += 1
    rig.sent = nm.c['pattern bytes']
    nm.events[:] = []
    if nm.c['upload into a shown pattern!']:
        fl.append('upload into a shown pattern')
        nm.c['upload into a shown pattern!'] = 0
    if st[V_DROP]:
        fl.append('figure left out')
        st[V_DROP] = 0
    return fl


def verify(patch, rzx_path, stop=None, collect=0, progress=None, abort=False):
    """Replay the RZX (the original); at every site the original and the patched code from the same state. -> (Counter, examples, states)"""
    from . import rzx
    c, ex, states = collections.Counter(), collections.defaultdict(list), collections.defaultdict(list)
    st = {'frame': 0, 'rig': None}

    class Enough(Exception):
        pass

    def on_frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 2000 == 0:
            progress(st['frame'])

    def on_pc(pc, sim):
        get, R = sim.memory.__getitem__, list(sim.registers)
        if st['rig'] is None:
            mem = bytes(sim.memory[0:65536])
            st['rig'] = Rig(patch, mem)
        kind = SITES[pc][1]
        key = kind if kind != 'object' or not st['rig'].state[V_ERASE] else 'erase'
        if pc == NEWVIEW:
            key = 'new view'
        if collect and len(states[key]) < collect:
            states[key].append((pc, R, bytes(sim.memory[0:65536])))
        fl = event(st['rig'], pc, get, R, c)
        if fl:
            c['%s mismatch!' % kind] += 1
            if len(ex[kind]) < 5:
                ex[kind].append((st['frame'], hex(pc), fl[:6]))
            if abort:
                raise Enough()

    try:
        n, err = rzx.trace(rzx_path, {a for a in SITES if SITES[a][1] != 'tape' and (patch.solid or a != S('local.object.draw'))}, on_pc, stop=stop, on_frame_end=on_frame_end)
    except Enough:
        return c, ex, states
    c['frames'] = n
    if err:
        c['replay desynchronised!'] += 1
        ex['replay'].append(err[:80])
    verify.cost = pace_lines(st['rig'], n) if st['rig'] else []
    return c, ex, states


def pace_lines(rig, frames):
    out = []
    for kind, (n, t, worst, sent) in sorted(rig.cost.items()):
        out.append('%s: %.3f calls a frame, %.0f T a call over the original (worst %.0f), %.0f pattern bytes a call' % (
            kind, n / max(frames, 1), t / n, worst, sent / n))
    return out


# ---------------------------------------------------------------------------------------------
# unit cases and negative controls
# ---------------------------------------------------------------------------------------------

def _case(patch, mem, pc, R, c, speed=None, before=None):
    rig = Rig(patch, mem)
    if before:
        before(rig)
    return event(rig, pc, bytes(mem).__getitem__, R, c, speed), rig


def unit_tests(patch, states, step=1):
    """Cases the recording does not reach: every picture of the table through both plotters, both facings, at the window's edges
    and in odd half cells; the four clocks; a full list; an interrupt inside each hook."""
    u, c = collections.Counter(), collections.Counter()

    def note(what, fl):
        u['%s %s' % (what, 'ok' if not fl else 'FAIL!')] += 1
        if fl and len(unit_tests.faults) < 8:
            unit_tests.faults.append('%s: %s' % (what, '; '.join(fl[:3])))
    unit_tests.faults = []
    if not patch.hook_page_data:
        patch.prepare(next(iter(states.values()))[0][2].__getitem__)
    peek = patch.base
    if not states.get('object') and states.get('player'):
        states = dict(states, object=[_made_object(patch, *states['player'][0])])
    for kind, lst in sorted(states.items()):
        for pc, R, mem in lst[:2]:
            for speed in (0, 1, 2, 3):
                erase = kind == 'erase'
                if kind in ('erase', 'object') and not patch.solid:
                    continue
                fl, rig = _case(patch, mem, pc, R, c, speed, (lambda r: r.state.__setitem__(V_ERASE, 1)) if erase else None)
                if rig.nm.nr.get(7, 0) & 3 != speed:
                    fl.append('the caller\'s speed is lost')
                note('%s at speed %d' % (kind, speed), fl)
    for pc, R, mem in states.get('new view', [])[:1]:
        for line in (10, 80, 127, 130, 250):                            # a new view can be ready on any line
            r = list(R)
            r[RT] = (line - INT_LINE) % 312 * 224
            note('new view ready at line %d' % line, _case(patch, mem, pc, r, c)[0])
    pics = [n for n in range(NPIC) if picture(peek, n) and n not in SKYLINES]
    if states.get('player'):
        pc, R, mem = states['player'][0]
        for n in range(1, 21)[::1 if step == 1 else 3]:
            for turn in (0, 1):
                for cloak in (0, 1):
                    m = _pose(mem, peek, n, turn, cloak)
                    note('player picture%s' % (' cloaked' if cloak else ''), _case(patch, m[0], pc, m[1](R), c)[0])
    if states.get('object') and patch.solid:
        pc, R, mem = states['object'][0]
        ix = R[8] << 8 | R[9]
        for i, n in enumerate([n for n in pics if n in LAND] + [n for n in pics if n not in LAND][::step]):
            w, h = picture(peek, n)[0] // 4, picture(peek, n)[1]        # width in half cells
            if h > LINES:                                               # taller than the buffer: the plotter would write over the game
                continue
            for k, x in enumerate((9, 20, 1 - w, -(w // 2), 63, 64 - w // 2)):
                if step > 1 and (i + k) % 3:
                    continue
                m, r = bytearray(mem), list(R)
                _turn(m, peek, n, (i + k) & 1)
                m[ix + 11] = n
                m[ix + 9] = min(m[ix + 9], LINES - h)
                note('object picture', _case(patch, *_placed(m, r, ix, n, x, peek), c)[0])
        rig = Rig(patch, mem)
        rig.state[V_N] = 64                                             # a full list: left out and counted, nothing sent
        fl = event(rig, pc, mem.__getitem__, R, collections.Counter())
        note('full list', [] if 'figure left out' in fl and rig.state[V_N] == 64 and not rig.nm.c['pattern bytes'] else ['not left out'])
    if states.get('player') and states.get('show'):
        note('two figures over each other, then the menu', _together(patch, states, c))
    _, R, mem = next(iter(states.values()))[0]
    note('saved and restored game', _tape(patch, mem, R))
    for cell in (0x30, 0x01, 0x04, 0x07, 0x42, 0x68, 0x70):             # not-address: colour cells, bright ones too
        for where in ('open land', 'cave', 'hall', 'flash'):
            note('view colours', _view(patch, mem, R, where, cell))
    for kind in ('player', 'object', 'show', 'new'):
        for pc, R, mem in states.get(kind, [])[:2]:
            if not R[RIFF] or (kind == 'object' and not patch.solid):
                continue
            for nth in (1, 40):
                note('interrupt in the %s hook' % kind, _interrupted(patch, mem, pc, R, kind, nth))
    return u


unit_tests.faults = []


def _made_object(patch, _, R, mem):
    """An object about to be drawn, for a run too short to hold one: the player's state with a record of ours below the stack."""
    m, r = bytearray(mem), list(R)
    ix = r[RSP] - 64                            # not-address: nothing of the game's stands there
    m[ix:ix + 24] = bytes(24)
    m[ix + 4], m[ix + 9], m[ix + 11] = 1, 24, KINDS['sidhe'][0]
    r[8], r[9], r[RSP] = ix >> 8, ix & 255, r[RSP] - 4
    m[r[RSP] + 2], m[r[RSP] + 3] = ix & 255, ix >> 8
    m, pc, r = _placed(m, r, ix, KINDS['sidhe'][0], 20, patch.base)
    return pc, r, m


def _together(patch, states, c):
    """Another figure under the player on one list, shown, then the options menu: the player in front, then no sprite left."""
    _, r0, mem = states['player'][0]
    rig, fl = Rig(patch, mem), []
    if states.get('object') and patch.solid:
        _, R, m0 = states['object'][0]
        ix = R[8] << 8 | R[9]
        m = bytearray(m0)
        m[ix + 11], n = KINDS['sidhe'][0], KINDS['sidhe'][0]
        _turn(m, patch.base, n, 0)
        m, pc, r = _placed(m, list(R), ix, n, 28, patch.base)
        fl += event(rig, pc, m.__getitem__, r, c)
    fl += event(rig, S('local.player.draw'), mem.__getitem__, r0, c)
    _, R, m = states['show'][0]
    rig.clean = bytes(m[BUF:BUF_END])
    rig.nm.pal.update(zip((LINE, INSIDE, OUTLINE), view_rgb(m[WINDOW_CELLS])))        # this state can be of another view
    fl += event(rig, S('local.copy.pass'), m.__getitem__, R, c)
    if not shown(rig.nm):
        fl.append('nothing on show')
    r = list(R)
    r[2], r[3], r[4], r[5], r[6], r[7] = 0x1A, 0xFF, hwaddr.SCREEN >> 8, 1, hwaddr.SCREEN >> 8, 0
    return fl + event(rig, S('local.menu.clear'), m.__getitem__, r, c)


def _view(patch, mem, R, where, cell):
    """A redraw, or the window's flash, in a view of other colours: the original's code run until the window's cells are written, the
    hook from the same state: the figures' three entries are the ink and the paper of those cells, the paint entries as they were."""
    m, r = bytearray(mem), list(R)
    if where == 'flash':
        pc, on = S('local.flash.start'), 12
        r[0] = cell
    else:
        pc, on = S('local.view.start'), 0xBF if where == 'open land' else 0x78      # not-address: past the LDIR of the cells
        m[S('local.view.inside')] = ('open land', 'cave', 'hall').index(where)
        m[S('local.view.colour')] = cell
    get = m.__getitem__
    there, _, o, _ = _orig(get, r, pc, pc + on)
    rig = Rig(patch, m)
    rig.nm.pal.update({LINE: 1, INSIDE: 1, OUTLINE: 1})
    fl = event(rig, pc, get, r, collections.Counter())
    cells = {o[WINDOW_CELLS + i] for i in range(256)}                   # not-address: 8 rows of 32
    if not there or len(cells) != 1 or [rig.nm.pal.get(i) for i in range(1, 16)] != view_rgb(min(cells)) + PAINT:
        fl.append('%s: the figures have not the colours %s' % (where, sorted(cells)))
    return fl


def _tape(patch, mem, R):
    """Saving: at the ROM's tape routine the memory is the game's own, byte for byte; afterwards, and after a load of the
    game's own bytes, every hook is in its place again, the flags and registers as the ROM left them."""
    get, fl = mem.__getitem__, []
    old = {a + k: get(a + k) for a, _, new in patch.sites for k in range(len(new))}
    want = {a + k: b for a, _, new in patch.sites for k, b in enumerate(new)}
    for pc, rom, on in ((SAVES[0], ROM_SAVE, S('local.save.after')), (SAVES[1], ROM_SAVE, S('local.save.after')), (LOAD, ROM_LOAD, LOAD + 3)):
        rig = Rig(patch, mem)
        there, _, p, sim = rig.run(get, R, pc, rom)
        if not there:
            return ['the ROM routine is not reached']
        if pc != LOAD:
            fl += ['the tape gets %02X at %04X, not %02X' % (p[a], a, v) for a, v in old.items() if p[a] != v]
        else:
            p.ov.update(old)                    # what a tape saved by either build or the original brings
        regs = list(sim.registers)
        late = regs[15] - R[15] - (1 if pc == LOAD else 2)         # R: the original's one or two CALLs up to the ROM
        regs[0], regs[1] = 0x12, 0x45           # not-address: A and flags as the ROM routine might leave them
        sp = regs[RSP]
        ret, regs[RSP] = p[sp] | p[sp + 1] << 8, sp + 2
        rig.psite = {}                          # only what is in the memory now
        there, _, q, sim = rig.run(p.__getitem__, regs, ret, on)
        fl += [] if there else ['no return']
        fl += ['%04X is not patched again' % a for a, v in want.items() if q[a] != v]
        fl += ['register %d' % i for i in CMP if sim.registers[i] != regs[i] and i not in (RSP, 15)]
        if (late + sim.registers[15] - regs[15] - (pc != LOAD)) & 0x7F:                 # and its JR after it
            fl.append('R differs')
    return fl


def _turn(m, peek, n, turned):
    """Picture n in memory m turned round (its rows mirrored, bit 7 of its width) or as the snapshot has it."""
    w, h, a, bit = picture(peek, n)
    b = w // 8
    for y in range(h):
        row = [peek(a + y * b + k) for k in range(b)]
        if turned:
            row = [int('{:08b}'.format(v)[::-1], 2) for v in reversed(row)]
        m[a + y * b:a + y * b + b] = bytes(row)
    e = GFX + 4 * n + 3
    m[e] = peek(e) & 127 | (bit ^ turned) << 7


def _pose(mem, peek, n, turned, cloak):
    """The player's state just before his loop with another picture, as his plotter would leave it."""
    m = bytearray(mem)
    _turn(m, peek, n, turned)
    k = peek(MASKS + n)
    if k != n:
        _turn(m, peek, k, turned)
    w, h, a, _ = picture(peek, n)
    g = S('local.player.graphic')
    m[FRAME] = n
    m[g:g + 4] = a.to_bytes(2, 'little') + bytes([h, w // 8])
    m[CLOAKOP:CLOAKOP + 2] = b'\0\0' if cloak else b'\xDD\xB6'      # not-address: OR (IX+0), as the plotter plants it
    at = BUF + (11 * STRIDE + 13 if n == 20 else 3 * STRIDE + 14 + (w == 16))
    mask = picture(peek, k)[2]

    def regs(R):
        r = list(R)
        r[4], r[5], r[6], r[7] = mask >> 8, mask & 255, at >> 8, at & 255
        return r
    return m, regs


def _placed(m, r, ix, n, x, peek):
    """The shared plotter's state at its two loops for picture n at x half cells: what its own code works out before them."""
    w, h, a, _ = picture(peek, n)
    b = w // 8
    out, seen = 0, b
    if x < 0:
        out, cut = 1, (-x + 1) >> 1
        a, seen, col = a + cut, b - cut, 0
    else:
        col = x >> 1
        if col - 32 + b >= 0:
            out, seen = 2, 32 - col
    size, clip = T.site('local.plot.size'), T.site('local.plot.clip')
    g = S('local.player.graphic')
    m[g + 2], m[g + 3] = h // 8, seen
    m[size:size + 2] = b.to_bytes(2, 'little')
    m[clip] = out
    sp = r[RSP]
    m[sp:sp + 2] = a.to_bytes(2, 'little')
    at = BUF + m[ix + 9] * STRIDE + col
    r[4], r[5], r[6], r[7] = x >> 8 & 255, x & 255, at >> 8, at & 255
    return bytes(m), S('local.object.draw'), r


def _interrupted(patch, mem, pc, R, kind, nth):
    """A frame interrupt inside a hook is deferred: the build ends where the original ends with the same interrupt taken at the
    site: registers, memory (the ROM's frame counter and keyboard bytes too), interrupts on again."""
    get = mem.__getitem__
    stop = STOPS.get(pc)
    if stop is None:
        sp = R[RSP] + (0 if kind == 'player' else 4)
        stop = get(sp) | get(sp + 1) << 8
    a1, t1, o, so = _orig(get, R, pc, stop, inject=lambda s: True)
    rig, seen = Rig(patch, mem), [0]

    def hit(s):
        if s.registers[RPC] < PAGE and rig.nm.nr.get(hwaddr.NR_MMU0) == STATE and s.registers[RPC] >= 0x40:     # not-address: past the page's isr
            seen[0] += 1
            return seen[0] >= nth
        return False
    a2, t2, p, sp_ = rig.run(get, R, pc, stop, inject=hit)
    if seen[0] < nth:
        return []                               # a hook shorter than nth instructions
    fl = [] if a1 and a2 and t1 and t2 else ['no return or no interrupt']
    fl += ['register %d' % i for i in CMP if so.registers[i] != sp_.registers[i]]
    fl += ['interrupts left off'] if so.registers[RIFF] != sp_.registers[RIFF] else []
    fl += ['memory %04X' % a for a in set(o.ov) | set(p.ov) if o[a] != p[a] and not _dead(a, so.registers[RSP]) and not BUF <= a < BUF_END and a not in STORES]
    f = hwaddr.FRAMES
    if p[f] != (get(f) + 1) & 255:
        fl.append('the frame is not counted')
    return fl


def negative_patches(patch):
    """[(name, broken patch)]"""
    import copy
    s = patch.syms

    def broken(rom=(), page=(), setup=(), sites=None, **kw):
        prof = copy.deepcopy(patch.prof)
        h = prof['hooks']
        for key, org, edits in (('rom', ROM_ORG, rom), ('page', 0, page), ('setup', SETUP_ORG, setup)):
            b = bytearray(bytes.fromhex(h[key]))
            for a, old, new in edits:
                assert bytes(b[a - org:a - org + len(old)]) == old, (key, hex(a), b[a - org:a - org + len(old)].hex())
                b[a - org:a - org + len(new)] = new
            h[key] = b.hex()
        p = Patch(prof=prof, colours=patch.cmap, **kw)
        if sites:
            p.sites = [v for v in p.sites if v[0] not in sites]
        return p
    word = lambda sym: s[sym].to_bytes(2, 'little')
    nop3 = b'\0\0\0'
    wrong = Patch(colours=patch.cmap)
    o = s['colours'] - SETUP_ORG
    wrong.stub_extra = wrong.stub_extra[:o + LINE] + b'\x14' + wrong.stub_extra[o + LINE + 1:]
    return [
        ('player not made', broken(page=[(s['neg_player'], b'\x21', b'\xC9')])),
        ('objects not made', broken(page=[(s['object_make'], b'\xDD', b'\xC9')])),
        ('nothing shown', broken(page=[(s['neg_show'], b'\xB7\x28', b'\xAF\x28')])),
        ('the pass goes on too early', broken(rom=[(s['neg_early'], b'\x38', b'\0\0')])),
        ('sprites left in the menu', broken(rom=[(s['neg_menu'] + 3, word('hide_sprites'), word('fr_nothing'))])),
        ('the invisible player shown', broken(page=[(s['neg_cloak'], b'\xC0', b'\0')])),
        ('land pictures not drawn', broken(page=[(s['neg_land'] - 7, b'\x3E\x77', b'\x3E\x00')])),
        ('hooks saved on the tape', broken(rom=[(s['neg_tape'] + 3, word('sites_old'), word('fr_nothing'))])),
        ('no hooks after a restored game', broken(rom=[(s['neg_load'] + 3, word('sites_new'), word('fr_nothing'))])),
        ('R one off', broken(rom=[(s['e_new'] + 5, bytes([patch.rom_code[s['e_new'] + 5 - ROM_ORG]]), bytes([patch.rom_code[s['e_new'] + 5 - ROM_ORG] ^ 1]))])),
        ('interrupt not deferred', broken(page=[(s['neg_isr'], b'\x32', nop3)])),
        ('pattern halves not changed', broken(page=[(s['neg_half'], b'\xEE\x40', b'\xEE\x00')])),
        ('no wait for the beam', broken(page=[(s['neg_wait'], b'\x20', b'\0\0')])),
        ('mirrored one pixel off', broken(page=[(s['neg_mirror'] + 5, b'\x0E', b'\x0D')])),
        ('half the pattern bytes sent', broken(page=[(s['neg_send'], b'\xED\xB3', b'\xED\xA3')])),
        ('depth turned round', broken(setup=[(s['neg_depth'], b'\xED\x91\x15\x01', b'\xED\x91\x15\x41')])),
        ('player drawn by the game', broken(page=[(s['neg_seen'], b'\x3E\x00', b'\x3E\x77')])),
        ('objects drawn by the game', broken(page=[(s['neg_sprite'], b'\x28', b'\0\0')])),
        ('new view shown without its sprites', broken(sites=[NEWVIEW])),
        ('list kept after the erase', broken(sites=[S('local.sky.call')])),
        ('wrong player colour', wrong),
        ('the view\'s colours not followed', broken(page=[(s['ground'], b'\x3A', b'\xC9')])),
        ('the flash not followed', broken(page=[(s['flash'], b'\x21', b'\xC9')])),
    ]


# ---------------------------------------------------------------------------------------------
# auto
# ---------------------------------------------------------------------------------------------

def _verify_rec(patch, r, quick, say, first):
    from . import visiblecheck
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    pace = list(getattr(verify, 'cost', []))
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    for need in ('players checked', 'copies checked', 'new checked'):
        if not c[need]:
            fails['%s: none' % need] = 1
    say('Verify    : %s  %d frames, %d players, %d others, %d erase plots, %d copies (%d new views, %d waited for the beam), %d menus, '
        '%d line pixels, most sprites %d -> %s' % (os.path.basename(r), c['frames'], c['players checked'], c['objects checked'],
                                                 c['erase plots checked'], c['copies checked'], c['new views checked'], c['copies that waited'],
                                                 c['menu checked'], c['line pixels compared'], c['most sprites'],
                                                 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:400]))
    for line in pace:
        say('Pace      : %s' % line)
    if not first:
        return not fails
    step = 6 if quick else 1
    u = unit_tests(patch, states, step=step)
    fails.update({k: v for k, v in u.items() if k.endswith('!')})
    say('Unit      : %s' % ', '.join('%s %d' % kv for kv in sorted(u.items())))
    for t in unit_tests.faults:
        say('            %s' % t[:300])
    for label, q in ((figoutline.MENU, Patch(outline=False)), (seethrough.MENU, Patch(solid=False))):
        b = unit_tests(q, states, step=12)
        fails.update({'%s: %s' % (label, k): v for k, v in b.items() if k.endswith('!')})
    outcome = {}
    for name, q in negative_patches(patch):
        k = [k for k in unit_tests(q, states, step=25) if k.endswith('!')]
        if not k:
            k = [k for k in verify(q, r, stop=quick, abort=True)[0] if k.endswith('!')]
        outcome[name] = bool(k)
        say('Negative  : %s: %s' % (name, 'caught (%s)' % k[0] if k else 'MISSED'))
    runchecks.negatives(runchecks.RUN, outcome)
    if not all(outcome.values()):
        fails['negative control missed'] = 1
    v = visiblecheck.report(runchecks.RUN, VISIBLE_METHOD, c['visible cells checked'], c['visible cells figure'], c['visible cells original'])
    say('Visible   : %d colour cells checked, %d still under figure pixels, %d in the original -> %s' % (
        c['visible cells checked'], c['visible cells figure'], c['visible cells original'], v['status']))
    if v['status'] != 'pass':
        fails['visible colour cells'] = 1
    if fails:
        say('Failed    : %s' % str(fails)[:600])
    return not fails


def auto(a, z80, name, out, say):
    say('Game      : %s' % name)
    say('Engine    : tir_na_nog (player, Sidhe and objects as sprites, shown just before each window copy)')
    ok, patch = build(z80, out, name, say)
    toggles = dict(seethrough.toggle(name + '_seethrough.nex'))     # the outline's on/off option: figpaint
    toggles.update(joystick.toggle(name + '_joystick.nex', joystick.parse(JOY)))
    json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': toggles},
              open(os.path.join(out, name + '_outputs.json'), 'w'), indent=1)
    rz = list(a.rzx or [])
    if not rz:
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
