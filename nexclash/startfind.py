"""Where a picture's dots stand in the game's memory: the finder behind the automatic start-up recipes (startauto.py).

A plane is one bit a dot (the drawn dots, a mask). find() gives the reads that make it, few and long: bytes at any place, any distance
from byte to byte and line to line (rows, columns, cells, bottom up, a mask beside the drawing), any shift, mirrored or turned.
The proof is the content: a read is taken only when every byte of it equals the picture's dots there. No game stands here.
"""
from . import derived

STRIDES = tuple(range(1, 25)) + (32, 40, 48, 64)    # not-address: bytes from one line to the next, tried upwards and downwards
SIDES = ('', 'X', 'R', 'RX')                        # how a picture may be turned (startpics.Recipe.read)
PAD = 16                                            # empty dots looked at round a picture
GAP = 8 * max(STRIDES)                              # zeros between two stretches of memory
RICH = 4                                            # different lines with dots in an 8 x 8 piece that is looked up
MOST = 40                                           # places of one piece looked at


def _np():
    import numpy
    return numpy


class Memory:
    """The game's banks in stretches that lie one behind the other. view: {slot base: bank}, the banks the game sees at the start"""

    def __init__(self, banks, view, hide=(), left=()):
        """hide: [(bank, first, last + 1)]: bytes that are not the game's when the pictures are made. left: [(what startpics.Recipe.run() gave
        back, address, bytes)] for each routine that is run, in their order: a list of stretches each"""
        np = _np()
        parts, self.spans, at = [np.zeros(GAP, np.uint8)], [], GAP
        banks = {b: bytearray(d) for b, d in banks.items()}
        for b, lo, hi in hide:
            if b in banks:
                banks[b][lo:hi] = bytes(hi - lo)
        seen, run = set(), []
        for base in sorted(view):
            if view[base] in banks and view[base] not in seen:
                run.append((base, view[base]))
                seen.add(view[base])
        stretches = [[]]
        for base, b in run:
            if stretches[-1] and stretches[-1][-1][0] + 0x4000 != base:         # not-address: a bank
                stretches.append([])
            stretches[-1].append((base, b))
        stretches = [([b for _base, b in s], s[0][0]) for s in stretches if s] + [([b], None) for b in sorted(banks) if b not in seen]
        for bs, base in stretches:
            data = np.frombuffer(b''.join(bytes(banks[b]) for b in bs), np.uint8)
            self.spans.append((at, at + len(data), base, bs[0]))
            parts += [data, np.zeros(GAP, np.uint8)]
            at += len(data) + GAP
        self.behind = []                        # (first index, which routine left it: from 1)
        for n, those in enumerate(left):
            for view, base, data in those:
                self.behind.append((at, n + 1))
                self.spans.append((at, at + len(data), (view, base), None))
                parts += [np.frombuffer(bytes(data), np.uint8), np.zeros(GAP, np.uint8)]
                at += len(data) + GAP
        self.m = np.concatenate(parts)
        self._index = {}

    def place(self, i):
        """An index -> a place as Recipe.read() takes it; None: no memory"""
        for lo, hi, base, bank in self.spans:
            if lo <= i < hi:
                return (bank, i - lo) if base is None else (base[0], base[1] + i - lo) if isinstance(base, tuple) else base + i - lo
        return None

    def routine(self, i):
        """Which routine left the byte at this index, from 1; 0: it lies in the game's own memory"""
        return next((n for at, n in reversed(self.behind) if i >= at), 0)

    def inside(self, lo, hi):
        return any(a <= lo and hi <= b for a, b, _base, _bank in self.spans)

    def index(self, s):
        """(sorted 8-byte pieces with a stride of s, their places): only those that hold enough drawing"""
        if s not in self._index:
            np = _np()
            w = derived._words(self.m, s)
            b = np.sort(w.view(np.uint8).reshape(-1, 8), axis=1)
            ok = np.flatnonzero(((b[:, 1:] != b[:, :-1]) & (b[:, 1:] != 0)).sum(1) + (b[:, 0] != 0) >= RICH)
            o = np.argsort(w[ok], kind='stable')
            self._index[s] = w[ok][o], ok[o]
        return self._index[s]


def turn(p, side):
    """The plane as it was before Recipe.read() turned it by `side`"""
    q = p[:, ::-1] if 'X' in side else p
    return _np().rot90(q, 1) if 'R' in side else q


class Read:
    """One read: x, y, wide, lines on the plane `side` gives back; a: index of its first byte"""

    def __init__(self, side, x, y, wide, lines, a, byte, line, mask=0xFF):
        self.side, self.x, self.y, self.wide, self.lines, self.a, self.byte, self.line = side, x, y, wide, lines, a, byte, line
        self.mask = mask                        # the bits of each byte that belong to the picture

    def spot(self, w):
        """The upper left corner on a picture w dots wide, as Recipe.read() takes it"""
        if 'R' in self.side:                                    # a line of the game's bytes is a column here
            return (self.y if 'X' in self.side else w - self.y - self.lines), self.x
        return (w - self.x - 8 * self.wide if 'X' in self.side else self.x), self.y

    def dots(self, mem):
        """lines x wide * 8 dots, as they stand before the turn"""
        np = _np()
        at = self.a + np.arange(self.lines)[:, None] * self.line + np.arange(self.wide)[None] * self.byte
        return np.unpackbits(mem.m[at] & np.uint8(self.mask), axis=1).astype(bool)


def _eights(q):
    """q: a padded plane -> every place's eight dots to the right as a byte"""
    np = _np()
    out = np.zeros((q.shape[0], q.shape[1] - 7), np.uint8)
    for k in range(8):
        out |= q[:, k:k + out.shape[1]].astype(np.uint8) << (7 - k)
    return out


def strips(mem, e, strides):
    """e: _eights of a plane -> {(x, line, index of line 0's byte): True}: columns of bytes that hold a rich piece of it"""
    np = _np()
    h, w = e.shape
    out = {}
    if h < 8:
        return out
    for down in (1, -1):
        f = e[::down]
        word = np.zeros((h - 7, w), np.uint64)
        for k in range(8):
            word = word << np.uint64(8) | f[k:k + h - 7].astype(np.uint64)
        flat = word.ravel()
        b = np.sort(flat.view(np.uint8).reshape(-1, 8), axis=1)
        ok = np.flatnonzero(((b[:, 1:] != b[:, :-1]) & (b[:, 1:] != 0)).sum(1) + (b[:, 0] != 0) >= RICH)
        if not len(ok):
            continue
        q = flat[ok]
        for s in strides:
            words, at = mem.index(s)
            lo, hi = np.searchsorted(words, q), np.searchsorted(words, q, side='right')
            for i in np.flatnonzero(hi > lo):
                y, x = divmod(int(ok[i]), w)
                y = y if down == 1 else h - 1 - y
                for j in range(lo[i], min(hi[i], lo[i] + MOST)):
                    out[x, down * s, int(at[j]) - y * down * s] = True
    return out


def _stretch(ok, need):
    """bool a line -> [(first, last + 1)] of the runs of True that hold one of `need`"""
    np = _np()
    p = np.diff(np.concatenate([[0], ok.astype(np.int8), [0]]))
    return [(int(a), int(b)) for a, b in zip(np.flatnonzero(p == 1), np.flatnonzero(p == -1)) if need[a:b].any()]


def _rects(mem, e, plane, found, h):
    """Every strip grown to the sides: [Read-like tuples (x, y, wide, lines, a, byte, line)]"""
    np = _np()
    m, H, W = mem.m, e.shape[0], e.shape[1]
    steps = {}
    by = {}
    for x, s, a in found:
        by.setdefault((s, x & 7), []).append((x, a))
    for (s, _p), v in by.items():
        v.sort()
        for i, (x, a) in enumerate(v[:200]):
            for x2, a2 in v[i + 1:200]:
                if 0 < x2 - x <= 32:
                    d, r = divmod(a2 - a, (x2 - x) // 8)
                    if not r and 0 < abs(d) <= 2048:
                        steps[d] = steps.get(d, 0) + 1
    common = [d for d, _n in sorted(steps.items(), key=lambda q: -q[1])[:10]]
    ys = np.arange(H)
    out = []
    for x, s, a in found:
        at = a + ys * s
        ok = (at >= 0) & (at < len(m))
        col = np.zeros(H, bool)
        col[ok] = m[at[ok]] == e[ok, x]
        for y0, y1 in _stretch(col, plane[:, x:x + 8].any(1)):
            n = y1 - y0
            for d in dict.fromkeys(common + [1, -1, 2, -2, n, -n, h, -h, 8, -8]):
                lo = hi = x
                rows = np.arange(y0, y1)
                while hi + 8 < W and len(rows):
                    q = a + rows * s + d * ((hi + 8 - x) // 8)
                    if q.min() < 0 or q.max() >= len(m) or not (m[q] == e[y0:y1, hi + 8]).all():
                        break
                    hi += 8
                while lo - 8 >= 0 and len(rows):
                    q = a + rows * s + d * ((lo - 8 - x) // 8)
                    if q.min() < 0 or q.max() >= len(m) or not (m[q] == e[y0:y1, lo - 8]).all():
                        break
                    lo -= 8
                out.append((lo, y0, (hi - lo) // 8 + 1, n, a + y0 * s + d * ((lo - x) // 8), d, s))
    return out


class Finder:
    """Planes of one game, one after the other: what was learned of one picture's layout is tried first on the next"""

    def __init__(self, mem):
        self.mem = mem
        self.often = _np().bincount(mem.m, minlength=256)       # the rarest byte is looked for first
        self.layouts = {}                       # (side, byte, line) -> dots found that way
        self.last = {}                          # kind -> the first byte of its last picture

    def locate(self, e, x, y, wide, lines, byte, line):
        """Every index whose bytes are those of e's rectangle, all of them (an array); e: _eights of a padded plane"""
        np = _np()
        m = self.mem.m
        cells = [(int(e[y + j, x + 8 * i]), j * line + i * byte) for i in range(wide) for j in range(lines)]
        lo, hi = max(0, -min(o for _v, o in cells)), len(m) - max(0, max(o for _v, o in cells))
        first = min(cells, key=lambda c: self.often[c[0]])
        if hi <= lo:
            return np.zeros(0, np.int64)
        at = np.flatnonzero(m[lo + first[1]:hi + first[1]] == first[0]) + lo
        for v, o in cells:
            if not len(at):
                break
            at = at[m[at + o] == v]
        return at

    def whole(self, plane, kind, weak=False):
        """The picture as one rectangle in a layout seen before: [Read] or None. weak: little drawn, and far from the others of its kind"""
        np = _np()
        h, w = plane.shape
        for (side, byte, line), _n in sorted(self.layouts.items(), key=lambda q: -q[1])[:6]:
            p = np.pad(turn(plane, side), PAD)
            e = _eights(p)
            rows, cols = np.flatnonzero(p.any(1)), np.flatnonzero(p.any(0))
            y, lines, x0, x1 = int(rows[0]), int(rows[-1] - rows[0]) + 1, int(cols[0]), int(cols[-1])
            for x in range(x0 - 7, x0 + 1):
                wide = (x1 - x) // 8 + 1
                at = self.locate(e, x, y, wide, lines, byte, line)
                if not len(at):
                    continue
                kinds = {int(v) for v in e[y:y + lines, x:x + 8 * wide:8].ravel()} - {0}
                near = self.last.get(kind)
                a = int(at[0]) if near is None else int(at[np.abs(at - near).argmin()])
                if not weak and len(kinds) < 3 and (near is None or abs(a - near) > 1024):
                    continue                    # too little drawn to prove a place far from the others
                return [Read(side, x - PAD, y - PAD, wide, lines, a, byte, line)]
        return None

    def learn(self, reads, kind, plane):
        for r in reads:
            k = r.side, r.byte, r.line
            self.layouts[k] = self.layouts.get(k, 0) + r.wide * r.lines
        if reads:
            self.last[kind] = min(r.a for r in reads)

    def find(self, plane, kind='', sides=SIDES, strides=STRIDES):
        """plane: h x w bool -> ([Read], the dots no read gives)"""
        np = _np()
        if not plane.any():
            return [], plane.copy()
        got = self.whole(plane, kind)
        if got:
            self.learn(got, kind, plane)
            return got, np.zeros_like(plane)
        likely = [k for k, _n in sorted(self.layouts.items(), key=lambda q: -q[1])[:4]]
        best = None
        for sd, st in ([(tuple(dict.fromkeys(k[0] for k in likely)), tuple(dict.fromkeys(abs(k[2]) for k in likely)))] if likely else []) + [(sides, strides)]:
            reads, left = find(self.mem, plane, sd, st)
            reads, left = self.patch(plane, reads, left, kind)
            if best is None or (left.sum(), len(reads)) < (best[1].sum(), len(best[0])):
                best = reads, left
            if not left.any():
                break
        if best[1].any():
            got = self.whole(plane, kind, True)
            best = (got, np.zeros_like(plane)) if got else best
        if best[1].sum() * 4 < plane.sum():
            self.learn(best[0], kind, plane)
        return best

    def patch(self, plane, reads, left, kind=''):
        """Dots left over, column by column: whole bytes first, in the layouts and at the shifts of the reads the picture has, then in
        those other pictures had; then bytes of which a part belongs here (Read.mask)"""
        np = _np()
        reads, n = list(reads), 0
        while left.any() and n < 8:
            n += 1
            own = list(dict.fromkeys((r.side, r.byte, r.line, r.x & 7) for r in reads))
            more = [(*k, p) for k, _n in sorted(self.layouts.items(), key=lambda q: -q[1])[:4] for p in range(8)]
            best = None
            for tries in (own, more):
                for part in (False, True):
                    for side, byte, line, px in tries:
                        got = self.columns(plane, left, reads, side, byte, line, px, part, kind)
                        if got and (best is None or got[0] > best[0]):
                            best = got
                    if best:
                        break
                if best:
                    break
            if not best:
                break
            reads += best[1]
            left = best[2]
        return reads, left

    def columns(self, plane, left, reads, side, byte, line, px, part, kind):
        """The left-over dots of one shift's columns -> (dots found, [Read], the dots left then) or None"""
        np = _np()
        near = [r.a + k * r.byte for r in reads if r.side == side for k in (0, r.wide - 1)]
        near += [self.last[kind]] if kind in self.last else []
        e = _eights(np.pad(turn(plane, side), PAD))
        q = np.pad(turn(left, side), PAD).copy()
        was, out = int(q.sum()), []
        for x in range((px + PAD) & 7, e.shape[1] - 7, 8):
            rows = np.flatnonzero(q[:, x:x + 8].any(1))
            if not len(rows):
                continue
            tops = {(r.y + PAD, r.y + PAD + r.lines) for r in reads if r.side == side}
            y0, y1 = int(rows[0]), int(rows[-1]) + 1
            spans = [(y0, y1)] + sorted(tops, key=lambda t: t[0] - t[1]) + [(y, y + 8) for y in range(y0, y1, 8)] + [(y, y + 8) for y in range(y0 & ~7, y1, 8)]
            for y0, y1 in dict.fromkeys(spans):
                if not q[y0:y1, x:x + 8].any() or y1 > len(e):
                    continue
                if part:
                    hit = self.partly(e, q, x, y0, y1, line, near)
                    if hit:
                        a, mask = hit
                        out.append(Read(side, x - PAD, y0 - PAD, 1, y1 - y0, a, byte, line, mask))
                        q[y0:y1, x:x + 8] &= ~np.unpackbits(np.array([mask], np.uint8)).astype(bool)
                    continue
                at = self.locate(e, x, y0, 1, y1 - y0, byte, line)
                if not len(at):
                    continue
                kinds = {int(v) for v in e[y0:y1, x]} - {0}
                away = np.abs(at[:, None] - np.array(near)[None]).min(1) if near else np.full(len(at), 1 << 20)
                if len(kinds) < 4 and away.min() > 1024:
                    continue
                out.append(Read(side, x - PAD, y0 - PAD, 1, y1 - y0, int(at[away.argmin()]), byte, line))
                q[y0:y1, x:x + 8] = False
        if not out:
            return None
        q = q[PAD:-PAD, PAD:-PAD]
        rest = np.rot90(q, -1) if 'R' in side else q
        return was - int(q.sum()), out, (rest[:, ::-1] if 'X' in side else rest).copy()

    def partly(self, e, q, x, y0, y1, line, near):
        """(index, mask): a byte column near the picture's others whose left or right bits are the picture's here"""
        np = _np()
        if not near or y1 - y0 < 4:
            return None
        m, rows = self.mem.m, np.arange(y1 - y0) * line
        at = np.unique(np.concatenate([np.arange(a - 66, a + 67) for a in near]))
        at = at[(at + rows.min() >= 0) & (at + rows.max() < len(m))]
        off = np.bitwise_or.reduce(m[at[:, None] + rows[None]] ^ e[y0:y1, x][None], axis=1)
        want = _eights(q[y0:y1, x:x + 8])[:, 0]
        best = None
        for k in range(1, 8):
            for mask in (0xFF << k & 0xFF, 0xFF >> k):
                n = int(np.unpackbits(want & np.uint8(mask)).sum())
                ok = np.flatnonzero((off & mask) == 0)
                if n and len(ok) and (best is None or n > best[0]):
                    best = n, int(at[ok[0]]), mask
        return best[1:] if best else None


def find(mem, plane, sides=SIDES, strides=STRIDES):
    """plane: h x w bool -> ([Read], the dots no read gives): the widest strips first"""
    np = _np()
    h, w = plane.shape
    left = plane.copy()
    reads = []
    if not plane.any():
        return reads, left
    all_ = []
    for side in sides:
        q = np.pad(turn(plane, side), PAD)
        e = _eights(q)
        got = strips(mem, e, strides)
        if got:
            all_ += [(side, r) for r in set(_rects(mem, e, q, got, q.shape[0] - 2 * PAD))]
    maps = {}
    while left.any() and all_:
        best = None
        for side in sides:
            if any(s == side for s, _r in all_):
                maps[side] = np.pad(np.pad(turn(left, side), PAD).cumsum(0).cumsum(1), ((1, 0), (1, 0)))
        keep = []
        for side, r in all_:
            x, y, wide, lines, _a, byte, _line = r
            c = maps[side]
            n = int(c[y + lines, x + 8 * wide] - c[y, x + 8 * wide] - c[y + lines, x] + c[y, x])
            if n:
                keep.append((side, r))
                key = (n, -wide * lines, side == '', -abs(byte), byte)
                if best is None or key > best[0]:
                    best = key, side, r
        all_ = keep
        if best is None or best[0][0] < 3:              # dots a read must give: fewer are not worth one
            break
        _k, side, (x, y, wide, lines, a, byte, line) = best
        q = np.pad(turn(left, side), PAD)
        part = q[y:y + lines, x:x + 8 * wide]
        rows, cols = np.flatnonzero(part.any(1)), np.flatnonzero(part.any(0)) // 8       # only what gives new dots
        y0, y1, c0, c1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
        r = Read(side, x + 8 * c0 - PAD, y + y0 - PAD, c1 - c0, y1 - y0, a + y0 * line + c0 * byte, byte, line)
        reads.append(r)
        q[y:y + lines, x:x + 8 * wide] = False
        q = q[PAD:-PAD, PAD:-PAD]
        q = np.rot90(q, -1) if 'R' in side else q
        left = (q[:, ::-1] if 'X' in side else q).copy()
    return reads, left
