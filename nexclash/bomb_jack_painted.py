"""Bomb Jack: the paintings as the picture pack beside the patch ("Painted scenery"; games/bomb_jack.md, docs/formats/NXB.md). Layer 2 shows
places, platforms, panel, texts and pages, the sprites take painted patterns; asm/bomb_jack_pack.asm reads the pack on the Next,
asm/bomb_jack_paint.asm draws from it.

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    places/p1.png to p5.png    208 x 192, a palette each, at most 80 colours
    panel.png       48 x 192, palette numbers 190 to 222; fonts.png, 128 x 16: the digits of player 1, of player 2 below; icons.png, 64 x 32:
                    a life of player 1, of player 2, in its first two cells of 16 x 16; both in the panel's palette, 255 see-through
    letters.png     256 x 48: 0-9 A-Z . , ! ? - : ' three times, each in five shades and black, its first colour see-through
    platforms.json  shades: {place: four colours}; tiles: {address in the game: six rows of 8 digits, 0 see-through}
    figures.json    sets: colours; blocks: {address in the game: {set, dots: 16 rows of 24 digits}}; labels.json: the four score labels
    pages/          menu.png, scores.png, name.png, bonus.png: 208 x 192, over.png: 128 x 40, all six times as large, over.png's surround one
                    colour; player_lit.png: 46 x 16, the panel's two names lit, one above the other, six times as large. name.png, bonus.png and player_lit.png may be missing
    opening.png     256 x 192, a palette, at most 256 colours: the opening picture; it may be missing
Without them the engine builds what it built before.

Codec nxc.bomb-jack-painted-zx0@1, colours as NEXTREG 0x44 takes them (RRRGGGBB, then the lowest bit of blue; bit 7: in front of the sprites):
    kind 0, the place 0 to 4, and kind 1, 0 menu, 1 high scores, 2 name entry, 3 bonus: 80 colours, the platforms' four, six u16 lengths, six ZX0
        streams of 8,192 bytes: Layer 2 at 256 x 192, columns 208 to 255 empty
    kind 2, 0: the 66 fixed colours from 80 on, the panel's 33 from 190 on, ten u16 lengths, ten ZX0 streams: Layer 2 with the panel alone, the
        four pages of parts (asm/bomb_jack_shared.asm A_*)
    kind 3, 0: 256 colours of the sprites, the hooks' tables (98 blocks of 4 bytes, 15 tiles, 4 labels of 4), two u16 lengths, two ZX0 streams: the
        patterns
    kind 4, 0: the opening picture: 256 colours, six u16 lengths, six ZX0 streams: Layer 2 at 256 x 192
"""
import json
import os
import struct

GAME_ID, FITS, CODEC, SYSTEM = 'bomb-jack-1986', 'bombjack.places.1', 'nxc.bomb-jack-painted-zx0@1', 'spectrum-next'
TOGGLE = 'Painted scenery'
PACK_BANK, PACK_BASE = 13, 0xE000                     # not-address: pages 26, the reader, and 27, the hooks' page
PAGE, W, H, CLEAR, KEYCOL = 8192, 208, 192, 255, 0xE3
NPLACE, NFIXAT, NFIX, NTILE, NLETTER, NLIT, NCURSOR, NPANEL, NPANELS, FRONT = 80, 80, 66, 112, 116, 132, 140, 190, 33, 0x80
PAGES = ('menu', 'scores', 'name', 'bonus')
SETS = ('jack', 'walkers', 'flyers', 'birds', 'saucers', 'balls', 'coins', 'bombs', 'stars')
S_LABELS, S_TILES = 9, 10                             # not-address: palette offsets behind the figures'
A_CELLS = 0x1A00                                      # not-address: page 27: the colour cells of the game's own opening picture
A_DIGIT, A_DGRND, A_LIFE, A_LGRND, A_TILE, A_NAME = 0x1800, 0x1D00, 0x1800, 0x1A00, 0x1400, 0x16D0
PAINTED = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ.,!?-:\''
# the characters the paintings do not have, in their letters' six lines: a bit a dot, columns 1 to 6
SIGNS = {'"': '363612000000', '#': '143E14143E14', '$': '1E283C0A3C08', '%': '32340810262C', '&': '182418352231', '(': '0C1818180C06',
         ')': '18060606060C', '*': '002A1C1C2A00', '+': '000C3F0C0C00', '/': '03060C183020', ';': '000C000C0C18', '<': '060C1818060C',
         '=': '003C00003C00', '>': '180C06060C18', '@': '1E3337373E1E', '[': '1E1818181E00', '\\': '3018180C0603', ']': '1E0606061E00',
         '^': '0C1E3F0C0C0C', '_': '00000000003F', '`': '1E303830303F', '{': '0E1830180E00', '|': '0C0C0C0C0C0C',
         '}': '1C0603061C00', '~': '001A2C000000', '\x7f': '1E212D292D1E'}


def folder():
    f = os.environ.get('NEXCLASH_PAINTINGS')
    if f and not os.path.isdir(f):
        raise ValueError('NEXCLASH_PAINTINGS: no such folder: %s' % f)
    return f or None


def next_colour(rgb):
    """RGB, 0 to 255 -> the colour of the Next nearest to it, 0 to 7 each"""
    return tuple((v * 7 + 127) // 255 for v in rgb)


def pair(c, front=0):
    """A colour of the Next (0 to 7 each) -> its two bytes. The one Layer 2 takes for see-through becomes its neighbour."""
    r, g, b = c
    if r << 5 | g << 2 | b >> 1 == KEYCOL:
        g = 1
    return bytes((r << 5 | g << 2 | b >> 1, b & 1 | front))


def _colours(seq, n):
    if len(seq) > n:
        raise ValueError('%d colours: %d at most' % (len(seq), n))
    return b''.join(pair(c) for c in seq).ljust(2 * n, b'\0')


def _open(paint, *name, size, mode='P'):
    from PIL import Image
    im = Image.open(os.path.join(paint, *name))
    if im.size != size or mode and im.mode != mode:
        raise ValueError('%s: %s %s, %s of %d x %d is wanted' % (('/'.join(name), im.mode, im.size, mode or 'a picture') + size))
    return im


def _palette(im):
    p = (im.getpalette() + [0] * 768)[:768]
    return [next_colour(p[3 * k:3 * k + 3]) for k in range(256)]


def place(paint, n):
    """The painting of place n (0 to 4) -> its colours, its 208 x 192 numbers"""
    im = _open(paint, 'places', 'p%d.png' % (n + 1), size=(W, H))
    px = im.tobytes()
    if max(px) >= NPLACE:
        raise ValueError('p%d.png uses palette number %d: 0 to %d are its own' % (n + 1, max(px), NPLACE - 1))
    return _palette(im)[:max(px) + 1], px


def dots(paint, name, w, h):
    """A picture of pages/, six times as large -> its w x h colours, one for each flat block"""
    im = _open(paint, 'pages', name + '.png', size=(6 * w, 6 * h), mode=None).convert('RGB')
    px = im.tobytes()
    out, line = [], 18 * w                           # bytes a line of the picture
    for y in range(h):
        rows = [px[(6 * y + j) * line:(6 * y + j + 1) * line] for j in range(6)]
        first = [rows[0][18 * x:18 * x + 3] for x in range(w)]
        if any(r != rows[0] for r in rows) or b''.join(c * 6 for c in first) != rows[0]:
            raise ValueError('pages/%s.png: line %d has a block that is not flat' % (name, y))
        out += [tuple(c) for c in first]
    return out


def page_name(paint, n):
    """The picture a page is shown with: name entry and bonus have the high scores' until they have their own"""
    return PAGES[n] if os.path.exists(os.path.join(paint, 'pages', PAGES[n] + '.png')) else 'scores'


def page(paint, n):
    d = [next_colour(c) for c in dots(paint, page_name(paint, n), W, H)]
    col = sorted(set(d))
    if len(col) > NPLACE:
        raise ValueError('pages/%s.png has %d colours: %d at most' % (PAGES[n], len(col), NPLACE))
    at = {c: k for k, c in enumerate(col)}
    return col, bytes(at[c] for c in d)


def screen(px):
    """208 x 192 numbers -> Layer 2's six pages, the panel's columns empty"""
    b = b''.join(px[W * y:W * y + W] + bytes((CLEAR,)) * (256 - W) for y in range(H))
    return [b[k:k + PAGE] for k in range(0, 6 * PAGE, PAGE)]


def shades(paint, n):
    with open(os.path.join(paint, 'platforms.json')) as f:
        return [next_colour(c) for c in json.load(f)['shades'][str(n + 1)]]


class Parts:
    """Letters, digits, panel, plate, platforms: Layer 2's fixed colours and the pages they lie in"""

    def __init__(self, paint):
        self.paint = paint
        im = _open(paint, 'panel.png', size=(48, H))
        self.panel, pal = im.tobytes(), _palette(im)
        self.fonts, self.icons = (_open(paint, n + '.png', size=s).tobytes() for n, s in (('fonts', (128, 16)), ('icons', (64, 32))))
        bad = [v for q in (self.panel, self.fonts, self.icons) for v in set(q) if v != CLEAR and not NPANEL <= v < NPANEL + NPANELS]
        if bad or CLEAR in self.panel:
            raise ValueError('panel.png, fonts.png, icons.png: palette numbers %d to %d are the panel\'s' % (NPANEL, NPANEL + NPANELS - 1))
        self.panel_colours = pal[NPANEL:NPANEL + NPANELS]
        self.fixed = {}                              # palette number: (colour, in front of the sprites)
        self._letters()
        self._plate()
        self._names()
        with open(os.path.join(paint, 'platforms.json')) as f:
            tiles = json.load(f)['tiles']
        self.tiles = [b''.join(bytes(CLEAR if c == '0' else NTILE + int(c) - 1 for c in r) for r in tiles[k]) for k in sorted(tiles)]
        if len(self.tiles) != 15 or any(len(t) != 48 for t in self.tiles):
            raise ValueError('platforms.json: 15 tiles of 8 x 6 are wanted')

    def _letters(self):
        im = _open(self.paint, 'letters.png', size=(256, 48))
        px, pal, self.glyphs = im.tobytes(), _palette(im), []
        rows = []                                    # each alphabet's five shades, from the top line of its 0
        for a in range(3):
            line = lambda y: [v for v in px[(16 * a + y) * 256:(16 * a + y) * 256 + 8]]
            black = line(0)[2]
            rows.append([next(v for v in line(y) if v not in (0, black)) for y in range(1, 6)])
        order = rows[1] + [black] + rows[0] + rows[2]
        if len(set(order)) != 16 or set(px) - set(order) - {0}:
            raise ValueError('letters.png: three times five shades, black and the see-through colour are wanted')
        number = {v: NLETTER + k for k, v in enumerate(order)}
        number[0] = CLEAR
        self.fixed.update({number[v]: (pal[v], FRONT) for v in order})
        for a in range(3):
            g = {}
            for k, c in enumerate(PAINTED):
                x, y = 8 * (k % 32), 16 * a + 8 * (k // 32)
                g[c] = bytes(number[v] for r in range(8) for v in px[(y + r) * 256 + x:][:8])
            shade = [number[v] for v in rows[a]] + [number[rows[a][1]]]
            for c, bits in SIGNS.items():
                g[c] = self.sign(bytes.fromhex(bits), shade, number[black])
            self.glyphs.append([g.get(chr(k).upper(), bytes((CLEAR,)) * 64) for k in range(32, 128)])
        cursor = [number[v] for v in rows[2]]
        own = {number[black]: NCURSOR, CLEAR: CLEAR, **{v: NCURSOR + 1 + k for k, v in enumerate(cursor)}}
        self.glyphs[2][ord('^') - 32] = bytes(own[v] for v in self.glyphs[2][ord('^') - 32])
        self.fixed.update({own[v]: self.fixed[v] for v in own if v != CLEAR})

    @staticmethod
    def sign(rows, shade, black):
        on = {(x + 1, y + 1) for y, r in enumerate(rows) for x in range(6) if r >> (5 - x) & 1}
        near = {(x + i, y + j) for x, y in on for i in (-1, 0, 1) for j in (-1, 0, 1)}
        return bytes(shade[y - 1] if (x, y) in on else black if (x, y) in near else CLEAR for y in range(8) for x in range(8))

    def _plate(self):
        d = dots(self.paint, 'over', 128, 40)
        key = d[0]
        col = sorted({next_colour(c) for c in d if c != key})
        if len(col) > NTILE - NFIXAT:
            raise ValueError('pages/over.png has %d colours: %d at most' % (len(col), NTILE - NFIXAT))
        at = {c: NFIXAT + k for k, c in enumerate(col)}
        self.fixed.update({v: (c, FRONT) for c, v in at.items()})
        self.plate = bytes(CLEAR if c == key else at[next_colour(c)] for c in d)

    def _names(self):
        cut = lambda px, y: b''.join(px[48 * (y + r) + 1:][:46] for r in range(8))
        plain = [cut(self.panel, y) for y in (8, 152)]
        if os.path.exists(os.path.join(self.paint, 'pages', 'player_lit.png')):
            px = [next_colour(c) for c in dots(self.paint, 'player_lit', 46, 16)]
            number = {c: NPANEL + k for k, c in reversed(list(enumerate(self.panel_colours)))}
            for c in px:
                if c not in number:
                    number[c] = NLIT + sum(NLIT <= v < NCURSOR for v in number.values())
                    if number[c] >= NCURSOR:
                        raise ValueError('pages/player_lit.png: more than %d colours that the panel does not have' % (NCURSOR - NLIT))
                    self.fixed[number[c]] = c, 0
            lit = [bytes(number[c] for c in px[46 * y:46 * (y + 8)]) for y in (0, 8)]
        else:                                        # the letters all in white
            ground = {self.panel[48 * 20 + 20], self.panel[48 * 15 + 4]}
            self.fixed[NLIT] = (7, 7, 7), 0
            lit = [bytes(v if v in ground else NLIT for v in p) for p in plain]
        self.names = plain[0], lit[0], plain[1], lit[1]

    def colours(self):
        return (b''.join(pair(*self.fixed.get(NFIXAT + k, ((0, 0, 0), 0))) for k in range(NFIX)) + b''.join(pair(c) for c in self.panel_colours))

    def pages(self):
        """The ten pages of the pack's entry"""
        show = b''.join(bytes((CLEAR,)) * W + self.panel[48 * y:48 * y + 48] for y in range(H))
        rows = lambda y, n: self.panel[48 * y:48 * (y + n)]
        digits = b''.join(self.fonts[128 * (8 * p + r) + 8 * k:][:8] for p in range(2) for k in range(10) for r in range(8))
        lives = b''.join(self.icons[64 * r + 16 * p:][:16] for p in range(2) for r in range(16))
        parts = [bytearray(b''.join(g).ljust(PAGE, bytes((CLEAR,)))) for g in self.glyphs] + [bytearray(PAGE)]
        for n, at, b in ((0, A_DIGIT, digits), (0, A_DGRND, rows(16, 8) + rows(160, 8)), (1, A_LIFE, lives), (1, A_LGRND, rows(24, 16) + rows(168, 16)),
                         (3, 0, self.plate), (3, A_TILE, b''.join(self.tiles)), (3, A_NAME, b''.join(self.names))):
            parts[n][at:at + len(b)] = b
        if any(len(q) != PAGE for q in parts):
            raise ValueError('the parts do not fit their pages')
        return [show[k:k + PAGE] for k in range(0, 6 * PAGE, PAGE)] + [bytes(q) for q in parts]


class Figures:
    """The painted figures as sprite patterns, the hooks' tables for them. ranges: the engine's RANGES"""

    def __init__(self, paint, ranges, place_shades=0, labels=True):
        with open(os.path.join(paint, 'figures.json')) as f:
            d = json.load(f)
        with open(os.path.join(paint, 'labels.json')) as f:
            lab = json.load(f)
        with open(os.path.join(paint, 'platforms.json')) as f:
            plat = json.load(f)
        self.pats, seen, self.dots = [], {}, {}
        sets = [[next_colour(c) for c in d['sets'][n]] for n in SETS] + [[next_colour(c) for c in lab['colours']], shades(paint, place_shades)]
        self.sets = sets
        self.colours = b''.join(pair((0, 0, 0)) + _colours(s, 15) for s in sets).ljust(512, b'\0')

        def pattern(rows, x):
            t = b''.join(bytes(int(q[k], 16) << 4 | int(q[k + 1], 16) for k in range(0, 16, 2)) for q in ((r + '0' * 24)[x:x + 16] for r in rows))
            if t not in seen:
                seen[t] = len(self.pats)
                self.pats.append(t)
            return seen[t]

        def entry(rows, n):
            on = [k for r in rows for k, c in enumerate(r) if c != '0']
            a, b = min(on), max(on)
            return bytes((pattern(rows, a), a, pattern(rows, a + 16) if b - a + 1 > 16 else 0xFF, n))
        table = bytearray()
        for base, n, _src in ranges:
            for a in range(base, base + 96 * n, 96):
                e = d['blocks'].get('%04X' % a)
                if e and (len(e['dots']) != 16 or any(len(r) != 24 for r in e['dots'])):
                    raise ValueError('figures.json: %04X is not 16 rows of 24' % a)
                table += entry(e['dots'], SETS.index(e['set'])) if e else b'\xFF\xFF\xFF\xFF'
                if e:
                    self.dots[a] = [[int(c, 16) and SETS.index(e['set']) << 4 | int(c, 16) for c in r] for r in e['dots']]
        self.labels = b''.join(entry(lab['labels'][k], S_LABELS) for k in sorted(lab['labels'])) if labels else b''
        self.label_dots = [[[int(c, 16) and S_LABELS << 4 | int(c, 16) for c in r] for r in lab['labels'][k]] for k in sorted(lab['labels'])]
        self.table = bytes(table)
        self.tiles = bytes(pattern([r + '0' * 8 for r in plat['tiles'][k]] + ['0' * 16] * 10, 0) for k in sorted(plat['tiles']))
        if len(self.pats) > 128:
            raise ValueError('%d sprite patterns: 128 fit' % len(self.pats))

    def entry(self, pack):
        p = b''.join(self.pats).ljust(2 * PAGE, b'\0')
        s = [pack(p[k:k + PAGE]) for k in (0, PAGE)]
        return self.colours + self.table + self.tiles + self.labels + struct.pack('<2H', *map(len, s)) + b''.join(s)


def opening(paint):
    """The opening picture -> (its colours, 192 rows of 256 numbers), or None"""
    if not os.path.exists(os.path.join(paint, 'opening.png')):
        return None
    im = _open(paint, 'opening.png', size=(256, 192))
    px, pal = im.tobytes(), im.getpalette()
    col = [next_colour(pal[3 * k:3 * k + 3]) for k in range(max(px) + 1)]
    if any(r << 5 | g << 2 | b >> 1 == KEYCOL for r, g, b in col):
        raise ValueError('opening.png has the colour Layer 2 shows as see-through')
    return col, px


def _packed(pages, zx0):
    """{page: its stream}, three at a time: packing is most of a build's time"""
    from concurrent.futures import ThreadPoolExecutor
    todo = sorted(set(pages))
    with ThreadPoolExecutor(3) as pool:
        return dict(zip(todo, pool.map(zx0, todo)))


def picture_pack(paint, ranges):
    """-> (the .nxb's bytes, what each entry is and is made from)"""
    from . import nxb, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    parts, figs, e, made = Parts(paint), Figures(paint, ranges), {}, []
    pics = [(0, n) + place(paint, n) for n in range(5)] + [(1, n) + page(paint, n) for n in range(len(PAGES))]
    pats = b''.join(figs.pats).ljust(2 * PAGE, b'\0')
    first = opening(paint)
    whole = [first[1][k:k + PAGE] for k in range(0, 6 * PAGE, PAGE)] if first else []
    pack = _packed(whole + [q for p in pics for q in screen(p[3])] + parts.pages() + [pats[:PAGE], pats[PAGE:]], nxc.zx0).__getitem__

    def add(kind, number, data, what, source):
        k = nxb.key(kind, number)
        if len(data) >= 0x10000:
            raise ValueError('%s: %d bytes, the reader takes less than 65,536' % (what, len(data)))
        e[k] = data
        made.append({'key': k, 'kind': kind, 'number': number, 'what': what, 'from': [source]})
    for kind, n, col, px in pics:
        s = [pack(q) for q in screen(px)]
        data = _colours(col, NPLACE) + _colours(shades(paint, n) if not kind else [], 4) + struct.pack('<6H', *map(len, s)) + b''.join(s)
        add(kind, n, data, ('the place %d' % (n + 1)) if not kind else ('the menu', 'the high scores', 'name entry', 'the bonus')[n],
            'places/p%d.png, platforms.json' % (n + 1) if not kind else 'pages/%s.png' % page_name(paint, n))
    s = [pack(q) for q in parts.pages()]
    lit = ', pages/player_lit.png' if os.path.exists(os.path.join(paint, 'pages', 'player_lit.png')) else ''
    add(2, 0, parts.colours() + struct.pack('<10H', *map(len, s)) + b''.join(s), 'panel, digits, lives, letters, platforms, the plate GAME OVER',
        'panel.png, fonts.png, icons.png, letters.png, platforms.json, pages/over.png' + lit)
    add(3, 0, figs.entry(pack), 'the figures: patterns and colours', 'figures.json, labels.json, platforms.json')
    if first:
        s = [pack(q) for q in whole]
        add(4, 0, _colours(first[0], 256) + struct.pack('<6H', *map(len, s)) + b''.join(s), 'the opening picture', 'opening.png')
    return nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)


def reader_page(hooks, path=None):
    """The reader's page as every build lists it (asm/bomb_jack_pack.asm), with the way in at its end"""
    from . import nxb
    syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
    out = nxb.reader_page(bytes.fromhex(hooks['pack']), syms, PACK_BASE, (GAME_ID, FITS, CODEC), path)
    way = bytes.fromhex(hooks['way'])
    out[PAGE - len(way):] = way
    return bytes(out)
