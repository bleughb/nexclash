"""Stormlord's colour sheet, sprite atlas and palettes (engine stormlord; docs/COLOURS.md).

The sheet is the owner's painting, Stormlord_PAINTING_SPRITES.png, and its layout json (a reference file: it
holds the game's graphics). The layout gives, for every source graphic the game draws, each pixel's colour-map
key (the canonical source byte as %04X, items with @%02X for their ink attribute), bit and code (1 ink, 2 the
figure's enclosed paper, 0 outside the figure). From it and a colour map this module makes:
  - the atlas: 768 4-bit patterns (asm/stormlord_hooks.asm): each large graphic n (24 x 16) in both orientations
    in the default shape (ink 1, enclosed paper 2 black, outside see-through) and painted; the carried items
    by ink; the small records (16 x 8) by phase, painted;
  - the palette banks: one per colour group (GROUPS), at most 15 colours each, and bank 15 for the flash;
  - the strict import of an edited sheet (import_sheet): it refuses, naming the figure and the pixel, a size
    change, paint outside a figure, a colour that is not a swatch, two copies of one pixel painted differently,
    and a group with more than 15 colours; it never drops paint.
Orientation: o = 0 is the tape's own (the bytes stormlord.z80 holds), o = 1 mirrored. The layout's canonical
bytes are the tape's except where it holds a graphic mirrored (FLIP, found from its check bytes).
"""
import collections
import hashlib
import json
import os

from . import coloursheet as cs

LAYOUT = 'Stormlord_PAINTING_SPRITES_layout.json'
GFX1, GFX2 = 0xC9ED, 0xC71D
ITEMS = {0x27: 0, 0x28: 1, 0x2D: 2, 0x30: 3}            # carried items, painted per ink (their key, pot, ...)
P_ITEM, P_SMALL, NPAT = 512, 704, 768
KEYS = 'stormlord-1: %04X canonical source byte, optional @%02X native item attribute, bit 0 = left'
FLASH_BANK = 15
COLOURS16 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE3, 0x1C, 0x1F, 0xFC, 0xFF)

# colour groups: one palette bank each (at most 15 colours in all the group's figures together)
GROUPS = [
    ('Stormlord: head, body, arms and sword', [n for n in range(1, 0x16, 2)] + [0x17, 0x18], []),
    ('Stormlord: legs', [n for n in range(2, 0x17, 2)], []),
    ('Dragon', [0x19, 0x1A], []),
    ('Hatchling', [0x1B], []),
    ('Eggs and chess pieces', [0x1C, 0x1D, 0x24, 0x25, 0x2E, 0x2F], []),
    ('Worms', [0x1E, 0x1F], []),
    ('Fire balls', [0x20, 0x21, 0x22, 0x23], []),
    ('Fairies', [0x26, 0x29, 0x2A, 0x2B], []),
    ('Springboard', [0x2C], []),
    ('Carried items', [0x27, 0x28, 0x2D, 0x30], []),
    ('Stars and the rising shot', [], [1, 2]),
    ('Rising creature', [], [3, 4, 5, 6, 7]),
    ('Bees, heart and raindrop', [], [8, 9, 10, 11]),
]
GROUP_OF_LARGE = {n: g for g, (_, ns, _) in enumerate(GROUPS) for n in ns}
GROUP_OF_SMALL = {r: g for g, (_, _, rs) in enumerate(GROUPS) for r in rs}


class SheetError(ValueError):
    """An edited sheet the build cannot use; the message names every figure and pixel."""


def rgb8(rgb):
    """RGB (the sheet's swatch) -> Next RRRGGGBB, exact or ValueError."""
    r, g, b = rgb
    v = (round(r * 7 / 255) << 5) | (round(g * 7 / 255) << 2) | (round(b * 7 / 255) >> 1)
    if cs.palette_rgb([v])[0] != tuple(rgb):
        raise ValueError('colour %s is not one of the Next\'s 256' % (tuple(rgb),))
    return v


def mirror_row(bits, w):
    return [bits[w - 1 - x] for x in range(w)]


def layout_path(ref_dir):
    return os.path.join(ref_dir, LAYOUT)


class Sheet:
    """The layout's geometry with the game's bytes (mem: 64K of the tape start)."""

    def __init__(self, layout, mem):
        self.lay = cs.load_layout(layout) if isinstance(layout, str) else layout
        self.mem = mem
        self.pal = [tuple(c) for c in self.lay['palette']]
        self.large = {}             # (n, variant or '') -> {(c, r): (key, bit, code, dflt)} canonical orientation
        self.small = {}             # (r, phase) -> the same; phase None = one drawing for all four phases
        self.views = collections.defaultdict(list)     # source -> [(composite index, part)]
        for ci, comp in enumerate(self.lay['composites']):
            for p in cs._parts_of(comp):
                base = int(p['id'][1:], 16)
                var = ''
                for k in p['keys']:
                    if '@' in k:
                        var = k.split('@')[1]
                        break
                px = {(c, r): (key, bit, code, dflt) for c, r, key, bit, code, dflt in p['pixels']}
                if base >= GFX1 + 48:
                    src = ((base - GFX1) // 48, var)
                    self.large[src] = px
                else:
                    r, ph = (base - GFX2) // 64, ((base - GFX2) % 64) // 16
                    src = (r, ph if len(p.get('phase_bases', [base])) == 1 else None)
                    self.small[src] = px
                self.views[src].append((ci, p))
        # the layout's canonical bytes: the tape's, or (graphics it caught turned round) the mirror of them
        self.flip = {}
        for (n, var), px in self.large.items():
            tape = self.bits(n)
            canon = [[0] * 24 for _ in range(16)]
            for (c, r), (key, bit, code, dflt) in px.items():
                canon[r][c] = 1 if code == 1 else 0
            if canon == tape:
                self.flip[n] = False
            elif canon == [mirror_row(row, 24) for row in tape]:
                self.flip[n] = True
            else:
                raise ValueError('layout graphic %02X matches neither orientation of the game\'s bytes' % n)
        for (r, ph), px in self.small.items():
            for s in (range(4) if ph is None else [ph]):
                live = self.small_bits(r, s)
                want = self._small_shape(px, s if ph is None else 0)
                if [[1 if v == 1 else 0 for v in row] for row in want] != live:
                    raise ValueError('layout record %X phase %d does not match the game\'s bytes' % (r, s))

    # the game's bytes
    def bits(self, n):
        a = GFX1 + 48 * n
        return [[self.mem[a + 3 * r + x // 8] >> (7 - x % 8) & 1 for x in range(24)] for r in range(16)]

    def small_bits(self, r, s):
        a = GFX2 + 64 * r + 16 * s
        return [[self.mem[a + 2 * y + x // 8] >> (7 - x % 8) & 1 for x in range(16)] for y in range(8)]

    # one pixel's colour (layout palette index, 0 = see-through)
    @staticmethod
    def colour(cmap, key, bit, code, dflt):
        e = cmap.get(key)
        if e is not None and len(e) > 3 and e[3] & (0x80 >> bit):
            return 0
        nib = e[2][bit] if e is not None else 0
        if code == 0:
            return nib
        return nib or dflt

    def _grid(self, px, w, h, fn):
        g = [[0] * w for _ in range(h)]
        for (c, r), (key, bit, code, dflt) in px.items():
            g[r][c] = fn(key, bit, code, dflt)
        return g

    def _orient(self, n, grid, o):
        """canonical grid -> the tape's orientation, then o."""
        if self.flip.get(n):
            grid = [mirror_row(row, 24) for row in grid]
        if o:
            grid = [mirror_row(row, 24) for row in grid]
        return grid

    def variant(self, n, v=None):
        """The layout's source for graphic n (items: ink v, else the first painted ink)."""
        if n in ITEMS:
            vs = sorted(var for (m, var) in self.large if m == n)
            want = '%02X' % (0x40 + v) if v is not None else None
            return (n, want if want in vs else (vs[0] if vs else ''))
        return (n, '')

    def shape(self, n, o):
        """Default look: 1 ink, 2 enclosed paper (black), 0 see-through; graphics the sheet lacks: 1.0's box."""
        src = self.variant(n)
        if src in self.large:
            return self._orient(n, self._grid(self.large[src], 24, 16, lambda k, b, code, d: code), o)
        g = [[1 if v else 2 for v in row] for row in self.bits(n)]
        return [mirror_row(row, 24) for row in g] if o else g

    def painted(self, cmap, n, o, v=None):
        """Painted look: layout palette indices (0 see-through)."""
        src = self.variant(n, v)
        if src in self.large:
            return self._orient(n, self._grid(self.large[src], 24, 16,
                                              lambda k, b, code, d: self.colour(cmap, k, b, code, d)), o)
        return [[0] * 24 for _ in range(16)]

    def _small_shape(self, px, s):
        g = [[0] * 16 for _ in range(8)]
        for (c, r), (key, bit, code, dflt) in px.items():
            if 0 <= c + 2 * s < 16:
                g[r][c + 2 * s] = code
        return g

    def small_painted(self, cmap, r, s):
        px, shift = self.small.get((r, s)), 0
        if px is None:
            px, shift = self.small.get((r, None)), 2 * s
        g = [[0] * 16 for _ in range(8)]
        if px:
            for (c, y), (key, bit, code, dflt) in px.items():
                v = self.colour(cmap, key, bit, code, dflt)
                if v and not 0 <= c + shift < 16:
                    raise SheetError('%s: paint at column %d leaves the figure in phase %d'
                                     % (self.name_of((r, None)), c, s))
                if 0 <= c + shift < 16:
                    g[y][c + shift] = v
        return g

    def name_of(self, src):
        v = self.views.get(src)
        return self.lay['composites'][v[0][0]].get('name', str(src)) if v else str(src)

    # the atlas's sources, each with its colour group
    def sources(self, cmap):
        """-> [(pattern number of the left / only half, group or None, grid, width)]"""
        out = []
        for look in (0, 1):
            for n in range(64):
                for o in (0, 1):
                    p = ((look * 64 + n) * 2 + o) * 2
                    if look == 0:
                        out.append((p, None, self.shape(n, o), 24))
                    else:
                        out.append((p, GROUP_OF_LARGE.get(n), self.painted(cmap, n, o), 24))
        for n, i in ITEMS.items():
            for v in range(8):
                for o in (0, 1):
                    out.append((P_ITEM + ((i * 8 + v) * 2 + o) * 2, GROUP_OF_LARGE[n], self.painted(cmap, n, o, v), 24))
        for r in range(16):
            for s in range(4):
                out.append((P_SMALL + 4 * r + s, GROUP_OF_SMALL.get(r), self.small_painted(cmap, r, s), 16))
        return out

    def banks(self, cmap):
        """-> [sorted layout indices of group g] (its bank's entries 1..), or SheetError past 15 colours."""
        cols = [set() for _ in GROUPS]
        for p, g, grid, w in self.sources(cmap):
            if g is not None:
                for row in grid:
                    cols[g].update(v for v in row if v)
        bad = [(g, sorted(c)) for g, c in enumerate(cols) if len(c) > 15]
        if bad:
            raise SheetError('\n'.join('colour group "%s" uses %d colours, at most 15: %s' % (
                GROUPS[g][0], len(c), ', '.join(str(self.pal[i]) for i in c)) for g, c in bad))
        return [sorted(c) for c in cols]

    def atlas(self, cmap):
        """-> (98,304 atlas bytes, 768-byte bank table, the Enhanced palette (256 RRRGGGBB))."""
        banks = self.banks(cmap)
        entry = [{idx: k + 1 for k, idx in enumerate(b)} for b in banks]
        pat = bytearray(NPAT * 128)
        btab = bytearray(NPAT)
        for p, g, grid, w in self.sources(cmap):
            halves = [(p, 0)] + ([(p + 1, 16)] if w == 24 else [])
            for q, x0 in halves:
                for r, row in enumerate(grid):
                    for x in range(16):
                        sx = x0 + x
                        v = row[sx] if sx < w else 0
                        if g is not None and v:
                            v = entry[g][v]
                        if x & 1:
                            pat[q * 128 + r * 8 + x // 2] |= v
                        else:
                            pat[q * 128 + r * 8 + x // 2] |= v << 4
                btab[q] = (g << 4) if g is not None else 0
        pal = bytearray(256)
        for g, b in enumerate(banks):
            for k, idx in enumerate(b):
                pal[16 * g + 1 + k] = rgb8(self.pal[idx])
        pal[16 * FLASH_BANK + 1] = 0xFF
        return bytes(pat), bytes(btab), bytes(pal)

    def rgb_of_entry(self, cmap):
        """{(bank, entry): RGB} of the Enhanced palette (the verifier's model)."""
        out = {}
        for g, b in enumerate(self.banks(cmap)):
            for k, idx in enumerate(b):
                out[(g, k + 1)] = self.pal[idx]
        return out


def default_palette():
    """1.0's sprite palette: bank n (ink + 8 BRIGHT) entry 1 = that colour, entry 2 = black."""
    pal = bytearray(256)
    for n in range(16):
        pal[16 * n + 1] = COLOURS16[n]
    return bytes(pal)


def ori_table(mem):
    """ORI: for graphic n (0-63) a byte offset whose value tells the orientation, and the tape's value there."""
    out = bytearray()
    for n in range(64):
        a = GFX1 + 48 * n
        rows = [mem[a + 3 * r:a + 3 * r + 3] for r in range(16)] if n <= 0x30 else []
        off = 0xFF
        for r, row in enumerate(rows):
            v = (row[0] << 16) | (row[1] << 8) | row[2]
            mv = int(format(v, '024b')[::-1], 2)
            mrow = [mv >> 16, (mv >> 8) & 255, mv & 255]
            k = next((k for k in range(3) if row[k] != mrow[k]), None)
            if k is not None:
                off = 3 * r + k
                break
        out += bytes([off, mem[a + off] if off != 0xFF else 0])
    return bytes(out)


def identity(peek, layout):
    """docs/COLOURS.md "Identity": the sheet's keys, the game bytes they follow, the layout's geometry."""
    lay = cs.load_layout(layout) if isinstance(layout, str) else layout
    data = bytes(peek(a) for a in range(0xC75D, 0xD31D))
    return {'schema': 1, 'game': 'stormlord', 'engine': 'stormlord', 'keys': KEYS,
            'inputs': hashlib.md5(data).hexdigest(), 'geometry': lay.get('identity', {}).get('geometry')}


# ---------------------------------------------------------------------------------------------
# the strict import of an edited sheet
# ---------------------------------------------------------------------------------------------

def _sheet_pixels(lay):
    """Every sheet pixel a figure shows: {(x, y): (composite index, part, pixel)} and the composites' boxes."""
    own = {}
    for ci, comp in enumerate(lay['composites']):
        parts = cs._parts_of(comp)
        o = cs.owners(dict(parts=parts), clear=bool(lay.get('paint_clear')))
        ox, oy = comp.get('ox', 0), comp.get('oy', 0)
        for (px, py), (n, i) in o.items():
            if ox <= px < ox + comp['w'] and oy <= py < oy + comp['h']:
                own[(comp['x'] + px - ox, comp['y'] + py - oy)] = (ci, parts[n], parts[n]['pixels'][i])
    return own


def import_sheet(png, layout, mem, base=None, leave_out=()):
    """An edited sheet -> its colour map, or SheetError naming every problem (figure and pixel). base: the
    sheet as delivered (default: redrawn from the layout's own map) for the pixels outside the figures. Paint on
    a see-through pixel round a figure (outside the shape the game draws) is refused like paint between figures;
    leave_out: sheet pixels (x, y) the caller has decided to leave as delivered (reported by the caller)."""
    from PIL import Image
    lay = cs.load_layout(layout)
    img = Image.open(png)
    if list(img.size) != lay['size']:
        raise SheetError('the sheet is %d x %d; it must stay %d x %d (no scaling, no cropping)'
                         % (img.size + tuple(lay['size'])))
    img = img.convert('RGB')
    pal = [tuple(c) for c in lay['palette']]
    exact = {c: i for i, c in enumerate(pal)}
    exact[cs.TRANSP_RGB] = 0
    if base is None:
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            cs.redraw(layout, {k: v for k, v in lay.get('colours', {}).items()}, os.path.join(d, 'b.png'),
                      os.path.join(d, 'b.json'))
            ref = Image.open(os.path.join(d, 'b.png')).convert('RGB')
    else:
        ref = Image.open(base).convert('RGB')
    own = _sheet_pixels(lay)
    names = lambda ci: lay['composites'][ci].get('name') or lay['composites'][ci]['group']
    errs = []
    w, h = lay['size']
    for y in range(h):
        for x in range(w):
            v = img.getpixel((x, y))
            if (x, y) in own:
                if v not in exact:
                    errs.append('%s, sheet pixel %d,%d: colour %s is not one of the swatches' % (
                        names(own[(x, y)][0]), x, y, v))
            elif v != ref.getpixel((x, y)):
                near = min(own, key=lambda q: (q[0] - x) ** 2 + (q[1] - y) ** 2)
                errs.append('sheet pixel %d,%d: paint outside a figure (near %s)' % (x, y, names(own[near][0])))
    if errs:
        raise SheetError('\n'.join(errs[:40] + (['... %d more' % (len(errs) - 40)] if len(errs) > 40 else [])))
    # what each figure pixel asks for, against the layout's own map: changes only; one answer per key bit
    base_map = lay.get('colours', {})
    want = {}
    leave_out = set(leave_out)
    for (x, y), (ci, part, (c, r, key, bit, code, dflt)) in own.items():
        idx = exact[img.getpixel((x, y))]
        was = Sheet.colour(base_map, key, bit, code, dflt)
        if idx == was or (x, y) in leave_out:
            continue
        if code == 0 and not was:
            errs.append('%s, sheet pixel %d,%d: paint on the see-through grey round the figure (outside the shape '
                        'the game draws)' % (names(ci), x, y))
            continue
        prev = want.get((key, bit))
        if prev and prev[0] != idx:
            errs.append('one pixel of the game painted two ways: %s at %d,%d and %s at %d,%d (a shared pixel: '
                        'use one colour on every copy)' % (names(prev[1]), prev[2], prev[3], names(ci), x, y))
        else:
            want[(key, bit)] = (idx, ci, x, y, code, dflt, part['entries'][key])
    if errs:
        raise SheetError('\n'.join(errs[:40]))
    cmap = {k: [v[0], v[1], list(v[2])] + list(v[3:4]) for k, v in base_map.items()}
    for (key, bit), (idx, ci, x, y, code, dflt, ent) in want.items():
        e = cmap.setdefault(key, [ent[0], ent[1], [0] * 8])
        if idx == 0:                               # painted see-through
            e[2][bit] = 0
            if code:
                while len(e) < 4:
                    e.append(0)
                e[3] |= 0x80 >> bit
        else:
            if len(e) > 3:
                e[3] &= ~(0x80 >> bit)
            e[2][bit] = 0 if (code and idx == dflt) else idx
    cmap = {k: (e if len(e) > 3 and e[3] else e[:3]) for k, e in cmap.items() if any(e[2]) or (len(e) > 3 and e[3])}
    sheet = Sheet(lay, mem)
    try:
        sheet.banks(cmap)
    except SheetError as e:
        # name the figures that bring each group's colours beyond 15
        lines = [str(e)]
        for (key, bit), (idx, ci, x, y, code, dflt, ent) in sorted(want.items(), key=lambda kv: kv[1][2:4]):
            lines.append('  changed at %d,%d in %s: %s' % (x, y, names(ci), pal[idx] if idx else 'see-through'))
        raise SheetError('\n'.join(lines[:41]))
    for (r, s) in [(r, s) for r in range(16) for s in range(4)]:
        sheet.small_painted(cmap, r, s)            # paint that a moving small figure would lose: SheetError
    return cmap
