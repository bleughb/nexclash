"""Design check step "gaps": every place of every picture where the scenery may show through is judged: between legs, between a weapon and
the body, under an arm. The game's own mask does not say it (it is often wider than the drawing, or a box), and a rule by size is wrong
in both directions: a person or a model looks at each place, enlarged.

Listed, from the drawn dots alone (the picture's set dots, else its light ones):
    enclosed   dots with drawn lines all round
    pocket     dots that reach the outside only through an opening under 3 dots wide
    spill      dots the design calls body, outside the drawing, 3 dots or more from its rim: colour runs out there
Answers: the design's "gaps", an object or the name of a file beside the design. The step writes check/gaps.json, the questions still open:
    {"small": "all 218: body: hatching and eyes, looked at gaps_1.png to gaps_3.png",
     "9400": {"7,12": "air", "3,4": "body", "9,20": "part: air left of the staff, body right of it"}}
small      one line for all small places (one dot; closed in, up to 3 dots) that have no answer of their own; it names the sheet looked at
larger     a question for each distinct shape: the same shape at the same place (or turned left to right) in the next pictures of the same figure is
           one question, so one answer covers them; where one of them is otherwise, each is answered. The key: the picture's address (its whole
           label from gaps.json where a model's labels begin alike), then a dot of the place (x,y in the picture; the step prints one)
Also taken: "all N: air | body: why" for a picture's address or a figure's name (its small places; N counts all its places), "dots": the same
inside a picture's object. No answer for all covers a larger place, where a gap between legs would be (of 158 real gaps of one game, 151 are
such). A count that no longer fits is no answer. Without an answer: FAULT. check/gaps_1.png ..: red enclosed, magenta pocket, orange spill, each
with its dot; the pictures asked about come first.

The step does not see whether the BUILD paints as answered, nor whether an answer is right. A see-through dot inside a pattern (a checker)
is a place too.
"""
import json
import os
import re

import numpy as np

WORDS = ('air', 'body', 'part')
COLOUR = {'enclosed': (255, 0, 0), 'pocket': (255, 0, 255), 'spill': (255, 140, 0)}
RIM, PAD, SCALE, SHEET = 2, 4, 9, 40                     # dots of mask round a drawing that are no spill; margin; enlarged; pictures a sheet
LARGE = 4                                                # dots of an enclosed place that no answer for all covers (a pocket: 2)
BACK, NEAR = 3, 1                                        # the same place again: in one of so many pictures before, at most so many dots off


def small(place):
    """May an answer for all cover it?"""
    return len(place[1]) < (LARGE if place[0] == 'enclosed' else 2)


def grow(a, diagonal=False):
    b = a.copy()
    b[1:] |= a[:-1]
    b[:-1] |= a[1:]
    c = b.copy() if diagonal else a
    b[:, 1:] |= c[:, :-1]
    b[:, :-1] |= c[:, 1:]
    return b


def flood(seed, within):
    seed = seed & within
    while True:
        more = grow(seed) & within
        if (more == seed).all():
            return seed
        seed = more


def outside(ink):
    """-> (what a block of 3 x 3 dots reaches from the rim, what one dot reaches)"""
    rim = np.zeros_like(ink)
    rim[0] = rim[-1] = rim[:, 0] = rim[:, -1] = True
    wide = flood(rim, ~grow(ink, True))
    return grow(wide, True) & ~ink, flood(rim, ~ink)


def places(ink, body):
    """The places of one picture -> [(kind, [(x, y), ..] from the top)], in the order of their first dot"""
    ink, body = np.pad(np.asarray(ink) == 1, PAD), np.pad(np.asarray(body).astype(bool), PAD)
    wide, one = outside(ink)
    rim = ~(body | ink)
    for _ in range(RIM):
        rim = grow(rim, True)
    todo = {'enclosed': ~ink & ~one, 'pocket': ~ink & one & ~wide, 'spill': body & ~ink & wide & ~rim}
    out = []
    for kind, left in todo.items():
        left = left.copy()
        while left.any():
            y, x = np.argwhere(left)[0]
            seed = np.zeros_like(left)
            seed[y, x] = True
            seed = flood(seed, left)
            left &= ~seed
            out.append((kind, [(int(c) - PAD, int(r) - PAD) for r, c in np.argwhere(seed)]))
    return sorted(out, key=lambda q: q[1][0][::-1])


def answers(conf):
    q = conf.data.get('gaps')
    if isinstance(q, str):
        with open(os.path.join(conf.folder, q), encoding='utf-8') as f:
            q = json.load(f)
    return {str(k).upper().removeprefix('0X') if re.fullmatch(r'(0x)?[0-9A-Fa-f]+', str(k)) else str(k): v for k, v in (q or {}).items()}


def said(text):
    """The word of an answer for one place, or None"""
    w = str(text).split(':')[0].split()
    return w[0].lower() if w and w[0].lower() in WORDS and str(text).strip().lower() != 'part' else None


def whole(text, n):
    """"all 3: body: belt and eyes" -> body, when the count fits"""
    m = re.match(r'all (\d+): *(\w+): *(\S.*)', str(text))
    return m.group(2) if m and int(m.group(1)) == n and m.group(2) in WORDS[:2] else None


def questions(rows, widths):
    """The larger places of all pictures, each distinct shape once -> [[(row number, place number), ..]], the first the one asked about.
    A picture listed twice is asked about once. Measured on eight designs answered place by place: no group held both a gap and a body."""
    out, last, known = [], {}, {}
    for i, (a, kind, found) in enumerate(rows):
        here, before = [], last.setdefault(kind, [])
        for j, p in enumerate(found):
            if small(p):
                continue
            x, y = min(q[0] for q in p[1]), min(q[1] for q in p[1])
            w = max(q[0] for q in p[1]) - x
            shape = frozenset((a - x, b - y) for a, b in p[1])
            looks = ((shape, x), (frozenset((w - a, b) for a, b in shape), widths[i] - 1 - x - w))      # as it is, and turned
            g = next((g for old in reversed(before[-BACK:]) for g, k, s, x2, y2 in old if k == p[0] and abs(y - y2) <= NEAR
                      and any(s == t and abs(x3 - x2) <= NEAR for t, x3 in looks)), None)
            g = known.setdefault((a, p[0], *p[1]), len(out) if g is None else g)
            if g == len(out):
                out.append([])
            out[g].append((i, j))
            here.append((g, p[0], shape, x, y))
        before.append(here)
    return out


def by_picture(rows, given):
    """The answers that name a picture or a figure -> {(row number, place number): word}"""
    count, out = {}, {}
    for _, kind, found in rows:
        count[kind] = count.get(kind, 0) + len(found)
    for i, (a, kind, found) in enumerate(rows):
        q = given.get(a)
        every = (isinstance(q, str) and whole(q, len(found))) or (isinstance(given.get(kind), str) and whole(given[kind], count[kind]))
        own = {}
        for k, v in (q.items() if isinstance(q, dict) else ()):
            m = re.fullmatch(r'\s*(-?\d+)\s*,\s*(-?\d+)\s*', k)
            if m and said(v):
                own[int(m.group(1)), int(m.group(2))] = said(v)
        dots = isinstance(q, dict) and whole(q.get('dots'), sum(map(small, found)))
        for j, p in enumerate(found):
            word = next((own[xy] for xy in p[1] if xy in own), None) or small(p) and (dots or every)
            if word:
                out[i, j] = word
    return out


def unanswered(rows, given, widths):
    """rows: [(address or label, kind of figure, places)] -> ([(row number, place number)] of the small places without an answer, [the questions
    about larger ones without one, each with its places])"""
    got = by_picture(rows, given)
    tiny = [(i, j) for i, r in enumerate(rows) for j, p in enumerate(r[2]) if small(p) and (i, j) not in got]
    if whole(given.get('small'), len(tiny)) and re.search(r'gaps_\d+\.png', given['small']):
        tiny = []
    left = []
    for g in questions(rows, widths):
        open_ = [q for q in g if q not in got]
        if open_ and len({got[q] for q in g if q in got}) != 1:      # no answer yet, or two that differ: each other picture is asked about
            left += [[q] for q in open_] if len(open_) < len(g) else [open_]
    return tiny, left


def picture(ink, body, found):
    from PIL import Image, ImageDraw
    ink, body = np.asarray(ink) == 1, np.asarray(body).astype(bool)
    h, w = ink.shape
    c = np.where((np.indices((h, w)).sum(0) % 2 == 0)[..., None], (190, 190, 60), (170, 170, 50)).astype(np.uint8)       # the ground
    c[body] = (110, 150, 220)
    c[ink] = 0
    for kind, dots in found:
        for x, y in dots:
            if 0 <= x < w and 0 <= y < h:
                c[y, x] = COLOUR[kind]
    im = Image.fromarray(c).resize((w * SCALE, h * SCALE), Image.NEAREST)
    pen = ImageDraw.Draw(im)
    for _, dots in found:
        if len(dots) == 1:                               # its number would hide it
            continue
        x, y = dots[0]
        pen.text((max(x, 0) * SCALE, max(y, 0) * SCALE - 1), '%d,%d' % (x, y), fill=(255, 255, 255), stroke_width=1, stroke_fill=(0, 0, 0))
    return im


def names(pictures):
    """What each picture is called in the answers: the first word of its label (its address); the whole label where that word means two drawings"""
    drawn = {}
    for label, ink, *_ in pictures:
        drawn.setdefault(str(label).split()[0].upper(), set()).add((np.asarray(ink) == 1).tobytes())
    return [w if len(drawn[w]) == 1 else str(q[0]) for q in pictures for w in [str(q[0]).split()[0].upper()]]


def run(d, plant):
    pictures = list(d.conf.identities())
    if not pictures:
        return d.say(None, 'gaps', 'the design lists no picture')
    rows = [(a, kind, places(ink, body)) for a, (_, ink, body, _, kind) in zip(names(pictures), pictures)]
    widths = [np.asarray(q[1]).shape[1] for q in pictures]
    n = sum(len(r[2]) for r in rows)
    if plant:                                            # everything answered but one question
        full = {a: {'%d,%d' % p[1][0]: 'body' for p in found} for a, _, found in rows}
        g = next(iter(questions(rows, widths)), None) or next(([(i, 0)] for i, r in enumerate(rows) if r[2]), None)
        if g is None:
            return d.say(None, 'gaps', 'no picture has a place to judge: nothing to plant with')
        clean = not any(unanswered(rows, full, widths))
        for i, j in g:
            full[rows[i][0]].pop('%d,%d' % rows[i][2][j][1][0], None)
        got = clean and any(unanswered(rows, full, widths))
        return d.say(got, 'gaps', 'planted fault %s: one place of %s without an answer -> %s' % ('CAUGHT' if got else 'MISSED', rows[g[0][0]][0], 'reported' if got else 'not reported'))
    tiny, left = unanswered(rows, answers(d.conf), widths)
    ask = {'small': '? all %d: one dot, or closed in and up to 3' % len(tiny)} if tiny else {}
    for g in left:
        (i, j), more = g[0], [rows[q][0] for q, _ in g[1:]]
        kind, dots = rows[i][2][j]
        ask.setdefault(rows[i][0], {})['%d,%d' % dots[0]] = '? %s, %d dots%s' % (kind, len(dots), ', the same in ' + ' '.join(more) if more else '')
    with open(d.OUT + 'gaps.json', 'w', encoding='utf-8') as f:
        json.dump(ask, f, indent=1)
    first = list(dict.fromkeys(g[0][0] for g in left))      # each picture asked about is shown, others while there is room
    show = [i for i, r in enumerate(rows) if r[2]]
    seen = (first + [i for i in show if i not in set(first)])[:max(len(first), 6 * SHEET)]
    for k in range(0, len(seen), SHEET):
        part = seen[k:k + SHEET]
        d.sheet([picture(pictures[i][1], pictures[i][2], rows[i][2]) for i in part], 8, 'gaps_%d.png' % (k // SHEET + 1), [str(pictures[i][0])[:24] for i in part])
    for (a, kind, found), (label, *_) in zip(rows, pictures):
        for k, p in found:
            d.detail('gaps', label, k, '%d dots, one at %d,%d' % (len(p), *p[0]))
    about = '%d places in %d of %d pictures' % (n, len(show), len(rows))
    if ask:
        return d.say(False, 'gaps', '%s; not judged, air or body: %s (LOOK at gaps_1.png .., answer as in gaps.json)%s' % (about, ' and '.join(
            ['%d distinct larger places' % len(left)] * bool(left) + ['%d small ones, one answer for all' % len(tiny)] * bool(tiny)), ''.join(
                ', %s at %d,%d' % (pictures[g[0][0]][0], *rows[g[0][0]][2][g[0][1]][1][0]) for g in left[:4])))
    return d.say(True, 'gaps', about + ', each judged air or body; that the build paints them so is not seen here')
