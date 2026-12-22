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
- a plain filled box in two colours: too little art to know a figure by.
by_type (the notes say two types share art, each in its own colour): only what one track shows is a fault.
A view counts from HOLD frames in a row: between two port writes a sprite may have its new pattern and its old colour.
"""
MOVE = 12            # pixels a figure may move between two frames and still be the same one
LOST = 8             # frames a figure may be gone (a flicker, a hidden frame) before its track ends
HOLD = 2             # frames in a row a view must be shown to count
LIKE = 0.5           # share of the pixels of two poses together that both have, for poses of one figure
MAIN = 0.1           # share of a figure's pixels a colour needs to be one of its main colours
PAINTED = 0.5        # share of both poses in colours they have in common, black aside, for one painted figure that turns
FEW = 3              # main colours at most for the pose test: a many-coloured figure shows others as it turns
LEAST = 16           # pixels a figure needs (bullets and dots are not judged)
KEEP = 4             # faults or notes of one kind listed


def tiles(box):
    """box: {sprite number: (x, y)}. Sprites whose 16 x 16 boxes tile (side by side or corner to corner, 16 pixels apart) build
    one figure; others are figures of their own. -> [set of sprite numbers]"""
    up = {n: n for n in box}

    def top(n):
        while up[n] != n:
            n = up[n]
        return n
    ns = sorted(box)
    for i, a in enumerate(ns):
        for b in ns[i + 1:]:
            dx, dy = abs(box[a][0] - box[b][0]), abs(box[a][1] - box[b][1])
            if dx in (0, 16) and dy in (0, 16) and (dx, dy) != (0, 0):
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
        s = split(pixels) if split else None
        body = {p: pixels[p] for p in s[0]} if s else pixels
        self.line = frozenset(s[2]) if s else frozenset()       # the outline's colours, and the picture inside it
        self.inner = art(body) if s and body else None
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
        same = lambda w: sum(w.count[c] for c in self.colours & v.colours if any(c)) >= PAINTED * sum(w.count.values())     # noqa: E731
        return bool(self.main - v.colours and v.main - self.colours) and not (same(self) and same(v))


class _Track(object):
    def __init__(self, f, at, size, view):
        self.at, self.size, self.last = at, size, f
        self.view, self.since = view, f
        self.seen = []                       # [[first frame, last frame, first place, View, {places}]] of the views that held


def _hx(cs):
    return '/'.join(sorted('#%02X%02X%02X' % tuple(c) for c in cs)[:3])


class FigureLog(object):
    """split(pixels) -> (body pixels, outline pixels, ...) or None (no outline): the outline is not the figure's colour."""
    def __init__(self, split=None):
        self.split, self.views, self.tracks, self.live, self.frames, self.unclear = split, {}, [], [], 0, 0
        self._last, self._figs = None, []

    def add(self, f, sprites):
        """sprites: [(number, x, y, image key, image)] shown at frame f, image {(0-15, 0-15): (r, g, b)}; equal keys are equal
        images."""
        self.frames += 1
        state = [s[:4] for s in sprites]
        if state != self._last:
            self._last, self._figs = state, self._group(sprites)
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
            if f - t.since + 1 >= HOLD:
                if t.seen and t.seen[-1][3] is t.view:
                    t.seen[-1][1] = f
                    t.seen[-1][4].add(t.at)
                else:
                    t.seen.append([t.since, f, t.at, t.view, {t.at}])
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

    def verdict(self, by_type=False):
        """-> ([fault text], [note text])."""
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
                if hit[1][3].plain:
                    notes.append('a plain box in two colours (%s): too little art to say it is one figure' % self._two(*hit))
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
        pairs_told = set()
        for a, cols in by_art.items():
            if len(cols) < 2 or a in told or frozenset(cols) in pairs_told:
                continue
            pairs_told.add(frozenset(cols))              # the next pose of the same figures says nothing new
            sets = list(cols.values())
            pairs = [(x, y) for i, xs in enumerate(sets) for ys in sets[i + 1:] for x in xs for y in ys]
            both = [(x, y) for x, y in pairs if x[1][0] <= y[1][1] and y[1][0] <= x[1][1]]
            x, y = (both or pairs)[0]
            if len(set().union(*[z[1][4] for xs in sets for z in xs])) == 1:
                notes.append(self._flash(x[1], y[1]))
            elif both or by_type or x[1][3].plain:
                notes.append('two figures with one shape, each in its own colour%s: %s: right for two figure types (say so: `- Figure '
                             'colours: by type: <evidence>`), wrong for one type' % (' at the same time' if both else '',
                                                                                    self._two(x[1], y[1])))
            else:
                faults.append('one figure in two colours at different times: %s' % self._two(x[1], y[1]))
        return faults[:KEEP], notes[:KEEP]

    def outlines(self):
        """The outline's colour over the run (one fixed colour): the same figure, by the art inside its outline, shown with
        another outline colour at another moment or place. -> [fault text]"""
        seen, out = {}, []
        for t in self.figures():
            for f, _, at, v, _ in t.seen:
                if v.inner is None or v.line & v.colours:      # a rim in the figure's own colour: its colours are verdict()'s
                    continue
                was = seen.setdefault(v.inner, (v.line, f, at))
                if was[0] != v.line and v.inner not in out:
                    out.append(v.inner)
                    seen[v.inner] = was + ('%s at frame %d %s, %s at frame %d %s' % (_hx(was[0]), was[1], was[2], _hx(v.line), f, at),)
        return ['one figure with its outline in two colours: %s' % seen[k][3] for k in out[:KEEP]]

    @classmethod
    def _flash(cls, a, b):
        return ('a figure that stands still changes colour: %s: the game\'s own flash (say so: `- Figure colours: game: <evidence>`), or '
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
