"""Owner-plane sprites, the verifier side: what the sprite layer must show and what it does show.

An owner plane is screen-shaped (6,144 bytes, a bit a pixel, the ULA bitmap's byte order): a set bit marks a pixel a
figure owns. Engines that copy owned pixels into 4-bit sprite patterns over 16 x 16 cells (La Abadia del Crimen, the
reworked Fairlight) show, for every owned pixel, 2 where the screen pixel is ink and 1 where it is paper; every other
pixel of their sprites is transparent (0).

    expected_layer(own, screen, lines=192) -> {(x, y): 1 | 2}
    sprite_layer(attrs, pattern, visible=True, lines=192, problems=None) -> {(x, y): colour}

attrs: the 128 sprites' five attribute bytes (hooklib.NextModel.attrs); pattern: the 16K pattern memory. Sprite
coordinates are the hardware's (the screen's top left at 32, 32); a 4-bit sprite's colour is its pattern value plus
16 x its palette offset. sprite_layer reports in `problems` a sprite that is not a 4-bit pattern and two sprites
showing one pixel (cells never overlap).
"""


def line_of(off):
    """The screen line of a ULA bitmap offset (0-6143)."""
    return ((off >> 8) & 7) | ((off >> 2) & 0x38) | ((off >> 5) & 0xC0)


def expected_layer(own, screen, lines=192):
    """{(x, y): 1 paper | 2 ink} for every owned pixel on lines 0 .. lines-1."""
    out = {}
    for off in range(6144):
        o = own[off]
        if not o:
            continue
        y = line_of(off)
        if y >= lines:
            continue
        x, b = (off & 31) * 8, screen[off]
        for k in range(8):
            if o & (0x80 >> k):
                out[(x + k, y)] = 2 if b & (0x80 >> k) else 1
    return out


def sprite_layer(attrs, pattern, visible=True, lines=192, problems=None):
    """{(x, y): colour} the sprites show on the screen's lines 0 .. lines-1: colour 0 transparent, sprite 0 behind."""
    out = {}
    if not visible:
        return out
    for n in range(127, -1, -1):
        a = attrs[n]
        if not a[3] & 0x80:
            continue
        if not (a[3] & 0x40 and a[4] & 0x80):
            if problems is not None:
                problems.append('sprite %d is not a 4-bit pattern' % n)
            continue
        x0, y0 = (a[0] | (a[2] & 1) << 8) - 32, (a[1] | (a[4] & 1) << 8) - 32
        at = (a[3] & 63) << 8 | (a[4] >> 6 & 1) << 7
        for py in range(16):
            for px in range(16):
                v = pattern[at + py * 8 + px // 2]
                v = v >> 4 if px % 2 == 0 else v & 15
                if v and 0 <= x0 + px < 256 and 0 <= y0 + py < lines:
                    if problems is not None and (x0 + px, y0 + py) in out:
                        problems.append('two sprites on one pixel')
                    out[(x0 + px, y0 + py)] = v + (a[2] >> 4) * 16
    return out


def selfcheck():
    """A sprite made by hand shows the pixels expected_layer asks for; a second on the same cell is reported. ->
    [problems]."""
    bad = []
    own, screen = bytearray(6144), bytearray(6144)
    own[0], screen[0] = 0xC0, 0x80                  # line 0: pixel 0 owned ink, pixel 1 owned paper
    want = expected_layer(own, screen)
    if want != {(0, 0): 2, (1, 0): 1}:
        bad.append('expected_layer %s' % want)
    attrs = [[0] * 5 for _ in range(128)]
    pattern = bytearray(16384)
    attrs[3] = [32, 32, 0, 0xC0 | 1, 0x80 | 0x40]    # sprite 3: pattern slot 1, second half
    pattern[(1 << 8) | 128] = 0x21
    got = sprite_layer(attrs, pattern)
    if got != want:
        bad.append('sprite_layer %s' % got)
    attrs[4] = list(attrs[3])
    problems = []
    sprite_layer(attrs, pattern, problems=problems)
    if 'two sprites on one pixel' not in problems:
        bad.append('two sprites on one pixel not reported')
    return bad


if __name__ == '__main__':
    print('spritecells selfcheck:', selfcheck() or 'OK')
