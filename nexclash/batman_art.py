"""Batman source artwork. Mask holes have no paint. The stored images are in four sizes."""
from hashlib import md5
from pathlib import Path

from . import coloursheet

# End before the next allocation. Several nominal IDs at the ends of the
# engine's four ranges are unused. At FA60 the game starts other tables.
CLASSES = ((0, 14, 0xB2D0, 3, 56), (16, 45, 0xC530, 3, 32),
           (48, 79, 0xDAF0, 3, 24), (80, 96, 0xEC60, 4, 28))
# Local indices make the swatches and the per-room material slots explicit.
# Black is opaque index 1. Index 0 in the source is the mask hole.
PALETTE = (0, 0, 0x22, 0x4B, 0x53, 0x93, 0x6D, 0x92, 0xB6, 0xDB, 0xF8, 0xFD,
           0xD1, 0xF6, 0x84, 0xCD, 0xED, 0x34, 0x5D, 0x79, 0x2E, 0x5B, 0x9F,
           0x62, 0xA7, 0xCB, 0xA9, 0xD2, 0xDA, 0x69, 0x91, 0xB5)
METAL = (6, 7, 9)
BRASS = (12, 10, 11)
TEAL = (20, 21, 22)
VIOLET = (23, 24, 25)
RED = (14, 15, 16)
GREEN = (17, 18, 19)
STONE = (29, 30, 31)
MATERIALS = (METAL, BRASS, TEAL, VIOLET, RED, GREEN)


def graphics():
    return {g: (base + (g - lo) * 2 * w * h, w, h)
            for lo, hi, base, w, h in CLASSES for g in range(lo, hi)}


def ink_colour(g, x, y, left, above):
    """Colour only existing ink. Adjacent highlights follow the source contour."""
    edge = 2 if not above else 0 if not left else 1
    if 0x10 <= g <= 0x17:
        raised = g in (0x15, 0x16)
        back = g in (0x13, 0x14, 0x16)
        if back or y < (12 if raised else 11):
            if not back and 7 <= y - raised <= 10 and 10 <= x <= 16:
                return (26, 27, 28)[edge]
            return (2, 3, 4)[edge]
        if 19 + raised <= y <= 21 + raised and 7 <= x <= 17:
            return (12, 10, 11)[edge]
        if x <= (6 if not raised else 4) or y >= 27:
            return (2, 3, 4)[edge]
        return METAL[edge]
    if g < 16:
        tones = STONE if g in (0, 1, 8, 9, 10, 11) else BRASS if g in (2, 3, 6, 7) else METAL
    elif g < 0x30:
        tones = GREEN if g < 0x1E else VIOLET if g < 0x24 else RED if g < 0x28 else TEAL
    elif g < 0x50:
        tones = MATERIALS[(g - 0x30) % len(MATERIALS)]
    else:
        tones = (STONE, METAL, BRASS, TEAL, VIOLET)[(g - 0x50) % 5]
    return tones[edge]


def images(memory):
    """Canonical orientation with the game's A840 flip flags undone."""
    result = {}
    for g, (addr, w, h) in graphics().items():
        pixels = []
        for y in range(h):
            row = []
            for x in range(w * 8):
                s = w * 8 - 1 - x if memory[0xA840 + g // 8] & (128 >> (g % 8)) else x
                a = addr + y * w + s // 8
                bit = 128 >> (s % 8)
                if memory[a] & bit:
                    value = ink_colour(g, x, y, x and row[-1] > 1, y and pixels[-1][x] > 1)
                else:
                    value = 0 if memory[a + h * w] & bit else 1
                row.append(value)
            pixels.append(bytes(row))
        result[g] = pixels
    return result


def lifted_boot(rows):
    """Alternate canonical frame of graphic 17, from the XORs at 67D2."""
    result = rows.copy()
    for y, toggle in enumerate((0x08, 0x40, 0x18), 28):
        row = bytearray(rows[y])
        for bit in range(8):
            if toggle & (128 >> bit):
                x = 8 + bit
                row[x] = (1 if row[x] > 1 else
                          ink_colour(0x17, x, y, row[x-1] > 1, result[y-1][x] > 1))
        result[y] = bytes(row)
    return result


def identity(art):
    return dict(schema=1, game='batman', engine='batman', keys='canonical-graphic:row:byte/v1',
                inputs={'art': md5(b''.join(row for rows in art.values() for row in rows)).hexdigest()},
                geometry=None)


def sheet(art, directory, room_tones):
    """One whole artwork per allocated slot. Batman's two nodes use halves of one frame."""
    comps = []
    for g, rows in art.items():
        w = len(rows[0])
        pixels, entries = [], {}
        for y, row in enumerate(rows):
            for x, value in enumerate(row):
                if value:
                    key = f'{g:02x}:{y}:{x // 8}'
                    entries[key] = [g, 0]
                    pixels.append((x, y, key, x % 8, 2 if value == 1 else 1, value))
        part = dict(id=g, w=w, h=len(rows), dx=0, dy=0, dmir=0, entries=entries, pixels=pixels)
        group = 'Door' if g < 16 else 'Batman' if g < 24 else 'Figure' if g < 48 else 'Object'
        comps.append(dict(group=group, count=1, parts=[part]))
    directory = Path(directory)
    rgb = coloursheet.palette_rgb(PALETTE[:29] + room_tones)
    for label in ('PAINTING_SPRITES', 'REFERENCE_ALL_SPRITES'):
        stem = directory / ('Batman_' + label)
        coloursheet.write(comps, stem.with_suffix('.png'), str(stem) + '_layout.json', rgb,
                          width=336, identity=identity(art), all_swatches=True)


def room_palettes(memory):
    rooms = {}
    at = 0x5BD0
    while memory[at]:
        room = memory[at+1] * 256 + (memory[at+2] & 240)
        i = len(rooms)
        # The bright material may be copper, limestone, moss or blue-grey.
        # Light, midtone and shadow together distinguish every room.
        r = 3 + i % 5
        g = 3 + (i // 5) % 5
        b = 1 + (i // 25) % 3
        light = (r << 5) + (g << 2) + b
        mid = ((r - 1) << 5) + ((g - 1) << 2) + max(0, b - 1)
        shadow = ((r - 2) << 5) + ((g - 2) << 2) + i // 75
        rooms[room] = (shadow, mid, light)
        at += memory[at] + 1
    if len(rooms) != 151 or len(set(rooms.values())) != len(rooms):
        raise ValueError('Batman room palette census changed')
    return rooms


def repaint(art, png, layout):
    saved = coloursheet.load_layout(layout)
    if saved.get('identity') != identity(art):
        raise ValueError('Painting layout belongs to different Batman artwork')
    changes, _ = coloursheet.read(png, layout)
    for key, (_, _, values) in changes.items():
        number, line, column = key.split(':')
        g, y, col = int(number, 16), int(line), int(column)
        row = bytearray(art[g][y])
        if isinstance(values, str):
            values = [int(v, 16) for v in values]
        for i, v in enumerate(values):
            if v:
                row[col*8+i] = v
        art[g][y] = bytes(row)
