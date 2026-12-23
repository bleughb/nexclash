"""Clean scenery, the second proposer: looks at the places where two cells of different colours touch (nexclash/cleanscenery.py is
the first one, and holds the sheet). Design time only (numpy), no game in it.

A contact = two coloured pixels, side by side over a cell border, in different colours. The question at each: which side is the
thing and which is what lies behind it? A part (joined pixels of one colour, over any number of cells) may give up its colour only
if nothing says it is really that colour. What can say so, in this order (the kind of the contact):
  open     part of a large area: its own colour, the edge stays on the border
  bare     one of its cells holds no drawn line, or no other part the cell's colour could be for
  ground   the shapes stand on black: there is no drawn line, black is what lies behind
  joined   the same tile, elsewhere in the game, has this very part joined to its own colour (all rooms are counted)
  straight 16 pixels or more of unbroken straight contact: an edge the artist made with the cells (a pillar, a panel, a horizon)
What is left:
  cut      one side is sure: its colour runs on, over the border, up to the drawn line
  shared   both sides gave way: a closed shape in two colours. Cannot be told (the larger share was wrong 15 times of 20): it stays
  shade    bright against dark of one hue, in a cell whose other colour forced the shade: the larger area's shade
A colour is never wiped out: a group of cells that would lose most of its colour keeps it, and so does a cell full of it.
"""
import collections

LONG, OPEN, LEFT, KEEP, SAME, MASS, DARK = 16, 6, .4, .1, .7, 4, .1
N4 = ((-1, 0), (1, 0), (0, -1), (0, 1))
KINDS = ('open', 'bare', 'ground', 'joined', 'straight', 'cut', 'shared', 'shade')


def full(cells):
    """[(attribute, 8 bytes)] -> N x 8 x 8 colours 0-15, both colours of a cell."""
    import numpy as np
    out = np.zeros((len(cells), 8, 8), np.uint8)
    for n, (attr, rows) in enumerate(cells):
        br = attr >> 3 & 8
        ink, pap = (0 if not c else c | br for c in (attr & 7, attr >> 3 & 7))
        out[n] = np.where(np.unpackbits(np.frombuffer(bytes(rows), np.uint8).reshape(8, 1), axis=1) == 1, ink, pap)
    return out


def drawn(tiles, tab):
    import numpy as np
    return np.block([[tab[t] for t in row] for row in np.asarray(tiles).tolist()])


def _near(y, x, h, w):
    for dy, dx in N4:
        if 0 <= y + dy < h and 0 <= x + dx < w:
            yield y + dy, x + dx


def _parts(g):
    """Joined pixels of one colour: (label of every pixel, [(colour, pixels)])."""
    import numpy as np
    h, w = g.shape
    lab, parts, gl = -np.ones((h, w), int), [], g.tolist()
    for y in range(h):
        for x in range(w):
            if not gl[y][x] or lab[y, x] >= 0:
                continue
            c, q, pts = gl[y][x], [(y, x)], []
            lab[y, x] = len(parts)
            while q:
                p = q.pop()
                pts.append(p)
                for b in _near(*p, h, w):
                    if lab[b] < 0 and gl[b[0]][b[1]] == c:
                        lab[b] = len(parts)
                        q.append(b)
            parts.append((c, pts))
    return lab, parts


def _keys(g):
    return {(y, x): g[y * 8:y * 8 + 8, x * 8:x * 8 + 8].tobytes() for y in range(g.shape[0] // 8) for x in range(g.shape[1] // 8)}


def evidence(pictures):
    """Over all rooms: (the cell's look, pixel at its rim) -> [times joined to its own colour next door, times to another]."""
    import numpy as np
    ev = collections.defaultdict(lambda: [0, 0])
    for g in pictures:
        k = _keys(g)
        for flip in (0, 1):
            q = g.T if flip else g
            for x in range(8, q.shape[1], 8):
                a, b = q[:, x - 1], q[:, x]
                for y in np.nonzero((a > 0) & (b > 0))[0].tolist():
                    for v, u in (((x - 1, y), (x, y)) if flip else ((y, x - 1), (y, x))):
                        ev[k[v >> 3, u >> 3], (v & 7) * 8 + (u & 7)][int(a[y] != b[y])] += 1
    return dict(ev)


def propose(g, ev, why=None):
    """g: a room or a whole map, H x W colours 0-15 (black 0) -> the proposed colours. why: a dict to fill, {pixel of a part: kind}."""
    import numpy as np
    g = np.where(g == 8, 0, g).astype(np.uint8)
    (h, w), black, key = g.shape, g == 0, _keys(g)
    lab, parts = _parts(g)
    inside = collections.defaultdict(collections.Counter)       # (cell, colour) -> {part: pixels}
    for n, (c, pts) in enumerate(parts):
        for y, x in pts:
            inside[y >> 3, x >> 3, c][n] += 1
    mass = np.zeros((h, w), bool)                               # black that is ground, not line
    for y in range(h - MASS + 1):
        for x in np.nonzero(black[y])[0].tolist():
            if x + MASS <= w and black[y:y + MASS, x:x + MASS].all():
                mass[y:y + MASS, x:x + MASS] = True
    dark = np.pad(mass.reshape(h // 8, 8, w // 8, 8).mean((1, 3)), 1, mode='edge')
    dark = sum(dark[1 + a:h // 8 + 1 + a, 1 + b:w // 8 + 1 + b] for a in (-1, 0, 1) for b in (-1, 0, 1)) / 9
    held, line = [], collections.defaultdict(lambda: [0, 10 ** 9, -1])
    for n, (c, pts) in enumerate(parts):
        touch = k = m = own = seen = 0
        for y, x in pts:
            for p, r in _near(y, x, h, w):
                if black[p, r]:
                    k, m = k + 1, m + int(mass[p, r])
                elif g[p, r] != c:
                    touch += 1
                    q = line[n, p == y, max(p, y) if x == r else max(r, x), int(g[p, r])]
                    at = x if x == r else y
                    q[:] = q[0] + 1, min(q[1], at), max(q[2], at)
            e = ev.get((key[y >> 3, x >> 3], (y & 7) * 8 + (x & 7)))
            if e:
                own, seen = own + e[0], seen + sum(e)
        at = {(y >> 3, x >> 3) for y, x in pts}
        cell = lambda a, b: inside[a, b, c]
        held.append('none' if not touch else 'open' if len(pts) > OPEN * touch
                    else 'bare' if any(len(cell(*a)) < 2 or sum(v for i, v in cell(*a).items() if i != n) < 3
                                       or int(black[a[0] * 8:a[0] * 8 + 8, a[1] * 8:a[1] * 8 + 8].sum()) < 4 for a in at)
                    else 'ground' if m > .1 * k or np.mean([dark[a] for a in at]) > DARK
                    else 'joined' if own > SAME * seen else '')
    for (n, _, _, _), (k, a, b) in line.items():
        if b - a + 1 >= LONG and k >= .8 * (b - a + 1) and not held[n]:
            held[n] = 'straight'
    free = np.array([not v for v in held] + [False])[lab] & (lab >= 0)
    new, q, todo = np.zeros((h, w), np.uint8), collections.deque(), [tuple(p) for p in np.argwhere(free).tolist()]
    for p in todo:                                              # cut: the sure side's colour comes in over the border
        c = [int(g[b]) for b in _near(*p, h, w) if g[b] and not free[b] and g[b] != g[p]]
        if c:
            new[p] = max(set(c), key=c.count)
            q.append(p)
    while q:
        p = q.popleft()
        for b in _near(*p, h, w):
            if free[b] and not new[b]:
                new[b] = new[p]
                q.append(b)
    out = np.where(new > 0, new, g)
    _keep_groups(g, out)
    for (a, b, c), v in inside.items():
        s = slice(a * 8, a * 8 + 8), slice(b * 8, b * 8 + 8)
        m = g[s] == c
        if m.sum() >= 12 and (m & (out[s] == c)).sum() < KEEP * m.sum():
            out[s][m] = c
    shades = _shades(g, out, lab, parts)
    if why is not None:
        for n, (c, pts) in enumerate(parts):
            for p in pts:
                why[p] = 'shade' if n in shades else held[n] or ('cut' if new[p] else 'shared')
    return out


def _keep_groups(g, out):
    """A colour was put into cells for something: a group of cells that would lose most of it keeps it all."""
    import numpy as np
    cols = collections.defaultdict(set)
    for y in range(g.shape[0] // 8):
        for x in range(g.shape[1] // 8):
            for c in set(np.unique(g[y * 8:y * 8 + 8, x * 8:x * 8 + 8]).tolist()) - {0}:
                cols[c].add((y, x))
    was = out.copy()
    for c, left in cols.items():
        while left:
            q, group = [left.pop()], []
            while q:
                y, x = q.pop()
                group.append((slice(y * 8, y * 8 + 8), slice(x * 8, x * 8 + 8)))
                near = {(y + a, x + b) for a in (-1, 0, 1) for b in (-1, 0, 1)} & left
                left -= near
                q.extend(near)
            if sum(int(((g[s] == c) & (was[s] == c)).sum()) for s in group) < LEFT * sum(int((g[s] == c).sum()) for s in group):
                for s in group:
                    out[s][g[s] == c] = c


def _shades(g, out, lab, parts):
    """A cell has one BRIGHT for both its colours: a small part whose cells all hold another colour too had no choice of shade."""
    import numpy as np
    done = set()
    for n, (c, pts) in enumerate(parts):
        if len(pts) > 400 or any(not set(np.unique(g[y * 8:y * 8 + 8, x * 8:x * 8 + 8]).tolist()) - {0, c}
                                 for y, x in {(y >> 3, x >> 3) for y, x in pts}):
            continue
        t = collections.Counter(int(lab[b]) for p in pts for b in _near(*p, *g.shape) if g[b] == c ^ 8)
        if t and len(parts[t.most_common(1)[0][0]][1]) > len(pts):
            done.add(n)
            for p in pts:
                out[p] = c ^ 8
    return done


def view(rooms, cells):
    """What cleanscenery.picture() needs, with both colours of every cell."""
    import numpy as np
    from . import cleanscenery as cs
    u = cs.Uses()
    u.rooms = {r: np.asarray(t, int) for r, t in rooms.items()}
    u.at, u.base = u.rooms, np.where(full(cells) == 8, 0, full(cells))
    return u


def sheet(rooms, cells, game, hand=None, keep=()):
    """The sheet of cleanscenery from these proposals. rooms {room: H x W tile numbers}, cells [(attribute, 8 bytes)].
    hand {room: (H*8 x W*8 colours a person chose, {(row, column): reason})}: these cells take his colours ('hand', with the reason).
    keep [(tile, places or None, reason)]: as cleanscenery.make_sheet."""
    from . import cleanscenery as cs
    u = view(rooms, cells)
    pics = {r: drawn(t, u.base) for r, t in u.rooms.items()}
    ev, no = evidence(pics.values()), {}
    for t, places, why in keep:
        for r in places or u.rooms:
            no[(t,) + (r if isinstance(r, tuple) else (r, None))] = why
    ent, entries, at, kept = {}, [], {}, []
    for r, tiles in u.rooms.items():
        out, row, wide = propose(pics[r], ev), [], tiles.shape[1]
        art, why = (hand or {}).get(r, (None, {}))
        for n, t in enumerate(tiles.ravel().tolist()):
            y, x = divmod(n, wide)
            s = slice(y * 8, y * 8 + 8), slice(x * 8, x * 8 + 8)
            by, note = ('hand', why[y, x]) if (y, x) in why else ('proposed', None)
            px = cs._px(pics[r][s], (art if note else out)[s])
            if not px and not note:
                continue
            note = note or no.get((t, r, None)) or no.get((t, r, n))
            if not px or by != 'hand' and note:
                kept.append({'tile': t, 'room': r, 'cell': n, 'why': note})
                continue
            k = t, by, note, str(px)
            if k not in ent:
                ent[k] = len(entries)
                entries.append({'tile': t, 'by': by, 'px': px, **({'why': note} if note else {})})
            row.append([n, ent[k]])
        if row:
            at[str(r)] = row
    wide = {str(r): int(t.shape[1]) for r, t in u.rooms.items()}
    return {'schema': cs.SCHEMA, 'game': game, 'option': cs.MENU, 'width': wide if len(set(wide.values())) > 1 else next(iter(wide.values())),
            'marks': {str(t): cs.tile_mark(cells[t]) for t in sorted({e['tile'] for e in entries})},
            'entries': entries, 'rooms': at, 'kept': kept}


def selfcheck():
    """Planted cases: the answer of every kind is known."""
    import numpy as np
    from . import cleanscenery as cs
    bad = []

    def ask(name, g, want, kind, ev=None):
        why = {}
        got = propose(g, evidence([g]) if ev is None else ev, why)
        if (got[g == 0] != 0).any():
            bad.append('%s: a black pixel coloured' % name)
        want = got if want is None else want
        if (got != want).any():
            bad.append('%s: %d pixels wrong' % (name, int((got != want).sum())))
        if kind not in why.values():
            bad.append('%s: %s not seen' % (name, kind))

    def hill(under):                            # sky on land; the land's top row of cells holds the drawn line, `under` pixels down
        g = np.full((48, 48), 5, np.uint8)
        g[24:] = 6
        g[24 + under:26 + under] = 0
        return g
    g = hill(3)
    ask('an unbroken straight contact', g, g, 'straight')
    g[24:27, 6:8] = g[24:27, 22:24] = g[24:27, 38:40] = 0      # the same line, touched from above: no run of 16
    want = g.copy()
    want[24:27][g[24:27] == 6] = 5
    ask('the sky runs on to the line', g, want, 'cut')
    ask('the same tile is joined to its own colour elsewhere', g, g, 'joined',
        {k: [9, 1] for k in evidence([g])})
    g = np.full((48, 48), 6, np.uint8)
    g[:, 24:] = 5
    ask('two large areas', g, g, 'open')
    g = np.zeros((48, 48), np.uint8)            # shapes on black
    g[18:24, 20:23], g[24:30, 20:23], g[18:22, 28:30], g[26:30, 28:30] = 2, 6, 2, 6
    g[20:24, 17:19], g[26:30, 17:19] = 2, 6
    ask('shapes on black', g, g, 'ground')
    g = np.full((48, 48), 6, np.uint8)          # a closed box over two cells: 5 columns in one, 3 in the other
    g[:, 24:] = 5
    g[17:23, 18:28] = 0
    g[18:22, 19:27] = 6
    g[18:22, 24:27] = 5
    ask('a closed shape in two colours', g, None, 'shared')
    if (propose(g, evidence([g]))[18:22, 19:27] != g[18:22, 19:27]).any():
        bad.append('a closed shape in two colours was changed')
    g = np.full((48, 48), 4, np.uint8)          # a bright thing in a cell makes the meadow behind it bright
    g[16:24, 16:24] = 12
    g[18:22, 18:22] = 14
    want = g.copy()
    want[g == 12] = 4
    ask('a shade the cell forced', g, want, 'shade')
    cells = [(0x28, bytes(8)), (0x30, bytes(8)), (0x30, bytes([0x18, 0x18, 0x18, 0xFF, 0, 0, 0, 0]))]
    rooms = {0: [[0] * 4] * 3 + [[2] * 4] + [[1] * 4] * 2}
    s = sheet(rooms, cells, 'made-up')
    got = cs.expected(s, 0, [t for row in rooms[0] for t in row])
    if cs.check_sheet(s, cells) or len(got) != 72 or set(got.values()) != {5}:
        bad.append('sheet: %d pixels' % len(got))
    art = drawn(rooms[0], view(rooms, cells).base)
    art[24:27, 0:3] = 2
    s = sheet(rooms, cells, 'made-up', {0: (art, {(3, 0): 'red'})}, [(2, [(0, 13)], 'no')])
    got = cs.expected(s, 0, [t for row in rooms[0] for t in row])
    if cs.check_sheet(s, cells) or sorted(collections.Counter(got.values()).items()) != [(2, 9), (5, 36)] or len(s['kept']) != 1:
        bad.append('sheet by hand')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('cleanedges selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
