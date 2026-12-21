"""Run what CI runs, on this machine, before a push: every `run:` step of .github/workflows/checks.yml, job by job.

    python tools/prepush.py               every step in CI order; PASS / FAIL / SKIPPED per step, exit 1 on any FAIL
    python tools/prepush.py --fix-views   first rewrite the generated views (`python -m nexclash.records views`)
    python tools/prepush.py --list        the plan only: what would run and what is skipped, and why
    python tools/prepush.py -v            print each step's whole output (a FAIL always prints its last lines)
    python tools/prepush.py --selfcheck   the workflow parser and the skip rules on a made-up workflow (no network)

The step list is read from the workflow file each time, so it never drifts from CI. That includes the merge guard
(`git fetch origin main`, then: the branch holds current main). A step that cannot run here is SKIPPED with its
reason, never dropped: an action (`uses:`), a package install, a network fetch, the runner's own environment
files, or a tool that is not installed (the CI install line says which version to install). A step whose commands
all ran earlier in the run (the windows job repeats some) is SKIPPED with that
step's result; one that repeats only some runs just the rest.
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
TAIL = 40                                   # lines of a failed step's output shown
FAIL_LINE = re.compile(r'\bFAIL|\bERROR\b|Error\b|Traceback|CRASHED')    # picked out of a long failed log

# (pattern in the command, why it is skipped here)
SKIP_RULES = [
    (r'\bpip install\b', 'installs packages (install the requirements once yourself)'),
    (r'(?<![\w-])--fetch\b', 'downloads a pinned release from the network'),
    (r'GITHUB_ENV|GITHUB_STEP_SUMMARY|GITHUB_OUTPUT|GITHUB_PATH|RUNNER_TEMP', "writes the CI runner's own environment"),
]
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


def _have(prog):
    return shutil.which(prog, path=env()['PATH'])


def skip_reason(step, jobs, have=_have):
    """None when the step runs here, else why not."""
    if 'uses' in step and 'run' not in step:
        return 'an action (uses: %s), CI runner setup' % step['uses']
    cmd = step.get('run')
    if not isinstance(cmd, str) or not cmd.strip():
        return 'no run: command'
    for pat, why in SKIP_RULES:
        if re.search(pat, cmd):
            return why
    for p in parts(cmd):
        prog = program(p)
        if prog and prog not in BUILTIN and not have(prog):
            hint = install_hint(jobs, prog)
            return '%s is not installed here%s' % (prog, ' (CI installs it: pip install %s)' % hint if hint else '')
    return None


def label(job, step):
    name = step.get('name') or (step.get('run') or step.get('uses') or '').strip().split('\n')[0][:70]
    return '%s / %s' % (job['id'], name)


def ci_order(jobs):
    """The order the run reports in: the merge guard first, then the Linux jobs, the Windows jobs last (file order
    within each). CI starts them all at once; here the Windows job mostly repeats the doccheck job's commands."""
    return sorted(jobs, key=lambda j: (0 if j['id'] == 'merge-guard' else 2 if 'windows' in j['runs-on'] else 1))


def plan(jobs, have=_have):
    """-> [(label, command or None, skip reason or None)] in CI order, a repeated command list marked."""
    out, seen = [], {}
    for j in ci_order(jobs):
        for s in j['steps']:
            why = skip_reason(s, jobs, have)
            cmd = s.get('run') if why is None else None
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


def env():
    """This interpreter first on PATH, with its scripts folders (a `pip install --user` tool such as ruff is found)."""
    e = dict(os.environ)
    here = os.path.dirname(sys.executable)
    extra = [here, os.path.join(here, 'Scripts'), sysconfig.get_path('scripts')]
    try:
        extra.append(sysconfig.get_path('scripts', '%s_user' % os.name))
    except KeyError:
        pass
    e['PATH'] = os.pathsep.join(extra + [e.get('PATH', '')])
    return e


def run_cmd(cmd):
    """-> (exit status, output)"""
    if os.name == 'nt':
        r = subprocess.run(' && '.join(parts(cmd)), shell=True, cwd=ROOT, env=env(), capture_output=True,
                           text=True, encoding='utf-8', errors='replace')
    else:
        r = subprocess.run(['bash', '-e', '-c', cmd], cwd=ROOT, env=env(), capture_output=True, text=True,
                           encoding='utf-8', errors='replace')
    return r.returncode, (r.stdout + r.stderr).rstrip()


def _say(line):
    print(line, flush=True)


def execute(steps, runner=run_cmd, verbose=False, say=_say):
    """Run the plan. -> (failed labels, skipped count, seconds)"""
    failed, skipped, t0 = [], 0, time.time()
    seen_pass = {}
    for name, cmd, why in steps:
        if cmd is None:
            if why.startswith('already run above'):        # it ran: its result is that step's
                src = why[len('already run above ('):-1]
                if src in failed:
                    failed.append(name)
                    say('FAIL    %s: %s, which failed' % (name, why))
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
    return failed, skipped, time.time() - t0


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
        have = lambda p: None                   # nothing is installed
        steps = plan(jobs, have)
        why = {n.split(' / ', 1)[1]: w for n, c, w in steps}
        want(why.get('actions/checkout@v9', '').startswith('an action'), 'an action not skipped: %s' % why)
        want(why.get('Install') and 'installs' in why['Install'], 'pip install not skipped')
        want(why.get('Fetch') and 'network' in why['Fetch'], '--fetch not skipped')
        want(any(w and 'environment' in w for n, c, w in steps if n.startswith('docs / "X=')), 'GITHUB_ENV step not skipped')
        want(why.get('Lint') == 'lintr is not installed here (CI installs it: pip install lintr==1.2.3)', 'missing tool: %r' % why.get('Lint'))
        want(why.get('The guard') is None and why.get('Two lines') is None, 'a runnable step was skipped: %s' % why)
        want((why.get('Again') or '').startswith('already run above (guard / The guard)'), 'repeat not marked: %r' % why.get('Again'))
        part = [c for n, c, w in plan(parse(PLANTED + '      - name: Part\n        run: python -m guard && python three.py\n'), have)
                if n == 'docs / Part']
        want(part == ['python three.py'], 'a partly repeated step does not run only its new command: %s' % part)
        fake = lambda cmd: (1, 'planted failure\n' * 3) if 'broken' in cmd or 'guard' in cmd else (0, 'ok')
        said = []
        failed, skipped, _ = execute(steps, fake, say=said.append)
        text = '\n'.join(said)
        want(failed == ['guard / The guard', 'docs / Again', 'docs / Broken'], 'failures: %s' % failed)
        want(skipped == 5, 'skipped: %d' % skipped)
        want(text.count('SKIPPED') == 5 and 'planted failure' in text, 'report: %s' % text)
        want(all(ln.split()[0] in ('PASS', 'FAIL', 'SKIPPED') for ln in said if not ln.startswith(' ')), 'a line without a verdict')
    # the real workflow: the guard, the dependency rule and doccheck are found and run here, in CI order
    text = open(WORKFLOW, encoding='utf-8').read()
    real = plan(parse(text), lambda p: p)
    runs = '\n'.join(c for n, c, w in real if c)
    for need in ('loopcheck merge-guard', 'selftest.py --rules', 'tools/doccheck.py', 'tools/poolcheck.py',
                 'tools/rulecheck.py', 'records views --check', 'ruff check'):
        want(need in runs, 'checks.yml: no runnable step with %r' % need)
    jobs_seen = [n.split(' / ')[0] for n, c, w in real]
    first = [jobs_seen.index(j) for j in ('merge-guard', 'doccheck', 'windows') if j in jobs_seen]
    want(len(first) == 3 and first == sorted(first), 'checks.yml: order is not merge-guard, doccheck, windows: %s' % jobs_seen)
    # a doctored copy of the real workflow, one step added to the doccheck job: prepush picks it up and runs it
    extra = "      - name: Planted extra step\n        run: python tools/planted_extra_check.py --strict\n"
    at = text.find('\n', text.find('run: python -m nexclash.records views --check')) + 1
    doctored = plan(parse(text[:at] + extra + text[at:]), lambda p: p)
    got = [(n, c) for n, c, w in doctored if n == 'doccheck / Planted extra step']
    want(got == [('doccheck / Planted extra step', 'python tools/planted_extra_check.py --strict')],
         'a step added to checks.yml is not run: %s' % got)
    want(len(doctored) == len(real) + 1, 'doctored workflow: %d steps, want %d' % (len(doctored), len(real) + 1))
    failed, _, _ = execute(doctored, lambda cmd: (1, 'no') if 'planted_extra' in cmd else (0, 'ok'), say=lambda ln: None)
    want(failed == ['doccheck / Planted extra step'], 'a failing added step is not a FAIL: %s' % failed)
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
            print('%-7s %s%s' % ('RUN' if cmd else 'SKIPPED', name, '' if cmd else ': ' + why))
        return 0
    if a.fix_views:
        code, out = run_cmd('python -m nexclash.records views')
        print('%-7s records views (--fix-views)%s' % ('PASS' if code == 0 else 'FAIL', '' if code == 0 else '\n' + out))
        if code:
            return 1
    failed, skipped, secs = execute(steps, verbose=a.verbose)
    ran = sum(1 for s in steps if s[1])
    print('prepush: %s, %d step(s) run, %d failed, %d SKIPPED (not checked here), %.0fs' % (
        'FAIL' if failed else 'PASS', ran, len(failed), skipped, secs))
    if failed:
        print('prepush: do not push; fix: ' + '; '.join(failed))
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
