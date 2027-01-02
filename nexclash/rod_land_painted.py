"""Rod-Land: the paintings as the picture pack beside the patch ("Painted scenery"; games/rod_land.md, docs/formats/NXB.md). Layer 2 shows the
scene's picture with its platforms, ladders and doors, the panel, the bosses and the pages; flowers, score marks and every figure are sprites with
painted patterns. asm/rod_land_pack.asm reads the pack on the Next, asm/rod_land_painted.asm shows it.

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    places/returned/01.png to 35.png    256 x 176, a flat block of 6 x 6 a dot: the scenes' backdrops
    kit/returned/kit.png     blocks of 8 x 8, kit/refs/kit.json (x, y, width, height, kind, name of each piece): platforms, ladders, flowers, door
    kit/returned/panel.png   256 x 16, blocks of 6; letters.png, blocks of 8: digits, 1UP 2UP SCENE, E X T R A lit and unlit
    figures/returned/*.png   blocks of 8, figures/refs/*.json: every figure with a dot of margin; figures/same_or_mirror.json: which are another's mirror image
    pages/returned/*.png     blocks of 6: the pages
See-through dots are (100,100,100). Without the folder the engine builds what it built before.

Codec nxc.rod-land-painted-zx0@1. An entry is a u16 n, n u16 lengths, n ZX0 streams of up to 8,192 bytes, a page each; what a page holds: asm/rod_land_shared.asm.
    kind 0, scene 0 to 34: 6 streams, Layer 2 at 256 x 192, lines 0 to 175 (the last page has 16 lines)
    kind 2, 0: 4 streams: the kit, the panel, the colours, the tables; 2, 1 and 2, 2: 6 streams each, the sprite patterns
    kind 3, scene 3, 12, 29, 34: the boss's pictures, up to 6 streams
    kind 1, a page's picture: 12 streams of 4,096 bytes, 256 x 192, and its 256 colours; the back of the text pages (1, 1) has the scenes' colours
"""
import hashlib
import json
import os
import struct

from . import rod_land_art as art

GAME_ID, FITS, CODEC, SYSTEM = 'rod-land-1991', 'rodland.places.1', 'nxc.rod-land-painted-zx0@1', 'spectrum-next'
TOGGLE = 'Painted scenery'
PAGE, KEYCOL, CLEAR, SEE = 8192, 0xE3, 255, (100, 100, 100)     # not-address: sizes, colours
SCENES = art.SCENES
NOCOL = -1
XM, YM = 0x0800, 0x0400                                         # not-address: a tile word's mirror bits, as a sprite's attribute 2 has them
# ---- what a scene has (ENGINE_BRIEF.md) ----
YELLOW = (7, 12, 14, 15, 16, 18, 24, 25, 26, 29, 31)            # not-address: scenes from 1: yellow platforms
DEEP = (4, 13, 30, 34, 35)                                      # not-address: ... the bosses' deep red
FLOWERS = ('poppy', 'daffodil', 'violet', 'sunflower', 'tulip', 'carnation')
FLOWER = dict(enumerate((0, 1, 2, None, 3, 4, 0, 1, 2, 3, 4, 0, None, 1, 2, 3, 4, 0, 1, 2, 3, 4, 0, 1, 2, 3, 4, 0, 1, None, 2, 3, 5, 1, None)))
PLATFORMS = ('platform_red', 'platform_yellow', 'platform_boss')
# ---- the sprites' sixteen palettes: offset 0 Tam, 1 Rit, 2 and 3 the scene's two enemies, 4 its flower, 5 to 15 these ----
O_TAM, O_RIT, O_A, O_B, O_FLOWER, O_REST = 0, 1, 2, 3, 4, 5     # not-address: palette offsets
REST = (('small_crocodile', 'gnome'), ('stone', 'bomb', 'magic_ladder_violet'), ('star', 'cloud'), ('blast', 'magic_ladder_pink'), ('small_elephant', 'sweet'),
        ('carrot', 'plum'), ('spiked_ball', 'swing', 'wand', 'shot', 'coin', 'points'), ('melon', 'cherry', 'strawberry', 'spark'),
        ('letter_monster', 'small_letter_monster'), ('hurry_monster', 'small_whale', 'drop'), ('ball', 'letter'))
O_MARKS, O_VIOLET, O_PINK = 11, 6, 8                            # not-address: palette offsets of the score marks (with the points), the two magic ladders
ENEMIES = tuple(k for _, k in art.SETS)
ID_BLAST = art.NIMG                                             # the blast's two pictures follow the hook's other pictures
NPIC = ID_BLAST + 2
# ---- places in the pages (asm/rod_land_shared.asm has the same names) ----
T_SCN, T_FLO, T_MRK, T_LAD, T_FRO, T_BOSS, T_PIC = 0x0330, 0x0480, 0x04B0, 0x04C0, 0x04C8, 0x04D0, 0x0600       # not-address: offsets in the tables' page
K_LADDER, K_DOOR, K_PLAT = 0, 0x200, 0x600                      # not-address: offsets in the kit's page: ladder top, ladder; four quarters; three platforms
N_PANEL, N_DIGIT, N_LIT = 0, 0x1000, 0x1280                     # not-address: offsets in the panel's page: 256 x 16; ten digits; E X T R A lit
C_L2, C_SPR, C_ENEMY, C_FLOWER, C_DIM = 0, 0x200, 0x400, 0x580, 0x800   # not-address: offsets in the colours' page; + C_DIM: the same dimmed
FIRST_BOSS = 66                                                 # not-address: the page the boss's pictures are unpacked to
C_INK = 232                                                     # not-address: Layer 2's numbers of the letters' colours on the pages
# the letters: four shades from top to foot for the game's inks 4 to 7 (gold: the painted letters' own), then inks 1, 2, 3; RRRGGGBB, as the .asm has them
SHADES = (0xDE, 0x9D, 0x5C, 0x34, 0xFE, 0xF8, 0xF0, 0xC8, 0xFE, 0xFA, 0xF1, 0xCD, 0xFF, 0xFF, 0xDB, 0xB7, 0x73, 0xE9, 0xEF)         # not-address: colours
# the pages: entry, painting, its place; the game's own numbers of the story pages' pictures stand behind E_STORY, their frame is one painting
E_BACK, E_KEYS, E_STORY = 1, 6, 16                              # not-address: entries
PAGES = {0: ('title', 0, 0), E_BACK: ('page', 0, 0), 2: ('rods', 0, 0), 3: ('shoes', 24, 0), 4: ('fight', 0, 0), 5: ('fairy', 40, 8), E_KEYS: ('title', 0, 0)}
DARK = ((78, 6), (82, 5), (86, 4), (90, 3))                     # not-address: from these lines on the title is dark under the controls: eighths
STORIES = ('hug', 'mom', 'eagle', 'demon_face', 'sealed', 'demon', 'enter', 'tower', 'help', 'prison')
STORY_AT, END, END_AT = (32, 16), 'the_end', (64, 0)
CROC_LEFT, CROC_RIGHT = (0, 1, 2, 13, 14, 15), (3, 4, 5, 16, 17, 18)       # not-address: the crocodiles' picture numbers by the side they stand on
BOSSES = {3: 'crocodile', 12: 'whale', 29: 'elephant', 34: 'last_boss'}


def folder():
    f = os.environ.get('NEXCLASH_PAINTINGS')
    if f and not os.path.isdir(f):
        raise ValueError('NEXCLASH_PAINTINGS: no such folder: %s' % f)
    return f or None


def pair(v):
    """A colour (RRRGGGBBB as a number) -> its two bytes for NEXTREG 0x44. The one Layer 2 takes for see-through becomes its neighbour."""
    if v >> 1 == KEYCOL:
        v = 0x1C6 | 0 << 3 | 1 << 3                             # not-address: a colour
    return bytes((v >> 1, v & 1))


def dimmed(v):
    """The colour in the play area's dimmed state: as the ULA dims white, 7 to 5."""
    f = lambda c: (c * 5 + 3) // 7
    return f(v >> 6) << 6 | f(v >> 3 & 7) << 3 | f(v & 7)


def _np():
    import numpy
    return numpy


def blocks(path, b, w=None, h=None):
    """A picture of flat blocks b x b -> h x w numbers RRRGGGBBB, see-through -1"""
    np = _np()
    from PIL import Image
    a = np.array(Image.open(path).convert('RGB'))
    if a.shape[0] % b or a.shape[1] % b or w and a.shape != (h * b, w * b, 3):
        raise ValueError('%s: %s, not %s blocks of %d' % (path, a.shape, (w, h), b))
    d = a[::b, ::b]
    if (np.repeat(np.repeat(d, b, 0), b, 1) != a).any():
        raise ValueError('%s: a block that is not flat' % path)
    d = d.astype(np.int32)
    v = (d[..., 0] >> 5) << 6 | (d[..., 1] >> 5) << 3 | d[..., 2] >> 5
    v[(d == SEE).all(2)] = NOCOL
    return v


class Paint:
    """The paintings as they are: numbers RRRGGGBBB a dot, -1 see-through."""

    def __init__(self, at):
        at = os.path.join(at, '')
        self.places = [blocks(at + 'places/returned/%02d.png' % (n + 1), 6, 256, 176) for n in range(SCENES)]
        k = blocks(at + 'kit/returned/kit.png', 8)
        self.kit = {}
        with open(at + 'kit/refs/kit.json') as f:
            for x, y, w, h, _kind, name in json.load(f):
                self.kit[name] = k[y:y + h, x:x + w]
        self.panel = blocks(at + 'kit/returned/panel.png', 6, 256, 16)
        self.letters = blocks(at + 'kit/returned/letters.png', 8, 88, 48)
        self.pages = {n: blocks(at + 'pages/returned/%s.png' % n, 6) for n in [p[0] for p in PAGES.values()] + list(STORIES) + ['story', END]}
        self.fig, self.kind = {}, {}
        for s in ('girls', 'enemies1', 'enemies2', 'monsters', 'things', 'crocodile', 'bosses'):
            im = blocks(at + 'figures/returned/%s.png' % s, 8)
            with open(at + 'figures/refs/%s.json' % s) as f:
                for x, y, w, h, kind, name in json.load(f):
                    self.fig[name], self.kind[name] = im[y:y + h, x:x + w], kind
        with open(at + 'figures/same_or_mirror.json') as f:
            for name, (how, of) in json.load(f).items():
                if how != 'new':
                    self.fig[name], self.kind[name] = self.fig[of][:, ::-1] if how == 'mirror' else self.fig[of], self.kind[of]


def ink_colours():
    """SHADES as Layer 2 has them: the lowest bit of blue as NextReg 0x41 makes it"""
    return b''.join(bytes((v, 1 if v & 3 else 0)) for v in SHADES)


def cost(a, b):
    r, g, l = (a >> 6) - (b >> 6), (a >> 3 & 7) - (b >> 3 & 7), (a & 7) - (b & 7)
    return 3 * r * r + 4 * g * g + 2 * l * l


class Palette:
    """At most n colours for some pictures: with more, the pair that costs least becomes one, again and again."""

    def __init__(self, pictures, n=15):
        import collections
        np = _np()
        self.weight = collections.Counter()
        for p in pictures:
            for v, k in zip(*np.unique(p[p >= 0], return_counts=True)):
                self.weight[int(v)] += int(k)
        groups = {c: [c] for c in self.weight}
        while len(groups) > n:
            best = None
            for a in groups:
                for b in groups:
                    if a != b:
                        e = sum(self.weight[q] * (cost(q, b) - cost(q, a)) for q in groups[a])
                        if best is None or (e, a, b) < best:
                            best = (e, a, b)
            groups[best[2]] += groups.pop(best[1])
        self.colours = sorted(groups)
        self.at = {q: self.colours.index(c) + 1 for c, m in groups.items() for q in m}
        self.moved = {q: c for c, m in groups.items() for q in m if q != c}

    def numbers(self, p):
        """0 see-through, 1 to 15"""
        np = _np()
        t = np.zeros(513, np.uint8)
        for q, i in self.at.items():
            t[q] = i
        return t[p]


class Tiles:
    """16 x 16 patterns; one that is another's mirror image is that one, mirrored."""

    def __init__(self):
        self.data, self.at = [], {}

    def has(self, a):
        return any(b.tobytes() in self.at for b in (a, a[:, ::-1], a[::-1], a[::-1, ::-1]))

    def add(self, a):
        """16 x 16 numbers -> the tile word: number + XM, YM"""
        for word, b in ((0, a), (XM, a[:, ::-1]), (YM, a[::-1]), (XM | YM, a[::-1, ::-1])):
            if b.tobytes() in self.at:
                return self.at[b.tobytes()] | word
        n = self.at[a.tobytes()] = len(self.data)
        if n > 1023:
            raise ValueError('more than 1024 patterns')
        self.data.append(bytes((a[:, ::2] << 4 | a[:, 1::2]).reshape(-1)))
        return n


def cut(a, tiles):
    """h x w numbers -> [(x, y, tile word)] of as few 16 x 16 tiles as a grid needs"""
    np = _np()
    h, w = a.shape
    on = a > 0
    if not on.any():
        return []
    ys, xs = np.nonzero(on)
    big = np.zeros((h + 48, w + 48), np.uint8)
    big[16:16 + h, 16:16 + w] = a
    grids = {}
    for oy in range(max(-15, ys.min() - 15), ys.min() + 1):
        for ox in range(max(-15, xs.min() - 15), xs.min() + 1):
            grids.setdefault(len(set(zip((ys - oy) // 16, (xs - ox) // 16))), []).append((ox, oy))
    best = None
    for ox, oy in grids[min(grids)]:                            # of these the one that adds the fewest patterns, then the plain cut
        q = [(x, y, big[16 + y:32 + y, 16 + x:32 + x]) for y in range(oy, h, 16) for x in range(ox, w, 16)]
        q = [t for t in q if t[2].any()]
        k = len({t[2].tobytes() for t in q if not tiles.has(t[2])}), abs(ox) + abs(oy)
        if best is None or k < best[0]:
            best = k, q
    return [(x, y, tiles.add(t.copy())) for x, y, t in best[1]]


def solid(p):
    """A boss's picture without single see-through dots inside its half-tone edge: they take the darker neighbour's colour"""
    np = _np()
    a = np.pad(p, 1, constant_values=NOCOL)
    c, l, r, u, d = a[1:-1, 1:-1], a[1:-1, :-2], a[1:-1, 2:], a[:-2, 1:-1], a[2:, 1:-1]
    side, up = (l >= 0) & (r >= 0), (u >= 0) & (d >= 0)
    out = p.copy()
    light = lambda v: (v >> 6) * 3 + (v >> 3 & 7) * 4 + (v & 7) * 2
    dark = lambda x, y: np.where(light(x) <= light(y), x, y)
    fill = (c < 0) & (side | up)
    out[fill] = np.where(side, dark(l, r), dark(u, d))[fill]
    return out


class Art:
    """Everything the pack holds, from the paintings and the game's own tables."""

    def __init__(self, at, banks):
        np = _np()
        self.p = p = Paint(at)
        pics, extras, _boss, self.sets = art.pictures(banks)
        self.pics, self.banks = pics, banks
        # ---- Layer 2: one palette for all scenes; the panel's colours apart, they are not dimmed ----
        cells = [p.kit[k] for k in ('ladder_top', 'ladder', 'door') + PLATFORMS]
        self.boss = {n: solid(p.fig[n]) for n in p.fig if n[0] == 'C' and n[1:].isdigit()}
        play = sorted({0} | {int(v) for a in p.places + cells + list(self.boss.values()) for v in np.unique(a) if v >= 0})
        bar = sorted({int(v) for a in (p.panel, p.letters) for v in np.unique(a) if v >= 0})
        back = sorted({int(v) for v in np.unique(p.pages['page'])} - set(play) - set(bar))
        if len(play) + len(bar) + len(back) > C_INK:
            raise ValueError('%d + %d + %d colours on Layer 2' % (len(play), len(bar), len(back)))
        self.play, self.bar, self.back = play, bar, back
        self.t_play, self.t_bar = (self.table(c, k) for c, k in ((play, 0), (bar, len(play))))
        # ---- the sprites ----
        kinds = lambda *ks: [a for n, a in p.fig.items() if p.kind[n] in ks]
        self.marks = self.score_marks(banks)
        pal = {O_TAM: Palette(kinds('player_one')), O_RIT: Palette(kinds('player_two'))}
        for i, ks in enumerate(REST):
            pal[O_REST + i] = Palette(kinds(*ks) + [p.kit[k] for k in ks if k in p.kit] + (list(self.marks.values()) if O_REST + i == O_MARKS else []))
        self.pal = pal
        self.enemy = [Palette(kinds(k)) for k in ENEMIES]
        self.flower = [Palette([p.kit['%s_%s' % (k, f)] for f in 'abc']) for k in FLOWERS]
        self.front = Palette([p.kit['platform_boss']])
        self.offset = {k: O_REST + i for i, ks in enumerate(REST) for k in ks}
        self.offset.update(player_one=O_TAM, player_two=O_RIT)
        self.tiles = Tiles()
        self.pictures = []                                      # (palette offset, [(x, y, tile word)]) by picture number, x and y from the game's box
        for n, q in enumerate(pics + [art.Picture('X%d' % i, 'blast', 104, 56, set(), set()) for i in (0, 1)]):
            self.pictures.append(self.picture(q) if q else (0, []))
        tile = lambda a, q: self.tiles.add(q.numbers(np.pad(a, ((0, 16 - a.shape[0]), (0, 0)), constant_values=NOCOL)))
        twice = lambda k: np.concatenate([p.kit[k]] * 2)
        self.t_flower = [[tile(p.kit['%s_%s' % (k, f)], self.flower[i]) for f in 'abc'] for i, k in enumerate(FLOWERS)]
        self.t_mark = [tile(self.marks[k], pal[O_MARKS]) for k in sorted(self.marks)]
        self.t_ladder = [tile(f(k), pal[o]) for k, o in (('magic_ladder_pink', O_PINK), ('magic_ladder_violet', O_VIOLET)) for f in (twice, p.kit.get)]
        self.t_front = tile(p.kit['platform_boss'], self.front)
        if len(self.tiles.data) > 12 * 64:
            raise ValueError('%d patterns, 768 fit' % len(self.tiles.data))

    @staticmethod
    def table(colours, first):
        np = _np()
        t = np.full(513, CLEAR, np.uint8)
        for i, c in enumerate(colours):
            t[c] = first + i
        t[512] = CLEAR                                          # -1: see-through
        return t

    def picture(self, q):
        p = self.p
        a = p.fig[q.name]
        if a.shape != (q.h + 2, q.w + 2):
            raise ValueError('%s: %s painted, the game has %d x %d' % (q.name, a.shape, q.w, q.h))
        kind = p.kind[q.name]
        if kind != q.kind:
            raise ValueError('%s is painted as %s, it is %s' % (q.name, kind, q.kind))
        o, pal = (0, self.enemy[ENEMIES.index(kind)]) if kind in ENEMIES else (self.offset[kind], self.pal[self.offset[kind]])
        return o, [(x - 1, y - 1, t) for x, y, t in cut(pal.numbers(a), self.tiles)]

    def score_marks(self, banks):
        """The game's six small numbers of a picked flower in the colours of the painted points: gold from light to dark with a dark edge"""
        np = _np()
        m = art.Memory(banks, 0)
        col = sorted({int(v) for n in range(48, 53) for v in np.unique(self.p.fig['S%d' % n]) if v >= 0}, key=lambda v: (v >> 6) * 3 + (v >> 3 & 7) * 4 + (v & 7) * 2)
        dark, shades = col[0], [c for c in col if c >> 6 >= 5 and c >> 3 & 7 >= 3][::-1]
        out = {}
        for code in range(22, 34, 2):
            b = self.cell_dots(m, m.word(0x8500 + code))                # not-address: the game's table of the cells' drawing code
            q = np.pad(b, 1)
            near = q[:-2, 1:-1] | q[2:, 1:-1] | q[1:-1, :-2] | q[1:-1, 2:]
            a = np.full((16, 16), NOCOL, np.int32)
            a[near & ~b] = dark
            top = np.nonzero(b)[0].min()
            for y in range(16):
                a[y][b[y]] = shades[min(len(shades) - 1, (y - top) * len(shades) // 7)]
            out[code] = a
        return out

    @staticmethod
    def cell_dots(m, at):
        """16 x 16: the picture a cell's drawing code writes, read from its own instructions"""
        np = _np()
        rows, r, c, v = [bytearray(2) for _ in range(16)], 0, 0, 0
        while True:
            x = m(at, 1)[0]
            at += 1
            if x in (0x36, 0x3E):                               # not-address: LD (HL),n; LD A,n
                n = m(at, 1)[0]
                at += 1
                if x == 0x3E:                                   # not-address: LD A,n
                    v = n
                else:
                    rows[r][c] = n
            elif x == 0x77:                                     # not-address: LD (HL),A
                rows[r][c] = v
            elif x == 0xAF:                                     # not-address: XOR A
                v = 0
            elif x in (0x2C, 0x2D):                             # not-address: INC L, DEC L
                c += 1 if x == 0x2C else -1                     # not-address: INC L
            elif x in (0x24, 0x19):                             # not-address: INC H, ADD HL,DE
                r += 1
            elif x == 0x25:                                     # not-address: DEC H
                r -= 1
            elif x == 0xDD:                                     # not-address: JP (IX)
                return np.unpackbits(np.array([list(q) for q in rows], np.uint8), axis=1).astype(bool)
            elif x != 0xD9:                                     # not-address: EXX
                raise ValueError('a cell\'s code: %02X at %04X' % (x, at - 1))

    # ---- the pages ------------------------------------------------------------------------------------------------------------
    def tables(self):
        t = bytearray(PAGE)
        names = [a for a, _ in art.SETS]
        for s in range(SCENES):
            who = [names.index(a) if a in names else 0xFF for a in self.sets[s]]                                     # not-address: 0xFF: none
            first = b''.join((art.ID_SET + art.SETLEN * k if k != 0xFF else 0).to_bytes(2, 'little') for k in who)      # not-address: 0xFF: none
            plat = 1 if s + 1 in YELLOW else 2 if s + 1 in DEEP else 0
            t[T_SCN + 8 * s:T_SCN + 8 * s + 8] = first + bytes(who) + bytes((0xFF if FLOWER[s] is None else FLOWER[s], plat))      # not-address: 0xFF: none
        words = lambda q: b''.join(w.to_bytes(2, 'little') for w in q)
        t[T_FLO:T_FLO + 36] = words(w for q in self.t_flower for w in q)
        t[T_MRK:T_MRK + 12] = words(self.t_mark)
        t[T_LAD:T_LAD + 8] = words(self.t_ladder)
        t[T_FRO:T_FRO + 2] = words([self.t_front])
        at = T_PIC
        seen = {}
        for i, (o, q) in enumerate(self.pictures):
            d = bytes((o << 4, len(q))) + b''.join(bytes((x & 255, y & 255)) + w.to_bytes(2, 'little') for x, y, w in q)
            if d not in seen:
                seen[d] = at
                t[at:at + len(d)] = d
                at += len(d)
            t[2 * i:2 * i + 2] = (0x6000 + seen[d]).to_bytes(2, 'little')       # not-address: where slot 3 stands
        if at > PAGE or 2 * NPIC > T_SCN:
            raise ValueError('the tables end at %04X' % at)
        self.tables_end = at
        at = self.boss_at()
        at.update({n: at[8][:4] + (at[8][4] + k, at[8][5]) for n, k in art.ELEPHANT_SHIFT.items()})      # the game's other three are the first, moved
        for n, (page, off, w, h, dx, dy) in at.items():
            t[T_BOSS + 8 * n:T_BOSS + 8 * n + 6] = bytes((page, off >> 8, w, h, dx & 255, dy & 255))
        return bytes(t)

    def kit_page(self):
        k, f = self.p.kit, lambda a: self.t_play[a].tobytes()
        door = k['door']
        t = f(k['ladder_top']) + f(k['ladder']) + b''.join(f(door[y:y + 16, x:x + 16]) for y in (0, 16) for x in (0, 16)) + b''.join(f(k[n]) for n in PLATFORMS)
        return t.ljust(PAGE, bytes((CLEAR,)))

    def panel_page(self):
        """The panel with 1UP, SCENE, 2UP and the unlit letters on it, the digits, the lit letters"""
        g, bar = self.p.letters, self.p.panel.copy()

        def put(a, x, y):
            t = bar[y:y + a.shape[0], x:x + a.shape[1]]
            t[a >= 0] = a[a >= 0]
        for i in range(5):
            put(g[32:48, 8 * i:8 * i + 8], 8 * i, 0)
            put(g[32:48, 8 * i:8 * i + 8], 216 + 8 * i, 0)
        put(g[8:16, :24], 50, 1)
        put(g[8:16, 24:48], 183, 1)
        put(g[8:16, 48:88], 108, 1)
        self.bar_dots = bar
        f = lambda a: self.t_bar[a].tobytes()
        t = f(bar) + b''.join(f(g[:8, 8 * i:8 * i + 8]) for i in range(10)) + b''.join(f(g[16:32, 8 * i:8 * i + 8]) for i in range(5))
        return t.ljust(PAGE, bytes((CLEAR,)))

    def colours(self):
        t = bytearray(PAGE)
        for at, f, g in ((0, lambda v: v, lambda v: v), (C_DIM, dimmed, lambda v: v)):
            put = lambda o, cs, h=f: t.__setitem__(slice(at + o, at + o + 2 * len(cs)), b''.join(pair(h(c)) for c in cs))
            put(C_L2, self.play)
            put(C_L2 + 2 * len(self.play), self.bar + self.back, g)
            t[at + C_L2 + 2 * C_INK:at + C_L2 + 2 * (C_INK + len(SHADES))] = ink_colours()
            for o, q in self.pal.items():
                put(C_SPR + 32 * o, [0] + q.colours)
            for i, q in enumerate(self.enemy):
                put(C_ENEMY + 32 * i, [0] + q.colours)
            for i, q in enumerate(self.flower + [self.front]):
                put(C_FLOWER + 32 * i, [0] + q.colours)
        return bytes(t)

    def page(self, n):
        """A page's picture, 256 x 192 colours"""
        np = _np()
        p, a = self.p.pages, np.zeros((192, 256), np.int32)     # not-address: a screen
        if n >= E_STORY:
            k = n - E_STORY
            put = [('story', 0, 0), (STORIES[k],) + STORY_AT] if k < len(STORIES) else [(END,) + END_AT]
        else:
            put = [PAGES[n]]
        for name, x, y in put:
            b = p[name]
            a[y:y + b.shape[0], x:x + b.shape[1]] = np.where(b < 0, 0, b)
        if n == E_KEYS:
            for (y, k), (e, _) in zip(DARK, DARK[1:] + ((len(a), 0),)):
                a[y:e] = sum((((a[y:e] >> s & 7) * k + 4) // 8) << s for s in (0, 3, 6))
        return a

    def page_streams(self, n):
        np = _np()
        a = self.page(n)
        if n == E_BACK:
            c, tail = self.play + self.bar + self.back, []
        else:
            c = sorted({0} | {int(v) for v in np.unique(a)})
            t = bytearray(512)                                  # not-address: 256 colours of two bytes
            t[:2 * len(c)] = b''.join(map(pair, c))
            t[2 * C_INK:2 * (C_INK + len(SHADES))] = ink_colours()
            tail = [bytes(t)]
        if len(c) > C_INK:
            raise ValueError('page %d: %d colours' % (n, len(c)))
        d = self.table(c, 0)[a].tobytes()
        return [d[k:k + PAGE // 2] for k in range(0, len(d), PAGE // 2)] + tail

    def scene(self, n):
        d = self.t_play[self.p.places[n]].tobytes()
        return [d[k:k + PAGE] for k in range(0, len(d), PAGE)]

    def patterns(self):
        d = b''.join(self.tiles.data).ljust(12 * PAGE, b'\0')
        return [d[k:k + PAGE] for k in range(0, len(d), PAGE)]

    # ---- the bosses: a picture is a list of lines: runs, then for each its first column and its length and its dots ----
    def boss_names(self, s):
        """The game's picture numbers"""
        return list(art.CROC_PICS) if s == 3 else {12: [6, 7], 29: [8], 34: [12]}[s]

    def boss_data(self, n):
        """-> columns, lines, the first column and line from the game's box, a line's bytes each"""
        np = _np()
        a, dx, dy = self.boss['C%d' % n], -1, -1                # a painted one has a dot of margin
        if n in art.CROC_PICS:                                  # it stands at the screen's edge: without the margin there
            left, right = n not in CROC_RIGHT, n not in CROC_LEFT
            a, dx = a[:, left:-1 if right else None], dx + left
        if (a >= 0).any():
            ys, xs = np.nonzero(a >= 0)
            a, dx, dy = a[ys.min():ys.max() + 1, xs.min():xs.max() + 1], dx + int(xs.min()), dy + int(ys.min())
        else:
            a = a[1:2, 1:2]
        out = []
        for r in a:
            on = np.flatnonzero(np.diff(np.concatenate([[0], (r >= 0).astype(int), [0]])))
            runs = list(zip(on[::2], on[1::2]))
            d = bytes((len(runs),))
            for x, e in runs:
                d += bytes((x, e - x)) + self.t_play[r[x:e]].tobytes()
            out.append(d)
        return a.shape[1], a.shape[0], dx, dy, out

    def boss_pages(self, s):
        """Every picture starts on a page's 256-byte step; a line never crosses a page: a byte 0xFF in place of its count sends the reader to the next one."""
        pages, at = [bytearray()], {}
        for n in self.boss_names(s):
            w, h, dx, dy, lines = self.boss_data(n)
            pages[-1] += bytes(-len(pages[-1]) % 256)
            if len(pages[-1]) >= PAGE:
                pages.append(bytearray())
            at[n] = (FIRST_BOSS + len(pages) - 1, len(pages[-1]), w, h, dx, dy)
            for d in lines:
                if len(pages[-1]) + len(d) + 1 > PAGE:
                    pages[-1] += b'\xFF'
                    pages.append(bytearray())
                pages[-1] += d
        return [bytes(q.ljust(PAGE, b'\0')) for q in pages], at

    def boss_at(self):
        return {k: v for s in BOSSES for k, v in self.boss_pages(s)[1].items()}


def _packed(pages, zx0):
    from concurrent.futures import ThreadPoolExecutor
    todo = sorted(set(pages))
    with ThreadPoolExecutor(2) as pool:
        return dict(zip(todo, pool.map(zx0, todo)))


def picture_pack(a):
    """Art -> (the .nxb's bytes, what each entry is and is made from)"""
    from . import nxb, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    pat = a.patterns()
    todo = [((0, n), a.scene(n), 'scene %d' % (n + 1), 'places/returned/%02d.png' % (n + 1)) for n in range(SCENES)]
    todo += [((2, 0), [a.kit_page(), a.panel_page(), a.colours(), a.tables()], 'kit, panel, colours, tables', 'kit, figures'),
             ((2, 1), pat[:6], 'sprite patterns 0 to 383', 'figures, kit'), ((2, 2), pat[6:], 'sprite patterns 384 to 767', 'figures, kit')]
    todo += [((3, s), a.boss_pages(s)[0], 'the boss of scene %d' % (s + 1), 'figures/returned/%s.png' % ('crocodile' if s == 3 else 'bosses')) for s in BOSSES]
    todo += [((1, n), a.page_streams(n), 'page: %s' % PAGES[n][0], 'pages/returned/%s.png' % PAGES[n][0]) for n in PAGES]
    todo += [((1, E_STORY + k), a.page_streams(E_STORY + k), 'page: %s' % n, 'pages/returned/%s.png' % n) for k, n in enumerate(STORIES + (END,))]
    pack = _packed([q for t in todo for q in t[1]], nxc.zx0)
    e, made = {}, []
    for (kind, n), pages, what, source in todo:
        s = [pack[q] for q in pages]
        d = struct.pack('<%dH' % (len(s) + 1), len(s), *map(len, s)) + b''.join(s)
        if len(d) >= 0x10000 or max(map(len, s)) >= PAGE:
            raise ValueError('%s: %d bytes, the reader takes less than 65,536' % (what, len(d)))
        k = nxb.key(kind, n)
        e[k] = d
        made.append({'key': k, 'kind': kind, 'number': n, 'what': what, 'from': [source]})
    return nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)


PACK_BANK, PACK_BASE = 43, 0xE000                               # not-address: page 86, the reader; page 87, the painted hooks' code


def reader_page(hooks, path=None):
    """The reader's page as every build with the paintings lists it (asm/rod_land_pack.asm), with the way in at its end"""
    from . import nxb
    syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
    out = nxb.reader_page(bytes.fromhex(hooks['pack']), syms, PACK_BASE, (GAME_ID, FITS, CODEC), path)
    way = bytes.fromhex(hooks['way'])
    out[PAGE - len(way):] = way
    return bytes(out)


# ---- the builds -------------------------------------------------------------------------------------------------------------------------
READER, PAINT, ROMPG = 86, 87, 88                               # not-address: pages (asm/rod_land_shared.asm)
ROMLEN = 0x1400                                                 # not-address: bytes of ROMPG that go into the alternate ROM's page
# video lines from a scene's load to its first change of screens in the original (the whole recording), less what the game's own part of it takes
# at 28 MHz (simulated from the same states): what loading the scene's picture may take, and the build waits for
WAITS = (3783, 4044, 9953, 6532, 5599, 9642, 9331, 4977, 9020, 9331, 9331, 9020, 10886, 4044, 10575, 6532, 10264, 10264, 9331, 9953, 6221,
         9642, 9642, 8398, 9642, 4977, 9020, 8709, 10575, 4666, 3733, 10886, 9331, 8398, 5599)           # not-address: lines


PAGE_CALLS = ('title', 'title.text', 'rods', 'shoes', 'fight', 'scores', 'scores.girls', 'energy', 'story', 'taken', 'credits', 'controls', 'keys', 'over', 'over.end',
              'name1', 'name2', 'clear.text', 'extra.text')     # each a CALL of three bytes: CALL e_page


def painted_sites(hooks):
    """[(8K page, offset, bytes)] of the game's bytes the painted hooks need; the build's own dissolve step goes back to the game's"""
    S = art.S
    j = lambda op, t: bytes((op,)) + int(hooks['syms'][t], 16).to_bytes(2, 'little')
    JP, CALL, JPNZ, CALLNZ = 0xC3, 0xCD, 0xC2, 0xC4             # not-address: instructions
    page = lambda n: 'local.page.' + n
    put = [(S('local.figures.start'), j(JP, 'e_list')), (S('local.pass.flipped'), j(JP, 'e_show')), (S('local.boss.call'), j(CALL, 'e_boss')),
            (S('local.crocs.start'), j(JP, 'e_crocs')), (S('local.scene.end'), j(JP, 'e_new')), (S('local.scene.load'), j(JP, 'e_load')),
            (S('local.dissolve.call'), j(CALL, 'e_fade')),
            (S('local.dissolve.next') + 1, j(JPNZ, 'e_row')), (S('local.dissolve.entry'), j(JP, 'e_dis'))]
    put = [(a, b, 2) for a, b in put]
    put += [(S(page(n)), j(CALL, 'e_page'), art.T.bank(page(n))) for n in PAGE_CALLS]
    put += [(S(page(n)), b, art.T.bank(page(n))) for n, b in (
        ('clear.girl1', j(CALLNZ, 'e_nop')), ('clear.girl2', j(CALLNZ, 'e_nop')), ('clear.drawn', j(CALL, 'e_both')), ('clear.frame', j(CALL, 'e_count')),
        ('extra.frame', j(CALL, 'e_count')), ('extra.letter', j(CALL, 'e_rise')), ('curtain.step', j(CALL, 'e_curt')),
        ('flash.step', j(CALL, 'e_flash') + b'\0'), ('flash.end', j(JP, 'e_dark')), ('title.loop', j(JP, 'e_first')))]
    return [(2 * (2 if k is None else k) + (a >> 13 & 1), a & PAGE - 1, b) for a, b, k in put]


def code_pages(prof, path=None):
    """{page: bytes}: the reader, the painted code, the painted hooks with the list of the game's bytes"""
    h = prof['painted_hooks']
    page, rom = bytearray(bytes.fromhex(h['page'])), bytes.fromhex(h['rom'])
    at = int(h['syms']['p_times'], 16)
    for s, n in enumerate(WAITS):
        page[at + 2 * s:at + 2 * s + 2] = n.to_bytes(2, 'little')
    lst = b''.join(bytes((p, o & 255, o >> 8, len(b))) + b for p, o, b in painted_sites(h)) + b'\xFF'
    return {READER: reader_page(prof['pack_hooks'], path), PAINT: bytes(page).ljust(PAGE, b'\0'), ROMPG: (rom.ljust(ROMLEN, b'\0') + lst).ljust(PAGE, b'\0')}


def pack_and_code(z80, name, out, say, prof):
    """The .nxb of "Painted scenery", written beside the builds. -> None without the paintings ($NEXCLASH_PAINTINGS), or a dict: pages (the
    paintings' code, which every build of a patch with the pack has), pack (its bytes), made"""
    from . import z80tonex as zt
    paint = folder()
    if not paint:
        return None
    data, made = picture_pack(Art(paint, {b: bytes(d) for b, d in zt.Z80Snapshot(z80).banks.items()}))
    with open(os.path.join(out, name + '.nxb'), 'wb') as f:
        f.write(data)
    say('Pack      : %s.nxb  %d bytes, %d entries, md5 %s' % (name, len(data), len(made), hashlib.md5(data).hexdigest()))
    return dict(pages=code_pages(prof, os.environ.get('NEXCLASH_PACK_PATH') or None), pack=data, made=made)


def with_setup(extra, setup, painted):
    """The set-up code with the call of the reader behind it; painted: its last instruction and its RET lead there"""
    last = bytes.fromhex('ED911501C9')                          # nextreg 0x15,1; ret
    if extra.count(last) != 1:
        raise ValueError('the set-up does not end as it did')
    at = extra.index(last)
    way = bytes.fromhex('ED911501' 'ED915756' '16FF' 'CDFDFF' 'ED915715' 'C9')      # ... nextreg 0x57,READER; ld d,J_START; call 0xFFFD; nextreg 0x57,the stub's page; ret
    to = setup + len(extra)
    return extra[:at] + (b'\xC3' + to.to_bytes(2, 'little') + last[3:] if painted else last) + extra[at + len(last):] + way
