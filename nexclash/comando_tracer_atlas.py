"""Decode the five native masked plot formats from the player's snapshot.

The blitters pop (keep, ink) pairs from their graphics stack. Alternate
scanlines run right to left. In a packed Next pattern zero is transparent,
one is opaque paper and two is ink. Colour selection is separate.
"""
from dataclasses import dataclass

# Base, count, width in bytes, height in rows. The first and fifth groups
# share the 3-byte plotter. The small four-row effects live in their own table.
GROUPS = (
    (0x839B, 10, 3, 16),
    (0x875B, 12, 4, 24),
    (0x905B, 4, 2, 8),
    (0x90DB, 5, 1, 8),
    (0x912B, 70, 3, 16),
    (0xBD41, 4, 2, 4),
)


@dataclass(frozen=True)
class Pose:
    width: int
    height: int
    tiles: tuple


def atlas(read):
    poses = {}
    for base, count, width, height in GROUPS:
        for n in range(count):
            source = base + n * width * height * 2
            columns = (width + 1) // 2
            tiles = [bytearray(128) for _ in range(columns * ((height + 15) // 16))]
            for y in range(height):
                for x in range(width):
                    stream_x = width - x - 1 if y & 1 else x
                    addr = source + 2 * (y * width + stream_x)
                    keep, ink = read(addr), read(addr + 1)
                    tile = tiles[y // 16 * columns + x // 2]
                    offset = (y % 16) * 8 + (x % 2) * 4
                    for pair in range(4):
                        v = 0
                        for bit in (128 >> (2 * pair), 64 >> (2 * pair)):
                            v = 16 * v + (2 if ink & bit else int(not (keep & bit)))
                        tile[offset + pair] = v
            poses[source] = Pose(width, height, tuple(map(bytes, tiles)))
    return poses


def resident(read):
    """Return packed pattern RAM and a compact drawing list for each source.

    Strip transparent margins before splitting a pose. Several shifted source
    images then use identical hardware patterns at different coordinates.
    """
    patterns = {}
    directory = {}
    for source, pose in atlas(read).items():
        pixels = {}
        for y in range(pose.height):
            for x in range(8 * pose.width):
                tile = pose.tiles[(y // 16) * ((pose.width + 1) // 2) + x // 16]
                pair = tile[(y % 16) * 8 + (x % 16) // 2]
                value = pair & 15 if x & 1 else pair >> 4
                if value:
                    pixels[x, y] = value
        parts = []
        if pixels:
            left = min(x for x, y in pixels)
            top = min(y for x, y in pixels)
            for dy in range(top, pose.height, 16):
                for dx in range(left, 8 * pose.width, 16):
                    tile = bytearray(128)
                    for y in range(16):
                        for x in range(16):
                            tile[8*y+x//2] |= pixels.get((dx+x, dy+y), 0) << (0 if x & 1 else 4)
                    if any(tile):
                        pattern = patterns.setdefault(bytes(tile), len(patterns))
                        parts.append((dx, dy, pattern))
        directory[source] = parts
    dot = patterns.setdefault(bytes([0x20])+bytes(127), len(patterns))
    if len(patterns) > 128:
        raise ValueError("Comando Tracer atlas exceeds hardware pattern RAM")
    return b''.join(patterns).ljust(16384, bytes(1)), directory, dot
