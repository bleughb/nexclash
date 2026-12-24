"""Through the Trap Door (Piranha, 1987, 48K) - engine 'through_the_trap_door': the figures on Layer 2 over the clean
scenery. Facts and decisions: games/through_the_trap_door.md; hooks: asm/through_the_trap_door_hooks.asm.

The game composes a map of 32 x 22 cells (tile set, tile, colour) from its objects, back to front, and draws the cells that
differ from the last map into its own screen. All of that runs on unchanged, in bank 5, which is no longer shown. The
machine shows bank 7, the scenery alone, with the figures on a double Layer 2 picture over it, both changed together off
the video beam. Which black pixels belong to a figure (closed inside it, and a line of 1 pixel round it) is worked out at
build time from the game's own pictures: every picture the composer can be given is walked through its commands
(`walk`), filled from outside (`picture_mask`), and the masks are found at run time by picture place and tile.
The verify runs the patched code from the map clear to the map copy at every pass beside the original's: the game's
memory and registers must be the same, and bank 7 and Layer 2 those of a model made from the original's own cells.
"""
import collections
import copy
import hashlib
import itertools
import json
import os

import numpy as np

from . import enginekit, hooklib, hwaddr, scenerypaint, sitetable

NAME = 'through_the_trap_door'
T = sitetable.load(NAME)
S = T.site
CODE_PAGE, DATA_PAGE, CUR_PAGE, PREV_PAGE, COL_PAGE, BERK_PAGE, CUT_PAGE, IDX_PAGE, MASK_PAGE, PTR_PAGE = 24, 25, 26, 27, 29, 30, 31, 32, 40, 42
CODE2_PAGE = 43
L2_BANKS = (22, 25)
IMG_PAGES = range(56, 72)
PAGE = 0x2000                      # not-address: an 8K page
RAM = 2 * PAGE
SLOT5, SLOT6, SLOT7 = 5 * PAGE, 6 * PAGE, 7 * PAGE     # where the hooks map their pages
IDX_PAGES = 8
FONT = 0x3D00                      # not-address: the ROM's character set, kept in the hook page (0xBA6C reads it)
ROWS, COLS = 22, 32
CELLS = ROWS * COLS
TRANS, MARK = 0xE3, 0xFE
PTRS_AT = 0x100                    # not-address: offset in PTR_PAGE (PTRS in the hook source)
L2COL = (0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)      # the eight bright colours; magenta never the clear 0xE3
PLAYER_INK, DARK_WHITE = 1, 0xB6
MIN_FRAMES = 2000                  # the recording's first pass is at frame 832
SITES = {   # address: (bytes replaced, opcode, hook)
    S('local.clear.call'): (3, 0xCD, 'h_clear'), S('local.copy.call'): (3, 0xCD, 'h_pass'), S('local.copy.row'): (3, 0xC3, 'h_row'),
    S('local.scan'): (3, 0xC3, 'h_scan'), S('local.cell.next'): (3, 0xC3, 'h_cell'), S('local.colours.run'): (3, 0xCD, 'h_bank5'),
    S('local.colours.fill'): (3, 0xCD, 'h_fill'), S('local.colours.end'): (3, 0xCD, 'h_back'), S('local.panel.cell'): (3, 0xCD, 'h_panel'),
    S('local.char.end'): (3, 0xC3, 'h_char'), S('local.room.end'): (3, 0xC3, 'h_room'),
}
SITE_NAMES = {S(n): n for n in ('local.clear.call', 'local.copy.call', 'local.copy.row', 'local.scan', 'local.cell.next',
                                'local.colours.run', 'local.colours.fill', 'local.colours.end', 'local.panel.cell', 'local.char.end',
                                'local.room.end')}
INTERIORS = {a + k: a for a in SITES for k in (1, 2)}
scenery_map = scenerypaint.ula_map
COLOURS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'docs', 'profiles', NAME + '_colours.json')    # a painting read back; none yet
RECOLOUR = {'game': NAME, 'output': 'sprites', 'colours': 'docs/profiles/%s_colours.json' % NAME, 'clear': False,
            'note': 'Through the Trap Door colour map (docs/COLOURS.md): key = place in the picture data and tile ("%04X.%02X", check = '
                    'the tile\'s 8 bytes), 64 hex digits, one a pixel of the cell, row by row: 0 the build\'s own, else the Spectrum colour '
                    '1-15 (8 black).'}
FIGURE_KINDS = {1: 'all the others: each cell its own colour byte in the picture data', 2: 'Berk: his body dark white (the player rule), the game\'s blue as the option; his other cells the game\'s own colours'}


def is_through_the_trap_door(snap):
    return T.accepts(snap)


def load_profile():
    return enginekit.load_profile(NAME)


# ---- the picture language (0xB3B3, its commands from 0xEC up) --------------------------------------------------------
def walk(mem, start, tset, choose, limit=3000):
    """One way through a picture. mem: the 64K memory; choose(kind, address, count) -> which branch.
    -> [(row, column, place, tile, colour byte, own paper, tile set, paper from the cell below)], in drawing order, from the picture's origin."""
    out, ix, y, x, oy, ox, dcol, calls, over = [], start, 0, 0, 0, 0, 0, [], {}
    n1 = n2 = p1 = p2 = 0

    def g(a):
        return over.get(a, mem[a & 0xFFFF])

    def word(a):
        return g(a) | g(a + 1) << 8
    for _ in range(limit):
        t = g(ix)
        if t < 0xEC:
            if dcol:
                raw = dcol
            else:
                ix += 1
                raw = g(ix)
            step = g(ix + 1)
            out.append((y, x, ix, t, raw, bool(raw & 56), tset, not raw & 56 and not step & 128))
            if step != 0xFF:
                step &= 127
                x = (x + step - 32 + 128) % 256 - 128
                y += step < 33
                ix += 2
                continue
        ix += 1
        if t < 0xEC or t == 0xFF:                      # the end: back to the caller, at the origin
            dcol, y, x = 0, oy, ox
            if not calls:
                return out
            ix = calls.pop()
        elif t == 0xEC:                                # one of n tiles at random
            n = g(ix)
            v = g(ix + 1 + choose('tile', ix, n))
            ix += n + 1
            over[ix] = v
        elif t == 0xED:                                # a sound
            ix += 1
        elif t in (0xEE, 0xF0):                        # repeat, two levels
            if t == 0xEE:
                n1, p1 = g(ix), ix + 1
            else:
                n2, p2 = g(ix), ix + 1
            ix += 1
        elif t == 0xEF:
            n1 = (n1 - 1) & 255
            ix = p1 if n1 else ix
        elif t == 0xF1:
            n2 = (n2 - 1) & 255
            ix = p2 if n2 else ix
        elif t == 0xF2:                                # one colour for all that follows
            dcol = g(ix)
            ix += 1
        elif t == 0xF4:                                # tile set
            tset = g(ix)
            ix += 1
        elif t == 0xF3:                                # one of n pictures in turn
            ix = word(ix + 2 + 2 * choose('turn', ix, g(ix + 1)))
        elif t == 0xF7:                                # ... at random
            ix = word(ix + 1 + 2 * choose('random', ix, g(ix)))
        elif t == 0xFD:                                # ... by a variable of the game (0-2 in play)
            ix = word(ix + 2 * choose('state', ix, 3))
        elif t in (0xF5, 0xF6):                        # now and then one of n tiles / colours
            n = g(ix + 2)
            v = g(ix + 3 + choose('tile', ix, n))
            ix += 3 + n
            over[ix + (t == 0xF6)] = v
        elif t == 0xF8:                                # go to
            ix = word(ix)
        elif t == 0xF9:                                # one of n pictures for a time
            ix = word(ix + 4 + 4 * choose('time', ix, g(ix)))
        elif t in (0xFA, 0xFE):                        # move (0xFE: the origin too)
            y = (y + g(ix) + 128) % 256 - 128
            x = (x + g(ix + 1) + 128) % 256 - 128
            ix += 2
            if t == 0xFE:
                oy, ox = y, x
        elif t == 0xFB:                                # a picture inside this one
            calls.append(ix + 2)
            ix = word(ix)
        elif t == 0xFC:                                # go to, or on
            ix = word(ix) if choose('go', ix, 2) == 0 else ix + 2
    raise ValueError('picture %04X has no end' % start)


def variants(mem, start, tset, most=200):
    """Every branch of a picture alone, and all of them together while they are at most `most` pictures."""
    points, seen, done, todo = {}, [], set(), [{}]

    def run(pick):
        def choose(kind, a, n):
            points.setdefault(a, max(1, n))
            return min(pick.get(a, 0), max(1, n) - 1)
        return walk(mem, start, tset, choose)
    while todo and len(seen) < 4 * most:
        pick = todo.pop(0)
        key = tuple(sorted(pick.items()))
        if key in done:
            continue
        done.add(key)
        before = set(points)
        seen.append(run(pick))
        for a in sorted(set(points) - before if pick else points):
            todo += [{**pick, a: i} for i in range(1, points[a])]
    total = 1
    for n in points.values():
        total *= n
    if 1 < total <= most:
        for c in itertools.product(*[range(n) for n in points.values()]):
            pick = {a: i for a, i in zip(points, c) if i}
            if tuple(sorted(pick.items())) not in done:
                seen.append(run(pick))
    return seen


def tile_bytes(mem, tset, tile, raw):
    p = S('local.tiles.sets') + 2 * tset
    p = (mem[p] | mem[p + 1] << 8) + 8 * tile
    b = [mem[(p + i) & 0xFFFF] for i in range(8)]
    return [int('{:08b}'.format(v)[::-1], 2) for v in b] if raw & 128 else b


def bits(rows):
    return np.unpackbits(np.array(list(rows), np.uint8)[:, None], axis=1).astype(bool)


def _grow(m):
    o = m.copy()
    o[1:] |= m[:-1]
    o[:-1] |= m[1:]
    o[:, 1:] |= m[:, :-1]
    o[:, :-1] |= m[:, 1:]
    return o


def papered(cells):
    """The last cell in each place of a picture, as the game leaves it: one that takes its paper from below gets it from the
    picture's own cell it covers, where that has one. -> {(row, column): cell + (the paper still comes from below,)}"""
    out = {}
    for c in cells:
        old, raw, take = out.get((c[0], c[1])), c[4], c[7]
        if old and take:
            paper = old[4] & 7 if old[4] & 64 else 0 if old[8] else old[4] >> 3 & 7
            if paper:
                raw, take = raw & 0xC7 | paper << 3, False
        out[c[0], c[1]] = c[:4] + (raw,) + c[5:8] + (take,)
    return out


def picture_mask(mem, cells, outline):
    """The black that belongs to a picture: its pixels no way leads to from outside without crossing ink, and with
    `outline` the ring of 1 pixel round it. -> {(place, tile): 8 bytes}, inside its own cells only."""
    top = {(c[0], c[1]): c for c in cells}
    y0, x0 = min(y for y, _ in top) - 1, min(x for _, x in top) - 1
    h, w = max(y for y, _ in top) - y0 + 2, max(x for _, x in top) - x0 + 2
    ink = np.zeros((h * 8, w * 8), bool)
    at, given = {}, {k for k, c in papered(cells).items() if c[7] and not c[8]}
    for (y, x), (_, _, _, tile, raw, own, tset, _) in top.items():
        at[y, x] = r = (slice((y - y0) * 8, (y - y0) * 8 + 8), slice((x - x0) * 8, (x - x0) * 8 + 8))
        ink[r] = True if own or (y, x) in given else bits(tile_bytes(mem, tset, tile, raw))
    free = ~ink
    out = np.zeros_like(ink)
    out[0] = out[-1] = True
    out[:, 0] = out[:, -1] = True
    while True:
        n = _grow(out) & free | out
        if (n == out).all():
            break
        out = n
    body = ~out
    black = body & ~ink
    if outline:
        black |= _grow(body) & ~body
    return {(c[2], c[3]): None if k in given else np.packbits(black[at[k]], axis=1).tobytes() for k, c in top.items()}


def masks(mem, outline=True):
    """{(figure, place, tile): 8 bytes} for every picture of the profile. A place that has another mask in another pose (an
    arm, a neighbour's line) keeps what all of them share: the rest is a gap in one of the poses."""
    out, seen, full = {}, set(), set()
    for start, tset, fig in load_profile()['pictures']:
        for cells in variants(mem, start, tset):
            key = (fig > 0, tuple(cells))
            if not cells or key in seen:
                continue
            seen.add(key)
            for (place, tile), m in picture_mask(mem, cells, bool(fig) and outline).items():
                k = (int(fig > 0), place, tile)
                if m is None:                           # drawn with a paper there: no mask, but a place in the table
                    full.add(k)
                    continue
                out[k] = bytes(a & b for a, b in zip(out[k], m)) if k in out else m
    for k in full:
        out.setdefault(k, bytes(8))
    return out


def mask_pages(found):
    """masks() -> (8 index pages, 2 mask pages). Index page = bits 0-2 of the place, bucket = bits 3-12 (2-byte address, 0
    none); entry: next entry (2), place high byte (bit 7 clear = scenery), tile, mask address (2; bit 14: the second mask
    page), then for the hook: page and address of the cell once drawn (3, 0 = not yet), its colour byte and
    kind (figure_cells)."""
    base = SLOT5
    where, store = {}, bytearray()
    for m in sorted(set(found.values())):
        where[m] = base + len(store) % PAGE | (RAM if len(store) >= PAGE else 0)
        store += m
    if len(store) > 2 * PAGE:
        raise ValueError('%d bytes of masks' % len(store))
    pages = [bytearray(PAGE) for _ in range(IDX_PAGES)]
    free = [0x800] * IDX_PAGES
    for (fig, place, tile), m in sorted(found.items(), reverse=True):
        if place < 2 * RAM:
            raise ValueError('a picture below 0x8000')
        k = place & 7
        pg, b, e = pages[k], (place >> 3 & 0x3FF) * 2, free[k]
        if e + 11 > PAGE:
            raise ValueError('index page %d is full' % k)
        free[k] += 11
        pg[e:e + 6] = pg[b:b + 2] + bytes((place >> 8 if fig else place >> 8 & 0x7F, tile)) + where[m].to_bytes(2, 'little')
        pg[b:b + 2] = (base + e).to_bytes(2, 'little')
    return pages, [bytes(store[:PAGE].ljust(PAGE, b'\0')), bytes(store[PAGE:].ljust(PAGE, b'\0'))]


def colour_page(colours):
    """8 colours x 256 (ink nibble, black nibble) x 4 pixels."""
    pg = bytearray()
    for c in colours:
        for v in range(256):
            pg += bytes(c if v >> 4 & 8 >> i else 0 if v & 8 >> i else TRANS for i in range(4))
    return bytes(pg)


def cut_page():
    one = bytearray()
    for v in range(256):
        one += bytes(TRANS if (v >> 4 | v) & 8 >> i else MARK for i in range(4))
    return bytes(one) * 8


# ---- painting: a cell of a figure drawn at build time instead of in play ----------------------------------------------
def load_colours(path=None):
    """The colour map a build loads ($NEXCLASH_COLOURS, else COLOURS); {} when there is none."""
    from .recolour import build_colours_path
    p = path or build_colours_path(COLOURS)
    if not os.path.exists(p):
        return {}
    with open(p) as f:
        d = json.load(f)
    return d.get('entries', d.get('map', d))


def colour_identity(peek):
    h = hashlib.md5()
    for a in range(S('local.tiles.sets'), S('local.tiles.mirror') + 0x100):
        h.update(bytes((peek(a),)))
    return {'schema': 1, 'game': NAME, 'engine': NAME, 'keys': 'ttd-cell-1: %04X place . %02X tile, 64 digits a cell',
            'inputs': h.hexdigest(), 'geometry': None}


class Images(list):
    """The pages of drawn cells and where the hook goes on (page, address)."""
    next = (IMG_PAGES[0], SLOT6 + 8)


SPECTRUM = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)


def cell_image(mem, tset, tile, raw, take, black, colours):
    """One figure cell as the hook draws it: 8 x 8 Layer 2 colours. black: its 8 mask bytes."""
    z = np.full((8, 8), TRANS, np.uint8)
    paper = raw >> 3 & 7
    if paper and not take:
        z[...] = colours[paper]
    else:
        z[bits(black)] = 0
    z[bits(tile_bytes(mem, tset, tile, raw))] = colours[raw & 7]
    return z


def _entry(idx, place, tile):
    """The index page and the offset of a figure cell's entry."""
    pg, e = idx[place & 7], (place >> 3 & 0x3FF) * 2
    e = int.from_bytes(pg[e:e + 2], 'little')
    while (pg[e - SLOT5 + 2], pg[e - SLOT5 + 3]) != (place >> 8, tile):
        e = int.from_bytes(pg[e - SLOT5:e - SLOT5 + 2], 'little')
    return pg, e - SLOT5


def _kind(ts, take, kind):
    return ts | 0x40 | (0x20 if kind == 2 else 0) | (0x80 if take else 0)


def figure_cells(mem):
    """{(place, tile): (colour byte, tile set, paper from below, kind)} of every figure cell of the profile's pictures."""
    cells = {}
    for start, tset, kind in load_profile()['pictures']:
        if kind:
            for pic in variants(mem, start, tset):
                for _, _, place, tile, raw, _, ts, _, take in papered(pic).values():
                    cells.setdefault((place, tile), (raw, ts, take, kind))
    return cells


def paint_images(mem, cmap, found, idx, player, cells):
    """The painted cells into image pages, their index entries marked as drawn. -> Images"""
    out = Images([bytearray(PAGE)])
    x, y = 8, 0
    for key in sorted(cmap):
        place, tile = (int(v, 16) for v in key.split('.'))
        v = cmap[key]
        digits = v['colours'] if isinstance(v, dict) else v
        if (place, tile) not in cells:
            raise ValueError('colour map: no figure cell %s' % key)
        raw, ts, take, kind = cells[place, tile]
        if isinstance(v, dict) and v.get('check') and bytes(tile_bytes(mem, ts, tile, 0)).hex() != v['check']:
            continue                                   # other graphics at that place
        colours = list(L2COL)
        if kind == 2:
            colours[PLAYER_INK] = player
        z = cell_image(mem, ts, tile, raw, take, found[1, place, tile], colours)
        for i, d in enumerate(digits):
            if d != '0' and z[i // 8, i % 8] != TRANS:
                z[i // 8, i % 8] = SPECTRUM[int(d, 16)]
        for r in range(8):
            o = (y + r) * 256 + x
            out[-1][o:o + 8] = z[r].tobytes()
        pg, e = _entry(idx, place, tile)
        pg[e + 6:e + 11] = bytes((IMG_PAGES[0] + len(out) - 1, x, (SLOT7 >> 8) + y, raw, _kind(ts, take, kind)))
        x += 8
        if x == 0xF8:
            x, y = 0, y + 8
        if y == 32:
            y = 0
            out.append(bytearray(PAGE))
    out.next = (IMG_PAGES[0] + len(out) - 1, SLOT6 + y * 256 + x)
    return out


def _with_banks(nex, more):
    """The .nex with room for these banks, and without image banks it no longer needs."""
    from . import z80tonex as zt
    from .recolour import nex_offsets
    off = nex_offsets(nex)
    body = {b: nex[o:o + RAM] for b, o in off.items() if b not in [p // 2 for p in IMG_PAGES]}
    body.update({b: bytes(RAM) for b in more})
    head = bytearray(nex[:min(off.values())])
    for b in range(112):
        head[18 + b] = b in body
    head[9] = len(body)
    return bytes(head) + b''.join(bytes(body[b]) for b in zt.BANK_FILE_ORDER if b in body)


def recolour(nex, cmap):
    """A build's bytes with another colour map: its own pages only. -> (nex, info)."""
    from .recolour import banks, nex_peek, splice
    have, peek = banks(nex), nex_peek(nex)
    blue = have[CODE2_PAGE // 2][Patch(colours={}).syms['v_player'] - RAM + PAGE] != DARK_WHITE
    from .build import rom48
    mem = bytearray(rom48()) + bytes(peek(a) & 0xFF for a in range(RAM, 4 * RAM))
    p = Patch(colours=cmap, game_player=blue)
    for a, old, new in p.sites:
        if bytes(mem[a:a + len(new)]) != new:
            raise ValueError('not a Through the Trap Door build of this version')
        mem[a:a + len(old)] = old
    if have[MASK_PAGE // 2] != b''.join(Patch(colours={}).pages(mem)[MASK_PAGE + i] for i in (0, 1)):
        p.outline = False
    pages = p.pages(mem)
    new = {b: pages[2 * b] + pages[2 * b + 1] for b in [*range(CODE_PAGE // 2, PTR_PAGE // 2 + 1)]}
    more = {p_ // 2: pages[p_] + pages[p_ + 1] for p_ in IMG_PAGES[::2] if p_ in pages}
    nex = _with_banks(nex, more)
    new.update(more)
    out, changed = splice(nex, new)
    return out, {'banks changed': changed}


class Patch:
    uses_printer_buffer = False
    hook_page_data = b''
    setup_call = 0xD000                 # not-address: the loader stub's own setup origin, outside game memory
    ram_slot1_after_alt = True

    def __init__(self, outline=True, game_player=False, colours=None):
        from .build import rom48
        self.name = 'Through the Trap Door: the figures on Layer 2 over the clean scenery'
        h = load_profile()['hooks']
        self.syms = {k: int(v, 16) for k, v in h['syms'].items()}
        self.outline, self.game_player = outline, game_player
        self.cmap = load_colours() if colours is None else colours
        self.player = L2COL[PLAYER_INK] if game_player else DARK_WHITE
        self.stub_extra = bytes.fromhex(h['setup'])
        self.page, self.page2 = bytearray.fromhex(h['page']), bytearray.fromhex(h['code2'])
        self.page2 += bytes(PAGE - len(self.page2))
        self.page2[self.syms['v_player'] - RAM] = self.player
        self.page[FONT - PAGE:] = rom48()[FONT:2 * PAGE]
        self.slot1 = (CODE_PAGE, self.syms['regblock'])
        self.altrom = (PAGE, FONT)
        self.extra_banks = {}
        self.sites = [(a, bytes.fromhex(''.join('%02x' % b for b in T.expected(SITE_NAMES[a])[:n])),
                       bytes((op,)) + self.syms[hook].to_bytes(2, 'little')) for a, (n, op, hook) in SITES.items()]

    def pages(self, mem):
        """The build's own pages, made from the game's memory: {page: 8K}."""
        data = bytearray(PAGE)
        for c in range(CELLS):
            data[PTRS_AT + 3 * c:PTRS_AT + 3 * c + 2] = (SLOT6 + 8 * c).to_bytes(2, 'little')
        colours = list(L2COL)
        berk = colours[:]
        berk[PLAYER_INK] = self.player
        found = masks(mem, self.outline)
        idx, msk = mask_pages(found)
        cells = figure_cells(mem)
        for (place, tile), (raw, ts, take, kind) in cells.items():
            if (1, place, tile) not in found:           # always covered by a later cell of its own picture
                continue
            pg, e = _entry(idx, place, tile)
            pg[e + 9:e + 11] = bytes((raw, _kind(ts, take, kind)))       # what the hook needs to draw it ahead of its use
        images = paint_images(mem, self.cmap, found, idx, self.player, cells) if self.cmap else []
        out = {CODE_PAGE: bytes(self.page), DATA_PAGE: bytes(PAGE), PTR_PAGE: bytes(data), CODE2_PAGE: bytes(self.page2), CUR_PAGE: bytes(PAGE), PREV_PAGE: bytes(PAGE),
               PREV_PAGE + 1: bytes(PAGE), COL_PAGE: colour_page(colours), BERK_PAGE: colour_page(berk), CUT_PAGE: cut_page()}
        out.update({IDX_PAGE + i: bytes(p) for i, p in enumerate(idx)})
        out.update({MASK_PAGE + i: p for i, p in enumerate(msk)})
        if images:                                     # painted cells: drawn already, the hook goes on behind them
            out.update({p: bytes(images[i]) if i < len(images) else bytes(PAGE) for i, p in enumerate(IMG_PAGES)})
            code = bytearray(self.page)
            code[self.syms['v_ipage'] - PAGE] = images.next[0]
            code[self.syms['v_iat'] - PAGE:self.syms['v_iat'] - PAGE + 2] = images.next[1].to_bytes(2, 'little')
            out[CODE_PAGE] = bytes(code)
        return out

    def apply(self, snap):
        if not is_through_the_trap_door(snap):
            raise ValueError('Not the supported Through the Trap Door snapshot')
        from .build import rom48
        ram = bytearray(snap.banks[5] + snap.banks[2] + snap.banks[0])
        snap.pc, snap.sp = after_interrupt(snap)
        pages = self.pages(rom48() + bytes(ram))
        self.extra_banks = {b: pages[2 * b] + pages[2 * b + 1] for b in [*range(CODE_PAGE // 2, PTR_PAGE // 2 + 1), *(IMG_PAGES[::2] and [p // 2 for p in IMG_PAGES[::2]])] if 2 * b in pages}
        base, n = hwaddr.SCREEN, hwaddr.BANK_SIZE
        for a, old, new in self.sites:
            if bytes(ram[a - base:a - base + len(old)]) != old:
                raise ValueError('Original bytes differ at %04X' % a)
            ram[a - base:a - base + len(new)] = new
        snap.banks[5], snap.banks[2], snap.banks[0] = bytes(ram[:n]), bytes(ram[n:2 * n]), bytes(ram[2 * n:])


def after_interrupt(snap):
    """-> (PC, SP) to go on from. A file saved as the ROM's interrupt routine began: its EI would leave interrupts on for the
    whole game, which starts with DI (0x8685) and never wants them (the routine writes through the game's IY): the return address."""
    if snap.pc != ROM_INTERRUPT or snap.iff1:
        return snap.pc, snap.sp
    return snap.read(snap.sp) | snap.read(snap.sp + 1) << 8, snap.sp + 2


def moved_file(z80, path):
    """The snapshot for the boot check, which looks at the start before the patch moves it: z80 itself, or a copy at path."""
    from . import z80tonex as zt
    snap = zt.Z80Snapshot(str(z80))
    pc, sp = after_interrupt(snap)
    if pc == snap.pc:
        return str(z80)
    with open(z80, 'rb') as f:
        d = bytearray(f.read())
    at = 6 if d[6] or d[7] else 32                     # where the format's version keeps PC
    d[at:at + 2], d[8:10] = pc.to_bytes(2, 'little'), sp.to_bytes(2, 'little')
    with open(path, 'wb') as f:
        f.write(d)
    return path


def build(source, destination, **kw):
    from . import z80tonex as zt
    p = Patch(**kw)
    zt.convert(str(source), str(destination), patch=p, quiet=True)
    return p


# ---- the machine a hook runs on ------------------------------------------------------------------------------------
CMP = tuple(hooklib.CMP)           # all but R, T, MEMPTR: the game never reads R (survey of the whole recording)
FAST = 6.5                         # 28 MHz's real factor with the read wait states (hooklib.NextModel)
FRAME_T, LINE_T, NLINES, INT_LINE = 69888, 224, 312, 248       # not-address: 48K timing
BEAM_OK = (192, 300)               # video lines a change of picture may start on
SYSVARS = range(hwaddr.SYSVARS, hwaddr.SYSVARS + 182)    # what the ROM's interrupt routine keeps for itself
ROM_INTERRUPT = 0x38               # not-address: IM 1's place in the ROM
DEAD = 64                          # stack bytes below SP a hook may leave different (its own calls and pushes)
PASS_FROM, PASS_TO = S('local.clear.call'), S('local.map.copy')
GAME_PAGES = (10, 11, 4, 5, 0, 1)
MAP = [255, CODE_PAGE, *GAME_PAGES]
MAPS = (S('local.map.a'), S('local.map.b'))
CELL_SITES = (S('local.cell.take'), S('local.cell.put'))
MAP_BYTES = 3 * CELLS


class Next:
    """The Next's memory and registers between hooks: 8K pages, MMU, 7FFD, Layer 2's port. The game's own six pages are
    copied in from the original's memory before every run."""
    def __init__(self, patch, mem):
        from .build import rom48
        self.patch, self.rom = patch, rom48()
        self.alt = bytearray(self.rom)
        lo, hi = patch.altrom
        self.alt[lo:hi] = patch.page[lo - PAGE:hi - PAGE]
        self.pages = {k: bytearray(v) for k, v in patch.pages(mem).items()}
        for b in L2_BANKS:
            for k in range(6):
                self.pages[2 * b + k] = bytearray([TRANS]) * PAGE
        for p in (14, 15, *IMG_PAGES) + GAME_PAGES:
            self.pages[p] = bytearray(PAGE)
        self.pages[14][:6912] = mem[hwaddr.SCREEN:hwaddr.SCREEN + 6912]
        self.nr = {7: 0, 8: 0, 0x12: L2_BANKS[1]}
        self.mmu = MAP[:]
        self.p7ffd, self.l2, self.sel = 0x30, 0, 0
        self.roms = (memoryview(self.alt)[:PAGE], memoryview(self.alt)[PAGE:])
        self.remap()
        self.clock = 0.0                 # real T at 3.5 MHz since the first interrupt line
        self.bad, self.outs, self.beam, self.irqs, self.pc = [], [], [], 0, 0
        self.flip, self.late, self.flips, self.copper = None, -NLINES, [], []
        self.psite = {a + k: v for a, old, new in patch.sites for k, v in enumerate(new)}

    def remap(self):
        self.view = [self.roms[i] if m == 255 else self.pages[m] for i, m in enumerate(self.mmu)]

    def v(self, sym, n=1):
        a = self.patch.syms[sym] - PAGE
        return int.from_bytes(self.pages[CODE_PAGE][a:a + n], 'little')

    def line(self):
        return (int(self.clock) // LINE_T + INT_LINE) % NLINES

    def load(self, mem):
        for i, p in enumerate(GAME_PAGES):
            self.pages[p][:] = mem[RAM + i * PAGE:RAM + (i + 1) * PAGE]
        for a, v in self.psite.items():
            self.pages[GAME_PAGES[(a >> 13) - 2]][a & 0x1FFF] = v

    def game(self):
        return b''.join(bytes(self.pages[p]) for p in GAME_PAGES)

    def shadow(self):
        return bytes(self.pages[14][:6912])

    def layer(self):
        """The picture Layer 2 shows, line by line: the copper may change NR 0x12 on the way."""
        pic = lambda b: np.frombuffer(b''.join(bytes(self.pages[2 * b + k]) for k in range(6)), np.uint8).reshape(192, 256)
        out, y = pic(self.nr[0x12]).copy(), 0
        for a, b in zip(self.copper[::2], self.copper[1::2]) if self.nr.get(0x62, 0) & 0xC0 else ():
            if a & 0x80:                                # WAIT: h in 8 pixels, line; from the right border on, the next line
                y = ((a & 1) << 8 | b) + ((a >> 1 & 63) >= COLS)
            elif a == 0x12:
                out[y:] = pic(b)[y:]
            else:
                self.bad.append('the copper writes NR %02X' % a)
        return out

    def nextreg(self, reg, val):
        if reg == 0x12 or 0x50 <= reg <= 0x57 and reg in (0x50, 0x54):
            if reg == 0x12:
                self.beam.append(('picture', self.line()))
                self.flip = (self.clock, self.line())
                self.flips.append(self.clock)
            else:
                self.bad.append('slot %d remapped (the ROM, the stack)' % (reg - 0x50))
        if reg == 0x61:
            self.copper = []
        elif reg == 0x60:
            self.copper.append(val)
        self.nr[reg] = val
        if 0x50 <= reg <= 0x57:
            self.mmu[reg - 0x50] = val
            self.remap()

    def read_port(self, regs, port):
        if port == hwaddr.PORT_NEXT_REG_DATA:
            if self.sel in (0x1E, 0x1F):
                n = self.line()
                return n >> 8 if self.sel == 0x1E else n & 255
            return self.nr.get(self.sel, 0)
        return 0xFD if self.irqs % 6 < 3 and self.irqs and not port & 0x100 else 0xFF     # under interrupts: a key pressed again and again

    def write_port(self, regs, port, value, *x):
        if port == hwaddr.PORT_NEXT_REG_SELECT:
            self.sel = value
        elif port == hwaddr.PORT_NEXT_REG_DATA:
            self.nextreg(self.sel, value)
            if self.sel == 8 and value & 0x80:
                self.p7ffd &= ~0x20
        elif port == hwaddr.PORT_LAYER2:
            self.l2 = value
        elif port == 0x7FFD:                 # not-address: the 128K paging port
            if self.p7ffd & 0x20:
                self.bad.append('7FFD written while locked')
            self.p7ffd = value
            self.mmu[0:2], self.mmu[6:8] = [255, 255], [2 * (value & 7), 2 * (value & 7) + 1]
            self.remap()
        else:
            self.outs.append((port & 255, value))


class _NMem(list):
    """The patched machine's 64K view through the MMU (nx.view: the 8 pages as they are mapped)."""
    def __init__(self, nx):
        list.__init__(self)
        self.nx = nx

    def __len__(self):
        return 65536

    def __getitem__(self, a):
        return self.nx.view[a >> 13][a & 0x1FFF]

    def __setitem__(self, a, v):
        nx = self.nx
        m = nx.mmu[a >> 13]
        if m == 255:
            if nx.pc < RAM:               # the game itself composes past its map's end, into the ROM; a hook must not
                nx.bad.append('hook wrote the ROM at %04X' % a)
            return
        if m == 14 and nx.flip and nx.p7ffd & 8 and a & 0x1FFF < 0x1AC0:
            o = a & 0x1FFF                   # drawn before the beam comes to that row?
            row = o >> 5 & 31 if o >= hwaddr.SCREEN_SIZE else o >> 8 & 0x18 | o >> 5 & 7
            if row < ROWS:
                nx.late = max(nx.late, (nx.clock - nx.flip[0]) / LINE_T - (NLINES - nx.flip[1] + 8 * row))
        nx.view[a >> 13][a & 0x1FFF] = v


def _run_next(nx, regs, stop, sp=None, limit=3000000, irq=0):
    """Run the patched machine from regs to pc `stop` (and SP `sp`); irq: an interrupt every so many T where they are on.
    -> its registers, None when it never arrives."""
    from .sk import rw_simulator
    from .z80n import install
    sim = rw_simulator()(_NMem(nx), {})
    sim.registers[:] = regs
    install(sim, nx.nextreg)
    sim.set_tracer(nx)
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    due = nx.clock + irq
    for n in range(limit):
        pc = R[24]
        if n and pc == stop and (sp is None or R[12] == sp):
            return R
        t = R[25]
        fast = nx.nr[7] & 3
        nx.pc = pc
        ops[mem[pc]]()
        if irq and nx.clock >= due and R[26] and sim.accept_interrupt(R, mem, pc):
            due = nx.clock + irq
            nx.irqs += 1
            if nx.mmu != MAP:
                nx.bad.append('interrupt taken while the memory map is the hook\'s')
        nx.clock += (R[25] - t) / FAST if fast else R[25] - t
    return None


def _run_game(mem, regs, stop, sp=None, limit=1000000, watch=None):
    """The original from regs over a copy of its memory. -> (registers, memory, writes to ports)."""
    from skoolkit.simulator import Simulator
    outs = []

    class Ports:
        def read_port(self, r, port):
            return 0xFF

        def write_port(self, r, port, value, *x):
            outs.append((port & 255, value))
    sim = Simulator(list(mem), {})
    sim.registers[:] = regs
    sim.set_tracer(Ports())
    R, ops, m = sim.registers, sim.opcodes, sim.memory
    for n in range(limit):
        pc = R[24]
        if n and pc == stop and (sp is None or R[12] == sp):
            return R, m, outs
        if watch is not None and pc in CELL_SITES:
            watch.cell(pc, R, m)
        elif watch is not None and pc == S('local.object.draw'):
            watch.object(R, m)
        ops[m[pc]]()
    return None, m, outs


# ---- the model: what a pass must show, from the original's own cells -----------------------------------------------
class Model:
    """Collects the cells the original composes in a pass; picture() -> (scenery: attribute and bytes, Layer 2)."""
    def __init__(self, mem, mask, player):
        self.mask, self.player = mask, player
        self.tiles = {}
        self.mem0 = mem
        self.missing = collections.Counter()
        self.start(0)

    def start(self, base):
        self.base, self.ev, self.kind, self.taken, self.number = base, [], (0, 0), False, 0
        self.berk = False

    def object(self, R, m):
        rec = R[8] * 256 + R[9]
        n = R[21]                                      # E': the record's length
        fig = n == 13 and bool(m[(rec + 10) & 0xFFFF] & 128)
        self.kind = (int(fig), int(fig and m[(rec + 8) & 0xFFFF] & 0x7F == 0x1F))      # bit 7: on its way up
        self.berk = rec == m[S('local.var.berk')] | m[S('local.var.berk') + 1] << 8     # the game's own pointer to him
        self.number += 1

    def cell(self, pc, R, m):
        de = R[4] * 256 + R[5]
        off = (de - 2 - self.base) & 0xFFFF
        take = pc == CELL_SITES[0]
        if self.taken and not take:                    # the second site, reached through the first
            self.taken = False
            return
        self.taken = take
        raw = R[2] | R[3] if take else R[0]
        if off < MAP_BYTES and self.base:
            self.ev.append((off // 3, self.kind, R[8] * 256 + R[9], m[(de - 2) & 0xFFFF], m[(de - 1) & 0xFFFF], raw, take, self.number, self.berk))

    def ink(self, tset, tile, raw):
        k = (tset, tile, raw & 128)
        if k not in self.tiles:
            self.tiles[k] = bits(tile_bytes(self.mem0, tset, tile, raw))
        return self.tiles[k]

    def black(self, fig, place, tile):
        m = self.mask.get((fig, place, tile))
        if m is None:
            self.missing[fig, place, tile] += 1
            return np.ones((8, 8), bool)
        return bits(m)

    def picture(self, outside):
        """-> ({cell: (attribute, bitmap 8 x 8 or None)} of the 704 scenery cells, Layer 2 as 176 x 256 colours)"""
        sc, l2 = {}, np.full((ROWS * 8, 256), TRANS, np.uint8)
        figs, last, events = set(), {}, []
        for e in self.ev:                                # an object that draws a cell twice: only its last one counts
            if (e[0], e[7]) in last:
                old, i = events[last[e[0], e[7]]], last[e[0], e[7]]
                paper = (old[5] & 7 if old[5] & 64 else 0 if old[6] else old[5] >> 3 & 7) if e[1][0] and e[6] else 0
                if paper:                                # its paper is the object's own, from the cell it covers
                    e = e[:5] + (e[5] & 0xC7 | paper << 3, False) + e[7:]
                events[i] = None
            last[e[0], e[7]] = len(events)
            events.append(e)
        for e in events:
            if e is None:
                continue
            c, (fig, berk), place, tset, tile, raw, take = e[:7]
            r = (slice(c // COLS * 8, c // COLS * 8 + 8), slice(c % COLS * 8, c % COLS * 8 + 8))
            ink, z, paper = self.ink(tset, tile, raw), l2[r], raw >> 3 & 7
            own = paper and not take
            if fig:
                figs.add(c)
                col = lambda i: self.player if berk and i == PLAYER_INK else L2COL[i]
                if own:
                    z[...] = col(paper)
                else:
                    z[self.black(1, place, tile)] = 0
                z[ink] = col(raw & 7)
                continue
            if c in figs:                                    # scenery in front of a figure
                if own:
                    z[...] = TRANS
                else:
                    z[ink | self.black(0, place, tile)] = TRANS
            if take:
                low = sc.get(c, (0, None))[0]
                raw = raw & 0xC7 | (low << 3 if low & 64 else low) & 56
            sc[c] = (raw, ink)
        out = {}
        for c in range(CELLS):
            raw, ink = sc.get(c, (0, None))
            out[c] = (18, None) if c in outside else (raw & 0x7F | 0x40, ink)
        return out, l2


def shown_cells(scr):
    """A 6912-byte screen -> (attributes 24 x 32, pixels 192 x 256)."""
    b = np.frombuffer(scr[:hwaddr.SCREEN_SIZE], np.uint8)
    rows = np.array([(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 for y in range(192)])
    px = np.unpackbits(b[(rows[:, None] + np.arange(32)[None])], axis=1).astype(bool)
    return np.frombuffer(scr[hwaddr.SCREEN_SIZE:6912], np.uint8).reshape(24, 32), px


# ---- the comparison, at every site of a running original --------------------------------------------------------------
ROW = S('local.copy.row')
TIMED, TWO = 'figure rows timed', 'figure rows two pictures before or after the original'
DRAWS = (S('local.copy.empty'), S('local.cell.colour'))      # LD (IX+0),A: a cell's colour
KINDS = {ROW: 'row', S('local.colours.run'): 'colours', S('local.colours.fill'): 'colours', S('local.colours.end'): 'back',
         S('local.room.end'): 'room',
         S('local.panel.cell'): 'panel', S('local.char.end'): 'character'}
ENDS = {S('local.colours.end'): S('local.colours.end') + 3, S('local.colours.run'): S('local.colours.run') + 3, S('local.colours.fill'): S('local.colours.fill') + 3,
        S('local.panel.cell'): S('local.panel.cell') + 3}     # room.end and char.end: at their RET


class Check:
    """before(pc) at every instruction of the original (a replay or a free run) does the same step on the build and
    compares: registers, the game's memory, ports; after a pass the scenery (bank 7) and the figures (Layer 2) with Model."""
    def __init__(self, patch, get64, regs, collect=0, irq=0):
        self.patch, self.get64, self.R = patch, get64, regs
        mem = get64()
        self.nx = Next(patch, mem)
        self.model = Model(mem, masks(mem, patch.outline), patch.player)
        self.c, self.ex, self.states = collections.Counter(), collections.defaultdict(list), []
        self.collect, self.irq, self.frame = collect, irq, 0
        self.real, self.level, self.due = 0.0, 0.0, None
        self.drawn, self.flip, self.figs, self.figs_old, self.after, self.own = {}, None, set(), set(), '', False
        self.at_end = False
        self.kept, self.may_own = None, True            # the picture before a run of colours; the game's own screen may stay a pass

    def fail(self, k, info=()):
        self.c[k + '!'] += 1
        if len(self.ex[k]) < 4:
            self.ex[k].append((self.frame,) + tuple(info))

    def before(self, pc):
        if pc in DRAWS:                                 # the original draws a cell: when, for its row
            c = self.R[8] * 256 + self.R[9] - hwaddr.ATTR
            if c in self.figs and pc == DRAWS[1] or c in self.figs_old and (pc == DRAWS[1] or c not in self.figs):
                self.drawn[c >> 5] = self.now()         # a figure's cell that changed
        elif pc == PASS_FROM or pc in KINDS:
            self.step(pc)

    def now(self):
        """The original's clock: where the last pass began the build was behind it by the lines it owes, by its own count."""
        return self.nx.clock - self.real + self.level

    def timing(self):
        """The end of a pass's copy: for each row with a figure cell, now or in the pass before, that changed: the
        television picture that shows it first there and in the build. One picture apart is as near as one change comes
        (the original spreads them over two or three); two apart is a fault unless it is a single row (late)."""
        if self.own:                                    # the game's own screen was on show while it drew: its own pictures
            self.c['passes drawn on show, as in the original'] += 1
            if not self.at_end:
                self.fail('the game\'s own screen left before it had drawn')
            if not self.may_own:
                self.fail('the game\'s own screen shown in a pass that is not a game\'s first')
            self.may_own = False
        elif self.flip is not None and not self.nx.nr[7] & 3:   # (at another speed nothing keeps the original's time)
            shows = lambda t, row: -(-(t / LINE_T + INT_LINE - 8 * row) // NLINES)
            for row in self.drawn:
                mine = self.part[0] if self.part and row < self.part[1] else self.flip
                d = int(shows(mine, row) - shows(self.drawn[row], row))
                self.c['figure rows shown %+d pictures from the original' % d] += 1
                if self.after:
                    self.c['... in the first picture after a %s: %+d' % (self.after, d)] += 1
                self.c[TIMED] += 1
                if abs(d) == 2:                         # the time is an estimate: single rows (late())
                    self.c[TWO] += 1
                    if len(self.ex[TWO]) < 4:
                        self.ex[TWO].append((self.frame, row, d))
                elif abs(d) > 2:
                    self.fail('a figure shown more than two pictures before or after the original', (row, d))
        self.drawn, self.flip = {}, None

    def step(self, pc):
        c, nx = self.c, self.nx
        kind = 'pass' if pc == PASS_FROM else KINDS[pc]
        c[kind] += 1
        mem, R = self.get64(), list(self.R)
        if self.irq:                                    # the ROM's routine writes through IY: at its own variables here
            R[10], R[11] = hwaddr.SYSVARS >> 8, 0x3A
        if self.collect and sum(1 for s in self.states if s[0] == pc) < self.collect and c[kind] % 7 == 1:
            self.states.append((pc, R, mem))
        if kind == 'pass':
            self.level = self.real - nx.v('v_debt', 2) * LINE_T
            stop, sp = PASS_TO, R[12] - 2
            if self.due is not None:
                self.fail('a pass whose picture was never shown')
            self.model.start(mem[S('local.var.map')] | mem[S('local.var.map') + 1] << 8)
            o, om, outs = _run_game(mem, R, stop, sp, watch=self.model)
        else:
            stop, sp = ENDS.get(pc), R[12]
            if kind == 'row' and R[4] != 90:
                stop, sp = S('local.copy.goon'), R[12]
            elif stop is None:                          # up to the routine's own RET
                sp = R[12] + (4 if kind == 'room' else 2)
                stop = mem[sp - 2] | mem[sp - 1] << 8
            o, om, outs = _run_game(mem, R, stop, sp)
        nx.load(mem)
        fast = kind == 'row' and nx.v('v_fast')
        if fast:                                        # the game drew at 28 MHz since the last hook
            cut = (nx.clock - self.since) * (1 - 1 / FAST)
            nx.clock -= cut
            self.real -= cut
        nx.beam, nx.outs, t0 = [], [], nx.clock
        nx.flip, nx.late, nx.flips = None, -NLINES, []
        before = nx.layer(), nx.shadow()
        speed, panel = nx.nr[7], None
        if kind == 'colours':
            if nx.p7ffd & 8:
                self.kept = before
            if pc == S('local.colours.fill'):           # the menu follows, then a game's first pass
                self.may_own, self.kept = True, None
        try:
            p = _run_next(nx, R, stop, sp, irq=self.irq)
        except Exception as x:                          # a broken build running away (a negative control)
            self.fail('hook crashed', (kind, str(x)[:80]))
            return False
        if o is None or p is None:
            self.fail('%s: the end not reached' % kind, (o is None, p is None))
            return False
        used = nx.clock - t0
        self.since = nx.clock
        self.real += used - (o[25] - R[25])
        c['original T, ' + kind] += o[25] - R[25]
        c['build T, ' + kind] += int(used)
        bad = [i for i in CMP if o[i] != p[i]]
        if bad:
            self.fail('%s: registers' % kind, [(i, o[i], p[i]) for i in bad[:4]])
        got, want = nx.game(), bytearray(om[RAM:])
        for a, v in nx.psite.items():
            want[a - RAM] = v
        if got != bytes(want):
            d = [a + RAM for a in range(3 * RAM) if got[a] != want[a] and not o[12] - DEAD <= a + RAM < o[12] and not (
                self.irq and a + RAM in SYSVARS)]
            if d:
                self.fail('%s: game memory' % kind, (len(d), ['%04X' % a for a in d[:4]]))
        if nx.outs != outs:
            self.fail('%s: ports' % kind, (outs[:3], nx.outs[:3]))
        if nx.nr[7] != (3 if nx.v('v_fast') else 0 if fast else speed):
            self.fail('speed not given back', (kind, nx.nr[7]))
        if nx.mmu != MAP:
            self.fail('memory map not given back', (kind, nx.mmu[:]))
        for b in nx.bad:
            self.fail('hook: ' + b)
        nx.bad = []
        if kind == 'pass':
            self.due = om
            self.figs_old, self.figs = self.figs, {e[0] for e in self.model.ev if e[1][0]}
            self.at_end = False
            self.drawn, self.flip, self.part, self.own = {}, None, None, not nx.p7ffd & 8
            if nx.flips:
                self.shown(before)
            elif not nx.v('v_flip') or nx.v('v_fast') == 1:                    # nothing changes: what is shown must be this pass's picture already
                self.look(om)
        elif kind == 'row':
            if nx.beam:
                self.at_end = R[4] == 90
                self.shown(before)
            if R[4] == 90:
                self.timing()
                self.after = ''
        elif kind in ('room', 'colours') and self.after != 'run of colours':
            self.after = {'room': 'room change', 'colours': 'run of colours'}[kind]
        elif kind == 'character' and nx.p7ffd & 8:      # the cell as the game's own screen has it, no figure over it
            at = R[6] * 256 + R[7] - hwaddr.ATTR
            for i in (at, at - COLS):
                y, x = divmod(i, COLS)
                (a0, p0), (a1, p1) = shown_cells(bytes(want[:6912])), shown_cells(nx.shadow())
                r = (slice(y * 8, y * 8 + 8), slice(x * 8, x * 8 + 8))
                if a0[y, x] != a1[y, x] or (p0[r] != p1[r]).any() or (nx.layer()[r] != TRANS).any():
                    self.fail('a character is not as in the game\'s own picture', (y, x))
        if kind == 'back' and self.may_own and nx.p7ffd & 8:
            self.fail('the picture before a fill shown again after it')
        if kind == 'back' and self.kept:
            a, b = nx.shadow(), bytearray(self.kept[1])
            n = hwaddr.SCREEN_SIZE
            b[n:n + CELLS] = bytes(x | 64 for x in b[n:n + CELLS])
            if not nx.p7ffd & 8 or not nx.l2 & 2 or bytes(a[:6912]) != bytes(b[:6912]) or (nx.layer() != self.kept[0]).any():
                self.fail('the picture before the run of colours not shown after it')
            self.kept = None
        if kind == 'colours' and (nx.p7ffd & 8 or nx.l2 & 2):
            self.fail('the game\'s own screen not shown while it colours all of it')
        own, sh = bytes(want[:6912]), nx.shadow()
        if nx.p7ffd & 8 and (own[0x1000 + 0xC0:0x1100] != sh[0x1000 + 0xC0:0x1100] or own[0x1AC0:] != sh[0x1AC0:]):
            self.fail('panel differs', (kind,))
        return True

    def shown(self, before):
        """The hook changed the picture: all of it (look), or the upper rows first (they are the new picture's, the lower ones
        still the old one's)."""
        nx = self.nx
        if not nx.flips:
            return
        split = (nx.copper[1] + 1) // 8 if nx.nr.get(0x62, 0) & 0xC0 else 0
        if split or len(nx.flips) > 1:
            self.part = nx.flips[0], split or (nx.copper[1] + 1) // 8
            self.c['changes of picture in two parts'] += 1
        if split:
            self.look(self.due, split, before)
        else:
            self.flip = nx.flips[-1]
            self.look(self.due)

    def whole(self, l2):
        """Two counts against the original's own cells, by no rule of the hooks or of Model.picture: where a figure's cell is the
        last in its place, each pixel the original shows in the cell's ink or in a paper that comes from the figure itself must
        stand in Layer 2, in the game's colour; the ink 1 of the object the game calls Berk (its own pointer) in the build's."""
        m, c, stack = self.model, self.c, {}
        for e in m.ev:
            stack.setdefault(e[0], []).append(e)
        lost = other = 0
        for cell, es in stack.items():
            _, (fig, _), _, tset, tile, raw, take, n, berk = es[-1]
            if not fig:
                continue
            paper = 0                                    # what the object's own cells there leave as paper, by the game's rule
            for e in (e for e in es if e[7] == n):
                low, a = paper, e[5]
                paper = low if e[6] else a >> 3 & 7
                solid = a & 64
                if e is not es[-1]:
                    paper = a & 7 if solid else paper
            z = l2[cell // COLS * 8:cell // COLS * 8 + 8, cell % COLS * 8:cell % COLS * 8 + 8]
            ink = m.ink(tset, tile, raw)
            shows = [(ink, raw & 7)]
            if paper:
                shows.append((~ink, paper))
            for px, i in shows:
                want = m.player if berk and i == PLAYER_INK else L2COL[i]
                bad = int((z[px] != want).sum())
                lost += bad
                other += bad if berk and i == PLAYER_INK else 0
                c['figure pixels of the original looked for'] += int(px.sum())
                c['... of them Berk\'s body'] += int(px.sum()) if berk and i == PLAYER_INK else 0
        if lost:
            c['figure pixels of the original missing or in another colour'] += lost
            self.fail('figure pixels the original shows and the build does not', (lost,))
        if other:
            c['pixels of Berk\'s body in another colour'] += other
            self.fail('Berk in another colour than the build\'s', (other,))

    def look(self, om, split=0, before=None):
        c, nx = self.c, self.nx
        if not split:
            self.due = None
            self.whole(nx.layer())
        out = {i for i in range(CELLS) if om[MAPS[0] + 3 * i] == 255}
        want, l2 = self.model.picture(out)
        for q in self.model.missing:
            self.fail('a picture place with no mask', (q[0], '%04X' % q[1], q[2]))
        self.model.missing.clear()
        attr, px = shown_cells(nx.shadow())
        if split:
            (a0, p0), n = shown_cells(before[1]), split * 8
            if (attr[split:ROWS] != a0[split:ROWS]).any() or (px[n:ROWS * 8] != p0[n:ROWS * 8]).any():
                self.fail('the lower rows\' scenery changed too early')
            if (nx.layer()[n:] != before[0][n:]).any():
                self.fail('the lower rows\' figures changed too early')
            same = (attr[:split] == a0[:split]).all() and (px[:n] == p0[:n]).all()      # no new room: scenery with the second part
            want = {i: w for i, w in want.items() if i < split * COLS and not same}
            l2 = np.concatenate([l2[:n], before[0][n:ROWS * 8]])
        c['passes compared'] += not split
        c['figure pixels compared'] += int((l2 != TRANS).sum())
        if not nx.p7ffd & 8 or not nx.l2 & 2:
            self.fail('bank 7 and Layer 2 not shown after a pass')
        bad = []
        for i, (a, b) in want.items():
            y, x = divmod(i, COLS)
            if attr[y, x] != a or b is not None and (px[y * 8:y * 8 + 8, x * 8:x * 8 + 8] != b).any():
                bad.append((y, x, int(attr[y, x]), a))
        c['visible: cells checked'] += CELLS if not split else 0
        c['visible: cells with a figure colour (build)'] += len(bad)
        figs = {e[0] for e in self.model.ev if e[1][0]} if not split else ()
        c['visible: cells with a figure colour (original)'] += sum(1 for i in figs if (om[self.model.base + 3 * i + 2] & 0x3F) != (want[i][0] & 0x3F))
        if bad:
            self.fail('scenery differs from the model', (len(bad), bad[:4]))
        got = nx.layer()
        if (got[:ROWS * 8] != l2).any() or (got[ROWS * 8:] != TRANS).any():
            ys, xs = np.nonzero(got[:ROWS * 8] != l2)
            self.fail('figures differ from the model', (len(ys), sorted({(int(y) // 8, int(x) // 8) for y, x in zip(ys, xs)})[:6]))
        for what, line in nx.beam[:1]:
            c['changes of picture'] += 1
            if not BEAM_OK[0] <= line <= BEAM_OK[1] + 2:
                self.fail('a change of picture starts in the beam', (what, line))
        c['lines the scenery is drawn ahead of the beam, least'] = min(c.get('lines the scenery is drawn ahead of the beam, least', NLINES), int(-nx.late))
        if nx.late > 0:
            self.fail('scenery drawn behind the beam', (int(nx.late), nx.beam[:1]))
        c['cells a pass, most'] = max(c['cells a pass, most'], len(self.model.ev))
        c['debt lines, most'] = max(c['debt lines, most'], nx.v('v_debt', 2))
        if nx.v('v_lp', 2) < nx.patch.syms['list_low'] + 16:
            self.fail('the cell list is full', (len(self.model.ev),))


def late(c, share):
    """More figure rows two pictures off than single ones (one in share)? -> {what: number}"""
    return {TWO + ', more than one in %d!' % share: c[TWO]} if c[TWO] * share > c[TIMED] else {}


def free_run(patch, mem, regs, passes, collect=0, keys=None, irq=0, clock=0, prepare=None, force=None):
    """The original run on from a state for so many passes with no key (or keys(port) -> byte), everything compared.
    force: (address, A, {address: byte}) called after the first pass, as if the game's main loop did."""
    from skoolkit.simulator import Simulator
    sim = Simulator(list(mem), {})
    sim.registers[:] = regs

    class Ports:
        def read_port(self, r, port):
            return keys(port) if keys else 0xFF

        def write_port(self, r, port, value, *x):
            pass
    sim.set_tracer(Ports())
    R, m, ops = sim.registers, sim.memory, sim.opcodes
    k = Check(patch, lambda: bytes(m), R, collect, irq)
    if prepare:
        prepare(k.nx)
    want = passes + (force is not None)
    while R[25] - regs[25] < (want + 1) * 40 * FRAME_T:
        k.frame = (R[25] - regs[25]) // FRAME_T
        k.nx.clock = clock + R[25] - regs[25] + k.real
        if R[24] == PASS_FROM:
            if force and k.c['pass'] == 1:
                for a, v in force[2].items():
                    m[a] = v
                R[0], R[12], R[24] = force[1], R[12] - 2, force[0]
                m[R[12]], m[R[12] + 1] = PASS_FROM & 255, PASS_FROM >> 8
                force = None
                continue
            if k.c['pass'] >= want:
                return k
        k.before(R[24])
        ops[m[R[24]]]()
    k.fail('the run did not come back to its main loop')
    return k


# ---- the recording, cases it does not reach, broken builds ------------------------------------------------------------
def verify(patch, rzx_path, stop=None, collect=0, progress=None):
    """Replay the recording; every pass and every other hooked place through Check. -> (Counter, examples[, states])."""
    from .simrun import play_rzx
    total, ex, states = collections.Counter(), collections.defaultdict(list), []

    class H:
        k = R = mem = None

        def on_sim(h, sim):
            h.R, h.mem, h.k = sim.registers, sim.memory, None

        def on_desync(h, *a):
            total['replay desynchronised!'] += 1

        def on_frame(h, n):
            h.n = n
            if h.k:
                h.k.frame = n
            if progress and n % 500 == 0:
                progress(n, total)

        def get(h):
            m = h.mem
            return bytes(m.m) if hasattr(m, 'm') else bytes(m[a] for a in range(65536)) if not isinstance(m, (list, bytearray)) else bytes(m)

        def before(h, pc):
            if pc == PASS_FROM or pc in KINDS or pc in DRAWS and h.k:
                if h.k is None:
                    h.k = Check(patch, h.get, h.R, collect)
                    h.k.c, h.k.ex, h.k.states = total, ex, states
                h.k.frame = getattr(h, 'n', 0)
                h.k.nx.clock = (h.k.frame + 100) * FRAME_T + h.R[25] + h.k.real      # the replay counts each frame from 0
                h.k.before(pc)
    h = H()
    n = play_rzx(rzx_path, h, stop=stop)
    total['frames'] = n
    if h.k:
        total['T the hooks add in all'] = int(h.k.real)
        ex['hook time, % of the recording'] = [round(100 * h.k.real / (FRAME_T * max(1, n)), 3)]
    return (total, dict(ex), states) if collect else (total, dict(ex))


def rooms(mem):
    """The rooms of the level in memory: those its objects stand in."""
    a, n, out = mem[S('local.var.list')] | mem[S('local.var.list') + 1] << 8, 6, set()
    while mem[a] != 0xFF:
        if mem[a] == 0xFE:
            a, n = a + 1, 13
            continue
        out.add(mem[a])
        a += n
    return sorted(r for r in out if 0 < r < 0x20)


def outside(mem, room):
    """Does the room leave cells of the screen outside (its window: 5 bytes a room, columns and rows)?"""
    a = (mem[S('local.var.windows')] | mem[S('local.var.windows') + 1] << 8) + 5 * (room - 1)
    left, right, top, bottom = mem[a + 1:a + 5]
    return left > 0 or right < COLS - 1 or top > 0 or bottom < ROWS - 1


def player_room(mem, room):
    """Both characters in that room: {address: byte}."""
    return {mem[S(v)] | mem[S(v) + 1] << 8: room for v in ('local.var.berk', 'local.var.drutt')}


class _Caught(Exception):
    """A broken build has shown its fault: no more cases are run on it."""


def in_play(patch, mem, gauge):
    """-> prepare(nx): as the hooks are after some ten seconds of play: every figure cell in its page already (ahead), the
    machine's speed measured (gauge)."""
    found, cells = masks(mem, patch.outline), figure_cells(mem)
    cmap = {'%04X.%02X' % k: '0' * 64 for k in cells if (1,) + k in found}

    def prepare(nx):
        images = paint_images(mem, cmap, found, [nx.pages[IDX_PAGE + i] for i in range(8)], patch.player, cells)
        for i, page in enumerate(images):
            nx.pages[IMG_PAGES[0] + i][:] = page
        code, at = nx.pages[CODE_PAGE], patch.syms['v_iat'] - PAGE
        code[patch.syms['v_ipage'] - PAGE] = images.next[0]
        code[at:at + 2] = images.next[1].to_bytes(2, 'little')
        code[patch.syms['v_k'] - PAGE] = gauge
    return prepare


def unit_tests(patch, states, quick=False, first=False):
    """Free runs from captured passes: as they are; interrupts on, often; every speed; every part of the frame; the
    colours run on, the menu's fill, a room change and the panel's text forced, each followed by passes. -> Counter."""
    c = collections.Counter()

    def run(name, mem, regs, n=2, **kw):
        k = free_run(patch, mem, regs, n, **kw)
        c['cases: ' + name] += 1
        for q in (TIMED, TWO):
            c[q] += k.c[q]
        if first and late(k.c, 3):
            raise _Caught('%s: %s' % (name, TWO))
        for q, v in k.c.items():
            if q.endswith('!'):
                c['%s: %s' % (name, q)] += v
                if first:
                    raise _Caught('%s: %s' % (name, q))
        if not k.c['pass']:
            c['%s: no pass was run!' % name] += 1
        return k
    states = [s for s in states if s[0] == PASS_FROM]
    for i, (_, regs, mem) in enumerate(states[:1 if quick else 2]):
        gauge = run('as captured', mem, regs, 4).nx.v('v_k')
        on = list(regs)
        on[26] = 1
        for t in (3001, 7919, 14011) if not quick else (3001,):
            c['interrupts taken in hooks and between'] += run('interrupts on', mem, on, 3, irq=t).nx.irqs
        for speed in (1, 2, 3) if not quick else (2,):
            run('speed %d kept' % speed, mem, regs, 2, prepare=lambda nx, v=speed: nx.nr.__setitem__(7, v))
        for wings, kind in ((S('local.picture.wings'), 0x1F), (S('local.picture.flight'), 0x9F)):        # Berk flies: two of his pictures with wings; bit 7: on his way up
            rec = mem[S('local.var.berk')] | mem[S('local.var.berk') + 1] << 8
            ret = S('local.colours.fill') - 1                       # a RET: only the record changes
            assert mem[ret] == 0xC9
            run('Berk with wings', mem, regs, 1, force=(ret, 0, {rec + 2: wings & 255, rec + 3: wings >> 8, rec + 8: kind}))
        for part in range(0, NLINES, 26 if not quick else 78):
            run('part of the frame', mem, regs, 1, clock=part * LINE_T)
        for name, addr, a in (('colours run on', 'local.colours.seven', 0), ('colours run on, long', 'local.colours.long', 0),
                              ('menu fill', 'local.colours.fill', 0x7F), ('time is up', 'local.text.time', 0), ('start of a game', 'local.colours.blank', 0),
                              ('score line', 'local.text.score', 0)):
            run(name, mem, regs, 1, force=(S(addr), a, {}))
        run('text over the picture', mem, regs, 0, force=(S('local.text.home'), 0, {}))
        full = in_play(patch, mem, gauge)
        for room in rooms(mem) if not quick else [r for r in rooms(mem) if outside(mem, r)][:1]:
            run('room change', mem, regs, 1, prepare=full, force=(S('local.room.start'), 0, player_room(mem, room)))
        blank = bytearray(mem)
        blank[S('local.var.map'):S('local.var.map') + 2] = bytes(2)
        run('no map yet', bytes(blank), regs)
    c.update(late(c, 50))               # most cases start with an empty store of drawn cells and the speed not measured, and owe for it: later rows
    return c


def _broken(patch, sym, new, skip=0):
    q = copy.copy(patch)
    q.page, q.page2 = bytearray(patch.page), bytearray(patch.page2)
    a = patch.syms[sym] + skip
    page, a = (q.page, a - PAGE) if a < RAM else (q.page2, a - RAM)
    page[a:a + len(new)] = new
    return q


def negative_patches(patch):
    """Broken builds, each of which unit_tests() must catch."""
    def no_site(name):
        q = copy.copy(patch)
        q.sites = [x for x in patch.sites if x[0] != S(name)]
        return q
    no_masks = copy.copy(patch)
    no_masks.pages = lambda mem: {**patch.pages(mem), MASK_PAGE: bytes(PAGE), MASK_PAGE + 1: bytes(PAGE)}
    berk = copy.copy(patch)
    berk.pages = lambda mem: {**patch.pages(mem), BERK_PAGE: colour_page([0xFF] * 8)}
    return [('the black inside and the outline left out', no_masks), ('the player in another colour', berk),
            ('a figure in front of another lost', _broken(patch, 'append', b'\xc9')),
            ('Berk on his way up taken for another figure', _broken(patch, 'h_scan.type', b'\xff', 1)),
            ('the paper of a figure\'s own cell below lost', _broken(patch, 'append.paper', b'\x18', 3)),
            ('the old picture back after a fill', _broken(patch, 'h_fill.gone', b'\xc9')),
            ('no change of picture off the beam', _broken(patch, 'change.beam', b'\xc3' + patch.syms['change.now'].to_bytes(2, 'little'))),
            ('the picture changed before the game draws', _broken(patch, 'plan', b'\xc9')),
            ('28 MHz left on', _broken(patch, 'h_pass.neg_speed', bytes(4))),
            ('the game\'s screen not shown for its fills', _broken(patch, 'show5', b'\xc9')),
            ('panel cells not copied', _broken(patch, 'copycell', b'\xc9')),
            ('scenery changes not drawn', _broken(patch, 'sccell', b'\xc9')),
            ('interrupts left on in the pass', _broken(patch, 'h_pass.neg_iff', b'\x00', 7)),
            ('room change not seen', no_site('local.room.end'))]


def auto(a, z80, name, out, say):
    from . import figoutline, nextboot, playercolour, runchecks, visiblecheck
    from . import z80tonex as zt
    md5 = lambda p: hashlib.md5(open(p, 'rb').read()).hexdigest()
    at = lambda t: os.path.join(str(out), name + t + '.nex')
    say('Game      : %s' % name)
    say('Engine    : %s (the figures on Layer 2 over the clean scenery in bank 7)' % NAME)
    ok = True

    def convert(path, patch, label):
        zt.convert(str(z80), path, None, True, quiet=True, patch=patch)
        _, t0, tn = nextboot.tail_of(path)
        start = moved_file(z80, at('_start') + '.z80') if patch else str(z80)
        bad = nextboot.check(path, start, patch, tail=(t0, t0 + tn)) + nextboot.nexload_check(path, str(z80))[0]
        if start != str(z80):
            os.remove(start)
        say('%-10s: %s  %s  boot %s' % (label, os.path.basename(path), md5(path), 'OK' if not bad else 'MISMATCH %s' % str(bad[:3])[:200]))
        return not bad
    ok = convert(at(''), None, 'Plain') and ok
    patch = Patch()
    ok = convert(at('_sprites'), patch, 'Sprites') and ok
    plain, blue = Patch(outline=False), Patch(game_player=True)
    ok = convert(at('_nooutline'), plain, 'No outline') and ok
    ok = convert(at('_blueplayer'), blue, 'Blue Berk') and ok
    toggles = dict(figoutline.toggle(name + '_nooutline.nex'))
    toggles.update(playercolour.toggle(name + '_blueplayer.nex'))
    with open(os.path.join(str(out), name + '_outputs.json'), 'w') as f:
        json.dump(dict(default=name + '_sprites.nex', plain=name + '.nex', colours={}, toggles=toggles, other=[]), f, indent=1)
    if not a.rzx:
        say('Verify    : no recording: build only, nothing verified')
    for r in list(a.rzx or []):
        quick = getattr(a, 'quick', None)
        c, ex, states = verify(patch, r, stop=max(quick, MIN_FRAMES) if quick else None, collect=5)
        fails = {k: v for k, v in c.items() if k.endswith('!')}
        fails.update(late(c, 200))
        if not c['passes compared']:
            fails['no pass was run: nothing verified'] = 1
        visiblecheck.report(runchecks.RUN, 'the 704 colour cells bank 7 shows after every pass against the scenery alone '
                            '(a model from the original\'s own cells); the original\'s screen has the figures\' colours in them',
                            c['visible: cells checked'], c['visible: cells with a figure colour (build)'],
                            c['visible: cells with a figure colour (original)'])
        u = unit_tests(patch, states)
        fails.update({k: v for k, v in u.items() if k.endswith('!')})
        for label, q in ((figoutline.MENU, plain), (playercolour.MENU, blue)):
            t = unit_tests(q, states, quick=True)
            fails.update({label + ': ' + k: v for k, v in t.items() if k.endswith('!')})
        caught = {}
        for label, q in negative_patches(patch):
            try:
                caught[label] = any(k.endswith('!') for k in unit_tests(q, states, quick=True, first=True))
            except _Caught:
                caught[label] = True
            except Exception as x:                     # a broken build may run anywhere
                caught[label] = True
                say('            negative "%s": %s' % (label, str(x)[:80]))
        runchecks.negatives(runchecks.RUN, caught)
        missed = sorted(k for k, v in caught.items() if v is not True)
        ok = ok and not fails and not missed
        say('Units     : %d cases, %d interrupts taken%s' % (sum(v for k, v in u.items() if k.startswith('cases: ')), u['interrupts taken in hooks and between'],
                                                           '' if not any(k.endswith('!') for k in u) else ' (failures)'))
        say('Negatives : %d of %d caught%s' % (len(caught) - len(missed), len(caught), '; not caught: ' + ', '.join(missed) if missed else ''))
        say('Verify    : %s  %d frames, %d passes, %d figure pixels -> %s' % (os.path.basename(str(r)), c['frames'], c['passes compared'],
            c['figure pixels compared'], 'IDENTICAL' if not fails else 'FAILED %s' % str(fails)[:900]))
        for k in sorted(c):
            if not k.endswith('!') and k != 'frames':
                say('            %s: %s' % (k, c[k]))
        for k, v in ex.items():
            say('            %s: %s' % (k, str(v)[:300]))
    say('Result    : %s' % ('PASSED' if ok else 'FAILED'))
    return ok
