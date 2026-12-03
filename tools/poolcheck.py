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
    'commando': {'rainbow'},                    # boot_check
    'cyberun': {'green_beret'},
    'dizzy_series': {'dizzy1', 'tid128_colour'},
    'dizzy_sheets': {'crystal_kingdom_dizzy_sprites', 'dizzy1', 'tid128_colour'},
    'dma_check': {'ikari_warriors'},            # run_to
    'hookprofile': {'ikari_warriors'},
    'identify': {'dizzy5'},
    'jack_the_nipper_2': {'jack_the_nipper'},
    'midres': {'rainbow'},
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
    'wally': {'rainbow'},
    'yolk128': {'dizzy6'},
}


def games(root=ROOT):
    src = open(os.path.join(root, 'nexclash', 'engines.py'), encoding='utf-8').read()
    names = set(re.findall(r"^\s*\('(\w+)',\s*'", src, re.M))
    names |= {os.path.basename(f)[:-5] for f in glob.glob(os.path.join(root, 'docs', 'records', '*.json'))}
    return names


def family(mod, names):
    c = [e for e in names if mod == e or mod.startswith(e + '_')]
    return max(c, key=len) if c else None


def targets(tree):
    """The nexclash modules a parsed module imports (any depth: imports inside functions count)."""
    for n in ast.walk(tree):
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
    for mod, src in sources.items():
        mine = family(mod, names)
        for t in targets(ast.parse(src)):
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


def main(argv):
    selfcheck()
    sources = {os.path.basename(f)[:-3]: open(f, encoding='utf-8').read()
               for f in glob.glob(os.path.join(ROOT, 'nexclash', '*.py'))}
    found = pairs(sources, games())
    if '--list' in argv:
        for m in sorted(found):
            print('%-28s <- %s' % (m, ', '.join(sorted(found[m]))))
        return 0
    new, stale = check(found)
    for x in new:
        print('poolcheck: %s: a game module. Move the shared code to a pool module and import it there.' % x)
    for x in stale:
        print('poolcheck: KNOWN lists %s but the import is gone: remove it from tools/poolcheck.py.' % x)
    print('poolcheck: %s (%d known pairs left)' % ('FAIL' if new or stale else 'PASS', sum(map(len, KNOWN.values()))))
    return 1 if new or stale else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
