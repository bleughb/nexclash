"""Figures without a sprite: a pass in which the game shows a figure and the build has no sprite (or no picture uploaded) for it. The
figure is then gone from the screen for that pass while every comparison of registers and memory still passes.

    seen = spritecheck.Passes()
    seen.add(frame, shown, have)         once a pass of the verify: the figures the ORIGINAL shows, those of them that have a sprite with
                                         their own picture; any names that can be compared (slot numbers, addresses of records)
    say(spritecheck.report(checks, seen))            once, at the end: one line, and an entry of the run's checks
A count above 0 fails, unless `declared` says why the player loses nothing by it."""
from . import runchecks

NAME = 'figures without a sprite'


class Passes:
    def __init__(self):
        self.passes, self.figures, self.without, self.lost, self.first = 0, 0, 0, 0, None

    def add(self, frame, shown, have):
        """One pass -> the figures without a sprite"""
        shown = set(shown)
        gone = shown - set(have)
        self.passes += 1
        self.figures += len(shown)
        if gone:
            self.without += 1
            self.lost += len(gone)
            self.first = self.first or (frame, sorted(gone, key=str)[0])
        return gone


def report(checks, seen, declared=''):
    """-> the line of the verify's output; checks: the run's list (runchecks)"""
    declared = str(declared or '').strip()
    text = 'a figure without its sprite: %d of %d passes' % (seen.without, seen.passes)
    if seen.without:
        text += ' (%d figures, first at frame %s: %s)' % ((seen.lost,) + seen.first) + (', declared: ' + declared if declared else '')
    if not seen.figures:
        status, why = 'not measured', 'no figure was shown in %d passes' % seen.passes
    else:
        status, why = ('fail', text) if seen.without and not declared else ('pass', declared if seen.without else '')
    runchecks.add(checks, NAME, status, why, True, dict(passes=seen.passes, figures=seen.figures, without=seen.without))
    return text + ('; NOT MEASURED: ' + why if status == 'not measured' else '')


def asks(rec, engine, source):
    """precheck: a new game (no check mark, not verified, sprites in its engine) whose engine never reports -> the line, or None"""
    from nexclash import alpha
    if alpha.released(rec) or 'spritecheck' in source or 'NO_SPRITES = True' in source:
        return None
    return 'nexclash/%s.py never calls spritecheck.report(): passes in which a shown figure has no sprite are not counted (docs/ENGINE_CONTRACT.md)' % engine


def selfcheck():
    """-> failures"""
    bad = []
    for what, passes, declared, status, word in (
            ('every figure has its sprite', [({1, 2}, {1, 2, 3}), ({1}, [1])], '', 'pass', ': 0 of 2 passes'),
            ('one figure without', [({1, 2}, {1, 2}), ({1, 2}, {2})], '', 'fail', ': 1 of 2 passes (1 figures, first at frame 1: 1)'),
            ('declared', [({1, 2}, {2})], 'hidden behind the panel', 'pass', 'hidden behind'), ('declared with spaces only', [({1}, ())], '  ', 'fail', '1 of 1'),
            ('no pass', [], '', 'not measured', 'NOT MEASURED'), ('no figure in any pass', [((), ())], '', 'not measured', 'NOT MEASURED')):
        seen, checks = Passes(), []
        for n, (shown, have) in enumerate(passes):
            seen.add(n, shown, have)
        text = report(checks, seen, declared)
        if checks[0]['status'] != status or word not in text or runchecks.complete(checks) != (status == 'pass'):
            bad.append('spritecheck, %s: %s, %s' % (what, checks[0]['status'], text))
    if not asks({'name': 'g'}, 'g', 'def verify():') or any(asks(r, 'g', s) for r, s in (
            ({'mark': 'beta'}, ''), ({'verified': {'date': 'x'}}, ''), ({}, 'from . import spritecheck'), ({}, 'NO_SPRITES = True'))):
        bad.append('spritecheck: which games the precheck asks')
    return bad
