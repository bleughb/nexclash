"""Room changes as the player sees them: is a new room shown half done, in the last room's colours, or with figures it does not
have? Looks at every frame round each room change, original against build (shownrun.py). No knowledge of a game.

A cell of the build is *mixed* when its dots are one room's and its colours the other's, and *foreign* when it is neither the
original's old nor new cell; both only where the original never shows that cell round its own change. Cells under or beside our
figures are left out. A FAULT is GROUP mixed cells or more on show for LONGER frames than anything of that size lasts in the
original, or a figure of the old room that stands on in the new one where the original has none. Foreign cells that are not mixed are
told, not judged.
CANNOT SAY: no room change in the run, a change the original does not make at that point (the sides parted), a screen that moves
all the time, the tilemap, or a Layer 2 the model does not read."""
import numpy as np

from . import shownrun

SPAN = 30                       # frames: a picture is steady when it is the one of SPAN frames ago
CHANGE = 0.25                   # share of the inked cells that changes: another room
LEAST = 60                      # ... and at least so many cells
LONG = 250                      # frames a change may take; more is a moving screen
SAME = 0.6                      # share of the cells the change touches that are alike: the same room on both sides
MOVED = 0.7                     # share of the new picture's changed dots that the old one, moved along, has too: a scroll, no room
STOOD = 12                      # frames a room stands still before and after its change; else the screen moves
GROUP = 24                      # wrong cells at one frame from which it is seen
LONGER = 2                      # frames more than the original's own
SOLID = np.uint64(0xFFFFFFFFFFFFFFFF)


def cells(screens):
    """[n, 6912] -> (dots [n, 768] uint64, colours [n, 768] uint8), cells that look alike being equal: paper >= ink, no ink where
    none shows. FLASH is left out."""
    s = np.asarray(screens)
    bits = np.zeros((len(s), 768), np.uint64)
    for r in range(8):
        bits |= s[:, shownrun.CELL_BYTES[r]].astype(np.uint64) << np.uint64(56 - 8 * r)
    a = s[:, 6144:6912]
    ink, paper, bright = a & 7, a >> 3 & 7, a & 0x40
    turn = ink > paper
    bits = np.where(turn, ~bits, bits)
    ink, paper = np.where(turn, paper, ink), np.where(turn, ink, paper)
    bits = np.where(ink == paper, np.uint64(0), bits)
    ink = np.where(bits == 0, paper, ink)
    paper = np.where(bits == SOLID, ink, paper)
    bits = np.where(bits == SOLID, np.uint64(0), bits)
    bright = np.where((ink | paper) == 0, 0, bright)
    return bits, (ink | paper << 3 | bright).astype(np.uint8)


def ids(screens):
    """[n, 768] uint64: one number a look"""
    bits, col = cells(screens)
    with np.errstate(over='ignore'):
        h = (bits ^ (bits >> np.uint64(29))) * np.uint64(0xBF58476D1CE4E5B9) + (col.astype(np.uint64) + np.uint64(1)) * np.uint64(0x9E3779B97F4A7C15)
        return h ^ (h >> np.uint64(32))


def changes(look, bits):
    """[(first, last frame index of the change, index of the old room, of the new one)]: the picture differs from the one of SPAN frames ago"""
    n = len(look)
    if n <= SPAN:
        return []
    ink = (bits[SPAN:] != 0) | (bits[:-SPAN] != 0)
    differ = (look[SPAN:] != look[:-SPAN]).sum(axis=1)
    on = np.concatenate([np.zeros(SPAN, bool), (differ >= LEAST) & (differ >= CHANGE * np.maximum(ink.sum(axis=1), 1))])
    edges = np.flatnonzero(np.diff(np.concatenate([[0], on.astype(int), [0]])))
    out = []
    for a, b in zip(edges[::2], edges[1::2]):                   # on in [a, b)
        c = (int(a), int(max(b - 1 - SPAN, a)), int(a - SPAN), int(min(b, n - 1)))
        if out and c[0] <= out[-1][1] + 2 * SPAN:                # a picture that stood for a moment only, then the next one
            c = (out[-1][0], c[1] if b - a > 2 else out[-1][1], out[-1][2], c[3])
            out.pop()
        out.append(c)
    return [c for c in out if c[3] < n - 1]


def alike(a, b, use):
    """share of the cells `use` that look the same in both pictures"""
    return float((a == b)[use].mean()) if use.sum() >= LEAST // 4 else 0.0


def stands(look, c):
    """Did the pictures before and after the change stand still (a room), or was the screen on the move (a scroll)?"""
    a, b, far = max(c[2] - STOOD, 0), min(c[3] + STOOD, len(look) - 1), CHANGE * LEAST
    return (look[a] != look[c[2]]).sum() <= far and (look[b] != look[c[3]]).sum() <= far


def scrolled(old, new, turned):
    """Is the new picture the old one moved along (up to 40 dots one way)? Looked at in the cells that changed; -> bool"""
    keep = np.repeat(np.repeat(turned.reshape(24, 32), 8, axis=0), 8, axis=1)
    pic = [np.unpackbits(np.asarray(s)[shownrun.ROWS[:, None] + np.arange(32)], axis=1).astype(bool) for s in (old, new)]
    b, count = pic[1] & keep, int((pic[1] & keep).sum())
    here = int((pic[0] & b).sum())
    best = 0
    for d in range(-40, 41):
        if d:
            a, z = max(d, 0), min(d, 0)
            best = max(best, int((pic[0][a:192 + z] & b[-z:192 - a]).sum()), int((pic[0][:, a:256 + z] & b[:, -z:256 - a]).sum()))
    return count > 0 and best >= MOVED * count and best > 1.2 * here


def under(side, k, grow=1):
    """[768] bool: the cells under the figures of the k-th frame and those beside them"""
    got = np.zeros((24, 32), bool)
    x1, y1, x2, y2 = side.clip[k]
    for _, x, y, image in side.sprites[k]:
        if image:
            xs, ys = [p[0] for p in image], [p[1] for p in image]
            a, b, c, d = max(x + min(xs), x1), max(y + min(ys), y1), min(x + max(xs), x2), min(y + max(ys), y2)
            if a <= c and b <= d:
                got[max(b // 8 - grow, 0):d // 8 + 1 + grow, max(a // 8 - grow, 0):c // 8 + 1 + grow] = True
    return got.reshape(768)


def longest(counts):
    """-> (frames, index of the first) of the longest run of counts >= GROUP"""
    best, k = (0, None), 0
    while k < len(counts):
        j = k
        while j < len(counts) and counts[j] >= GROUP:
            j += 1
        if j - k > best[0]:
            best = j - k, k
        k = max(j, k + 1)
    return best


def _mix(bits, col, old, new):
    """[n, 768]: dots of one room under the colours of the other (or of the dots alone: a cell changed in one half only)"""
    obits, ocol, nbits, ncol = bits[0][old], col[0][old], bits[0][new], col[0][new]
    return (((bits[1] == nbits) & (col[1] == ocol)) | ((bits[1] == obits) & (col[1] == ncol))) & (obits != nbits) & (ocol != ncol)


class Raw:
    """a side's cells: look [n, 768], and dots and colours as the machine holds them"""

    def __init__(self, screens):
        self.look, self.bits = ids(screens), cells(screens)[0]
        b = np.zeros((len(screens), 768), np.uint64)
        for r in range(8):
            b |= screens[:, shownrun.CELL_BYTES[r]].astype(np.uint64) << np.uint64(56 - 8 * r)
        self.dots, self.colour = b, screens[:, 6144:6912] & 0x7F
        self.blank = self.bits == 0


def mixed(r, k0, k1, old, new):
    """[frames, 768] bool of side r (Raw) in [k0, k1): the dots of one of its rooms with the colours of the other"""
    d, c = r.dots[k0:k1], r.colour[k0:k1]
    od, oc, nd, nc = r.dots[old], r.colour[old], r.dots[new], r.colour[new]
    return (((d == nd) & (c == oc)) | ((d == od) & (c == nc))) & (oc != nc) & (r.look[k0:k1] != r.look[old]) & (r.look[k0:k1] != r.look[new])


def pairs(o, m, ochanges, mchanges, orig, made):
    """the original's change each of the build's belongs to: the same two rooms, nearest in passes; without one, a change into the
    same new room -> [(build's change, original's or None, the old room is the same too)]"""
    out = []
    for c in mchanges:
        turned = m.look[c[2]] != m.look[c[3]]                   # a panel that stays proves nothing
        hide_a, hide_b = under(made, c[2]), under(made, c[3])
        best = None
        for q in ochanges:
            use = (turned | (o.look[q[2]] != o.look[q[3]]))
            if alike(m.look[c[3]], o.look[q[3]], use & ~hide_b) < SAME:
                continue
            whole = alike(m.look[c[2]], o.look[q[2]], use & ~hide_a) >= SAME
            rank = not whole, abs(int(made.passes[c[0]]) - int(orig.passes[q[0]])), abs(int(made.frame[c[0]]) - int(orig.frame[q[0]]))
            if best is None or rank < best[0]:
                best = rank, q
        out.append((c, best and best[1], bool(best and not best[0][0])))
    return out


def strays(made, o, m, c, q):
    """[(frame index, sprite number, x, y)]: a figure that stands exactly as in the last picture of the old room while the new room
    is on show; the original has it there in its old room too, and nothing there in the new one."""
    out, was = [], {(n, x, y): image for n, x, y, image in made.sprites[c[2]] if image}
    was = {k: v for k, v in was.items() if any((n, x, y) == k and image == v for n, x, y, image in made.sprites[max(c[0] - 1, 0)])}
    end = min(q[3] + 1, len(o.look))
    for k in range(c[0], min(c[1] + SPAN, len(m.look))):
        if not was:
            break
        ink = ~(m.blank[k] & m.blank[c[3]]) & ~under(made, k)
        if (m.look[k] != m.look[c[3]])[ink].sum() > 0.1 * max(ink.sum(), LEAST):
            continue
        for n, x, y, image in made.sprites[k]:
            if was.get((n, x, y)) != image:
                continue
            on = np.zeros(768, int)
            for i, j in image:
                if 0 <= x + i < 256 and 0 <= y + j < 192:
                    on[(y + j) // 8 * 32 + (x + i) // 8] += 1
            on = np.flatnonzero(on >= 4)
            if len(on) and (o.look[q[2]][on] != m.look[c[2]][on]).mean() >= 0.5 and (o.look[q[1] + 1:end][:, on] == m.look[k][on]).all():
                out.append((k, n, x, y))
    return out


def judge(orig, made):
    """-> {'faults': [..], 'told': [..], 'unsure': [..], 'changes': n judged, 'cases': [(what, index of the build's frame, of the
    original's)]}"""
    res = dict(faults=[], told=[], unsure=[], changes=0, cases=[])
    if not len(orig.frame) or not len(made.frame):
        res['unsure'].append('a side never reached play')
        return res
    if made.why:
        res['unsure'].append(made.why)
        return res
    o, m = Raw(orig.screens), Raw(made.screens)
    oc, mc = changes(o.look, o.bits), changes(m.look, m.bits)
    turned = lambda c: m.look[c[2]] != m.look[c[3]]
    mc = [c for c in mc if turned(c).sum() >= LEAST // 4]            # a room drawn again as it was is no change
    why = {c: 'takes over %d frames' % LONG if c[1] - c[0] > LONG else 'stands less than %d frames before or after' % STOOD if not stands(m.look, c)
           else 'scrolls' if scrolled(made.screens[c[2]], made.screens[c[3]], turned(c)) else None for c in mc}
    moving = [c for c in mc if why[c]]
    if moving:
        res['unsure'].append('no rooms to compare at %d change(s): %s' % (len(moving), ', '.join('frame %d %s' % (made.frame[c[0]], why[c]) for c in moving[:4])))
    for c, q, whole in pairs(o, m, oc, [c for c in mc if c not in moving], orig, made):
        at = 'frame %d' % made.frame[c[0]]
        if q is None:
            res['unsure'].append('%s: a change of room the original does not make there (the two sides parted)' % at)
            continue
        res['changes'] += 1
        k0, k1 = max(c[0] - SPAN, 0), min(c[3] + SPAN, len(m.look))
        j0, j1 = max(q[0] - 2 * SPAN, 0), min(q[3] + 2 * SPAN, len(o.look))
        hide = np.array([under(made, k) for k in range(k0, k1)])
        shown = np.array([np.isin(m.look[k0:k1, i], o.look[j0:j1, i]) for i in range(768)]).T
        steady = (m.look[k0:k1] == m.look[c[2]]) | (m.look[k0:k1] == m.look[c[3]])
        foreign = ~shown & ~steady & ~hide
        mix = mixed(m, k0, k1, c[2], c[3]) & ~hide & ~shown
        theirs = mixed(o, j0, j1, q[2], q[3])
        own = longest(theirs.sum(axis=1))[0]
        got, first = longest(mix.sum(axis=1))
        if got >= own + LONGER:
            k = k0 + first
            res['faults' if whole else 'told'].append('%s: for %d frames up to %d cells show one room\'s dots in the other\'s colours (the original: %d frames)' % (
                'frame %d' % made.frame[k], got, int(mix[first:first + got].sum(axis=1).max()), own))
            res['cases'].append(('mixed', k + got // 2, q[3]))
        way = (o.look[j0:j1] != o.look[q[2]]) & (o.look[j0:j1] != o.look[q[3]])
        lasts, first = longest((foreign & ~mix).sum(axis=1))
        if lasts >= longest(way.sum(axis=1))[0] + LONGER:
            res['told'].append('frame %d: for %d frames up to %d cells look as in neither of the original\'s rooms' % (
                made.frame[k0 + first], lasts, int(foreign[first:first + lasts].sum(axis=1).max())))
            res['cases'].append(('foreign', k0 + first + lasts // 2, q[3]))
        left = strays(made, o, m, c, q) if whole else []
        when = sorted({k for k, _, _, _ in left})
        if len(when) >= LONGER:
            k, n, x, y = left[0]
            res['faults'].append('frame %d: for %d frames a figure of the old room stands in the new one, where the original has none (sprite %d at %d, %d)' % (
                made.frame[k], len(when), n, x, y))
            res['cases'].append(('stray', when[len(when) // 2], q[3]))
    if not res['changes'] and not res['unsure']:
        res['unsure'].append('no change of room in %d frames of play' % len(made.frame))
    return res


def picture(orig, made, cases, path):
    """original (the new room) | build at the frame, one row a case"""
    from . import pngpic
    pic = lambda b: np.array(np.frombuffer(bytes(pngpic.ula_picture(b)), np.uint8).reshape(192, 256, 3))
    rows = []
    for _, k, j in cases:
        b = pic(made.screens[k].tobytes())
        for (x, y), c in made.layer(k).items():
            if 0 <= x < 256 and 0 <= y < 192:
                b[y, x] = c
        rows += [np.concatenate([pic(orig.screens[j].tobytes()), np.full((192, 4, 3), 128, np.uint8), b], axis=1), np.full((4, 516, 3), 128, np.uint8)]
    out = np.concatenate(rows)
    with open(path, 'wb') as f:
        f.write(pngpic.png_bytes(out.tobytes(), 516, len(out)))


def selfcheck():
    """-> failures: two made-up rooms and a figure; the planted faults (late colours, a figure left standing) and the right builds"""
    bad, rng = [], np.random.RandomState(5)

    def room(cols):
        s = np.zeros(6912, np.uint8)
        s[:6144] = rng.randint(1, 255, 6144)
        s[6144:] = rng.choice(cols, 768)
        return s
    one, two, blank = room((0x46, 0x05)), room((0x02, 0x44)), np.zeros(6912, np.uint8)
    late = two.copy()
    late[6144:] = one[6144:]
    man = {(i, j): (255, 255, 255) for i in range(12) for j in range(16)}

    def side(parts, sprites=None):
        s = shownrun.Side()
        for scr, n, at in parts:
            for _ in range(n):
                s.frame.append(len(s.frame) + 100)
                s.passes.append(len(s.frame) // 3)
                s.raw.append(scr.tobytes())
                if sprites:
                    s.sprites.append([(5, at, 80, man)] if at is not None else [])
                    s.clip.append((0, 0, 255, 191))
        return s.done()

    def drawn(scr, x):                                          # the original: the figure in its screen
        s = scr.copy()
        for y in range(80, 96):
            s[shownrun.ROWS[y] + x // 8] = 0xFF
            s[shownrun.ROWS[y] + x // 8 + 1] = 0xF0
        return s
    orig = side([(drawn(one, 200), 60, None), (blank, 6, None), (drawn(two, 16), 60, None)])
    for what, parts, want in (
            ('a right build', [(one, 60, 200), (blank, 4, None), (two, 60, 16)], 0),
            ('one frame of late colours', [(one, 60, 200), (blank, 4, None), (late, 1, None), (two, 60, 16)], 0),
            ('two frames of late colours', [(one, 60, 200), (blank, 4, None), (late, 2, None), (two, 60, 16)], 1),
            ('late colours without a cleared screen', [(one, 60, 200), (late, 8, None), (two, 60, 16)], 1),
            ('a figure left standing', [(one, 60, 200), (blank, 4, 200), (two, 5, 200), (two, 60, 16)], 1),
            ('the new room drawn a few frames late', [(one, 75, 200), (blank, 9, None), (two, 60, 16)], 0)):
        got = judge(orig, side(parts, True))
        if len(got['faults']) != want or got['changes'] != 1:
            bad.append('roomshown: %s: %d fault(s) for %d, %d change(s): %s' % (what, len(got['faults']), want, got['changes'], got['faults'][:2]))
    slow = side([(one, 60, None), (late, 8, None), (two, 60, None)])
    if judge(slow, side([(one, 60, 200), (late, 8, None), (two, 60, 16)], True))['faults']:
        bad.append('roomshown: a change the original shows the same way is called a fault')
    three = room((0x43, 0x06))
    if not judge(orig, side([(one, 60, 200), (three, 60, 16)], True))['unsure'] or not judge(orig, side([(one, 120, 200)], True))['unsure']:
        bad.append('roomshown: a room the original never shows, or no change at all, is judged')
    along = np.zeros(6912, np.uint8)
    along[:6144][shownrun.ROWS[8:, None] + np.arange(32)] = one[shownrun.ROWS[:-8, None] + np.arange(32)]
    along[6144:] = one[6144:]
    if not scrolled(one, along, np.ones(768, bool)) or scrolled(one, two, np.ones(768, bool)):
        bad.append('roomshown: a scroll is a new room, or a new room a scroll')
    if [d for d in changes(ids(np.array([one] * 50)), cells(np.array([one] * 50))[0])]:
        bad.append('roomshown: a standing picture is a room change')
    sample = np.array([shownrun.as_screen(shownrun.classes(s.tobytes())) for s in (one, two)], dtype=object)
    if any((ids(np.frombuffer(b, np.uint8)[None]) != ids(s[None])).any() for b, s in zip(sample, (one, two))):
        bad.append('roomshown: a screen turned into colours and back looks different')
    return bad
