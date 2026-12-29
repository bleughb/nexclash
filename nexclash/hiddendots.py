"""Scenery in front: does the original's SHOWN screen show what the build's sprites show? No knowledge of the game.

A game that draws scenery after a figure, keeps a column of its view out of the screen copy, or XORs a figure into scenery whose
colours it protects, hides part of the figure. A sprite lies over the ULA, so a build that does not cut it shows the figure in
front, and a verify that asks only where a figure stands passes it. Both sides of a shownrun are read: at sampled moments each
figure's body dots (the added outline left out) are laid on the original's screen of the same moment of the game. Hidden are
  bare: connected dots where the original shows exactly the build's screen without the figure, over scenery ink, all round;
  colour kept: dots among the ink of busy scenery (BUSY set dots a cell) in the scenery's own colours, in a game that paints its figures where
  nothing lies behind them (PAINTS); without that it is the ordinary colour clash, and nothing is said.
Told by room and place, from MOMENTS moments on. A finding is a place to LOOK at, never a fault by itself: it may be a figure the
original draws see-through, one the design shows whole on purpose, or two sides out of step.
Not seen: a figure hidden over plain paper, a build whose Layer 2 hides its sprites, moments where the two sides differ."""
import numpy as np

from . import pngpic
from .shownrun import ROWS

LEAST = 20            # dots of one connected cluster
STRAY = 0.15          # dots the original changes beside all sprites, as a share of the figure's: more = its figure stands elsewhere
MOVED = 1.08          # the original's changed dots under a figure's sprite moved aside, against in place: more = out of step
OTHER = 0.6           # share of a cluster's dots where the sprite's colour is not the original's: else nothing to see
INKED = 0.15          # ... of which this share or more are scenery ink that shows (ink and paper differ): a filled gap over plain
                      # paper, or over a wiped screen, is none
SHOWN = 0.15          # share of a figure's dots the original must show as its own: a figure it does not draw at all is not judged
MOMENTS = 3           # moments with such a cluster at one place of a room before it is flagged
JUDGED = 10           # moments judged below which nothing is said
EVERY = 8             # every so many frames of the build is a moment
NEAR_PASS = 3         # passes of the game either side of the build's moment the original's screen may be from
NEAR_FRAMES = 150     # ... without a pass address: frames either side
BUSY = 16             # set dots of a cell's 64 from which its scenery is busy (the second class)
MUDDLED = 0.4         # ... and this share of the figure's dots there lies on the scenery's ink: with less its shape still stands clear
KEEPS = 0.4           # share of the part not hidden that the original must show: less = another pose or figure
PAINTS = 0.5          # share of the original's figure dots over empty cells in another ink than the bare cell's: the game paints its figures
WHOLE_MOST = 0.03     # most of the screen's bytes away from sprites that may differ for two moments to be the same scene
RING_MOST = 0.06      # ... and of the cells round one figure
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))

ADDR = ROWS[:, None] + np.arange(32)[None, :]            # [y, column] -> bitmap byte
ATTR = 6144 + (np.arange(192) // 8)[:, None] * 32 + np.arange(32)[None, :]


def dots(scr):
    """6,912 screen bytes -> (bits [192, 256] bool, colour [192, 256] 0-15 as shown; FLASH is not followed)"""
    a = np.frombuffer(bytes(scr[:6912]), np.uint8)
    bits = np.unpackbits(a[ADDR], axis=1).astype(bool)
    at = np.repeat(a[ATTR], 8, axis=1)
    bright = (at & 0x40) >> 3
    col = np.where(bits, (at & 7) | bright, ((at >> 3) & 7) | bright)
    col[col == 8] = 0                                    # bright black is black
    return bits, col


def cell_bytes(screens):
    """[n, 6912] -> [n, 768, 9]: each cell's eight bitmap rows and its attribute"""
    cells = np.empty((len(screens), 768, 9), np.uint8)
    y = (np.arange(768) // 32) * 8
    for r in range(8):
        cells[:, :, r] = screens[:, ROWS[y + r] + np.arange(768) % 32]
    cells[:, :, 8] = screens[:, 6144:6912]
    return cells


def ink_shows(scr):
    """[192, 256] bool: the set bits of a screen whose ink and paper colours differ"""
    a = np.frombuffer(bytes(scr[:6912]), np.uint8)
    at = np.repeat(a[ATTR], 8, axis=1)
    return np.unpackbits(a[ADDR], axis=1).astype(bool) & ((at & 7) != ((at >> 3) & 7))


def around(same):
    """the dots whose eight neighbours are all alike too: a dot that only happens to match beside a figure's lines is none"""
    out = same.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            moved = np.ones_like(same)
            moved[max(dy, 0):192 + min(dy, 0), max(dx, 0):256 + min(dx, 0)] = same[max(-dy, 0):192 - max(dy, 0), max(-dx, 0):256 - max(dx, 0)]
            out &= moved
    return out


def clusters(points):
    """4-connected parts of a set of (x, y), the biggest first"""
    left, out = set(points), []
    while left:
        todo = [left.pop()]
        part = list(todo)
        while todo:
            x, y = todo.pop()
            for dx, dy in N4:
                q = (x + dx, y + dy)
                if q in left:
                    left.remove(q)
                    todo.append(q)
                    part.append(q)
        out.append(part)
    return sorted(out, key=len, reverse=True)


def figures(layer):
    """[(body dots, all dots)] of the sprite layer's connected figures on the paper, the added outline out of the body"""
    from . import figsplit
    out = []
    for part in clusters(layer):
        px = {p: layer[p] for p in part}
        s = figsplit.split(px)
        body = set(part) - (set(s.line) if s.kind == 'outline' else set())
        if len(body) >= LEAST:
            out.append((body, part))
    return out


def colour_class(rgb):
    """0-7: the Spectrum colour nearest to an rgb, brightness aside"""
    return sum(bit for bit, v in ((2, rgb[0]), (4, rgb[1]), (1, rgb[2])) if v > 100)


def colour_kept(body, layer, bscr, oscr, odots, binks):
    """The second class. A figure XORed into scenery whose colours the game keeps is part of the drawing there: every dot
    differs, none shows the figure. -> (the biggest cluster of body dots over busy scenery where the original keeps the
    scenery's colours and they are not the sprite's, (figure dots over empty cells the original painted, all of them))"""
    obits, ocol = odots
    cells = {}

    def cell(c):
        if c not in cells:
            rows = [bscr[int(ROWS[c // 32 * 8 + r]) + c % 32] for r in range(8)]
            cells[c] = sum(bin(v).count('1') for v in rows), bscr[6144 + c], int(oscr[6144 + c])
        return cells[c]
    kept, hit, seen = [], 0, 0
    for x, y in body:
        count, mine, theirs = cell(y // 8 * 32 + x // 8)
        want = colour_class(layer[(x, y)])
        if not count and obits[y, x]:
            seen += 1
            hit += int(ocol[y, x]) & 7 != mine & 7              # not the ink the bare cell has: the game painted it
        if (BUSY <= count <= 64 - BUSY and (mine & 0x7F) == (theirs & 0x7F) and (mine & 7) != ((mine >> 3) & 7)
                and want not in (mine & 7, (mine >> 3) & 7)):
            kept.append((x, y))
    parts = clusters(kept)
    good = parts and len(parts[0]) >= LEAST and sum(bool(binks[y, x]) for x, y in parts[0]) >= MUDDLED * len(parts[0])
    return (parts[0] if good else []), (hit, seen)


def own_picture(body, binks):
    """Does the build's own screen hold the figure's picture under its sprite (an item the game leaves drawn)? Its ink then fills the
    body and stops at its edge, as no scenery does."""
    on = np.zeros_like(binks)
    ys, xs = np.array([p[1] for p in body]), np.array([p[0] for p in body])
    on[ys, xs] = True
    rim = spread(on, 2) & ~spread(on, 1)
    return binks[on].mean() >= 0.5 and binks[rim].mean() <= 0.35 * binks[on].mean()


def elsewhere(changed, body, rest, others):
    """Does the original show another figure or pose here? Its changed dots round the body lie beside it, or it shows little of the
    part that is not hidden."""
    ys, xs = np.array([p[1] for p in body]), np.array([p[0] for p in body])
    on = np.zeros_like(changed)
    on[ys, xs] = True
    near = spread(on, 8) & ~others
    beside = int((changed & near & ~spread(on, 1)).sum())
    ry, rx = np.array([p[1] for p in rest], int), np.array([p[0] for p in rest], int)
    return beside > STRAY * max(int((changed & on).sum()), 1) or not len(rest) or changed[ry, rx].mean() < KEEPS


def spread(mask, by):
    """a mask with every dot within `by` of it"""
    for _ in range(by):
        mask = ~around(~mask)
    return mask


def displaced(changed, part, others):
    """Do the dots the original changes near a figure lie better under its sprite moved aside than where it stands? Then the two
    sides are out of step there (a hidden part only takes dots away, it moves none)."""
    ys, xs = np.array([p[1] for p in part]), np.array([p[0] for p in part])
    y0, x0 = max(ys.min() - 12, 0), max(xs.min() - 12, 0)
    d = (changed & ~others)[y0:ys.max() + 13, x0:xs.max() + 13]
    own = np.zeros_like(changed)
    own[ys, xs] = True
    own = spread(own, 1)
    oy, ox = np.nonzero(own)
    here = int(changed[oy, ox].sum())
    cy, cx = np.nonzero(d)
    cy, cx = cy + y0, cx + x0
    best = here
    for dy in range(-8, 9):
        for dx in range(-8, 9):
            sy, sx = cy - dy, cx - dx
            ok = (sy >= 0) & (sy < 192) & (sx >= 0) & (sx < 256)
            best = max(best, int(own[sy[ok], sx[ok]].sum()))
    return best > here * MOVED + 4


def judge(bscr, layer, originals):
    """One moment. bscr: the build's 6,912 bytes; layer: {(x, y): rgb}; originals: [n, 6912] the original's screens near it.
    -> [{'dots', 'bare': [(x, y)] of the biggest cluster with ink (or []), 'n', 'at': index into originals}], one a figure judged"""
    if not layer or not len(originals):
        return []
    b = np.frombuffer(bytes(bscr[:6912]), np.uint8)[None, :]
    mine, theirs = cell_bytes(b)[0], cell_bytes(originals)
    under = np.zeros(768, bool)
    under[[(y // 8) * 32 + x // 8 for x, y in layer]] = True
    differ = (theirs != mine[None]).astype(np.float32)          # [n, 768, 9]
    whole = differ[:, ~under].mean(axis=(1, 2))
    if whole.min() > WHOLE_MOST:
        return []
    bbits, bcol = dots(bscr)
    binks = ink_shows(bscr)
    cache, out = {}, []
    covered = np.zeros((192, 256), bool)
    for x, y in layer:
        covered[y, x] = True
    covered = ~around(~covered)
    covered = ~around(~covered)                                 # two dots round every sprite
    for body, part in figures(layer):
        xs, ys = [p[0] for p in part], [p[1] for p in part]
        ring = np.zeros((24, 32), bool)
        ring[max(min(ys) // 8 - 2, 0):max(ys) // 8 + 3, max(min(xs) // 8 - 2, 0):max(xs) // 8 + 3] = True
        ring = ring.reshape(768) & ~under
        near = differ[:, ring].mean(axis=(1, 2)) if ring.any() else whole
        good = whole <= whole.min() + 0.0005
        low = near[good].min()
        if low > RING_MOST:
            continue
        cand = np.nonzero(good & (near <= low + 0.001))[0]     # the same moment of the game, not one where scenery moved on
        px = np.array([p[0] for p in body])
        py = np.array([p[1] for p in body])
        best = None
        seen = set()
        for k in cand:
            key = originals[k].tobytes()
            if key in seen:
                continue
            seen.add(key)
            if k not in cache:
                cache[k] = dots(originals[k])
            obits, ocol = cache[k]
            alike = (obits == bbits) & (ocol == bcol)
            count = int(alike[py, px].sum())
            stray = int((~alike & ~covered)[max(min(ys) - 16, 0):max(ys) + 17, max(min(xs) - 16, 0):max(xs) + 17].sum())
            rank = (stray > STRAY * len(body), count, stray)
            if best is None or rank < best[0]:
                best = rank, int(k), alike
        (astray, count, _), k, alike = best
        mine_ = np.zeros((192, 256), bool)
        for x, y in part:
            mine_[y, x] = True
        others = np.zeros((192, 256), bool)
        for x, y in layer:
            others[y, x] = True
        if astray or displaced(~alike, part, spread(others & ~mine_, 2)):
            continue                                            # the two sides do not show the same figures: not comparable
        if len(body) - count < SHOWN * len(body):       # the original draws (next to) nothing of it: not a matter of depth
            continue
        bare = around(alike)[py, px]
        worst = []
        for c in clusters((int(x), int(y)) for x, y, q in zip(px, py, bare) if q):
            if len(c) < LEAST:
                break
            seen_ = cache[k][1]
            if (sum(bool(binks[y, x]) for x, y in c) >= INKED * len(c)
                    and sum(colour_class(layer[(x, y)]) != int(seen_[y, x]) & 7 for x, y in c) >= OTHER * len(c)):
                worst = c
                break
        if worst:
            gone, tone = set(worst), {layer[p] for p in worst}        # of figures that touch, the one in this colour
            if own_picture(body, binks) or elsewhere(~alike, body, [p for p in body if p not in gone and layer[p] in tone], spread(others & ~mine_, 2)):
                worst = []
        kept, paint = colour_kept(body, layer, bscr, originals[k], cache[k], binks)
        out.append(dict(dots=len(body), bare=worst, n=len(worst), at=k, body=body, kept=kept, paint=paint))
    return out


def picture(rows, path, scale=4, margin=12):
    """rows: [(original screen, build screen, layer, bare dots)] -> a .png, one row a case: original | build | build, bare red"""
    boxes = []
    for _, _, layer, bare in rows:
        xs, ys = [p[0] for p in bare], [p[1] for p in bare]
        cx, cy = (min(xs) + max(xs)) // 2, (min(ys) + max(ys)) // 2
        half = max(max(xs) - min(xs), max(ys) - min(ys)) // 2 + margin
        boxes.append((cx - half, cy - half, 2 * half))
    w = max(b[2] for b in boxes)
    wide, tall = 3 * w + 8, len(rows) * (w + 6)
    out = np.zeros((tall, wide, 3), np.uint8)
    out[:] = (96, 0, 96)
    for n, ((o, b, layer, bare), (x0, y0, _)) in enumerate(zip(rows, boxes)):
        opic = np.frombuffer(bytes(pngpic.ula_picture(bytes(o[:6912]))), np.uint8).reshape(192, 256, 3)
        bpic = np.array(np.frombuffer(bytes(pngpic.ula_picture(bytes(b[:6912]))), np.uint8).reshape(192, 256, 3))
        for (x, y), c in layer.items():
            bpic[y, x] = c
        marked = bpic.copy()
        for x, y in bare:
            marked[y, x] = (255, 0, 0)
        for k, pic in enumerate((opic, bpic, marked)):
            ax, ay = max(x0, 0), max(y0, 0)
            bx, by = min(x0 + w, 256), min(y0 + w, 192)
            left, top = k * (w + 4), n * (w + 6)
            out[top + ay - y0:top + by - y0, left + ax - x0:left + bx - x0] = pic[ay:by, ax:bx]
    big = out.repeat(scale, axis=0).repeat(scale, axis=1)
    with open(path, 'wb') as f:
        f.write(pngpic.png_bytes(big.tobytes(), wide * scale, tall * scale))


def moments_of(made, every=EVERY):
    """The build's sampled moments of a shownrun.Side -> [(frame, passes, screen, layer)], those with a figure on show"""
    out = []
    for k in range(0, len(made.frame), every):
        layer = made.layer(k) if made.sprites[k] else None
        if layer:
            out.append((int(made.frame[k]), int(made.passes[k]), made.screens[k].tobytes(), layer))
    return out


def compare(moments, orig, passes=True):
    """moments: moments_of(); orig: the original's shownrun.Side; passes: pair by the `Pace pass`, else by frames.
    -> dict(moments, judged, figures, share: hidden dots of all the figures' dots, places: the flagged ones, unsure: a text or None)
    and the picture's rows. A place is a room and a 32 x 32 square of it, flagged from MOMENTS moments on; the most there first."""
    from . import roomshown
    figs = dots_all = judged = hit = seen = 0
    cases, rooms = [], []
    look = roomshown.ids(np.frombuffer(b''.join(b for _, _, b, _ in moments), np.uint8).reshape(-1, 6912)) if moments else ()
    passes = passes and len(orig.frame) and orig.passes.max() > 0
    for m, (f, n, bscr, layer) in enumerate(moments):
        near = np.abs(orig.passes - n) <= NEAR_PASS if passes else np.abs(orig.frame - f) <= NEAR_FRAMES
        idx = np.flatnonzero(near)
        got = judge(bscr, layer, orig.screens[idx])
        judged += bool(got)
        for g in got:
            figs += 1
            dots_all += g['dots']
            hit += g['paint'][0]
            seen += g['paint'][1]
            for kind, pts in (('bare', g['bare']), ('colour kept', g['kept'])):
                if len(pts):
                    room = next((k for k, r in enumerate(rooms) if (look[r] == look[m]).mean() >= 0.8), None)
                    if room is None:
                        room = len(rooms)
                        rooms.append(m)
                    at = sum(p[0] for p in pts) // len(pts) // 32 * 32, sum(p[1] for p in pts) // len(pts) // 32 * 32
                    k = int(idx[g['at']])
                    cases.append(dict(kind=kind, room=room, at=at, frame=f, original=int(orig.frame[k]), n=len(pts), dots=g['dots'],
                                      row=(orig.screens[k].tobytes(), bscr, layer, pts)))
    paints = hit / seen if seen else 0.0
    cases = [c for c in cases if c['kind'] == 'bare' or paints >= PAINTS]
    places = {}
    for c in cases:
        places.setdefault((c['kind'], c['room'], c['at']), []).append(c)
    flagged = sorted((v for v in places.values() if len({c['frame'] for c in v}) >= MOMENTS), key=lambda v: -len(v))
    res = dict(moments=len(moments), judged=judged, figures=figs, paints=round(paints, 3),
               share=round(sum(c['n'] for v in flagged for c in v) / dots_all, 4) if dots_all else 0.0,
               places=[dict(kind=v[0]['kind'], room=v[0]['room'], x=v[0]['at'][0], y=v[0]['at'][1], moments=len({c['frame'] for c in v}),
                            share=round(sum(c['n'] for c in v) / sum(c['dots'] for c in v), 2),
                            frame=max(v, key=lambda c: c['n'])['frame'], original=max(v, key=lambda c: c['n'])['original']) for v in flagged],
               unsure=None if judged >= JUDGED else 'no sprite on show' if not moments else 'only %d of %d moments show the same picture on both sides' % (judged, len(moments)))
    return res, [max(v, key=lambda c: c['n'])['row'] for v in flagged[:6]]


def lines(res):
    """-> the finding as text, None without one"""
    if not res['places']:
        return None
    return 'the original hides part of a figure that our sprite shows whole: %s' % '; '.join(
        'room of frame %d near x %d y %d (%d moments, %d %% of the figure, %s)' % (
            p['frame'], p['x'] + 16, p['y'] + 16, p['moments'], 100 * p['share'], p['kind']) for p in res['places'][:5]) + (
        '; %d more places' % (len(res['places']) - 5) if len(res['places']) > 5 else '')


def selfcheck():
    """-> failures: made-up screens only, with a planted fault (a sprite over scenery the original shows in front)"""
    bad = []

    def put(scr, x, y):
        scr[ROWS[y] + x // 8] |= 0x80 >> (x & 7)
    scenery = bytearray(6912)
    scenery[6144:] = bytes([7]) * 768
    for y in range(40, 80):                       # a striped wall on the right
        for x in range(64, 96):
            if x % 4 < 2:
                put(scenery, x, y)
    fish = {(x, y) for x in range(52, 76) for y in range(50, 66)}
    layer = dict.fromkeys(fish, (255, 255, 0))
    shown = bytearray(scenery)
    for x, y in fish:
        if x < 64:
            put(shown, x, y)                      # the original: the wall hides the fish
    front = bytearray(shown)
    for x, y in fish:
        if x >= 64:
            front[ROWS[y] + x // 8] ^= 0x80 >> (x & 7)          # ... or the fish is drawn over it
    orig = lambda *s: np.frombuffer(b''.join(bytes(q) for q in s), np.uint8).reshape(len(s), 6912)
    got = judge(scenery, layer, orig(shown))
    if len(got) != 1 or got[0]['n'] < 100 or any(x < 64 for x, _ in got[0]['bare']):
        bad.append('hiddendots: a figure the wall hides not seen (%s)' % [g['n'] for g in got])
    for what, screens in (('drawn over the wall', orig(front)), ('one of two frames draws it', orig(scenery, front))):
        if any(g['n'] for g in judge(scenery, layer, screens)):
            bad.append('hiddendots: %s counted as hidden' % what)
    if judge(scenery, layer, orig(bytes([0xFF]) * 6912)):
        bad.append('hiddendots: another scene judged')
    lines = bytearray(scenery)
    for x, y in fish:                             # a masked figure over the wall: its inside cleared, its own lines drawn
        lines[ROWS[y] + x // 8] &= ~(0x80 >> (x & 7)) & 0xFF
        if x in (52, 75) or y in (50, 65) or x % 5 == 0:
            put(lines, x, y)
    if any(g['n'] for g in judge(scenery, layer, orig(lines))):
        bad.append('hiddendots: a filled inside between the figure\'s own lines counted as hidden')
    green = bytearray(scenery)                    # a figure XORed into scenery whose colours stay: every dot differs
    for y in range(6, 9):
        green[6144 + y * 32 + 8:6144 + y * 32 + 12] = bytes([7]) * 4
    for x, y in fish:
        green[ROWS[y] + x // 8] ^= 0x80 >> (x & 7)
        if x < 64:
            green[6144 + y // 8 * 32 + x // 8] = 6
    kept = judge(scenery, layer, orig(green))
    if len(kept) != 1 or len(kept[0]['kept']) < 100 or kept[0]['n'] or kept[0]['paint'][0] < 0.9 * kept[0]['paint'][1]:
        bad.append('hiddendots: the colours kept on busy scenery not seen (%s)' % [(len(g['kept']), g['paint']) for g in kept])
    held = bytearray(scenery)                     # an item the build leaves on its own screen under its sprite
    for x, y in fish:
        held[ROWS[y] + x // 8] = held[ROWS[y] + x // 8] & ~(0x80 >> (x & 7)) | (0x80 >> (x & 7) if x < 70 else 0)
    left = dict.fromkeys(((x, y) for x, y in fish if x < 70), (255, 255, 0))
    if any(g['n'] for g in judge(held, left, orig(held))):
        bad.append('hiddendots: an item on the build\'s own screen counted as hidden')
    if not own_picture(list(left), ink_shows(held)) or own_picture(list(fish), ink_shows(scenery)):
        bad.append('hiddendots: own_picture() wrong')
    floor = bytearray(6912)                       # legs over the clear half of a floor's cell, in the floor's colour
    floor[6144:] = bytes([7]) * 768
    for y in range(60, 64):
        for x in range(256):
            put(floor, x, y)
    legs = dict.fromkeys(((x, y) for x in range(50, 66) for y in range(44, 60)), (0, 255, 0))
    stood = bytearray(floor)
    for x, y in legs:
        put(stood, x, y)
    for c in range(5 * 32 + 6, 5 * 32 + 9):
        stood[6144 + c] = 4
    if any(len(g['kept']) for g in judge(floor, legs, orig(stood))):
        bad.append('hiddendots: legs that stand clear over a floor counted as hidden')
    plain = bytearray(6912)
    plain[6144:] = bytes([7]) * 768
    if any(g['n'] for g in judge(plain, layer, orig(plain))):
        bad.append('hiddendots: a filled figure over plain paper counted as hidden')
    return bad
