"""Prepare 16-pixel-wide player strips from the Go! snapshot.

Each strip holds 96 rows: 16 transparent above and below the 64-row pose.
A tile can select a 16-row window at any vertical phase. The first 1536
bytes describe its ownership tags and the following 768 are hardware pixels.
"""

FIRST_PAGE = 88
STRIDE = 0xA00
POSES = 18


def player_byte(value, left_mask):
    if not value:
        return bytes(8)
    if left_mask:
        preserve = (0xFF << (value.bit_length() + 2)) & 0xFF
    else:
        low = value & -value
        preserve = low // 4 - 1 if low >= 16 else 0
    cover = value | (255 ^ preserve)
    return bytes(3 if value & bit else 2 if cover & bit else 0
                 for bit in (128, 64, 32, 16, 8, 4, 2, 1))


def build(read):
    banks = {}
    for pose in range(POSES):
        entry = 0xD4D9 + pose * 3
        source = read(entry) | (read(entry + 1) << 8)
        if source != 0x9700 + 320 * pose:
            raise ValueError('unexpected Trantor pose directory')
        for mirror in (0, 1):
            rows = []
            for y in range(64):
                parts = []
                for x in range(5):
                    value = read(source + 5 * y + x)
                    if mirror:
                        value = int(f'{value:08b}'[::-1], 2)
                    parts.append(player_byte(value, x >= 3 if mirror else x < 2))
                rows.append(bytes(8) + b''.join(parts[::-1] if mirror else parts) + bytes(8))
            bank = bytearray(16384)
            for col in range(6):
                tags = bytes(256) + b''.join(r[8*col:8*col + 16] for r in rows) + bytes(256)
                colours = (0, 0, 1, 15)
                pixels = bytes(colours[a] << 4 | colours[b] for a, b in zip(tags[::2], tags[1::2]))
                start = (col // 3) * 8192 + (col % 3) * STRIDE
                bank[start:start + len(tags)] = tags
                bank[start + len(tags):start + len(tags) + len(pixels)] = pixels
            # Guards for painting directly from the strips. The last strip on
            # each page ends at 0x1d00, leaving the run-time comparisons room.
            bank[0x1d00:0x1e40] = bytes(read(source+i) for i in range(320))
            bank[0x3d00:0x3e00] = bytes(int(f'{x:08b}'[::-1], 2) for x in range(256))
            for i, left in enumerate((True, False)):
                masks = [sum(128 >> k for k, tag in enumerate(player_byte(x, left)) if not tag)
                         for x in range(256)]
                bank[0x3e00+256*i:0x3f00+256*i] = bytes(masks)
            banks[FIRST_PAGE // 2 + 2 * pose + mirror] = bytes(bank)
    return banks


def object_times(read):
    """Original draw and erase costs for each frame, direction and shift."""
    table = bytearray()
    for frame in range(256):
        source = 0xeef7 + 5 * frame
        width, height = read(source), read(source + 1)
        for mirror in (0, 1):
            for shift in range(8):
                if 28 <= frame < 32:
                    ticks = 56500 + 600 * mirror
                else:
                    ticks = (2100 + 84 * width * height + 435 * height
                             + mirror * height * (88 * width + 115)
                             + shift * height * (89 * (width + 1) + 24)
                             + 490 * (width + 1) * (height // 8 + 1))
                table.extend(min(65535, round(ticks / 14)).to_bytes(2, 'little'))
    return bytes(table)
