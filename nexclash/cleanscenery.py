"""Clean scenery: the colours of tile scenery inside the drawn shapes instead of 8 x 8 squares, as one NXC option (MENU, off).
Shared plumbing, no game in it. Three parts:

1. Design, once per game (numpy; never at build or run time): solve() works out a colour for every pixel of every tile from
   the tile set and all rooms, make_sheet() writes it as the sheet, picture() draws the sheet for a person to look at.
2. Build: load_sheet() / check_sheet() / pack(): the sheet as the page asm/lib/clean_scenery.asm reads. The build uses the
   sheet and nothing else.
3. Verify: expected() is what Layer 2 must hold for a room and its tile map, layer2() what it does hold, problems() compares
   them and the screen under them.

The rule. A tile here has pixels of one colour on black (either role may be the black one); a tile with two colours, or a
backdrop's own filling tile, or a cell of one plain colour with no black in it, keeps its colours. A use = a tile, the colours round it and whether it is backdrop there: the
same tile can stand against the sky in one room and against the ground in another. Black pixels never change, no pixel is
added or taken away, and a use takes only colours that touch it.
- proved: a chain of cell parts that touches exactly one other colour, while in each of its cells another part, as large or
  larger and not joined to the chain, is what the cell's colour is for.
- proposed: the cheapest colouring of all tiles together (a change of colour across a drawn black line is free, one between
  two touching pixels costs; leaving the tile's own colour costs a little; a min cut per colour). A person looks at these.
- kept: what the person turned down, or neither decides: the game's own colour.
"""
import collections
import hashlib
import json

MENU = 'Clean scenery'                  # the NXC line in every game that has it (off on every menu)
WHAT = "the scenery's colours stay inside its drawn shapes, no 8 x 8 colour squares"
SCHEMA = 1
BY = ('proved', 'proposed', 'hand')
CELL_BYTES = 9                          # a cell as the screen holds it: attribute + 8 bytes
P = dict(bgbg=.06, bgobj_in=-.02, bgobj=.4, obj=.12, never=10 ** 6, gap=.2, reach=5)
SCALE = 1000


# ---- the design: rule and solver (numpy) ----------------------------------------------------------------------------------

def mincut(n, s, t, edges):
    """Min cut (Dinic) in plain Python. s, t: source / sink capacity of each node; edges (u, v, capacity). -> [on the source
    side] per node."""
    k = [min(a, b) for a, b in zip(s, t)]
    ex, sk = [a - c for a, c in zip(s, k)], [b - c for b, c in zip(t, k)]
    head, to, cap = [[] for _ in range(n)], [], []
    for u, v, c in edges:
        if c > 0:
            head[u].append(len(to)); to.append(v); cap.append(c)
            head[v].append(len(to)); to.append(u); cap.append(0)
    while True:
        lev = [-1] * n                          # distance to the sink over arcs with room
        q = collections.deque(i for i in range(n) if sk[i] > 0)
        for i in q:
            lev[i] = 0
        while q:
            v = q.popleft()
            for e in head[v]:
                u = to[e]
                if lev[u] < 0 and cap[e ^ 1] > 0:
                    lev[u] = lev[v] + 1
                    q.append(u)
        src = [i for i in range(n) if ex[i] > 0 and lev[i] >= 0]
        if not src:
            return [x < 0 for x in lev]
        cur = [0] * n
        for r in src:
            path, u = [], r
            while ex[r] > 0:
                if sk[u] > 0 and lev[u] == 0:
                    f = min([ex[r], sk[u]] + [cap[e] for e in path])
                    ex[r] -= f
                    sk[u] -= f
                    for e in path:
                        cap[e] -= f
                        cap[e ^ 1] += f
                    path, u = [], r
                    continue
                go = False
                while cur[u] < len(head[u]):
                    e = head[u][cur[u]]
                    v = to[e]
                    if cap[e] > 0 and lev[v] == lev[u] - 1:
                        path.append(e)
                        u, go = v, True
                        break
                    cur[u] += 1
                if not go:
                    if not path:
                        break
                    e = path.pop()
                    u = to[e ^ 1]
                    cur[u] += 1


def cell_colours(attr):
    """An attribute -> (ink, paper) as colours 0-15 (ink + 8 * bright; black is 0 in both shades)."""
    br = attr >> 3 & 8
    return tuple(0 if not c else c | br for c in (attr & 7, attr >> 3 & 7))


def tile_pixels(cells):
    """[(attribute, 8 bytes)] per tile -> (mask N x 8 x 8 of the coloured pixels, their colour N; two-colour tiles are listed
    in the third value and take no part: mask as their ink, the ink's colour)."""
    import numpy as np
    mask, col, two = np.zeros((len(cells), 8, 8), np.uint8), np.zeros(len(cells), int), set()
    for n, (attr, rows) in enumerate(cells):
        ink, pap = cell_colours(attr)
        b = np.unpackbits(np.frombuffer(bytes(rows), np.uint8).reshape(8, 1), axis=1)
        ink, pap = (ink if b.any() else 0), (pap if not b.all() else 0)
        if ink and pap and ink != pap:
            two.add(n)
        mask[n], col[n] = (b, ink) if ink and ink != pap else (1 - b, pap) if not ink else (np.ones((8, 8)), ink)
        if not mask[n].any():
            col[n] = 0
    return mask, col, two


class Uses:
    """The rooms as uses: tile[v], near[v] = (colours round it, backdrop?, backdrop colours round it), at[room] = the use of
    every cell, base[v] = the game's own colours (8 x 8), out[v] = the solved ones, proved[v]."""


def _backdrop(T, col, fill):
    """The cells whose colour area (cells side by side in one colour) holds a filling tile."""
    import numpy as np
    C, B = col[T], np.isin(T, list(fill))
    st = list(zip(*np.nonzero(B)))
    while st:
        y, x = st.pop()
        for yy, xx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
            if 0 <= yy < T.shape[0] and 0 <= xx < T.shape[1] and not B[yy, xx] and C[yy, xx] == C[y, x]:
                B[yy, xx] = True
                st.append((yy, xx))
    return B


def _dilate(m, disk):
    import numpy as np
    p, o, (h, w) = np.pad(m, 4, mode='edge'), np.zeros_like(m), m.shape
    for dy, dx in disk:
        o |= p[4 + dy:4 + dy + h, 4 + dx:4 + dx + w]
    return o


def uses(rooms, cells):
    """rooms {room: H x W tile numbers}, cells [(attribute, 8 bytes)] per tile -> Uses (not solved)."""
    import numpy as np
    u = Uses()
    u.mask, u.col, u.two = tile_pixels(cells)
    u.rooms = {r: np.asarray(t, int) for r, t in rooms.items()}
    cnt = collections.Counter()                 # filling tiles: laid 3 x 3 with themselves somewhere
    for T in u.rooms.values():
        for y in range(T.shape[0] - 2):
            for x in range(T.shape[1] - 2):
                if (T[y:y + 3, x:x + 3] == T[y, x]).all():
                    cnt[int(T[y, x])] += 1
    u.fill = {t for t in cnt if u.col[t]}
    vid, u.tile, u.near, u.at, u.count = {}, [], [], {}, collections.Counter()
    for r, T in u.rooms.items():
        back, M = _backdrop(T, u.col, u.fill), np.zeros(T.shape, int)
        for y in range(T.shape[0]):
            for x in range(T.shape[1]):
                t, w = int(T[y, x]), (slice(max(0, y - 1), y + 2), slice(max(0, x - 1), x + 2))
                key = frozenset(int(c) for c in u.col[T[w]].ravel()) - {0, int(u.col[t])}
                bk = frozenset(int(c) for c in u.col[T[w][back[w]]]) & key
                k = (t, key, bool(back[y, x]), bk)
                if k not in vid:
                    vid[k] = len(u.tile)
                    u.tile.append(t)
                    u.near.append(k[1:])
                M[y, x] = vid[k]
                u.count[vid[k]] += 1
        u.at[r] = M
    u.tile = np.array(u.tile)
    u.base = np.where(u.mask[u.tile] == 1, u.col[u.tile][:, None, None], 0)
    u.out, u.proved = u.base.copy(), {}
    return u


def _spread(M, tab):
    import numpy as np
    return np.block([[tab[v] for v in row] for row in M])


def prove(u):
    """The proved cases: {use: 8 x 8 colours} (module text). Evidence is taken over every place of the use."""
    import numpy as np
    label, parts = np.full((len(u.tile), 8, 8), -1), []         # parts: (use, pixels)
    for v, t in enumerate(u.tile.tolist()):
        if t in u.two:
            continue
        for y, x in zip(*np.nonzero(u.mask[t])):
            if label[v, y, x] >= 0:
                continue
            st, n = [(y, x)], 0
            label[v, y, x] = len(parts)
            while st:
                a, b = st.pop()
                n += 1
                for c, d in ((a - 1, b), (a + 1, b), (a, b - 1), (a, b + 1)):
                    if 0 <= c < 8 and 0 <= d < 8 and label[v, c, d] < 0 and u.mask[t, c, d]:
                        label[v, c, d] = len(parts)
                        st.append((c, d))
            parts.append((v, n))
    up, oth = list(range(len(parts))), collections.defaultdict(set)

    def top(p):
        while up[p] != p:
            up[p] = up[up[p]]
            p = up[p]
        return p
    for M in u.at.values():
        L = _spread(M, label)
        for a, b in ((L[:, 7:-1:8], L[:, 8::8]), (L[7:-1:8], L[8::8])):
            for p, q in {(p, q) for p, q in zip(a.ravel().tolist(), b.ravel().tolist()) if p >= 0 and q >= 0}:
                cp, cq = int(u.col[u.tile[parts[p][0]]]), int(u.col[u.tile[parts[q][0]]])
                if cp == cq:
                    up[top(p)] = top(q)
                else:
                    oth[p].add(cq)
                    oth[q].add(cp)
    of, chain = collections.defaultdict(list), collections.defaultdict(list)
    for p, (v, n) in enumerate(parts):
        of[v].append(p)
        chain[top(p)].append(p)
    out = {}
    for root, ps in chain.items():
        cs = set().union(*(oth[p] for p in ps))
        if len(cs) == 1 and all(any(top(q) != root and parts[q][1] >= parts[p][1] for q in of[parts[p][0]]) for p in ps):
            for p in ps:
                v = parts[p][0]
                out.setdefault(v, u.base[v].copy())[label[v] == p] = next(iter(cs))
    return out


def solve(u, say=None):
    """The proposals: u.out, and u.proved {use: colours} from prove(). -> u"""
    import numpy as np
    K, nv = SCALE, len(u.tile)
    near = [(y, x) for y in (-1, 0, 1) for x in (-1, 0, 1)]
    disk = [(dy, dx) for dy in range(-3, 4) for dx in range(-3, 4) if dy * dy + dx * dx <= P['reach']]
    pat = {}                                    # black that belongs to a filling tile's own pattern is no outline
    for t in u.fill:
        c = int(u.col[t])
        pat[c] = pat.get(c, np.zeros((8, 8), bool)) | (u.mask[t] == 0)
    all_, clear = collections.Counter(), collections.Counter()
    for v, c in u.count.items():                # a backdrop tile that mostly stands clear of objects is the backdrop's own
        all_[int(u.tile[v])] += c
        clear[int(u.tile[v])] += c * (u.near[v][1] and not u.near[v][0] - u.near[v][2])
    solid = {t for t in all_ if u.mask[t].all()}    # one plain colour from edge to edge: the colour is the drawing (a pillar)
    ownback = {t for t in all_ if clear[t] >= .5 * all_[t]}
    ids, tv = np.arange(nv * 64).reshape(nv, 8, 8), u.mask[u.tile]
    drawn = (tv == 0) & ~np.array([pat.get(int(u.col[t]), np.zeros((8, 8), bool)) for t in u.tile])
    A, B, W, inside, cnt = [], [], [], np.zeros(nv * 64), np.zeros(nv * 64)
    for M in u.at.values():
        ID, f = _spread(M, ids), _spread(M, tv) == 1
        h = ~_dilate(~_dilate(_spread(M, drawn), disk), disk)
        np.add.at(inside, ID.ravel(), h.ravel())
        np.add.at(cnt, ID.ravel(), 1)
        for s0, s1 in (((slice(None), slice(0, -1)), (slice(None), slice(1, None))), ((slice(0, -1),), (slice(1, None),))):
            m = f[s0] & f[s1]
            A.append(ID[s0][m])
            B.append(ID[s1][m])
            W.append(np.where(h[s0] != h[s1], P['gap'], 1.)[m])
    pair, iv = np.unique(np.concatenate(A) * (nv * 64) + np.concatenate(B), return_inverse=True)
    w = np.zeros(len(pair))
    np.add.at(w, iv, np.concatenate(W))
    inside /= np.maximum(cnt, 1)
    nodes = np.flatnonzero(tv.ravel())
    pos = -np.ones(nv * 64, int)
    pos[nodes] = range(len(nodes))
    a, b, w = pos[pair // (nv * 64)], pos[pair % (nv * 64)], np.round(w * K).astype(np.int64)
    v = nodes // 64
    own, c, i = u.col[u.tile[v]], cnt[nodes], inside[nodes]
    U = np.full((len(nodes), 16), 10 ** 9)
    U[np.arange(len(nodes)), own] = 0
    isbg = np.array([u.near[x][1] for x in v])
    isown, fixed = np.isin(u.tile[v], list(ownback)), np.isin(u.tile[v], list(u.fill | u.two | solid))
    for l in range(1, 16):
        ok = np.array([l in u.near[x][0] for x in v]) & ~fixed & (own != l)
        lb = np.array([l in u.near[x][2] for x in v])
        lam = np.where(isbg, np.where(lb, P['bgbg'], P['never'] * isown + P['bgobj_in'] * i + P['bgobj'] * (1 - i)),
                       np.where(lb, P['obj'], P['never']))
        U[ok, l] = (lam * K * c)[ok]
    L, R = own.copy(), np.arange(len(own))
    energy = lambda q: U[R, q].sum() + w[q[a] != q[b]].sum()
    best = energy(L)
    for it in range(6):
        changed = False
        for l in sorted(set(own.tolist())):
            c0, c1, la, lb = U[R, L].copy(), U[:, l].copy(), L[a], L[b]
            X, Y, Z = w * (la != lb), w * (la != l), w * (lb != l)
            np.add.at(c1, a, Z - X)
            np.add.at(c1, b, -Z)
            m = np.minimum(c0, c1)
            keep = mincut(len(L), (c1 - m).tolist(), (c0 - m).tolist(), zip(a.tolist(), b.tolist(), (Y + Z - X).tolist()))
            q = np.where(keep, L, l)
            e = energy(q)
            if e < best:
                L, best, changed = q, e, True
        if say:
            say('round %d: cost %.1f' % (it, best / K))
        if not changed:
            break
    flat = np.broadcast_to(u.col[u.tile][:, None, None], (nv, 8, 8))
    for _ in range(4):                          # a new colour must be joined to a cell that has it in the game
        full, good = np.zeros(nv * 64, int), np.zeros(nv * 64)
        full[nodes] = L
        for M in u.at.values():
            ID = _spread(M, ids)
            X = full[ID]
            ok = (X > 0) & (X == _spread(M, flat))
            st = list(zip(*np.nonzero(ok & _dilate((X > 0) & ~ok, near))))
            while st:
                y, x = st.pop()
                for yy in range(max(0, y - 1), min(X.shape[0], y + 2)):
                    for xx in range(max(0, x - 1), min(X.shape[1], x + 2)):
                        if not ok[yy, xx] and X[yy, xx] == X[y, x]:
                            ok[yy, xx] = True
                            st.append((yy, xx))
            np.add.at(good, ID.ravel(), ok.ravel())
        bad = (good[nodes] < .5 * c) & (L != own)
        if not bad.any():
            break
        L[bad] = own[bad]
    out = np.zeros(nv * 64, int)
    out[nodes] = L
    out = out.reshape(nv, 8, 8)
    for t in set(u.tile.tolist()):              # one tile, two objects: the object most uses give a pixel to, in every use it touches
        vs = np.flatnonzero(u.tile == t)
        for y, x in zip(*np.nonzero(u.mask[t])):
            q = collections.Counter()
            for n in vs:
                l = int(out[n, y, x])
                if l != u.col[t] and l not in u.near[n][2]:
                    q[l] += u.count[n]
            if len(q) > 1:
                m = q.most_common(1)[0][0]
                for n in vs:
                    if int(out[n, y, x]) in q and m in u.near[n][0]:
                        out[n, y, x] = m
    u.out, u.proved = out, prove(u)
    return u


# ---- the sheet ------------------------------------------------------------------------------------------------------------

def tile_mark(cell):
    """What a sheet entry was made for: attribute + 8 bytes, as 8 hex digits of their MD5."""
    return hashlib.md5(bytes([cell[0]]) + bytes(cell[1])).hexdigest()[:8]


def _px(base, out):
    """The changed pixels: {colour: mask of 8 bytes, hex}."""
    d = {}
    for y in range(8):
        for x in range(8):
            if out[y][x] != base[y][x]:
                d.setdefault(int(out[y][x]), [0] * 8)[y] |= 0x80 >> x
    return {str(k): bytes(m).hex() for k, m in sorted(d.items())}


def make_sheet(u, cells, game, keep=()):
    """The sheet (a json object). keep = [(tile, places or None, reason)], a place = a room or (room, cell): proposals a person turned down: the game's colours
    stay (None: everywhere)."""
    no = {}
    for t, places, why in keep:
        for r in places or u.rooms:
            no[(t,) + (r if isinstance(r, tuple) else (r, None))] = why
    ent, entries, at, kept = {}, [], {}, set()
    for r, M in u.at.items():
        row = []
        for n, v in enumerate(M.ravel().tolist()):
            t = int(u.tile[v])
            px = _px(u.base[v], u.out[v])
            if not px:
                continue
            why = no.get((t, r, None)) or no.get((t, r, n))
            if why:
                kept.add((t, r, n, why))
                continue
            by = 'proved' if v in u.proved and _px(u.base[v], u.proved[v]) == px else 'proposed'
            key = (t, by, json.dumps(px))
            if key not in ent:
                ent[key] = len(entries)
                entries.append({'tile': t, 'by': by, 'px': px})
            row.append([n, ent[key]])
        if row:
            at[str(r)] = row
    return {'schema': SCHEMA, 'game': game, 'option': MENU, 'width': {str(r): int(t.shape[1]) for r, t in u.rooms.items()} if len({t.shape[1] for t in u.rooms.values()}) > 1
            else int(next(iter(u.rooms.values())).shape[1]),
            'marks': {str(t): tile_mark(cells[t]) for t in sorted({e['tile'] for e in entries})},
            'entries': entries, 'rooms': at,
            'kept': [{'tile': t, 'room': r, 'cell': n, 'why': why} for t, r, n, why in sorted(kept)]}


def check_sheet(sheet, cells=None):
    """[problems]: colours 1-15 only, no pixel in two colours, black pixels untouched, entries for these very tiles."""
    bad = []
    if sheet.get('schema') != SCHEMA or sheet.get('option') != MENU:
        return ['not a %s sheet of schema %d' % (MENU, SCHEMA)]
    for n, e in enumerate(sheet['entries']):
        seen = [0] * 8
        if e['by'] not in BY:
            bad.append('entry %d: by %r' % (n, e['by']))
        for c, m in e['px'].items():
            m = bytes.fromhex(m)
            if not 1 <= int(c) <= 15 or int(c) == 8 or len(m) != 8 or not any(m):
                bad.append('entry %d: colour %s, mask %s' % (n, c, m.hex()))
            if any(a & b for a, b in zip(seen, m)):
                bad.append('entry %d: a pixel in two colours' % n)
            seen = [a | b for a, b in zip(seen, m)]
        if cells is not None:
            attr, rows = cells[e['tile']]
            if tile_mark((attr, rows)) != sheet['marks'].get(str(e['tile'])):
                bad.append('entry %d: tile %d is not the tile the sheet was made for' % (n, e['tile']))
                continue
            ink, pap = cell_colours(attr)
            if any(s & (0 if ink else r | 0) or s & (0 if pap else ~r & 0xFF) for s, r in zip(seen, rows)) and ink and not pap:
                bad.append('entry %d: a black pixel coloured' % n)
            if any(s & r for s, r in zip(seen, rows)) and not ink:
                bad.append('entry %d: a black pixel coloured' % n)
    for r, row in sheet['rooms'].items():
        if len({c for c, _ in row}) != len(row) or any(not 0 <= k < len(sheet['entries']) for _, k in row):
            bad.append('room %s: a cell twice or an unknown entry' % r)
    return bad


def load_sheet(path):
    with open(path) as f:
        return json.load(f)


def dumps(sheet):
    """The sheet as text: one entry and one room a line."""
    row = lambda o: json.dumps(o, separators=(',', ':'))
    head = {k: sheet[k] for k in ('schema', 'game', 'option', 'width', 'marks')}
    return ('{' + row(head)[1:-1] + ',\n"entries":[\n' + ',\n'.join(row(e) for e in sheet['entries']) + '],\n"rooms":{\n' +
            ',\n'.join('%s:%s' % (row(r), row(v)) for r, v in sheet['rooms'].items()) + '},\n"kept":[\n' +
            ',\n'.join(row(k) for k in sheet['kept']) + ']}\n')


def width(sheet, room):
    """The cells in a row of a room (one number for all, or one a room)."""
    w = sheet['width']
    return w if isinstance(w, int) else w[str(room)]


def pixels(entry):
    """[(x, y, colour)] of a sheet entry, row by row."""
    return sorted(((x, y, int(c)) for c, m in entry['px'].items() for y, b in enumerate(bytes.fromhex(m))
                   for x in range(8) if b & (0x80 >> x)), key=lambda p: (p[1], p[0]))


# ---- the build: the page asm/lib/clean_scenery.asm reads -------------------------------------------------------------------

def pack(sheet, nrooms, org, room_for, number=lambda t: t):
    """The tables from address org on (at most room_for bytes): nrooms words (a room's list, 0 = none); lists: 1 count byte,
    then 3 bytes a cell (cell low; bit 7 = cell bit 8, bits 0-6 = shape high; shape low); a word a shape at the end of the
    lists, then shapes: tile number (number(t): as the game's map holds it), pixel count, 2 bytes a pixel (row * 8 + x,
    colour). -> (bytes, {'shapes': address of the shape words})."""
    lists, words, at = bytearray(), [0] * nrooms, org + 2 * nrooms
    for r, row in sorted(sheet['rooms'].items(), key=lambda kv: int(kv[0])):
        if len(row) > 255:
            raise ValueError('room %s has %d cells to change, a list holds 255' % (r, len(row)))
        words[int(r)] = at + len(lists)
        lists.append(len(row))
        for cell, k in row:
            if cell > 511 or k >= 0x8000:       # not-address: the top bit of an entry's number
                raise ValueError('room %s: cell %d or entry %d does not fit' % (r, cell, k))
            lists += bytes([cell & 0xFF, cell >> 1 & 0x80 | k >> 8, k & 0xFF])
    shapes = at + len(lists)
    sw, body = [], bytearray()
    for e in sheet['entries']:
        sw.append(shapes + 2 * len(sheet['entries']) + len(body))
        px = pixels(e)
        body += bytes([number(e['tile']), len(px)]) + bytes(b for x, y, c in px for b in (y * 8 + x, c))
    le = lambda ws: b''.join(w.to_bytes(2, 'little') for w in ws)
    out = le(words) + bytes(lists) + le(sw) + bytes(body)
    if len(out) > room_for:
        raise ValueError('the sheet takes %d bytes, the page has %d' % (len(out), room_for))
    return out, {'shapes': shapes}


def pack_columns(sheet, room_of, cells, org, room_for, number=lambda t: t):
    """The same for a map that scrolls by columns (asm/lib/clean_scenery_ring.asm): two pages, each mapped at its own time at
    address org - 16 (16 bytes of variables first). room_of = the sheet's room (or None) of each of the game's areas; cells =
    the tiles as (attribute, 8 bytes). Page 1: a word an area (its table, 0 = none); tables: the columns (a byte), then a word a column (0 = none);
    lists: count, then row, shape. Equal lists are stored once. Page 2: a word a shape; shapes: tile number, its 8 bytes,
    pixel count, 2 bytes a pixel (row * 8 + x, colour). -> (page 1, page 2)."""
    le = lambda ws: b''.join(w.to_bytes(2, 'little') for w in ws)
    if len(sheet['entries']) > 255:
        raise ValueError('%d entries, a list holds 255 kinds' % len(sheet['entries']))
    tabs, lists, at = {}, {}, org + 2 * len(room_of)
    names = sorted({str(r) for r in room_of if r is not None and str(r) in sheet['rooms']}, key=int)
    for r in names:
        tabs[r] = at
        at += 1 + 2 * width(sheet, r)
    body, tables = bytearray(), bytearray()
    for r in names:
        cols = [[] for _ in range(width(sheet, r))]
        tables.append(len(cols))
        for cell, k in sheet['rooms'][r]:
            cols[cell % len(cols)] += [cell // len(cols), k]
        for c in cols:
            c = bytes([len(c) // 2] + c)
            if len(c) > 1 and c not in lists:
                lists[c] = at + len(body)
                body += c
            tables += (lists[c] if len(c) > 1 else 0).to_bytes(2, 'little')
    one = le(tabs.get(str(r), 0) for r in room_of) + bytes(tables) + bytes(body)
    words, two = [], bytearray()
    for e in sheet['entries']:
        words.append(org + 2 * len(sheet['entries']) + len(two))
        px = pixels(e)
        two += bytes([number(e['tile'])]) + bytes(cells[e['tile']][1]) + bytes([len(px)]) + bytes(b for x, y, c in px for b in (y * 8 + x, c))
    two = le(words) + bytes(two)
    if max(len(one), len(two)) > room_for:
        raise ValueError('the tables take %d and %d bytes, a page has %d' % (len(one), len(two), room_for))
    return one, two


NEXT8 = (0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F, 0xFC, 0xFF)
SEE_THROUGH = 0xE3                      # NextReg 0x14 at reset; bright magenta is therefore 0xE7, as the ULA's own


def palette(inverted=False):
    """The 16 Layer 2 palette values: 0 see-through, 1-15 the ULA's own colours (inverted: the colour the game gets by
    turning the three ink bits round)."""
    c = [NEXT8[i ^ 7 if inverted else i] for i in range(16)]
    return bytes([SEE_THROUGH] + c[1:])


# ---- the verifier's side --------------------------------------------------------------------------------------------------

def expected(sheet, room, tiles, number=lambda t: t):
    """What Layer 2 must hold: {(x, y): colour} for a room and the tile numbers its map holds now: an entry shows only while
    its cell holds the tile it was made for."""
    out = {}
    for cell, k in sheet['rooms'].get(str(room), ()):
        e = sheet['entries'][k]
        if tiles[cell] == number(e['tile']):
            cy, cx = divmod(cell, width(sheet, room))
            for x, y, c in pixels(e):
                out[(8 * cx + x, 8 * cy + y)] = c
    return out


def layer2(pages, lines=192):
    """{(x, y): value} of the pixels that are not 0 in a 256-pixel wide Layer 2 (its bytes, row after row)."""
    return {(i & 255, i >> 8): v for i, v in enumerate(bytes(pages[:256 * lines])) if v}


def problems(layer, want, screen):
    """Layer 2 as shown (layer2()) against want (expected()), over the screen it lies on: screen(x, y) = the colour (0-15) the
    ULA shows. -> [(what, count)]."""
    out = []
    n = sum(1 for k in set(layer) | set(want) if layer.get(k, 0) != want.get(k, 0))
    if n:
        out.append(('Layer 2 unlike the sheet', n))
    n = sum(1 for (x, y) in layer if not screen(x, y))
    if n:
        out.append(('a black pixel of the game coloured', n))
    return out


# ---- a picture of the sheet, for the person who decides ---------------------------------------------------------------------

def picture(u, sheet, path, room_list=None, scale=2):
    """Every room that changes, the game's colours left and the sheet's right, hard pixels."""
    import numpy as np
    from PIL import Image, ImageDraw
    pal = np.array([tuple((0xB6 if c < 8 else 255) * (c >> s & 1) for s in (1, 2, 0)) for c in range(16)], np.uint8)
    rows = []
    for r in room_list or [int(k) for k in sheet['rooms']]:
        a = _spread(u.at[r], u.base)
        b = a.copy()
        for (x, y), c in expected(sheet, r, u.rooms[r].ravel()).items():
            b[y, x] = c
        h, w = a.shape
        im = Image.new('RGB', (2 * w * scale + 8, h * scale + 16), (40, 40, 40))
        for k, q in enumerate((a, b)):
            im.paste(Image.fromarray(pal[q]).resize((w * scale, h * scale), 0), (k * (w * scale + 8), 16))
        ImageDraw.Draw(im).text((4, 2), 'room %d: as the game has it | %s' % (r, MENU), fill=(255, 255, 255))
        rows.append(im)
    out = Image.new('RGB', (rows[0].width, sum(i.height for i in rows)))
    y = 0
    for im in rows:
        out.paste(im, (0, y))
        y += im.height
    out.save(path)


def outputs(default, loading=None):
    """The NAME_outputs.json "colours" entry of the option: a set that brings its own banks (docs/NXC_PATCHES.md 1)."""
    return {MENU: {'default': default, 'loading': loading}}


def selfcheck():
    """A made-up game: a dark hill line under a sky, in one room."""
    sky, hill = (0x28, bytes(8)), (0x30, bytes(8))              # cyan paper, yellow paper, black ink
    edge = (0x30, bytes([0, 0, 0, 0xFF, 0, 0, 0, 0]))           # a line through a yellow cell: above it is sky
    cells = [sky, hill, edge]
    rooms = {0: [[0] * 8] * 4 + [[2] * 8] + [[1] * 8] * 4}
    bad = []
    try:
        u = solve(uses(rooms, cells))
    except ImportError:
        return ['numpy is missing']
    sheet = make_sheet(u, cells, 'made-up')
    bad += check_sheet(sheet, cells)
    want = {(x, 32 + y): 5 for x in range(64) for y in range(3)}
    got = expected(sheet, 0, [t for row in rooms[0] for t in row])
    if got != want:
        bad.append('the sky above the line: %d pixels, not %d' % (len(got), len(want)))
    if {e['by'] for e in sheet['entries']} != {'proved'}:
        bad.append('the sky above the line is not proved')
    if expected(sheet, 0, [1] * 72):
        bad.append('a cell with another tile still shows the entry')
    if make_sheet(u, cells, 'made-up', keep=[(2, None, 'no')])['rooms']:
        bad.append('a kept tile is in the sheet')
    blob, at = pack(sheet, 1, 0xA000, 256)  # not-address: a made-up page of the self-check
    if blob[:3] != bytes([2, 0xA0, 8]):
        bad.append('pack: %s' % blob[:3].hex())
    broken = json.loads(json.dumps(sheet))
    broken['entries'][0]['px'] = {'5': 'ffffffff00000000'}      # the black line coloured as well
    if not check_sheet(broken, cells):
        bad.append('a coloured black pixel was accepted')
    if not check_sheet(sheet, [sky, hill, (0x30, bytes(8))]):
        bad.append('another tile set was accepted')
    if json.loads(dumps(sheet)) != sheet:
        bad.append('dumps does not read back')
    if not problems({(0, 0): 5}, {}, lambda x, y: 6) or not problems({(0, 0): 5}, {(0, 0): 5}, lambda x, y: 0):
        bad.append('problems missed a stray or a black pixel')
    if palette()[11] != 0xE7 or palette(True)[6] != NEXT8[1] or SEE_THROUGH in palette()[1:]:
        bad.append('the palette')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('cleanscenery selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
