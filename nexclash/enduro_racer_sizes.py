"""Enduro Racer, "Enhanced movement" on a Next with 2 MB: every thing beside and on the road in one series of sizes, each about 7 % smaller than the one
before, all of them shrunk from its largest painting (games/enduro_racer.md). The game has six to nine sizes, 20 to 30 % apart; with even movement that is
what the eye catches.

How it is shrunk: what the outline goes round is made smaller by area, each dot with a colour that is really there; the outline is drawn again, one black
dot wide at every size, where the painting has one."""
import math
import struct

import numpy as np

STEP, FINE = 1.07, 12                                 # a dot of a smaller picture is looked at in FINE x FINE places
PAGE, FIRST, LAST = 8192, 96, 223                     # the second megabyte's pages
# the game's own sizes, the largest first: up to which distance (this one not), and how far the thing's middle is from the picture's left (0x9791 on; the
# riders' and the vehicles' limits are in their routine, their middle is the picture's)
SCENERY = {
    'B4C0': ((10, 29), (17, 24), (25, 19), (37, 14), (49, 11), (65, 9)),
    'B306': ((8, 10), (14, 8), (20, 6), (31, 5), (42, 4), (56, 4), (74, 3), (97, 3), (128, 2)),
    'C1BF': ((3, 11), (6, 8), (12, 6), (19, 6), (27, 4), (33, 3), (50, 3)),
    'BDA8': ((11, 23), (18, 18), (26, 14), (36, 11), (49, 8), (65, 7), (86, 6)),
    'C27B': ((11, 18), (18, 14), (26, 12), (36, 10), (49, 8), (65, 6), (86, 5), (111, 4), (128, 3)),
    'C84F': ((9, 100), (16, 80), (23, 64), (32, 48), (44, 40), (59, 32), (77, 24), (106, 18)),
    'B702': ((11, 27), (18, 21), (26, 17), (36, 14), (49, 12), (65, 7), (86, 5), (111, 4)),
    '6D34': ((11, 32), (18, 26), (26, 21), (36, 19), (49, 14), (65, 11), (85, 9), (111, 7)),
}
FIGURES = (5, 11, 18, 26, 36, 55, 80)
RIDERS, JEEPS = ('D28B', 'D49A', 'D6DE', 'DC9B'), ('CEEE',)
JUMP = 'D28B'                                         # a rider far off who jumps: this picture, one size larger than its distance has
# the tables' page: a curve of 256 a series (by twice the distance + 2, scenery + 3: which size), the sizes (8 bytes each: page, place, dots a row, rows,
# twice how far the middle is to the right of the picture's own), the series (4 each: its sizes' place, pages a set of colours, 0), the pictures (4 each,
# in the order of the painted tables: series from 1 on, 0 none; twice how far the thing's middle is to the right of the picture's; from which key on it is
# a jump's, and then its series), how it is all laid out (FORM); the page behind it: 256 bytes a set of colours, then pictures
T_SIZE, T_SERIES, T_WHO, T_FORM = 0x0E00, 0x1800, 0x1840, 0x1A40       # not-address: in the tables' page


def heights(top, least):
    """The rows of a series, the painting's own first"""
    out = [top]
    while out[-1] > least:
        out.append(max(least, min(out[-1] - 1, round(out[-1] / STEP))))
    return out


def around(a, corners=False):
    """The dots beside those of a: up, down, left, right, and over the corners"""
    p = np.pad(a, 1)
    out = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    if corners:
        out |= p[:-2, :-2] | p[:-2, 2:] | p[2:, :-2] | p[2:, 2:]
    return out


def parts(a):
    """The parts of a that hang together, over corners too: a number a dot, from 1 on"""
    out, n = np.zeros(a.shape, int), 0
    for y, x in zip(*np.where(a)):
        if out[y, x]:
            continue
        n += 1
        todo = [(y, x)]
        out[y, x] = n
        while todo:
            r, c = todo.pop()
            for v in range(max(0, r - 1), min(a.shape[0], r + 2)):
                for w in range(max(0, c - 1), min(a.shape[1], c + 2)):
                    if a[v, w] and not out[v, w]:
                        out[v, w] = n
                        todo.append((v, w))
    return out


class Painting(object):
    """The largest picture of a thing: a number a dot, 0 see-through. colours: number -> RGB"""

    def __init__(self, dots, colours):
        self.colours = np.array([c or (0, 0, 0) for c in colours], float)
        self.black = np.array([i > 0 and not sum(c or (1,)) for i, c in enumerate(colours)])
        self.ink = int(np.where(self.black)[0][0])
        c = np.where(dots.any(0))[0]
        self.dots, self.middle = dots[:, c[0]:c[-1] + 1], dots.shape[1] / 2 - c[0]       # the middle of the game's picture, from the left
        on, dark = self.dots > 0, self.black[self.dots]
        lit = on & ~dark
        self.line = dark & around(~np.pad(on, 1), True)[1:-1, 1:-1] & around(lit, True)
        self.inside = on & ~self.line
        self.whole = parts(on).max() == 1
        self.bare = lit & around(np.pad(~on, 1, constant_values=True))[1:-1, 1:-1]       # no outline there in the painting

    def series(self, least):
        """Every size, the painting first -> [(dots, twice the place of the game's middle from the left)]"""
        out = []
        for h in heights(len(self.dots), least):
            out.append(self.shrunk(h, out[-1][0] if out else None))
        return out

    def shrunk(self, h, before):
        """One size. before: the next larger one: what is gone there does not come back"""
        rows, cols = self.dots.shape
        if h == rows:
            return self.dots, round(2 * self.middle)
        s = (h - 2) / (rows - 2)
        w = max(3, round((cols - 2) * s) + 2)
        sx = (w - 2) / (cols - 2)
        y = np.floor(((np.arange(h * FINE) + .5) / FINE - 1) / s + 1).astype(int)
        x = np.floor(((np.arange(w * FINE) + .5) / FINE - 1) / sx + 1).astype(int)
        ok = ((y >= 0) & (y < rows))[:, None] & ((x >= 0) & (x < cols))[None]
        fine = lambda a: np.where(ok, a[np.clip(y, 0, rows - 1)][:, np.clip(x, 0, cols - 1)], 0).reshape(h, FINE, w, FINE).transpose(0, 2, 1, 3).reshape(h, w, -1)
        inside, bare, number = fine(self.inside), fine(self.bare), fine(self.dots)
        cover = inside.mean(-1)
        solid = cover >= .5
        # a part thinner than a dot must not break: where it runs through from side to side, the best covered dot of three beside each other stays
        hit = inside.reshape(h, w, FINE, FINE) > 0
        down, along = hit.any(3).mean(2) >= .75, hit.any(2).mean(2) >= .75
        p = np.pad(cover, 1)
        solid |= down & (cover > p[1:-1, :-2]) & (cover >= p[1:-1, 2:]) | along & (cover > p[:-2, 1:-1]) & (cover >= p[2:, 1:-1])
        p = np.pad(solid, 1)
        solid |= (cover > .1) & (p[:-2, 1:-1] & p[2:, 1:-1] | p[1:-1, :-2] & p[1:-1, 2:])
        there = around(before > 0, True) | (before > 0)
        r = np.minimum(((np.arange(h) + .5) * before.shape[0] / h).astype(int), before.shape[0] - 1)
        c = np.minimum(((np.arange(w) + .5) * before.shape[1] / w).astype(int), before.shape[1] - 1)
        solid &= there[r][:, c]
        which = parts(solid)
        for n in range(1, which.max() + 1):
            if (which == n).sum() < 4:
                solid[which == n] = False
        out = np.zeros((h, w), np.uint8)
        for r, c in zip(*np.where(solid)):
            of = number[r, c][inside[r, c] > 0]
            some, many = np.unique(of, return_counts=True)
            mean = (self.colours[some] * many[:, None]).sum(0) / many.sum()
            far = ((self.colours[some] - mean) ** 2 * (3, 4, 2)).sum(-1) / 9
            out[r, c] = some[(far - 2500 * many / many.sum()).argmin()]
        lit = solid & ~self.black[out]
        free = bare.sum(-1) > .25 * np.maximum(1, inside.sum(-1))                       # its painting has no outline there
        edge = ~solid & around(lit & ~free)
        out[edge] = self.ink
        if self.whole:                                # nothing loose beside it
            which = parts(out > 0)
            out[which != np.bincount(which[which > 0]).argmax()] = 0
        return out, round(2 * ((self.middle - 1) * sx + 1))


def limits(of):
    return [n for n, _ in SCENERY[of]] if of in SCENERY else FIGURES


def curve(bands, tall, rows, first=0):
    """Which size at which key. bands: up to which distance each of the game's sizes is, the first from `first` on; tall: its rows; rows: those of the
    series. The middle of a band has the game's size, between them it is even"""
    ends = (first,) + tuple(bands[:len(tall)])
    at = [(a + b - 1) / 2 for a, b in zip(ends, ends[1:])]
    out = bytearray()
    for key in range(256):
        h = math.exp(np.interp((key - 2) / 2, at, np.log(tall)))
        out.append(min(range(len(rows)), key=lambda i: abs(math.log(rows[i] / h))))
    return bytes(out)


class Sizes(object):
    """All of it from the paintings (enduro_racer_painted.Art and the colours of objects.json)"""

    def __init__(self, art, colours):
        groups = {}
        for a, (p, of) in art.pictures.items():
            groups.setdefault(of, []).append((len(p), a, p))
        self.series, self.names = {}, [of for of in sorted(SCENERY) + list(JEEPS) + list(RIDERS)]
        for of in self.names:
            own = sorted(groups[of], key=lambda g: -g[0])
            half = 2 * SCENERY[of][0][1] - own[0][2].shape[1] if of in SCENERY else 0
            painting = Painting(own[0][2], colours)
            painting.middle += half / 2
            pictures = painting.series(own[-1][0])
            rows, tall = [len(d) for d, _ in pictures], [g[0] for g in own]
            self.series[of] = dict(pictures=pictures, curve=curve(limits(of), tall, rows), own=own)
            if of == JUMP:                            # one size larger from the fourth on
                self.jump = curve(limits(of)[3:], tall[2:-1], rows, limits(of)[2])
        self.lay(art)

    def lay(self, art):
        tab, colours = bytearray(PAGE), bytearray()
        store = [bytearray()]
        at = {}

        def fit(blocks, front=0):
            """The pictures of these series into pages of their own, whole in a page, the largest first"""
            pages = [bytearray(front)]
            for of, i in sorted(((of, i) for of in blocks for i in range(len(self.series[of]['pictures']))),
                                key=lambda k: -self.series[k[0]]['pictures'][k[1]][0].size):
                d = self.series[of]['pictures'][i][0]
                page = next((p for p in pages if len(p) + d.size <= PAGE), None)
                if page is None:
                    page = bytearray()
                    pages.append(page)
                at[of, i] = next(n for n, p in enumerate(pages) if p is page), len(page)
                page += d.tobytes()
            return [bytes(p).ljust(PAGE, b'\0') for p in pages]
        jeep, rider = art.looks['jeep'], art.looks['rider']
        colours = b''.join(t.tobytes() for t in rider[1:] + jeep[1:])
        scenery, jeeps, riders = fit(sorted(SCENERY), len(colours)), fit(JEEPS), fit(RIDERS)
        scenery[0] = colours + scenery[0][len(colours):]
        # from the card: tables, scenery, a vehicle of the first colour, a rider of the player's. The other riders' four sets are made from that behind it;
        # then the vehicles', over it: the player is always there in his own size
        self.pages = [b''] + scenery + jeeps + riders
        self.count, trees = len(self.pages), FIRST + 1
        car = trees + len(scenery)
        man = car + len(jeeps)
        men = max(man + len(riders), car + len(jeep) * len(jeeps)) - len(riders)        # as if there were a first set too
        self.last = men + len(rider) * len(riders) - 1
        self.form = bytes([self.count, FIRST, man, men, len(riders), len(rider) - 1, car, car, len(jeeps), len(jeep) - 1])
        where = {of: (trees, 0) for of in SCENERY}
        where.update({of: (car, len(jeeps)) for of in JEEPS})
        where.update({of: (men, len(riders)) for of in RIDERS})
        n = 0
        curves = [self.series[of]['curve'] for of in self.names] + [self.jump]
        for i, c in enumerate(curves):
            tab[256 * i:256 * i + 256] = c
        for i, of in enumerate(self.names + [JUMP]):
            if i < len(self.names):
                self.series[of]['first'] = n
                for j, (d, middle) in enumerate(self.series[of]['pictures']):
                    p, place = at[of, j]
                    struct.pack_into('<BHBBbBB', tab, T_SIZE + 8 * n, where[of][0] + p, place, d.shape[1], d.shape[0], middle - d.shape[1], 0, 0)
                    n += 1
            struct.pack_into('<HBB', tab, T_SERIES + 4 * i, 0x8000 + T_SIZE + 8 * self.series[of]['first'], where[of][1], 0)  # not-address: the page in slot 4
        if T_SIZE + 8 * n > T_SERIES or len(curves) * 256 > T_SIZE:
            raise ValueError('sizes: %d of them, too many for their table' % n)
        for i, a in enumerate(sorted(art.pictures)):
            p, of = art.pictures[a]
            if of not in self.series:
                continue
            k = [g[1] for g in self.series[of]['own']].index(a)
            middle = 2 * SCENERY[of][k][1] - p.shape[1] if of in SCENERY else 0
            far = 2 * FIGURES[k] + 2 if of == JUMP and 2 <= k < 6 else 0
            struct.pack_into('<BbBB', tab, T_WHO + 4 * i, self.names.index(of) + 1, middle, far or 255, len(self.names) + 1 if far else 0)
        tab[T_FORM:T_FORM + len(self.form)] = self.form
        self.pages[0] = bytes(tab)
        if self.last > LAST:
            raise ValueError('sizes: pages to %d, %d is the last' % (self.last, LAST))

    def thing(self, art, own, left_out, kind, colours, turned, dist, x, y, rows):
        """What a plot of the game's looks like in its series: the game's picture `own` (its address) without its first rows, `rows` of it at x, y -> (dots,
        x, y), or None: a thing without a series"""
        if kind == 0 or art.pictures[own][1] not in self.series:
            return None
        key = 2 * min(dist, 126) + 2 + (kind == 4)
        middle, feet = self.stands(art, own, left_out, turned, x, y)
        return self.look(art, own, left_out, colours, turned, dist, key, y + rows >= 192, rows, middle, feet)

    def stands(self, art, own, left_out, turned, x, y):
        """-> twice the thing's middle, the row under its feet"""
        (tall, wide), of = art.pictures[own][0].shape, art.pictures[own][1]
        half = 2 * SCENERY[of][[g[1] for g in self.series[of]['own']].index(own)][1] if of in SCENERY else wide
        return 2 * x + (2 * wide - half if turned else half), y - left_out + tall

    def jumps(self, art, own, dist):
        """A rider larger than his distance has it: he jumps"""
        of = art.pictures[own][1]
        return of == JUMP and dist >= FIGURES[[g[1] for g in self.series[of]['own']].index(own)]

    def look(self, art, own, left_out, colours, turned, dist, key, whole, rows, middle, feet):
        """The thing with its picture `own` at `dist`, drawn as large as `key` has it, with twice its middle and its feet there -> (dots, x, y)"""
        p, of = art.pictures[own]
        d, at = self.series[of]['pictures'][(self.jump if self.jumps(art, own, dist) else self.series[of]['curve'])[key]]
        at = at if not turned else 2 * d.shape[1] - at
        behind = 0 if whole else len(p) - left_out - rows                   # rows the hill hides, under its feet
        d = colours[d[:, ::-1] if turned else d]
        return d[:max(0, len(d) - behind)], math.floor((middle - at) / 2), feet - len(d)
