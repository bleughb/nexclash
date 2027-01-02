"""Pictures made at start-up: a .nex or a patch holds a RECIPE, and makes the build's picture banks itself, once, before the
game starts, from the game's own banks in memory (the player's copy). Shared by every engine; no game stands here.

An engine that makes its patterns on the PC says the same in steps and hands them over:

    r = startpics.Recipe()
    r.size(26, 26)                          # a canvas: a byte a dot, all 0
    r.read(INK, address, 3, 24, x=1, y=1)   # the game's bytes: a dot that is set gets the bit INK
    r.near(INK, INK, LINE)                  # a dot beside one: the outline (up, down, left, right)
    r.map({INK: 1, LINE: 3})                # bits -> palette entries
    r.dest(bank, offset); r.cut([(0, 0), (16, 0)])      # 16 x 16 patterns of 4 bits, one behind the other
    patch.start_pictures = r                # patch.extra_banks keeps the pictures as the PC makes them: what the recipe must give

z80tonex.convert does the rest (install, checked): it runs the recipe on the very banks that go into the .nex, compares every byte with the
engine's own pictures (a difference stops the build), leaves the made bytes empty, and adds one bank with asm/startpics.asm and
the recipe. The loader stub calls it before the engine's setup, at 28 MHz with interrupts off: play, its timing and the start
state are those of a build with the pictures inside.

Two programs read a recipe: the Z80 one (asm/startpics.asm) and run() here. prove(nex) starts a build in the Next model with
the real Z80 code and compares every page with run()'s. nextboot.boot uses run() in its place (the same bytes, seconds saved).
"""
import collections
import hashlib
import json
import os

PAGE, BANK = 0x2000, 0x4000                     # not-address: a Next page, a bank
CODE, WINDOW, CANVAS = 0x2000, 0x4000, 0x8000   # not-address: slot 1, slots 2-3, slots 4-5
LINE = 128                                      # not-address: dots of a canvas line
MAGIC, MAGIC_AT = b'NXPICS1\0', 3
GAME48 = {0x4000: 5, 0x8000: 2, 0xC000: 0}      # not-address: the banks a 48K game (or a 128K one with bank 0) runs in
PRINTER = (5, 0x1B00, 0x1C00)                   # not-address: NEXLOAD writes here; the stub puts it back only after the pictures
SPEED = 23.6e6                                  # T a second at 28 MHz with the memory's waits, the slower core's
AIM, MOST = 1.0, 3.0                            # seconds; a key pressed and let go meanwhile is lost: as short as can be
LONG = 14_000_000                               # not-address: instructions the check runs at most: at 5 T each MOST
END, SIZE, READ, MAP, NEAR, FLOOD, PLACES, LIMIT, CELLS, DEST, CUT, COPY, PUT, CALL, PACK, KEEP, FILL, MORE, NEXT, TURN, SPOTS, BESIDE, BOX, RECT, SPAN, FLIP, PAIRS, RUN = range(28)
FIXED = (0, 2, 21, 3, 3, 3, 7, 4, 12, 3, 2, 11, 2, 2, 13, 5, 4, 1, 1, 7, 3, 6, 5, 6, 6, 0, 10, 22)   # bytes behind an op
LIST = {MAP: lambda p: 2 * p[2], CELLS: lambda p: 2 * p[10], CUT: lambda p: 2 * p[1], FILL: lambda p: 2 * p[3], PUT: lambda p: (6 if p[0] else 3) * p[1],
        MORE: lambda p: 7 * p[0], TURN: lambda p: 2 * p[1], SPOTS: lambda p: (10 if p[0] & 1 else 6) * p[1], RECT: lambda p: 2 * p[5],
        RUN: lambda p: p[20] | p[21] << 8}      # bytes of the list behind them
SMALL = 16                                      # the last op of the small maker (asm/startpics.asm); a recipe with others gets the whole one
WHOLE = 25                                      # the last op of the whole maker; one with PAIRS gets the third, one with RUN the fourth
WORK = 0xE0                                     # not-address: page numbers from here on are a recipe's work pages (Recipe.run()); layout() gives them real ones
NAMED = {READ: (15, 16), CELLS: (4, 5), DEST: (0,), COPY: (0, 1, 4, 5), PACK: (5,), TURN: (2,), SPOTS: (2,), PAIRS: (2, 3), RUN: range(6)}      # bytes of an op that are pages
AROUND = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))         # beside()'s neighbours: line, dot; bit 0 the first


def _np():
    import numpy
    return numpy


def profile(whole=False):
    """0 the small maker, 1 the whole one, 2 the one with PAIRS, 3 the one with RUN"""
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, 'docs', 'profiles', ('startpics.json', 'startpics_more.json', 'startpics_pairs.json', 'startpics_run.json')[int(whole)]), encoding='utf-8') as f:
        h = json.load(f)['hooks']
    return bytes.fromhex(h['code']), {k: int(v, 16) for k, v in h['syms'].items()}


def w16(v):
    return (int(v) & 0xFFFF).to_bytes(2, 'little')


def spot(x, y):
    """A dot's place on the canvas"""
    if not (-1 <= x < LINE - 1 and -1 <= y < LINE - 1):
        raise ValueError('startpics: dot %d,%d is off the canvas' % (x, y))
    return CANVAS + LINE * (y + 1) + x + 1


class Recipe:
    """The steps, as bytes. Addresses: a number is the game's address (view: {slot base: bank}), a pair is (bank, offset), or (what run()
    gave back, address): the memory as a routine left it."""

    def __init__(self, view=None, bank=None, printer=False):
        """bank: where the maker goes; none: behind the build's last bank. printer: pictures lie in the printer buffer: the loader
        stub puts the game's bytes back there before the maker runs, too (the build needs keep_printer_buffer)"""
        self.view, self.bank, self.printer = dict(view or GAME48), bank, printer
        self.out, self.pieces, self.calls, self.lines, self.w, self.h = bytearray(), {}, [], 0, 0, 0
        self.target = None
        self.works = {}                                 # run()'s work pages: {address: WORK + n}
        self.whole, self.marks = False, []              # an op of the whole maker is used; where the recipe may go on in another page

    def mark(self):
        """Between two pictures: a long recipe may turn a page here"""
        self.marks.append(len(self.out))

    # ---- places
    def place(self, a):
        """(page, the page behind it, place in the window)"""
        if isinstance(a, tuple) and isinstance(a[0], dict):
            view, at = a
            first, behind = view[at & 0xE000], view.get(at + PAGE & 0xE000)     # not-address: a page's first address
            return first, first if behind is None else behind, WINDOW + (at & PAGE - 1)
        if isinstance(a, tuple):
            bank, off = a
            p = 2 * bank + (off >> 13)
            return p, p ^ 1 if not p & 1 else p, WINDOW + (off & PAGE - 1)
        page = lambda at: 2 * self.view[at & 0xC000] + (at >> 13 & 1) if at & 0xC000 in self.view else None      # noqa: E731
        first = page(a)
        if first is None:
            raise ValueError('startpics: %04X is no memory of the game' % a)
        behind = page(a + PAGE & 0xFFFF)
        return first, first if behind is None else behind, WINDOW + (a & PAGE - 1)

    def _reach(self, a, ends, what):
        """Every byte of a step must be inside the two pages it maps"""
        first = min(ends)                                       # the pages are those of the lowest byte, whichever is read first
        page, behind, lo = self.place((a[0], a[1] + first) if isinstance(a, tuple) else a + first)
        at, hi = lo - first, lo - first + max(ends)
        if lo < WINDOW or hi >= WINDOW + 2 * PAGE or (behind == page and hi >= WINDOW + PAGE):
            raise ValueError('startpics: %s reaches %04X-%04X outside its two pages: read it in parts' % (what, lo, hi))
        return page, behind, at

    def _op(self, op, fixed=b''):
        if len(fixed) != FIXED[op]:
            raise ValueError('startpics: op %d takes %d bytes, not %d' % (op, FIXED[op], len(fixed)))
        self.whole = max(int(self.whole), (op > SMALL) + (op > WHOLE) + (op >= RUN))
        self.out += bytes([op]) + fixed

    # ---- the canvas
    def size(self, w, h):
        if not (0 < w < LINE - 1 and 0 < h < LINE - 1):
            raise ValueError('startpics: a canvas of %d x %d dots' % (w, h))
        self.w, self.h = w, h
        self.lines = max(self.lines, h + 2)
        self._op(SIZE, bytes([w, h]))

    def read(self, bits, a, wide, lines, byte=1, line=None, x=0, y=0, turn='', flip=False, invert=False, keep=0xFF, again=()):
        """The game's bytes as dots: `wide` bytes a line, `lines`; `byte`, `line`: from one byte, one line to the next (line order:
        1 and wide; column order: lines and 1; bottom up: a negative line; a mask byte beside each picture byte: 2). x, y: where on the
        canvas the turned picture stands. turn: 'R' clockwise, then 'X', 'Y' mirrors. flip: bit 0 is the left dot. invert: the clear bits. keep: the bits of each
        byte that belong to the picture. again: [(a, x, y, keep)]: the same read at other places (seven bytes each)"""
        line = wide * byte if line is None else line
        page, behind, at = self._reach(a, [i * byte + j * line for i in (0, wide - 1) for j in (0, lines - 1)], 'a picture')

        def where(sx, sy, x=x, y=y):
            w, h = 8 * wide, lines
            if flip:
                sx = sx & ~7 | 7 - (sx & 7)
            if 'R' in turn:
                sx, sy, w, h = h - 1 - sy, sx, h, w
            return x + (w - 1 - sx if 'X' in turn else sx), y + (h - 1 - sy if 'Y' in turn else sy)
        spots = [spot(*where(sx, sy)) for sx, sy in ((0, 0), (1, 0), (8 if wide > 1 else 0, 0), (0, 1 if lines > 1 else 0))]
        for px, py in (where(*c, *at) for at in [(x, y)] + [q[1:3] for q in again] for c in ((0, 0), (8 * wide - 1, lines - 1))):
            if not (0 <= px < self.w and 0 <= py < self.h):
                raise ValueError('startpics: a picture reaches dot %d,%d of a canvas of %d x %d' % (px, py, self.w, self.h))
        dot = spots[1] - spots[0]
        eight = spots[2] - spots[0] if wide > 1 else 8 * dot
        self.whole = max(int(self.whole), keep != 0xFF)
        if flip and wide > 1 and eight != 8 * dot:
            if again or keep != 0xFF:
                raise ValueError('startpics: read(): flip with keep or again: read a byte wide')
            # bits run against the bytes: a column of bytes at a time
            for i in range(wide):
                self._op(READ, bytes([bits]) + w16(spot(*where(8 * i, 0))) + w16(dot) + w16(8 * dot) + w16(spots[3] - spots[0]) + bytes([1, lines])
                         + w16(byte) + w16(line) + bytes([page, behind]) + w16(at + i * byte) + bytes([0xFF * bool(invert), 0]))
            return
        self._op(READ, bytes([bits]) + w16(spots[0]) + w16(dot) + w16(8 * dot) + w16(spots[3] - spots[0]) + bytes([wide, lines])
                 + w16(byte) + w16(line) + bytes([page, behind]) + w16(at) + bytes([0xFF * bool(invert), ~keep & 255]))
        ends = [i * byte + j * line for i in (0, wide - 1) for j in (0, lines - 1)]
        for i in range(0, len(again), 255):
            self._op(MORE, bytes([len(again[i:i + 255])]))
            for a2, x2, y2, keep2 in again[i:i + 255]:
                page, behind, at = self._reach(a2, ends, 'a picture')
                self.out += w16(spot(*where(0, 0, x2, y2))) + bytes([page, behind]) + w16(at) + bytes([~keep2 & 255])

    def pairs(self, a, wide, lines, light, dark, body, inside):
        """A figure of byte pairs (mask, ink), line behind line, to the canvas's first dot in one step (read, near and map take four times as
        long): its edge gets `light`, or `dark` where the ink is set, the rest `body` or `inside`. Solid: the mask is clear or the ink set, or
        one open dot between four of those. The edge: a solid dot with an open one above, below, left or right"""
        if not (0 < wide <= 14 and 8 * wide <= self.w and 0 < lines <= self.h):         # not-address: bytes a line it has room for
            raise ValueError('startpics: pairs() of %d x %d on a canvas of %d x %d' % (8 * wide, lines, self.w, self.h))
        size = 2 * wide * lines
        if isinstance(a, tuple) and not isinstance(a[0], dict) and (a[1] & PAGE - 1) + size > PAGE:            # on into the next page, the next bank's too
            page, at = 2 * a[0] + (a[1] >> 13), WINDOW + (a[1] & PAGE - 1)
            behind = page + 1
        else:
            page, behind, at = self._reach(a, [0, size - 1], 'a picture')
        self._op(PAIRS, bytes([wide, lines, page, behind]) + w16(at) + bytes([light, dark, body, inside]))

    def map(self, table, other=None):
        """Every dot through a table {value: value}; the values not named stay, or all become `other`"""
        pairs = sorted(table.items())
        self._op(MAP, bytes([other is not None, other or 0, len(pairs)]))
        self.out += b''.join(bytes(p) for p in pairs)

    def near(self, touch, forbid, bits):
        """A dot with none of `forbid` that has a dot with one of `touch` above, below, left or right gets `bits`. The Z80 code sets the dots as
        it goes, so a dot just set must not be one it looks for: `bits` shares none with `touch`, whatever `forbid` says"""
        if bits & touch:
            raise ValueError('startpics: near() must not set what it looks for: give the new dots a bit of their own, map() makes one value of it')
        self._op(NEAR, bytes([touch, forbid, bits]))

    def beside(self, touch, around, least, forbid, bits, none=False):
        """A dot with none of `forbid` whose neighbours in `around` [(line, dot): one of AROUND] hold a bit of `touch`, at least `least` of them
        (none: hold none of them), gets `bits`. All eight and `least` 1: the dot itself counts too, and it takes half the time. near() is this with up, down, left, right and 1, and quicker"""
        if bits & touch:
            raise ValueError('startpics: beside() must not set what it looks for (see near())')
        self._op(BESIDE, bytes([touch, sum(1 << AROUND.index(tuple(a)) for a in around), least, forbid, bits, bool(none)]))

    def span(self, touch, forbid, far, down, bits, only=False):
        """A dot with none of `forbid` between two dots with a bit of `touch`, each up to `far` dots away, on its line (down: in its column),
        gets `bits`; only: no dot gets them, those that have them and are not between two lose them (a line's pass, then a column's: both)"""
        if bits & touch or not 0 < far < LINE:
            raise ValueError('startpics: span() must not set what it looks for')
        self._op(SPAN, bytes([touch, forbid, far, bool(down), bits, bool(only)]))

    def flip(self):
        """The canvas mirrored, left for right: a picture that stands in the build both ways is made once"""
        self._op(FLIP)

    def box(self, x, y, w, h, bits):
        """The dots of a box get `bits`"""
        if not (0 <= x and 0 <= y and 0 < w and 0 < h and x + w <= self.w and y + h <= self.h):
            raise ValueError('startpics: box() leaves the canvas')
        self._op(BOX, w16(spot(x, y)) + bytes([w, h, bits]))

    def flood(self, mask, value, bits):
        """The dots with (dot AND mask) = value that hang together with the canvas's edge get `bits`: the outside of a figure"""
        if value == mask or bits & mask == 0:
            raise ValueError('startpics: flood() would not end')
        self._op(FLOOD, bytes([mask, value, bits]))

    def fill(self, dots, mask, value, bits):
        """From each [(x, y)]: the closed place it stands in, of dots with (dot AND mask) = value, gets `bits`. closed() gives the dots: much
        quicker than flood(), and a dot's place is no picture"""
        if value == mask or bits & mask == 0 or not dots:
            raise ValueError('startpics: fill() would not end, or has no dot')
        for i in range(0, len(dots), 255):
            part = dots[i:i + 255]
            self._op(FILL, bytes([mask, value, bits, len(part)]))
            self.out += b''.join(w16(spot(x, y)) for x, y in part)

    def places(self, mask, value, most, small, large, mark=0x80):
        """The closed places with (dot AND mask) = value, each by its size: up to `most` dots get `small`, larger ones `large`. mark: a
        bit of the mask no dot has"""
        if not (mark & mask and not mark & value and small & mask and large & mask) or (small | large) & mark or value == mask:
            raise ValueError('startpics: places(): the mark and both results must be bits of the mask')
        self._op(PLACES, bytes([mask, value, mark]) + w16(most) + bytes([small, large]))

    def limit(self, bits, most):
        """More than `most` dots with one of `bits`: they are taken off again, all of them"""
        self._op(LIMIT, bytes([bits]) + w16(most) + bytes([~bits & 255]))

    def keep(self, x, y, w, h, bits=0):
        """The dots of a box keep only `bits` (0: they are wiped)"""
        if not (0 <= x and 0 <= y and x + w <= LINE - 1 and y + h <= LINE - 1 and w > 0 and h > 0):
            raise ValueError('startpics: keep() leaves the canvas')
        self.lines = max(self.lines, y + h + 1)
        self._op(KEEP, w16(spot(x, y)) + bytes([w, h, bits]))

    def cells(self, a, wide, lines, table, line=None, x=0, y=0):
        """A byte of the game for each 8 x 8 cell (attributes, a colour table) -> bits on its dots; bytes not in the table: none"""
        line = wide if line is None else line
        page, behind, at = self._reach(a, [0, wide - 1, line * (lines - 1), line * (lines - 1) + wide - 1], 'a table of cells')
        if not table or x + 8 * wide > self.w or y + 8 * lines > self.h:
            raise ValueError('startpics: cells() off the canvas or without a table')
        self._op(CELLS, w16(spot(x, y)) + bytes([wide, lines, page, behind]) + w16(at) + w16(line) + bytes([len(table), 0]))
        self.out += b''.join(bytes(p) for p in sorted(table.items()))

    def dot(self, dots):
        """[(x, y, value)] of our own"""
        for i in range(0, len(dots), 255):
            part = dots[i:i + 255]
            self._op(PUT, bytes([0, len(part)]))
            self.out += b''.join(w16(spot(x, y)) + bytes([v]) for x, y, v in part)

    def paint(self, rows):
        """[(x, y, eight values 0-15)]: colours of a paint file, on the dots the picture has; 0 leaves the dot's own"""
        for i in range(0, len(rows), 255):
            part = rows[i:i + 255]
            self._op(PUT, bytes([1, len(part)]))
            self.out += b''.join(w16(spot(x, y)) + bytes(v[k] << 4 | v[k + 1] for k in (0, 2, 4, 6)) for x, y, v in part)

    # ---- the banks
    def dest(self, bank, off=0):
        self.target = [bank, off]
        self._op(DEST, bytes([2 * bank + (off >> 13)]) + w16(off & PAGE - 1))

    def cut(self, at, bits=4):
        """[(x, y)] of 16 x 16 dots -> patterns of 4 or 8 bits a dot, one behind the other from dest()"""
        if self.target is None or self.target[1] % (32 * bits):
            raise ValueError('startpics: cut() needs dest() at a whole pattern')
        for x, y in at:
            if x + 17 > LINE or y + 17 > LINE:
                raise ValueError('startpics: a cut at %d,%d leaves the canvas' % (x, y))
            self.lines = max(self.lines, y + 17)
        for i in range(0, len(at), 255):
            part = at[i:i + 255]
            self._op(CUT, bytes([bits == 8, len(part)]))
            self.out += b''.join(w16(spot(x, y)) for x, y in part)

    def rect(self, at, w, h, bits=8, step=None):
        """[(x, y)] of w x h dots -> lines of 8 or 4 bits a dot, `step` bytes apart (none: one behind the other), from dest() on"""
        step = w * bits // 8 if step is None else step
        if self.target is None or w * bits % 8 or not 0 < h * step <= PAGE:
            raise ValueError('startpics: rect() needs dest(), whole bytes and up to a page')
        for x, y in at:
            if x + w + 1 > LINE or y + h + 1 > LINE:
                raise ValueError('startpics: a rectangle at %d,%d leaves the canvas' % (x, y))
            self.lines = max(self.lines, y + h + 1)
        for i in range(0, len(at), 255):
            part = at[i:i + 255]
            self._op(RECT, bytes([bits == 8, w, h]) + w16(step) + bytes([len(part)]))
            self.out += b''.join(w16(spot(x, y)) for x, y in part)

    def turn(self, bank, off, size, table, bits=4):
        """Finished pictures through a table of colours {from: to}"""
        while size:
            n = min(size, PAGE)
            self._op(TURN, bytes([bits == 8, len(table), 2 * bank + (off >> 13)]) + w16(off & PAGE - 1) + w16(n))
            self.out += b''.join(bytes(p) for p in sorted(table.items()))
            size, off = size - n, off + n

    def spots(self, bank, rows, bits=4, anywhere=False):
        """[(offset, eight values)]: colours of a paint file on finished pictures, on the dots they have (anywhere: on the others too); 0
        leaves the dot. By offset"""
        by = {}
        for off, v in rows:
            by.setdefault(2 * bank + (off >> 13), []).append((off & PAGE - 1, v))
        for page, have in sorted(by.items()):
            for i in range(0, len(have), 255):
                part = have[i:i + 255]
                self._op(SPOTS, bytes([(bits == 8) | 2 * bool(anywhere), len(part), page]))
                self.out += b''.join(w16(o) + (bytes(v) if bits == 8 else bytes(v[k] << 4 | v[k + 1] for k in (0, 2, 4, 6))) for o, v in part)

    def copy(self, a, size, bank, off, mirror=False):
        """Bytes of the game as they are, or each mirrored"""
        while size:
            n = min(size, PAGE)
            page, behind, at = self._reach(a, [0, n - 1], 'a copy')
            p = 2 * bank + (off >> 13)
            if (off & PAGE - 1) + n > PAGE and p & 1:
                raise ValueError('startpics: a copy over the end of bank %d' % bank)
            self._op(COPY, bytes([page, behind]) + w16(at) + bytes([p, p | 1]) + w16(CANVAS + (off & PAGE - 1)) + w16(n) + bytes([bool(mirror)]))
            size, off, a = size - n, off + n, (a[0], a[1] + n) if isinstance(a, tuple) else a + n

    def pack(self, bits, bank, off, wide, lines, byte=1, line=None, x=0, y=0, join=False):
        """Dots with one of `bits` as bytes of eight (a mask, a shifted picture)"""
        line = wide * byte if line is None else line
        ends = [i * byte + j * line for i in (0, wide - 1) for j in (0, lines - 1)]
        page, behind, at = self._reach((bank, off), ends, 'a packed picture')
        if x + 8 * wide > LINE - 1:
            raise ValueError('startpics: pack() leaves the canvas')
        self.lines = max(self.lines, y + lines + 1)
        self._op(PACK, bytes([bits]) + w16(spot(x, y)) + bytes([wide, lines, page]) + w16(at) + w16(byte) + w16(line) + bytes([bool(join)]))

    # ---- a routine
    def run(self, at, work=(), keep=(), view=None, put=None, a=0, f=0, bc=0, de=0, hl=0, ix=0, iy=0):
        """A Z80 routine called once, for pictures that do not lie open in the game's memory: packed, as run lengths, behind tables of the game's
        own. `at`: the game's routine at its own address, or a small one of the engine's that `put` lays down. -> the memory as it leaves it, for
        the steps behind: read((that, address), ...), copy(), cells(), pairs(); a later run that works on the same pages changes it.

        Pages: 0x4000-0xFFFF as the game has it (view: {slot base: bank} where this call wants others, a packed bank at 0xC000 for one). Below
        0x4000 stand the maker and the recipe: no ROM, no routine of the ROM; a game's routine that calls one gets other bytes by `put`.
        Where it may write: `work` and `keep`, addresses of whole pages (0x4000, 0x6000 ... 0xE000). There the routine sees a work page of the
        maker's own: `work` first gets a copy of the game's page (7 ms each), `keep` stays as the last run left it (at the start empty). The game's
        own pages are never changed: when play starts its memory is as before. put: {address: bytes}, written there before the call: variables,
        a RET, an engine's routine; never the game's bytes (derived.py counts them). The build's own hooks stand in the game's code by now: go in
        behind one.
        Registers as given, the second set unknown; the stack is the maker's, 510 bytes, unless the routine sets its own in a work page; 28 MHz,
        interrupts off. It comes back by RET.
        Refused when the build is made, with the address: a write anywhere else, a byte read or run below 0x4000 (the stack apart), a port
        but the border's, a NextReg, EI, HALT, LD A,R and LD A,I; and a run that is not back before all runs together take MOST seconds: on the
        Next the same bytes take the same way, so what came back here comes back there. Its time counts toward MOST like every step's.
        The twin has no second version of it: run() runs the same bytes in the toolkit's simulator (_call())."""
        view, out = {**self.view, **(view or {})}, {}
        for base in range(WINDOW, 1 << 16, PAGE):
            bank = view.get(base & 0xC000)
            if bank is None:
                raise ValueError('startpics: run(): no bank at %04X' % base)
            out[base] = 2 * bank + (base >> 13 & 1)
        for base in [*work, *keep]:
            if base not in out:
                raise ValueError('startpics: run(): %04X is no page\'s first address in 0x4000-0xFFFF' % base)
            self.works.setdefault(base, WORK + len(self.works))
        self.mark()
        for base in work:
            n = self.works[base]
            self.copy((out[base] >> 1, (out[base] & 1) * PAGE), PAGE, n >> 1, (n & 1) * PAGE)
        out.update({base: self.works[base] for base in [*work, *keep]})
        data = bytearray()
        for to, more in sorted((put or {}).items()):
            if any(out.get(q & 0xE000, 0) < WORK for q in (to, to + max(len(more), 1) - 1)):
                raise ValueError('startpics: run() puts bytes at %04X, no work page' % to)
            for i in range(0, len(more), 255):
                data += w16(to + i) + bytes([len(more[i:i + 255])]) + bytes(more[i:i + 255])
        self._op(RUN, bytes(out.values()) + w16(at) + bytes([f, a]) + b''.join(w16(v) for v in (bc, de, hl, ix, iy, len(data))))
        self.out += data
        return out

    # ---- shared pieces
    def piece(self, name, steps):
        """Steps many pictures share, stored once: steps(recipe) the first time, a call each time"""
        if name not in self.pieces:
            keep, self.out = self.out, bytearray()
            steps(self)
            self.pieces[name], self.out = bytes(self.out) + bytes([END]), keep
        self.calls.append((len(self.out) + 1, name))
        self._op(CALL, bytes(2))

    def bytes_at(self, origin, lo=0, hi=None, end=bytes([END]), work=None):
        """The finished recipe, for a place in slot 0; lo, hi, end: a part of it (paged()). work: the first work page's real number"""
        hi = len(self.out) if hi is None else hi
        out, at = bytearray(self.out[lo:hi]) + end, {}
        calls = [(where - lo, name) for where, name in self.calls if lo <= where < hi]
        used = {name for _w, name in calls}
        for name, data in self.pieces.items():
            if name in used or (lo, hi) == (0, len(self.out)):
                at[name] = origin + len(out)
                out += data
        for where, name in calls:
            out[where:where + 2] = w16(at[name])
        return bytes(out if work is None else _placed(out, lambda n: n - WORK + work if n >= WORK else n))

    def paged(self, first, pages, work=None):
        """The recipe over several pages: [bytes for slot 0], the first from address `first` on; pages: the numbers of the pages behind it.
        Each part ends with a step to the next, and brings the shared pieces it calls"""
        out, lo, origin = [], 0, first
        cuts = sorted(set(self.marks) | {len(self.out)})
        while True:
            fit = [hi for hi in cuts if hi > lo and origin + len(self.bytes_at(origin, lo, hi, bytes(2))) <= PAGE]
            if lo < len(self.out) and not fit:
                if origin:                                      # nothing fits behind the code: the next page
                    hi = lo
                else:
                    raise ValueError('startpics: a picture\'s steps are longer than a page')
            else:
                hi = max(fit, default=lo)
            last = hi == len(self.out)
            out.append(self.bytes_at(origin, lo, hi, bytes([END]) if last else bytes([NEXT, pages[len(out)] if len(out) < len(pages) else 0]), work))
            if last:
                return out
            lo, origin = hi, 0


def _placed(data, change):
    """A recipe's bytes with change(page) in place of every page they name"""
    data, i = bytearray(data), 0
    while i < len(data):
        op, p = data[i], data[i + 1:i + 1 + FIXED[data[i]]]
        behind = i + 1 + FIXED[op]
        n = LIST[op](p) if op in LIST else 0
        for k in [i + 1 + q for q in NAMED.get(op, ())] + ([behind + 7 * j + q for j in range(p[0]) for q in (2, 3)] if op == MORE else []):
            data[k] = change(data[k])
        i = behind + n
    return data


# ---- the twin: the same bytes read by Python ----------------------------------------------------------------------------------

_RAN = collections.OrderedDict()                        # RUN's results: a build is looked at many times, and a routine does the same every time


def _call(p, puts, get, ours):
    """RUN's twin: the routine's own bytes in the toolkit's Z80 simulator, every access looked at. p: the step's 22 bytes; puts: [(place, bytes)];
    get(page); ours(page): a work page? -> T. ValueError says what the routine did that Recipe.run() does not allow"""
    from . import sk, z80n
    syms = profile(3)[1]
    back, low, top, entry = syms['run_back'], syms['stack_low'], syms['stack_top'], p[6] | p[7] << 8
    who = 'startpics: the routine at %04X ' % entry
    free = [False, False] + [ours(n) for n in p[:6]]
    if len({n for n, mine in zip(p[:6], free[2:]) if mine}) != sum(free):
        raise ValueError(who + 'has one work page in two places')
    data = bytearray(WINDOW) + b''.join(bytes(get(n)) for n in p[:6])
    for at, more in puts:
        if not all(free[a >> 13] for a in range(at, at + len(more))):
            raise ValueError(who + 'gets bytes at %04X, no work page' % at)
        data[at:at + len(more)] = more
    key = hashlib.md5(bytes(p) + bytes(free) + data).digest()
    if key not in _RAN:
        _RAN[key] = _ran(data, free, [p[9], p[8], *(p[i ^ 1] for i in range(10, 20))], entry, back, low, top, who, sk, z80n)
        while len(_RAN) > 4096:                         # not-address: as many as a game's pictures, several builds of it
            _RAN.popitem(last=False)
    left, t = _RAN[key]
    for n, more in zip([n for n, mine in zip(p[:6], free[2:]) if mine], left):
        get(n)[:] = more
    return t


def _ran(data, free, regs, entry, back, low, top, who, sk, z80n):
    """One run. regs: A, F, B, C ... IYl. -> ([each work page as it is left], T)"""
    def no(what):
        raise ValueError(who + what + ' (at %04X)' % R[24])

    class Mem(list):
        def __getitem__(s, a):
            if a < WINDOW and not low <= a < top:
                no('reads or runs %04X: no ROM stands there, put() another instruction in a work page' % a)
            return data[a]

        def __setitem__(s, a, v):
            if not free[a >> 13] and not low <= a < top:
                no('writes to %04X, no work page: %s' % (a, 'work=(0x%04X,)' % (a & 0xE000) if a >= WINDOW else 'nothing below 0x4000 is'))
            data[a] = v

    class Ports:
        def read_port(self, regs, port):
            no('reads port %04X: that is not the same every time' % port)

        def write_port(self, regs, port, value, *x):
            if port & 1:
                no('writes to port %04X: the step maps the pages (view)' % port)
    sim = sk.rw_simulator()(Mem([0] * 65536), {'PC': entry, 'SP': top - 2})
    sim.low_writes = True
    R, ops, mem = sim.registers, sim.opcodes, sim.memory
    z80n.install(sim, lambda reg, v: no('writes NextReg %02X' % reg))
    for table, at, name in ((ops, 0xFB, 'EI'), (ops, 0x76, 'HALT'), (sim.after_ED, 0x57, 'LD A,I'), (sim.after_ED, 0x5F, 'LD A,R')):       # not-address: opcodes
        table[at] = lambda name=name: no('holds ' + name)
    sim.set_tracer(Ports())
    R[:12] = [regs[i] for i in range(12)]                       # not-address: A, F, B ... IYl, as the simulator has them
    data[top - 2:top] = w16(back)
    while R[24] != back:
        ops[mem[R[24]]]()
        if R[25] > MOST * SPEED:
            no('is not back after %.0f s' % MOST)
    return [bytes(data[PAGE * i:PAGE * i + PAGE]) for i in range(2, 8) if free[i]], R[25]


def run(recipe, origin, pages, wrote=None, canvas=None, work=()):
    """The recipe's bytes on {page: bytearray(8192)}; missing pages are made. wrote: {page: bytearray} gets a 1 a byte written.
    (2: eight bits a dot). canvas: a list that gets the last canvas. recipe: slot 0's bytes (indexed by address). work: the numbers
    of run()'s work pages: what is written there is no picture"""
    np = _np()
    rp, back, w, h, spent = origin, 0, 0, 0, 0
    cv = np.zeros((LINE + 2, LINE), np.uint8)           # row, column with the rim: what the Z80's canvas holds
    dest = [0, 0]
    get = lambda n: pages.setdefault(n, bytearray(PAGE))        # noqa: E731
    s16 = lambda v: v - 65536 if v & 0x8000 else v              # noqa: E731
    ours = lambda n: n >= WORK or n in work                     # noqa: E731

    def load(p, i):
        i -= WINDOW
        return get(p[i >> 13])[i & PAGE - 1]

    def store(page, off, data, bits=4):
        get(page)[off:off + len(data)] = data
        if wrote is not None and not ours(page):
            wrote.setdefault(page, bytearray(PAGE))[off:off + len(data)] = bytes([bits // 4]) * len(data)

    def reading(p):
        """READ's steps, by numpy: p: its 21 bytes"""
        src = word(17, p) - WINDOW + np.arange(p[10])[:, None] * s16(word(13, p)) + np.arange(p[9])[None] * s16(word(11, p))
        both = np.frombuffer(bytes(get(p[15])) + bytes(get(p[16])), np.uint8)
        dots = np.unpackbits((both[src] ^ p[19]) & (~p[20] & 255), axis=1).astype(bool).reshape(p[10], -1)
        at = word(1, p) - CANVAS + np.arange(p[10])[:, None] * s16(word(7, p)) + (
            np.arange(p[9])[:, None] * s16(word(5, p)) + np.arange(8)[None] * s16(word(3, p))).reshape(-1)[None]
        flat = cv.reshape(-1)
        flat[at[dots]] |= p[0]
    last = None
    while True:
        op = recipe[rp]
        p = recipe[rp + 1:rp + 1 + FIXED[op]]
        rp += 1 + FIXED[op]
        word = lambda i, p=p: p[i] | p[i + 1] << 8              # noqa: E731
        body = cv[1:h + 1, 1:w + 1]
        if op == END:
            if not back:
                if canvas is not None:
                    canvas.append(body.copy())
                return pages
            rp, back = back, 0
        elif op == CALL:
            rp, back = word(0), rp
        elif op == SIZE:
            w, h = p
            cv[:min(h + 17, LINE), :min(w + 17, LINE)] = 0
        elif op == READ:
            last = bytearray(p)
            reading(p)
        elif op == MORE:
            for i in range(p[0]):
                q = recipe[rp + 7 * i:rp + 7 * i + 7]
                again = bytearray(last)
                again[1:3], again[15:19], again[20] = q[:2], q[2:6], q[6]
                reading(again)
            rp += 7 * p[0]
        elif op == NEXT:
            recipe, rp = bytes(get(p[0])), 0
        elif op == TURN:
            table = np.arange(256, dtype=np.uint8)
            for i in range(p[1]):
                table[recipe[rp + 2 * i]] = recipe[rp + 2 * i + 1]
            rp += 2 * p[1]
            at, n = word(3), word(5)
            both = np.frombuffer(bytes(get(p[2])) + bytes(get(p[2] + 1)) if at + n > PAGE else bytes(get(p[2])), np.uint8)[at:at + n]
            new = (table[both] if p[0] else table[both >> 4] << 4 | table[both & 15]).astype(np.uint8).tobytes()
            store(p[2], at, new[:PAGE - at], 8 if p[0] else 4)
            if len(new) > PAGE - at:
                store(p[2] + 1, 0, new[PAGE - at:], 8 if p[0] else 4)
        elif op == SPOTS:
            for i in range(p[1]):
                off, n = recipe[rp] | recipe[rp + 1] << 8, 8 if p[0] & 1 else 4
                v = recipe[rp + 2:rp + 2 + n]
                rp += 2 + n
                page_, off = p[2] + (off >> 13), off & PAGE - 1
                have = bytearray(get(page_)[off:off + n])
                for k in range(n):
                    for part in (0xFF,) if n == 8 else (0xF0, 0x0F):
                        if v[k] & part and (p[0] & 2 or have[k] & part):
                            have[k] = have[k] & ~part & 255 | v[k] & part
                store(page_, off, have, n)
        elif op == BESIDE:
            hit = (cv & p[0]) == 0 if p[5] else (cv & p[0]) != 0
            wide = np.pad(hit, 1)                   # not-address: a line and a column more, for the canvas's own edge
            n = np.zeros((h, w), np.uint8)
            if p[1] == 0xFF and p[2] == 1:          # the dot itself counts too
                n += wide[2:2 + h, 2:2 + w]
            for k, (dy, dx) in enumerate(AROUND):
                if p[1] >> k & 1:
                    n += wide[2 + dy:2 + dy + h, 2 + dx:2 + dx + w]
            body[(n >= p[2]) & ((body & p[3]) == 0)] |= p[4]
        elif op == SPAN:
            part = body.T if p[3] else body
            ok = _between((part & p[0]) != 0, p[2])
            free = (part & p[1]) == 0
            part[free & ~ok] &= ~p[4] & 255
            if not p[5]:
                part[free & ok] |= p[4]
        elif op == PAIRS:
            both = np.frombuffer(bytes(get(p[2])) + bytes(get(p[3])), np.uint8)[word(4) - WINDOW:][:2 * p[0] * p[1]].reshape(p[1], p[0], 2)
            ink = np.unpackbits(both[:, :, 1], axis=1) == 1
            shut = np.pad((np.unpackbits(both[:, :, 0], axis=1) == 0) | ink, 1)
            four = lambda v: v[:-2, 1:-1] & v[2:, 1:-1] & v[1:-1, :-2] & v[1:-1, 2:]        # noqa: E731
            solid = np.pad(shut[1:-1, 1:-1] | four(shut), 1)
            inner, solid = four(solid), solid[1:-1, 1:-1]
            cv[1:1 + p[1], 1:1 + 8 * p[0]][solid] = np.where(inner, np.where(ink, p[9], p[8]), np.where(ink, p[7], p[6]))[solid]
        elif op == RUN:
            puts, end = [], rp + word(20)
            while rp < end:
                n = recipe[rp + 2]
                puts.append((recipe[rp] | recipe[rp + 1] << 8, bytes(recipe[rp + 3:rp + 3 + n])))
                rp += 3 + n
            spent += _call(bytes(p), puts, get, ours)
            if spent > MOST * SPEED:
                raise ValueError('startpics: the routines take over %.0f s together' % MOST)
        elif op == FLIP:
            body[...] = body[:, ::-1].copy()
        elif op == BOX:
            y, x = divmod(word(0) - CANVAS, LINE)
            cv[y:y + p[3], x:x + p[2]] |= p[4]
        elif op == RECT:
            for i in range(p[5]):
                y, x = divmod((recipe[rp] | recipe[rp + 1] << 8) - CANVAS, LINE)
                rp += 2
                t = cv[y:y + p[2], x:x + p[1]]
                if not p[0] and t.max() > 15:
                    raise ValueError('startpics: a dot of value %d in a picture of 4 bits' % t.max())
                for k, line in enumerate(t if p[0] else t[:, ::2] << 4 | t[:, 1::2]):
                    off, data = dest[1] + k * word(3), line.astype(np.uint8).tobytes()
                    for at in range(0, len(data)):
                        store(dest[0] + (off + at >> 13), off + at & PAGE - 1, data[at:at + 1], 8 if p[0] else 4)
                dest[1] += p[2] * word(3)
                if dest[1] >= PAGE:
                    dest = [dest[0] + 1, dest[1] - PAGE]
        elif op == MAP:
            table = np.arange(256, dtype=np.uint8) if not p[0] else np.full(256, p[1], np.uint8)
            for i in range(p[2]):
                table[recipe[rp + 2 * i]] = recipe[rp + 2 * i + 1]
            rp += 2 * p[2]
            body[:] = table[body]
        elif op == NEAR:
            hit = (cv & p[0]) != 0
            hit = hit[:h, 1:w + 1] | hit[2:h + 2, 1:w + 1] | hit[1:h + 1, :w] | (np.pad(hit, ((0, 0), (0, 1)))[1:h + 1, 2:w + 2])
            body[hit & ((body & p[1]) == 0)] |= p[2]
        elif op in (FLOOD, PLACES, FILL):
            free = (body & p[0]) == p[1]
            left = {(int(y), int(x)) for y, x in zip(*np.nonzero(free))}
            seeds = [divmod((recipe[rp + 2 * i] | recipe[rp + 2 * i + 1] << 8) - CANVAS, LINE) for i in range(p[3])] if op == FILL else []
            rp += 2 * len(seeds)
            starts = [(y - 1, x - 1) for y, x in seeds] if op == FILL else [q for q in sorted(left) if op == PLACES or q[0] in (0, h - 1) or q[1] in (0, w - 1)]
            for q in starts:
                if q not in left:
                    continue
                left.discard(q)
                todo = [q]
                for y, x in todo:
                    for n in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                        if n in left:
                            left.discard(n)
                            todo.append(n)
                if op == FILL and any(y in (0, h - 1) or x in (0, w - 1) for y, x in todo):
                    raise ValueError('startpics: fill() reaches the canvas\'s edge: the place is not closed')
                bits = p[2] if op != PLACES else p[5] if len(todo) <= word(3) else p[6]
                for y, x in todo:
                    body[y, x] |= bits
        elif op == LIMIT:
            if ((body & p[0]) != 0).sum() > word(1):
                body &= p[3]
        elif op == CELLS:
            table = {}
            for i in range(p[10]):
                table.setdefault(recipe[rp + 2 * i], recipe[rp + 2 * i + 1])
            rp += 2 * p[10]
            y0, x0 = divmod(word(0) - CANVAS, LINE)
            for y in range(p[3]):
                for x in range(p[2]):
                    v = table.get(load(p[4:6], word(6) + y * s16(word(8)) + x), 0)
                    cv[y0 + 8 * y:y0 + 8 * y + 8, x0 + 8 * x:x0 + 8 * x + 8] |= v
        elif op == DEST:
            dest = [p[0], word(1)]
        elif op == CUT:
            for i in range(p[1]):
                y, x = divmod((recipe[rp] | recipe[rp + 1] << 8) - CANVAS, LINE)
                rp += 2
                t = cv[y:y + 16, x:x + 16].astype(np.uint8)
                if not p[0] and t.max() > 15:
                    raise ValueError('startpics: a dot of value %d in a pattern of 4 bits' % t.max())
                data = t.tobytes() if p[0] else (t[:, ::2] << 4 | t[:, 1::2]).astype(np.uint8).tobytes()
                store(dest[0], dest[1], data, 8 if p[0] else 4)
                dest[1] += len(data)
                if dest[1] == PAGE:
                    dest = [dest[0] + 1, 0]
        elif op == COPY:
            data = bytes(load(p[0:2], word(2) + i) for i in range(word(8)))
            if p[10]:
                data = bytes(int('{:08b}'.format(v)[::-1], 2) for v in data)
            at = word(6) - CANVAS
            store(p[4], at, data[:PAGE - at])
            if len(data) > PAGE - at:
                store(p[5], 0, data[PAGE - at:])
        elif op == PUT:
            for i in range(p[1]):
                y, x = divmod((recipe[rp] | recipe[rp + 1] << 8) - CANVAS, LINE)
                if not p[0]:
                    cv[y, x] = recipe[rp + 2]
                    rp += 3
                    continue
                for k in range(8):
                    v = recipe[rp + 2 + k // 2] >> (0 if k & 1 else 4) & 15
                    if v and cv[y, x + k]:
                        cv[y, x + k] = v
                rp += 6
        elif op == PACK:
            y0, x0 = divmod(word(1) - CANVAS, LINE)
            for y in range(p[4]):
                for x in range(p[3]):
                    dots = cv[y0 + y, x0 + 8 * x:x0 + 8 * x + 8] & p[0]
                    v = sum(1 << 7 - k for k in range(8) if dots[k])
                    i = word(6) - WINDOW + x * s16(word(8)) + y * s16(word(10))
                    page, off = p[5] + (i >> 13), i & PAGE - 1
                    store(page, off, bytes([v | get(page)[off] if p[12] else v]))
        elif op == KEEP:
            y, x = divmod(word(0) - CANVAS, LINE)
            cv[y:y + p[3], x:x + p[2]] &= p[4]
        else:
            raise ValueError('startpics: op %d at %04X' % (op, rp))


def _between(hit, far, at=None):
    """bool: a dot of `hit` up to `far` places before it on its line, and one after it (the dot itself counts for both)"""
    np = _np()
    at = (np.arange(hit.shape[1]) if at is None else at)[None]
    none = int(at.max()) + 1000
    before = at - np.maximum.accumulate(np.where(hit, at, -1000), axis=1)
    after = np.minimum.accumulate(np.where(hit, at, none)[:, ::-1], axis=1)[:, ::-1] - at
    return (before <= far) & (after <= far)


# ---- into a .nex ---------------------------------------------------------------------------------------------------------------

def layout(recipe, bank):
    """(maker's banks {bank: bytes}, its page): code and recipe, then the canvas; a second bank for a tall canvas or a long recipe. The
    whole maker (recipe.whole, or a recipe over a page): the recipe begins behind the code and goes on behind the canvas, run()'s work pages between"""
    tall, page = bool(recipe.lines > 64), 2 * bank
    if not recipe.whole:
        code, syms = profile()
        data = recipe.bytes_at(len(code))
        long = len(code) + len(data) > PAGE
        data = recipe.bytes_at(0) if long else data
        if len(data) <= PAGE:
            canvas = (page + 2, page + 3) if tall or long else (page + 1, page + 1)
            head = _headed(code, syms, 0 if long else len(code), page + bool(long), canvas)
            first = (bytes(head).ljust(PAGE, b'\0') + data if long else bytes(head) + data).ljust(BANK, b'\0')
            return {bank: first, **({bank + 1: bytes(BANK)} if tall or long else {})}, page
    code, syms = profile(max(1, int(recipe.whole)))
    canvas = (page + 2, page + 3) if tall else (page + 1, page + 1)
    first, n = page + (4 if tall else 2), len(recipe.works)
    rest = [page + 1] * tall + list(range(first + n, WORK))
    parts = recipe.paged(len(code), rest, first if n else None)
    if page + 2 + n + len(parts) > WORK:
        raise ValueError('startpics: no room behind page %d for %d work pages and %d of steps' % (page, n, len(parts)))
    out = {page: bytes(_headed(code, syms, len(code), page, canvas, (first, n))) + parts[0], **dict(zip(rest, parts[1:]))}
    last = max([*canvas, first + n - 1 if n else 0, *out]) // 2
    return {b: b''.join(out.get(2 * b + i, b'').ljust(PAGE, b'\0') for i in (0, 1)) for b in range(bank, last + 1)}, page


def _headed(code, syms, at, rpage, canvas, work=(0, 0)):
    head = bytearray(code)
    for name, value in (('v_recipe', w16(at)), ('v_rpage', bytes([rpage])), ('v_canvas', bytes(canvas)), ('v_work', bytes(work) if work[1] else b'')):
        if value:
            head[syms[name] - CODE:syms[name] - CODE + len(value)] = value
    return head


def _program(head):
    """Which of the makers stands in this page: 0 to 3, by where its code ends"""
    at = MAGIC_AT + len(MAGIC) + 5
    return next((k for k in (1, 2, 3) if head[at] | head[at + 1] << 8 == CODE + len(profile(k)[0])), 0)


def _works(head):
    """The page numbers of run()'s work pages of the maker in this page"""
    at = MAGIC_AT + len(MAGIC) + 7
    return range(head[at], head[at] + head[at + 1]) if _program(head) == 3 else range(0)


def find(pages):
    """The maker's page in {page: bytes}, or None"""
    for n in sorted(pages):
        if bytes(pages[n][MAGIC_AT:MAGIC_AT + len(MAGIC)]) == MAGIC and pages[n][0] == 0xC3:
            return n
    return None


def run_page(pages, n, wrote=None):
    """The maker at page n, by Python: what the Z80 code does to the banks"""
    head = pages[n]
    at = MAGIC_AT + len(MAGIC)
    return run(bytes(pages[head[at + 2]]), head[at] | head[at + 1] << 8, pages, wrote, work=_works(head))


def closed(ink):
    """[(size, (x, y) of one of its dots)] of a figure's closed places: the dots (a bool array, its margin included) that no way of up,
    down, left, right leads out of. A recipe leaves the steps out a figure does not need: nothing closed, no fill()"""
    left, sizes = {(int(y), int(x)) for y, x in zip(*_np().nonzero(~ink))}, []
    while left:
        todo, out = [left.pop()], False
        for y, x in todo:
            out = out or y in (0, ink.shape[0] - 1) or x in (0, ink.shape[1] - 1)
            for q in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if q in left:
                    left.discard(q)
                    todo.append(q)
        if not out:
            y, x = min(todo)
            sizes.append((len(todo), (x, y)))
    return sorted(sizes)


def _pages(banks):
    return {2 * b + i: bytearray(d[PAGE * i:PAGE * (i + 1)].ljust(PAGE, b'\0')) for b, d in banks.items() for i in (0, 1)}


def _joined(pages, b):
    return bytes(pages[2 * b]) + bytes(pages[2 * b + 1])


def install(recipe, banks):
    """The recipe into a build's banks. -> (the banks with the made bytes empty and the maker's bank, the maker's page). Stops when the
    recipe does not give the pictures the engine made."""
    bank = recipe.bank if recipe.bank is not None else max(banks) + 1
    more, page = layout(recipe, bank)
    if any(b in banks for b in more) or max(more) > 111:       # not-address: the format's last bank
        raise ValueError('startpics: bank %d is taken' % bank)
    made = {}
    probe = _pages({**banks, **more})
    run_page(probe, page, made)
    if not made:
        raise ValueError('startpics: the recipe makes nothing')
    empty = _pages(banks)
    for n, mark in made.items():
        if n not in empty:
            raise ValueError('startpics: page %d is not in the build' % n)
        for i, m in enumerate(mark):
            if m:
                empty[n][i] = 0
    left = {b: _joined(empty, b) for b in banks}
    got = _pages({**left, **more})
    b, lo, hi = PRINTER
    if not recipe.printer:
        got[2 * b][lo:hi] = b'\xA5' * (hi - lo)             # not-address: what NEXLOAD leaves there is not the game's
    run_page(got, page)
    bad = []
    for n in made:
        want = banks[n // 2].ljust(BANK, b'\0')[PAGE * (n & 1):PAGE * (n & 1) + PAGE]
        bad += ['page %d %04X: %02X, the engine has %02X' % (n, i, got[n][i], want[i]) for i in range(PAGE) if got[n][i] != want[i]]
    if bad:
        raise ValueError('startpics: the recipe differs from the engine\'s pictures at %d bytes: %s' % (len(bad), '; '.join(bad[:3])))
    return {**left, **more}, page


def checked(banks, page):
    """The maker's Z80 code run on the banks of a finished build against the twin. -> seconds at 28 MHz; ValueError when a byte differs or
    it takes over MOST"""
    wrote = {}
    want = run_page(_pages(banks), page, wrote)
    got, t = z80_run(banks, page)
    bad = [n for n in [*wrote, *_works(want[page])] if got[n] != want[n]]
    game = [n for n in _pages(banks) if n not in wrote and n // 2 not in maker_banks(banks) and got[n] != want[n]]
    if bad or game:
        raise ValueError('startpics: the Z80 code gives other bytes in pages %s' % (bad + game))
    if t / SPEED > MOST:
        raise ValueError('startpics: the pictures take %.2f s, over %.0f: fewer steps, or fewer pictures' % (t / SPEED, MOST))
    return t / SPEED


def stub_call(page):
    """The loader stub's lines: slot 1 = the maker, call it, the ROM back"""
    return bytes([0xED, 0x91, 0x51, page, 0xCD]) + w16(CODE) + bytes([0xED, 0x91, 0x51, 0xFF])          # not-address: NEXTREG n,n


def opened(banks):
    """{bank: bytes} of a .nex -> the same with the pictures made (tools that look at patterns); without a maker: as they are"""
    pages = _pages(banks)
    n = find(pages)
    if n is None:
        return dict(banks)
    wrote = {}
    run_page(pages, n, wrote)
    return {b: _joined(pages, b) if 2 * b in wrote or 2 * b + 1 in wrote else d for b, d in banks.items()}


def _parts(pages, n):
    """The maker at page n, read back -> [(page, its main steps [(op, fixed bytes, list)], {address: a shared piece's steps})]"""
    head, at = pages[n], MAGIC_AT + len(MAGIC)
    rp, page, out = head[at] | head[at + 1] << 8, head[at + 2], []

    def steps(data, rp):
        got = []
        while True:
            op = data[rp]
            p = bytes(data[rp + 1:rp + 1 + FIXED[op]])
            rp += 1 + FIXED[op]
            n = LIST[op](p) if op in LIST else 0
            got.append((op, p, bytes(data[rp:rp + n])))
            rp += n
            if op in (END, NEXT):
                return got
    while True:
        main = steps(pages[page], rp)
        out.append((page, main, {p[0] | p[1] << 8: steps(pages[page], p[0] | p[1] << 8) for op, p, _l in main if op == CALL}))
        if main[-1][0] == END:
            return out
        page, rp = main[-1][1][0], 0


def maker_banks(banks):
    """The maker's own banks of a .nex"""
    pages = _pages(banks)
    n = find(pages)
    if n is None:
        return ()
    at = MAGIC_AT + len(MAGIC)
    return tuple(sorted({n // 2} | {c // 2 for c in [*pages[n][at + 2:at + 5], *_works(pages[n])]} | {page // 2 for page, _m, _p in _parts(pages, n)}))


def recipe_of(banks, bare=False):
    """The recipe a .nex holds, as a Recipe again: steps can be added behind it. bare: without the steps restate() put there"""
    pages = _pages(banks)
    n = find(pages)
    r = Recipe(bank=n // 2)
    at = MAGIC_AT + len(MAGIC)
    r.lines = 0 if pages[n][at + 3] == pages[n][at + 4] else LINE       # a tall canvas stays one
    r.whole = 0 if bare else _program(pages[n])                   # bare: as far as the steps need it
    r.target = [0, 0]
    works = _works(pages[n])
    r.works = {k: WORK + i for i, k in enumerate(works)}
    named = (lambda q: bytes(_placed(q, lambda k: WORK + k - works[0] if k in works else k))) if works else bytes        # the work pages by their own numbers again
    pack = lambda steps: b''.join(named(bytes([op]) + p + more) for op, p, more in steps if op not in (END, NEXT))        # noqa: E731
    for _page, main, pieces in _parts(pages, n):
        names = {a: pack(q) for a, q in pieces.items()}
        for op, p, more in main:
            if op == CALL:
                name = names[p[0] | p[1] << 8]
                r.pieces.setdefault(name, name + bytes([END]))
                r.calls.append((len(r.out) + 1, name))
            if bare:
                r.whole = max(r.whole, op == READ and p[-1] != 0)
            if op not in (END, NEXT) and not (bare and op in (TURN, SPOTS)):
                q = named(bytes([op]) + p + more)
                r._op(op, q[1:1 + FIXED[op]])
                r.out += q[1 + FIXED[op]:]
                r.mark()
    return r


def respell(nex, recipe):
    """A build's .nex with another recipe of the same engine (a paint file, an outline taken off): no picture goes in. A longer recipe
    may add a bank behind the maker's. -> new .nex"""
    from . import z80tonex as zt
    from .recolour import nex_offsets
    off = nex_offsets(nex)
    have = {b: bytes(nex[o:o + BANK]) for b, o in off.items()}
    old = maker_banks(have)
    if not old:
        raise ValueError('startpics: this build brings its pictures ready-made')
    more, _page = layout(recipe, old[0])
    if set(old) - set(more):
        more.update({b: bytes(BANK) for b in set(old) - set(more)})
    if any(b in have and b not in old for b in more) or max(more) >= zt.ROM128_0_BANK:
        raise ValueError('startpics: the new recipe needs banks %s, the build holds others there: build it again' % sorted(more))
    have.update(more)
    head = bytearray(nex[:min(off.values())])
    for b in more:
        head[18 + b] = 1                                        # not-address: the header's list of banks
    head[9] = len(have)                                         # not-address: how many
    return bytes(head) + b''.join(have[b] for b in zt.BANK_FILE_ORDER if b in have)


def restate(nex, new_banks):
    """A build that makes its pictures, and the pictures another way (a paint file, figpaint's rules): what differs goes behind its recipe as
    colours exchanged picture by picture and rows of paint, never as pictures. Bytes nobody makes at start-up are written as they are.
    -> new .nex"""
    np = _np()
    from .recolour import nex_offsets
    off = nex_offsets(nex)
    have = {b: bytes(nex[o:o + BANK]) for b, o in off.items()}
    own, wrote = maker_banks(have), {}
    r, d = recipe_of(have, True), bytearray(nex)                # what an earlier paint file put behind it goes: always from the engine's own
    tail = bytes(r.out) != bytes(recipe_of(have).out)
    pages = _pages({b: q for b, q in have.items() if b not in own})
    more, page = layout(r, own[0])
    pages.update(_pages(more))
    run_page(pages, page, wrote)
    for b, data in sorted(new_banks.items()):
        if b in own:
            raise ValueError('startpics: bank %d is the maker\'s' % b)
        made = _marks(wrote, b)
        plain, new = (np.frombuffer(bytes(q), np.uint8) for q in (have[b], data))
        d[off[b]:off[b] + BANK] = np.where(made > 0, plain, new).astype(np.uint8).tobytes()
        tail = changes(r, b, _joined(pages, b), data, wrote) or tail
    return respell(bytes(d), r) if tail else bytes(d)


def _marks(wrote, b):
    return _np().frombuffer(b''.join(bytes(wrote.get(2 * b + i, bytes(PAGE))) for i in (0, 1)), _np().uint8)


def changes(r, b, now, new, wrote):
    """Bank b's pictures as the recipe makes them (`now`) and as they shall be: the steps behind it, only for bytes it writes (wrote: run()'s
    marks). -> whether there was a difference"""
    np = _np()
    now, new = (np.frombuffer(bytes(q), np.uint8) for q in (now, new))
    any_ = False
    for bits in (4, 8):
        mine = _marks(wrote, b) == bits // 4
        if ((now != new) & mine).any():
            any_ = True
            _changes(r, b, np.where(mine, now, 0), np.where(mine, new, 0), bits)
    return any_


def _changes(r, bank, now, new, bits):
    """The steps that turn a bank's finished pictures into others: runs of 128 bytes with one table of colours, then rows of paint"""
    np = _np()
    dots = lambda a: a if bits == 8 else np.stack([a >> 4, a & 15], 1).reshape(-1)             # noqa: E731
    unit = 128 * 8 // bits                                      # not-address: dots looked at together
    a, z = (dots(q.astype(np.uint8)).reshape(-1, unit) for q in (now, new))
    runs, tables = [], []
    for i in range(len(a)):
        n = {}
        for v in np.unique(a[i]):
            if v:
                w, count = np.unique(z[i][a[i] == v], return_counts=True)
                n[int(v)] = 0 if not w.all() else int(w[count.argmax()])        # some of them go: all of them, and those that stay are put back
        if not n:
            continue                                            # empty: it hinders no run
        if runs and all(runs[-1][2].get(v, w) == w for v, w in n.items()):
            runs[-1][1] = i + 1
            runs[-1][2].update(n)
        else:
            runs.append([i, i + 1, n])
        tables.append(i)
    b = a.copy()
    for lo, hi, table in runs:
        change = {v: w for v, w in table.items() if v != w}
        if change:
            r.mark()
            r.turn(bank, lo * 128, (hi - lo) * 128, change, bits)
            lut = np.arange(256, dtype=np.uint8)
            lut[list(change)] = list(change.values())
            b[lo:hi] = lut[a[lo:hi]]
    b, z = b.reshape(-1, 8), z.reshape(-1, 8)
    rows, fresh = [], []
    for i in np.flatnonzero((b != z).any(1)):

        if ((b[i] == 0) & (z[i] != 0)).any():                   # dots where the engine has none (an outline put round a bare figure)
            fresh.append((int(i) * bits, [int(q) for q in z[i]]))
            continue
        v, had = [int(q) for q in z[i]], [k for k in range(8) if b[i][k]]
        same = [v[k] if k in had else v[min(had, key=lambda q: abs(q - k))] for k in range(8)]       # a colour for the empty dots too: no shape stands here
        rows.append((int(i) * bits, same))
    for i in range(0, len(rows), 64):
        r.mark()
        r.spots(bank, rows[i:i + 64], bits)
    for i in range(0, len(fresh), 64):
        r.mark()
        r.spots(bank, fresh[i:i + 64], bits, anywhere=True)


def shut(nex):
    """A .nex with its pictures inside and nothing left to make: for tools that rewrite patterns"""
    from .recolour import nex_offsets
    d, off = bytearray(nex), nex_offsets(nex)
    have = {b: bytes(nex[o:o + BANK]) for b, o in off.items()}
    old = maker_banks(have)
    if not old:
        return bytes(nex)
    for b, data in opened(have).items():
        d[off[b]:off[b] + BANK] = data
    for b, data in layout(Recipe(), old[0])[0].items():
        d[off[b]:off[b] + BANK] = data
    return bytes(d)


def repaint(nex, patch, new_banks):
    """recolour()'s last step for an engine with a recipe: the patch's own recipe goes into the .nex, no picture; a build that brings its
    pictures is spliced as before. new_banks: the pictures as the engine makes them. -> (new .nex, banks that changed)"""
    from . import recolour
    have = recolour.banks(nex)
    if not maker_banks(have):
        return recolour.splice(nex, new_banks)
    if callable(getattr(patch.start_pictures, 'worked', None)):     # worked out by the finder (startauto.py): the build's own, and what differs behind it
        return recolour.splice(nex, new_banks)
    out = respell(nex, patch.start_pictures)
    got = recolour.banks(out)
    if any(got[b] != bytes(d) for b, d in new_banks.items()):
        raise ValueError('startpics: the painted recipe does not give the painted pictures')
    return out, sorted(b for b in new_banks if have[b] != got[b])


# ---- the proof on the Z80 code -------------------------------------------------------------------------------------------------

def prove(nex, stop=None):
    """The .nex started in the Next model with the maker's real Z80 code against the twin, every page of memory. ->
    (problems, seconds at 28 MHz). stop: an address the start-up reaches after it (none: the game's start)"""
    from . import nextboot
    pc = stop if stop is not None else nextboot.start_pc(nex)
    after = nextboot._tail_addr(nex)
    times = []
    real = nextboot.boot(nex, pc, limit=60_000_000, maker=times, after=after)
    twin = nextboot.boot(nex, pc, after=after)
    bad = []
    if len(times) != 1:
        return ['the maker ran %d times' % len(times)], 0.0
    mine = set()
    n = find(real['pages'])
    if n is not None:
        at = MAGIC_AT + len(MAGIC)
        mine = {n, *real['pages'][n][at + 3:at + 5]}            # its own variables and the canvas are nobody's afterwards
    for k in sorted(set(real['pages']) | set(twin['pages'])):
        a, b = (bytes(s['pages'].get(k, bytes(PAGE))) for s in (real, twin))
        if a != b and k not in mine:
            at = [i for i in range(PAGE) if a[i] != b[i]]
            bad.append('page %d differs at %d bytes, first %04X' % (k, len(at), at[0]))
    for what in ('mmu', 'p7ffd', 'p1ffd'):
        if real[what] != twin[what]:
            bad.append('%s: %s, not %s' % (what, real[what], twin[what]))
    for reg in (0x07, 0x15, 0x8C):
        if real['nr'].get(reg, 0) != twin['nr'].get(reg, 0):
            bad.append('NextReg %02X: %s, not %s' % (reg, real['nr'].get(reg), twin['nr'].get(reg)))
    skip = {24, 25}                                             # not-address: PC and T of the simulator's registers
    if [v for i, v in enumerate(real['R'][:28]) if i not in skip] != [v for i, v in enumerate(twin['R'][:28]) if i not in skip]:
        bad.append('registers at the game\'s start differ')
    seconds = times[0] / SPEED
    if seconds > MOST:
        bad.append('the pictures take %.2f s, over %.0f' % (seconds, MOST))
    return bad, seconds


def no_outline(out, name, path, plain, say=print):
    """The NXC option without outlines of an engine that writes its recipe by hand: `plain` is the same recipe without the line. (An engine
    with startauto.auto() needs nothing: figpaint.option makes the twin, restate() its recipe.) Writes NAME_nooutline.nex and NAME_outputs.json"""
    from . import figoutline
    with open(path, 'rb') as f:
        nex = f.read()
    off = name + '_nooutline.nex'
    with open(os.path.join(out, off), 'wb') as f:
        f.write(respell(nex, plain))
    same, told = line(os.path.join(out, off))
    say(told)
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump({'default': name + '_sprites.nex', 'loading': None, 'plain': name + '.nex', 'toggles': figoutline.toggle(off)}, f, indent=1)
    if not same:
        raise ValueError('%s: the recipe on the Next differs' % off)


def alike(a, b):
    """Two .nex that start the same: every bank but the maker's equal once the pictures are made (their steps may differ)"""
    from .recolour import nex_offsets
    out = []
    for nex in (a, b):
        have = {k: bytes(nex[o:o + BANK]) for k, o in nex_offsets(nex).items()}
        own = maker_banks(have)
        out.append((bytes(nex[:9]), bytes(nex[10:18]), {k: d for k, d in opened(have).items() if k not in own}))      # not-address: the header but its banks
    return out[0] == out[1]


def told(path, patch, say=print):
    """What an engine's build() says of the start-up pictures: line(), and of a recipe worked out by itself how much. -> bool: the same bytes"""
    ok, text = line(path)
    say(text)
    if hasattr(patch.start_pictures, 'line'):
        say(patch.start_pictures.line())
    return ok


def line(nex):
    """prove() as an engine's build says it. -> (ok, text)"""
    bad, seconds = prove(nex)
    return not bad, 'Start     : pictures made in %.2f s at 28 MHz%s -> %s' % (
        seconds, '' if seconds <= AIM else ' (over the aim of %.0f s)' % AIM, 'the same bytes, the same start' if not bad else 'WRONG: ' + '; '.join(bad[:3]))


# ---- self-check ------------------------------------------------------------------------------------------------------------------

def _sample(whole=False):
    """(banks, a recipe that uses every step of the small maker, or of the whole one)"""
    np = _np()
    rng = np.random.default_rng(3)
    ram = {b: bytearray(rng.integers(0, 256, BANK, np.uint8).tobytes()) for b in (5, 2, 0)}
    ring = ([0xFF, 0x81, 0x81, 0x81, 0x81, 0x81, 0x81, 0xFF], [0x18, 0x24, 0x42, 0x81, 0x42, 0x24, 0x18, 0])
    for i in range(24):                                         # figures with holes, small and large
        for k in range(3):
            ram[2][0x100 + 3 * i + k] = ring[i // 8 & 1][i & 7]
    ram[2][0x200:0x209] = bytes([1, 2, 3] * 3)
    r = Recipe(bank=20)
    r.dest(13, 0x1F80)                                          # over a page's end
    for n, turn in enumerate(('', 'X', 'Y', 'R', 'RX', 'RXY')):
        r.size(27, 27)
        r.read(1, 0x8100, 3, 24, x=1, y=1, turn=turn)
        r.flood(1 | 2, 0, 2)
        r.places(1 | 2 | 4 | 8 | 0x80, 0, 20, 4, 8)
        r.near(1, 1 | 2, 0x10) if n == 0 else r.near(1, 1, 0x10)
        if n < 2:
            r.cells(0x8200, 3, 3, {1: 0x20, 3: 0x40}, x=1, y=1)
        r.piece('colours', lambda q: q.map({v: 1 + v % 14 for v in range(1, 128)}))
        r.cut([(0, 0), (16, 0), (0, 16), (11, 11)])
    r.size(40, 90)                                              # a tall canvas; a picture over a page's end
    r.read(1, 0x9FF0, 4, 80, x=3, y=2)
    r.read(2, (5, 0x0100), 2, 40, byte=40, line=1, flip=True, x=8, y=4)
    r.read(4, 0xC300, 1, 16, byte=1, line=-1, invert=True, x=0, y=5)
    r.map({1: 3, 3: 9}, other=1)
    r.dot([(0, 0, 7), (39, 89, 5)])
    r.paint([(8, 8, (0, 1, 2, 3, 4, 5, 6, 7)), (16, 60, (15,) * 8)])
    r.dest(14, 0)
    r.cut([(0, 0), (24, 70)], bits=8)
    r.pack(2 | 4, 14, 0x1000, 4, 80, x=2, y=3)
    r.pack(1, 14, 0x1800, 2, 20, byte=20, line=1, join=True)
    r.size(20, 20)
    r.read(1, 0x9000, 2, 16)
    r.limit(1, 10)
    r.read(2, 0x9100, 2, 16)
    r.limit(2, 1000)
    r.keep(3, 4, 5, 6, 1)
    r.dot([(x, y, 0x20 if x in (8, 14) or y in (8, 14) else 0) for x in range(8, 15) for y in range(8, 15)])
    r.fill([(10, 10), (12, 12)], 0x60, 0, 0x40)
    r.cut([(0, 0)], bits=8)
    r.copy(0xBF80, 0x100, 14, 0x3000)
    r.copy(0xC000, 0x40, 14, 0x3200, mirror=True)
    if not whole:
        return ram, r
    for n, turn in enumerate(('', 'X', 'Y', 'R', 'RX', 'RXY')):
        r.mark()
        r.size(40, 60)
        r.read(1, 0x8100, 2, 12, byte=3, line=4, x=1, y=1, turn=turn, keep=0xFF << n & 0xFF, invert=n == 5,
               again=[(0x8180, 2, 30, 0xFF), ((5, 0x1200), 20, 3, 0x3C), (0x9F80, 17, 31, 0x0F)])
        for k, (around, least, none) in enumerate(((AROUND, 3, False), (AROUND[1:7:5], 1, True), (((0, -1), (0, 1)), 2, False))):
            r.beside(1, around, least, 1 if k else 0x80, 2 << k, none)
        r.beside(2 | 4, (AROUND[0], AROUND[7], AROUND[5]), 2, 0, 0x20)
        if n > 3:
            r.beside(1 | 4, AROUND, 1, 0x20 * (n & 1), 0x40, n == 5)
        r.box(3, 1 + n, 20, 9, 0x10)
        r.span(1, 1, 1 + 25 * (n % 3), n & 1, 0x40)
        r.span(3, 0, 5, ~n & 1, 0x40, only=n > 2)
        r.piece('few', lambda q: q.map({v: 1 + v % 14 for v in range(1, 128)}))
        r.dest(15, 0x1F00 + 0x40 * n)
        r.rect([(0, 0), (3, 20)], 18, 18, bits=4, step=11)
        r.flip()
        r.dest(15, 0x2200 + 0x300 * n)
        r.rect([(1, 1), (7, 2)], 21, 13)
    r.turn(15, 0x1E80, 0x200, {1: 5, 3: 0, 7: 15}, 4)
    r.turn(15, 0x2200, 0x400, {2: 200, 9: 0}, 8)
    r.spots(15, [(0x1F08, (1, 2, 3, 0, 5, 6, 7, 8)), (0x1FFC, (9,) * 8)], 4)
    r.spots(15, [(0x1F10, (0, 2, 0, 4, 5, 6, 0, 8))], 4, anywhere=True)
    r.spots(15, [(0x2300, (100, 0, 102, 103, 104, 105, 106, 107)), (0x2380, (77,) * 8)], 8)
    r.spots(15, [(0x2308, (0, 101, 102, 103, 104, 105, 106, 0))], 8, anywhere=True)
    if whole > 1:
        for n, (wide, lines) in enumerate(((1, 1), (1, 9), (3, 40), (14, 21), (6, 100))):
            r.mark()
            r.size(8 * wide, lines)
            for i in range(0, 2 * wide * lines, 2):             # figures with open places, not noise
                ram[2][0x2F00 + 0x40 * n + i] &= ram[2][0x700 + i]
            r.pairs(0xAF00 + 0x40 * n, wide, lines, *((2, 1, 3, 4) if n & 1 else (0, 9, 14, 7)))
            r.dest(15, 0x3000 + 0x300 * n)                      # a line of the canvas takes 48 bytes at most
            r.rect([(0, 0)], min(8 * wide + 8, 96) // 2 * 2, min(lines + 1, 16), bits=4)
    if whole > 2:
        # LD (IX+0),A: LD (IY+1),C: L: LD A,(HL): RRCA: XOR C: LD (DE),A: INC HL: INC DE: DJNZ L: RET
        code = bytes.fromhex('DD7700' 'FD7101' '7E' '0F' 'A9' '12' '23' '13' '10F8' 'C9')
        for n in range(2):                                      # the game's bytes turned, over a page's end; then once more on what that left
            left = r.run(0xA100, work=() if n else (0x8000, 0xA000), keep=(0xA000, 0x8000, 0x4000) if n else (), view={0xC000: 5} if n else None,
                         put={0xA100: code, 0x8000: bytes(range(7))} if not n else {0x4000: b'\x55' * 300, 0xA110 - n: b''}, a=0x5A, f=1, bc=0x8037 + n,
                         de=0x9FC0 - 8 * n, hl=0xC100, ix=0x8010, iy=0x8020)
            r.size(40, 60)
            r.read(1, (left, 0x9FE0), 2, 20, x=1, y=1, again=[((left, 0x8000), 2, 30, 0xFF), ((left, 0xC120), 20, 3, 0x3C)])
            r.cells((left, 0x9FFE), 3, 1, {v: 2 for v in range(0, 256, 3)}, x=1, y=40)
            r.dest(15, 0x3C00 + 0x80 * n)
            r.rect([(0, 0)], 16, 8)
            r.dest(15, 0x3D00 + 0x80 * n)
            r.cut([(1, 20)], bits=4)
            r.copy((left, 0x4000 if n else 0x8000), 0x20, 15, 0x3E00 + 0x20 * n)
            r.size(16, 20)
            r.pairs((left, 0x9FD0), 2, 20, 2, 1, 3, 4)
            r.dest(15, 0x3E80 + 0x80 * n)
            r.cut([(0, 0)])
    return ram, r


def z80_run(banks, page, plant=None):
    """The maker's Z80 code alone on {bank: bytes}, SkoolKit's simulator. plant: {place in the code: byte}. -> (pages, T)"""
    from . import nextboot, z80n
    Simulator = nextboot._rw_simulator()                       # slots 0 and 1 hold RAM here
    pages = _pages(banks)
    for a, v in (plant or {}).items():
        pages[page][a - CODE] = v
    slots = [0xFF, page, 10, 11, 4, 5, 0xFE, 0xFD]              # not-address: any pages for the stack's slots
    back = list(slots)
    nr = {7: 0}

    class Mem(list):
        def __getitem__(s, a):
            return pages.setdefault(slots[a >> 13], bytearray(PAGE))[a & PAGE - 1]

        def __setitem__(s, a, v):
            pages.setdefault(slots[a >> 13], bytearray(PAGE))[a & PAGE - 1] = v
    sim = Simulator(Mem([0] * 65536), {'PC': CODE, 'SP': 0xFF00})
    sim.low_writes = True

    def nextreg(reg, v):
        nr[reg] = v
        if 0x50 <= reg <= 0x57:                                 # not-address: the slots' NextRegs
            slots[reg - 0x50] = v
    z80n.install(sim, nextreg)
    chosen = [0]

    class Ports:
        def read_port(self, regs, port):
            return slots[chosen[0] - 0x50] if 0x50 <= chosen[0] <= 0x57 else nr.get(chosen[0], 0)       # not-address: as above

        def write_port(self, regs, port, value, *x):
            if port == 0x243B:                                  # not-address: the NextReg select port
                chosen[0] = value
    sim.set_tracer(Ports())
    mem, R, ops, n = sim.memory, sim.registers, sim.opcodes, 0
    mem[0xFF00], mem[0xFF01] = 0x34, 0xEE                       # not-address: the return
    syms = profile(3)[1] if _program(pages[page]) == 3 else {}
    call, home, out = syms.get('run_call'), syms.get('run_back'), False         # out: in a routine run() calls
    while R[24] != 0xEE34:                                      # not-address: the same
        out = R[24] == call or out and R[24] != home
        ops[mem[R[24]]]()
        n += 1
        if n > LONG:
            raise ValueError('startpics: the Z80 code is not done after %.1f s: fewer steps, or fewer pictures' % (R[25] / SPEED))
        if not out and not CODE <= R[24] < CODE + PAGE and R[24] != 0xEE34:
            raise RuntimeError('startpics: the Z80 code left its page at %04X after %d steps' % (R[24], n))
    if slots != back or nr[7] != 0 or R[12] != 0xFF02:
        raise RuntimeError('startpics: the Z80 code left slots %s, speed %d, SP %04X' % (slots, nr[7], R[12]))
    return pages, R[25]


def selfcheck(slow=True):
    """Every step on made-up data: the Z80 code against the twin, and one planted fault a step that must show"""
    return _selfcheck(slow, False) + ['whole maker: ' + b for b in _selfcheck(slow, True) + _selfcheck(slow, 2) + _selfcheck(slow, 3) + _check_run() + _check_shared() + _check_paged() + _check_restate()]


def _selfcheck(slow, whole):
    bad = []
    ram, r = _sample(whole)
    code, syms = profile(whole)
    steps = (SMALL + 1, WHOLE + 1, RUN, len(FIXED))[int(whole)]
    more, page = layout(r, r.bank)
    banks = {**{b: bytes(d) for b, d in ram.items()}, 13: bytes(BANK), 14: bytes(BANK), 15: bytes(BANK), **more}
    wrote = {}
    want = run_page(_pages(banks), page, wrote)
    ops = {data for data in _ops_of(r)}
    if ops | ({NEXT} if whole else set()) != set(range(steps)):
        bad.append('the sample does not use steps %s' % sorted(set(range(steps)) - ops))
    differs = lambda got: [k for k in wrote if got[k] != want[k]]           # noqa: E731
    got, _t = z80_run(banks, page)
    if differs(got):
        bad.append('the Z80 code and the twin differ in pages %s' % differs(got))
    # what install() must refuse: one wrong byte of the engine's pictures, a source NEXLOAD overwrites, a bank taken
    full = {b: _joined(want, b) for b in (5, 2, 0, 13, 14, 15)}
    try:
        left, _p = install(r, full)
        if any(any(left[b]) for b in (13,)) or {b: d for b, d in opened(left).items() if b in full} != full:
            bad.append('install() left pictures in, or opened() does not give them back')
    except ValueError as e:
        bad.append('install() refused the right pictures: %s' % e)
    for what, change in (('a wrong byte', {13: full[13][:0x2010] + bytes([full[13][0x2010] ^ 1]) + full[13][0x2011:]}), ('a taken bank', {20: bytes(BANK)})):
        try:
            install(r, {**full, **change})
            bad.append('install() took %s' % what)
        except ValueError:
            pass
    q = Recipe(bank=20)
    q.copy((5, 0x1B80), 16, 13, 0)
    try:
        install(q, {**full, 13: full[5][0x1B80:0x1B90].ljust(BANK, b'\0')})
        bad.append('install() took a picture from the printer buffer')
    except ValueError:
        pass
    if slow:
        for op in range((1, SMALL + 1, WHOLE + 1, RUN)[int(whole)], steps):         # a fault in each step's own code
            if op == NEXT:
                continue                        # _check_paged()
            at = syms['op_table'] - CODE + 3 * op + 1
            entry = code[at] | code[at + 1] << 8
            hit = False
            # stores, ORs and ANDs, a block copy; the empty canvas; the way back; an open run forgotten; the size compared
            entry, codes = {SIZE: (entry, (0xD5,)), CALL: (entry, (0x22,)), FLOOD: (syms['fill'] + 0x40, (0xE5, 0xFD)), PLACES: (entry, (0x38,)), FILL: (entry, (0xCD,))}.get(
                op, (entry, (0x77, 0x12, 0xB6, 0xA6, 0xED)))
            for a in range(entry, entry + 0x90):
                v = code[a - CODE]
                if v not in codes or v == 0xED and code[a - CODE + 1] != 0xB0:
                    continue
                try:
                    got, _t = z80_run(banks, page, dict.fromkeys(range(a, a + {0x22: 3, 0xCD: 3, 0xED: 2, 0xFD: 2, 0x38: 2}.get(v, 1)), 0))
                    hit = bool(differs(got))
                except (RuntimeError, ValueError, IndexError, KeyError):
                    hit = True
                if hit:
                    break
            if not hit:
                bad.append('a planted fault in step %d is not seen' % op)
    return bad


def _check_run():
    """What run() must refuse, each by a small routine that does it; what it must allow; a recipe with a routine over several pages, read back"""
    global MOST
    bad = []
    game = {b: bytes([b + 1]) * BANK for b in (5, 2, 0)}
    empty = {**game, 13: bytes(BANK)}

    def made(code, times=1, **k):
        r = Recipe(bank=20)
        for _ in range(times):
            left = r.run(0x9000, **{'work': (0x8000,), 'put': {0x9000: bytes.fromhex(code)}, **k})
        r.copy((left, 0x8000), 0x200, 13, 0)
        r.copy(0x8000, 0x10, 13, 0x200)                         # the game's own page, not the one the routine wrote to
        return r, {**empty, **layout(r, 20)[0]}

    def tried(name, want, code, **k):
        try:
            r, banks = made(code, **k)
            run_page(_pages(banks), 40)
            said = ''
        except ValueError as e:
            said = str(e)
        if want not in said or not want and said:
            bad.append('run(): %s: %s' % (name, said or 'taken'))
    for name, want, code in (
            ('a write into the game\'s page', 'writes to C000', '3200C0C9'), ('a write below 0x4000', 'writes to 2000', '320020C9'),
            ('a byte of the ROM', 'reads or runs 3D00', '3A003DC9'), ('a call into the ROM', 'reads or runs 0052', 'CD5200C9'),
            ('a key', 'reads port', 'DBFEC9'), ('the 128K\'s paging', 'writes to port', '01FD7FED79C9'), ('a NextReg', 'writes NextReg 50', 'ED910000C9'.replace('0000', '5001')),
            ('EI', 'holds EI', 'FBC9'), ('HALT', 'holds HALT', '76C9'), ('LD A,R', 'holds LD A,R', 'ED5FC9'), ('LD A,I', 'holds LD A,I', 'ED57C9'),
            ('the border', '', 'AFD3FE320080C9'), ('its own stack in a work page', '', '310090E5E1' '210080E5' 'E1C3')):
        if name.startswith('its own'):                          # LD SP: PUSH: POP: back by JP to the return address, taken off the stack first
            code = 'E1' '310090' 'E5' 'E1' 'E9'                 # POP HL: LD SP,0x9000: PUSH HL: POP HL: JP (HL)
        tried(name, want, code)
    tried('bytes laid into the game\'s page', 'no work page', 'C9', put={0x9000: b'\xC9', 0xC000: b'\0'})
    was, MOST = MOST, 0.01                                      # not-address: seconds: a short wait
    try:
        tried('no way back', 'is not back after', '18FE')
        slow = '060010FE05C9'                                   # LD B,0: DJNZ: 3,300 T a time
        tried('a short one', '', slow)
        _RAN.clear()
        tried('many together', 'routines take over', slow, times=90)
    finally:
        MOST = was
        _RAN.clear()
    r, banks = made('3E77' '320080' 'C9')                       # LD A,0x77: LD (0x8000),A: what it leaves, and the game's memory as before
    try:
        want = run_page(_pages(banks), 40)
        checked(banks, 40)
        if want[26][0] != 0x77 or want[26][0x200] != 3 or any(bytes(want[2 * b]) != game[b][:PAGE] for b in game):
            bad.append('run(): the page it wrote to is not the copy')
        spoilt = {**banks, 2: b'\0' + banks[2][1:]}             # another game's byte: other pictures
        if run_page(_pages(spoilt), 40)[26] == want[26]:
            bad.append('run(): a result of another game is used')
        if layout(recipe_of(banks), 20)[0] != {b: banks[b] for b in maker_banks(banks)}:
            bad.append('run(): a recipe read back is another one')
    except ValueError as e:
        bad.append('run(): %s' % e)
    for i in range(450):                                        # over a page: the pages behind the work pages, a shared piece in each
        r.mark()
        r.size(16, 16)
        r.read(1, 0x8000 + i, 1, 8)
        r.piece('one', lambda q: q.map({1: 5}))
        if i % 200 == 9:
            left = r.run(0x9000, work=(0x8000, 0xC000), put={0x9000: bytes.fromhex('3E78' '3201C0' 'C9')})
            r.read(2, (left, 0xC000), 1, 8)
        r.dest(13, 0x280)
        r.cut([(0, 0)])
    banks = {**empty, **layout(r, 20)[0]}
    want = run_page(_pages(banks), 40)
    got, _t = z80_run(banks, 40)
    parts = _parts(_pages(banks), 40)
    if len(parts) < 3 or got[26] != want[26] or not any(want[26][0x280:]) or {p for p, _m, _q in parts} & set(_works(want[40])):
        bad.append('run(): a recipe over %d pages: the Z80 code and the twin differ' % len(parts))
    if run_page(_pages({**empty, **layout(recipe_of(banks), 20)[0]}), 40)[26] != want[26]:
        bad.append('run(): a long recipe read back gives other pictures')
    return bad


def _check_shared():
    """A value with a bit near() or beside() looks for: the Z80 code goes on from the dots it has just set, the twin does not. Both must refuse it,
    though `forbid` covers it; the bytes of such a step show why"""
    bad = []
    for name, op, put, raw in (('near', NEAR, lambda r: r.near(1 | 2, 1 | 2, 3), (3, 3, 3)),
                               ('beside', BESIDE, lambda r: r.beside(1 | 2, ((0, -1), (0, 1)), 1, 1 | 2, 3), (3, 1 << 3 | 1 << 4, 1, 3, 3, 0))):
        r = Recipe(bank=20)
        r.size(20, 20)
        try:
            put(r)
            bad.append('%s() takes a value that holds a bit it looks for' % name)
        except ValueError:
            pass
        r.dot([(8, 8, 1)])
        r._op(op, bytes(raw))
        r.dest(13)
        r.cut([(1, 1)])
        more, page = layout(r, 20)
        banks = {5: bytes(BANK), 13: bytes(BANK), **more}
        if z80_run(banks, page)[0][26] == run_page(_pages(banks), page)[26]:
            bad.append('%s() with such a value: the Z80 code and the twin agree, so refusing it is out of date' % name)
    return bad


def _check_paged():
    """A recipe over three pages on the Z80 code, read back, and one bank more in a .nex"""
    ram, _r = _sample()
    q = Recipe(bank=20)
    q.dest(13)
    for i in range(190):
        q.mark()
        q.size(18, 18)
        q.read(1, 0x8000 + 40 * i, 1, 16, x=1, y=1, again=[(0x9000 + 3 * i, 9, 1, 0xFF)])
        q.near(1, 1, 2)
        q.dot([(k % 16, k // 16, 1 + k % 5) for k in range(i % 11 * 4)])
        q.piece('c%d' % (i % 3), lambda t, i=i: t.map({1: 1 + i % 3, 2: 9}))
        q.cut([(0, 0)])
    q.dot([(0, 0, 1)])
    more, page = layout(q, 20)
    banks = {**{b: bytes(d) for b, d in ram.items()}, 13: bytes(BANK), **more}
    wrote, bad = {}, []
    want = run_page(_pages(banks), page, wrote)
    got, _t = z80_run(banks, page)
    if len(_parts(_pages(banks), page)) < 3 or [k for k in wrote if got[k] != want[k]]:
        bad.append('a recipe over several pages: %d parts, the Z80 code %s' % (len(_parts(_pages(banks), page)), 'as the twin' if got[26] == want[26] else 'differs'))
    if maker_banks(banks) != tuple(sorted(more)):
        bad.append('maker_banks() gives %s, the maker has %s' % (maker_banks(banks), sorted(more)))
    again = layout(recipe_of(banks), 20)[0]
    if {k: bytes(v) for k, v in run_page(_pages({**banks, **again}), page).items() if k in wrote} != {k: bytes(want[k]) for k in wrote}:
        bad.append('a recipe read back gives other pictures')
    return bad


def _check_restate():
    """Pictures another way behind a recipe: colours exchanged and painted, a dot more, a dot less, nothing carried"""
    from . import z80tonex as zt
    np = _np()
    ram, r = _sample()
    full, bad = {**{b: bytes(d) for b, d in ram.items()}, 13: bytes(BANK), 14: bytes(BANK)}, []
    want = run_page(_pages({**full, **layout(r, 20)[0]}), 40)
    left = install(r, {b: _joined(want, b) for b in full})[0]
    head = bytearray(512)                                       # not-address: a .nex's header
    head[:4], head[9] = b'Next', len(left)
    for b in left:
        head[18 + b] = 1                                        # not-address: the header's list of banks
    nex = bytes(head) + b''.join(left[b] for b in zt.BANK_FILE_ORDER if b in left)
    new = np.frombuffer(_joined(want, 13), np.uint8).copy()
    a, b = new[:0x3000] >> 4, new[:0x3000] & 15
    new[:0x3000] = np.where(a == 3, 0, a) << 4 | np.where(b == 3, 0, b)
    at = int(np.flatnonzero((new[:0x3000] & 0xF0 != 0) & (new[:0x3000] & 15 != 0))[9])
    new[at] = 0xE7
    from .recolour import nex_offsets
    out = restate(nex, {13: new.tobytes()})
    held = {k: bytes(out[o:o + BANK]) for k, o in nex_offsets(out).items()}
    if opened(held)[13] != new.tobytes() or any(held[13]):
        bad.append('restate() does not give the new pictures, or carries them')
    back = restate(out, {13: _joined(want, 13)})
    if back != nex:
        bad.append('restate(): the engine\'s own pictures put back are not the first build')
    new[0x1F80 + int(np.flatnonzero(new[0x1F80:0x3000] == 0)[5])] = 0x11                        # a dot more
    more = restate(out, {13: new.tobytes()})
    if opened({k: bytes(more[o:o + BANK]) for k, o in nex_offsets(more).items()})[13] != new.tobytes():
        bad.append('restate() does not give a dot more')
    new[at] = 0xE0                                              # one dot less than the picture has, others of its colour stay
    less = restate(nex, {13: new.tobytes()})
    held = {k: bytes(less[o:o + BANK]) for k, o in nex_offsets(less).items()}
    if opened(held)[13] != new.tobytes() or any(held[13]):
        bad.append('restate() does not give a dot less, or carries the pictures')
    return bad


def _ops_of(r):
    """The ops a recipe's bytes hold"""
    out = []
    for data in [bytes(r.out)] + [p for p in r.pieces.values()]:
        i = 0
        while i < len(data):
            op = data[i]
            out.append(op)
            p = data[i + 1:i + 1 + FIXED[op]]
            i += 1 + FIXED[op] + (LIST[op](p) if op in LIST else 0)
    return out + [END]


if __name__ == '__main__':
    b = selfcheck()
    print('startpics selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
