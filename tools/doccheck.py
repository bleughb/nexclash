#!/usr/bin/env python3
"""Check the docs against the code and against their size budgets (CLAUDE.md "End of every stage").

    python tools/doccheck.py            exit 0 = PASS, 1 = FAIL (problems listed)
    python tools/doccheck.py --all      on a game's branch (add-<game>) too: every warning, not only the game's own. A FAIL is never left out

FAIL (in CLAUDE.md, README.md, CONTRIBUTING.md, docs/*.md, .claude/skills/*):
- `python nexclash.py CMD --flag`: CMD or the flag does not exist (each command's --help is read);
- `selftest.py --flag` not in selftest.py's known flags; `python -m nexclash.X` with no module X;
- `module.function(` where module is a toolkit module that has no such top-level name;
- a section reference that resolves to no heading: PLAYBOOK 3c / stage 2, LEARNINGS 2.6,
  BRIEFING C4 / A1, TECHNIQUES 2.6, and BRIEFING C2 #N with no item N (C2 renumbers: check it);
- an engine in nexclash/engines.py without the REQUIRED names of docs/ENGINE_CONTRACT.md;
- a new engine (not NEG_LEGACY) that does not count its negative controls with runchecks.negatives, and a play
  profile in docs/profiles without `reach` bytes in its `state` (jnext.profile_problems);
- technique cards, predicates.json, records' recipes and the generated index (tools/techindex.py);
- the learning loop (tools/learncheck.py, docs/LEARNING.md): lesson dispositions, technique use,
  kept probes, schema-4 cards;
- a record whose stamp this branch left behind: a new game's that no longer fits the tree, a released game's that the branch itself made
  stale or whose outputs it changes (stale_stamps, with the command that renews it);
- a file over its size budget (BUDGET below). Why budgets: every session reads these files, and
  without a limit they only grow (LEARNINGS tripled in two weeks). Over budget -> consolidate
  (docs/MAINTAIN.md "Lesson consolidation"), do not raise the number.
WARN only: a new record with no `verified` stamp yet, a record this branch touched whose stamp was stale on main already
(tools/release_check.py rebuilds every game), paths that do not exist (other projects' files and planned files are named on purpose)
and anything in games/*.md (game notes are history; a stale command there misleads one game only).
"""
import ast
import collections
import functools
import glob
import json
import os
import re
import subprocess
import tempfile
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# bytes, hand-written ones (lf_size); set 2026-10-26 a little above that day's size: hold the line, lower them as files are condensed
# 2026-12-02: CLAUDE.md +200 and PLAYBOOK +750 for the build test's instructions (done = the verified stamp, quick runs as
# the working loop, stale stamps, the survey's suitability warning), after condensing what could go
BUDGET = {'docs/NOTES_LINES.md': 12500, 'docs/LOOK.md': 24500, 'docs/PACE.md': 16000, 'docs/DIVERGENCE.md': 10500, 'docs/MARKS.md': 6500,
          'docs/BULK.md': 6900, 'AGENTS.md': 4700,
          'docs/ENGINE_CONTRACT.md': 6000, 'CLAUDE.md': 10700, 'docs/PLAYBOOK.md': 27750, 'docs/COLOURS.md': 9000, 'docs/MAINTAIN.md': 6000,
          'docs/BRIEFING.md': 56000, 'docs/LEARNINGS.md': 90000, 'docs/TECHNIQUES.md': 68000,
          'docs/VERIFICATION.md': 72000, 'README.md': 13000, 'docs/techniques/STANDARD.md': 32000,
          'docs/LEARNING.md': 6000, 'docs/LEARNING_CAPTURE.md': 6000, 'docs/BATCH_REVIEW.md': 2500, 'tools/probes/README.md': 3000, 'docs/CHECKS.md': 8500,
          'docs/stages/A0.md': 2250, 'docs/stages/ALPHA.md': 2600, 'docs/stages/A1.md': 2200, 'docs/stages/B1.md': 1850, 'docs/stages/B2.md': 2950, 'docs/stages/B3.md': 2100, 'docs/stages/MAINTAINER.md': 1100, 'docs/stages/README.md': 1250, 'docs/stages/RULES.md': 3600,
          'docs/DEPENDENCIES.md': 8200}
GAME_BUDGET = 25000          # games/<game>.md without its lesson sections (lesson_bytes); older notes over it are listed and must not grow
SIBLING = ('nexclash/CLAUDE.md', 'nexclash/requirements.txt', 'nexclash/nexclash.py')   # ../nexclash/... in specnext sessions
SKIP_WORDS = {'the', 'and', 'is', 'with', 'or', 'in', 'to', 'only'}


def launcher_flags(src):
    """{command: {flag}} of the LAUNCHER_FLAGS table in nexclash.py source (flags the launcher parses itself)."""
    m = re.search(r'^LAUNCHER_FLAGS = (\{.*\})\s*$', src, re.M)
    return {k: set(v) for k, v in ast.literal_eval(m.group(1)).items()} if m else {}


def cli_flags():
    out = {}
    src = open(os.path.join(ROOT, 'nexclash.py'), encoding='utf-8').read()
    help_run = subprocess.run([sys.executable, 'nexclash.py', '--help'], cwd=ROOT, capture_output=True, text=True)
    if help_run.returncode:
        sys.exit('doccheck: cannot inspect nexclash CLI; install requirements.txt with this Python.\n' + help_run.stderr)
    m = re.search(r"\{(auto,patch[^}]*)\}", help_run.stdout)
    cmds = m.group(1).split(',') if m else re.findall(r"add_parser\('(\w+)'", src)
    for c in cmds:
        h = subprocess.run([sys.executable, 'nexclash.py', c, '--help'], cwd=ROOT, capture_output=True, text=True).stdout
        out[c] = set(re.findall(r'(?<![\w-])(--?[a-z][a-z0-9-]*)', h))
    for c, flags in launcher_flags(src).items():
        out.setdefault(c, set()).update(flags)
    return out


def selftest_flags():
    s = open(os.path.join(ROOT, 'selftest.py'), encoding='utf-8').read()
    m = re.search(r'known = \{([^}]*)\}', s)
    return set(re.findall(r"'(--[a-z-]+)'", m.group(1))) | {'--help'}


@functools.lru_cache(maxsize=None)
def _store():
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import factcache
    return factcache.Store('doccheck', os.path.abspath(__file__))


@functools.lru_cache(maxsize=None)
def _facts(path):
    """_read_facts() of a module, remembered between runs by its content (nexclash/factcache.py)."""
    src = open(path, encoding='utf-8').read()
    d = _store().get(lambda: {k: {f: sorted(c) for f, c in v.items()} if k == 'calls' else sorted(v)
                              for k, v in _read_facts(src).items()}, 'facts', src)
    return {'names': frozenset(d['names']), 'calls': {f: frozenset(c) for f, c in d['calls'].items()}, 'md5s': frozenset(d['md5s'])}


def _read_facts(src):
    """What the checks read from a module, parsed once per run and kept small (every module's syntax tree held for
    the run peaked at ~520 MiB; Codex review): top-level names, each top-level function's call names, the 32-hex
    string literals. SyntaxError for a file that does not parse."""
    t = ast.parse(src)
    names, calls = set(), {}
    for n in t.body:
        if isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            names.add(n.name)
            if isinstance(n, ast.FunctionDef):
                calls[n.name] = frozenset(getattr(c.func, 'id', None) or getattr(c.func, 'attr', None) or ''
                                          for c in ast.walk(n) if isinstance(c, ast.Call))
        elif isinstance(n, ast.Assign):
            names.update(x.id for x in n.targets if isinstance(x, ast.Name))
        elif isinstance(n, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split('.')[0] for a in n.names)
    md5s = frozenset(n.value for n in ast.walk(t) if isinstance(n, ast.Constant) and isinstance(n.value, str)
                     and re.fullmatch(r'[0-9a-f]{32}', n.value))
    return {'names': frozenset(names), 'calls': calls, 'md5s': md5s}


@functools.lru_cache(maxsize=None)
def _engines():
    """nexclash/engines.py's ENGINES table (read, not imported): ((module, detector), ...); the detectors are in detectors.py."""
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import enginerows
    return tuple(enginerows.all_rows(ROOT))      # 'is_<engine>' in nexclash/detectors.py; None for a registered engine (no row)


@functools.lru_cache(maxsize=None)
def module_names():
    defs = {}
    for p in glob.glob(os.path.join(ROOT, 'nexclash', '*.py')) + glob.glob(os.path.join(ROOT, 'tools', '*.py')):
        try:
            defs[os.path.splitext(os.path.basename(p))[0]] = set(_facts(p)['names'])
        except SyntaxError:
            continue
    return defs


def headings():
    h = {}
    for d in ('PLAYBOOK', 'LEARNINGS', 'BRIEFING', 'TECHNIQUES'):
        h[d] = [l.strip() for l in open(os.path.join(ROOT, 'docs', d + '.md'), encoding='utf-8') if l.startswith('#')]
    b = open(os.path.join(ROOT, 'docs', 'BRIEFING.md'), encoding='utf-8').read()
    c2 = b[b.index('### C2.'):]
    c2 = c2[:c2.index('\n### ', 5)]
    return h, {int(x) for x in re.findall(r'^(\d+)\. ', c2, re.M)}


CONTRACT = ('auto', 'verify', 'unit_tests', 'load_profile', 'CMP')     # docs/ENGINE_CONTRACT.md REQUIRED


def unwritten(records=None):
    """Engines a sites table registers before their module is written (stage B1 asks for the table first) and no record
    uses yet -> their names: a warning line, not a check of a file that is not there."""
    gone = {m for m, _ in _engines() if not os.path.exists(os.path.join(ROOT, 'nexclash', m + '.py'))}
    if gone and records is None:
        from nexclash import records as R
        records = R.all_records()
    return gone - {r.get('engine') for r in records or ()}


def unwritten_selfcheck():
    """Planted: a registered name with no module stops no engine check; with a record that uses it, it fails as any engine."""
    global _engines
    real, name = _engines, 'no_such_engine_planted'
    rows = real()
    _engines = lambda: rows + ((name, None),)                                                   # noqa: E731
    try:
        ok = (unwritten([]) == {name} and unwritten([{'engine': name}]) == set()
              and name not in str(engine_contract([])) + str(auto_contract()) and name in str(engine_contract([{'engine': name}])))
    except OSError as e:
        ok = False and e
    finally:
        _engines = real
    return [] if ok else ['unwritten engine self-check failed']


ROOM_LINE = re.compile(r'(docs/techniques/[\w.-]+\.md): (\d+) words > (\d+)')


def room_left(line, main_words):
    """A card over its budget: the line with the words origin/main's card holds and the room a branch has, so two open pull
    requests that each fit alone are read as such. main_words(path) -> words of its body there, or None."""
    m = ROOM_LINE.search(line)
    had = main_words(m.group(1)) if m else None
    if had is None:
        return line
    return '%s; origin/main holds %d, so this branch has room for %d more: merge it first, then shorten' % (line, had, max(0, int(m.group(3)) - had))


def _main_words(path):
    import techindex
    r = subprocess.run(['git', 'show', 'origin/main:' + path], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    try:
        return len(techindex._meta(r.stdout)[1].split()) if not r.returncode else None
    except ValueError:
        return None


def engine_contract(records=None):
    """docs/ENGINE_CONTRACT.md REQUIRED names in every module of nexclash/engines.py (read, not imported)."""
    out = collections.defaultdict(list)
    defs = module_names()                                # once: it parses every module (was once per engine, 90 s)
    planned = unwritten(records)
    for mod, det in _engines():
        if mod in planned:
            continue
        names = defs.get(mod, set())
        miss = [x for x in ((det,) if det else ()) + CONTRACT if x not in (names, defs.get('detectors', set()))[x == det]]
        if miss:
            out['engine contract: REQUIRED name missing (docs/ENGINE_CONTRACT.md; the detector is_<engine> goes in nexclash/detectors.py)'].append(
                '%s  %s' % ('nexclash/detectors.py' if det in miss else 'nexclash/%s.py' % mod, ', '.join(miss)))
        if ('RECOLOUR' in names) != ('recolour' in names):
            out['engine contract: RECOLOUR and recolour() go together'].append('nexclash/%s.py' % mod)
    return out


# Engines whose auto() reaches no unit_tests call or no negative-control call (checked by name, one call deep),
# from before the rule (2026-11-22); each comes off when checked or fixed. A new engine is never added here.
AUTO_LEGACY = {'alien_8', 'bruce_lee', 'bubbler', 'chase_hq', 'green_beret', 'head_over_heels', 'highway_encounter',
               'ice_palace', 'ikari_warriors', 'knight_lore', 'lunar_jetman', 'martianoids', 'movie', 'new_zealand_story',
               'quazatron', 'rainbow_z80n', 'rainbow_z80n_sky', 'renegade_v12',
               'robin_of_the_wood', 'winter_sports'}


def auto_contract():
    """docs/ENGINE_CONTRACT.md auto(): it runs the unit tests and the negative controls (a call whose name has
    'unit' / 'neg', in auto or one call deep), and an engine replaying through simrun.play_rzx defines on_desync
    (without it a lost sync is a warning and the run passes on the frames before it)."""
    out = collections.defaultdict(list)
    for mod in sorted({m for m, _ in _engines()}):
        if not os.path.exists(os.path.join(ROOT, 'nexclash', mod + '.py')):
            continue                                        # engine_contract says so where a record uses it
        src = open(os.path.join(ROOT, 'nexclash', mod + '.py'), encoding='utf-8').read()
        calls = _facts(os.path.join(ROOT, 'nexclash', mod + '.py'))['calls']     # top-level function -> its call names
        c = set(calls.get('auto', ()))
        for name in list(c):
            if name in calls and name != 'auto':
                c |= calls[name]
        ok = any('unit' in x.lower() for x in c) and any('neg' in x.lower() for x in c)
        if not ok and mod not in AUTO_LEGACY:
            out['engine contract: auto() must run unit_tests and the negative controls'].append('nexclash/%s.py' % mod)
        if ok and mod in AUTO_LEGACY:
            out['engine contract: AUTO_LEGACY entry now passes, take it off (tools/doccheck.py)'].append(mod)
        if 'play_rzx(' in src and not re.search(r'\bdef on_desync\b|\bon_desync\s*=', src):
            out['engine contract: replays through simrun.play_rzx without on_desync (a lost sync would pass)'].append(
                'nexclash/%s.py' % mod)
    return out


PAINT = ('RECOLOUR', 'recolour', 'COLOURS', 'colour_identity', 'scenery_map')   # docs/ENGINE_CONTRACT.md, sprite engines
OUTLINE = 'figure parts'                    # paint_shape's word for RECOLOUR['roles'] + paint_figures (nexclash/figpaint.py; 2026-12-26)
PAINT_LEGACY = 'docs/paint_legacy.json'     # the engines from before the rule (2026-12-22); a new engine is never added


BEHIND = 'RULES BEHIND, accepted: a board pass tested the current build (owner 2026-12-22: flags, not blanket rebuilds; BOARD FAIL: fix it)'


def paint_missing(names):
    """The PAINT names an engine module (its top-level names) lacks. NO_SPRITES excuses the sprites' names, not the scenery's:
    every game's scenery stays paintable (`scenery_map = scenerypaint.ula_map` needs nothing of the engine)."""
    return [x for x in PAINT if x not in names and (x == 'scenery_map' or 'NO_SPRITES' not in names)]


def paint_shape(mod, load=None):
    """More than the names: does the engine's paint table hold anything, and does scenery_map return a map? -> (faults, not
    judged). Run on a blank memory; a map that cannot be read there is not judged, never a fault."""
    import importlib
    m = (load or (lambda x: importlib.import_module('nexclash.' + x)))(mod)
    bad, unsure = [], []
    if not getattr(m, 'NO_SPRITES', False):
        if not isinstance(m.RECOLOUR, dict) or not m.RECOLOUR:
            bad.append('RECOLOUR is no table of figure types')
        if not m.COLOURS:
            bad.append('COLOURS is empty')
        bad += ['%s is not a function' % x for x in ('recolour', 'colour_identity') if not callable(getattr(m, x))]
        got = m.RECOLOUR.get('roles') if isinstance(m.RECOLOUR, dict) else None
        if isinstance(got, str) and any(c.isdigit() for c in got):
            unsure.append('no room for outlines, the owner decides: ' + got)
        elif isinstance(m.RECOLOUR, dict) and m.RECOLOUR:
            from nexclash import figpaint
            bad += [OUTLINE + ': ' + x for x in ([] if any(callable(getattr(m, f, None)) for f in ('paint_figures', 'dress_figures')) else ['no paint_figures']) + figpaint.problems(got)]
    try:
        got = m.scenery_map(lambda a: 0)
        if not isinstance(got, dict) or (got.get('attrs') is None and got.get('tiles') is None):
            bad.append('scenery_map returns no attribute or tile map')
    except Exception as e:      # noqa: BLE001 - a game's own map may need its data
        unsure.append('scenery_map not judged on a blank memory (%s)' % type(e).__name__)
    return bad, unsure


def newness(base=None, manifest=None):
    """-> (is_new(path), base): is a file new, against the release MANIFEST or the merge base with origin/main; (None, None) with
    neither to compare with."""
    if manifest is None and base is None:
        man = os.path.join(ROOT, 'MANIFEST.json')
        if os.path.exists(man):
            manifest = set(json.load(open(man, encoding='utf-8')).get('files', {}))
        else:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            import learncheck
            base = learncheck.merge_base()
            if not base:
                return None, None
    if manifest is not None:
        return (lambda rel: rel not in manifest), None
    # one listing of the base: a git process per file took 17 s at 345 games
    r = subprocess.run(['git', 'ls-tree', '-r', '-z', '--name-only', base], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
    if r.returncode:
        return (lambda rel: True), base             # as before: a base git cannot read has no file
    there = set(r.stdout.split('\0'))
    return (lambda rel: rel not in there), base


def is_new_known():
    """newness()'s is_new, or "nothing is new" where there is nothing to compare with (no release manifest, no merge base): the
    rules that spare older work then only warn, and main() says so once."""
    return newness()[0] or (lambda rel: False)


def board_tested(recs, rule, is_new=None):
    """May these records (one game's) lack a rule of 2026-12-22? Only when a board pass tested the current build of every one
    (marks.tested_now) and its stamp does not claim the rule. A game already on main (is_new: newness()) stays accepted when a
    later board test fails, so the fail can be recorded: the reason names it; a new game does not. -> (True, the pass) or
    (False, why not)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import marks
    if not recs:
        return False, 'no record'
    for r in recs:
        ok, why = marks.tested_now(r)
        if not ok and marks.tested_now(r, failed_ok=True)[0]:
            new = is_new or is_new_known()
            if new and not new('docs/records/%s.json' % r['name']):
                ok, why = marks.tested_now(r, failed_ok=True)
        if not ok:
            return False, why
        if rule not in marks.flags(r)['behind']:
            return False, 'its stamp says %s is met' % rule
    return True, why


def _alpha():
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import alpha
    return alpha


def off(records, engine, rule):
    """Are this engine's games all alphas that are let off this rule (nexclash/alpha.py let_off)?"""
    recs = [r for r in records if r.get('engine') == engine]
    return bool(recs) and all(rule in _alpha().let_off(r) for r in recs)


def paint_contract(engines=None, defs=None, legacy=None, records=None, tested=board_tested, shape=paint_shape, unlined=None, strict=False):
    """Painting is required (owner, 2026-12-22): a sprite engine names PAINT (a colour + pattern table per figure type a paint
    file replaces, its identity, the scenery map for a later Layer 2 paint). A route with no sprites sets NO_SPRITES (only the
    scenery map is asked). The engines from before the rule are listed in PAINT_LEGACY (a warning); an entry that now passes,
    or is no engine, fails until taken off. An engine whose current build has a board pass is accepted as it was tested, shown
    RULES BEHIND (board_tested). An alpha's engine is let off (alpha_contract names it; strict: asked all the same, for its beta). Body, inside and outline as parts a paint file changes (OUTLINE) came on 2026-12-26: `unlined`, the
    file's second list, holds the paintable engines from before. -> (fail {title: lines}, warn {title: lines})."""
    if records is None:
        from nexclash import records as R
        records = R.all_records()
    engines = sorted({m for m, _ in _engines()} - unwritten(records)) if engines is None else engines
    defs = module_names() if defs is None else defs
    if legacy is None:
        d = json.load(open(os.path.join(ROOT, PAINT_LEGACY), encoding='utf-8'))
        legacy, unlined = set(d['engines']), set(d['outline'])
    unlined = unlined or set()
    fail, warn = collections.defaultdict(list), collections.defaultdict(list)
    old = 0
    for mod in engines:
        if not strict and off(records, mod, 'paint'):
            continue
        names = defs.get(mod, set())
        miss = paint_missing(names)
        why = None
        if mod not in legacy:
            if not miss:
                wrong, unsure = shape(mod)
                parts = [x for x in wrong if x.startswith(OUTLINE)]
                miss = [x for x in wrong if x not in parts] if mod in unlined else wrong
                if mod in unlined and not parts:
                    warn['engine contract: %s "outline" entry now passes, take it off in a toolkit change' % PAINT_LEGACY].append(mod)
                if unsure:
                    warn['engine contract: painting not judged'].append('nexclash/%s.py  %s' % (mod, ', '.join(unsure)))
            if miss:
                ok, why = tested([r for r in records if r.get('engine') == mod], 'paint-required')
                if ok:
                    warn[BEHIND].append('nexclash/%s.py  paint-required (%s): %s' % (mod, ', '.join(miss), why))
                    continue
        if miss and mod not in legacy:
            fail['engine contract: a sprite engine must be paintable (docs/ENGINE_CONTRACT.md; owner, 2026-12-22)'].append(
                'nexclash/%s.py  %s  [accepted only as board-tested: %s]' % (mod, ', '.join(miss), why))
        elif miss:
            old += 1
        elif mod in legacy:
            fail['engine contract: %s entry now passes, take it off' % PAINT_LEGACY].append(mod)
    for m in sorted(set(legacy) - set(engines)):
        fail['engine contract: %s entry is no engine, take it off' % PAINT_LEGACY].append(m)
    for m in sorted(unlined - (set(engines) - legacy)):
        fail['engine contract: %s "outline" entry is no paintable engine, take it off' % PAINT_LEGACY].append(m)
    if unlined:
        warn['engine contract: outline not yet a part of the paint'].append('%d paintable engines from before 2026-12-26 (%s, "outline"); '
                                                                            'new engines must have it' % (len(unlined), PAINT_LEGACY))
    if old:
        warn['engine contract: not yet paintable'].append('%d engines from before 2026-12-22 (%s) lack a paint name; new '
                                                          'engines must have them' % (old, PAINT_LEGACY))
    return fail, warn


def paint_one(engine, records=None):
    """paint_contract() for one engine alone, as the upload check will judge it (runner precheck): [] for an engine from
    before the rule (PAINT_LEGACY), else its failing lines."""
    d = json.load(open(os.path.join(ROOT, PAINT_LEGACY), encoding='utf-8'))
    if engine in d['engines']:
        return []
    fail, _ = paint_contract([engine], legacy=set(), unlined={engine} & set(d['outline']), records=records, strict=True)
    return [x for xs in fail.values() for x in xs]


def paint_contract_selfcheck():
    """Negatives: a new sprite engine with no paint table fails; a full one, a NO_SPRITES one with its scenery map, a listed
    old one, one whose outline is no part yet and a board-tested one (shown RULES BEHIND) pass; a new one without the parts fails; a listed engine that now passes, and a listed name that is no
    engine, fail (on the outline list a pass is a warning: the game's own branch must not touch the list); so do names with nothing behind them."""
    import types
    full = set(PAINT)
    defs = {'new': {'auto'}, 'full': full, 'none': {'NO_SPRITES'}, 'lines': {'NO_SPRITES', 'scenery_map'}, 'old': {'RECOLOUR', 'recolour'},
            'fixed': full, 'half': {'RECOLOUR', 'recolour', 'COLOURS', 'colour_identity'}, 'board': {'auto'}, 'hollow': full, 'flat': full, 'before': full, 'done': full, 'big': full}
    made = lambda roles, **k: types.SimpleNamespace(RECOLOUR={'game': 'g', 'roles': roles}, COLOURS='x', recolour=len, colour_identity=len,
                                                    scenery_map=lambda p: {'attrs': b'x'}, **k)
    three = dict(banks=(13,), body=1, inside=2, outline=3)
    good, flat = made(three, paint_figures=len), made(dict(three, inside=3))
    mods = {'full': good, 'flat': flat, 'before': flat, 'done': good, 'big': made('140 sprites at the busiest moment'), 'lines': types.SimpleNamespace(NO_SPRITES=True, scenery_map=good.scenery_map),
            'hollow': types.SimpleNamespace(RECOLOUR={}, COLOURS=None, recolour=1, colour_identity=len, scenery_map=lambda p: None)}
    asked = []
    f, w = paint_contract(list(defs), defs, {'old', 'fixed', 'gone'}, [{'engine': m, 'name': m} for m in defs],
                          lambda recs, rule: asked.append((recs[0]['name'], rule)) or (recs[0]['name'] == 'board', 'the pass'),
                          lambda m: paint_shape(m, mods.get), {'before', 'done', 'old'})
    lines = sorted(x.split('  [')[0] for v in f.values() for x in v)
    ok = (lines == ['fixed', 'gone', 'nexclash/flat.py  figure parts: no paint_figures, figure parts: body, inside and outline must '
                    'be three entries: [1, 3, 3]', 'nexclash/half.py  scenery_map', 'nexclash/hollow.py  RECOLOUR is no table of figure types, COLOURS is '
                    'empty, recolour is not a function, scenery_map returns no attribute or tile map',
                    'nexclash/new.py  RECOLOUR, recolour, COLOURS, colour_identity, scenery_map', 'nexclash/none.py  scenery_map', 'old']
          and len(w) == 5 and '140 sprites' in str(w['engine contract: painting not judged']) and len(w[BEHIND]) == 1 and w[BEHIND][0].startswith('nexclash/board.py  paint-required'))
    raises = types.SimpleNamespace(NO_SPRITES=True, scenery_map=lambda p: b''[p(0)])
    ok = ok and paint_shape('x', {'x': raises}.get)[0] == [] and paint_shape('x', {'x': raises}.get)[1]
    return ([] if ok else ['paint_contract self-check failed: %r %r' % (dict(f), dict(w))]) + board_tested_selfcheck()


def board_tested_selfcheck():
    """board_tested() on made-up records: a pass on the current build, tied by its MD5; not a fail, another build, a claimed rule."""
    import copy
    import marks
    r = {'name': 'g', 'version': '1.0', 'modules': ['scenerypaint'], 'own_modules': ['scenerypaint'],
         'outputs': {'sprites': {'file': 'g_sprites.nex', 'md5': 'a' * 32}},
         'mark': {'history': [{'version': '1.0', 'build': 'a' * 32, 'mark': 'beta', 'earned': '2026-12-22', 'by': 'stage B2', 'evidence': {'reason': 'x'}}]}}
    go = lambda res: marks.board(copy.deepcopy(r), 'KS3', res, '2026-12-22', write=False)
    ok = lambda *recs, new=True: board_tested(list(recs), 'paint-required', lambda rel: new)[0]
    passed = go('pass')
    rebuilt = copy.deepcopy(passed)
    rebuilt['outputs']['sprites']['md5'] = 'b' * 32
    claims = marks.stamp(copy.deepcopy(passed), ['paint-required'], '2026-12-22', write=False)
    got = [ok(passed), ok(r), ok(go('fail')), ok(rebuilt), ok(claims), ok(passed, r), ok()]
    later = marks.board(copy.deepcopy(passed), 'KS3', 'fail', '2026-12-23', write=False)       # a fail after the pass
    got += [ok(later), ok(later, new=False), ok(go('fail'), new=False), 'BOARD FAIL KS3' in board_tested([later], 'paint-required', lambda rel: False)[1]]
    return [] if got == [True] + [False] * 7 + [True, False, True] else ['board_tested self-check failed: %r' % got]


# Engines from before negatives_contract (2026-12-06), whose controls report another way (unit-test Counter keys, a
# measured() count with no expected): grandfathered as AUTO_LEGACY is; a new engine is never added here.
NEG_LEGACY = {'abu_simbel', 'alien_8', 'alien_highway', 'altered_beast', 'arc_of_yesod', 'arkanoid', 'army_moves',
               'atic_atac', 'atic_atac_v13', 'atic_atac_v14', 'atom_ant', 'auf_wiedersehen_monty', 'batman', 'bomb_jack',
               'booty', 'bravestarr', 'bruce_lee', 'bubble_bobble', 'bubbler', 'cabal', 'cauldron', 'cauldron_2',
               'cauldron_v11', 'chase_hq', 'chuckie', 'cisco_heat', 'cobra', 'comando_quatro', 'comando_tracer', 'commando',
               'cookie', 'crystal_kingdom_dizzy_sprites', 'cybernoid', 'cyclone', 'dan_dare', 'darkman', 'double_dragon',
               'dynamite_dan', 'dynamite_dan_2', 'elite', 'elite_std', 'exolon', 'fairlight', 'father_christmas',
               'finders_keepers', 'flying_shark', 'fwd128', 'game_over', 'gauntlet', 'gng', 'great_escape', 'green_beret',
               'gryzor', 'gunfright', 'gunrunner', 'hard_drivin', 'head_over_heels', 'heartbroken', 'heartland', 'herbert',
               'highway_encounter', 'hysteria', 'ice_palace', 'ikari_warriors', 'impossamole',
               'incredible_shrinking_fireman_add_opus', 'into_the_eagles_nest',
               'jack_the_nipper', 'jack_the_nipper_2', 'jetpac', 'jetpac_v11', 'jillys_farm', 'jsw', 'knight_lore',
               'knight_tyme', 'kosmos', 'loderunner', 'loderunner_v2', 'loderunner_v3', 'lunar_jetman', 'mad_mix_2',
               'magicland128', 'manic_miner', 'martianoids', 'match_day_2', 'matchday', 'matchday_v2', 'matchday_v21',
               'matchday_v23', 'metabolis', 'midres', 'moley_christmas', 'monty_is_innocent', 'monty_on_the_run', 'movie',
               'nemesis', 'nightshade', 'nodes_of_yesod', 'north_star', 'olli_and_lissa',
               'olli_and_lissa_2', 'olli_and_lissa_3', 'pacmania', 'page_pharaoh', 'pentagram', 'phantis', 'platoon', 'pssst',
               'pyjamarama', 'quazatron', 'r_type', 'rainbow_z80n', 'rainbow_z80n_sky', 'rambo', 'renegade',
               'renegade128', 'renegade_3', 'renegade_v12', 'rick_dangerous', 'rick_dangerous_2', 'road_runner',
               'robin_of_the_wood', 'robocop', 'ruff_and_reddy', 'sabre_wulf', 'scooby_doo', 'seymour', 'silkworm',
               'simpsons', 'smashtv', 'solomons_key', 'spellbound_magic_knight', 'starquake', 'stock_car_3d', 'stormbringer',
               'stormlord', 'super_tank_simulator', 'that_sinking_feeling', 'three_weeks', 'tid128', 'tid128_v11', 'trantor',
               'tranz_am', 'turrican_2', 'underwurlde', 'uridium', 'wally2', 'wanted_monty_mole', 'winter_sports',
               'yie_ar_kung_fu', 'yolk128'}


def calls_negatives(src):
    """Does this module source call runchecks.negatives (as runchecks.negatives(..) or an imported negatives(..))?"""
    t = ast.parse(src)
    named = any(isinstance(n, ast.ImportFrom) and (n.module or '').endswith('runchecks') and
                any(a.name == 'negatives' and not a.asname for a in n.names) for n in ast.walk(t))
    for c in ast.walk(t):
        if isinstance(c, ast.Call):
            f = c.func
            if isinstance(f, ast.Attribute) and f.attr == 'negatives' and getattr(f.value, 'id', None) == 'runchecks':
                return True
            if named and isinstance(f, ast.Name) and f.id == 'negatives':
                return True
    return False


def negatives_contract(engines=None, legacy=None, records=None, read=None):
    """Lesson negative-control-must-reach-path: an engine counts its negative controls through runchecks.negatives
    (a control its data never reached leaves the run incomplete, not passed), in its module or one of its record's
    own_modules. -> (fail {title: lines}, warn {title: lines}); NEG_LEGACY engines are counted in a warning."""
    from nexclash import records as R
    engines = sorted({m for m, _ in _engines()}) if engines is None else engines
    legacy = NEG_LEGACY if legacy is None else legacy
    recs = R.all_records() if records is None else records
    if read is None:
        def read(m):
            p = os.path.join(ROOT, 'nexclash', m + '.py')
            return open(p, encoding='utf-8').read() if os.path.exists(p) else ''
    fail, warn = collections.defaultdict(list), collections.defaultdict(list)
    for mod in engines:
        own = {mod} | {x for r in recs if r.get('engine') == mod for x in r.get('own_modules', [])}
        ok = any(_store().get(lambda: calls_negatives(s), 'negatives', s) for s in (read(m) or '' for m in sorted(own)))
        if not ok and mod not in legacy:
            fail['engine contract: count the negative controls with runchecks.negatives (an unreached one is not a '
                 'pass; docs/ENGINE_TEMPLATES.md)'].append('nexclash/%s.py' % mod)
        if ok and mod in legacy:
            fail['engine contract: NEG_LEGACY entry now passes, take it off (tools/doccheck.py)'].append(mod)
    old = sorted(set(engines) & set(legacy))
    if old:
        warn['engine contract: negative controls not counted by runchecks.negatives'].append(
            '%d old engines (NEG_LEGACY) not checked; new engines must (lesson negative-control-must-reach-path)' % len(old))
    for m in sorted(set(legacy) - set(engines)):
        fail['engine contract: NEG_LEGACY entry is no engine, take it off (tools/doccheck.py)'].append(m)
    return fail, warn


# MD5 literals two engines may share, with why. Any other value in two engine modules is refused: a port
# carries its source's pins along (Stormbringer kept Knight Tyme's loading-screen MD5, 2026-11-22).
SHARED_MD5 = {'cc822d044ec89ffcffbfb3a122f4d088': 'the emu256 256-colour palette table, shared by its sets',
              'b095dc99a047bab844b87b06657b0a7a': 'the same palette file (booty, lode runner v3, lunar jetman, silkworm)',
              '2f0ef98e5c59552663b15d5eb1175236': 'Cauldron and Cauldron 1.1: one game, one recording',
              '12b0ce95d667309de054a00c3c2e5e15': 'Dizzy\'s 39 frames, byte for byte the same in Treasure Island, Fantasy '
                                                  'World, Magicland and Prince of the Yolkfolk (one painting sheet)'}


def copied_pins():
    """Every 32-hex string literal in the engine modules: one owned by two engines (not SHARED_MD5) fails."""
    where = collections.defaultdict(set)
    for mod in sorted({m for m, _ in _engines()}):
        for v in _facts(os.path.join(ROOT, 'nexclash', mod + '.py'))['md5s']:
            where[v].add(mod)
    out = collections.defaultdict(list)
    for v, mods in sorted(where.items()):
        if len(mods) > 1 and v not in SHARED_MD5:
            out['engine pins: one MD5 in two engines (a port\'s copied pin? re-derive it, or SHARED_MD5 with why)'].append(
                '%s  %s' % (v, ', '.join(sorted(mods))))
    for v in sorted(set(SHARED_MD5) - {v for v, m in where.items() if len(m) > 1}):
        out['engine pins: SHARED_MD5 entry no longer shared, take it off (tools/doccheck.py)'].append(v)
    return out


def has_section(heads, doc, sec):
    if sec.lower().startswith('stage'):
        pat = re.compile(r'^#+\s*' + re.escape(sec) + r'\b', re.I)
    else:
        pat = re.compile(r'^#+\s*(PART\s+)?' + re.escape(sec) + r'(\b|[.\s:)])', re.I)
    return any(pat.match(x) for x in heads[doc])


GENERATED = re.compile(rb'<!-- generated from docs/records .*?<!-- end generated -->', re.S)   # records.GEN_BEGIN .. GEN_END


def stale_stamps(records=None, base=None, manifest=None):
    """Stamps this branch left behind the files they prove -> (fail lines, warn lines).
    A record's `checked` stamp holds the hashes of every file its build reads and a digest of its recipe fields
    (nexclash/records.py). Editing any of them afterwards - the record itself included - leaves the build unproven
    until the rebuild check runs again: `python selftest.py --game NAME --stamp` (seconds; the same MD5s keep the
    verified stamp, other MD5s fail). Only a changed recording, verify recipe or expected output (records.py
    VERIFY_FIELDS) needs the replay again. Until 2026-12 only `selftest.py --plan` said so, and two blind
    add-a-game runs delivered that way. Installed package versions are not compared (the tree, not the machine).
    Judged: NEW records (not at the merge base with origin/main, or not in the release MANIFEST.json) and the released ones whose record or
    own files this branch changes (stamp_lines says which fail). The others say nothing: a toolkit change leaves hundreds of stamps behind,
    and never makes a blanket rebuild due; tools/release_check.py rebuilds every game. No base (no git, no manifest) -> nothing."""
    import hashlib
    from nexclash import records as R
    recs = records if records is not None else R.all_records()
    is_new, base = newness(base, manifest)
    if is_new is None:
        return [], []

    def git(*args):
        return subprocess.run(['git', *args], cwd=ROOT, capture_output=True).stdout
    diff = set(filter(None, git('diff', '--name-only', '--no-renames', '-z', base).decode('utf-8', 'replace').split('\0'))) if base else set()
    there = lambda p: hashlib.sha256(git('show', '%s:%s' % (base, p))).hexdigest()[:16]      # noqa: E731 - as records.hashes
    fail, warn = [], []
    for r in recs:
        rel = 'docs/records/%s.json' % r['name']
        new = is_new(rel)
        if not new and rel not in diff and not R.own(r) & diff:
            continue
        was = None if new or not base else json.loads(git('show', '%s:%s' % (base, rel)) or b'{}')
        f, w = stamp_lines(r, was, R.state(r), diff, there)
        fail += f
        warn += w
    return fail, warn


def stamp_lines(r, was, now, diff=(), there=None):
    """One record's stamps -> (fail lines, warn lines). was: the record at the merge base (None: a new game); now: records.state(r); diff: the files
    this branch changes; there(path): the file's hash at the merge base.
    A new game's stamps fit. A released game's: what this branch itself made stale through the game's own files or recipe fails (the stamp fitted at
    the base, or the branch wrote it), and a change of its outputs needs a `checked` stamp of this very tree. What was stale on main, and a toolkit
    change that only notes something in the record (one of 2026-12-25 did so in 65), stays a flag. A record marked "blocked" (its reference files
    are missing, so it cannot be rebuilt) or "excluded" (never rebuilt unasked) only warns."""
    from nexclash import records as R
    name, new = r['name'], was is None
    rel, held = 'docs/records/%s.json' % name, r.get('blocked') or r.get('excluded')
    renew, again = ('`python selftest.py --game %s %s`' % (name, x) for x in ('--stamp', '--verify --stamp'))
    fail, warn = [], []
    before = {'recipe': R.recipe_digest(was), 'proof': R.proof_digest(was)} if was else {}
    stamped = lambda x: (x.get('checked') or {}).get('deps') or {}      # noqa: E731
    made = lambda x: R._digest(dict(x, rework=[y.get('outputs') for y in x.get('rework') or []]), ('outputs', 'repro', 'rework'))      # noqa: E731

    def by_branch(x):
        """This branch changed x, and the stamp fitted it before, or is the branch's own"""
        at_base = before.get(x) if x == 'recipe' else there(x) if x in diff else now.get(x)
        old = stamped(was).get(x)
        return now.get(x) != at_base and (old in (None, at_base) or stamped(r).get(x) != old)
    if r.get('verify') and not r.get('verified') and new and not held:
        warn.append('%s: no verified stamp yet - the game is not done until %s prints "stamped: %s (verified)"' % (rel, again, name))
    if r.get('verified') and R.proof_changed(r, now):
        mine = new or now['proof'] != before['proof'] and (r['verified'] != was.get('verified') or not R.proof_changed(was, before))
        (fail if mine and not held else warn).append(
            '%s: its recordings, verify recipe or expected outputs changed after its verified stamp (%s)%s - the stamp proves another build; run %s again' % (
                rel, r['verified'].get('date'), '' if mine else ', on main already', again))
        if mine:
            return fail, warn                   # that run stamps the rebuild too
    outputs = not new and made(r) != made(was)
    behind = [x for x in R.changed(stamped(r), now, build=True) if x not in R.VERSIONS and x != 'proof'] if r.get('checked') else []
    mine = [x for x in behind if new or x in R.own(r) and by_branch(x)]
    if outputs and not r.get('checked'):
        (warn if held else fail).append('%s: this branch changes its outputs and no stamp proves them: run the rebuild check %s (no replay)' % (rel, renew))
    elif behind:
        what = ', '.join('the record itself (recipe fields)' if x == 'recipe' else x for x in (mine or behind)[:6])
        moved = not [x for x in behind if x == 'recipe' or x in diff] and bool(diff)       # nothing of this branch: main moved under it
        (fail if (mine or outputs) and not held else warn).append(
            '%s: %s changed under its checked stamp (%s), not the game: %s renews it (the rebuild only, no replay)' % (
                rel, what, (r.get('checked') or {}).get('date'), renew) if moved else
            '%s: changed after its checked stamp (%s): %s - run the rebuild check %s (no replay; it fails if the outputs changed)' % (
                rel, (r.get('checked') or {}).get('date'), what, renew))
    return fail, warn


def stale_selfcheck():
    """stamp_lines on made-up records: who made a stamp stale decides. -> problems"""
    import copy
    from nexclash import records as R
    hooks, shared = 'docs/sites/zz.json', 'docs/zz_shared.json'
    old = {'name': 'zz', 'modules': [], 'data': [hooks], 'inputs': {'snapshot': {'md5': 'a'}}, 'verify': {'args': ['-x']}, 'outputs': {'sprites': {'md5': '1'}}}
    base = {hooks: 'h1', shared: 's1'}

    def state(r, files):
        return dict(files, recipe=R.recipe_digest(r), proof=R.proof_digest(r), rom=R.SINCLAIR)

    def stamp(r, files, kinds=('checked', 'verified')):
        return dict(r, **{k: {'deps': state(r, files), 'date': 'd'} for k in kinds})
    was, bad = stamp(old, base), []
    out = lambda r: dict(r, outputs={'sprites': {'md5': '2'}})      # noqa: E731
    args = lambda r: dict(r, verify={'args': ['-x', '--allow-60hz']})      # noqa: E731
    behind = stamp(old, dict(base, **{shared: 's0'}))                  # stale on main through the toolkit already
    lost = dict(out(was), verified=was['verified'])                    # other outputs on main already, the replay never made again
    lost['checked'] = {'deps': state(lost, base), 'date': 'd'}
    for what, b, r, files, diff, want in (
            ('nothing of it changed', was, was, base, (), ''),
            ('another verify argument', was, args(was), base, ('docs/records/zz.json',), 'F verify'),
            ('the same on a game stale on main through the toolkit', behind, args(behind), base, ('docs/records/zz.json',), 'F verify'),
            ('other outputs, nothing stamped', was, out(was), base, ('docs/records/zz.json',), 'F verify'),
            ('other outputs of a game without a verified stamp', stamp(old, base, ['checked']), out(stamp(old, base, ['checked'])), base, ('docs/records/zz.json',), 'F stamp'),
            ('other outputs of a game without any stamp', old, out(old), base, ('docs/records/zz.json',), 'F stamp'),
            ('other outputs, both stamped', was, stamp(out(old), base), base, ('docs/records/zz.json',), ''),
            ('other outputs, both stamped, then the toolkit moved', was, stamp(out(old), base), dict(base, **{shared: 's2'}), ('docs/records/zz.json',), 'F stamp moved'),
            ('its hooks changed, no stamp renewed', was, was, dict(base, **{hooks: 'h2'}), (hooks,), 'F stamp'),
            ('the toolkit changed, and its speed noted in the record', was, dict(was, speed={'pace': 1}), dict(base, **{shared: 's2'}), (shared, 'docs/records/zz.json'), 'W stamp'),
            ('the same, and its outputs changed', was, dict(out(was), verified=stamp(out(old), base)['verified']), dict(base, **{shared: 's2'}), (shared, 'docs/records/zz.json'), 'F stamp'),
            ('its hooks changed after the branch\'s own stamp', behind, dict(was, checked={'deps': state(old, dict(base, **{hooks: 'h3'})), 'date': 'd'}),
             dict(base, **{hooks: 'h2'}), (hooks, 'docs/records/zz.json'), 'F stamp'),
            ('its mark changed, stale on main through the toolkit', behind, dict(behind, mark='x'), base, ('docs/records/zz.json',), 'W stamp moved'),
            ('its mark changed, the replay owed on main already', lost, dict(lost, mark='x'), base, ('docs/records/zz.json',), 'W verify'),
            ('blocked, another verify argument', was, dict(args(was), blocked={'reason': 'x'}), base, ('docs/records/zz.json',), 'W verify'),
            ('a new game, the toolkit moved under it', None, was, dict(base, **{shared: 's2'}), ('docs/records/zz.json',), 'F stamp moved'),
            ('a new game, stamped', None, was, base, ('docs/records/zz.json',), '')):
        f, w = stamp_lines(copy.deepcopy(r), copy.deepcopy(b), state(r, files), set(diff), lambda p: base.get(p))
        got = ' + '.join('%s %s%s' % (k, 'verify' if '--verify --stamp' in x else 'stamp', ' moved' if 'not the game' in x else '') for k, xs in (('F', f), ('W', w)) for x in xs)
        if got != want:
            bad.append('tools/doccheck.py stamp_lines, %s: %r, want %r' % (what, got, want))
    return bad


# Notes written before the owner's colour rule of 2026-12-22 whose `- Default 4:` still reads the colour from the screen at
# run time: warned until the game's next stage rewrites the line; any other note with it fails. The list only shrinks.
COLOUR_FROZEN = ('games/action_force_2.md', 'games/b_c_bill.md', 'games/deathchase_1983_micromega_16k.md', 'games/dun_darach.md',
                 'games/mikie.md', 'games/nebulus.md', 'games/ranarama.md', 'games/rex.md', 'games/zynaps.md')


def colour_rule_notes(notes=None, frozen=COLOUR_FROZEN, records=None, tested=board_tested):
    """games/*.md (A1 / B1 notes): a `- Default 4:` line that reads the figures' colour from the screen at run time breaks the
    owner's rule of 2026-12-22 (one fixed colour per figure type; bulkmode.default4_problem). A game whose current build has a
    board pass keeps its true line, shown RULES BEHIND (board_tested). -> (fail, warn, stale frozen)."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import bulkmode
    if notes is None:
        notes = {f.replace(os.sep, '/'): open(f, encoding='utf-8').read() for f in glob.glob('games/*.md')}
    fail, warn = [], []
    for f, text in sorted(notes.items()):
        p = bulkmode.default4_problem(text)
        if p and f not in frozen:
            if records is None:
                from nexclash import records as R
                records = R.all_records()
            ok, why = tested([r for r in records if r.get('doc') == os.path.basename(f)], 'sprite-colours-fixed')
            if ok:
                warn.append('%s  RULES BEHIND, accepted: sprite-colours-fixed: %s' % (f, why))
            else:
                fail.append('%s  %s  [accepted only as board-tested: %s]' % (f, p, why))
        elif p:
            warn.append('%s  %s' % (f, p))
    stale = [f for f in frozen if f in notes and not bulkmode.default4_problem(notes[f])]
    return fail, warn, stale


def colour_rule_selfcheck():
    """Negatives: a new note that samples the screen fails, a frozen one warns, a fixed colour or a declared game colour passes."""
    bad = '- Default 4: met: per frame the ink of the screen cell under the figure\n'
    f, w, st = colour_rule_notes({'games/new.md': bad, 'games/old.md': bad, 'games/fixed.md': '- Default 4: met: one fixed '
                                  'colour per figure type, the player dark white\n', 'games/board.md': bad, 'games/own.md': bad + '- Figure colours: '
                                  'game: the colour byte at IX+5 changes per level\n', 'games/done.md': ''},
                                 frozen=('games/old.md', 'games/done.md'), records=[{'doc': 'board.md'}, {'doc': 'new.md'}],
                                 tested=lambda recs, rule: (bool(recs) and recs[0]['doc'] == 'board.md' and rule == 'sprite-colours-fixed', 'why'))
    ok = ([x.split()[0] for x in f] == ['games/new.md'] and [x.split()[0] for x in w] == ['games/board.md', 'games/old.md']
          and st == ['games/done.md'] and 'RULES BEHIND' in w[0])
    return [] if ok else ['colour_rule_notes self-check failed: %r %r %r' % (f, w, st)]


def own_contract(engines=None, records=None, is_new=None, source=None, begun=None, strict=False):
    """A new engine with figure parts has a verify that calls lookcheck.own() (lookcheck.asks). New: none of its records is marked,
    verified or on main (an alpha is let off, and new again at its beta: strict); an older one, or one under way before the rule (begun: docs/audit_open.json "own"), is a warning.
    -> (fail lines, the names of older engines without it)"""
    sys.path.insert(0, ROOT)
    from nexclash import lookcheck, records as R
    records = R.all_records() if records is None else records
    is_new = is_new or is_new_known()

    def read(mod):
        with open(os.path.join(ROOT, 'nexclash', mod + '.py'), encoding='utf-8', errors='replace') as f:
            return f.read()
    if begun is None:
        with open(os.path.join(ROOT, 'docs', 'audit_open.json'), encoding='utf-8') as f:
            begun = json.load(f).get('own', [])
    fail, old = [], []
    for mod in sorted({m for m, _ in _engines()}) if engines is None else engines:
        if not strict and off(records, mod, 'figures'):
            continue
        src = (source or read)(mod)
        if not lookcheck.unasked(src) and not lookcheck.weak(mod, src):
            continue
        lines = [lookcheck.asks(r, mod, src, released=bool(is_new) and not is_new('docs/records/%s.json' % r['name']) and not _alpha().shown(r))
                 for r in records if r.get('engine') == mod] or [lookcheck.asks({}, mod, src)]
        if all(lines) and mod not in begun:
            fail.append(lines[0])
        else:
            old.append(mod)
    return fail, old


def own_contract_selfcheck():
    """-> failures: a new engine without own() fails; one that calls it, a marked one and one on main do not"""
    parts = "RECOLOUR = {'roles': {}}"
    recs = [dict(name=n, engine=n) for n in ('new', 'main', 'asked', 'begun')] + [dict(name='marked', engine='marked', mark='beta')]
    f, old = own_contract(['new', 'main', 'marked', 'asked', 'begun'], recs, begun=['begun'], is_new=lambda rel: 'main' not in rel,
                          source=lambda m: parts + ("; lookcheck.own(checks, seen, source='screen')" if m == 'asked' else ''))
    ok = len(f) == 1 and 'nexclash/new.py' in f[0] and old == ['main', 'marked', 'begun']
    return [] if ok else ['own_contract self-check failed: %r %r' % (f, old)]


def asm_contract(engines=None, records=None, is_new=None, source=None, strict=False):
    """A new engine's assembly meets hooklib.new_engine_problems (the safe interrupt-state read, no fixed speed, R through
    interrupts, the sprite see-through index). New: as own_contract (none of its records marked, verified or on main);
    an older one is a warning (an alpha on main too, but not at its beta: strict), but the see-through index is asked of every engine (all write it since 2026-12-29).
    -> (fail lines, the names of older engines with a finding)"""
    sys.path.insert(0, ROOT)
    from nexclash import hooklib, records as R
    records = R.all_records() if records is None else records
    is_new = is_new or is_new_known()

    def read(mod, recs):
        paths = {p for r in recs for k in ('data', 'shared_data') for p in r.get(k, []) if p.endswith(('.asm', '.inc'))}
        paths |= {'asm/%s_hooks.asm' % mod}
        for p in list(paths):
            paths |= R.asm_includes(p)
        paths = [p for p in paths if not p.startswith('asm/lib/')] + ['nexclash/%s.py' % mod]
        return {p: open(os.path.join(ROOT, p), encoding='utf-8', errors='replace').read()
                for p in paths if os.path.exists(os.path.join(ROOT, p))}
    fail, old = [], []
    for mod in sorted({m for m, _ in _engines()}) if engines is None else engines:
        recs = [r for r in records if r.get('engine') == mod]
        got = hooklib.new_engine_problems((source or read)(mod, recs))
        every = [x for x in got if hooklib.NO_INDEX in x]
        fail.extend('%s: %s' % (mod, x) for x in every)
        got = [x for x in got if x not in every]
        if not got:
            continue
        done = all(_alpha().released(r) or (is_new and not is_new('docs/records/%s.json' % r['name']) and not (strict and _alpha().shown(r)))
                   for r in recs) if recs else bool(is_new) and not is_new('nexclash/%s.py' % mod)
        old.append(mod) if done else fail.extend('%s: %s' % (mod, x) for x in got)
    return fail, old


def asm_contract_selfcheck():
    """-> failures: a new engine with a fault fails; a marked one and one on main do not"""
    recs = [dict(name=n, engine=n) for n in ('new', 'main')] + [dict(name='marked', engine='marked', mark='beta')]
    f, old = asm_contract(['new', 'main', 'marked'], recs, is_new=lambda rel: 'main' not in rel,
                          source=lambda m, r: {'asm/%s_hooks.asm' % m: ' nextreg 0x07,0\n'})
    ok = len(f) == 1 and f[0].startswith('new: ') and old == ['main', 'marked']
    g = asm_contract(['marked'], recs, is_new=lambda rel: False,
                     source=lambda m, r: {'asm/x_hooks.asm': ' ld bc,0x303B\n'})[0]
    ok = ok and len(g) == 1 and g[0].startswith('marked: ')
    return [] if ok else ['asm_contract self-check failed: %r %r %r' % (f, old, g)]


def alpha_contract(records=None, is_new=None, stale=None, form=None):
    """Every alpha (nexclash/alpha.py): its mark is well formed and its check saw this very build and source; what it is let off is
    said, one line a game. stale, form: tools/marks.py alpha_stale / problems, or planted ones. -> (fail lines, warn lines)"""
    from nexclash import records as R
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import marks
    alpha, fail, warn = _alpha(), [], []
    recs = [r for r in (R.all_records() if records is None else records) if alpha.shown(r)]
    is_new = (is_new or is_new_known()) if recs else None
    for r in recs:
        fail.extend('mark: ' + x for x in (form or marks.problems)(r))
        why = (stale or marks.alpha_stale)(r)
        if why:                                 # a rebuild by a shared change on main is no fault of the next branch
            (fail if not is_new or is_new('docs/records/%s.json' % r['name']) else warn).append(
                '%s: %s: python tools/alphacheck.py -d FOLDER again' % (r['name'], why))
        warn.append(alpha.open_line(r))
    return fail, warn


def alpha_contract_selfcheck():
    """-> failures. An alpha is let off paint and the figures' comparison and named; not the assembly rules, nor anything at its beta (strict, on
    main too); a beta or an unmarked game is let off nothing; a mark that says too little or a check of another build fails."""
    import copy
    base = {'name': 'a', 'engine': 'a', 'outputs': {'sprites': {'md5': 'x'}}, 'mark': {'mark': 'alpha', 'version': '1.0', 'history': [
        {'version': '1.0', 'mark': 'alpha', 'by': 'alpha check', 'earned': '2026-12-31', 'build': 'x',
         'evidence': dict(emulator='e', frames=3000, compared=2000, build='x', sources='s')}]}}
    thin = copy.deepcopy(base)
    del thin['mark']['history'][0]['evidence']['frames']
    beta = copy.deepcopy(base)
    beta['mark']['mark'] = beta['mark']['history'][0]['mark'] = 'beta'
    asked = {'a': {'auto'}}
    paint = lambda r, **k: bool(paint_contract(['a'], asked, set(), [r], lambda recs, rule: (False, 'no'), **k)[0])
    own = lambda r, new=True, **k: bool(own_contract(['a'], [r], lambda rel: new, lambda m: "RECOLOUR = {'roles': {}}", [], **k)[0])
    asm = lambda r, new=True, **k: bool(asm_contract(['a'], [r], lambda rel: new, lambda m, x: {'asm/a_hooks.asm': ' nextreg 0x07,0\n'}, **k)[0])
    none = {'name': 'a', 'engine': 'a'}
    got = [paint(base), paint(base, strict=True), paint(beta), paint(none), own(base), own(base, False, strict=True), own(beta), own(none),
           asm(base), asm(base, False), asm(base, False, strict=True), asm(beta), asm(none)]
    bad = [] if got == [False, True, True, True, False, True, False, True, True, False, True, False, True] else ['alpha_contract self-check: %s' % got]
    ok = lambda r, why=None, new=True: alpha_contract([r], lambda rel: new, lambda _: why)
    if ok(base)[0] or 'open for beta' not in ok(base)[1][0] or not ok(thin)[0] or not ok(base, 'moved')[0] or ok(base, 'moved', False)[0] or ok(beta) != ([], []):
        bad.append('alpha_contract self-check: %r %r %r' % (ok(base), ok(thin), ok(beta)))
    return bad


def engine_one(engine, strict=True):
    """The source-only engine contract lines of the upload for one engine (negative controls counted, auto(), on_desync):
    runner precheck; tools/alphacheck.py for what an alpha is asked too (strict=False)."""
    fail, _ = negatives_contract([engine], legacy=NEG_LEGACY & {engine})
    out = [x for t, xs in fail.items() for x in ['%s: %s' % (t, y) for y in xs]]
    if os.path.exists(os.path.join(ROOT, 'nexclash', engine + '.py')):
        out += ['%s: %s' % (t, y) for t, xs in auto_contract().items() for y in xs if y in ('nexclash/%s.py' % engine, engine)]
        out += own_contract([engine], strict=True)[0] if strict else []
        out += asm_contract([engine], strict=True)[0]
    return out


def lf_size(f):
    """Bytes as committed (LF): an autocrlf checkout on Windows adds one per line and failed 18 budgets.
    Hand-written bytes only: a list `records views` writes grows a line with every game, and no one can condense it."""
    return len(GENERATED.sub(b'', open(f, 'rb').read().replace(bytes([13, 10]), bytes([10]))))


def lesson_bytes(f):
    """Bytes of a note's "## Lessons" and "## Lesson use": the shared store (knowledge.py reads them by bullet), not the page a
    session reads. A known lesson met again is one more bullet there, so the page's budget leaves them out."""
    b = open(f, 'rb').read().replace(bytes([13, 10]), bytes([10]))
    return sum(len(x) for x in re.findall(rb'^## Lesson(?:s| use)[ ]*$.*?(?=^## |\Z)', b, re.M | re.S))


def for_game(warn, names):
    """The warnings of one game, and one line for the rest (they are on main already, and hid the game's own). -> ({title: lines}, line or '')"""
    mine = re.compile(r'(?<![A-Za-z0-9_])(%s)(?![a-z0-9])' % '|'.join(re.escape(n) for n in sorted(names, key=len, reverse=True)))
    own = {k: [x for x in v if mine.search(x)] for k, v in warn.items()}
    own = {k: v for k, v in own.items() if v}
    n, kinds = sum(map(len, warn.values())) - sum(map(len, own.values())), len([k for k in warn if len(own.get(k, ())) < len(warn[k])])
    return own, '%d warning line(s) of %d kind(s) are not of %s: `python tools/doccheck.py --all` shows them' % (n, kinds, min(names, key=len)) if n else ''


def branch_names():
    """On a branch add-<game>: the game's name and its record's engine files; else an empty set"""
    import stoplog
    game = stoplog.branch_game(ROOT)
    if not game:
        return set()
    try:
        with open(os.path.join(ROOT, 'docs', 'records', game + '.json'), encoding='utf-8') as f:
            rec = json.load(f)
    except (OSError, ValueError):
        rec = {}
    return {game} | set(rec.get('own_modules', []))


def for_game_selfcheck():
    w = {'a': ['nexclash/zed.py  x', 'nexclash/zedx.py  y'], 'b': ['12 engines from before'], 'c': ['zed_ed1 blocked']}
    own, line = for_game(w, {'zed'})
    ok = own == {'a': w['a'][:1], 'c': w['c']} and line.startswith('2 warning line(s) of 2 kind(s) are not of zed') and for_game({}, {'zed'}) == ({}, '')
    return [] if ok else ['tools/doccheck.py for_game: %r %r' % (own, line)]


def doc_files(root):
    """Every file the documents are taken from: git's tracked and new ones; without git (a release zip) those MANIFEST.json
    names and every other one found by a walk, run folders (their own .gitignore of "*") left out."""
    if os.path.exists(os.path.join(root, '.git')):      # untracked new notes too, NUL-delimited (Codex T6)
        out = subprocess.run(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard'], cwd=root, capture_output=True,
                             text=True, encoding='utf-8').stdout.split('\0')
        if any(out):
            return sorted(f for f in out if f)
    found = set()
    man = os.path.join(root, 'MANIFEST.json')
    if os.path.exists(man):
        with open(man, encoding='utf-8') as f:
            found.update(json.load(f).get('files', {}))
    for at, dirs, names in os.walk(root):
        ignore = os.path.join(at, '.gitignore')
        if at != root and '.gitignore' in names and open(ignore, encoding='utf-8', errors='replace').read().split()[:1] == ['*']:
            dirs[:] = []
            continue
        dirs[:] = [d for d in dirs if d not in ('.git', '__pycache__', 'dist', 'node_modules')]
        found.update(os.path.relpath(os.path.join(at, n), root).replace(os.sep, '/') for n in names)
    return sorted(found)


PATH_RE = re.compile(r'(?<![\w/.])((?:nexclash|docs|asm|games|tools|\.claude|\.github)/[\w./-]+\.(?:py|md|asm|json|yml|txt|bat)(?:\.gz)?)')
PLACEHOLDER_RE = re.compile(r'\.\.\.|(?<![A-Z])(?:GAME|NAME|SLUG)(?![A-Z])')     # games/GAME.md, asm/..._hooks.asm


def named_paths(line):
    """The repository files a line of a document names."""
    out = []
    for m in PATH_RE.finditer(line):
        p = m.group(1).rstrip('.')
        if p.startswith('docs/profiles/') and p.endswith('_colours.json'):
            continue                                    # a game's optional painted-colour file: absent until painted
        if '<' not in p and '*' not in p and p not in SIBLING and not PLACEHOLDER_RE.search(p):
            out.append(p)
    return out


def missing_path_problems(found, pins, base):
    """found: {"document path": where} of the named files that are not there; pins: docs/audit_open.json "paths", shrink-only;
    base: that list at the merge base, None when there is none. -> (failures, warnings: a pin no longer missing only warns, since
    a game's pull request that brings the file may not touch the shared list)"""
    bad = ['%s  %s: no such file: correct the name' % (found[k], k.split(' ', 1)[1]) for k in sorted(found) if k not in pins]
    bad += ['docs/audit_open.json paths: "%s" was added (the list only shrinks: correct the document)' % k
            for k in pins if base is not None and k not in base]
    return bad, ['docs/audit_open.json paths: "%s" is no longer missing: take it out' % k for k in pins if k not in found]


def missing_path_pins():
    """-> (the list now, the list at the merge base or None)"""
    def pins(text):
        return json.loads(text).get('paths')
    with open(os.path.join(ROOT, 'docs', 'audit_open.json'), encoding='utf-8') as f:
        now = pins(f.read()) or []
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import learncheck
    base = learncheck.merge_base()
    r = base and subprocess.run(['git', 'show', base + ':docs/audit_open.json'], cwd=ROOT, capture_output=True, text=True,
                                encoding='utf-8')
    return now, pins(r.stdout) if r and not r.returncode else None


def record_problems(records):
    """What a record may not say, asked of all of them here too: a game's pull request changes its record and does not run
    selftest's tool checks. -> {title: failures}"""
    sys.path.insert(0, ROOT)
    from nexclash import diskset, records as R
    out = {'evidence category / level / scope (records.evidence_problems)': [b for r in records for b in R.evidence_problems(r)],
           'tape and disk sets (diskset.check_record)': ['%s: %s' % (r['name'], b) for r in records for b in diskset.check_record(r)]}
    return {k: v for k, v in out.items() if v}


NOT_NOTES = ('Approved for the alpha', 'In your own Python', 'KEY', 'Zed')     # "- Word:" in the tools that is no notes line ...
MADE_UP_RE = re.compile(r'^Routine (ADDR|0x[0-9A-Fa-f]+)$')                  # ... and the routines of their self-checks
FORMS_MISSING = ()                                                           # read and on no page yet: shrink-only
FORM_RE = re.compile(r"(?<![\w-])- ([A-Z][A-Za-z0-9'/ -]{1,40}?(?: %d)?):|_note_line\(\w+, '([^'%]+)'")
NUMBER_RE = re.compile(r'\b(?:\d+|N|K)\b|%d')


def missing_forms(sources, pages):
    """The `- Key:` lines tools/runner.py and tools/bulkmode.py name that neither docs/NOTES_LINES.md nor docs/BULK.md
    (the standing answers file) has. sources: their texts; pages: the two pages' text. -> the keys"""
    keys = {a or b for s in sources for a, b in FORM_RE.findall(s)}
    have = NUMBER_RE.sub('#', pages)
    return sorted(k for k in keys if k not in NOT_NOTES and not MADE_UP_RE.match(k)
                  and not re.search(r'(?<![\w-])%s(?![\w-])' % re.escape(NUMBER_RE.sub('#', k)), have))


def unknown_lessons(text, have):
    """The lessons a page names that do not exist: every `lesson.NAME`, and the backticked names of an "In files of their
    own (... lessons --show lesson.NAME)" list. have: the names there are. -> names"""
    named = set(re.findall(r'\blesson\.([a-z0-9]+(?:-[a-z0-9]+)+)', text))
    for part in re.findall(r'lessons --show lesson\.NAME`\)(.*?)(?=\n[-#\n]|\Z)', text, re.S):
        named.update(re.findall(r'`([a-z0-9]+(?:-[a-z0-9]+){2,})`', part))
    return sorted(named - set(have))


def page_problems():
    """-> ({title: failures}, the forms still on no page)"""
    def read(p):
        with open(os.path.join(ROOT, p), encoding='utf-8') as f:
            return f.read()
    out, owed = {}, []
    if os.path.exists(os.path.join(ROOT, 'docs', 'NOTES_LINES.md')):
        got = missing_forms([read('tools/runner.py'), read('tools/bulkmode.py')], read('docs/NOTES_LINES.md') + read('docs/BULK.md'))
        owed = [k for k in got if k in FORMS_MISSING]
        out['notes line a tool names, not in docs/NOTES_LINES.md (write its form there)'] = [
            '- %s:' % k for k in got if k not in FORMS_MISSING]
    have = {os.path.basename(p)[:-5] for p in glob.glob(os.path.join(ROOT, 'docs', 'kb', 'lessons', '*.json'))}
    pages = glob.glob('docs/*.md') + glob.glob('docs/stages/*.md') + glob.glob('docs/techniques/*.md') + ['CLAUDE.md', 'AGENTS.md']
    out['a page names a lesson that does not exist (docs/kb/lessons)'] = [
        '%s  %s' % (p.replace(os.sep, '/'), n) for p in pages if os.path.exists(p) for n in unknown_lessons(read(p), have)]
    return {k: v for k, v in out.items() if v}, owed


def repair_selfcheck():
    """-> failures: planted faults for the record checks, the missing-path list, the file list without git and the rules that
    spare older work when nothing tells which is older."""
    global newness
    bad = []
    planted = {'name': 'planted', 'status': {'evidence': {'planted_category': {'level': 'x'}}},
               'inputs': {'tapes': [{'set': 'a', 'files': [{'name': 'a.tap'}]}]}}
    if len(record_problems([planted])) != 2 or record_problems([{'name': 'clean'}]):
        bad.append('record_problems: %r' % record_problems([planted]))
    if named_paths('`docs/NOPE_PLANTED.md`, games/GAME.md, asm/..._hooks.asm, docs/profiles/x.json.gz') != [
            'docs/NOPE_PLANTED.md', 'docs/profiles/x.json.gz']:
        bad.append('named_paths')
    got = [tuple(map(len, missing_path_problems(f, p, b))) for f, p, b in (({'a b': 'a:1'}, [], None), ({'a b': 'a:1'}, ['a b'], ['a b']),
                                                               ({}, ['a b'], ['a b']), ({'a b': 'a:1'}, ['a b'], []))]
    if got != [(1, 0), (0, 0), (0, 1), (1, 0)]:      # new missing fails; pinned; back again warns; added to the list fails
        bad.append('missing_path_problems: %r' % got)
    with tempfile.TemporaryDirectory() as z:
        for rel, body in (('MANIFEST.json', '{"files": {"games/x.md": ""}}'), ('games/x.md', ''), ('docs/stages/new.md', ''),
                          ('run/.gitignore', '*\n'), ('run/notes.md', '')):
            os.makedirs(os.path.dirname(os.path.join(z, rel)) or z, exist_ok=True)
            with open(os.path.join(z, rel), 'w') as f:
                f.write(body)
        got = [f for f in doc_files(z) if f.endswith('.md')]
        if got != ['docs/stages/new.md', 'games/x.md']:
            bad.append('file list without git: %r' % got)
    got = missing_forms(["_note_line(text, 'Pace pass')", 'a `- Look moment %d:` line, `- Planted form: x`, - Routine 0x9000: y'],
                        'only - Look moment K: is here, and `- Pace pass: 0xADDR`')
    if got != ['Planted form']:
        bad.append('missing_forms: %r' % got)
    text = ('card lesson.there-it-is, lesson.not-there-at-all\n- In files of their own (`x lessons --show lesson.NAME`): `one-two-three`,\n'
            '  `not-in-files`.\n- other `free-of-this-check`\n')
    got = unknown_lessons(text, ['there-it-is', 'one-two-three'])
    if got != ['not-in-files', 'not-there-at-all']:
        bad.append('unknown_lessons: %r' % got)
    keep, newness = newness, lambda *a: (None, None)
    try:
        recs = [{'name': 'old', 'engine': 'old'}]
        f = asm_contract(['old'], recs, source=lambda m, r: {'asm/old_hooks.asm': ' nextreg 0x07,0\n'})
        g = own_contract(['old'], recs, begun=[], source=lambda m: "RECOLOUR = {'roles': {}}")
        if f != ([], ['old']) or g != ([], ['old']):
            bad.append('no merge base: older engines fail as new ones: %r %r' % (f, g))
    finally:
        newness = keep
    return bad


def main():
    os.chdir(ROOT)
    files = sorted(set(doc_files(ROOT)) | {f.replace(os.sep, '/') for f in glob.glob('docs/*.md')} | {'CLAUDE.md'})   # glob: '\' on Windows listed every doc twice
    docs = [f for f in files if f.endswith('.md') and os.path.exists(f)]
    fl, st, mods = cli_flags(), selftest_flags(), module_names()
    heads, c2 = headings()
    fail, warn = collections.defaultdict(list), collections.defaultdict(list)
    gone = {}                                           # "document path" -> where, of named files that are not there
    for d in docs:
        sink = warn if d.startswith('games/') else fail
        for i, line in enumerate(open(d, encoding='utf-8'), 1):
            loc = '%s:%d' % (d, i)
            for m in re.finditer(r'python3? nexclash\.py\s+([a-z]+)((?:\s+[^`|;)]*)?)', line):
                cmd, rest = m.group(1), m.group(2) or ''
                if cmd not in fl:
                    if cmd not in SKIP_WORDS:
                        sink['unknown nexclash.py command'].append('%s  %s' % (loc, cmd))
                    continue
                for f in re.findall(r'(?<![\w-])(--[a-z][a-z0-9-]*)', rest):
                    if f not in fl[cmd]:
                        sink['unknown flag of nexclash.py ' + cmd].append('%s  %s' % (loc, f))
            for m in re.finditer(r'selftest(?:\.py)?((?:\s+(?:--[a-z-]+|<[^>]+>|[a-z_0-9]+))+)', line):
                for f in re.findall(r'--[a-z][a-z-]*', m.group(1)):
                    if f not in st:
                        sink['unknown selftest.py flag'].append('%s  %s' % (loc, f))
            for m in re.finditer(r'python3? -m nexclash\.([A-Za-z_0-9]+)', line):
                if m.group(1) not in mods:
                    sink['python -m: no such module'].append('%s  %s' % (loc, m.group(1)))
            for m in re.finditer(r'\b([a-z_0-9]+)\.([a-z_][A-Za-z_0-9]*)\(', line):
                mod, fn = m.groups()
                if mod in mods and mod != 'nexclash' and fn not in mods[mod]:
                    sink['module.function not found'].append('%s  %s.%s' % (loc, mod, fn))
            for m in re.finditer(r'\b(PLAYBOOK|LEARNINGS|BRIEFING|TECHNIQUES)\s+((?:[Ss]tage \d)|[A-C]\d+[a-z]?|\d+(?:\.\d+)?[a-z]?)(?:\s+#(\d+))?', line):
                doc, sec, num = m.groups()
                if not has_section(heads, doc, sec):
                    sink['section reference not found'].append('%s  %s %s' % (loc, doc, sec))
                if num and sec == 'C2' and int(num) not in c2:
                    sink['BRIEFING C2 item not found'].append('%s  #%s' % (loc, num))
            for m in re.finditer(r'C2 #(\d+)', line):
                if int(m.group(1)) not in c2:
                    sink['BRIEFING C2 item not found'].append('%s  #%s' % (loc, m.group(1)))
            for p in named_paths(line):
                if not os.path.exists(p):
                    gone.setdefault('%s %s' % (d, p), loc)
    mp, back = missing_path_problems(gone, *missing_path_pins())
    if mp:
        fail['path does not exist'].extend(mp)
    if back:
        warn['path pinned as missing is there again'].extend(back)
    pp, owed = page_problems()
    for k, v in pp.items():
        fail[k].extend(v)
    if owed:
        warn['notes line a tool reads, on no page yet (doccheck.FORMS_MISSING)'].extend('- %s:' % k for k in owed)
    rp = repair_selfcheck()
    if rp:
        fail['doccheck self-check'].extend(rp)
    if not newness()[0]:
        warn['no release manifest and no merge base with origin/main, upstream/main or main: new and old engines cannot be told '
             'apart, so the rules that spare older ones only warn'].append('git fetch origin main')
    for k, v in engine_contract().items():
        fail[k].extend(v)
    if unwritten():
        warn['registered sites table, its engine not written yet'].extend('nexclash/%s.py' % m for m in sorted(unwritten()))
    if unwritten_selfcheck():
        fail['engine contract: unwritten engine self-check'].extend(unwritten_selfcheck())
    cf, cw, cs = colour_rule_notes()
    key = 'notes read the figure colour from the screen (owner rule 2026-12-22, doccheck.colour_rule_notes)'
    fail[key].extend(cf + colour_rule_selfcheck())
    fail[key].extend('%s  fixed: remove it from doccheck.COLOUR_FROZEN' % x for x in cs)
    if cw:
        warn[key].extend(cw)
    if not fail[key]:
        del fail[key]
    for k, v in auto_contract().items():
        fail[k].extend(v)
    for k, v in copied_pins().items():
        fail[k].extend(v)
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from nexclash import records as _records   # assembly a record's sources INCLUDE must be in its data / shared_data
    for k, v in record_problems(_records.all_records()).items():
        fail[k].extend(v)
    nf, nw = negatives_contract()
    for k, v in nf.items():
        fail[k].extend(v)
    for k, v in nw.items():
        warn[k].extend(v)
    pf, pw = paint_contract()
    if paint_contract_selfcheck():
        fail['engine contract: paint_contract self-check'].extend(paint_contract_selfcheck())
    for k, v in pf.items():
        fail[k].extend(v)
    for k, v in pw.items():
        warn[k].extend(v)
    of, old = own_contract()
    if of + own_contract_selfcheck():
        fail['engine contract: figures are compared with the original (nexclash/lookcheck.py own)'].extend(of + own_contract_selfcheck())
    if old:
        warn['engine contract: figures not yet compared with the original'].append('%d engines from before (python -m nexclash.lookcheck '
                                                                                  'lists them)' % len(old))
    af, old = asm_contract()
    if af + asm_contract_selfcheck():
        fail['engine contract: new assembly (nexclash/hooklib.py new_engine_problems)'].extend(af + asm_contract_selfcheck())
    if old:
        warn['engine contract: older assembly the new-engine rules would not pass'].append('%d engines from before' % len(old))
    af, aw = alpha_contract()
    if af + alpha_contract_selfcheck():
        fail['alpha: the mark and its check (nexclash/alpha.py)'].extend(af + alpha_contract_selfcheck())
    if aw:
        warn['alpha: EXPERIMENTAL, not checked properly'].extend(aw)
    from nexclash import jnext as _jnext       # play profiles kept here name the bytes the input must change
    for f in sorted(glob.glob('docs/profiles/*.json')):
        try:
            prof = json.load(open(f, encoding='utf-8'))
        except ValueError:
            continue
        for x in _jnext.profile_problems(prof):
            fail['play profile: keys not checked to reach play (jnext.profile_problems)'].append(
                '%s  %s' % (f.replace(os.sep, '/'), x))
    inc = [b for r in _records.all_records() for b in _records.include_problems(r)]
    if inc:
        fail['record dependencies: assembly INCLUDEs not listed (records.include_problems)'].extend(inc)
    gp = [b for r in _records.all_records() for b in _records.grade_problems(r)]
    if gp:
        fail['recording grade / defer flag (records.grade_problems)'].extend(gp)
    bl = [_records.blocked_line(r) for r in _records.all_records() if r.get('blocked')]
    if bl:                                # skipped by every check, said every run (records.py `blocked`)
        warn['blocked records: reference files missing, skipped by the checks (records.py blocked)'].extend(bl)
    bp = [b for r in _records.all_records() for b in _records.blocked_problems(r)]
    if bp:
        fail['blocked flag malformed (records.blocked_problems)'].extend(bp)
    if stale_selfcheck():
        fail['doccheck self-check'].extend(stale_selfcheck())
    sf, sw = stale_stamps()
    if sf:
        fail['STALE STAMP: a stamp this branch left behind (stale_stamps)'].extend(sf)
    if sw:
        warn['stamp missing or stale (stale_stamps)'].extend(sw)
    views = _records.views(check=True)    # CI runs this as its own step; a local run must say so too (#500 merged red)
    if views:
        fail['generated views out of date: run `python -m nexclash.records views`'].extend(v.replace(os.sep, '/') for v in views)
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import techindex                      # technique cards, predicates, recipes (docs/techniques/STANDARD.md)
    fail['technique cards / recipes (python tools/techindex.py)'].extend(room_left(x, _main_words) for x in techindex.check())
    if room_left('docs/techniques/a.md: 610 words > 600 (size budget)', lambda p: 580).count('room for 20 more') != 1:
        fail['technique cards / recipes (python tools/techindex.py)'].append('tools/doccheck.py room_left self-check failed')
    if not fail['technique cards / recipes (python tools/techindex.py)']:
        del fail['technique cards / recipes (python tools/techindex.py)']
    import knowledge                      # records' predicate values, docs/risks.json, the export (tools/knowledge.py)
    kb = knowledge.check()
    if kb:
        fail['knowledge data (python tools/knowledge.py check)'].extend(kb)
    import learncheck                     # lessons dispositioned, technique use, probes, new cards (docs/LEARNING.md)
    lb = learncheck.check({'heads': heads, 'c2': c2, 'mods': mods, 'cli': fl, 'has_section': has_section})
    if lb:
        fail['learning loop (python tools/learncheck.py)'].extend(lb + learncheck.example(lb))
    for f, cap in BUDGET.items():
        if os.path.exists(f) and lf_size(f) > cap:
            fail['over size budget (consolidate, docs/MAINTAIN.md)'].append('%s  %d > %d bytes' % (f, lf_size(f), cap))
    for f in glob.glob('games/*.md'):
        cap = GAME_BUDGET
        if lf_size(f) - lesson_bytes(f) > cap:
            fail['over size budget (consolidate, docs/MAINTAIN.md)'].append('%s  %d > %d bytes, lesson sections apart' % (
                f.replace(os.sep, '/'), lf_size(f) - lesson_bytes(f), cap))
    from stage_close import stale_stage                  # a released game's `Stage:` line (with its own planted cases)
    for f in glob.glob('games/*.md'):
        rec = os.path.join('docs', 'records', os.path.basename(f)[:-3] + '.json')
        words = stale_stage(open(f, encoding='utf-8').read())
        if words and os.path.exists(rec) and (lambda r: r.get('mark') or r.get('verified'))(json.load(open(rec, encoding='utf-8'))):
            warn['released game whose `Stage:` line still speaks of a failed or open check (tools/stage_close.py)'].append(
                '%s  "%s"' % (f.replace(os.sep, '/'), words))
    if for_game_selfcheck():
        fail['doccheck self-check'].extend(for_game_selfcheck())
    names, rest = branch_names() if '--all' not in sys.argv else set(), ''
    if names:
        warn, rest = for_game(warn, names)
    for title, d in (('WARN', warn), ('FAIL', fail)):
        if title == 'FAIL' and rest:
            print('WARN ' + rest)
        for k, v in d.items():
            print('%s %s (%d)' % (title, k, len(v)))
            for x in v[:40]:
                print('     ' + x)
    print('doccheck: %s (%d docs)' % ('FAIL' if fail else 'PASS', len(docs)))
    return 1 if fail else 0


if __name__ == '__main__':
    sys.exit(main())
