"""What a build or a patch still carries of the game: a number and a list anybody can check.

  python -m nexclash.derived BUILD.nex --game GAME.z80        what the .nex holds beyond the player's own copy
  python -m nexclash.derived PATCH.nxc --game GAME            the same for a patch, opened with an accepted game file
  ... --record SLUG                                           the number and the notice into the game's record

Carried = the banks the game's file does not supply, and the bytes a build changes in the banks it does. In both it looks for:
  copies     runs of 16 bytes or more that stand in the game's banks too: as they are, mirrored, read backwards, or a picture's
             lines shifted 0-7 dots
  pictures   sprite patterns (16 x 16, 4 or 8 bits a dot) and other drawings of 2, 4 or 8 bits a dot with pieces the game's
             banks hold as dots: any place, any distance between lines, turned or mirrored
  masks      drawings of 1 bit a dot made from the game's: filled row by row, widened by a dot, the widened edge alone, inverted
The proof is the content alone: no name, no declaration of the engine. A pattern with too little drawing to prove is counted
apart ("beside": in the same bank as proven ones). The computer's own ROMs are named, not counted; a table that follows from
the numbers 0 to 255 alone is no game data either, nor one a record names with its reason (--own). Every other byte is
unexplained: the build's own code and data, or a picture in a form not known here (packed, say). Its number and places are
printed, bank by bank: look at them. Nothing here fails a build; `--release` is the check of the records before a release.
"""
import functools
import hashlib
import json
import os
import re

BANK = 16384                            # not-address: bytes of a bank
RUN = 16                                # bytes of a copy that counts
STRIDES = tuple(range(1, 13)) + (16, 24, 32)        # not-address: bytes from one line of a picture to the next
COPIES = 1024                           # fewer bytes of copies alone (the printer buffer the stub puts back, a small table): no notice
LEAST = 5                               # lines of an 8 x 8 piece that hold dots and differ from each other
IN_ROW = 6                              # pieces, each a line further on, that must all be the game's: 13 lines of one drawing
LINES = 7                               # of those lines, so many must differ: code and tables that repeat themselves are no drawing
SOLID = (12, 52)                        # not-address: dots set in a piece of 64: a line alone, or nearly all, says nothing
PIECES = 3                              # pieces of a pattern, seen one way round, that must be the game's
FEW = 64                                # bytes of drawings or masks in a bank: fewer is chance, and not counted
UNKNOWN = 2 * BANK                      # bytes nothing explains from which a release is warned: 2 of 29 builds without pictures have so many
CHANCE = 1024                           # bytes of pictures in a build that chance alone was seen to give: fewer warns, and stops no release
SURE, SHARE = 3, 8                      # so many proven patterns in a bank, or one in so many of those used: 116 builds against a wrong game had 1 at most
DRAWN = (1, 2, 3, 4, 6, 8, 16, 32)      # not-address: bytes from line to line of a drawing made from the game's (1 bit a dot)
DOTS = (8, 16, 24, 32, 64, 128, 256)    # not-address: dots from line to line of a drawing in colours
FILLED = ((1, 1, 1), (1, 2, 1), (2, 2, 1), (2, 4, 2), (3, 3, 1), (3, 6, 2), (4, 4, 1), (4, 8, 2))     # bytes wide, a line, a column
DENSE = 180                             # different values in 512 bytes: packed data has about 220, Z80 code 110 to 150
CLEAR = 0xE3                            # not-address: the colour the Next shows nothing for, until a program sets another
K1, K2 = 0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F     # not-address: a hash's factors


def _np():
    import numpy
    return numpy


REV = bytes(int('{:08b}'.format(i)[::-1], 2) for i in range(256))


def _words(a, stride):
    """Every place's eight bytes `stride` apart as one number"""
    np = _np()
    n = len(a) - 7 * stride
    if n <= 0:
        return np.zeros(0, np.uint64)
    out = np.zeros(n, np.uint64)
    for k in range(8):
        out = out << np.uint64(8) | a[k * stride:k * stride + n].astype(np.uint64)
    return out


def _rich(w):
    """Which 8-byte pieces hold enough drawing to prove anything: LEAST different lines with dots"""
    np = _np()
    b = np.sort(w.view(np.uint8).reshape(-1, 8), axis=1)
    return ((b[:, 1:] != b[:, :-1]) & (b[:, 1:] != 0)).sum(1) + (b[:, 0] != 0) >= LEAST


def _drawn(w):
    """Which pieces look like a part of a drawing: not too few dots or too many, and no eight numbers with one step between them"""
    np = _np()
    b = w.view(np.uint8).reshape(-1, 8)
    step = b[:, 1:] - b[:, :-1]
    dots = _ones()[b].sum(1)
    return (step != step[:, :1]).any(1) & (dots >= SOLID[0]) & (dots <= SOLID[1])


@functools.lru_cache(None)
def _ones():
    return _np().array([bin(i).count('1') for i in range(256)], _np().uint8)


def _plain(words):
    """Which pieces are one border between full and empty, straight or round: no line, or no column, changes more than once. Every round
    shape of every game has these: they prove nothing. Nor does a count, each column only 0, 1 or changing every 1, 2 or 4 lines"""
    np = _np()
    changes = np.array([bin((i ^ i >> 1) & 0x7F).count('1') for i in range(256)], np.uint8)     # not-address: the 7 steps of a line
    lines, columns = (v.view(np.uint8).reshape(-1, 8) for v in (words, _turned(words)))
    waves = [(w << n | w >> 8 - n) & 255 for w in (0, 0xFF, 0x0F, 0x33, 0x55) for n in range(8)]    # not-address: columns of eight dots
    count = np.isin(columns, waves).all(1)
    return (changes[lines].max(1) <= 1) | (changes[columns].max(1) <= 1) | count


def _bytewise(w, mask, shift):
    """Two bit groups of every word changed over"""
    np = _np()
    m, n = np.uint64(mask), np.uint64(shift)
    return (w >> n) & m | (w & m) << n


def _mirrored(w):
    """The 8 x 8 pieces left to right"""
    for m, n in ((0x5555555555555555, 1), (0x3333333333333333, 2), (0x0F0F0F0F0F0F0F0F, 4)):      # not-address: bit masks
        w = _bytewise(w, m, n)
    return w


def _turned(w):
    """The 8 x 8 pieces with lines and columns changed over"""
    np = _np()
    for m, n in ((0x00AA00AA00AA00AA, 7), (0x0000CCCC0000CCCC, 14), (0x00000000F0F0F0F0, 28)):    # not-address: bit masks
        m, n = np.uint64(m), np.uint64(n)
        t = (w ^ (w >> n)) & m
        w = w ^ t ^ (t << n)
    return w


def _follow(hit, step, line, telling=None):
    """Where IN_ROW pieces, each `step` further on than the one before, are all hits, and LINES of their lines differ; telling: bool a
    place: a piece that says something, of which half the IN_ROW must be"""
    np = _np()
    out = hit.copy()
    for k in range(1, IN_ROW):
        out[:len(out) - k * step if len(out) > k * step else 0] &= hit[k * step:]
        out[max(len(out) - k * step, 0):] = False
    at = np.flatnonzero(out)
    if not len(at):
        return at
    if telling is not None:
        at = at[telling[at[:, None] + np.arange(IN_ROW) * step].sum(1) * 2 >= IN_ROW]
    lines = np.sort(line[at[:, None] + np.arange(7 + IN_ROW) * step], axis=1)
    return at[(lines[:, 1:] != lines[:, :-1]).sum(1) + 1 >= LINES]


def _lengths(dots, values):
    """The line lengths a drawing in `dots` may have: DOTS, and for each of its commonest values the one at which that value repeats itself
    best (a figure stored with a ring is 18 dots wide, not 16)"""
    np = _np()
    out = set()
    for v in values[:4]:
        on = dots == v
        same = np.array([int((on[n:] & on[:-n]).sum()) for n in range(8, 74)])
        top = [n for n in range(1, 65) if same[n] > same[n - 1] and same[n] >= same[n + 1]]
        out |= {8 + max(top, key=lambda n: same[n])} if top else set()
    return DOTS + tuple(sorted(out - set(DOTS)))


class Pieces:
    """A set of 8 x 8 pieces, asked quickly: nearly every piece of a build is in none of them"""

    def __init__(self, lists):
        np = _np()
        self.have = np.unique(np.concatenate(lists)) if lists else np.zeros(0, np.uint64)
        self.maybe = np.zeros(1 << 25, bool)                    # not-address: places of the quick table
        self.maybe[self.at(self.have)] = True

    @staticmethod
    def at(w):
        np = _np()
        with np.errstate(over='ignore'):
            return (w * np.uint64(K1)) >> np.uint64(39)

    def holds(self, w):
        np = _np()
        out = np.zeros(w.shape, bool)
        if len(self.have):
            some = np.flatnonzero(self.maybe[self.at(w)])
            some = some[_rich(w[some]) & _drawn(w[some])]
            out[some] = Game._in(self.have, w[some])
        return out


def _runs(a):
    """Every place's sixteen bytes as one number, and which of them hold more than a fill"""
    np = _np()
    w = _words(a, 1)
    n = len(w) - 8
    if n <= 0:
        return np.zeros(0, np.uint64), np.zeros(0, bool)
    with np.errstate(over='ignore'):
        h = (w[:n] * np.uint64(K1)) ^ (w[8:] * np.uint64(K2) + np.uint64(1))
    return h, _rich(w[:n]) | _rich(w[8:])


class Game:
    """The game's banks, ready to be asked. What the computer's ROM holds too (its letters, in many games) is not the game's"""

    def __init__(self, banks, own_roms=()):
        np = _np()
        self.banks = [np.frombuffer(bytes(b), np.uint8) for b in banks]
        self.tiles, self.runs = self.known(self.banks)
        if own_roms:
            tiles, runs = self.known([np.frombuffer(bytes(r), np.uint8) for _, r in own_roms])
            self.tiles, self.runs = np.setdiff1d(self.tiles, tiles, True), np.setdiff1d(self.runs, runs, True)

    def known(self, banks):
        """(every 8 x 8 piece of drawing, every run) of these banks"""
        np = _np()
        tiles, runs = [], []
        for b in banks:
            for s in STRIDES:
                w = _words(b, s)
                tiles.append(np.unique(w[_rich(w)]))
            for a in (b, b[::-1], self.mirror(b), self.mirror(b)[::-1]):
                h, ok = _runs(a)
                runs.append(np.unique(h[ok]))
        return np.unique(np.concatenate(tiles)), np.unique(np.concatenate(runs))

    def made(self):
        """The pieces of the drawings one makes from the game's: (filled row by row, widened, the widened edge, its own); the two
        widened ones are asked for the 6 middle dots of a line"""
        if not hasattr(self, '_made'):
            np = _np()
            filled, wider, edges = [], [], []
            for b in self.banks:
                for s in DRAWN:
                    side = (b << 1 | b >> 1 | b).astype(np.uint8)
                    up, down = (np.concatenate(x) for x in ((np.zeros(s, np.uint8), b[:-s]), (b[s:], np.zeros(s, np.uint8))))
                    sup, sdown = (np.concatenate(x) for x in ((np.zeros(s, np.uint8), side[:-s]), (side[s:], np.zeros(s, np.uint8))))
                    for wide in (side | up | down, side | sup | sdown):
                        for form, kept in ((wide, wider), (wide & ~b, edges)):
                            w = _words(form & 0x7E, s)
                            kept.append(np.unique(w[_rich(w)]))
                for wide, s, step in FILLED:
                    n = len(b) - (wide - 1) * step
                    row = np.zeros(n, np.uint32)
                    for k in range(wide):
                        row = row << np.uint32(8) | b[k * step:k * step + n]
                    right, left = row.copy(), row.copy()
                    for k in (1, 2, 4, 8, 16):
                        right |= right >> np.uint32(k)
                        left |= left << np.uint32(k)
                    row = right & left
                    for k in range(wide):
                        w = _words((row >> np.uint32(8 * k) & np.uint32(255)).astype(np.uint8), s)
                        filled.append(np.unique(w[_rich(w)]))
            self._made = Pieces(filled), Pieces(wider), Pieces(edges), Pieces([self.tiles])
        return self._made

    def masks(self, data):
        """bool a byte of `data`: a 1-bit drawing made from one of the game's (or the game's own, inverted)"""
        np = _np()
        a = np.frombuffer(bytes(data), np.uint8)
        hit = np.zeros(len(a), bool)
        filled, wider, edges, own = self.made()
        wide = a.astype(np.uint16)
        pair = np.append(wide[:-1] << 8 | wide[1:], 0)
        edge = np.uint64(0x7E7E7E7E7E7E7E7E)                    # not-address: 6 dots of each line
        for bit in range(8):
            line = (pair >> (8 - bit) & 255).astype(np.uint8)
            for s in DRAWN:
                w0 = _words(line, s)
                if not len(w0):
                    continue
                drawn = _drawn(w0)
                for inverted in (0, 1):
                    w = ~w0 if inverted else w0
                    for v in (w, _mirrored(w)):
                        # an inverted edge is not asked: where much is drawn it is the game's own bytes again, code and text too
                        got = filled.holds(v) | wider.holds(v & edge) | (own.holds(v) if inverted else edges.holds(v & edge))
                        got &= drawn
                        for p in _follow(got, s, line):
                            for k in range(7 + IN_ROW):
                                hit[p + k * s:p + k * s + (2 if bit else 1)] = True
        return hit & (a != 0)

    def drawings(self, data):
        """bool a byte of `data`: part of a drawing of 2, 4 or 8 bits a dot, at any place, whose dots the game's banks hold"""
        np = _np()
        a = np.frombuffer(bytes(data), np.uint8)
        hit = np.zeros(len(a), bool)
        own = self.made()[3]
        for bits in (4, 8, 2):
            per = 8 // bits
            dots = np.stack([a >> (8 - bits * (k + 1)) & ((1 << bits) - 1) for k in range(per)], 1).ravel().astype(np.uint8)
            kinds = np.bincount(dots, minlength=1 << bits)
            common = [int(v) for v in np.argsort(kinds)[::-1][:16] if kinds[v] >= 32 and v]
            clear = [dots != CLEAR] if bits == 8 and CLEAR in common else []
            lengths = _lengths(dots, common) if len(dots) > 144 else DOTS
            for plane in [dots != 0] + clear + [dots == v for v in common]:
                row = np.zeros(max(len(plane) - 7, 0), np.uint8)
                for k in range(8):
                    row |= plane[k:k + len(row)].astype(np.uint8) << (7 - k)
                for s in lengths:
                    w = _words(row, s)
                    some = np.flatnonzero(_rich(w) | _rich(_turned(w))) if len(w) else []
                    if not len(some):
                        continue
                    column = np.zeros(len(w) + 7, np.uint8)     # the same dots, eight of them downwards
                    for k in range(8):
                        n = min(len(column), len(plane) - k * s)
                        column[:n] |= plane[k * s:k * s + n].astype(np.uint8) << (7 - k)
                    for turn in range(8):
                        v = w[some]
                        v = _turned(v) if turn & 4 else v
                        v = _mirrored(v) if turn & 1 else v
                        v = v.byteswap() if turn & 2 else v
                        got = np.zeros(len(w), bool)
                        got[some] = own.holds(v)
                        if not got.any():
                            continue
                        telling = np.zeros(len(w), bool)
                        telling[got] = ~_plain(w[got])
                        for p in _follow(got, 1, column, telling) if turn & 4 else _follow(got, s, row, telling):
                            tall, broad = (8, 7 + IN_ROW) if turn & 4 else (7 + IN_ROW, 8)
                            for k in range(tall):
                                hit[(p + k * s) // per:(p + k * s + broad - 1) // per + 1] = True
        return hit & (a != 0)

    @staticmethod
    def mirror(a):
        np = _np()
        return np.frombuffer(bytes(a).translate(REV), np.uint8)

    @staticmethod
    def _in(have, w):
        np = _np()
        if not len(have):
            return np.zeros(w.shape, bool)
        at = np.searchsorted(have, w)
        at[at == len(have)] = 0
        return have[at] == w

    def copies(self, data):
        """bool a byte of `data`: part of a run the game's banks hold"""
        np = _np()
        a = np.frombuffer(bytes(data), np.uint8)
        hit = np.zeros(len(a), bool)
        h, ok = _runs(a)
        for p in np.flatnonzero(self._in(self.runs, h) & ok):
            hit[p:p + RUN] = True
        wide = a.astype(np.uint16)
        pair = np.append(wide[:-1] << 8 | wide[1:], 0)
        for bit in range(8):                    # a picture's lines, moved by `bit` dots
            line = (pair >> (8 - bit) & 255).astype(np.uint8)
            for s in STRIDES[1:] if bit else STRIDES:
                w = _words(line, s)
                for m in (0, 1):
                    v = w if not m else _words(self.mirror(line), s)
                    good = self._in(self.tiles, v) & _rich(w)
                    # one piece can meet by chance where little is drawn: two that follow each other prove the picture
                    more = np.zeros(len(good), bool)
                    more[:len(good) - 8 * s if len(good) > 8 * s else 0] = good[8 * s:] if len(good) > 8 * s else False
                    good &= more
                    for p in np.flatnonzero(good):
                        for k in range(16):
                            hit[p + k * s:p + k * s + (2 if bit else 1)] = True
        return hit

    def dots(self, planes):
        """planes: n x h x w bool -> for each n how many 8 x 8 pieces of it, seen one way round, are the game's dots"""
        np = _np()
        most = np.zeros(len(planes), int)
        for t in range(8):
            q = planes if t < 4 else planes.transpose(0, 2, 1)
            q = q[:, ::-1] if t & 1 else q
            q = q[:, :, ::-1] if t & 2 else q
            rows = np.zeros((q.shape[0], q.shape[1], q.shape[2] - 7), np.uint8)
            for k in range(8):
                rows |= q[:, :, k:k + q.shape[2] - 7].astype(np.uint8) << (7 - k)
            found = np.zeros(len(planes), int)
            for y in range(q.shape[1] - 7):
                w = np.zeros((q.shape[0], rows.shape[2]), np.uint64)
                for k in range(8):
                    w = w << np.uint64(8) | rows[:, y + k].astype(np.uint64)
                flat = w.ravel()
                good = self._in(self.tiles, flat)
                some = np.flatnonzero(good)
                good[some] = _rich(flat[some]) & _drawn(flat[some]) & ~_plain(flat[some])
                found += good.reshape(w.shape).sum(1)
            most = np.maximum(most, found)
        return most

    def patterns(self, data, size, changed=None):
        """(proven, holds dots) a pattern of `size` bytes (128: 4 bits a dot, 256: 8 bits), 16 x 16; changed: the bytes a build changed
        in a bank of the game's: a pattern is looked at where a fifth of it is new (the rest may have been 0 before)"""
        np = _np()
        a = np.frombuffer(bytes(data).ljust(BANK, b'\0'), np.uint8).reshape(-1, size)
        px = np.stack([a >> 4, a & 15], 2).reshape(-1, 16, 16) if size == 128 else a.reshape(-1, 16, 16)
        # a dot nobody sees is 0, or in patterns of 8 bits the Next's own colour for it
        clear = np.where((px == CLEAR).any((1, 2)), CLEAR if size == 256 else 0, 0)[:, None, None]
        shown = px != clear
        used = shown.any((1, 2))
        if changed is not None:
            used &= np.append(changed, np.zeros(BANK - len(changed), bool)).reshape(-1, size).mean(1) >= 0.2
        kinds = np.array([len(np.unique(p)) for p in px])
        proven = np.zeros(len(px), bool)
        todo = np.flatnonzero(used)
        if not len(todo):
            return proven, used
        planes, whose = [], []
        for i in todo:
            vals = [v for v in np.unique(px[i]) if v != clear[i, 0, 0]] if kinds[i] <= 10 else []     # more colours: painted, its shape alone is asked
            sets = [shown[i]] + [px[i] == v for v in vals]
            sets += [shown[i] & (px[i] != v) for v in vals] if len(vals) > 1 else []
            sets += [(px[i] == v) | (px[i] == u) for n, v in enumerate(vals) for u in vals[n + 1:]] if 2 < len(vals) < 7 else []
            planes += sets
            whose += [i] * len(sets)
        pieces = self.dots(np.array(planes))
        proven[np.unique(np.array(whose)[pieces >= PIECES])] = True
        if proven.sum() == 1 and pieces.max() < 2 * PIECES:             # one alone must be surer
            proven[:] = False
        return proven, used


def roms():
    """The computer's own ROMs a build may bring: [(name, bytes)]"""
    try:
        from skoolkit import ROM48, ROM128, read_bin_file
        return [('48K ROM', bytes(read_bin_file(ROM48, BANK)))] + [('128K ROM %d' % i, bytes(read_bin_file(ROM128[i], BANK))) for i in (0, 1)]
    except ImportError:
        return []


def number_tables(a):
    """bool a byte of `a`: part of a table that follows from the numbers 0 to 255 alone, each entry the XOR of what its bits give (bits
    spread to dots, turned round, doubled, moved): 256 entries of 1, 2, 4 or 8 bytes, or the same in rows of 256. No picture is one"""
    np = _np()
    a = np.frombuffer(bytes(a), np.uint8)
    hit = np.zeros(len(a), bool)
    for step in (1, 2, 4, 8):
        n = len(a) - 255 * step
        if n <= 0:
            continue
        good = np.zeros(n, bool)                                # not the same value all through
        for b in (1, 2, 4, 8, 16, 32, 64, 128):
            good |= a[:n] != a[b * step:b * step + n]
        pair = a[:-step] ^ a[step:]                             # an entry against the next: the same for 0/1, 2/3, 4/5 ...
        for k in range(2, 256, 2):
            good &= pair[:n] == pair[k * step:k * step + n]
            if k == 16 and not good.any():
                break
        for p in np.flatnonzero(good):
            t = a[p:p + 256 * step:step]
            if len(np.unique(t)) < 4 or hit[p:p + 256 * step:step].mean() > 0.5:
                continue
            if all((t[np.arange(256) & ~b] ^ t[np.arange(256) | b] == t[0] ^ t[b]).all() for b in (1, 2, 4, 8, 16, 32, 64, 128)):
                hit[p:p + 256 * step:step] = True
    return hit


def _close(changed, most=4):
    """The changed bytes with the gaps of fewer than `most` between them: one change of code or of a picture, not many"""
    np = _np()
    at = np.flatnonzero(changed)
    out = changed.copy()
    for k in range(1, most):
        gap = at[:-1][np.diff(at) == k + 1]
        for n in range(1, k + 1):
            out[gap + n] = True
    return out


def _repeats(a, least=12):
    """bool a byte: in a stretch that repeats itself every 2 to 7 bytes: a loop written out, no drawing"""
    np = _np()
    out = np.zeros(len(a), bool)
    flat = np.append(False, a[1:] == a[:-1])
    for step in range(2, 8):
        same = np.append(np.zeros(step, bool), a[step:] == a[:-step])
        for p in np.flatnonzero(np.convolve(same, np.ones(least, int), 'valid') == least):
            if not flat[p:p + least].all():
                out[p - step:p + least] = True
    return out


def _dense(a, left):
    """bool a byte: unexplained, in a stretch with as many different values as packed data has"""
    np = _np()
    out = np.zeros(len(a), bool)
    for p in range(0, len(a) - 511, 256):
        if left[p:p + 512].mean() > 0.9 and len(np.unique(a[p:p + 512])) >= DENSE:
            out[p:p + 512] = True
    return out


def measure(carried, game, own_roms=None, tables=()):
    """carried: {name: bytes, or (bytes of a bank of the game, bool a byte: changed by the build)}; game: the player's own banks, or their Game; tables:
    own_tables(). -> {'derived', 'copies', 'pictures', 'beside', 'masks', 'tables', 'unexplained', 'carried', 'parts': [...]}"""
    np = _np()
    rom = roms() if own_roms is None else own_roms
    g = game if isinstance(game, Game) else Game(game.values() if isinstance(game, dict) else game, rom)
    sums = ('copies', 'pictures', 'beside', 'masks', 'rom', 'tables', 'unexplained', 'dense')
    out = dict({k: 0 for k in sums}, derived=0, carried=0, parts=[])
    for name, data in carried.items():
        data, changed = data if isinstance(data, tuple) else (bytes(data), None)
        a = np.frombuffer(data, np.uint8)
        size = len(data.rstrip(b'\0')) if changed is None else int(changed.sum())
        part = dict({k: 0 for k in sums}, part=str(name), bytes=size, patterns=0, perhaps=0)
        out['parts'].append(part)
        out['carried'] += size
        left = np.ones(len(data), bool) if changed is None else _close(changed)
        for who, r in rom:                      # a half bank at a time, as a build maps them
            for half in range(0, len(data) if changed is None else 0, BANK // 2):
                piece = a[half:half + BANK // 2]
                for at in (0, BANK // 2):
                    have = np.frombuffer(r[at:at + BANK // 2], np.uint8)[:len(piece)]
                    if len(piece) and (piece == have).mean() > 0.9 and left[half:half + BANK // 2].any():
                        left[half:half + BANK // 2] &= piece != have
                        part['rom'] += int((piece == have).sum())
        ours = number_tables(np.where(left, a, 0).astype(np.uint8)) & left
        for t in tables:
            if str(name).endswith('bank %d' % t['bank']) and hashlib.md5(data[t['at']:t['at'] + t['bytes']]).hexdigest() == t['md5']:
                ours[t['at']:t['at'] + t['bytes']] = True
        part['tables'] = int(ours.sum())
        left &= ~ours
        rest = np.where(left, a, 0).astype(np.uint8)
        if not rest.any():
            continue
        mark, loops = np.zeros(len(data), bool), _repeats(rest)
        if len(data) == BANK:
            got, best = None, 0
            for bits in (128, 256):             # not-address: bytes of a pattern
                proven, used = g.patterns(rest, bits, None if changed is None else left)
                if proven.sum() < SURE and proven.sum() * SHARE < used.sum():
                    part['perhaps'] = max(part['perhaps'], int(proven.sum()))
                elif proven.sum() * bits > best:
                    best, got = int(proven.sum()) * bits, (bits, proven, used)
            if got:
                bits, proven, used = got
                part.update(patterns=int(proven.sum()), pictures=best, bits=bits // 32)
                mark |= np.repeat(proven, bits)
                inside = np.flatnonzero(proven)
                near = used & ~proven
                near[:max(inside[0] - 2, 0)] = False
                near[inside[-1] + 3:] = False
                part['beside'] = int(near.sum()) * bits
                mark |= np.repeat(near, bits)
        for kind, find in (('copies', g.copies), ('masks', g.masks), ('pictures', g.drawings)):
            now = np.where(mark if kind == 'copies' else mark | loops, 0, rest).astype(np.uint8)
            new = find(now) & ~mark if now.any() else mark & False
            if kind != 'copies' and new.sum() < FEW:
                continue
            part[kind] += int(new.sum())
            part['where_' + kind] = _spans(np.flatnonzero(new))
            mark |= new
        plain = rest != 0
        same = np.concatenate([[False], rest[1:] == rest[:-1]])         # a fill says nothing: 16 and more of one value
        for p in np.flatnonzero(_np().convolve(same, np.ones(15, int), 'valid') == 15) if len(same) > 15 else ():
            plain[p:p + 16] = False
        plain &= ~mark
        part['unexplained'] = int(plain.sum())
        thick = _dense(rest, ~mark & left)
        part['dense'], part['where_dense'] = int((thick & plain).sum()), _spans(np.flatnonzero(thick))
        part['where_unexplained'] = _spans(np.flatnonzero(plain), 64)
    for part in out['parts']:
        for k in sums:
            out[k] += part[k]
    out['derived'] = out['copies'] + out['pictures'] + out['beside'] + out['masks']
    return out


def _spans(at, gap=1):
    out = []
    for p in at:
        if out and p - out[-1][1] <= gap:
            out[-1][1] = int(p)
        else:
            out.append([int(p), int(p)])
    return ['%04X-%04X' % (a, b) for a, b in out]


def carried_of(nex, game):
    """({name: what a build carries}, the game's banks): whole banks the game lacks, and the changed bytes in those it has, in place"""
    from . import nxc
    np = _np()
    out = {}
    for b, data in nxc.nex_banks(nex).items():
        if b not in game:
            if any(data):
                out['bank %d' % b] = data
            continue
        changed = np.frombuffer(data, np.uint8) != np.frombuffer(bytes(game[b]), np.uint8)
        if changed.any():
            out['changes in the game\'s bank %d' % b] = data, changed
    return out, game


def _measured(nex, game, tables=()):
    from . import nxc, startpics
    out = measure(*carried_of(nex, game), tables=own_tables() + list(tables))
    out['maker'] = bool(startpics.maker_banks(nxc.nex_banks(nex)))
    return out


def _opened(nex, game_path, loaded=None):
    from . import nxc
    with open(nex, 'rb') as f:
        data = f.read()
    if data[:4] != b'Next':
        raise ValueError('this is no .nex file')
    return data, loaded or nxc.snapshot_banks(game_path)


def of_nex(nex, game_path, loaded=None, tables=()):
    return _measured(*_opened(nex, game_path, loaded), tables)


def of_nxc(patch, game_path):
    """A patch, opened with a game file it accepts. A tape target's bytes of the start that are not on the tape are not looked at."""
    with open(patch, 'rb') as f:
        p = f.read()
    with open(game_path, 'rb') as f:
        return of_patch(p, f.read())


def of_patch(p, game):
    from . import nxc
    info = {}
    nex = nxc.apply(p, game=game, info=info)
    banks = {b: bytes(v) for b, v in nxc.game_snapshot(info['opened'], game).banks.items()}
    out = _measured(nex, banks)
    out['patch'] = len(p)
    out['streams'] = {b: len(s) for b, s in info['streams'].items()}
    return out


def _few(where, most=6):
    return ' '.join(where[:most]) + (' and %d more places' % (len(where) - most) if len(where) > most else '')


def text(m):
    lines = ['Derived from the game: %d bytes of %d carried (pictures %d proven + %d beside them, masks %d, copies %d)' % (
        m['derived'], m['carried'], m['pictures'], m['beside'], m['masks'], m['copies'])]
    if m['rom']:
        lines.append('  the computer\'s own ROM, not counted: %d bytes' % m['rom'])
    if m['tables']:
        lines.append('  tables of the build\'s own, not counted: %d bytes' % m['tables'])
    for p in m['parts']:
        found = ['%d patterns of %d bits' % (p['patterns'], p['bits'])] if p['patterns'] else []
        found += ['%s %d at %s' % (w, p[k], _few(p['where_' + k])) for k, w in (('pictures', 'drawings'), ('masks', 'masks'), ('copies', 'copies'))
                  if p[k] and p.get('where_' + k)]
        if found:
            lines.append('  %-28s %5d bytes: %s' % (p['part'], p['bytes'], ', '.join(found)))
    if m['unexplained']:
        lines.append('Not explained: %d bytes changed or added (the build\'s own code and data, or a picture in a form not known here)' % m['unexplained'])
        for p in m['parts']:
            if p['unexplained']:
                lines.append('  %-28s %5d bytes: %s%s' % (p['part'], p['unexplained'], _few(p['where_unexplained'], 4), (
                    '; as dense as packed data: %d at %s' % (p['dense'], _few(p['where_dense'], 3))) if p['dense'] else ''))
    return '\n'.join(lines)


TOLD = re.compile(r" ?(Pictures: made from your own copy of the game when it starts\.|Carries \d+ bytes made from the game\.)")


def notice(m):
    """The line a report and the NXC text have: what the patch carries of the game, or that its pictures come from the player's copy.
    Masks are not told to a player: they may be chance"""
    own = 'Pictures: made from your own copy of the game when it starts.' if m.get('maker') else ''
    if m['pictures'] or m['copies'] >= COPIES:
        return (own + ' Carries %d bytes made from the game.' % (m['derived'] - m['masks'])).strip()
    return own


def told_in(path, media, say):
    """nxcout.package's step: the finished patch measured, the number in the report, the notice in its notes. Nothing here stops a patch"""
    from . import newfeat, nxc
    try:
        with open(path, 'rb') as f:
            patch = f.read()
        game = newfeat.media(media)
        m = of_patch(patch, game)
        for x in text(m).split('\n'):
            say('Carried   : ' + x)
        old = nxc.text_fields(patch, b'INF1').get('notes', '')
        new = (TOLD.sub('', old) + ' ' + notice(m)).strip()
        if new == old:
            return
        if len(new) > nxc.NOTE_MAX:
            say('Carried   : no room in the patch\'s notes for the notice')
            return
        patch = nxc.set_field(patch, game, 'notes', new)
        with open(path, 'wb') as f:
            f.write(patch)
    except (ValueError, KeyError, OSError, ImportError) as e:
        say('Carried   : not measured (%s)' % str(e)[:120])


RECORDS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'records')


def own_tables():
    """The tables records name as the build's own (--own): known by place and content, so the same one is known in every build"""
    out = []
    for n in sorted(os.listdir(RECORDS)) if os.path.isdir(RECORDS) else ():
        with open(os.path.join(RECORDS, n), encoding='utf-8') as f:
            raw = f.read()
        if '"own_tables"' in raw:
            out += (json.loads(raw).get('carried') or {}).get('own_tables', [])
    return out


def named(nex, game, words):
    """--own BANK:FROM-TO=WHY -> the entries of own_tables() for this build"""
    out, carried = [], carried_of(nex, game)[0]
    for x in words:
        m = re.fullmatch(r'(\d+):([0-9A-Fa-f]+)-([0-9A-Fa-f]+)=(.{12,})', x)
        if not m:
            raise ValueError('--own %s: write it as BANK:FROM-TO=WHY, such as 30:1000-13FF="a byte spread to four dots, from 0 to 255"' % x)
        bank, at, end = int(m[1]), int(m[2], 16), int(m[3], 16) + 1
        data = next((d if isinstance(d, bytes) else d[0] for k, d in carried.items() if k.endswith('bank %d' % bank)), None)
        if data is None or not at < end <= len(data):
            raise ValueError('--own %s: this build adds or changes nothing there' % x)
        out.append(dict(bank=bank, at=at, bytes=end - at, md5=hashlib.md5(data[at:end]).hexdigest(), why=m[4]))
    return out


def in_record(slug, build, m, own=(), why=None):
    """docs/records/<slug>.json gets "carried": the numbers, for which build, and the notice while pictures are carried; own: tables of
    the build's own, added to those it names; why: the reason a release may carry what was found"""
    path = os.path.join(RECORDS, slug + '.json')
    with open(path, encoding='utf-8', newline='') as f:
        text_ = f.read()
    nl = '\r\n' if '\r\n' in text_ else '\n'
    rec = json.loads(text_)
    with open(build, 'rb') as f:
        md5 = hashlib.md5(f.read()).hexdigest()
    was = rec.get('carried') or {}
    now = {'build': md5, 'pictures': m['pictures'] + m['beside'], 'copies': m['copies'], 'notice': notice(m)}
    if m['masks']:
        now['masks'] = m['masks']
    if m['unexplained'] >= UNKNOWN:
        now['unexplained'] = m['unexplained']
    if (now['pictures'] or now['copies'] >= COPIES or 'masks' in now or 'unexplained' in now) and (why or was.get('why')):
        now['why'] = why or was['why']
    if own or was.get('own_tables'):
        now['own_tables'] = [t for t in was.get('own_tables', []) if (t['bank'], t['at']) not in {(x['bank'], x['at']) for x in own}] + list(own)
    rec['carried'] = now
    out = json.dumps(rec, indent=1, ensure_ascii=False)
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write((out + ('\n' if text_.endswith('\n') else '')).replace('\n', nl))
    return rec['carried']


# ---------------------------------------------------------------------- the check before a release
MEASURE = 'python -m nexclash.derived BUILD.nex --game GAME.z80 --record %s'


def release_fault(rec, old=None):
    """(what is wrong or None, a warning or None) for a game's record; old: the same record in the release before, None for a new game.
    Pictures carried by a new game or a new version, with no reason said: a fault from CHANCE bytes on. Fewer, or in one that stays as
    it was: a warning. So are masks: a figure's outer shape alone is like that of another game's too often"""
    new = old is None or rec.get('outputs') != old.get('outputs')
    c, name = rec.get('carried'), rec.get('name')
    builds = {o.get('md5') for o in (rec.get('outputs') or {}).values() if isinstance(o, dict)}
    if not builds or rec.get('mark', {}).get('mark') == 'alpha':
        return None, None
    if not c or c.get('build') not in builds:
        return None, '%s: nobody measured what this version carries of the game: %s' % (name, MEASURE % name) if new else None
    if c.get('why'):
        return None, None
    if not c.get('pictures'):
        said = ['%d bytes of copies of the game' % c['copies']] if c.get('copies', 0) >= COPIES else []
        said += ['%d bytes of masks or outlines like those made from its figures' % c['masks']] if c.get('masks') else []
        said += ['%d bytes that nothing explains (a form of picture this tool does not know?)' % c['unexplained']] if c.get('unexplained') else []
        return None, '%s: %s: look at the places it lists, or say why: %s --why "..."' % (
            name, ' and '.join(said), MEASURE % name) if new and said else None
    say = '%s: the build carries %d bytes of pictures made from the game. Make them at start-up from the player\'s own copy (nexclash/startpics.py)' % (
        name, c['pictures'])
    say += ', or say why it may: ' + MEASURE % name + ' --why "..."'
    return (say, None) if new and c['pictures'] >= CHANCE else (None, say)


def release(base, say=print):
    """Every record this branch changes against `base` (a commit), by release_fault(). -> how many faults"""
    import subprocess
    root = os.path.dirname(os.path.dirname(RECORDS))
    git = lambda *a: subprocess.run(('git', '-C', root) + a, capture_output=True)
    fork = git('merge-base', base, 'HEAD').stdout.decode().strip() or base
    names = git('diff', '--name-only', fork, '--', 'docs/records')
    if names.returncode:
        raise ValueError('no commit %s here: git fetch origin main' % base)
    faults = n = 0
    for p in names.stdout.decode().split('\n') + git('ls-files', '--others', '--exclude-standard', 'docs/records').stdout.decode().split('\n'):
        if not p.endswith('.json') or not os.path.isfile(os.path.join(root, p)):
            continue
        with open(os.path.join(root, p), encoding='utf-8') as f:
            rec = json.load(f)
        was = git('show', '%s:%s' % (fork, p))
        fault, warn = release_fault(rec, None if was.returncode else json.loads(was.stdout.decode('utf-8')))
        n += 1
        faults += bool(fault)
        if fault or warn:
            say(('FAIL: ' + fault) if fault else 'warning: ' + warn)
    say('what the releases carry of the games: %d changed records looked at, %d faults' % (n, faults))
    return faults


def _planted():
    """(a made-up game bank with 40 figures of 16 x 16, [(what, what a build carries, the field that must count it, at least so many
    bytes)]): every form in which builds were found to carry their game's figures. The field 'tables' and 'dense': no picture"""
    import zlib
    np = _np()
    rng = np.random.default_rng(7)
    bank = rng.integers(0, 256, BANK, np.uint8)
    y, x = np.mgrid[0:16, 0:16]
    figs = []
    for _ in range(40):                         # three or four discs that overlap, a quarter of their dots left out
        f = np.zeros((16, 16), bool)
        for _ in range(4):
            cy, cx, r = rng.integers(3, 13), rng.integers(3, 13), rng.integers(2, 5)
            f |= (y - cy) ** 2 + (x - cx) ** 2 <= r * r
        figs.append(f & (rng.integers(0, 4, (16, 16)) > 0))
    lines = lambda fs: b''.join(np.packbits(f, axis=1).tobytes() for f in fs)
    nibbles = lambda a: (a[:, ::2] << 4 | a[:, 1::2]).astype(np.uint8).tobytes()
    bank[0x2000:0x2000 + 1280] = np.frombuffer(lines(figs), np.uint8)
    bank[0x2800:0x2800 + 5120] = 0              # a place in the game's own bank

    def wide(f):
        o = f.copy()
        o[1:] |= f[:-1]
        o[:-1] |= f[1:]
        o[:, 1:] |= f[:, :-1]
        o[:, :-1] |= f[:, 1:]
        return o
    ringed = lambda f: (0x40 * (wide(np.pad(f, 1)) & ~np.pad(f, 1)) + 0x25 * np.pad(f, 1)).astype(np.uint8)
    full = lambda f: np.maximum.accumulate(f, 1) & np.maximum.accumulate(f[:, ::-1], 1)[:, ::-1]
    four = b''.join(nibbles(f.astype(np.uint8)) for f in figs)
    black = b''.join(np.where(f, 0, CLEAR).astype(np.uint8).tobytes() for f in figs[:20])
    inside, inside8 = bank.copy(), bank.copy()
    inside[0x2800:0x2800 + len(four)] = np.frombuffer(four, np.uint8)
    inside8[0x2800:0x2800 + len(black)] = np.frombuffer(black, np.uint8)
    own = lambda b: {'changes in the game\'s bank 0': (b.tobytes(), b != bank)}
    many = b''.join(nibbles(np.where(f, (x + y * 3) % 15 + 1, 0)) for f in figs)
    bits = lambda i, per: [(i >> (7 - k)) & 1 for k in range(8)][per]
    tables = (('a table of turned bytes', REV),
              ('a table of doubled bits', bytes(sum(((i >> (4 * hi + b // 2)) & 1) << b for b in range(8)) for hi in (1, 0) for i in range(256))),
              ('a table of a byte as dots', bytes(bits(i, k) << 4 | bits(i, k + 1) for i in range(256) for k in (0, 2, 4, 6))))
    here = lambda d: {'bank 30': d.ljust(BANK, b'\0')}
    return bank.tobytes(), [
        ('figures as they are', here(lines(figs)), 'copies', 1200),
        ('patterns of 4 bits', here(four), 'pictures', 5000),
        ('patterns written into the game\'s own bank', own(inside), 'pictures', 4500),
        ('black patterns of 8 bits in the game\'s own bank', own(inside8), 'pictures', 2500),
        ('silhouettes filled row by row', here(lines(full(f) for f in figs)), 'masks', 200),
        ('widened figures', here(lines(wide(f) for f in figs)), 'masks', FEW),
        ('the trim round figures', here(lines(wide(f) & ~f for f in figs)), 'masks', 500),
        ('inverted figures', here(lines(~f for f in figs)), 'masks', 1000),
        ('figures by columns', here(b''.join(np.packbits(f, axis=1).T.tobytes() for f in figs)), 'copies', 1000),
        ('drawings of 2 bits', here(b''.join(np.packbits(np.repeat(f, 2, axis=1), axis=1).tobytes() for f in figs)), 'pictures', 1000),
        ('figures with a ring, 18 dots wide, 8 bits a dot', here(b''.join(ringed(f).tobytes() for f in figs)), 'pictures', 1000),
        ('one pattern alone', here(nibbles(figs[0].astype(np.uint8))), 'pictures', 128),
        ('patterns with 15 colours inside', here(many), 'pictures', 5000),
        ('packed patterns', here(zlib.compress(four)), 'dense', 1000)] + [(n, here(t), 'tables', len(t)) for n, t in tables]


def _release_cases():
    """[(what, the record, the record before, 'fault', 'warning' or None)]"""
    rec = lambda md5, carried=None, mark='beta': dict(dict(name='made_up', outputs={'sprites': {'md5': md5}}, mark={'mark': mark}), **(
        {'carried': dict(carried, build=carried.get('build', md5))} if carried else {}))
    some, none = {'pictures': 5120, 'copies': 0}, {'pictures': 0, 'copies': 90}
    return [('a new game with pictures', rec('1', some), None, 'fault'),
            ('a new version with pictures', rec('2', some), rec('1', some), 'fault'),
            ('a new version with no more than chance gives', rec('2', dict(none, pictures=CHANCE - 1)), rec('1'), 'warning'),
            ('a new version with masks', rec('2', dict(none, masks=5000)), rec('1'), 'warning'),
            ('the same with a reason', rec('2', dict(some, why='painted by its author')), rec('1', some), None),
            ('a version of before with pictures', rec('1', some), rec('1'), 'warning'),
            ('a new version without', rec('2', none), rec('1', some), None),
            ('a new version nobody measured', rec('2'), rec('1'), 'warning'),
            ('a new version, the old one measured', rec('2', dict(none, build='1')), rec('1'), 'warning'),
            ('a new version with long copies', rec('2', dict(none, copies=COPIES)), rec('1'), 'warning'),
            ('a new version with two banks of bytes nothing explains', rec('2', dict(none, unexplained=UNKNOWN)), rec('1'), 'warning'),
            ('a first draft', rec('1', some, 'alpha'), None, None)]


def selfcheck():
    np = _np()
    bad = []
    bank, planted = _planted()
    made_up = Game([bank])
    for what, carried, field, least in planted:
        m = measure(carried, made_up, ())
        found = m['copies'] + m['pictures'] + m['masks']
        if m[field] < least or field in ('tables', 'dense') and found:
            bad.append('%s: %d bytes as %s, at least %d expected (%s)' % (what, m[field], field, least, {k: v for k, v in m.items() if k != 'parts'}))
        elif field == 'dense' and ('Not explained: %d bytes' % m['unexplained'] not in text(m) or 'packed data' not in text(m)):
            bad.append('%s: not said: %s' % (what, text(m)))
    balls = lambda r, n: ((np.mgrid[0:n, 0:n] - (n - 1) / 2) ** 2).sum(0) <= r * r              # a game's round shapes against those of another
    other = b''.join(np.packbits(balls(r / 2, 32), axis=1).tobytes() for r in range(12, 30))
    balls = [balls(r / 2, 16) * 3 + (balls(r / 2 - 2, 16) * -1) for r in range(12, 16)]
    m = measure({'bank 30': b''.join((a[:, ::2] << 4 | a[:, 1::2]).astype(np.uint8).tobytes() for a in balls).ljust(BANK, b'\0')}, [other.ljust(BANK, b'\0')], ())
    if m['pictures']:
        bad.append('round shapes count as those of any game with round shapes: %d bytes' % m['pictures'])
    three = [[i >> 2 - k & 1 if k < 3 else 2 for k in (0, 1, 2, 3)] * 4 for i in range(8)] * 2   # a table of every cell of three dots, in 8 colours
    cells = b''.join((c[:, ::2] << 4 | c[:, 1::2]).astype(np.uint8).tobytes() for c in (np.choose(three, (15, n, 0)) for n in range(1, 9)))
    m = measure({'bank 30': cells.ljust(BANK, b'\0')}, [(bytes(i << 5 | i << 1 for i in range(8)) * 64).ljust(BANK, b'\0')], ())
    if m['pictures']:
        bad.append('a table that counts is a picture: %d bytes' % m['pictures'])
    again = [(n, c) for n, c, f, _ in planted if f == 'copies'][0]
    if measure(again[1], [bank], [('a ROM', bank)])['copies'] > 20:
        bad.append('what the computer\'s ROM holds too counts as the game\'s')
    for what, rec, old, want in _release_cases():
        got = release_fault(rec, old)
        if (bool(got[0]), bool(got[1])) != (want == 'fault', want == 'warning'):
            bad.append('%s: %r, not %s' % (what, got, want))
    rng = np.random.default_rng(7)
    game = rng.integers(0, 256, BANK, np.uint8)
    game[:4096] = 0
    g = Game([game.tobytes()])
    dots = np.unpackbits(game[0x2000:0x2000 + 72].reshape(24, 3), axis=1).astype(bool)      # a figure of 24 x 24

    def pats(a, value=1):
        big = np.zeros((32, 32), np.uint8)
        big[1:25, 1:25] = np.where(a, value, 0)
        big[0:26, 0:26] = np.where((big[0:26, 0:26] == 0) & (rng.integers(0, 3, (26, 26)) == 0), 3, big[0:26, 0:26])   # an outline of its own colour
        return b''.join((big[y:y + 16, x:x + 16][:, ::2] << 4 | big[y:y + 16, x:x + 16][:, 1::2]).astype(np.uint8).tobytes() for y in (0, 16) for x in (0, 16))
    plain = lambda d: {'bank 30': d.ljust(BANK, b'\0')}
    for what, data, field in (('a picture', pats(dots), 'pictures'), ('turned', pats(np.rot90(dots)), 'pictures'),
                              ('mirrored', pats(dots[:, ::-1]), 'pictures'), ('a copy', bytes(300) + game[0x3000:0x3030].tobytes(), 'copies'),
                              ('a mirrored copy', bytes(300) + Game.mirror(game[0x3000:0x3030]).tobytes(), 'copies')):
        m = measure(plain(data), g, ())
        if not m[field]:
            bad.append('derived: %s not found: %r' % (what, m))
    a = np.unpackbits(game[0x3000:0x3030].reshape(16, 3), axis=1)
    moved = np.packbits(np.pad(a, ((0, 0), (3, 5))), axis=1).tobytes()
    if measure(plain(bytes(40) + moved), g, ())['copies'] < 32:
        bad.append('derived: a picture shifted 3 dots not found')
    own = rng.integers(0, 256, 4096, np.uint8).tobytes()
    m = measure(plain(own), g, ())
    if m['derived']:
        bad.append('derived: bytes of our own counted: %r' % m)
    if measure(plain(bytes(9)), g, ())['derived'] or notice(measure({}, g, ())):
        bad.append('derived: an empty bank counted')
    import contextlib
    import io
    import os
    import tempfile
    with tempfile.TemporaryDirectory() as d:                    # wrong use: one line and exit 2, no traceback
        other, patch = os.path.join(d, 'notes.txt'), os.path.join(d, 'x.nxc')
        for p in (other, patch):
            with open(p, 'wb') as f:
                f.write(b'no build and no patch')
        for argv, word in (([other], '--game'), ([other, '--game', other], 'notes.txt'), ([patch, '--game', other], 'x.nxc'),
                           ([patch, '--game', os.path.join(d, 'gone.z80')], 'gone.z80')):
            said = io.StringIO()
            try:
                with contextlib.redirect_stdout(said), contextlib.redirect_stderr(said):
                    code = main(argv)
            except SystemExit as e:
                code = e.code
            except Exception as e:                              # noqa: BLE001 - the traceback a user met
                code = repr(e)
            if code != 2 or word not in said.getvalue():
                bad.append('derived: %s: exit %s, %r' % (' '.join(map(os.path.basename, argv)), code, said.getvalue()[-200:]))
    return bad


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description='What a build or patch carries of the game')
    ap.add_argument('file', nargs='?')
    ap.add_argument('--game', help='the game file (a patch: one it accepts; a build: the snapshot it was made from)')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--record', metavar='SLUG', help='write the number and the notice into docs/records/SLUG.json')
    ap.add_argument('--own', action='append', default=[], metavar='BANK:FROM-TO=WHY', help='a table of the build\'s own that is taken for a '
                    'picture or a copy, and where it comes from (hex places; with --record it stays known); repeatable')
    ap.add_argument('--why', help='with --record: why this release may carry the pictures found')
    ap.add_argument('--release', action='store_true', help='the changed records against --base: no new version carries pictures without a reason')
    ap.add_argument('--base', default='origin/main')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.release:
        return 1 if release(a.base) else 0
    if a.file and not a.game and not a.selfcheck:
        ap.error('--game is missing: the game file this build or patch was made from')
    if a.selfcheck or not a.file:
        bad = selfcheck()
        print('derived selfcheck: %s' % ('PASS' if not bad else 'FAIL ' + '; '.join(bad)))
        return 1 if bad else 0
    patch = a.file.lower().endswith('.nxc')
    try:
        own = [] if patch or not a.own else named(*_opened(a.file, a.game), a.own)
        m = of_nxc(a.file, a.game) if patch else of_nex(a.file, a.game, tables=own)
    except OSError as e:
        print('derived: %s cannot be read: %s' % (e.filename or a.file, e.strerror))
        return 2
    except (ValueError, IndexError, KeyError) as e:             # no build or patch, or not the game file it goes with (nxc.Wrong is a ValueError)
        print('derived: %s with --game %s: %s' % (a.file, a.game, e if isinstance(e, ValueError) else 'not a whole build or patch'))
        return 2
    print(json.dumps(m) if a.json else text(m))
    if a.record:
        print('record: %s' % in_record(a.record, a.file, m, own, a.why))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
