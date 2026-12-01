"""Compile Hysteria's native figure tables into 4bpp strips.

A screen tile can start one byte to either side of a figure column and at any
of sixteen row phases. Overlapping 16-row windows share storage. Each page
holds the coverage/image pairs at offset p and their pixels at 4096 + 2*p.
"""

import json
from pathlib import Path
from struct import pack

DIRECTORY_PAGE = 44
KINDS_PAGE = 45
FIRST_STRIP_PAGE = 47
FIRST_COLOUR_PAGE = 104
KINDS = Path(__file__).resolve().parents[1] / "docs/profiles/hysteria_kinds.json"
# Each figure kind has one colour (docs/profiles/hysteria_kinds.json). A group
# maps neutral pattern index 1 (owned ink) and 2 (other covered pixels) to the
# ULA ink and paper of one attribute: black ink on the kind's paper, or the
# kind's ink on black for a bolt. Group zero holds the complete native palette.
MAX_GROUPS = 12
ZX81_GROUP = 14  # bright white ink on black, for a bolt under the ZX81 option
COLOURS = ("black", "blue", "red", "magenta", "green", "cyan", "yellow", "white")
# The renderer's RGB332 palette entries 1..15 (asm/hysteria_hooks.asm).
RGB332 = (0, 0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6,
          0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)


def spectrum_colour(name):
    """'bright red' -> (2, True)."""
    bright = name.startswith("bright ")
    return COLOURS.index(name.removeprefix("bright ")), bright


def kind_groups(path=KINDS):
    """-> (group attributes, {figure key: group}, shimmer group, {figure key: kind}).

    Group g (1-based) uses attribute attributes[g - 1]. A figure key is
    'ADDR WIDTHxHEIGHT mode' as graphics() yields it."""
    kinds = json.loads(Path(path).read_text())["kinds"]
    attributes = []
    figures, names = {}, {}
    shimmer = None
    for name, kind in kinds.items():
        base, bright = spectrum_colour(kind["colour"])
        for key in kind["figures"]:
            bolt = key.endswith(" bolt")
            attr = (64 if bright else 0) | (base if bolt else base << 3)
            if attr not in attributes:
                attributes.append(attr)
            group = attributes.index(attr) + 1
            if kind.get("draw") == "sampled":
                if shimmer not in (None, group):
                    raise ValueError("Hysteria hit shimmer needs one colour")
                shimmer = group
                continue
            if figures.setdefault(key, group) != group:
                raise ValueError(f"Hysteria figure {key} has two colours")
            names.setdefault(key, name)
    if shimmer is None or len(attributes) > MAX_GROUPS:
        raise ValueError("Hysteria needs a hit shimmer colour and at most 12 figure colours")
    return attributes, figures, shimmer, names


def figure_key(address, width, height, kind):
    return f"{address:04X} {width}x{height} {kind}"


def ula_index(base, bright):
    return 1 if base == 0 else base + (8 if bright else 1)


def group_palette(attributes):
    """RGB332 ink and paper bytes for palette offsets 1..len(attributes)."""
    out = bytearray()
    for attr in attributes:
        bright = bool(attr & 64)
        out += bytes((RGB332[ula_index(attr & 7, bright)],
                      RGB332[ula_index((attr >> 3) & 7, bright)]))
    return bytes(out)


def graphics(read):
    def word(p):
        return read(p) | read(p + 1) << 8

    for index in range(24):
        entry = 0x884B + 3 * index
        shape = 0x8833 + read(entry + 2)
        width = {0xA103: 3, 0xA13D: 2}[word(shape)]
        height = 2 * read(shape + 2)
        for shift in range(0, 8, 2):
            offset = word(0x8800 + read(shape + 3) + shift)
            yield word(entry) + offset, width, height, "masked"
    for address in (0xEA30, 0xECD0):
        yield address, 6, 56, "masked"
    yield 0xDEF0, 3, 32, "masked"
    for item in range(1, 7):
        for shift in range(4):
            address = word(0x8A91 + 2 * item) + read(0x8A9F + shift)
            for kind in ("solid", "inverted"):
                yield address, 3, 16, kind
    for address in (0xB000, 0xB010):
        yield address, 2, 3, "bolt"


def native_rows(read, address, width, height, kind):
    if kind == "bolt":
        middle = (128, 1) if address == 0xB010 else (255, 255)
        return [
            [(255, value) for value in row] for row in ((255, 255), middle, (255, 255))
        ]
    rows = []
    for y in range(height):
        row = []
        for _ in range(width):
            if kind == "masked":
                keep, ink = read(address), read(address + 1)
                address += 2
                cover = (255 ^ keep) | ink
            else:
                cover = 255
                ink = read(address) ^ (255 if kind == "inverted" else 0)
                address += 1
            row.append((cover, ink))
        rows.append(row[::-1] if y & 1 else row)
    return rows


def pack_pair(cover, ink):
    pixels = [
        1 if ink & bit else 2 if cover & bit else 0
        for bit in (128, 64, 32, 16, 8, 4, 2, 1)
    ]
    return bytes((a << 4) | b for a, b in zip(pixels[::2], pixels[1::2]))


def build(read, path=KINDS):
    attributes, figures, _, _ = kind_groups(path)
    directory = bytearray(8192)
    pages = {DIRECTORY_PAGE: directory}
    entry = 0xA00  # 0xB000..0xFFFF, one two-byte head per aligned source
    page = FIRST_STRIP_PAGE - 1
    pos = 2048
    strips = {}
    # Hardware-ready 8x8 pieces for mixed-colour and clipped tiles. Offsets
    # are common to every kind colour. An eight-row read stays in its page.
    columns = {}
    colour_pos = 32
    pixels_by_attr = []

    def colour(base, bright):
        return 1 if base == 0 else base + (8 if bright else 1)

    for attr in attributes:
        ink = colour(attr & 7, attr & 64)
        paper = colour((attr >> 3) & 7, attr & 64)
        lut = bytes(
            16 * (ink if a == 1 else paper if a == 2 else 0)
            + (ink if b == 1 else paper if b == 2 else 0)
            for a in range(16)
            for b in range(16)
        )
        pixels_by_attr.append(lut)

    def column_offsets(column):
        nonlocal colour_pos
        if column not in columns:
            signature = bytes(14) + column + bytes(14)
            pixels = b"".join(
                pack_pair(c, i) for c, i in zip(signature[::2], signature[1::2])
            )
            if (colour_pos % 8192) + len(pixels) > 8192:
                colour_pos = ((colour_pos + 8191) // 8192) * 8192
            if colour_pos + len(pixels) > 65536:
                raise ValueError(
                    "Hysteria coloured columns exceed their eight-page group"
                )
            for group, lut in enumerate(pixels_by_attr):
                number = FIRST_COLOUR_PAGE + 8 * group + colour_pos // 8192
                if number not in pages:
                    pages[number] = bytearray(8192)
                area = pages[number]
                offset = colour_pos % 8192
                area[offset : offset + len(pixels)] = pixels.translate(lut)
            columns[column] = colour_pos + 28
            colour_pos += len(pixels)
        origin = columns[column]
        height = len(column) // 2
        return [
            origin + 4 * y if any(column[max(0, y) * 2 : max(0, y + 8) * 2]) else 0
            for y in range(-15, height + 15)
        ]

    for address, width, height, kind in sorted(set(graphics(read))):
        rows = native_rows(read, address, width, height, kind)
        head = (address - 0xB000) // 8
        assert address & 15 == 0 and 0 <= head < 0xA00
        first = (
            0 if kind == "bolt" else read(address) ^ (255 if kind == "inverted" else 0)
        )
        key = figure_key(address, width, height, kind)
        if key not in figures:
            raise ValueError(f"Hysteria figure {key} has no colour")
        # Height, width, first byte, next record, colour group, then strips.
        record = bytearray((height, width, first)) + directory[head : head + 2]
        record.append(figures[key] << 4)
        for x in range(-1, width):
            raw = bytes(
                v
                for row in rows
                for i in (x, x + 1)
                for v in (row[i] if 0 <= i < width else (0, 0))
            )
            if raw not in strips:
                # The padding makes an off-edge sixteen-row read transparent.
                signature = bytes(60) + raw + bytes(60)
                if pos + len(signature) > 2048:
                    page += 1
                    if page == 94:  # Leave the toolkit's alternate-ROM bank available.
                        page = 96
                    pages[page] = bytearray(8192)
                    pos = 0
                pixels = b"".join(
                    pack_pair(c, i) for c, i in zip(signature[::2], signature[1::2])
                )
                pages[page][pos : pos + len(signature)] = signature
                start = 4096 + 2 * pos
                pages[page][start : start + len(pixels)] = pixels
                if page >= FIRST_COLOUR_PAGE:
                    raise ValueError("Hysteria strips overlap the coloured columns")
                left = column_offsets(
                    bytes(v for i in range(0, len(raw), 4) for v in raw[i : i + 2])
                )
                right = column_offsets(
                    bytes(v for i in range(2, len(raw), 4) for v in raw[i : i + 2])
                )
                at = 2048 + pos
                pointers = b"".join(pack("<HH", l, r) for l, r in zip(left, right))
                pages[page][at : at + len(pointers)] = pointers
                strips[raw] = pack("<HB", 0xA000 + pos + 60, page)
                pos += len(signature)
            record.extend(strips[raw])
        directory[head : head + 2] = pack("<H", 0xA000 + entry)
        directory[entry : entry + len(record)] = record
        entry += len(record)
    if entry > 8192 or page >= 224:
        raise ValueError("Hysteria atlas exceeds the Next memory map")
    banks = {}
    for p, data in pages.items():
        bank = banks.setdefault(p // 2, bytearray(16384))
        offset = (p & 1) * 8192
        bank[offset : offset + 8192] = data
    return {number: bytes(data) for number, data in banks.items()}
