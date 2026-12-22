"""What a record's board results (mark.board, written by tools/marks.py) say of its present build. Apart from records.py because
the .nxc writer needs it too, and build code never imports a development-only module."""


def outputs_of(outputs):
    """{role: .nex MD5} of the outputs a player gets, the default build first. Left out: a diagnostic build, and the plain
    conversion beside a sprite build (docs/ENGINE_CONTRACT.md "Outputs")."""
    got = {k: x['md5'] for k, x in (outputs or {}).items() if isinstance(x, dict) and x.get('md5') and 'diag' not in k}
    if 'sprites' in got:
        got = dict([('sprites', got['sprites'])] + [(k, v) for k, v in got.items() if k not in ('sprites', 'plain', 'plain_loading')])
    return got


def board_latest(rec):
    """{(output, board name in lower case): entry} the latest board result (mark.board) of each output of the record's build on
    each board: a pass on one board says nothing of another, only a later one on the same board replaces a fail."""
    last = {}
    for b in sorted((rec.get('mark') or {}).get('board') or [], key=lambda b: str(b.get('date'))):       # stable: a day's own order
        for k, md5 in outputs_of(rec.get('outputs')).items():
            if b.get('build') == md5:
                last[k, ' '.join(str(b.get('board')).lower().split())] = b
    return last


def board_say(rec, result):
    """The latest board results that are `result`, in words ("KS3 2026-12-22, enhanced: N-Go 2026-12-23"); '' for none."""
    lead = next(iter(outputs_of(rec.get('outputs'))), None)
    return ', '.join('%s%s %s' % ('' if k == lead else k + ': ', b.get('board'), b.get('date'))
                     for (k, _), b in board_latest(rec).items() if b.get('result') == result)
