"""Shadow Warriors: the paintings as the picture pack beside the patch ("Painted scenery"; games/shadow_warriors.md, docs/formats/NXB.md). Layer 2 shows the
street of a round, the sprites take painted patterns; asm/shadow_warriors_pack.asm reads the pack on the Next, asm/shadow_warriors_painted.asm shows it.

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    streets/r1.png to r6.png    2048 x 192, a palette of its own, numbers 0 to 223; dot (x, y) belongs to cell (x // 8, y // 8) of the round's map
    figures.json    figures: [{id, graphics ["rR:GGGG", round and address of the game's graphic], last_enemy_load, at [x, y], w, h, set, dots}]: dots are h rows
                    of w hex digits, 0 see-through, 1 to 15 the set's colours; at: the dots' place in the graphic, from its left top cell
                    sets: {name: 15 colours, or {round: 15 colours}}; a colour is a number of three digits 0 to 7, red, green, blue (710), or [r, g, b]
                    variants: {name: {the game's own set 1 to 7: 15 colours, or by round}}: the same dots when the game draws the figure in that set
    panel/panel.png    256 x 80, numbers 1 to 77, with the changing cells empty: one flat number each (0: see-through, not in the panel)
    panel/fonts.png    256 x 48: two rows of 32 cells for each of the three letterings, gold, ice blue, crimson; panel/icons.png: energy lit and dark, a life
                    lit and dark. The panel's palette; 0 is see-through: the panel's ground behind a digit, black behind a letter
    pages/NAME.png  the pictures behind the texts (PICTURES), a palette of its own each, numbers 0 to 223: the title's 256 x 192, the others 256 x 112, from the
                    panel's lower edge on. Without this folder the texts stand on black
Without them the engine builds what it built before.

Codec nxc.shadow-warriors-painted-zx0@2, colours as NEXTREG 0x44 takes them (RRRGGGBB, then the lowest bit of blue):
    kind 0, the round 0 to 5: u16 length, a ZX0 stream of 8,192 bytes: the round's tables (T_* in asm/shadow_warriors_painted.asm): 224 colours of the
        street, 256 of the sprites, 256 of the sprites with the round's last enemy, for both the lists that lead from a graphic's address to its entry:
        number of blocks, address of eight palette offsets (one for each of the game's sets), and for each block dx, dy, its pattern (u16)
    kind 1, 0: four u16 lengths, four ZX0 streams of 8,192 bytes: the panel, a column after the other: lines 0 to 63 of columns 0 to 127, of 128 to 255; lines 64
        to 79 of all (4,096 bytes, the rest 0); the page of small pictures (A_*): letters, digits, icons, colours
    kind 2, round x 16 + part 0 to 10: up to six u16 lengths, as many ZX0 streams of 8,192 bytes: pages of the street as Layer 2 has them at
        320 x 256: 32 columns of 256 bytes, 192 of the street, 64 of sprite patterns (two columns a pattern of 16 x 16 at 4 bits). From page 46 on 6,144
        bytes: the 192 alone, for the panel lies in the other 64 for good
    kind 3, 0 to 7: the picture behind a text (PICTURES), a column after the other: the title's as eight streams of 32 columns, the others' as four of 64;
        8: a page with their colours, 448 bytes each
"""
import json
import os
import struct

GAME_ID, FITS, CODEC, SYSTEM = 'shadow-warriors-1990', 'shadow-warriors.streets.2', 'nxc.shadow-warriors-painted-zx0@2', 'spectrum-next'
TOGGLE = 'Painted scenery'
PACK_PAGE, PAINT_PAGE, PACK_BANK, PACK_BASE = 16, 17, 8, 0xE000       # not-address: the asm's PG_READ, PG_PNT; the reader's slot
PAGE, ROUNDS = 8192, 6                                # not-address
W, H, COLOURS, PAGES, PART = 2048, 192, 224, 62, 6    # not-address: a street; its pages in memory, an entry's pages
COLUMNS = 32                                          # not-address: of a page
OPEN = 46                                             # not-address: pages of the street with room for patterns; behind them the panel lies there
PATTERNS = 16 * OPEN                                  # room for so many
KIND_ROUND, KIND_PANEL, KIND_STREET, KIND_PICTURE = 0, 1, 2, 3
PICTURES = 'title', 'ready', 'guardian', 'demon', 'clear', 'continue', 'over', 'finished'
A_FONT, A_DIGIT, A_ICON, A_PAL, A_TPAL, A_MAP, A_END = 0, 0x1800, 0x1A80, 0x1B80, 0x1C20, 0x1C80, 0x1CE0     # not-address: the page of small pictures
CELLS = '0123456789:.[]ABCDEFGHIJKLMNOPQRSTUVWXYZ!?-\';'       # a lettering's cells
T_BASE, T_L2, T_SPR, T_DIR, T_DATA = 0x2000, 0x000, (0x200, 0x400), (0x600, 0x680), 0x700     # not-address: the tables' page
KEYCOL = 0xE3                                         # not-address: the colour Layer 2 shows as see-through
MAX_ENTRY = 5 * PAGE                                  # not-address: the reader's buffer
NINJA, CAR, HEAVY = ((0x88D2, 0x8CC8), (0x8EB6, 0x9000)), (0x84C8, 0x85CA), (0x85CA, 0x88D2)      # not-address: tables of graphics


def folder():
    f = os.environ.get('NEXCLASH_PAINTINGS')
    if f and not os.path.isdir(f):
        raise ValueError('NEXCLASH_PAINTINGS: no such folder: %s' % f)
    return f or None


def pair(c):
    """A colour of the Next (0 to 7 each) -> its two bytes. The one Layer 2 takes for see-through becomes its neighbour."""
    r, g, b = c
    if not all(isinstance(v, int) and 0 <= v <= 7 for v in c):
        raise ValueError('a colour is three numbers 0 to 7: %r' % (c,))
    if r << 5 | g << 2 | b >> 1 == KEYCOL:
        g = 1
    return bytes((r << 5 | g << 2 | b >> 1, b & 1))


def _colours(seq, n):
    if len(seq) > n:
        raise ValueError('%d colours: %d at most' % (len(seq), n))
    return b''.join(pair(tuple(c)) for c in seq).ljust(2 * n, b'\0')


def street_file(paint, r):
    return os.path.join(paint, 'streets', 'r%d.png' % (r + 1))


def street(path):
    """A street's picture -> (its colours, 192 rows of 2,048 numbers)"""
    from PIL import Image
    im = Image.open(path)
    if im.mode != 'P' or im.size != (W, H):
        raise ValueError('%s: %s %s, a palette picture of %d x %d is wanted' % (os.path.basename(path), im.mode, im.size, W, H))
    px, pal = im.tobytes(), im.getpalette()
    n = max(px) + 1
    if n > COLOURS:
        raise ValueError('%s uses palette number %d: 0 to %d are there' % (os.path.basename(path), n - 1, COLOURS - 1))
    return [tuple((v * 7 + 127) // 255 for v in pal[3 * k:3 * k + 3]) for k in range(n)], [px[y * W:(y + 1) * W] for y in range(H)]


# ---- figures: cut into 16 x 16 blocks ---------------------------------------------------------------------------------------

def _runs(cols):
    """The columns that hold dots -> the left edges of the fewest blocks 16 wide that cover them"""
    out, end = [], -1
    for x in sorted(cols):
        if x >= end:
            out.append(x)
            end = x + 16
    return out


def cut(rows, top=0):
    """rows of numbers -> [(x, y, 128 bytes)]: the fewest blocks in bands of 16 lines, each block where its band needs it. top: lines above the first
    row that a band may begin in"""
    h = len(rows)
    inked = [frozenset(x for x, v in enumerate(r) if v) for r in rows]
    best = {y: (0, None) for y in range(h, h + 16)}
    for y in range(h - 1, -1, -1):
        if not inked[y]:
            best[y] = best[y + 1]
            continue
        c = []
        for s in range(max(-top, y - 15), y + 1):
            cols = frozenset().union(*inked[y:min(h, s + 16)])
            runs = _runs(cols)
            c.append((len(runs) + best[s + 16][0], -s, runs))
        n, s, runs = min(c)
        best[y] = n, (y, -s, runs)
    out, y = [], 0
    while best[y][1]:
        y0, s, runs = best[y][1]
        for x0 in runs:
            b = bytearray(128)
            for y1 in range(y0, min(h, s + 16)):
                for x in range(16):
                    v = rows[y1][x0 + x] if x0 + x < len(rows[y1]) else 0
                    b[8 * (y1 - s) + x // 2] |= v << (0 if x & 1 else 4)
            out.append((x0, s, bytes(b)))
        y = s + 16
    return out


class Figures:
    """figures.json: a figure for each graphic, its blocks, and its colours for each of the game's sets"""

    def __init__(self, paint):
        with open(os.path.join(paint, 'figures.json')) as f:
            d = json.load(f)
        self.sets, self.variants, self.made = d['sets'], d.get('variants', {}), []
        self.of = {}                                  # (round, last enemy's load, address) -> figure
        self.blocks = {}
        for e in d['figures']:
            rows = [[int(c, 16) for c in r] for r in e['dots']]
            if len(rows) != e['h'] or any(len(r) != e['w'] for r in rows):
                raise ValueError('figures.json: %s is not %d x %d' % (e['id'], e['w'], e['h']))
            x, y = e['at']
            self.blocks[e['id']] = [(x + bx, y + by, b) for bx, by, b in cut(rows, y)]
            if len(self.blocks[e['id']]) > 60 or any(not (0 <= bx < 256 and 0 <= by < 256) for bx, by, _ in self.blocks[e['id']]):
                raise ValueError('figures.json: %s is too large' % e['id'])
            for g in e['graphics']:
                r, a = g.rstrip('*').split(':')
                self.of[int(r[1:]) - 1, bool(e['last_enemy_load']), int(a, 16)] = e

    def graphics(self, r, last):
        """{address: figure} of a load: the last enemy's keeps the street's pictures it does not replace"""
        out = {a: e for (q, l, a), e in self.of.items() if q == r and not l}
        if last:
            out.update({a: e for (q, l, a), e in self.of.items() if q == r and l})
        return out

    @staticmethod
    def _round(c, r):
        c = c.get(str(r + 1)) if isinstance(c, dict) else c
        return c and [(v // 100, v // 10 % 10, v % 10) if isinstance(v, int) else tuple(v) for v in c]

    def wanted(self, r, last, a):
        """The game's sets a graphic is drawn in, beside the usual one (games/shadow_warriors.md, the recording's census)"""
        if any(lo <= a < hi for lo, hi in NINJA):
            return (4,) if last else (1, 4)
        if (r, last, a) in self.of and last and a < CAR[0]:
            return (7,)
        if r == 1 and not last and CAR[0] <= a < CAR[1]:
            return 1, 2, 3, 4, 5
        return (2,) if r == 0 and not last and HEAVY[0] <= a < HEAVY[1] else ()

    def colours(self, name, r, s=None):
        """The 15 colours of a set, s: when the game draws in its set s"""
        base = self._round(self.sets[name], r)
        if not base:
            raise ValueError('figures.json: no colours for %s in round %d' % (name, r + 1))
        if s is None:
            return base
        own = self._round(self.variants.get(name, {}).get(str(s)), r)
        if own:
            return own
        if (name, s) not in self.made:
            self.made.append((name, s))
        if s == 4:                                    # hit: redder
            return [(min(7, (x + 7 + max(c)) // 2), y // 2, z // 2) if max(c) > 1 else c for c in base for x, y, z in (c,)]
        if s == 7:                                    # hit: lighter
            return [tuple((v + 7) // 2 for v in c) if max(c) > 1 else c for c in base]
        return base


# ---- the panel --------------------------------------------------------------------------------------------------------------

class Panel:
    """The panel's picture and the page of small pictures: letters for sprites, digits and icons for Layer 2, its colours"""

    def __init__(self, paint):
        from PIL import Image
        read = {}
        for n, size in (('panel', (256, 80)), ('fonts', (256, 48)), ('icons', (64, 8))):
            im = Image.open(os.path.join(paint, 'panel', n + '.png'))
            if im.mode != 'P' or im.size != size:
                raise ValueError('panel/%s.png: %s %s, a palette picture of %d x %d is wanted' % ((n, im.mode, im.size) + size))
            px = im.tobytes()
            read[n] = [px[y * size[0]:(y + 1) * size[0]] for y in range(size[1])]
            if n == 'panel':
                pal = im.getpalette()
        self.rows = rows = read['panel']
        n = max(max(r) for q in read.values() for r in q) + 1
        if n > 80 or any(0 in r for r in rows):
            raise ValueError('panel: numbers 1 to 79 are there, 0 is not in the panel')
        self.colours = [tuple((v * 7 + 127) // 255 for v in pal[3 * k:3 * k + 3]) for k in range(n)]
        self.colours[0] = 0, 0, 0
        page = bytearray(PAGE)

        def cell(q, x, y, ground):
            return [[q[y + j][x + i] or ground for i in range(8)] for j in range(8)]
        ground = rows[24][16]                         # not-address: the score's first digit
        self.letters, sets = {}, []
        for s in range(3):                            # letters: 4 bits a dot, their own colours; no dot is see-through: the game's letter is under it
            use = sorted({v for r in read['fonts'][16 * s:16 * s + 16] for v in r} - {0})
            if len(use) > 14:
                raise ValueError('panel/fonts.png: %d colours in a lettering, 14 at most' % len(use))
            sets.append([(0, 0, 0)] * 2 + [self.colours[v] for v in use])
            for k, ch in enumerate(CELLS):
                c = cell(read['fonts'], 8 * (k % 32), 16 * s + 8 * (k // 32), 0)
                c = [[2 + use.index(v) if v else 1 for v in r] for r in c]
                self.letters[s, ch] = [[sets[s][v] for v in r] for r in c]
                a = A_FONT + 32 * (64 * s + k)
                page[a:a + 32] = b''.join(bytes(r[i] << 4 | r[i + 1] for i in (0, 2, 4, 6)) for r in c)
        upright = lambda c: bytes(c[j][i] for i in range(8) for j in range(8))       # noqa: E731  Layer 2: a column after the other
        self.digits = [cell(read['fonts'], 8 * k, 0, ground) for k in range(10)]
        self.icons = [cell(read['icons'], 8 * k, 0, ground) for k in range(4)]
        for k, c in enumerate(self.digits + self.icons):
            page[A_DIGIT + 64 * k:A_DIGIT + 64 * k + 64] = upright(c)
        page[A_PAL:A_TPAL] = _colours(self.colours, 80)
        page[A_TPAL:A_MAP] = b''.join(_colours(c, 16) for c in sets)
        page[A_MAP:A_END] = bytes(CELLS.index(chr(c)) if chr(c) in CELLS else 0xFF for c in range(32, 128))
        self.first = [bytearray(r) for r in rows]     # as the first load shows it: energy and lives lit, as the game's own picture has them
        for row, icon in ((5, 0), (7, 2)):            # not-address
            for x in range(16, 48):
                for y in range(8):
                    self.first[8 * row + y][x] = self.icons[icon][y][x & 7]
        up = lambda y0, y1, x0, x1: bytes(self.first[y][x] for x in range(x0, x1) for y in range(y0, y1))     # noqa: E731
        self.pages = [up(0, 64, 0, 128), up(0, 64, 128, 256), up(64, 80, 0, 256).ljust(PAGE, b'\0'), bytes(page)]


class Pages:
    """The pictures behind the texts"""

    def __init__(self, paint):
        from PIL import Image
        self.rows, self.colours, page = [], [], bytearray(PAGE)
        for k, name in enumerate(PICTURES):
            im, size = Image.open(os.path.join(paint, 'pages', name + '.png')), (256, 112 if k else 192)
            if im.mode != 'P' or im.size != size:
                raise ValueError('pages/%s.png: %s %s, a palette picture of %d x %d is wanted' % ((name, im.mode, im.size) + size))
            px, pal = im.tobytes(), im.getpalette()
            n = max(px) + 1
            if n > COLOURS:
                raise ValueError('pages/%s.png uses palette number %d: 0 to %d are there' % (name, n - 1, COLOURS - 1))
            self.colours.append([tuple((v * 7 + 127) // 255 for v in pal[3 * i:3 * i + 3]) for i in range(n)])
            self.rows.append([px[256 * y:256 * y + 256] for y in range(size[1])])
            page[2 * COLOURS * k:2 * COLOURS * (k + 1)] = _colours(self.colours[k], COLOURS)
        self.page = bytes(page)

    def streams(self, k):
        rows, w = self.rows[k], 64 if k else 32
        return [bytes(r[x] for x in range(x0, x0 + w) for r in rows) for x0 in range(0, 256, w)]

    @staticmethod
    def there(paint):
        return os.path.isdir(os.path.join(paint, 'pages'))


# ---- the pack ---------------------------------------------------------------------------------------------------------------

class Round:
    """A round's patterns, tables and pages"""

    def __init__(self, paint, figs, r):
        self.r, self.figs, ids = r, figs, {}
        col, rows = street(street_file(paint, r))
        self.l2, self.rows = _colours(col, COLOURS), rows
        page = bytearray(PAGE)
        page[T_L2:T_L2 + 2 * COLOURS] = self.l2
        at, self.rowsets, self.entries, entry_at, map_at = T_DATA, [], [{}, {}], {}, {}

        def put(b):
            nonlocal at
            if at + len(b) > PAGE:
                raise ValueError('round %d: the tables do not fit' % (r + 1))
            page[at:at + len(b)] = b
            at += len(b)
            return T_BASE + at - len(b)
        for last in (False, True):
            use, sets = figs.graphics(r, last), []

            def row(name, s):
                own = figs.colours(name, r, s)
                for k, (c, _, _) in enumerate(sets):
                    if c == own:
                        return k
                sets.append((own, name, s))
                return len(sets) - 1
            for a, e in sorted(use.items()):
                offs = [row(e['set'], None)] * 8
                for s in figs.wanted(r, last, a):
                    offs[s] = row(e['set'], s)
                offs = bytes(k << 4 & 255 for k in offs)
                if offs not in map_at:
                    map_at[offs] = put(offs)
                key = e['id'], map_at[offs]
                if key not in entry_at:
                    b = bytearray((len(figs.blocks[e['id']]),)) + map_at[offs].to_bytes(2, 'little')
                    for x, y, p in figs.blocks[e['id']]:
                        b += struct.pack('<BBH', x, y, ids.setdefault(p, len(ids)))
                    entry_at[key] = put(b)
                self.entries[last][a] = entry_at[key], offs
            if len(sets) > 16:
                raise ValueError('round %d%s: %d sets of colours, 16 at most: %s' % (r + 1, ' with its last enemy' if last else '', len(sets), [x[1:] for x in sets]))
            page[T_SPR[last]:T_SPR[last] + 512] = b''.join(pair((0, 0, 0)) + _colours(c, 15) for c, _, _ in sets).ljust(512, b'\0')
            self.rowsets.append(sets)
            d, todo = bytearray(), sorted(use)
            while todo:
                run = [todo.pop(0)]
                while todo and todo[0] - run[-1] <= 32 and not (todo[0] - run[0]) & 3:       # not-address: a table's graphics are 4 bytes apart
                    run.append(todo.pop(0))
                lst = put(b''.join((self.entries[last][a][0] if a in use else 0).to_bytes(2, 'little') for a in range(run[0], run[-1] + 4, 4)))
                d += struct.pack('<3H', run[-1] + 4, run[0], lst)
            if len(d) + 2 > T_DIR[1] - T_DIR[0]:
                raise ValueError('round %d: too many tables of graphics' % (r + 1))
            page[T_DIR[last]:T_DIR[last] + len(d)] = d
        if len(ids) > PATTERNS:
            raise ValueError('round %d: %d patterns, %d at most' % (r + 1, len(ids), PATTERNS))
        self.patterns, self.tables, self.used = list(ids), bytes(page), at
        self.pages = []
        for p in range(PAGES):
            b = bytearray(PAGE)
            for x in range(COLUMNS):
                b[256 * x:256 * x + H] = bytes(rows[y][p * COLUMNS + x] for y in range(H))
            for k, q in enumerate(self.patterns[16 * p:16 * p + 16]):
                b[512 * k + H:512 * k + 256], b[512 * k + 256 + H:512 * k + 512] = q[:64], q[64:]
            self.pages.append(bytes(b) if p < OPEN else b''.join(bytes(b[256 * x:256 * x + H]) for x in range(COLUMNS)))


def _packed(pages, zx0):
    """{page: its stream}, four at a time: packing is most of a build's time"""
    from concurrent.futures import ThreadPoolExecutor
    todo = sorted(set(pages))
    with ThreadPoolExecutor(4) as pool:
        return dict(zip(todo, pool.map(zx0, todo)))


def entries(rd, zx0):
    """A Round, the Panel or the Pages -> {(kind, number): bytes}"""
    if isinstance(rd, Pages):
        parts = [rd.streams(k) for k in range(len(PICTURES))] + [[rd.page]]
        s = _packed([p for q in parts for p in q], zx0)
    else:
        s = _packed(rd.pages + ([rd.tables] if isinstance(rd, Round) else []), zx0)
    join = lambda pages: struct.pack('<%dH' % len(pages), *(len(s[p]) for p in pages)) + b''.join(s[p] for p in pages)
    if isinstance(rd, Panel):
        return {(KIND_PANEL, 0): join(rd.pages)}
    if isinstance(rd, Pages):
        return {(KIND_PICTURE, k): join(q) for k, q in enumerate(parts)}
    out = {(KIND_ROUND, rd.r): join([rd.tables])}
    for k in range(0, PAGES, PART):
        out[KIND_STREET, 16 * rd.r + k // PART] = join(rd.pages[k:k + PART])
    if max(map(len, out.values())) > MAX_ENTRY:
        raise ValueError('round %d: an entry of %d bytes, %d at most' % (rd.r + 1, max(map(len, out.values())), MAX_ENTRY))
    return out


def picture_pack(paint, only=None):
    """-> (the .nxb's bytes, what each entry is and is made from, the Rounds). only: rounds, for a test"""
    from . import nxb, nxc, nxcout
    nxc.ZX0_DIR = nxcout.zx0_dir()
    figs, e, made, rounds = Figures(paint), {}, [], {}
    for (kind, n), data in entries(Panel(paint), nxc.zx0).items():
        e[nxb.key(kind, n)] = data
        made.append({'key': nxb.key(kind, n), 'kind': kind, 'number': n, 'from': ['panel/panel.png', 'panel/fonts.png', 'panel/icons.png'], 'what': 'the panel, letters and digits'})
    for (kind, n), data in entries(Pages(paint), nxc.zx0).items() if Pages.there(paint) else ():
        e[nxb.key(kind, n)] = data
        made.append({'key': nxb.key(kind, n), 'kind': kind, 'number': n, 'from': ['pages/%s.png' % p for p in (PICTURES[n:n + 1] or PICTURES)],
                     'what': 'the picture behind a text: %s' % PICTURES[n] if n < len(PICTURES) else 'the colours of the pictures behind the texts'})
    for r in only if only is not None else range(ROUNDS):
        rounds[r] = rd = Round(paint, figs, r)
        src = 'streets/r%d.png' % (r + 1)
        for (kind, n), data in entries(rd, nxc.zx0).items():
            k = nxb.key(kind, n)
            e[k] = data
            made.append({'key': k, 'kind': kind, 'number': n, 'from': ['figures.json', src],
                         'what': 'round %d: colours and figures' % (r + 1) if kind == KIND_ROUND else 'round %d: street and patterns, part %d' % (r + 1, n % 16 + 1)})
    data, rows = nxb.build(SYSTEM, GAME_ID, FITS, CODEC, e, made)
    return data, rows, rounds


def reader_bank(hooks, path=None):
    """Bank 8 as every build of the set lists it: the reader's page (asm/shadow_warriors_pack.asm) with the way in at its end, the painted hooks' page"""
    from . import nxb
    y = {k: int(v, 16) for k, v in hooks['syms'].items()}
    page = nxb.reader_page(bytes.fromhex(hooks['pack']), y, PACK_BASE, (GAME_ID, FITS, CODEC), path)
    way = bytes.fromhex(hooks['way'])
    page[y['PACKRUN'] - PACK_BASE:y['PACKRUN'] - PACK_BASE + len(way)] = way
    code = bytes.fromhex(hooks['paint'])
    return bytes(page) + (bytes(y['p_sp']) + code).ljust(PAGE, b'\0')


def start_panel(y, screen, bank, on):
    """The start's own panel: its cells' colours go to the reader, which puts them back once the painted panel or the title is on show; on: black till then.
    -> bank 5, the reader's bank"""
    at, n, to = y['PANEL_ATTRS'] - 0x4000, y['PANEL_CELLS'], y['j_attrs'] - PACK_BASE         # not-address: bank 5's place
    bank = bank[:to] + bytes(screen[at:at + n]) + bank[to + n:]
    return bytes(screen[:at]) + bytes(n) + bytes(screen[at + n:]) if on else bytes(screen), bank
