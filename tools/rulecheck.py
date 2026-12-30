#!/usr/bin/env python3
"""Portability and call-shape rules over the whole tree (a few seconds, no game data).

Each rule exists because the fault reached main once and was only found by running a game:

  fork      a process pool forced to 'fork' (get_context('fork') / set_start_method('fork')): it does not exist on
            Windows. Write `'fork' if 'fork' in multiprocessing.get_all_start_methods() else 'spawn'`, or 'spawn'.
  sjasm     sjasm.bundled() called directly: it is the Linux binary only. Use sjasm.find() (tools/sjasmplus/sjasm.py).
  sjasmrun  [sjasm.find(), ...] built by hand: a Windows path reaches sjasmplus with backslashes, it warns, and builds
            that treat a warning as an error fail on Windows only. Use sjasm.run([...]) (forward-slash paths).
  tempfile  NamedTemporaryFile without delete=False: Windows cannot reopen the file by name while it is open.
            Use tempfile.TemporaryDirectory, or delete=False and remove the file yourself.
  import    `from .module import name` / `module.name` where the nexclash module or the name does not exist.
  call      a call to a nexclash module's function that its signature refuses (too many arguments, an unknown
            keyword, a required one missing). Only calls through a plain import are judged; a name the file
            rebinds, a module with `import *`, globals() or __getattr__, and calls with * / ** are left alone.
  nxc api   nexclash/nxc.py is the NXC project's file, copied in. docs/nxc_api.json pins the signature of each of
            its public functions; a difference fails and lists that function's callers. Read every caller, then
            run `python tools/rulecheck.py --accept-nxc`. A changed signature is what a copy with a changed meaning
            looked like on 2026-12-06 (four games stopped building); a change of meaning behind an unchanged
            signature is not visible here.
  loop      nexclash/loopcheck.py's CI part (docs/loop_open.json shrink-only): an engine that makes a tape start (TAP1)
            defines delivery_tests; each shipped .nxc in docs/nxc_shipped.json is a build of main or names its open
            engine PR; the workflow holds the merge guard and the Windows job.

  feature   a game's `- New feature:` line no .nxc can hold (nexclash/newfeat.py: over 60 characters, not ASCII...).

  credit    a github.com / gitlab.com / itch.io link whose owner is not on ALLOWED_OWNERS (the toolkit's own
            dependencies, the Next hardware docs and the NXC loader), or an attribution phrase ("disassembly by
            Name", "ported by Name", "port by Name", "reverse-engineered by Name"), in any tracked text file
            except CREDITS.md. Sources, authors and links of supplied disassemblies, ports and demos are named
            in CREDITS.md and nowhere else; write "a published disassembly" elsewhere. A new dependency
            owner is added to ALLOWED_OWNERS together with its row in docs/DEPENDENCIES*.md.

KNOWN holds the hits that existed when a rule was made: (rule, file) -> how many. It only shrinks: a file with fewer
hits than listed fails until its line is lowered or removed, and a line is never added - fix the new code.

    python tools/rulecheck.py              # exit 1 on a hit outside KNOWN, or a stale KNOWN line
    python tools/rulecheck.py --selfcheck  # planted faults: every rule catches its own and passes the clean form
    python tools/rulecheck.py --accept-nxc # rewrite docs/nxc_api.json from nexclash/nxc.py
"""
import ast
import gc
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PIN = os.path.join('docs', 'nxc_api.json')
SJASM_OK = ('tools/setup_check.py', 'tools/sjasmplus/')     # the probe and the finder itself
POOL_STARTERS = ('get_context', 'set_start_method')
KNOWN = {}

CREDITS = 'CREDITS.md'
ALLOWED_OWNERS = {'bleughb', 'jattree', 'einar-saukas', 'z00m128', 'python-pillow', 'numpy', 'python-jsonschema',
                  'tox-dev', 'cli', 'astral-sh', 'jorgegv', 'tomaz', 'avlixa', 'zxdb', 'owner', 'mdf200',
                  'SpectrumNext', 'frno7', 'cspect'}
_LINK = re.compile(r'(?:github\.com|gitlab\.com|[A-Za-z0-9-]+\.itch\.io|[A-Za-z0-9-]+\.github\.io)[/:]?([A-Za-z0-9_.-]*)')
_ATTR = re.compile(r'\b(?:disassembl(?:y|ed)|reverse[- ]engineer(?:ed|ing)|ported|port|decompil(?:ation|ed))\s+by\s+'
                   r'(?:[A-Z@][A-Za-z0-9_-]+)')
_HOSTS = ('github.com', 'gitlab.com', '.itch.io', '.github.io')      # every _LINK holds one of them
_TEXT = ('.md', '.py', '.json', '.asm', '.inc', '.txt', '.csv', '.yml', '.yaml', '.bat', '.cfg', '.toml')


def credit_hits(files):
    """files: {relative path: text}. -> [(rule, path, line, message)] for named sources outside CREDITS.md."""
    out = []
    for rel, text in sorted(files.items()):
        if rel in (CREDITS, 'tools/rulecheck.py') or rel.startswith('THIRD-PARTY-NOTICES'):
            continue
        if not any(x in text for x in _HOSTS) and not _ATTR.search(text):
            continue                                    # no line of it can hold a hit
        for n, line in enumerate(text.split('\n'), 1):
            for m in _LINK.finditer(line):
                if m.group(1) and m.group(1) not in ALLOWED_OWNERS:
                    out.append(('credit', rel, n, 'a link to %r: name sources in %s only (a game\'s pull request may add its line there)' % (m.group(0)[:60], CREDITS)))
            m = _ATTR.search(line)
            if m:
                out.append(('credit', rel, n, 'an attribution (%r): name sources in %s only' % (m.group(0)[:40], CREDITS)))
    return out


def _tracked_text(root):
    """{relative path: text} of the tracked text files (git ls-files; the whole tree without git)."""
    try:
        names = subprocess.check_output(['git', 'ls-files'], cwd=root, text=True, stderr=subprocess.DEVNULL).split('\n')
    except (OSError, subprocess.CalledProcessError):
        names = [os.path.relpath(os.path.join(dp, f), root).replace(os.sep, '/')
                 for dp, dn, fn in os.walk(root) if '.git' not in dp for f in fn]
    out = {}
    for rel in names:
        if rel.endswith(_TEXT):
            try:
                out[rel] = open(os.path.join(root, rel), encoding='utf-8').read()
            except (OSError, UnicodeDecodeError):
                pass
    return out


def _sources(root):
    """{relative path: source} of the tree's own Python: the top level, nexclash/ and tools/."""
    out = {}
    for base in ('', 'nexclash', 'tools'):
        d = os.path.join(root, base)
        if not os.path.isdir(d):
            continue
        for dp, dn, fn in os.walk(d):
            dn[:] = [] if not base else [x for x in dn if x != '__pycache__']
            for f in fn:
                if f.endswith('.py'):
                    p = os.path.join(dp, f)
                    out[os.path.relpath(p, root).replace(os.sep, '/')] = open(p, encoding='utf-8').read()
    return out


def _called(call):
    f = call.func
    return f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None


def _const(node, value):
    return isinstance(node, ast.Constant) and node.value == value


def local_rules(rel, tree):
    """fork, sjasm, sjasmrun, tempfile -> [(rule, rel, line, message)]"""
    out = []
    for x in ast.walk(tree):
        if isinstance(x, ast.List) and x.elts and isinstance(x.elts[0], ast.Call) and _called(x.elts[0]) == 'find' \
                and isinstance(x.elts[0].func, ast.Attribute) and isinstance(x.elts[0].func.value, ast.Name) \
                and x.elts[0].func.value.id == 'sjasm' and not rel.startswith(SJASM_OK):
            out.append(('sjasmrun', rel, x.lineno, '[sjasm.find(), ...]: Windows paths keep backslashes, use sjasm.run([...])'))
        if not isinstance(x, ast.Call):
            continue
        name = _called(x)
        if name in POOL_STARTERS and (x.args and _const(x.args[0], 'fork')
                                      or any(k.arg == 'method' and _const(k.value, 'fork') for k in x.keywords)):
            out.append(('fork', rel, x.lineno, "%s('fork'): no fork on Windows" % name))
        elif name == 'bundled' and isinstance(x.func, ast.Attribute) and isinstance(x.func.value, ast.Name) \
                and x.func.value.id == 'sjasm' and not rel.startswith(SJASM_OK):
            out.append(('sjasm', rel, x.lineno, 'sjasm.bundled(): the Linux binary only, use sjasm.find()'))
        elif name == 'NamedTemporaryFile' and not any(k.arg == 'delete' and _const(k.value, False) for k in x.keywords):
            out.append(('tempfile', rel, x.lineno, 'NamedTemporaryFile without delete=False: not reopenable on Windows'))
    return out


def _module_facts(tree, src):
    """-> (top-level names, {function: its arguments}, opaque: its names cannot be listed)"""
    names, sigs, opaque = set(), {}, 'globals()' in src or '__getattr__' in src
    for n in tree.body:
        for x in (ast.walk(n) if isinstance(n, (ast.If, ast.Try, ast.With, ast.For, ast.While)) else [n]):
            if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef)):
                names.add(x.name)
                if n is x:
                    sigs[x.name] = x.args
            elif isinstance(x, ast.ClassDef):
                names.add(x.name)
            elif isinstance(x, (ast.Import, ast.ImportFrom)):
                for a in x.names:
                    opaque = opaque or a.name == '*'
                    names.add((a.asname or a.name).split('.')[0])
            else:                                           # anything else that binds a name at the top level
                names.update(y.id for y in ast.walk(x) if isinstance(y, ast.Name) and isinstance(y.ctx, ast.Store))
    return names, sigs, opaque


def call_problem(a, call):
    """Why the signature `a` refuses `call`, or None."""
    if any(isinstance(x, ast.Starred) for x in call.args) or any(k.arg is None for k in call.keywords):
        return None
    posonly = [x.arg for x in a.posonlyargs]
    pos = posonly + [x.arg for x in a.args]
    required = pos[:len(pos) - len(a.defaults)]
    kwonly = [x.arg for x in a.kwonlyargs]
    required += [x.arg for x, d in zip(a.kwonlyargs, a.kw_defaults) if d is None]
    n = len(call.args)
    if n > len(pos) and not a.vararg:
        return '%d positional arguments, it takes %d' % (n, len(pos))
    bound = set(pos[:n])
    for k in call.keywords:
        if k.arg in bound:
            return 'two values for %s' % k.arg
        if (k.arg not in pos and k.arg not in kwonly or k.arg in posonly) and not a.kwarg:
            return 'no keyword %s' % k.arg
    missing = [r for r in required if r not in bound | {k.arg for k in call.keywords}]
    return 'missing %s' % ', '.join(missing) if missing else None


def package_rules(sources, local=None):
    """import, call over the nexclash package -> ([(rule, rel, line, message)], {nxc function: [caller 'rel:line']})"""
    # one syntax tree at a time: all of them together took 8 GB at 3,000 games
    mods = {rel[len('nexclash/'):-3] for rel in sources if rel.startswith('nexclash/') and rel.count('/') == 1}
    # What a file says by itself, and what it uses of the package, are remembered between runs (nexclash/factcache.py): the first
    # by its text, the second by its text and the names and signatures of every module whose name stands in it.
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import factcache
    store = factcache.Store('rulecheck', os.path.abspath(__file__))

    def alone(rel, src):
        t = ast.parse(src, rel)
        names, sigs, opaque = _module_facts(t, src)
        return {'local': local_rules(rel, t), 'names': sorted(names), 'sigs': {k: ast.unparse(a) for k, a in sigs.items()}, 'opaque': bool(opaque)}

    facts, marks = {}, {}
    for rel, src in sorted(sources.items()):
        m = rel[len('nexclash/'):-3]
        if local is not None or m in mods:
            a = store.get(lambda: alone(rel, src), 'alone', rel, src)
            if local is not None:
                local += [tuple(x) for x in a['local']]
            if rel == 'nexclash/%s.py' % m and m in mods:
                facts[m] = (set(a['names']), _Sigs(a['sigs']), a['opaque'])
                marks[m] = factcache.digest(json.dumps([a['names'], a['sigs'], a['opaque']], sort_keys=True))
    out, nxc_callers = [], {}
    for rel, src in sorted(sources.items()):
        if 'nexclash' not in src and not rel.startswith('nexclash/'):
            continue                                        # it imports nothing of the package
        seen = sorted((set(re.findall(r'\w+', src)) | {'__init__'}) & mods)
        o, callers = store.get(lambda: _uses(rel, src, mods, facts), 'uses', rel, src, json.dumps([(m, marks[m]) for m in seen]))
        out += [tuple(x) for x in o]
        for fn, at in callers.items():
            nxc_callers.setdefault(fn, []).extend(at)
    return out, nxc_callers


class _Sigs(dict):
    """{function: its signature as text}, given as ast.arguments."""
    def __getitem__(self, k):
        return ast.parse('def f(%s): 0' % dict.__getitem__(self, k)).body[0].args


def _uses(rel, src, mods, facts):
    """One file's part of package_rules(): (its hits, {nxc function: [caller]})."""
    out, nxc_callers = [], {}

    def has(m, name):
        return facts[m][2] or name in facts[m][0] or name in mods

    t = ast.parse(src, rel)
    inpkg = rel.startswith('nexclash/') and rel.count('/') == 1
    alias, direct = {}, {}                              # local name -> {module} / {(module, function)}
    for x in ast.walk(t):
        if isinstance(x, ast.ImportFrom):
            whole = x.module if x.level == 0 else ('nexclash.' + x.module if x.module else 'nexclash')
            if not (whole == 'nexclash' or whole.startswith('nexclash.')) or (x.level and not inpkg) or x.level > 1:
                continue
            m = whole.split('.')[1] if '.' in whole else None
            for a in x.names:
                if a.name == '*':
                    continue
                if m is None:
                    if a.name in mods:
                        alias.setdefault(a.asname or a.name, set()).add(a.name)
                    elif not has('__init__', a.name) if '__init__' in mods else True:
                        out.append(('import', rel, x.lineno, 'from nexclash import %s: no such module' % a.name))
                elif m not in mods:
                    out.append(('import', rel, x.lineno, 'nexclash.%s: no such module' % m))
                    break
                else:
                    direct.setdefault(a.asname or a.name, set()).add((m, a.name))
                    if not has(m, a.name):
                        out.append(('import', rel, x.lineno, 'nexclash.%s has no %s' % (m, a.name)))
        elif isinstance(x, ast.Import):
            for a in x.names:
                part = a.name.split('.')
                if part[0] == 'nexclash' and len(part) > 1:
                    if part[1] not in mods:
                        out.append(('import', rel, x.lineno, '%s: no such module' % a.name))
                    elif a.asname:
                        alias.setdefault(a.asname, set()).add(part[1])
    rebound = set()                                     # a name the file binds itself may be anything: not judged
    for x in ast.walk(t):
        if isinstance(x, ast.Name) and isinstance(x.ctx, (ast.Store, ast.Del)):
            rebound.add(x.id)
        elif isinstance(x, ast.arg):
            rebound.add(x.arg)
        elif isinstance(x, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            rebound.add(x.name)
    alias = {k: v for k, v in alias.items() if k not in rebound and len(v) == 1}
    direct = {k: v for k, v in direct.items() if k not in rebound and len(v) == 1}
    for x in ast.walk(t):
        if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in alias \
                and isinstance(x.ctx, ast.Load) and not x.attr.startswith('__'):
            m, = alias[x.value.id]
            if not has(m, x.attr):
                out.append(('import', rel, x.lineno, 'nexclash.%s has no %s' % (m, x.attr)))
        if not isinstance(x, ast.Call):
            continue
        f, target = x.func, None
        if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id in alias:
            target = (next(iter(alias[f.value.id])), f.attr)
        elif isinstance(f, ast.Name) and f.id in direct:
            target = next(iter(direct[f.id]))
        if not target:
            continue
        m, fn = target
        if m == 'nxc':
            nxc_callers.setdefault(fn, []).append('%s:%d' % (rel, x.lineno))
        if fn in facts[m][1]:
            why = call_problem(facts[m][1][fn], x)
            if why:
                out.append(('call', rel, x.lineno, 'nexclash.%s.%s: %s' % (m, fn, why)))
    return out, nxc_callers


def nxc_api(src):
    """{public function of nxc.py: its signature as text}"""
    return {n.name: ast.unparse(n.args) for n in ast.parse(src).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith('_')}


def nxc_rule(src, pinned, callers):
    out = []
    now = nxc_api(src)
    for fn in sorted(set(now) | set(pinned)):
        if now.get(fn) == pinned.get(fn) or fn not in pinned:      # a new function has no callers to break
            continue
        used = callers.get(fn, [])
        what = 'is gone' if fn not in now else 'takes (%s), pinned (%s)' % (now[fn], pinned[fn])
        out.append(('nxc api', 'nexclash/nxc.py', 0, '%s %s; %d caller(s)%s' % (
            fn, what, len(used), ': ' + ', '.join(used[:12]) + (' ...' if len(used) > 12 else '') if used else '')))
    return out


def check(sources, pinned):
    hits = []
    more, callers = package_rules(sources, hits)
    hits += more
    if 'nexclash/nxc.py' in sources:
        hits += nxc_rule(sources['nexclash/nxc.py'], pinned, callers)
    return hits


def split_known(hits, known):
    """-> (hits outside `known`, stale lines of `known`, number of known hits still there)"""
    count = {}
    for h in hits:
        count[h[:2]] = count.get(h[:2], 0) + 1
    new = [h for h in hits if count[h[:2]] > known.get(h[:2], 0)]
    stale = ['KNOWN %s %s: %d listed, %d found - lower or remove the line' % (k + (n, count.get(k, 0)))
             for k, n in sorted(known.items()) if count.get(k, 0) < n]
    return new, stale, sum(min(n, count.get(k, 0)) for k, n in known.items())


def _pin(root):
    p = os.path.join(root, PIN)
    return json.load(open(p, encoding='utf-8'))['functions'] if os.path.exists(p) else {}


def selfcheck():
    """Every rule catches its planted fault and passes the clean form. -> [problems]"""
    lib = ('def f(a, b=1, *, c):\n    return a\n\n\ndef g(*a, **k):\n    return a\n\nX = 1\n')
    nxc = 'def apply(data, game=None):\n    return data\n\n\ndef _private(a):\n    return a\n'
    base = {'nexclash/__init__.py': '', 'nexclash/lib.py': lib, 'nexclash/nxc.py': nxc}
    pin = nxc_api(nxc)
    cases = [
        ('fork', "import multiprocessing as mp\nmp.get_context('fork')\n",
         "import multiprocessing as mp\nmp.get_context('fork' if 'fork' in mp.get_all_start_methods() else 'spawn')\n"),
        ('fork', "import multiprocessing\nmultiprocessing.set_start_method(method='fork')\n",
         "import multiprocessing\nmultiprocessing.set_start_method('spawn')\n"),
        ('sjasm', "from tools.sjasmplus import sjasm\nsjasm.bundled()\n", "from tools.sjasmplus import sjasm\nsjasm.find()\n"),
        ('sjasmrun', "import subprocess\nimport sjasm\nsubprocess.run([sjasm.find(), 'a.asm'])\n",
         "import sjasm\nsjasm.run(['a.asm'])\n"),
        ('tempfile', "import tempfile\ntempfile.NamedTemporaryFile(suffix='.z80')\n",
         "import tempfile\ntempfile.NamedTemporaryFile(suffix='.z80', delete=False)\n"),
        ('import', "from .nolib import f\n", "from .lib import f\n"),
        ('import', "from .lib import nothing\n", "from .lib import X\n"),
        ('import', "from . import lib\nlib.nothing\n", "from . import lib\nlib.X\n"),
        ('call', "from .lib import f\nf(1, 2, 3, c=0)\n", "from .lib import f\nf(1, 2, c=0)\n"),
        ('call', "from . import lib\nlib.f(1)\n", "from . import lib\nlib.f(1, c=0)\n"),
        ('call', "from . import lib\nlib.f(1, c=0, d=0)\n", "from . import lib\nlib.g(1, c=0, d=0)\n"),
        ('call', "from .lib import f\nf(1, a=2, c=0)\n", "from .lib import f\n\n\ndef h(f):\n    f(1, a=2, c=0)\n"),
    ]
    bad = []
    for rule, planted, clean in cases:
        got = [h[0] for h in check(dict(base, **{'nexclash/game.py': planted}), pin)]
        if got != [rule]:
            bad.append('rulecheck: planted %s fault gave %r: %r' % (rule, got, planted))
        got = check(dict(base, **{'nexclash/game.py': clean}), pin)
        if got:
            bad.append('rulecheck: the clean %s form is refused: %r' % (rule, got))
    user = {'nexclash/game.py': 'from . import nxc\nnxc.apply(b"", game=1)\n'}
    for change, want in (('def apply(data, game=None, info=None):', 'takes'), ('def other(data):', 'is gone')):
        got = check(dict(base, **user, **{'nexclash/nxc.py': nxc.replace('def apply(data, game=None):', change)}), pin)
        got = [h for h in got if h[0] == 'nxc api']
        if len(got) != 1 or want not in got[0][3] or 'nexclash/game.py:2' not in got[0][3]:
            bad.append('rulecheck: a changed nxc signature (%s) gave %r' % (want, got))
    if check(dict(base, **user, **{'nexclash/nxc.py': nxc + '\n\ndef new(a):\n    return a\n'}), pin):
        bad.append('rulecheck: a new nxc function is refused')
    h = [('fork', 'a.py', 1, ''), ('fork', 'a.py', 2, ''), ('call', 'b.py', 3, '')]
    if split_known(h, {('fork', 'a.py'): 2}) != ([h[2]], [], 2) or split_known(h, {('fork', 'a.py'): 1})[0] != h \
            or len(split_known(h[2:], {('fork', 'a.py'): 2})[1]) != 1:
        bad.append('rulecheck: KNOWN does not shrink-only (a new hit in a listed file, or a stale line, passed)')
    if check(dict(base, **{'tools/setup_check.py': 'from tools.sjasmplus import sjasm\nsjasm.bundled()\n'}), pin):
        bad.append('rulecheck: the setup probe may call sjasm.bundled()')
    for text, want in (('see https://github.com/someone/their-disassembly for it', 1), ('a disassembly by Someone', 1),
                       ('ported by Someone', 1), ('imported by the caller, reported by hand', 0),
                       ('https://github.com/jattree/nxc and github.com/z00m128/sjasmplus', 0),
                       ('a published disassembly', 0)):
        got = len(credit_hits({'docs/x.md': text}))
        if got != want:
            bad.append('rulecheck: planted credit text %r gave %d hit(s), wanted %d' % (text, got, want))
    if credit_hits({CREDITS: 'https://github.com/someone/x disassembly by Someone'}):
        bad.append('rulecheck: %s is refused' % CREDITS)
    return bad


def main(argv):
    if '--selfcheck' in argv:
        bad = selfcheck()
        print('\n'.join(bad) if bad else 'rulecheck selfcheck: OK')
        return 1 if bad else 0
    gc.disable()        # syntax trees hold no cycles, and the collector walks them again and again (at 3,000 games half the time)
    sources = _sources(ROOT)
    if '--accept-nxc' in argv:
        api = nxc_api(sources['nexclash/nxc.py'])
        with open(os.path.join(ROOT, PIN), 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'note': 'Signatures of the public functions of nexclash/nxc.py (tools/rulecheck.py). '
                               'Rewritten by --accept-nxc after every caller was read.',
                       'functions': api}, f, indent=1, sort_keys=True)
            f.write('\n')
        print('pinned %d functions in %s' % (len(api), PIN.replace(os.sep, '/')))
        return 0
    hits, stale, known = split_known(check(sources, _pin(ROOT)) + credit_hits(_tracked_text(ROOT)), KNOWN)
    for rule, rel, line, msg in hits:
        print('FAIL %-8s %s%s: %s' % (rule, rel, ':%d' % line if line else '', msg))
    for line in stale:
        print('FAIL ' + line)
    sys.path.insert(0, ROOT)
    from nexclash import loopcheck
    lines, lb = loopcheck.rules(ROOT)
    from nexclash import newfeat
    feat = newfeat.notes_check(ROOT)
    print('\n'.join(lines + ['FAIL loop     ' + x for x in lb]))
    for x in feat:
        print('FAIL feature  ' + x)
    bad = len(hits) + len(stale) + len(lb) + len(feat)
    print('rulecheck: %s (%d files, %d known hit(s) still open)' % ('%d problem(s)' % bad if bad else 'OK', len(sources), known))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
