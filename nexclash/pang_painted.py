"""Pang: the paintings as the picture pack beside the patch ("Painted scenery"; games/pang.md, docs/formats/NXB.md). Layer 2 shows the
place of a stage with its bars and ladders, the sprites take painted patterns; asm/pang_pack.asm reads the pack on the Next.

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    places/pNN_day.png, pNN_sunset.png, pNN_night.png   NN 01 to 17: 240 x 144, a palette of its own, colours 0 to 199
    blocks.json     day, sunset, night: colours; tiles: 14 of 8 x 8 and the ladder's piece of 16 x 8; -1 see-through
    panel.png       256 x 192: frame and panel; fonts.png, 256 x 80, and icons.png, 128 x 32: its letters, digits and faces. One palette:
                    211 to 253, 254 black, 255 see-through (the window)
    pages/          outside the stages: girl.png (the title), map.png, bonus.png, bonus_p2.png, bonus_both.png, ending.png, opening.png (the
                    picture before the title), 256 x 192, a palette each: 0 to 199, 254 black; mouths.png, 72 x 16: three mouths in the title's palette; jeep.png, 96 x 32: the ending's car
                    twice, 14 colours, 254 black, 255 see-through; copyright.png, 8 x 8: a letter more, in the letters' colours
    figures.json    sets: colours; figures: {kind:number: {set, dots}}, one row a line of the figure's shape, '.' see-through
Without them the engine builds what it built before.

Codec nxc.pang-painted-zx0@1, colours as NEXTREG 0x44 takes them (RRRGGGBB, then the lowest bit of blue):
    kind 0, the stage 0 to 50: 200 colours, five u16 lengths, five ZX0 streams: lines 0-159 of Layer 2 at 256 x 192, 8,192 bytes each,
        255 outside the window (x 8-247, y 8-151)
    kind 1, 0: the 43 colours 211 to 253 (254 is black), nine u16 lengths, nine ZX0 streams of 8,192 bytes: the six pages of Layer 2 with
        frame and panel, glyphs of 64 bytes (255 see-through), two pages of tiles: digits on the ground of their cells
    kind 2, 0 day, 1 sunset, 2 night: the 11 colours 200 to 210, 14 tiles of 64 bytes, the ladder's piece (16 x 8), 255 see-through
    kind 3, 0: 16 x 16 colours of the sprites, the balls' 16 by day, at sunset, by night, the hooks' picture tables (768 bytes), two u16
        lengths, two ZX0 streams: the patterns' two pages
    kind 4, 0 title, 1 map, 2 to 4 bonus page (player 1, player 2, both), 5 ending, 6 opening picture: 256 colours, seven u16 lengths, seven ZX0
        streams of 8,192 bytes: Layer 2's six pages and a page of parts (zeros where a page has none): glyphs of 64 bytes (0-9 : - . ! ? A-Z, the (c) sign, then A-Z again in the title's
        second colours), at 0x1100 the title's mouths (24 x 16), at 0x1580 the car's 16 colours, at 0x1600 its 12 patterns

What the hooks do with it (asm/pang_hooks.asm, PAINTED):
    A stage's start: at 0x5E52 frame and panel come on, round an empty window (Layer 2's second palette has the place's numbers black); at
    0x5E5E the reader fetches the place, unless its clean copy is this stage's still (a lost life), and draws the bars and ladders the game
    has just set up. The window's picture comes on with the game's second flip, as in the original.
    A bar that breaks: the reader leaves a list of the breaking bars and their cells in the game's map; the flip looks at each and puts the
    place back with the picture in which the game's own bar is gone.
    The panel: at each flip, and at a text, the time, the players and the pair of score digits the game has just printed are compared with
    what is on show; only digits that differ are drawn. Lives, place, stage and high score: once, at the stage's start.
    A text: painted letters over the painting; what was below is kept and comes back. The letters' dots cut the figures, not their cells.
    The wipe writes black into the same pixel column of every cell as the game does; the clear switches Layer 2 off through port 0x123B,
    which leaves the other bits of NR 0x69 alone.
    The opening picture: the start-up reads it first and it is on show while the rest is read, 1.5 s with the title's picture. The build has the
    game's own without colours, black; the start-up brings them back under the painted one, or for the game's own if that does not come: the start-up leaves Layer 2's second palette, NR 0x12 and Layer 2 as they are then, and the first stage brings the frame's.
    A page outside the stages: the clear before it tells which it is (its colours); the reader fetches the picture into pages of its own, with
    Layer 2's second palette, and it is on show before the game has drawn anything; the game draws underneath. The game's texts are printed
    in painted letters when the game prints them; the mouth, too. The aeroplane is a sprite over the map. The ending's bands move by Layer
    2's X offset, set for each band by the Copper; the car is a sprite. The border, blue in the game there, is black.
    Pages: the picture 72 to 77, its parts 78, lines without text 79; Layer 2 48 to 53, the place without bars 54 to 58 (54 to 59 before: the
    opening picture), the pack's buffer 60 to 67, glyphs 68, digits on their ground 69 and 70, the panel's ground 80, the reader 26: all below 96, for a 1MB Next.
"""
import json
import os
import struct

GAME_ID, FITS, CODEC, SYSTEM = 'pang-1990', 'pang.stages.1', 'nxc.pang-painted-zx0@1', 'spectrum-next'
TOGGLE = 'Painted scenery'
PACK_PAGE, PACK_BANK, PACK_BASE = 26, 13, 0xE000      # not-address: the reader's page, its bank, its slot (asm PACKPG)
MOODS = ('day', 'sunset', 'night')
STAGES, W, H, EDGE, CLEAR = 51, 240, 144, 8, 255      # not-address: stages, the window, its margin, Layer 2's see-through number
PLACE_COLOURS, SET_AT, SET_N = 200, 200, 11           # not-address: palette numbers of a place, of the bars and ladders
PANEL_AT, PANEL_N, BLACK = 211, 43, 254               # not-address: of frame and panel
KEYCOL = 0xE3                                         # not-address: the colour Layer 2 shows as see-through
TILES = tuple('%s_%s' % (a, b) for a in ('solid', 'breaks') for b in ('h_start', 'h_middle', 'h_end', 'h_single', 'v_start', 'v_middle', 'v_end'))
SETS = ('player 1', 'player 2', 'ball day', 'rope', 'shot', 'plane', 'item 0', 'item 1', 'item 2', 'item 3', 'dynamite', 'item 6', 'force field')
BALLS = 2                                             # not-address: their palette offset (asm BALLSET)
OUTSIDE = ('girl', 'map', 'bonus', 'bonus_p2', 'bonus_both', 'ending', 'opening')      # kind 4: the pages by their numbers
TITLE, MAP, BONUS, ENDING, OPENING = 0, 1, 2, 5, 6    # not-address: those numbers
P_BLUE, P_WHITE = 200, 201                            # not-address: palette numbers of the letters in the bubble, in the ending
X_MOUTH, X_CAR, X_PATS, CARPAT, CARPAL = 0x1100, 0x1580, 0x1600, 116, 15      # not-address: the page of parts (asm X_*, CAR*)
CARX, CARY, L_PAGES, L_OPEN = 108, 50, 72, 54         # not-address: the car's place; Layer 2's first page then; that of the opening picture
PAGE, WHOLE = 8192, 256 * 160                         # not-address: a page, the lines of Layer 2 an entry has


def folder():
    f = os.environ.get('NEXCLASH_PAINTINGS')
    if f and not os.path.isdir(f):
        raise ValueError('NEXCLASH_PAINTINGS: no such folder: %s' % f)
    return f or None


def next_colour(rgb):
    """RGB, 0 to 255 -> the colour of the Next nearest to it, 0 to 7 each"""
    return tuple((v * 7 + 127) // 255 for v in rgb)


def pair(c):
    """A colour of the Next (0 to 7 each) -> its two bytes. The one Layer 2 takes for see-through becomes its neighbour."""
    r, g, b = c
    if r << 5 | g << 2 | b >> 1 == KEYCOL:
        g = 1
    return bytes((r << 5 | g << 2 | b >> 1, b & 1))


def pair_key():
    return bytes((KEYCOL, 1))


def _colours(seq, n):
    if len(seq) > n:
        raise ValueError('%d colours: %d at most' % (len(seq), n))
    return b''.join(pair(c) for c in seq).ljust(2 * n, b'\0')


def place_file(paint, stage):
    return os.path.join(paint, 'places', 'p%02d_%s.png' % (stage // 3 + 1, MOODS[stage % 3]))


def place(path):
    """A place's picture -> (its colours, the 40,960 numbers of Layer 2)"""
    from PIL import Image
    im = Image.open(path)
    if im.mode != 'P' or im.size != (W, H):
        raise ValueError('%s: %s %s, a palette picture of %d x %d is wanted' % (os.path.basename(path), im.mode, im.size, W, H))
    px, pal = im.tobytes(), im.getpalette()
    n = max(px) + 1
    if n > PLACE_COLOURS:
        raise ValueError('%s uses palette number %d: 0 to %d are its own' % (os.path.basename(path), n - 1, PLACE_COLOURS - 1))
    out = bytearray([CLEAR]) * WHOLE
    for y in range(H):
        out[(y + EDGE) * 256 + EDGE:(y + EDGE) * 256 + EDGE + W] = px[y * W:(y + 1) * W]
    return [next_colour(pal[3 * k:3 * k + 3]) for k in range(n)], bytes(out)


def place_entry(path, pack):
    col, px = place(path)
    s = [pack(px[k:k + PAGE]) for k in range(0, WHOLE, PAGE)]
    return _colours(col, PLACE_COLOURS) + struct.pack('<5H', *map(len, s)) + b''.join(s)


def blocks(paint):
    with open(os.path.join(paint, 'blocks.json')) as f:
        return json.load(f)


def set_entry(d, mood):
    """The bars and ladders of a time of day"""
    name = MOODS[mood]
    col = d['colours'][name] if 'colours' in d else d[name]
    tiles = d.get('tiles_' + name) or d['tiles']
    out = bytearray(_colours([tuple(c) for c in col], SET_N))
    for t, w in [(k, 8) for k in TILES] + [('ladder', 16)]:
        r = tiles[t]
        if len(r) != 8 or any(len(q) != w or not all(-1 <= v < len(col) for v in q) for q in r):
            raise ValueError('blocks.json: %s is not 8 lines of %d numbers of the %d colours' % (t, w, len(col)))
        out += bytes(CLEAR if v < 0 else SET_AT + v for q in r for v in q)
    return bytes(out)


class Panel:
    """Frame, panel, letters, digits and faces, and what of them the pack has"""
    THIN, WINDOW_CELLS = '0123456789:-.!?ABCDEFGHIJKLMNOPQRSTUVWXYZ', 26

    def __init__(self, paint):
        from PIL import Image
        got, pal = {}, None
        for name, size in (('panel', (256, 192)), ('fonts', (256, 80)), ('icons', (128, 32))):
            im = Image.open(os.path.join(paint, name + '.png'))
            if im.mode != 'P' or im.size != size:
                raise ValueError('%s.png: %s %s, a palette picture of %d x %d is wanted' % ((name, im.mode, im.size) + size))
            p, px = (im.getpalette() + [0] * 3 * 256)[:3 * 256], im.tobytes()
            if min(px) < PANEL_AT:
                raise ValueError('%s.png uses palette number %d: %d to 255 are the panel\'s' % (name, min(px), PANEL_AT))
            used = {k: tuple(p[3 * k:3 * k + 3]) for k in set(px) if k < CLEAR}
            pal = pal or {}
            if any(pal.setdefault(k, v) != v for k, v in used.items()):
                raise ValueError('%s.png has another palette than the pictures before it' % name)
            got[name] = px
        self.px, self.fonts, self.icons = got['panel'], got['fonts'], got['icons']
        if any((v == CLEAR) != (EDGE <= k % 256 < EDGE + W and EDGE <= k // 256 < EDGE + H) for k, v in enumerate(self.px)):
            raise ValueError('panel.png: 255 must be the window and nothing else')
        if next_colour(pal.get(BLACK, (0, 0, 0))) != (0, 0, 0):
            raise ValueError('palette number %d must be black' % BLACK)
        self.colours = b''.join(pair(next_colour(pal.get(PANEL_AT + k, (0, 0, 0)))) for k in range(PANEL_N))
        at = lambda px, w, x, y: b''.join(px[(y + r) * w + x:(y + r) * w + x + 8] for r in range(8))
        font = lambda row, cell: at(self.fonts, 256, 8 * ((32 * row + cell) % 32), 8 * ((32 * row + cell) // 32))
        self.thin = {c: font(0, k) for k, c in enumerate(self.THIN)}
        self.digits = {n: [font(r, c + k) for k in range(10)] for n, r, c in (('time', 1, 10), ('one', 2, 0), ('two', 2, 10), ('high', 2, 20))}
        self.pink = {chr(65 + k): font(4, k) for k in range(26)}
        self.text = {chr(65 + k): font(5, k) for k in range(26)}
        self.faces = [at(self.icons, 128, 16 * k, 0) for k in range(2)]

    def ground(self, column, row):
        return b''.join(self.px[(160 + 8 * row + r) * 256 + 8 * column:][:8] for r in range(8))        # not-address: the panel's first line

    def on(self, column, row, glyph=None):
        """A cell of the panel with a glyph on it"""
        g = self.ground(column, row)
        return bytes(a if b == CLEAR else b for a, b in zip(g, glyph)) if glyph else g

    def pages(self):
        """The nine pages of the pack's entry (asm/pang_pack.asm G_*, T_*)"""
        glyphs = list(self.thin.values()) + self.digits['high'] + list(self.pink.values()) + self.faces + list(self.text.values())
        a = [self.on(c, 0, g) for c in (14, 16, 17) for g in self.digits['time']] + [self.on(c, 1, g) for c in range(1, 7) for g in self.digits['one']]
        b = ([self.on(c, 1, g) for c in range(25, 31) for g in self.digits['two']] + [self.on(c, 3, self.faces[1]) for c in range(27, 31)]
             + [self.ground(c, 2) for c in range(24, 32)])
        return [self.px[k:k + PAGE] for k in range(0, 6 * PAGE, PAGE)] + [b''.join(q).ljust(PAGE, bytes((CLEAR,))) for q in (glyphs, a, b)]

    def entry(self, pack):
        s = [pack(q) for q in self.pages()]
        return self.colours + struct.pack('<9H', *map(len, s)) + b''.join(s)


class Pages:
    """The pages outside the stages, their letters and what moves on them"""

    def __init__(self, paint, panel):
        from PIL import Image
        at = os.path.join(paint, 'pages')

        def load(name, size, numbers):
            im = Image.open(os.path.join(at, name + '.png'))
            if im.mode != 'P' or im.size != size:
                raise ValueError('pages/%s.png: %s %s, a palette picture of %d x %d is wanted' % ((name, im.mode, im.size) + size))
            px, pal = im.tobytes(), (im.getpalette() + [0] * 3 * 256)[:3 * 256]
            bad = sorted(set(px) - set(numbers))
            if bad:
                raise ValueError('pages/%s.png uses palette number %d' % (name, bad[0]))
            return px, {k: next_colour(pal[3 * k:3 * k + 3]) for k in set(px) if k != CLEAR}
        own = {*range(PLACE_COLOURS), BLACK}
        got = [load(n, (256, 192), own) for n in OUTSIDE]
        self.px, self.pal = [g[0] for g in got], [g[1] for g in got]
        mouths, pal = load('mouths', (72, 16), own)
        if any(self.pal[TITLE].setdefault(k, v) != v for k, v in pal.items()):
            raise ValueError('pages/mouths.png has another palette than girl.png')
        self.mouths = [b''.join(mouths[y * 72 + 24 * k:y * 72 + 24 * k + 24] for y in range(16)) for k in range(3)]
        for n, p in zip(OUTSIDE, self.pal):
            if p.get(BLACK, (0, 0, 0)) != (0, 0, 0):
                raise ValueError('pages/%s.png: palette number %d must be black' % (n, BLACK))
        self.car, pal = load('jeep', (96, 32), {*range(PLACE_COLOURS), BLACK, CLEAR})
        used = sorted(pal)
        if len(used) > 15:
            raise ValueError('pages/jeep.png: %d colours: 15 at most' % len(used))
        self.car_colours, self.car_number = [pal[k] for k in used], {k: n + 1 for n, k in enumerate(used)}
        sign, pal = load('copyright', (8, 8), range(256))
        gold = {bytes(panel.colours[2 * k:2 * k + 2]): PANEL_AT + k for k in range(PANEL_N - 1, -1, -1)}
        thin = {v for g in panel.thin.values() for v in g}
        gold.update({bytes(panel.colours[2 * (k - PANEL_AT):][:2]): k for k in thin if PANEL_AT <= k < BLACK})
        try:
            sign = bytes(CLEAR if v == CLEAR else BLACK if v == BLACK else gold[pair(pal[v])] for v in sign)
        except KeyError:
            raise ValueError('pages/copyright.png has a colour that the letters do not have')
        self.gold = {**panel.thin, '\x7f': sign}
        flat = lambda number: {c: bytes(CLEAR if v in (CLEAR, BLACK) else number for v in g) for c, g in self.gold.items()}
        self.blue, self.white, self.panel = flat(P_BLUE), flat(P_WHITE), panel

    def colours(self, n):
        own = _colours([self.pal[n].get(k, (0, 0, 0)) for k in range(PLACE_COLOURS)], PLACE_COLOURS)
        text = _colours([(0, 1, 4), (7, 7, 7)], PANEL_AT - PLACE_COLOURS)          # not-address: the bubble's blue, white
        return own + text + self.panel.colours + pair((0, 0, 0)) + pair_key()

    def car_patterns(self):
        v = [self.car_number.get(c, 0) for c in self.car]
        return b''.join(bytes(v[(y0 + y) * 96 + x0 + x] << 4 | v[(y0 + y) * 96 + x0 + x + 1] for y in range(16) for x in range(0, 16, 2))
                        for cell in (0, 48) for y0 in (0, 16) for x0 in range(cell, cell + 48, 16))

    def pages(self, n):
        """The seven pages of a page's entry"""
        letters = [self.gold[c] for c in self.gold if c.isalpha()]
        d = bytearray(PAGE)
        sets = {TITLE: list(self.blue.values()) + letters, ENDING: list(self.white.values()), MAP: [], OPENING: []}.get(n, list(self.gold.values()))
        parts = [(0, b''.join(sets))]
        if n == TITLE:
            parts.append((X_MOUTH, b''.join(self.mouths)))
        if n == ENDING:
            parts += [(X_CAR, pair((0, 0, 0)) + _colours(self.car_colours, 15)), (X_PATS, self.car_patterns())]
        for a, b in parts:
            d[a:a + len(b)] = b
        return [self.px[n][k:k + PAGE] for k in range(0, 6 * PAGE, PAGE)] + [bytes(d)]

    def entry(self, n, pack):
        s = [pack(q) for q in self.pages(n)]
        return self.colours(n) + struct.pack('<7H', *map(len, s)) + b''.join(s)


class Figures:
    """The painted figures on the game's own shapes: every picture by its key, those not painted from the one of the same shape."""

    def __init__(self, paint, pics):
        with open(os.path.join(paint, 'figures.json')) as f:
            d = json.load(f)
        self.sets, self.v, self.set_of, self.painted, bad = d['sets'], {}, {}, len(d['figures']), []
        same = {}
        for name, e in d['figures'].items():
            key = name.split(':')[0], int(name.split(':')[1])
            q, rows = pics[key], e['dots']
            x0, y0, x1, y1 = q.box()
            v = {(x0 + x, y0 + y): int(c, 16) for y, r in enumerate(rows) for x, c in enumerate(r) if c != '.'}
            if set(v) != set(q.v) or len(rows) != y1 - y0 + 1:
                bad.append('%s: %d dots outside the shape, %d missing' % (name, len(set(v) - set(q.v)), len(set(q.v) - set(v))))
                continue
            self.v[key], self.set_of[key] = v, e['set']
            same.setdefault(self._shape(q, key[0]), (key, x0, y0))
        if bad:
            raise ValueError('figures.json: ' + '; '.join(bad))
        for key, q in pics.items():
            if key in self.v:
                continue
            x0, y0, x1, y1 = q.box()
            at = same.get(self._shape(q, key[0]))
            if at:
                src = self.v[at[0]]
                self.v[key] = {(x, y): src[x - x0 + at[1], y - y0 + at[2]] for x, y in q.v}
            else:
                at = same.get(self._shape(q, key[0], True))
                if not at:
                    raise ValueError('figures.json has nothing for %s:%d' % key)
                src = self.v[at[0]]
                self.v[key] = {(x, y): src[x1 - x + at[1], y - y0 + at[2]] for x, y in q.v}
            self.set_of[key] = self.set_of[at[0]]

    @staticmethod
    def _shape(q, kind, mirror=False):
        x0, y0, x1, _ = q.box()
        return kind, frozenset((x1 - x if mirror else x - x0, y - y0, c) for (x, y), c in q.v.items())

    def offset(self, key):
        """The palette offset of a picture; the second player's is one more (the hooks add it)."""
        s = self.set_of[key]
        if s == 'player':
            return key[1] // 2 if key[0] == 'tag' else 0
        return BALLS if s == 'ball' else SETS.index(s)

    def colours(self, name):
        return pair((0, 0, 0)) + _colours([tuple(int(v) for v in c) for c in self.sets[name]], 15)

    def entry(self, plan, pack):
        """plan: the engine's Layout made with these figures"""
        from .pang import PICS, TILES as AT
        pal = b''.join(self.colours(n) for n in SETS).ljust(512, b'\0')
        balls = b''.join(self.colours('ball ' + m) for m in MOODS)
        s = [pack(plan.data[k:k + PAGE]) for k in (0, PAGE)]
        return pal + balls + plan.page[PICS:AT + 256] + struct.pack('<2H', *map(len, s)) + b''.join(s)


def _packed(pages, zx0):
    """{page: its stream}, three at a time: packing is most of a build's time"""
    from concurrent.futures import ThreadPoolExecutor
    todo = sorted(set(pages))
    with ThreadPoolExecutor(3) as pool:
        return dict(zip(todo, pool.map(zx0, todo)))


def picture_pack(paint, pics, layout):
    """-> (the .nxb's bytes, what each entry is and is made from, the Figures, their Layout). pics: the engine's pictures();
    layout: Figures -> the engine's Layout with them"""
    from . import nxb, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    figs, d, e, made = Figures(paint, pics), blocks(paint), {}, []
    plan = layout(figs)
    pages = [px[k:k + PAGE] for n in range(STAGES) for px in (place(place_file(paint, n))[1],) for k in range(0, WHOLE, PAGE)]
    panel = Panel(paint)
    out = Pages(paint, panel)
    if plan.used > CARPAT:
        raise ValueError('%d patterns: the ending\'s car goes to %d' % (plan.used, CARPAT))
    pack = _packed(pages + panel.pages() + [q for n in range(len(OUTSIDE)) for q in out.pages(n)] + [plan.data[k:k + PAGE] for k in (0, PAGE)], nxc.zx0).__getitem__

    def add(kind, number, data, what, source):
        k = nxb.key(kind, number)
        e[k] = data
        made.append({'key': k, 'kind': kind, 'number': number, 'what': what, 'from': [source]})
    for n in range(STAGES):
        p = place_file(paint, n)
        add(nxb.KIND_PLACE, n, place_entry(p, pack), 'stage %d: place %d, %s' % (n + 1, n // 3 + 1, MOODS[n % 3]), 'places/' + os.path.basename(p))
    add(1, 0, panel.entry(pack), 'frame and panel, letters, digits, faces', 'panel.png, fonts.png, icons.png')
    for m in range(3):
        add(2, m, set_entry(d, m), 'bars and ladders, %s' % MOODS[m], 'blocks.json')
    add(3, 0, figs.entry(plan, pack), 'the figures: patterns and colours', 'figures.json')
    for n, name in enumerate(OUTSIDE):
        add(4, n, out.entry(n, pack), ('the title', 'the map', 'bonus page, player 1', 'bonus page, player 2', 'bonus page, both players', 'the ending', 'the opening picture')[n],
            'pages/%s.png%s' % (name, {TITLE: ', mouths.png', ENDING: ', jeep.png, copyright.png'}.get(n, '')))
    data, rows = nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)
    return data, rows, figs, plan


def _repacked(data, change):
    from . import nxb
    e = {k: nxb.entry(data, k) for k in (nxb.key(kind, n) for kind, count in ((0, STAGES), (1, 1), (2, 3), (3, 1), (4, len(OUTSIDE))) for n in range(count))}
    return nxb.write(None, SYSTEM, GAME_ID, FITS, CODEC, change(e))


def swapped(data, kind):
    """The pack with the entries of a kind one place on (a broken pack for the verifier's controls)"""
    def change(e):
        k = sorted(q for q in e if q >> 16 == kind)
        return {**e, **{a: e[b] for a, b in zip(k, k[1:] + k[:1])}}
    return _repacked(data, change)


def figures_changed(data, what):
    """The pack with a wrong colour of player 1, or with no player turned round (for the verifier's controls)"""
    from .pang import P_PLAYER
    def change(e):
        k = next(q for q in e if q >> 16 == 3)
        d = bytearray(e[k])
        if what == 'colours':
            d[2] ^= 0x03                             # not-address: its first colour but the see-through one
        else:
            for n in range(P_PLAYER, P_PLAYER + 32):
                d[512 + 96 + 8 * n + 3] = 0          # not-address: behind the colours: the picture table, a picture's fourth byte
        return {**e, k: bytes(d)}
    return _repacked(data, change)


def damaged(data, kind, number):
    """The pack with one byte of one entry changed: its CRC fails"""
    from . import nxb
    at, n, _crc = nxb.find(data, nxb.key(kind, number))
    b = bytearray(data)
    b[at + n // 2] ^= 0x55                           # not-address: any change
    return bytes(b)


def outside_variables(page):
    """The reader's page without what it writes: its variables and its stack"""
    from .pang import load_profile
    y = {k: int(v, 16) - PACK_BASE for k, v in load_profile()['pack_hooks']['syms'].items()}
    return page[:y['nxb_head']] + page[y['nxb_ids']:y['j_have']] + page[y['nxb_job']:y['page_end']] + page[PAGE - 3:]


def reader_page(hooks, path=None):
    """The reader's page as every build lists it (asm/pang_pack.asm), with the hooks' way in at its end"""
    from . import nxb
    syms = {k: int(v, 16) for k, v in hooks['syms'].items()}
    page = nxb.reader_page(bytes.fromhex(hooks['pack']), syms, PACK_BASE, (GAME_ID, FITS, CODEC), path)
    way = bytes.fromhex(hooks['way'])
    page[PAGE - len(way):] = way
    return bytes(page)


# ---------------------------------------------------------------------------------------------
# What must be on show, from the paintings and the original's own memory (the verifier; nothing here is in a build)
# ---------------------------------------------------------------------------------------------

L_SHOW, WINDOW_ROWS = 48, range(EDGE, EDGE + H)       # not-address: Layer 2's first page (asm LSHOW), the window's lines


def lists(M):
    """The game's own bars and ladders -> [(x, y, cells, breaks, stands)], [(x, y, pieces)]"""
    from .pang import S
    def three(a):
        out = []
        while M[a] != 255:
            out.append((M[a], M[a + 1], M[a + 2]))
            a += 3
        return out
    return ([(x, y, f & 31, bool(f & 64), bool(f & 128)) for x, y, f in three(S('local.bars')) if f & 31], three(S('local.ladders')))


def broken(M):
    """The stage as the game's memory has it: its bars, its ladders, the numbers of the breaking bars whose place in the map is free"""
    from .pang import CELLS
    bars, lad = lists(M)
    return tuple(bars), tuple(lad), frozenset(k for k, (x, y, _n, b, _s) in enumerate(bars) if b and not 0x81 <= M[CELLS + 33 + 32 * y + x] <= 0x8E)


class Model:
    """Layer 2, the palettes and the painted figures as they must be"""

    def __init__(self, paint, pics, peek):
        from .pang import S
        read = lambda a, n: bytes(peek(a + k) for k in range(n))
        self.bold = [read(S('local.panel.digits') + 8 * k, 8) for k in range(11)]
        self.life = read(S('local.panel.life'), 8)
        self.paint, self.figs, self.d, self.panel = paint, Figures(paint, pics), blocks(paint), Panel(paint)
        self.places, self.drawn, self.words = {}, {}, {}
        self.out, self.lines = Pages(paint, self.panel), [read(S('local.title.line%d' % k), 24).split(b'\0')[0] for k in (1, 2)]
        self.seen, self.cars = {}, {}
        px = self.panel.px
        self.frame = [px[y * 256:y * 256 + 256] for y in range(160)]

    def start(self, nx, opening=True):
        """The start-up read the figures: their colours, day's balls; the opening picture is on show, or, if it did not come, the game's own.
        -> [faults]"""
        want = b''.join(self.figs.colours(n) for n in SETS)
        got = b''.join(bytes(nx.pals[2].get(k, (0, 0))) for k in range(len(want) // 2))
        f = [] if got == want else ['the sprites\' colours']
        if nx.plain[:1] != [(opening, False)]:                            # Layer 2's first switching: the game's own picture was black until then
            f.append('the game\'s opening picture was to be seen: %s' % nx.plain[:1])
        if nx.l2on != opening:
            f.append('Layer 2 is %s' % ('on' if nx.l2on else 'off'))
        elif opening:
            f += self.compare_page(nx, (OPENING, None, None, None, 0, 0), {'pictures of the painted pages': 0})
        bare = pair((0, 0, 0)) * PANEL_AT + self.panel.colours + pair((0, 0, 0)) * 2
        if not opening and b''.join(bytes(nx.pals[5].get(k, (0, 0))) for k in range(256)) != bare:      # not-address: Layer 2's second palette
            f.append('frame and panel: their colours')
        if b''.join(bytes(nx.pages.get(L_SHOW + k, b'')) for k in range(6)) != self.panel.px:
            f.append('frame and panel are not on Layer 2')
        return f

    def glyphs(self):
        """{cell (column, row from 20): {the game's 8 bytes: the 64 numbers seen}}"""
        from .pang import _rom
        rom, p, z = _rom()[0x3C00:], self.panel, bytes(8)                # not-address: the ROM's characters
        thin = lambda c: rom[8 * ord(c):8 * ord(c) + 8]
        out, bold = {}, self.bold
        def field(x, y, n, table):
            for c in range(x, x + n):
                out[c, y] = {k: p.on(c, y, g) for k, g in table.items()}
        digits = lambda name: {bold[k]: p.digits[name][k] for k in range(10)}
        for x, n, name in ((14, 1, 'time'), (16, 2, 'time')):
            field(x, 0, n, digits(name))
        for x, y, name in ((1, 1, 'one'), (25, 1, 'two'), (19, 3, 'high')):
            field(x, y, 6, digits(name))
        names = {**{thin(c): g for c, g in p.thin.items()}, z: None}
        field(9, 1, 14, names)
        field(11, 2, 11, names)
        field(24, 2, 8, {**{thin(c): g for c, g in p.pink.items()}, z: None})
        for k, x in enumerate((1, 27)):
            field(x, 3, 4, {self.life: p.faces[k], z: None})
        for x, y, t in ((0, 0, 'PLAYER-1'), (24, 0, 'PLAYER-2'), (7, 3, 'HIGH SCORE-')):
            for k, c in enumerate(t):
                out[x + k, y] = {thin(c): p.ground(x + k, y)}
        out[15, 0] = {bold[10]: p.ground(15, 0)}
        for y in range(4):
            for x in range(32):
                out.setdefault((x, y), {z: p.ground(x, y)})
        return out

    def panel_rows(self, scr):
        """The original's screen -> the panel's 32 lines as they must be seen, [faults]"""
        if self.words.get(None) is None:
            self.words[None] = self.glyphs()
        f, rows = [], [bytearray(256) for _ in range(32)]
        for (x, y), table in self.words[None].items():
            b = bytes(scr[0x1080 + 32 * y + x + 256 * r] for r in range(8))      # not-address: row 20 of a screen
            g = table.get(b)
            if g is None:
                f.append('the game prints in column %d, row %d what no letter is known for: %s' % (x, 20 + y, b.hex()))
                g = bytes(64)
            for r in range(8):
                rows[8 * y + r][8 * x:8 * x + 8] = g[8 * r:8 * r + 8]
        return [bytes(r) for r in rows], f

    def place(self, n):
        if n not in self.places:
            col, px = place(place_file(self.paint, n))
            self.places[n] = (_colours(col, PLACE_COLOURS) + set_entry(self.d, n % 3)[:2 * SET_N] + self.panel.colours + pair((0, 0, 0))
                              + pair_key()), px
        return self.places[n]

    def canvas(self, n, bars, ladders, gone):
        """The window's 144 lines of 256 numbers: the place, its bars but those gone, its ladders"""
        k = n, bars, ladders, gone
        if k in self.drawn:
            return self.drawn[k]
        px = bytearray(self.place(n)[1])
        t = self.d.get('tiles_' + MOODS[n % 3]) or self.d['tiles']

        def put(rows, x, y):
            for r, row in enumerate(rows):
                for q, v in enumerate(row):
                    if v >= 0:
                        px[((y + 1) * 8 + r) * 256 + (x + 1) * 8 + q] = SET_AT + v
        for i, (x, y, cells, breaks, stands) in enumerate(bars):
            for c in range(cells if i not in gone else 0):
                part = 'single' if cells == 1 else 'start' if not c else 'end' if c == cells - 1 else 'middle'
                name = '%s_%s_%s' % ('breaks' if breaks else 'solid', 'v' if stands and cells > 1 else 'h', part)
                put(t[name], x + (0 if stands else c), y + (c if stands else 0))
        for x, y, pieces in ladders:
            for c in range(pieces):
                put(t['ladder'], x, y + c)
        self.drawn[k] = [bytes(px[y * 256 + EDGE:y * 256 + EDGE + W]) for y in WINDOW_ROWS]
        return self.drawn[k]

    def covers(self, text):
        """The dots of a text's painted letters -> 8 lines, a bit a pixel, its last column in bit 0; none for blanks"""
        w = [self.panel.text.get(chr(c), bytes((CLEAR,)) * 64) for c in text]
        return [sum(1 << 8 * len(w) - 1 - 8 * k - x for k, g in enumerate(w) for x in range(8) if g[8 * y + x] != CLEAR) for y in range(8)]

    def want(self, on):
        """-> the window's lines, or None: Layer 2 is off"""
        if not on.place:
            return None
        n, (bars, lad, gone) = on.place
        rows = list(self.canvas(n, bars, lad, gone))
        if on.cut and on.text.strip():
            x, w = on.cut
            for y in range(8):
                r = bytearray(rows[56 + y])                              # not-address: the texts' line in the window
                for k in range(w):
                    v = self.panel.text.get(chr(on.text[k // 8]), bytes((CLEAR,)) * 64)[8 * y + k % 8]
                    if v != CLEAR:
                        r[x - EDGE + k] = v
                rows[56 + y] = bytes(r)
        if on.gone:
            out = []
            for r in rows:
                r = bytearray(r)
                for k in range(on.gone):
                    r[k::8] = bytes((BLACK,)) * (W // 8)
                out.append(bytes(r))
            rows = out
        return rows

    def outside(self, page):
        """The picture of a page outside the stages: page = its number, the bubble's lines, the mouth, two lines of text, passes of the ending,
        pixel columns the wipe has taken"""
        n, say, mouth, two, _passes, gone = page
        k = n, say, mouth, two, gone
        if k in self.seen:
            return self.seen[k]
        px = bytearray(self.out.px[n])

        def text(chars, font, x, y):
            for i, c in enumerate(chars):
                for j, v in enumerate(font.get(chr(c), b'')):
                    if v != CLEAR:
                        px[(y + j // 8) * 256 + x + 8 * i + j % 8] = v
        if n == TITLE:
            text(self.lines[0], self.out.gold, 48, 138)
            text(self.lines[1], self.out.gold, 96, 146)
            for i, t in enumerate(say or ()):
                text(t, self.out.blue, 96, 32 + 8 * i)
            for y in range(16 if mouth is not None else 0):
                px[(56 + y) * 256 + 40:(56 + y) * 256 + 64] = self.out.mouths[mouth][24 * y:24 * y + 24]
        elif two and n == ENDING:
            text(two[0], self.out.white, 16, 112)
            text(two[1], self.out.white, 16, 120)
        elif two:
            text(two[0], self.out.gold, 56, 136)
            text(two[1], self.out.gold, 32, 152)
        for x in range(gone):
            px[x::8] = bytes((BLACK,)) * (len(px) // 8)
        self.seen[k] = bytes(px)
        return self.seen[k]

    def car(self, page, lay, width):
        """The ending's car on the layer of sprites: lines of so many pixels, 32 left of the screen"""
        if page and page[0] == ENDING and page[4]:
            cell = page[4] >> 1 & 1
            if cell not in self.cars:
                rows = [self.out.car[y * 96 + 48 * cell:][:48] for y in range(32)]
                sh = 8 * (width - 32 - CARX - 48)
                self.cars[cell] = [(int.from_bytes(bytes(CARPAL << 4 | self.out.car_number[v] if v != CLEAR else 0 for v in r), 'big') << sh) for r in rows]
            for y, v in enumerate(self.cars[cell]):
                lay[CARY + y] |= v

    def compare_page(self, nx, page, c):
        f, q, n = [], nx.nr, page[0]
        c['pictures of the painted pages'] += 1
        if not nx.l2on:
            return ['Layer 2 is off: %s' % OUTSIDE[n]]
        at = L_OPEN if n == OPENING else L_PAGES
        got, want = b''.join(bytes(nx.pages.get(at + k, b'')) for k in range(6)), self.outside(page)
        if got != want:
            k = next(k for k in range(len(want)) if got[k] != want[k])
            f.append('the page differs: %s, line %d, column %d: %d, wanted %d' % (OUTSIDE[n], k // 256, k % 256, got[k], want[k]))
        if nx.l2clip != [0, 255, 0, 191] or [q.get(r) for r in (0x12, 0x14, 0x15, 0x16, 0x17, 0x70, 0x71)] != [at // 2, KEYCOL, 1, 0, 0, 0, 0]:
            f.append('Layer 2 is not set as it should be: %s, %s' % (OUTSIDE[n], nx.l2clip))
        if q.get(0x43, 0) & 0x8F != 4 or b''.join(bytes(nx.pals[5].get(k, (0, 0))) for k in range(256)) != self.out.colours(n):
            f.append('the page\'s colours: %s' % OUTSIDE[n])
        if nx.pals[0].get(17) != (0, 0):                                  # not-address: the ULA's number of the border's blue
            f.append('the border is not black')
        k = page[4]
        bands = b''.join(bytes((0xC4, y, 0x16, v & 255)) for y, v in ((55, k), (71, 2 * k), (95, 0), (200, k + 1 >> 1)))      # not-address: WAIT a line, MOVE
        if n == ENDING and (q.get(0x62) != 0xC0 or bytes(nx.copper[:18]) != bands + b'\xFF\xFF') or n != ENDING and q.get(0x62, 0):
            f.append('the bands: %s, wanted %s' % (bytes(nx.copper[:18]).hex(), bands.hex()))
        if n == ENDING and b''.join(bytes(nx.pals[2].get(16 * CARPAL + k, (0, 0))) for k in range(1, 16)) != _colours(self.out.car_colours, 15):
            f.append('the car\'s colours')
        return f

    def compare(self, nx, on, scr, c):
        """scr: the original's screen: the panel must show its numbers, also while the window is wiped"""
        if on.page:
            return self.compare_page(nx, on.page, c)
        f, want, q = [], self.want(on), nx.nr
        if q.get(0x62, 0) or nx.pals[0].get(17, nx.BORDER) != nx.BORDER:  # not-address: the Copper; the border's blue
            f.append('the Copper or the border is as a painted page had it')
        if on.frame != nx.l2on:
            return ['Layer 2 is %s' % ('on: the original\'s screen is another' if nx.l2on else 'off: the original shows a stage')]
        if not on.frame:
            c['pictures without the painting'] += 1
            return f
        c['pictures with the painting' if want else 'pictures with frame and panel only'] += 1
        c['pictures with a broken bar'] += 1 if want and on.place[1][2] else 0
        page = b''.join(bytes(nx.pages.get(L_SHOW + k, b'')) for k in range(6))
        rows, bad = self.panel_rows(scr)
        f += bad
        lines = [bytearray(r) for r in self.frame + rows]
        for y, r in zip(WINDOW_ROWS, want or ()):
            lines[y][EDGE:EDGE + W] = r
        for y, r in enumerate(lines):
            got = page[256 * y:256 * y + 256]
            if not want and y in WINDOW_ROWS:                             # the second palette: these numbers are black
                got = bytes(CLEAR if EDGE <= x < EDGE + W and (v < PANEL_AT or v == BLACK) else v for x, v in enumerate(got))
            if got != r:
                x = next(x for x in range(256) if got[x] != r[x])
                f.append('the painting differs: line %d, column %d: %d, wanted %d' % (y, x, got[x], r[x]))
                break
        c['pixels of the painting compared'] += 256 * 192
        if nx.l2clip != [0, 255, 0, 191] or [q.get(r) for r in (0x12, 0x14, 0x15, 0x16, 0x17, 0x70, 0x71)] != [L_SHOW // 2, KEYCOL, 1, 0, 0, 0, 0]:
            f.append('Layer 2 is not set as it should be: %s' % nx.l2clip)
        if q.get(0x43, 0) & 0x8F != (0 if want else 4):
            f.append('the palette on show: %02X' % q.get(0x43, 0))
        if not want:
            return f
        n = on.place[0]
        if b''.join(bytes(nx.pals[1].get(k, (0, 0))) for k in range(256)) != self.place(n)[0]:
            f.append('the painting\'s colours')
        if b''.join(bytes(nx.pals[2].get(16 * BALLS + k, (0, 0))) for k in range(16)) != self.figs.colours('ball ' + MOODS[n % 3]):
            f.append('the balls\' colours are not the time of day\'s')
        return f
