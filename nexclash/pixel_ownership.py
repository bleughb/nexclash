"""Pixel provenance for engines with destructive plots and screen saves.

Address flat rows in units of eight pixels, leftmost in bit 7. Engines translate
their own screen and backup addresses. A sample contains the owner's identity
and an 8-bit palette index. Owner zero belongs to scenery. An engine can keep
a separate scenery attribute file when a cell paint affects existing pixels.
"""

from dataclasses import dataclass
from typing import Optional

SCENERY = 0
BITS = (128, 64, 32, 16, 8, 4, 2, 1)
EMPTY_ROW = (0,) * 8


def sample(owner, colour):
    if owner < 0 or not 0 <= colour <= 255:
        raise ValueError("invalid owner or palette index")
    return owner << 8 | colour


class OwnerPlane:
    """An off-screen or live bitmap. Row values are immutable, including across saves."""

    def __init__(self, size):
        if size <= 0:
            raise ValueError("empty owner plane")
        self.rows = [EMPTY_ROW] * size

    def plot(self, index, mask, image, owner, ink, paper, under=None):
        """Restore clear mask bits from under (default: live); write *all* covered bits."""
        if not 0 <= index < len(self.rows) or not 0 <= mask <= 255 or not 0 <= image <= 255:
            raise ValueError("plot outside plane or byte")
        base = self.rows[index] if under is None else under
        if len(base) != 8:
            raise ValueError("base row must have eight samples")
        on, off = sample(owner, ink), sample(owner, paper)
        self.rows[index] = tuple((on if image & bit else off) if mask & bit else base[i]
                                 for i, bit in enumerate(BITS))

    def copy(self, dest, source, start, count, *, backwards=False):
        """Copy rows in the game's transfer order. Overlap can propagate a just-written row."""
        if count < 0 or not 0 <= dest <= len(self.rows)-count or not 0 <= start <= len(source.rows)-count:
            raise ValueError("copy outside owner plane")
        if source is self and dest < start + count and start < dest + count:
            indices = range(count-1, -1, -1) if backwards else range(count)
            for i in indices:
                self.rows[dest+i] = source.rows[start+i]
        else:
            self.rows[dest:dest+count] = source.rows[start:start+count]


@dataclass(frozen=True)
class Tile:
    owner: Optional[int]  # None packs all visible owners at these coordinates.
    x: int
    y: int


def sprite_tiles(plane, width_bytes, height, address, transparent, *, group_owners=False):
    """Return complete 16x16 8-bit patterns keyed by owner and aligned screen position.

    address(byte_x, y) maps screen coordinates to a plane index. A previous key
    absent from this set must be hidden. Palette black may be fully opaque.
    group_owners packs all surviving samples in an aligned square into one slot.
    """
    if not 0 <= transparent <= 255:
        raise ValueError("invalid transparency index")
    tiles = {}
    blank = bytes([transparent]) * 256
    for y in range(height):
        for bx in range(width_bytes):
            row = plane.rows[address(bx, y)]
            for i, value in enumerate(row):
                owner = value >> 8
                if owner == SCENERY:
                    continue
                colour = value & 255
                if colour == transparent:
                    raise ValueError("figure uses sprite transparency index")
                x = bx*8 + i
                key = Tile(None if group_owners else owner, x & ~15, y & ~15)
                if key not in tiles:
                    tiles[key] = bytearray(blank)
                tiles[key][(y & 15)*16 + (x & 15)] = colour
    return tiles


def sprite_changes(previous, current):
    """Publish altered patterns and explicitly disable every vanished sprite."""
    uploads = {key: value for key, value in current.items() if previous.get(key) != value}
    return uploads, previous.keys() - current.keys()
