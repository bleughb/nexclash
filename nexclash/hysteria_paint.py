"""Hysteria Enhanced colours: the owner's painted sheet, pixel by pixel.

The sheet keys each figure pixel as '<kind>/<mode>/<ADDR>' and a bit (0 = left). ADDR is the source
byte: the ink byte of a masked pair, or the byte a solid, inverted or bolt plot writes. A key's
colour is a sheet palette index (0 = the 1.0 look), and a bit painted transparent shows the native
screen. An owned pixel takes the paint of the figure that covered it last where the native screen
agrees with that figure (its ink bit set, or a covered bit cleared), and black where it does not.

Each figure gets one sprite palette (offsets 1-12, 14 and 15): index 1 black, then the base
colours at the same indices in every palette (most of the hero's frames use only these, so any
palette shows them), then its own. Figures that often share a screen tile share a palette, so most
tiles need one sprite; a tile whose owners use two palettes gets one sprite for each. The strips keep the 1.0 page format with
painted pixels. Their piece table holds each 8x8 piece's pixel address, 0 for a piece with no
covered pixel, and bit 0 set for a covered piece that is all transparent.
"""

import hashlib
import json
from pathlib import Path
from struct import pack

from . import hysteria_atlas as A

COLOURS = Path(__file__).resolve().parents[1] / "docs/profiles/hysteria_colours.json"
KEYS = "review-v1: role/mode/source byte, bit 0 left"
# The retail snapshot the sheet was issued for, and the MD5 of the atlas source bytes in it.
RETAIL_MD5 = "744a9304515fb959cc2cc2abdef7eb80"
RETAIL_GRAPHICS_MD5 = "daf287e1375208f1b5c16ff8f7915928"
SHIMMER_KEY = 0xA5          # the hit shimmer's record: the first source byte XOR this
SHIMMER_FIGURE = (0xDEF0, 3, 32, "masked")
PALETTE_OFFSETS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 14, 15)  # 13: black on black
CODE_PAGE = 199             # the Enhanced cell code (asm E_CODE_PAGE); strips stay below it
# The sheet's swatches: index 0 is the transparent grey, 1-15 the ULA colours as 1.0 shows them,
# 16-45 further Next colours.
SHEET_PALETTE = (
    (100, 100, 100), (0, 0, 0), (0, 0, 182), (182, 0, 0), (182, 0, 182), (0, 182, 0),
    (0, 182, 182), (182, 182, 0), (182, 182, 182), (0, 0, 255), (255, 0, 0), (255, 0, 255),
    (0, 255, 0), (0, 255, 255), (255, 255, 0), (255, 255, 255), (109, 0, 109), (218, 0, 182),
    (255, 72, 182), (255, 145, 255), (36, 72, 109), (109, 145, 182), (182, 218, 255),
    (255, 255, 182), (218, 182, 109), (145, 72, 0), (255, 182, 0), (255, 218, 109), (72, 36, 0),
    (145, 36, 0), (218, 72, 0), (182, 109, 0), (109, 0, 0), (218, 36, 0), (255, 109, 0),
    (0, 72, 109), (0, 145, 109), (72, 218, 182), (182, 255, 255), (36, 36, 109), (72, 72, 182),
    (145, 72, 255), (36, 145, 109), (145, 218, 0), (218, 145, 109), (109, 109, 109))
# Kinds that share screen tiles, with the tiles counted in the recording and a retail route
# (2026-11-30). Palette packing keeps the most frequent pairs together.
TIES = (
    ("Time warrior", "Star burst", 4390), ("Time warrior", "Skeletal walker", 2216),
    ("Time warrior", "Shield orbit", 1569), ("Primeval Entity", "Shield orbit", 1410),
    ("Star burst", "Shield orbit", 1305), ("Time warrior", "Weapon selector", 1289),
    ("Coiled flyer", "Shield orbit", 1242), ("Time warrior", "Primeval Entity", 988),
    ("Star burst", "Wave shot", 814), ("Time warrior", "Wave shot", 762),
    ("Low dome", "Dropped orb", 643), ("Horse", "Skeletal walker", 504),
    ("Time warrior", "Rising weapon pickup", 490), ("Time warrior", "Flat shot", 427),
    ("Time warrior", "Horse", 339), ("Skeletal walker", "Star burst", 321),
    ("Primeval Entity", "Wave shot", 267), ("Wave shot", "Shield orbit", 239),
    ("Time warrior", "Bolt", 239), ("Primeval Entity", "Bolt", 234),
    ("Skeletal walker", "Rising weapon pickup", 200), ("Skeletal walker", "Weapon selector", 186),
    ("Skeletal walker", "Shield orbit", 179), ("Walking cabinet", "Star burst", 170),
    ("Star burst", "Flat shot", 131), ("Primeval Entity", "Flat shot", 130),
    ("Primeval Entity", "Star burst", 126), ("Shield orbit", "Helmet target", 114),
    ("Time warrior", "Jigsaw clue", 110), ("Walking cabinet", "Winged projectile", 105),
    ("Skeletal walker", "Armoured walker", 103), ("Time warrior", "Armoured walker", 102),
    ("Star burst", "Weapon selector", 101), ("Star burst", "Dropped orb", 92),
    ("Horse", "Rising weapon pickup", 85), ("Wave shot", "Jigsaw clue", 83),
    ("Star burst", "Bolt", 71), ("Time warrior", "Ring pickup", 70),
    ("Shield orbit", "Crossed target", 67), ("Skeletal walker", "Wave shot", 65),
    ("Armoured walker", "Rising weapon pickup", 62), ("Time warrior", "Winged projectile", 62),
    ("Walking cabinet", "Rolling disc", 61), ("Armoured walker", "Star burst", 60),
    ("Time warrior", "Coiled flyer", 59), ("Coiled flyer", "Helmet target", 59),
    ("Rising weapon pickup", "Weapon selector", 56), ("Horse", "Weapon selector", 56),
    ("Star burst", "Rising weapon pickup", 55), ("Time warrior", "Dropped orb", 53),
    ("Rolling disc", "Dropped orb", 53), ("Rolling disc", "Wave shot", 51),
    ("Wave shot", "Ring pickup", 50), ("Armoured walker", "Weapon selector", 49),
    ("Coiled flyer", "Pointed target", 49), ("Coiled flyer", "Jigsaw clue", 47),
    ("Low dome", "Helmet target", 46), ("Flat shot", "Wave shot", 42),
    ("Coiled flyer", "Curled target", 41), ("Shield orbit", "Hit shimmer", 24),
    ("Time warrior", "Hit shimmer", 20))


def sheet_next8(index):
    """Sheet palette index -> the RRRGGGBB entry the build writes (1-15 as 1.0 shows them)."""
    from .master_palette import MASTER_RGB888
    if 1 <= index <= 15:
        return A.RGB332[index]
    return MASTER_RGB888.index(tuple(SHEET_PALETTE[index]))


def source_byte(address, width, mode, col, y):
    """The byte a figure's plot reads for column COL of row Y (rows alternate direction)."""
    c = width - 1 - col if y & 1 else col
    return address + 2 * (y * width + c) + 1 if mode == "masked" else address + y * width + c


def figures(read):
    """Every atlas figure, plus the hit shimmer's own copy of $DEF0: (address, width, height, mode, kind)."""
    _, _, _, names = A.kind_groups()
    out = []
    for fig in sorted(set(A.graphics(read))):
        out.append(fig + (names[A.figure_key(*fig)],))
    out.append(SHIMMER_FIGURE + (shimmer_kind(),))
    return out


def shimmer_kind():
    kinds = json.loads(A.KINDS.read_text())["kinds"]
    return next(name for name, kind in kinds.items() if kind.get("draw") == "sampled")


def kind_next8():
    """Kind name -> the RRRGGGBB entry of its 1.0 colour."""
    kinds = json.loads(A.KINDS.read_text())["kinds"]
    out = {}
    for name, kind in kinds.items():
        base, bright = A.spectrum_colour(kind["colour"])
        out[name] = A.RGB332[A.ula_index(base, bright)]
    return out


def load_map(path=None):
    from . import coloursheet as cs
    from .recolour import build_colours_path
    return cs.load(str(path or build_colours_path(str(COLOURS))))


def pixel_paint(cmap, kind, mode, address, bit, ink, default):
    """-> RRRGGGBB, or None for a pixel painted transparent."""
    entry = cmap.get("%s/%s/%04X" % (kind, mode, address))
    if entry and len(entry) > 3 and entry[3] & (0x80 >> bit):
        return None
    index = entry[2][bit] if entry else 0
    if index:
        return sheet_next8(index)
    coloured = ink if mode == "bolt" else not ink
    return default if coloured else 0


def figure_paint(read, cmap, fig, defaults):
    """-> {(x, y): RRRGGGBB or None} for the figure's covered pixels."""
    address, width, height, mode, kind = fig
    rows = A.native_rows(read, address, width, height, mode)
    out = {}
    for y, row in enumerate(rows):
        for col, (cover, ink) in enumerate(row):
            src = source_byte(address, width, mode, col, y)
            for bit in range(8):
                if cover & (0x80 >> bit):
                    out[(8 * col + bit, y)] = pixel_paint(cmap, kind, mode, src, bit,
                                                          bool(ink & (0x80 >> bit)), defaults[kind])
    return out


AGNOSTIC_KINDS = ("Time warrior", "Hit shimmer")
BASE_MAX = 6


def base_colours(colours, kinds_of):
    """The colours every palette holds at the same indices (2 onwards): those of the hero's and
    the hit shimmer's figures with four colours or fewer, most of the hero's frames. A figure
    with only these colours can share a sprite with a figure of any palette."""
    base = set()
    for fig, cols in colours.items():
        if kinds_of[fig] in AGNOSTIC_KINDS and len(cols) <= 4:
            base |= cols
    return sorted(base) if len(base) <= BASE_MAX else []


def pack_palettes(paints, kinds_of):
    """paints: {figure: {pixel: colour}}. -> ({figure: group byte}, {offset: [entries from index 1]}).

    Every palette holds black at index 1, then the base colours, then its own. A figure whose
    colours are all base colours has group (first offset << 4) | 1: any palette shows it. Kinds
    join along TIES while their own colours fit; then the remaining groups share palettes first
    fit. A figure that does not fit its kind's palette (a kind with too many colours, the mixed
    table windows) goes first fit on its own."""
    colours = {fig: {c for c in px.values() if c} for fig, px in paints.items()}
    base = base_colours(colours, kinds_of)
    cap = 14 - len(base)
    own = {fig: cols - set(base) for fig, cols in colours.items()}
    kind_colours = {}
    for fig, cols in own.items():
        if cols:
            kind_colours.setdefault(kinds_of[fig], set()).update(cols)
    gcols = {k: set(v) for k, v in kind_colours.items()}
    find = {k: k for k in kind_colours}

    def root(k):
        while find[k] != k:
            k = find[k]
        return k
    big = {k for k, c in kind_colours.items() if len(c) > cap}
    for a, b, _ in TIES:
        if a not in find or b not in find or a in big or b in big:
            continue
        ra, rb = root(a), root(b)
        if ra != rb and len(gcols[ra] | gcols[rb]) <= cap:
            find[rb] = ra
            gcols[ra] |= gcols.pop(rb)
    palettes = []                       # [set of own colours]
    of_group = {}
    for k in kind_colours:              # figure order: deterministic
        r = root(k)
        if r in of_group or r in big:
            continue
        for i, cols in enumerate(palettes):
            if len(cols | gcols[r]) <= cap:
                cols |= gcols[r]
                of_group[r] = i
                break
        else:
            palettes.append(set(gcols[r]))
            of_group[r] = len(palettes) - 1
    if not palettes:
        palettes.append(set())
    assign = {}
    for fig in paints:
        if not own[fig]:
            assign[fig] = PALETTE_OFFSETS[0] << 4 | 1
            continue
        r = root(kinds_of[fig])
        if r not in big:
            assign[fig] = PALETTE_OFFSETS[of_group[r]] << 4
            continue
        for i, cols in enumerate(palettes):
            if len(cols | own[fig]) <= cap:
                cols |= own[fig]
                break
        else:
            palettes.append(set(own[fig]))
            i = len(palettes) - 1
        assign[fig] = PALETTE_OFFSETS[i] << 4
    if len(palettes) > len(PALETTE_OFFSETS):
        raise ValueError("Hysteria Enhanced needs %d sprite palettes, the build has %d"
                         % (len(palettes), len(PALETTE_OFFSETS)))
    entries = {PALETTE_OFFSETS[i]: [0] + base + sorted(cols) for i, cols in enumerate(palettes)}
    return assign, entries


def palette_table(entries):
    """Sixteen palettes of sixteen RRRGGGBB bytes; e_activate writes entries 1-15 of offsets 1-15."""
    table = bytearray(256)
    for offset, cols in entries.items():
        for i, c in enumerate(cols, 1):
            table[16 * offset + i] = c
    return bytes(table)


def nibble_tables():
    """Four 256-byte tables: byte j of the 4-bit pixel mask of an eight-pixel row."""
    out = bytearray()
    for j in range(4):
        for bits in range(256):
            left, right = bits & (0x80 >> 2 * j), bits & (0x40 >> 2 * j)
            out.append((0xF0 if left else 0) | (0x0F if right else 0))
    return bytes(out)


def build(read, cmap, holes=()):
    """-> ({atlas page: 8192 bytes}, palette table, (shimmer group, shimmer page),
    {figure: group byte}).

    The pages are the Enhanced directory (44) and the painted strips from page 47. The hit
    shimmer's strips have a page of their own: its paint can disagree with the native screen.
    holes: kinds whose uncovered pixels are drawn black (the verifier's negative control)."""
    figs = figures(read)
    defaults = kind_next8()
    paints = {fig[:4] + (fig[4],): figure_paint(read, cmap, fig, defaults) for fig in figs}
    kinds_of = {fig: fig[4] for fig in paints}
    assign, entries = pack_palettes(paints, kinds_of)
    index_of = {off: {c: i for i, c in enumerate(cols, 1)} for off, cols in entries.items()}
    directory = bytearray(8192)
    pages = {A.DIRECTORY_PAGE: directory}
    entry = 0xA00
    page = A.FIRST_STRIP_PAGE - 1
    pos = 2048
    strips = {}
    shimmer = None
    shimmer_page = None
    for fig in figs:
        address, width, height, mode, kind = fig
        rows = A.native_rows(read, address, width, height, mode)
        paint = paints[fig]
        group = assign[fig]
        look = index_of[group >> 4]
        head = (address - 0xB000) // 8
        first = 0 if mode == "bolt" else read(address) ^ (255 if mode == "inverted" else 0)
        is_shimmer = fig[:4] == SHIMMER_FIGURE and kind == shimmer_kind()
        if is_shimmer:
            first ^= SHIMMER_KEY
            shimmer = group
            pos = 2048          # a page of its own
        elif shimmer is not None:
            raise ValueError("Hysteria's hit shimmer must be the last figure")
        record = bytearray((height, width, first)) + directory[head: head + 2]
        record.append(group)
        for x in range(-1, width):
            raw = bytes(v for row in rows for i in (x, x + 1)
                        for v in (row[i] if 0 <= i < width else (0, 0)))
            px = bytearray()
            for y in range(height):
                for i in (x, x + 1):
                    for b in range(0, 8, 2):
                        pair = []
                        for bb in (b, b + 1):
                            inside = 0 <= i < width
                            c = paint.get((8 * i + bb, y), None) if inside else None
                            if inside and kind in holes and (8 * i + bb, y) not in paint:
                                pair.append(1)
                                continue
                            pair.append(0 if c is None else look[c] if c else 1)
                        px.append(pair[0] << 4 | pair[1])
            key = (is_shimmer, raw + bytes(px))
            if key not in strips:
                signature = bytes(60) + raw + bytes(60)
                if pos + len(signature) > 2048:
                    page += 1
                    if page == 94:      # the toolkit's alternate-ROM bank
                        page = 96
                    if page >= CODE_PAGE:   # then the cell code; banks 100-108 hold the pace tables
                        raise ValueError("Hysteria Enhanced strips exceed pages 47-198")
                    pages[page] = bytearray(8192)
                    pos = 0
                area = pages[page]
                area[pos: pos + len(signature)] = signature
                pixels = bytes(120) + bytes(px) + bytes(120)
                start = 4096 + 2 * pos
                area[start: start + len(pixels)] = pixels
                # Piece table: one (left, right) pair for each eight-row window.
                for j in range(height + 30):
                    for side in (0, 1):
                        lo, hi = max(0, j - 15), min(height, j - 7)
                        cover = any(raw[4 * y + 2 * side] for y in range(lo, hi))
                        value = 0
                        if cover:
                            value = 0xB000 + 2 * pos + 8 * j + 4 * side
                            opaque = any(pixels[8 * (j + r) + 4 * side: 8 * (j + r) + 4 * side + 4]
                                         != bytes(4) for r in range(8))
                            value |= 0 if opaque else 1
                        at = 2048 + pos + 4 * j + 2 * side
                        area[at: at + 2] = pack("<H", value)
                strips[key] = pack("<HB", 0xA000 + pos + 60, page)
                pos += len(signature)
                if is_shimmer:
                    shimmer_page = page
            record.extend(strips[key])
        directory[head: head + 2] = pack("<H", 0xA000 + entry)
        directory[entry: entry + len(record)] = record
        entry += len(record)
    if entry > 8192:
        raise ValueError("Hysteria Enhanced directory exceeds its page")
    return ({p: bytes(d) for p, d in pages.items()}, palette_table(entries), (shimmer, shimmer_page),
            {fig: off for fig, off in assign.items()})


def graphics_md5(read):
    """MD5 of every source byte the atlas and the keys derive from: the game's figure tables and
    each figure's graphics."""
    seen = set()

    def note(a):
        seen.add(a)
        return read(a)
    for address, width, height, mode in set(A.graphics(note)):
        if mode != "bolt":
            seen.update(range(address, address + width * height * (2 if mode == "masked" else 1)))
    return hashlib.md5(bytes(read(a) for a in sorted(seen))).hexdigest()


def colour_identity(peek):
    """The sheet identity: the retail snapshot it was issued for, when the graphics match it."""
    got = graphics_md5(peek)
    return {"schema": 1, "game": "hysteria", "engine": "hysteria", "keys": KEYS,
            "inputs": RETAIL_MD5 if got == RETAIL_GRAPHICS_MD5 else got, "geometry": None}


MODES = ("masked", "solid", "inverted", "bolt")


def paint_table(read, cmap):
    """The verifier's paint table: sorted (key, value) pairs, six bytes each. Key = kind index + 1
    << 24 | mode << 19 | bit << 16 | source byte; value = 0x8000 for the figure's ink, 0x4000 for
    transparent, else RRRGGGBB. The kind is the probe's: the first kind listing the shape, or the
    hit shimmer for its own draw."""
    kinds = list(json.loads(A.KINDS.read_text())["kinds"])
    first = {}
    for name, kind in json.loads(A.KINDS.read_text())["kinds"].items():
        if kind.get("draw") == "sampled":
            continue
        for key in kind["figures"]:
            address, size, _ = key.split()
            width, height = map(int, size.split("x"))
            first.setdefault((int(address, 16), width, height), name)
    defaults = kind_next8()
    table = {}
    for fig in figures(read):
        address, width, height, mode, kind = fig
        probe_kind = kind if kind == shimmer_kind() else first[(address, width, height)]
        if probe_kind != kind:
            raise ValueError("Hysteria shape %04X %dx%d has kinds %s and %s" % (address, width, height,
                                                                                  kind, probe_kind))
        rows = A.native_rows(read, address, width, height, mode)
        paint = figure_paint(read, cmap, fig, defaults)
        for y, row in enumerate(rows):
            for col, (cover, ink) in enumerate(row):
                src = source_byte(address, width, mode, col, y)
                for bit in range(8):
                    if not cover & (0x80 >> bit):
                        continue
                    key = (kinds.index(kind) + 1) << 24 | MODES.index(mode) << 19 | bit << 16 | src
                    colour = paint[(8 * col + bit, y)]
                    value = (0x8000 if ink & (0x80 >> bit) else 0) | (0x4000 if colour is None else colour)
                    if table.setdefault(key, value) != value:
                        raise ValueError("Hysteria source pixel %08x painted two ways" % key)
    return b"".join(pack("<IH", k, table[k]) for k in sorted(table))
