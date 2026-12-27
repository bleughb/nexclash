"""Look faults a verify that asks the build's own picture maker cannot see. Shared plumbing, no game in it; a verify
collects once a pass and reports once (docs/ENGINE_CONTRACT.md). Covered outlines: nexclash/figoutline.py; figures with no
sprite: nexclash/spritecheck.py.

Own  - the figures' body dots against the ORIGINAL's screen or picture data. A verify that draws the wanted picture with the
       build's picture maker agrees with a wrong look (a figure filled and outlined by one path, plain by another).
Ways - a kind that is a sprite in some passes and the game's own drawing in others: both must look the same.
written_outside() - outside a drawing window, what the hook WROTE, not only what was there: a "none" entry equal to the
       empty dot once copied a figure's dots there.

`python -m nexclash.lookcheck` lists the engines with figure parts that do not call own().
"""
import glob
import os
import re

from . import runchecks

OWN = "figures against the original's own dots"
WAYS = 'one figure, one look'
NEAR4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def lit(screen, x0, y0, x1, y1):
    """{(x, y)} of the ink bits in x0 <= x < x1, y0 <= y < y1 of a screen's 6,144 bytes (the ORIGINAL's)"""
    out = set()
    for y in range(max(y0, 0), min(y1, 192)):
        row = (y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2
        out.update((x, y) for x in range(max(x0, 0), min(x1, 256)) if screen[row + x // 8] & 0x80 >> (x & 7))
    return out


def filled(dots):
    """dots and every gap they close off (4 neighbours): what a solid figure may fill"""
    dots = set(dots)
    if not dots:
        return dots
    xs, ys = [p[0] for p in dots], [p[1] for p in dots]
    x0, x1, y0, y1 = min(xs) - 1, max(xs) + 1, min(ys) - 1, max(ys) + 1
    out, todo = {(x0, y0)}, [(x0, y0)]
    while todo:
        x, y = todo.pop()
        for dx, dy in NEAR4:
            q = (x + dx, y + dy)
            if x0 <= q[0] <= x1 and y0 <= q[1] <= y1 and q not in dots and q not in out:
                out.add(q)
                todo.append(q)
    return {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1) if (x, y) not in out}


class Own:
    def __init__(self):
        self.figures, self.wrong, self.first = 0, {}, None

    def add(self, frame, kind, body, ink, area=None, covered=()):
        """One figure of one pass -> (dots lost, dots added). body: the sprite's body dots at their screen places; ink: the
        figure's lit dots read from the original's screen or picture data (lit()), never from the build's picture maker;
        area: the dots it may fill: its mask, or filled(ink) where the design is solid (default: ink, the plain figure); covered: dots something in front takes."""
        covered = set(covered)
        body, ink = set(body) - covered, set(ink) - covered
        area = (ink if area is None else set(area) | ink) - covered
        lost, added = ink - body, body - area
        self.figures += bool(ink)
        if lost or added:
            self.wrong[kind] = self.wrong.get(kind, 0) + 1
            self.first = self.first or (frame, kind, len(lost), len(added))
        return lost, added


def own(checks, seen, declared=None):
    """-> the line of the verify's output. declared: {kind: why its look differs from the original's}."""
    declared = {k: str(v).strip() for k, v in (declared or {}).items() if str(v or '').strip()}
    text = '%s: %d figures compared' % (OWN, seen.figures)
    if seen.wrong:
        text += '; differ: %s (first: frame %s, %s, %d dots lost, %d added)' % (
            (', '.join('%s %d' % (k, n) for k, n in sorted(seen.wrong.items(), key=str)),) + seen.first)
    text += ''.join('; declared %s: %s' % (k, declared[k]) for k in sorted(set(seen.wrong) & set(declared), key=str))
    status = 'fail' if set(seen.wrong) - set(declared) else 'pass' if seen.figures else 'not measured'
    runchecks.add(checks, OWN, status, text if status == 'fail' or seen.wrong else '' if seen.figures else 'no figure compared',
                  True, dict(figures=seen.figures, wrong=sum(seen.wrong.values())))
    return text


class Ways:
    def __init__(self):
        self.seen = {}                                   # kind -> {way: [passes, first frame]}

    def add(self, frame, kind, way):
        """way: how the pass showed the figure, 'sprite' or 'game' (the game's own drawing, or any other word per path)"""
        q = self.seen.setdefault(kind, {}).setdefault(way, [0, frame])
        q[0] += 1

    def two(self):
        return sorted((k for k, v in self.seen.items() if len(v) > 1), key=str)


def ways(checks, seen, declared=None):
    """-> the line of the verify's output. declared: {kind: what shows that the ways look the same (or why not)}."""
    declared = {k: str(v).strip() for k, v in (declared or {}).items() if str(v or '').strip()}
    two = seen.two()
    text = '%s: %d kinds, %d shown in more than one way' % (WAYS, len(seen.seen), len(two))
    for k in two:
        text += '; %s: %s' % (k, ', '.join('%s in %d passes from frame %s' % (w, n, f) for w, (n, f) in sorted(seen.seen[k].items())))
        text += ' (declared: %s)' % declared[k] if k in declared else ''
    status = 'not measured' if not seen.seen else 'fail' if set(two) - set(declared) else 'pass'
    runchecks.add(checks, WAYS, status, text if two else '' if seen.seen else 'no figure seen', True,
                  dict(kinds=len(seen.seen), two=len(two)))
    return text


def written_outside(was, now, window, may=(), empty=(0,)):
    """-> {place: (was, now)} of what a hook wrote outside its window. was / now: {(x, y): entry} or flat lists (place =
    index); window: the places inside; may: entries it may write and take away outside (outline dots); empty: the entries
    that show nothing. A "none" entry is never one of `empty`."""
    get = (lambda d, p: d.get(p, empty[0])) if isinstance(was, dict) else (lambda d, p: d[p])
    free = set(empty) | set(may)
    places = set(was) | set(now) if isinstance(was, dict) else range(len(was))
    return {p: (get(was, p), get(now, p)) for p in places
            if p not in window and get(was, p) != get(now, p) and not (get(was, p) in free and get(now, p) in free)}


def unasked(source):
    """True for an engine with figure parts (RECOLOUR['roles']) whose source never calls own()"""
    return bool(re.search(r"""['"]roles['"]\s*:""", source)) and 'lookcheck.own(' not in source


def asks(rec, engine, source, released=False):
    """precheck: a new game (not released, no check mark, not verified) with figure parts and no own() -> the line, or None"""
    if released or rec.get('mark') or rec.get('verified') or not unasked(source):
        return None
    return ('nexclash/%s.py has figure parts and never calls lookcheck.own(): a verify that asks only the build\'s own picture maker '
            'passes a wrong look (docs/ENGINE_CONTRACT.md)' % engine)


def missing(root=None):
    """The engines with figure parts that never call own(): every one, released or not (asks() judges the new ones)"""
    root = root or os.path.join(os.path.dirname(os.path.abspath(__file__)))
    out = []
    for path in sorted(glob.glob(os.path.join(root, '*.py'))):
        with open(path, encoding='utf-8', errors='replace') as f:
            src = f.read()
        if unasked(src) and os.path.basename(path) not in ('lookcheck.py', 'figpaint.py'):
            out.append(os.path.basename(path)[:-3])
    return out


def selfcheck():
    """-> failures"""
    bad = []
    screen = bytearray(6144)
    ring = [(x, y) for x in range(8, 16) for y in range(8, 16) if x in (8, 15) or y in (8, 15)]
    for x, y in ring:
        screen[(y & 0xC0) << 5 | (y & 7) << 8 | (y & 0x38) << 2 | x // 8] |= 0x80 >> (x & 7)
    ink = lit(screen, 0, 0, 32, 32)
    solid = {(x, y) for x in range(8, 16) for y in range(8, 16)}
    if ink != set(ring) or filled(ink) != solid:
        bad.append('lookcheck: screen dots or their filling wrong')
    wide = solid | {(16, y) for y in range(8, 16)}
    for what, body, more, declared, status in (
            ('plain as the original', ink, {}, None, 'pass'), ('solid as designed', solid, {'area': filled(ink)}, None, 'pass'),
            ('filled where the other path is plain', solid, {}, None, 'fail'),
            ('a fill the original has not', wide, {}, None, 'fail'), ('a dot of it lost', ink - {(8, 8)}, {}, None, 'fail'),
            ('covered, not lost', ink - {(8, 8)}, {'covered': [(8, 8)]}, None, 'pass'), ('its mask allows', wide, {'area': wide}, None, 'pass'),
            ('declared', wide, {}, {'glider': 'a wing added, shown to the owner'}, 'pass'), ('declared empty', wide, {}, {'glider': ' '}, 'fail')):
        seen, checks = Own(), []
        seen.add(3, 'glider', body, ink, **more)
        text = own(checks, seen, declared)
        if checks[0]['status'] != status:
            bad.append('lookcheck own, %s: %s' % (what, text))
    checks = []
    own(checks, Own())
    ways(checks, Ways())
    if [c['status'] for c in checks] != ['not measured'] * 2:
        bad.append('lookcheck: nothing compared counted as proof')
    for what, passes, declared, status in (
            ('always a sprite', ['sprite', 'sprite'], None, 'pass'), ('sprite and the game\'s drawing', ['sprite', 'game'], None, 'fail'),
            ('both ways look the same', ['sprite', 'game'], {'glider': 'same dots, checked by own()'}, 'pass')):
        seen, checks = Ways(), []
        for n, way in enumerate(passes):
            seen.add(n, 'glider', way)
        text = ways(checks, seen, declared)
        if checks[0]['status'] != status or ('game in 1 passes from frame 1' in text) != ('game' in passes):
            bad.append('lookcheck ways, %s: %s' % (what, text))
    OUT, BODY = 3, 1
    inside = {(0, 0)}
    if written_outside({}, {(1, 0): OUT, (0, 0): BODY}, inside, (OUT,)) or written_outside({(1, 0): BODY}, {(1, 0): BODY}, inside, (OUT,)):
        bad.append('lookcheck: an outline beside the window, or a dot left alone, counted')
    if written_outside({}, {(1, 0): BODY}, inside, (OUT,)) != {(1, 0): (0, BODY)} or list(written_outside([0, 1], [0, 0], {0}, (OUT,))) != [1]:
        bad.append('lookcheck: a dot put or taken outside the window not seen')
    parts = "RECOLOUR = {'roles': dict(body=1)}"
    if not asks({'name': 'g'}, 'g', parts) or any(asks(r, 'g', s, rel) for r, s, rel in (
            ({}, parts + '; lookcheck.own(checks, seen)', False), ({}, "RECOLOUR = {'colours': 1}", False), ({}, parts, True),
            ({'mark': 'beta'}, parts, False), ({'verified': {'date': 'x'}}, parts, False))):
        bad.append('lookcheck: which engines the precheck asks for own()')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('lookcheck selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    print('engines with figure parts and no own() comparison: %s' % ', '.join(missing()))
    raise SystemExit(1 if b else 0)
