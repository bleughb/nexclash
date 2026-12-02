"""Cobra Enhanced colours: the painted instrument panel as native 8x8, 4-bpp Next tile definitions. GPL-3.0-or-later.

make(mem, weapon) draws one panel per weapon (0-3) from the game's own font (0x7D00), weapon pictures (0xE560) and
duck (0xD610) as stencils; COLOURS is its 15-colour palette (RGB333 digits). nexclash/cobra_enhanced.py puts each
panel in pages 60-63; asm/cobra_enhanced_hud.asm copies it to the tilemap and keeps lives, score, weapon and duck live.
"""

from PIL import Image, ImageDraw

# Midnight enamel, iron and polished steel, oxblood leather, warm gold, jade.
COLOURS = (
    "011",
    "112",
    "223",
    "345",
    "567",
    "776",
    "301",
    "612",
    "743",
    "642",
    "763",
    "132",
    "253",
    "475",
    "777",
)


def original_bit(mem, address, width, x, y):
    return bool(mem[address + y * (width // 8) + x // 8] & (128 >> (x % 8)))


def tiles(im):
    p = im.load()
    return bytes(
        (p[x + i, y + j] << 4) | p[x + i + 1, y + j]
        for y in range(0, im.height, 8)
        for x in range(0, im.width, 8)
        for j in range(8)
        for i in range(0, 8, 2)
    )


def glove(d, x):
    def poly(points, colour):
        d.polygon([(x + a, 8 + b) for a, b in points], fill=colour)

    # The curled fingers and the thumb turn in different directions.
    poly(
        [
            (4, 13),
            (2, 10),
            (3, 6),
            (7, 2),
            (12, 0),
            (17, 1),
            (19, 4),
            (19, 9),
            (20, 11),
            (18, 17),
            (17, 21),
            (13, 23),
            (7, 22),
            (5, 19),
            (6, 16),
        ],
        1,
    )
    poly(
        [
            (4, 12),
            (4, 7),
            (7, 4),
            (12, 2),
            (16, 2),
            (18, 5),
            (17, 8),
            (12, 8),
            (9, 12),
            (8, 16),
        ],
        7,
    )
    poly([(5, 8), (7, 5), (10, 4), (13, 3), (15, 4), (12, 5), (9, 6), (7, 9)], 8)
    d.line([(x + 8, 13), (x + 10, 12), (x + 12, 12)], fill=5)
    poly(
        [
            (7, 13),
            (9, 10),
            (14, 8),
            (17, 8),
            (16, 10),
            (12, 10),
            (9, 14),
            (9, 16),
            (7, 16),
        ],
        6,
    )
    poly(
        [(10, 15), (11, 12), (15, 9), (18, 10), (19, 12), (17, 16), (15, 18), (10, 18)],
        7,
    )
    poly([(12, 13), (14, 11), (16, 10), (17, 11), (15, 12), (13, 14)], 8)
    poly([(7, 17), (11, 19), (16, 17), (17, 17), (16, 21), (12, 22), (8, 21)], 6)
    d.line([(x + 8, 26), (x + 11, 28), (x + 16, 26)], fill=8)
    d.point((x + 9, 29), fill=10)


def cobra_badge(d):
    # Raised hood, folded side scales, projecting brow, paired fangs and a forked tongue.
    x, y = 112, 5

    def poly(points, c):
        d.polygon([(x + a, y + b) for a, b in points], fill=c)

    def line(points, c):
        d.line([(x + a, y + b) for a, b in points], fill=c)

    poly(
        [
            (19, 0),
            (26, 1),
            (29, 4),
            (31, 8),
            (35, 12),
            (38, 18),
            (38, 24),
            (35, 28),
            (29, 30),
            (23, 30),
            (25, 33),
            (31, 35),
            (32, 38),
            (28, 40),
            (17, 39),
            (12, 36),
            (11, 32),
            (7, 31),
            (3, 27),
            (0, 21),
            (1, 16),
            (4, 11),
            (8, 8),
            (11, 3),
        ],
        1,
    )
    poly(
        [
            (18, 2),
            (24, 2),
            (28, 5),
            (30, 10),
            (34, 14),
            (36, 18),
            (36, 23),
            (32, 27),
            (27, 28),
            (22, 27),
            (22, 21),
            (17, 21),
            (15, 28),
            (10, 30),
            (5, 26),
            (2, 21),
            (3, 16),
            (8, 11),
            (12, 6),
        ],
        11,
    )
    poly(
        [
            (14, 6),
            (11, 12),
            (7, 14),
            (5, 18),
            (5, 22),
            (8, 26),
            (11, 26),
            (13, 18),
            (15, 14),
        ],
        12,
    )
    poly(
        [
            (25, 6),
            (29, 12),
            (33, 15),
            (35, 19),
            (34, 23),
            (31, 26),
            (27, 26),
            (25, 20),
            (23, 14),
        ],
        12,
    )
    for a, b in [
        (5, 17),
        (5, 21),
        (7, 24),
        (9, 16),
        (28, 14),
        (31, 17),
        (30, 22),
        (32, 20),
    ]:
        line([(a, b), (a + 1, b - 1), (a + 2, b)], 13)
    poly(
        [
            (16, 13),
            (23, 13),
            (26, 17),
            (25, 22),
            (22, 25),
            (22, 29),
            (24, 32),
            (28, 34),
            (30, 36),
            (29, 38),
            (23, 39),
            (16, 37),
            (13, 34),
            (13, 29),
            (15, 24),
            (16, 20),
        ],
        9,
    )
    poly(
        [
            (18, 16),
            (22, 16),
            (24, 19),
            (21, 24),
            (20, 29),
            (22, 33),
            (25, 35),
            (28, 36),
            (27, 37),
            (22, 37),
            (17, 35),
            (15, 32),
            (15, 29),
            (17, 24),
        ],
        10,
    )
    for seg in [
        [(16, 26), (20, 27)],
        [(15, 30), (20, 31)],
        [(16, 33), (21, 34)],
        [(20, 36), (24, 36)],
    ]:
        line(seg, 9)
    poly(
        [
            (12, 6),
            (16, 3),
            (22, 2),
            (26, 4),
            (28, 7),
            (26, 10),
            (23, 11),
            (21, 13),
            (17, 12),
            (14, 10),
        ],
        12,
    )
    line([(15, 6), (17, 4), (21, 3), (23, 4)], 13)
    poly([(14, 8), (18, 9), (20, 11), (17, 11)], 1)
    poly([(21, 11), (24, 8), (27, 7), (25, 10)], 1)
    line([(15, 8), (18, 9)], 10)
    line([(23, 9), (25, 8)], 10)
    d.point((x + 16, y + 8), fill=14)
    d.point((x + 25, y + 8), fill=14)
    poly(
        [
            (15, 12),
            (18, 13),
            (21, 13),
            (25, 11),
            (24, 17),
            (21, 21),
            (18, 20),
            (16, 17),
        ],
        6,
    )
    poly([(16, 12), (18, 13), (17, 17)], 5)
    poly([(22, 13), (24, 12), (22, 17)], 14)
    line([(19, 17), (21, 18), (21, 21), (23, 23)], 8)
    line([(21, 21), (20, 24)], 7)


def emblem(d, mem, weapon):
    # Preserve the actual inked pose, hands, and all four of Joffa's captions.
    # Paint the materials first, then use the game's ink as the stencil.
    art = Image.new("P", (48, 32), 4)
    ink = ImageDraw.Draw(art)
    if weapon == 0:
        for side in (False, True):

            def palm(points, c):
                ink.polygon([(47 - x if side else x, y) for x, y in points], fill=c)

            palm([(0, 1), (15, 1), (15, 20), (11, 24), (3, 21), (0, 18)], 9)
            palm([(2, 2), (13, 1), (15, 12), (10, 19), (5, 20), (1, 16)], 5)
            palm([(1, 16), (5, 19), (10, 19), (14, 14), (12, 21), (7, 23), (3, 20)], 8)
            palm([(2, 2), (8, 1), (6, 8), (4, 10), (3, 8)], 14)
        ink.polygon(
            [
                (16, 0),
                (31, 0),
                (32, 11),
                (26, 16),
                (23, 19),
                (19, 18),
                (16, 22),
                (14, 20),
                (17, 13),
            ],
            9,
        )
        ink.polygon(
            [
                (17, 2),
                (23, 0),
                (29, 2),
                (30, 6),
                (26, 7),
                (25, 12),
                (21, 17),
                (17, 16),
                (21, 10),
            ],
            10,
        )
        ink.polygon([(16, 0), (26, 0), (29, 2), (25, 3), (21, 3), (18, 6), (16, 6)], 8)
        ink.line([(22, 1), (25, 1), (27, 2)], fill=5)
    elif weapon == 1:
        ink.rectangle((0, 0, 21, 23), fill=4)
        ink.polygon([(0, 7), (21, 7), (18, 10), (5, 11)], fill=14)
        ink.polygon([(2, 12), (13, 16), (20, 12), (18, 16), (11, 18)], fill=3)
        ink.rectangle((21, 0, 47, 23), fill=9)
        ink.polygon(
            [(24, 5), (39, 2), (40, 8), (37, 11), (34, 9), (30, 13), (24, 10)], fill=5
        )
        ink.polygon(
            [(26, 13), (33, 11), (37, 13), (42, 10), (46, 10), (44, 17), (32, 21)],
            fill=8,
        )
    elif weapon == 2:
        ink.rectangle((0, 0, 47, 23), fill=3)
        ink.polygon([(10, 4), (40, 3), (39, 6), (22, 7), (14, 6), (12, 9)], fill=4)
        ink.line([(13, 4), (35, 4)], fill=14)
        ink.polygon(
            [(0, 15), (8, 11), (15, 10), (18, 13), (12, 17), (9, 23), (0, 23)], fill=9
        )
        ink.line([(3, 19), (8, 16), (11, 13)], fill=10)
        ink.line([(1, 22), (6, 19)], fill=8)
    else:
        ink.rectangle((0, 0, 47, 23), fill=3)
        ink.polygon(
            [(0, 1), (45, 1), (43, 4), (25, 5), (19, 4), (13, 4), (9, 3)], fill=4
        )
        ink.line([(17, 2), (31, 2)], fill=14)
        ink.polygon([(0, 9), (11, 7), (17, 12), (13, 17), (5, 15), (0, 13)], fill=9)
        ink.polygon([(4, 11), (10, 9), (13, 11), (11, 12), (8, 11), (5, 13)], fill=8)
        ink.line([(33, 14), (33, 21)], fill=4)
    for y in range(32):
        for x in range(48):
            if original_bit(mem, 0xE560 + 192 * weapon, 48, x, y):
                d.point((164 + x, 10 + y), fill=5 if y >= 24 else art.getpixel((x, y)))


def duck(d, mem):
    # The original mask is also the timer. Every opaque feather must disappear
    # at exactly the pixel the game clears in its own ULA bitmap.
    feathers = Image.new("P", (40, 40), 10)
    wing = ImageDraw.Draw(feathers)
    wing.polygon(
        [
            (9, 29),
            (12, 25),
            (17, 24),
            (24, 26),
            (28, 26),
            (26, 29),
            (28, 30),
            (24, 32),
            (20, 33),
            (14, 32),
            (11, 31),
        ],
        fill=9,
    )
    wing.line([(12, 28), (14, 26), (18, 26), (21, 27)], fill=5)
    wing.line([(18, 30), (21, 31), (25, 30)], fill=10)
    wing.line([(17, 18), (20, 20), (21, 22)], fill=5)
    for y in range(40):
        for x in range(40):
            if not original_bit(mem, 0xD610, 40, x, y):
                continue
            c = feathers.getpixel((x, y))
            if 14 <= y <= 17 and x >= 29:
                c = 8 if y <= 15 else 7
            elif 6 <= y <= 12 and x >= 25:
                c = 14 if x < 30 else 4
            elif (x - 24) ** 2 + (y - 6) ** 2 < 16 or (x - 13) ** 2 + (
                y - 26
            ) ** 2 < 16:
                c = 5
            d.point((112 + x, 4 + y), fill=c)


def make(mem, weapon):
    im = Image.new("P", (216, 48), 0)
    d = ImageDraw.Draw(im)
    # A shallow bevel and rivets tie the three instruments into a single dashboard.
    outline = [
        (3, 1),
        (212, 1),
        (215, 4),
        (215, 43),
        (211, 47),
        (4, 47),
        (0, 43),
        (0, 4),
        (3, 1),
    ]
    d.polygon(outline, fill=1, outline=2)
    d.line([(2, 5), (5, 2), (211, 2)], fill=3)
    d.line([(4, 44), (6, 46), (210, 46), (213, 43)], fill=2)
    for x in [3, 105, 156, 212]:
        for y in [5, 43]:
            d.point((x, y), fill=4)
            d.point((x + 1, y + 1), fill=0)
    for x in [105, 156]:
        d.line([(x, 8), (x, 40)], fill=0)
        d.line([(x + 1, 8), (x + 1, 40)], fill=2)
    for x in [6, 13, 20, 27]:
        d.line([(x, 4), (x + 4, 4)], fill=9)
    # A recessed socket remains visible when a life is spent.
    for i in range(4):
        x = 3 + 24 * i
        d.line([(x + 3, 29), (x + 5, 31), (x + 16, 31), (x + 19, 28)], fill=2)
    empty = im.copy()
    for i in range(4):
        glove(d, 1 + i * 24)
    d.rectangle((5, 33, 99, 42), fill=0)
    for j, ch in enumerate("SKORE"):
        for y in range(8):
            for x in range(8):
                if original_bit(mem, 0x7D00 + ord(ch) * 8, 8, x, y):
                    d.point((6 + j * 8 + x, 32 + y), fill=13)
    if weapon:
        d.rounded_rectangle((109, 3, 153, 44), radius=3, outline=2, fill=0)
        duck(d, mem)
    else:
        cobra_badge(d)
    emblem(d, mem, weapon)
    data = tiles(im)
    # Recesses and numerals are copied only when the corresponding game value changes.
    holes = b"".join(tiles(empty.crop((0, y, 96, y + 8))) for y in (8, 16, 24))
    digits = b""
    for ch in "0123456789":
        g = Image.new("P", (8, 8), 0)
        ink = g.load()
        for y in range(8):
            for x in range(8):
                if original_bit(mem, 0x7D00 + ord(ch) * 8, 8, x, y):
                    ink[x, y] = 5
        digits += tiles(g)
    assert len(data) == 5184 and len(holes) == 1152
    return data + holes + digits
