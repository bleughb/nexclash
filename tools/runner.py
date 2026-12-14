#!/usr/bin/env python3
"""Stage runner for ONE game, driven by any assistant or person. No AI is called; no engine or record is edited.

    python tools/runner.py [-d FOLDER] init <slug> [--path contributor|maintainer] [--snapshot F --rzx F]
    python tools/runner.py [-d FOLDER] next      the current stage's page (with <slug> filled in), its EXIT test, stop rule
    python tools/runner.py [-d FOLDER] check     RUNS the exit test itself: one line PASS / FAIL / RUNNING / PARKED
    python tools/runner.py [-d FOLDER] unpark --reason TEXT
    python tools/runner.py [-d FOLDER] status    one line per RUN.json found under FOLDER
    python tools/runner.py ownfiles --slug NAME [--base REF]   exit 1 and the list when the branch changes files that are not the game's
    python tools/runner.py --selfcheck           planted tests, no game data

FOLDER (default: the current folder) holds RUN.json and journal.jsonl. It must not be a tracked part of this repo: a
folder inside it is refused unless git ignores it. Exit codes of check: 0 pass, 1 fail, 2 a human decision is needed,
3 parked, 124 a long step is still running (run check again; no attempt is counted).
Stop rules: two failed attempts at one stage, or two fails with the same failing line, park the game; a stage is never
re-entered after PASS. A step's command never trusts a log an assistant wrote: check starts it itself (run_logged.py).
Every init / next / check / unpark appends one scrubbed JSON line to journal.jsonl beside RUN.json (see scrub()).
"""
import argparse
import contextlib
import fnmatch
import io
import json
import os
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
PY = 'python'                                   # shown in printed commands; sys.executable is what runs
MAX_ATTEMPTS = 2
SLUG = re.compile(r'^[a-z0-9][a-z0-9_]*$')
PAGES = 'docs/stages'

# --- own files of a game (B1 scan): the one table. {s} = slug. Anything else changed on the branch fails B1. ---
OWN_FILES = ('nexclash/{s}.py', 'asm/{s}_hooks.asm', 'docs/profiles/{s}.json', 'docs/sites/{s}.json',
             'docs/sites/{s}.json.planned', 'games/{s}.md', 'docs/records/{s}.json', 'docs/kb/*/{s}.json',
             'tools/probes/*', 'nexclash/{s}_*.py', 'tools/{s}_checks.py')
# the two shared files that may only GROW at the end: path -> (max added lines, a pattern every addition set must hit)
REGISTRY = {'nexclash/engines.py': (3, r"['\"]{s}['\"]"), 'nexclash/detectors.py': (40, r'def is_{s}\(')}


def own_file(path, slug):
    return any(fnmatch.fnmatchcase(path, p.format(s=slug)) for p in OWN_FILES)


def foreign_files(slug, rows, added):
    """rows: [(path, added, deleted)] of the branch diff; added: {path: [added lines]} (for the two registry files).
    -> list of problems; empty when only the game's own files and the appended registry lines changed."""
    out = []
    for path, add, dele in rows:
        if own_file(path, slug):
            continue
        if path in REGISTRY:
            limit, need = REGISTRY[path]
            if dele:
                out.append('%s: %d line(s) removed or changed; only appended lines are allowed' % (path, dele))
            elif add > limit or not re.search(need.format(s=re.escape(slug)), '\n'.join(added.get(path, []))):
                out.append('%s: more than the one appended entry for %s' % (path, slug))
        else:
            out.append('%s: not a file of this game' % path)
    return out


def _git(*args):
    return subprocess.run(['git', '-C', ROOT] + list(args), capture_output=True, text=True)


def bundle_foreign(slug, files, root):
    """A full contribution bundle: files {path: bytes} against the checkout's own copies -> the foreign_files list.
    A file the checkout already holds counts only the lines that differ (the two registry files may only grow)."""
    import difflib
    rows, added = [], {}
    for path, data in sorted(files.items()):
        new = data.decode('utf-8', 'replace').splitlines()
        p = os.path.join(root, *path.split('/'))
        old = open(p, encoding='utf-8', errors='replace').read().splitlines() if os.path.isfile(p) else []
        if new == old:
            continue
        diff = list(difflib.ndiff(old, new))
        add = [l[2:] for l in diff if l.startswith('+ ')]
        rows.append((path, len(add), sum(l.startswith('- ') for l in diff)))
        added[path] = add
    return foreign_files(slug, rows, added)


def branch_diff(base=None):
    """-> (base, rows, added) of this branch against its merge base with origin/main (or with BASE); (None, ...) if none."""
    base = None
    for ref in (base,) if base else ('origin/main', 'main'):
        r = _git('merge-base', 'HEAD', ref)
        if r.returncode == 0 and r.stdout.strip():
            base = r.stdout.strip()
            break
    if base is None:
        return None, [], {}
    rows = []
    for line in _git('diff', '--numstat', '--no-renames', base).stdout.splitlines():
        a, d, p = line.split('\t', 2)
        rows.append((p, int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0))
    for p in _git('ls-files', '--others', '--exclude-standard').stdout.splitlines():
        rows.append((p, 1, 0))
    added = {}
    for p in REGISTRY:
        added[p] = [l[1:] for l in _git('diff', '-U0', '--no-renames', base, '--', p).stdout.splitlines()
                    if l.startswith('+') and not l.startswith('+++')]
    return base, rows, added


# --- the scrub: nothing that looks like game data or a private path reaches the journal ---
_SCRUBS = ((re.compile(r'[A-Za-z]:[\\/][^\s\'",;)]*'), '<path>'),
           (re.compile(r'\\\\[\w.$-]+\\[^\s\'",;)]*'), '<path>'),
           (re.compile(r'%USERPROFILE%[^\s\'",;)]*|~[\\/][^\s\'",;)]*', re.I), '<path>'),
           (re.compile(r'(?<![\w.:/])/[\w.-]+(?:/[\w.\- ]*[\w.-])+'), '<path>'),
           (re.compile(r'\b(?:[0-9A-Fa-f]{2}[ ,:-]+){11,}[0-9A-Fa-f]{2}\b'), '<hex>'),
           (re.compile(r'(?:\b0x[0-9A-Fa-f]{2}\s*,\s*){11,}0x[0-9A-Fa-f]{2}\b'), '<hex>'),
           (re.compile(r'\b[0-9A-Fa-f]{24,}\b'), '<hex>'),
           (re.compile(r'[A-Za-z0-9+/]{40,}={0,2}'), '<blob>'))


def scrub(value):
    """Strings (recursively through lists and dicts) with absolute or user-profile paths -> <path>, long hex runs
    (24+ digits, 12+ spaced or 0x bytes) -> <hex>, base64-like blobs (40+ characters) -> <blob>."""
    if isinstance(value, str):
        for rx, to in _SCRUBS:
            value = rx.sub(to, value)
        return value
    if isinstance(value, list):
        return [scrub(v) for v in value]
    if isinstance(value, dict):
        return {k: scrub(v) for k, v in value.items()}
    return value


# --- stages ---
class Need(Exception):
    """A human decision or input is missing (exit 2)."""


class Step:
    def __init__(self, show, argv=None, fn=None, need=()):
        self.show, self.argv, self.fn, self.need = show, argv, fn, tuple(need)


class Stage:
    def __init__(self, name, steps, page=None, text=None):
        self.name, self.steps, self.page, self.text = name, steps, page, text


def _need_inputs(ctx):
    run = ctx['run']
    if ctx.get('preview'):
        return
    for key, what in (('snapshot', 'snapshot'), ('rzx', 'recording')):
        if not run.get(key) or not os.path.isfile(run[key]):
            raise Need('the runner needs your %s: `python tools/runner.py check --%s FILE`' % (what, 'snapshot' if key == 'snapshot' else 'rzx'))


def _need_reference(ctx):
    if ctx.get('preview'):
        return
    if ctx['run']['path'] == 'maintainer' and not os.environ.get('NEXCLASH_REFERENCE'):
        raise Need('maintainer path: set NEXCLASH_REFERENCE to the reference folder first')


def _exists(ctx, path):
    return os.path.exists(os.path.join(ROOT, path))


def _b1_files(ctx):
    s = ctx['slug']
    for p in ('docs/sites/%s.json' % s, 'asm/%s_hooks.asm' % s, 'docs/profiles/%s.json' % s, 'nexclash/%s.py' % s):
        if not _exists(ctx, p):
            return 'missing file: ' + p
    if _exists(ctx, 'docs/sites/%s.json.planned' % s):
        return 'docs/sites/%s.json.planned still exists: rename it to the final sites table' % s
    try:
        with open(os.path.join(ROOT, 'docs/sites/%s.json' % s), encoding='utf-8') as f:
            if json.load(f).get('register') is True:
                return None                     # registered by its sites table: no row, no detector (footprint.py)
    except (OSError, ValueError, AttributeError):
        pass
    eng = open(os.path.join(ROOT, 'nexclash/engines.py'), encoding='utf-8').read()
    det = open(os.path.join(ROOT, 'nexclash/detectors.py'), encoding='utf-8').read()
    if not re.search(r"['\"]%s['\"]" % re.escape(s), eng):
        return 'no registry row for %s in nexclash/engines.py (a new game: "register": true in its sites table instead)' % s
    if not re.search(r'def is_%s\(' % re.escape(s), det):
        return 'no is_%s in nexclash/detectors.py' % s
    return None


def _b1_own(ctx):
    base, rows, added = branch_diff()
    if base is None:
        return 'no merge base with origin/main (git fetch first)'
    bad = foreign_files(ctx['slug'], rows, added)
    return ('branch touches files outside the game: ' + '; '.join(bad[:5])) if bad else None


def _b2_notes(ctx):
    p = os.path.join(ROOT, 'games/%s.md' % ctx['slug'])
    if not os.path.exists(p):
        return 'missing games/%s.md' % ctx['slug']
    lines = [l for l in open(p, encoding='utf-8').read().splitlines() if 'Blitter evaluation:' in l]
    if not lines or all('not evaluated' in l for l in lines):
        return 'notes have no `Blitter evaluation:` line with numbers (`not evaluated` is not accepted)'
    return None


def _drop_zip(ctx):
    z = _zip_path(ctx)
    if os.path.exists(z):
        os.remove(z)
    return None


def _zip_path(ctx):
    return os.path.join(ctx['rundir'], 'nexclash_contribution_%s.zip' % ctx['slug'])


def _zip_ok(ctx):
    z = _zip_path(ctx)
    if not os.path.exists(z) or not zipfile.is_zipfile(z):
        return 'contribute wrote no zip for %s' % ctx['slug']
    return None


def _nxc_report(ctx):
    """Where `patch` writes the report of the contributor's build (named after the snapshot)."""
    stem = os.path.splitext(os.path.basename(ctx['run'].get('snapshot') or 'GAME.z80'))[0]
    return os.path.join(ctx['rundir'], 'nxc', stem + '_report.txt')


def _nxc_made(ctx):
    """A finished hand-back always holds the .nxc: the report must name one that exists (what contribute packs)."""
    rp = _nxc_report(ctx)
    if not os.path.isfile(rp):
        return 'patch wrote no report (%s)' % os.path.basename(rp)
    sys.path.insert(0, ROOT)
    from pathlib import Path
    from nexclash import userflow
    try:
        if userflow.read_report_artifacts(rp, Path(rp).read_bytes()):
            return None
    except (OSError, ValueError) as e:
        return 'the report names a .nxc that cannot be used: %s' % e
    nxc = [l.strip() for l in open(rp, encoding='utf-8', errors='replace') if l.startswith('NXC')]
    return 'no .nxc was made (%s): contribute needs it; a C compiler or the zx0 tool is missing (`python tools/depcheck.py --for build`)' % (
        nxc[0] if nxc else 'no NXC line in the report')


def b1(ctx):
    _need_inputs(ctx)
    return [Step('files named in the page exist; sites table final and "register": true (or the engines.py row and is_<slug>)', fn=_b1_files),
            Step('branch diff against its merge base: only the game\'s own files and the two appended registry lines', fn=_b1_own),
            Step('%s nexclash.py auto <SNAPSHOT> --rzx <RECORDING> --quick 2000 --nex -o <SCRATCH>/out' % PY,
                 argv=['nexclash.py', 'auto', ctx['run']['snapshot'], '--rzx', ctx['run']['rzx'], '--quick', '2000', '--nex',
                       '-o', os.path.join(ctx['rundir'], 'out')])]


def b2(ctx):
    _need_reference(ctx)
    s = ctx['slug']
    return [Step('games/<slug>.md has a `Blitter evaluation:` line with numbers', fn=_b2_notes)] + [
        Step('%s selftest.py --game <slug> --verify --quick %s   (ends SELFTEST PASSED)' % (PY, q),
             argv=['selftest.py', '--game', s, '--verify', '--quick', q], need=['SELFTEST PASSED']) for q in ('2000', '20000')]


def b3(ctx):
    s = ctx['slug']
    if ctx['run']['path'] == 'maintainer':
        _need_reference(ctx)
        return [Step('%s selftest.py --game <slug> --verify --stamp   (prints `stamped: <slug> (verified)` and SELFTEST PASSED)' % PY,
                     argv=['selftest.py', '--game', s, '--verify', '--stamp'],
                     need=['stamped: %s (verified)' % s, 'SELFTEST PASSED'])]
    _need_inputs(ctx)
    return [Step('(removes an older zip, so the zip below is this run\'s)', fn=_drop_zip),
            Step('%s nexclash.py patch <SNAPSHOT> --rzx <RECORDING> -o <FOLDER>/nxc   (the .nxc and its report)' % PY,
                 argv=['nexclash.py', 'patch', ctx['run'].get('snapshot') or 'GAME.z80', '--rzx', ctx['run'].get('rzx') or 'R.rzx',
                       '-o', os.path.join(ctx['rundir'], 'nxc')]),
            Step('the report names a .nxc that exists (else a C compiler or zx0 is missing)', fn=_nxc_made),
            Step('%s nexclash.py contribute <slug> --report <FOLDER>/nxc/<snapshot>_report.txt -o <FOLDER>/nexclash_contribution_<slug>.zip' % PY,
                 argv=['nexclash.py', 'contribute', s, '--report', _nxc_report(ctx), '-o', _zip_path(ctx)]),
            Step('the zip exists and is a valid archive', fn=_zip_ok)]


STAGES = {'B1': Stage('B1', b1, page='B1.md'), 'B2': Stage('B2', b2, page='B2.md'), 'B3': Stage('B3', b3, page='B3.md')}


def _order(stages):
    return list(stages) + ['DONE']


# --- state and journal ---
def now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def run_file(folder):
    return os.path.join(folder, 'RUN.json')


def load(folder):
    try:
        with open(run_file(folder), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save(folder, run):
    tmp = run_file(folder) + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(run, f, indent=2)
        f.write('\n')
    os.replace(tmp, run_file(folder))


def journal(folder, run, command, code, line=None, tail=None, t0=None, stage=None, attempt=None, result=None):
    entry = {'time': now(), 'game': run.get('game'), 'stage': stage or run.get('stage'),
             'attempt': attempt if attempt is not None else run.get('attempts', {}).get(run.get('stage'), 0) + 1,
             'command': command, 'exit': code, 'result': result, 'line': line, 'tail': (tail or [])[-40:],
             'wall_s': round(time.time() - t0, 2) if t0 else None}
    with open(os.path.join(folder, 'journal.jsonl'), 'a', encoding='utf-8') as f:
        f.write(json.dumps(scrub(entry)) + '\n')


def folder_problem(folder):
    """A folder inside this repo is refused unless git ignores it (RUN.json must never be committed)."""
    f = os.path.realpath(folder)
    root = os.path.realpath(ROOT)
    if f == root or f.startswith(root + os.sep):
        r = _git('check-ignore', '-q', os.path.join(f, 'RUN.json'))
        if r.returncode != 0:
            return 'folder is inside the repository and not git-ignored: name a folder outside it (-d FOLDER)'
    return None


# --- running steps ---
def _start(argv, log):
    os.makedirs(os.path.dirname(log), exist_ok=True)
    for ext in ('', '.status.json'):
        if os.path.exists(log + ext):
            os.remove(log + ext)
    cmd = [sys.executable, os.path.join(ROOT, 'tools', 'run_logged.py'), '--log', log, '--', sys.executable] + argv
    kw = {'cwd': ROOT, 'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL}
    if os.name == 'nt':
        kw['creationflags'] = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        kw['start_new_session'] = True
    PROCS[log] = subprocess.Popen(cmd, **kw)


PROCS = {}                                      # log -> the run_logged process this invocation started


def _wait(log, timeout):
    """-> the command's exit status, or 124 while it still runs. A process this invocation started is waited on directly
    (polling its status file while it writes it can make the writer's rename fail on Windows); a run started by an
    earlier invocation is waited on through run_logged."""
    import run_logged
    proc = PROCS.get(log)
    if proc is not None:
        try:
            proc.wait(timeout)
        except subprocess.TimeoutExpired:
            return 124
        try:
            with open(log + '.status.json', encoding='utf-8') as f:
                info = json.load(f)
        except (OSError, ValueError):
            return 127
        return info.get('exit_code', 127) if info.get('state') == 'completed' else 127
    with contextlib.redirect_stdout(io.StringIO()):
        return run_logged.wait(Path(os.path.abspath(log)), timeout, poll=0.2)


def _log_lines(log):
    try:
        with open(log, errors='replace') as f:
            return [l.rstrip('\n')[:300] for l in f if l.strip()]
    except OSError:
        return []


def _fail_line(lines, default):
    for l in reversed(lines):
        if re.search(r'FAIL|Error|MISMATCH|mismatch|assert|Traceback', l):
            return l.strip()[:200]
    return lines[-1].strip()[:200] if lines else default


def run_step(step, ctx, log, run, idx, timeout):
    """-> ('ok'|'fail'|'running', failing line, log tail). The command is started here, never read from an old log."""
    if step.fn:
        line = step.fn(ctx)
        return ('fail', line, []) if line else ('ok', None, [])
    pend = run.get('pending')
    if not (pend and pend.get('log') == log and pend.get('step') == idx):
        _start(step.argv, log)
    run['pending'] = {'stage': ctx['stage'], 'step': idx, 'log': log}
    code = _wait(log, timeout)
    if code == 124:
        return 'running', None, []
    run['pending'] = None
    lines = _log_lines(log)
    if not os.path.exists(log + '.status.json'):
        return 'fail', 'could not run the step (no status file)', lines
    if code != 0:
        return 'fail', _fail_line(lines, 'exit status %s' % code), lines
    text = '\n'.join(lines)
    for pat in step.need:
        if pat not in text:
            return 'fail', 'missing line: ' + pat, lines
    return 'ok', None, lines


def context(folder, run, stages, stage):
    return {'slug': run['game'], 'run': run, 'rundir': os.path.abspath(folder), 'stage': stage}


# --- commands ---
def cmd_init(a, stages):
    t0 = time.time()
    folder = a.dir
    if not SLUG.match(a.slug):
        print('init: slug must be lower-case letters, digits, underscore')
        return 2
    prob = folder_problem(folder)
    if prob:
        print('init: ' + prob)
        return 2
    if load(folder):
        print('init: RUN.json exists here (a stage is never re-entered); use another folder')
        return 2
    os.makedirs(folder, exist_ok=True)
    run = {'game': a.slug, 'path': a.path, 'stage': next(iter(stages)), 'attempts': {k: 0 for k in stages}, 'fails': {},
           'passed': {}, 'started': now(), 'parked': None, 'pending': None, 'unparked': [],
           'snapshot': os.path.abspath(a.snapshot) if a.snapshot else None, 'rzx': os.path.abspath(a.rzx) if a.rzx else None}
    save(folder, run)
    print('init: %s, path %s, stage %s' % (a.slug, a.path, run['stage']))
    journal(folder, run, 'init', 0, t0=t0, attempt=0, result='INIT')
    return 0


def page_text(stage, run, path):
    st = stage
    if st.page:
        parts = [open(os.path.join(ROOT, PAGES, st.page), encoding='utf-8').read()]
        if path == 'maintainer':
            parts.append(open(os.path.join(ROOT, PAGES, 'MAINTAINER.md'), encoding='utf-8').read())
    else:
        parts = [st.text or '']
    return '\n'.join(parts).replace('<slug>', run['game'])


def cmd_next(a, stages):
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print('next: no RUN.json here: python tools/runner.py init <slug>')
        return 2
    code = 0
    if run['parked']:
        print('PARKED %s: %s\nA human continues with: python tools/runner.py unpark --reason TEXT' % (run['stage'], run['parked']))
        code = 3
    elif run['stage'] == 'DONE':
        print('DONE: every stage has passed')
    else:
        st = stages[run['stage']]
        print('Stage %s of game %s (%s path, attempt %d of %d)\n' % (st.name, run['game'], run['path'],
                                                                   run['attempts'].get(st.name, 0) + 1, MAX_ATTEMPTS))
        print(page_text(st, run, run['path']).rstrip())
        print('\n## EXIT test (`python tools/runner.py check` runs it itself; do not paste a log line instead)')
        try:
            steps = st.steps(dict(context(a.dir, run, stages, st.name), preview=True))
            for i, s in enumerate(steps, 1):
                print('%d. %s' % (i, s.show))
        except Need as e:
            print('(needs first: %s)' % e)
        print('\n## Runner stop rule\nTwo failed attempts at this stage, or two fails with the same failing line, park the game '
              '(check exits 3). Stop at the EXIT line; never start the next stage in this session.')
    journal(a.dir, run, 'next', code, t0=t0, result='NEXT' if code == 0 else 'PARKED')
    return code


def cmd_check(a, stages):
    t0 = time.time()
    run = load(a.dir)
    if not run:
        print('check: no RUN.json here: python tools/runner.py init <slug>')
        return 2
    for key in ('snapshot', 'rzx'):
        if getattr(a, key, None):
            run[key] = os.path.abspath(getattr(a, key))
            save(a.dir, run)
    stage = run['stage']
    attempt = run['attempts'].get(stage, 0) + 1

    def done(code, text, line=None, tail=None, result=None):
        print(text)
        journal(a.dir, run, 'check', code, line=line, tail=tail, t0=t0, stage=stage, attempt=0 if stage == 'DONE' else attempt, result=result)
        return code
    if run['parked']:
        return done(3, 'PARKED %s: %s' % (stage, run['parked']), result='PARKED')
    if stage == 'DONE':
        return done(0, 'DONE: every stage has passed', result='DONE')
    ctx = context(a.dir, run, stages, stage)
    try:
        steps = stages[stage].steps(ctx)
    except Need as e:
        return done(2, 'NEEDS HUMAN %s: %s' % (stage, e), result='NEEDS HUMAN')
    start = run['pending']['step'] if run.get('pending') and run['pending'].get('stage') == stage else 0
    for i in range(start, len(steps)):
        log = os.path.join(a.dir, 'logs', '%s-a%d-s%d.log' % (stage, attempt, i))
        res, line, tail = run_step(steps[i], ctx, log, run, i, a.timeout)
        if res == 'running':
            save(a.dir, run)
            return done(124, 'RUNNING %s: step %d of %d still running; run check again' % (stage, i + 1, len(steps)), result='RUNNING')
        if res == 'fail':
            run['attempts'][stage] = attempt
            fails = run['fails'].setdefault(stage, [])
            same = bool(fails) and fails[-1] == line
            fails.append(line)
            why = None
            if same:
                why = 'same failing line twice'
            elif attempt >= MAX_ATTEMPTS:
                why = '%d failed attempts' % attempt
            if why:
                run['parked'] = '%s at %s: %s' % (why, stage, line)
            save(a.dir, run)
            msg = 'FAIL %s: %s' % (stage, line)
            if why:
                msg += '  [parked: %s; a human runs `unpark --reason TEXT`]' % why
            return done(3 if why else 1, msg, line=line, tail=tail, result='FAIL')
    nxt = _order(stages)[_order(stages).index(stage) + 1]
    run['passed'][stage] = now()
    run['stage'], run['pending'] = nxt, None
    save(a.dir, run)
    return done(0, 'PASS %s -> next %s' % (stage, nxt), result='PASS')


def cmd_unpark(a, stages):
    t0 = time.time()
    run = load(a.dir)
    if not run or not run['parked']:
        print('unpark: nothing is parked here')
        return 1
    if not a.reason.strip():
        print('unpark: --reason TEXT is required')
        return 2
    stage = run['stage']
    run['unparked'].append({'time': now(), 'stage': stage, 'reason': a.reason})
    run['parked'], run['pending'] = None, None
    run['attempts'][stage], run['fails'][stage] = 0, []
    save(a.dir, run)
    print('unparked %s: attempts reset; reason recorded' % stage)
    journal(a.dir, run, 'unpark', 0, line='reason: ' + a.reason, t0=t0, stage=stage, attempt=0, result='UNPARKED')
    return 0


def cmd_ownfiles(a, stages=None):
    """The own-files check for CI or a reviewer: exit 0 when the branch holds only this game's files, 1 with the list."""
    if not SLUG.match(a.slug):
        print('ownfiles: slug must be lower-case letters, digits, underscore')
        return 2
    base, rows, added = branch_diff(a.base)
    if base is None:
        print('ownfiles: no merge base with %s' % (a.base or 'origin/main'))
        return 2
    bad = foreign_files(a.slug, rows, added)
    for line in bad:
        print('needs a maintainer decision: ' + line)
    print('ownfiles %s: %s' % (a.slug, '%d shared file(s)' % len(bad) if bad else 'only its own files'))
    return 1 if bad else 0


def cmd_status(a, stages):
    n = 0
    top = os.path.abspath(a.dir)
    for d, dirs, files in os.walk(top):
        dirs[:] = [x for x in dirs if x not in ('.git', 'node_modules', '__pycache__', 'logs', 'out')]
        if d[len(top):].count(os.sep) > 4:
            dirs[:] = []
        if 'RUN.json' in files:
            run = load(d)
            if not run:
                continue
            rel = os.path.relpath(d, top).replace(os.sep, '/')
            state = 'parked' if run['parked'] else ('done' if run['stage'] == 'DONE' else 'ok')
            print('%-24s %-11s stage %-4s attempts %-14s %-7s started %s  %s' % (
                run['game'], run['path'], run['stage'], ','.join('%s:%s' % kv for kv in run['attempts'].items()), state,
                run['started'], rel))
            n += 1
    if not n:
        print('status: no RUN.json found under this folder')
    return 0


# --- self check: planted tests, no game data ---
def selfcheck():
    import shutil
    import tempfile
    import stagecheck
    bad = []

    def want(cond, what):
        if not cond:
            bad.append(what)
    # scrub: planted private data must go, ordinary text must stay
    private = 'C:' + chr(92) + 'Users' + chr(92) + 'me' + chr(92) + 'game.z80 /home/me/data/a.rzx ~/x/y ' + 'ab12' * 10 + \
              ' 3E 00 C3 12 34 F5 21 00 40 11 01 40 01 FF 17 ' + 'QUJD' * 12
    out = scrub(private)
    want('Users' not in out and 'home' not in out and 'ab12ab12' not in out and 'QUJDQUJD' not in out and '3E 00 C3' not in out
         and '~/' not in out, 'scrub left a planted path, hex run or blob: ' + out)
    keep = 'PASS B1 -> next B2; docs/sites/x.json 0x3e 2000 frames, SELFTEST PASSED, md5 deadbeef'
    want(scrub(keep) == keep, 'scrub changed ordinary text: ' + scrub(keep))
    # own-files scan
    want(not foreign_files('zed', [('nexclash/zed.py', 9, 0), ('games/zed.md', 3, 0), ('docs/kb/games/zed.json', 1, 0),
                                   ('nexclash/engines.py', 1, 0), ('nexclash/detectors.py', 6, 0)],
                           {'nexclash/engines.py': ["    ('zed', is_zed),"], 'nexclash/detectors.py': ['def is_zed(snap):', '    return 1']}),
         'own files flagged')
    want(foreign_files('zed', [('nexclash/zed.py', 1, 0), ('nexclash/buildcore.py', 1, 0)], {}), 'planted foreign file not caught')
    want(foreign_files('zed', [('nexclash/engines.py', 1, 1)], {}), 'edit of an existing registry line not caught')
    want(foreign_files('zed', [('nexclash/engines.py', 1, 0)], {'nexclash/engines.py': ["    ('other', is_other),"]}),
         'registry line for another game not caught')
    want(foreign_files('zed', [('nexclash/zedx.py', 1, 0)], {}), 'near-name file not caught')
    want(not foreign_files('zed', [('nexclash/zed_art.py', 5, 0), ('tools/zed_checks.py', 5, 0)], {}), 'sibling module or own check refused')
    with tempfile.TemporaryDirectory() as t:                 # a full bundle against a checkout: the shared-file edit is listed
        os.makedirs(os.path.join(t, 'nexclash'))
        with open(os.path.join(t, 'nexclash', 'shared.py'), 'w') as f:
            f.write('a\nb\n')
        want(bundle_foreign('zed', {'nexclash/shared.py': b'a\nB\n', 'nexclash/zed_art.py': b'x\n'}, t) ==
             ['nexclash/shared.py: not a file of this game'], 'bundle: shared edit not listed alone')
        want(not bundle_foreign('zed', {'nexclash/shared.py': b'a\nb\n', 'nexclash/zed.py': b'x\n'}, t), 'bundle: unchanged file listed')
    # B1 registry step: a registered sites table needs no row and no detector; an unregistered one does
    saved_root = globals()['ROOT']
    with tempfile.TemporaryDirectory() as t:
        for sub in ('docs/sites', 'docs/profiles', 'asm', 'nexclash'):
            os.makedirs(os.path.join(t, sub))
        for rel in ('asm/zed_hooks.asm', 'docs/profiles/zed.json', 'nexclash/zed.py', 'nexclash/engines.py', 'nexclash/detectors.py'):
            with open(os.path.join(t, rel), 'w') as f:
                f.write('x\n')
        globals()['ROOT'] = t
        try:
            for flag, bad_ in ((True, False), (False, True), (None, True)):
                with open(os.path.join(t, 'docs/sites/zed.json'), 'w') as f:
                    json.dump({'game': 'zed'} if flag is None else {'game': 'zed', 'register': flag}, f)
                want(bool(_b1_files({'slug': 'zed'})) == bad_, 'B1 registry step: register=%r judged wrong' % flag)
        finally:
            globals()['ROOT'] = saved_root
    # a fake stage driven through the real runner commands (its exit command passes or fails on demand)
    tmp = tempfile.mkdtemp(prefix='runner_selfcheck_')
    ctl = os.path.join(tmp, 'ctl')
    probe = os.path.join(tmp, 'probe.py')
    with open(probe, 'w') as f:
        f.write('import sys\nt = open(sys.argv[1]).read().strip()\n'
                'if t == "pass":\n    print("ok")\n    sys.exit(0)\n'
                'print(t)\nsys.exit(1)\n')

    def fake_steps2(ctx):
        return [Step('python probe.py CTL', argv=[probe, ctl])]
    fake = {'F1': Stage('F1', fake_steps2, text='Fake page for <slug>\n\n## EXIT line\nprobe passes.\n'),
            'F2': Stage('F2', fake_steps2, text='Fake page two\n\n## EXIT line\nprobe passes.\n')}

    def go(*argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(['-d', tmp] + list(argv), stages=fake)
        return code, buf.getvalue().strip()

    def setctl(text):
        with open(ctl, 'w') as f:
            f.write(text)
    try:
        setctl('pass')
        want(go('init', 'zed')[0] == 0, 'init failed')
        want(go('init', 'zed')[0] == 2, 'second init allowed (re-entry)')
        code, text = go('next')
        want(code == 0 and 'Fake page for zed' in text and 'EXIT test' in text, 'next output: ' + text[:80])
        code, text = go('check', '--timeout', '30')
        want((code, text) == (0, 'PASS F1 -> next F2'), 'pass did not advance: %s %s' % (code, text))
        setctl('boom one')                                  # F2: first fail
        code, text = go('check', '--timeout', '30')
        want(code == 1 and text.startswith('FAIL F2: boom one'), 'first fail: %s %s' % (code, text))
        run = load(tmp)
        want(run['attempts']['F2'] == 1 and run['stage'] == 'F2' and not run['parked'], 'attempt not counted')
        setctl('boom two')                                  # different line: second failed attempt parks
        code, text = go('check', '--timeout', '30')
        want(code == 3 and 'parked' in text and load(tmp)['parked'], 'two fails did not park: %s %s' % (code, text))
        want(go('check', '--timeout', '30')[0] == 3 and go('next')[0] == 3, 'parked game ran')
        want(go('unpark', '--reason', ' ')[0] == 2, 'unpark without a reason accepted')
        want(go('unpark', '--reason', 'checked the probe')[0] == 0 and not load(tmp)['parked'], 'unpark failed')
        setctl('same line')
        go('check', '--timeout', '30')
        code, text = go('check', '--timeout', '30')         # same failing line twice (attempt 2 = cap, same-line named)
        want(code == 3 and 'same failing line' in text, 'same line did not park: ' + text)
        go('unpark', '--reason', 'again')
        setctl('pass')
        code, text = go('check', '--timeout', '30')
        want((code, text) == (0, 'PASS F2 -> next DONE'), 'second stage: %s %s' % (code, text))
        code, text = go('check')
        want(code == 0 and text.startswith('DONE') and load(tmp)['stage'] == 'DONE', 'DONE re-entered a stage: ' + text)
        want(len(load(tmp)['passed']) == 2 and 'F1' in load(tmp)['passed'], 'passed stages lost')
        # needs-human: a step builder that raises Need
        # journal: one line per command, scrubbed
        lines = [json.loads(l) for l in open(os.path.join(tmp, 'journal.jsonl'), encoding='utf-8')]
        cmds = [l['command'] for l in lines]
        want(cmds[0] == 'init' and 'next' in cmds and 'unpark' in cmds and cmds.count('check') >= 8, 'journal lines missing: %s' % cmds)
        want(all(l['time'] and l['wall_s'] is not None or l['command'] in ('init',) for l in lines), 'journal fields missing')
        want(any(l['result'] == 'FAIL' and l['line'] == 'boom one' and l['tail'] == ['boom one'] for l in lines), 'fail line/tail not journaled')
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    # planted path + hex in a failing log reach the journal scrubbed
    tmp2 = tempfile.mkdtemp(prefix='runner_selfcheck_')
    try:
        ctl = os.path.join(tmp2, 'ctl')
        planted = 'C:' + chr(92) + 'Users' + chr(92) + 'x' + chr(92) + 'g.z80 ' + 'ab' * 20
        with open(ctl, 'w') as f:
            f.write(planted)
        probe = os.path.join(tmp2, 'probe.py')
        with open(probe, 'w') as f:
            f.write('import sys\nprint(open(sys.argv[1]).read().strip())\nsys.exit(1)\n')
        fk = {'F1': Stage('F1', lambda c: [Step('p', argv=[probe, ctl])], text='t')}
        with contextlib.redirect_stdout(io.StringIO()):
            main(['-d', tmp2, 'init', 'zed'], stages=fk)
            main(['-d', tmp2, 'check', '--timeout', '30'], stages=fk)
        j = open(os.path.join(tmp2, 'journal.jsonl'), encoding='utf-8').read()
        want('Users' not in j and 'abababab' not in j and '<path>' in j and '<hex>' in j, 'journal kept a planted path or hex run')
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    # a folder inside the repo that git does not ignore is refused; status lists runs
    want(folder_problem(ROOT) is not None, 'repo folder accepted')
    try:
        with contextlib.redirect_stdout(io.StringIO()) as sbuf:
            main(['-d', tmp, 'status'], stages=fake)
        want('zed' in sbuf.getvalue() and 'stage DONE' in sbuf.getvalue(), 'status line missing')
    except Exception as e:
        bad.append('runner crashed: %r' % e)
    # B3 contributor hand-back: a finished game's contribute step needs the .nxc the report names
    with tempfile.TemporaryDirectory() as t4:
        os.makedirs(os.path.join(t4, 'nxc'))
        cx = {'slug': 'zed', 'rundir': t4, 'run': {'snapshot': os.path.join(t4, 'g.z80'), 'rzx': os.path.join(t4, 'g.rzx')}}
        rpt = os.path.join(t4, 'nxc', 'g_report.txt')
        want('no report' in (_nxc_made(cx) or ''), 'missing patch report accepted')
        with open(rpt, 'w') as f:
            f.write('NXC       : not made (no zx0)\n')
        why = _nxc_made(cx) or ''
        want('C compiler' in why and 'zx0' in why and 'not made' in why, 'a report without .nxc did not fail with the cause: ' + why)
        with open(rpt, 'w') as f:
            f.write('NXC       : g.nxc  4 bytes\n')
        want('cannot be used' in (_nxc_made(cx) or ''), 'a named but missing .nxc accepted')
        with open(os.path.join(t4, 'nxc', 'g.nxc'), 'wb') as f:
            f.write(b'NXC!')
        want(_nxc_made(cx) is None, 'a report with its .nxc refused')
        steps = b3(dict(cx, preview=True, run=dict(cx['run'], path='contributor')))
        argvs = [s_.argv for s_ in steps if s_.argv]
        want(any(a_[1] == 'patch' for a_ in argvs) and any(a_[1] == 'contribute' and '--report' in a_ and a_[a_.index('--report') + 1] == rpt
                                                          for a_ in argvs), 'B3 contributor path lacks patch or contribute --report')
    # next on the real pages, both paths: EXIT line present, no local path
    for path in ('contributor', 'maintainer'):
        t3 = tempfile.mkdtemp(prefix='runner_selfcheck_')
        try:
            snap = os.path.join(t3, 'g.z80')
            open(snap, 'w').close()
            with contextlib.redirect_stdout(io.StringIO()):
                main(['-d', t3, 'init', 'zed', '--path', path, '--snapshot', snap, '--rzx', snap])
            for stage in ('B1', 'B2', 'B3'):
                run = load(t3)
                run['stage'] = stage
                save(t3, run)
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf):
                    code = main(['-d', t3, 'next'])
                text = buf.getvalue()
                want(code == 0 and '## EXIT line' in text and 'zed' in text and '<slug>' not in text.split('## EXIT test')[0],
                     'next %s/%s output lacks EXIT line or slug' % (path, stage))
                want(not stagecheck.LOCAL_PATH.search(text) and t3 not in text, 'next %s/%s printed a local path' % (path, stage))
                want(('Maintainer differences' in text) == (path == 'maintainer'), 'MAINTAINER page on the wrong path (%s)' % path)
        except Exception as e:
            bad.append('runner crashed: %r' % e)
        shutil.rmtree(t3, ignore_errors=True)
    for t in (tmp, tmp2):
        shutil.rmtree(t, ignore_errors=True)
    return [b for b in bad if b]


def main(argv=None, stages=None):
    stages = stages or STAGES
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--selfcheck', action='store_true')
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument('-d', '--dir', default=None, help='folder of RUN.json and journal.jsonl (default: current folder)')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('init', parents=[common])
    p.add_argument('slug')
    p.add_argument('--path', choices=('contributor', 'maintainer'), default='contributor')
    p.add_argument('--snapshot')
    p.add_argument('--rzx')
    sub.add_parser('next', parents=[common])
    p = sub.add_parser('check', parents=[common])
    p.add_argument('--snapshot')
    p.add_argument('--rzx')
    p.add_argument('--timeout', type=float, default=540, help='seconds to wait for a long step (default 540)')
    p = sub.add_parser('unpark', parents=[common])
    p.add_argument('--reason', required=True)
    sub.add_parser('status', parents=[common])
    p = sub.add_parser('ownfiles')
    p.add_argument('--slug', required=True)
    p.add_argument('--base', help='git ref to diff against (default: the merge base with origin/main)')
    top = argparse.ArgumentParser(add_help=False)
    top.add_argument('-d', '--dir', default=None)
    pre, rest = top.parse_known_args(argv)
    a = ap.parse_args(rest)
    a.dir = pre.dir
    if a.selfcheck:
        r = selfcheck()
        for x in r:
            print('FAIL ' + x)
        print('runner selfcheck: %s' % ('FAIL' if r else 'PASS'))
        return 1 if r else 0
    if not a.cmd:
        ap.print_help()
        return 2
    if a.cmd == 'ownfiles':
        return cmd_ownfiles(a)
    a.dir = os.path.abspath(a.dir or os.getcwd())
    return {'init': cmd_init, 'next': cmd_next, 'check': cmd_check, 'unpark': cmd_unpark, 'status': cmd_status}[a.cmd](a, stages)


if __name__ == '__main__':
    sys.exit(main())
