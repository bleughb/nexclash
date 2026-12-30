"""The figure log: the colours each sprite figure is shown in over a whole run, frame by frame, and whether one figure
changes colour (owner, 2026-12-22: a figure keeps one colour as it moves). Shared plumbing, no game in it.

A few pictures of a run miss it: a walker is in another pose, and maybe over another cell, in each of them. The log sees every
frame. What a figure is cannot be read from the hardware (a sprite slot is used by one figure after another, a pattern slot is
uploaded anew each frame), so two kinds of evidence are kept apart from it:
- its art: the picture with the colours taken off (which pixels share a colour; mirror images the same);
- its track: the figure followed from frame to frame by place (MOVE pixels at most, the same size, no second figure it could
  be). A track is one figure on screen; where it is unclear which figure goes on, the track ends.

FigureLog.add(frame, sprites) takes the shown sprites of a frame; .verdict(by_type) -> (faults, notes).
A fault, one figure in two colours:
- one art in two colours in one track; or in two tracks that are never on screen together (the same figure met again);
- in one track, poses that look alike (LIKE of their pixels) going from one colour to another and back, or through three; a
  painted figure that keeps PAINTED of itself in the same colours has turned.
A note, not a fault (the evidence allows an honest build):
- one art in two colours on screen together, no track changing: two figure types that share their art, each in its own;
- one art in two colours, changing only while the figure stands still: the game's own flash, or its cell repainted;
- one change, one way, in a track: a pose in another colour, or another figure (an explosion) in its place;
- a plain filled box in two colours: too little art to know a figure by;
- one art of which PAINTED keeps its colours: a painted figure seen from the other side, or one part in the cell's colour.
by_type (the notes say two types share art, each in its own colour): only what one track shows is a fault.
A view counts from HOLD frames in a row, or with the same colours the time before and the time after it (a figure whose pattern
is new every frame, or that is drawn every other frame): between two port writes a sprite may have its new pattern and its old
colour. .untold() gives the figures no view counted of.
"""
MOVE = 16            # pixels a figure may move between two frames and still be the same one (a step of two cells)
LASTS = 8            # frames a figure must last before "never read" is said of it
LOST = 8             # frames a figure may be gone (a flicker, a hidden frame) before its track ends
HOLD = 2             # frames in a row a view must be shown to count
LIKE = 0.5           # share of the pixels of two poses together that both have, for poses of one figure
MAIN = 0.1           # share of a figure's pixels a colour needs to be one of its main colours
PAINTED = 0.5        # share of both poses in colours they have in common, black aside, for one painted figure that turns
FEW = 3              # main colours at most for the pose test: a many-coloured figure shows others as it turns
LEAST = 16           # pixels a figure needs (bullets and dots are not judged)
KEEP = 4             # faults or notes of one kind listed


def tiles(box):
    """box: {sprite number: (x, y) or (x, y, width, height)} (16 x 16 when not given). Sprites whose boxes tile (side by side or corner to corner) build
    one figure; others are figures of their own. -> [set of sprite numbers]"""
    up = {n: n for n in box}

    def top(n):
        while up[n] != n:
            n = up[n]
        return n
    ns = sorted(box)
    for i, a in enumerate(ns):
        for b in ns[i + 1:]:
            p, q = (tuple(box[a]) + (16, 16))[:4], (tuple(box[b]) + (16, 16))[:4]
            if p[:2] != q[:2] and all(p[k] == q[k] or q[k] - p[k] == p[k + 2] or p[k] - q[k] == q[k + 2] for k in (0, 1)):
                up[top(a)] = top(b)
    out = {}
    for n in ns:
        out.setdefault(top(n), set()).add(n)
    return list(out.values())


def art(pixels):
    """{(x, y): colour} -> the picture without its colours: each pixel's colour as a number in reading order; the smallest of
    the four mirror images."""
    x0, y0 = min(p[0] for p in pixels), min(p[1] for p in pixels)
    x1, y1 = max(p[0] for p in pixels), max(p[1] for p in pixels)
    keys = []
    for fx in (False, True):
        for fy in (False, True):
            rows = sorted(((y1 - y if fy else y - y0), (x1 - x if fx else x - x0), c) for (x, y), c in pixels.items())
            num = {}
            keys.append(tuple((y, x, num.setdefault(c, len(num))) for y, x, c in rows))
    return min(keys)


def _alike(a, b):
    """The share of two pixel sets both have, moved to one bottom left, bottom right, or top left corner: the best."""
    best = 0.0
    for right, bottom in ((0, 1), (1, 1), (0, 0)):
        sets = []
        for s in (a, b):
            cx = (max if right else min)(p[0] for p in s)
            cy = (max if bottom else min)(p[1] for p in s)
            sets.append({(x - cx, y - cy) for x, y in s})
        best = max(best, len(sets[0] & sets[1]) / float(len(sets[0] | sets[1])))
    return best


class View(object):
    """What a figure looks like: .art; .colours (the body's, the outline left out); .main (its main colours); .shape."""
    def __init__(self, pixels, split=None):
        from nexclash import figsplit
        s = split(pixels) if split else None
        body = {p: pixels[p] for p in s[0]} if s else pixels
        self.line = frozenset(s[2]) if s else frozenset()       # the outline's colours, and the picture inside it
        self.inner = art(body) if s and body else None
        self.several = len(self.line) > 1 and figsplit.apart(pixels, s[1])           # figures that only their sprites' boxes join
        n = {}
        for c in body.values():
            n[c] = n.get(c, 0) + 1
        self.shape, self.art = frozenset(pixels), art(pixels)
        self.colours = frozenset(n)
        self.main = frozenset(c for c in n if n[c] >= MAIN * len(body))
        self.count = n
        self.plain = len(set(pixels.values())) == 1 and len(pixels) == (max(p[0] for p in pixels) - min(p[0] for p in pixels) + 1) * (
            max(p[1] for p in pixels) - min(p[1] for p in pixels) + 1)

    def other(self, v):
        """Each of the two has a main colour the other does not show at all, and is not one painted figure seen from another side: a
        blue suit with a face, then with a pack. Black lines, or a face on clothes that change, do not make it one."""
        return bool(self.main - v.colours and v.main - self.colours) and not self.painted(v)

    def painted(self, v):
        """PAINTED of both is in colours they share, black aside."""
        return all(sum(w.count[c] for c in self.colours & v.colours if any(c)) >= PAINTED * sum(w.count.values()) for w in (self, v))


class _Track(object):
    def __init__(self, f, at, size, view):
        self.at, self.size, self.last, self.first = at, size, f, f
        self.view, self.since = view, f
        self.was = []                        # the last two times it was shown: (frame, place, View)
        self.arts, self.over = {view.art}, set()     # over: the inks (0-7, 0x40 bright) of the cells it crossed
        self.shown, self.read = 0, set()             # how many frames it was shown, the frames a view counted
        self.seen = []                       # [[first frame, last frame, first place, View, {places}]] of the views that held

    def count(self, first, last, at, view):
        """The view counts: it goes on, or is a new one."""
        self.read.update((first, last))
        if self.seen and self.seen[-1][3] is view:
            self.seen[-1][1] = max(last, self.seen[-1][1])
            self.seen[-1][4].add(at)
        else:
            self.seen.append([first, last, at, view, {at}])


def _hx(cs):
    return '/'.join(sorted('#%02X%02X%02X' % tuple(c) for c in cs)[:3])


class FigureLog(object):
    """split(pixels) -> (body pixels, outline pixels, ...) or None (no outline): the outline is not the figure's colour."""
    def __init__(self, split=None):
        self.split, self.views, self.tracks, self.live, self.frames, self.unclear = split, {}, [], [], 0, 0
        self._last, self._figs = None, []
        self.met = None                                          # (frame, place) where the boxes of two figures first overlap

    def add(self, f, sprites, attrs=None):
        """attrs: the 768 attribute bytes of the build's own screen then, or None. sprites: [(number, x, y, image key, image)] shown at frame f, image {(0-15, 0-15): (r, g, b)}; equal keys are equal
        images."""
        self.frames += 1
        state = [s[:4] for s in sprites]
        if state != self._last:
            self._last, self._figs = state, self._group(sprites)
            for i, g in enumerate(self._figs if self.met is None else ()):
                for h in self._figs[i + 1:]:
                    if all(g[0][k] < h[0][k] + h[1][k] + 16 and h[0][k] < g[0][k] + g[1][k] + 16 for k in (0, 1)):
                        self.met = (f, g[0])
        figs, free = self._figs, [t for t in self.live if f - t.last <= LOST]
        near = lambda t, g: t.size == g[1] and abs(t.at[0] - g[0][0]) <= MOVE and abs(t.at[1] - g[0][1]) <= MOVE
        now = []
        for g in figs:
            cand = [t for t in free if near(t, g)]
            stay = [t for t in cand if t.at == g[0] and t.view is g[2]]
            if len(stay) == 1:
                cand = stay
            t = cand[0] if len(cand) == 1 else None
            rivals = [h for h in figs if t is not None and h is not g and near(t, h)] if t is not None and cand is not stay else []
            if t is None or rivals:                          # a new figure, or it is unclear which one it is
                self.unclear += bool(cand)
                t = _Track(f, g[0], g[1], g[2])
                self.tracks.append(t)
            elif t.view is not g[2] or f - t.last > 1:
                t.view, t.since = g[2], f
            t.at, t.last = g[0], f
            t.arts.add(t.view.art)
            t.shown += 1
            if attrs is not None:
                t.over.update(attrs[cy * 32 + cx] & 0x47 for cy in range(max(0, t.at[1] >> 3), min(23, t.at[1] + t.size[1] + 15 >> 3) + 1)
                              for cx in range(max(0, t.at[0] >> 3), min(31, t.at[0] + t.size[0] + 15 >> 3) + 1))
            if f - t.since + 1 >= HOLD:
                t.count(t.since, f, t.at, t.view)
            elif len(t.was) == 2 and t.was[0][2].colours == t.was[1][2].colours == t.view.colours and t.was[0][2].line == t.was[1][2].line == t.view.line:
                t.count(t.was[1][0], *t.was[1])
            t.was = t.was[-1:] + [(f, t.at, t.view)]
            now.append(t)
        self.live = now + [t for t in free if t not in now]

    def _group(self, sprites):
        by = {s[0]: s for s in sprites}
        out = []
        for ns in tiles({n: s[1:3] for n, s in by.items()}):
            x0, y0 = min(by[n][1] for n in ns), min(by[n][2] for n in ns)
            key = tuple((by[n][1] - x0, by[n][2] - y0, by[n][3]) for n in sorted(ns))
            if key not in self.views:
                px = {}
                for n in sorted(ns):
                    px.update({(by[n][1] - x0 + i, by[n][2] - y0 + j): c for (i, j), c in by[n][4].items()})
                self.views[key] = View(px, self.split) if len(px) >= LEAST else None
            if self.views[key] is not None:
                out.append(((x0, y0), (max(p[0] for p in key), max(p[1] for p in key)), self.views[key]))
        return out

    def figures(self):
        """The tracks a view held in."""
        return [t for t in self.tracks if t.seen]

    def kin(self):
        """{art: one art that stands for its figure}: the poses of one track are one figure."""
        up = {}

        def top(a):
            while up.setdefault(a, a) != a:
                a = up[a]
            return a
        for t in self.tracks:
            arts = list(t.arts)
            for a in arts:
                up[top(a)] = top(arts[0])
        return {a: top(a) for a in list(up)}

    def untold(self):
        """The tracks shown LASTS frames or more in which a view counted in under half of them, their art not read in another track.
        -> [track]"""
        few = lambda t: 2 * len(t.read) < t.shown                # noqa: E731
        told = {s[3].art for t in self.figures() if not few(t) for s in t.seen}
        return [t for t in self.tracks if few(t) and t.shown >= LASTS and not t.arts & told]

    def one_cell(self, rgb):
        """Figures (LASTS frames or more) that crossed cells of one ink only, in every track, and have that colour: read from the
        cell, it would look the same. rgb(ink with its bright bit) -> [colours like it]. -> [track], the first of each figure."""
        kin, of = self.kin(), {}
        for t in self.figures():
            of.setdefault(kin[t.seen[0][3].art], []).append(t)
        out = []
        for ts in of.values():
            over, main = set().union(*[t.over for t in ts]), set().union(*[s[3].main for t in ts for s in t.seen])
            if len(over) == 1 and sum(t.shown for t in ts) >= LASTS and any(rgb(min(over), c) for c in main):
                out.append(ts[0])
        return out

    def _both_shown(self, t, was, now):
        """Did another figure of this shape have the new colours while the old ones were shown here, and another the old ones while the
        new ones were? Then the follower went from one to the other (the cars of a turning wheel), and none changed its colour."""
        def elsewhere(s, colours):
            return any(u is not t and v[3].art == s[3].art and v[3].colours == colours and v[0] <= s[1] and s[0] <= v[1]
                       for u in self.figures() for v in u.seen)
        return elsewhere(was, now[3].colours) and elsewhere(now, was[3].colours)

    def verdict(self, by_type=False):
        """-> ([fault text], [note text]), KEEP of each at most; .changed: how many figures a fault was found in."""
        faults, notes, by_art, told = [], [], {}, set()
        for t in self.figures():
            own, path, hit, still = {}, [], None, None
            moving = any(a[3].colours != b[3].colours and b[2] not in a[4] for a, b in zip(t.seen, t.seen[1:]))
            for s in t.seen:
                v = s[3]
                was = own.setdefault(v.art, s)
                if was[3].colours != v.colours and v.art not in told:
                    if moving:
                        hit = hit or (was, s)
                    else:
                        still = still or (was, s)
                if len(v.main) <= FEW and not v.plain and (not path or path[-1][3].main != v.main):
                    path.append(s)
                by_art.setdefault(v.art, {}).setdefault(v.colours, []).append((t, s))
            if hit:
                told.update(own)
                if hit[0][3].painted(hit[1][3]):
                    notes.append('a painted figure with a part in two colours as it moves: %s: turned (its face, its back), or that part takes '
                                 'the colour of the cell under it: look' % self._two(*hit))
                elif hit[1][3].plain:
                    notes.append('a plain box in two colours (%s): too little art to say it is one figure' % self._two(*hit))
                elif by_type and self._both_shown(t, *hit):
                    notes.append('figures of one shape, each its own colour, that take each other\'s places (%s): both colours were shown at '
                                 'once, before and after: no figure changed' % self._two(*hit))
                else:
                    faults.append('one figure in two colours as it moves: %s' % self._two(*hit))
                continue
            if still:
                told.update(own)
                notes.append(self._flash(*still))
                continue
            steps = [(a, b) for a, b in zip(path, path[1:]) if a[3].other(b[3]) and _alike(a[3].shape, b[3].shape) >= LIKE]
            if not steps or any(s[3].art in told for ab in steps for s in ab):
                continue
            ends = {steps[0][0][3].main} | {b[3].main for _, b in steps}
            told.update(s[3].art for ab in steps for s in ab)
            if len(steps) > 1:
                faults.append('one figure changes colour with its pose or place, %d times, %d colours: %s'
                              % (len(steps), len(ends), self._two(*steps[0])))
            else:
                notes.append('a figure changes colour once: %s: a pose in another colour (a fault: look at the pictures), or another '
                             'figure in its place' % self._two(*steps[0]))
        pairs_told, todo = set(), []
        for a, cols in by_art.items():
            if len(cols) < 2 or a in told:
                continue
            sets = list(cols.values())
            pairs = [(x, y) for i, xs in enumerate(sets) for ys in sets[i + 1:] for x in xs for y in ys]
            both = [(x, y) for x, y in pairs if x[0] is not y[0] and x[0].first <= y[0].last and y[0].first <= x[0].last]   # two figures at once
            todo.append((not both, cols, sets, pairs, both))
        for _, cols, sets, pairs, both in sorted(todo, key=lambda t: t[0]):
            key = frozenset(frozenset(c) - frozenset.intersection(*cols) for c in cols)      # (eyes in one colour, or a third figure beside, are in all)
            if any(key <= k for k in pairs_told):
                continue
            pairs_told.add(key)                          # the next pose of the same figures says nothing new
            x, y = (both or pairs)[0]
            # a flash on the spot: every showing in the rarer colours has the usual one in its place just before or after (another
            # figure met there cuts the track in two)
            most = max(sets, key=lambda xs: sum(z[1][1] - z[1][0] + 1 for z in xs))
            spot = lambda z: next((u for u in most if z[1][4] & u[1][4] and z[1][0] - u[1][1] <= LOST and u[1][0] - z[1][1] <= LOST), None)      # noqa: E731
            rare = [(spot(z), z) for xs in sets if xs is not most for z in xs]
            if len(set().union(*[z[1][4] for xs in sets for z in xs])) == 1:
                notes.append(self._flash(x[1], y[1]))
            elif all(u for u, _ in rare):
                notes.append(self._flash(rare[0][0][1], rare[0][1][1]))
            elif both or by_type or x[1][3].plain:
                notes.append('two figures with one shape, each in its own colour%s: %s: right for two figure types (say so: `- Figure '
                             'colours: by type: <evidence>`), wrong for one type' % (' at the same time' if both else '',
                                                                                    self._two(x[1], y[1])))
            else:
                faults.append('one figure in two colours at different times: %s' % self._two(x[1], y[1]))
        self.changed = len(faults)
        return faults[:KEEP], notes[:KEEP]

    def outlines(self):
        """The outline's colour over the run (one fixed colour): the same figure, by the art inside its outline, shown with
        another outline colour at another moment or place. -> [fault text]"""
        seen, out = {}, []
        for t in self.figures():
            for f, _, at, v, _ in t.seen:
                if v.inner is None or v.several or v.line & v.colours:      # a rim in the figure's own colour: its colours are verdict()'s
                    continue
                was = seen.setdefault(v.inner, (v.line, f, at))
                if was[0] != v.line and v.inner not in out:
                    out.append(v.inner)
                    seen[v.inner] = was + ('%s at frame %d %s, %s at frame %d %s' % (_hx(was[0]), was[1], was[2], _hx(v.line), f, at),)
        return ['one figure with its outline in two colours: %s' % seen[k][3] for k in out[:KEEP]]

    @classmethod
    def _flash(cls, a, b):
        return ('a figure that stands still changes colour: %s: the game\'s own flash (say so: `- Figure colours: game: <figure>: <evidence>`), or '
                'the cell under it was repainted' % cls._two(a, b))

    @staticmethod
    def _two(a, b):
        gone, came = a[3].colours - b[3].colours, b[3].colours - a[3].colours
        return '%s at frame %d %s, %s at frame %d %s' % (_hx(gone or a[3].colours), a[0], a[2], _hx(came or b[3].colours), b[0], b[2])


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    Y, C, G, K, W = (205, 205, 0), (0, 205, 205), (0, 205, 0), (0, 0, 0), (205, 205, 205)
    top = ['..XXXXXX..'] * 4 + ['XXXXXXXXXX'] * 8
    apart, near = top + ['XXX....XXX'] * 4, top + ['..XXXXXX..'] * 4
    dots = ['XX..XX..XX', '..XX..XX..'] * 8                          # nothing like the walker
    img = lambda rows, col: {(x, y): col for y, r in enumerate(rows) for x, c in enumerate(r) if c != '.'}

    def run(frames):
        """frames: a list of [(sprite number, x, y, rows, colour)]"""
        log = FigureLog()
        for f, figs in enumerate(frames):
            log.add(f, [(n, x, y, (tuple(r), c), img(r, c)) for n, x, y, r, c in figs])
        return log
    v = lambda frames, **k: tuple(len(t) for t in run(frames).verdict(**k))
    pose = lambda f: (apart, near)[f // 4 % 2]
    # a walker of one colour, its slot changed on the way; the same with the colour of the cell under it; and with a colour
    # that goes with the pose, so that no pose is ever seen in two colours
    want(v([[(f // 30, f, 50, pose(f), Y)] for f in range(80)]) == (0, 0), 'a walker in one colour: a fault or a note')
    want(v([[(0, f, 50, pose(f), (Y, C)[f // 16 % 2])] for f in range(80)])[0] == 1, 'the colour of the cell under a walker passed')
    want(v([[(0, f, 50, pose(f), (Y, C)[f // 4 % 2])] for f in range(80)])[0] == 1, 'another colour for each pose passed')
    three = [apart, near, top + ['XXXXXXXXXX'] * 4]
    want(v([[(0, f, 50, three[f // 10], (Y, C, G)[f // 10])] for f in range(30)])[0] == 1, 'three poses in three colours passed')
    # one slot, two figures one after the other, far apart; an enemy (yellow) that ends as an explosion (cyan), twice
    want(v([[(0, 20 if f < 20 else 180, 50, apart if f < 20 else dots, Y if f < 20 else C)] for f in range(40)]) == (0, 0),
         'a slot used again by another figure: a fault or a note')
    want(v([[(0, 60, 50, apart if f % 40 < 20 else dots, Y if f % 40 < 20 else C)] for f in range(80)]) == (0, 0),
         'an explosion where a figure was: a fault or a note')
    # one art, two enemies in their own colours together: a note; never together: a fault, or a note when the notes say so
    want(v([[(0, f, 50, pose(f), Y), (1, 200 - f, 50, pose(f), C)] for f in range(60)]) == (0, 1), 'two types of one art: %r'
         % (run([[(0, f, 50, pose(f), Y), (1, 200 - f, 50, pose(f), C)] for f in range(60)]).verdict(),))
    rooms = [[(0, 20 + f % 40, 50, apart, Y if f < 40 else C)] if f % 40 < 30 else [] for f in range(80)]
    want(v(rooms)[0] == 1 and v(rooms, by_type=True) == (0, 1), 'one figure, a colour per room: %r' % (run(rooms).verdict(),))
    want(v([[(0, f, 50, pose(f), (Y, C)[f // 16 % 2])] for f in range(80)], by_type=True)[0] == 1, 'by type hid a change in one track')
    # the cars of a wheel: one shape, a colour each, a step so large that each lands nearest to where the next one was
    cars = lambda f: [(n, 20 + (26 * n + 18 * (f // 10)) % 208, 50, apart, (Y, C, G, W)[n % 4]) for n in range(8)]
    wheel = [cars(f) for f in range(60)]
    want(v(wheel)[0] and v(wheel, by_type=True)[0] == 0, 'the cars of a wheel: %r' % (run(wheel).verdict(by_type=True),))
    alone = [[(0, f, 50, pose(f), Y if f < 40 else C), (1, 220 - f, 90, pose(f), C)] for f in range(80)]
    want(v(alone, by_type=True)[0] == 1, 'one that takes the colour another figure has: by type hid it')
    # two figures of one art that cross: no track goes from one to the other
    cross = [[(0, 40 + f, 50, apart, Y), (1, 100 - f, 50, apart, C)] for f in range(60)]
    want(v(cross) == (0, 1), 'two figures that cross: %r' % (run(cross).verdict(),))
    # a figure that flashes where it stands: a note
    want(v([[(0, 50, 50, apart, (Y, W)[f // 4 % 2])] for f in range(80)]) == (0, 1)
         and v([[(0, 50 + max(0, f - 60), 50, apart, (Y, W)[f // 4 % 2 if f < 60 else 0])] for f in range(99)]) == (0, 1),
         'a flash in place: not a note')
    # one frame with the new pattern and the old colour is no view; a pose with one more small colour is no change
    want(v([[(0, 50, 50, pose(f), C if f % 4 == 0 else Y)] for f in range(40)]) == (0, 0), 'a half-written sprite counted')
    face = {**img(near, W), (4, 2): K, (5, 2): K}
    log = FigureLog()
    for f in range(40):
        log.add(f, [(0, f, 50, f // 4 % 2, face if f // 4 % 2 else img(apart, W))])
    want(log.verdict() == ([], []), 'a pose that shows one more colour: %r' % (log.verdict(),))
    # a painted figure that turns, its suit blue from both sides: no change; a face or black lines kept while the clothes change are
    def part(rows, col, top_, low):
        return {p: top_ if p[1] < low else col for p in img(rows, col)}
    B, S = (0, 0, 205), (205, 0, 205)
    turns = []
    for a_, b_ in (((B, S, 5), (B, G, 5)), ((Y, W, 4), (C, W, 4)), ((Y, K, 8), (C, K, 8))):
        log = FigureLog()
        for f in range(80):
            log.add(f, [(0, f, 50, f // 16 % 2, part(near, *b_) if f // 16 % 2 else part(apart, *a_))])
        turns.append(len(log.verdict()[0]))
    want(turns == [0, 1, 1], 'a painted figure that turns, clothes that change under one face, and between black lines: faults %r' % turns)
    # a pattern new every frame (drawn shifted), a figure drawn every other frame, a step of two cells: seen, whatever the colour
    # does; a colour that changes at every frame is never read twice: said, not passed
    cell = lambda x: (Y, C)[x // 32 % 2]                         # noqa: E731
    fast = lambda col: [[(0, 8 + f & ~7, 50, ['.' * (f & 7) + r for r in apart], col(8 + f))] for f in range(150)]      # noqa: E731
    want(v(fast(cell))[0] == 1 and v(fast(lambda x: Y)) == (0, 0), 'a walker drawn anew every frame: %r' % (run(fast(cell)).verdict(),))
    want(v([[(0, f, 50, apart, cell(f))] if f % 2 else [] for f in range(150)])[0] == 1, 'a figure drawn every other frame, in its cell\'s colour')
    want(v([[(0, 16 * (f // 4), 50, pose(f), (Y, C)[f // 4 % 2])] for f in range(56)])[0] == 1, 'poses in two colours, 16 pixels a step')
    flicker, still_ = (run([[(0, f, 50, apart, c[f % 2])] for f in range(60)]) for c in ((Y, C), (Y, Y)))
    want(len(flicker.untold()) == 1 and not still_.untold() and not flicker.figures(), 'a colour that changes every frame: not said')
    # a figure in one colour that only crossed cells of that ink: said; over cells of two inks, or in another colour: not
    same = lambda ink, c: (Y if ink == 6 else C) == c             # noqa: E731
    got = []
    for cells_, col in ((bytes([6] * 768), Y), (bytes([6] * 700 + [5] * 68), Y), (bytes(([6] * 16 + [5] * 16) * 24), Y), (bytes([6] * 768), C)):
        log = FigureLog()
        for f in range(150):
            log.add(f, [(0, f, 50, f // 4 % 2, img(pose(f), col))], cells_)
        got.append(len(log.one_cell(same)))
    want(got == [1, 1, 0, 0], 'a figure that crossed cells of one ink: %r' % got)
    log = run([[(0, f, 50, pose(f), Y), (1, f, 150, dots, C)] for f in range(40)])
    kin_ = log.kin()
    want(kin_[art(img(apart, Y))] == kin_[art(img(near, Y))] != kin_[art(img(dots, C))] and log.met is None, 'the poses of one figure')
    # a painted figure whose face is hair from behind, same shape: a note; the clothes in two colours under one face: a fault
    log2 = [FigureLog(), FigureLog()]
    for f in range(80):
        for log, low, cols in zip(log2, (4, 4), (((B, S), (B, K)), ((Y, S), (C, S)))):
            col, top_ = cols[f // 16 % 2]
            log.add(f, [(0, f, 50, f // 16 % 2, part(apart, col, top_, low))])
    want([tuple(len(t) for t in log.verdict()) for log in log2] == [(0, 1), (1, 0)], 'a face that is hair from behind: %r' % [log.verdict() for log in log2])
    # a figure that flashes where it stands, its track cut there; the same colour also shown on its way: a fault
    got = []
    for way in (0, 1):
        log = FigureLog()
        for f in range(120):
            red = 80 <= f < 84 or way and 20 <= f < 24
            cut = 78 <= f < 90                                       # a second figure in its place: which is which is unclear
            log.add(f, [(0, min(f, 60) + 20, 50, (0, red), img(apart, C if red else Y))] + ([(1, 86, 56, (1, 0), img(dots, K))] if cut else []))
        got.append((len(log.verdict()[0]), any('stands still' in t for t in log.verdict()[1]), len([t for t in log.tracks if 80 in range(t.first, t.last + 1)]) > 1))
    want([g[:2] for g in got] == [(0, True), (1, False)] and got[0][2], 'a flash on the spot, its track cut: %r' % got)
    # two ghosts in their own colours seen together in one pose; another pose never at once, there with eyes: still two types
    eyed = lambda c: {**img(near, c), (4, 2): K, (5, 2): K}       # noqa: E731
    ghosts = FigureLog()
    for f in range(120):
        ghosts.add(f, [(n_, 20 + 100 * n_, 20 + f, (n_, 0), img(apart, c)) for n_, c in enumerate((Y, C))] if f < 40 else
                   [(0, (20, 150)[f // 70], 20 + f % 70, (f // 70, 1), eyed((Y, C)[f // 70]))] if not 65 < f < 75 else [])
    want(tuple(len(t) for t in ghosts.verdict()) == (0, 1), 'two types of figure, one pose never seen together: %r' % (ghosts.verdict(),))
    # one change of one art-alike pose, one way: a note
    want(v([[(0, 50, 50, apart if f < 20 else near, Y if f < 20 else C)] for f in range(40)]) == (0, 1), 'one change: not a note')
    want(art(img(apart, Y)) == art({(30 - x, y): C for x, y in img(apart, Y)}) != art(img(near, Y)), 'art: mirror or colour counted')
    want(v([[(0, f, 50, ['X' * 8] * 8, (Y, C)[f // 16 % 2])] for f in range(80)]) == (0, 1), 'a plain box: not a note')
    # the outline: one colour over the run, whatever the figure's own colours do
    from nexclash import figsplit

    def ringed(f, line, body):
        pts = img(apart, body)
        pts.update({p: line for p in figsplit._near(pts, figsplit.N4) if p not in pts})
        return [(0, 30 + f, 50, (line, body), pts)]

    def cut(pixels):
        s = figsplit.split(pixels)
        return (s.body, s.line, s.colours) if s.kind == 'outline' else None
    lined = lambda c: {**{p: K for p in img(apart, K)}, **{(x, y): c for x in range(3, 7) for y in range(2, 9)}}     # noqa: E731
    rim = FigureLog(cut)                                        # two types of one art, a rim in each one's own colour round a black line
    for f in range(60):
        c = (Y, C)[f // 30]
        pts = lined(c)
        pts.update({p: c for p in figsplit._near(pts, figsplit.N4) if p not in pts})
        rim.add(f, [(0, 30 + f, 50, c, pts)])
    want(not rim.outlines() and any(v.line for v in rim.views.values()), 'a rim in the figure\'s own colour judged as an outline: %r' % rim.outlines())
    logs = [FigureLog(cut) for _ in range(3)]
    for f in range(80):
        for log, line, body in zip(logs, (K, (K, W)[f // 16 % 2], K), (Y, Y, (Y, C)[f // 16 % 2])):
            log.add(f, ringed(f, line, body))
    want([len(log.outlines()) for log in logs] == [0, 1, 0], 'the outline colour over the run: %r' % [log.outlines() for log in logs])
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('figlog selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
