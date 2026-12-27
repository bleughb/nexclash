#!/usr/bin/env python3
"""Where a conversion was held up, kept by the stage tool itself: nobody has to remember it.

tools/runner.py writes one journal line per command. This module turns the lines that stopped the work (a check that failed or was
not counted, a precheck that failed, a crash in the toolkit) into short names with a count and keeps them as `stops` in
docs/kb/cost/GAME.json: the text before the game's own addresses, frames and file names, so that the same stop has the same name
in every game. The Friction line `retries` then has to say what they were (tools/learncheck.py), and
`python tools/knowledge.py repairs` counts them over all games: what stops many games is the toolkit's to repair.

  python tools/stoplog.py RUNFOLDER     print the stops of one run
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HELD = ('FAIL', 'NOT COUNTED', 'TOOLKIT FAULT', 'KILLED', 'PRECHECK FAIL', 'DRY FAIL')
WRITING = ('the survey is done', 'the notes need', 'missing: ')      # a page to write, not something that went wrong
LONGEST = 70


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


def read(folder):
    out = []
    try:
        with open(os.path.join(folder, 'journal.jsonl'), encoding='utf-8', errors='replace') as f:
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
    return bad


if __name__ == '__main__':
    if sys.argv[1:] == ['--selfcheck']:
        wrong = selfcheck()
        print('\n'.join(wrong) or 'stoplog self-check: PASS')
        sys.exit(1 if wrong else 0)
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    lines = read(sys.argv[1])
    for x in stops(lines, next((r['game'] for r in lines if r.get('game')), '')):
        print('%3d  %-3s %s' % (x['n'], x['stage'], x['stop']))
