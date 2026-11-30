"""48K and 128K PAL contention tables for Hysteria's native screen writers.

Durations are in 3.5 MHz T states. Each table is indexed by the beam phase
at entry. Compose two durations at the phase left by the first routine.
"""

import sys
from array import array
from functools import lru_cache

BANK = 16384


def _then(first, second):
    if isinstance(second, int):
        if isinstance(first, int):
            return first + second
        return [n + second for n in first]
    if isinstance(first, int):
        start = first % len(second)
        return [first + n for n in second[start:] + second[:start]]
    return [n + second[(phase + n) % len(second)] for phase, n in enumerate(first)]


def _sequence(*parts):
    duration = 0
    for part in parts:
        duration = _then(duration, part)
    return duration


def _repeat(part, count):
    duration = 0
    while count:
        if count & 1:
            duration = _then(duration, part)
        count //= 2
        if count:
            part = _then(part, part)
    return duration


def _words(values):
    data = array('H', values)
    if sys.byteorder != 'little':
        data.byteswap()
    return data.tobytes()


def _background(hold):
    push = _sequence(5, hold, 3, hold, 3)
    row = _sequence(6, _repeat(push, 14), 4)
    band = _sequence(7, _repeat(_sequence(row, 13), 7), row, 8, 15)
    # Starting at $DE, four ADD A,32 instructions carry only on the second.
    bands = [_sequence(band, branch, 4, jump)
             for branch, jump in [(22, 12), (12, 12), (22, 12), (22, 7)]]
    sky = _sequence(64, *bands, 30)
    ldi = _sequence(11, hold, 3, hold, 1, hold, 1)
    middle = _sequence(67, _repeat(_sequence(32, _repeat(ldi, 27), 10), 56), 30)
    return _words(n - 32604 for n in _then(sky, middle))


def _foreground(hold, line_ticks):
    # Stack stores in 16 rows of 14 words. The eighth row crosses a band.
    word = _sequence(8, hold, 3, hold)
    row = _sequence(hold, 3, hold, _repeat(word, 13))
    ground = _sequence(row, _repeat(_sequence(116, row), 7),
                       171, row, _repeat(_sequence(116, row), 7))
    ground_cost = 16 * (3 + 13 * 11) + 14 * 116 + 171

    # Two- and three-byte XOR masks use alternating reads and writes.
    pair = _sequence(21, hold, 15, hold)
    def masked(count):
        return _sequence(hold, 15, hold, _repeat(pair, count))

    # Each of the four scenery glyphs makes eight accesses.
    glyph = _sequence(hold, 11, hold, _repeat(_sequence(21, hold, 11, hold), 3))
    gaps = (188, 108, 123, 91)
    decoration = _sequence(*(_sequence(gap, glyph) for gap in gaps))
    glyph_cost = 11 + 3 * (21 + 11)

    tiles, directories = {}, {}
    for name, timing, base in [('ground', ground, ground_cost),
                               ('w2', masked(3), 15 + 3 * 36),
                               ('w3', masked(5), 15 + 5 * 36),
                               ('decoration', decoration, sum(gaps) + 4 * glyph_cost)]:
        directories['dir_' + name] = _directory(timing, base, line_ticks, tiles)
    return directories, b''.join(tiles)


def _directory(timing, base, line_ticks, tiles):
    # 48K pages use the high phase byte. The 128K directory uses complete
    # raster lines. The active display ends before native line 256.
    width = 256 if line_ticks == 224 else line_ticks
    indices = []
    for page in range(256):
        start = page * width
        tile = _words(n - base for n in timing[start:start + width]).ljust(512, b'\0')
        indices.append(tiles.setdefault(tile, len(tiles)))
    return bytes(indices)


def _sampled_effect(hold):
    # One row of $A184 has six groups of two reads and one write. The BC
    # destination crosses a screen band after each fourth row.
    byte = _sequence(hold, 27, hold, 11, hold)
    row = _sequence(_repeat(_sequence(byte, 25), 5), byte)
    # The final access of a row starts 353 T states after its first.
    group = _sequence(_repeat(_sequence(row, 425 - 353), 3), row)
    return _sequence(93, group, 447 - 353, group, 457 - 353,
                     group, 457 - 353, group, 7018 - (6554 + 353))


@lru_cache(maxsize=2)
def tables(retail=True):
    lines, line_ticks, paper = (312, 224, 64) if retail else (311, 228, 63)
    hold = [0] * (lines * line_ticks)
    for y in range(192):
        start = (paper + y) * line_ticks - 2
        for x in range(128):
            hold[start + x] = min((0, 0, 6, 5, 4, 3, 2, 1)[x % 8], 128 - x)
    directories, foreground = _foreground(hold, line_ticks)
    if len(foreground) > 3 * BANK:
        raise ValueError("Hysteria foreground tables exceed banks 11 through 13")
    banks = {}
    for first_bank, data in ((100, _background(hold)), (11, foreground)):
        for pos in range(0, len(data), BANK):
            banks[first_bank + pos // BANK] = data[pos:pos + BANK].ljust(BANK, b'\0')
    # Keep the top banks free for the NXC menu. The effect's first 64
    # tiles are in banks 8 and 9. Bank 10 contains the startup stub.
    tiles = {}
    indices = _directory(_sampled_effect(hold), 7018, line_ticks, tiles)
    directories['dir_effect'] = bytes(i if i < 64 else i + 128 for i in indices)
    data = b''.join(tiles)
    if len(data) > 3 * BANK:
        raise ValueError("Hysteria effect tables exceed banks 8, 9 and 14")
    for offset in range(0, len(data), BANK):
        bank = (8, 9, 14)[offset // BANK]
        banks[bank] = data[offset:offset + BANK].ljust(BANK, b'\0')
    return directories, banks
