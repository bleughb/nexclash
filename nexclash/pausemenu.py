"""The shared G+H in-game menu (asm/pause/runtime.inc, docs/PAUSE-MENU.md), engine side: the two pictures an engine
writes for the runtime, the runtime's own unpacking in Python, and a keyboard script for an engine's menu cases.
Nothing here knows a game: the labels come from the engine.

    pictures(labels)    -> ((Home packed, its 6,912 bytes), (Options packed, its bytes))
    unpack(packed)      -> the 6,912 bytes runtime.inc's draw makes of a packed picture
    keyboard(script)    -> f(port high byte) for a hook machine's keyboard reads

The layout is the one the runtime's Options page expects: the trainers' lines on rows 8, 11, 14 ... from column 3,
each line's ON / OFF drawn by the engine's draw_settings at column 25 of its row (STATE_COLUMN).
"""
from pathlib import Path

FONT = Path(__file__).resolve().parent.parent / 'asm' / 'pause' / 'art' / 'menu-font.bin'
STATE_COLUMN = 25
KEYS = {'g': (0xFD, 4), 'h': (0xBF, 4), 'enter': (0xBF, 0), '1': (0xF7, 0), '2': (0xF7, 1), '3': (0xF7, 2),
        '4': (0xF7, 3), '5': (0xF7, 4)}


def trainer_rows(n):
    """The rows Options uses for n trainers."""
    return tuple(8 + 3 * i for i in range(n))


def screen(font, title, lines):
    """A screen in the shared menu's layout: a panel, the title on row 4, each (row, text, attribute) from column 3.
    The font is menu-font.bin: 8 bytes a glyph from space. -> (packed, the 6,912 bytes). Packed as runtime.inc's
    draw reads it: a byte below 128 = that many + 1 literal bytes follow; 128 or more = the next byte (it & 127) + 1
    times."""
    scr = bytearray(6912)
    for row in range(2, 22):
        scr[6144 + row * 32 + 1:6144 + row * 32 + 31] = bytes((0o17,)) * 30
    for row, text, attr in [(4, title, 0o16)] + list(lines):
        if 3 + len(text) > 31:
            raise ValueError('menu line too long: %r' % text)
        for i, ch in enumerate(text):
            g = ord(ch) - 32
            if not 0 <= g < len(font) // 8:
                raise ValueError('no glyph for %r in the menu font' % ch)
            col = 3 + i
            scr[6144 + row * 32 + col] = attr
            for j in range(8):
                y = row * 8 + j
                scr[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | col] = font[g * 8 + j]
    out = bytearray()
    i = 0
    while i < 6912:
        n = 1
        while n < 128 and i + n < 6912 and scr[i + n] == scr[i]:
            n += 1
        if n >= 3:
            out += bytes((127 + n, scr[i]))
            i += n
            continue
        j = i + 1
        while j < 6912 and j - i < 128 and not (j + 2 < 6912 and scr[j] == scr[j + 1] == scr[j + 2]):
            j += 1
        out += bytes((j - i - 1,)) + scr[i:j]
        i = j
    return bytes(out), bytes(scr)


def pictures(title, paused, resume, options, head, trainers, back, resume2):
    """The Home and Options pictures from an engine's labels (one language's)."""
    font = FONT.read_bytes()
    home = screen(font, title, [(7, paused, 0o15), (13, resume, 0o17), (15, options, 0o17)])
    opts = screen(font, head, [(r, t, 0o17) for r, t in zip(trainer_rows(len(trainers)), trainers)]
                  + [(17 + 3 * max(0, len(trainers) - 3), back, 0o17), (19 + 3 * max(0, len(trainers) - 3), resume2, 0o17)])
    return home, opts


def unpack(packed):
    """runtime.inc's draw, in Python: -> the bytes a packed picture gives."""
    out = bytearray()
    i = 0
    while i < len(packed):
        n = (packed[i] & 127) + 1
        if packed[i] & 128:
            out += bytes((packed[i + 1],)) * n
            i += 2
        else:
            out += packed[i + 1:i + 1 + n]
            i += 1 + n
    return bytes(out)


def keyboard(script, hold=64):
    """A keyboard for a hook machine: each entry of script (the keys held, a tuple of KEYS names) lasts `hold` reads
    of a half-row; then no key."""
    n = [0]

    def read(high):
        k = n[0] // hold
        n[0] += 1
        v = 0xFF
        for key in (script[k] if k < len(script) else ()):
            row, bit = KEYS[key]
            if high == row:
                v &= ~(1 << bit) & 0xFF
        return v
    return read


def selfcheck():
    """A picture unpacks to itself; every glyph in the font; a long line refused."""
    (hp, hs), (op, os_) = pictures('TITLE', 'PAUSED', 'ENTER   RESUME', '2       OPTIONS', 'OPTIONS',
                                   ('3 ONE', '4 TWO'), '1  BACK', 'ENTER  RESUME')
    assert unpack(hp) == hs and unpack(op) == os_ and len(hs) == 6912
    try:
        screen(FONT.read_bytes(), 'X' * 40, [])
    except ValueError:
        pass
    else:
        raise AssertionError('a long line was not refused')
    return True


if __name__ == '__main__':
    print('pausemenu selfcheck:', selfcheck())
