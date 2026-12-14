"""`nexclash.py contribute`: what a finished hand-back holds, checked around the packing in userflow.cmd_contribute.

A game with a record is a finished conversion: its .nxc is always handed back, so a call without one is refused with the way
to make it. A game with no record and no .nxc gets one line saying the zip is analysis notes only. Exit codes are unchanged.
Kept out of nexclash.py (a table and a loop) and out of buildcore.py / userflow.py (a change there makes records due).
"""
import os
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def has_record(name, root=ROOT):
    rec = os.path.join(root, 'docs', 'records')
    return any(os.path.isfile(os.path.join(rec, n + '.json')) for n in {name, name.lower()})


def has_nxc(reports):
    """True when a --report names a .nxc that exists (userflow checks it again when it packs it)."""
    from nexclash import userflow
    for r in reports or []:
        try:
            if userflow.read_report_artifacts(r, Path(r).read_bytes()):
                return True
        except (OSError, ValueError, UnicodeDecodeError):
            return True        # unreadable here: let contribute give its own message
    return False


def refusal(name):
    return ('No archive written: %s has a record, and a finished hand-back always holds its .nxc patch, but none came with '
            'this call. Make it with `python nexclash.py patch %s` (it needs a C compiler or the zx0 tool: `python tools/depcheck.py '
            '--for build`), then pass `--report <folder>/%s_report.txt`. `NXC : not made` in that report means zx0 was missing.'
            % (name, name, name))


NOTE = ("Note: this zip is analysis notes only, not a finished conversion. A finished hand-back also holds the game's "
        "record under docs/records and the .nxc patch (see CONTRIBUTING.md).")


def run(a, run_command, root=ROOT):
    full = not getattr(a, 'knowledge_only', False)
    rec, nxc = full and has_record(a.name, root), full and has_nxc(a.report)
    if rec and not nxc:
        print(refusal(a.name))
        return 1
    note = full and not rec and not nxc
    try:
        rc = run_command(a)
    except SystemExit as e:               # contribute ends in sys.exit(code)
        if note and e.code in (0, None):
            print(NOTE)
        raise
    if note and not rc:
        print(NOTE)
    return rc


def selfcheck():
    """Temp folders and made-up bytes, no game files. -> failures."""
    import contextlib
    import io
    import tempfile
    from types import SimpleNamespace as NS
    bad = []
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        open(os.path.join(t, 'docs', 'records', 'zed.json'), 'w').write('{}')
        rep = os.path.join(t, 'zed_report.txt')                       # a report that names an existing .nxc
        open(rep, 'w').write('NXC       : zed.nxc  4 bytes\n')
        open(os.path.join(t, 'zed.nxc'), 'wb').write(b'NXC!')
        none = os.path.join(t, 'none_report.txt')                     # a report of a build that made none
        open(none, 'w').write('NXC       : not made (no zx0)\n')
        calls = []

        def make(rc, exit_=False):
            def f(a):
                calls.append(a.name)
                if exit_:
                    raise SystemExit(rc)
                return rc
            return f

        def go(name, report, cmd, ko=False):
            buf = io.StringIO()
            calls.clear()
            code = None
            with contextlib.redirect_stdout(buf):
                try:
                    code = run(NS(name=name, report=report, knowledge_only=ko), cmd, root=t)
                except SystemExit as e:
                    code = ('exit', e.code)
            return code, buf.getvalue(), bool(calls)
        for report in (None, [none]):                                 # record, no .nxc: refused, contribute never ran
            code, out, ran = go('zed', report, make(0))
            if code != 1 or ran or 'No archive written' not in out or 'C compiler' not in out:
                bad.append('handback: record without .nxc not refused (%r)' % (report,))
        code, out, ran = go('zed', [rep], make(0))                     # record + .nxc: passes through, silent
        if code != 0 or not ran or out:
            bad.append('handback: record with .nxc not passed through')
        code, out, ran = go('free', None, make(0))                     # no record, no .nxc: the note, rc unchanged
        if code != 0 or not ran or NOTE not in out:
            bad.append('handback: analysis-only note missing')
        code, out, ran = go('free', None, make(1))
        if code != 1 or NOTE in out:
            bad.append('handback: note printed for a failed run or rc changed')
        code, out, ran = go('free', None, make(0, True))               # contribute ends in sys.exit
        if code != ('exit', 0) or NOTE not in out:
            bad.append('handback: note missing after sys.exit(0)')
        code, out, ran = go('zed', None, make(0), ko=True)             # knowledge-only: untouched
        if code != 0 or not ran or out:
            bad.append('handback: knowledge-only changed')
    return bad


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--selfcheck']:
        problems = selfcheck()
        print('handback selfcheck: %s' % ('PASS' if not problems else 'FAIL'))
        for p_ in problems:
            print('  ' + p_)
        sys.exit(1 if problems else 0)
