"""Chase H.Q.: the paintings as pages of memory for "Painted scenery" (asm/chase_hq_painted.asm, games/chase_hq.md).

The paintings are not in the repository: $NEXCLASH_PAINTINGS names their folder.
    things.json          palette: colours, the first see-through; things: {name: [pictures, the largest first, each {w, h, dots: rows of two hexadecimal
                         digits a dot}]}; is: [{stage, side, type, thing, mirrored}], side 0 the right one
    offsets.json         {"stage side type": dots from the road's edge at full size}
    extra.json           dots: the hand with the light, the helicopter's shadow, the 41 letters (7 bytes each)
    arrest_faces.png     seven portraits of 32 x 40, six times as large: the five wanted ones, the partner, the officer in the suit
    player.png, player.json     the player's car: fifteen pictures of one size, five times as large; {name: [x, y, w, h]}
    icons.png, icons.json       the turbos that are left: three pictures of 16 x 14, 24 times as large
    ground.json          {stage: ground, road, kerb [light, dark], line}
    skies/s1.png ...     256 x 96, tunnel.png the same, all six times as large
    panel.png ...        the panel, 256 x 64, the portraits and the pages, six times as large

Everything lies in 8K pages from PG_TAB on; Layer 2 is one picture of 320 x 256 for the whole of the play (asm/chase_hq_painted.asm, "the road").
"""
import json
import math
import os
import random
import struct

PAGE = 8192
# pages of memory, as asm/chase_hq_shared.asm has them
PG_SET, PG_TAB, PG_SIZE, PG_LIST, PG_MAP, PG_SKY, PG_PAL, PG_PANEL, PG_LIGHT, PG_FACE, PG_GATE, PG_WIDE, PG_TILE = 22, 32, 33, 34, 36, 68, 38, 40, 39, 42, 48, 58, 83
PG_LATE, PG_TILES_END, BAR_W = 140, 150, 184            # not-address: the tiles that come last, the first page behind them; the bar's columns
PG_PIC, PG_ZIP, ZIPS, PICPAL = 150, 154, 6, 0x1800      # not-address: the game's pages, all of them packed, their colours' place in PG_PAL
SCREENS = ('options', 'title', 'monitor', 'ending', 'congratulations')
NTHING = 64                                             # not-address: numbers of things, 0 is none
PLAYER, GROUND0 = 'player', 0x80
STAGES, TUNNELS = 5, (1, 2, 4, 5)
# the things with numbers of their own (asm/chase_hq_shared.asm, N_...); the others follow by name
FIRST = (PLAYER, 'helicopter', 'arrow_here', 'burst', 'flame_1', 'flame_2', 'smoke', 'dust', 'sparkle', 'beacon', 'turbo', 'shadow', 'arrow', 'arm', 'bar', 'shard',
         'helicopter_shadow', 'letters', 'officers', 'suspect_1', 'suspect_2', 'suspect_3', 'suspect_4', 'suspect_5', 'scaffold', 'beam')
# those that are only ever seen in one size: {thing: the paintings that are its pictures}
ONCE = {'helicopter': ('helicopter_1', 'helicopter_2'), 'smoke': ('smoke_1', 'smoke_2', 'smoke_3', 'smoke_4'), 'burst': ('burst',), 'sparkle': ('sparkle',), 'beacon': ('beacon',)}
HELICOPTER = {2, 4}                                     # the stages with one
LAMP = 'lamp_tunnel'                                    # posts of type 1
GANTRIES, GANTRY_LEFT = (3, 5), 24                      # the stages with steel gantries over the road, posts of type 2; the left leg's place, as offsets.json has the right one's
# what lies on the road: {stage: {picture table in the game: thing}}; the cars are named by theirs: s1_6492
OBSTACLES = {1: {0x6D82: 'barrel_fire', 0x6DF2: 'barrier', 0x6A46: 'stone', 0x6A70: 'speck'}, 2: {0x760F: 'barrier'},
             3: {0x724F: 'barrel_fire', 0x72BF: 'barrier', 0x69F1: 'stone', 0x6A1B: 'speck'}, 4: {0x7215: 'barrier', 0x70D8: 'crate_side'}, 5: {0x7220: 'barrier'}}
# stones on the way across the fields: the smaller pictures of the rocks
STONES = {'stone': (14, 1), 'speck': (12, 3)}             # so wide at the most, and every so manieth dot of that
# drawn with the others' colours; the farthest that one of them may be off, in steps of the 512
LIKE = {'bush': (('tree',), 2), 'dust': (('burst',), 2), 'beacon': (('arrow_here', 'sparkle', 'bar'), 12)}
PLAYER_X, PLAYER_FEET = 98, 185                         # where the car stands: its left end, the row below its feet: the game's own is 51 dots wide, from 99
FULL = 79                                               # the row, counted from the bottom, at which a thing has its full size; fitted to the game's own sizes
LAMP_UP, LAMP_OUT = 4.7, 26                              # how high they stand, times their size; how far out
FULLS = {LAMP: 74, 'barrier': 49, 'building': 62, 'barrel_fire': 63, 'crate_front': 68, 'crate_side': 68, 'crate_yellow': 68, 'crate_yellow_side': 68, 'shrub': 68, 'sign_left': 69, 'sign_right': 69,
         'scaffold': 96, 'palm': 74, 'speed_sign': 74, 'cactus': 75, 'cars': 76}
TALLER = (45, 40, 32, 24, 16, 8)                        # a gantry's leg: the painted one, 121 dots, fits the game's at 70; so many more, up to 96
# rows of Layer 2's picture (320 x 256): the panel, the sky, the road's lines
R_PANEL, R_SKY, R_ROAD, SKYROWS = 0, 64, 160, 96


# the panel's letters and digits, by the game's ink: black, blue, red, magenta, green, cyan, yellow, white; bright
INKS = [(0, 0, 0), (36, 73, 219), (219, 36, 36), (219, 73, 182), (36, 182, 73), (36, 182, 219), (219, 182, 36), (182, 182, 182),
        (0, 0, 36), (73, 109, 255), (255, 73, 73), (255, 109, 219), (109, 255, 109), (109, 219, 255), (255, 219, 73), (255, 255, 255)]


def next_colour(rgb):
    return tuple((v * 7 + 127) // 255 for v in rgb)


def between(a, b):
    """The colour between two, the darker one's side"""
    return tuple((x + y) // 2 for x, y in zip(a, b))


def pair(c):
    """A colour of the Next, 0 to 7 each -> its two bytes; the one that is see-through becomes its neighbour"""
    r, g, b = c
    if r << 5 | g << 2 | b >> 1 == 0xE3:
        g = 1
    return bytes((r << 5 | g << 2 | b >> 1, b & 1))


def small(path, z):
    import numpy as np
    from PIL import Image
    return np.array(Image.open(path).convert('RGB'))[z // 2::z, z // 2::z]


# PG_TAB
T_BASE, T_BASEL, T_SCALE, T_SCALEL, T_RECD, T_CURVE, T_LINE, T_EDGE, T_RECL = 0, 0x580, 0xB00, 0x1080, 0x1700, 0x1800, 0x1C00, 0x1D00, 0x1E00     # not-address


# ---- the road's lines -------------------------------------------------------------------------------------------------------
# Every width has a row of its own, and all of them have the road's left end at one column: so both ends of a line stand right to the dot, and each of them,
# and every lane's line between them, only ever moves the way the road does (asm/chase_hq_road.asm). The tunnel's picture has fewer
WIDEST, W_FIRST = 296, 230                              # the first picture has the widths from W_FIRST on, PG_WIDE those below


def kerb_width(w):
    return max(1, round((w & ~1) / 22))


# Where the road is no wider than that, a band is a line high or less, and light and dark changing places there is a flicker: those rows have numbers of their
# own, FAR on, whose colours are the same in both bands (Art)
FAR, FAR_KERB = 5, 3


def far(k, o):
    """The row O, whose kerb is K dots wide"""
    return bytes(v + FAR for v in o) if k <= FAR_KERB else bytes(o)


def road_line(w):
    """320 numbers: 0 ground, 1 kerb, 2 road, 3 the line in the middle, 4 the two beside it; the road's first dot at LEFT_EDGE"""
    k, wide = kerb_width(w), max(1, round(w / 70))
    o = bytearray(320)
    for x in range(-k, w + k):
        o[(LEFT_EDGE + x) % 320] = 1
    for x in range(w):
        o[(LEFT_EDGE + x) % 320] = 2
    if w >= 16:
        for q in (1, 2, 3):                             # cut off, not rounded each for itself: an edge that goes on by a dot takes a line on by one or none
            a = (2 * q * w - 4 * wide + 4) // 8
            for x in range(a, a + wide):
                o[(LEFT_EDGE + x) % 320] = 3 if q == 2 else 4
    return far(k, o)


# the edges' lines: the column right of the edge. The Copper shows it at a dot e of the screen with a scroll of R_EDGE - e (L_EDGE - e), which has no
# high bit for every e in view (asm/chase_hq_road.asm)
RIGHT_EDGE, LEFT_EDGE = 300, 287


def edge_line(k, right):
    """The road's right (left) edge alone, its kerb k dots wide: road for 90 dots, ground elsewhere"""
    o, e = bytearray(320), RIGHT_EDGE if right else LEFT_EDGE
    for x in range(90):
        o[(e - 1 - x if right else e + x) % 320] = 2
    for x in range(k):
        o[(e + x if right else e - 1 - x) % 320] = 1
    return far(k, o)


def edges(first, last):
    """The kerbs of the widths FIRST to LAST: a left and a right row each"""
    return [edge_line(k, r) for k in range(kerb_width(first), kerb_width(last) + 1) for r in (0, 1)]


def set_rows():
    """The first picture's 96 rows from R_ROAD on. The last one of each picture is ground alone"""
    rows = [road_line(w) for w in range(W_FIRST, WIDEST + 1)] + edges(W_FIRST, WIDEST)
    return rows + [bytes(320)] * (256 - R_ROAD - len(rows))


def wide_rows():
    """PG_WIDE's 256"""
    rows = [bytes(320)] + [road_line(w) for w in range(1, W_FIRST)] + edges(1, W_FIRST - 1)
    if len(rows) > 255:
        raise ValueError('%d lines of road' % len(rows))
    return rows + [bytes(320)] * (256 - len(rows))


def gate_widths():
    """The widths in the tunnel's picture"""
    return list(range(2, 41, 2)) + list(range(43, WIDEST + 1, 3))


def road_rows():
    """The tunnel's picture's 96 rows from R_ROAD on"""
    rows = [road_line(v) for v in gate_widths()]
    return rows[:95] + [bytes(320)] * (96 - len(rows[:95]))


def table_page():
    """PG_TAB, asm/chase_hq_shared.asm: everything in fractions. The numbers are ours: a smooth curve through the game's own heights of the rows (at most 0.85
    dots off, its rows are whole numbers) and the tangent that its bends follow"""
    b = bytearray(PAGE)
    u = lambda z: 1 / (z + 5.6) - 1 / 5.6
    high = lambda z: 96 + 911.54024 * u(z) + 3282.0652 * u(z) ** 2 + 8022.3836 * u(z) ** 3
    for f in range(64):
        h = [96.] + [high(i - f / 64) for i in range(1, 22)]
        for i, v in enumerate(h):
            n = round(v * 256)
            b[T_BASE + 22 * f + i], b[T_BASEL + 22 * f + i] = n >> 8, n & 255
        for i in range(21):
            n = round((1 - h[i + 1] / h[i]) * 65536)
            b[T_SCALE + 22 * f + i], b[T_SCALEL + 22 * f + i] = n >> 8, n & 255
    turn = [max(-500 * 16, min(700 * 16, round(16 * (128 + 128 * math.tan((i - 256) * math.pi / 512))) if i else -500 * 16)) for i in range(512)]
    struct.pack_into('<512h', b, T_CURVE, *turn)
    rec = [min(65535, round(2 ** 31 / (0x8000 + 256 * n))) for n in range(129)]
    for n in range(128):
        b[T_RECL + n], b[T_RECL + 128 + n], b[T_RECD + n] = rec[n] & 255, rec[n] >> 8, (rec[n] - rec[n + 1] + 1) // 2
    gate = gate_widths()[:95]
    for h in range(256):                                # half a width
        w = min(2 * h, WIDEST)
        b[T_LINE + h] = R_ROAD + min(range(len(gate)), key=lambda i: (abs(gate[i] - w), i))
        b[T_EDGE + h] = (R_ROAD + WIDEST + 1 - W_FIRST + 2 * (kerb_width(w) - kerb_width(W_FIRST)) if w >= W_FIRST else W_FIRST + 2 * (kerb_width(w) - 1))
    return bytes(b)


# ---- the tunnel's mouth -------------------------------------------------------------------------------------------------------
# A second picture for Layer 2 has it, and the road's rows as in the first one: a line of the mouth is the rock's left half, the road, the rock's right half.
# A row: up to column GATE_L the left half, then the opening, 143 columns, black or the beam above it, then the right half; the next row's left half follows
# without an end. Neither half needs its scroll's high bit wherever it stands in view.
GATE_L, GATE_WIDE = 216, 143
GATES = ((30, 30, 66, 22, 1), (111, 15, 33, 11, 2), (149, 5, 11, 5, 4))      # the opening's first row, rows of rock above it, rows below before they begin again, so many further up; how much smaller
GATE_OPEN, GATE_TOP = (88, 168), 30                     # in the painting


def gate_rows(p):
    """The painting (96 x 256 numbers, 0 black) -> 160 rows of 320"""
    import numpy as np
    out = np.zeros((160, 320), np.uint8)
    for at, above, below, _, z in GATES:
        rows = slice(GATE_TOP - above * z + z // 2, None, z)
        q, beam = p[rows, z // 2::z][:above + below], p[rows, 119][:above + below]      # the beam: the arch beside its keystone
        h, w = q.shape
        n = (GATE_OPEN[0] - 14) // z                    # the rock on either side, without the pillar
        fill = np.concatenate([q[:, :n], q[:, w - n:]], 1)
        line = np.stack([fill[:, x % fill.shape[1]] for x in range(320)], 1)
        opening = (np.arange(GATE_L, GATE_L + GATE_WIDE)) % 320
        top = max(0, above - 16 // z)                   # above the arch it is rock all over
        line[top:, opening] = beam[top:, None]
        for x in range(0, GATE_WIDE, 24 // z):          # its joints
            c = line[top:above, opening[x]]
            line[top:above, opening[x]] = np.where(c > 0, c.max(initial=0), 0)
        side = (GATE_OPEN[0] + 28) // z                 # either half with its corner of the arch
        for x in range(side):
            line[:, (GATE_L - GATE_OPEN[0] // z + x) % 320] = q[:, x]
            line[:, (GATE_L + GATE_WIDE + GATE_OPEN[0] // z - 1 - x) % 320] = q[:, w - 1 - x]
        out[at - above:at + below] = line
    return out


# ---- what is drawn here ---------------------------------------------------------------------------------------------------------
BLACK, WHITE = (0, 0, 0), (255, 255, 255)


def shadow_shape(turned):
    """What a car in the air leaves on the road: 52 x 12, straight on or turned"""
    out = []
    for y in range(12):
        in_, wide = max(0, 4 - y // 2) + (y == 11), 0
        a, b = (in_, 51 - in_) if not turned else (min(8, max(0, 2 - y) + y * 2 // 3), 39 + min(12, y * 5 // 4))
        out.append([BLACK if a <= x <= b else None for x in range(52)])
    return out


def bar_shape(lit):
    """The damage: 21 steps of 3 rows from below, so many of them lit; 10 x 67"""
    steps = [(109, 255, 109)] * 6 + [(255, 219, 0)] * 6 + [(255, 146, 0)] * 5 + [(219, 0, 0)] * 4
    out = [[None] + [BLACK] * 8 + [None]]
    for y in range(65):
        k = (64 - y - 2) // 3                           # the step, from below
        if y >= 63 or (64 - y - 2) % 3 == 2:
            row = [BLACK] * 8
        elif k < lit:
            row = [WHITE] + [steps[k]] * 7 if (64 - y - 2) % 3 == 1 else [steps[k]] * 8
        else:
            row = [(36, 36, 73)] * 8
        out.append([BLACK] + row + [BLACK])
    return out + [[None] + [BLACK] * 8 + [None]]


SHARDS = (('..kkk...', '.kwggk..', 'kwggddk.', '.kgddk..', '..kkk...', '........'), ('...kk...', '..kwgk..', '..kgdk..', '.kgddk..', '.kddk...', '..kk....'),
          ('.kkkkk..', 'kwwggdk.', '.kgdddk.', '..kkkk..', '........', '........'), ('.kk.....', 'kwgk....', 'kgdgkk..', '.kddggk.', '..kkddk.', '....kk..'))
SHARD = {'k': BLACK, 'w': WHITE, 'g': (146, 146, 182), 'd': (73, 109, 146), '.': None}


def letter_shape(bits, tall):
    """8 x 7 dots -> 16 x 16 with an outline: the letter's rows from the second on; tall: each twice"""
    g = [[bits[y] >> (7 - x) & 1 for x in range(8)] for y in range(7)]
    if tall:
        g = [r for r in g for _ in (0, 1)]
        shade = [(255, 255, 182)] * 3 + [(255, 219, 0)] * 4 + [(255, 146, 0)] * 4 + [(219, 0, 0)] * 3
    else:
        shade = [WHITE] * 3 + [(182, 255, 255)] * 2 + [(146, 219, 255)] * 2
    h = len(g)
    on = lambda x, y: 0 <= y < h and 0 <= x < 8 and g[y][x]
    out = []
    for y in range(-1, 15):
        out.append([shade[y] if on(x, y) else BLACK if any(on(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)) else None for x in range(-1, 15)])
    return out


def lamp_shape(size, height):
    """A lamp in the tunnel, so high above the road: a glow with rays"""
    glow = [WHITE, (255, 255, 146), (255, 219, 0), (255, 146, 0), (146, 73, 36)]
    out, m = [], (size - 1) / 2
    for y in range(size):
        row = []
        for x in range(size):
            u, v = abs(x - m), abs(y - m)
            d = min((u * u + v * v) ** .5 / (size * .40), (min(u, v) * 3.2 + max(u, v)) / (size * .5))
            row.append(glow[int(d * 5)] if d < 1 else None)
        out.append(row)
    return out + [[None] * size] * (height - size)


# ---- things ------------------------------------------------------------------------------------------------------------------
def fewer(pictures, n=15):
    """Pictures (rows of colours) with n colours at the most: the two that are nearest to each other become one, the more frequent one"""
    count = {}
    for p in pictures:
        for r in p:
            for c in r:
                count[c] = count.get(c, 0) + 1
    to = {}
    while len(count) > n:
        far = lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b)) * min(count[a], count[b]) ** .5
        a, b = min(((a, b) for a in count for b in count if a < b), key=lambda q: (far(*q), q))
        if count[a] > count[b]:
            a, b = b, a
        count[b] += count.pop(a)
        to[a] = b

    def last(c):
        while c in to:
            c = to[c]
        return c
    return [[[last(c) for c in r] for r in p] for p in pictures]


def taller(leg, n):
    """a gantry's largest leg N dots taller, for the row that passes by: its lattice goes on every 16 dots, and the girder is above the picture there, as in the game"""
    import numpy as np
    return np.concatenate([leg[:1], leg[[1 + (y - n) % 16 for y in range(n)]], leg[1:]])


class Things:
    """Every picture in tiles of 16 x 16, four bits a dot"""

    def __init__(self, folder):
        import numpy as np
        with open(os.path.join(folder, 'things.json')) as f:
            j = json.load(f)
        self.colours = [(0, 0, 0)] + [next_colour(c) for c in j['palette'][1:]]
        pics = {n: [np.array([list(bytes.fromhex(r)) for r in p['dots']], np.uint8) for p in l] for n, l in j['things'].items()}
        self.where = {(x['stage'], x['side'], x['type']): (x['thing'], x['mirrored']) for x in j['is']}
        self.where.update({(s, side, 1): (LAMP, False) for s in TUNNELS for side in (0, 1)})
        self.where.update({(s, 1, 2): ('scaffold', False) for s in GANTRIES})
        pics['scaffold'] = [taller(pics['scaffold'][0], n) for n in TALLER] + pics['scaffold']
        pics['beam'] = [self.beam(p, pics['scaffold'][0]) for p in pics['scaffold']]
        for n, l in ONCE.items():
            q = [pics[k][0] for k in l]
            for k in l:
                del pics[k]
            pics[n] = q
        with open(os.path.join(folder, 'extra.json')) as f:
            extra = json.load(f)
        pics['arrow'] = [pics['arrow_here'][0][-20:]]
        drawn = {'shadow': [shadow_shape(t) for t in (0, 1)], 'bar': [bar_shape(n) for n in range(22)], 'shard': [[[SHARD[c] for c in r] for r in p] for p in SHARDS],
                 'letters': [letter_shape(bytes.fromhex(l), t) for t in (0, 1) for l in extra['letters']], 'arm': [[[None if c == '.' else BLACK if c == 'o' else (255, 182, 109) if y < 4 else (182, 109, 36) for c in r] for y, r in enumerate(p)] for p in extra['arm']],
                 'helicopter_shadow': [[[BLACK if c == '#' else None for c in r] for r in p] for p in extra['helicopter_shadow']],
                 LAMP: [lamp_shape(n, round(n * LAMP_UP)) for n in range(15, 2, -2)]}
        faces = small(os.path.join(folder, 'arrest_faces.png'), 6)
        face = lambda i: [[next_colour(c) for c in r] for r in faces[:, 32 * i:32 * i + 32].tolist()]
        drawn.update({'suspect_%d' % (i + 1): fewer([face(i)]) for i in range(5)})
        drawn['officers'] = fewer([face(5), face(6)])
        for n, l in drawn.items():
            pics[n] = [self.numbers(p, n[:7] not in ('suspect', 'officer')) for p in l]
        used = {n: set() for n in pics}
        for (s, _, _), (n, _) in self.where.items():
            used[n].add(s)
        for n in pics:
            if n[0] == 's' and n[1].isdigit() and n[2] == '_':
                used[n] = {int(n[1])}
        grey = sorted(set(np.unique(np.concatenate([p.ravel() for p in pics['smoke']])).tolist()) - {0})     # in the smoke's colours: no set of their own
        near = np.array([0] + [min(grey, key=lambda g: sum((a - b) ** 2 for a, b in zip(self.colours[g], c))) for c in self.colours[1:]], np.uint8)
        for n, (wide, every) in STONES.items():
            pics[n], used[n] = [near[p[::every, ::every]] for p in pics['rocks'] if p.shape[1] <= wide], set()
        for s, l in OBSTACLES.items():
            for n in l.values():
                used[n].add(s)
        used['helicopter'] = used['helicopter_shadow'] = HELICOPTER
        used['beam'] = set(GANTRIES)
        for s in range(1, STAGES + 1):
            used['suspect_%d' % s] = {s}
        for n in [n for n in pics if not used[n] and n not in FIRST and n not in STONES]:
            del pics[n]                                 # painted, but nowhere in the game
        for n in pics:
            used[n] = used[n] or set(range(1, STAGES + 1))
        # the player's car: pictures of its own colours, one size each
        for thing, file, z in ((PLAYER, 'player', 5), ('turbo', 'icons', 24)):
            with open(os.path.join(folder, file + '.json')) as f:
                boxes = json.load(f)
            sheet = small(os.path.join(folder, file + '.png'), z)
            empty, number = (96, 150, 110), {}
            for name, (x, y, w, h) in boxes.items():
                a = np.zeros((h, w), np.uint8)
                for v, row in enumerate(sheet[y:y + h, x:x + w].tolist()):
                    for u, c in enumerate(row):
                        if tuple(c) != empty:
                            c = next_colour(c)
                            if c not in number:
                                number[c] = len(self.colours)
                                self.colours.append(c)
                            a[v, u] = number[c]
                pics.setdefault(thing, []).append(a)     # the car: pitch 0 to 2 times five, the wheel 0 to 4
            used[thing] = set(range(1, STAGES + 1))
        self.names = list(FIRST) + sorted(set(pics) - set(FIRST))
        if len(self.names) >= NTHING:
            raise ValueError('%d things, %d at most' % (len(self.names), NTHING - 1))
        self.number = {n: i + 1 for i, n in enumerate(self.names)}
        self.pics, self.used = pics, used
        self._palettes()
        self._tiles()

    def beam(self, leg, big):
        """16 dots of the girder on a gantry's legs, as high as the leg LEG and empty below: the leg's own steel, lying, three quarters as thick. BIG: the largest leg"""
        import numpy as np
        h, w = leg.shape
        t = max(3, round(w * 3 / 4))
        by = sorted(set(np.unique(big).tolist()) - {0}, key=lambda c: sum(self.colours[c]))
        at = lambda *rgb: min(by, key=lambda c: sum((a - b) ** 2 for a, b in zip(self.colours[c], next_colour(rgb))))      # noqa: E731
        black, dark, brown, orange, yellow, light = by[0], at(73, 36, 36), at(182, 73, 0), at(255, 146, 0), at(255, 219, 0), at(255, 255, 109)
        rail = [yellow] if t < 7 else [yellow, orange] if t < 16 else [light, yellow, orange] if t < 21 else [light, yellow, orange, brown]
        a = np.zeros((h, 16), np.uint8)
        a[0] = a[t - 1] = black
        a[1:1 + len(rail)] = np.array(rail)[:, None]
        if t > 5:
            a[t - 1 - len(rail):t - 1] = np.array(rail)[:, None]
        lo, hi = 1 + len(rail), t - 1 - len(rail)       # between the rails: rows LO to HI - 1
        if hi - lo > 1:
            a[lo] = a[hi - 1] = black
        step = 16 if t > 11 else 8
        for x0 in range(0, 16, step):
            for y in range(lo, hi):                     # the braces, crosswise, and the post between them
                u = (y - lo + .5) / (hi - lo) * (step - 3)
                for x in (int(u), step - 4 - int(u)):
                    x += x0 + 3
                    a[y, x] = orange if x - x0 - 3 == int(u) else yellow
                    if t > 13 and a[y, min(x + 1, 15)] == 0:
                        a[y, min(x + 1, 15)] = black
            if t > 5:
                a[lo:hi, x0:x0 + 3] = (yellow, orange, black) if t > 9 else (orange, black, 0)
                if t > 19:
                    a[lo:hi, x0:x0 + 3] = (light, orange, dark)
        return a

    def numbers(self, rows, raw):
        """Rows of colours, None see-through -> their numbers; raw: 0 to 255 each"""
        import numpy as np
        a = np.zeros((len(rows), len(rows[0])), np.uint8)
        for y, r in enumerate(rows):
            for x, c in enumerate(r):
                if c is None:
                    continue
                c = next_colour(c) if raw else c
                if c not in self.colours[1:]:
                    self.colours.append(c)
                a[y, x] = self.colours.index(c, 1)
        return a

    def _palettes(self):
        """Things share a set of 15 colours where their colours fit together, 16 sets at most in a stage"""
        import numpy as np
        own = {n: frozenset(np.unique(np.concatenate([p.ravel() for p in self.pics[n]])).tolist()) - {0} for n in self.names}
        col = {n: frozenset(self.colours[c] for c in v) for n, v in own.items()}
        for n, (hosts, most_off) in LIKE.items():       # none of them looks different for it
            into = sorted(c for h in hosts for c in own[h])
            to = np.arange(256)
            for c in own[n]:
                far, best = min((sum((a - b) ** 2 for a, b in zip(self.colours[c], self.colours[h])), h) for h in into)
                if far > most_off:
                    raise ValueError('%s: the colour %s is not among those of %s' % (n, self.colours[c], hosts))
                to[c] = best
            self.pics[n] = [np.where(p > 0, to[p], 0).astype(np.uint8) for p in self.pics[n]]
            own[n] = frozenset(to[c] for c in own[n])
            col[n] = frozenset(self.colours[c] for c in own[n])
        if max(map(len, col.values())) > 15:
            raise ValueError('a thing has more than 15 colours')
        def pack(order):
            sets = []                                   # [colours, things, stages]
            for n in order:
                fit = [s for s in sets if len(s[0] | col[n]) <= 15 and (s[2] == self.used[n] or col[n] <= s[0] or self.used[n] <= s[2])]
                if fit:
                    s = min(fit, key=lambda s: (len(s[0] | col[n]) - len(s[0]), len(s[2])))
                    s[0] |= col[n]
                    s[1].append(n)
                    s[2] |= self.used[n]
                else:
                    sets.append([set(col[n]), [n], set(self.used[n])])
            return sets
        most = lambda sets: (max(sum(st in s[2] for s in sets) for st in range(1, STAGES + 1)), len(sets))
        order = sorted(self.names, key=lambda n: (-len(self.used[n]), -len(col[n]), n))
        sets, chance = pack(order), random.Random(1989)
        for _ in range(20000):                          # the order decides how well they fit: the first of many that does
            if most(sets)[0] <= 16:
                break
            shift = {n: chance.random() * 8 for n in order}
            sets = min(sets, pack(sorted(order, key=lambda n: (shift[n] - len(col[n]), n))), key=most)
        self.sets = [(sorted(s[0]), s[1]) for s in sets]
        self.of = {n: i for i, s in enumerate(self.sets) for n in s[1]}
        self.places = {}                                # (stage, thing): which of the 16 sets
        self.stage_sets = {}
        for st in range(1, STAGES + 1):
            need = sorted({self.of[n] for n in self.names if st in self.used[n]})
            if len(need) > 16:
                raise ValueError('stage %d needs %d sets of colours' % (st, len(need)))
            self.stage_sets[st] = need
            for n in self.names:
                if st in self.used[n]:
                    self.places[st, n] = need.index(self.of[n])

    def _tiles(self):
        import numpy as np
        self.tiles, seen, self.lists = [None], {}, {}   # tile 0 is empty
        for n in self.names:
            at = np.zeros(256, np.uint8)
            for c in range(1, len(self.colours)):
                if self.colours[c] in self.sets[self.of[n]][0]:
                    at[c] = 1 + self.sets[self.of[n]][0].index(self.colours[c])
            out = []
            for p in self.pics[n]:
                q = np.where(p > 0, at[p], 0).astype(np.uint8)
                h, w = q.shape
                r, c = (h + 15) >> 4, (w + 15) >> 4
                big = np.zeros((16 * r, 16 * c), np.uint8)
                big[16 * r - h:, :w] = q                # the feet on the lowest row
                ids = []
                for j in range(r - 1, -1, -1):          # from the feet up
                    for i in range(c):
                        t = big[16 * j:16 * j + 16, 16 * i:16 * i + 16]
                        b = bytes((t[:, ::2] << 4 | t[:, 1::2]).astype(np.uint8).ravel())
                        if not t.any():
                            ids.append(0)
                            continue
                        if b not in seen or n == 'letters':     # their numbers follow each other
                            seen[b] = len(self.tiles)
                            self.tiles.append(b)
                        ids.append(seen[b])
                out.append((w, h, ids))
            self.lists[n] = out

    def tile_pages(self):
        b = bytes(128) + b''.join(self.tiles[1:])
        return [b[i:i + PAGE].ljust(PAGE, b'\0') for i in range(0, len(b), PAGE)]


# PG_SIZE: the things' directory, types and offsets, sets of colours, cars, sizes
S_DIR, S_TYPE, S_PLACE, S_CARS, S_ROOF, S_FONT, S_REC, S_INV = 0, 512, 832, 1152, 1312, 1372, 1376, 0x1900       # not-address
TYPES = 16


def roof(p, mirrored):
    """The light on a picture of the player's car: right of the roof's middle, its lowest row the roof's first"""
    if mirrored:
        p = p[:, ::-1]
    for y in range(p.shape[0]):
        x = p[y].nonzero()[0]
        if len(x) >= 12:
            return (int(x[0]) + int(x[-1]) + 1) // 2 + 1, p.shape[0] - y - 2
    raise ValueError('a car without a roof')


def size_page(th, offsets):
    """PG_SIZE and the two pages of PG_LIST.
    S_DIR    8 bytes a thing: its sizes, its ladder (97 bytes: for each height of the row it stands on, which size), OWN: for each size the row it is right for,
             48 times that and rounded, 3 bytes, before them how wide it is, 256ths of the former, 16ths of a dot; the last size; how much of the way there it is moved, 256ths, 255 is all (tie, asm/chase_hq_things.asm);
             the player's car has its place there: its left end, the row below its feet + 32
    S_TYPE   5 stages x 2 sides x 16 types: thing + 128 mirrored; S_OFFS behind it: how far from the road's edge
    S_PLACE  5 stages x 64 things: the set of colours * 16
    S_CARS   5 stages x 8: the game's table of a car's pictures (a word), the thing, 0
    S_ROOF   for each picture of the player's car, then for each mirrored: where the light on the roof has its left end and the row below its feet, from
             the car's left end and up from the row below its feet
    S_FONT   the first letter's number as a tile: they follow each other
    S_REC    4 bytes a size: width, height, its list of tiles"""
    size, lists, ladders, keys, own = bytearray(PAGE), bytearray(), {}, {}, {}
    at = S_REC
    for n in th.names:
        l = th.lists[n]
        rec = at
        if n == 'letters':
            l = [(16, 16, [i for _, _, ids in l for i in ids])]
            font = l[0][2][0]
            if l[0][2] != list(range(font, font + len(l[0][2]))):
                raise ValueError('the letters are not one after the other')
        for w, h, ids in l:
            size[at:at + 4] = struct.pack('<BBH', w, h, 0xA000 + len(lists))
            lists += b''.join(struct.pack('<H', i) for i in ids)
            at += 4
        hs, full = key = tuple(h for _, h, _ in l), FULLS.get('cars' if n[0] == 's' and n[2:3] == '_' else n, FULL)
        keys[n] = key
        if key not in ladders:
            ladders[key] = bytes(min(range(len(hs)), key=lambda i: (abs(hs[i] * full - min(b, full) * hs[0]), i)) for b in range(97))
            own[key] = b''.join(struct.pack('<HB', round(48 * h * full / hs[0]), round(h * full / hs[0])) for h in hs)
        size[8 * th.number[n]:8 * th.number[n] + 4] = struct.pack('<HH', 0x8000 + rec, 0)
    if at > S_INV:
        raise ValueError('%d bytes of sizes' % at)
    size[S_INV:S_INV + 256] = bytes(round(2 ** 18 / (16 * n + 520)) & 255 for n in range(256))
    for i in range(30):
        size[S_ROOF + 2 * i:S_ROOF + 2 * i + 2] = bytes(roof(th.pics[PLAYER][i % 15], i > 14))
    struct.pack_into('<H', size, S_FONT, font)
    place = {}
    for key, b in ladders.items():
        place[key] = 0xA000 + len(lists)
        lists += b
    stands = {n for n, _ in th.where.values()} | {n for l in OBSTACLES.values() for n in l.values()} | {n for n in th.names if n[0] == 's' and n[2:3] == '_'}
    put = {}
    for n in sorted(stands & set(th.names)):
        w, h, full = th.lists[n][0][0], keys[n][0][0], keys[n][1]
        key = own[keys[n]], round(256 * w / (3 * full))
        if key not in put:
            put[key] = 0xA001 + len(lists)
            lists += bytes((min(255, key[1]),)) + key[0]
        size[8 * th.number[n] + 4:8 * th.number[n] + 8] = struct.pack('<HBB', put[key], len(keys[n][0]) - 1, min(255, round(256 * max(h / full, w / 236))))
    size[8 * th.number[PLAYER] + 4:8 * th.number[PLAYER] + 6] = bytes((PLAYER_X, PLAYER_FEET + 32))
    if len(lists) > 2 * PAGE:
        raise ValueError('%d bytes of lists' % len(lists))
    for n in th.names:
        struct.pack_into('<H', size, 8 * th.number[n] + 2, place[keys[n]])
    lists = bytes(lists).ljust(2 * PAGE, b'\0')
    off = bytearray(160)
    for (s, side, t), (n, mirrored) in th.where.items():
        i = 32 * (s - 1) + 16 * side + t
        size[S_TYPE + i] = th.number[n] | (128 if mirrored else 0)
        off[i] = offsets.get('%d %d %d' % (s, side, t), LAMP_OUT if n == LAMP else GANTRY_LEFT if (side, t) == (1, 2) else 0) & 255
    for s in range(1, STAGES + 1):
        for i, n in enumerate(sorted(n for n in th.names if n.startswith('s%d_' % s))):
            struct.pack_into('<HB', size, S_CARS + 32 * (s - 1) + 4 * i, int(n[3:], 16), th.number[n])
        for k, (at, n) in enumerate(OBSTACLES[s].items(), i + 1):
            struct.pack_into('<HB', size, S_CARS + 32 * (s - 1) + 4 * k, at, th.number[n])
        if k > 7:
            raise ValueError('stage %d: more than 8 tables of pictures' % s)
    for (s, n), p in th.places.items():
        size[S_PLACE + 64 * (s - 1) + th.number[n]] = p << 4
    return bytes(size), lists[:PAGE], lists[PAGE:], bytes(off)


# ---- colours, sky, panel -----------------------------------------------------------------------------------------------------
class Art:
    def __init__(self, folder):
        import numpy as np
        self.np, self.folder = np, folder
        f = lambda *n: os.path.join(folder, *n)
        self.things = Things(folder)
        with open(f('offsets.json')) as g:
            self.offsets = json.load(g)
        with open(f('ground.json')) as g:
            ground = json.load(g)
        panel = small(f('panel.png'), 6)
        # Layer 2's numbers: 0 to 63 the stage's sky, 64 to 127 the panel, its letters and the portraits, 128 on the road, a set of 16 for each look
        self.fixed = {(0, 0, 0): 64}

        def number(c, table, first, last):
            c = next_colour(c)
            if c not in table:
                table[c] = first + len(table)
                if table[c] > last:
                    raise ValueError('more than %d colours' % (last - first + 1))
            return table[c]
        look = lambda a, table, first, last: np.array([[number(c, table, first, last) for c in r] for r in a.tolist()], np.uint8)
        # 112 on: the letters' colours, by the game's own ink, + 8 bright
        self.inks = [next_colour(c) for c in INKS]
        self.panel = look(panel, self.fixed, 64, 111)
        self.faces = look(small(f('faces.png'), 6), self.fixed, 64, 111)
        self.lights = [look(small(f('siren_%s.png' % n), 6), self.fixed, 64, 111) for n in ('red_off', 'red_on', 'blue_off', 'blue_on')]
        rock = {(0, 0, 0): 0}
        self.gate = look(small(f('skies', 'tunnel.png'), 6), rock, 0, 15)
        rock_colours = list(rock)
        self.skies, self.palettes = [], []
        for s in range(1, STAGES + 1):
            own = {(0, 0, 0): 0}
            sky = look(small(f('skies', 's%d.png' % s), 6), own, 0, 63)
            self.skies.append(sky)
            p = [(0, 0, 0)] * 256
            for t in (own, self.fixed):
                for c, i in t.items():
                    p[i] = c
            p[112:128] = self.inks
            g = {k: next_colour(v) if k == 'line' else [next_colour(c) for c in v] for k, v in ground[str(s)].items() if k in ('ground', 'road', 'kerb', 'line')}
            for band in (0, 1):                         # 0x80 four lanes, 0xA0 in the tunnel, 0xC0 without lanes, 0xE0 two lanes
                road, soil, kerb, line = g['road'][band], g['ground'][band], g['kerb'][band], g['line'] if band else g['road'][band]
                for at, c in ((0x80, (soil, kerb, road, line, line)), (0xA0, ((0, 0, 0), kerb, road, road, road)), (0xC0, (soil, kerb, road, road, road)),
                              (0xE0, (soil, kerb, road, line, road))):
                    p[at + 16 * band:at + 16 * band + 5] = c
                    soil, road, kerb = (between(*g[k]) for k in ('ground', 'road', 'kerb'))         # far away: the same in both
                    line = between(g['line'], road)
                    p[at + 16 * band + FAR:at + 16 * band + FAR + 5] = ((0, 0, 0) if at == 0xA0 else soil, kerb, road, line if at in (0x80, 0xE0) else road, line if at == 0x80 else road)
            if s in TUNNELS:                            # the rock's numbers are 0 to 15, and the tunnel's look adds 32 or 48
                if max(own.values()) > 31:
                    raise ValueError('stage %d: the sky leaves no room for the rock' % s)
                for i, c in enumerate(rock_colours):
                    p[32 + i] = p[48 + i] = c
            self.palettes.append(b''.join(pair(c) for c in p))
        self.text = {}
        self.screens = [self.screen(n) for n in SCREENS]
        self.sprite_palettes = [b''.join(pair((0, 0, 0)) + b''.join(pair(c) for c in self.things.sets[i][0]).ljust(30, b'\0') for i in need).ljust(512, b'\0')
                                for need in (self.things.stage_sets[s] for s in range(1, STAGES + 1))]

    def set_pages(self):
        """The ten pages of the picture: the panel and the road's lines; the sky's place is filled when a stage begins"""
        np = self.np
        a = np.zeros((256, 320), np.uint8)
        a[:] = 64
        a[R_PANEL:R_PANEL + 64, 32:288] = self.panel
        for i, r in enumerate(set_rows()):
            a[R_ROAD + i] = np.frombuffer(r, np.uint8) + GROUND0
        b = a.T.tobytes()                                # column by column
        return [b[i:i + PAGE] for i in range(0, len(b), PAGE)]

    def gate_pages(self):
        np = self.np
        a = np.zeros((256, 320), np.uint8)
        a[:160] = gate_rows(self.gate)
        for i, r in enumerate(road_rows()):
            a[R_ROAD + i] = np.frombuffer(r, np.uint8) + GROUND0
        b = a.T.tobytes()
        return [b[i:i + PAGE] for i in range(0, len(b), PAGE)]

    def wide_pages(self):
        np = self.np
        b = (np.stack([np.frombuffer(r, np.uint8) for r in wide_rows()]) + GROUND0).T.astype(np.uint8).tobytes()
        return [b[i:i + PAGE] for i in range(0, len(b), PAGE)]

    def zip_pages(self):
        """The game's pages and the road's rows of the first picture, packed: they are needed one at a time, and never while there is play. 50 pieces: eight of 4096
        bytes a page, then ten of 3072, the 96 rows of each page of Layer 2. A word and a page's number each, then the pieces"""
        from . import nxc
        pieces = [b[i:i + 4096] for b, _ in self.screens for i in range(0, 32768, 4096)]
        rows = b''.join(bytes(v + GROUND0 for v in col) for col in zip(*set_rows()))
        pieces += [rows[i:i + 3072] for i in range(0, 30720, 3072)]
        head, out = bytearray(), bytearray(3 * len(pieces))
        for p in pieces:
            head += struct.pack('<HB', 0x8000 + len(out) % PAGE, PG_ZIP + len(out) // PAGE)
            out += nxc.zx0(p)
        out[:len(head)] = head
        if len(out) > ZIPS * PAGE:
            raise ValueError('the packed pages: %d bytes' % len(out))
        return [bytes(out[i:i + PAGE]).ljust(PAGE, b'\0') for i in range(0, ZIPS * PAGE, PAGE)]

    def sky_pages(self):
        """Three pages a stage, column by column: twice 128 columns of the lower 64 rows, then 256 of the upper 32"""
        out = []
        for s in self.skies:
            low, high = s[32:].T.tobytes(), s[:32].T.tobytes()
            out += [low[:PAGE], low[PAGE:], high]
        return out

    def palette_page(self):
        """1024 bytes a stage: Layer 2's colours and the sprites'; from PICPAL on 256 a page of the game (title and so on): numbers 128 to 255"""
        b = b''.join(p + q for p, q in zip(self.palettes, self.sprite_palettes))
        return (b.ljust(PICPAL, b'\0') + b''.join(p for _, p in self.screens)).ljust(PAGE, b'\0')

    def screen(self, name):
        """A page of the game, 256 x 128 dots: column by column, and its colours"""
        a = small(os.path.join(self.folder, name + '.png'), 6)
        if a.shape != (128, 256, 3):
            raise ValueError('%s: %s dots' % (name, a.shape))
        a = [[next_colour(c) for c in r] for r in a.tolist()]
        cs = sorted({c for r in a for c in r})
        if len(cs) > 80:
            raise ValueError('%s: %d colours' % (name, len(cs)))
        n = {c: 128 + i for i, c in enumerate(cs)}
        return bytes(n[a[y][x]] for x in range(256) for y in range(128)), b''.join(pair(c) for c in cs).ljust(256, b'\0')

    def pages(self):
        """{page: 8192 bytes}"""
        size, l0, l1, off = size_page(self.things, self.offsets)
        size = bytearray(size)
        size[S_TYPE + 160:S_TYPE + 320] = off
        out = {PG_SET + i: p for i, p in enumerate(self.set_pages())}
        out.update({PG_TAB: table_page(), PG_SIZE: bytes(size), PG_LIST: l0, PG_LIST + 1: l1, PG_PAL: self.palette_page()})
        out.update({PG_SKY + i: p for i, p in enumerate(self.sky_pages())})
        out.update({PG_GATE + i: p for i, p in enumerate(self.gate_pages())})
        out.update({PG_WIDE + i: p for i, p in enumerate(self.wide_pages())})
        b = self.panel.T.tobytes()
        out.update({PG_PANEL: b[:PAGE], PG_PANEL + 1: b[PAGE:]})
        # the portraits in the order of the game's numbers: the pilot, the voice from headquarters, the officer in the suit, his partner
        out[PG_LIGHT] = b''.join(a.T.tobytes() for a in self.lights).ljust(PAGE, b'\0')
        out[PG_FACE] = b''.join(self.faces[:, 32 * i:32 * i + 32].T.tobytes() for i in (3, 0, 1, 2)).ljust(PAGE, b'\0')
        out.update({PG_TILE + i: p for i, p in enumerate(self.things.tile_pages())})
        out.update({PG_ZIP + i: p for i, p in enumerate(self.zip_pages())})
        return out
