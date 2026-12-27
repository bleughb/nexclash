"""Visible colour cells: the proof that a new game's colour clash is gone on the SCREEN, not only in sprite pixels.
A verify that compares sprite pixels alone passes while figure colours still reach the screen's colour cells.
An engine's verify/auto calls report() once; selftest's stamp step (gate) refuses the verified stamp of a game at or
after CUTOFF without a passing report, and stores the method and counts in the record's stamp.
Passes only when cells checked > 0, cells still holding a figure colour == 0, and the ORIGINAL had figure cells
(> 0) or a stated reason it had none (otherwise the check could never fail)."""
import re

from . import runchecks

NAME = 'visible colour cells'
CUTOFF = 440                    # record "order" from which the gate applies (main's highest order was 439)
EDITION = re.compile(r'_ed[0-9a-f]{8}$')


def verdict(method, checked, figure, original, reason=''):
    """-> (status, why) for the four facts."""
    if not str(method or '').strip():
        return 'fail', 'no method stated'
    if figure:
        return 'fail', '%d visible colour cell(s) still hold a figure colour' % figure
    if not checked:
        return 'not measured', 'no visible colour cells were checked'
    if not original and not str(reason or '').strip():
        return 'fail', 'the original had no figure-coloured cells and no reason is stated: the check cannot fail'
    return 'pass', ''


def report(checks, method, checked, figure, original, original_zero_reason=''):
    """Record the check. method: short text (how the cells were read); checked: visible colour cells examined;
    figure: cells that still hold a figure colour; original: such cells in the ORIGINAL; original_zero_reason:
    why that is 0 (only then). -> the runchecks entry."""
    status, why = verdict(method, checked, figure, original, original_zero_reason)
    cov = dict(method=str(method), checked=int(checked), figure=int(figure), original=int(original))
    if original_zero_reason:
        cov['original_zero_reason'] = str(original_zero_reason)
    return runchecks.add(checks, NAME, status, why, True, cov)


SETTLE_LIMIT = 4                # frame ends in a row inside a draw loop before their cells count all the same


class Settled:
    """Counts for report() where the cells are read at each frame end and a frame can end inside the game's own draw loop
    (a figure half drawn, its colours not yet put right). loops: ((first, last PC), ...) of the declared draw loops only.
    at(pc, checked, held): one frame end; checked / held: the cell indexes read and those holding a figure colour; the key
    of a cell carries its screen where there are two. Mid-draw cells are not counted as they are: they are read again at the
    first frame end outside the loops and count if they still hold. A loop never seen left (SETTLE_LIMIT frame ends, or the
    run's end) counts what it showed, so a range that is the whole game excuses nothing."""

    def __init__(self, loops):
        self.loops, self.checked, self.figure, self.mid = tuple(loops), 0, 0, []

    def at(self, pc, checked, held):
        if any(a <= pc <= b for a, b in self.loops):
            self.mid.append((set(checked), set(held)))
            if len(self.mid) > SETTLE_LIMIT:
                self._flush()
            return
        self.mid = []                                   # settled: what still holds is in this reading
        self.checked += len(set(checked))
        self.figure += len(set(held))

    def _flush(self):
        for checked, held in self.mid:
            self.checked += len(checked)
            self.figure += len(held)
        self.mid = []

    def result(self):
        """-> (checked, figure) for report()."""
        self._flush()
        return self.checked, self.figure


def held_cells(before, after, original, writer=(), own_copy=()):
    """Cells a hook's span left in a figure colour, where the span also runs the game's own code. before / after: the
    build's attribute bytes at the span's ends; original: the original's at the same end; writer: {cell: PC of its last
    write in the span}; own_copy: ((first, last PC), ...) of the game's own colour copy, declared. A cell the span changed
    is held, unless that copy wrote it last and it is what the original leaves there. -> cell indexes."""
    writer = dict(writer)

    def copied(i):
        pc = writer.get(i)
        return pc is not None and after[i] == original[i] and any(a <= pc <= b for a, b in own_copy)
    return [i for i in range(len(after)) if after[i] != before[i] and not copied(i)]


def applies(rec):
    """True for a record the gate covers: order >= CUTOFF or none yet; an edition of an older game is exempt."""
    n = rec.get('name', '')
    if rec.get('edition') or EDITION.search(n):
        return False
    return (rec.get('order') or 0) >= CUTOFF or not rec.get('order')


def stored(rec):
    """-> the record's stored report (verified stamp), or None."""
    return (rec.get('verified') or {}).get('visible_colour')


def gate(rec, ck):
    """ck: runchecks.read() of the run (or None). -> (None, stored dict) when the verified stamp may be written, else
    (the one line saying why and what to add, None). A record the gate does not cover: (None, None)."""
    if not applies(rec):
        return None, None
    fix = ('call visiblecheck.report(checks, method, checked, figure, original) in the verify (docs/ENGINE_CONTRACT.md)')
    e = next((c for c in (ck or {}).get('checks', []) if c.get('check') == NAME), None)
    if e is None:
        return 'no verified stamp: the verify reports no "%s"; %s' % (NAME, fix), None
    cov = e.get('coverage') or {}
    status, why = verdict(cov.get('method'), cov.get('checked', 0), cov.get('figure', 0), cov.get('original', 0),
                          cov.get('original_zero_reason', ''))
    if status != 'pass' or e.get('status') != 'pass':
        return 'no verified stamp: "%s" is %s (%s); %s' % (NAME, status if status != 'pass' else e.get('status'), why or e.get('why'), fix), None
    return None, {k: cov[k] for k in ('method', 'checked', 'figure', 'original', 'original_zero_reason') if k in cov}


def stored_problem(rec):
    """doccheck/learncheck: a verified record the gate covers must carry passing stored counts. -> text or None."""
    if not rec.get('verified') or not applies(rec):
        return None
    s = stored(rec)
    if not s:
        return 'verified record has no visible_colour counts in its verified stamp (visiblecheck)'
    status, why = verdict(s.get('method'), s.get('checked', 0), s.get('figure', 0), s.get('original', 0),
                          s.get('original_zero_reason', ''))
    return None if status == 'pass' else 'stored visible_colour counts do not pass: %s' % why


def selfcheck():
    """-> failures (selftest --tools-ci; no game data)."""
    bad = []
    rec = {'name': 'g', 'order': CUTOFF}

    def run(*a, **k):
        c = []
        if a:
            report(c, *a, **k)
        return gate(rec, {'checks': c})

    for label, args, ok in (('valid', ('scan', 768, 0, 12), True), ('valid, reasoned 0', ('scan', 768, 0, 0, 'mono game'), True),
                            ('missing report', (), False), ('zero cells', ('scan', 0, 0, 12), False),
                            ('figure cells', ('scan', 768, 3, 12), False), ('original 0, no reason', ('scan', 768, 0, 0), False),
                            ('no method', ('', 768, 0, 12), False)):
        why, st = run(*args)
        if (why is None) != ok or (st is not None) != ok:
            bad.append('visiblecheck %s: %s' % (label, why))
    if gate({'name': 'g', 'order': CUTOFF - 1}, {'checks': []}) != (None, None):
        bad.append('visiblecheck: a record below the cut-off is gated')
    if gate({'name': 'g_ed01234567', 'order': CUTOFF + 5}, None) != (None, None):
        bad.append('visiblecheck: an edition is gated')
    if gate({'name': 'g'}, None)[0] is None:
        bad.append('visiblecheck: a record with no order is not gated')
    if stored_problem(dict(rec, verified={'visible_colour': {'method': 'm', 'checked': 1, 'figure': 0, 'original': 2}})):
        bad.append('visiblecheck: valid stored counts rejected')
    if not stored_problem(dict(rec, verified={'date': 'x'})) or stored_problem(dict(rec, order=1, verified={})):
        bad.append('visiblecheck: stored counts rule')
    # a frame that ends inside the game's draw loop is read again outside it; colours that stay, or a loop never left, count
    def settled(frames, loops=((0x9000, 0x90FF),)):
        c = Settled(loops)
        for pc, held in frames:
            c.at(pc, range(768), held)
        return c.result()[1]
    for name, frames, want in (('mid-draw cells put right', ((0x9010, {5, 6}), (0x8000, ())), 0),
                               ('mid-draw cells that stay', ((0x9010, {5}), (0x8000, {5})), 1),
                               ('held outside the loop', ((0x8000, {7}),), 1),
                               ('loop never left', ((0x9010, {5}),) * (SETTLE_LIMIT + 1), SETTLE_LIMIT + 1),
                               ('run ends mid-draw', ((0x8000, ()), (0x9010, {5})), 1)):
        if settled(frames) != want:
            bad.append('visiblecheck %s: %d cells, want %d' % (name, settled(frames), want))
    # the game's own colour copy in a hook's span is no figure colour; a hook's write, or another routine's, still is
    before, orig = [7] * 8, [7, 2, 2, 7, 7, 7, 7, 7]
    for name, after, writer, want in (('own copy', [7, 2, 2, 7, 7, 7, 7, 7], {1: 0xA000, 2: 0xA004}, []),
                                      ('a hook writes a figure colour', [7, 2, 2, 5, 7, 7, 7, 7], {1: 0xA000, 2: 0xA004, 3: 0x3900}, [3]),
                                      ('a hook writes the original\'s', [7, 2, 2, 7, 7, 7, 7, 7], {1: 0x3900, 2: 0xA004}, [1]),
                                      ('the copy writes another colour', [7, 5, 2, 7, 7, 7, 7, 7], {1: 0xA000, 2: 0xA004}, [1])):
        got = held_cells(before, after, orig, writer, ((0xA000, 0xA01F),))
        if got != want:
            bad.append('visiblecheck %s: %s, want %s' % (name, got, want))
    return bad
