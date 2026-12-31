"""Barbarian: The Ultimate Warrior: the paintings, for "Enhanced colours" (the figures, inside the build) and "Painted scenery" (the picture
pack beside the patch). games/barbarian_the_ultimate_warrior.md, docs/formats/NXB.md; asm: barbarian_the_ultimate_warrior_figures.asm, _painted.asm.

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    figures.json    sets: up to 15 colours each; figures: who (hero, foe, cast), frames (the game's numbers of the pictures it stands for), set, w, h,
                    place (the cast's: number, 0 as drawn or 1 turned round, x and y), rows of dots, '.' see-through, 1 to f a colour of the set;
                    heads: the flying pieces, by the game's number of the piece, with their place in its cell; splash: the flash of a blow
    scenes.json     the palette of all scenery: 0 see-through, 1 black; opening: what the opening picture has besides; serpents; the lettering's order
    room.png, arena.png, arena_empty.png, menu.png, opening.png     256 x 192, numbers of that palette
    font.png        256 x 32, 8 x 8 a letter: two rows cold, two rows warm; marks.png 32 x 8; serpents.png: the four heads
Without them the engine builds the clash fix alone.

The pack, codec nxc.barbarian-painted-zx0@1, colours as NEXTREG 0x44 takes them (RRRGGGBB, then the lowest bit of blue):
    kind 1, 0: the opening picture: 219 colours: 206 of all pictures (0 is never shown), 13 of a page's text (as dark as the wall); then a screen
    kind 2, 0: the parts, two lengths, two streams: page 1: 49 letters cold, 49 warm, 64 bytes each (0 see-through), four marks, eight steps of the
        text's 13 colours, the left serpent's head quiet and hissing, 24 x 23; page 2: the letters again in the text's colours, the right serpent
    kind 0, 0 to 3: the wall behind the menu, the throne room, the arena, the arena with its windows empty: a screen
    a screen: six u16 lengths, six ZX0 streams of 8,192 bytes: Layer 2 at 256 x 192
"""
import json
import os
import struct

from . import hwaddr, sitetable

NAME = 'barbarian_the_ultimate_warrior'
PICS, TILE, PER_PAGE, NPACK, PAGE = 116, 128, 64, 16, 8192      # not-address: pictures of the game; bytes of a tile of 16 x 16; asm: figures
FIG_PAGE, FIG_PAGES = 28, 8                 # not-address: asm FIGPACK: the packed tiles' pages
WHO = ('hero', 'foe', 'cast')
GAME_ID, FITS, CODEC, SYSTEM = 'barbarian-the-ultimate-warrior-1987', 'barbarian.scenery.1', 'nxc.barbarian-painted-zx0@1', 'spectrum-next'
TOGGLE = 'Painted scenery'
PACK_BANK = 13                              # not-address: asm PACKPG, PAINTPG
SCENES = ('menu', 'room', 'arena', 'arena_empty')      # kind 0: the scenes by their numbers
LETTERS = 49                                # not-address: of the font, each cold and warm
NCOL, NCOMMON = 219, 206                    # not-address: palette numbers: all; of the pictures (asm: NCOL, NCOMMON)
KEYCOL = 0xE3                               # not-address: the colour Layer 2 shows as see-through
SPAN = 72                                   # not-address: dots across: a picture and the same one turned round lie in one field of 9 cells
CUT = {91: (1, -24), 92: (2, -24), **{n: (20, 0) for n in (101, 102, 103, 104)}, **{n: (33, 0) for n in (106, 107, 108, 109)}}      # not-address: a picture that the game keeps cut off,
#                                             for a fighter who comes in or is dragged out at the edge: the whole one and how far it is moved. The
#                                             sprites' window cuts it at the same place
ROW0 = 76                                   # not-address: the screen's line of the drawing's line 0


def folder():
    f = os.environ.get('NEXCLASH_PAINTINGS')
    if f and not os.path.isdir(f):
        raise ValueError('NEXCLASH_PAINTINGS: no such folder: %s' % f)
    return f or None


def next_colour(rgb):
    """RGB, 0 to 255 -> the colour of the Next nearest to it, 0 to 7 each"""
    return tuple((v * 7 + 127) // 255 for v in rgb)


def pair(rgb):
    """A colour as NEXTREG 0x44 takes it: RRRGGGBB, the lowest bit of blue. The one Layer 2 takes for see-through becomes its neighbour."""
    r, g, b = next_colour(rgb)
    if r << 5 | g << 2 | b >> 1 == KEYCOL:
        g = 1
    return bytes((r << 5 | g << 2 | b >> 1, b & 1))


def load(paint):
    with open(os.path.join(paint, 'figures.json'), encoding='utf-8') as f:
        return json.load(f)


# ---------------------------------------------------------------------------------------------
# Where the game draws a picture
# ---------------------------------------------------------------------------------------------

def boxes(peek, numbers):
    """The game's own drawing of its pictures, on an empty buffer -> {(number, turned): (x, y, w, h)}: x against 8 * the record's place across,
    y against the line ROW0 of the screen. The game's code is run, so a painting that does not lie on its picture is found here."""
    from skoolkit import CSimulator
    from skoolkit.simulator import Simulator
    T = sitetable.load(NAME)
    pic, rec, stack = T.site('local.actor.picture'), T.site('local.actor.records'), 0xBEFC      # not-address: free there, behind the code
    m0 = [peek(a) or 0 for a in range(65536)]              # the ROM is not read
    for i in range(256):                                    # the game's own table of turned bytes, which its start writes
        m0[hwaddr.PRINTER_BUFFER + i] = int('{:08b}'.format(i)[::-1], 2)
    lo, hi, out = 0x5C00, 0x8000, {}                        # not-address: the buffer and 16 lines above it

    def drawn(n, turned, fill):
        m = list(m0)
        m[lo:hi] = [fill] * (hi - lo)
        m[rec + 2], m[rec + 3] = turned, 8
        m[stack:stack + 4] = [0] * 4
        s = (CSimulator or Simulator)(m, registers={'IY': rec, 'SP': stack, 'PC': pic, 'A': n})
        for _ in range(200000):                             # not-address: instructions at most
            if s.registers[24] == 0:
                return bytes(s.memory[lo:hi])
            s.run(s.registers[24])
        raise ValueError('picture %d: the game\'s drawing does not end' % n)
    for n in numbers:
        for turned in (0, 1):
            a, b = drawn(n, turned, 0), drawn(n, turned, 255)
            on = [(i, p | q ^ 255) for i, (p, q) in enumerate(zip(a, b)) if p | q ^ 255]
            xs = [(i & 31) * 8 + k for i, v in on for k in range(8) if v >> (7 - k) & 1]
            ys = [i >> 5 for i, _v in on]
            out[n, turned] = (min(xs) - 64, min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1)
    return out


# ---------------------------------------------------------------------------------------------
# "Enhanced colours": tiles, tables
# ---------------------------------------------------------------------------------------------

class Tiles:
    """The figures' tiles, each kept once"""

    def __init__(self):
        self.at, self.data = {}, bytearray()

    def add(self, tile):
        if tile not in self.at:
            self.at[tile] = len(self.at)
            self.data += tile
        return self.at[tile]


def cut(rows, w, h):
    """Rows of dots -> [(column, row, the tile's 128 bytes)], those with a dot"""
    if len(rows) != h or any(len(r) != w for r in rows):
        raise ValueError('a painting is not %d x %d' % (w, h))
    rows = [r.replace('.', '0').ljust((w + 15) // 16 * 16, '0') for r in rows]
    rows += ['0' * len(rows[0])] * (-h % 16)
    out = []
    for y in range(0, len(rows), 16):
        for x in range(0, len(rows[0]), 16):
            t = bytes.fromhex(''.join(r[x:x + 16] for r in rows[y:y + 16]))
            if any(t):
                out.append((x // 16, y // 16, t))
    return out


class Figures:
    """Everything "Enhanced colours" adds to a build. peek: the game's memory; syms: the assembly's (figures_hooks)"""

    def __init__(self, paint, peek, syms, zx0):
        d, self.tiles, self.syms = load(paint), Tiles(), syms
        self.d, self.sets = d, []
        frames = sorted({n for f in d['figures'].values() if f['who'] != 'cast' for n in f['frames']})
        self.boxes = boxes(peek, frames + list(CUT))
        figs, tab, self.lists, self.most = bytearray(), [0] * (3 * PICS), {}, 0
        base = syms['figs']
        for name, f in d['figures'].items():
            who = WHO.index(f['who'])
            places = {self.place(f, n) for n in f['frames']}
            if len(places) != 1:
                raise ValueError('%s: its pictures lie in different places' % name)
            (left, top, back), pieces = places.pop(), cut(f['rows'], f['w'], f['h'])
            y = top + ROW0 + 32
            if not (pieces and len(pieces) <= 16 and -128 <= left + 32 < 128 and -128 <= back + 32 < 128 and 0 <= y < 256):
                raise ValueError('%s: %d tiles at %d, %d' % (name, len(pieces), left, top))
            at = base + len(figs)
            self.most = max(self.most, len(pieces))
            figs += bytes((len(pieces), self.colours(f['set']) << 4, f['w'] - 16 & 255, left + 32 & 255, y, back + 32 & 255, y))
            for c, r, t in pieces:
                figs += (self.tiles.add(t) | (r << 3 | c) << 10).to_bytes(2, 'little')
            for n in f['frames']:
                if tab[who * PICS + n]:
                    raise ValueError('picture %d of %s is painted twice' % (n, f['who']))
                tab[who * PICS + n] = at
        for n, (whole, dx) in CUT.items():
            (x, y, w, h), (cx, cy, cw, ch) = self.boxes[whole, 0], self.boxes[n, 0]
            if y + h != cy + ch or cy < y or cx < x + dx or cx + cw > x + dx + w or cx > x + dx and cx + cw < x + dx + w:
                raise ValueError('picture %d is no part of picture %d' % (n, whole))
            for who in (0, 1):
                at = tab[who * PICS + whole]
                if not at or tab[who * PICS + n]:
                    raise ValueError('picture %d: no painting of picture %d, or one of its own' % (n, whole))
                if dx:                                      # the same tiles at another place
                    e = bytearray(figs[at - base:at - base + 7 + 2 * figs[at - base]])      # not-address: a figure's record: seven bytes, its tiles
                    e[3], e[5] = e[3] + dx & 255, e[5] - dx & 255
                    if not (-128 <= x + dx + 32 and self.boxes[whole, 1][0] - dx + 32 < 128):
                        raise ValueError('picture %d lies too far out' % n)
                    at = base + len(figs)
                    figs += e
                tab[who * PICS + n] = at
        pieces, stay = bytearray(), []
        for h in d['heads']:
            c = {x: t for x, _y, t in cut(h['rows'], h['w'], h['h'])}
            x, y = h['at']
            back = 24 - x - h['w']                          # not-address: a piece lies in 3 cells
            if h['h'] > 16 or max(c) > 1 or min(x, back) < 0:
                raise ValueError('%s: more than two tiles, or outside its cells' % h['name'])
            pieces += bytes((h['piece'], max(c) + 1, syms['PIECEPAT'] + len(stay), self.colours(h['set']) << 4, x, back,
                             y + ROW0 + 16 + 32, h['w'] - 16 & 255))                    # not-address: the buffer begins 16 lines down
            stay += [c.get(0, bytes(TILE)), c.get(1, bytes(TILE))]
        s = d['splash']
        if self.colours(s['set']) != syms['STARSET'] or (s['w'], s['h'], s['at']) != (16, 16, [-4, -4]):
            raise ValueError('the splash is another')
        if len(stay) != syms['NSTAY'] or syms['PICS'] != PICS or syms['NPACK'] != NPACK:
            raise ValueError('%d tiles of the pieces, %d in the assembly' % (len(stay), syms['NSTAY']))
        stay = [self.tiles.add(t) for t in stay + [cut(s['rows'], 16, 16)[0][2]]]
        if len(self.tiles.at) > PER_PAGE * NPACK:
            raise ValueError('%d different tiles: %d at most' % (len(self.tiles.at), PER_PAGE * NPACK))
        raw = bytes(self.tiles.data).ljust(PAGE * NPACK, b'\0')
        packed, where = bytearray(), bytearray()
        for k in range(NPACK):
            where += bytes((FIG_PAGE + (len(packed) >> 13),)) + (0x8000 | len(packed) & 0x1FFF).to_bytes(2, 'little')     # not-address: at slot 4
            packed += zx0(raw[k * PAGE:(k + 1) * PAGE])
        if len(packed) > FIG_PAGES * PAGE:
            raise ValueError('%d bytes of packed tiles: %d at most' % (len(packed), FIG_PAGES * PAGE))
        self.packed = bytes(packed)
        cols = b''.join((b'\0\0' + b''.join(pair(c) for c in d['sets'][n])).ljust(32, b'\0') for n in self.sets).ljust(512, b'\0')
        self.tables = (bytes(where) + (bytes(pieces) + b'\xFF').ljust(syms['stay'] - syms['pieces'], b'\0')
                       + b''.join(v.to_bytes(2, 'little') for v in stay) + cols + b''.join(v.to_bytes(2, 'little') for v in tab) + bytes(figs))
        if [syms['packs'] + 3 * NPACK, syms['stay'] + 2 * len(stay), syms['colset'] + 512, syms['figtab'] + 6 * PICS] != [syms[k] for k in ('pieces', 'colset', 'figtab', 'figs')]:
            raise ValueError('the tables are not as long as the assembly has them')
        if syms['packs'] + len(self.tables) > PAGE:
            raise ValueError('the tables end at 0x%04X' % (syms['packs'] + len(self.tables)))

    def colours(self, name):
        """The palette offset of a set of colours"""
        if name not in self.sets:
            if len(self.d['sets'][name]) > 15 or len(self.sets) == 16:
                raise ValueError('%s: too many colours, or sets' % name)
            self.sets.append(name)
        return self.sets.index(name)

    def place(self, f, n):
        """Picture n of a painting -> left, top, left when it is turned round: against the record's place"""
        if f['who'] == 'cast':                              # not in memory at the start: where the recording has them
            (turned, ((x, y),)), = f['place'][str(n)].items()
            return (x, y, SPAN - x - f['w']) if turned == '0' else (SPAN - x - f['w'], y, x)
        (x, y, w, h), back = self.boxes[n, 0], self.boxes[n, 1]
        if (w, h) != (f['w'], f['h']) or back != (SPAN - x - w, y, w, h):
            raise ValueError('picture %d: the game draws %s and %s, the painting is %d x %d' % (n, (x, y, w, h), back, f['w'], f['h']))
        for turned, ((px, py),) in f['place'].get(str(n), {}).items():
            if (px, py) != self.boxes[n, int(turned)][:2]:
                raise ValueError('picture %d lies at %s, not at %s' % (n, self.boxes[n, int(turned)][:2], (px, py)))
        return x, y, back[0]


# ---------------------------------------------------------------------------------------------
# "Painted scenery": the pack
# ---------------------------------------------------------------------------------------------

W, H = 256, 192                             # not-address: Layer 2


class Scenery:
    """The painted screens and their parts, as palette numbers"""

    def __init__(self, paint):
        from PIL import Image

        def rows(name, w, h):
            im = Image.open(os.path.join(paint, name + '.png'))
            if im.mode != 'P' or im.size != (w, h):
                raise ValueError('%s.png is not %d x %d with a palette' % (name, w, h))
            b = im.tobytes()
            return [b[y * w:(y + 1) * w] for y in range(h)]
        with open(os.path.join(paint, 'scenes.json'), encoding='utf-8') as f:
            d = json.load(f)
        self.palette = [tuple(c) for c in d['palette'] + d['opening']]
        if d['see_through'] != 0 or len(self.palette) > NCOMMON:
            raise ValueError('%d colours: %d at most' % (len(self.palette), NCOMMON))
        heads, self.heads = rows('serpents', 160, 40), {}
        for c in d['serpents']:
            x, y = c['source_x'], c['source_y']
            if (c['screen_x'], c['screen_y'], c['width'], c['height']) != ((0 if c['side'] == 'left' else 232), 11, 24, 23):
                raise ValueError('a serpent lies elsewhere')
            self.heads[c['side'], c['state']] = [r[x:x + 24] for r in heads[y:y + 23]]
        self.screens = {}
        for n in SCENES + ('opening',):
            px = [bytearray(r) for r in rows(n, W, H)]
            for side, x in (('left', 0), ('right', 232)):   # the game starts with both quiet
                for y, r in enumerate(self.heads[side, 'quiet'], 11):
                    px[y][x:x + 24] = r
            self.screens[n] = b''.join(px)
            if 0 in self.screens[n] or max(self.screens[n]) >= len(self.palette):
                raise ValueError('%s.png has a see-through dot, or a number without a colour' % n)
        wall = self.screens['menu']
        for n, b in self.screens.items():                   # what does not change with the scene is the same in all
            if any(b[y * W + x] != wall[y * W + x] for y in range(H) for x in range(W) if not (16 <= x < 240 and y >= 56)):
                raise ValueError('%s.png differs from menu.png outside the window' % n)
        cells = lambda px, w: [b''.join(r[x:x + 8] for r in px[y:y + 8]) for y in range(0, len(px), 8) for x in range(0, w, 8)]
        font = cells(rows('font', 256, 32), 256)
        self.letters, self.order = font[:LETTERS] + font[64:64 + LETTERS], d['font']['letters']
        self.marks = cells(rows('marks', 32, 8), 32)
        if self.order[:36] + self.order[42] + self.order[48] != '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ?\xa9' or d['marks'] != ['full', 'half', 'empty', 'last']:
            raise ValueError('letters or marks in another order')
        # a page's text has numbers of its own, so that it can come up and go: from the wall's colour to the letters' own
        self.own = sorted(set(b''.join(self.letters)) - {0})
        text = [self.palette[k] for k in b''.join(wall[y * W + 40:y * W + 216] for y in range(80, 152))]
        self.dark = tuple(sum(c[k] for c in text) // len(text) for k in range(3))
        if len(self.own) != NCOL - NCOMMON:
            raise ValueError('the letters have %d colours, not %d' % (len(self.own), NCOL - NCOMMON))

    def step(self, k):
        """The text's colours at step k, 0 to 7"""
        return b''.join(pair(tuple((a * (7 - k) + b * k) // 7 for a, b in zip(self.dark, self.palette[n]))) for n in self.own)

    def colours(self):
        """The whole palette, as it is when the game starts"""
        return b''.join(map(pair, self.palette)).ljust(2 * NCOMMON, b'\0') + self.step(0)

    def parts(self):
        """The two pages of parts"""
        to = bytes([0] + [NCOMMON + self.own.index(k) if k in self.own else 0 for k in range(1, 256)])
        a = b''.join(self.letters + self.marks) + b''.join(self.step(k) for k in range(8))
        b = b''.join(self.letters).translate(to)
        a += b''.join(b''.join(self.heads['left', s]) for s in ('quiet', 'hissing'))
        b += b''.join(b''.join(self.heads['right', s]) for s in ('quiet', 'hissing'))
        return a.ljust(PAGE, b'\0'), b.ljust(PAGE, b'\0')


def streams(data, zx0):
    s = [zx0(data[k:k + PAGE]) for k in range(0, len(data), PAGE)]
    return struct.pack('<%dH' % len(s), *map(len, s)) + b''.join(s)


def picture_pack(paint, zx0):
    """-> (the .nxb's bytes, what each entry is and is made from, the Scenery)"""
    from . import nxb
    sc, e, made = Scenery(paint), {}, []

    def add(kind, number, data, what, source):
        k = nxb.key(kind, number)
        e[k] = data
        made.append({'key': k, 'kind': kind, 'number': number, 'what': what, 'from': source})
    for n, (name, what) in enumerate(zip(SCENES, ('the wall behind the menu', 'the throne room', 'the arena', 'the arena, its windows empty'))):
        add(0, n, streams(sc.screens[name], zx0), what, [name + '.png', 'serpents.png'])
    add(1, 0, sc.colours() + streams(sc.screens['opening'], zx0), 'the opening picture, and the colours of everything', ['opening.png', 'serpents.png', 'scenes.json'])
    add(2, 0, streams(b''.join(sc.parts()), zx0), 'lettering, life marks, serpents', ['font.png', 'marks.png', 'serpents.png'])
    data, rows = nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)
    return data, rows, sc


def reader_page(hooks, path=None):
    """The reader's page (asm: _pack), with the start-up's way in at its end"""
    from . import nxb
    syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
    page = nxb.reader_page(bytes.fromhex(hooks['pack']), syms, 0xE000, (GAME_ID, FITS, CODEC), path)         # not-address: the start of slot 7
    way = bytes.fromhex(hooks['way'])
    page[PAGE - len(way):] = way
    return page
