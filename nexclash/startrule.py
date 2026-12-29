"""Which rule turns a picture's drawn dots into its finished ones: the search behind the automatic start-up recipes (startauto.py).

A rule is a chain of features, a bit a dot each: drawn, mask, closed place filled, beside other dots (in some directions, so many of
them), a part of the box. A table from the bits a dot has to its colour ends it: the colour most dots with those bits have. The search
adds the feature that leaves the fewest dots wrong, until none is wrong or no feature helps. What is left are single dots, counted.
"""

from . import startpics

INK, FILL = 1, 2                                    # the first two bits; the others follow as they are found
SAMPLE = 9000                                       # dots of the pictures a search begins with
FAR = (1, 2, 3, 4, 6, 126)                          # how far away the two dots of 'between' may be; the last: anywhere on the line
SETS = {'udlr': ((-1, 0), (1, 0), (0, -1), (0, 1)), 'all': tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1) if a or b),
        'ud': ((-1, 0), (1, 0)), 'lr': ((0, -1), (0, 1)), 'u': ((-1, 0),), 'd': ((1, 0),), 'l': ((0, -1),), 'r': ((0, 1),),
        'lrd': ((0, -1), (0, 1), (1, 0)), 'lru': ((0, -1), (0, 1), (-1, 0)), 'udl': ((-1, 0), (1, 0), (0, -1)), 'udr': ((-1, 0), (1, 0), (0, 1))}
COST = {'udlr': 1, 'all': 2, 'ud': 1.5, 'lr': 1.5, 'u': 1.5, 'd': 1.5, 'l': 1.5, 'r': 1.5, 'lrd': 2, 'lru': 2, 'udl': 2, 'udr': 2}


def _np():
    import numpy
    return numpy


class Sheet:
    """Pictures of one kind one above the other, so that a feature is one numpy step. Each: values (0-255), care (dots that count), ink"""
    EDGE = 9                                            # empty dots round each picture; the outermost line stays without any bit

    def __init__(self, pics):
        np = _np()
        self.pics, e = pics, self.EDGE
        self.w = max(p.val.shape[1] for p in pics) + 2 * e
        self.at, y = [], e
        for p in pics:
            self.at.append(y)
            y += p.val.shape[0] + 2 * e
        self.val, self.care, self.room = np.zeros((y, self.w), np.uint8), np.zeros((y, self.w), bool), np.zeros((y, self.w), bool)
        self.code = np.zeros((y, self.w), np.uint8)
        self.down = np.arange(y)                        # a line's place, the pictures far apart: a column ends with its picture
        self.row, self.up, self.col = (np.zeros((y, self.w), np.int16) for _ in range(3))
        for p, t in zip(pics, self.at):
            h, w = p.val.shape
            z = (slice(t, t + h), slice(e, e + w))
            self.down[t - e:] += 1000
            self.val[z], self.care[z] = p.val, p.care
            self.room[t - e + 1:t + h + e - 1, 1:w + 2 * e - 1] = True
            self.row[z], self.up[z], self.col[z] = np.arange(h)[:, None], np.arange(h)[::-1, None], np.arange(w)[None]
            self.code[z] |= p.ink.astype(np.uint8) * INK
            for q in p.fill:
                self.code[z][q] |= FILL
            for a, b in p.plug:
                self.code[z][a, b] |= FILL

    def cut(self, a, i):
        h, w = self.pics[i].val.shape
        return a[self.at[i]:self.at[i] + h, self.EDGE:self.EDGE + w]

    def wrong(self, code=None):
        """How many dots the best table leaves wrong"""
        np = _np()
        code = self.code if code is None else code
        n = np.bincount(code[self.care].astype(np.int64) << 8 | self.val[self.care], minlength=65536).reshape(256, 256)
        return int(self.care.sum() - n.max(1).sum())

    def table(self):
        np = _np()
        n = np.bincount(self.code[self.care].astype(np.int64) << 8 | self.val[self.care], minlength=65536).reshape(256, 256)
        return {int(c): int(n[c].argmax()) for c in np.flatnonzero(n.sum(1))}

    def beside(self, touch, dirs, least, none=False):
        """bool: at least `least` of the neighbours in `dirs` hold a bit of `touch` (none: hold none of them; outside the canvas counts as empty)"""
        np = _np()
        hit = (self.code & touch) != 0
        hit = ~hit if none else hit
        s = np.zeros(hit.shape, np.uint8)
        if dirs == 'all' and least == 1:                # as startpics.beside(): the dot itself too
            s += hit
        for dy, dx in SETS[dirs]:
            s += np.roll(np.roll(hit, -dy, 0), -dx, 1)
        return (s >= least) & self.room


def between(sheet, touch, far, axis):
    """bool: a dot with a bit of `touch` up to `far` dots away on both sides, on the line, in the column, or both"""
    np = _np()
    hit = (sheet.code & touch) != 0
    out = np.ones(hit.shape, bool)
    if axis != 'column':
        out &= startpics._between(hit, far)
    if axis != 'line':
        out &= startpics._between(hit.T, far, sheet.down).T
    return out


def places(ink):
    """The closed places of a drawing (4 neighbours, its margin included): [bool array]"""
    np = _np()
    p = np.pad(~ink, 1, constant_values=True)
    left, out = p.copy(), []
    h, w = p.shape
    lab = np.zeros(p.shape, np.int32)
    n = 0
    for y0, x0 in zip(*np.nonzero(left)):
        if lab[y0, x0]:
            continue
        n += 1
        todo, lab[y0, x0] = [(int(y0), int(x0))], n
        for y, x in todo:
            for a, b in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= a < h and 0 <= b < w and p[a, b] and not lab[a, b]:
                    lab[a, b] = n
                    todo.append((a, b))
        if n > 1:
            out.append(todo)
    res = []
    for todo in out:
        q = np.zeros(ink.shape, bool)
        for y, x in todo:
            q[y - 1, x - 1] = True
        res.append(q)
    return res


class Pic:
    """val: h x w colours, care: the dots that count, ink: the dots the reads give (own dots included)"""

    def __init__(self, val, care, ink, name=''):
        self.val, self.care, self.ink, self.name = val, care, ink, name
        self.fill, self.plug = [], []               # closed places that are filled; dots of our own that close a place


def fill_places(pics):
    """Which closed places are filled: those whose colour is not the one an open dot beside the drawing has, nor empty"""
    np = _np()
    count = np.zeros(256, np.int64)
    for p in pics:
        n = np.pad(p.ink, 1)
        n = (n[:-2, 1:-1] | n[2:, 1:-1] | n[1:-1, :-2] | n[1:-1, 2:]) & ~p.ink & p.care
        p.closed = places(p.ink)
        for q in p.closed:
            n &= ~q
        count += np.bincount(p.val[n], minlength=256)
    beside = int(count.argmax()) if count.any() else 0
    for p in pics:
        p.fill = []
        for q in p.closed:
            v = np.bincount(p.val[q & p.care], minlength=256)
            if v.any() and int(v.argmax()) not in (0, beside):
                p.fill.append(q)
    return beside


def plugs(pics, sheet):
    """Open places the engine fills all the same (a slit, a missing dot): a few dots of our own close each, the rest is a closed place.
    sheet: after a search. Changes pics; -> dots of our own"""
    np = _np()
    table, n = sheet.table(), 0
    lut = np.zeros(256, np.uint8)
    lut[list(table)] = list(table.values())
    inside = [v for c, v in table.items() if c & FILL and not c & INK]
    for i, p in enumerate(pics):
        code = sheet.cut(sheet.code, i)
        bad = (lut[code] != p.val) & p.care & ~p.ink
        v = inside[0] if inside else int(np.bincount(p.val[bad], minlength=256)[1:].argmax()) + 1 if bad.any() else 0
        body = (p.val == v) & ~p.ink & ~((code & FILL) != 0) & p.care
        wall = p.ink | ((code & FILL) != 0)
        for q in [r for r in _joined(body)]:
            out = np.pad(~(wall | q), 1, constant_values=True)
            open_ = (out[:-2, 1:-1] | out[2:, 1:-1] | out[1:-1, :-2] | out[1:-1, 2:]) & q
            if open_.sum() < (bad & q).sum():
                p.plug += [(int(y), int(x)) for y, x in zip(*np.nonzero(open_))]
                p.fill += [r for r in _joined(q & ~open_)]
                n += int(open_.sum())
    return n


def _joined(a):
    """The places of a bool array that hang together (4 neighbours): [bool array]"""
    np = _np()
    left, out = {(int(y), int(x)) for y, x in zip(*np.nonzero(a))}, []
    while left:
        todo, q = [left.pop()], np.zeros(a.shape, bool)
        for y, x in todo:
            q[y, x] = True
            for t in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if t in left:
                    left.discard(t)
                    todo.append(t)
        out.append(q)
    return out


def apply(sheet, step, masks=()):
    """bool: the dots of a sheet a step gives its bit"""
    np = _np()
    if step[0] == 'mask':
        hit = np.zeros(sheet.val.shape, bool)
        for i, q in enumerate(masks[step[1]]):
            sheet.cut(hit, i)[...] = q
        return hit
    if step[0] == 'box':
        return ({'row': sheet.row, 'up': sheet.up, 'col': sheet.col}[step[1]] >= step[2]) & sheet.room
    if step[0] == 'between':
        return between(sheet, *step[1:4]) & sheet.room & ((sheet.code & step[4]) == 0)
    return sheet.beside(*step[1:5]) & ((sheet.code & step[5]) == 0)


def replay(pics, steps, masks=()):
    """A rule found before on other pictures -> their sheet with its code"""
    sheet = Sheet(pics)
    for step in steps:
        if step[0] != 'fill':
            sheet.code[apply(sheet, step, masks)] |= step[-1]
    return sheet


def _known():
    """The rules met in the games so far, as chains. Without a mask: the outline of the drawing, or of the filled shape. With a mask (its bit is
    4): the mask alone; an outline round it; its own edge as the outline, alone or with one round the drawing where the mask has none"""
    plain = [()] + [(('beside', t, d, 1, False, t, 8),) for t in (INK, INK | FILL) for d in ('udlr', 'all')]
    edge = [('beside', t, d, 1, True, INK, 16) for t in (INK | 4, 4) for d in ('udlr', 'all')]
    beyond = [('beside', INK, d, 1, False, INK | 4, 8) for d in ('udlr', 'all')]
    round_ = [('beside', INK | 4, d, 1, False, INK | 4, 8) for d in ('udlr', 'all')]
    plain += [(('beside', INK, d, 1, False, INK, 8), ('beside', INK | 8, e, 1, False, INK | 8, 16)) for d in SETS if d != 'udlr' for e in ('udlr', 'all')]
    return plain, plain + [(q,) for q in edge + beyond + round_] + [(a, b) for a in beyond for b in edge]


KNOWN, KNOWN_MASK = _known()


def search(pics, masks=(), most=4, enough=0):
    """search_all() on a few of the pictures, then on those it does not fit too: a kind may have a hundred"""
    size = lambda i: pics[i].val.size                   # noqa: E731
    order = sorted(range(len(pics)), key=lambda i: (i % max(1, len(pics) // 6), i))
    some, room = [], SAMPLE
    for i in order:
        if not some or size(i) <= room:
            some.append(i)
            room -= size(i)
    best = None
    for _round in range(4):                             # not-address: tries
        few = sorted(some)
        sheet, steps, left = search_all([pics[i] for i in few], [[m[i] for i in few] for m in masks], most, enough)
        if len(few) == len(pics):
            return sheet, steps, left
        sheet = replay(pics, steps, masks)
        left = sheet.wrong()
        if best is None or left < best[2]:
            best = sheet, steps, left
        if left <= max(enough, len(pics) // 2 if any(steps[k:] == list(c) for c in KNOWN_MASK[1:] for k in (len(steps) - len(c),) if k >= 0) else 0):
            return sheet, steps, left                   # not-address: a rule known before and a dot for two pictures: no longer chain is worth it
        table, more = sheet.table(), []
        lut = _np().zeros(256, _np().uint8)
        lut[list(table)] = list(table.values())
        for i, p in enumerate(pics):
            n = int(((lut[sheet.cut(sheet.code, i)] != p.val) & p.care).sum())
            if n and i not in some:
                more.append((-n, i))
        if not more:
            break
        some += [i for _n, i in sorted(more)[:3]]
    return best


def search_all(pics, masks=(), most=4, enough=0):
    """-> (sheet with its code, [steps]): a step is ('fill',), ('mask', n), ('beside', touch, dirs, least, none, forbid, bit) or
    ('between', touch, far, axis, forbid, bit) or ('box', side, first, bit). masks: bool arrays by picture, tried as features"""
    np = _np()
    sheet = Sheet(pics)
    steps, bit = [], 4
    if masks:                                           # they open the chain
        steps = [('mask', m, 4 << m) for m in range(len(masks))]
        sheet, bit = replay(pics, steps, masks), 4 << len(masks)
    if any(p.fill or p.plug for p in pics):
        steps.append(('fill',))
    if len(masks) < 2:                                  # the rules known from the games so far, before any search
        best = None
        for chain in KNOWN_MASK if masks else KNOWN:
            if len(chain) <= most:
                trial = replay(pics, steps + list(chain), masks)
                n = trial.wrong()
                if best is None or n + 2 * len(chain) < best[0]:                # not-address: a step more must be worth two dots
                    best = n + 2 * len(chain), n, trial, steps + list(chain)
        if best and best[1] <= max(enough, len(pics) // 2):                     # not-address: a dot for two pictures
            return best[2], best[3], best[1]
    at = np.flatnonzero(sheet.care)                     # only the dots that count: each question is one look-up a dot
    val = np.unique(sheet.val.ravel()[at], return_inverse=True)[1].astype(np.int64)
    colours, first = int(val.max()) + 1 if len(at) else 1, len(steps)
    drawn = val[sheet.code.ravel()[at] & INK > 0]
    several = bool(len(drawn)) and bool((drawn != drawn[0]).any())              # the drawing itself has several colours
    offs = {(dy, dx): dy * sheet.w + dx for dy, dx in SETS['all']}
    now = sheet.wrong()
    while now > enough and len(steps) < most + first and bit <= 0x80:
        flat = sheet.code.ravel()
        code = flat[at]
        bits = [b for b in (1, 2, 4, 8, 16, 32, 64) if b < bit and (code & b).any()]
        touch = sorted({a | b for a in bits for b in bits} | {sum(bits)})
        ids, code_id = np.unique(code, return_inverse=True)
        base = code_id * 2 * colours + val
        size = len(ids) * 2 * colours
        open_ = {f: (code & f) == 0 for f in [0] * several + [INK] + [INK | s[-1] for s in steps if s[0] == 'mask']}
        best = None

        def offer(hit, step, cost):
            n = len(at) - int(np.bincount(base + hit * colours, minlength=size).reshape(-1, colours).max(1).sum())
            return (n + cost, n, step) if n < now and (best is None or n + cost < best[0]) else best
        for t in touch:
            near = {k: (flat[at + o] & t) != 0 for k, o in offs.items()}
            for d, dirs in SETS.items():
                count = np.sum([near[k] for k in dirs], axis=0)
                for least in range(1, min(len(dirs), 4) + 1):
                    for none, hit in ((False, count >= least), (True, len(dirs) - count >= least)):
                        if d == 'all' and least == 1:
                            here = (flat[at] & t) != 0
                            hit = hit | (~here if none else here)
                        cost = COST[d] + none + (least > 1) + 0.1 * bin(t).count('1')
                        for forbid, free in open_.items():
                            if not (forbid == 0 and t & bit):
                                best = offer(hit & free, ('beside', t, d, least, none, forbid, bit), cost)
        for t in {INK, touch[-1]} if now > 3 else ():
            for axis in ('line', 'column', 'both'):
                for far in FAR:
                    hit = between(sheet, t, far, axis).ravel()[at] & open_[INK]
                    best = offer(hit, ('between', t, far, axis, INK, bit), 2 + (axis == 'both') + 0.1 * (t != INK) + 0.1 * (far < 126))
        if best is None or now - best[1] < max(2, now // 50):
            for side, a in (('row', sheet.row), ('up', sheet.up), ('col', sheet.col)):
                a = a.ravel()[at]
                for k in range(1, int(a.max()) + 1):
                    best = offer(a >= k, ('box', side, k, bit), 3)
        if best is None or now - best[1] < max(2, now // 50):
            break
        now, step = best[1:]
        sheet.code[apply(sheet, step, masks)] |= bit
        steps.append(step)
        bit <<= 1
    for step in list(steps):                            # a step the later ones made needless goes again
        rest = [s for s in steps if s is not step]
        if step[0] != 'fill' and len(rest) < len(steps):
            again = replay(pics, rest, masks)
            if again.wrong() <= now:
                sheet, steps = again, rest
    return sheet, steps, now
