"""Figure shapes: enclosed paper, outlines, 4-bit patterns from pixel sets.

Shared pool: moved here from the game module that first wrote it, so no game imports another game. Nothing here
knows a game by name.
"""


def enclosed_mask(rows, w=16):
    """rows (ints, w bits, bit w-1 = leftmost) -> per row the bits of paper enclosed by ink
    (not reachable from outside the box through paper, 4-connected)."""
    h = len(rows)
    ink = lambda x, y: rows[y] >> (w - 1 - x) & 1
    seen = set()
    st = [(x, y) for x in range(-1, w + 1) for y in (-1, h)] + [(x, y) for y in range(h) for x in (-1, w)]
    seen.update(st)
    while st:
        x, y = st.pop()
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if -1 <= q[0] <= w and -1 <= q[1] <= h and q not in seen:
                if 0 <= q[0] < w and 0 <= q[1] < h and ink(*q):
                    continue
                seen.add(q)
                st.append(q)
    out = []
    for y in range(h):
        m = 0
        for x in range(w):
            if not ink(x, y) and (x, y) not in seen:
                m |= 1 << (w - 1 - x)
        out.append(m)
    return out


def _shape(ink, Wd, Hd, outline=True):
    """ink: set of (x, y) in a Wd x Hd box -> {(x, y): code} 1 ink, 2 enclosed paper, 3 outline."""
    out = {p: 1 for p in ink}
    ext = set()
    todo = [(x, y) for x in range(Wd) for y in (0, Hd - 1)] + [(x, y) for y in range(Hd) for x in (0, Wd - 1)]
    while todo:
        p = todo.pop()
        if p in ext or p in ink or not (0 <= p[0] < Wd and 0 <= p[1] < Hd):
            continue
        ext.add(p)
        x, y = p
        todo += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    for x in range(Wd):
        for y in range(Hd):
            if (x, y) not in ink and (x, y) not in ext:
                out[(x, y)] = 2
    if outline and len(ink) >= 12:
        solid = set(out)
        for (x, y) in list(ext):
            if any((x + dx, y + dy) in solid for dx in (-1, 0, 1) for dy in (-1, 0, 1)):
                out[(x, y)] = 3
    return out


def patterns(img, cols, rows):
    """{(x, y): nibble} -> 4-bit patterns, row-major tiles."""
    out = bytearray()
    for tr in range(rows):
        for tc in range(cols):
            for y in range(16):
                for x in range(0, 16, 2):
                    a = img.get((16 * tc + x, 16 * tr + y), 0)
                    b = img.get((16 * tc + x + 1, 16 * tr + y), 0)
                    out.append(a << 4 | b)
    return bytes(out)
