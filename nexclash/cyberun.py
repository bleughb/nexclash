"""Build Cyberun sprite art from the player's 48K image.

Feasibility component. Pose coordinates start at the top left. The native art
reader advances from the bottom row. Palette index 0 is transparent. Index 1
can select any opaque ink, including black.
"""
from dataclasses import dataclass


def word(memory, address):
    return memory[address] | memory[address + 1] << 8


def packed_pattern(rows, left, top):
    """Pack a 16 by 16 tile, padding its right and bottom edges."""
    data = bytearray(128)
    for y, row in enumerate(rows[top:top + 16]):
        for x in range(16):
            bit = left + x
            if bit // 8 < len(row) and row[bit // 8] & (128 >> (bit % 8)):
                data[y * 8 + x // 2] |= 16 if x % 2 == 0 else 1
    return bytes(data)


@dataclass
class Pose:
    address: int
    width: int  # native bytes per row
    height: int
    tiles: dict

    def row(self, atlas, offset):
        """Read one native image byte back from the hardware patterns."""
        if not 0 <= offset < self.width * self.height:
            raise IndexError(offset)
        row, col = divmod(offset, self.width)
        y = self.height - 1 - row
        pattern = atlas.patterns[self.tiles[col // 2, y // 16]]
        index = (y % 16) * 8 + (col % 2) * 4
        value = 0
        for pair in pattern[index:index + 4]:
            value = (value << 2) | ((pair >> 4) << 1) | (pair & 1)
        return value


# Half-open spans of 16-bit pointers used by ADBE / A19F. The small direct
# entries in AF3F..AF54 also feed the extra rectangle call at C0BB.
OBJECT_TABLES = ((0xaf7b, 0xafd7), (0x9894, 0x98d8), (0x98fa, 0x990a),
                 (0xb936, 0xb93a), (0xaf3f, 0xaf55))


class Atlas:
    def __init__(self):
        self.poses = {}
        self.by_byte = {}
        self.patterns = []
        self._ids = {}

    def add(self, key, address, rows):
        width, height = len(rows[0]), len(rows)
        if not width or any(len(row) != width for row in rows):
            raise ValueError("non-rectangular figure")
        top_down = rows[::-1]
        tiles = {}
        for y in range(0, height, 16):
            for x in range(0, width * 8, 16):
                pattern = packed_pattern(top_down, x, y)
                if pattern not in self._ids:
                    self._ids[pattern] = len(self.patterns)
                    self.patterns.append(pattern)
                tiles[x // 16, y // 16] = self._ids[pattern]
        pose = Pose(address, width, height, tiles)
        self.poses[key] = pose
        return pose

    @classmethod
    def objects(cls, memory):
        if len(memory) != 65536 or bytes(memory[0xadbe:0xadc8]) != bytes.fromhex('dd4e000600213daf0909'):
            raise ValueError("expected Cyberun's 48K figure table reader")
        atlas = cls()
        headers = {word(memory, a) for lo, hi in OBJECT_TABLES for a in range(lo, hi, 2)}
        for header in sorted(headers):
            width, height = memory[header:header + 2]
            if not 1 <= width <= 6 or not 1 <= height <= 64:
                raise ValueError(f"invalid figure at {header:04x}")
            start = header + 2
            end = start + width * height
            pose = atlas.add(header, start, [memory[i:i + width] for i in range(start, end, width)])
            for address in range(start, end):
                if address in atlas.by_byte:
                    raise ValueError(f"overlapping figure definitions at {address:04x}")
                atlas.by_byte[address] = pose, address - start
        return atlas


def ship_image(memory, parts, cargo, extension):
    """Compose the writable ship picture from retail art for a known configuration.

    Starts with a cleared workspace as at DD41. The caller supplies the fitted
    slot mask, carried cargo ID (or None), and the C905 centre-strip height.
    """
    if not 0 <= parts <= 511 or (cargo is not None and not 0 <= cargo < 9) or not 0 <= extension <= 18:
        raise ValueError("invalid ship configuration")
    base = 0xf6b9
    image = bytearray(0xf800 - base)
    image[0xf755-base:0xf755-base+84] = memory[0xc891:0xc891+84]
    for slot in range(9):
        if not parts & (1 << slot):
            continue
        header = word(memory, 0xaf95 + slot * 2)
        dest = word(memory, 0xafd7 + slot * 2) - base
        width, height = memory[header:header + 2]
        pixels = header + 2
        mask = pixels + width * height
        for y in range(height):
            for x in range(width):
                index = dest + 6 * y + x
                offset = width * y + x
                if memory[mask] != 255:
                    image[index] &= memory[mask + offset]
                image[index] |= memory[pixels + offset]
    if cargo is not None:
        header = word(memory, 0xaf7b + 2 * cargo)
        width, height = memory[header:header + 2]
        for y in range(height):
            for x in range(width):
                value = memory[header + 2 + y * width + x]
                image[y*6 + x+1] ^= value >> 4
                image[y*6 + x+2] ^= (value << 4) & 255
    for y in range(extension):
        image[y*6+2:y*6+4] = memory[0x7721+y*2:0x7723+y*2]
    return bytes(image)


def _trim(rows):
    """Trim empty edges. In a fragment, bit 0 is the leftmost pixel."""
    occupied = [y for y, row in enumerate(rows) if row]
    if not occupied:
        return ()
    rows = rows[occupied[0]:occupied[-1] + 1]
    left = min((row & -row).bit_length() - 1 for row in rows if row)
    return tuple(row >> left for row in rows)


def _mirror(row, width):
    return int(f'{row:0{width}b}'[::-1], 2)


def _fragments(rows, width):
    for side in (16, 8, 4, 2):
        mask = (1 << side) - 1
        for y in range(0, len(rows), max(2, side // 2)):
            for x in range(0, width, min(side, 8)):
                tile = [(row >> x) & mask for row in rows[y:y + side]]
                if any(tile):
                    yield _trim(tile)
                    yield _trim([_mirror(row, side) for row in tile])


def _native_rows(data, width):
    return [int.from_bytes(data[i:i + width], 'big')
            for i in range(0, len(data), width)]


def _ship_fragments(memory, parts, cargo):
    native = _native_rows(ship_image(memory, parts, cargo, 0)[:318], 6)
    yield from _fragments(native[::-1], 48)
    height = 14
    for slot in range(9):
        if parts & (1 << slot):
            header = word(memory, 0xaf95 + 2 * slot)
            height = max(height, memory[header - 1])
    start = 40 - height
    if cargo is not None:
        start = 0
        height += 5
    if parts & 256:
        height += 11
    yield from _fragments(native[start:start + height][::-1], 48)


def _effect_fragments(memory):
    for key in range(14, 19):
        address = word(memory, 0xaf3d + key * 2)
        width = 2 if key <= 16 else 4
        size = width * memory[address]
        rows = _native_rows(memory[address + 1:address + 1 + size], width)
        yield from _fragments(rows[::-1], width * 8)
    for strip in range(6):
        address = word(memory, 0xb8cf + strip * 2)
        rows = []
        for y in range(memory[address]):
            start = address + 1 + 2 * y
            rows.append(int.from_bytes(bytes(memory[start:start + 2]) * 4, 'big'))
        yield from _fragments(rows[::-1], 64)
    for start in (0xb3da, 0xb3e2):
        yield from _fragments(_native_rows(memory[start:start + 8], 8), 64)


def _fade_fragments(memory, rows, width):
    """Model the bottom-up byte rotation at the four native even shifts."""
    for shift in (0, 2, 4, 6):
        for stage in range(1, 8):
            stripe = memory[0xa2fa + stage]
            faded = []
            for row in rows:
                mask = 0
                for _ in range(width + bool(shift)):
                    mask = (mask << 8) | stripe
                    stripe = (stripe >> 1) | ((stripe & 1) << 7)
                if shift:
                    mask >>= 8 - shift
                faded.append(_mirror(row & mask, width * 8))
            faded.reverse()
            for side in (16, 8):
                for y in range(0, len(faded), side):
                    for x in range(0, width * 8, side):
                        shape = _trim([(r >> x) & ((1 << side) - 1)
                                       for r in faded[y:y + side]])
                        if shape:
                            yield shape


def fragment_bank(memory, ship_configs, capacity=12288):
    """Build the bank for the feasibility publisher, ordered by shape ID.

    Each key is a top-down tuple with low bits at the left. Each value is the
    128-byte 4-bit Next pattern. Supply (fitted slot mask, cargo ID or None)
    pairs for the ship configurations in scope. The default bank uses pages
    32 through 223 on a 2 MB Next. Call once when preparing the game image.
    """
    from collections import Counter

    atlas = Atlas.objects(memory)
    shapes = {_trim([row]) for row in range(1, 256)}
    fades = Counter()
    for pose in atlas.poses.values():
        size = pose.width * pose.height
        rows = _native_rows(memory[pose.address:pose.address + size], pose.width)
        shapes.update(_fragments(rows[::-1], pose.width * 8))
        fades.update(_fade_fragments(memory, rows, pose.width))
    for parts, cargo in ship_configs:
        shapes.update(_ship_fragments(memory, parts, cargo))
    shapes.update(_effect_fragments(memory))
    if len(shapes) > capacity:
        raise ValueError(f'{len(shapes)} base fragments exceed capacity {capacity}')
    ranked = sorted(fades.keys() - shapes, key=lambda s: (
        -fades[s], -sum(row.bit_count() for row in s), s))
    shapes.update(ranked[:capacity - len(shapes)])
    bank = {}
    for shape in sorted(shapes):
        rows = [_mirror(row, 16).to_bytes(2, 'big') for row in shape]
        bank[shape] = packed_pattern(rows, 0, 0)
    return bank
