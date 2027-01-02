"""The recipe of a build's sprite pictures, worked out by itself (nexclash/startpics.py says what a recipe is and why).

An engine makes its pictures on the PC as ever and says where they lie:

    self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'])            # paint_figures()'s figures and the pattern banks
    self.start_pictures = startauto.auto(rects={'hero:1': [(0, 0, 26, 34, bank, offset)]})         # 8 bits a dot, line behind line
    ... plain=lambda: {bank: bytes}                                                 # with a painted map: the same pictures without it

z80tonex.convert calls worked(): each picture's drawn dots are looked for in the game's memory by content (startfind.py), the rule that
makes the other dots of them is tried out (startrule.py), and the steps are written down. A dot no rule gives is written as one dot of
our own and counted; over the bound (allowed()) the picture is not solved: it is named, and stays in the file as before. install()
compares every byte with the engine's own pictures as for a recipe written by hand.

Pictures the game keeps packed, as run lengths or behind tables of its own: `runs` are functions that add a routine to the recipe
(startpics.Recipe.run) and give back what it returns. The drawn dots are then looked for in what each routine leaves behind, too:

    def unpack(r):
        return r.run(0x8000, work=(0x4000, 0xA000), view={0xC000: 1}, hl=0xC000)
    self.start_pictures = startauto.auto(self.art.at, RECOLOUR['roles'], runs=[unpack])

The pictures of the game's own memory come first, then those of each routine behind it, so the next one may use the same work pages.
"""
import base64
import collections
import hashlib
import itertools
import json
import os
import types
import zlib

from . import startfind, startpics, startrule
from .startrule import FILL, INK

BANK = startpics.BANK
FEW = 6                         # single dots any picture may have; and
SHARE = 24                      # one of so many drawn dots: a dot costs three bytes, so these take an eighth of the picture's own at most,
#                                 and no figure can be made out in them
READS = 40                      # reads a picture may take
REACH = 1600                    # bytes from a drawing to its mask, either way
WAYS = ('set', 'clear', 'beyond')       # what a mask's bit says: the bits that are set, that are not, that are set where nothing is drawn
NEAR = 128                      # bytes round a stretch a routine has written that belong to it, though they are the game's
ALONE = 24                      # pictures no common rule fits that are tried one by one
SETS = 8                        # pictures of a kind the choice of the drawn colours looks at


def _np():
    import numpy
    return numpy


def allowed(drawn):
    return max(FEW, drawn // SHARE)


class Piece:
    """A rectangle of a picture and where its bytes lie"""

    def __init__(self, x, y, w, h, bank, off, bits, step):
        self.x, self.y, self.w, self.h, self.bank, self.off, self.bits, self.step = x, y, w, h, bank, off, bits, step

    def dots(self, banks):
        np = _np()
        a = np.frombuffer(b''.join(bytes(banks[b]) for b in ((self.bank, self.bank + 1) if self.bank + 1 in banks else (self.bank,))), np.uint8)
        wide = self.w * self.bits // 8
        a = a[self.off + np.arange(self.h)[:, None] * self.step + np.arange(wide)[None]]
        return a.copy() if self.bits == 8 else np.stack([a >> 4, a & 15], 2).reshape(self.h, self.w)


class Picture:
    def __init__(self, name, pieces):
        self.name, self.kind, self.pieces = name, name.split(':')[0], pieces

    def look(self, banks):
        """The canvas from the engine's bytes: values, the dots that some piece holds. -> what is wrong with it, or None"""
        np = _np()
        x0, y0 = min(p.x for p in self.pieces), min(p.y for p in self.pieces)
        w, h = max(p.x + p.w for p in self.pieces) - x0, max(p.y + p.h for p in self.pieces) - y0
        val, care, bad = np.zeros((h, w), np.uint8), np.zeros((h, w), bool), None
        for p in self.pieces:
            d, z = p.dots(banks), (slice(p.y - y0, p.y - y0 + p.h), slice(p.x - x0, p.x - x0 + p.w))
            if ((val[z] != d) & (val[z] > 0) & (d > 0)).any():
                bad = 'two pieces hold one dot in two colours'
            val[z] = np.where(d > 0, d, val[z])
            care[z] = True
        self.x0, self.y0, self.val, self.care = x0, y0, val, care
        self.drawn = int((val > 0).sum())
        return bad


def from_figures(figures, banks, at=0, name=str):
    """figpaint's {name: (columns, patterns) or ('at', [(x, y, pattern)])} -> [Picture]; banks: the pattern banks in their order"""
    from . import figpaint
    out = []
    for n, fig in figures.items():
        ps = []
        for x, y, p in figpaint.pieces(fig):
            i = at + figpaint.PAT * p
            ps.append(Piece(x, y, 16, 16, banks[i // BANK], i % BANK, 4, 8))
        if ps:
            out.append(Picture(name(n), ps))
    return out


def from_rects(rects):
    """{name: [(x, y, w, h, bank, offset[, bits, bytes from line to line])]} -> [Picture]"""
    return [Picture(n, [Piece(*r[:6], *(r[6:] or (8, r[2]))) for r in rs]) for n, rs in rects.items()]


def auto(figures=None, roles=None, rects=None, plain=None, view=None, bank=None, hide=(), keep=None, runs=()):
    """What an engine gives as `start_pictures`. figures, roles: paint_figures()'s figures and RECOLOUR['roles'] (banks, at); rects: see
    from_rects(). plain: () -> {bank: bytes} of the pictures without a painted map. hide: [(bank, first, last + 1)] not to be read.
    keep: the game's module name: its recipe is kept in docs/profiles/NAME_pictures.json (see kept()). runs: [function(recipe) -> what its
    run() gave back]: see above"""
    pics = (from_figures(figures, roles['banks'], roles.get('at', 0)) if figures else []) + (from_rects(rects) if rects else [])
    return Auto(pics, plain, view, bank, hide, keep, runs)


KEEP = 'NEXCLASH_KEEP_PICTURES'                         # set: a recipe that had to be worked out is written beside the profile


def _file(name):
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'docs', 'profiles', name + '_pictures.json')


def kept(name, key):
    """A game's recipe as it was worked out once: addresses, steps and the few dots of our own, no byte of the game. Working one out takes
    from a second to minutes, and a later, better search would write other steps: a released build must stay the same bytes. Used only for
    the very same pictures and game (key); install() compares every byte all the same. -> (Recipe, unsolved, own dots, []) or None"""
    if not name or not os.path.exists(_file(name)):
        return None
    with open(_file(name), encoding='utf-8') as f:
        d = json.load(f)
    _USED.setdefault(name, []).append(key)
    d = d['recipes'].get(key)
    if d is None:
        return None
    r = startpics.Recipe()
    data = lambda t: zlib.decompress(base64.b85decode(t))       # noqa: E731
    r.out, r.marks, r.whole, r.lines, r.bank = bytearray(data(d['steps'])), d['marks'], d['whole'], d['lines'], d['bank']
    r.works = {base: startpics.WORK + n for n, base in enumerate(d.get('works', ()))}
    pieces = [bytes.fromhex(q) for q in d['pieces']]
    r.pieces = {q: q for q in pieces}
    r.calls = [(at, pieces[n]) for at, n in d['calls']]
    return r, [tuple(q) for q in d['unsolved']], d['own'], []


def put_by(name, key, r, unsolved, own):
    """Beside the other recipes this run has used; those of older pictures go"""
    old = {}
    if os.path.exists(_file(name)):
        with open(_file(name), encoding='utf-8') as f:
            old = json.load(f)['recipes']
    pieces = list(r.pieces)
    d = {'own': own, 'unsolved': unsolved, 'whole': int(r.whole) if r.whole > 1 else bool(r.whole), 'lines': int(r.lines), 'bank': r.bank, 'marks': [int(q) for q in r.marks],
         'pieces': [bytes(r.pieces[q]).hex() for q in pieces], 'calls': [(int(at), pieces.index(q)) for at, q in r.calls],
         'steps': base64.b85encode(zlib.compress(bytes(r.out), 9)).decode('ascii')}
    if r.works:
        d['works'] = [int(q) for q in r.works]
    out = {k: v for k, v in old.items() if k in _USED.get(name, ())}
    out[key] = d
    _USED.setdefault(name, []).append(key)
    with open(_file(name), 'w', encoding='utf-8', newline='\n') as f:
        json.dump({'what': 'the steps that make the sprite pictures at start-up from the player\'s copy (nexclash/startauto.py)', 'recipes': out},
                  f, indent=None, separators=(',', ':'))
        f.write('\n')


_USED = {}                                              # {name: the keys this run has asked for}
_DONE = collections.OrderedDict()                       # a build works its recipe out once, though its patch is applied several times


class Auto:
    def __init__(self, pictures, plain=None, view=None, bank=None, hide=(), keep=None, runs=()):
        self.keep, self.runs = keep, tuple(runs)
        self.pictures, self.plain, self.view, self.bank, self.hide = pictures, plain, dict(view or startpics.GAME48), bank, tuple(hide)
        self.unsolved, self.own, self.recipe, self.seconds = [], 0, None, 0.0

    def __deepcopy__(self, _memo):
        return self                                     # a patch is copied for every boot check: nothing in here changes with it

    def worked(self, game, made):
        """game: {bank: bytes} of the game as the build holds it, made: the build's other banks. -> the Recipe"""
        base = {**made, **(self.plain() if self.plain else {})}
        key = hashlib.md5(repr([(p.name, [vars(q) for q in p.pieces]) for p in self.pictures] + [self.view, self.bank, self.hide]).encode())
        for d in (game, base):
            for b in sorted(d):
                key.update(bytes([b]) + bytes(d[b]))
        if self.runs:
            r = startpics.Recipe(self.view, self.bank)
            for one in self.runs:
                one(r)
            key.update(bytes(r.out))
        key = key.hexdigest()
        if key not in _DONE:
            _DONE[key] = kept(self.keep, key)
            if _DONE[key] is None:
                maker = _Maker(self, game, base)
                _DONE[key] = maker.recipe(), maker.unsolved, maker.own, maker.told
                if self.keep and os.environ.get(KEEP):
                    put_by(self.keep, key, *_DONE[key][:3])
            while len(_DONE) > 6:                       # not-address: builds of one game
                _DONE.popitem(last=False)
        self.recipe, self.unsolved, self.own, self.told = _DONE[key]
        r = self.recipe
        if self.plain:                                  # the paint goes behind the pictures (colours of our own)
            import copy
            r, wrote = copy.deepcopy(r), {}
            r.whole = True
            maker, page = startpics.layout(r, max({*game, *made}) + 1)
            startpics.run_page(startpics._pages({**game, **base, **maker}), page, wrote)
            for b in sorted(base):
                if bytes(made[b]) != bytes(base[b]):
                    startpics.changes(r, b, base[b], made[b], wrote)
        return r

    def line(self):
        return 'Recipe    : %d pictures worked out, %d dots of our own%s' % (len(self.pictures) - len(self.unsolved), self.own, '' if not self.unsolved else (
            '; NOT SOLVED, carried as before: ' + ', '.join('%s (%s)' % u for u in self.unsolved[:12]) + (' and %d more' % (len(self.unsolved) - 12) if len(self.unsolved) > 12 else '')))


def joined(cells, side, line):
    """{(x, y): address} of cells of 8 x 8 -> [Read], as few as it takes: cells side by side with one step from byte to byte, then rows of
    them that go on below"""
    rows, out = [], []
    for y in sorted({y for _x, y in cells}):
        run = None
        for x in sorted(x for x, y2 in cells if y2 == y):
            a = cells[x, y]
            if run and x == run[0] + 8 * run[2] and (run[2] == 1 or a == run[3] + run[2] * run[4]):
                run[4] = a - run[3] if run[2] == 1 else run[4]
                run[2] += 1
            else:
                run = [x, y, 1, a, 1]
                rows.append(run)
    while rows:
        x, y, wide, a, byte = rows.pop(0)
        n = 8
        while [x, y + n, wide, a + n * line, byte] in rows:
            rows.remove([x, y + n, wide, a + n * line, byte])
            n += 8
        out.append(startfind.Read(side, x, y, wide, n, a, byte, line))
    return out


class _Maker:
    def __init__(self, job, game, made):
        self.job, self.game, self.made = job, game, made
        hide = [startpics.PRINTER, *job.hide]
        self.mem = startfind.Memory(game, job.view, hide, self.left())
        self.finder = startfind.Finder(self.mem)
        self.rules = []                                 # [(drawn colours, [mask offsets], steps, table)] that solved a kind
        self.unsolved, self.own, self.told, self.inside = [], 0, [], ()

    def left(self):
        """What each of the job's routines leaves behind: [[(what run() gave back, address, bytes)]]: the stretches that differ from the game's
        memory, with a little of what stands round them"""
        np = _np()
        r, pages, out = startpics.Recipe(self.job.view, self.job.bank), startpics._pages(self.game), []
        for one in self.job.runs:
            lo = len(r.out)
            view = one(r)
            startpics.run(r.bytes_at(0, lo), 0, pages)
            at = [q for q in view if view[q] >= startpics.WORK]
            own = {q: 2 * self.job.view[q & 0xC000] + (q >> 13 & 1) for q in at if q & 0xC000 in self.job.view}        # not-address: a page's number
            data, same = bytearray(1 << 16), np.ones(1 << 16, bool)
            for q in at:
                data[q:q + startpics.PAGE] = pages[view[q]]
                a, b = (np.frombuffer(bytes(d), np.uint8) for d in (pages[view[q]], pages.get(own.get(q), bytes(startpics.PAGE))))
                same[q:q + startpics.PAGE] = a == b
            new, those = np.flatnonzero(~same), []
            for q in np.split(new, np.flatnonzero(np.diff(new) > 2 * NEAR) + 1) if len(new) else []:
                first, last = int(q[0]), int(q[-1])
                while first & startpics.PAGE - 1 and first > q[0] - NEAR:
                    first -= 1
                while last + 1 & startpics.PAGE - 1 and last < q[-1] + NEAR:
                    last += 1
                those.append((view, first, bytes(data[first:last + 1])))
            out.append(those)
        return out

    def routines(self, p):
        """The routines whose bytes a picture reads (from 1; its steps stand behind that one)"""
        return {self.mem.routine(q.a) for q in p.reads + [r for c in p.companions for r in p.masks[c][0]]} - {0}

    # ---- the drawn dots
    def score(self, vals, pics):
        """How much of the plane of these colours stands in memory: found rich pieces of 8 x 8 over all there are"""
        np = _np()
        have, found = 0, 0
        for p in pics:
            q = np.isin(p.val, vals)
            h, w = q.shape
            best = (0, 1)
            for side in startfind.SIDES:
                e = startfind._eights(np.pad(startfind.turn(q, side), startfind.PAD))
                for down in (1, -1):
                    f = e[::down]
                    word = np.zeros((e.shape[0] - 7, e.shape[1]), np.uint64)
                    for k in range(8):
                        word = word << np.uint64(8) | f[k:k + len(word)].astype(np.uint64)
                    flat = word.ravel()
                    b = np.sort(flat.view(np.uint8).reshape(-1, 8), axis=1)
                    z = flat[((b[:, 1:] != b[:, :-1]) & (b[:, 1:] != 0)).sum(1) + (b[:, 0] != 0) >= 5]
                    if not len(z):
                        continue
                    got = np.zeros(len(z), bool)
                    for s in startfind.STRIDES:
                        ws = self.mem.index(s)[0]
                        if len(ws):
                            at = np.searchsorted(ws, z)
                            at[at == len(ws)] = 0
                            got |= ws[at] == z
                    if got.sum() * best[1] > best[0] * len(z):
                        best = int(got.sum()), len(z)
            have, found = have + 1, found + min(8 * best[0] / best[1], 1.0)         # one shift of eight fits
        return found / max(have, 1)

    def planes(self, pics):
        """The sets of colours that may be the game's drawing, the likeliest first"""
        np = _np()
        some = pics[::max(1, len(pics) // SETS)][:SETS]
        vals = sorted({int(v) for p in pics for v in np.unique(p.val)} - {0})
        if len(vals) > 5:                               # painted, or a colour a cell: the drawing is what is not one of the rarer ones
            sets = [(v,) for v in vals] + [tuple(v for v in vals if v != u) for u in vals] + [tuple(vals)]
        else:
            sets = [q for n in range(1, len(vals) + 1) for q in itertools.combinations(vals, n)]
        got = [(self.score(q, some), q) for q in sets]
        return [q for s, q in sorted(got, key=lambda t: (-round(t[0], 1), len(t[1]))) if s > 0.05] or [(v,) for v in vals[:1]]

    def find(self, pics, vals):
        """The reads of every picture for these colours: p.reads, p.ink, p.lost (drawn dots that are not in memory). -> dots lost"""
        np = _np()
        for turn_ in (0, 1):
            for p in pics:
                if turn_ and not p.lost.any() and len(p.reads) < 2:
                    continue
                plane = np.isin(p.val, vals)
                reads, lost = self.finder.find(plane, p.kind)
                if not turn_ or (lost.sum(), len(reads)) < (p.lost.sum(), len(p.reads)):
                    p.reads, p.lost = reads, lost
                p.ink = plane
        return sum(int(p.lost.sum()) for p in pics)

    def lost_share(self, pics, vals):
        """A quick look: how many of these colours' dots strips alone do not find"""
        np = _np()
        planes = [np.isin(p.val, vals) for p in pics]
        lays = sorted(self.finder.layouts, key=lambda k: -self.finder.layouts[k])[:6]
        lines = tuple(dict.fromkeys([abs(k[2]) for k in lays] + list(range(1, 9))))
        lost = [startfind.find(self.mem, q, tuple(dict.fromkeys(k[0] for k in lays)) or startfind.SIDES, lines)[1] for q in planes]
        return sum(int(q.sum()) for q in lost) / max(1, sum(int(q.sum()) for q in planes))

    # ---- one kind
    def solve(self, pics):
        """Sets p.reads, p.steps, p.table, p.dots ... of a kind's pictures, or p.why"""
        for vals, steps, table, companions in sorted(self.rules, key=lambda q: self.price(q[1], q[3])):        # what solved another kind first
            if self.find(pics, vals) == 0:
                startrule.fill_places(pics)
                for p in pics:
                    p.plug = []
                sheet, plain, left = startrule.search(pics, most=1)
                if not left:                                        # nothing special at all
                    self.left_over(pics, plain, sheet, ())
                    self.rules.append((vals, plain, pics[0].table, []))
                    return
                if self.settle(pics, steps, table, companions):
                    return
        best = None
        some = pics[::max(1, len(pics) // 4)][:4]
        order = sorted((round(self.lost_share(some, v), 1), n, v) for n, v in enumerate(self.planes(pics)[:5]))
        for share, _n, vals in order:
            if best and (share > 0.3 or not best[0][0] and best[0][1] <= 6 * len(pics)):
                break
            lost = self.find(pics, vals)
            tries = self.rule(pics)
            keep = [(p.reads, p.lost, p.ink, p.fill, p.plug, p.steps, p.table, p.own, p.companions, getattr(p, 'masks', None)) for p in pics]
            reads = sum(len(p.reads) for p in pics)
            key = (sum(self.why(p) is not None for p in pics), 2 * (tries + lost) + reads)
            if best is None or key < best[0]:
                best = key, vals, keep

        _key, vals, keep = best
        for p, k in zip(pics, keep):
            p.reads, p.lost, p.ink, p.fill, p.plug, p.steps, p.table, p.own, p.companions, p.masks = k
        if _key[0] == 0:
            self.rules.append((vals, pics[0].steps, pics[0].table, pics[0].companions))

    def settle(self, pics, steps, table, companions):
        """A rule found before on these pictures: nothing left over"""
        startrule.fill_places(pics)
        masks, self.inside = [], ()
        for p in pics:
            p.plug = []
            p.fill = p.fill if ('fill',) in steps else []
            if companions:
                self.spread(p)
        for d, way in companions:
            masks.append([self.masked(p, d, way) for p in pics])
            if any(q is None for q in masks[-1]):
                return False
        sheet = startrule.replay(pics, steps, masks)
        mine = sheet.table()
        if sheet.wrong() or any(table.get(c, v) != v for c, v in mine.items()):
            return False
        table.update(mine)
        for p in pics:
            p.steps, p.table, p.own, p.companions = steps, table, [], list(companions)
        return True

    def rule(self, pics):
        """The rule of a kind: the shortest chain that leaves every picture under the bound. -> dots of our own"""
        best = None
        startrule.fill_places(pics)
        filled = [list(p.fill) for p in pics]
        for p in pics:
            p.plug = []

        def judge(steps, sheet, companions=()):
            self.left_over(pics, steps, sheet, companions)
            n = sum(len(p.own) + len(p.plug) for p in pics)
            over = sum(self.why(p) is not None for p in pics)
            key = (over, n + self.price(steps, companions) * (1 + len(pics) / 8))
            nonlocal best
            if best is None or key < best[0]:
                best = key, n, [(p.fill, p.plug, p.steps, p.table, p.own, p.companions) for p in pics]
            return n
        sheet, steps, left = startrule.search(pics, most=1)
        n = judge(steps, sheet)
        if n:
            if startrule.plugs(pics, sheet):
                sheet, steps, left = startrule.search(pics, most=1)
                judge(steps, sheet)
                if left:
                    sheet, steps, left = startrule.search(pics, most=5)
                    judge(steps, sheet)
            for p, f in zip(pics, filled):
                p.fill, p.plug = list(f), []
            sheet, steps, left = startrule.search(pics, most=5)
            judge(steps, sheet)
            if best[0][0] or best[0][1] > 12:
                self.masks(pics, judge)
        for p, k in zip(pics, best[2]):                                 # not-address: what judge() kept
            p.fill, p.plug, p.steps, p.table, p.own, p.companions = k
        return best[1]

    @staticmethod
    def price(steps, companions):
        """What a rule's steps cost beside dots of our own: each takes milliseconds a picture"""
        return sum({'beside': 0.5 if s[1:5] == (INK, 'udlr', 1, False) else 4, 'between': 8, 'mask': 4}.get(s[0], 1) for s in steps) + len(companions)

    def left_over(self, pics, steps, sheet, companions):
        np = _np()
        table = sheet.table()
        lut = np.zeros(256, np.uint8)
        lut[list(table)] = list(table.values())
        for i, p in enumerate(pics):
            bad = (lut[sheet.cut(sheet.code, i)] != p.val) & p.care
            p.own = [(int(x), int(y), int(p.val[y, x])) for y, x in zip(*np.nonzero(bad))]
            p.steps, p.table, p.companions = steps, table, list(companions)

    def masks(self, pics, judge):
        """The same reads some bytes further on (a mask beside, behind or between the drawing's bytes): the distance that tells the dots
        apart which the drawing alone does not"""
        np = _np()
        good = [p for p in pics if p.reads and not p.lost.any()]
        some = good[::max(1, len(good) // SETS)][:SETS]
        if not some:
            return
        val = np.concatenate([p.val[q] for p in pics for q in startrule.places(p.ink)] or [np.zeros(1, np.uint8)])
        self.inside = (int(np.bincount(val, minlength=2)[1:].argmax()) + 1,)           # what stands in closed places is inside
        for p in pics:
            self.spread(p)
        at, bit, val, near = [], [], [], []                 # of a sample of dots: the byte and bit of it and of its four neighbours
        for p in some:
            open_ = p.care & ~p.ink & (p.where >= 0)
            w, b, n = np.pad(p.where, 1, constant_values=-1), np.pad(p.shift, 1), np.pad(p.ink, 1)
            sides = [(slice(1 + dy, 1 + dy + p.val.shape[0]), slice(1 + dx, 1 + dx + p.val.shape[1])) for dy, dx in ((0, 0), *startrule.SETS['udlr'])]
            at.append(np.stack([w[z][open_] for z in sides]))
            bit.append(np.stack([b[z][open_] for z in sides]))
            near.append(np.any([n[z][open_] for z in sides[1:]], axis=0))
            val.append(p.val[open_])
        at, bit, near, val = np.concatenate(at, 1), np.concatenate(bit, 1), np.concatenate(near), np.concatenate(val)
        if not len(val):
            return
        step = max(1, len(val) // 1500)
        at, bit, near, val = at[:, ::step], bit[:, ::step], near[::step], np.unique(val[::step], return_inverse=True)[1]
        m, there = self.mem.m, at >= 0
        ds = np.array([d for d in range(-REACH, REACH + 1) if d and at[there].min() + d >= 0 and at.max() + d < len(m)])
        parted = np.zeros(len(ds), np.int64)
        for lo in range(0, len(ds), 256):                   # not-address: so many distances at a time
            d = ds[lo:lo + 256][:, None]
            one = [np.where(there[k], m[np.maximum(at[k][None] + d, 0)] >> bit[k][None] & 1, 0).astype(bool) for k in range(5)]
            sides = [np.any(one[1:], axis=0), np.any([~q for q in one[1:]], axis=0)]
            code = one[0] | sides[0] << 1 | sides[1] << 2 | near[None] << 3
            size = 16 * (int(val.max()) + 1)                # not-address: four questions
            n = np.bincount((np.arange(len(d))[:, None] * size + code * (size // 16) + val[None]).ravel(), minlength=len(d) * size)
            parted[lo:lo + 256] = n.reshape(len(d), 16, -1).max(2).sum(1)       # not-address: as above
        filled, tries = [p.fill for p in pics], []

        def planes_of(those, d, invert):
            out = [self.masked(p, d, invert) for p in those]
            return None if any(q is None for q in out) else out
        for p in pics:
            p.plug = []
        known = [c[0] for q in self.rules for c in q[3]]                # the distance the game's other pictures had
        for d in dict.fromkeys(known + [int(ds[k]) for k in np.argsort(-parted, kind='stable')[:6]]):
            for invert in WAYS:
                planes = planes_of(some, d, invert)
                if planes:
                    tries.append((startrule.search(some, [planes], most=2)[2] * (1 if d in known else 1.2), abs(d), d, invert))
        for _n, _a, d, invert in sorted(tries)[:3]:
            planes = planes_of(pics, d, invert)
            for with_fill in (False, True) if planes and any(filled) else (True,) if planes else ():
                for p, f in zip(pics, filled):
                    p.plug, p.fill = [], f if with_fill else []
                s2, steps, _left = startrule.search(pics, [planes], most=5)
                judge(steps, s2, [(d, invert)])

    def spread(self, p):
        """p.beside: the picture's reads for a mask, a single one grown to the drawn box where the drawing's bytes are empty; p.where, p.shift:
        each dot's byte and bit (-1: none)"""
        np = _np()
        h, w = p.val.shape
        p.beside = list(p.reads)
        if len(p.reads) == 1:
            r, plane = p.reads[0], np.pad(startfind.turn(p.ink, p.reads[0].side), startfind.PAD)
            e, box = startfind._eights(plane), np.pad(startfind.turn(p.val > 0, r.side), startfind.PAD)
            rows, cols = np.flatnonzero(box.any(1)) - startfind.PAD, np.flatnonzero(box.any(0)) - startfind.PAD
            x, y, wide, lines, a = r.x, r.y, r.wide, r.lines, r.a
            fits = lambda x, y, wide, lines, a: all(0 <= a + j * r.line + i * r.byte < len(self.mem.m) and self.mem.m[a + j * r.line + i * r.byte]        # noqa: E731
                                                    == e[y + j + startfind.PAD, x + 8 * i + startfind.PAD] for j in range(lines) for i in range(wide))
            while y > rows[0] and fits(x, y - 1, wide, 1, a - r.line):
                y, lines, a = y - 1, lines + 1, a - r.line
            while y + lines - 1 < rows[-1] and fits(x, y + lines, wide, 1, a + lines * r.line):
                lines += 1
            while x > cols[0] and fits(x - 8, y, 1, lines, a - r.byte):
                x, wide, a = x - 8, wide + 1, a - r.byte
            while x + 8 * wide - 1 < cols[-1] and fits(x + 8 * wide, y, 1, lines, a + wide * r.byte):
                wide += 1
            p.beside = [startfind.Read(r.side, x, y, wide, lines, a, r.byte, r.line, r.mask)]
        p.masks = {}
        p.inside = self.inside
        p.where, p.shift = np.full((h, w), -1, np.int64), np.zeros((h, w), np.uint8)
        for r in p.beside:
            at = np.repeat(r.a + np.arange(r.lines)[:, None] * r.line + np.arange(r.wide)[None] * r.byte, 8, 1)
            bit = np.tile(np.arange(7, -1, -1, dtype=np.uint8), (r.lines, r.wide))
            for q, out in ((at, p.where), (bit, p.shift)):
                q = np.rot90(q, -1) if 'R' in r.side else q
                q = q[:, ::-1] if 'X' in r.side else q
                x, y = r.spot(w)
                y0, y1, x0, x1 = max(y, 0), min(y + q.shape[0], h), max(x, 0), min(x + q.shape[1], w)
                if y1 > y0 and x1 > x0:
                    out[y0:y1, x0:x1] = q[y0 - y:y1 - y, x0 - x:x1 - x]

    def masked(self, p, d, way):
        """The mask's plane `d` bytes from the drawing; its reads go to p.masks. None: no memory there"""
        np = _np()
        if (d, way) in p.masks:
            return p.masks[d, way][1]
        w, reads = p.val.shape[1], []
        for r in p.beside:
            ends = [r.a + d + i * r.byte + j * r.line for i in (0, r.wide - 1) for j in (0, r.lines - 1)]
            if not self.mem.inside(min(ends), max(ends) + 1):
                return None
            reads.append(startfind.Read(r.side, r.x, r.y, r.wide, r.lines, r.a + d, r.byte, r.line, r.mask))
        flip = way == 'clear'
        plane = self.plane(reads, p.val.shape, flip)
        # bodies are not outside, empty dots not inside: a cell that says so was found at the wrong one of several like places, or is no cell
        # of the drawing at all (black only)
        inside = np.isin(p.val, p.inside)
        q = np.pad(p.ink, 1)
        # a drawn dot that touches no dot of the drawing is the mask's, unless the outline runs round the mask itself
        far = (p.val > 0) & ~p.ink & ~(q[:-2, 1:-1] | q[2:, 1:-1] | q[1:-1, :-2] | q[1:-1, 2:])
        inside |= far if (far & ~plane).sum() * 3 < far.sum() else False                    # not-address: a third
        p.must = inside
        bad = inside & ~plane | (p.val == 0) & p.care & plane
        if reads and bad.any() and (len(reads) == 1 or not any('R' in r.side for r in reads)):
            reads = (self.alike(p, reads[0], d, flip) if len(reads) == 1 else self.cells(p, reads, bad, d, flip)) or reads
            plane = self.plane(reads, p.val.shape, flip)
        plane = plane & ~p.ink if way == 'beyond' else plane
        p.masks[d, way] = reads, plane
        return plane

    def plane(self, reads, shape, flip):
        """The dots of some reads on a picture of this shape; flip: the clear bits"""
        np = _np()
        out = np.zeros(shape, bool)
        for r in reads:
            q = r.dots(self.mem) ^ (np.unpackbits(np.full((r.lines, r.wide), r.mask, np.uint8), axis=1).astype(bool) & flip)
            q = np.rot90(q, -1) if 'R' in r.side else q
            q = q[:, ::-1] if 'X' in r.side else q
            x, y = r.spot(shape[1])
            y0, y1, x0, x1 = max(y, 0), min(y + q.shape[0], shape[0]), max(x, 0), min(x + q.shape[1], shape[1])
            if y1 > y0 and x1 > x0:
                out[y0:y1, x0:x1] |= q[y0 - y:y1 - y, x0 - x:x1 - x]
        return out

    def alike(self, p, r, d, flip):
        """A picture of one read whose drawing stands in memory more than once: the place whose mask fits. -> [Read] of the mask"""
        np = _np()
        pad = startfind.PAD
        e = startfind._eights(np.pad(startfind.turn(p.ink, r.side), pad))
        yes, no = (startfind._eights(np.pad(startfind.turn(q, r.side), pad)) for q in (p.must, (p.val == 0) & p.care))
        box = startfind.turn(p.ink | p.must, r.side)
        rows, cols = np.flatnonzero(box.any(1)), np.flatnonzero(box.any(0))
        x, y = r.x - 8 * max(0, -(-(r.x - int(cols[0])) // 8)), int(rows[0])
        wide, lines = (int(cols[-1]) - x) // 8 + 1, int(rows[-1]) - y + 1
        for byte, line in dict.fromkeys([(r.byte, r.line)] + [k[1:3] for k in sorted(self.finder.layouts, key=lambda k: -self.finder.layouts[k])]):
            at = self.there(self.finder.locate(e, x + pad, y + pad, wide, lines, byte, line), d, (wide - 1) * byte, (lines - 1) * line)
            for i in range(wide):
                for j in range(lines):
                    v = self.mem.m[np.clip(at + d + j * line + i * byte, 0, len(self.mem.m) - 1)] ^ np.uint8(255 * flip)
                    z = y + pad + j, x + pad + 8 * i
                    at = at[((~v & yes[z]) | (v & no[z])) == 0]
            if len(at):
                a = int(at[0])
                p.reads = [startfind.Read(r.side, x, y, wide, lines, a, byte, line)]
                return [startfind.Read(r.side, x, y, wide, lines, a + d, byte, line)]
        return None

    def there(self, at, d, *spans):
        """The places whose mask, d bytes on, lies whole in the game's memory"""
        lo, hi = d + sum(min(0, s) for s in spans), d + sum(max(0, s) for s in spans)
        return at[_np().any([(at + lo >= a) & (at + hi < b) for a, b, _base, _bank in self.mem.spans], axis=0)]

    def cells(self, p, reads, bad, d, flip):
        """A picture put together from cells of eight lines: the mask's cells, those that hold bad dots looked for again by the drawing's
        bytes and the mask's together. -> [Read]"""
        np = _np()
        most = max(reads, key=lambda r: r.wide * r.lines)
        side, line = most.side, most.line
        have = {}
        for r in reads:
            if (r.side, r.line) != (side, line) or r.lines % 8 or (r.x - most.x) % 8 or (r.y - most.y) % 8 or r.mask != 0xFF:
                continue                                # a part of a cell, found somewhere: the cell is looked for whole
            for i in range(r.wide):
                for j in range(0, r.lines, 8):
                    have[r.x + 8 * i, r.y + j] = r.a + i * r.byte + j * line
        pad, shown = startfind.PAD, startfind.turn(p.val, side)
        e = startfind._eights(np.pad(startfind.turn(p.ink, side), pad))
        yes, no = (startfind._eights(np.pad(startfind.turn(q, side), pad)) for q in (p.must, (p.val == 0) & p.care))
        wrong = np.pad(startfind.turn(bad, side), pad)
        if not have:
            return None
        near = np.array(sorted(have.values()))
        black = np.pad(startfind.turn(p.must, side), pad)
        for y in range(most.y % 8 - 8, shown.shape[0], 8):
            for x in range(most.x % 8 - 8, shown.shape[1], 8):
                cell = (slice(y + pad, y + pad + 8), slice(x + pad, x + pad + 8))
                if not (wrong[cell].any() or (x, y) not in have and black[cell].any()):
                    continue
                at = self.there(self.finder.locate(e, x + pad, y + pad, 1, 8, 1, line), d, 7 * line)
                for j in range(8):
                    if not len(at):
                        break
                    v = self.mem.m[np.clip(at + d + j * line, 0, len(self.mem.m) - 1)] ^ np.uint8(255 * flip)
                    at = at[((~v & yes[y + pad + j, x + pad]) | (v & no[y + pad + j, x + pad])) == 0]
                if len(at):
                    have[x, y] = int(at[np.abs(at[:, None] + d - near[None]).min(1).argmin()]) + d
                else:
                    have.pop((x, y), None)
        if len(have) and not (p.ink & ~self.plane(joined({k: a - d for k, a in have.items()}, side, line), p.val.shape, False)).any():
            have_ink = {(x, y): a - d for (x, y), a in have.items() if e[y + pad:y + pad + 8, x + pad].any()}
            p.reads = joined(have_ink, side, line)      # the same cells give the drawing too: fewer and longer reads
        return joined(have, side, line)

    def why(self, p):
        """Why a picture is not solved, or None"""
        n = int(p.lost.sum()) + len(p.own) + len(p.plug)
        if not p.reads and p.drawn:
            return 'its dots are not in the game\'s memory'
        if n > allowed(p.drawn):
            return '%d of its %d dots by no read or rule' % (n, p.drawn)
        if len(p.reads) > READS:
            return '%d reads' % len(p.reads)
        if len(self.routines(p)) > 1:
            return 'its parts lie in what two routines leave'
        return None

    # ---- the steps
    def recipe(self):
        np = _np()
        job, by = self.job, collections.OrderedDict()
        ready, twins = [], {}
        for p in job.pictures:
            bad = p.look(self.made)
            p.same, p.why_not = None, bad
            if not p.drawn:
                continue
            if bad is None:
                key = p.val.shape, p.val.tobytes(), p.care.tobytes()
                back = p.val.shape, p.val[:, ::-1].tobytes(), p.care[:, ::-1].tobytes()
                p.same, p.mirrored, p.twins = twins.get(key), False, []
                if p.same is None and back in twins:                    # the same picture the other way round: made on one canvas
                    p.same, p.mirrored = twins[back], True
                if p.same is None:
                    twins[key] = p
                else:
                    p.same.twins.append(p)
            ready.append(p)
            if bad is None and p.same is None:
                by.setdefault(p.kind, []).append(p)
        kinds = [q for q in by.values() if len(q) > 2]
        small = {}                                                      # kinds of one or two pictures: together, by their colours
        for q in by.values():
            if len(q) < 3:
                small.setdefault(frozenset(int(v) for p in q for v in np.unique(p.val)), []).extend(q)
        for q in sorted(kinds + list(small.values()), key=lambda q: -sum(p.drawn for p in q)):
            self.solve(q)
            for p in q:
                p.why_not = self.why(p)
            left, before = [p for p in q if p.why_not], len(q)
            while left and len(left) < before:                          # the others spoiled the rule: once more by themselves
                before = len(left)
                self.solve(left)
                for p in left:
                    p.why_not = self.why(p)
                left = [p for p in left if p.why_not]
            alone = collections.OrderedDict()
            for p in left if before <= ALONE else []:                   # few: each by itself, with its mirror image
                alone.setdefault((p.drawn, frozenset(p.val.shape)), []).append(p)
            for q in alone.values():
                self.solve(q)
                for p in q:
                    p.why_not = self.why(p)
        self.r = startpics.Recipe(job.view, job.bank)
        self.done, self.at = {}, None
        self.pages = startpics._pages(self.game)
        for p in ready:
            p.behind = max(self.routines(p), default=0) if p.same is None and not p.why_not else 0
        runs = [None, *job.runs]
        for p in sorted(ready, key=lambda p: (p.behind, p.pieces[0].bank, p.pieces[0].off)):
            if p.same is not None:
                continue
            while len(runs) > len(job.runs) + 1 - p.behind:             # the routines up to its own, each once
                del runs[0]
                lo = len(self.r.out)
                runs[0](self.r)
                startpics.run(self.r.bytes_at(0, lo), 0, self.pages)
            for q in [p] + (p.twins if p.why_not else []):
                if p.why_not:
                    self.unsolved.append((q.name, p.why_not))
            if not p.why_not:
                self.write(p)
        if not self.done:
            raise ValueError('startauto: no picture is solved: %s' % ', '.join('%s (%s)' % u for u in self.unsolved[:4]))
        return self.r

    def write(self, p):
        """One picture's steps, and the places of it and of its twins"""
        r = self.r
        if not any(self.open(q) for q in [p] + p.twins):
            return
        r.mark()
        spots = [(q.spot(p.val.shape[1]), q) for q in p.reads + [r for c in p.companions for r in p.masks[c][0]]]
        size = lambda q: (8 * q.lines // 8, 8 * q.wide) if 'R' in q.side else (8 * q.wide, q.lines)            # noqa: E731
        np = _np()
        rows, cols = np.flatnonzero(p.val.any(1)), np.flatnonzero(p.val.any(0))
        room = self.chain(p.steps)
        ox = max([room] + [-int(x) for (x, _y), _q in spots])
        oy = max([room] + [-int(y) for (_x, y), _q in spots])
        w = max([int(cols[-1]) + 1 + room, p.val.shape[1] if any(q.mirrored for q in p.twins) else 0] + [int(x) + size(q)[0] for (x, _y), q in spots]) + ox
        h = max([int(rows[-1]) + 1 + room] + [int(y) + size(q)[1] for (_x, y), q in spots]) + oy
        r.size(w, h)
        self.reads(p, p.reads, INK, 0, False, ox, oy)
        drawn = [(ox + int(x), oy + int(y), INK) for y, x in zip(*np.nonzero(p.lost))]
        if drawn or p.plug:
            r.dot(drawn + [(ox + x, oy + y, FILL) for y, x in p.plug])
        for n, (d, invert) in enumerate(p.companions):
            bit = next((s[2] for s in p.steps if s[0] == 'mask' and s[1] == n), None)
            if bit:
                self.reads(p, p.masks[d, invert][0], bit, 0, invert == 'clear', ox, oy)
                if invert == 'beyond':
                    r.map({INK | bit: INK, INK | FILL | bit: INK | FILL})
        if p.fill:
            r.fill([(ox + int(x), oy + int(y)) for q in p.fill for y, x in [np.argwhere(q)[0]]], INK | FILL, 0, FILL)
        boxes = any(s[0] == 'box' for s in p.steps)

        def rest(t):
            for s in p.steps:
                if s[0] == 'beside':
                    _b, touch, dirs, least, none, forbid, bit = s
                    if (dirs, least, none) == ('udlr', 1, False):
                        t.near(touch, forbid, bit)
                    else:
                        t.beside(touch, startrule.SETS[dirs], least, forbid, bit, none)
                elif s[0] == 'between':
                    _b, touch, far, axis, forbid, bit = s
                    t.span(touch, forbid, far, axis == 'column', bit)
                    if axis == 'both':
                        t.span(touch, forbid, far, True, bit, only=True)
                elif s[0] == 'box':
                    _b, side, k, bit = s
                    vh, vw = p.val.shape
                    x, y, x2, y2 = {'row': (0, k, vw, vh), 'up': (0, 0, vw, vh - k), 'col': (k, 0, vw, vh)}[side]
                    if min(ox + x2, w) > ox + x and min(oy + y2, h) > oy + y:
                        t.box(ox + x, oy + y, min(ox + x2, w) - ox - x, min(oy + y2, h) - oy - y, bit)
            t.map({c: v for c, v in p.table.items() if v}, 0)
        key = (repr(p.steps), repr(sorted(p.table.items())), (ox, oy, w, h, p.val.shape) if boxes else 0)
        r.piece(key, rest)
        seen = []                                               # the canvas as the steps really leave it: what is wrong there are our own dots
        startpics.run(r.bytes_at(0, r.marks[-1]), 0, {n: d for n, d in self.pages.items()}, canvas=seen)
        have = np.pad(seen[0], ((0, 16), (0, 16)))[oy:oy + p.val.shape[0], ox:ox + p.val.shape[1]]
        have = np.pad(have, ((0, p.val.shape[0] - have.shape[0]), (0, p.val.shape[1] - have.shape[1])))
        bad = (have != p.val) & p.care
        p.own = [(int(x), int(y), int(p.val[y, x])) for y, x in zip(*np.nonzero(bad))]
        if self.why(p):                                         # not as the search had it: taken back
            del r.out[r.marks[-1]:]
            r.calls = [c for c in r.calls if c[0] < len(r.out)]
            r.marks.pop()
            self.unsolved += [(q.name, self.why(p)) for q in [p] + p.twins]
            return
        if p.own:
            r.dot([(ox + x, oy + y, v) for x, y, v in p.own])
        self.own += len(p.own) + len(drawn) + len(p.plug)
        for q in [p] + [q for q in p.twins if not q.mirrored]:
            self.cuts(q, self.open(q), ox, oy)
        others = [q for q in p.twins if q.mirrored and self.open(q)]
        if others:
            r.flip()
        for q in others:
            self.cuts(q, self.open(q), w - ox - p.val.shape[1], oy)

    def open(self, p):
        """The pieces of a picture that no picture before it has filled"""
        return [q for q in p.pieces if (q.bank, q.off, q.w, q.h) not in self.done and q.dots(self.made).any()]

    @staticmethod
    def chain(steps):
        """Dots of room a rule needs round the picture: a step that asks about what another one set reaches a dot further, also outside"""
        first = INK | FILL | sum(s[2] for s in steps if s[0] == 'mask')
        more = [s for s in steps if s[0] == 'beside' and (s[4] or s[1] & ~first)]
        return len([s for s in steps if s[0] == 'beside']) if more else 0

    def reads(self, p, reads, bit, d, invert, ox, oy):
        groups = collections.OrderedDict()
        w = p.val.shape[1]
        for q in reads:
            groups.setdefault((q.side, q.wide, q.lines, q.byte, q.line), []).append(q)
        for (side, wide, lines, byte, line), qs in groups.items():
            at = [(self.mem.place(q.a + d), *(a + b for a, b in zip(q.spot(w), (ox, oy))), q.mask) for q in qs]
            turn = {'': '', 'X': 'X', 'R': 'R', 'RX': 'RX'}[side]
            a, x, y, keep = at[0]
            self.r.read(bit, a, wide, lines, byte=byte, line=line, x=x, y=y, turn=turn, invert=invert, keep=keep, again=at[1:])

    def cuts(self, where, pieces, ox, oy):
        np = _np()
        r = self.r
        dx, dy = ox - where.x0, oy - where.y0
        runs = []
        for n, q in enumerate(pieces):
            if self.at != (q.bank, q.off):
                runs.append(('dest', q))
            z = where.val[q.y - where.y0:q.y - where.y0 + q.h, q.x - where.x0:q.x - where.x0 + q.w]
            d = q.dots(self.made)
            wipe = [(ox + q.x - where.x0 + int(x), oy + q.y - where.y0 + int(y), 0) for y, x in zip(*np.nonzero((z != d) & (z > 0)))]
            if wipe:                                    # another piece of the picture holds these dots
                runs.append(('wipe', wipe))
            plain = q.bits == 4 and q.step == 8 and (q.w, q.h) == (16, 16)
            kind = ('cut',) if plain else ('rect', q.w, q.h, q.bits, q.step)
            if runs and runs[-1][0] == kind:
                runs[-1][1].append((q.x + dx, q.y + dy))
            else:
                runs.append((kind, [(q.x + dx, q.y + dy)]))
            size = q.h * q.step
            self.at = (q.bank + (q.off + size) // BANK, (q.off + size) % BANK)
            self.done[q.bank, q.off, q.w, q.h] = True
            if wipe:
                runs.append(('wipe', [(x, y, int(where.val[y - oy, x - ox])) for x, y, _v in wipe]))
        for what, v in runs:
            if what == 'dest':
                r.dest(v.bank, v.off)
            elif what == 'wipe':
                r.dot(v)
            elif what == ('cut',):
                r.cut(v)
            else:
                r.rect(v, what[1], what[2], what[3], what[4])


# ---- made-up pictures ------------------------------------------------------------------------------------------------------------

LAYS = ('lines', 'from below', 'columns', 'cells', 'mask beside', 'turned', 'mirrored', 'shifted')
LOOKS = ('drawing', 'outline', 'filled', 'filled outline', 'mask', 'black round', 'other colours', 'eight bits')


def _shape(rng, w, h):
    """A figure of its own: a lump with holes, never at the edge"""
    np = _np()
    y, x = np.mgrid[:h, :w]
    q = np.zeros((h, w), bool)
    for _ in range(5):                                  # not-address: lumps
        cx, cy, rx, ry = rng.integers(6, w - 6), rng.integers(6, h - 6), rng.integers(3, 6), rng.integers(3, 6)
        q |= ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1
    q &= rng.random((h, w)) > 0.12
    q[:2], q[-2:], q[:, :2], q[:, -2:] = False, False, False, False
    return q


def _put(lay, q, mask):
    """A drawing's bytes as a game may hold them"""
    np = _np()
    pack = lambda a: np.packbits(a, axis=1)             # noqa: E731
    if lay == 'from below':
        return pack(q[::-1]).tobytes()
    if lay == 'columns':
        return pack(q).T.tobytes()
    if lay == 'cells':
        b = pack(q)
        return b''.join(b[y:y + 8, x].tobytes() for y in range(0, len(b), 8) for x in range(b.shape[1]))
    if lay == 'mask beside':
        return np.stack([pack(q), pack(~mask)], 2).tobytes()
    if lay == 'turned':
        return pack(np.rot90(q)).tobytes()
    if lay == 'mirrored':
        return pack(q[:, ::-1]).tobytes()
    if lay == 'shifted':
        return pack(np.pad(q, ((0, 0), (3, 5)))).tobytes()
    return pack(q).tobytes()


def _finish(look, q, mask):
    """The dots an engine would make of a drawing"""
    np = _np()
    p = np.pad(q, 1)
    near = p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    if look == 'outline':
        return np.where(q, 1, np.where(near, 3, 0))
    if look in ('filled', 'filled outline'):
        out = np.pad(np.zeros(q.shape, bool), 1, constant_values=True)          # what the outside reaches between the dots
        while True:
            grown = out.copy()
            grown[1:] |= out[:-1]
            grown[:-1] |= out[1:]
            grown[:, 1:] |= out[:, :-1]
            grown[:, :-1] |= out[:, 1:]
            grown &= ~p
            if (grown == out).all():
                break
            out = grown
        inside = ~out[1:-1, 1:-1] & ~q
        return np.where(q, 1, np.where(inside, 2, np.where(near & (look == 'filled outline'), 3, 0)))
    if look == 'mask':
        return np.where(q, 1, np.where(mask, 2, 0))
    if look == 'black round':
        return np.where(q, 4, np.where(mask, 5, 0))
    return np.where(q, {'other colours': 6, 'eight bits': 0xE3}.get(look, 1), 0)


def _made_up(rng, lay, look, n=3, w=24, h=24):
    """-> (the game's banks, the engine's banks, auto()'s arguments)"""
    np = _np()
    game = bytearray(rng.integers(0, 256, 3 * BANK, np.uint8).tobytes())
    at, pats, figs, rects = 0x6000, bytearray(BANK), {}, {}                     # not-address: somewhere in the made-up game
    for i in range(n):
        q = _shape(rng, w, h)
        p = np.pad(q, 2)
        mask = np.any([np.roll(p, (dy, dx), (0, 1)) for dy in (-1, 0, 1) for dx in (-2, -1, 0, 1, 2)], axis=0)[2:-2, 2:-2]      # not-address: a wide mask
        data = _put(lay, q, mask)
        game[at:at + len(data)] = data
        at += len(data) + 5                             # not-address: a gap
        val = np.pad(_finish(look, q, mask).astype(np.uint8), ((0, 32 - h), (0, 32 - w)))
        if look == 'eight bits':
            pats[1024 * i:1024 * i + 1024] = val.tobytes()
            rects['made:%d' % i] = [(0, 0, 32, 32, 40, 1024 * i)]               # not-address: a bank of the build
            continue
        figs['made:%d' % i] = (2, [4 * i + k for k in range(4)])                # not-address: two by two patterns
        for k in range(4):                              # not-address: as above
            c = val[16 * (k // 2):16 * (k // 2) + 16, 16 * (k % 2):16 * (k % 2) + 16]
            pats[128 * (4 * i + k):128 * (4 * i + k) + 128] = (c[:, ::2] << 4 | c[:, 1::2]).tobytes()
    banks = {5: bytes(game[:BANK]), 2: bytes(game[BANK:2 * BANK]), 0: bytes(game[2 * BANK:])}
    return banks, {40: bytes(pats)}, dict(rects=rects) if rects else dict(figures=figs, roles={'banks': (40,)})


def selfcheck():
    """Made-up games: every layout and every look must come out byte for byte with no dot of our own; and what must not go through"""
    np, bad = _np(), []
    rng = np.random.default_rng(5)

    def tried(what, game, made, args, own=0, unsolved=0):
        a = auto(**args)
        try:
            r = a.worked(game, made)
            left, page = startpics.install(r, {**game, **made})
            startpics.checked(left, page)
        except Exception as e:                          # noqa: BLE001 (a check tells what broke)
            return bad.append('startauto: %s: %s' % (what, str(e)[:200]))
        if (a.own, len(a.unsolved)) != (own, unsolved):
            bad.append('startauto: %s: %d dots of our own and %d pictures not solved, not %d and %d: %s' % (what, a.own, len(a.unsolved), own, unsolved, a.unsolved[:2]))
    for lay in LAYS:
        tried(lay, *_made_up(rng, lay, 'mask' if lay == 'mask beside' else 'outline'))
    for look in LOOKS:
        tried(look, *_made_up(rng, 'mask beside' if look in ('mask', 'black round') else 'lines', look))
    # planted: single dots, too many of them, a drawing the game does not have
    game, made, args = _made_up(rng, 'lines', 'outline')
    d = bytearray(made[40])
    d[0] = 0x20                                         # not-address: a dot in the empty corner
    tried('one dot of our own', game, {40: bytes(d)}, args, own=1)
    d[2 * 512:3 * 512] = rng.integers(0, 4, 512, np.uint8).tobytes()            # not-address: the third picture
    tried('a picture of noise', game, {40: bytes(d)}, args, own=1, unsolved=1)
    a = auto(**args)
    r = a.worked(game, made)
    maker = _Maker(a, game, made)
    p = types.SimpleNamespace(beside=[], masks={}, inside=(1,), val=np.ones((8, 8), np.uint8), ink=np.zeros((8, 8), bool), care=np.ones((8, 8), bool))
    try:                                                # a picture none of whose dots was found: no mask to look for beside it, and no stop
        if maker.masked(p, 8, 'set').any():
            bad.append('startauto: a mask for a picture with no read')
    except ValueError as e:
        bad.append('startauto: a picture with no read stops the search: %s' % e)
    o, z = maker.mem.spans[0][:2]
    if maker.there(np.array([o, o + 9, o + 10, z - 21, z - 20]), -3, -7).tolist() != [o + 10, z - 21, z - 20] or maker.there(np.array([o, z - 21, z - 20]), 6, 7, 7).tolist() != [o, z - 21]:
        bad.append('startauto: a mask past the end of the game\'s memory is taken')
    other = {**game, 2: bytes(BANK)}                    # not-address: the bank the drawings lie in
    try:
        startpics.install(r, {**other, **made})
        bad.append('startauto: another game\'s bytes give the same pictures')
    except ValueError:
        pass
    bad += _check_runs(rng)
    # kept and read again
    import tempfile
    global _file
    was = _file
    with tempfile.TemporaryDirectory() as tmp:
        _file = lambda name: os.path.join(tmp, name)    # noqa: E731
        try:
            put_by('made', 'k', r, [('a', 'b')], 2)
            again = kept('made', 'k')
            if again[1:3] != ([('a', 'b')], 2) or startpics.layout(again[0], 41) != startpics.layout(r, 41):        # not-address: a bank
                bad.append('startauto: a kept recipe comes back otherwise')
            if kept('made', 'other') is not None:
                bad.append('startauto: a kept recipe is used for other pictures')
        finally:
            _file = was
    return bad


def _check_runs(rng):
    """A made-up game that keeps its drawings turned bit by bit, each half another way: two routines open them, one behind the other, into the same
    page; the finder must find them there, and none without the routines"""
    np, bad = _np(), []
    game, made, args = _made_up(rng, 'lines', 'outline', n=4)
    at, size = 0x2000, 4 * (72 + 5)                     # not-address: where _made_up() puts the drawings in bank 2
    d = bytearray(game[2])
    half = size // 2
    d[at:at + size] = bytes(v ^ (0x5A if i < half else 0xC3) for i, v in enumerate(d[at:at + size]))       # not-address: any two
    game = {**game, 2: bytes(d)}

    def opened(first, key):
        """LD A,(DE): XOR key: LD (HL),A: INC HL: INC DE: DEC BC: LD A,B: OR C: JR NZ: RET"""
        return lambda r: r.run(0x8000, work=(0x8000,), put={0x8000: bytes([0x1A, 0xEE, key, 0x77, 0x23, 0x13, 0x0B, 0x78, 0xB1, 0x20, 0xF5, 0xC9])},
                               de=0xA000 + first, hl=0x8400, bc=half)
    runs = [opened(0, 0x5A), opened(half, 0xC3)]

    def solved(what, want, made=made, **k):
        a = auto(**args, **k)
        try:
            r = a.worked(game, made)
            left, page = startpics.install(r, {**game, **made})
            startpics.checked(left, page)
            got = len(a.unsolved)
        except ValueError as e:
            got = 'nothing: %s' % str(e)[:160]
            r = None
        if got != want and not (want is None and r is None):
            bad.append('startauto: packed drawings, %s: %s not solved, not %s' % (what, got, want))
        return r
    solved('no routine', None)
    solved('one of two routines', 2, runs=runs[:1])
    r = solved('two routines', 0, runs=runs)
    if r is not None:
        import tempfile
        global _file
        was = _file
        with tempfile.TemporaryDirectory() as tmp:
            _file = lambda name: os.path.join(tmp, name)        # noqa: E731
            try:
                put_by('made', 'k', r, [], 0)
                if startpics.layout(kept('made', 'k')[0], 41) != startpics.layout(r, 41):       # not-address: a bank
                    bad.append('startauto: a kept recipe with a routine comes back otherwise')
            finally:
                _file = was
    # one picture half out of each: both halves of the canvas must not be read from one page that holds only one of them
    a = auto(**args, runs=runs)
    m = _Maker(a, game, made)
    low = [next(lo for lo, n in m.mem.behind if n == k) for k in (1, 2)]
    p = types.SimpleNamespace(reads=[types.SimpleNamespace(a=low[0]), types.SimpleNamespace(a=low[1])], companions=[], lost=np.zeros(1), own=[], plug=[], drawn=100)
    if 'two routines' not in (m.why(p) or ''):
        bad.append('startauto: a picture out of two routines\' bytes is taken')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('\n'.join(b) or 'startauto: OK')
    raise SystemExit(bool(b))
