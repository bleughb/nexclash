"""Dependency check: what NexClash needs for a use, what is installed here, and the exact command for each missing one.

    python tools/depcheck.py [--for convert|build|maintain] [--all] [--json]
    (default: the required rows and a count of the optional ones; --all prints every row)
    python tools/depcheck.py --table        the markdown table of docs/DEPENDENCIES.md (generated from docs/dependencies.json)
    python tools/depcheck.py --selfcheck    no game data: planted failures + the tables, docs/SOFTWARE.md and the pins agree with their sources

Exit 0 when every REQUIRED item for the use is present, 1 otherwise. What cannot be made or checked yet for want of an optional item
is named at the end ("NOT YET", the `results` of docs/dependencies.json), and old temporary folders are counted. It only looks (stdlib only, no network): it never
downloads, builds or installs anything. Versions come from requirements.txt and the pin.json files, never written twice.
"""
import importlib.metadata as md
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
USES = ('convert', 'build', 'maintain')
BEGIN, END = '<!-- deps:begin -->', '<!-- deps:end -->'


def load(root=ROOT):
    return json.load(open(os.path.join(root, 'docs', 'dependencies.json'), encoding='utf-8'))['deps']


def not_yet(use, env, deps=None, results=None):
    """-> [(what, its items)]: results of this use that no item present here can give."""
    if results is None:
        with open(os.path.join(ROOT, 'docs', 'dependencies.json'), encoding='utf-8') as f:
            results = json.load(f)['results']
    by, pins = {d['id']: d for d in deps or load()}, _pins(env.root)
    return [(r['what'], [by[i] for i in r['one_of']]) for r in results
            if r['use'] == use and not any(evaluate(by[i], env, pins)[0] == 'present' for i in r['one_of'])]


def leftover_line(where=None):
    """The old temporary folders of stopped runs, counted (nexclash/leftovers.py, by its path: the package itself wants SkoolKit); None without any."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('depcheck_leftovers', os.path.join(ROOT, 'nexclash', 'leftovers.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    try:
        found = m.old(where)
    except OSError:
        return None
    return ('old temporary folders of stopped runs: %d, %.0f MB; `python -m nexclash.leftovers` lists them, `--delete` removes them' % (
        len(found), sum(x[2] for x in found) / 1e6)) if found else None


def _num(v):
    return tuple(int(x) for x in re.findall(r'\d+', v)[:4])


def _pins(root=ROOT):
    """{'sjasmplus': '1.24.0', 'zx0': 'ecde3a2', 'requirements': {dist: spec}, 'ruff_ci': '0.16.8'}"""
    js = lambda *p: json.load(open(os.path.join(root, *p), encoding='utf-8'))
    reqs = {}
    for line in open(os.path.join(root, 'requirements.txt'), encoding='utf-8'):
        m = re.match(r'\s*([A-Za-z0-9_.-]+)\s*(.*)$', line.split('#')[0])
        if m and m.group(1):
            reqs[m.group(1).lower()] = m.group(2).strip()
    ci = open(os.path.join(root, '.github', 'workflows', 'checks.yml'), encoding='utf-8').read()
    m = re.search(r'ruff==([0-9.]+)', ci)
    return {'sjasmplus': js('tools', 'sjasmplus', 'pin.json')['version'], 'zx0': js('tools', 'zx0', 'pin.json')['commit'][:7],
            'requirements': reqs, 'ruff_ci': m and m.group(1)}


def spec_ok(spec, got):
    """spec like '>=3.10,<3.11' or '==1.2' (comma separated); got: version text."""
    for part in [p for p in spec.split(',') if p.strip()]:
        m = re.match(r'\s*(==|>=|<=|<|>)\s*([0-9][0-9A-Za-z.]*)', part)
        if not m:
            return False
        a, b = _num(got), _num(m.group(2))
        if not {'==': a == b, '>=': a >= b, '<=': a <= b, '<': a < b, '>': a > b}[m.group(1)]:
            return False
    return True


def _run(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
        return (r.stdout + ' ' + r.stderr).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def _can_run(path):
    """False for a file that exists but carries no run permission (a download or an archive that lost it); True otherwise."""
    return not os.path.isfile(path) or sys.platform == 'win32' or os.access(path, os.X_OK)


class Env:
    """What the machine offers; replaced in the self-check by planted answers."""
    def __init__(self, which=shutil.which, run=_run, dist=md.version, py=sys.version_info[:3], environ=os.environ, root=ROOT, platform=None,
                 can_run=_can_run):
        self.which, self.run, self.dist, self.py, self.environ, self.root = which, run, dist, py, environ, root
        self.can_run = can_run
        self.platform = platform or platform_key()


def platform_key():
    return {'win32': 'windows', 'darwin': 'macos'}.get(sys.platform, 'linux')


def _cache(env):
    return os.path.join(env.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'nexclash')


def _extra_paths(d, env, pins):
    """Where a program may sit besides PATH: $env, and for sjasmplus the only copies the tools use (see evaluate)."""
    out = []
    if d.get('env') and env.environ.get(d['env']):
        out.append(env.environ[d['env']])
    if d['id'] == 'sjasmplus':
        out += [os.path.join(env.root, 'tools', 'sjasmplus', 'sjasmplus-%s-linux-x86_64' % pins['sjasmplus']),
                os.path.join(_cache(env), 'sjasmplus-' + pins['sjasmplus'], 'sjasmplus'),
                os.path.join(_cache(env), 'sjasmplus-' + pins['sjasmplus'], 'sjasmplus.exe')]
    return [p for p in out if os.path.isfile(p)]


def _zx0_state(env, pins):
    """What nexclash.nxcout.zx0_dir() can use: a `zx0` in $NXC_ZX0_DIR or the cache, else it can BUILD one (a C compiler,
    or on Windows the downloaded tools/zx0/zx0.exe). It never looks on PATH. -> (state, note)"""
    here = [os.path.join(env.environ['NXC_ZX0_DIR'], 'zx0')] if env.environ.get('NXC_ZX0_DIR') else []
    here.append(os.path.join(_cache(env), 'zx0-' + pins['zx0'], 'zx0'))
    for p in here:
        if os.path.isfile(p):
            return 'present', 'ready: ' + p
    if env.platform == 'windows':
        if os.path.isfile(os.path.join(env.root, 'tools', 'zx0', 'zx0.exe')):
            return 'present', 'tools/zx0/zx0.exe will be copied on first use'
    else:
        cc = [c for c in (env.environ.get('CC'), 'cc', 'gcc', 'clang') if c and env.which(c)]
        if cc:
            return 'present', 'no built copy yet; %s builds tools/zx0 on first use' % cc[0]
    return 'missing', None


def evaluate(d, env, pins):
    """-> (state, found): state is present / missing / wrong-version. found: version text or a note."""
    k = d['kind']
    if k == 'python':
        got = '%d.%d.%d' % tuple(env.py)
        return ('present' if _num(got) >= _num(d['min']) else 'wrong-version'), got
    if k == 'pip':
        try:
            got = env.dist(d['dist'])
        except md.PackageNotFoundError:
            return 'missing', None
        spec = ('==' + d['pin']) if d.get('pin') else pins['requirements'].get(d['dist'].lower(), '')
        return ('present' if spec_ok(spec, got) else 'wrong-version'), got
    if d['id'] == 'zx0':
        return _zx0_state(env, pins)
    # sjasmplus: sjasm.py takes the bundled binary, $NEXCLASH_SJASMPLUS, a copy on PATH or the cache, each only at the pinned version
    on_path = [p for e in d['exes'] for p in [env.which(e)] if p and d['id'] != 'zx0']
    paths = on_path + _extra_paths(d, env, pins)
    if not paths:
        return 'missing', None
    blocked = [p for p in paths if not env.can_run(p)]
    paths = [p for p in paths if p not in blocked]
    if not paths:                       # found, but it will not start: say why, not "unknown version"
        return 'wrong-version', ('%s is there but has no run permission, so it cannot start. The user can allow it with '
                                 '`chmod +x %s` (their own call; on a mounted or downloaded copy that stays refused, put a copy in a normal folder)'
                                 % (blocked[0], blocked[0]))
    exe = paths[0]
    want = d.get('want', 'any')
    if not d.get('vargs'):
        return 'present', 'found (version not asked)'
    out = env.run([exe] + d['vargs']) or ''
    m = re.search(r'(\d+(?:\.\d+)+)', out)
    got = m.group(1) if m else None
    if want.startswith('exact:'):
        for p in paths:                                             # a pinned tool: any copy that reports it
            o = env.run([p] + d['vargs']) or ''
            mm = re.search(r'(\d+(?:\.\d+)+)', o)
            if mm and mm.group(1) == want[6:]:
                return 'present', mm.group(1)
        return 'wrong-version', got or 'unknown'
    return 'present', got or 'found'


def install_line(d):
    inst = d['install']
    cmd = inst.get(platform_key()) or inst.get('all') or ''
    note = ''
    if platform_key() in d.get('adminplat', []):
        note = ' (needs administrator rights: the user runs it)'
    elif platform_key() in d.get('manual', []) or (not inst.get(platform_key()) and 'all' in inst and d.get('manual')):
        note = ' (manual download or install: the user does it, or says yes to the agent downloading it)'
    return cmd + note


def report(use, env=None, deps=None):
    env, deps = env or Env(), deps or load()
    pins = _pins(env.root)
    rows = []
    for d in deps:
        need = d['use'][use]
        if need == '-':
            continue
        state, found = evaluate(d, env, pins)
        spec = ('==' + d['pin']) if d.get('pin') else pins['requirements'].get(d['dist'].lower(), '') if d['kind'] == 'pip' else d['version']
        rows.append({'name': d['name'], 'need': need, 'state': state, 'found': found, 'wanted': spec, 'licence': d['licence'],
                     'source': d['source'], 'verified': d['verified'], 'install': install_line(d), 'buys': d['buys']})
    return rows


def exit_code(rows):
    return 1 if any(r['need'] == 'required' and r['state'] != 'present' for r in rows) else 0


OPTIONAL_DOC = 'docs/DEPENDENCIES_OPTIONAL.md'
ROW_MAX = 700          # characters a row of the optional page may take: the page grows by rows, so the limit is per row


def is_core(d):
    """Needed for some use (the main page); the rest are optional tools (their own page, which has no page budget)."""
    return 'required' in d['use'].values()


def table(deps=None, root=ROOT, part=None):
    """part: None = every row, 'core' = rows some use requires, 'optional' = the rest."""
    deps, pins = deps or load(root), _pins(root)
    deps = [d for d in deps if part is None or is_core(d) == (part == 'core')]
    head = ('| Name | For | convert / build / maintain | Version | Licence | Author | Source | Install |\n'
            '|---|---|---|---|---|---|---|---|\n')
    out = []
    for d in deps:
        if d['kind'] == 'pip':
            ver = ('==' + d['pin']) if d.get('pin') else pins['requirements'].get(d['dist'].lower(), '')
        else:
            ver = d['version']
        inst = d['install']
        ins = inst['all'] if 'all' in inst else '; '.join('%s: %s' % (p.capitalize(), inst[p]) for p in ('windows', 'macos', 'linux') if p in inst)
        extra = ' Bundled: %s.' % d['vendored'] if d.get('vendored') else ''
        nv = '' if d['verified'] else ' (not verified)'
        out.append('| %s | %s.%s | %s | %s | %s | %s | %s | %s |' % (
            d['name'], d['buys'], extra, ' / '.join(d['use'][u] for u in USES), ver, d['licence'], d['author'],
            d['source'] + nv, ins))
    return head + '\n'.join(out) + '\n'


def table_problems(root=ROOT, text=None):
    """DEPENDENCIES.md between the markers equals the generated table."""
    text = text if text is not None else open(os.path.join(root, 'docs', 'DEPENDENCIES.md'), encoding='utf-8').read()
    if BEGIN not in text or END not in text:
        return ['DEPENDENCIES.md has no %s / %s markers' % (BEGIN, END)]
    got = text.split(BEGIN, 1)[1].split(END, 1)[0].strip()
    bad = [] if got == table(root=root, part='core').strip() else ['docs/DEPENDENCIES.md table differs from docs/dependencies.json (regenerate: python tools/depcheck.py --table core)']
    try:
        opt = open(os.path.join(root, OPTIONAL_DOC), encoding='utf-8').read()
    except OSError:
        return bad + ['%s is missing' % OPTIONAL_DOC]
    want = table(root=root, part='optional').strip()
    if BEGIN not in opt or END not in opt or opt.split(BEGIN, 1)[1].split(END, 1)[0].strip() != want:
        bad.append('%s table differs from docs/dependencies.json (regenerate: python tools/depcheck.py --table optional)' % OPTIONAL_DOC)
    bad += ['%s: the row of %s is %d characters, over %d: shorten its text in docs/dependencies.json' % (
        OPTIONAL_DOC, r.split('|')[1].strip(), len(r), ROW_MAX) for r in want.splitlines()[2:] if len(r) > ROW_MAX]
    return bad


SOFTWARE_DOC = 'docs/SOFTWARE.md'
SOFTWARE_USES = {'## To patch a game': 'convert', '## To try it without a Next': 'convert', '## To add or check games': 'build'}


def software_problems(root=ROOT, text=None, deps=None):
    """The readers' list (docs/SOFTWARE.md, hand-written) against dependencies.json: every item has one row in a section of
    SOFTWARE_USES, with its version number and source link, and says "must" first exactly when that use requires it."""
    try:
        text = text if text is not None else open(os.path.join(root, SOFTWARE_DOC), encoding='utf-8').read()
    except OSError:
        return ['%s is missing' % SOFTWARE_DOC]
    rows, use = {}, None
    for line in text.splitlines():
        if line.startswith('## '):
            use = SOFTWARE_USES.get(line.strip())
        elif use and line.startswith('| '):
            c = [x.strip() for x in line.strip().strip('|').split('|')]
            rows.setdefault(c[0], []).append((use, c))
    bad, reqs = [], _pins(root)['requirements']
    for d in deps or load(root):
        got = rows.get(d['name'], [])
        if len(got) != 1 or len(got[0][1]) != 5:
            bad.append('%s: %s needs one row of 5 cells, has %d' % (SOFTWARE_DOC, d['name'], len(got)))
            continue
        use, (_, _, need, version, where) = got[0]
        spec = d.get('pin') or (reqs.get(d['dist'].lower(), '') if d['kind'] == 'pip' else d['version'])
        num = re.search(r'\d+(?:\.\d+)+|\d+|commit \w+', spec)
        if num and not re.search(r'(?<![\w.])%s(?![\w]|\.\d)' % re.escape(num.group()), version):
            bad.append('%s: %s: version "%s" does not name %s' % (SOFTWARE_DOC, d['name'], version, num.group()))
        if d['source'].startswith('http') and d['source'] not in where:
            bad.append('%s: %s: link differs from %s' % (SOFTWARE_DOC, d['name'], d['source']))
        if (need.split()[0].strip(',;') == 'must') != (d['use'][use] == 'required'):
            bad.append('%s: %s: "%s", but %s for %s in dependencies.json' % (SOFTWARE_DOC, d['name'], need, d['use'][use], use))
    return bad


def pin_problems(root=ROOT, deps=None):
    """The JSON and the pins agree: every requirements.txt package listed, ruff = CI pin, sjasmplus/ZX0 pins, no unverified claim hidden."""
    deps, pins, bad = deps or load(root), _pins(root), []
    listed = {d['dist'].lower() for d in deps if d['kind'] == 'pip' and not d.get('pin')}
    for r in pins['requirements']:
        if r not in listed:
            bad.append('requirements.txt names %s, not listed in dependencies.json' % r)
    for r in listed - set(pins['requirements']):
        bad.append('%s listed without a requirements.txt line' % r)
    for d in deps:
        if d['id'] == 'ruff' and d.get('pin') != pins['ruff_ci']:
            bad.append('ruff pin %s differs from checks.yml %s' % (d.get('pin'), pins['ruff_ci']))
        if d['id'] == 'sjasmplus' and d['want'] != 'exact:' + pins['sjasmplus']:
            bad.append('sjasmplus want differs from tools/sjasmplus/pin.json')
        if d['id'] == 'sjasmplus' and pins['sjasmplus'] not in d['version']:
            bad.append('sjasmplus version text differs from pin.json')
        if d['id'] == 'zx0' and pins['zx0'] not in d['version']:
            bad.append('ZX0 version text differs from tools/zx0/pin.json')
        if not d['verified'] and 'not verified' not in (d['licence'] + d['author'] + d['source'] + d['install'].get('all', '')):
            bad.append('%s is unverified but says nothing about it' % d['name'])
        for u in USES:
            if d['use'].get(u) not in ('required', 'optional', '-'):
                bad.append('%s: bad use %s' % (d['name'], u))
    return bad


def selfcheck():
    bad = pin_problems() + table_problems() + software_problems()
    deps = load()
    # planted drift: a changed table cell and a changed pin must both be found
    t = open(os.path.join(ROOT, 'docs', 'DEPENDENCIES.md'), encoding='utf-8').read()
    if not table_problems(text=t.replace('| SkoolKit |', '| SkoolKat |')):
        bad.append('planted table drift not found')
    s = open(os.path.join(ROOT, SOFTWARE_DOC), encoding='utf-8').read()
    for old, new in (('| git |', '| got |'), ('| 1.24.0 exactly |', '| 1.24.1 exactly |'), ('https://skoolkit.ca', 'https://example.org'),
                     ('| runs everything | must |', '| runs everything | optional |')):
        if old not in s or not software_problems(text=s.replace(old, new)):
            bad.append('planted fault in %s not found: %s' % (SOFTWARE_DOC, new))
    planted = [dict(d, pin='0.0.1') if d['id'] == 'ruff' else d for d in deps]
    if not pin_problems(deps=planted):
        bad.append('planted ruff pin drift not found')
    # planted machine: a missing program, a wrong version, a missing and a wrong package, a good program
    good = dict(id='good', name='good', kind='program', exes=['goodtool'], vargs=['--version'], want='exact:9.9.9')
    fake = lambda name: '/x/' + name if name in ('goodtool', 'oldtool') else None
    ver = lambda cmd: 'tool 9.9.9' if cmd[0].endswith('goodtool') else 'tool 0.0.1'
    env = Env(which=fake, run=ver, dist=lambda n: {'skoolkit': '10.1', 'pillow': '99.0'}.get(n.lower()) or (_ for _ in ()).throw(md.PackageNotFoundError(n)),
              py=(3, 9, 1), environ={}, root=ROOT)
    pins = _pins()
    for what, d, want in (('good program', good, 'present'), ('missing program', dict(good, exes=['no-such-tool']), 'missing'),
                          ('wrong version', dict(good, exes=['oldtool']), 'wrong-version'),
                          ('missing package', dict(kind='pip', dist='numpy', **{k: good[k] for k in ('id', 'name')}), 'missing'),
                          ('wrong package version', dict(kind='pip', dist='skoolkit', **{k: good[k] for k in ('id', 'name')}), 'wrong-version'),
                          ('good package', dict(kind='pip', dist='Pillow', **{k: good[k] for k in ('id', 'name')}), 'present'),
                          ('old python', dict(kind='python', min='3.10', id='python', name='Python'), 'wrong-version')):
        got = evaluate(d, env, pins)[0]
        if got != want:
            bad.append('%s: %s, wanted %s' % (what, got, want))
    ok = lambda s: [{'need': 'required', 'state': s}]
    for rows, want in ((ok('present'), 0), (ok('missing'), 1), (ok('wrong-version'), 1), ([{'need': 'optional', 'state': 'missing'}], 0)):
        if exit_code(rows) != want:
            bad.append('exit code for %s' % rows)
    rows = report('build', env=env)                                  # planted machine: required items missing -> exit 1, each has a command
    if exit_code(rows) != 1 or any(not r['install'] for r in rows if r['state'] != 'present'):
        bad.append('report on a planted machine')
    zenv = lambda **k: Env(which=lambda n: '/x/' + n if n == 'gcc' else None, environ=k.pop('environ', {'XDG_CACHE_HOME': '/nonexistent'}),
                           root='/nonexistent', **k)
    zx = next(d for d in deps if d['id'] == 'zx0')
    if evaluate(zx, zenv(platform='linux'), pins)[0] != 'present' or evaluate(zx, Env(which=lambda n: None, environ={'XDG_CACHE_HOME': '/nonexistent'}, root='/nonexistent', platform='linux'), pins)[0] != 'missing':
        bad.append('zx0: a C compiler must make it present and no compiler missing')
    if evaluate(zx, Env(which=lambda n: '/x/zx0' if n == 'zx0' else None, environ={'XDG_CACHE_HOME': '/nonexistent'}, root='/nonexistent', platform='linux'), pins)[0] != 'missing':
        bad.append('zx0: a copy on PATH alone must not count (nxcout never looks there)')
    if evaluate(zx, zenv(platform='windows'), pins)[0] != 'missing':
        bad.append('zx0: a C compiler without tools/zx0/zx0.exe is no route on Windows')
    sj = next(d for d in deps if d['id'] == 'sjasmplus')
    for ver, want in (('1.24.0', 'present'), ('1.23.0', 'wrong-version')):
        got = evaluate(sj, Env(which=lambda n: '/x/sjasmplus', run=lambda c: 'SjASMPlus Z80 Cross-Assembler v' + ver, environ={'XDG_CACHE_HOME': '/nonexistent'}, root='/nonexistent'), pins)[0]
        if got != want:
            bad.append('sjasmplus: a PATH copy of %s must be %s (sjasm.py accepts the pinned version there), got %s' % (ver, want, got))
    st13, why13 = evaluate(sj, Env(which=lambda n: '/x/sjasmplus', run=lambda c: None, can_run=lambda p: False,
                                   environ={'XDG_CACHE_HOME': '/nonexistent'}, root='/nonexistent'), pins)
    if st13 == 'present' or 'run permission' not in (why13 or '') or 'chmod +x /x/sjasmplus' not in why13:
        bad.append('sjasmplus without a run permission must say so and name the command, got %s %s' % (st13, why13))
    import tempfile
    with tempfile.TemporaryDirectory() as td13:                     # the real test: a plain file is not executable on POSIX
        f13 = os.path.join(td13, 'sjasmplus')
        open(f13, 'w').close()
        if sys.platform != 'win32':
            os.chmod(f13, 0o644)
            if _can_run(f13):
                bad.append('_can_run: a file without the execute bit counted as runnable')
            os.chmod(f13, 0o755)
        if not _can_run(f13) or not _can_run(os.path.join(td13, 'absent')):
            bad.append('_can_run: a runnable (or absent) path was refused')
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'sjasmplus'))
    import sjasm
    bad += sjasm.selfcheck()                                         # sjasm.py: no build unless allowed, PATH copy of the pinned version
    if sj['use']['build'] != 'required' or not any(r['name'] == 'sjasmplus' and r['need'] == 'required' for r in report('build', env=env)):
        bad.append('sjasmplus must be required for build')
    if any(r['need'] == '-' for r in report('convert', env=env)) or {r['name'] for r in report('convert', env=env)} & {'git'}:
        bad.append('convert lists a use it does not need')
    nothing = Env(which=lambda n: None, environ={'XDG_CACHE_HOME': '/nonexistent'}, root=ROOT, platform='linux')
    for use, env_, want in (('convert', nothing, ['zx0']), ('build', nothing, ['overspec', 'jnext', 'jnext']), ('convert', zenv(platform='linux'), []),
                            ('build', Env(which=lambda n: '/x/' + n if n == 'OverSpec' else None, environ={}, root=ROOT), ['jnext'])):
        got = [d['id'] for _, items in not_yet(use, env_ if env_.root == ROOT else Env(which=env_.which, environ=env_.environ, root=ROOT, platform='linux'))
               for d in items]
        if got != want:
            bad.append('what %s cannot do yet: %s, wanted %s' % (use, got, want))
    with tempfile.TemporaryDirectory() as td13:                     # an old folder of a stopped run is counted, today's is not
        os.mkdir(os.path.join(td13, 'nexclash_survey_ab12cd34'))
        if leftover_line(td13) is not None:
            bad.append('a temporary folder of today counted as old')
        os.utime(os.path.join(td13, 'nexclash_survey_ab12cd34'), (1, 1))
        if 'stopped runs: 1,' not in (leftover_line(td13) or '') or 'nexclash.leftovers' not in leftover_line(td13):
            bad.append('an old temporary folder is not named: %s' % leftover_line(td13))
    return bad


def main(argv):
    if '--selfcheck' in argv:
        bad = selfcheck()
        print('depcheck selfcheck: %s' % ('PASS' if not bad else 'FAIL'))
        for b in bad:
            print('  ' + b)
        return 1 if bad else 0
    if '--table' in argv:
        nxt = argv[argv.index('--table') + 1:argv.index('--table') + 2]
        sys.stdout.write(table(part=nxt[0] if nxt and nxt[0] in ('core', 'optional') else None))
        return 0
    if '--help' in argv or '-h' in argv:
        print(__doc__)
        return 0
    use = argv[argv.index('--for') + 1] if '--for' in argv and argv.index('--for') + 1 < len(argv) else 'convert'
    for a in argv:
        if a.startswith('--for='):
            use = a[6:]
    if use not in USES:
        print('--for takes one of: ' + ', '.join(USES))
        return 2
    rows = report(use)
    code, open_ = exit_code(rows), not_yet(use, Env())
    if '--json' in argv:
        print(json.dumps({'for': use, 'ok': code == 0, 'platform': platform_key(), 'items': rows,
                          'not_yet': [{'what': what, 'one_of': [d['name'] for d in items]} for what, items in open_]}, indent=1))
        return code
    for grp in ('required', 'optional'):
        if grp == 'optional' and '--all' not in argv:
            hid = [r for r in rows if r['need'] == 'optional']
            miss = sum(r['state'] != 'present' for r in hid)
            print('optional: %d row(s) not shown (%d not installed); `--all` lists them' % (len(hid), miss) if hid else 'optional: none')
            break
        print('%s (for %s):' % (grp, use))
        for r in (x for x in rows if x['need'] == grp):
            print('  %-8s %-30s wanted %-14s found %s' % (r['state'].upper() if r['state'] != 'present' else 'ok', r['name'], r['wanted'] or 'any', r['found'] or '-'))
            if r['state'] != 'present':
                print('           licence %s; source %s%s' % (r['licence'], r['source'], '' if r['verified'] else ' [not verified]'))
                print('           install: %s' % r['install'])
                if grp == 'optional':
                    print('           buys: %s' % r['buys'])
    for what, items in open_:
        print('NOT YET: %s. It needs %s:' % (what, ' or '.join(d['name'] for d in items)))
        for d in items:
            print('  %s: %s' % (d['name'], install_line(d)))
    old = leftover_line()
    if old:
        print(old)
    print('depcheck: %s%s' % ('PASS' if code == 0 else 'FAIL (a required item is missing or the wrong version)', ' (but see NOT YET)' if open_ and not code else ''))
    return code


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
