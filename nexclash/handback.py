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


def run(a, run_command):
    full = not getattr(a, 'knowledge_only', False)
    rec, nxc = full and has_record(a.name), full and has_nxc(a.report)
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
