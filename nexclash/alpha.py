"""The alpha grade (owner, 2026-12-31): "It starts, it plays, and the main figures have their own colours. Nobody has checked it
properly." docs/BULK.md "Check marks".

One place for the words a player reads and for the one question every check asks of an alpha: what is this record let off, and why?
Only tools/alphacheck.py gives the mark; a B2 pass raises it to beta, and nothing here applies any longer. Imports nothing of the
toolkit at the top: build code and checks both read it.
"""
MARK = 'alpha'
BY = 'alpha check'                              # who gives the mark (mark.by)
PREFIX = '[ALPHA] '                             # before the title a loader shows; never in a file or folder name
WARNING = 'EXPERIMENTAL - LIKELY BUGGY. Not fully checked. Please report faults.'
HELP = 'EXPERIMENTAL - LIKELY BUGGY', 'Partly checked: report faults'        # the menu's main line: two rows of 32, broken between words
IDLE_DAYS = 183                                 # six months: the lists then say LOOKING
LOOKING = ', looking for someone'
EVIDENCE = ('emulator', 'frames', 'compared', 'build', 'sources')           # what an alpha mark must say of itself

# What an alpha has not been asked: {id: words}. All of it stands open for the beta; none of it stops an alpha.
OPEN = {
    'design': 'the independent design check and the player\'s colour sheet',
    'findings': 'the design\'s findings, each with its answer',
    'look': 'the look: the checklist, the pictures judged beside the original',
    'paint': 'outlines and painting (docs/ENGINE_CONTRACT.md "REQUIRED, painting")',
    'figures': 'the figures compared dot for dot with the original\'s (nexclash/lookcheck.py own)',
    'pace': 'the minimum speed (0.96)',
    'feasibility': 'the record\'s `feasibility` evidence',
    'b1': 'B1: open calls, hook differential, register, window and beam checks',
    'b2': 'B2: the 20,000-frame comparison, three negative controls, the divergence check, the approved defaults',
    'intake': 'A0 and stage close: suitability notes, the knowledge entry, lessons',
}


def shown(rec):
    """Is alpha the mark this record shows?"""
    m = (rec or {}).get('mark')
    return isinstance(m, dict) and m.get('mark') == MARK


def released(rec):
    """Has this record passed the checks a new game is asked? An alpha has not: at its beta it is asked them all, as a new one."""
    return bool(rec.get('verified') or rec.get('mark') and not shown(rec))


def let_off(rec):
    """What this record is let off: {id: words}, {} for every record that is no alpha. The one rule all checks ask."""
    return {} if released(rec) or not shown(rec) else dict(OPEN)


def open_line(rec):
    """The one line a check prints for an alpha."""
    return '%s: ALPHA, open for beta: %s' % (rec.get('name'), '; '.join(let_off(rec).values()))


def idle(rec, today=None):
    """No work for six months, from the date of the newest version that says one?"""
    import datetime
    m = rec.get('mark') or {}
    dates = [str(h.get(k)) for h in [m] + (m.get('history') or []) for k in ('date', 'earned') if h.get(k)]
    if not shown(rec) or not dates:
        return False
    today = today or datetime.date.today()
    return (today - datetime.date.fromisoformat(max(dates))).days > IDLE_DAYS


# ------------------------------------------------------------------------------------------- the player's words

def title(text, rec):
    """The title a loader shows: `[ALPHA] Title` for an alpha, else as given."""
    return PREFIX + text if text and shown(rec) and not text.startswith(PREFIX) else text


def split(notes):
    """INF1 notes -> (the warning or '', the rest)."""
    return (WARNING, notes[len(WARNING):].lstrip()) if notes.startswith(WARNING) else ('', notes)


def mark_patch(f, game, rec):
    """The .nxc f of an alpha with its warning: first in INF1 notes (the details page, the .nfo) and as the main line's help (HLP1, the
    menu). Any other record's patch: f itself. -> (patch, [lines for the report]); ValueError when a loader would not show the title."""
    from nexclash import nxc
    if not shown(rec):
        return f, []
    if any(not (t.get('title') or b'').decode('ascii', 'replace').startswith(PREFIX.strip()) for t in nxc.targets(f)[:1]):
        raise ValueError('an alpha\'s title starts with %s: take the title from nxcout.title()' % PREFIX.strip())
    rest = split(nxc.text_fields(f, b'INF1').get('notes', ''))[1]
    g = nxc.set_field(f, game, 'notes', ' '.join(x for x in (WARNING, rest) if x))
    said = ['            ALPHA: the title and the first words of the notes say so']
    if nxc.has_main_line(g):
        g = nxc.set_help(g, game, {'fix': HELP[0].ljust(nxc.MENU_ROW) + HELP[1]})
        said[0] += ', and the menu\'s help'
    if nxc.apply(g, game=game) != nxc.apply(f, game=game):
        raise ValueError('the alpha\'s warning changed what the patch gives')
    return g, said


def selfcheck():
    """-> failures; no game data."""
    import datetime
    bad = []
    rec = lambda mark, **k: dict({'name': 'g', 'mark': {'mark': mark, 'version': '1.0', 'date': '2026-01-01', 'history': [
        {'version': '1.0', 'date': None, 'earned': '2026-01-01', 'mark': mark}]}} if mark else {'name': 'g'}, **k)
    for what, r, off in (('an alpha', rec(MARK), True), ('no mark', rec(None), False), ('a beta', rec('beta'), False), ('a gold', rec('gold'), False),
                         ('an alpha with a verified stamp', rec(MARK, verified={'date': 'x'}), False)):
        if bool(let_off(r)) != off:
            bad.append('alpha: %s: let off %s' % (what, sorted(let_off(r))))
    if [released(r) for r in (rec(MARK), rec(None), rec('beta'), {'mark': 'beta'}, {'verified': {'date': 'x'}})] != [False, False, True, True, True]:
        bad.append('alpha: released')
    day = datetime.date.fromisoformat
    if idle(rec(MARK), day('2026-07-01')) or not idle(rec(MARK), day('2026-07-05')) or idle(rec('beta'), day('2027-07-05')):
        bad.append('alpha: six months without work')
    if title('T', rec(MARK)) != '[ALPHA] T' or title('[ALPHA] T', rec(MARK)) != '[ALPHA] T' or title('T', rec('beta')) != 'T' or title(None, rec(MARK)):
        bad.append('alpha: the title')
    from nexclash import newfeat, nxc
    if nxc.wrap_help(' '.join(HELP)) != HELP[0].ljust(32) + HELP[1]:
        bad.append('alpha: the help does not break between its two rows: %r' % nxc.wrap_help(' '.join(HELP)))
    try:
        game, f = newfeat._made_up()
        g, _ = mark_patch(f, game, rec('beta'))
        if g != f or mark_patch(f, game, {})[0] != f:
            bad.append('alpha: the patch of another record changed')
        try:
            mark_patch(f, game, rec(MARK))
            bad.append('alpha: a title without its prefix was taken')
        except ValueError:
            pass
        f = newfeat._made_up(PREFIX + 'T')[1]
        f = nxc.set_field(f, game, 'notes', 'Old notes.')
        g, _ = mark_patch(newfeat.tell(f, game, ['Saves to the card']), game, rec(MARK))
        said = nxc.text_fields(g, b'INF1')['notes']
        if said != WARNING + ' New features: Saves to the card. Old notes.' or nxc.help_texts(g).get('fix') != HELP[0].ljust(32) + HELP[1]:
            bad.append('alpha: %r, %r' % (said, nxc.help_texts(g)))
        if mark_patch(g, game, rec(MARK))[0] != g or newfeat.tell(g, game, ['Saves to the card']) != g or newfeat.missing(g, ['Saves to the card']):
            bad.append('alpha: marking or telling twice is not once')
    except Exception as e:                      # noqa: BLE001
        bad.append('alpha: the made-up patch: %s: %s' % (type(e).__name__, e))
    return bad


if __name__ == '__main__':
    import sys
    got = selfcheck()
    print('\n'.join('FAIL ' + x for x in got) or 'alpha selfcheck: PASS')
    sys.exit(1 if got else 0)
