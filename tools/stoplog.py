#!/usr/bin/env python3
"""Where a conversion was held up, kept by the stage tool itself: nobody has to remember it.

tools/runner.py writes one journal line per command. This module turns the lines that stopped the work (a check that failed or was
not counted, a precheck that failed, a crash in the toolkit) into short names with a count and keeps them as `stops` in
docs/kb/cost/GAME.json: the text before the game's own addresses, frames and file names, so that the same stop has the same name
in every game. The Friction line `retries` then has to say what they were (tools/learncheck.py), and
`python tools/knowledge.py repairs` counts them over all games: what stops many games is the toolkit's to repair.

  python tools/stoplog.py RUNFOLDER     print the stops of one run
  python tools/stoplog.py --game GAME   the same from the commands run without the runner, with a `retries` line to start from

Work without the runner: tools/asm2profile.py, `selftest.py --game` and `nexclash.py auto` write one line per command themselves (logged():
command, seconds, result, first fault line) into nexclash/commands.jsonl inside this clone's Git folder, which no commit can hold. Under the
runner, and for a command another one started, nothing is written there. tools/stage_close.py takes the counts into the cost file. Folders and
the names of the user and the computer are taken out before a line is written.
"""
import contextlib
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELD = ('FAIL', 'NOT COUNTED', 'TOOLKIT FAULT', 'KILLED', 'PRECHECK FAIL', 'DRY FAIL')
WRITING = ('the survey is done', 'the notes need', 'missing: ')      # a page to write, not something that went wrong
LONGEST = 70


QUIET = 'NEXCLASH_COMMAND_LOG'          # 'off': a command above this one keeps the log
MOST = 2000                             # lines kept
FAULT = re.compile(r'^\s*(FAIL\b|REFUSED|INCOMPLETE\b|.*\b(error|warning): )', re.I)
FOLDERS = re.compile(r'\b[A-Za-z]:(?:\\{1,2}[^\\/:*?"\'<>|\n]*)*\\{1,2}|(?:\b[A-Za-z]:|(?<![\w.>/\\-]))/(?:[^\s\\/:*?"\'<>|]*/)+')


def command_file(root=ROOT):
    """nexclash/commands.jsonl in the clone's Git folder (a worktree has its own), None without Git"""
    p = os.path.join(root, '.git')
    if os.path.isfile(p):
        with open(p, encoding='utf-8') as f:
            p = os.path.join(root, f.read().partition('gitdir:')[2].strip())
    return os.path.join(p, 'nexclash', 'commands.jsonl') if os.path.isdir(p) else None


def branch_game(root=ROOT):
    """The game of a branch add-<game>, add-<game>-<version> or add-<game>-<what> (the longest name that has a record), else ''"""
    f = command_file(root)
    try:
        with open(os.path.join(os.path.dirname(os.path.dirname(f)), 'HEAD'), encoding='utf-8') as h:
            m = re.search(r'refs/heads/add-([a-z0-9_-]+?)(-\d+\.\d+)?$', h.read().strip())
    except (OSError, TypeError):
        return ''
    parts = m.group(1).split('-') if m else []
    names = ['_'.join(parts[:n]) for n in range(len(parts), 0, -1)]
    return next((n for n in names if os.path.exists(os.path.join(root, 'docs', 'records', n + '.json'))), (names or [''])[0])


def clean(text, own=None):
    """A line without folders (a file's own name stays) and without the names of the user and the computer"""
    if own is None:
        import getpass
        import platform
        own = [os.path.basename(os.path.expanduser('~')), platform.node()]
        with contextlib.suppress(Exception):
            own.append(getpass.getuser())
    s = FOLDERS.sub('', ' '.join(str(text).split()))
    for n in own:
        if n and len(n) > 2:
            s = re.sub(r'(?<![A-Za-z0-9])%s(?![A-Za-z0-9])' % re.escape(n), '<name>', s, flags=re.I)
    return s[:300]


class _Listen:
    """Standard output as it was, with the first fault line kept"""
    def __init__(self, to):
        self.to, self.first, self.rest = to, '', ''

    def write(self, s):
        if not self.first:
            *whole, self.rest = (self.rest + s).split('\n')
            self.first = next((x for x in whole if FAULT.match(x)), '')
        return self.to.write(s)

    def __getattr__(self, k):
        return getattr(self.to, k)


def _keep(root, row):
    path = command_file(root)
    if not path:
        return
    with contextlib.suppress(OSError):                      # the log never stops a command
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'a', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(row, sort_keys=True) + '\n')
        if os.path.getsize(path) > MOST * 400:
            with open(path, encoding='utf-8') as f:
                rows = f.readlines()[-MOST:]
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.writelines(rows)


def logged(command, game, run, root=ROOT):
    """run() -> its answer, exit or exception, unchanged; one line on it in the log. Exit 2 (a wrong option, something missing) is no fault."""
    if os.environ.get(QUIET) == 'off' or not game:
        return run()
    os.environ[QUIET] = 'off'                               # the commands this one starts
    t0, ear, code, line = time.time(), _Listen(sys.stdout), 0, ''
    sys.stdout = ear
    try:
        code = run()
        return code
    except SystemExit as e:
        code, line = (e.code, '') if isinstance(e.code, int) or e.code is None else (1, str(e.code))
        raise
    except KeyboardInterrupt:
        code, line = 2, 'stopped by hand'
        raise
    except BaseException as e:
        code = 1
        m = re.search(r'\b(error|warning): *(.+)', str(e))
        line = '%s: %s' % m.groups() if m else '%s: %s' % (type(e).__name__, e)
        raise
    finally:
        if sys.stdout is ear:
            sys.stdout = ear.to
        os.environ.pop(QUIET, None)
        result = 'FAIL' if code not in (0, None, 2) else 'ok' if not code else 'NOT RUN'
        _keep(root, dict(time=time.strftime('%Y-%m-%d %H:%M', time.gmtime(t0)), command=command, game=game, seconds=round(time.time() - t0),
                         result=result, stage='tools', line=clean(command + (' ' + line if line else ': ' + ear.first)) if result != 'ok' else ''))


def command_stops(game, root=ROOT):
    path = command_file(root)
    return stops([r for r in read(os.path.dirname(path), os.path.basename(path)) if r.get('game') == game], game) if path else []


def with_commands(cost, game, root=ROOT):
    """A game's cost file (a dict or None) with the stops of the commands run without the runner; the same object when there are none"""
    more = command_stops(game, root)
    return dict(cost or {'game': game, 'stages': []}, stops=merged((cost or {}).get('stops', []), more)) if more else cost


def name(line, game=''):
    """The stop's short name: its first clause (the second too when the first is one or two words), without what is this game's."""
    s = ' '.join((line or '').split())
    if game:
        s = re.sub(r'\b%s\w*' % re.escape(game), 'GAME', s)
    s = re.sub(r'\([^()]*\)', '', s)
    parts = [x.strip() for x in re.split(r'[:;]\s', s) if x.strip()]
    if not parts:
        return 'no line'
    s = parts[0] if len(parts[0].split()) > 2 or len(parts) == 1 else ': '.join(parts[:2])
    s = re.sub(r'0x[0-9A-Fa-f]+|\b\d[\d.]*\b', 'N', s)
    return ' '.join(s.split())[:LONGEST].rstrip(' ,.:`')


def stops(rows, game=''):
    """Journal lines -> [{"stage", "stop", "n"}], the most frequent first."""
    got = {}
    for r in rows:
        line = r.get('line') or ''
        if r.get('result') in HELD and not line.startswith(WRITING):
            k = (str(r.get('stage')), name(line, game))
            got[k] = got.get(k, 0) + 1
    return [dict(stage=s, stop=t, n=n) for (s, t), n in sorted(got.items(), key=lambda kv: (-kv[1], kv[0]))]


def read(folder, file='journal.jsonl'):
    out = []
    try:
        with open(os.path.join(folder, file), encoding='utf-8', errors='replace') as f:
            for line in f:
                try:
                    v = json.loads(line)
                except ValueError:
                    continue
                if isinstance(v, dict):
                    out.append(v)
    except OSError:
        pass
    return out


def merged(old, new):
    """One game may be worked on in more than one run folder: a stop named before stays, with the larger count."""
    got = {(x['stage'], x['stop']): x['n'] for x in old}
    for x in new:
        k = (x['stage'], x['stop'])
        got[k] = max(got.get(k, 0), x['n'])
    return [dict(stage=s, stop=t, n=n) for (s, t), n in sorted(got.items(), key=lambda kv: (-kv[1], kv[0]))]


def write(folder, game, root=ROOT):
    """Bring docs/kb/cost/GAME.json up to the run's journal. Only for a game with notes. -> the stops."""
    path = os.path.join(root, 'docs', 'kb', 'cost', '%s.json' % game)
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {'game': game, 'stages': []}
    old = data.get('stops', [])
    now = merged(old, stops(read(folder), game))
    if now != old and os.path.isfile(os.path.join(root, 'games', '%s.md' % game)):
        data['stops'] = now
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + '\n')
    return now


def words(found, most=4):
    return '; '.join('%s %s (%d)' % (x['stage'], x['stop'], x['n']) for x in found[:most]) + (
        '; %d more' % (len(found) - most) if len(found) > most else '')


def selfcheck():
    import tempfile
    bad = []

    def want(ok, what):
        if not ok:
            bad.append(what)
    a = name('look: look fault, item c: frame 2656 (build frame 2659): 1 see-through pixels', 'g')
    want(a == name('look: look fault, item c: frame 11 (build frame 9): 4 see-through pixels', 'g') == 'look: look fault, item c', 'look: ' + a)
    a = name('a hook displaces an entry point (move the hook; lesson x): zz_sprites.nex: 0xA02F is inside', 'zz')
    want(a == 'a hook displaces an entry point', 'hook: ' + a)
    a = name('verify: selftest --verify --quick 2000: SELFTEST FAILED: 2 problem(s)', 'zz')
    want(a == 'verify: selftest --verify --quick N', 'verify: ' + a)
    want(name('zz_sprites.nex 0x1234 never ran in 600 frames', 'zz') == name('qq_plain.nex 0x99 never ran in 7 frames', 'qq'), 'two games, two names')
    want(name('') == 'no line', 'an empty line')
    rows = [dict(stage='B1', result='PRECHECK FAIL', line='pace: 0.91'), dict(stage='B1', result='PRECHECK FAIL', line='pace: 0.93'),
            dict(stage='B1', result='PRECHECK PASS', line='pass'), dict(stage='A0', result='FAIL', line='the survey is done; what is left'),
            dict(stage='B2', result='RUNNING', line=None), dict(stage='B2', result='NOT COUNTED', line='no precheck has run for this game')]
    got = stops(rows, 'zz')
    want(got == [dict(stage='B1', stop='pace: N', n=2), dict(stage='B2', stop='no precheck has run for this game', n=1)], 'stops: %r' % got)
    with tempfile.TemporaryDirectory(prefix='nexclash_stops_') as d:
        with open(os.path.join(d, 'journal.jsonl'), 'w', encoding='utf-8') as f:
            f.write('not json\n' + ''.join(json.dumps(r) + '\n' for r in rows))
        path = os.path.join(d, 'docs', 'kb', 'cost', 'g.json')
        write(d, 'g', d)
        want(not os.path.exists(path), 'a game without notes got a file')
        os.makedirs(os.path.join(d, 'games'))
        open(os.path.join(d, 'games', 'g.md'), 'w').close()
        os.makedirs(os.path.dirname(path))
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({'game': 'g', 'stages': [{'stage': '1'}], 'stops': [dict(stage='B1', stop='pace: N', n=5)]}, f)
        write(d, 'g', d)
        with open(path, encoding='utf-8') as f:
            v = json.load(f)
        want(v['stages'] == [{'stage': '1'}] and [x['n'] for x in v['stops']] == [5, 1], 'the file: %r' % v)
    return bad + _commands_selfcheck()


def _commands_selfcheck():
    import io
    import tempfile
    from unittest import mock
    bad = []

    def want(ok, what):
        if not ok:
            bad.append('the command log: ' + what)

    def fails():
        print('OK all\nFAIL zz verification: D:\\some where\\deep\\x.nex and /srv/a/b/y.z80\nFAIL second')
        return 1

    def assembles():
        raise RuntimeError('sjasmplus C:/a b/zz_hooks.asm:\nzz_hooks.asm(12): error: Label not found: foo')

    def nested():
        logged('inner', 'zz', fails, d)
        return 0
    with tempfile.TemporaryDirectory(prefix='nexclash_stops_') as d, mock.patch.dict(os.environ):
        os.environ.pop(QUIET, None)
        want(logged('selftest', 'zz', lambda: 7, d) == 7 and command_file(d) is None and command_stops('zz', d) == [], 'without Git')
        os.makedirs(os.path.join(d, '.git'))
        os.makedirs(os.path.join(d, 'docs', 'records'))
        for n in ('two_words', 'two'):
            open(os.path.join(d, 'docs', 'records', n + '.json'), 'w').close()
        for ref, g in (('add-way-of-x-1.2', 'way_of_x'), ('add-two-words-painted', 'two_words'), ('add-two_words-1.2', 'two_words'), ('add-zz', 'zz'), ('main', ''), ('toolkit-a', '')):
            with open(os.path.join(d, '.git', 'HEAD'), 'w') as f:
                f.write('ref: refs/heads/%s\n' % ref)
            want(branch_game(d) == g, 'the game of branch %s: %r' % (ref, branch_game(d)))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            codes = [logged('selftest', 'zz', fails, d), logged('selftest', 'zz', nested, d), logged('selftest', 'zz', lambda: 2, d), logged('x', '', fails, d)]
            for fn in (assembles, assembles):
                try:
                    logged('asm2profile', 'zz', fn, d)
                    bad.append('the command log: an exception was swallowed')
                except RuntimeError:
                    pass
            with mock.patch.dict(os.environ, {QUIET: 'off'}):
                logged('selftest', 'zz', fails, d)
        rows = read(os.path.join(d, '.git', 'nexclash'), 'commands.jsonl')
        want(codes == [1, 0, 2, 1] and out.getvalue().count('FAIL second') == 4, 'answers and output pass through: %s' % codes)
        want([r['result'] for r in rows] == ['FAIL', 'ok', 'NOT RUN', 'FAIL', 'FAIL'], 'results: %s' % rows)
        want(rows and rows[0]['line'] == 'selftest: FAIL zz verification: x.nex and y.z80', 'the first fault line: %s' % rows[:1])
        got = command_stops('zz', d)
        want([x['n'] for x in got] == [2, 1] and 'Label not found' in got[0]['stop'] and got[0]['stop'].startswith('asm2profile error') and not command_stops('yy', d), 'stops: %s' % got)
        c = with_commands({'stages': [1], 'stops': [dict(stage='B1', stop='pace: N', n=5)]}, 'zz', d)
        want(c['stages'] == [1] and [x['n'] for x in c['stops']] == [5, 2, 1] and with_commands(None, 'yy', d) is None, 'the cost file: %s' % c)
    s = clean('see D:\\Homes\\some.body\\w\\a.nex by Some.Body on BIGBOX, 1/2 and nexclash/x.py', ['some.body', 'bigbox'])
    want(s == 'see a.nex by <name> on <name>, 1/2 and nexclash/x.py', 'names: ' + s)
    return bad


if __name__ == '__main__':
    if sys.argv[1:] == ['--selfcheck']:
        wrong = selfcheck()
        print('\n'.join(wrong) or 'stoplog self-check: PASS')
        sys.exit(1 if wrong else 0)
    if sys.argv[1:2] == ['--game'] and len(sys.argv) == 3:
        found = command_stops(sys.argv[2])
        for x in found:
            print('%3d  %s' % (x['n'], x['stop']))
        print('- retries: [local: at <tool or step>; cost %d runs; <what went wrong>] %s   (the toolkit\'s own fault: [repair: <what to fix>])' % (
            sum(x['n'] for x in found), words(found)) if found else 'no failed command of %s in this clone\'s log' % sys.argv[2])
        sys.exit(0)
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    lines = read(sys.argv[1])
    for x in stops(lines, next((r['game'] for r in lines if r.get('game')), '')):
        print('%3d  %-3s %s' % (x['n'], x['stage'], x['stop']))
