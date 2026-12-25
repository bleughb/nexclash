#!/usr/bin/env python3
"""No game takes code from another game: shared code lives in the shared pool (owner rule, 2026-12-03).

A game = a module named in nexclash/engines.py or in docs/records, with its own `<game>_*` modules.
Everything else in nexclash/ is the pool. This check fails when
  - a game's module imports another game's module, or
  - a pool module imports a game's module,
unless the pair is in KNOWN: the imports that existed when the rule was made. KNOWN only shrinks - a pair
that is gone must be removed from it (the check says which), a new pair is never added: move the code to
a pool module (enginekit, nextmodel, shapes, replaytrace, sk, ...) and import it from there.

    python tools/poolcheck.py            # exit 1 on a new pair or a stale KNOWN line
    python tools/poolcheck.py --list     # the pairs found now
"""
import ast
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# importer: the game modules it still takes code from (2026-12-03). Same-family versions of one game are
# listed too (renegade128 <- renegade): one rule, no judgement calls.
KNOWN = {
    'batman': {'green_beret'},                  # PlainPatch
    'batman_layer2': {'green_beret'},
    'cyberun': {'green_beret'},
    'dizzy_series': {'dizzy1', 'tid128_colour'},
    'dizzy_sheets': {'crystal_kingdom_dizzy_sprites', 'dizzy1', 'tid128_colour'},
    'dma_check': {'ikari_warriors'},            # run_to
    'hookprofile': {'ikari_warriors'},
    'identify': {'dizzy5'},
    'jack_the_nipper_2': {'jack_the_nipper'},
    'moley_christmas': {'auf_wiedersehen_monty'},
    'rainbow_dma': {'rainbow_z80n_sky'},
    'rainbow_dma_check': {'rainbow_z80n_sky'},
    'renegade128': {'renegade'},
    'renegade_v12': {'renegade', 'renegade_enh'},
    'simpsons': {'simpsons_single'},
    'simpsons_single': {'simpsons'},
    'simpsons_single_verify': {'simpsons'},
    'tid128_colour': {'tid128_v11'},
    'tid128_v11': {'tid128', 'tid128_colour'},
    'tid_layer2': {'tid128_colour'},
    'wally': {'rainbow'},                       # boot_check (frozen engine, kept unchanged)
    'yolk128': {'dizzy6'},
}


# The build core's generic path (buildcore._game): the Dizzy engines a snapshot no detector accepts is built by.
# Not a KNOWN pair (those are shared code taking from a game): the core calls them by name on purpose, each record
# whose games take that path lists the module (records.py closure), and nothing else may be added here.
GENERIC_PATH = {'buildcore': {'dizzy1', 'dizzy5', 'dizzy6'}}


def games(root=ROOT):
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import enginerows
    names = set(enginerows.names(root))
    names |= {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, 'docs', 'records', '*.json'))}
    return names


def family(mod, names):
    c = [e for e in names if mod == e or mod.startswith(e + '_')]
    return max(c, key=len) if c else None


def _name_arg(node):
    """The module a by-name import gives as a constant ('x', 'nexclash.x', 'nexclash.' + 'x'), else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value[len('nexclash.'):] if node.value.startswith('nexclash.') else node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and _name_arg(node.left) == '' and _name_arg(node.right):
        return _name_arg(node.right)
    return None


def _called(call):
    f = call.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None


def wrappers(trees):
    """Names of the functions that import `'nexclash.' + <their first parameter>` by name (buildcore._game)."""
    out = set()
    for t in trees:
        for fn in ast.walk(t):
            if isinstance(fn, ast.FunctionDef) and fn.args.args:
                p = fn.args.args[0].arg
                if any(_called(c) == 'import_module' and c.args and isinstance(c.args[0], ast.BinOp) and
                       _name_arg(c.args[0].left) == '' and getattr(c.args[0].right, 'id', None) == p
                       for c in ast.walk(fn) if isinstance(c, ast.Call)):
                    out.add(fn.name)
    return out


def targets(tree, wrapped=()):
    """The nexclash modules a parsed module imports (any depth: imports inside functions count), by name too:
    importlib.import_module('nexclash.x'), __import__('nexclash.x') and a call of a by-name wrapper with a
    constant (`wrapped`: the names wrappers() found) such as buildcore._game('x')."""
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and n.args and (_called(n) in ('import_module', '__import__') or _called(n) in wrapped):
            c = _name_arg(n.args[0])
            if c:
                yield c
        if isinstance(n, ast.ImportFrom):
            if n.level == 1 and n.module:
                yield n.module.split('.')[0]
            elif n.level == 1 or n.module == 'nexclash':
                for a in n.names:
                    yield a.name
            elif n.module and n.module.startswith('nexclash.'):
                yield n.module.split('.')[1]
        elif isinstance(n, ast.Import):
            for a in n.names:
                if a.name.startswith('nexclash.'):
                    yield a.name.split('.')[1]


def pairs(sources, names):
    """sources: {module: source text}. -> {importer: {game modules of another game it imports}}."""
    names = names & set(sources)
    out = {}
    # one syntax tree at a time (all together: 1.1 GB at 345 records)
    wrapped = wrappers(ast.parse(src) for src in sources.values() if 'import_module' in src)
    for mod, src in sources.items():
        tree = ast.parse(src)
        mine = family(mod, names)
        for t in targets(tree, wrapped):
            f = family(t, names) if t in sources else None
            if f and f != mine:
                out.setdefault(mod, set()).add(t)
    return out


def check(found, known=KNOWN):
    new = sorted('%s imports %s' % (m, t) for m, ts in found.items() for t in ts - known.get(m, set()))
    stale = sorted('%s <- %s' % (m, t) for m, ts in known.items() for t in ts - found.get(m, set()))
    return new, stale


def selfcheck():
    src = {'aa': 'from .bb import f\n', 'bb': 'def f(): pass\n', 'bb_verify': 'from . import bb\n',
           'pool': 'def g():\n    from .aa import x\n', 'kit': 'import os\n', 'cc': 'from .kit import y\nimport nexclash.bb\n'}
    found = pairs(src, {'aa', 'bb', 'cc', 'gone'})
    assert found == {'aa': {'bb'}, 'pool': {'aa'}, 'cc': {'bb'}}, found
    assert check(found, {'aa': {'bb'}, 'pool': {'aa'}, 'cc': {'bb'}}) == ([], [])
    assert check(found, {'aa': {'bb'}, 'cc': {'bb', 'aa'}}) == (['pool imports aa'], ['cc <- aa'])
    # by-name imports count: a direct import_module / __import__ with a constant, and a wrapper called with one
    src = {'aa': 'x = 1\n', 'bb': 'x = 1\n',
           'pool': 'import importlib\ndef f():\n    importlib.import_module("nexclash." + "aa")\n',
           'pool2': 'def g():\n    return __import__("nexclash.bb", fromlist=["x"])\n',
           'pool3': 'import importlib\ndef _game(n):\n    return importlib.import_module("nexclash." + n)\ndef h():\n    _game("aa")\n',
           'pool4': 'import importlib\ndef k(n):\n    return importlib.import_module("nexclash." + n)\n'}
    got = pairs(src, {'aa', 'bb'})
    assert got == {'pool': {'aa'}, 'pool2': {'bb'}, 'pool3': {'aa'}}, got


def main(argv):
    import gc
    gc.disable()        # syntax trees hold no cycles; the collector walks them again and again (at 3,000 games half the time)
    selfcheck()
    sources = {os.path.basename(f)[:-3]: open(f, encoding='utf-8').read()
               for f in glob.glob(os.path.join(ROOT, 'nexclash', '*.py'))}
    found = pairs(sources, games())
    if '--list' in argv:
        for m in sorted(found):
            print('%-28s <- %s' % (m, ', '.join(sorted(found[m]))))
        return 0
    found = {m: ts - GENERIC_PATH.get(m, set()) for m, ts in found.items() if ts - GENERIC_PATH.get(m, set())}
    new, stale = check(found)
    for x in new:
        print('poolcheck: %s: a game module. Move the shared code to a pool module and import it there.' % x)
    for x in stale:
        print('poolcheck: KNOWN lists %s but the import is gone: remove it from tools/poolcheck.py.' % x)
    print('poolcheck: %s (%d known pairs left)' % ('FAIL' if new or stale else 'PASS', sum(map(len, KNOWN.values()))))
    return 1 if new or stale else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
