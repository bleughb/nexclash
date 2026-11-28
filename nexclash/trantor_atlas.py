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
            banks[FIRST_PAGE // 2 + 2 * pose + mirror] = bytes(bank)
    return banks
