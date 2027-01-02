"""Run what CI runs, on this machine, before a push: every `run:` step of .github/workflows/checks.yml, job by job.

    python tools/prepush.py               every step in CI order; PASS / FAIL / SKIPPED / MISSING per step, exit 1 on any
                                          FAIL, exit 2 (INCOMPLETE, never PASS) when none failed but one is MISSING
    python tools/prepush.py --fix-views   first rewrite the generated views (`python -m nexclash.records views`)
    python tools/prepush.py --list        the plan only: what would run and what is skipped, and why
    python tools/prepush.py -v            print each step's whole output (a FAIL always prints its last lines)
    python tools/prepush.py --selfcheck   the workflow parser and the skip rules on a made-up workflow (no network)

The step list is read from the workflow file each time, so it never drifts from CI. That includes the merge guard
(`git fetch origin main`, then: the branch holds current main). A step that cannot run here is SKIPPED with its
reason, never dropped: an action (`uses:`), a package install, the runner's own environment files. A check that CI
makes and this machine cannot is MISSING: its tool is not installed, is not the version the CI install line pins, or is
a pinned release not on this disk. Nothing is downloaded: a `--fetch` command runs without its --fetch, which finds the
copy that is here, and the rest of its step runs when there is one. A step whose commands
all ran earlier in the run (the windows job repeats some) is SKIPPED with that
step's result; one that repeats only some runs just the rest. A step that CI leaves out by its own `if:` (the checks of the
tools, for a pull request of one game's own files) is SKIPPED here too: the condition is read from the workflow and answered by the
step it names. A release zip has no git: what needs it is SKIPPED, the maintainer's merge does it.
`python` in a step is this interpreter. On Windows the steps run under cmd, on other systems under bash -e.
"""
import argparse
import os
import re
import shlex
import shutil
import subprocess
import sys
import sysconfig
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKFLOW = os.path.join(ROOT, '.github', 'workflows', 'checks.yml')
GIT_HERE = os.path.exists(os.path.join(ROOT, '.git'))           # False: a release zip
TAIL = 40                                   # lines of a failed step's output shown
FAIL_LINE = re.compile(r'\bFAIL|\bERROR\b|Error\b|Traceback|CRASHED')    # picked out of a long failed log

# (pattern in the command, why it is skipped here)
SKIP_RULES = [
    (r'\bpip install\b', 'installs packages (install the requirements once yourself)'),
    (r'GITHUB_ENV|GITHUB_STEP_SUMMARY|GITHUB_OUTPUT|GITHUB_PATH|RUNNER_TEMP', "writes the CI runner's own environment"),
]
FETCH = re.compile(r'\s+--fetch(?![\w-])')
NO_DOWNLOAD = ('NEXCLASH_SJASMPLUS_FETCH', 'NEXCLASH_SJASMPLUS_BUILD')     # a "yes" set for other work is not one for this run
BUILTIN = {'python', 'python3', 'git', 'cd', 'echo', 'set', 'export', 'test', '['}


# ---------------------------------------------------------------------------------------- the workflow subset
def _indent(line):
    return len(line) - len(line.lstrip(' '))


def _scalar(v):
    """A one-line YAML value: quotes taken off, a trailing ` # comment` dropped."""
    v = v.strip()
    q = v[:1]
    if q in ('"', "'"):
        m = re.match(r"'((?:[^']|'')*)'" if q == "'" else r'"((?:[^"\\]|\\.)*)"', v)
        if m:
            return m.group(1).replace("''", "'") if q == "'" else m.group(1)
    m = re.search(r'\s#', v)
    return (v[:m.start()] if m else v).strip()


def _block(lines, i, key_indent, style):
    """A `|` (literal) or `>` (folded) block scalar after line i. -> (text, next line index)"""
    body = []
    j = i + 1
    while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > key_indent):
        body.append(lines[j])
        j += 1
    while body and not body[-1].strip():
        body.pop()
    cut = min((_indent(b) for b in body if b.strip()), default=0)
    body = [b[cut:] for b in body]
    if style == '|':
        return '\n'.join(body), j
    out, para = [], []
    for b in body:                          # folded: lines join with a space, a blank line is a line break
        if b.strip():
            para.append(b.strip())
        else:
            out.append(' '.join(para))
            para = []
    out.append(' '.join(para))
    return '\n'.join(p for p in out if p), j


def _mapping(lines, i, indent):
    """key: value pairs at `indent` from line i (a step's or a job's keys). -> (dict, next line index)
    A nested mapping or list (with:, env:, steps:) is kept as its raw lines under the key."""
    d = {}
    while i < len(lines):
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith('#'):
            i += 1
            continue
        if _indent(ln) != indent:
            break
        m = re.match(r'\s*([\w.-]+):\s*(.*)$', ln)
        if not m:
            break
        key, val = m.group(1), m.group(2)
        if re.match(r'[|>][-+]?\s*(#.*)?$', val):
            d[key], i = _block(lines, i, indent, val[0])
            continue
        if val.strip() and not val.lstrip().startswith('#'):
            d[key] = _scalar(val)
            i += 1
            continue
        j = i + 1                           # nested: everything more indented
        while j < len(lines) and (not lines[j].strip() or _indent(lines[j]) > indent):
            j += 1
        d[key] = lines[i + 1:j]
        i = j
    return d, i


def _steps(raw):
    """The raw lines under `steps:` -> [step dict]"""
    steps, i = [], 0
    while i < len(raw):
        ln = raw[i]
        if not ln.strip() or ln.lstrip().startswith('#') or not ln.lstrip().startswith('- '):
            i += 1
            continue
        dash = _indent(ln)
        j = i + 1                           # the item ends at the next line as shallow as its dash
        while j < len(raw) and (not raw[j].strip() or raw[j].lstrip().startswith('#') or _indent(raw[j]) > dash):
            j += 1
        first = ' ' * (dash + 2) + ln.lstrip()[2:]          # the item's first key, moved to the key column
        steps.append(_mapping([first] + raw[i + 1:j], 0, dash + 2)[0])
        i = j
    return steps


def parse(text):
    """The jobs of a workflow, in file order. -> [{'id', 'runs-on', 'if', 'steps': [{'name', 'run', 'uses', ...}]}]"""
    lines = text.replace('\r\n', '\n').split('\n')
    try:
        start = next(i for i, ln in enumerate(lines) if re.match(r'jobs:\s*(#.*)?$', ln))
    except StopIteration:
        return []
    jobs, i = [], start + 1
    while i < len(lines):
        ln = lines[i]
        if not ln.strip() or ln.lstrip().startswith('#'):
            i += 1
            continue
        if _indent(ln) == 0:
            break
        m = re.match(r'(\s+)([\w.-]+):\s*(#.*)?$', ln)
        if not m:
            i += 1
            continue
        ind = len(m.group(1))
        body, i = _mapping(lines, i + 1, ind + 2)
        raw = body.get('steps')
        jobs.append({'id': m.group(2), 'runs-on': body.get('runs-on', ''), 'if': body.get('if', ''),
                     'steps': _steps(raw) if isinstance(raw, list) else []})
        while i < len(lines) and (not lines[i].strip() or _indent(lines[i]) > ind):
            i += 1
    return jobs


# ---------------------------------------------------------------------------------------- what CI leaves out
COND = re.compile(r"steps\.([\w-]+)\.outputs\.([\w-]+)\s*(==|!=)\s*'([^']*)'$")
TO_OUTPUT = re.compile(r'\s*\|\s*tee\s+-a\s+"?\$GITHUB_OUTPUT"?\s*$')


def ask_step(cmd):
    """What a step writes for the conditions of later ones, asked as for a pull request -> its text"""
    return run_cmd(cmd, GITHUB_EVENT_NAME='pull_request')[1]


def left_out(step, job, ask, known):
    """Why CI would leave this step out of this branch's run, or None: it runs, or has a condition not read here (then it runs). known: {(job,
    step id): the answer}, one question a run"""
    m = COND.match(re.sub(r'^\$\{\{\s*(.*?)\s*\}\}$', r'\1', (step.get('if') or '').strip()))
    src = m and next((s for s in job['steps'] if s.get('id') == m.group(1) and TO_OUTPUT.search((s.get('run') or '').strip())), None)
    if not src:
        return None
    at = (job['id'], m.group(1))
    if at not in known:
        known[at] = dict(ln.strip().split('=', 1) for ln in ask(TO_OUTPUT.sub('', src['run'].strip())).splitlines() if re.match(r'\s*[\w-]+=', ln))
    got = known[at].get(m.group(2), '')
    if (got == m.group(4)) == (m.group(3) == '=='):
        return None
    return 'CI leaves it out for this branch too (%s=%s)' % (m.group(2), got)


# ---------------------------------------------------------------------------------------- what runs here
def parts(cmd):
    """A step's commands: lines and `&&` parts, each stripped."""
    return [p.strip() for ln in cmd.split('\n') for p in ln.split('&&') if p.strip()]


def program(part):
    try:
        words = shlex.split(part, posix=True)
    except ValueError:
        words = part.split()
    return words[0] if words else ''


def install_hint(jobs, prog):
    """The `prog==version` the workflow's install steps name, if any."""
    for j in jobs:
        for s in j['steps']:
            m = re.search(r'(?<![\w.-])%s==[\w.]+' % re.escape(prog), s.get('run') or '')
            if m and 'pip install' in s['run']:
                return m.group(0)
    return None


class Missing(str):
    """Why a step CI runs was not checked here (a tool is not here or is another version): the run is no PASS."""


def _have(prog):
    return shutil.which(prog, path=env()['PATH'])


def _version(prog):
    """The version number `prog --version` prints first, or None."""
    try:
        r = subprocess.run([_have(prog) or prog, '--version'], capture_output=True, text=True, timeout=60, env=env())
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'\d+(?:\.\w+)+', r.stdout + r.stderr)
    return m.group(0) if m else None


def _here(part):
    """A fetch command without its --fetch: exit 0 when the pinned copy is on this disk (it never downloads by itself)."""
    return run_cmd(part)[0] == 0


def skip_reason(step, jobs, have=_have, version=_version, here=_here, git_here=True):
    """None when the step runs here, else why not (Missing: a check of CI's this machine cannot make)."""
    if 'uses' in step and 'run' not in step:
        return 'an action (uses: %s), CI runner setup' % step['uses']
    cmd = step.get('run')
    if not isinstance(cmd, str) or not cmd.strip():
        return 'no run: command'
    for pat, why in SKIP_RULES:
        if re.search(pat, cmd):
            return why
    if not git_here and any(program(p) == 'git' for p in parts(cmd)):
        return 'a release zip has no git: the maintainer\'s merge does this'
    for p in parts(cmd):
        prog = program(p)
        if prog and prog not in BUILTIN and not have(prog):
            hint = install_hint(jobs, prog)
            return Missing('%s is not installed here%s' % (prog, ' (CI installs it: pip install %s)' % hint if hint else ''))
        hint = install_hint(jobs, prog) if prog and prog not in BUILTIN else None
        if hint and version(prog) != hint.split('==')[1]:
            return Missing('%s here is version %s, CI runs %s (pip install %s)' % (prog, version(prog) or 'unknown', hint.split('==')[1], hint))
    for p in parts(cmd):
        if FETCH.search(p) and not here(FETCH.sub('', p)):
            return Missing('needs a pinned release that is not on this disk (`%s` downloads it: ask the user first)' % p)
    return None


def label(job, step):
    name = step.get('name') or (step.get('run') or step.get('uses') or '').strip().split('\n')[0][:70]
    return '%s / %s' % (job['id'], name)


def ci_order(jobs):
    """The order the run reports in: the merge guard first, then the Linux jobs, the Windows jobs last (file order
    within each). CI starts them all at once; here the Windows job mostly repeats the doccheck job's commands."""
    return sorted(jobs, key=lambda j: (0 if j['id'] == 'merge-guard' else 2 if 'windows' in j['runs-on'] else 1))


def plan(jobs, have=_have, version=_version, here=_here, ask=ask_step, git_here=None):
    """-> [(label, command or None, skip reason or None)] in CI order, a repeated command list marked."""
    out, seen, known = [], {}, {}
    git_here = GIT_HERE if git_here is None else git_here
    for j in ci_order(jobs):
        for s in j['steps']:
            why = left_out(s, j, ask, known) or skip_reason(s, jobs, have, version, here, git_here)
            cmd = s.get('run') if why is None else None
            if cmd is not None and any(FETCH.search(p) for p in parts(cmd)):
                cmd = ' && '.join(FETCH.sub('', p) for p in parts(cmd))
            if cmd is not None:
                ps = parts(cmd)
                if ps and all(p in seen for p in ps):
                    why, cmd = 'already run above (%s)' % seen[ps[0]], None
                else:
                    new = [p for p in ps if p not in seen]
                    if len(new) < len(ps):          # only the commands not run above (the Windows job repeats some)
                        cmd = ' && '.join(new)
                    for p in new:
                        seen[p] = label(j, s)
            out.append((label(j, s), cmd, why))
    return out


sys.path.insert(0, os.path.join(ROOT, 'tools'))
import nextrom      # noqa: E402


def env():
    """This interpreter first on PATH, with its scripts folders (a `pip install --user` tool such as ruff is found)."""
    e = dict(os.environ)
    b = subprocess.run(['git', 'branch', '--show-current'], cwd=ROOT, capture_output=True, text=True).stdout.strip() if GIT_HERE else ''
    if b:
        e.setdefault('GITHUB_HEAD_REF', b)                  # as CI sets it: a check that trips over it fails here first
    here = os.path.dirname(sys.executable)
    extra = [here, os.path.join(here, 'Scripts'), sysconfig.get_path('scripts')]
    try:
        extra.append(sysconfig.get_path('scripts', '%s_user' % os.name))
    except KeyError:
        pass
    e['PATH'] = os.pathsep.join(extra + [e.get('PATH', '')])
    for k in NO_DOWNLOAD:
        e.pop(k, None)
    e.setdefault('NEXCLASH_CHECK_WORKERS', '2')          # selftest's side-by-side checks: this machine runs other work
    return e


def rom_line():
    """The Next's own ROM in this run: named, or its absence said loudly (nextrom). The steps' environment gets it."""
    return nextrom.settle(os.environ, (os.environ.get('NEXCLASH_REFERENCE'), os.path.join(ROOT, '..', 'specnext', 'reference')))[1]


def run_cmd(cmd, **more):
    """-> (exit status, output); more: variables for this command only"""
    e = dict(env(), **more)
    if os.name == 'nt':
        r = subprocess.run(' && '.join(parts(cmd)), shell=True, cwd=ROOT, env=e, capture_output=True,
                           text=True, encoding='utf-8', errors='replace')
    else:
        r = subprocess.run(['bash', '-e', '-c', cmd], cwd=ROOT, env=e, capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout + r.stderr).rstrip()


def _say(line):
    print(line, flush=True)


LONG = 'selftest.py --tools-ci'              # the half hour among steps of seconds


def long_last(steps):
    """The long step after the other steps of its own job: a fault that seconds show is told before the half hour starts."""
    out = []
    for i, s in enumerate(steps):
        if not (s[1] and LONG in s[1]):
            out.append(s)
        job = s[0].split(' / ')[0]
        if i + 1 == len(steps) or steps[i + 1][0].split(' / ')[0] != job:
            out += [x for x in steps if x[1] and LONG in x[1] and x[0].split(' / ')[0] == job]
    return out


def execute(steps, runner=run_cmd, verbose=False, say=_say):
    """Run the plan, the long step last in its job, and not at all once another check than the merge guard has failed (a moved
    main says nothing about this branch's own files). -> (failed labels, skipped count, missing labels, seconds)"""
    failed, skipped, missing, t0 = [], 0, [], time.time()
    seen_pass = {}
    for name, cmd, why in long_last(steps):
        if cmd and LONG in cmd and not verbose and any(not f.startswith('merge-guard') for f in failed):
            skipped += 1
            say('SKIPPED %s: not started, a shorter step has failed already: fix that first (-v runs it all the same)' % name)
            continue
        if cmd is None:
            if why.startswith('already run above'):        # it ran: its result is that step's
                src = why[len('already run above ('):-1]
                if src in failed:
                    failed.append(name)
                    say('FAIL    %s: %s, which failed' % (name, why))
                    continue
            if isinstance(why, Missing):
                missing.append(name)
                say('MISSING %s: %s' % (name, why))
                continue
            skipped += 1
            say('SKIPPED %s: %s' % (name, why))
            continue
        say('        running %s ...' % name)
        t = time.time()
        code, out = runner(cmd)
        secs = time.time() - t
        ok = code == 0
        seen_pass[name] = ok
        say('%-7s %s (%.0fs)' % ('PASS' if ok else 'FAIL', name, secs))
        if verbose or not ok:
            lines = out.splitlines()
            shown = lines if verbose else lines[-TAIL:]
            if len(shown) < len(lines):             # a long log: its failure lines first, then the end
                hits = [ln for ln in lines[:-TAIL] if FAIL_LINE.search(ln)][:TAIL]
                for ln in hits:
                    say('        ' + ln)
                say('        ... %d earlier line(s), %d of them shown above' % (len(lines) - len(shown), len(hits)))
            for ln in shown:
                say('        ' + ln)
        if not ok:
            failed.append(name)
    return failed, skipped, missing, time.time() - t0


def message_problems(log):
    """log: `git log --format=%x00%h%n%B` -> one line for each commit whose message names a folder on somebody's computer
    (it cannot be taken back once pushed, and no CI step reads messages)."""
    sys.path.insert(0, ROOT)
    from nexclash import handback
    out = []
    for block in log.split('\x00')[1:]:
        commit, _, text = block.partition('\n')
        if handback._HOME.search(text) or handback._DRIVE.search(text):
            out.append('commit %s: its message names a local path; reword it before the push' % commit.strip())
    return out


def check_messages(say=_say):
    """The commits this branch adds to origin/main -> the failed labels."""
    if not GIT_HERE:
        return []
    r = subprocess.run(['git', 'log', '--format=%x00%h%n%B', 'origin/main..HEAD'], cwd=ROOT, capture_output=True,
                       text=True, encoding='utf-8', errors='replace')
    if r.returncode:
        say('SKIPPED commit messages: no origin/main here')
        return []
    probs = message_problems(r.stdout)
    say('%-7s commit messages name no local path' % ('FAIL' if probs else 'PASS'))
    for p in probs:
        say('        ' + p)
    return ['commit messages'] if probs else []


def verdict(steps, failed, skipped, missing, secs):
    """-> (exit status, last lines): PASS only when every check CI makes ran here and passed."""
    word = 'FAIL' if failed else 'INCOMPLETE' if missing else 'PASS'
    out = ['prepush: %s, %d step(s) run, %d failed, %d MISSING, %d SKIPPED (CI set-up, left out by CI too, or run above), %.0fs' % (
        word, sum(1 for s in steps if s[1]), len(failed), len(missing), skipped, secs)]
    if failed:
        out.append('prepush: do not push; fix: ' + '; '.join(failed))
    if missing:
        out.append('prepush: NOT CHECKED here, only CI will: ' + '; '.join(missing))
    return 1 if failed else 2 if missing else 0, out


# ---------------------------------------------------------------------------------------- self-check
PLANTED = '''name: planted
on:
  pull_request:
jobs:
  guard:
    if: github.event_name == 'pull_request'
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v9
        with:
          fetch-depth: 0
      - name: "The guard"   # a comment
        run: git fetch -q origin main && python -m guard
  docs:
    runs-on: ubuntu-latest
    steps:
      - run: |
          "X=$env:RUNNER_TEMP" >> $env:GITHUB_ENV
      - name: Install
        run: pip install -r requirements.txt lintr==1.2.3
      - name: Lint
        # a comment line above a folded block
        run: >
          lintr check --select E9
          --ignore "a.py:F811" .
      - name: Two lines
        run: |
          python one.py
          python two.py --x # not a comment inside a block
      - name: Fetch
        run: python tools/asm.py --fetch && python tools/use.py
      - name: Again
        run: python -m guard
      - name: Broken
        run: python broken.py
'''


def selfcheck():
    bad = []
    want = lambda ok, why: None if ok else bad.append(why)
    jobs = parse(PLANTED)
    want([j['id'] for j in jobs] == ['guard', 'docs'], 'jobs: %s' % [j['id'] for j in jobs])
    if len(jobs) == 2:
        g, d = jobs
        want(len(g['steps']) == 2 and g['steps'][1].get('name') == 'The guard', 'quoted name / comment: %s' % g['steps'])
        want(g['steps'][0].get('uses') == 'actions/checkout@v9', 'uses: %s' % g['steps'][0])
        want(len(d['steps']) == 7, 'docs steps: %d' % len(d['steps']))
        lint = d['steps'][2].get('run', '')
        want(lint == 'lintr check --select E9 --ignore "a.py:F811" .', 'folded block: %r' % lint)
        two = d['steps'][3].get('run', '')
        want(two == 'python one.py\npython two.py --x # not a comment inside a block', 'literal block: %r' % two)
        have = lambda p: None                   # nothing is installed, no pinned release on disk
        no = lambda p: False
        steps = plan(jobs, have, here=no)
        why = {n.split(' / ', 1)[1]: w for n, c, w in steps}
        want(why.get('actions/checkout@v9', '').startswith('an action'), 'an action not skipped: %s' % why)
        want(why.get('Install') and 'installs' in why['Install'], 'pip install not skipped')
        want(isinstance(why.get('Fetch'), Missing) and 'not on this disk' in why['Fetch'], 'a release not on disk: %r' % why.get('Fetch'))
        want(any(w and 'environment' in w for n, c, w in steps if n.startswith('docs / "X=')), 'GITHUB_ENV step not skipped')
        want(why.get('Lint') == 'lintr is not installed here (CI installs it: pip install lintr==1.2.3)', 'missing tool: %r' % why.get('Lint'))
        want(why.get('The guard') is None and why.get('Two lines') is None, 'a runnable step was skipped: %s' % why)
        want((why.get('Again') or '').startswith('already run above (guard / The guard)'), 'repeat not marked: %r' % why.get('Again'))
        part = [c for n, c, w in plan(parse(PLANTED + '      - name: Part\n        run: python -m guard && python three.py\n'), have, here=no)
                if n == 'docs / Part']
        want(part == ['python three.py'], 'a partly repeated step does not run only its new command: %s' % part)
        fake = lambda cmd: (1, 'planted failure\n' * 3) if 'broken' in cmd or 'guard' in cmd else (0, 'ok')
        said = []
        failed, skipped, missing, _ = execute(steps, fake, say=said.append)
        text = '\n'.join(said)
        want(failed == ['guard / The guard', 'docs / Again', 'docs / Broken'], 'failures: %s' % failed)
        want(skipped == 3 and missing == ['docs / Lint', 'docs / Fetch'], 'skipped: %d, missing: %s' % (skipped, missing))
        want(text.count('SKIPPED') == 3 and text.count('MISSING') == 2 and 'planted failure' in text, 'report: %s' % text)
        want(all(ln.split()[0] in ('PASS', 'FAIL', 'SKIPPED', 'MISSING') for ln in said if not ln.startswith(' ')), 'a line without a verdict')
        # no plain PASS with a check of CI's not made: a missing tool, another version, a release not on disk (Fable 14)
        yes, right = lambda p: True, lambda p: '1.2.3'
        for label_, args, code_, word, lint_, fetch_ in (
                ('nothing here', (have, right, no), 2, 'INCOMPLETE', False, False),
                ('another lintr', (yes, lambda p: '1.2.4', yes), 2, 'INCOMPLETE', False, True),
                ('a lintr that names no version', (yes, lambda p: None, yes), 2, 'INCOMPLETE', False, True),
                ('no release on disk', (yes, right, no), 2, 'INCOMPLETE', True, False),
                ('everything here', (yes, right, yes), 0, 'PASS', True, True)):
            st = plan(jobs, *args)
            cmds = {n: c for n, c, w in st}
            code, lines = verdict(st, *execute(st, lambda cmd: (0, 'ok'), say=lambda ln: None))
            want((code, lines[0].split()[1].rstrip(',')) == (code_, word) and bool(cmds['docs / Lint']) == lint_ and
                 cmds['docs / Fetch'] == ('python tools/asm.py && python tools/use.py' if fetch_ else None) and
                 not any('--fetch' in (c or '') for c in cmds.values()), '%s: %s %s %s' % (label_, code, lines, cmds))
        st = plan(jobs, have, right, no)
        code, lines = verdict(st, *execute(st, fake, say=lambda ln: None))
        want(code == 1 and ' FAIL,' in lines[0] and any('NOT CHECKED' in x for x in lines), 'a FAIL with a missing tool: %s %s' % (code, lines))
        # a step CI leaves out by its condition is left out here, by the answer of the step it names; a condition not read here runs
        more = ('      - name: Whose\n        id: scope\n        run: python whose.py | tee -a "$GITHUB_OUTPUT"\n'
                '      - name: Long\n        if: steps.scope.outputs.one != \'yes\'\n        run: python long.py\n'
                '      - name: Only then\n        if: steps.scope.outputs.one == \'yes\'\n        run: python then.py\n'
                '      - name: Odd\n        if: always() && !cancelled()\n        run: python odd.py\n')
        for says, ran in (('one=yes', {'Only then', 'Odd'}), ('one=no', {'Long', 'Odd'}), ('a crash', {'Long', 'Odd'})):
            asked = []
            st = {n.split(' / ', 1)[1]: (c, w) for n, c, w in plan(parse(PLANTED + more), have, here=no, ask=lambda c: (asked.append(c), says)[1])}
            want({n for n in ('Long', 'Only then', 'Odd') if st[n][0]} == ran and asked == ['python whose.py'], 'if: with %r runs %s, asked %s' % (says, st, asked))
            want(says != 'one=yes' or 'for this branch too (one=yes)' in st['Long'][1], 'the reason of a step CI leaves out: %r' % (st['Long'][1],))
        # a release zip: what needs git is skipped with its reason, the same commands elsewhere run
        st = {n: (c, w) for n, c, w in plan(jobs, have, here=no, git_here=False)}
        want('no git' in (st['guard / The guard'][1] or '') and st['docs / Again'][0] == 'python -m guard', 'a release zip: %s' % st)
    # the real workflow: the guard, the dependency rule and doccheck are found and run here, in CI order
    text = open(WORKFLOW, encoding='utf-8').read()
    allhere = (lambda p: p, lambda p: (install_hint(parse(text), p) or '==').split('==')[1], lambda p: True, lambda c: 'one_game=no', True)
    real = plan(parse(text), *allhere)
    conds = [label(j, s) for j in parse(text) for s in j['steps'] if s.get('if')]
    gone = [n for n, c, w in plan(parse(text), *allhere[:3], ask=lambda c: 'one_game=yes', git_here=True) if w and w.startswith('CI leaves it out')]
    want(conds and sorted(conds) == sorted(gone), 'checks.yml: steps with an if: %s, skipped for one game: %s (a condition prepush does not read?)' % (conds, gone))
    runs = '\n'.join(c for n, c, w in real if c)
    for need in ('loopcheck merge-guard', 'selftest.py --rules', 'tools/doccheck.py', 'tools/poolcheck.py',
                 'tools/rulecheck.py', 'tools/ownfiles.py', 'records views --check', 'ruff check', 'asm2profile.py --check'):
        want(need in runs, 'checks.yml: no runnable step with %r' % need)
    jobs_seen = [n.split(' / ')[0] for n, c, w in real]
    first = [jobs_seen.index(j) for j in ('merge-guard', 'doccheck', 'windows') if j in jobs_seen]
    want(len(first) == 3 and first == sorted(first), 'checks.yml: order is not merge-guard, doccheck, windows: %s' % jobs_seen)
    # a doctored copy of the real workflow, one step added to the doccheck job: prepush picks it up and runs it
    extra = "      - name: Planted extra step\n        run: python tools/planted_extra_check.py --strict\n"
    at = text.find('\n', text.find('run: python -m nexclash.records views --check')) + 1
    doctored = plan(parse(text[:at] + extra + text[at:]), *allhere)
    got = [(n, c) for n, c, w in doctored if n == 'doccheck / Planted extra step']
    want(got == [('doccheck / Planted extra step', 'python tools/planted_extra_check.py --strict')],
         'a step added to checks.yml is not run: %s' % got)
    want(len(doctored) == len(real) + 1, 'doctored workflow: %d steps, want %d' % (len(doctored), len(real) + 1))
    failed, _, _, _ = execute(doctored, lambda cmd: (1, 'no') if 'planted_extra' in cmd else (0, 'ok'), say=lambda ln: None)
    want(failed == ['doccheck / Planted extra step'], 'a failing added step is not a FAIL: %s' % failed)
    # the long step: after its job's other steps, and only while they pass
    for fails, started in ((None, True), ('merge-guard', True), ('rulecheck.py', False)):
        ran = []
        failed, _, _, _ = execute(real, lambda cmd: (ran.append(cmd), (1 if fails and fails in cmd else 0, 'x'))[1], say=lambda ln: None)
        n = [i for i, c in enumerate(ran) if LONG in c]
        want(bool(n) == started and bool(failed) == bool(fails), 'the long step, %s fails: started %s, failed %s' % (fails, n, failed))
        want(not n or n[0] > max(i for i, c in enumerate(ran) if 'tools/rulecheck.py' in c), 'the long step runs before a short one')
    planted = 'C:' + chr(92) + 'Users' + chr(92) + 'somebody' + chr(92) + 'games' + chr(92) + 'x.z80'
    got = message_problems('\x00aaa1111\nMerge: kept the copy in %s\n\x00bbb2222\nA game. Docs: docs/CHECKS.md, https://example.org/a/b\n'
                           'Co-Authored-By: A <noreply@anthropic.com>\n' % planted)
    want(len(got) == 1 and 'aaa1111' in got[0], 'commit messages with a local path: %s' % got)
    for b in bad:
        print('FAIL prepush selfcheck: ' + b)
    print('prepush selfcheck: %s' % ('OK' if not bad else 'FAILED'))
    return 1 if bad else 0


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--fix-views', action='store_true', help='rewrite the generated views before the checks')
    ap.add_argument('--list', action='store_true', help='print the plan, run nothing')
    ap.add_argument('-v', '--verbose', action='store_true')
    ap.add_argument('--selfcheck', action='store_true')
    ap.add_argument('--workflow', default=WORKFLOW)
    a = ap.parse_args(argv)
    if a.selfcheck:
        return selfcheck()
    steps = plan(parse(open(a.workflow, encoding='utf-8').read()))
    if not steps:
        print('prepush: no steps found in %s' % os.path.relpath(a.workflow, ROOT))
        return 1
    if a.list:
        for name, cmd, why in steps:
            print('%-7s %s%s' % ('RUN' if cmd else 'MISSING' if isinstance(why, Missing) else 'SKIPPED', name, '' if cmd else ': ' + why))
        return 0
    print('prepush: ' + rom_line())
    if a.fix_views:
        code, out = run_cmd('python -m nexclash.records views')
        print('%-7s records views (--fix-views)%s' % ('PASS' if code == 0 else 'FAIL', '' if code == 0 else '\n' + out))
        if code:
            return 1
    failed, skipped, missing, secs = execute(steps, verbose=a.verbose)
    code, lines = verdict(steps, failed + check_messages(), skipped, missing, secs)
    print('\n'.join(lines + (['prepush: ' + rom_line()] if nextrom.LOUD in rom_line() else [])))
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
