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
    if not rec.get('verified') or not applies(rec) or (rec.get('order') or 0) < CUTOFF:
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
    return bad
