"""The player colour sheet of the A1 design question: one picture of THIS game, the original's moment beside the same moment
with the player in each colour offered (shared plumbing, no game in it).

The person making a conversion picks the player's colour; dark white is used when they pick none (owner, 2026-12-22). Which figure
is the player is never guessed: a person or helper points at it (`python tools/runner.py -d FOLDER player`, then with a frame and a
point: the box is found and the notes line printed), the notes say it, `- Player figure: frame N, X0,Y0-X1,Y1: <evidence>` (a frame of the run's
recording, or, `frame N by keys`, of the snapshot played with the start keys and moves; the box fits the figure on every side), or `not told: <why>`, and then the question goes without a sheet. A sketch from
the original's screens, not a build. It is a picture of the game: it stays in the run folder, never in this repository.
"""
import json
import os
import re

from . import figmask, figoutline, looksbs, playercolour

NOTE_KEY = '- Player figure:'
PNG, JSON, FRAMES = 'player_colours.png', 'player_colours.json', 'player_frames.png'
LEAST = 9                    # figure pixels needed to draw it
FIT = 2                      # the figure found must reach this near every side of the box the notes give
SURE = 0.15                  # of the box: more pixels the other moments disagree on (the figure, or another, stands there too) are no scenery
ROOM = 0.75                  # attribute cells alike for another moment to be the same room
AWAY = (-600, -300, -150, -80, -40, 40, 80, 150, 300, 600)      # frames from the moment where the scenery alone may show
SCROLL = (4, 8, 12, 16, 20, 24, 30, 36, 50, 60, 70, 90, 100, 110, 120, 180, 220, 260, 350, 400, 450, 500)     # more, both ways: a view that scrolls
REACH = (112, 64)            # pixels right / left and up / down a scrolled moment may lie away
MARGIN = 12                  # pixels round the box that must be the same scenery, moved
SAME = .17                   # of the rarer of ink and paper there: more pixels unlike, and a moment is not that scenery
FEW = .02                    # of all of them: a nearly plain view (dots, a line) may be less alike, as long as the pixels unlike are this few
MERGED = .15                 # of the figure: more scenery of its own ink than this against it, and its edge cannot be told
ENOUGH = 9                   # moments that show the scenery: no more are looked for
LINES = .25                  # of a black-drawn figure: more paper than this shut in by its lines is its body (line art), less: gaps in a silhouette
OTHERS = 4                   # colours offered beside dark white and the game's own
LIGHTER = 45                 # least brightness difference (0-255) from what is right round the player
APART = 110                  # least RGB distance from the scene's colours for a colour that stands out
PATTERN = .25                # of the box's neighbour pairs differ in the scenery behind it: a patterned (dithered) field
SPECKS = .25                 # single pixels and single-pixel holes to each pixel found: on such a field half the figure matches by chance
PLAY = 2600                  # frames of play when the keys stand in for a recording
EARLY = 15000                # the frames to point at come from the recording's first five minutes
CROP, ZOOM, COLS = (112, 80), 4, 3


def where(notes):
    """The notes' player figure line -> ((frame, box, by keys), evidence) or (None, why there is no sheet)."""
    for line in (notes or '').splitlines():
        if line.startswith(NOTE_KEY):
            v = line[len(NOTE_KEY):].strip()
            m = re.match(r'(?i)frame\s+(\d+)(\s+by keys)?\s*,\s*(\d+)\s*,\s*(\d+)\s*-\s*(\d+)\s*,\s*(\d+)\s*:\s*(.+)$', v)
            if m and len(m.group(7).split()) >= 3 and '<' not in m.group(7):
                x0, y0, x1, y1 = (int(m.group(i)) for i in (3, 4, 5, 6))
                if x0 < x1 <= 255 and y0 < y1 <= 191:
                    return (int(m.group(1)), (x0, y0, x1, y1), bool(m.group(2))), m.group(7).strip()
            if re.match(r'(?i)not told\s*:', v):
                return None, 'the notes say the player\'s figure cannot be told (%s)' % v.split(':', 1)[1].strip()
            return None, '`%s %s` is not read (frame N, X0,Y0-X1,Y1: <evidence>)' % (NOTE_KEY, v)
    return None, 'the notes do not say which figure is the player (`%s frame N, X0,Y0-X1,Y1: <evidence>`)' % NOTE_KEY


def missing(notes):
    """At A1: the notes have no readable player figure line -> how to get one, or None (they have, or there is no player figure)."""
    at, why = where(notes)
    if at or 'cannot be told' in why or playercolour.setting(notes)[0] == 'none':
        return None
    return why + ('. `python tools/runner.py -d FOLDER player` draws frames of the recording (none: of the start keys and moves); find the figure the keys move, then the same with '
                  'FRAME X,Y (a point on it, where it is clear of others and of detail) prints the line; look at the sheet `check` makes: the whole player '
                  'and nothing else in the new colour, or take another frame. `%s not told: <why>` only where the frames do not show who it is' % NOTE_KEY)


def _bit(scr, x, y):
    return scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] >> (7 - (x & 7)) & 1


def _pair(scr, x, y):
    """(ink, paper) of the pixel's cell, as (colour 0-7, bright)."""
    a = scr[6144 + (y >> 3) * 32 + (x >> 3)]
    return (a & 7, a >> 6 & 1), (a >> 3 & 7, a >> 6 & 1)


def _rgb(c):
    return looksbs.STD[c[0] + 8 * c[1]]


def _lum(c):
    return .3 * c[0] + .59 * c[1] + .11 * c[2]


class Moments(list):
    """The original's other screens at AWAY; more: those at SCROLL too, looked at only when the view may scroll."""
    more = ()


def _rows(scr):
    """The screen's pixel rows as ints, the left pixel the highest bit."""
    return [int.from_bytes(scr[(k := ((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2)):k + 32], 'big') for y in range(192)]


def scrolled(scr, more, box, same=SAME, few=1):
    """For a player who stays where he is while the world scrolls under him: the scenery behind the box, from moments that show it
    elsewhere. Each moment is laid over this one where the pixels round the box (MARGIN) agree best; it counts when no more than
    `same` of the rarer kind and `few` of all are unlike, and it lies a whole box away, so its own player is not over the place.
    Rows that do not move with the view (a panel) are left out. -> {pixel: [bits]}, {} when no moment counts."""
    x0, y0, x1, y1 = box
    a0, b0, a1, b1 = max(0, x0 - MARGIN), max(0, y0 - MARGIN), min(255, x1 + MARGIN), min(191, y1 + MARGIN)
    wide = (1 << (a1 - a0 + 1)) - 1
    cut = lambda row: row >> (255 - a1) & wide                                                  # noqa: E731
    here = {y: cut(v) for y, v in enumerate(_rows(scr)) if b0 <= y <= b1}
    films = [_rows(o) for o in dict.fromkeys(bytes(o[:6144]) for o in more) if o != bytes(scr[:6144])]
    films = [f for f in films if any(cut(f[y]) != here[y] for y in here if not y0 <= y <= y1)]
    hole = ((1 << (x1 - x0 + 1)) - 1) << (a1 - x1)
    keep = {y: wide & ~hole if y0 <= y <= y1 else wide for y in here}
    keep = {y: k for y, k in keep.items() if 2 * sum(not (cut(f[y]) ^ here[y]) & k for f in films) <= len(films)}
    mine = {y: here[y] & keep[y] for y in keep}
    total, light = sum(k.bit_count() for k in keep.values()), sum(m.bit_count() for m in mine.values())
    limit = min(same * min(light, total - light), few * total)
    if limit < 1:
        return {}                                                # plain: any place would fit it
    probe, votes = sorted(keep)[::max(1, len(keep) // 8)], {}
    for rows in films:
        best = None
        for dx in range(max(-REACH[0], -a0), min(REACH[0], 255 - a1) + 1):
            sh = 255 - a1 - dx
            for dy in range(max(-REACH[1], -b0), min(REACH[1], 191 - b1) + 1):
                if abs(dx) <= x1 - x0 and abs(dy) <= y1 - y0 or sum(((rows[y + dy] >> sh ^ mine[y]) & keep[y]).bit_count() for y in probe) > limit:
                    continue
                off = sum(((rows[y + dy] >> sh ^ mine[y]) & keep[y]).bit_count() for y in keep)
                if off <= limit and (best is None or (off, abs(dx) + abs(dy)) < best[0]):
                    best = (off, abs(dx) + abs(dy)), dx, dy
        if best:
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    votes.setdefault((x, y), []).append(rows[y + best[2]] >> (255 - x - best[1]) & 1)
            if len(votes[x0, y0]) == ENOUGH:
                break
    return votes


def _behind(scr, others, box):
    """The scenery scrolled() finds behind the box -> (a function of the pixel, whether the view is only nearly plain there), or
    (None, False): fewer than two moments show it, or they disagree on more than SURE of the box."""
    films = [*others, *getattr(others, 'more', ())]
    for same, few, least in ((SAME, 1, 2), (.5, FEW, 3)):
        votes = scrolled(scr, films, box, same, few)
        n = len(next(iter(votes.values()), ()))
        if n < least or sum(min(sum(v), n - sum(v)) * 5 > n for v in votes.values()) > SURE * len(votes):
            continue
        ink = sum(2 * sum(v) > n for v in votes.values())
        if few == 1 or min(ink, len(votes) - ink) <= .05 * len(votes):
            return (lambda p: 2 * sum(votes[p]) > n if p in votes else _bit(scr, *p)), few < 1      # noqa: B023 - used before the next round
    return None, False


def _whole(pts):
    """The largest joined part (corners join): the specks of a nearly plain view left out."""
    left, best = set(pts), set()
    while left:
        todo = [left.pop()]
        part = set(todo)
        while todo:
            x, y = todo.pop()
            new = {(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)} & left
            left -= new
            part |= new
            todo += new
        best = max(best, part, key=len)
    return best


def _shut_in(mine, box):
    """The paper inside the box that the figure's lines shut in, a gap of one pixel in a line (hair, a sleeve) being shut: what a
    2 x 2 brush from outside does not reach, but for the odd corner."""
    x0, y0, x1, y1 = box
    clear = lambda x, y: x0 - 2 <= x <= x1 + 1 and y0 - 2 <= y <= y1 + 1 and not {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)} & mine     # noqa: E731
    seen, todo, out = {(x0 - 2, y0 - 2)}, [(x0 - 2, y0 - 2)], set()
    while todo:
        x, y = todo.pop()
        out |= {(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)}
        for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if q not in seen and clear(*q):
                seen.add(q)
                todo.append(q)
    left = {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)} - out - mine
    sealed, open_ = set(), {(x, y) for x, y in left if {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & out}
    while left:                                                  # part by part: one that touches the outside is a corner unless it is large
        todo, part = [left.pop()], set()
        while todo:
            x, y = todo.pop()
            part.add((x, y))
            new = {(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & left
            left -= new
            todo += new
        if not part & open_ or len(part) >= 3 * len(part & open_) and len(part) >= LEAST:
            sealed |= part
    return sealed


def _mixed(scenery, mine, box):
    """The figure found is mixed with a patterned field: the scenery changes from pixel to pixel and what differs from it is
    full of single pixels and holes. A dithered figure on a plain ground, or a plain one on bricks, is not."""
    x0, y0, x1, y1 = box
    busy = sum(scenery((x, y)) != scenery((x + 1, y)) for x in range(x0, x1) for y in range(y0, y1 + 1))
    if busy < PATTERN * (x1 - x0) * (y1 - y0 + 1):
        return False
    near = lambda x, y: ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1))                       # noqa: E731
    specks = sum(1 for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)
                 if ((x, y) in mine and not any(q in mine for q in near(x, y)))
                 or ((x, y) not in mine and all(q in mine for q in near(x, y))))
    return specks >= SPECKS * len(mine)


def figure(scr, others, box):
    """The player's pixels at this moment: what differs, inside the box, from the scenery (the same place at other moments of the
    room; with none, one plain background round the box; or the same scenery scrolled elsewhere: scrolled()). -> (body pixels, its light pixels, None) or (None, None, why not): a part
    of a figure, or scenery with it, is refused, never drawn."""
    x0, y0, x1, y1 = box
    pts = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
    rim = [(x, y) for x in range(max(0, x0 - 2), min(256, x1 + 3)) for y in range(max(0, y0 - 2), min(192, y1 + 3))
           if not (x0 <= x <= x1 and y0 <= y <= y1)]
    room = [o for o in _room(scr, others) if sum(_bit(o, *p) == _bit(scr, *p) for p in rim) >= .9 * len(rim)]
    tries, loose, merged, mixed = [], None, False, False
    if len({_bit(scr, *p) for p in rim}) == 1:
        plain = _bit(scr, *rim[0])
        tries.append(lambda p: plain)
    if len(room) >= 3 and sum(min(n, len(room) - n) * 5 > len(room) for n in (sum(_bit(o, *p) for o in room) for p in pts)) <= SURE * len(pts):
        tries.append(lambda p: 2 * sum(_bit(o, *p) for o in room) > len(room))      # the moments agree on what is behind it
    for scenery in tries + [None]:
        specks = scrolls = False
        if scenery is None:                                      # last, as it takes seconds: the view may scroll
            scenery, specks = _behind(scr, others, box)
            if scenery is None:
                break
            scrolls = True
        mine = {p for p in pts if _bit(scr, *p) != scenery(p)}
        mine = _whole(mine) if specks else mine
        if len(mine) < LEAST or len(mine) > .95 * len(pts):
            continue
        xs, ys = [p[0] for p in mine], [p[1] for p in mine]
        if min(xs) - x0 > FIT or x1 - max(xs) > FIT or min(ys) - y0 > FIT or y1 - max(ys) > FIT:
            loose = (min(xs), min(ys), max(xs), max(ys)) if scrolls else None
            continue
        if scrolls:
            ink = 2 * sum(_bit(scr, *p) for p in mine) > len(mine)
            near = {(x + i, y + j) for x, y in mine for i in (-1, 0, 1) for j in (-1, 0, 1)}
            if sum(_bit(scr, *p) == ink for p in near & set(pts) - mine) > MERGED * len(mine):
                merged = True
                continue
        if _mixed(scenery, mine, box):
            mixed = True
            continue
        w, h = x1 - x0 + 1, y1 - y0 + 1
        body = {(x + x0, y + y0) for x, y in figmask.body_masks([(w, h, {(x - x0, y - y0) for x, y in mine})])[0].body}
        shown = lambda p: _rgb(_pair(scr, *p)[1 - _bit(scr, *p)])                             # noqa: E731
        paler = lambda p: _lum(shown(p)) > _lum(_rgb(_pair(scr, *p)[_bit(scr, *p)]))          # noqa: E731 - the lighter colour of its cell
        shut = _shut_in(mine, box)
        if len(shut) > LINES * len(mine | shut) and 2 * sum(map(paler, mine)) < len(mine):     # line art: what its dark lines shut in is body,
            return mine | shut, set(filter(paler, mine | shut)), None                         # the lines stay black
        light = {p for p in mine if _lum(shown(p)) > 0}
        if len(light) * 2 > len(mine):                           # drawn in its own colour: those pixels take the new one
            return body, light, None
        light = set()                                            # drawn in black: what it leaves light does
        for p in body:
            ink, paper = (_lum(_rgb(c)) for c in _pair(scr, *p))
            if (ink > paper) == bool(_bit(scr, *p)):
                light.add(p)
        if len(light) < .15 * len(body):                         # a dark silhouette: its body takes the colour
            light = body - light
        return body, light, None
    if mixed:
        return None, None, ('the player mixes with the patterned field behind him there (the picture would be specks): give a frame where a plainer '
                            'part is behind him')
    if merged:
        return None, None, ('the scenery behind the player there has his own ink against his edge: give a frame where a plainer part of the '
                            'view is behind him')
    if loose:
        return None, None, ('the box is loose or holds more than the player: what stands apart from the scenery in it is %d,%d-%d,%d; look whether '
                            'that is the whole player, and write that box' % loose)
    return None, None, ('the figure in the box does not stand apart from the scenery at that frame: give one where the player has '
                        'moved within the room, and a box that fits the whole figure')


def _room(scr, others):
    return [o for o in others if sum(o[6144 + i] == scr[6144 + i] for i in range(768)) >= ROOM * 768]


def locate(scr, others, at, reach=32):
    """The box of the figure at a point someone took for the player: the joined pixels (gaps of up to 2) there that are not
    scenery, taken only when figure() finds a whole figure in it. -> (box, None) or (None, why)."""
    px, py = at
    win = [(x, y) for x in range(max(0, px - reach), min(256, px + reach + 1)) for y in range(max(0, py - reach), min(192, py + reach + 1))]
    room, found, why = _room(scr, others), [], 'nothing but scenery within 6 pixels of that point'
    for scenery in ([lambda p: 2 * sum(_bit(o, *p) for o in room) > len(room)] if len(room) >= 3 else []) + [lambda p: 0, lambda p: 1, (12, 16), (18, 18), (18, 26), (24, 34)]:
        edge = None
        if isinstance(scenery, tuple):                           # the view may scroll: boxes round the point, the least first
            if found:
                break
            edge = (max(0, px - scenery[0]), max(0, py - scenery[1]), min(255, px + scenery[0]), min(191, py + scenery[1]))
            scenery = _behind(scr, others, edge)[0]
            if scenery is None:
                continue
        left = {p for p in win if _bit(scr, *p) != scenery(p)}
        near = min(left, key=lambda p: max(abs(p[0] - px), abs(p[1] - py)), default=None)
        if near is None or max(abs(near[0] - px), abs(near[1] - py)) > 6:
            continue
        got, todo = {near}, [near]
        while todo:
            x, y = todo.pop()
            new = {(x + i, y + j) for i in range(-3, 4) for j in range(-3, 4)} & left - got
            got |= new
            todo += new
        box = (min(p[0] for p in got), min(p[1] for p in got), max(p[0] for p in got), max(p[1] for p in got))
        if edge and any(abs(a - b) <= 2 for a, b in zip(box, edge)):
            why = 'the figure there is larger than what could be told from the scenery'
            continue
        body, _, why = figure(scr, others, box)
        if body is not None and max(box[2] - box[0], box[3] - box[1]) < 2 * reach - 2:
            found.append(box)
        why = why or 'the figure there runs into the scenery round it'
    if found:                                                    # the least of them: a larger one has a platform it stands on
        return min(found, key=lambda b: (b[2] - b[0]) * (b[3] - b[1])), None
    return None, why


def frames_sheet(z80, source, out, n=12):
    """N moments of the source (_shots(); a schedule: from the end of its start keys) with their frame numbers and a pixel scale, to point at the player. -> [frames]"""
    from PIL import Image, ImageDraw
    from .simrun import rzx_frames
    if isinstance(source, list):
        first = source[-(PLAY + 700) // 60][0] if len(source) >= (PLAY + 700) // 60 else 0
        want = [first + PLAY * (k + 1) // (n + 1) for k in range(n)]
    else:
        total = min(rzx_frames(source)[0], EARLY)
        want = [max(1, total // (n + 1)) * (k + 1) for k in range(n)]
    shots = sorted(_shots(z80, source, want).items())
    w, h, font = 2 * 256 + 40, 2 * 192 + 44, _font(14)
    im = Image.new('RGB', (3 * w, (len(shots) + 2) // 3 * h), (28, 28, 28))
    d = ImageDraw.Draw(im)
    for k, (f, scr) in enumerate(shots):
        x, y = k % 3 * w + 32, k // 3 * h + 38
        im.paste(Image.frombytes('RGB', (256, 192), bytes(looksbs.ula_picture(scr))).resize((512, 384), 0), (x, y))
        d.text((x, y - 37), 'frame %d' % f, fill='white', font=font)
        for v in range(0, 256, 32):
            d.text((x + 2 * v, y - 18), '|%d' % v, fill=(170, 170, 170), font=font)
            if v < 192:
                d.text((x - 30, y + 2 * v - 2), '%3d-' % v, fill=(170, 170, 170), font=font)
    im.save(out)
    return [f for f, _ in shots]


def drawn_in(scr, light):
    """The one colour the original shows the player's light pixels in at this moment, or None: black, or several (its cells'
    colours). A black figure's are the paper round it, which choices() leaves out."""
    n = {}
    for p in light:
        c = _pair(scr, *p)[1 - _bit(scr, *p)]
        n[c] = n.get(c, 0) + 1
    top = max(n, key=n.get, default=None)
    return top if top and _lum(_rgb(top)) > 0 and n[top] >= .8 * len(light) else None


def choices(scr, box, own=None, now=None):
    """The colours offered: [{n, ink, bright, name, why}], 1 always dark white, 2 the game's own: its fixed one (own: (ink, bright))
    or else the one the original shows here (now), then up to OTHERS that stand out: a hue apart from the papers and inks round the
    player and from each other, and a brightness apart from what is right round it (blue on black is another hue, and hard to see)."""
    x0, y0, x1, y1 = box
    scene, near, count = {}, {}, 0
    for y in range(max(0, y0 - 16), min(192, y1 + 17), 8):
        for x in range(max(0, x0 - 16), min(256, x1 + 17), 8):
            if x0 >> 3 <= x >> 3 <= x1 >> 3 and y0 >> 3 <= y >> 3 <= y1 >> 3:
                continue                                            # its own cells hold its own colour
            bits = {_bit(scr, (x & ~7) + i, (y & ~7) + j) for i in range(8) for j in range(8)}
            for c in [c for c, on in zip(_pair(scr, x, y), (1, 0)) if on in bits]:      # an empty cell's ink is not seen
                scene[_rgb(c)] = scene.get(_rgb(c), 0) + 1
    for x in range(max(0, x0 - 6), min(256, x1 + 7)):
        for y in range(max(0, y0 - 6), min(192, y1 + 7)):
            if not (x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1):
                c = _rgb(_pair(scr, x, y)[1 - _bit(scr, x, y)])
                near[c], count = near.get(c, 0) + 1, count + 1
    scene = [c for c, n in scene.items() if n >= 3]
    near = [c for c, n in near.items() if n >= .2 * count]
    now = now if now and _rgb(now) not in near else None
    far = lambda a, b: sum((i - j) ** 2 for i, j in zip(a, b)) ** .5                          # noqa: E731
    apart = lambda c, seen: min([far(_rgb(c), s) for s in seen] or [999])                     # noqa: E731
    seen_well = lambda c: all(abs(_lum(_rgb(c)) - _lum(s)) >= LIGHTER for s in near)          # noqa: E731
    clear = lambda c: apart(c, scene) >= APART and seen_well(c)                               # noqa: E731
    white = (playercolour.DARK_WHITE, 0)
    out = [(white, 'the default' + (', as in the original here' if now == white else ''))]
    if own and own != white:                                        # the original's own colour is the default (owner, 2026-12-26)
        out = [(own, 'the default, judged for this game' if isinstance(own, playercolour.Judged) else "the default, the game's own colour"), (white, 'as a player with no colour of its own')]
    elif now and now != out[0][0]:
        out.append((now, 'as in the original here'))
    left, most = [(i, b) for b in (1, 0) for i in range(1, 8)], len(out) + OTHERS
    while len(out) < most:
        left = [c for c in left if clear(c) and apart(c, [_rgb(o[0]) for o in out]) >= APART / 2]
        if not left:
            break
        best = max(left, key=lambda c: min(apart(c, scene), 2 * apart(c, [_rgb(o[0]) for o in out])))
        out.append((best, 'stands out here'))
    return [{'n': k + 1, 'ink': c[0], 'bright': c[1], 'name': playercolour.name(c),
             'why': why + ('' if clear(c) else ', hard to see here' if not seen_well(c) else ', close to this scene\'s colours')}
            for k, (c, why) in enumerate(out)]


def outline_colour(notes):
    """The colour the notes' `- Figure outline:` line gives, as RGB: a colour name that stands on its own between commas; black when
    it names none; None for `none`."""
    kind, why = figoutline.setting(notes or '')
    if kind == 'none':
        return None
    for part in re.split(r'[,:;]\s*', why or ''):
        m = re.match(r'(?i)(dark |bright )?(black|blue|red|magenta|green|cyan|yellow|white)(?=$|[.(]| \(| for )', part.strip())
        if m:
            ink = ('black', 'blue', 'red', 'magenta', 'green', 'cyan', 'yellow', 'white').index(m.group(2).lower())
            return _rgb((ink, int((m.group(1) or '').strip().lower() == 'bright')))
    return (0, 0, 0)


def picture(scr, body=None, light=(), colour=None, edge=(0, 0, 0)):
    """The moment as an RGB picture; with a colour: the player's body solid, its light pixels in it, a 1-pixel outline in the edge's
    colour (None: none). A black one is not drawn round lines that are black already: they are the figure's edge."""
    pic = looksbs.ula_picture(scr)
    if body is None:
        return bytes(pic)
    body = set(body)
    ring = set() if edge is None else figoutline.outline(light if edge == (0, 0, 0) else body) - body
    layer = {p: edge for p in ring if 0 <= p[0] < 256 and 0 <= p[1] < 192}
    layer.update(dict.fromkeys(body, (0, 0, 0)))
    layer.update({p: _rgb(colour) for p in light})
    return bytes(looksbs.draw_layer(pic, layer))


def _font(size, fonts=None):
    """Pillow's own font at a size; before Pillow 10.1 it has one size only and takes none (requirements.txt allows 9)."""
    if fonts is None:
        from PIL import ImageFont as fonts
    try:
        return fonts.load_default(size)
    except TypeError:
        return fonts.load_default()


def draw(scr, box, body, light, offered, out, edge=(0, 0, 0)):
    """Write the sheet: the original first, then one tile a colour, numbered."""
    from PIL import Image, ImageDraw
    w, h = CROP
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    x0, y0 = max(0, min(256 - w, cx - w // 2)), max(0, min(192 - h, cy - h // 2))
    big, small = _font(20), _font(15)
    tiles = [('The original', '', picture(scr))]
    tiles += [('%d  %s' % (c['n'], c['name']), c['why'], picture(scr, body, light, (c['ink'], c['bright']), edge)) for c in offered]
    tw, th, top = w * ZOOM + 12, h * ZOOM + 40, 44
    im = Image.new('RGB', (COLS * tw + 12, top + (len(tiles) + COLS - 1) // COLS * th), (28, 28, 28))
    d = ImageDraw.Draw(im)
    d.text((12, 11), 'Which colour for the player? Answer like "player colour %d". 1 is used if you do not say. (A sketch, not a build.)' % min(3, len(offered)), fill='white', font=big)
    for k, (title, why, pic) in enumerate(tiles):
        x, y = 12 + k % COLS * tw, top + k // COLS * th
        d.text((x, y), title, fill='white', font=big)
        d.text((x + 8 + d.textlength(title, font=big), y + 5), why, fill=(170, 170, 170), font=small)
        im.paste(Image.frombytes('RGB', (256, 192), pic).crop((x0, y0, x0 + w, y0 + h)).resize((w * ZOOM, h * ZOOM), 0), (x, y + 27))
    im.save(out)


def schedule(start, moves):
    """With no recording: the start keys, then the moves in turn, as a key schedule. start: the notes' `Pace start` or what A0
    found (`1 then 1 25`: held 25 frames; `wait 150, N then Y`); `none`: the snapshot is in play. moves: `9,0`, or A0's inputs.
    -> ([(first, last, keys)], the frame play begins) or (None, why not)."""
    from . import pacerun
    from .simrun import KEYNAMES, parse_keys
    text = (start or '').strip()
    if not text or text.lower().startswith('none detected'):
        return None, 'the start keys are not known (no `Pace start` line, none found by A0)'
    at, out = 5, []
    try:
        if pacerun.SCHEDULE.match(text):
            out = [(a, a if b is None else b, k) for a, b, k in parse_keys(text)]
        elif not re.match(r'(?i)none\b', text):
            for step in re.split(r'\s+then\s+|\s*,\s*', text):
                words = step.upper().split()
                if words[0] == 'WAIT':
                    at += int(words[1])
                    continue
                hold = int(words.pop()) if len(words) > 1 and int(words[-1] if words[-1].isdigit() else 0) > 9 else 5
                keys = set('+'.join(words).split('+'))
                if keys - KEYNAMES:
                    raise ValueError(step)
                out.append((at, at + hold - 1, keys))
                at += hold + 30
    except (ValueError, IndexError):
        return None, 'the start keys "%s" are not read' % text
    begin = max([b + 1 for _, b, _ in out] or [0])
    names = [k for k in re.split(r'[\s,]+', re.sub(r'\(.*', '', moves or '').upper()) if k in KEYNAMES] or pacerun.KEYS.split(',')
    out += [(begin + 60 * k, begin + 60 * k + 44, {names[k % len(names)]}) for k in range((PLAY + 700) // 60)]
    return out, begin


def _shots(z80, source, want):
    """The original's screens at these frames. source: a recording's path, or a key schedule (schedule())."""
    from .preview import Preview
    from .simrun import run
    pv, last = Preview(want, None, None), max(want) + 1
    if isinstance(source, list):
        run(z80, None, pv, frames=last, keys=source)
    else:
        run(z80, [source], pv, frames=last, stop=last)
    return {f: bytes(x[1]) for f, x in ((x[0], x) for x in pv.shots)}


def screens(z80, source, frame):
    """The original at the frame and at AWAY from it, in the simulator. -> (its screen or None, [the others])."""
    away = [frame + d for d in AWAY if frame + d > 0]
    more = [frame + d for k in SCROLL for d in (k, -k) if frame + d > 0]
    got = _shots(z80, source, sorted({frame, *away, *more}))
    others = Moments(got[f] for f in away if f in got)
    others.more = [got[f] for f in more if f in got]
    return got.get(frame), others


def line(frame, box, keys=False):
    """The notes line for a figure found; its evidence is left to whoever pointed at it."""
    return '%s frame %d%s, %d,%d-%d,%d: <how you know it is the player>' % ((NOTE_KEY, frame, ' by keys' if keys else '') + tuple(box))


def make(notes, z80, source, folder, take=screens):
    """Write FOLDER/player_colours.png and .json. source(by keys) -> (a recording's path or a key schedule, None) or (None, why).
    -> (the .png's path, None) or (None, why there is no sheet)."""
    at, why = where(notes)
    if at is None:
        return None, why
    frame, box, keys = at
    rzx, why = source(keys)
    if rzx is None:
        return None, why
    own = playercolour.setting(notes)[0]
    own = own if isinstance(own, tuple) and own[0] != 'chosen' else None
    png, js = os.path.join(folder, PNG), os.path.join(folder, JSON)
    edge = outline_colour(notes)
    key = [frame, list(box), list(own or ()) + ['judged'] * isinstance(own, playercolour.Judged), 'sheet 2', list(edge or ()), str(z80), str(rzx if isinstance(rzx, str) else [(a, b, sorted(k)) for a, b, k in rzx])]
    try:
        if json.load(open(js, encoding='utf-8')).get('key') == key and os.path.exists(png):
            return png, None
    except (OSError, ValueError, AttributeError):
        pass
    scr, others = take(z80, rzx, frame)
    if scr is None:
        return None, 'the recording has no frame %d' % frame
    body, light, why = figure(scr, others, box)
    if body is None:
        return None, why
    offered = choices(scr, box, own, drawn_in(scr, light))
    os.makedirs(folder, exist_ok=True)
    draw(scr, box, body, light, offered, png, edge)
    with open(js, 'w', encoding='utf-8') as f:
        json.dump({'key': key, 'choices': offered}, f, indent=1)
    return png, None


def offered(folder):
    """The colours of the sheet in the folder, [] without one."""
    try:
        return json.load(open(os.path.join(folder, JSON), encoding='utf-8'))['choices']
    except (OSError, ValueError, KeyError, TypeError):
        return []


def selfcheck():
    """A made-up room (a brick floor, cyan paper) with a walking figure: found, drawn, offered; and every way it cannot be told."""
    import tempfile
    bad = []
    want = lambda ok, why: ok or bad.append('playersheet: ' + why)                            # noqa: E731
    man = {(x, y) for x in range(12) for y in range(20) if y < 13 or not 4 <= x < 8}           # legs apart

    def room(at=None, attr=0x28):
        scr = bytearray(6144) + bytearray([attr]) * 768
        pts = {(x, y) for x in range(256) for y in range(120, 192) if (x + 4 * (y // 8 % 2)) % 8 and y % 8}
        pts |= {(x + at[0], y + at[1]) for x, y in man} if at else set()
        for x, y in pts:
            scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 128 >> (x & 7)
        return bytes(scr)
    scr, box = room((80, 98)), (80, 98, 91, 117)
    others = [room((80 + d, 98)) for d in (-60, -30, 30, 60)]
    body, light, why = figure(scr, others, box)
    want(why is None and body == {(x + 80, y + 98) for x, y in man}, 'the figure was not found: %s' % why)
    inside = room((80, 125))
    got = figure(inside, [room((80 + d, 98)) for d in (-60, -30, 30)], (80, 125, 91, 144))
    want(got[0] is None or got[0] <= {(x + 80, y + 125) for x, y in man}, 'scenery drawn as the player')
    want(figure(scr, [scr] * 4, (80, 90, 120, 117))[0] is None and figure(scr, others, (20, 20, 40, 40))[0] is None
         and figure(inside, [], (80, 125, 91, 144))[0] is None, 'a loose box, an empty one or a figure lost in scenery was taken')
    want(locate(scr, others, (87, 104)) == (box, None),
         'pointing at the player: %r' % (locate(scr, others, (87, 104)),))
    want(locate(scr, others, (30, 40))[0] is None and locate(scr, others, (30, 130))[0] is None, 'pointing at paper or at the bricks found a figure')
    ghosts = [room((83, 98)), room((78, 98))] * 2 + others
    want(figure(room((80, 110)), [room((84, 110)), room((77, 110)), room((20, 110))], (80, 110, 91, 129))[0] is None, 'moments with the figure near by passed as scenery')
    want(figure(scr, ghosts, box)[0] == body, 'plain paper round it was not enough')
    c = choices(scr, box)
    want((c[0]['ink'], c[0]['bright'], c[0]['n']) == (7, 0, 1) and 2 <= len(c) <= 1 + OTHERS and not any(x['ink'] == 5 for x in c[1:]),
         'the colours offered (cyan paper): %r' % c)
    night = room((80, 98), 0x45)                                                            # bright cyan ink on black
    b2, l2, _ = figure(night, [], box)
    seen = choices(night, box, None, drawn_in(night, l2))
    want(drawn_in(night, l2) == (5, 1) and seen[1]['name'] == 'bright cyan' and seen[1]['why'].startswith('as in the original here')
         and not any('blue' in x['name'] for x in seen) and all(x['why'] == 'stands out here' for x in seen[2:]), 'cyan on black: %r' % seen)
    want('as in the original' not in str(choices(scr, box, None, drawn_in(scr, light))) and choices(night, box, (1, 0))[0]['why'].endswith('hard to see here'),
         'a black figure given the paper\'s colour, or dark blue on black not said to be hard to see')
    want('as in the original' in choices(room((80, 98), 7), box, None, (7, 0))[0]['why'] and 'hard to see' in choices(room((80, 98), 0x38), box)[0]['why']
         and 'hard' not in choices(room((80, 98), 7), box)[0]['why'], 'dark white on black or on white labelled wrong')
    want([x['why'] for x in choices(scr, box, (6, 1))[:2]] == ["the default, the game's own colour", 'as a player with no colour of its own'], 'the game\'s own colour is not first')
    want(choices(scr, box, playercolour.Judged((6, 1)))[0]['why'] == 'the default, judged for this game', 'a judged colour is called the game\'s own')
    pic = picture(scr, body, light, (6, 1))
    at = lambda x, y: tuple(pic[(y * 256 + x) * 3:(y * 256 + x) * 3 + 3])                     # noqa: E731
    want(at(85, 100) == (255, 255, 0) and at(79, 100) == (0, 0, 0) and at(86, 116) != (255, 255, 0) and at(5, 5) == (0, 205, 205),
         'the drawn player: body, outline, open legs, scenery')
    # line art: thin dark lines on light paper, small closed parts, a one-pixel gap: all of it is body, the lines stay, no second ring
    art = {(x, y) for x in range(14) for y in range(24) if x in (0, 13) or y in (0, 9, 23) or y == 16 and x < 7 or x == 6 and y > 9} - {(5, 0), (0, 23), (13, 23)}

    def drawing(pts, attr=0x38, at=(80, 60)):
        scr = bytearray(6144) + bytearray([attr]) * 768
        for x, y in {(x + at[0], y + at[1]) for x, y in pts}:
            scr[((y & 0xC0) << 5) | ((y & 7) << 8) | ((y & 0x38) << 2) | (x >> 3)] |= 128 >> (x & 7)
        return bytes(scr)
    line_scr, inner = drawing(art), {(x + 80, y + 60) for x in range(14) for y in range(24)} - {(80, 83), (93, 83)}
    b3, l3, why = figure(line_scr, [], (80, 60, 93, 83))
    want(why is None and l3 == inner - {(x + 80, y + 60) for x, y in art} and (85, 60) in l3, 'line art: its closed parts are not all body: %s' % why)
    pic = picture(line_scr, b3, l3, (1, 1), (205, 205, 205))
    want(at(82, 62) == (0, 0, 255) == at(82, 80) and at(80, 65) == (0, 0, 0) and at(79, 65) == (205, 205, 205), 'line art: lines, body or the notes\' outline')
    pic = picture(line_scr, b3, l3, (1, 1))
    want(at(79, 65) == (205, 205, 205) and at(85, 59) == (0, 0, 0), 'a second black ring round black lines, or none where the body meets the outside')
    # a masked figure: a light body in dark lines with a solid dark shadow under it: the body takes the colour, the shadow does not
    car = {(x, y) for x in range(40) for y in range(22) if y in (0, 13) or x in (0, 39) or y > 13 or 12 < x < 20 and 3 < y < 9}
    b4, l4, why = figure(drawing(car, 0x28), [], (80, 60, 119, 81))
    want(why is None and (85, 70) in l4 and (95, 78) not in l4 and (95, 66) not in l4 and len(l4) == 40 * 22 - len(car), 'a light body with a shadow: %s' % why)
    solid = {(x, y) for x in range(16) for y in range(24)} - {(x, y) for x in range(6, 10) for y in range(8, 13)}
    b5, l5, why = figure(drawing(solid, 0x28), [], (80, 60, 95, 83))
    want(why is None and l5 == b5 == {(x + 80, y + 60) for x, y in solid}, 'a silhouette with a gap: its body takes the colour, the gap shows the scenery: %s' % why)
    want([outline_colour(figoutline.NOTE_KEY + ' ' + v) for v in ('mask: trimmed to 1 pixel, up, down, left and right only, one fixed colour, dark white',
         'shape: 1 pixel, 4 neighbours, dark white for every figure', 'shape: black, 1 pixel, the soldier on a white wall', 'shape: no mask', 'none: black figures')]
         == [(205, 205, 205), (205, 205, 205), (0, 0, 0), (0, 0, 0), None], 'the outline\'s colour in the notes read wrong')
    # a masked figure over a dithered field: half of it matches by chance, so it is refused; the same on plain paper is taken
    check = {(x, y) for x in range(256) for y in range(192) if (x + y) % 2}
    block = {(x + 80, y + 60) for x in range(24) for y in range(12)}
    shut = {(x, y) for x, y in block if x in (80, 103) or y in (60, 71) or (x // 2 + y // 2) % 3 == 0}
    mixed = drawing(check - block | shut, 0x38, (0, 0))
    got = figure(mixed, [drawing(check, 0x38, (0, 0))] * 4, (80, 60, 103, 71))
    want(got[0] is None and 'patterned field' in got[2], 'a figure mixed with a dithered field passed: %r' % (got[2],))
    want(figure(drawing({p for p in check if p in block}, 0x38, (0, 0)), [], (80, 60, 103, 71))[2] is None, 'a dithered figure on plain paper was refused')
    # a player who stays in the middle while the world scrolls under him
    import random
    rnd = random.Random(2)
    world = {(x, y) for _ in range(90) for x0_, y0_ in [(rnd.randrange(700), rnd.randrange(40, 150))] for x in range(x0_, x0_ + 9)
             for y in range(y0_, y0_ + 5) if x in (x0_, x0_ + 8) or y in (y0_, y0_ + 4)}
    hero = {(x + 120, y + 80) for x, y in man}

    def view(off, ground=world):
        return drawing({(x - off, y) for x, y in ground if 0 <= x - off < 256} | hero, 0x28, (0, 0))
    seen_ = Moments(view(200 + d) for d in (-90, -60, -30, 6, 30, 60, 90))
    whole = figure(view(200), seen_, (120, 80, 131, 99))
    want(whole[2] is None and len(hero ^ whole[0]) <= .1 * len(hero), 'a centred player over a scrolling world was not found: %s, %d' % (whole[2], len(hero ^ (whole[0] or set()))))
    want(all(abs(a - b) <= 3 for a, b in zip(locate(view(200), seen_, (125, 90))[0] or (0,), (120, 80, 131, 99))), 'pointing at a centred player: %r' % (locate(view(200), seen_, (125, 90)),))
    other = [view(0, {(rnd.randrange(256), rnd.randrange(40, 150)) for _ in range(2500)}) for _ in range(7)]
    want(figure(other[0], other[1:], (120, 80, 131, 99))[0] is None and figure(view(200), [view(200)] * 7, (120, 80, 131, 99))[0] is None,
         'a view that does not scroll, or one that never moved, gave a figure')
    pic = picture(scr, body, light, (6, 1))
    note = NOTE_KEY + ' frame 9, 80,98-91,117: the figure the walk key moves\n'
    want(where(note)[0] == (9, box, False) and where(line(9, box, True).replace('<how you know it is the player>', 'the walk key moves it'))[0] == (9, box, True)
         and all(where(x)[0] is None and where(x)[1] for x in (
        '', line(9, box), NOTE_KEY + ' not told: two figures move', NOTE_KEY + ' frame 9, 91,98-80,117: he walks right', NOTE_KEY + ' frame 9, 80,98-91,117: he')),
         'the notes line read wrong')
    want([bool(missing(t)) for t in ('', note, NOTE_KEY + ' not told: two figures move', NOTE_KEY + ' frame 9', '- Player colour: none: seen from the cockpit')]
         == [True, False, False, True, False], 'the missing line is not asked for, or asked for in vain')
    told = make(note.replace('frame 9', 'frame 9 by keys'), 'z', lambda k: (None, 'the start keys are not known') if k else ('r', None), '.', lambda *a: 1 / 0)
    want(told == (None, 'the start keys are not known'), 'no recording and no start keys: %r' % (told,))
    a, b = schedule('1 then 1 25', '9,0'), schedule('wait 150, N then Y', 'I J (actions: N; menus: 0)')
    want(a[0][:4] == [(5, 9, {'1'}), (40, 64, {'1'}), (65, 109, {'9'}), (125, 169, {'0'})] and a[1] == 65
         and b[0][:3] == [(155, 159, {'N'}), (190, 194, {'Y'}), (195, 239, {'I'})] and schedule('none: in play', '')[0][0] == (0, 44, {'K:LEFT'})
         and schedule('5-9:SPACE', 'Q')[0][:2] == [(5, 9, {'SPACE'}), (10, 54, {'Q'})], 'the keys schedule: %r %r' % (a[0][:4], b[0][:3]))
    want([bool(schedule(t, '')[0]) for t in ('', None, 'none detected', 'press start')] == [False] * 4, 'unknown start keys were taken')
    class Old:                                      # Pillow 9: no size
        @staticmethod
        def load_default():
            return 'old'

    class New:
        @staticmethod
        def load_default(size=None):
            return size
    want((_font(20, Old), _font(20, New)) == ('old', 20), 'the font of an older Pillow')
    real = globals()['_font']
    with tempfile.TemporaryDirectory() as tmp:      # and the whole sheet with that font
        globals()['_font'] = lambda size: real(size, type('F', (), {'load_default': staticmethod(lambda: __import__('PIL.ImageFont').ImageFont.load_default())}))
        try:
            draw(scr, box, body, light, choices(scr, box), os.path.join(tmp, 'x.png'))
            want(os.path.getsize(os.path.join(tmp, 'x.png')) > 500, 'no sheet with an older Pillow\'s font')
        finally:
            globals()['_font'] = real
    with tempfile.TemporaryDirectory() as tmp:
        p, why = make(note + '- Player colour: game ink 6, bright 1: the record at 0x9000\n', 'z', lambda k: ('r', None), tmp, lambda *a: (scr, others))
        want(why is None and os.path.getsize(p) > 500 and [x['name'] for x in offered(tmp)][:2] == ['bright yellow', 'dark white'], 'no sheet: %s' % why)
        want(make('', 'z', lambda k: ('r', None), tmp, lambda *a: 1 / 0)[0] is None and offered(os.path.join(tmp, 'none')) == [], 'a sheet with no player named')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('playersheet selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
