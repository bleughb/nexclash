"""Look faults a verify that asks the build's own picture maker cannot see. Shared plumbing, no game in it; a verify
collects once a pass and reports once (docs/ENGINE_CONTRACT.md). Covered outlines: nexclash/figoutline.py; figures with no
sprite: nexclash/spritecheck.py.

Own  - the figures' body dots against the ORIGINAL's screen or picture data. A verify that draws the wanted picture with the
       build's picture maker agrees with a wrong look (a figure filled and outlined by one path, plain by another).
Ways - a kind that is a sprite in some passes and the game's own drawing in others: both must look the same.
Sheet - the picture to look at: the original's screen from the simulator beside the engine's model of the same figure.
       Own.add(..., screen=the original's 6,912 bytes) collects, own(..., sheet='x.png') writes it (no engine draws its own).
written_outside() - outside a drawing window, what the hook WROTE, not only what was there: a "none" entry equal to the
       empty dot once copied a figure's dots there.

WHERE THE WANTED PICTURE COMES FROM. A check is proof only if what it wants comes from the original: 'screen' (the original's
screen or work buffer after its own drawer ran) or 'data' (its picture data and masks, laid out by the CHECKER's own code).
'build' is the build's own picture maker: a wrong look made by that maker passes (a glider's wing, a fighter's outline).
MODELS says it per engine, as (the dots given to own(), the verify's main picture compare), read from the code; a new engine
may say it in the call instead: own(..., source='screen'). The report names it; a new game whose own() wants 'build' dots, or
does not say, fails asks().

`python -m nexclash.lookcheck` lists the engines with figure parts that do not call own(), and every engine's model.
"""
import glob
import os
import re
import sys

from . import pngpic, runchecks

GREY, WHITE, RED, GREEN = (96, 96, 96), (255, 255, 255), (255, 64, 64), (64, 255, 64)

OWN = "figures against the original's own dots"
WAYS = 'one figure, one look'
NEAR4 = ((1, 0), (-1, 0), (0, 1), (0, -1))

MODELS = {
    **dict.fromkeys((
        'chuckie_egg_2').split(), ('build', 'build')),
    **dict.fromkeys((
        'technician_ted').split(), ('build', 'mixed')),
    **dict.fromkeys((
        'batty denizen the_curse_of_sherwood').split(), ('build', 'screen')),
    **dict.fromkeys((
        'amaurote avalon').split(), ('screen', 'build')),
    **dict.fromkeys((
        'bugaboo_the_flea teenage_mutant_hero_turtles').split(), ('screen', 'mixed')),
    **dict.fromkeys((
        'halls_of_the_things').split(), ('screen', 'screen')),
    **dict.fromkeys((
        'bounty_bob_strikes_back harrier_attack hudson_hawk jasons_gem marauder scuba_dive thrust '
        'tir_na_nog wizard_s_lair').split(), (None, 'build')),
    **dict.fromkeys((
        'ant_attack bobby_bearing complete_bastard enigma_force hydrofool hyper_sports oddi_the_viking '
        'operation_wolf').split(), (None, 'data')),
    **dict.fromkeys((
        'alter_ego anarchy barbarian_ii_the_dungeon_of_drax batman_the_caped_crusader '
        'escape_from_the_planet_of_the_robot_monsters fist_ii_the_legend_continues '
        'h_a_t_e_1989_gremlin_graphics inside_outing international_match_day la_corona_encantada '
        'mad_mix_game magnetron robocop_2 saboteur saboteur_ii thanatos the_rocky_horror_show turmoil '
        'wheelie').split(), (None, 'mixed')),
    **dict.fromkeys((
        'fairlight_ii pang rod_land sai_combat spindizzy trashman way_of_the_exploding_fist '
        'where_time_stood_still').split(), (None, 'screen')),
}
SOURCES = {'screen': "the original's screen", 'data': "the original's picture data, laid out by the checker",
           'build': "the build's own picture maker (a wrong picture passes this: no proof of the look)",
           'mixed': "partly the build's own picture maker, partly the original's screen", None: 'not said'}


def model(engine, source=''):
    """-> (where own()'s dots come from, where the verify's main compare comes from): MODELS, else the call's source="""
    got = MODELS.get(engine)
    said = re.search(r"""lookcheck\.own\([^\n]*\bsource=['"](screen|data|build)['"]""", source or '')
    ink = said.group(1) if said else got[0] if got else None
    return ink, got[1] if got else None


def source_line(engine, source=None):
    ink, main = model(engine, '' if source is None else "lookcheck.own(x, source='%s')" % source)
    return 'wanted dots from %s%s' % (SOURCES[ink], '; the main picture compare wants %s' % SOURCES[main] if main and main != ink else '')


def weak(engine, source):
    """An engine with figure parts whose own() proves nothing of the look -> why, or None"""
    if not re.search(r"""['"]roles['"]\s*:""", source) or 'lookcheck.own(' not in source:
        return None
    ink = model(engine, source)[0]
    if ink in ('screen', 'data'):
        return None
    return ('nexclash/%s.py: the dots it gives lookcheck.own() come from %s: take them from the original\'s screen or picture data and '
            'say source=\'screen\' or \'data\' in the call (docs/ENGINE_CONTRACT.md)' % (engine, SOURCES[ink]))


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


class Sheet:
    """Rows of one figure each: the original's screen | the model alone | dots of both (white), the original's only (red), the
    model's only (green). Kept: the first of each kind and the first of each kind that differs, `most` rows in all."""
    def __init__(self, most=24):
        self.most, self.rows, self.had = most, [], set()

    def add(self, frame, kind, screen, model, ink=None, differs=False):
        """model: the figure's dots at their screen places, a set (drawn white) or {(x, y): (r, g, b)}; ink: the original figure's
        lit dots, for the third picture; screen: the ORIGINAL's 6,912 bytes at this pass"""
        key = (kind, bool(differs))
        if key in self.had or len(self.rows) >= self.most or not (model or ink):
            return
        self.had.add(key)
        model = dict(model) if isinstance(model, dict) else dict.fromkeys(model, WHITE)
        self.rows.append((frame, kind, bytes(screen[:6912]).ljust(6912, b'\x38'), model, None if ink is None else set(ink)))

    def picture(self, scale=4, margin=4):
        """-> (RGB bytes, width, height), or None without a row"""
        boxes = []
        for _, _, _, model, ink in self.rows:
            xs, ys = zip(*(set(model) | (ink or set())))
            boxes.append((min(xs) - margin, min(ys) - margin, max(xs) + margin + 1, max(ys) + margin + 1))
        if not boxes:
            return None
        w, h = max(b[2] - b[0] for b in boxes), max(b[3] - b[1] for b in boxes)
        wide, tall = 3 * w + 2 * margin, len(boxes) * (h + margin)
        out = bytearray(wide * tall * 3)

        def put(x, y, c):
            out[(y * wide + x) * 3:(y * wide + x) * 3 + 3] = bytes(c)
        for n, ((_, _, screen, model, ink), (x0, y0, _, _)) in enumerate(zip(self.rows, boxes)):
            orig, top = pngpic.ula_picture(screen), n * (h + margin)
            for j in range(h):
                for i in range(w):
                    x, y = x0 + i, y0 + j
                    if 0 <= x < 256 and 0 <= y < 192:
                        o = (y * 256 + x) * 3
                        put(i, top + j, orig[o:o + 3])
                    put(w + margin + i, top + j, model.get((x, y), GREY))
                    if ink is not None:
                        a, b = (x, y) in ink, (x, y) in model
                        put(2 * (w + margin) + i, top + j, WHITE if a and b else RED if a else GREEN if b else GREY)
        row = wide * 3
        big = b''.join(b''.join(bytes(out[y * row + x * 3:y * row + x * 3 + 3]) * scale for x in range(wide)) * scale for y in range(tall))
        return big, wide * scale, tall * scale

    def write(self, path):
        """-> the line of the verify's output: the file and what each row shows"""
        got = self.picture()
        if got is None:
            return 'picture sheet: no figure to show'
        with open(path, 'wb') as f:
            f.write(pngpic.png_bytes(*got))
        return 'picture sheet %s: original | model | both white, original only red, model only green; rows: %s' % (
            path, ', '.join('%d %s frame %s' % (n + 1, r[1], r[0]) for n, r in enumerate(self.rows)))


class Own:
    def __init__(self):
        self.figures, self.wrong, self.first, self.sheet = 0, {}, None, Sheet()

    def add(self, frame, kind, body, ink, area=None, covered=(), screen=None):
        """One figure of one pass -> (dots lost, dots added). body: the sprite's body dots at their screen places; ink: the
        figure's lit dots read from the original's screen or picture data (lit()), never from the build's picture maker;
        area: the dots it may fill: its mask, or filled(ink) where the design is solid (default: ink, the plain figure); covered: dots something in front takes;
        screen: the original's 6,912 bytes of this pass, for the picture sheet."""
        covered = set(covered)
        body, ink = set(body) - covered, set(ink) - covered
        area = (ink if area is None else set(area) | ink) - covered
        lost, added = ink - body, body - area
        self.figures += bool(ink)
        if lost or added:
            self.wrong[kind] = self.wrong.get(kind, 0) + 1
            self.first = self.first or (frame, kind, len(lost), len(added))
        if screen is not None:
            self.sheet.add(frame, kind, screen, body, ink, lost or added)
        return lost, added


def own(checks, seen, declared=None, sheet=None, source=None):
    """-> the line of the verify's output. declared: {kind: why its look differs from the original's}; sheet: a .png path for
    the side-by-side picture of the figures given with their screen; source: 'screen', 'data' or 'build', where the dots wanted
    came from (else MODELS, by the calling engine). The line names it."""
    engine = sys._getframe(1).f_globals.get('__name__', '').rsplit('.', 1)[-1]
    declared = {k: str(v).strip() for k, v in (declared or {}).items() if str(v or '').strip()}
    text = '%s: %d figures compared, %s' % (OWN, seen.figures, source_line(engine, source))
    if seen.wrong:
        text += '; differ: %s (first: frame %s, %s, %d dots lost, %d added)' % (
            (', '.join('%s %d' % (k, n) for k, n in sorted(seen.wrong.items(), key=str)),) + seen.first)
    text += ''.join('; declared %s: %s' % (k, declared[k]) for k in sorted(set(seen.wrong) & set(declared), key=str))
    status = 'fail' if set(seen.wrong) - set(declared) else 'pass' if seen.figures else 'not measured'
    runchecks.add(checks, OWN, status, text if status == 'fail' or seen.wrong else '' if seen.figures else 'no figure compared',
                  True, dict(figures=seen.figures, wrong=sum(seen.wrong.values())))
    if sheet:
        text += chr(10) + seen.sheet.write(sheet)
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
    from nexclash import alpha
    if released or alpha.released(rec):
        return None
    if not unasked(source):
        return weak(engine, source)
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
    parts = "RECOLOUR = {'roles': dict(body=1)}; lookcheck.own(checks, seen%s)"
    for what, engine, call, fails in (('an engine whose dots are the build maker\'s', 'chuckie_egg_2', '', True), ('said to be the build\'s', 'new', ", source='build'", True),
                                      ('not said', 'new', '', True), ('said', 'new', ", source='data'", False), ('the screen', 'halls_of_the_things', '', False)):
        if bool(asks({}, engine, parts % call)) != fails or asks({}, engine, parts % call, True):
            bad.append('lookcheck: the model of own(), %s' % what)
    seen, checks = Own(), []
    seen.add(1, 'glider', [(1, 1)], [(1, 1)])
    if "build's own picture maker" not in own(checks, seen, source='build') or "original's screen" not in own([], seen, source='screen'):
        bad.append('lookcheck: the report does not name where its dots come from')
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
    import tempfile
    seen, checks = Own(), []
    for n in range(3):
        seen.add(n, 'glider', ink, ink, screen=screen)
    seen.add(3, 'glider', wide, ink, screen=screen)
    with tempfile.TemporaryDirectory() as t:
        path = os.path.join(t, 's.png')
        text = own(checks, seen, sheet=path)
        big, w, h = seen.sheet.picture(scale=1)
        at = lambda x, y: tuple(big[(y * w + x) * 3:(y * w + x) * 3 + 3])          # noqa: E731
        # the window starts 4 dots left of and above the figure; only the second row (the differing figure) has added dots (green)
        wrong = not os.path.getsize(path) or len(seen.sheet.rows) != 2 or 'frame 3' not in text or GREEN not in {at(x, y) for x in range(w) for y in range(h // 2, h)}
        wrong = wrong or GREEN in {at(x, y) for x in range(w) for y in range(h // 2)} or at(4, 4) != tuple(pngpic.ula_picture(bytes(screen).ljust(6912, b'\x38'))[(8 * 256 + 8) * 3:(8 * 256 + 8) * 3 + 3])
    if wrong or Sheet().picture() is not None:
        bad.append('lookcheck sheet: the rows or their pictures are wrong')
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
            ({}, parts + "; lookcheck.own(checks, seen, source='screen')", False), ({}, "RECOLOUR = {'colours': 1}", False), ({}, parts, True),
            ({'mark': 'beta'}, parts, False), ({'verified': {'date': 'x'}}, parts, False))):
        bad.append('lookcheck: which engines the precheck asks for own()')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('lookcheck selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    print('engines with figure parts and no own() comparison: %s' % ', '.join(missing()))
    for v, what in SOURCES.items():
        if v:
            print('main picture compare from %s: %s' % (what, ', '.join(sorted(n for n, m in MODELS.items() if m[1] == v))))
    print('own() dots from the build\'s maker: %s' % ', '.join(sorted(n for n, m in MODELS.items() if m[0] == 'build')))
    raise SystemExit(1 if b else 0)
