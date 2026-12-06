"""Close a stage in one command (CLAUDE.md "End of every stage"): the Stage log line, then the checks.

    python tools/stage_close.py GAME --stage 2 --note "engine + quick verify" [--hours 1.5] [--calls 120]
                                [--rounds 1] [--survey DIR] [--usage TEXT | --no-usage] [--dry-run]

Writes ONE line under "## Stage log" in games/GAME.md (date, stage, note, wall time, tool calls, user rounds,
token usage), then runs, and prints one result line for each: `python -m nexclash.kb add DIR --game GAME` (with --survey),
`python -m nexclash.records views`, `python tools/doccheck.py`. Exit 1 when any of them fails; the full output
of a failing step is printed, a passing one only its last line. It writes nothing else: facts, decisions,
lessons and the Next session block stay the session's to write, before this command.

Usage (the cost per game is how NexClash measures whether it gets cheaper as games are added): read from this
session's Claude Code transcript (~/.claude/projects/<folder>/<session>.jsonl and its subagents), counted from the
previous stage close of the same session (its "until" time in any games/*.md), tokens by model, plus cost units =
input + 0.1 x cache read + 1.25 x cache write + 5 x output (in units of that model's input price). Other tools:
--usage "what your tool reports". Nothing found: the line says so; the stage still closes.
"""
import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def log_line(a, today=None):
    parts = [p for p in ('about %g h' % a.hours if a.hours is not None else '',
                         'about %d tool calls' % a.calls if a.calls is not None else '',
                         '%d user round%s' % (a.rounds, '' if a.rounds == 1 else 's') if a.rounds is not None else '',
                         getattr(a, 'usage', None) or '') if p]
    return '- %s stage %s (%s)%s.' % (today or datetime.date.today().isoformat(), a.stage, a.note.strip().rstrip('.'),
                                      ': ' + ', '.join(parts) if parts else '')


def project_dirs(folders):
    """Claude Code's transcript folders for these working folders (every character not a letter or digit -> '-')."""
    base = os.path.join(os.environ.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude'), 'projects')
    return [os.path.join(base, re.sub(r'[^A-Za-z0-9]', '-', os.path.abspath(f))) for f in folders]


def session_file(folders, now=None, fresh=900):
    """The live session transcript: the newest .jsonl in those folders, written in the last `fresh` seconds."""
    cands = [f for d in project_dirs(folders) for f in glob.glob(os.path.join(d, '*.jsonl'))]
    cands = [f for f in cands if (now or datetime.datetime.now().timestamp()) - os.path.getmtime(f) < fresh]
    return max(cands, key=os.path.getmtime) if cands else None


def usage_of(lines, since=''):
    """{model: [in, cache read, cache write, out]} and the last timestamp, one count per message id, after `since`."""
    seen, last = {}, ''
    for l in lines:
        try:
            d = json.loads(l)
        except ValueError:
            continue
        m = d.get('message') if d.get('type') == 'assistant' else None
        ts = d.get('timestamp') or ''
        if not isinstance(m, dict) or not m.get('usage') or ts <= since or m.get('model') == '<synthetic>':
            continue
        u = m['usage']
        seen[m.get('id') or ts] = (m.get('model') or '?', [u.get('input_tokens') or 0, u.get('cache_read_input_tokens') or 0,
                                                          u.get('cache_creation_input_tokens') or 0, u.get('output_tokens') or 0])
        last = max(last, ts)
    tot = {}
    for model, v in seen.values():
        t = tot.setdefault(model, [0, 0, 0, 0])
        for i in range(4):
            t[i] += v[i]
    return tot, last


def usage_text(tot, sid, last):
    m = lambda n: '%.2fM' % (n / 1e6)
    parts = ['%s %s in + %s cache read + %s cache write + %s out = %s units' % (
        k, m(v[0]), m(v[1]), m(v[2]), m(v[3]), m(v[0] + 0.1 * v[1] + 1.25 * v[2] + 5 * v[3])) for k, v in sorted(tot.items())]
    return 'usage %s (session %s until %s)' % ('; '.join(parts), sid[:8], last[:19] + 'Z')


def session_usage(folders):
    """The usage text for this session since its previous stage close, or None when no transcript is found."""
    f = session_file(folders)
    if not f:
        return None
    sid = os.path.splitext(os.path.basename(f))[0]
    since = ''
    for g in glob.glob(os.path.join(ROOT, 'games', '*.md')):
        for t in re.findall(r'\(session %s until (\S+?)Z\)' % re.escape(sid[:8]), open(g, encoding='utf-8', errors='replace').read()):
            since = max(since, t)
    files = [f] + glob.glob(os.path.join(os.path.splitext(f)[0], 'subagents', '*.jsonl'))
    tot, last = {}, ''
    for x in files:
        t, l = usage_of(open(x, encoding='utf-8', errors='replace'), since)
        last = max(last, l)
        for k, v in t.items():
            tot[k] = [a + b for a, b in zip(tot.get(k, [0, 0, 0, 0]), v)]
    return usage_text(tot, sid, last) if tot else None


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
    rec = lambda ts, mid, model, i, cr, cw, o: json.dumps({'type': 'assistant', 'timestamp': ts, 'message': {
        'id': mid, 'model': model, 'usage': {'input_tokens': i, 'cache_read_input_tokens': cr,
                                             'cache_creation_input_tokens': cw, 'output_tokens': o}}})
    lines = [rec('2026-01-02T10:00:00.000Z', 'a', 'opus', 10, 1000000, 100000, 2000),
             rec('2026-01-02T10:00:01.000Z', 'a', 'opus', 10, 1000000, 100000, 2000),   # same message id: once
             rec('2026-01-02T11:00:00.000Z', 'b', 'opus', 0, 2000000, 0, 8000), '{"type": "user"}', 'not json']
    tot, last = usage_of(lines)
    if tot != {'opus': [10, 3000000, 100000, 10000]} or last != '2026-01-02T11:00:00.000Z':
        bad.append('usage_of %r %r' % (tot, last))
    if usage_of(lines, '2026-01-02T10:30:00Z')[0] != {'opus': [0, 2000000, 0, 8000]}:
        bad.append('usage_of since')
    want = 'usage opus 0.00M in + 3.00M cache read + 0.10M cache write + 0.01M out = 0.48M units (session abcdef12 until 2026-01-02T11:00:00Z)'
    if usage_text(tot, 'abcdef12-3456', last) != want:
        bad.append(usage_text(tot, 'abcdef12-3456', last))
    if not project_dirs(['C:/1NEXT/x.y'])[0].endswith('C--1NEXT-x-y') and os.name == 'nt':
        bad.append(project_dirs(['C:/1NEXT/x.y'])[0])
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
    ap.add_argument('--usage', help="token usage as another tool reports it (default: this Claude Code session's)")
    ap.add_argument('--no-usage', action='store_true', help='leave usage out')
    ap.add_argument('--dry-run', action='store_true', help='print the line, write and run nothing')
    a = ap.parse_args(argv)
    if not a.usage and not a.no_usage:
        a.usage = session_usage([os.getcwd(), ROOT, os.path.dirname(ROOT)]) or 'usage not found (no Claude Code transcript for this folder: --usage TEXT)'
    elif a.usage:
        a.usage = 'usage ' + a.usage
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
