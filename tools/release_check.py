#!/usr/bin/env python3
"""The gate before a release (maintainers; docs/MAINTAIN.md "Release"): every game rebuilt to the bytes its record names, and the tool checks
that need game data, which CI does not run. No replays: a long replay is made when a fault is found in use, not for a release.

    python tools/release_check.py                       all of it; stopped, or run again after a repair: only what is not proven yet runs
        --reference DIR [--reference DIR ...]           the folders with the reference files, asked in this order for each game, whose files stand
                                                        together in one of them (default: $NEXCLASH_REFERENCE, else ../specnext/reference)
        --jobs N                                        games side by side (default 6); each start waits for free memory
        --games NAME [NAME ...]                         only these games, no tool checks: no proof for a release (exit 3 when they pass)
        --fresh                                         forget the earlier results
        --list                                          run nothing: what is left to do, and the lists below as they stand
    python tools/release_check.py --selfcheck           made-up records with planted faults; no game data

Exit 0: every game gives the same bytes, or stands on the list of known skips. Exit 1: a game with other bytes or an error, a game that could not
be rebuilt and is not in docs/release_skips.json with its reason, failed tool checks, or a task or warning of docs/fault_classes.json past its
day (nexclash/findings.py overdue(); only a release waits for a day, CI never does). Exit 3: not finished. Listed, never a stop: games whose
proof is older than their build (no replay is asked for), listed skips that are not needed any more.
Results and the log of each game: build/release_check/ (not in git). An earlier result counts while nothing the build reads has changed
(nexclash/records.py changed()). The Next's own ROM is taken from the reference folder when $NEXCLASH_NEXT_ROM is not set: it changes no byte
of a build, and the check of the ROM paths needs it.
Not a game dependency (docs/records): changing it re-verifies nothing.
"""
import argparse
import concurrent.futures
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [x for x in (ROOT, os.path.join(ROOT, 'tools')) if x not in sys.path]
SKIPS = 'docs/release_skips.json'
OUT = os.path.join(ROOT, 'build', 'release_check')
TOOLS = '--tools'                            # its name among the results: no record is called so
EACH, SPARE = 2.0, 6.0                       # GB a rebuild may take (of 1,031 the largest took 2.3, half of them 0.8), GB left alone
YOUNG = 40                                   # seconds in which a started job has not taken its memory yet
LONGEST = 3 * 3600                           # seconds: a job past it hangs


# ------------------------------------------------------------------------------------------------ one game
def one(name, folder):
    """In a process of its own: rebuild one game as `selftest.py --game NAME` does, its bytes compared with the record. -> the result"""
    import selftest
    from nexclash import records as R
    with tempfile.TemporaryDirectory(prefix='nexclash_release_', ignore_cleanup_errors=True) as work:
        _, _, bad, lines, why = selftest.run_one(R.load(name), 'rebuild', folder, work, False)
    print('\n'.join(lines))
    faults = [x for x in lines if x.startswith('FAIL')] or (['%d fault(s), see its log' % bad] if bad else [])
    return {'result': 'differs' if bad else 'skipped' if why else 'same', 'why': '; '.join(faults)[:600] if bad else why or ''}


def folders_for(rec, folders):
    """The reference folders that hold this game's own folder, in the order given; the first one when none does (it then says what is missing)"""
    paths = [(rec.get('inputs') or {}).get('snapshot', {}).get('path') or rec.get('reference') or rec['name']]
    have = [f for f in folders if os.path.isdir(os.path.join(f, paths[0].split('/')[0]))]
    return have or folders[:1]


def run_job(cmd, log, env):
    """-> (exit status or None for one that did not end, its output); the output goes to the log as it comes"""
    with open(log, 'w', encoding='utf-8') as f:
        p = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT, env=env)
        try:
            code = p.wait(LONGEST)
        except subprocess.TimeoutExpired:
            p.kill()
            code = None
    return code, open(log, encoding='utf-8', errors='replace').read()


def rebuild(rec, folders, env, run=run_job):
    """One game, from the first folder that holds its files (each is checked by its MD5) -> the result"""
    got = None
    for folder in folders_for(rec, folders):
        code, text = run([sys.executable, '-W', 'ignore', os.path.abspath(__file__), '--one', rec['name'], '--reference', folder],
                             os.path.join(OUT, rec['name'] + '.log'), dict(env, NEXCLASH_REFERENCE=folder))
        said = [x for x in text.splitlines() if x.startswith('@@')]
        last = (text.strip().splitlines() or ['no output'])[-1]
        got = json.loads(said[-1][2:]) if said else {'result': 'differs', 'why': 'did not end in %d min' % (LONGEST // 60) if code is None else 'crashed: ' + last[:300]}
        if got['result'] != 'skipped':
            break
    return got


def tool_checks(folders, env):
    code, text = run_job([sys.executable, '-W', 'ignore', 'selftest.py', '--tools'], os.path.join(OUT, 'tools.log'), dict(env, NEXCLASH_REFERENCE=folders[0]))
    faults = [x for x in text.splitlines() if x.startswith('FAIL')]
    return {'result': 'same' if code == 0 else 'differs', 'why': '' if code == 0 else '; '.join(faults)[:900] or (text.strip().splitlines() or ['no output'])[-1][:300]}


# ------------------------------------------------------------------------------------------------ room
def free_gb():
    """Memory a new job could take, in GB, or None when this system does not say"""
    if os.name == 'nt':
        import ctypes

        class Status(ctypes.Structure):
            _fields_ = [('size', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in ('ram', 'ram_free', 'page', 'page_free', 'v', 'v_free', 'x')]
        s = Status()
        s.size = ctypes.sizeof(s)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
            return None
        return min(s.ram_free, s.page_free) / 2 ** 30
    try:
        with open('/proc/meminfo', encoding='ascii') as f:
            return int(re.search(r'MemAvailable:\s+(\d+)', f.read()).group(1)) / 2 ** 20
    except (OSError, AttributeError):
        return None


class Room:
    """A job starts when the free memory holds it beside the ones that have just started; the first always does."""
    def __init__(self, free=free_gb, clock=time.time, sleep=time.sleep):
        self.free, self.clock, self.sleep, self.lock, self.count, self.running, self.starts = free, clock, sleep, threading.Lock(), threading.Lock(), 0, []

    def fits(self):
        gb, now = self.free(), self.clock()
        young = sum(1 for t in self.starts if now - t < YOUNG)
        return not self.running or (self.running < 2 if gb is None else gb >= SPARE + EACH * (1 + young))

    def __enter__(self):
        with self.lock:
            while not self.fits():
                self.sleep(5)
            with self.count:
                self.running += 1
                self.starts = self.starts[-20:] + [self.clock()]

    def __exit__(self, *_):
        with self.count:
            self.running -= 1


# ------------------------------------------------------------------------------------------------ results kept
def notes_of(rec):
    import hashlib
    try:
        with open(os.path.join(ROOT, 'games', rec.get('doc') or '-'), 'rb') as f:
            return hashlib.md5(f.read()).hexdigest()
    except OSError:
        return ''


def holds(kept, rec, now):
    """Does an earlier result still stand? Only a good one, and only while nothing the build or its checks read has changed."""
    from nexclash import records as R
    return bool(kept) and kept.get('result') == 'same' and kept.get('notes') == notes_of(rec) and not R.changed(kept.get('deps'), now, build=True)


def tree_id():
    """This very tree, uncommitted changes too: the tool checks read all of it"""
    import hashlib
    git = lambda *a: subprocess.run(['git', *a], cwd=ROOT, capture_output=True).stdout      # noqa: E731
    return hashlib.md5(git('rev-parse', 'HEAD^{tree}') + git('diff', 'HEAD')).hexdigest()


class State:
    """build/release_check/state.json: {record: its result}, written after each game, so that a stop loses only what was running"""
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        try:
            with open(path, encoding='utf-8') as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def put(self, name, row):
        with self.lock:
            self.data[name] = row
            with open(self.path + '.new', 'w', encoding='utf-8', newline='\n') as f:
                json.dump(self.data, f)
            os.replace(self.path + '.new', self.path)


# ------------------------------------------------------------------------------------------------ the verdict
def left_out(rec):
    """Why the record itself keeps this game out of every automatic run, or None"""
    from nexclash import records as R
    return 'excluded: %s' % rec['excluded'] if rec.get('excluded') else R.blocked_why(rec)


def older_proof(recs):
    """Games whose recordings, verify recipe or expected outputs changed after their verified stamp -> [name (the stamp's date)]"""
    from nexclash import records as R
    return ['%s (%s)' % (r['name'], r['verified'].get('date')) for r in recs
            if r.get('verified') and not left_out(r) and R.proof_changed(r, {'proof': R.proof_digest(r), 'recipe': R.recipe_digest(r)})]


def skips_problems(skips, names):
    """docs/release_skips.json: each a record that exists, with a reason and its day"""
    return ['%s: %s: %s' % (SKIPS, n, why) for n, s in skips.items() for why in (
        [] if n in names else ['no such record']) + ([] if len(str(s.get('why') or '').split()) > 2 and re.fullmatch(r'20\d\d-\d\d-\d\d', s.get('since') or '') else ['"why", a reason, and "since", a day'])]


def report(recs, results, skips, late=(), part=False):
    """results: {record name or TOOLS: {'result', 'why'}}; late: findings.overdue() -> (exit status, [lines])"""
    out, say = [], lambda head, rows: out.extend(['%s (%d):' % (head, len(rows))] + ['  ' + x for x in rows]) if rows else None      # noqa: E731
    names = lambda head, rows: out.extend(['%s (%d):' % (head, len(rows))] + textwrap.wrap(', '.join(rows), 140, initial_indent='  ', subsequent_indent='  ', break_on_hyphens=False)) if rows else None      # noqa: E731
    apart = {r['name']: left_out(r) for r in recs if left_out(r)}
    want = [r['name'] for r in recs if r['name'] not in apart]
    got = {k: [n for n in want if (results.get(n) or {}).get('result') == k] for k in ('same', 'differs', 'skipped')}
    todo, why = [n for n in want if not results.get(n)], lambda n: results[n].get('why') or ''      # noqa: E731
    new = [n for n in got['skipped'] if n not in skips]
    bad = skips_problems(skips, {r['name'] for r in recs}) if not part else []
    tools = results.get(TOOLS)
    say('left out by their own record', ['%s: %s' % (n, str(w)[:200]) for n, w in apart.items()])
    say('not rebuilt, known (%s)' % SKIPS, ['%s: %s [%s]' % (n, skips[n].get('why'), why(n)[:160]) for n in got['skipped'] if n in skips])
    names('on that list, and not needed there any more: take them off', [n for n in skips if n in got['same']])
    names('proof older than the build: made for other outputs, recordings or another verify recipe; no replay is asked for', older_proof(recs))
    names('NOT RUN YET', todo + ([] if tools or part else ['selftest.py --tools']))
    say('NOT REBUILT, and not on the list: get the files, or write the game with its reason into %s' % SKIPS, ['%s: %s' % (n, why(n)) for n in new])
    say('OTHER BYTES, OR AN ERROR: the whole log is build/release_check/NAME.log; repaired, the same command runs these games only', ['%s: %s' % (n, why(n)) for n in got['differs']])
    say('THE LIST OF KNOWN SKIPS IS WRONG', bad)
    say('PAST ITS DAY in docs/fault_classes.json: do it, or give it a new day with its reason', list(late))
    if tools and tools['result'] != 'same':
        say('TOOL CHECKS FAIL (selftest.py --tools)', [tools['why']])
    fail = bool(new or got['differs'] or bad or late or tools and tools['result'] != 'same')
    open_ = bool(todo or not tools)
    word = 'FAIL' if fail else 'PART ONLY, no proof for a release' if part else 'NOT FINISHED: the same command goes on' if open_ else 'PASS'
    out.append('release check: %s. %d of %d games give the same bytes, %d other bytes or an error, %d skipped as listed, %d skipped and not listed, %d left out, '
               '%d still to run; %d past its day; tool checks %s' % (word, len(got['same']), len(recs), len(got['differs']), len(got['skipped']) - len(new), len(new), len(apart), len(todo), len(late),
                                                    'not run' if not tools else 'passed' if tools['result'] == 'same' else 'FAILED'))
    return 1 if fail else 3 if part or open_ else 0, out


# ------------------------------------------------------------------------------------------------ commands
def check(a, folders, env):
    from nexclash import findings
    from nexclash import records as R
    recs = [r for r in R.all_records() if not a.games or r['name'] in a.games]
    missing = sorted(set(a.games or ()) - {r['name'] for r in recs})
    if missing:
        print('release check: no such record: ' + ', '.join(missing))
        return 2
    with open(os.path.join(ROOT, *SKIPS.split('/')), encoding='utf-8') as f:
        skips = json.load(f)['skips']
    os.makedirs(OUT, exist_ok=True)
    state = State(os.path.join(OUT, 'state.json'))
    if a.fresh:
        state.data = {}
    part, done, jobs = bool(a.games), {}, []
    for r in recs:
        if left_out(r):
            continue
        now, kept = R.state(r), state.data.get(r['name'])
        if not r.get('rebuild'):
            done[r['name']] = {'result': 'skipped', 'why': 'no automated rebuild recipe in its record'}
        elif holds(kept, r, now):
            done[r['name']] = kept
        else:
            jobs.append((r['name'], r, now))
    if not part:
        tree = tree_id()
        if (state.data.get(TOOLS) or {}).get('result') == 'same' and state.data[TOOLS].get('deps') == tree:
            done[TOOLS] = state.data[TOOLS]
        else:
            jobs.append((TOOLS, None, tree))
    cost = lambda n: (state.data.get(n) or {}).get('seconds') or 0      # noqa: E731
    jobs.sort(key=lambda j: (j[0] != TOOLS, -cost(j[0])))             # the longest first: none of them is left alone at the end
    print('release check: %d games, %d proven earlier and unchanged, %d to run, %d side by side at most' % (len(recs), len([n for n, x in done.items() if n != TOOLS and x['result'] == 'same']), len(jobs), a.jobs), flush=True)
    if not a.list and jobs:
        room, t0, n = Room(), time.time(), [0]

        def work(job):
            name, rec, now = job
            with room:
                t = time.time()
                row = tool_checks(folders, env) if rec is None else rebuild(rec, folders, env)
            row = dict(row, deps=now, notes=notes_of(rec) if rec else '', seconds=round(time.time() - t))
            state.put(name, row)
            done[name] = row
            n[0] += 1
            left = (time.time() - t0) / n[0] * (len(jobs) - n[0]) / 60
            print('[%d/%d] %-7s %s, %d s%s%s' % (n[0], len(jobs), {'same': 'OK', 'differs': 'FAIL', 'skipped': 'SKIPPED'}[row['result']], name if rec else 'tool checks (selftest.py --tools)',
                                                 row['seconds'], ': ' + row['why'][:200] if row['why'] else '', '; about %d min left' % left if n[0] > 9 and left > 1 else ''), flush=True)
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
            for f in [ex.submit(work, j) for j in jobs]:
                f.result()
    code, lines = report(recs, done, skips, () if part else findings.overdue(), part)
    print('\n'.join(lines))
    return code


def selfcheck():
    """-> failures. A planted fault each: other bytes, a missing file, a listed one, a dead entry, failed tool checks, a task past its day,
    a stop half way, a crash, memory."""
    bad, want = [], lambda ok, why: None if ok else bad.append(why)      # noqa: E731
    from nexclash import records as R
    rec = lambda n, **k: dict({'name': n, 'inputs': {'snapshot': {'name': n + '.z80', 'path': n + '/' + n + '.z80', 'md5': '0'}, 'recordings': []}, 'rebuild': {'args': []},      # noqa: E731
                               'modules': [], 'outputs': {}}, **k)
    recs = [rec('good'), rec('wrong'), rec('gone'), rec('known'), rec('apart', excluded='never rebuilt unasked'), rec('held', blocked={'reason': 'files missing', 'since': '2026-12-01'})]
    row = lambda k, why='': {'result': k, 'why': why}      # noqa: E731
    fine = {'good': row('same'), 'wrong': row('same'), 'gone': row('same'), 'known': row('skipped', 'missing known/known.z80'), TOOLS: row('same')}
    skips = {'known': {'why': 'its tape is not in the folder', 'since': '2027-01-01'}}
    late = ['LATE (fatal 1, games 2): task of 2026-12-31, somebody: do it']
    for what, results, sk, days, code, says in (
            ('all in order', fine, skips, (), 0, ('PASS', 'its tape is not in the folder', 'apart: excluded', 'held: blocked since', '0 past its day')),
            ('a task past its day', fine, skips, late, 1, ('FAIL', 'LATE (fatal 1', 'a new day with its reason', '1 past its day')),
            ('a wrong MD5', dict(fine, wrong=row('differs', 'FAIL wrong rebuild x.nex (got 1)')), skips, (), 1, ('FAIL', 'wrong: FAIL wrong rebuild')),
            ('a missing file', dict(fine, gone=row('skipped', 'missing gone/gone.z80')), skips, (), 1, ('FAIL', 'gone: missing gone/gone.z80')),
            ('a listed game that runs again', dict(fine, known=row('same')), skips, (), 0, ('not needed there any more', 'PASS')),
            ('a list with a game that is gone', fine, dict(skips, nobody=skips['known']), (), 1, ('nobody: no such record',)),
            ('a list without a reason', fine, {'known': {'why': '', 'since': '2027-01-01'}}, (), 1, ('known: "why"',)),
            ('failed tool checks', dict(fine, **{TOOLS: row('differs', 'FAIL tools: planted')}), skips, (), 1, ('FAIL tools: planted',)),
            ('stopped half way', {'good': row('same')}, skips, (), 3, ('NOT FINISHED', 'NOT RUN YET'))):
        got, lines = report(recs, results, sk, days)
        text = '\n'.join(lines)
        want(got == code and all(x in text for x in says), '%s: exit %s, %s' % (what, got, text))
    want(report(recs[:1], {'good': row('same')}, {}, part=True)[0] == 3, 'some games only pass as a release check')
    old = rec('old', verified={'date': 'd', 'deps': {'proof': 'x', 'recipe': 'x'}})
    want(older_proof([rec('new'), old]) == ['old (d)'], 'a proof older than the build: %s' % older_proof([rec('new'), old]))
    with tempfile.TemporaryDirectory() as t:
        # a real worker on a record whose files are in no folder; results kept over a stop, dropped when the build changed or failed
        import selftest
        got = selftest.run_one(rec('gone'), 'rebuild', t, os.path.join(t, 'w'), False)
        want(got[2] == 0 and 'missing gone/gone.z80' in (got[4] or ''), 'a game without its files: %s' % (got[2:],))
        os.makedirs(os.path.join(t, 'b', 'gone'))
        want(folders_for(rec('gone'), ['a', os.path.join(t, 'b')]) == [os.path.join(t, 'b')] and folders_for(rec('zz'), ['a', 'b']) == ['a'], 'the folder that holds the game')
        # its files stand in the second folder; a crash and a job that never ends are faults, not skips
        for n in ('a', 'b'):
            os.makedirs(os.path.join(t, n, 'good'))
        two = [os.path.join(t, 'a'), os.path.join(t, 'b')]
        for what, answers, says in (('the second folder has the files', [(0, '@@{"result": "skipped", "why": "missing x"}'), (0, 'x\n@@{"result": "same", "why": ""}')], ('same', '', 2)),
                                    ('a crash', [(1, 'Traceback\nValueError: planted')], ('differs', 'crashed: ValueError: planted', 1)), ('no end', [(None, '')], ('differs', 'did not end', 1))):
            asked = []
            got = rebuild(rec('good'), two, {}, lambda cmd, log, env: (asked.append(cmd[-1]), answers[len(asked) - 1])[1])
            want((got['result'], len(asked)) == (says[0], says[2]) and says[1] in got['why'], '%s: %s, asked %s' % (what, got, asked))
        s = State(os.path.join(t, 's.json'))
        g = rec('good')
        s.put('good', dict(row('same'), deps=R.state(g), notes=''))
        kept = State(os.path.join(t, 's.json')).data['good']
        want(holds(kept, g, R.state(g)), 'a good result is not kept')
        other = rec('good', outputs={'sprites': {'md5': '1'}})
        want(not holds(kept, other, R.state(other)) and not holds(dict(kept, result='differs'), g, R.state(g)) and not holds(None, g, R.state(g)), 'an old result stands for another build')
    for what, gb, running, young, yes in (('the first', 0, 0, 0, True), ('room', 30, 3, 0, True), ('none left', SPARE, 3, 0, False), ('room, but three have just started', SPARE + EACH, 3, 3, False),
                                          ('a system that does not say', None, 2, 0, False)):
        r = Room(free=lambda: gb, clock=lambda: 1000)
        r.running, r.starts = running, [999] * young
        want(r.fits() == yes, 'memory, %s' % what)
    with open(os.path.join(ROOT, *SKIPS.split('/')), encoding='utf-8') as f:
        bad += skips_problems(json.load(f)['skips'], {r['name'] for r in R.all_records()})
    for b in bad:
        print('FAIL release_check selfcheck: ' + b)
    print('release_check selfcheck: %s' % ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--reference', action='append')
    ap.add_argument('--jobs', type=int, default=6)
    ap.add_argument('--games', nargs='+')
    ap.add_argument('--one', help=argparse.SUPPRESS)
    for x in ('--fresh', '--list', '--selfcheck'):
        ap.add_argument(x, action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        return selfcheck()
    import nextrom
    import selftest
    from nexclash import common
    folders = [os.path.abspath(f) for f in a.reference or [common.reference_dir()]]
    gone = [f for f in folders if not os.path.isdir(f)]
    if gone and not a.list:
        print('release check: no reference folder %s: the game files the rebuilds need are missing. Set NEXCLASH_REFERENCE, or --reference DIR' % ', '.join(gone))
        return 2
    if a.one:
        print('@@' + json.dumps(one(a.one, folders[0])))
        return 0
    if not a.list:
        why = selftest.contributor_gate({'--full'}, None)
        if why:
            print(why)
            return 3
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    print(nextrom.settle(env, folders)[1], flush=True)
    return check(a, folders, env)


if __name__ == '__main__':
    sys.exit(main())
