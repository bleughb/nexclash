"""Trashman (New Generation, 1984, 48K) - engine 'trashman': the dustman, the dog, the cars, the lorry and the
cyclists as hardware sprites. Facts and design: games/trashman.md; hooks: asm/trashman_hooks.asm; the game's places:
docs/sites/trashman.json (no game address stands in this module).

The street is a tile map (2 bytes a cell: the address of its 8 pixel bytes) with the vehicles inside it; the people are
drawn straight on the screen, masked, and paint their ink into every cell they touch. The build
- keeps the people's plotter running with its store and its ink off, and shows them as sprites made from ready images
  (the game's own data and mask, one image a picture, the halves the game cuts at a door included);
- puts the bare ground (black road; the pavement's pattern under a cyclist) into the pixel bytes of the vehicles' tiles: the
  game goes on placing them in its map and redrawing them, and shows the street; the vehicles, the parked cars too (they use
  the same tiles), are sprites from the build's patterns, placed from the game's records.
All sprites are written in one go right after the frame wait and the people's drawing, before the beam reaches the street.
Where the game stops drawing and leaves its picture standing (play left for a text, a street flip until its redraw), the
vehicles are painted on the screen as the original has them there and the people's sprites stay, without their lines in the
middle third once a text clears it.
"""
import collections
import hashlib
import json
import os
import random

from . import enginekit, figoutline, hooklib, hwaddr, runchecks, scenerypaint, sitetable, visiblecheck

ENGINE = 'trashman'
T = sitetable.load(ENGINE)
S = T.site
CMP = list(hooklib.CMP_R)               # R included: the game seeds its random numbers from R (LD A,R at 0xA59C)

PASS, DRAW, DRAWN, START = S('main.loop'), S('local.pass.draw'), S('local.pass.drawn'), S('local.play.start')
LEFT, FLIP, FLASH = S('local.play.left'), S('local.flip.redraw'), S('local.flash.draw')
REDRAW, STREET, NEWMAN = S('local.flip.columns'), S('local.flip.drawn'), S('local.flip.dustman')
FLIPPED, CLEAR, CLEARED = S('local.flip.callee'), S('local.text.clear'), S('local.text.cleared')
WIPE, WIPED = S('local.start.clear'), S('local.start.callee')
HANDLER = S('irq.handler')
POLL, POLLED = S('local.flash.poll'), S('local.flash.polled')
PLOT, STORE, INK = S('plotter.entry'), S('plotter.write'), S('attr.writer')
VEH, PARKED, DOG, DUST = S('local.vehicles.record'), S('local.parked.table'), S('local.dog.record'), S('local.dustman.record')
MAP, CMAP, FLAG = S('map.cells'), S('local.map.colours'), S('local.frame.flag')
MAP_END = MAP + 64 * 20                 # not-address: 20 rows of 64 bytes
RAM = hwaddr.BANK_SIZE
STUBS = 0x5C00                          # not-address: the hooks' place in free RAM (asm ORG)
CODE = 0x0800                           # not-address: the state page's code (asm ORG)
STATE, VPAGE, PPAGE = 21, 24, 26        # not-address: 8K pages (asm): the state page, vehicle patterns, people's images
VBANK, PBANKS = 12, (13, 14)            # not-address: their 16K banks
P_DUST, P_DOG, V_BAD, VTAB, PTAB = 0x100, 0x108, 0x120, 0x200, 0x300   # not-address: state page offsets (asm)
KEPT = 0x3000                           # not-address: bank 14: the vehicles' tiles as the game has them (recolour reads them there)
V_KEPT, KWIN = 0x126, 0x3000            # not-address: state page: where paint finds them; the same place at slot 1 (asm)
NPAT = 6                                # not-address: 4-bit patterns a vehicle picture (2 x 3)
NVPAT = 108                             # not-address: asm NVPAT
NSPR, DOG_SPR, DUST_SPR = 98, 90, 94    # not-address: sprites the hooks use (15 x 6 + 2 x 4), the dog's first, the dustman's (asm)
TOP, BOTTOM = 16, 176                   # not-address: the street's screen lines (the clip window, asm setup)
TEXT = range(64, 128)                   # not-address: the lines the game clears for its texts
VREC, NVEH, NMOVE = 13, 15, 7           # not-address: bytes a vehicle record, records (the last eight parked), moving ones
CROP = 7                                # not-address: a vehicle picture's lines above the image's line 0

# One fixed colour a figure (owner default), as palette offsets ink + 8 * bright. The dustman and the dog: bright white,
# the game's ink for them (record byte 18, white) on the street's bright cells, where they mostly are (notes). Each
# vehicle: the ink of its own block, bright as the game shows it. The accident's flash is the game's own effect on the
# same byte.
DUSTMAN_COL, DOG_COL = 15, 15
CARS = [S('local.vehicle.block0') + 30 * k for k in range(8)]       # not-address: 30 bytes a block; the 8th is the lorry
CYCLISTS = S('local.cyclist.blocks')    # the five blocks (word table below: their distance from the first)
CYC_AT = (0, 0x78, 0xF8, 0x138, 0x1B8)  # not-address: the blocks' distances from the first
CYCLE = [CYCLISTS + d for d in CYC_AT]
COLUMNS = (10, 11, 20, 21)              # not-address: the cyclists' columns

T_DUST, T_DOG = S('local.dustman.pictures'), S('local.dog.pictures')
DUST_AT = tuple(range(0, 0x80, 8)) + (0x98, 0xB8)      # not-address: used places of the dustman's picture table
DOG_AT = tuple(range(0, 0x40, 8))                      # not-address: the dog's

# Painting (docs/COLOURS.md): {'%04X' of a graphic byte: [the byte, 0, 8 pixel values]}: 0 the default, 1 the figure's
# colour, 2 black, 3 the outline's black, 4-15 PAINT_COLS (the same for every figure).
COLOURS = 'docs/profiles/trashman_colours.json'
RECOLOUR = {'game': ENGINE, 'output': 'sprites', 'colours': COLOURS, 'clear': False,
            # count: 108 vehicle patterns (to 127 empty), 42 people pictures of 4; the kept bytes behind them are no patterns
            'roles': dict(banks=(VBANK,) + PBANKS, count=128 + 4 * 42, body=1, inside=2, outline=3),
            'note': 'Trashman: graphic byte -> 8 pattern values (0 = the default); values 1-15 as on the sheet'}
PAINT_COLS = (2, 4, 5, 6, 7, 9, 10, 11, 12, 13, 14, 15)      # the colours (ink + 8 * bright) of values 4-15 (asm paints)
NEXT8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)   # asm colours
BODY, BLACK, RING = 1, 2, 3

scenery_map = scenerypaint.ula_map      # the street's cells as shown; its source is the tile map map.cells


def load_profile():
    return enginekit.load_profile(ENGINE)


class _View:
    """A 64K view the sites table reads (the converter's snapshot has no machine field)."""
    machine = '48K'

    def __init__(self, ram):
        self.memory = bytes(RAM) + bytes(ram)


def is_trashman(snap):
    if getattr(snap, 'machine', None) is None and hasattr(snap, 'banks'):
        return not snap.is128 and not T.check(_View(snap.banks[5] + snap.banks[2] + snap.banks[0]))
    return T.accepts(snap)


# ---- the pictures -----------------------------------------------------------------------------------------------------

def pictures(peek):
    """Every picture of the two people's tables: [(data address, columns, rows, address of the whole picture, whole columns,
    first column kept)]. A two-column picture comes three times: whole, its left and its right column (a man half behind a
    door frame: the game sets the columns to 1 and, for the right one, moves the data address on)."""
    out = []
    for base, at in ((T_DUST, DUST_AT), (T_DOG, DOG_AT)):
        for d in at:
            rows, cols, p = peek(base + d), peek(base + d + 1), peek(base + d + 2) | peek(base + d + 3) << 8
            if rows not in (2, 3) or cols not in (1, 2):
                raise ValueError('picture table entry %04X: %d rows, %d columns' % (base + d, rows, cols))
            out.append((p, cols, rows, p, cols, 0))
            if cols == 2:
                out += [(p, 1, rows, p, cols, 0), (p + 16 * rows, 1, rows, p, cols, 1)]
    if len({v[:2] for v in out}) != len(out):
        raise ValueError('two pictures share a data address')
    return out


def _values(ink, mask, paint, ring):
    """-> {(x, y): pattern value}: the body from the game's mask with its surround trimmed, the paint, the outline."""
    body, line = figoutline.trim(ink, mask)
    px = {p: RING for p in line} if ring else {}
    px.update((p, BODY if p in ink else BLACK) for p in body)
    px.update(paint)
    return px


def _paint(cmap, a, x, y):
    e = cmap.get('%04X' % a)
    return {(x + b, y): v for b, v in enumerate(e[2]) if v} if e else {}


def person_values(peek, pic, cmap=(), ring=True):
    """The 32 x 32 image of a picture: the body's cell corner at (8, 1)."""
    cmap = dict(cmap)
    _, cols, rows, p, whole, first = pic
    ink, mask, paint = set(), set(), {}
    for c in range(whole):
        for y in range(8 * rows):
            a = p + 16 * rows * c + 2 * y
            m, d = peek(a), peek(a + 1)
            ink |= {(8 * c + b, y) for b in range(8) if d >> (7 - b) & 1}
            mask |= {(8 * c + b, y) for b in range(8) if not m >> (7 - b) & 1}
            paint.update(_paint(cmap, a + 1, 8 * c, y))
    px = _values(ink, mask, paint, ring)
    if cols < whole:                                    # half a man: nothing over the cut edge
        px = {(x - 8 * first, y): v for (x, y), v in px.items() if (x < 8 if not first else x >= 8)}
    return {(x + 8, y + 1): v for (x, y), v in px.items()}


def block(peek, a):
    """A vehicle block: (columns, rows, [first tile address of each column], ink + 8)."""
    cols, rows = (1, 4) if a in CYCLE else (2, 6 if a == CARS[-1] else 5)
    tiles = [[peek(a + 2 * (r * cols + c)) | peek(a + 2 * (r * cols + c) + 1) << 8 for r in range(rows)] for c in range(cols)]
    if any(t != tl[0] + 8 * r for tl in tiles for r, t in enumerate(tl)):
        raise ValueError('block %04X: a column is not one run of tiles' % a)
    inks = {peek(a + 2 * cols * rows + k) & 7 for k in range(cols * rows)} - {0}
    if len(inks) != 1:
        raise ValueError('block %04X: %d inks' % (a, len(inks)))
    return cols, rows, [tl[0] for tl in tiles], inks.pop() + 8


def vehicle_values(peek, a, odd=False, cmap=(), ring=True):
    """The 32 x 48 image of a vehicle block: the picture's line CROP at line 0, one pixel to the right. A cyclist's tiles hold the
    pavement's pattern too: his body is what differs from it, with the pixels that lie inside; odd: the picture the game shows
    at odd lines."""
    cmap = dict(cmap)
    cols, rows, tiles, _ = block(peek, a)
    lines = 8 * rows
    if a in CYCLE:
        t = tiles[0] & ~0x40 | (0x40 if odd else 0)
        tiles = [t]
    on = {(8 * c + b, y) for c, t in enumerate(tiles) for y in range(lines) for b in range(8) if peek(t + y) >> (7 - b) & 1}
    if a in CYCLE:
        diff = {(x, y) for y in range(lines) for x in range(8) if ((x, y) in on) != ((x, y & 1) in on)}
        body = diff | {(x, y) for y in range(lines) for x in range(8)
                       if sum((x + i, y + j) in diff for i, j in figoutline.NEAR4) >= 3}
    else:                                               # the road is black: windows are holes the outline closes
        body = _filled(on)
    px = {p: RING for p in figoutline.outline(body)} if ring else {}
    px.update((p, BODY if p in on else BLACK) for p in body)
    for c, t in enumerate(tiles):
        for y in range(lines):
            px.update(_paint(cmap, t + y, 8 * c, y))
    out = {(x + 1, y - CROP): v for (x, y), v in px.items()}
    if any(not (0 <= x < 32 and 0 <= y < 48) for x, y in out):
        raise ValueError('block %04X: its picture leaves the image' % a)
    return out


def _filled(on):
    """A shape with everything it encloses."""
    x0, x1 = min(x for x, y in on) - 1, max(x for x, y in on) + 1
    y0, y1 = min(y for x, y in on) - 1, max(y for x, y in on) + 1
    todo, out = [(x0, y0)], {(x0, y0)}
    while todo:
        x, y = todo.pop()
        for i, j in figoutline.NEAR4:
            q = (x + i, y + j)
            if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q not in on and q not in out:
                out.add(q)
                todo.append(q)
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - out


def patterns(px, w, h):
    """{(x, y): value} -> 4-bit 16 x 16 patterns, left to right, then down."""
    out = bytearray()
    for ty in range(0, h, 16):
        for tx in range(0, w, 16):
            for y in range(ty, ty + 16):
                out += bytes(px.get((x, y), 0) << 4 | px.get((x + 1, y), 0) for x in range(tx, tx + 16, 2))
    return bytes(out)


def paint_figures(nex):
    """The pictures of a build as their patterns (figpaint), laid out as image_banks() lays them: the vehicles (32 x 48),
    then the two people (32 x 32) from the second bank."""
    from .recolour import nex_peek
    peek, out, at = nex_peek(nex), {}, 0
    for k, a in enumerate(CARS + CYCLE):
        for n in range(2 if a in CYCLE else 1):
            out['%s:%d' % ('cyclist' if a in CYCLE else 'vehicle', 2 * k + n)] = (2, list(range(at, at + NPAT)))
            at += NPAT
    dust = sum(3 if peek(T_DUST + d + 1) == 2 else 1 for d in DUST_AT)
    for k in range(len(pictures(peek))):
        first = hwaddr.BANK_SIZE // 128 + 4 * k
        out['%s:%d' % ('dustman' if k < dust else 'dog', k)] = (2, list(range(first, first + 4)))
    return out


def image_banks(peek, cmap=(), ring=True):
    """-> {bank: 16384 bytes}: the vehicles' patterns and the people's images."""
    v = b''.join(patterns(vehicle_values(peek, a, odd, cmap, ring), 32, 48)
                 for a in CARS + CYCLE for odd in ((False, True) if a in CYCLE else (False,)))
    p = b''.join(patterns(person_values(peek, q, cmap, ring), 32, 32) for q in pictures(peek))
    n = hwaddr.BANK_SIZE
    if len(v) != 128 * NVPAT or len(p) > n + KEPT:
        raise ValueError('image banks: %d vehicle bytes, %d people bytes' % (len(v), len(p)))
    p = p.ljust(n + KEPT, b'\0') + kept(peek)
    p = p.ljust(n * len(PBANKS), b'\0')
    out = {VBANK: v.ljust(n, b'\0')}
    out.update((b, p[k * n:(k + 1) * n]) for k, b in enumerate(PBANKS))
    return out


def page_tables(peek):
    """The state page's tables below its code."""
    page = bytearray(CODE)
    page[P_DUST + 5], page[P_DUST + 6] = NVPAT, DUSTMAN_COL
    page[P_DOG + 5], page[P_DOG + 6] = NVPAT + 8, DOG_COL
    page[V_KEPT:V_KEPT + 3] = (KWIN - tile_span(peek)[0] & 0xFFFF).to_bytes(2, 'little') + b'\xFF'      # and V_ONLY: every column
    at, n = VTAB, 0
    for a in CARS + CYCLE:
        page[at:at + 8] = a.to_bytes(2, 'little') + bytes([n, block(peek, a)[3] << 4, CROP, int(a in CYCLE), 0, 0])
        at, n = at + 8, n + NPAT * (2 if a in CYCLE else 1)
    at = PTAB
    for k, (p, cols, rows, _, _, _) in enumerate(pictures(peek)):
        page[at:at + 5] = p.to_bytes(2, 'little') + bytes([cols, rows, k])
        at += 5
    return bytes(page)


def ground(peek):
    """{address: bytes}: the vehicles' tiles with the bare ground in place of the picture: black road, and for a cyclist the
    pavement's pattern, which is the top two lines of his own tiles (they hold nothing else)."""
    out = {}
    for a in CARS + CYCLE:
        _, rows, tiles, _ = block(peek, a)
        for t in tiles if a not in CYCLE else (tiles[0] & ~0x40, tiles[0] | 0x40):
            out[t] = (bytes([peek(t), peek(t + 1)]) if a in CYCLE else bytes(2)) * (4 * rows)
    return out


def kept(peek):
    """The game's own bytes of those tiles, address by address, as bank 14 keeps them for a later paint."""
    lo, hi = tile_span(peek)
    return bytes(peek(a) for a in range(lo, hi))


def tile_span(peek):
    g = ground(peek)
    return min(g), max(a + len(d) for a, d in g.items())


# ---- painting -----------------------------------------------------------------------------------------------------------

def nex_peek(nex):
    """The game's memory in a sprite build, the vehicles' tiles as the game had them (nexclash/recolour.py asks for this name)."""
    from . import recolour as rc
    peek, bank = rc.nex_peek(nex), rc.banks(nex).get(PBANKS[1])
    if bank is None:
        return peek
    lo, hi = tile_span(peek)
    return lambda a: bank[KEPT + a - lo] if lo <= a < hi else peek(a)


def load_colours():
    from . import coloursheet, recolour as rc
    p = rc.build_colours_path(COLOURS)
    return coloursheet.load(p if os.path.isabs(p) else os.path.join(rc.HERE, p))


def paint_bytes(peek):
    """Every graphic byte a paint key may name."""
    out = {p + 16 * rows * c + 2 * y + 1 for _, _, rows, p, whole, _ in pictures(peek) for c in range(whole) for y in range(8 * rows)}
    for a in CARS + CYCLE:
        _, rows, tiles, _ = block(peek, a)
        for t in tiles if a not in CYCLE else (tiles[0] & ~0x40, tiles[0] | 0x40):
            out.update(range(t, t + 8 * rows))
    return out


def check_colours(peek, cmap):
    known = paint_bytes(peek)
    for key, e in cmap.items():
        a = int(key, 16)
        if a not in known:
            raise ValueError('paint entry %s is no figure graphic' % key)
        if peek(a) != e[0]:
            raise ValueError('paint entry %s was made for byte %02X, the game has %02X' % (key, e[0], peek(a)))


def colour_identity(peek):
    """What a colour map's keys mean for this game (docs/COLOURS.md, Identity)."""
    return {'schema': 1, 'game': ENGINE, 'engine': ENGINE, 'keys': 'graphic-byte-1',
            'inputs': hashlib.md5(bytes(peek(a) for a in sorted(paint_bytes(peek)))).hexdigest(), 'geometry': None}


def recolour(nex, cmap):
    """A sprite build painted with cmap -> (bytes, info). Only the image banks change; the game never maps them."""
    from . import recolour as rc
    from .z80tonex import STUB_BANK
    peek, banks = nex_peek(nex), rc.banks(nex)
    now = rc.nex_peek(nex)
    p = Patch(cmap={})
    for a, _, new in p.sites:
        if bytes(now(a + k) for k in range(len(new))) != new:
            raise ValueError('not a Trashman sprite build: site %04X' % a)
    page = page_tables(peek) + p.page_code
    if bytes(banks[STUB_BANK][0x2000:0x2000 + len(page)]) != page or any(b not in banks for b in (VBANK,) + PBANKS):    # not-address: the stub bank's upper 8K
        raise ValueError('not a Trashman sprite build of this version')
    check_colours(peek, cmap)
    ring = banks[VBANK] != image_banks(peek, {}, False)[VBANK]
    out, changed = rc.splice(nex, image_banks(peek, cmap, ring))
    return out, {'banks changed': changed, 'graphic bytes painted': len(cmap)}


def sheets(peek, stem, colours=None):
    """The painting sheet, one figure a picture in the colours the build draws: STEM_PAINTING_SPRITES.png and its layout."""
    from . import coloursheet
    rgb = coloursheet.palette_rgb([0, NEXT8[DUSTMAN_COL], 0, 0] + [NEXT8[c] for c in PAINT_COLS])
    idx = lambda col: 4 + PAINT_COLS.index(col)
    figs = []
    for k, (p, cols, rows, _, whole, _) in enumerate(q for q in pictures(peek) if q[1] == q[4]):
        man = k < len(DUST_AT)
        figs.append(('dustman' if man else 'dog', p, 8 * cols, 8 * rows, idx(DUSTMAN_COL if man else DOG_COL),
                     [(8 * c, y, p + 16 * rows * c + 2 * y + 1) for c in range(cols) for y in range(8 * rows)]))
    for a in CARS + CYCLE:
        cols, rows, tiles, col = block(peek, a)
        for t in [tiles] if a not in CYCLE else [[tiles[0] & ~0x40], [tiles[0] | 0x40]]:
            figs.append(('vehicles', t[0], 8 * cols, 8 * rows, idx(col), [(8 * c, y, b + y) for c, b in enumerate(t) for y in range(8 * rows)]))
    comps, seen = [], set()
    for group, base, w, h, d, cells in figs:
        if base in seen:
            continue
        seen.add(base)
        px = [(x + b, y, '%04X' % a, b, on, d * on) for x, y, a in cells for b in range(8) for on in (peek(a) >> (7 - b) & 1,)]
        comps.append({'group': group, 'count': 1, 'parts': [
            {'id': '%s-%04X' % (group, base), 'size': 8, 'w': w, 'h': h, 'dx': 0, 'dy': 0, 'dmir': 0, 'pixels': px,
             'entries': {'%04X' % a: [peek(a), 0] for _, _, a in cells}}]})
    return coloursheet.write(comps, stem + '_PAINTING_SPRITES.png', stem + '_PAINTING_SPRITES_layout.json', rgb,
                             colours=colours, unique=True, paint_clear=True, identity=colour_identity(peek))


# ---- the patch ----------------------------------------------------------------------------------------------------------

class Patch:
    name = 'Trashman: people and vehicles -> hardware sprites (hooks in free RAM, state page at slot 0, bare ground in the vehicles\' tiles)'

    def __init__(self, ring=True, cmap=None, skip=(), page_code=None, ram_code=None, tables=None, bare=True, pave=True):
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.ram_code = ram_code or bytes.fromhex(h['ram'])
        self.page_code = page_code or bytes.fromhex(h['page'])
        self.ring, self.cmap, self.skip, self.tables = ring, cmap, skip, tables or {}
        self.bare, self.pave = bare, pave
        self.stub_extra, self.setup_call = bytes.fromhex(h['setup']), self.syms['setup']
        self.uses_printer_buffer = False
        self.hook_page_data, self.extra_banks = b'', {}
        s, w = self.syms, lambda v: v.to_bytes(2, 'little')
        call = lambda name, sym: (S(name), T.expected(name)[:3], b'\xCD' + w(s[sym]))
        self.sites = [call('local.dustman.plot', 's_person'), call('local.dog.plot', 's_person'),
                      call('local.pass.vehicles', 's_frame'), call('local.flip.redraw', 's_flip'),
                      call('local.flip.columns', 's_redraw'), call('local.flip.dustman', 's_newman'),
                      call('local.start.clear', 's_hide'), call('local.text.clear', 's_cut'),
                      call('local.play.left', 's_left'), call('local.flash.draw', 's_flash'),
                      (STORE, T.expected('plotter.write')[:1], b'\0'), (INK, T.expected('attr.writer')[:1], b'\0')]
        self.sites = [v for v in self.sites if v[0] not in skip]

    def ground(self, peek):
        g = ground(peek) if self.bare else {}
        return [(a, None, d if self.pave else bytes(len(d))) for a, d in g.items()]

    def apply(self, snap):
        if snap.is128:
            raise ValueError('the Trashman patch expects the 48K snapshot')
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        bad = T.check(_View(ram))
        if bad:
            raise ValueError('not the Trashman dump: site %s holds %s, expected %s' % (bad[0][0], bad[0][2], bad[0][1]))
        orig = bytes(RAM) + bytes(ram)
        peek = orig.__getitem__
        cmap = load_colours() if self.cmap is None else self.cmap
        check_colours(peek, cmap)
        for a, old, new in self.sites + [(STUBS, None, self.ram_code)] + self.ground(peek):
            if old is not None and orig[a:a + len(old)] != old:
                raise ValueError('unexpected code at %04X' % a)
            ram[a - RAM:a - RAM + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = (bytes(ram[k * RAM:(k + 1) * RAM]) for k in range(3))
        page = bytearray(page_tables(peek) + self.page_code)
        for a, v in self.tables.items():
            page[a] = v
        self.hook_page_data = bytes(page)
        self.extra_banks = image_banks(peek, cmap, self.ring)
        self.own = [(a, bytes(new)) for a, _, new in self.sites + self.ground(peek)] + [(STUBS, self.ram_code)]


def build(z80, out, name, say, patch=None):
    """One .nex and its two boot checks -> (path, clean?)."""
    from . import z80tonex as zt
    from .nextboot import check
    path = os.path.join(out, name + '.nex')
    conv = zt.convert(z80, path, None, True, quiet=True, patch=patch)
    tail = (conv[1], conv[1] + len(conv[2]))
    unused = (hwaddr.PRINTER_BUFFER, hwaddr.PRINTER_BUFFER + 256)      # NEXLOAD fills it; the game never touches it (notes: the scan)
    bad = check(path, z80, patch, tail) + check(path, z80, patch, unused, nexload=True)
    if patch is not None and not tail[1] <= STUBS:
        bad.append(('the start-up tail reaches the hooks', '%04X' % tail[1]))
    say('%-10s: %s  %s  boot %s' % ('Plain' if patch is None else 'Sprites' if patch.ring else 'Toggle', os.path.basename(path),
                                     hashlib.md5(open(path, 'rb').read()).hexdigest(), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
    return path, not bad


# ---- the patched machine --------------------------------------------------------------------------------------------------

RT, RPC, RSP = 25, 24, 12               # not-address: SkoolKit register indexes: T, PC, SP
SCREEN_ALL = (hwaddr.SCREEN, hwaddr.ATTR + hwaddr.ATTR_SIZE)      # what the build's machine keeps as its own
STACK = 64                              # not-address: bytes below SP a hook may leave different
FULL = (1 << 256) - 1


class _Nm(hooklib.NextModel):
    """NextModel with slots 0 and 1: the state page and the image pages; keys come from the recording's list."""

    def __init__(self, sim, patch):
        from .build import rom48
        self.rom, self.slot = bytes(rom48()), [0xFF, 0xFF]
        self.pages = {STATE: bytearray(patch.hook_page_data.ljust(0x2000, b'\0'))}
        for b, d in patch.extra_banks.items():
            for k in (0, 1):
                self.pages[2 * b + k] = bytearray(d[0x2000 * k:0x2000 * (k + 1)])     # not-address: 8K pages
        self.ins, self.pal, self.starved = collections.deque(), {}, 0
        hooklib.NextModel.__init__(self, sim)

    def nextreg(self, reg, v):
        k = reg - hwaddr.NR_MMU0
        if k in (0, 1):
            m, lo = self.sim.memory, 0x2000 * k             # not-address: 8K slots
            if self.slot[k] in self.pages:
                self.pages[self.slot[k]][:] = m[lo:lo + 0x2000]
            m[lo:lo + 0x2000] = self.pages[v] if v in self.pages else self.rom[lo:lo + 0x2000]
            self.slot[k] = v
        elif reg == 0x41:
            i = self.nr.get(0x40, 0)
            self.pal[i] = v
            self.nr[0x40] = i + 1 & 255
        hooklib.NextModel.nextreg(self, reg, v)

    def read_port(self, regs, port):
        if port in (hwaddr.PORT_NEXT_REG_SELECT, hwaddr.PORT_NEXT_REG_DATA):
            return hooklib.NextModel.read_port(self, regs, port)
        if self.ins:
            return self.ins.popleft()
        self.starved += 1
        return 0xFF


class Rig:
    """The patched game: its own memory from event to event, the Next's sprites, the hooks' pages."""

    def __init__(self, patch):
        from .sk import _rw_simulator
        self.patch = patch
        self.sim = _rw_simulator()(bytearray(0x10000), {})
        self.nm = _Nm(self.sim, patch)
        m = self.sim.memory
        m[:RAM] = self.nm.rom
        org = patch.setup_call
        m[org:org + len(patch.stub_extra)] = patch.stub_extra       # the start-up routine itself loads patterns and colours
        hooklib.call(self.sim, org, {RSP: 0xFFE0})      # not-address: a stack for the start-up
        self.own = patch.own                    # patched sites, bare tiles, stubs
        self.cost = collections.defaultdict(list)
        self.low = 0

    def load(self, mem, regs, keep=True):
        """The original's memory and registers; keep: the screen stays this machine's own."""
        m = self.sim.memory
        old = bytes(m[SCREEN_ALL[0]:SCREEN_ALL[1]])
        m[RAM:] = mem[RAM:]
        for lo, d in ([(SCREEN_ALL[0], old)] if keep else []) + self.own:
            m[lo:lo + len(d)] = d
        self.nm.real, self.nm.t_last = self.nm.now(), 0
        self.sim.registers[:] = type(self.sim.registers)(self.sim.registers.typecode, regs) if hasattr(self.sim.registers, 'typecode') else list(regs)
        self.nm.t_last = self.sim.registers[RT]

    def run(self, stops, polls=(), limit=3000000, irq=None):
        """To the first of stops. polls: how often the flash's wait reads the flag before the interrupt sets it, one number a
        wait. irq: hook instructions after which an interrupt is taken."""
        R, ops, m, nm = self.sim.registers, self.sim.opcodes, self.sim.memory, self.nm
        polls, seen, n, k = collections.deque(polls), 0, 0, 0
        hook, t0, sp0 = None, 0, R[RSP]
        lo, hi = STUBS, STUBS + len(self.patch.ram_code)
        while True:
            pc = R[RPC]
            inside = pc < 0x2000 or lo <= pc < hi            # not-address: slot 0
            if inside:
                if hook is None:
                    hook, t0 = pc, nm.now()
                k += 1
                if irq and k in irq:
                    sp = R[RSP] - 2
                    m[sp], m[sp + 1], R[RSP], R[RPC] = pc & 255, pc >> 8, sp, S('irq.handler')
                    while R[RPC] != pc or R[RSP] != sp + 2:
                        ops[m[R[RPC]]]()
            elif hook is not None:
                self.cost[hook].append(nm.now() - t0)
                hook = None
            if pc in stops and n:
                return pc
            if pc == POLL and polls:
                seen += 1
                if seen >= polls[0]:
                    m[FLAG] |= 0x80
                    polls.popleft()
                    seen = 0
            ops[m[pc]]()
            self.low = max(self.low, sp0 - R[RSP])
            n += 1
            if n > limit:
                return None


# ---- pictures compared as 256-bit rows ------------------------------------------------------------------------------------

_ROWS = {}


def _pat_rows(p):
    """A 128-byte 4-bit pattern -> 16 x (figure colour, black body, outline) as 16-bit rows."""
    r = _ROWS.get(p)
    if r is None:
        r = []
        for y in range(16):
            v = [b >> s & 15 for b in p[8 * y:8 * y + 8] for s in (4, 0)]
            r.append(tuple(sum(1 << (15 - x) for x, q in enumerate(v) if f(q)) for f in
                           (lambda q: q == BODY or q > RING, lambda q: q == BLACK, lambda q: q == RING)))
        _ROWS[p] = r
    return r


def layer(nm):
    """The sprite layer in the clip window: 192 lines of [colour, black, outline], the top sprite's pixel."""
    out = [[0, 0, 0] for _ in range(192)]
    for a in nm.attrs:
        if not a[3] & 0x80:
            continue
        n = (a[3] & 63) * 2 + (a[4] >> 6 & 1)
        sh = 256 - 16 - ((a[0] | (a[2] & 1) << 8) - 32)
        for j, row in enumerate(_pat_rows(bytes(nm.pattern[128 * n:128 * n + 128]))):
            y = a[1] - 32 + j
            if TOP <= y < BOTTOM and any(row):
                row = [(v << sh if sh >= 0 else v >> -sh) & FULL for v in row]
                occ = ~(row[0] | row[1] | row[2])
                out[y] = [q & occ | v for q, v in zip(out[y], row)]
    return out


def _line(m, y):
    a = hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
    return int.from_bytes(m[a:a + 32], 'big')


def _hidden(m, y):
    """The cells of screen line y whose vehicle the game leaves undrawn under a person (map flag bit 7 off), as a row mask."""
    r, row = MAP + 64 * ((y >> 3) - 2), 0
    for c in range(COLUMNS[0], COLUMNS[-1] + 1):
        if not m[r + 2 * c + 1] & 0x80:
            row |= 0xFF << 8 * (31 - c)
    return row


def _cleared(m):
    """{line: row mask} of the pixels the game's own masks clear round the two people: wider than the outline at some corners."""
    out = collections.defaultdict(int)
    for a in (DOG, DUST):
        rows, cols, p = m[a + 10], m[a + 11], m[a + 14] | m[a + 15] << 8
        x, top = m[a + 8] & 31, (m[a + 9] & 24) * 8 + (m[a + 8] >> 5) * 8
        if rows <= 3 and cols <= 2:
            for k in range(cols):
                for y in range(8 * rows):
                    out[top + y] |= (m[p + 16 * rows * k + 2 * y] ^ 0xFF) << 8 * (31 - x - k) if x + k < 32 else 0
    return out


def _cut_dog(m):
    """{line: row mask} of the dog's cells the dustman's own redraw goes over: the original puts the street back under his old
    place, and draws him, after the dog, so it cuts pieces out of the dog there; the sprite stays whole."""
    out = collections.defaultdict(int)
    if m[DOG + 23] & 0x0A != 8:                          # not-address: drawn: bit 3 on, bit 1 off
        return out
    box = lambda lo, hi, rows, cols: {(x, y) for x in range(lo & 31, (lo & 31) + cols) for y in range((hi & 24) + (lo >> 5), (hi & 24) + (lo >> 5) + rows)}
    dog = box(m[DOG + 8], m[DOG + 9], m[DOG + 10], m[DOG + 11])
    for x, y in dog & (box(m[DUST + 1], m[DUST + 2], m[DUST + 3], m[DUST + 4]) | box(m[DUST + 8], m[DUST + 9], m[DUST + 10], m[DUST + 11])):
        for k in range(8):
            out[8 * y + k] |= 0xFF << 8 * (31 - x)
    return out


def _run_over(m):
    """{line: row mask} of a person's cells a moving vehicle is drawn over: right after a street flip the game has not yet marked
    them in its map (flag bit 7 still on), so its redraw goes over the man for one frame; the sprite stays in front."""
    out = collections.defaultdict(int)
    man = {(x, y) for a in (DOG, DUST) if m[a + 10] <= 3 and m[a + 11] <= 2
           for x in range(m[a + 8] & 31, (m[a + 8] & 31) + m[a + 11])
           for y in range((m[a + 9] & 24) + (m[a + 8] >> 5), (m[a + 9] & 24) + (m[a + 8] >> 5) + m[a + 10])}
    for k in range(NMOVE):
        r = m[VEH + VREC * k:VEH + VREC * (k + 1)]
        x0, y0 = r[5] & 31, r[5] >> 5 | (r[6] & 3) << 3
        for x, y in man if r[0] < r[11] else ():
            if x0 <= x < x0 + r[4] and y0 <= y < y0 + r[3] and m[MAP + 64 * (y - 2) + 2 * x + 1] & 0x80:
                for j in range(8):
                    out[8 * y + j] |= 0xFF << 8 * (31 - x)
    return out


def compare(om, pm, nm, c):
    """The original's drawn screen against the build's with its sprites -> [failure]. Outside the sprites the same pixels (but
    for scenery at the corners the game's mask cleared and the 1-pixel outline does not); under a figure colour the original's
    ink, under its black body the original's paper. Cells hidden under a person, the dog's under the man
    and a person's under a vehicle (_run_over) are left out."""
    lay, bad, clr, cut = layer(nm), collections.Counter(), _cleared(om), _cut_dog(om)
    c['moments the man\'s redraw cuts the dog'] += bool(cut)
    for y, q in _run_over(om).items():
        cut[y] |= q
        c['lines of a person a vehicle is drawn over after a flip'] += 1
    for y in range(192):
        o, p = _line(om, y), _line(pm, y)
        if not TOP <= y < BOTTOM:
            if o != p:
                bad['a text line differs'] += 1
            continue
        col, blk, ring = lay[y]
        if o == p and not col | blk | ring:
            continue
        hid = ~(_hidden(om, y) | cut[y]) if col | blk or o != p else FULL
        occ = col | blk | ring
        c['figure pixels compared'] += bin(col & hid).count('1')
        for what, d in (('scenery pixels differ or a figure pixel no sprite covers', (o ^ p) & ~occ & ~(clr[y] & p & ~o)), ('sprite colour where the original has paper', col & ~o),
                        ('black body where the original has ink', blk & o)):
            d &= hid
            if d:
                bad[what] += bin(d).count('1')
    return bad


def still(drawn, om, pm, nm, c, text=False):
    """The picture the game left standing (drawn: the memory when it was drawn) in the original's memory om and in the build's
    after a hook: the same street, the vehicles painted on the build's own screen, no vehicle sprite over them; text: the
    middle third is cleared, so no person's line stands there. -> [failure]"""
    m = bytearray(drawn)
    m[SCREEN_ALL[0]:SCREEN_ALL[1]] = om[SCREEN_ALL[0]:SCREEN_ALL[1]]
    bad = compare(m, pm, nm, c)
    n = sum(1 for a in nm.attrs[:DOG_SPR] if a[3] & 0x80)
    if n:
        bad['vehicle sprites over a standing picture'] = n
    if text and any(any(q) for q in layer(nm)[TEXT[0]:TEXT[-1] + 1]):
        bad['a person over a text'] = 1
    c['standing pictures compared'] += 1
    return bad


def colour_cells(om, pm, c):
    """The street's colour cells: the build's own scenery colour wherever a cell shows a pixel. -> [failure]"""
    bad, under = 0, set()
    for a in (DOG, DUST):                               # the cells the game would ink for a person, told or not from the scenery's
        x, y = om[a + 8] & 31, (om[a + 9] & 24) + (om[a + 8] >> 5)
        if om[a + 10] <= 3 and om[a + 11] <= 2:
            under.update((x + i, y + j) for i in range(om[a + 11]) for j in range(om[a + 10]))
    for r in range(TOP // 8, BOTTOM // 8):
        a, q = hwaddr.ATTR + 32 * r, CMAP + 32 * (r - 2)
        oa, pa = om[a:a + 32], pm[a:a + 32]
        for x in range(32):
            c['cells checked'] += 1
            if oa[x] == pa[x] and (x, r) not in under:
                continue
            want = om[q + x] & 0x7F
            c['cells the original gives a figure colour'] += oa[x] & 0x3F != want & 0x3F or oa[x] != pa[x]
            if pa[x] & 0x3F != want & 0x3F and any(pm[hwaddr.SCREEN | (r & 24) << 8 | (r & 7) << 5 | x | k << 8] for k in range(8)):
                bad += 1
    c['cells still holding a figure colour'] += bad
    return bad


def expected_colours(m):
    """[(first sprite, colour)] of the figures the records put on the street (the people's hiding is the caller's)."""
    out = []
    for k in range(NVEH):
        a = VEH + VREC * k
        if m[a] < m[a + 11]:
            out.append((NPAT * k, block(m.__getitem__, m[a + 9] | m[a + 10] << 8)[3]))
    return out


def left_over(om, pm, before):
    """What of a figure is still on the build's own screen, where its sprites would hide it: a car's cells that show a pixel, and
    cells under the two people that do not show the street's tile. A cell as it was at the last moment (before) is none: the
    game changed a bin or a gate in its map and has not drawn it yet. -> count"""
    bad = 0
    cell = lambda x, y: [hwaddr.SCREEN | (y & 24) << 8 | (y & 7) << 5 | x | k << 8 for k in range(8)]
    for k in range(NVEH):
        r = om[VEH + VREC * k:VEH + VREC * (k + 1)]
        if r[0] < r[11] and r[4] == 2:                   # two cells wide: a car or the lorry, on black road
            x, y = r[5] & 31, r[5] >> 5 | (r[6] & 3) << 3
            bad += sum(any(pm[b] for b in cell(x + i, y + j)) for i in (0, 1) for j in range(r[3]))
    for a in (DOG, DUST):
        x, y, w = om[a + 8] & 31, (om[a + 9] & 24) + (om[a + 8] >> 5), om[a + 11]
        for r in range(y, y + om[a + 10]) if om[a + 10] <= 3 and w <= 2 else ():
            for c in range(x, min(x + w, 32)):
                q = MAP + 64 * (r - 2) + 2 * c
                if 2 <= r < 22:
                    t = pm[q] | (pm[q + 1] | 0x80) << 8
                    at = cell(c, r)
                    bad += any(pm[b] != pm[t + k] for k, b in enumerate(at)) and any(pm[b] != before[b] for b in at)
    return bad


def memory_differs(rig, om, regs):
    """RAM the build may not change, the tile map included: all but the screen, its own bytes, 64 below SP, the handler's bit."""
    pm = bytearray(rig.sim.memory)
    om = bytearray(om)
    sp = regs[RSP]
    for lo, hi in (SCREEN_ALL, (sp - STACK, sp)):
        om[lo:hi] = pm[lo:hi]
    for a, new in rig.own:
        om[a:a + len(new)] = pm[a:a + len(new)]
    om[FLAG] = om[FLAG] & 0x7F | pm[FLAG] & 0x80
    return [a for a in range(RAM, 0x10000) if om[a] != pm[a]] if om[RAM:] != pm[RAM:] else []


def shown(nm):
    return sum(1 for a in nm.attrs if a[3] & 0x80)


def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the original; the patched game plays the same street beside it from its start (0xB0A1), pass by pass, with the
    same key reads: its own screen, tile map and sprites carry over, everything else is compared at the end of every pass and
    then taken from the original again. At the drawn point the two pictures are compared pixel by pixel, and the colour cells.
    -> (Counter, examples[, states]); failures end in '!'."""
    from . import rzx as RZ
    c, ex, states = collections.Counter(), collections.defaultdict(list), []
    rig, st, seen_col = Rig(patch), {'frame': 0, 'from': None, 'drawn': None, 'n': 0, 'polls': [], 'poll': 0, 'irq': 0, 'flip': None, 'street': None, 'before': None, 'last': None, 'left': False}, {}
    nm, ports = rig.nm, []
    after_in = in_points()

    def fail(k, info=''):
        c[k + '!'] += 1
        if len(ex[k]) < 4:
            ex[k].append((st['frame'], info))

    def moment(om):
        pm = rig.sim.memory
        c['pictures compared'] += 1
        for k, v in compare(om, pm, nm, c).items():
            fail(k, v)
        over = left_over(om, pm, st['before'] or pm)
        st['before'] = bytes(pm)
        if over:
            fail('a figure is still on the build\'s own screen or map', over)
        if colour_cells(om, pm, c):
            fail('a visible cell of the build holds a figure colour')
        shows = expected_colours(om)
        for first, col in shows:
            if any(nm.attrs[first + k][2] >> 4 != col for k in range(NPAT)):
                fail('a vehicle sprite in another colour than its block', (first, col))
        c['vehicles shown'] += len(shows)
        c['most sprites'] = max(c['most sprites'], shown(nm))
        for first, a in ((DOG_SPR, DOG), (DUST_SPR, DUST)):
            if nm.attrs[first][3] & 0x80:
                name = 'dustman' if a == DUST else 'dog'
                c['%s shown' % name] += 1
                col = nm.attrs[first][2] >> 4
                if om[a + 18] == 7 and seen_col.setdefault(name, col) != col:
                    fail('a figure changed colour between moments', (name, col))

    def stand(om, text=False):
        for k, v in still(st['last'], om, rig.sim.memory, nm, c, text).items():
            fail('left standing: ' + k, v)

    def flip():
        """A street flip inside the pass: the old picture up to the redraw, then the whole new street, before any person."""
        if rig.run((FLIPPED,)) is None:
            return fail('the build never reached the flip')
        if st['drawn'] is not None:
            stand(st['flip'])
        if rig.run((STREET,)) is None:
            return fail('the build never redrew the street')
        n = sum(_line(st['street'], y) != _line(rig.sim.memory, y) for y in range(192))
        if n or shown(nm):
            fail('a redrawn street differs', (n, shown(nm)))
        c['redrawn streets compared'] += 1

    def text(om):
        """What the game writes in a text (the middle third, the lines outside the street) put on the build's screen too."""
        for y in [*range(TOP), *TEXT, *range(BOTTOM, 192)]:
            for a, n in ((hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2, 32), (hwaddr.ATTR + 32 * (y >> 3), 32)):
                rig.sim.memory[a:a + n] = om[a:a + n]

    def end(om, regs, pc):
        """The build's machine run over the pass the original just ended."""
        st['n'] += 1
        nm.ins = collections.deque(ports)
        nm.starved = 0
        nm.nr[7] = speed = st['n'] & 3 if st['drawn'] else 0        # every pass at another CPU speed: each hook gives it back
        if st['drawn'] is not None:
            got = rig.run((DRAWN,))
            if got is None:
                return fail('the build never reached the drawn point')
            moment(st['drawn'])
            st['last'] = st['drawn']
        elif st['from'] == START and (rig.run((WIPED,)) is None or shown(nm)):
            fail('sprites left on at a new street', shown(nm))
        if st['flip']:
            flip()
        got = rig.run((PASS, LEFT), st['polls'])
        if got != pc:
            return fail('the build ended the pass elsewhere', (got, pc))
        R = rig.sim.registers
        diff = [i for i in (hooklib.CMP if st['irq'] else CMP) if R[i] != regs[i]]     # an interrupt's own fetches move R
        c['passes with R compared'] += not st['irq']
        if st['flip'] and diff == [0]:       # after a flip the pass ends from the plotter: A is its last screen byte (a car's or
            c['flips that end with another screen byte in A'] += 1      # the road's), and the wait loads A anew at once
            diff = []
        if diff:
            fail('registers differ at the end of a pass', (diff, [regs[i] for i in diff], [R[i] for i in diff]))
        md = memory_differs(rig, om, regs)
        if md:
            fail('memory differs at the end of a pass', (len(md), ['%04X' % a for a in md[:6]]))
        if nm.ins or nm.starved:
            fail('the build read the keys another number of times', (len(nm.ins), nm.starved))
        if nm.nr[7] != speed:
            fail('speed not given back', (speed, nm.nr[7]))
        if nm.slot != [0xFF, 0xFF]:
            fail('a hook page left in', nm.slot)
        if nm.pages[STATE][V_BAD]:
            fail('a picture or vehicle not in the tables')
            nm.pages[STATE][V_BAD] = 0
        if nm.c['upload into a shown pattern!']:
            fail('a pattern written while a sprite shows it', nm.c['upload into a shown pattern!'])
            nm.c['upload into a shown pattern!'] = 0
        c['passes'] += 1

    def on_pc(pc, sim):
        if pc in after_in:
            if st['from']:
                ports.append(sim.registers[after_in[pc]])
            return
        if pc == HANDLER:
            st['irq'] += 1
            return
        if pc == POLL:
            st['poll'] += 1
            return
        if pc == POLLED:
            st['polls'].append(st['poll'])
            st['poll'] = 0
            return
        if pc in (DRAWN, FLIP, STREET):
            if st['from']:
                st[{DRAWN: 'drawn', FLIP: 'flip', STREET: 'street'}[pc]] = bytes(sim.memory)
                c['street flips'] += pc == FLIP
            return
        if pc in (CLEAR, CLEARED):
            if st['left']:
                om = bytes(sim.memory)
                if pc == CLEAR:
                    text(om)
                    rig.load(om, list(sim.registers))
                    if rig.run((CLEARED,)) is None:
                        fail('the build never cleared a text\'s third')
                else:
                    stand(om, True)
            return
        om, regs = bytes(sim.memory), list(sim.registers)
        if pc in (PASS, LEFT) and st['from']:
            end(om, regs, pc)
            if pc == LEFT:
                rig.run((LEFT + 3,))
                c['streets left'] += 1
                stand(om)
                st['left'] = True
            st['from'] = None
        elif pc == START or (pc == DRAW and st['live']):
            if pc == START and st['left']:               # the texts are over: the street above and below them still stands
                text(om)
                stand(om, True)
            rig.load(om, regs, keep=pc == DRAW or st['left'])
            st['left'] = False
            st['from'], st['drawn'] = pc, None
            ports.clear()
            st['polls'], st['poll'], st['irq'], st['flip'] = [], 0, 0, None
            c['streets started'] += pc == START
            if collect and pc == DRAW and (st['n'] % 97 == 5) and len(states) < collect:
                states.append((om, regs, bytes(rig.sim.memory)))
        st['live'] = pc != LEFT and (pc == START or st['live'])
    st['live'] = False

    def frame_end(sim):
        st['frame'] += 1
        if progress and st['frame'] % 5000 == 0:
            progress(st['frame'], c)
    fc, err = RZ.trace(rzx_path, {PASS, DRAW, DRAWN, START, LEFT, POLL, POLLED, FLIP, STREET, CLEAR, CLEARED, HANDLER} | set(after_in), on_pc, stop=stop, on_frame_end=frame_end)
    if err:
        fail('replay stopped: %s' % err)
    c['frames'] = fc
    if c['passes'] > 100 and c['passes with R compared'] * 2 < c['passes']:
        fail('R hardly compared', c['passes with R compared'])
    if rig.low > STACK:
        fail('hook stack too deep', rig.low)
    names = {v: k for k, v in patch.syms.items()}
    c.update({'T a call, %s: mean' % names.get(k, '%04X' % k): int(sum(v) / len(v)) for k, v in rig.cost.items()})
    c.update({'T a call, %s: most' % names.get(k, '%04X' % k): int(max(v)) for k, v in rig.cost.items()})
    c.update({'calls, %s' % names.get(k, '%04X' % k): len(v) for k, v in rig.cost.items()})
    c['pattern bytes uploaded'] = nm.c['pattern bytes']
    return (c, dict(ex), states) if collect else (c, dict(ex))


def in_points():
    """{address after a port read of the street's key routines: the register it filled (A)}."""
    return {S('local.port_in%d' % k) + 2: 0 for k in range(1, 5)}


# ---- unit cases and broken builds ------------------------------------------------------------------------------------------

def _pair(patch, state):
    """The original's and the build's machine at one collected moment, the street's screen and map emptied: (Simulator, Rig)."""
    from .sk import _rw_simulator
    om, regs, _ = state
    mem = bytearray(om)
    mem[hwaddr.SCREEN:hwaddr.ATTR] = bytes(hwaddr.ATTR - hwaddr.SCREEN)
    mem[MAP:MAP_END] = S('local.tile.black').to_bytes(2, 'little') * ((MAP_END - MAP) // 2)
    for k in range(NVEH):
        mem[VEH + VREC * k] = mem[VEH + VREC * k + 11] = 0
    mem[DOG + 23] &= ~8
    o = _rw_simulator()(mem, {})
    o.registers[:] = type(o.registers)(o.registers.typecode, regs) if hasattr(o.registers, 'typecode') else list(regs)
    o.set_tracer(_NoPorts())
    rig = Rig(patch)
    return o, rig


class _NoPorts:
    def read_port(self, regs, port):
        return 0xFF

    def write_port(self, regs, port, value, *x):
        pass


def _to(sim, pc, stop, ix):
    """The original from pc (a CALL site) to stop, IX given."""
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    R[RPC], R[8], R[9] = pc, ix >> 8, ix & 255
    n = 0
    while R[RPC] != stop:
        ops[m[R[RPC]]]()
        n += 1
        if n > 200000:                                       # not-address: instruction budget
            raise RuntimeError('unit case: %04X never reached' % stop)


def picture_cases(patch, state):
    """Every picture of the two people's tables with every setting of the hidden-cell flags, drawn by the original's plotter on
    an empty screen and by the build: the ink exactly, the body inside the game's mask, the outline by the rule."""
    c = collections.Counter()
    o, rig = _pair(patch, state)
    base, regs = bytes(o.memory), list(o.registers)
    peek = base.__getitem__
    for n, pic in enumerate(pictures(peek)):
        p, cols, rows, _, _, _ = pic
        dust = n < sum(3 if peek(T_DUST + d + 1) == 2 else 1 for d in DUST_AT)
        rec, site = (DUST, S('local.dustman.plot')) if dust else (DOG, S('local.dog.plot'))
        for flags in (0, 0x80, 0x40, 0xC0) if cols == 2 else (0, 0x80):
            m = bytearray(base)
            r, x = 10, 11 + n % 3                            # not-address: cells: a place on the street
            m[rec + 8:rec + 12] = bytes([(r & 7) << 5 | x, hwaddr.SCREEN >> 8 | r & 24, rows, cols])
            m[rec + 14:rec + 16], m[rec + 18] = p.to_bytes(2, 'little'), 7
            m[rec + 22], m[rec + 23] = 16 * rows, flags | (8 if rec == DOG else 0)
            o.memory[:] = m
            rig.load(m, regs, keep=False)
            _to(o, site, site + 3, rec)
            R = rig.sim.registers
            R[RPC], R[8], R[9] = site, rec >> 8, rec & 255
            rig.run((site + 3,))
            c['cases'] += 1
            if o.memory[rec:rec + 24] != rig.sim.memory[rec:rec + 24]:
                c['picture %04X: the record differs!' % p] += 1
            R[RPC] = S('local.pass.vehicles')
            rig.run((DRAWN,))
            lay, k = layer(rig.nm), _cleared(m)
            for y in range(TOP, BOTTOM):
                if lay[y][0] != _line(o.memory, y) or lay[y][1] & ~k[y]:
                    c['picture %04X, flags %02X: unlike the plotter\'s!' % (p, flags)] += 1
                    break
            body = {(255 - b, y) for y in range(192) for q in lay[y][:2] for b in range(256) if q >> b & 1}
            ring = {(255 - b, y) for y in range(192) for b in range(256) if lay[y][2] >> b & 1}
            if not flags and cols == pic[4] and ring != (figoutline.outline(body) if patch.ring else set()):     # a cut figure keeps its cut line
                c['picture %04X: an outline pixel off the rule!' % p] += 1
            if rig.nm.pages[STATE][V_BAD] or shown(rig.nm) != 4:
                c['picture %04X: not shown!' % p] += 1
    return c


def vehicle_cases(patch, state, step=1):
    """Every vehicle block at every row of the street and three pixel offsets: placed and drawn by the original's own routines
    on an empty street, and by the build; the pictures compared as in the replay."""
    c = collections.Counter()
    o, rig = _pair(patch, state)
    base, regs = bytearray(o.memory), list(o.registers)
    site, colours = S('local.vehicle.place'), S('local.vehicles.draw')
    pave = {a: ground(base.__getitem__)[block(base.__getitem__, a)[2][0] & ~0x40] for a in CYCLE}
    for n, a in enumerate(CARS + CYCLE):
        cols, rows, _, _ = block(base.__getitem__, a)
        slot = 5 if a in CYCLE else 0
        rec = VEH + VREC * slot
        for at in range(0, 19 + rows):
            for off in (0, 3, 6) if (at + n) % 2 else (1, 4, 7):
                if (3 * at + off) % step:
                    continue
                m = bytearray(base)
                x = {0: 11, 1: 10, 2: 20, 3: 20, 4: 21}[CYCLE.index(a)] if a in CYCLE else 13    # not-address: columns
                m[rec:rec + VREC] = bytes([at, 0, 0, 0, cols, x, 0, off, 1, a & 255, a >> 8, 19 + rows, rows])
                o.memory[:] = m
                rig.load(m, regs, keep=False)
                ret = regs[RSP] - 2
                for q in (o.memory, rig.sim.memory):
                    q[ret], q[ret + 1] = DRAWN & 255, DRAWN >> 8
                    if a in CYCLE:                           # the street under a cyclist: his pavement column
                        for y in range(TOP, BOTTOM):
                            q[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x] = pave[a][y & 1]
                for sim, go in ((o, None), (rig.sim, rig)):
                    R = sim.registers
                    R[RSP] = ret
                    if go is None:
                        _to(sim, site, DRAWN, rec)
                    else:
                        R[RPC], R[8], R[9] = site, rec >> 8, rec & 255
                        go.run((DRAWN,))
                    if a in CYCLE:                           # the game's choice of his picture (0xBD36)
                        for r in range(sim.memory[rec + 3]):
                            w = MAP + 64 * (sim.memory[rec + 5] >> 5 | (sim.memory[rec + 6] & 3) << 3) - 128 + 2 * x + 64 * r
                            sim.memory[w] = sim.memory[w] & ~0x40 | (0x40 if off & 1 else 0)
                    if go is None:
                        _to(sim, S('local.pass.vehicles'), DRAWN, rec)
                    else:
                        R[RPC] = S('local.pass.vehicles')
                        go.run((DRAWN,))
                c['cases'] += 1
                for k, v in compare(o.memory, rig.sim.memory, rig.nm, collections.Counter()).items():
                    c['vehicle %04X: %s!' % (a, k)] += 1
                if o.memory[MAP:MAP_END] != rig.sim.memory[MAP:MAP_END]:
                    c['vehicle %04X: the map differs!' % a] += 1
                if left_over(o.memory, rig.sim.memory, rig.sim.memory):
                    c['vehicle %04X: still on the build\'s own screen!' % a] += 1
                if rig.nm.pages[STATE][V_BAD]:
                    c['vehicle %04X: not in the table!' % a] += 1
    return c


def hide_unit(patch, states):
    """The hook that ends a picture (a new street clears the screen), entered with every sprite shown, at the four speeds."""
    after = {WIPE: WIPED}
    rig = Rig(patch)

    def run(pc, st, speed):
        rig.load(st[0], st[1], keep=False)
        rig.sim.registers[15] = 0x91                         # not-address: an R with bit 7 on
        for a in rig.nm.attrs[:NSPR]:
            a[3] |= 0xC0
        rig.nm._shown, rig.nm.nr[7] = None, speed
        rig.sim.registers[RPC] = pc
        got = rig.run((after[pc],))
        fl = [] if got is not None and rig.nm.nr[7] == speed and rig.nm.slot == [0xFF, 0xFF] else ['speed, page or way out']
        return fl, [n for n, a in enumerate(rig.nm.attrs) if a[3] & 0x80]
    c = hooklib.hide_cases(states, {WIPE: 'new street'}, run)
    c['hide cases'] = sum(v for k, v in c.items() if k.endswith((' ok', ' FAIL!')))
    return c


def irq_cases(patch, state, n=24):
    """The game's interrupt taken at n places inside the frame's hooks: sprites, patterns, memory and registers the same."""
    c, rnd, want = collections.Counter(), random.Random(84), None
    for k in range(n + 1):
        rig = Rig(patch)
        rig.load(state[0], state[1], keep=False)
        at = set(rnd.sample(range(1, 2600), 3)) if k else set()   # not-address: hook instructions of a pass
        rig.run((DRAWN,), irq=at)
        m = bytearray(rig.sim.memory)
        m[FLAG] &= 0x7F
        sp = state[1][RSP]
        m[sp - STACK:sp] = bytes(STACK)
        got = ([list(a) for a in rig.nm.attrs], bytes(rig.nm.pattern), bytes(m), [rig.sim.registers[i] for i in hooklib.CMP])      # R: the handler's own fetches inside a hook are not counted
        want = want or got
        c['interrupt cases'] += bool(k)
        if got != want:
            c['an interrupt in a hook changed the result!'] += 1
    return c


def flash_cases(patch, state):
    """The accident's flash (no recording has one): the dustman's record in the game's red and white, his redraw called from the
    flash's own CALL: the sprite in that colour at once, the record as the original leaves it, a dog on show left on show."""
    c = collections.Counter()
    for ink, want in ((0x42, 10), (0x47, 15)):           # not-address: ink bytes: bright red, bright white
        for dog in (False, True):
            o, rig = _pair(patch, state)
            m = bytearray(o.memory)
            m[DUST + 18], m[DOG + 23] = 7, m[DOG + 23] & ~8
            if dog:                                      # standing on the grass, two rows, one column
                m[DOG + 8:DOG + 12], m[DOG + 14:DOG + 16], m[DOG + 22] = bytes([0x42, 0x48, 2, 1]), m[T_DOG + 10:T_DOG + 12], 32
                m[DOG + 18], m[DOG + 23] = 7, 8
                m[DOG + 1:DOG + 7] = m[DOG + 8:DOG + 10] + bytes([2, 1, 0x42, 0x59])
            rig.load(m, state[1], keep=False)
            rig.run((DRAWN,))
            for q in (o, rig.sim):
                q.memory[RAM:] = rig.sim.memory[RAM:] if q is o else q.memory[RAM:]
                q.memory[DUST + 18] = ink
                q.memory[hwaddr.ATTR:SCREEN_ALL[1]] = bytes([4]) * hwaddr.ATTR_SIZE      # a green street, on show and in the game's map
                q.memory[CMAP:CMAP + 32 * 20] = bytes([4]) * 640
            for a, new in patch.own:
                o.memory[a:a + len(new)] = state[0][a:a + len(new)]
            o.memory[STUBS:STUBS + len(patch.ram_code)] = state[0][STUBS:STUBS + len(patch.ram_code)]
            _to(o, FLASH, FLASH + 3, DUST)
            rig.sim.registers[RPC] = FLASH
            rig.run((FLASH + 3,))
            at = rig.nm.attrs
            c['cases'] += 1
            if at[DUST_SPR][2] >> 4 != want or not at[DUST_SPR][3] & 0x80:
                c['the flash is not shown in its colour!'] += 1
            inked = [sum(v != 4 for v in q.memory[hwaddr.ATTR:SCREEN_ALL[1]]) for q in (o, rig.sim)]
            if not inked[0]:
                c['the original inked no cell: nothing tested!'] += 1
            if inked[1]:
                c['a person\'s ink reached the colour cells!'] += 1
            if bool(at[DOG_SPR][3] & 0x80) != dog:
                c['the dog did not stay as he was!'] += 1
            if o.memory[DOG:DUST + 25] != rig.sim.memory[DOG:DUST + 25]:
                c['a record differs after the flash\'s redraw!'] += 1
    return c


def still_cases(patch, state, step=1):
    """Every place where the game leaves its picture standing: vehicles of every kind and the dustman at every height, drawn by
    both machines; then play left (every third time after the accident's flash) and the middle third cleared for a text, or a
    street flip and its redraw. The two pictures compared as in the replay, the registers with R, the four CPU speeds."""
    c, rnd = collections.Counter(), random.Random(1984)
    o, rig = _pair(patch, state)
    base, regs = bytearray(o.memory), list(o.registers)
    peek = base.__getitem__
    pave = {a: ground(peek)[block(peek, a)[2][0] & ~0x40] for a in CYCLE}
    place = S('local.vehicle.place')

    def both(name, pc, stop, speed, irq=None, **r):
        for sim in (o, rig.sim):
            sim.registers[RPC] = pc
            for i, v in r.items():
                sim.registers[int(i[1:])] = v
        rig.nm.nr[7] = speed
        ops, m, n = o.opcodes, o.memory, 0
        while o.registers[RPC] != stop or not n:
            ops[m[o.registers[RPC]]]()
            n += 1
        ok = rig.run((stop,), irq=irq) is not None
        if irq:
            o.registers[15] = rig.sim.registers[15]          # not-address: R: the handler's own fetches
        if not ok or rig.nm.nr[7] != speed or rig.nm.slot != [0xFF, 0xFF]:
            c['%s: way out, speed or page!' % name] += 1
        d = [i for i in CMP if i != 1 and o.registers[i] != rig.sim.registers[i] and not (name == 'redraw' and i == 0)]      # the redraw's A and F are loaded anew at once
        if d:
            c['%s: registers %s differ!' % (name, d)] += 1

    def look(name, drawn, text=False):
        for k, v in still(drawn, o.memory, rig.sim.memory, rig.nm, c, text).items():
            c['%s: %s!' % (name, k)] += v
    for n, row in enumerate(range(2, 20)):
        for case in range(3):
            if (3 * n + case) % step:
                continue
            m = bytearray(base)
            who = [(0, CARS[n % 7], 13), (1, CARS[(n + 3) % 7], 15), (2, CARS[-1], 17), (5, CYCLE[0], 11), (6, CYCLE[2 + n % 2], 20)]     # not-address: columns
            for k, a, x in who:
                cols, rows, _, _ = block(peek, a)
                m[VEH + VREC * k:VEH + VREC * (k + 1)] = bytes([(n + 5 * k + case) % (19 + rows), 0, 0, 0, cols, x, 0, (n + k) & 7, 1, a & 255, a >> 8, 19 + rows, rows])
                for y in range(TOP, BOTTOM) if a in CYCLE else ():
                    m[hwaddr.SCREEN | (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x] = pave[a][y & 1]
            q = T_DUST + 8 * (n % 4)
            at = bytes([(row & 7) << 5 | 24, hwaddr.SCREEN >> 8 | row & 24])     # not-address: the grass column he walks in
            rows, cols = m[q], m[q + 1]
            m[DUST + 8:DUST + 14] = at + bytes([rows, cols, at[0], hwaddr.ATTR >> 8 | row >> 3])
            m[DUST + 1:DUST + 7] = at + bytes([rows, cols, at[0], hwaddr.ATTR >> 8 | row >> 3])
            m[DUST + 14:DUST + 16], m[DUST + 18], m[DUST + 22], m[DUST + 23], m[DUST + 24] = m[q + 2:q + 4], 7, 16 * rows, 0, 0
            o.memory[:] = m
            o.registers[:] = type(o.registers)(o.registers.typecode, regs) if hasattr(o.registers, 'typecode') else list(regs)
            rig.load(m, regs, keep=False)
            ret, sp = DRAWN, regs[RSP] - 2
            for sim in (o, rig.sim):
                sim.memory[sp], sim.memory[sp + 1] = ret & 255, ret >> 8
            for k, a, x in who:                              # placed by the game's own routine
                for sim in (o, rig.sim):
                    R = sim.registers
                    R[RSP], R[RPC], R[8], R[9] = sp, place, VEH + VREC * k >> 8, VEH + VREC * k & 255
                    while R[RPC] != ret:
                        sim.opcodes[sim.memory[R[RPC]]]()
                    if a in CYCLE:
                        rec = VEH + VREC * k
                        for j in range(sim.memory[rec + 3]):
                            w = MAP + 64 * (sim.memory[rec + 5] >> 5 | (sim.memory[rec + 6] & 3) << 3) - 128 + 2 * x + 64 * j
                            sim.memory[w] = sim.memory[w] & ~0x40 | (0x40 if (n + k) & 1 else 0)
            for sim in (o, rig.sim):
                sim.registers[:] = type(sim.registers)(sim.registers.typecode, regs) if hasattr(sim.registers, 'typecode') else list(regs)
            both('drawing', DRAW, DRAWN, 0)
            c['cases'] += 1
            irq = set(rnd.sample(range(1, 3000), 3)) if n % 2 else None      # not-address: hook instructions
            drawn, ink = bytes(o.memory), 7
            for k, v in compare(o.memory, rig.sim.memory, rig.nm, c).items():
                c['drawing: %s!' % k] += v
            if case == 0:
                for sim in (o, rig.sim):
                    sim.memory[DUST + 18] = ink = 0x42                   # not-address: the flash's bright red
                both('flash', FLASH, FLASH + 3, n & 3)
            if case < 2:
                for sim in (o, rig.sim):                     # the bonus runs out after the cars moved on: the picture is the old one
                    for k, _, _ in who:
                        sim.memory[VEH + VREC * k] += 1
                both('play left', LEFT, LEFT + 3, n & 3, irq)
                look('play left', drawn)
                both('text', CLEAR, CLEARED, n & 3)
                look('text', drawn, True)
                a = rig.nm.attrs[DUST_SPR]
                if not a[3] & 0x80 or a[2] >> 4 != (10 if ink != 7 else DUSTMAN_COL):
                    c['text: the dustman went or changed colour!'] += 1
                both('new street', WIPE, WIPED, n & 3)
                if shown(rig.nm):
                    c['new street: sprites left on!'] += 1
            else:
                both('flip', FLIP, FLIPPED, n & 3, irq)
                look('flip', drawn)
                both('redraw', REDRAW, STREET, n & 3, r2=0x20, r3=0x14, r4=0x40, r5=0x40, r6=MAP >> 8, r7=MAP & 255)    # not-address: as the game loads them
                if any(_line(o.memory, y) != _line(rig.sim.memory, y) for y in range(TOP, BOTTOM)) or shown(rig.nm):
                    c['redraw: the new street differs or a sprite is on!'] += 1
                both('new man', NEWMAN, NEWMAN + 3, n & 3)
                if shown(rig.nm) != 4:
                    c['new man: not shown!'] += 1
                both('drawing', DRAW, DRAWN, n & 3)
                for k, v in compare(o.memory, rig.sim.memory, rig.nm, c).items():
                    c['after a flip: %s!' % k] += v
                if left_over(o.memory, rig.sim.memory, rig.sim.memory):
                    c['after a flip: still painted on the screen!'] += 1
    return c


def unit_tests(patch, states, neg=None, step=1):
    c = collections.Counter()
    if not states:
        c['no state collected!'] = 1
        return c
    for name, u in (('pictures', picture_cases(patch, states[0])), ('vehicles', vehicle_cases(patch, states[0], step)),
                    ('hides', hide_unit(patch, states)), ('standing pictures', still_cases(patch, states[0], max(step // 2, 1))),
                    ('flash', flash_cases(patch, states[0])),
                    ('interrupts', irq_cases(patch, states[-1]))):
        c['%s: cases' % name] = u['cases'] or u['hide cases'] or u['interrupt cases']
        c.update({'%s: %s' % (name, k): v for k, v in u.items() if k.endswith('!')})
    return c


def negative_patches(patch):
    """[(what is broken, build)]: each must fail the unit cases or the replay."""
    page, ram = patch.page_code, patch.ram_code

    def swap(code, old, new):
        if code.count(old) != 1:
            raise ValueError('negative control: %s found %d times' % (old.hex(), code.count(old)))
        return code.replace(old, new)
    P = lambda **k: Patch(cmap={}, **k)     # noqa: E731
    return [('vehicles left in their tiles', P(bare=False)),
            ('people left on the screen', P(skip=(STORE,))),
            ('the ink left in the cells', P(skip=(INK,))),
            ('sprites never shown', P(page_code=swap(page, b'\xF6\xC0\x24', b'\xF6\x40\x24'))),
            ('sprites kept over a street flip', P(skip=(FLIP,))),
            ('vehicle sprites kept after play', P(skip=(LEFT,))),
            ('no vehicles behind a text (the first beta)', P(page_code=swap(page, b'\x2A\x26\x01\xCD', b'\x2A\x26\x01\x21'))),
            ('the new street drawn without its vehicles', P(page_code=swap(page, b'\x3D\xE6\x1F\x32\x28\x01', b'\x3E\x1F\x00\x32\x28\x01'))),
            ('a person kept over a text', P(skip=(CLEAR,))),
            ('people kept over a redrawn street', P(skip=(REDRAW,))),
            ('painted vehicles left after a flip', P(page_code=swap(page, b'\x21\x00\x00\xDD\x21\x00\x05\xCD', b'\x21\x00\x00\xDD\x21\x00\x05\x21'))),
            ('sprites kept into a new street', P(skip=(WIPE,))),
            ('28 MHz not given back', P(ram_code=swap(ram, b'\xF1\xED\x92\x07', b'\xF1\x00\x00\x00'))),
            ('hidden cells shown', P(page_code=swap(page, b'\xE6\xC0\x05', b'\xE6\x00\x05'))),
            ('patterns written while shown', P(page_code=swap(page, b'\xEE\x04', b'\xEE\x00'))),
            ('the accident not shown', P(skip=(FLASH,))),
            ('the pavement left out under a cyclist', P(pave=False)),
            ('R one off', P(ram_code=swap(ram, b'\xC6\xF5\xAD', b'\xC6\xF6\xAD'))),
            ('a vehicle\'s colour from another block', P(tables={VTAB + 3: 0x20}))]


VIS_METHOD = ('the 640 street cells at every drawn moment of the replay: a cell of the build counts as a figure colour when it shows '
              'a pixel in another ink or paper than the game\'s own colour map has there')


def _verify_rec(patch, r, quick, say, first):
    step = 5 if quick else 1
    c, ex, states = verify(patch, r, stop=quick, collect=4)
    fails = {k: v for k, v in c.items() if k.endswith('!')}
    if not c['passes']:
        fails['no street pass reached: nothing verified'] = 1
    say('Verify    : %s  %d frames, %d passes, %d pictures compared (%d figure pixels, %d vehicles, dustman %d, dog %d), %d flips, %d streets left -> %s' % (
        os.path.basename(r), c['frames'], c['passes'], c['pictures compared'], c['figure pixels compared'], c['vehicles shown'],
        c['dustman shown'], c['dog shown'], c['street flips'], c['streets left'], 'IDENTICAL' if not fails else 'FAILED %s' % fails))
    for k, v in ex.items():
        say('            %s: %s' % (k, str(v)[:300]))
    say('Pace      : %s; %d pattern bytes uploaded in play; most sprites %d' % (
        ', '.join('%s %s' % (k, v) for k, v in sorted(c.items()) if k.startswith(('T a call', 'calls'))), c['pattern bytes uploaded'], c['most sprites']))
    if not first:
        return not fails
    vis = c['cells checked'], c['cells still holding a figure colour'], c['cells the original gives a figure colour']
    vc = visiblecheck.report(runchecks.RUN, VIS_METHOD, *vis)
    say('Visible   : %d colour cells checked, %d still a figure colour, %d in the original -> %s' % (*vis, vc['status']))
    if vc['status'] != 'pass':
        fails['visible colour cells'] = 1
    u = unit_tests(patch, states, step=step)
    fails.update({k: v for k, v in u.items() if k.endswith('!')})
    say('Unit      : %s' % ', '.join('%s %d' % kv for kv in sorted(u.items())))
    bare = Patch(ring=False)
    _applied(bare)
    b = picture_cases(bare, states[0]) if states else {}
    fails.update({'%s: %s' % (figoutline.MENU, k): v for k, v in b.items() if k.endswith('!')})
    outcome = {}
    for name, q in negative_patches(patch):
        _applied(q)
        k = [k for k, v in unit_tests(q, states, step=15).items() if k.endswith('!')] if states else []
        if not k:
            k = [k for k in verify(q, r, stop=min(quick or 2600, 2600))[0] if k.endswith('!')]
        outcome[name] = bool(k)
        say('Negative  : %s: %s' % (name, 'caught (%s)' % k[0] if k else 'MISSED'))
    runchecks.negatives(runchecks.RUN, outcome)
    if not all(outcome.values()):
        fails['negative control missed'] = 1
    if fails:
        say('Failed    : %s' % str(fails)[:600])
    return not fails


_SNAP = []


def _applied(p):
    from . import z80tonex as zt
    p.apply(zt.Z80Snapshot(_SNAP[0]))
    return p


def auto(a, z80, name, out, say):
    _SNAP[:] = [z80]
    say('Game      : %s' % name)
    say('Engine    : trashman (dustman, dog and all vehicles as sprites; bare ground in the vehicles\' tiles; no ink written for a person)')
    ok = build(z80, out, name, say)[1]
    patch = Patch()
    ok = build(z80, out, name + '_sprites', say, patch)[1] and ok
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'plain': name + '.nex', 'toggles': {}}, f, indent=1)
    rz = list(a.rzx or [])
    if not rz:
        say('Verify    : no recording: build only, nothing verified')
    for i, r in enumerate(rz):
        ok = _verify_rec(patch, r, getattr(a, 'quick', None), say, i == 0) and ok
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok


def _main(argv):
    """python -m nexclash.trashman sheet SPRITE_BUILD.nex STEM: the painting sheet of the build's own game memory."""
    from . import recolour as rc
    if len(argv) != 3 or argv[0] != 'sheet':
        raise SystemExit(_main.__doc__)
    print('%d figures' % sheets(rc.nex_peek(open(argv[1], 'rb').read()), argv[2]))


if __name__ == '__main__':
    import sys
    _main(sys.argv[1:])
