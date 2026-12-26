"""The see-through effect detector: does the ORIGINAL draw a figure so that the scenery shows through it? Shared plumbing,
no game in it.

The default design stands: a sprite is solid inside its figure's body (nexclash/figmask.py), in front of the scenery. Some
originals make a look of their own out of the lack of a mask: the figure XORed or ORed over the scenery, the figure wearing
the colours of the cells it crosses, a mask that leaves the scenery showing inside the figure. Owner, 2026-12-22: "the
standing design is the default, but the engine needs to detect any clever transparency or see through effects." A figure
with such an effect keeps it as an NXC option (the original's look beside the default one): a matter of taste is an option,
not a guess.

PROVISIONAL RULE (one game seen with the effect so far; to be revised as more games show it). A figure is a
  candidate  when one of these is measured, each with its kind and its evidence:
             xor        its plotter XORs the screen byte and its draws toggle OFF ink that is not its own (XOR_SHARE of its
                        draws or more): the scenery shows inverted inside the figure;
             or         its plotter ORs the screen byte, keeps ink that is not its own in the bytes it draws in (OR_SHARE or
                        more) and never clears any: the scenery's ink shows inside the figure, no mask;
             attribute  it comes into colour cells nobody paints for it (TAKEN_SHARE of its arrivals or more) and so shows
                        in INKS or more of the scenery's inks: it changes colour with what is behind it;
             mask       the game's own mask leaves an enclosed opening where the figure's shape is closed: the scenery shows
                        inside the figure by the game's own choice;
  unsure     when a measure is between the thresholds, or only the coarse facts are known (an XOR or OR plotter, no count of
             what it crossed): never a silent guess, A1 looks and says;
  plain      otherwise: a masked figure, or one that never crosses scenery in the runs (nothing shows through nothing).
Evidence comes from three places, any of them missing: the survey's counts (from_survey(): surveypred's `see` block per
store instruction, else the coarse facts of an older survey), the original's own pictures at two moments (from_pictures():
the colours a moved figure shows against the colours its cells had), and a figure's frames with the game's masks
(from_masks()). line() gives the notes line the survey prints for A1 to copy into the Patch plan:
`- See-through effect: yes|no|unsure: <figures, kinds, evidence>`; `yes` is kept as an NXC option
(`Solid figures` where the game's default is the see-through look).
"""
import re

from . import figmask

NOTE_KEY = '- See-through effect:'
MENU = 'Original see-through'     # the NXC menu line (at most 25 characters): off on every menu, the solid default stands
WHAT = 'the figures as the original shows them: the scenery through them (XOR / OR, cell colours); the default build has them solid'
KINDS = ('xor', 'or', 'attribute', 'mask')
CANDIDATE, PLAIN, UNSURE = 'candidate', 'plain', 'unsure'
MIN_DRAWS = 50          # draws of one store instruction before its counts say anything
XOR_SHARE = 0.02        # share of an XOR plotter's draws that toggle off ink not its own: candidate (any at all: unsure)
OR_SHARE = 0.02         # the same for an OR plotter's draws that keep ink not its own
MIN_ARRIVALS = 20       # arrivals of a figure in colour cells before the colour count says anything
TAKEN_SHARE = 0.5       # share of the arrivals into cells nobody painted for it (above UNSURE_SHARE: unsure)
UNSURE_SHARE = 0.2
INKS, INK_SHARE = 2, 0.1   # inks the figure is seen in (each this share of the taken arrivals) for a colour change
NO_COLOUR = 0.01        # coarse: a plotter writing fewer colour bytes than this share of its pixel bytes paints no colours
BIG = 96                # pictures: a changed region of more cells than this is a new room, not a figure


class Finding(object):
    """One figure's verdict. word: candidate | plain | unsure; kinds: [(kind, evidence)] measured; notes: what was unsure
    or missing."""
    def __init__(self, figure, word=PLAIN, kinds=None, notes=None):
        self.figure, self.word, self.kinds, self.notes = figure, word, list(kinds or []), list(notes or [])

    def text(self):
        said = '; '.join(['%s: %s' % kv for kv in self.kinds] + self.notes)
        return '%s: %s%s' % (self.figure, self.word, ' (%s)' % said if said else '')

    def as_dict(self):
        return {'figure': self.figure, 'word': self.word, 'kinds': [list(kv) for kv in self.kinds], 'notes': self.notes}


def _settle(f):
    """candidate with a kind measured; unsure with a doubt and no kind; plain with neither."""
    f.word = CANDIDATE if f.kinds else UNSURE if f.notes else PLAIN
    return f


def _colours(c, f, who):
    """The attribute kind from one store instruction's arrival counts (surveypred `see`)."""
    painted, taken, inks = c.get('painted', 0), c.get('taken', 0), c.get('inks') or {}
    n = painted + taken
    if n < MIN_ARRIVALS:
        return
    seen = sorted(int(k) for k, v in inks.items() if v >= INK_SHARE * max(taken, 1))
    share = taken / float(n)
    if share >= TAKEN_SHARE and len(seen) >= INKS:
        f.kinds.append(('attribute', '%s came into %d colour cells, %d of them painted by nobody for it, and showed in %d inks (%s): '
                        'it wears the colours of the scenery' % (who, n, taken, len(seen), ', '.join('%d%s' % (i & 7, ' bright' if i & 0x40 else '') for i in seen))))
    elif share >= UNSURE_SHARE and len(seen) >= INKS:
        f.notes.append('%d of %d arrivals in cells painted by nobody for it, in %d inks: some of its figures may wear the '
                       'scenery\'s colours' % (taken, n, len(seen)))


def from_survey(measured, routines=()):
    """The survey's `measured` block (and its routines table) -> [Finding], one per figure store instruction (the `see`
    block), else per figure plotter routine from the coarse facts. A figure here is what one plotter draws."""
    measured, out = measured or {}, []
    starts = sorted(r['routine'] for r in routines or () if isinstance(r.get('routine'), int))
    inside = lambda pc: max([s for s in starts if s <= pc < s + 0x200] or [None], key=lambda s: -1 if s is None else s)
    see = measured.get('see')
    if see:
        for pc, c in sorted(see.items(), key=lambda kv: int(kv[0])):
            pc, draws = int(pc), c.get('draws', 0)
            who = 'the figures stored at 0x%04X%s' % (pc, ' (routine 0x%04X)' % inside(pc) if inside(pc) is not None else '')
            f = Finding(who)
            if draws < MIN_DRAWS:
                continue
            if measured.get('play_runs') and c.get('in_play') == 0:
                f.notes.append('it never drew while play went on: a menu\'s text, a title or a picture between levels, no figure')
                out.append(f)
                continue
            if c.get('kind') == 'xor':
                n = c.get('inverts', 0)
                if n >= XOR_SHARE * draws:
                    f.kinds.append(('xor', '%d of %d XOR draws toggled off ink that was not its own: the scenery shows inverted '
                                    'inside the figure' % (n, draws)))
                elif n:
                    f.notes.append('%d of %d XOR draws crossed ink not its own: under the %.0f %% that makes a look of it'
                                   % (n, draws, XOR_SHARE * 100))
            else:
                n, cl = c.get('keeps', 0), c.get('clears', 0)
                if cl:
                    pass                                    # it clears what it covers: a mask, plain
                elif n >= OR_SHARE * draws:
                    f.kinds.append(('or', '%d of %d OR draws kept ink that was not its own in the byte and none cleared any: the '
                                    'scenery\'s ink shows inside the figure, no mask' % (n, draws)))
                elif n:
                    f.notes.append('%d of %d OR draws kept ink not its own and none cleared any: few, look at it' % (n, draws))
            _colours(c, f, who)
            out.append(_settle(f))
        return out
    xor = {int(k): v for k, v in (measured.get('xor_pcs') or {}).items()}
    for r in routines or ():
        a = r.get('routine')
        if not isinstance(a, int) or r.get('role') != 'figure plotter' or not r.get('pixel_bytes'):
            continue
        nxt = min([s for s in starts if s > a] or [0x10000])
        n = sum(v for pc, v in xor.items() if a <= pc < min(nxt, a + 0x200))
        basis = r.get('role_basis') or ''
        f = Finding('the figures of the plotter at 0x%04X' % a)
        bare = None
        if n >= MIN_DRAWS or basis.startswith('XOR'):
            bare = 'xor', 'an XOR plotter (%s), no mask' % ('%d screen bytes stored as XOR of the byte read' % n if n else 'by its code')
        elif basis.startswith('OR'):
            bare = 'or', 'an OR plotter by its code, no mask'
        no_colour = r.get('attr_bytes', 0) < NO_COLOUR * r['pixel_bytes'] and measured.get('attr_writes', 0) >= MIN_ARRIVALS
        if bare and no_colour:
            f.kinds += [(bare[0], bare[1] + ': whatever it crosses shows through it'),
                        ('attribute', 'it stores %d colour bytes for %d pixel bytes in a game that paints colours (%d colour '
                         'writes): its figures wear the colours of the cells they cross'
                         % (r.get('attr_bytes', 0), r['pixel_bytes'], measured['attr_writes']))]
            f.notes.append('coarse facts only (a survey before the `see` counts): what it crossed was not counted, run the survey again')
        elif bare:
            f.notes.append(bare[1] + ', and what it crossed was not counted (a survey before the `see` counts): run the survey '
                           'again, or look at it over scenery')
        out.append(_settle(f))
    return out


def _cells(pic):
    """An RGB picture of the display (256 x 192, 3 bytes a pixel) -> per colour cell the tuple of its 64 pixel colours."""
    out = []
    for cy in range(24):
        for cx in range(32):
            out.append(tuple(bytes(pic[((cy * 8 + r) * 256 + cx * 8 + b) * 3:((cy * 8 + r) * 256 + cx * 8 + b) * 3 + 3])
                             for r in range(8) for b in range(8)))
    return out


def from_pictures(pics, name='the figure'):
    """The original's own pictures (RGB, 256 x 192) at two or more moments of one room -> [Finding] per moved figure: a group
    of touching cells whose pixels differ between two moments. Which moment holds the figure is not known, so a cell is
    read from both: it is `worn` when its pixels changed and it shows the same two colours at both moments (nothing was
    painted for the figure), `maybe` when one moment shows only one of the other's colours (the cell's other colour had no
    pixel yet, or the figure brought it). The figure's colour in a cell is one of the colours of its changed pixels; with no
    colour common to all its worn cells it is seen in more than one: it wears the scenery's colours, candidate (attribute).
    The same only with the `maybe` cells counted: unsure. A colour common to all, or cells that gained a colour: plain.
    XOR and OR cannot be told from a picture (a mask clears ink as an XOR does): that evidence is the survey's."""
    out = []
    grids = [_cells(p) for p in pics]
    for k in range(len(grids) - 1):
        a, b = grids[k], grids[k + 1]
        diff = {(i % 32, i // 32) for i in range(768) if a[i] != b[i]}
        for part in figmask._regions(diff):
            if not 2 <= len(part) <= BIG:
                continue
            worn, maybe = [], []
            for cx, cy in sorted(part):
                here, there = a[cy * 32 + cx], b[cy * 32 + cx]
                changed = frozenset(c for c, d in zip(here, there) if c != d) | frozenset(d for c, d in zip(here, there) if c != d)
                sa, sb = set(here), set(there)
                if sa == sb and len(sa) == 2:
                    worn.append(changed)
                elif sa < sb or sb < sa:
                    maybe.append(changed)
            f = Finding('%s at %d,%d (moments %d-%d)' % (name, min(p[0] for p in part) * 8, min(p[1] for p in part) * 8, k + 1, k + 2))
            n = len(part)
            if len(worn) >= max(2, TAKEN_SHARE * n) and not frozenset.intersection(*worn):
                f.kinds.append(('attribute', 'in %d of its %d cells the pixels changed and the cell kept its two colours, with no '
                                'colour common to them (%d colour pairs): it wears the colours of the scenery'
                                % (len(worn), n, len(set(worn)))))
            elif len(worn + maybe) >= max(2, TAKEN_SHARE * n) and not frozenset.intersection(*(worn + maybe)):
                f.notes.append('in %d of its %d cells no colour came that the cell did not show at one of the moments, and no '
                               'colour is common to them: the scenery\'s colours, or its own' % (len(worn + maybe), n))
            out.append(_settle(f))
    return out


def from_masks(name, frames, masks):
    """A figure's frames with the game's own masks (as nexclash/figmask.body_masks takes them) -> Finding: candidate (mask)
    when the game's mask leaves see-through what the shape encloses as body."""
    f = Finding(name)
    for i, m in enumerate(figmask.body_masks(frames, masks)):
        if m.source != 'game':
            continue
        opened = [t for _, t in m.doubts if 'leaves it see-through' in t]
        if opened:
            f.kinds.append(('mask', 'frame %d: %s' % (i, '; '.join(opened))))
    return _settle(f)


def verdict(findings):
    """-> (yes | no | unsure, the findings behind it): yes with any candidate; else unsure with any unsure; else no."""
    cand = [f for f in findings if f.word == CANDIDATE]
    doubt = [f for f in findings if f.word == UNSURE]
    return ('yes', cand) if cand else ('unsure', doubt) if doubt else ('no', [])


def line(findings):
    """The notes line (the survey prints it; A1 copies it into the Patch plan)."""
    word, which = verdict(findings)
    if word == 'no':
        return '%s no: %d figure plotter(s) measured, none draws the scenery through its figures; the default (solid) stands' % (
            NOTE_KEY, len(findings))
    tail = ('kept as an NXC option (`%s`, off on every menu); the default build stays solid' % MENU if word == 'yes' else
            'not decided by the counts: look at the original over scenery and write yes or no with what it shows')
    return '%s %s: %s. %s (provisional rule, nexclash/seethrough.py)' % (NOTE_KEY, word, ' | '.join(f.text() for f in which), tail)


def setting(notes):
    """The notes' line -> (yes | no | unsure | None with no line, the words after it)."""
    for ln in (notes or '').splitlines():
        if ln.startswith(NOTE_KEY):
            v = ln[len(NOTE_KEY):].strip()
            w = v.split(':')[0].split()[0].lower().rstrip(',.;') if v else ''
            return (w if w in ('yes', 'no', 'unsure') else None), v
    return None, ''


SOLID_MENU = 'Solid figures'      # the menu line of a game whose default IS the see-through look (`- See-through: yes: ...`)


def option_needed(notes):
    """The menu line that offers the other look: solid where the game's default is see-through, else the see-through one."""
    return SOLID_MENU if re.search(r'(?im)^\s*-\s*See-through:\s*(?:yes|see-through)\b', notes or '') else MENU


def option_problem(notes, menu_lines):
    """`- See-through effect: yes` needs the NXC option: -> a problem, or None. menu_lines: the build's toggle names."""
    word, _ = setting(notes)
    need = option_needed(notes)
    if word == 'yes' and need not in (menu_lines or ()):
        return ('`%s yes` but the build has no `%s` option: the look that is not the default is kept as an NXC option%s'
                % (NOTE_KEY, need, ' (nexclash/seethrough.toggle)' if need == MENU else ' (the default is see-through here)'))
    if word == 'unsure':
        return '`%s unsure` is not an answer: look at the original over scenery and write yes or no with what it shows' % NOTE_KEY
    return None


def toggle(original, loading=None, colours=None):
    """The NAME_outputs.json "toggles" entry: original = the build that shows the figures as the original does (same length
    and layout as the default build). -> {MENU: {...}}."""
    return {MENU: {'logic': False, 'what': WHAT, 'default': original, 'loading': loading, 'colours': colours or {}}}


def _pic(cells):
    """Selftest picture: {(cx, cy): (paper RGB, ink RGB, 8 row bytes)} over black -> RGB bytes."""
    p = bytearray(256 * 192 * 3)
    for (cx, cy), (paper, ink, rows) in cells.items():
        for r in range(8):
            for b in range(8):
                o = ((cy * 8 + r) * 256 + cx * 8 + b) * 3
                p[o:o + 3] = bytes(ink if rows[r] >> (7 - b) & 1 else paper)
    return bytes(p)


def selfcheck():
    bad = []
    want = lambda ok, why: ok or bad.append(why)
    # 1 the first game seen with the effect, as its survey measured it before the `see` counts: one XOR plotter stores
    #   nearly every figure byte and almost no colours, in a game that paints many colours; its scenery plotter paints its own
    first = {'attr_writes': 345386, 'compose': {'over': 54497, 'xor': 1909252}, 'xor_pcs': {'37689': 1590338, '28242': 143345, '28259': 143345}}
    routines = [{'routine': 37680, 'role': 'figure plotter', 'pixel_bytes': 1371576, 'attr_bytes': 153},
                {'routine': 28216, 'role': 'figure plotter', 'pixel_bytes': 286690, 'attr_bytes': 86007},
                {'routine': 28279, 'role': 'attribute writer', 'pixel_bytes': 0, 'attr_bytes': 86007}]
    got = from_survey(first, routines)
    want(len(got) == 2 and got[0].word == CANDIDATE and [k for k, _ in got[0].kinds] == ['xor', 'attribute'] and got[1].word == UNSURE
         and line(got).startswith(NOTE_KEY + ' yes: the figures of the plotter at 0x9330') and MENU in line(got),
         'the first game\'s coarse facts are not a candidate: %s' % [f.text() for f in got])
    # 2 the same with the `see` counts: XOR draws that invert the scenery, arrivals in unpainted cells of three inks
    see = {'37689': {'kind': 'xor', 'draws': 9000, 'inverts': 2100, 'painted': 60, 'taken': 400, 'inks': {'1': 150, '5': 190, '69': 60}},
           '28242': {'kind': 'xor', 'draws': 5000, 'inverts': 0, 'painted': 900, 'taken': 0, 'inks': {}}}
    got = from_survey(dict(first, see=see), routines)
    want([f.word for f in got] == [PLAIN, CANDIDATE] and [k for k, _ in got[1].kinds] == ['xor', 'attribute']
         and 'routine 0x9330' in got[1].figure and verdict(got)[0] == 'yes', 'see counts: XOR over scenery not a candidate: %s'
         % [f.text() for f in got])
    # 3 a plain masked figure is not: it clears what it covers and paints its own cells; nor an XOR figure over clear paper
    masked = {'see': {'40000': {'kind': 'orand', 'draws': 8000, 'keeps': 900, 'clears': 2500, 'painted': 500, 'taken': 3, 'inks': {'7': 3}},
                      '41000': {'kind': 'xor', 'draws': 8000, 'inverts': 0, 'painted': 0, 'taken': 300, 'inks': {'7': 300}}}}
    got = from_survey(masked)
    want([f.word for f in got] == [PLAIN, PLAIN] and line(got).startswith(NOTE_KEY + ' no:'), 'a masked figure, or XOR over clear '
         'paper in one ink, is not plain: %s' % [f.text() for f in got])
    want(from_survey({'attr_writes': 5000, 'xor_pcs': {}}, [{'routine': 40000, 'role': 'figure plotter', 'pixel_bytes': 9000, 'attr_bytes': 4000,
                                                              'role_basis': 'masked / OR plotter: reads the screen byte'}])[0].word == PLAIN,
         'a coarse masked plotter is not plain')
    # a menu's text printer is no figure; the same counts drawn in play, or in a survey that does not say when, are
    text = {'40000': {'kind': 'orand', 'draws': 3706, 'keeps': 2776, 'clears': 0, 'in_play': 0}}
    got = [from_survey(dict(m, see={'40000': dict(text['40000'], **c)}))[0].word for m, c in (
        ({'play_runs': 1}, {}), ({'play_runs': 1}, {'in_play': 9000}), ({'play_runs': 0}, {}), ({'play_runs': 1}, {'in_play': None}))]
    want(got == [PLAIN, CANDIDATE, CANDIDATE, CANDIDATE] and line(from_survey({'play_runs': 1, 'see': text})).startswith(NOTE_KEY + ' no:'),
         'a menu\'s text printer named as figures, or a figure of play not: %s' % got)
    # 4 between the thresholds, or coarse XOR alone: unsure, said so, never yes
    got = from_survey({'see': {'40000': {'kind': 'xor', 'draws': 8000, 'inverts': 9}, '41000': {'kind': 'orand', 'draws': 900, 'keeps': 400},
                               '42000': {'kind': 'xor', 'draws': 20, 'inverts': 20}}})
    want([f.word for f in got] == [UNSURE, CANDIDATE] and got[1].kinds[0][0] == 'or', 'thresholds wrong: %s' % [f.text() for f in got])
    got = from_survey({'attr_writes': 0, 'xor_pcs': {'40009': 70000}}, [{'routine': 40000, 'role': 'figure plotter', 'pixel_bytes': 70000, 'attr_bytes': 0}])
    want(got[0].word == UNSURE and line(got).startswith(NOTE_KEY + ' unsure:') and 'look at the original' in line(got),
         'a coarse XOR plotter alone is not unsure: %s' % [f.text() for f in got])
    # 5 pictures: a ball seen in black over a blue cell and in red over a cyan one, the cells' own colours: worn
    #   (candidate); in black in both: one ink, plain; in its own white with the cells repainted: plain; into cells that
    #   showed one colour: unsure; a room change is no figure
    blue, cyan, black, red, white = (0, 0, 205), (0, 205, 205), (0, 0, 0), (205, 0, 0), (205, 205, 205)
    tile = [0xFF, 0x81, 0x81, 0x81, 0x81, 0x81, 0x81, 0xFF]
    ball = [0xFF, 0x99, 0xBD, 0xFF, 0xFF, 0xBD, 0x99, 0xFF]
    pics = lambda r1, r2: from_pictures([_pic(r1), _pic(r2)])
    room = {(4, 4): (blue, black, tile), (5, 4): (cyan, red, tile), (9, 9): (blue, black, tile)}
    got = pics(room, {**room, (4, 4): (blue, black, ball), (5, 4): (cyan, red, ball)})
    want(len(got) == 1 and got[0].word == CANDIDATE and got[0].kinds[0][0] == 'attribute' and '32,32' in got[0].figure,
         'pictures: a figure in the cells\' own two inks is no candidate: %s' % [f.text() for f in got])
    one = {(4, 4): (blue, black, tile), (5, 4): (cyan, black, tile)}
    got = pics(one, {(4, 4): (blue, black, ball), (5, 4): (cyan, black, ball)})
    want(len(got) == 1 and got[0].word == PLAIN, 'pictures: a figure in one ink read as an effect: %s' % [f.text() for f in got])
    got = pics(room, {**room, (4, 4): (blue, white, ball), (5, 4): (cyan, white, ball)})
    want(len(got) == 1 and got[0].word == PLAIN, 'pictures: a figure in its own ink is not plain: %s' % [f.text() for f in got])
    bare = {(4, 4): (blue, black, [0] * 8), (5, 4): (cyan, red, [0] * 8)}
    got = pics(bare, {(4, 4): (blue, black, ball), (5, 4): (cyan, red, ball)})
    want(len(got) == 1 and got[0].word == UNSURE, 'pictures: a figure into one-colour cells is not unsure: %s' % [f.text() for f in got])
    want(pics(room, {(cx, cy): (cyan, red, ball) for cx in range(32) for cy in range(8)}) == [], 'pictures: a room change read as a figure')
    # 6 masks: the game's mask leaving the eyes open is the game's own see-through; a mask covering the body is plain
    art = figmask._art(['.#####.', '.#.#.#.', '.#####.', '.#####.'])
    full = set(art[2]) | {(2, 1), (4, 1)}
    want(from_masks('walker', [art], [set(art[2])]).word == CANDIDATE and from_masks('walker', [art], [full]).word == PLAIN
         and from_masks('walker', [art], None).word == PLAIN, 'masks: an opening in the game\'s mask not found, or a full mask not plain')
    # the notes line and its option
    yes = NOTE_KEY + ' yes: the figures: candidate (xor: ...)'
    want(setting(yes)[0] == 'yes' and setting(NOTE_KEY + ' no: none')[0] == 'no' and setting('')[0] is None
         and option_problem(yes, ['No figure outlines']) and not option_problem(yes, list(toggle('x.nex')))
         and option_problem(NOTE_KEY + ' unsure: x', []) and not option_problem(NOTE_KEY + ' no: none', []) and len(MENU) <= 25,
         'the notes line or its option read wrong')
    own = '- See-through: yes: the original XORs the figures over scenery\n' + yes      # the default is the see-through look
    want(not option_problem(own, [SOLID_MENU]) and option_problem(own, []) and option_problem(own, [MENU])
         and option_problem(yes, [SOLID_MENU]), 'a see-through default asks for the solid option, a solid one for the see-through')
    return bad


if __name__ == '__main__':
    b = selfcheck()
    print('seethrough selfcheck: %s' % ('PASS' if not b else 'FAIL ' + '; '.join(b)))
    raise SystemExit(1 if b else 0)
