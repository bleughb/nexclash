"""A sprite figure split into its body and its outline, from its picture (shared plumbing, no game in it).

The outline rule (owner, 2026-12-22): 1 pixel, only above, below, left or right of a figure pixel, one fixed colour. The outline
is the ring reached from OUTSIDE the figure, not every pixel in its colour: a graphic's own lines are often black, as the outline
is. So a pixel's depth counts (steps from outside, 4 neighbours: 1 = the edge), and the ring's thickness is how deep its colour
goes all round, not at one place.

split(pixels, ink) -> Split. ink: the pixels the original's figure itself has there (its lines), when known: never outline.
Split.kind:
- 'outline': .line (its pixels), .colours, .body, .depth (thickness), .diagonal / .thick (pixels that break the rule);
- 'none': the edge is in the body's own colour (no outline, or one nobody can see);
- 'small': under CORE pixels inside: too thin to tell;
- 'unsure': .why says what stands against each other.
"""
CORE = 9             # pixels 2 or more deep a figure needs to be judged
EDGE = 0.5           # least share of the edge the outline's colours cover (the rest: a figure cut by its box or by another figure)
PART = 0.1           # least share of the edge a second colour needs
RUN = 3.0            # least mean length of a colour's stretches along the edge: a dither or a stripe is no outline
ONE = 0.5            # the outline's colour on at most this share of the next pixels in: it ends there
FULL = 0.75          # ... on at least this share: it goes on there
ODD = 0.2            # share of the places a diagonal outline would fill (or of the ring, for a second pixel) before it is a fault
KNOWN = 0.8          # share of the inside pixels in the edge's colour the original's lines must explain, else they are of another pose
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
ND = ((1, 1), (-1, 1), (1, -1), (-1, -1))


def _near(pts, steps):
    return {(x + dx, y + dy) for x, y in pts for dx, dy in steps}


def depth(part):
    """{(x, y): steps from outside the part, 4 neighbours (1 = its edge)}."""
    now = {p for p in part if any((p[0] + dx, p[1] + dy) not in part for dx, dy in N4)}
    d, k = {}, 0
    while now:
        k += 1
        d.update(dict.fromkeys(now, k))
        now = {q for q in _near(now, N4) if q in part and q not in d}
    return d


def _stretches(pts):
    """The mean size of the 8-connected groups of a set of pixels."""
    left, n = set(pts), 0
    while left:
        n += 1
        todo = [left.pop()]
        while todo:
            q = _near([todo.pop()], N4 + ND) & left
            left -= q
            todo += q
    return len(pts) / float(n) if n else 0.0


PIECE_GAP = 4                # empty dots between two pieces that need not be one figure


def apart(part, line):
    """A part ({(x, y): colour}) is several pieces, every two of them more than PIECE_GAP dots apart, and none has an outline (dots of `line` at an
    edge) in two colours: a helicopter and its shots whose sprites' boxes touch (rampage)"""
    left, pieces = set(part), []
    while left:
        todo, one = [left.pop()], set()
        while todo:
            x, y = todo.pop()
            one.add((x, y))
            for q in [(x + i, y + j) for i in range(-PIECE_GAP - 1, PIECE_GAP + 2) for j in range(-PIECE_GAP - 1, PIECE_GAP + 2)]:
                if q in left:
                    left.discard(q)
                    todo.append(q)
        pieces.append(one)
    rim = {p for p in line if any(q not in part for q in _near([p], N4))}
    return len(pieces) > 1 and all(len({part[p] for p in one & rim}) < 2 for one in pieces)


class Split(object):
    def __init__(self, kind, pixels, why=''):
        self.kind, self.why, self.body, self.line = kind, why, set(pixels), set()
        self.colours, self.depth, self.diagonal, self.thick = frozenset(), 0, set(), set()


def split(pixels, ink=None):
    """pixels: {(x, y): colour} of one figure. ink: see above, or None. -> Split"""
    d = depth(pixels)
    level = {}
    for p, k in d.items():
        level.setdefault(k, set()).add(p)
    if len(pixels) - len(level.get(1, ())) < CORE:
        return Split('small', pixels, 'too thin to tell an outline')
    own = set(ink or ())
    edge = level[1]
    by = {}
    for p in sorted(edge):
        if p not in own:
            by.setdefault(pixels[p], set()).add(p)
    if not by:
        return Split('none', pixels)
    inside = [p for p in pixels if d[p] > 2 and pixels[p] == max(by, key=lambda c: len(by[c]))]
    if own and sum(p not in own for p in inside) > max(4, (1 - KNOWN) * len(inside)):    # (4: a thick outline's own inner corners)
        return split(pixels)                                        # the original's lines do not explain the figure's: another pose
    order = sorted(by, key=lambda c: -len(by[c]))                     # the most first; equal: in reading order
    goes_in = lambda c: [pixels[q] == c and q not in own for q in _near(by[c], N4) if d.get(q) == 2]
    ends = lambda c: sum(goes_in(c)) <= ONE * max(1, len(goes_in(c)))
    line = {order[0]} | {c for c in order[1:] if len(by[c]) >= PART * len(edge) and _stretches(by[c]) >= RUN and ends(c)}
    if not ends(order[0]) and len(line) > 1 and sum(len(by[c]) for c in line if c != order[0]) >= EDGE * len(edge):
        line.discard(order[0])
    if sum(len(by[c]) for c in line) < EDGE * len(edge):
        return Split('none', pixels)
    if min(_stretches(by[c]) for c in line) < RUN:
        return Split('unsure', pixels, 'the edge changes colour every few pixels')
    ring, share = {1: {p for c in line for p in by[c]}}, {}
    for k in range(2, max(level) + 1):                              # reached from outside, one step deeper at a time
        ring[k] = {q for q in _near(ring[k - 1], N4) if d.get(q) == k and pixels[q] in line and q not in own}
        share[k] = len(ring[k]) / float(len(level[k]))
    t = 1
    while share.get(t + 1, 0) >= FULL:
        t += 1
    if share.get(t + 1, 0) > ONE:
        return Split('unsure' if t == 1 else 'none', pixels, 'the edge\'s colour also goes on inside at %d %% of the places'
                     % round(share[t + 1] * 100))
    if sum(len(level[k]) for k in level if k > t) < CORE:
        return Split('none', pixels)
    s = Split('outline', pixels)
    s.line, s.depth = set().union(*(ring[k] for k in range(1, t + 1))), t
    s.line |= {q for q in ring.get(t + 1, ()) if len(_near([q], N4) & s.line) >= 2      # the outline's own inner corners
               and not any(pixels[r] in line and r not in own for r in _near([q], N4) - s.line)}
    s.body, s.colours = set(pixels) - s.line, frozenset(pixels[p] for p in s.line)
    four = _near(s.body, N4)
    corner = _near(s.body, ND) - s.body - four
    diagonal = {p for p in s.line & corner if d[p] == 1}
    thick = s.line - four - corner if t > 1 else set()                # at 1 deep: a thin stroke of the graphic in that colour
    if t == 1 and own and not any(pixels[p] in line and p not in own for p in s.body if d[p] > 2):
        two = ring.get(2, set())                                    # the original's lines are known: a second pixel at one side, that is
        far = ring[1] - _near(own | s.body - two, N4)               # one with an edge outside it that no pixel of the figure touches
        thick |= {p for p in two if _near([p], N4) & far}
    if len(diagonal) >= max(2, ODD * len(corner)):
        s.diagonal = diagonal
    if len(thick) >= max(4, ODD * len(four - s.body)):
        s.thick = thick
    if t == 2 and not own and (s.thick or s.diagonal):              # its own line round the figure would look the same
        s.kind, s.diagonal, s.thick = 'unsure', set(), set()
        s.why = "the edge's colour is 2 pixels deep: a 2-pixel outline, or one pixel round a line of the graphic"
    return s


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    W, K, Y, C, B = 'white', 'black', 'yellow', 'cyan', 'blue'

    def grow(pts, steps, n=1):
        got = set(pts)
        for _ in range(n):
            got |= _near(got, steps)
        return got - set(pts)

    def fig(body, *rings):
        out = dict(body)
        for pts, c in rings:
            out.update({p: c for p in pts if p not in body})
        return out
    man = {(x, y): W for x in range(14) for y in range(16) if not (x < 4 and y > 10) and x + y > 2}
    ok = split(fig(man, (grow(man, N4), K)))
    want(ok.kind == 'outline' and ok.depth == 1 and not ok.diagonal and not ok.thick and ok.colours == {K} and ok.body == set(man),
         'a right outline: %s %s' % (ok.kind, ok.why))
    # the graphic's own detail in the outline's colour: inside, large, and a line that meets the outline
    for name, box in (('3 x 3', (5, 5, 7, 7)), ('6 x 6', (4, 4, 9, 9)), ('a line to the edge', (8, 0, 9, 9)), ('a black boot', (4, 13, 9, 15))):
        det = {p: K if box[0] <= p[0] <= box[2] and box[1] <= p[1] <= box[3] else c for p, c in man.items()}
        s = split(fig(det, (grow(man, N4), K)))
        want(s.kind == 'outline' and not s.diagonal and not s.thick and s.depth == 1, 'own detail (%s) in the outline colour: %s %s %s'
             % (name, s.kind, len(s.diagonal), len(s.thick)))
        s = split(fig(det, (grow(man, N4 + ND), K)))
        want(s.diagonal, 'a diagonal outline hidden by own detail (%s): %s' % (name, s.kind))
        s = split(fig(det, (grow(man, N4 + ND, 3), K)))
        want(s.thick, 'a 3-pixel outline hidden by own detail (%s): %s %s' % (name, s.kind, s.why))
    # thickness from the shape: 2 pixels alone may be a line of the graphic (unsure) until the original's lines are known; 3, 4 are not
    want(split(fig(man, (grow(man, N4, 2), K))).kind == 'unsure', '2 pixels, the lines not known: not unsure')
    want(split(fig(man, (grow(man, N4, 2), K)), ink={(6, 6), (7, 6)}).thick, 'a 2-pixel outline passed')
    for n in (3, 4):
        want(split(fig(man, (grow(man, N4 + ND, n), K))).thick, 'a %d-pixel outline passed' % n)
    rim = {p for p, k in depth(man).items() if k == 1}
    lined = {p: K if p in rim else W for p in man}
    s = split(fig(lined, (grow(man, N4), K)), ink=rim)
    want(s.kind == 'outline' and not s.thick and not s.diagonal, 'an outline round the graphic\'s own black line: %s %s' % (s.kind, len(s.thick)))
    round_ = {p for p in lined if p not in ((3, 0), (13, 0), (13, 15), (4, 15))}
    s = split(fig({p: lined[p] for p in round_}, (grow(round_, N4), K)))
    want(not s.thick and not s.diagonal, 'an outline round a rounded black line failed: %s' % s.kind)
    mast = {(20 + dx, y) for dx in (0,) for y in range(3, 9)} | {(x, 8) for x in range(15, 20)}
    s = split(fig(man, (grow(man, N4) | mast, K)), ink=mast - {(20, 3)})
    want(not s.thick, 'a thin stroke of the graphic in the outline\'s colour was called a thick outline')
    side = {p for p in grow(man, N4, 2) if p[0] > 13} | grow(man, N4)
    want(split(fig(man, (side, K)), ink={(6, 6), (7, 6)}).thick, 'an outline 2 pixels thick at one side passed')
    want(split(fig(man, (side, K)), ink=set(man)).thick, 'an outline 2 pixels thick at one side passed, every pixel of the original known')
    sight = {(x, y): W for x in range(17) for y in range(17) if 42 < (x - 8) ** 2 + (y - 8) ** 2 < 66 or 8 in (x, y) and max(abs(x - 8), abs(y - 8)) > 2}
    s = split(fig(sight, (grow(sight, N4), K)), ink=set(sight))
    want(not s.thick, 'the outline in the corners of a gun sight was called a second pixel: %d' % len(s.thick))
    slit = {p: c for p, c in man.items() if p[1] not in (7, 8) or p[0] < 6}
    s = split(fig(slit, (grow(slit, N4), K)), ink=set(slit))
    want(s.kind == 'outline' and not s.thick, 'the outlines of two parts that meet in a slit were called thick: %s %s' % (s.kind, len(s.thick)))
    # a second colour; no outline; a dither; a many-coloured figure; an outline cut off by the pattern's box; a thin figure
    ring = grow(man, N4)
    two = split(fig(man, ({p for p in ring if p[1] < 8}, K), ({p for p in ring if p[1] >= 8}, C)))
    want(two.kind == 'outline' and two.colours == {K, C}, 'two outline colours: %s %r' % (two.kind, two.colours))
    want(split(man).kind == 'none' and split({p: K if (p[0] + p[1]) % 2 else W for p in man}).kind in ('none', 'unsure')
         and split({p: (Y, B, C)[p[1] // 6] for p in man}).kind == 'none', 'an outline seen where there is none')
    cut = {p: c for p, c in fig(man, (ring, K)).items() if p[0] >= 0 and p[1] < 16}
    s = split(cut)
    want(s.kind == 'outline' and not s.diagonal and not s.thick, 'an outline cut by the box: %s %s' % (s.kind, len(s.diagonal)))
    want(split({(x, y): W for x in range(9) for y in range(2)}).kind == 'small', 'a thin figure judged')
    # an outline in the body's own colour is seen where the graphic's own line parts them
    s = split(fig(lined, (ring, W)))
    want(s.kind == 'outline' and s.colours == {W} and s.line == ring, 'white round a black line: %s' % s.kind)
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('figsplit selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
