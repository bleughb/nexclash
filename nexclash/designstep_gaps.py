"""Design check step "gaps": every place of every picture where the scenery may show through is judged: between legs, between a weapon and
the body, under an arm. The game's own mask does not say it (it is often wider than the drawing, or a box), and a rule by size is wrong
in both directions: a person or a model looks at each place, enlarged.

Listed, from the drawn dots alone (the picture's set dots, else its light ones):
    enclosed   dots with drawn lines all round
    pocket     dots that reach the outside only through an opening under 3 dots wide
    spill      dots the design calls body, outside the drawing, 3 dots or more from its rim: colour runs out there
Answers: the design's "gaps", an object or the name of a file beside the design:
    {"9400": {"7,12": "air", "3,4": "body", "9,20": "part: air left of the staff, body right of it"}, "9440": "all 3: body: belt and eyes"}
the picture's address (its whole label from gaps.json where a model's labels begin alike), then a dot of the place (x,y in the picture; the step prints one). "all N: air | body: why": all N places
of the picture; "dots": "all 9: body: hatching" in a picture's object: its small places; a kind's name for the address: all places of its pictures.
An answer for all covers small places only (one dot; closed in, up to 3 dots: hatching, eyes, buckles); "all N" counts every place, but a larger one or
a pocket of 2 dots or more, where a gap between legs would be, is named by its own dot in the picture's object (of 158 real gaps of one game, 151 are such). A count that no longer fits is no answer. Without an answer: FAULT. The step writes
check/gaps.json, the open places with "?", and check/gaps_1.png ..: red enclosed, magenta pocket, orange spill, each with its dot.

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
    return str(text).split(':')[0].split()[:1] and str(text).split(':')[0].split()[0].lower() in WORDS and (str(text).strip().lower() != 'part')


def whole(text, n):
    """"all 3: body: belt and eyes" """
    m = re.match(r'all (\d+): *(\w+): *(\S.*)', str(text))
    return bool(m) and int(m.group(1)) == n and m.group(2) in WORDS[:2]


def unanswered(rows, given):
    """rows: [(address or label, kind of figure, places)] -> [(row number, [places without an answer])]"""
    count = {}
    for _, kind, found in rows:
        count[kind] = count.get(kind, 0) + len(found)
    out = []
    for i, (a, kind, found) in enumerate(rows):
        q = given.get(a)
        if not found:
            continue
        every = isinstance(q, str) and whole(q, len(found)) or isinstance(given.get(kind), str) and whole(given[kind], count[kind])
        dots = {p[1][0] for p in found if small(p)} if every else set()
        for k, v in (q.items() if isinstance(q, dict) else ()):
            m = re.fullmatch(r'\s*(-?\d+)\s*,\s*(-?\d+)\s*', k)
            if m and said(v):
                dots.add((int(m.group(1)), int(m.group(2))))
        single = [p for p in found if small(p)]
        if isinstance(q, dict) and whole(q.get('dots'), len(single)):
            dots |= {p[1][0] for p in single}
        left = [p for p in found if not dots & set(p[1])]
        if left:
            out.append((i, left))
    return out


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
    n = sum(len(r[2]) for r in rows)
    if plant:                                            # everything answered but one place
        i = next((i for i, r in enumerate(rows) if r[2]), None)
        if i is None:
            return d.say(None, 'gaps', 'no picture has a place to judge: nothing to plant with')
        full = {a: {'%d,%d' % p[0]: 'body' for _, p in found} for a, _, found in rows}
        clean = not unanswered(rows, full)
        full[rows[i][0]].popitem()
        got = clean and bool(unanswered(rows, full))
        return d.say(got, 'gaps', 'planted fault %s: one place of %s without an answer -> %s' % ('CAUGHT' if got else 'MISSED', rows[i][0], 'reported' if got else 'not reported'))
    left = unanswered(rows, answers(d.conf))
    ask = {}
    for i, q in left:
        single = sum(map(small, rows[i][2]))
        ask[rows[i][0]] = {'%d,%d' % p[0]: '? %s, %d dots' % (k, len(p)) for k, p in q if not small((k, p)) or single < 3}
        if single > 2 and any(map(small, q)):
            ask[rows[i][0]]['dots'] = '? all %d:' % single
    with open(d.OUT + 'gaps.json', 'w', encoding='utf-8') as f:
        json.dump(ask, f, indent=1)
    show = [i for i, r in enumerate(rows) if r[2]]
    show.sort(key=lambda i: i not in dict(left))
    for k in range(0, min(len(show), 6 * SHEET), SHEET):
        part = show[k:k + SHEET]
        d.sheet([picture(pictures[i][1], pictures[i][2], rows[i][2]) for i in part], 8, 'gaps_%d.png' % (k // SHEET + 1), [str(pictures[i][0])[:24] for i in part])
    for (a, kind, found), (label, *_) in zip(rows, pictures):
        for k, p in found:
            d.detail('gaps', label, k, '%d dots, one at %d,%d' % (len(p), *p[0]))
    about = '%d places in %d of %d pictures' % (n, len(show), len(rows))
    if left:
        return d.say(False, 'gaps', '%s; %d in %d pictures are not judged, air or body (LOOK at gaps_1.png .., answer as in gaps.json): %s' % (
            about, sum(len(q) for _, q in left), len(left), ', '.join('%s at %s' % (pictures[i][0], ' '.join('%d,%d' % p[0] for _, p in q[:3])) for i, q in left[:4])))
    return d.say(True, 'gaps', about + ', each judged air or body; that the build paints them so is not seen here')
