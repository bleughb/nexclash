"""Close a stage in one command (CLAUDE.md "End of every stage"): the Stage log line, then the checks.

    python tools/stage_close.py GAME --stage 2 --note "engine + quick verify" [--hours 1.5] [--calls 120]
                                [--rounds 1] [--survey DIR] [--dry-run]

Writes ONE line under "## Stage log" in games/GAME.md (date, stage, note, wall time, tool calls, user rounds),
then runs, and prints one result line for each: `python -m nexclash.kb add DIR --game GAME` (with --survey),
`python -m nexclash.records views`, `python tools/doccheck.py`. Exit 1 when any of them fails; the full output
of a failing step is printed, a passing one only its last line. It writes nothing else: facts, decisions,
lessons and the Next session block stay the session's to write, before this command.
"""
import argparse
import datetime
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def log_line(a, today=None):
    parts = [p for p in ('about %g h' % a.hours if a.hours is not None else '',
                         'about %d tool calls' % a.calls if a.calls is not None else '',
                         '%d user round%s' % (a.rounds, '' if a.rounds == 1 else 's') if a.rounds is not None else '') if p]
    return '- %s stage %s (%s)%s.' % (today or datetime.date.today().isoformat(), a.stage, a.note.strip().rstrip('.'),
                                      ': ' + ', '.join(parts) if parts else '')


def add_line(text, line):
    """games/<game>.md text with line as the last bullet of "## Stage log" (the section is made when missing)."""
    nl = '\r\n' if '\r\n' in text else '\n'
    m = re.search(r'(?m)^## Stage log[^\n]*\n', text)
    if not m:
        return text.rstrip('\r\n') + nl + nl + '## Stage log' + nl + line + nl
    nxt = re.search(r'(?m)^## ', text[m.end():])
    end = m.end() + nxt.start() if nxt else len(text)
    body = text[m.end():end].rstrip('\r\n')
    return text[:m.end()] + (body + nl if body else '') + line + nl + (nl if nxt else '') + text[end:]


def selfcheck():
    a = argparse.Namespace(stage='2', note='engine.', hours=1.5, calls=120, rounds=1)
    line = log_line(a, '2026-01-02')
    bad = [] if line == '- 2026-01-02 stage 2 (engine): about 1.5 h, about 120 tool calls, 1 user round.' else [line]
    for src, want in (('# G\n\n## Stage log\n- a\n\n## Next session\nx\n', '# G\n\n## Stage log\n- a\nL\n\n## Next session\nx\n'),
                      ('# G\n', '# G\n\n## Stage log\nL\n'), ('## Stage log\n', '## Stage log\nL\n')):
        if add_line(src, 'L') != want:
            bad.append(repr(add_line(src, 'L')))
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('stage_close selfcheck: %s' % ('OK' if not bad else 'FAIL %s' % bad))
        return 1 if bad else 0
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('game')
    ap.add_argument('--stage', required=True)
    ap.add_argument('--note', required=True, help='what the session did, a few words')
    ap.add_argument('--hours', type=float)
    ap.add_argument('--calls', type=int)
    ap.add_argument('--rounds', type=int)
    ap.add_argument('--survey', help='the survey folder, for the research database')
    ap.add_argument('--dry-run', action='store_true', help='print the line, write and run nothing')
    a = ap.parse_args(argv)
    path = os.path.join(ROOT, 'games', a.game + '.md')
    if not os.path.isfile(path):
        print('no games/%s.md: write the game notes first' % a.game)
        return 1
    line = log_line(a)
    print(line)
    if a.dry_run:
        return 0
    text = open(path, encoding='utf-8', newline='').read()
    open(path, 'w', encoding='utf-8', newline='').write(add_line(text, line))
    steps = ([('kb add', [sys.executable, '-m', 'nexclash.kb', 'add', a.survey, '--game', a.game])] if a.survey else []) + [
        ('records views', [sys.executable, '-m', 'nexclash.records', 'views']),
        ('doccheck', [sys.executable, os.path.join('tools', 'doccheck.py')])]
    failed = []
    for name, cmd in steps:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout + r.stderr).strip()
        print('%-4s %s: %s' % ('OK' if r.returncode == 0 else 'FAIL', name, out if r.returncode else out.splitlines()[-1:] or ''))
        failed += [name] * (r.returncode != 0)
    print('stage close: %s' % ('PASS' if not failed else 'FAIL (%s)' % ', '.join(failed)))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
