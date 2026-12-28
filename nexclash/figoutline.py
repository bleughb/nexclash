"""The figure outline option: a 1-pixel outline in one fixed colour round each sprite figure, as an NXC menu option any engine
can expose (shared plumbing, no game in it).

A solid figure is solid inside its body. Its outline comes from the figure's shape (outline()), or takes the place of the
surround the original's own mask clears round it (trim()); it is never drawn in the colour of the cells behind.
The outline rule (owner, 2026-12-22, after a look at a build with a thick 8-neighbour outline): an outline pixel is a pixel
outside the figure that touches a figure pixel directly above, below, left or right of it - never a diagonal neighbour,
never more than 1 pixel thick - and the whole outline is one fixed colour chosen per game (never sampled from the cells,
never different per figure); the engine records where it sets that colour so it can change after a board test.
When (owner, 2026-12-22, replacing the 2026-12-21 contrast rule): outlines are on by default when the sprites are single
colour ("outlines are tricky and aesthetic, generally YES, when sprites are single colour"); the default build carries it
and the NXC menu line MENU (a toggle, off on every menu) gives the build without it. A game whose original has its own
see-through effect is solid by default like any other; the original's look (see-through, outline only) is an NXC option. Where an engine has no outline by default (a multi-colour
sprite set, or an owner's word for that game), MENU_ON (off on every menu) gives the build with it (toggle_on()).
Engines add the entry to NAME_outputs.json "toggles" and say it in the A1 notes as `- Figure outline: mask|shape:
<evidence>` (or `none: <why>`). The bulk look (tools/bulkmode.missing_surround) still measures contrast: it fails a
figure that does not stand out and has no surround.

Covered parts (card patch.covered-outline): scenery, a figure in front or a window's edge takes body dots away; the outline
and inside dots beside them must go with them. lone() says which, a verify counts them with Hidden and report().
"""
from . import runchecks

MENU = 'No figure outlines'      # the menu line (at most 25 characters): off on every menu, so the outline is the default
WHAT = 'figures without the 1-pixel outline round them; the default build has it'
MENU_ON = 'Figure outlines'      # where the default has none: off on every menu, so no outline is the default
WHAT_ON = 'a 1-pixel outline round each figure; the default build has none'
NOTE_KEY = '- Figure outline:'
KINDS = ('mask', 'shape', 'none')   # mask: the body from the game's own mask, its surround trimmed to the 1-pixel outline (trim());
#                                     shape: 1 pixel from the figure's shape (no mask); none: no outline by default (MENU_ON gives it)


NEAR4 = ((1, 0), (-1, 0), (0, 1), (0, -1))      # up, down, left, right: the only neighbours that make an outline pixel


def outline(shape):
    """The 1-pixel outline of a figure with no separate mask: {(x, y)} figure pixels -> {(x, y)} pixels outside the
    figure that touch a figure pixel directly above, below, left or right (4 neighbours; owner 2026-12-22: no diagonals),
    to be drawn in the game's one outline colour."""
    shape = set(shape)
    return {(x + dx, y + dy) for x, y in shape for dx, dy in NEAR4} - shape


def trim(ink, mask):
    """A game's own mask -> (body pixels, outline pixels): the surround the mask clears round the figure taken off, and the
    1-pixel outline of what is left (outline()). A game's surround may be wider than 1 pixel or go round the corners, and the
    outline rule holds for it too. A layer of the mask's edge is surround when at least half of it is not ink; a mask with no
    surround stays whole. ink: the figure's ink pixels; mask: every pixel its mask covers."""
    ink, body = set(ink), set(ink) | set(mask)
    while body:
        edge = {(x, y) for x, y in body if any((x + dx, y + dy) not in body for dx, dy in NEAR4)}
        off = edge - ink
        if len(off) * 2 < len(edge):
            break
        off |= {(x, y) for x, y in body - ink if sum((x + dx, y + dy) in off for dx, dy in NEAR4) >= 2}     # its inner corners
        body -= off
    return body, outline(body)


def mask_from_shape(rows):
    """A sprite's mask with its 1-pixel surround from its shape: rows of ints (bit 7 the left pixel, one byte per row, or
    wider ints with width in bits as len) -> rows one pixel wider each side and one row taller above and below, as
    (width, [int rows]): a set bit is inside the mask (the figure or its surround)."""
    w = max((r.bit_length() for r in rows), default=0)
    w = max(w, 8)
    shape = {(w - 1 - b, y) for y, r in enumerate(rows) for b in range(w) if r >> b & 1}
    full = {(x + 1, y + 1) for x, y in shape | outline(shape)}
    W, H = w + 2, len(rows) + 2
    return W, [sum(1 << (W - 1 - x) for x in range(W) if (x, y) in full) for y in range(H)]


def toggle(without, loading=None, colours=None):
    """The NAME_outputs.json "toggles" entry for the option: without = the build with no outline (same length and layout
    as the default build); loading / colours as nxcout.manifest reads them. -> {MENU: {...}}."""
    return {MENU: {'logic': False, 'what': WHAT, 'default': without, 'loading': loading, 'colours': colours or {}}}


def toggle_on(with_outline, loading=None, colours=None):
    """The "toggles" entry where the figures already contrast (no outline by default): with_outline = the build with the
    outline (same length and layout as the default build). -> {MENU_ON: {...}}."""
    return {MENU_ON: {'logic': False, 'what': WHAT_ON, 'default': with_outline, 'loading': loading, 'colours': colours or {}}}


def setting(notes):
    """The A1 notes' figure outline line: -> (kind or None, evidence or problem). None when the notes have no line."""
    import re
    for line in notes.splitlines():
        if line.startswith(NOTE_KEY):
            v = line[len(NOTE_KEY):].strip()
            m = re.match(r'(?i)(%s)(?:\s+needed)?\s*(?::\s*(.*)|(\(.*)|)$' % '|'.join(KINDS), v)     # also `none (why)`, `none needed: why`
            if not m:
                return None, 'the figure outline line names no kind (%s): %s' % ('|'.join(KINDS), v)
            return m.group(1).lower(), (m.group(2) or m.group(3) or '').strip()
    return None, ''


def lone(body, on_show, line):
    """The outline and inside dots that must not show. body: every body dot of the figure's picture at its place; on_show: those
    the build shows (the rest is covered: scenery, a figure in front, a window's edge); line: its outline and inside dots. A dot
    beside (up, down, left, right) a covered body dot shows only when it also touches a body dot on show."""
    body = set(body)
    on_show = body & set(on_show)
    covered = body - on_show
    near = lambda p, dots: any((p[0] + dx, p[1] + dy) in dots for dx, dy in NEAR4)     # noqa: E731
    return {p for p in line if near(p, covered) and not near(p, on_show)}


HIDDEN = 'outline or inside beside a covered part'


class Hidden:
    """add() once a pass of the verify, for the dots the BUILD shows; report() once at the end."""

    def __init__(self):
        self.passes, self.covered, self.bad, self.dots, self.first = 0, 0, 0, 0, None

    def add(self, frame, figures):
        """figures: (body, body_on_show, line_on_show) each, screen places -> the dots left on show alone"""
        left, cut = set(), False
        for body, on_show, line in figures:
            body, on_show = set(body), set(on_show)
            cut = cut or bool(body - on_show)
            left |= lone(body, on_show, line)
        self.passes += 1
        self.covered += cut
        if left:
            self.bad += 1
            self.dots += len(left)
            self.first = self.first or (frame, min(left))
        return left


def report(checks, seen, most=0, why=''):
    """-> the line of the verify's output. A limit (a cure that costs too much speed) is declared as BOTH most (passes it may
    happen in) and why; the count is printed whether it is within the limit or not."""
    why = str(why or '').strip()
    text = '%s: %d of %d passes (%d with a covered part)' % (HIDDEN, seen.bad, seen.passes, seen.covered)
    if seen.bad:
        text += ', %d dots, first at frame %s: %s' % ((seen.dots,) + seen.first)
    if most or why:
        text += '; declared limit %d passes: %s' % (most, why or 'NO REASON GIVEN')
    if not seen.passes:
        status, said = 'not measured', 'no pass was looked at'
    else:
        status = 'fail' if seen.bad and not (why and seen.bad <= most) else 'pass'
        said = text if seen.bad or most else ''
    runchecks.add(checks, HIDDEN, status, said, True, dict(passes=seen.passes, covered=seen.covered, bad=seen.bad, most=most))
    return text


def _t_hidden():
    bad = []
    body = {(x, y) for x in range(4, 10) for y in range(4, 12)}
    line = outline(body)
    wet = {p for p in body if p[1] < 9}                       # the legs stand behind something from line 9 on
    scenery = {p for p in line if p[1] >= 9}                  # the line's own dots under it go with the scenery cut
    cut = line - scenery
    for what, on_show, shown_line, most, why, status in (
            ('nothing covered', body, line, 0, '', 'pass'), ('outline left beside covered legs', wet, line, 0, '', 'fail'),
            ('trimmed', wet, cut - lone(body, wet, cut), 0, '', 'pass'), ('within a declared limit', wet, line, 1, 'pace', 'pass'),
            ('a limit with no reason', wet, line, 1, ' ', 'fail'), ('over the limit', wet, line, 0, 'pace', 'fail')):
        seen, checks = Hidden(), []
        seen.add(7, [(body, on_show, shown_line)])
        text = report(checks, seen, most, why)
        if checks[0]['status'] != status or HIDDEN not in text:
            bad.append('hidden outline, %s: %s, %s' % (what, checks[0]['status'], text))
    checks = []
    report(checks, Hidden())
    if checks[0]['status'] != 'not measured':
        bad.append('hidden outline: no pass counted as proof')
    hollow = {(x, y) for x in range(9) for y in range(9) if x in (0, 8) or y in (0, 8)}
    inside = {(x, y) for x in range(1, 8) for y in range(1, 8)}
    if lone(hollow, hollow, inside | outline(hollow)):
        bad.append('hidden outline: an uncovered inside or outline dot taken off')
    return bad


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    dot = {(5, 5)}
    want(outline(dot) == {(4, 5), (6, 5), (5, 4), (5, 6)}, 'outline of one pixel wrong (4 neighbours, no diagonals)')
    bar = {(x, 5) for x in range(3, 7)}
    ring = outline(bar)
    near4 = lambda p: any((p[0] + dx, p[1] + dy) in bar for dx, dy in NEAR4)     # noqa: E731
    want(len(ring) == 10 and all(near4(p) for p in ring), 'outline of a bar: not the 4-neighbour ring: %r' % sorted(ring))
    # negatives: the faults the owner saw (2026-12-22) are not in the generator's output
    want(not ring & {(2, 4), (7, 4), (2, 6), (7, 6)}, 'diagonal outline pixel: a corner filled')
    want(not ring & {(x, 3) for x in range(2, 8)}, 'outline 2 px thick: a second ring drawn')
    # the game's own surround: 1 pixel with the corners, or 2 pixels, trimmed to the 1-pixel ring; a mask without one stays whole
    man = {(x, y) for x in range(4, 14) for y in range(4, 16) if not (x < 7 and y > 11)}
    line = {p for p in man if any((p[0] + dx, p[1] + dy) not in man for dx, dy in NEAR4)}      # ink round a paper body
    wide = lambda n: {(x + dx, y + dy) for x, y in man for dx in range(-n, n + 1) for dy in range(-n, n + 1)}     # noqa: E731
    want(trim(line, man) == (man, outline(man)) and trim(line, wide(1)) == (man, outline(man)) and trim(line, wide(2)) == (man, outline(man))
         and trim(line, man | outline(man)) == (man, outline(man)), 'a mask surround not trimmed to the 1-pixel outline')
    want(len(MENU) <= 25, 'menu line too long')
    w, rows = mask_from_shape([0x18, 0x18])
    want(w == 10 and rows == [0x030, 0x078, 0x078, 0x030], 'mask from shape wrong: %r' % rows)
    t = toggle('x_nooutline.nex')
    want(t[MENU]['default'] == 'x_nooutline.nex' and t[MENU]['logic'] is False, 'toggle entry wrong')
    t = toggle_on('x_outline.nex')
    want(t[MENU_ON]['default'] == 'x_outline.nex' and t[MENU_ON]['logic'] is False and len(MENU_ON) <= 25, 'toggle_on entry wrong')
    want(setting('- Figure outline: none: black figures on coloured paper')[0] == 'none', 'setting none read wrong')
    want([setting('- Figure outline: ' + t)[0] for t in ('none (owner 2026-01-02: black figures)', 'none needed: opaque tiles', 'none', 'shape by hand: x',
                                                       'mask or shape: x')] == ['none', 'none', 'none', None, None], 'an old or unclear line read wrong')
    want(setting('- Figure outline: mask: the original clears a ring round each figure') == ('mask', 'the original clears a ring round each figure')
         and setting('x')[0] is None and setting('- Figure outline: maybe')[0] is None, 'setting read wrong')
    return bad + _t_hidden()


if __name__ == '__main__':
    b = selfcheck()
    print('figoutline selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
