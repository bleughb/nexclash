"""The figure body mask: which pixels of a figure's frames are the figure (opaque) and which are holes (see-through). Shared
plumbing, no game in it.

Sprites are solid by default and the front figure hides the back (owner, 2026-12-21). Solid means the figure's body, not its
box and not every paper pixel its ink surrounds (owner, 2026-12-22: "The area between the legs should be see through! it's a
person."). The gaps between legs, under arms and inside rings show the scenery behind.

body_masks(frames, masks, overrides) gives one Mask per frame. Order of evidence:
1. The game's own mask (its AND mask; the survey or the notes name it): used as it is (and_mask()). The bulk look takes it from the
   notes' `- Game mask:` lines, which only say where it is: its bytes are read from the start state (game_mask_lines(), game_pictures()).
2. With no game mask, the ink plus the paper that is body. Paper open to the outside is never body. A paper region the ink
   encloses is a hole when
   - it meets the outside through a gap of a pixel or less (a corner-to-corner gap; a 1-pixel gap already leaves it open), or
   - the same pixels are open to the outside in another frame of the figure (legs apart in one frame: the space is
     background), or
   - it is wider than SMALL and has no detail inside (no ink of its own).
   A region SMALL or less across (an eye, a belt gap) stays body, and so does a wider one with detail inside (a face).
3. Where these disagree, or a plain region is closed in every frame (a shirt or a bag drawn as an outline reads as a ring;
   one that meets the outside at a corner is no doubt), the choice and the doubt are recorded per frame (Mask.doubts, report()):
   never a silent guess. A doubtful region is a hole unless it is small: the original shows the scenery there too.
A game's notes settle a doubt, or correct a choice, by frame and rectangle (overrides()):
`- Figure mask: NAME frame N|all X0,Y0-X1,Y1 hole|body: <evidence>`.

problems(mask, opaque) checks a build's opaque pixels against a Mask: a filled hole or gap, a body pixel punched through.
The bulk look measures the same on the pictures (tools/bulkmode.filled_holes).
"""
import re

SMALL = 2            # an enclosed region at most this many pixels across its narrower side is a detail: body
OPEN_SHARE = 0.5     # share of a region's pixels open to the outside in another frame for "open there" (a small region: all)
BIG_SHARE = 0.2      # a plain enclosed region this share of the figure (its ink and all it encloses) may be a plain body: a doubt
NOTE_KEY = '- Figure mask:'
KINDS = ('hole', 'body')
_N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
_ND = ((1, 1), (-1, 1), (1, -1), (-1, -1))


def pixels(rows, width=None):
    """Rows of ints (the highest bit of the width the left pixel) -> (width, height, {(x, y)} of the set bits)."""
    w = width or max(8, max((r.bit_length() for r in rows), default=0))
    return w, len(rows), {(w - 1 - b, y) for y, r in enumerate(rows) for b in range(w) if r >> b & 1}


def and_mask(rows, width=None):
    """A game's AND mask (a clear bit is the figure: the screen is cleared there) -> {(x, y)} opaque pixels, for masks=."""
    w, h, keep = pixels(rows, width)
    return {(x, y) for x in range(w) for y in range(h)} - keep


def _regions(pts):
    pts, seen, out = set(pts), set(), []
    for p in sorted(pts):
        if p in seen:
            continue
        todo, part = [p], set()
        seen.add(p)
        while todo:
            x, y = todo.pop()
            part.add((x, y))
            for dx, dy in _N4:
                q = (x + dx, y + dy)
                if q in pts and q not in seen:
                    seen.add(q)
                    todo.append(q)
        out.append(part)
    return out


def _open(w, h, wall):
    """Pixels of the box and the ring round it reached from the ring without crossing the wall (4 neighbours)."""
    seen = {(x, y) for x in range(-1, w + 1) for y in (-1, h)} | {(x, y) for y in range(-1, h + 1) for x in (-1, w)}
    todo = list(seen)
    while todo:
        x, y = todo.pop()
        for dx, dy in _N4:
            q = (x + dx, y + dy)
            if -1 <= q[0] <= w and -1 <= q[1] <= h and q not in seen and q not in wall:
                seen.add(q)
                todo.append(q)
    return seen


def _hull(pts):
    """The convex hull of the pixel centres (monotone chain) -> its corners, counter-clockwise."""
    pts = sorted(set(pts))
    if len(pts) < 3:
        return pts
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for seq, out in ((pts, lower), (reversed(pts), upper)):
        for q in seq:
            while len(out) >= 2 and cross(out[-2], out[-1], q) <= 0:
                out.pop()
            out.append(q)
    return lower[:-1] + upper[:-1]


def _gaps(w, h, ink, open_):
    """Open pixels inside the figure's outline: inside the convex hull of its ink (between the legs, under an arm)."""
    hull = _hull(ink)
    if len(hull) < 3:
        return set()
    edges = list(zip(hull, hull[1:] + hull[:1]))
    inside = lambda p: all((b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0 for a, b in edges)
    return {(x, y) for x in range(w) for y in range(h) if (x, y) not in ink and (x, y) in open_ and inside((x, y))}


def _detail(region, ink):
    """Ink of the region's own: an ink pixel all of whose paper neighbours (4) are in the region and which belongs to a group
    of ink (8 neighbours) that touches no other paper: a dot or a line standing inside the region, not its wall."""
    near = {(x + dx, y + dy) for x, y in region for dx, dy in _N4} & ink
    seen = set()
    for p in sorted(near):
        if p in seen:
            continue
        todo, group, own = [p], set(), True
        seen.add(p)
        while todo:                                 # the whole group: a part of the wall left over would read as detail
            x, y = todo.pop()
            group.add((x, y))
            for dx, dy in _N4 + _ND:
                q = (x + dx, y + dy)
                if q in ink:
                    if q not in seen:
                        seen.add(q)
                        todo.append(q)
                elif (dx, dy) in _N4 and q not in region:
                    own = False
        if own and group:
            return True
    return False


def _box(region):
    xs, ys = [p[0] for p in region], [p[1] for p in region]
    return min(xs), min(ys), max(xs), max(ys)


def _where(region):
    return '%d,%d-%d,%d' % _box(region)


class Mask(object):
    """One frame's body mask. body: opaque pixels (the ink and the paper that is body); holes: enclosed regions that are
    see-through, as a list of pixel sets; gaps: open pixels inside the ink's convex hull (see-through, like everything open); doubts:
    [(pixels, text)]; source: 'game' (the game's mask) or 'shape'."""
    def __init__(self, w, h, ink):
        self.w, self.h, self.ink = w, h, set(ink)
        self.body, self.holes, self.gaps, self.doubts, self.source = set(ink), [], set(), [], 'shape'

    def hole_pixels(self):
        return set().union(*self.holes) if self.holes else set()

    def see_through(self, sure=False):
        """Every pixel inside the figure's outline that must show the scenery: the holes and the gaps. sure: the holes
        with a doubt recorded left out."""
        unsure = [r for r, _ in self.doubts] if sure else []
        return set().union(self.gaps, *[r for r in self.holes if not any(r & u for u in unsure)])

    def rows(self):
        """The body as rows of ints (the highest bit of the width the left pixel)."""
        return [sum(1 << (self.w - 1 - x) for x in range(self.w) if (x, y) in self.body) for y in range(self.h)]


def _shape(i, frame, opens):
    """The heuristic for one frame: -> (body paper regions, hole regions, doubts)."""
    w, h, ink = frame
    open_ = opens[i]
    shut = {(x, y) for x in range(w) for y in range(h)} - ink - open_
    body, holes, doubts = [], [], []
    for r in _regions(shut):
        x0, y0, x1, y1 = _box(r)
        small = min(x1 - x0, y1 - y0) < SMALL
        corner = any((x + dx, y + dy) in open_ for x, y in r for dx, dy in _ND)
        need = 1.0 if small else OPEN_SHARE
        there = [j for j, (fw, fh, _) in enumerate(opens.frames) if j != i and (fw, fh) == (w, h)
                 and len(r & opens[j]) >= need * len(r)]
        detail = not small and _detail(r, ink)
        if there:
            holes.append(r)
            if small or detail:
                doubts.append((r, 'region %s (%d px) is %s here but open to the outside in frame %d: hole'
                               % (_where(r), len(r), 'small' if small else 'detailed', there[0])))
        elif small or detail:
            body.append(r)
            if corner:
                doubts.append((r, 'region %s (%d px) is %s but meets the outside at a corner: body'
                               % (_where(r), len(r), 'small' if small else 'detailed')))
        else:
            holes.append(r)
            if len(r) >= BIG_SHARE * (len(ink) + len(shut)):
                doubts.append((r, 'region %s (%d px) is plain and a large part of the figure (a ring, or a plain body?): hole'
                               % (_where(r), len(r))))
            elif not corner:
                doubts.append((r, 'region %s (%d px) is plain and enclosed in every frame: a shirt or a window? hole by its shape alone'
                               % (_where(r), len(r))))
    return body, holes, doubts


class _Opens(list):
    pass


def body_masks(frames, masks=None, overrides=()):
    """frames: [(width, height, {(x, y)} ink)] (pixels()), the frames of ONE figure, each in the figure's own box so that the
    same pixel is the same place in every frame. masks: per frame the game's opaque pixels (and_mask()) or None; a frame with
    one takes it. overrides: [(frame number or None for all, (x0, y0, x1, y1) inclusive, 'hole' | 'body')], applied last to
    the paper pixels of the rectangle. -> [Mask]"""
    frames = [(w, h, set(ink)) for w, h, ink in frames]
    opens = _Opens(_open(w, h, ink) for w, h, ink in frames)
    opens.frames = frames
    out = []
    for i, (w, h, ink) in enumerate(frames):
        m = Mask(w, h, ink)
        body, holes, doubts = _shape(i, frames[i], opens)
        own = masks[i] if masks and i < len(masks) else None
        if own is not None:
            m.source = 'game'
            m.body = ink | {p for p in own if 0 <= p[0] < w and 0 <= p[1] < h}
            for r in body:
                if len(r - m.body) * 2 > len(r):
                    doubts.append((r, 'region %s (%d px): the shape says body, the game\'s mask leaves it see-through: mask used'
                                   % (_where(r), len(r))))
            for r in holes:
                if len(r & m.body) * 2 > len(r):
                    doubts.append((r, 'region %s (%d px): the shape says hole, the game\'s mask covers it: mask used'
                                   % (_where(r), len(r))))
            doubts = [d for d in doubts if 'mask used' in d[1]]
            box = {(x, y) for x in range(w) for y in range(h)}
            m.holes = _regions((box - m.body - _open(w, h, m.body)) | (set().union(*(body + holes)) - m.body if body + holes else set()))
            m.gaps = _gaps(w, h, m.body, _open(w, h, m.body)) - m.hole_pixels()
        else:
            for r in body:
                m.body |= r
            m.holes = holes
            m.gaps = _gaps(w, h, ink, opens[i])
        for fr, (x0, y0, x1, y1), kind in overrides:
            if fr is not None and fr != i:
                continue
            if kind not in KINDS:
                raise ValueError('figure mask override: %r is not one of %s' % (kind, '|'.join(KINDS)))
            rect = {(x, y) for x in range(max(0, x0), min(w - 1, x1) + 1) for y in range(max(0, y0), min(h - 1, y1) + 1)} - ink
            rest = [r - rect for r in m.holes]
            m.gaps -= rect
            if kind == 'body':
                m.body |= rect
                m.holes = [r for r in rest if r]
            else:
                m.body -= rect
                m.holes = _regions(set().union(rect, *rest))
            doubts = [d for d in doubts if not d[0] <= rect]
        m.doubts = doubts
        out.append(m)
    return out


def overrides(notes):
    """The notes' figure mask lines: `- Figure mask: NAME frame N|all X0,Y0-X1,Y1 hole|body: <evidence>` ->
    ({NAME: [(frame or None, (x0, y0, x1, y1), kind)]}, [problems]). A line needs evidence words."""
    out, bad = {}, []
    for line in (notes or '').splitlines():
        if not line.startswith(NOTE_KEY):
            continue
        v = line[len(NOTE_KEY):].strip()
        if re.match(r'none\b(?!\s+frame\b)', v, re.I):        # nothing to settle
            continue
        m = re.match(r'(.+?)\s+frame\s+(\d+|all)\s+(\d+)\s*,\s*(\d+)\s*-\s*(\d+)\s*,\s*(\d+)\s+(\w+)\s*:\s*(.*)$', v)
        if not m or m.group(7).lower() not in KINDS or not m.group(8).strip():
            bad.append('`%s` line not read (NAME frame N|all X0,Y0-X1,Y1 %s: <evidence>): %s' % (NOTE_KEY, '|'.join(KINDS), v))
            continue
        x0, y0, x1, y1 = (int(m.group(k)) for k in (3, 4, 5, 6))
        out.setdefault(m.group(1).strip(), []).append((None if m.group(2) == 'all' else int(m.group(2)),
                                                       (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)), m.group(7).lower()))
    return out, bad


GAME_KEY = '- Game mask:'
GAME_FORM = GAME_KEY + ' NAME: picture 0xADDR, mask 0xADDR|none, WxH, rows|rows to and fro|columns|cells, set|clear[, N pictures 0xSTEP apart][, bytes N apart][, bank N]: <evidence>'
FULL_SHARE = 0.95    # a mask that covers this share of its box, or all of its own bounding box, tells no figure from a gap


def game_mask_lines(notes):
    """The notes' lines that say where the game keeps a figure's own mask: GAME_FORM. W x H in pixels (W a multiple of 8). rows: byte by
    byte along each pixel row; rows to and fro: the same, every second row from right to left (the drawer turns round at the row's end); columns: down each byte column; cells: 8 bytes a character cell, cell by cell. set / clear: which mask
    bit is the figure (left out with mask none: a picture drawn without one, for its own lines only). bytes N apart: picture and mask bytes in turn. bank: the 128K bank of addresses from 0xC000. A line is
    where to look, never a proof: game_pictures() reads the bytes. -> ([dict], [lines not read])"""
    out, bad = [], []
    for line in (notes or '').splitlines():
        if not line.startswith(GAME_KEY):
            continue
        v = line[len(GAME_KEY):].strip()
        if re.match(r'none\b', v, re.I):
            continue
        m = re.match(r'([^:]+?)\s*:\s*picture\s+(0x[0-9A-Fa-f]{4})\s*,\s*mask\s+(0x[0-9A-Fa-f]{4}|none)\s*,\s*(\d+)\s*x\s*(\d+)\s*,\s*(rows to and fro|rows|columns|cells)(?:\s*,\s*(set|clear))?'
                     r'(?:\s*,\s*(\d+)\s+pictures\s+(0x[0-9A-Fa-f]+)\s+apart)?(?:\s*,\s*bytes\s+(\d+)\s+apart)?(?:\s*,\s*bank\s+([0-7]))?\s*:\s*(\S.*)$', v)
        d = m and dict(name=m.group(1), picture=int(m.group(2), 16), mask=None if m.group(3) == 'none' else int(m.group(3), 16), w=int(m.group(4)), h=int(m.group(5)), order=m.group(6),
                       set=m.group(7) == 'set', n=int(m.group(8) or 1), step=int(m.group(9) or '0', 16), apart=int(m.group(10) or 1),
                       bank=int(m.group(11)) if m.group(11) else None)
        if not d or bool(m.group(7)) != (d['mask'] is not None) or not 8 <= d['w'] <= 128 or d['w'] % 8 or not 1 <= d['h'] <= 192 or d['order'] == 'cells' and d['h'] % 8 or not 1 <= d['n'] <= 256 or not 1 <= d['apart'] <= 8:
            bad.append('`%s` line not read (%s): %s' % (GAME_KEY, GAME_FORM, v))
        else:
            out.append(d)
    return out, bad


def _plane(d, base):
    """[(address, x of its left pixel, y)] of one picture's or mask's bytes."""
    c, h = d['w'] // 8, d['h']
    at = {'rows': lambda x, y: y * c + x, 'rows to and fro': lambda x, y: y * c + (c - 1 - x if y & 1 else x), 'columns': lambda x, y: x * h + y, 'cells': lambda x, y: (y // 8 * c + x) * 8 + y % 8}[d['order']]
    return [(base + at(x, y) * d['apart'], 8 * x, y) for y in range(h) for x in range(c)]


def game_pictures(d, peek):
    """One game_mask_lines() line against the game's memory (peek(address)). -> ([(w, h, ink, mask or None, the mask's addresses, the picture's)], None), or
    ([], why it is refused): bytes outside the game's memory, a picture with no ink, a mask that does not hold the picture's own ink, or one that is only a box."""
    out = []
    for k in range(d['n']):
        at, planes = 'picture 0x%04X' % (d['picture'] + k * d['step']) + (', mask 0x%04X' % (d['mask'] + k * d['step']) if d['mask'] is not None else ''), []
        for base in (d['picture'], d['mask']) if d['mask'] is not None else (d['picture'],):
            pl = _plane(d, base + k * d['step'])
            if min(a for a, _, _ in pl) < 0x4000 or max(a for a, _, _ in pl) > 0xFFFF:
                return [], '%s: not in the game\'s memory' % at
            planes.append(({(x + i, y) for a, x, y in pl for i in range(8) if peek(a) >> (7 - i) & 1}, [a for a, _, _ in pl]))
        ink, inked = planes[0]
        if d['mask'] is None:
            if not ink:
                return [], '%s: no ink there' % at
            out.append((d['w'], d['h'], ink, None, [], inked))
            continue
        mask, addrs = planes[1]
        box = {(x, y) for x in range(d['w']) for y in range(d['h'])}
        if not d['set']:
            mask = box - mask
        if not ink:
            return [], '%s: no ink there' % at
        if ink - mask:
            return [], '%s: %d of the picture\'s %d ink pixels are outside that mask: it is not this picture\'s' % (at, len(ink - mask), len(ink))
        x0, y0, x1, y1 = _box(mask)
        if len(mask) >= FULL_SHARE * len(box) or len(mask) == (x1 - x0 + 1) * (y1 - y0 + 1):
            return [], '%s: the mask is a whole box, it tells no body from a gap' % at
        out.append((d['w'], d['h'], ink, mask, addrs, inked))
    return out, None


def report(name, masks):
    """Lines for the notes or a log: per frame the holes and gaps found and every doubt."""
    lines = []
    for i, m in enumerate(masks):
        lines.append('figure mask %s frame %d (%s): %d hole(s), %d px; %d gap px open inside the outline; %d body paper px'
                     % (name, i, m.source, len(m.holes), len(m.hole_pixels()), len(m.gaps), len(m.body - m.ink)))
        lines += ['FIGURE MASK DOUBT %s frame %d: %s' % (name, i, t) for _, t in m.doubts]
    return lines


def problems(mask, opaque, surround=1):
    """A build's opaque pixels for a frame ({(x, y)}) against its Mask: -> [faults]. A filled hole or gap: opaque pixels
    over see-through ones more than `surround` pixels from the body (the paper surround or outline of that width is
    allowed; 0: none). A punched body: body pixels that are not opaque."""
    opaque, bad = set(opaque), []
    near = set(mask.body)
    for _ in range(surround):
        near |= {(x + dx, y + dy) for x, y in near for dx, dy in _N4 + _ND}
    filled = (opaque & mask.see_through()) - near
    if filled:
        bad.append('%d opaque pixels fill a hole or gap of the figure (first at %d,%d): the scenery must show there'
                   % ((len(filled),) + min(filled)))
    punched = mask.body - opaque
    if punched:
        bad.append('%d body pixels are see-through (first at %d,%d): the figure is solid inside its body'
                   % ((len(punched),) + min(punched)))
    return bad


def _art(rows):
    """Selftest pictures: '#' ink, anything else paper."""
    w = max(len(r) for r in rows)
    return w, len(rows), {(x, y) for y, r in enumerate(rows) for x, c in enumerate(r) if c == '#'}


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    apart = _art(['..#######...',       # a walker, legs apart and open at the feet; two 1-pixel eyes, a 2-pixel belt gap
                  '..#.###.#...',
                  '..#######...',
                  '...#####....',
                  '.#########..',
                  '.##.....##..',
                  '.#########..',
                  '..###.###...',
                  '.###...###..',
                  '.##.....##..',
                  '##.......##.',
                  '##.......##.'])
    near = _art(['..#######...',        # the same walker, feet together: the space between the legs is closed at the bottom
                 '..#.###.#...',
                 '..#######...',
                 '...#####....',
                 '.#########..',
                 '.##.....##..',
                 '.#########..',
                 '..###.###...',
                 '..###.###...',
                 '..##...##...',
                 '..##...##...',
                 '..#######...'])
    one = body_masks([apart])[0]
    eyes, belt = {(3, 1), (7, 1)}, {(x, 5) for x in range(3, 8)}
    legs = {(5, 7), (4, 8), (5, 8), (6, 8)} | {(x, 9) for x in range(3, 8)} | {(x, y) for x in range(2, 9) for y in (10, 11)}
    want(legs <= one.gaps and not legs & one.body, 'legs apart: the gap is not see-through: %r' % sorted(legs - one.gaps))
    want(eyes <= one.body and belt <= one.body and not one.holes, 'legs apart: eyes or belt not body: %r' % one.holes)
    want(not problems(one, one.body) and not problems(one, one.body | {p for p in one.see_through()
                                                                      if any((p[0] + dx, p[1] + dy) in one.body for dx, dy in _N4 + _ND)}),
         'the body, or the body with a 1-pixel surround, read as a fault')
    # legs together in one frame and apart in another: the closed space is still a hole (it is open in the other frame)
    two = body_masks([apart, near])
    shut = {(5, 7), (5, 8)} | {(x, y) for x in (4, 5, 6) for y in (9, 10)}
    want(shut <= two[1].hole_pixels() and not shut & two[1].body, 'legs together: the space is not a hole: %r' % two[1].holes)
    want(eyes <= two[1].body and eyes <= two[0].body and belt <= two[1].body, 'two frames: eyes or belt not body')
    alone = body_masks([near])[0]
    want(shut <= alone.hole_pixels(), 'one frame, legs closed at the feet: a plain region 3 wide is not a hole')
    # a narrow closed slit is body on its own evidence (small) and a hole once another frame shows it open, with the doubt
    slit = _art(['.#####.', '.#####.', '.##.##.', '.##.##.', '.#####.'])
    wide = _art(['.#####.', '.#####.', '.##.##.', '.##.##.', '.##.##.'])
    want(not body_masks([slit])[0].holes and {(3, 2), (3, 3)} <= body_masks([slit])[0].body, 'a 1-pixel slit alone is not body')
    s2 = body_masks([slit, wide])[0]
    want({(3, 2), (3, 3)} <= s2.hole_pixels() and any('open to the outside in frame 1' in t for _, t in s2.doubts),
         'a slit open in another frame: no hole or no doubt: %r %r' % (s2.holes, s2.doubts))
    # a face: a wide enclosed region with detail inside stays body; the same region plain is a hole, small ones a doubt
    face = _art(['.#######.', '.#.....#.', '.#.#.#.#.', '.#.....#.', '.#.###.#.', '.#.....#.', '.#######.'])
    ring = _art(['.#######.', '.#.....#.', '.#.....#.', '.#.....#.', '.#.....#.', '.#.....#.', '.#######.'])
    want(not body_masks([face])[0].holes and len(body_masks([face])[0].body) == 49, 'a face with detail is not body')
    rg = body_masks([ring])[0]
    want(len(rg.hole_pixels()) == 25 and any('large part' in t for _, t in rg.doubts) and not rg.see_through(sure=True),
         'a ring is not a hole with its doubt')
    dot = _art(['############', '#...########', '#...########', '#...########', '############', '############'])
    want(body_masks([dot])[0].holes and any('shape alone' in t for _, t in body_masks([dot])[0].doubts), 'a small plain region: no doubt')
    # a thick wall round a wide plain region is one group: not a detail standing inside it
    thick = (24, 24, {(x, y) for x in range(24) for y in range(24) if not (7 <= x < 17 and 8 <= y < 16)})
    want([len(q) for q in body_masks([thick])[0].holes] == [80], 'a plain region in a thick wall is not a hole')
    # a corner-to-corner gap: the region meets the outside through a gap of no pixels: a hole when wide, body (doubt) when small
    leak = _art(['.#####.', '.#...#.', '.#...#.', '.#...#.', '..####.', '.#.....'])
    want(len(body_masks([leak])[0].hole_pixels()) == 9, 'a corner gap region is not a hole')
    eye = _art(['.####.', '.#.##.', '..###.', '.####.'])
    e = body_masks([eye])[0]
    want((2, 1) in e.body and any('corner' in t for _, t in e.doubts), 'an eye at a corner gap: not body or no doubt')
    # the game's mask wins over the heuristic, and the disagreement is recorded
    game = set(near[2]) | shut | belt     # the game's own mask covers the space between the legs, and leaves the eyes open
    g = body_masks([near], masks=[game])[0]
    want(g.source == 'game' and shut <= g.body and not shut & g.hole_pixels(), 'the game mask did not win (legs): %r' % g.holes)
    want((3, 1) in g.hole_pixels() and (7, 1) in g.hole_pixels() and len(g.doubts) == 3 and all('mask used' in t for _, t in g.doubts),
         'the game mask did not win (eyes) or no doubt recorded: %r %r' % (g.holes, [t for _, t in g.doubts]))
    want(and_mask([0b10011111, 0xFF]) == {(1, 0), (2, 0)}, 'and_mask read wrong')
    want(pixels([0x18, 0x81])[2] == {(3, 0), (4, 0), (0, 1), (7, 1)} and body_masks([pixels([0xFF, 0x81, 0xFF])])[0].rows()
         == [0xFF, 0xFF, 0xFF], 'pixels or rows wrong')
    # overrides by frame and rectangle, from the notes
    ov, pb = overrides('- Figure mask: walker frame 1 3,7-7,10 body: the game fills it\n- Figure mask: walker frame all 3,1-3,1 hole: '
                       'a window\n- Figure mask: walker 3,1 hole\n- Figure mask: walker frame 0 1,1-2,2 body:\n')
    want(ov == {'walker': [(1, (3, 7, 7, 10), 'body'), (None, (3, 1, 3, 1), 'hole')]} and len(pb) == 2, 'override lines read wrong: %r %r' % (ov, pb))
    # the game's own mask, read where the notes say: a figure of 16 x 8 with a black face; its bytes in every order, and what is refused
    ink_, mask_ = [0x3FFC, 0x2004, 0x2004, 0x3FFC, 0x0180, 0x0660, 0x0C30, 0x0C30], [0x7FFE, 0x7FFE, 0x7FFE, 0x7FFE, 0x03C0, 0x0FF0, 0x1E78, 0x1E78]
    for order, at in (('rows', lambda x, y: 2 * y + x), ('rows to and fro', lambda x, y: 2 * y + (1 - x if y & 1 else x)), ('columns', lambda x, y: 8 * x + y), ('cells', lambda x, y: 8 * x + y)):
        for word, flip in (('set', 0), ('clear', 0xFF)):
            mem = bytearray(65536)
            for y in range(8):
                for x in (0, 1):
                    mem[0x9000 + 2 * at(x, y)] = ink_[y] >> (8 - 8 * x) & 255
                    mem[0x9001 + 2 * at(x, y)] = (mask_[y] >> (8 - 8 * x) & 255) ^ flip
            line = '- Game mask: hero: picture 0x9000, mask 0x%%04X, 16x8, %s, %s, bytes 2 apart: 0xE760 draws through it' % (order, word)
            (d,), no = game_mask_lines(line % 0x9001)
            got, why = game_pictures(d, mem.__getitem__)
            want(not no and why is None and got[0][2:4] == (pixels(ink_, 16)[2], pixels(mask_, 16)[2]), 'game mask, %s, %s: %s' % (order, word, why))
            why = game_pictures(game_mask_lines(line % 0x9101)[0][0], mem.__getitem__)[1]
            want(why and ('outside that mask' in why if word == 'set' else 'whole box' in why), 'game mask at a wrong address: %s' % why)
            why = game_pictures(game_mask_lines(line % 0x9000)[0][0], mem.__getitem__)[1]
            want(word == 'set' or why and 'outside that mask' in why, 'game mask: the picture itself: %s' % why)
            if order == 'rows to and fro':                          # the same bytes read straight on are no picture of it
                got, why = game_pictures(game_mask_lines(line.replace(order, 'rows') % 0x9001)[0][0], mem.__getitem__)
                want(why or got[0][2] != pixels(ink_, 16)[2], 'game mask: rows to and fro read as rows gave the same picture')
    mem[0x9101:0x9121:2] = bytes(16)
    want('whole box' in str(game_pictures(game_mask_lines(line % 0x9101)[0][0], mem.__getitem__)[1]), 'a mask that is a box was taken')
    want([len(x) for x in game_mask_lines('- Game mask: none\n- Game mask: hero: the bytes at 0x9000\n' + line % 0x9001 + '\n' + (line % 0x9001).split(': 0xE760')[0])] == [1, 2],
         'game mask lines read wrong')
    o = body_masks([apart, near], overrides=ov['walker'])
    want(shut <= o[1].body and not shut & o[1].hole_pixels() and legs <= o[0].gaps, 'override body by frame wrong')
    want(all((3, 1) in m.hole_pixels() and (3, 1) not in m.body and (7, 1) in m.body for m in o), 'override hole for all frames wrong')
    want(not any(d[0] <= shut for d in o[1].doubts), 'an override left its doubt standing')
    try:
        body_masks([apart], overrides=[(None, (0, 0, 1, 1), 'maybe')])
        want(False, 'an unknown override kind was accepted')
    except ValueError:
        pass
    rep = report('walker', two)
    want(len([t for t in rep if t.startswith('figure mask walker frame')]) == 2 and '1 hole(s), 8 px' in rep[1 + len(two[0].doubts)],
         'report wrong: %r' % rep)
    # negatives: a filled leg gap and an eye punched through are caught; the right mask is not
    boxed = {(x, y) for x in range(apart[0]) for y in range(apart[1])}
    want(any('fill a hole or gap' in t for t in problems(one, boxed)), 'negative: a box-filled figure passed')
    want(any('fill a hole or gap' in t for t in problems(two[1], two[1].body | shut, surround=0)), 'negative: a filled leg hole passed')
    filled_legs = one.body | legs
    want(any('fill a hole or gap' in t for t in problems(one, filled_legs)), 'negative: a filled leg gap passed')
    want(any('body pixels are see-through' in t for t in problems(one, one.body - {(3, 1)})), 'negative: a punched eye passed')
    want(not problems(two[1], two[1].body), 'the right mask read as a fault')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('figmask selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
