"""Evidence records: one JSON file per game in docs/records/ - what the game's build depends on, how
to rebuild it without a recording, how to re-verify it, its verified outputs and its status.

Why: re-proving every game at every release does not scale (1,000 games x an RZX replay each).
A verification is evidence about exact inputs. Each record keeps two stamps of those inputs
(per-file hashes of everything the build reads):
  checked   - the rebuilt outputs matched the verified MD5s (seconds per game, no recording);
  verified  - the outputs were replayed against the recordings and PASSED (minutes to hours).
A verified stamp follows the game's OUTPUT BYTES, not its source files (owner, 2026-12-03). plan():
  1 any dependency changed since `checked`, own or shared -> REBUILD. The same MD5s = the same build: `checked` is
    refreshed, `verified` stays as it is (its date and hashes are the history of when it was earned).
    engines.py / detectors.py (REBUILD_ONLY) count only when what THIS game reads in them changed: the table rows
    up to the one that accepts its snapshot, and the definitions those and its modules use (dispatch_digest()).
  2 RE-VERIFY only when (verify_due(); each rule is one `if` there):
    a the rebuilt outputs differ from the verified MD5s (the run finds it and FAILS the game: selftest run_one);
    b the recordings / inputs or the verify recipe changed (VERIFY_FIELDS), or another system ROM is supplied;
    c a declared verifier fault covers the game (VERIFIER_FAULTS);
    d --full; or the game was never verified.
  3 shared files changed since a CANARY's verification -> that canary replays (CANARIES: a small set chosen to run
    the shared verification code; it replaces "one representative per engine").
Unchanged games are not touched. STATUS.md's table, VERIFICATION.md's checksum list and
docs/profiles/verified.json are generated from the records (views(); `python -m nexclash.records
views`; GAMES.md too, with docs/games_table.json), so a game session edits only its own record.

    python -m nexclash.records plan            what the current tree needs (no running)
    python -m nexclash.records views [--check] regenerate (or check) the generated views
    python -m nexclash.records deps GAME       the files GAME's build depends on
    python -m nexclash.records selfcheck       plan() on synthetic stamps (selftest --tools runs it)
    python -m nexclash.records defer GAME --reason TEXT | --clear   raise / clear the defer-to-a-person flag
    python -m nexclash.records attach PRIMARY SNAPSHOT [--name NAME] [...]   another dump of a converted game: its own
                                               record, built with PRIMARY's engine (nexclash/editions.py, docs/EDITIONS.md)

A .py / .asm / .inc dependency counts as changed when its CODE changed, not its text (changed(), _same_code()).

Record fields (docs/records/<name>.json; copy the nearest record, then edit):
  name            file stem; selftest's work folder
  order           STATUS.md row order (unique; next free number)
  game, doc       STATUS title source / games/<doc>
  engine          engine key
  representative  not read since 2026-12-03 (was: the game re-verified per engine when shared files change;
                  CANARIES replaced it). Left in the records; a new record need not carry it
  reference       folder under specnext/reference/
  inputs          snapshot + recordings: name (canonical name selftest copies to), md5, path (under
                  the reference folder; maintainers fill it); "missing": why = not in the references yet (the
                  verify that needs it is skipped, nothing stamped; the rebuild and the reworks run);
                  a recording's played_by: human (absent) | machine | unconfirmed, machine_run its details (grade());
                  tapes (a game built from its tape files, nexclash/tapeset.py): [{set, files: [{name, md5, path}]}]
                  alternative releases, each its files in order; the rebuild and verify pass set 0 (`--tape`), every
                  other set must rebuild the same outputs; a file two sets share has one name (staged once)
                  assets (other reference files the build reads, e.g. painted art): [{name, md5, path}], staged
                  under assets/ of the input folder ($NEXCLASH_INPUT_ROOT)
  modules         nexclash modules the build imports (closure computed); own_modules = the engine's
  data            own data files (profile, .asm, ...); shared_data = data shared with other games
  rebuild         auto args (no recording), rzx used by the build, decisions (stored analysis facts)
                  or {"cmd": "convert"} for plain-only games
  verify          auto args, rzx (recordings verified against), auto_record, minutes (rough cost),
                  differential false + note for games verified only by analysis; superseded = the build that
                  replaced this one (also in a rework's verify): still rebuilt (its MD5s), no longer replayed
  outputs         {plain|sprites: {file, md5}} the rebuild must reproduce
  repro           extra builds (old strategies) with their own outputs
  status          STATUS.md columns: title, engine_col, build, software, hardware, next
  start_pc        "0xC101": the builds other than the plain one start there on purpose, not at the snapshot's PC (a
                  start state inside a draw). Every boot of a finished build ends there, and the start-up tail must
                  get there, at once or through code
                  of its own below 0x4000 (nextboot.own_start); the original stays at the snapshot
  checks          quick per-game checks run with every rebuild (e.g. "asm2profile:<profile>")
  rework          opt-in reworks: [{name, version, args, env (e.g. NEXCLASH_REWORK), inputs (its own: missing ones
                  skip the rework, never the base), rebuild / verify (as the record's), outputs, proof (PRF1 line), note}]
                  accepted_pixel_tests: [{rzx, address, pc, count, why}] (hex strings) the yolk128 verifier accepts exactly:
                  an extra cell, another count or a listed cell that no longer fails still fails (reported "PASSED with N accepted")
  pin             shared behaviour the game keeps ({"altrom_fill": "rom3"}): auto rebuilds it so and skips the ROM
                  path check (it verifies as it was verified)
  rom_paths_known ROM differences the ROM path check lists as KNOWN, not faults: [{image, from, to, why}]
                  (hex addresses; nextboot.rom_paths known; Knight Tyme's Bridge star map; image "rom0": the
                  128K's ROM 0 run where the build brings none)
  excluded        reason string: plan() never rebuilds or re-verifies this game (--affected, release,
                  --full); `selftest.py --game NAME [--verify]` still runs it explicitly
  canary          1 = tool-chain canary stage 1, 2 = stage 2 (selftest --canary); canary_quick =
                  frames of the stage-2 quick verify
  grade           optional, only to state a LOWER grade than the recordings give (GRADES; grade()); a rework too
  blocked         {reason, since, missing}: reference files the game needs are not available (owner, 2026-12-19). Every
                  automatic check skips it with a WARN (plan's own count, selftest --affected / --full / release,
                  dispatch check, a stale stamp warns); every build of it (`--game`, nexclash.py auto, the runner)
                  WARNs and still runs with the inputs there are. reason, since (YYYY-MM-DD) required; missing: paths
                  under specnext/reference/. Not a recipe field: setting or clearing it rebuilds nothing
  defer           {reason, date}: a conversion built on machine recordings hit complications - a person plays it
                  next (`defer` above); shown in the views until cleared
  edition         the name of the PRIMARY record whose engine builds this dump of the game: an edition is its own record
                  (inputs, outputs, build, verification) with the primary's engine, modules, data, pin and rebuild args
                  (editions.problems). The views list it under its primary. Without a verify recipe it is built, NOT verified
  speed           the speed tag of the default build (nexclash/speedtag.py; written by tools): never a gate, not a recipe field
  checked / verified   stamps written by selftest --stamp (dependency hashes, date); never by hand
"""
import ast
import glob
import hashlib
import json
import os
import posixpath
import re
import subprocess
import sys
import tempfile
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from .recstore import RECORDS, load, all_records, rom_identity       # reading: build modules import recstore, not this file
from .boardmark import board_say
from . import alpha, speedtag
PKG = os.path.join(ROOT, 'nexclash')
# Every build and verification goes through the build core (the command code of auto / verify / convert ...: nexclash/
# buildcore.py) and the engine table. nexclash.py is only the launcher (a command table and a loop, no build or verify
# code) and is NOT a dependency: a change to a development-only command never makes a game due.
ALWAYS = ['nexclash/buildcore.py', 'nexclash/engines.py', 'nexclash/detectors.py']
# The shared modules the build core itself runs for every game, whatever its engine: finish_outputs (z80tonex automap_off,
# nextboot automap_check / nexload_check), the ROM path check and check status (nextboot, runchecks), the record pin
# (recstore). Their import closure is part of every record's dependencies, besides the closure of its own `modules`.
CORE_MODULES = ('z80tonex', 'nextboot', 'runchecks', 'recstore')
# Engine dispatch (engines.find) runs the detector of every engine ahead of the game's own in the table, on the
# snapshot, and the first that accepts builds it: which engine builds a game is a function of that code. The
# detectors are all in nexclash/detectors.py (an engine module is imported only AFTER its detector accepted), so
# dispatch_closure() is part of every game's dependencies, whatever its own modules are: detectors.py, identify.py
# (the detectors call identify.identify), the function-level imports of those two (identify's dizzy5) and what all of
# them import at module level, transitively. detectors.py is REBUILD_ONLY (a detector can only change WHICH engine
# builds a game; an unchanged build MD5 proves it did not). selftest --tools: dispatch_trace_check fails on any module
# engines.find runs or imports that is not a dependency of a game, and on an engine module imported before one accepted.
DISPATCH_MODULES = ('detectors', 'identify', 'footprint')      # their function-level imports run in dispatch too
# Development-only modules: they analyse or record, and never make or judge a .nex. No record's closure may hold one
# (selftest --tools: dependency_rule_check); a build or verify module that needs a piece of one moves it to a shared
# module (recstore, ulaimg ...). records.py is here too: build code reads the records through recstore.py.
DEV_ONLY = ('devcli', 'search', 'screentext', 'survey', 'surveypred', 'kb', 'gate', 'preview', 'snapinfo', 'memscan',
            'isrinfo', 'drawcost', 'beamlog', 'tape2snap', 'records', 'dma_check', 'dma_simcheck', 'hookprofile', 'sites', 'editions',
            'discover', 'screenread', 'dmalint', 'formats', 'foreign', 'startstate', 'pulses', 'disks', 'diskboot',
            'quicklook', 'scout', 'pictables', 'startkeys', 'walkers', 'borders', 'ulacheck')
# Shared files whose change never replays a CANARY (every game is rebuilt only, as for any change): they run no
# verification code, and any effect they can have on a game shows in its rebuilt MD5s. Keep this list short and
# give the reason; a file that runs verification code never belongs here.
REBUILD_ONLY = {
    'nexclash/engines.py': 'engine registry: a table + a loop that picks the module (engines.py docstring)',
    'nexclash/detectors.py': 'engine detectors: which engine accepts a snapshot, nothing built or verified (detectors.py docstring)',
    'nexclash/footprint.py': 'engine dispatch fallback: names the engine whose sites table a snapshot matches when no detector does (footprint.py docstring)',
}
# Rule 3. The records replayed when a shared file in their closure changed since THEIR verification (name -> why it
# is in the set). Chosen 2026-12-03 by what each closure and recipe exercises, cheapest first (verify minutes); about
# 100 minutes together. A list here, not a record field: adjust it in one place. Add a record when a shared
# verification module is held by none of these (`selftest.py --plan` prints such files).
CANARIES = {
    'chuckie_egg': 'the small closure (simpool, simrun, rzx, dizzy6._rw_simulator); 48K snapshot; selftest canary 1 (15 min)',
    'midnight_resistance': '128K snapshot, the small closure + bootcheck and nextmodel; selftest canary 2 (60 min)',
    'darkman': 'the full closure (verify, machine, z80n, hooklib, dma, dma_check); its own DMA checks; a tape game (2 min)',
    'dizzy6': 'the module that owns _rw_simulator (118 games import it), verified as its own game (2 min)',
    'gunfright': 'DMA checks on a snapshot build (3 min)',
    'gauntlet_tape': 'tape sets (tapeset) on a second engine (5 min)',
    'fantasy_world_dizzy': "the generic TID path of buildcore.py + verify.py: the one a user's own game takes (8 min)",
    'road_runner': 'a 128K tape game (8 min)',
}
# Rule 2c. Declared verifier faults: a verification that PASSED with a faulty verifier proves nothing, and the game's
# outputs do not show it. A maintainer adds a line with the fix: every game whose dependencies hold `file` and whose
# verified stamp is dated before `date` (the first day whose verifications are trusted, YYYY-MM-DD) is due.
# Lines stay (history); a re-verified game is past its date.
#   {'file': 'nexclash/simpool.py', 'date': '2027-01-15', 'reason': 'pooled machines kept the last port state'},
VERIFIER_FAULTS = []


# ------------------------------------------------------------------------------------ records

def save(rec):
    with open(os.path.join(RECORDS, rec['name'] + '.json'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(rec, indent=1, ensure_ascii=False) + '\n')


# ------------------------------------------------------------------------------- dependencies

_IMPORTS = {}               # path -> (nexclash modules, uses Pillow): each module parsed once per run, not once per record


def _module_imports(path):
    """nexclash modules a module imports (relative, `from nexclash`, `import nexclash.x`, or the bare
    name when nexclash/ is on sys.path), including imports inside functions and __import__('x')."""
    return _parsed(path)[0]


def uses_pillow(modules):
    """True when a module of this closure imports PIL: its outputs can depend on the Pillow installed."""
    return any(_parsed(os.path.join(PKG, m + '.py'))[1] for m in modules)


def _parsed(path):
    if path not in _IMPORTS:
        _IMPORTS[path] = _parse_imports(path)
    return _IMPORTS[path]


# By-name imports a shared module makes on purpose and no build or verification runs: (importer, imported) -> why.
# dma.py's command line is the QA check (python -m nexclash.dma), never reached from a build.
BYNAME_OK = {('dma', 'dma_check'): 'QA command line, not part of the model',
             ('controls', 'kb'): 'the self-check\'s kb-add test, never reached from a build'}
_WRAPPERS = []


def _name_arg(node):
    """The module name a by-name import call gives as a constant ('x', 'nexclash.x', 'nexclash.' + 'x'), else None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value[len('nexclash.'):] if node.value.startswith('nexclash.') else node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add) and _name_arg(node.left) == '' and _name_arg(node.right):
        return _name_arg(node.right)
    return None


def _by_name_wrappers():
    """Names of the functions that import `'nexclash.' + <their argument>` (buildcore._game): a call with a constant
    argument is a by-name import of that module. Found once, over every module."""
    if not _WRAPPERS:
        names = set()
        for f in glob.glob(os.path.join(PKG, '*.py')):
            text = open(f, encoding='utf-8').read()
            if 'import_module(' not in text:
                continue
            for fn in ast.walk(ast.parse(text)):
                params = [a.arg for a in fn.args.args] if isinstance(fn, ast.FunctionDef) else []
                if params and any(_call_name(c) == 'import_module' and c.args and isinstance(c.args[0], ast.BinOp)
                                  and _name_arg(c.args[0].left) == '' and getattr(c.args[0].right, 'id', None) == params[0]
                                  for c in ast.walk(fn) if isinstance(c, ast.Call)):
                    names.add(fn.name)
        _WRAPPERS.append(names)
    return _WRAPPERS[0]


def _call_name(call):
    f = call.func
    return f.id if isinstance(f, ast.Name) else f.attr if isinstance(f, ast.Attribute) else None


def by_name_imports(tree):
    """Modules a parsed module imports by name with a constant: __import__('nexclash.x'), importlib.import_module(
    'nexclash.x' / 'nexclash.' + 'x'), and a call of a by-name wrapper with a constant (buildcore._game('x'))."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and n.args:
            if _call_name(n) in ('__import__', 'import_module') or _call_name(n) in _by_name_wrappers():
                c = _name_arg(n.args[0])
                if c:
                    out.add(c)
    return out


def _module_level(tree):
    """The nodes of a module that run when it is imported: everything except the bodies of its functions."""
    todo = [tree]
    while todo:
        n = todo.pop()
        yield n
        todo += [c for c in ast.iter_child_nodes(n) if not isinstance(c, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda))]


def _parse_imports(path, top=False):
    tree = ast.parse(open(path).read())
    names = set()
    for n in (_module_level(tree) if top else ast.walk(tree)):
        if isinstance(n, ast.ImportFrom):
            mod = n.module or ''
            if n.level or mod == 'nexclash' or mod.startswith('nexclash.'):
                base = mod.split('.')[-1] if mod not in ('', 'nexclash') else ''
                if base:
                    names.add(base)
                else:
                    names.update(a.name for a in n.names)
            else:
                names.add(mod.split('.')[0])
        elif isinstance(n, ast.Import):
            for a in n.names:
                names.add(a.name.split('.')[-1] if a.name.startswith('nexclash.') else a.name.split('.')[0])
    me = os.path.basename(path)[:-3]
    names |= {x for x in by_name_imports(tree if not top else ast.Module(list(_module_level(tree)), [])) if (me, x) not in BYNAME_OK}
    return {x for x in names if os.path.exists(os.path.join(PKG, x + '.py'))}, 'PIL' in names


_TOP = {}


def dispatch_closure():
    """The modules engine dispatch runs besides the engines' own: DISPATCH_MODULES with ALL their imports (also the
    ones inside functions: identify.identify imports dizzy5 when called), and everything those import at module level
    (what runs when a module is first imported), transitively. Over-approximates a little, never misses an import."""
    if not _TOP:
        seen, todo = set(), list(DISPATCH_MODULES)
        while todo:
            m = todo.pop()
            if m in seen:
                continue
            seen.add(m)
            path = os.path.join(PKG, m + '.py')
            todo += sorted((_module_imports(path) if m in DISPATCH_MODULES else _toplevel_imports(path)) - seen)
        _TOP.update(dict.fromkeys(seen))
    return set(_TOP)


def _toplevel_imports(path):
    key = ('top', path)
    if key not in _IMPORTS:
        _IMPORTS[key] = _parse_imports(path, True)
    return _IMPORTS[key][0]


def closure(modules):
    """modules (names in nexclash/) plus every nexclash module they import, transitively."""
    seen, todo = set(), list(modules)
    while todo:
        m = todo.pop()
        if m in seen:
            continue
        seen.add(m)
        todo += sorted(_module_imports(os.path.join(PKG, m + '.py')) - seen)
    return seen


def sites_data(rec, root=ROOT):
    """The sites table files of a record (docs/SITES.md): docs/sites/<module>.json of each of its modules that has
    one, plus the shared vocabulary. [] for every game without a table (all of them until a new engine adds one)."""
    have = ['docs/sites/%s.json' % m for m in rec['modules'] if m not in ('vocabulary', 'exemptions', 'grandfathered')
            and os.path.exists(os.path.join(root, 'docs', 'sites', m + '.json'))]
    return have + ['docs/sites/vocabulary.json'] if have else []


def deps(rec):
    """Repository-relative paths the game's build and verification read (sorted), plus the
    pseudo-entries 'skoolkit' (its version) and, for a build whose modules import PIL, 'pillow'."""
    mods = closure(list(rec['modules']) + list(CORE_MODULES)) | dispatch_closure()
    files = set(ALWAYS) | {'nexclash/%s.py' % m for m in mods} | set(rec.get('data', [])) \
        | set(rec.get('shared_data', [])) | set(sites_data(rec))
    return sorted(files) + ['skoolkit'] + (['pillow'] if uses_pillow(mods) else [])


def dependency_problems(recs=None):
    """The dependency rule (selftest --tools): a record's dependencies are the build core, the engine table and the
    closure of its modules, never the launcher or a development-only module (DEV_ONLY: a change there would make
    games due that it cannot affect). Also the build core's own import closure. -> problems (empty = rule holds)"""
    out = []
    dev = {'nexclash/%s.py' % m: m for m in DEV_ONLY}
    for r in recs if recs is not None else all_records():
        have = set(deps(r))
        out += ['%s: %s is not a dependency' % (r['name'], f) for f in ALWAYS if f not in have]
        if 'nexclash.py' in have:
            out.append('%s: the launcher nexclash.py is a dependency' % r['name'])
        out += ['%s: development-only %s is a dependency (imported by %s)' % (r['name'], dev[f], _importers(r, dev[f]))
                for f in sorted(have & set(dev))]
    for m in sorted((closure([a[len('nexclash/'):-3] for a in ALWAYS] + list(CORE_MODULES)) | dispatch_closure()) & set(DEV_ONLY)):
        out.append('the build core imports development-only %s' % m)
    return out


def _importers(rec, target):
    """The modules of the record's closure that import `target`, for the message."""
    return ', '.join(sorted(m for m in closure(list(rec['modules']) + list(CORE_MODULES)) | dispatch_closure()
                            if target in _module_imports(os.path.join(PKG, m + '.py')))) or '?'


def own(rec):
    """The game's own files: its engine modules and data, and its recipe and ROM identity (PSEUDO). Everything else
    in deps() is shared: a canary replays when a shared file changed (CANARIES); own files only rebuild."""
    return {'nexclash/%s.py' % m for m in rec.get('own_modules', [])} | set(rec.get('data', [])) | set(PSEUDO) \
        | {f for f in sites_data(rec) if not f.endswith('vocabulary.json')}


def _version(package):
    try:
        from importlib.metadata import version
        return version(package)
    except Exception:                       # noqa: BLE001
        return 'unknown'


def _skoolkit_version():
    return _version('skoolkit')


def hashes(paths, root=ROOT):
    out = {}
    for p in paths:
        if p in VERSIONS:
            out[p] = _version(p)
        else:
            f = os.path.join(root, p)
            out[p] = hashlib.sha256(open(f, 'rb').read()).hexdigest()[:16] if os.path.exists(f) else 'missing'
    return out


# The record's own recipe and the ROM verification modelled are part of what a stamp proves (pseudo entries beside
# the file hashes): 'recipe' = recipe_digest(rec), 'rom' = rom_identity(). A stamp written before they existed has
# neither: such a stamp is taken as it is until the next one (migration). 'rom' counts only when a ROM is supplied
# now (NEXCLASH_NEXT_ROM): a plan without one cannot judge a stamp made with one; a stamp made without one
# ('sinclair') is due when one is supplied.
# 'proof' (2026-12-03) = proof_digest(rec), the part of the recipe a verification is evidence about (VERIFY_FIELDS).
PSEUDO = ('recipe', 'rom', 'proof', 'dispatch')
# Installed packages a stamp names by version, shared like any shared file (rebuild; the canaries replay).
# 'pillow' (2026-11-12) is absent from the stamps before it: taken as it is until the next stamp, like PSEUDO.
VERSIONS = ('skoolkit', 'pillow')
MIGRATING = PSEUDO + ('pillow',)
# Fields that decide what a build makes and what its verification proves; prose (note, why, minutes) is left out.
RECIPE_FIELDS = ('inputs', 'modules', 'own_modules', 'data', 'shared_data', 'rebuild', 'verify', 'outputs', 'repro',
                 'pin', 'rom_paths_known', 'rework', 'checks', 'finish_proof')
# Rule 2b. The RECIPE_FIELDS whose change makes a re-verification due, because the replay is evidence about them:
#   inputs (the snapshot and the recordings replayed), verify (the verify recipe), outputs (the bytes that were
#   proven: new expected MD5s are another build), repro and rework (builds verified with the record, each with its
#   own inputs / verify / outputs), pin and rom_paths_known (what the ROM path check is told to accept),
#   finish_proof (nexclash/finproof.py: the states, scripts and expectations a finished game replays instead of its
#   recording; absent from a record, it changes no digest).
# NOT here, a change only rebuilds (the MD5s show any effect): modules, own_modules, data, shared_data (the
# dependency lists: a helper that moves changes them and no byte), rebuild (build arguments), checks (run with
# every rebuild).
VERIFY_FIELDS = ('inputs', 'verify', 'outputs', 'repro', 'pin', 'rom_paths_known', 'rework', 'finish_proof')
PROSE = ('note', 'why', 'minutes')
# Who made a recording (grade()): labels, not bytes. Left out of the digests like prose, so labelling a recording
# later rebuilds and replays nothing.
LABELS = ('played_by', 'machine_run')
SINCLAIR = 'sinclair'


def _semantic(v):
    if isinstance(v, dict):
        return {k: _semantic(x) for k, x in sorted(v.items())
                if k not in PROSE and k not in LABELS and not k.startswith('_')}
    if isinstance(v, list):
        return [_semantic(x) for x in v]
    return v


def recipe_digest(rec):
    """Canonical digest of the record's recipe: inputs, build / verify arguments, decisions, pins, waivers, reworks,
    expected outputs (RECIPE_FIELDS; stamps, status and prose left out)."""
    return _digest(rec, RECIPE_FIELDS)


def proof_digest(rec):
    """Digest of the recipe fields a verification is evidence about (VERIFY_FIELDS)."""
    return _digest(rec, VERIFY_FIELDS)


def _digest(rec, fields):
    d = {k: _semantic(rec[k]) for k in fields if k in rec}
    return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:16]


def state(rec):
    """What a stamp records now: the dependency hashes + the recipe digest + the ROM identity, and for a record whose
    last check noted the engine dispatch accepted ('accepted'), the digest of what dispatch reads for it."""
    now = hashes(deps(rec))
    now['recipe'] = recipe_digest(rec)
    now['proof'] = proof_digest(rec)
    now['rom'] = rom_identity() or SINCLAIR
    accepted = (rec.get('checked') or {}).get('accepted')
    if accepted is not None:
        now['dispatch'] = dispatch_digest(rec, accepted)
    return now


# Rule 1, narrowed for the REBUILD_ONLY files (2026-12-10). A new engine adds a row to engines.py and a detector to
# detectors.py; until now that made every game due for a rebuild (hours), though almost no game can be affected.
# What CAN change a game's build through those two files is exactly:
#   a  which row accepts its snapshot: engines.find walks the table in order and stops at the first row that
#      accepts, so only the rows up to that one, their detectors and the loop itself decide it. A game no row
#      accepts (the generic path) depends on every row;
#   b  the definitions the game's own modules import from detectors.py (many engines share helpers kept there).
# dispatch_digest() covers a and b by content: the loop, those rows, and the source of every definition they or the
# game's modules reach in detectors.py. The stamp holds it beside the row that accepted (`accepted`, found by running
# engines.find on the staged snapshot when the stamp is written: selftest). While the digest is unchanged, a
# difference in the two files' hashes is no reason to rebuild (changed()). A stamp without it is judged by the file
# hashes as before; anything the digest cannot read plainly (a table that is not a literal, a module handed around
# whole, globals()) falls back to the whole file.
_DISPATCH = {}


def _detectors_parts():
    """-> (definitions {name: (dumps of the top-level statements that bind it, names they mention)}, dump of every other top-level statement, whole)
    of detectors.py; whole = its names cannot be followed statically, take the file as one piece."""
    if 'det' not in _DISPATCH:
        src = _DISPATCH.get('det_src') or open(os.path.join(PKG, 'detectors.py'), encoding='utf-8').read()
        tree = ast.parse(src)
        defs, other = {}, []
        for n in tree.body:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defs.setdefault(n.name, []).append(n)
            elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for y in ast.walk(n):
                    if isinstance(y, ast.Name) and isinstance(y.ctx, ast.Store):
                        defs.setdefault(y.id, []).append(n)
            else:                                   # imports, docstring, conditional blocks: part of every digest
                other.append(_dump(n))
        defs = {k: ([_dump(n) for n in v], {y.id for n in v for y in ast.walk(n) if isinstance(y, ast.Name)})
                for k, v in defs.items()}           # name -> (its statements, the names they mention)
        whole = any(w in src for w in ('globals()', 'locals()', 'eval(', 'exec(', '__getattr__'))
        _DISPATCH['det'] = (defs, other, hashlib.sha256(src.encode()).hexdigest() if whole else None)
    return _DISPATCH['det']


def _detectors_reach(names):
    """The definitions of detectors.py that `names` reach through the names they load -> sorted [(name, dump)]"""
    defs = _detectors_parts()[0]
    seen, todo = set(), [n for n in names]
    while todo:
        n = todo.pop()
        if n in seen or n not in defs:
            continue
        seen.add(n)
        todo += defs[n][1]
    return sorted((n, defs[n][0]) for n in seen)


def _detectors_used(module):
    """The names a nexclash module takes from detectors.py (anywhere in it) -> a set, or None = the module itself is
    used in a way that cannot be listed (`import *`, the module object passed on)."""
    key = ('use', module)
    if key not in _DISPATCH:
        tree = ast.parse(open(os.path.join(PKG, module + '.py'), encoding='utf-8').read())
        names, aliases, opaque = set(), set(), False
        for x in ast.walk(tree):
            if isinstance(x, ast.ImportFrom):
                whole = ('nexclash.' + x.module if x.module else 'nexclash') if x.level == 1 else x.module or ''
                for a in x.names:
                    if whole == 'nexclash.detectors':
                        opaque = opaque or a.name == '*'
                        names.add(a.name)
                    elif whole == 'nexclash' and a.name == 'detectors':
                        aliases.add(a.asname or a.name)
            elif isinstance(x, ast.Import):
                for a in x.names:
                    if a.name == 'nexclash.detectors':
                        opaque = opaque or not a.asname
                        aliases.add(a.asname)
        if aliases:
            attr = {id(x.value) for x in ast.walk(tree) if isinstance(x, ast.Attribute)}
            for x in ast.walk(tree):
                if isinstance(x, ast.Attribute) and isinstance(x.value, ast.Name) and x.value.id in aliases:
                    names.add(x.attr)
                elif isinstance(x, ast.Name) and x.id in aliases and id(x) not in attr and isinstance(x.ctx, ast.Load):
                    opaque = True
        _DISPATCH[key] = None if opaque else names
    return _DISPATCH[key]


def _engine_table():
    """engines.py -> (dump of the module without the table's rows, [(module, detector, dump of the row)]) or None
    when ENGINES is not a literal list of (module, detector, condition) rows."""
    if 'eng' not in _DISPATCH:
        tree = ast.parse(_DISPATCH.get('eng_src') or open(os.path.join(PKG, 'engines.py'), encoding='utf-8').read())
        got = None
        tables = [n for n in tree.body if isinstance(n, ast.Assign) and len(n.targets) == 1
                  and isinstance(n.targets[0], ast.Name) and n.targets[0].id == 'ENGINES']
        if len(tables) == 1 and isinstance(tables[0].value, ast.List):
            rows = []
            for e in tables[0].value.elts:
                if not (isinstance(e, ast.Tuple) and len(e.elts) == 3 and all(
                        isinstance(c, ast.Constant) and isinstance(c.value, str) for c in e.elts[:2])):
                    rows = None
                    break
                rows.append((e.elts[0].value, e.elts[1].value, _dump(e)))
            if rows is not None:
                tables[0].value = ast.List(elts=[], ctx=ast.Load())
                got = (_dump(tree), rows)
        _DISPATCH['eng'] = got
    return _DISPATCH['eng']


def _dep_modules(rec):
    return sorted(f[len('nexclash/'):-3] for f in deps(rec)
                  if f.startswith('nexclash/') and f.endswith('.py') and f.count('/') == 1)


def dispatch_digest(rec, accepted, mods=None, via=None):
    """Digest of everything in engines.py and detectors.py that can change this game's build (the rule above).
    accepted: the table module engines.find returned for its snapshot, '' = none (generic path).
    via: how the snapshot was accepted ('row' = a detector row, 'footprint' = footprint.py after every row said no,
    'registered' = footprint.py by a table with "register": true and no row, 'none'); default = the stamp's `via`. A row-accepted record (edition or not) counts only the rows up to its own.
    A footprint / registered / none record reads the dispatch loop, footprint.py and its own table; what the OTHER rows and tables
    do to its snapshot is proven over the reference snapshots by `selftest.py --dispatch-check`. A stamp without `via`
    (before 2026-12-14) keeps the older rule: an edition or a game no row names counts every row and every table."""
    table = _engine_table()
    defs, other, whole = _detectors_parts()
    mods = mods or _dep_modules(rec)
    used = [_detectors_used(m) for m in mods if m not in ('detectors', 'engines')]
    if table is None or whole or None in used:
        return _sha16(hashes(['nexclash/engines.py', 'nexclash/detectors.py']))
    code, rows = table
    if via is None:
        via = (rec.get('checked') or {}).get('via')
    at = [i for i, r in enumerate(rows) if r[0] == accepted]
    if via in ('footprint', 'registered', 'none'):
        return _sha16([code, other, _detectors_reach(set().union(*used)), _footprint_own(accepted)])
    if via == 'row' and at:
        rows, fallback = rows[:at[0] + 1], False
    else:
        fallback = not (accepted and at) or bool(rec.get('edition'))     # no row takes it: footprint.py is asked too
        rows = rows if fallback else rows[:at[0] + 1]
    reach = _detectors_reach({r[1] for r in rows} | set().union(*used))
    return _sha16([code, [r[2] for r in rows], other, reach] + ([_footprint_state()] if fallback else []))


def _read_norm(path):
    plant = _DISPATCH.get('file_plant') or {}
    if os.path.basename(path) in plant:
        return plant[os.path.basename(path)]
    with open(path, 'rb') as fh:
        return fh.read().replace(b'\r\n', b'\n')


def _footprint_own(accepted):
    """What the footprint fallback reads for ONE record: footprint.py and the sites table of the engine it was taken
    by (docs/sites/<engine>.json, else derived/). Another game's table is not here (dispatch-check covers it)."""
    d = os.path.join(ROOT, 'docs', 'sites')
    own = [p for p in (os.path.join(d, accepted + '.json'), os.path.join(d, 'derived', accepted + '.json'))
           if accepted and os.path.isfile(p)][:1]
    h = hashlib.sha256()
    for f in [os.path.join(PKG, 'footprint.py')] + own:
        h.update(os.path.basename(f).encode() + b'\0' + _read_norm(f) + b'\0')
    return h.hexdigest()


def _footprint_state():
    """What the fallback after the last row reads (footprint.py: its own code and every sites table), for the games no
    row accepts and for editions: a new or changed table can hand such a snapshot to another engine."""
    if 'fp' not in _DISPATCH:
        d = os.path.join(ROOT, 'docs', 'sites')
        files = sorted(glob.glob(os.path.join(d, '*.json')) + glob.glob(os.path.join(d, 'derived', '*.json')))
        h = hashlib.sha256()
        for f in [os.path.join(PKG, 'footprint.py')] + files:
            with open(f, 'rb') as fh:
                h.update(os.path.basename(f).encode() + b'\0' + fh.read().replace(b'\r\n', b'\n') + b'\0')
        _DISPATCH['fp'] = _DISPATCH.get('fp_plant') or h.hexdigest()
    return _DISPATCH['fp']


def dispatch_selfcheck():
    """Planted changes to engines.py and detectors.py (in memory): which records' dispatch digest moves."""
    eng = open(os.path.join(PKG, 'engines.py'), encoding='utf-8').read()
    det = open(os.path.join(PKG, 'detectors.py'), encoding='utf-8').read()
    recs = [r for r in all_records() if (r.get('checked') or {}).get('accepted') is not None]
    table = _engine_table()
    if not recs or table is None:
        return ['dispatch digest: no stamp carries it, or the ENGINES table is not a plain list']
    order = [r[0] for r in table[1]]
    first, last = order[0], order[-1]
    det_of = dict((r[0], r[1]) for r in table[1])

    def digests(e=None, d=None, fp=None, files=None):
        keep = dict(_DISPATCH)
        for k in ('eng', 'det', 'fp'):              # the modules' own imports (the 'use' entries) stay cached
            _DISPATCH.pop(k, None)
        _DISPATCH.update(eng_src=e or eng, det_src=d or det, fp_plant=fp, file_plant=files)
        try:
            return {r['name']: dispatch_digest(r, r['checked']['accepted'], mods[r['name']], via[r['name']]) for r in recs}
        finally:
            for k in ('eng', 'det', 'fp', 'eng_src', 'det_src', 'fp_plant', 'file_plant'):
                _DISPATCH.pop(k, None)
            _DISPATCH.update({k: keep[k] for k in ('eng', 'det', 'fp') if k in keep})

    def edit(src, a, b):
        if src.count(a) != 1:
            raise ValueError('dispatch selfcheck: %r is not once in the source' % a)
        return src.replace(a, b)
    mods = {r['name']: _dep_modules(r) for r in recs}
    base_names = [r['name'] for r in recs]
    acc = {r['name']: r['checked']['accepted'] for r in recs}
    # how each record is accepted, as the digest sees it (an edition taken by a row counts like a primary: forced here,
    # whatever the stamps say, so the rule is tested on every record); a footprint / none record reads no row
    via = {n: 'row' if a in order else 'footprint' if a else 'none' for n, a in acc.items()}
    rowed = {n for n, v in via.items() if v == 'row'}
    base = digests()
    row = "    ('planted', 'is_planted', None),\n"
    new_det = det + '\n\ndef is_planted(snap):\n    return False\n'
    head = 'ENGINES = [\n'
    last_row = [ln for ln in eng.splitlines(True) if ln.lstrip().startswith("('%s'," % last)]
    bad = []

    def want(what, got, names):
        moved = {n for n in base if got[n] != base[n]}
        if moved != set(names):
            bad.append('dispatch digest, %s: moved for %s, want %s' % (
                what, sorted(moved ^ set(names))[:6] if len(moved ^ set(names)) < len(base) else 'all/none', len(set(names))))
    if len(last_row) != 1:
        return ['dispatch selfcheck: the last table row is not on one line']
    foot = {n for n in base if via[n] != 'row'}
    own_tables = {a for n, a in acc.items() if via[n] == 'footprint'}
    other_table = next((os.path.basename(f)[:-5] for f in sorted(glob.glob(os.path.join(ROOT, 'docs', 'sites', '*.json')))
                        if os.path.basename(f)[:-5] not in own_tables), None)
    want('comments and blank lines', digests(eng + '\n# c\n', det + '\n# c\n'), set())
    # a record accepted by row k: a row or detector AFTER k changes nothing; a row BEFORE k, or row k's detector, does
    want('an engine appended', digests(edit(eng, last_row[0], last_row[0] + row), new_det), set())
    want('an engine put first', digests(edit(eng, head, head + row), new_det), rowed)
    want('the find loop', digests(edit(eng, 'def find(snapshot, args=None):', 'def find(snapshot, args=None, _x=0):')), set(base))
    want('the first detector', digests(None, edit(det, 'def %s(snap' % det_of[first], 'def %s(snap, _x=0' % det_of[first])), rowed)
    want('the last detector', digests(None, edit(det, 'def %s(snap' % det_of[last], 'def %s(snap, _x=0' % det_of[last])),
         {n for n in rowed if acc[n] == last})
    mid = order[len(order) // 2]
    want('a detector in the middle', digests(None, edit(det, 'def %s(snap' % det_of[mid], 'def %s(snap, _x=0' % det_of[mid])),
         {n for n in rowed if order.index(acc[n]) >= len(order) // 2})
    want('footprint.py', digests(files={'footprint.py': b'planted'}), foot)
    for v in ('registered',):                       # a registered game reads what a footprint one does: footprint.py and its own table
        r0 = recs[0]
        d0 = dispatch_digest(r0, 'planted_game', mods[r0['name']], v)
        _DISPATCH['file_plant'] = {'footprint.py': b'planted'}
        try:
            d1 = dispatch_digest(r0, 'planted_game', mods[r0['name']], v)
        finally:
            _DISPATCH.pop('file_plant', None)
        if d0 == d1 or d0 != dispatch_digest(r0, 'planted_game', mods[r0['name']], 'footprint'):
            bad.append('dispatch digest, registered: footprint.py must move it and it must equal the footprint rule')
    want('a sites table of a game no record uses as its own', digests(files={other_table + '.json': b'planted'}), set())
    for t in sorted(own_tables)[:1]:
        want('the record\'s own sites table', digests(files={t + '.json': b'planted'}),
             {n for n in foot if acc[n] == t})
    want('an import in detectors.py', digests(None, edit(det, 'import json\n', 'import json\nimport glob\n')), set(base))
    stamp_, now = {'nexclash/engines.py': 'a', 'dispatch': 'd'}, {'nexclash/engines.py': 'b', 'dispatch': 'd'}
    if changed(stamp_, now) or not changed(stamp_, dict(now, dispatch='e')) or not changed({'nexclash/engines.py': 'a'}, now) \
            or not changed(dict(stamp_, x='1'), dict(now, x='2')) or changed({'dispatch': 'd'}, {}):
        bad.append('dispatch digest: changed() does not apply it as documented')
    return bad


def _dump(node):
    """A syntax tree as text that is the same under every Python version (ast.dump is not: its layout and the fields
    a node has both change): node names, the fields that hold something, no positions, no empty, None or zero field (a constant keeps its value)."""
    if isinstance(node, ast.AST):
        parts = []
        for f in node._fields:
            v = getattr(node, f, None)
            if not isinstance(node, ast.Constant) and (v is None or v == [] or (isinstance(v, int) and v == 0)):
                continue                # unset; a newer Python's added flag at its default (an import's is_lazy=0)
            parts.append('%s=%s' % (f, _dump(v)))
        return '%s(%s)' % (type(node).__name__, ','.join(parts))
    if isinstance(node, list):
        return '[%s]' % ','.join(_dump(x) for x in node)
    return repr(node)


def _sha16(v):
    return hashlib.sha256(json.dumps(v, sort_keys=True, separators=(',', ':')).encode()).hexdigest()[:16]


# A stamp holds raw hashes. A comment or docstring edit of one shared module made every game's stamp stale, and each
# then needed its whole recording again. So a differing hash is looked at once more: the version the stamp names is
# found in the git history by that raw hash and the CODE of the two is compared. Whatever cannot be said counts as
# changed: no such version (shallow clone, never committed), no git, a file that does not parse, any other file type.
TEXT_MATTERS = ('nexclash/nxc.py',               # pinned by its raw sha256 (nxcout.NXC_PIN)
                'asm/ikari_warriors_arcade.asm', 'asm/kosmos_hooks.asm')   # Python cuts these as text, comments too
_PY_DOC_READ = (b'__doc__', b'getdoc')            # the module reads docstrings: they are compared
_PY_TEXT_READ = re.compile(rb'getsource|_getframe|currentframe|f_lineno|co_firstlineno|co_lines|co_linetable|'
                           rb'import linecache|inspect\.stack')   # reads its own lines: the raw text is compared
_HISTORY, _VERSIONS_OF = {}, {}
_CODES, _SAME = {}, {}          # every record asks about the same shared files: each answer is worked out once


def _git(root, args, data=None):
    try:
        r = subprocess.run(['git', '--no-replace-objects', '-C', root] + args, input=data, capture_output=True)
    except OSError:
        return b''
    return b'' if r.returncode else r.stdout


_CAT = {}


def _blob(root, ident):
    """A blob's bytes through one `git cat-file --batch` per tree, or None."""
    p = _CAT.get(root)
    if p is None:
        p = _CAT[root] = subprocess.Popen(['git', '--no-replace-objects', '-C', root, 'cat-file', '--batch'],
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p.stdin.write((ident + '\n').encode())
    p.stdin.flush()
    head = p.stdout.readline().split()
    if len(head) != 3:                                          # 'ID missing'
        return None
    data = p.stdout.read(int(head[2]) + 1)[:-1]
    return data


def _versions(root, path):
    """{stamp hash: bytes} of every version of `path` in the git history (all refs); {} when git cannot say."""
    if (root, path) not in _VERSIONS_OF:
        if root not in _HISTORY:                                    # one walk for all paths
            blobs = _HISTORY[root] = {}
            log = _git(root, ['log', '--all', '-m', '--full-history', '--no-renames', '--no-abbrev', '--raw',
                              '--format=', '--', '*.py', '*.asm', '*.inc'])
            for line in log.decode('utf-8', 'replace').splitlines():
                if line.startswith(':') and '\t' in line:
                    meta, name = line.split('\t', 1)
                    blobs.setdefault(name, set()).update(meta.split()[2:4])
        found = {}
        try:
            for ident in sorted(x for x in _HISTORY[root].get(path, ()) if x.strip('0')):
                data = _blob(root, ident)
                if data is not None:
                    found[hashlib.sha256(data).hexdigest()[:16]] = data
        except (OSError, ValueError):                           # no git: nothing found, so changed
            found = {}
        _VERSIONS_OF[root, path] = found
    return _VERSIONS_OF[root, path]


def _py_code(data, docs):
    """The syntax tree, docstrings left out unless `docs`."""
    tree = ast.parse(data)
    if not docs:
        for n in ast.walk(tree):
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and n.body \
                    and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) \
                    and isinstance(n.body[0].value.value, str):
                del n.body[0]
    return tree


def _same_tree(a, b):
    """Statement by statement, stopping at the first difference. ast.dump, not _dump: _dump drops a False like a
    None (`case None` = `case False`)."""
    return len(a.body) == len(b.body) and all(ast.dump(x) == ast.dump(y) for x, y in zip(a.body, b.body))


def _asm_line(line):
    """One source line without its `;` comment and with runs of blank space as one (a leading one stays: it tells a
    label from an instruction). Strings are kept as they are. In doubt (a backslash, an open quote, a `;` inside <...>)
    the whole line."""
    out, quote, angle, i = [], '', 0, 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == '\\':
                return line
            quote = '' if c == quote else quote
        elif c == ';':
            if angle > 0:
                return line
            break
        elif c == '\\':
            return line
        elif c == '"' or c == "'" and not re.search(r"(?<!\w)af$", line[:i], re.I):      # AF' opens no string
            quote = c
        elif line[i:i + 2] in ('<<', '<=', '>>', '>=', '->'):
            out.append(line[i:i + 2])
            i += 2
            continue
        elif c in '<>':
            angle += 1 if c == '<' else -1
        elif c in ' \t':
            if not out or out[-1] != ' ':
                out.append(' ')
            i += 1
            continue
        out.append(c)
        i += 1
    return line if quote else ''.join(out).rstrip(' ')


def _asm_code(data):
    """The code lines of an assembly source, or None where comments cannot be told apart for sure (a block comment,
    Lua, __LINE__, a continued line, a bare CR, a NUL)."""
    text = data.decode('latin-1')                  # byte for byte
    if re.search(r'/\*|\*/|\bLUA\b|__LINE__|\\\r?$|\r(?!\n)|[\x00\x1a]', text, re.I | re.M):
        return None
    return [x for x in (_asm_line(line.rstrip('\r')) for line in text.split('\n')) if x.strip()]


def _same_code(path, old, new, root=ROOT):
    """True only when the file on disk is the one hashed `new`, the history holds the one hashed `old`, and both are
    the same code."""
    if path in TEXT_MATTERS or path.endswith('_tables.asm') or not path.endswith(('.py', '.asm', '.inc')):
        return False                                # *_tables.asm: generated, compared as text by their engines
    key = (path, old, new)                          # both hashes name the bytes: the answer is theirs alone
    if _SAME.get(key) is False:
        return False
    try:
        with open(os.path.join(root, path), 'rb') as f:        # a True is given only for the file that is there
            cur = f.read()
        was = _versions(root, path).get(old) if hashlib.sha256(cur).hexdigest()[:16] == new else None
        if was is None:
            return False
        if key not in _SAME:
            if not path.endswith('.py'):
                a = _asm_code(was)
                _SAME[key] = a is not None and a == _asm_code(cur)
            elif _PY_TEXT_READ.search(was) or _PY_TEXT_READ.search(cur):
                _SAME[key] = False
            else:
                docs = any(w in was or w in cur for w in _PY_DOC_READ)
                for h, data in ((old, was), (new, cur)):
                    if (h, docs) not in _CODES:
                        _CODES[h, docs] = _py_code(data, docs)
                _SAME[key] = _same_tree(_CODES[old, docs], _CODES[new, docs])
        return _SAME[key]
    except Exception:                               # noqa: BLE001 - cannot say: changed
        return False


def changed(stamp, now, build=False, root=ROOT):
    """Paths whose hash differs between a stamp {path: hash} and now (added / removed count), a source file only
    when its code differs too (_same_code; `root` = the tree `now` was hashed in). Pseudo entries
    (PSEUDO): absent from the stamp = not compared (migration); 'rom' only when a ROM is supplied now, and never for a
    build (build=True: the checked stamp; the ROM changes no byte)."""
    stamp = stamp or {}
    keys = set(stamp) | set(now)

    same_dispatch = 'dispatch' in stamp and stamp['dispatch'] == now.get('dispatch')

    def skip(k):
        if k == 'dispatch':                 # compared when both sides have it: it also covers what no file entry does
            return not (k in stamp and k in now)    # (the sites tables the fallback reads, _footprint_state)
        if k in REBUILD_ONLY and same_dispatch:     # the registry files changed, nothing this game reads in them did
            return True                             # (dispatch_digest)
        return k in MIGRATING and (k not in stamp or (k == 'rom' and (build or now.get(k) in (None, SINCLAIR))))
    return sorted(k for k in keys if not skip(k) and stamp.get(k) != now.get(k)
                  and not (k in stamp and k in now and _same_code(k, stamp[k], now[k], root)))


def proof_changed(rec, now):
    """True when the recordings / inputs or the verify recipe (VERIFY_FIELDS) differ from the verified stamp's.
    A stamp from 2026-12-03 on names them ('proof'). An older one has only the whole-recipe digest: equal = nothing
    changed; different = it cannot say which field did, so the `checked` stamp vouches - stamp() writes 'proof' into
    it only while the verification still holds. Neither -> True (a replay, as before 2026-12-03)."""
    v = (rec.get('verified') or {}).get('deps') or {}
    if 'proof' in v:
        return v['proof'] != now['proof']
    if 'recipe' not in v or v['recipe'] == now['recipe']:
        return False
    return ((rec.get('checked') or {}).get('deps') or {}).get('proof') != now['proof']


def shared_changed(rec, stamp, now):
    """Shared files (not the game's own, not REBUILD_ONLY) whose hash differs between a stamp's deps and now."""
    mine = own(rec)
    return [p for p in changed(stamp, now) if p not in mine and p not in REBUILD_ONLY]


def verify_due(rec, now, faults=None):
    """-> why the game must be replayed against its recordings, or None. Rules 2b, 2c, 3 and "never verified", one
    `if` each; --full is in plan(), an output difference (2a) is found by the run. A difference between the verified
    stamp's FILE hashes and the tree is no reason, except for a canary's shared files."""
    v = rec.get('verified') or {}
    vd = v.get('deps') or {}
    if not v:
        return 'never verified'
    if proof_changed(rec, now):                                                         # 2b
        return 'recordings / inputs or verify recipe changed since verified'
    if 'rom' in vd and now.get('rom') not in (None, SINCLAIR) and vd['rom'] != now['rom']:   # 2b: the ROM it modelled
        return 'another system ROM is supplied than the one verified with'
    for f in (VERIFIER_FAULTS if faults is None else faults):                           # 2c
        if f['file'] in now and v.get('date', '') < f['date']:
            return 'verifier fault in %s (%s): verified %s, before %s' % (f['file'], f['reason'], v.get('date'), f['date'])
    if rec['name'] in CANARIES:                                                         # 3
        sh = shared_changed(rec, vd, now)
        if sh:
            return 'canary: shared files changed since its verification: %s' % ', '.join(sh[:4])
    return None


def blocked_why(rec):
    """'blocked since DATE: REASON; missing: FILES' for a record carrying `blocked`, else None."""
    b = rec.get('blocked')
    if not b:
        return None
    b = b if isinstance(b, dict) else {'reason': str(b)}
    miss = b.get('missing') or []
    return 'blocked since %s: %s%s' % (b.get('since', '?'), b.get('reason', '?'),
                                       '; missing: %s' % ', '.join(miss) if miss else '')


def blocked_line(rec):
    """The WARN line every check and every build of a blocked record prints (None when it is not blocked)."""
    why = blocked_why(rec)
    return 'WARN %s %s (skipped by the checks; a build runs with the inputs there are)' % (rec['name'], why) if why else None


def blocked_problems(rec):
    """`blocked` well formed: {reason: one line, since: YYYY-MM-DD, missing: [paths]} (missing optional); a canary is
    never blocked (the tool-chain checks need it). -> problems"""
    b = rec.get('blocked')
    if b is None:
        return []
    n, bad = rec['name'], []
    if not isinstance(b, dict):
        return ['%s: blocked must be {reason, since, missing}' % n]
    if not str(b.get('reason', '')).strip() or '\n' in str(b.get('reason')):
        bad.append('%s: blocked needs a one-line reason' % n)
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', str(b.get('since', ''))):
        bad.append('%s: blocked needs since YYYY-MM-DD' % n)
    m = b.get('missing', [])
    if not isinstance(m, list) or not all(isinstance(x, str) and x.strip() for x in m):
        bad.append('%s: blocked missing must be a list of reference paths' % n)
    extra = sorted(set(b) - {'reason', 'since', 'missing'})
    if extra:
        bad.append('%s: blocked has unknown field(s) %s' % (n, ', '.join(extra)))
    if n in CANARIES or rec.get('canary'):
        bad.append('%s: a canary cannot be blocked (the tool-chain checks run it)' % n)
    return bad


def blocked_for_input(path, recs=None):
    """The blocked records whose snapshot or a tape file is this file (by MD5): what a build command warns about."""
    try:
        h = hashlib.md5(open(path, 'rb').read()).hexdigest()
    except OSError:
        return []
    out = []
    for r in recs if recs is not None else all_records():
        if not r.get('blocked'):
            continue
        ins = r.get('inputs') or {}
        md5s = {(ins.get('snapshot') or {}).get('md5')} | {f.get('md5') for t in ins.get('tapes', []) for f in t.get('files', [])}
        if h in md5s:
            out.append(r)
    return out


def blocked_selfcheck():
    """The blocked flag on made-up records (no game data): a valid entry passes, a missing reason / date is refused, a
    canary cannot carry it; plan() gives it its own action and count whatever changed, and the summary WARNs with the
    reason and the missing files. -> failures"""
    import copy
    bad = []
    base = next(r for r in all_records() if r.get('rebuild') and not r.get('excluded') and not r.get('blocked')
                and r['name'] not in CANARIES and not r.get('canary'))
    ok = dict(copy.deepcopy(base), blocked={'reason': 'reference files not available', 'since': '2026-12-19',
                                            'missing': ['g/g.z80', 'g/g.rzx']})
    if blocked_problems(ok):
        bad.append('blocked: a valid entry refused: %s' % blocked_problems(ok))
    for what, b in (('no reason', {'since': '2026-12-19'}), ('empty reason', {'reason': ' ', 'since': '2026-12-19'}),
                    ('no since', {'reason': 'x'}), ('bad since', {'reason': 'x', 'since': '19/12/2026'}),
                    ('missing not a list', {'reason': 'x', 'since': '2026-12-19', 'missing': 'g.z80'}),
                    ('a string', 'x')):
        if not blocked_problems(dict(copy.deepcopy(base), blocked=b)):
            bad.append('blocked: %s accepted' % what)
    can = dict(copy.deepcopy(load(next(iter(CANARIES)))), blocked=ok['blocked'])
    if not blocked_problems(can):
        bad.append('blocked: a canary accepted')
    ok['checked'] = ok['verified'] = {'deps': {k: 'old' for k in state(ok)}}
    for full in (False, True):
        items, now_all = plan([ok], full=full)
        if [a for _, a, _ in items] != ['blocked']:
            bad.append('blocked: planned %s (full=%s), want blocked' % ([a for _, a, _ in items], full))
        s = summary(items, now_all)
        if s[0] != 'plan: 1 blocked' or not any(x.startswith('WARN %s blocked since 2026-12-19: reference files not '
                                                             'available; missing: g/g.z80, g/g.rzx' % ok['name']) for x in s):
            bad.append('blocked: summary %s' % s)
    if blocked_line(base) is not None:
        bad.append('blocked: a record without the flag warns')
    if RECIPE_FIELDS.count('blocked') or recipe_digest(ok) != recipe_digest(base):
        bad.append('blocked: the flag changes the recipe digest (setting it would rebuild the game)')
    return bad


def plan(recs=None, full=False, faults=None):
    """-> list of (record, action, reason): action 'skip' | 'rebuild' | 'reverify' | 'none' (no
    automated rebuild for this game yet) | 'blocked' (its reference files are missing: never run, WARNed). The module docstring states the rule."""
    recs = recs if recs is not None else all_records()
    out = []
    now_all = {}
    for r in recs:
        now = state(r)
        now_all[r['name']] = now
        ch_checked = changed(r.get('checked', {}).get('deps'), now, build=True)
        due = verify_due(r, now, faults) if r.get('verify') else None
        if r.get('excluded'):
            out.append((r, 'none', 'excluded: %s' % r['excluded']))
        elif r.get('blocked'):
            out.append((r, 'blocked', blocked_why(r)))
        elif not r.get('rebuild'):
            out.append((r, 'none', 'no automated rebuild recipe yet'))
        elif full and r.get('verify'):
            out.append((r, 'reverify', '--full'))
        elif due:
            out.append((r, 'reverify', due))
        elif full:
            out.append((r, 'rebuild', 'no verify recipe (rebuild only)'))
        elif ch_checked:
            out.append((r, 'rebuild', 'changed since last check: %s' % ', '.join(ch_checked[:4])))
        else:
            out.append((r, 'skip', 'unchanged since checked'))
    return out, now_all


def uncovered(items, now_all):
    """Shared files changed since a game's last check that no canary's dependencies hold -> {file: games that read
    it}. Their change is rebuilt everywhere and replayed nowhere: fine for build code, a reason to add a canary
    (CANARIES) when the file runs verification code."""
    held = set()
    for r, _, _ in items:
        if r['name'] in CANARIES:
            held |= set(now_all[r['name']])
    out = {}
    for r, act, _ in items:
        if act not in ('none', 'blocked'):
            for p in shared_changed(r, r.get('checked', {}).get('deps'), now_all[r['name']]):
                if p not in held:
                    out[p] = out.get(p, 0) + 1
    return out


def summary(items, now_all):
    """The lines `plan` prints under the list: the counts, the replays' cost, files no canary holds."""
    n = {}
    for _, act, _ in items:
        n[act] = n.get(act, 0) + 1
    rv = [r for r, act, _ in items if act == 'reverify']
    mins = sum((r.get('verify') or {}).get('minutes') or 0 for r in rv)
    lines = ['plan: %s' % ', '.join('%d %s' % (n[a], a) for a in ('reverify', 'rebuild', 'skip', 'none', 'blocked') if a in n)]
    lines += [blocked_line(r) for r, act, _ in items if act == 'blocked']
    if rv:
        lines.append('replays: about %d min (%s)' % (mins, ', '.join(
            r['name'] + (' [canary]' if r['name'] in CANARIES else '') for r in rv[:12]) + (' ...' if len(rv) > 12 else '')))
    un = uncovered(items, now_all)
    if un:
        lines.append('no canary holds: %s' % ', '.join('%s (%d)' % (p, c) for p, c in sorted(un.items())[:12])
                     + (' ... %d files' % len(un) if len(un) > 12 else ''))
    return lines


EVIDENCE = ('functional', 'integration', 'timing', 'display', 'hardware')
EVIDENCE_LEVELS = ('not assessed', 'host', 'assembled', 'integrated', 'hardware')
# The 'hardware' category is the play test: who played the build, where. It takes these levels, the others the above.
PLAY_LEVELS = ('not played', 'played in emulator', 'played on hardware')


def levels(category):
    """The levels a category accepts; the first is its default (nothing recorded)."""
    return PLAY_LEVELS if category == 'hardware' else EVIDENCE_LEVELS


def evidence(rec):
    """status.evidence, every category filled: {category: {level, scope, artifact?}}. Optional: a record without
    it (every legacy record) reads the category's first level, never a failure."""
    given = rec.get('status', {}).get('evidence', {})
    return {c: dict(given.get(c) or {'level': levels(c)[0], 'scope': ''}) for c in EVIDENCE}


_INCLUDE_RE = re.compile(r'^[ \t]*INCLUDE[ \t]+"?([^"\s;]+)"?', re.I | re.M)


def asm_includes(path, seen=None, root=ROOT):
    """Repository-relative paths an assembly source INCLUDEs, recursively, resolved from its folder as sjasmplus
    does (asm/x.asm: INCLUDE "lib/hlib_speed.asm" -> asm/lib/hlib_speed.asm). Generated files that do not exist
    in the tree are left out."""
    seen = set() if seen is None else seen
    try:
        text = open(os.path.join(root, path), errors='replace').read()
    except OSError:
        return seen
    for m in _INCLUDE_RE.finditer(text):
        inc = posixpath.normpath(posixpath.join(posixpath.dirname(path), m.group(1).replace('\\', '/')))   # '/' on Windows too
        if inc not in seen and os.path.exists(os.path.join(root, inc)):
            seen.add(inc)
            asm_includes(inc, seen, root)
    return seen


def include_problems(rec):
    """Assembly the record's declared sources INCLUDE but the record does not list: deps() follows Python imports,
    not INCLUDEs, so a library edit would not plan this game. Libraries (asm/lib/) belong in shared_data, the
    game's own includes in data. -> list"""
    data, shared = set(rec.get('data', [])), set(rec.get('shared_data', []))
    bad = []
    for src in sorted(p for p in data if p.endswith(('.asm', '.inc'))):
        for inc in sorted(asm_includes(src)):
            lib = inc.startswith('asm/lib/')
            if lib and inc not in shared:
                bad.append('%s: %s (INCLUDEd by %s) %s' % (rec['name'], inc, src,
                           'is in data: a library belongs in shared_data' if inc in data else 'not in shared_data'))
            elif not lib and inc not in data | shared:
                bad.append('%s: %s (INCLUDEd by %s) not in data' % (rec['name'], inc, src))
    return bad


def evidence_problems(rec):
    """Unknown categories / levels, or a claim without its scope. -> list"""
    bad = []
    for c, e in rec.get('status', {}).get('evidence', {}).items():
        if c not in EVIDENCE:
            bad.append('%s: evidence category %s' % (rec['name'], c))
        elif e.get('level') not in levels(c):
            bad.append('%s: evidence %s level %s' % (rec['name'], c, e.get('level')))
        elif e['level'] != levels(c)[0] and not e.get('scope'):
            bad.append('%s: evidence %s has no scope (artifact, inputs, environment)' % (rec['name'], c))
    return bad


# Recording grade (owner, 2026-12-07): a machine-made recording proves only the code it reached; it is first-round
# evidence, graded below a person's. inputs.recordings[].played_by (rework inputs[] alike): 'human' (absent = human),
# 'machine', or 'unconfirmed' (nobody has written down who played it: to be confirmed later), with machine_run (on a
# machine or unconfirmed recording), every key optional: tool (the command), seed, forced (a state play may not reach),
# pokes (changes made from OUTSIDE the game to its memory or start state: a trainer, an infinite-lives byte, a room
# written into the snapshot) and cheats (the game's OWN cheat reached as a player would: a code or keys typed, a hidden
# mode, its own level select; nothing written from outside). Pokes and cheats classify a run; they are not grades.
# The displayed grade (owner): human-played if a replayed recording is human, else player unconfirmed if one is
# unconfirmed, else machine-played; 'none' where the recipe replays nothing.
# A verification that plays a scripted free run instead of a recording (a key schedule through the game, no .rzx) says so
# in its own verify recipe (the record's, or a rework's): "played_by": "machine" + machine_run {tool: the script}; labels,
# so outside the digests like the entries' (LABELS). Only 'machine' is taken there: a free run is never a person's.
# The tree holds no data that tells a whole human playthrough from a partial one, so there is no grade for it.
PLAYED_BY = ('human', 'machine', 'unconfirmed')
MACHINE_RUN = {'tool': str, 'seed': int, 'forced': str, 'pokes': list, 'cheats': list}
GRADES = ('none', 'machine', 'unconfirmed', 'human')   # lowest first; 'none' = the recipe replays no recording
SHOWN = {'none': 'none', 'machine': 'machine-played', 'unconfirmed': 'player unconfirmed', 'human': 'human-played'}
LEGEND = ('Notes in brackets say who played the recordings a game was checked against. "machine-played": a script, '
          'not a person, which covers less of the game; such games are first-round and may be deferred to a person if '
          'problems appear. "player unconfirmed": not yet recorded who played them. Mark: how well the game was checked, '
          'highest first: gold (a person played it 100%), silver (a whole-recording replay passed), bronze (a brief test by a '
          'person), beta (briefly machine-played and automatically tested on emulators of the Next, up to B2, not B3); docs/MARKS.md. BOARD FAIL: the latest test of the build '
          'shown here on that board failed, whatever its mark. Speed: the game updates of this build against the original\'s in the '
          'same time; a build that runs slower is said to, and is no failure.')
ALPHA_LEGEND = (' Below beta: alpha: EXPERIMENTAL, likely buggy: it starts and plays and the main figures have their own colours, nobody has '
                'checked it properly; "looking for someone": no work on it for six months, anyone may take it on.')     # beside an alpha only


def replayed(rec, x=None):
    """What the verification of a record (x None) or of its rework x replays: [recording entry], where the recording a
    generic `auto` run makes of itself (verify.auto_record true) is {'played_by': 'machine', 'name': '(auto)'}; a
    dedicated engine records nothing (auto_record false / absent). A record whose verify recipe is absent or {}, and a
    superseded build (rebuilt, never replayed), replay nothing; a rework without one still runs `auto` with its own
    args. verify.rzx names an entry of the rework's own inputs first, then the record's; an empty list replays none.
    verify.human_rzx are replayed only by `selftest.py --human`, which a stamp does not record: they do not count.
    verify.played_by 'machine' (+ machine_run) labels a scripted free run the verification plays with no recording
    file (a key schedule, no person): one '(free run)' entry, never above machine (grade_problems)."""
    v = (x if x is not None else rec).get('verify')
    if (x is None and not v) or (v or {}).get('superseded'):
        return []
    v = v or {}
    have = {}
    for i in rec.get('inputs', {}).get('recordings', []) + list((x or {}).get('inputs', [])):
        if not i.get('missing'):
            have[i['name']] = i                         # the rework's own entry wins over the record's
    out = [have[n] for n in v.get('rzx') or [] if n in have]
    if v.get('auto_record') and '--no-record' not in list((x or {}).get('args', [])) + list(v.get('args', [])):
        out.append({'name': '(auto)', 'played_by': 'machine'})
    if 'played_by' in v:                                # a scripted free run the verification makes of itself (no .rzx)
        out.append({'name': '(free run)', 'played_by': v['played_by'], 'machine_run': v.get('machine_run')})
    return out


def row_variant(rec):
    """The build a record's STATUS / VERIFICATION line stands for: None (the record's own), or the rework that
    supersedes it (verify.superseded 'rework NAME ...', followed along a chain)."""
    x, seen = None, set()
    while True:
        s = str(((x if x is not None else rec).get('verify') or {}).get('superseded') or '').split()
        nxt = [w for w in rec.get('rework', []) if len(s) > 1 and s[0] == 'rework' and w.get('name') == s[1]]
        if not nxt or s[1] in seen:
            return x
        seen.add(s[1])
        x = nxt[0]


def row_grade(rec):
    """The grade a record's line shows: its own, or that of the rework superseding it."""
    return grade(rec, row_variant(rec))


def recording_grade(i):
    p = i.get('played_by', 'human')
    return p if p in PLAYED_BY else 'none'          # an unknown value (grade_problems) never counts as a person's


def _derived(rec, x=None):
    return max([recording_grade(i) for i in replayed(rec, x)] or ['none'], key=GRADES.index)


def grade(rec, x=None):
    """The evidence grade of a record (or of its rework x): the best of the recordings its verification replays (any
    human one -> 'human'). A record may state a lower `grade` by hand, never a higher one (grade_problems)."""
    got = _derived(rec, x)
    said = (x if x is not None else rec).get('grade')
    return said if said in GRADES and GRADES.index(said) < GRADES.index(got) else got


def grade_note(rec):
    """What STATUS / VERIFICATION add to a record's line: machine-played, deferred ('' for human-played or none)."""
    d = rec.get('defer')
    g = row_grade(rec)
    out = [SHOWN[g]] if g in ('machine', 'unconfirmed') else []
    if d:
        out.append('deferred to a person %s: %s' % (d.get('date', '?'), d.get('reason', '')))
    return '; '.join(out)


def _entries(rec):
    yield None, rec.get('inputs', {}).get('recordings', [])
    for x in rec.get('rework', []):
        yield x, x.get('inputs', [])


def _machine_run_problems(n, what, p, m):
    """machine_run (an entry's or a verify recipe's) refused: not an object, on a human, an unknown key or value."""
    bad = []
    if m is not None and (p == 'human' or not isinstance(m, dict)):
        bad.append('%s: %s machine_run needs played_by machine / unconfirmed and an object' % (n, what))
    for k, v in (m.items() if isinstance(m, dict) else ()):
        ok = k in MACHINE_RUN and isinstance(v, MACHINE_RUN[k]) and not isinstance(v, bool)
        if ok and isinstance(v, str):
            ok = bool(v.strip())
        if ok and isinstance(v, list):
            ok = bool(v) and all(isinstance(s, str) and s.strip() for s in v)
        if not ok:
            bad.append('%s: %s machine_run %s=%r (%s; strings and list items non-empty)' % (
                n, what, k, v, ', '.join(MACHINE_RUN)))
    return bad


def grade_problems(rec):
    """Unknown played_by / machine_run values, a stated grade unknown or above the recordings', a malformed defer."""
    bad, n = [], rec.get('name', '?')
    for _, entries in _entries(rec):
        for i in entries:
            p = i.get('played_by', 'human')
            if p not in PLAYED_BY:
                bad.append('%s: %s played_by %r (%s)' % (n, i.get('name'), p, ' / '.join(PLAYED_BY)))
            bad += _machine_run_problems(n, i.get('name'), p, i.get('machine_run'))
    for x in [None] + list(rec.get('rework', [])):
        v = (x if x is not None else rec).get('verify') or {}
        if 'played_by' in v or 'machine_run' in v:
            who = n if x is None else '%s rework %s' % (n, x.get('name'))
            if v.get('played_by') != 'machine':
                bad.append('%s: verify played_by %r (a free run is machine only)' % (who, v.get('played_by')))
            bad += _machine_run_problems(who, 'verify', v.get('played_by'), v.get('machine_run'))
            if not str((v.get('machine_run') or {}).get('tool') or '').strip():
                bad.append('%s: verify played_by needs machine_run.tool (the script that ran)' % who)
    for x in [None] + list(rec.get('rework', [])):
        said = (x if x is not None else rec).get('grade')
        if said is None:
            continue
        got, who = _derived(rec, x), n if x is None else '%s rework %s' % (n, x.get('name'))
        if said not in GRADES:
            bad.append('%s: grade %r (%s)' % (who, said, ' / '.join(GRADES)))
        elif GRADES.index(said) > GRADES.index(got):
            bad.append('%s: grade %r above its recordings\' (%s)' % (who, said, got))
    d = rec.get('defer')
    if d is not None and not (isinstance(d, dict) and str(d.get('reason', '')).strip() and '\n' not in d['reason']
                              and re.fullmatch(r'\d{4}-\d\d-\d\d', str(d.get('date', '')))):
        bad.append('%s: defer needs a one-line reason and a date YYYY-MM-DD' % n)
    return bad


def set_defer(rec, reason, date):
    """Raise (reason) or clear (reason None) the record's defer-to-a-person flag. -> problems (nothing saved then)"""
    if reason is None:
        rec.pop('defer', None)
        return []
    reason = ' '.join((reason or '').split())
    if not reason:
        return ['%s: defer needs a reason' % rec['name']]
    rec['defer'] = {'reason': reason, 'date': date}
    return grade_problems(rec)


def grade_selfcheck():
    """grade() / grade_problems() / views on made-up records (no game data). -> failures"""
    NR = ['--no-record']

    def rec(*runs, **kw):
        rs = [dict({'name': 'r%d.rzx' % i, 'md5': '0' * 32, 'path': 'g/r%d.rzx' % i}, **x) for i, x in enumerate(runs)]
        return dict({'name': 'g', 'game': 'G', 'engine': 'e', 'doc': 'g.md', 'inputs': {'recordings': rs},
                     'verify': {'args': NR, 'rzx': [x['name'] for x in rs]}, 'status': {'software': 'replay IDENTICAL'}},
                    **kw)
    M = {'played_by': 'machine'}
    poked = {'played_by': 'machine', 'machine_run': {'tool': 'python -m nexclash.search', 'seed': 2, 'pokes': ['1,2']}}
    cheat = {'played_by': 'machine', 'machine_run': {'cheats': ['the code typed at the title']}}
    forced = {'played_by': 'machine', 'machine_run': {'forced': '0x8000=3'}}
    U = {'played_by': 'unconfirmed'}
    H = rec({})
    bad = []
    cases = [(H, 'human'), (rec(M), 'machine'), (rec(M, {}), 'human'), (rec(poked), 'machine'), (rec(cheat), 'machine'),
             (rec(forced, M), 'machine'), (rec(), 'none'), (rec(M, grade='none'), 'none'),
             (rec(M, {'played_by': 'machine', 'missing': 'x'}), 'machine'),
             (dict(H, verify={'args': NR, 'rzx': []}), 'none'),                             # B1: [] replays none
             (dict(H, verify={'args': NR, 'rzx': [], 'human_rzx': ['r0.rzx']}), 'none'),    # B2: --human runs only
             (dict(H, verify={'args': [], 'rzx': [], 'auto_record': True}), 'machine'),     # B3: auto records its own
             (dict(H, verify={'args': [], 'rzx': []}), 'none'),             # a dedicated engine records nothing
             (dict(H, verify={'args': [], 'rzx': [], 'auto_record': False}), 'none'),
             (dict(H, verify={'args': NR, 'rzx': [], 'auto_record': True}), 'none'),
             (dict(H, verify={'args': [], 'rzx': ['r0.rzx'], 'auto_record': True}), 'human'),
             (dict(H, verify={'args': NR, 'rzx': ['r0.rzx'], 'superseded': 'rework v2'}), 'none'),   # never replayed
             (dict(H, verify={}), 'none'), (dict(H, verify=None), 'none'),                  # B4: no recipe, no replay
             (rec(U), 'unconfirmed'), (rec(U, M), 'unconfirmed'), (rec(U, {}), 'human'),
             (rec(dict(U, machine_run={'cheats': ['a code typed']})), 'unconfirmed'), (rec(M, grade='machine'), 'machine'),
             (dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'machine', 'machine_run': {'tool': 'a key schedule'}}),
              'machine'),                                                                   # a scripted free run, no .rzx
             (dict(H, verify={'args': NR, 'rzx': ['r0.rzx'], 'played_by': 'machine',
                                    'machine_run': {'tool': 'k'}}), 'human'),     # never lowers a person's
             (dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'machine', 'machine_run': {'tool': 'k'},
                                    'superseded': 'rework v2'}), 'none')]
    for r, want in cases:
        if grade(r) != want or grade_problems(r):
            bad.append('grade %s != %s (%s; verify %s)' % (grade(r), want, grade_problems(r), r.get('verify')))
    own = {'name': 'v2', 'args': NR, 'inputs': [dict({'name': 'w.rzx', 'md5': '1' * 32}, **M)], 'verify': {'rzx': ['w.rzx']}}
    for x, want in ((own, 'machine'), (dict(own, verify={'rzx': ['r0.rzx']}), 'human'),             # B5: own / base's
                    (dict(own, verify=None), 'none'), (dict(own, args=[], verify=None), 'none'),
                    (dict(own, args=[], verify={'auto_record': True}), 'machine'),
                    (dict(own, verify={'rzx': ['w.rzx'], 'superseded': 'rework v3'}), 'none'),
                    (dict(own, inputs=[{'name': 'r0.rzx', 'md5': '1' * 32, 'played_by': 'machine'}],   # its own entry
                          verify={'rzx': ['r0.rzx']}), 'machine')):                                  # of that name
        if grade(H, x) != want:
            bad.append('rework grade %s != %s (%s)' % (grade(H, x), want, x))
    sup = dict(H, verify={'args': NR, 'rzx': ['r0.rzx'], 'superseded': 'rework v2 (the published one)'},
               rework=[own])                        # superseded: its line shows the build replacing it, along a chain
    v3 = dict(own, name='v3', inputs=[{'name': 'h.rzx'}], verify={'rzx': ['h.rzx']})
    chain = dict(sup, rework=[dict(own, verify={'rzx': ['w.rzx'], 'superseded': 'rework v3'}), v3])
    if grade(sup) != 'none' or row_grade(sup) != 'machine' or grade_note(sup) != 'machine-played' \
            or row_variant(chain) is not chain['rework'][1] or row_grade(chain) != 'human' or grade_note(chain) \
            or row_variant(dict(sup, rework=[])) is not None:
        bad.append('superseded: %s / %s / %s' % (grade(sup), row_grade(sup), row_grade(chain)))
    for r in (rec(M, grade='human'), rec({'played_by': 'bot'}), rec(dict(M, machine_run={'speed': 1})),
              rec({'machine_run': {}}), rec(M, grade='full'), rec(M, grade='machine (poked or forced)'),
              rec(dict(M, machine_run={'seed': '2'})), rec(dict(M, machine_run={'seed': True})),
              rec(dict(M, machine_run={'pokes': 'lives'})), rec(dict(M, machine_run={'pokes': ['']})),
              rec(dict(M, machine_run={'cheats': []})), rec(dict(M, machine_run={'tool': ' '})),
              dict(H, rework=[dict(own, inputs=[{'name': 'w.rzx', 'played_by': 'robot'}])]),
              dict(H, rework=[dict(own, grade='human')]),
              rec(M, defer={'reason': ' ', 'date': '2026-12-07'}), rec(M, defer={'reason': 'x'}),
              dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'machine'}),               # no tool named
              dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'machine', 'machine_run': {'seed': 1}}),
              dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'human', 'machine_run': {'tool': 'k'}}),                # a free run is machine only
              dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'unconfirmed', 'machine_run': {'tool': 'k'}}),
              dict(H, verify={'args': NR, 'rzx': [], 'machine_run': {'tool': 'k'}}),
              dict(H, verify={'args': NR, 'rzx': [], 'played_by': 'machine', 'machine_run': {'seed': '1'}}),
              dict(H, rework=[dict(own, verify={'rzx': [], 'played_by': 'bot'})])):
        if not grade_problems(r):
            bad.append('not refused: %s' % json.dumps(r)[:120])
    if grade(rec(M, grade='human')) != 'machine' or grade(rec({'played_by': 'bot'})) != 'none' \
            or grade(rec(U, grade='human')) != 'unconfirmed':
        bad.append('a machine-only record took the top grade by hand')
    fr = dict(H, verify={'args': NR, 'rzx': ['r0.rzx'], 'played_by': 'machine', 'machine_run': {'tool': 'k'}})
    if proof_digest(fr) != proof_digest(dict(H, verify={'args': NR, 'rzx': ['r0.rzx']}))             or recipe_digest(fr) != recipe_digest(dict(H, verify={'args': NR, 'rzx': ['r0.rzx']})):
        bad.append('a free-run label changed the digests (it would rebuild / replay)')
    if proof_digest(rec(poked)) != proof_digest(H) or recipe_digest(rec(forced)) != recipe_digest(H) \
            or proof_digest(rec(cheat)) != proof_digest(H):
        bad.append('a recording label changed the digests (it would rebuild / replay)')
    r = rec(M, order=1)
    if not set_defer(r, '  ', '2026-12-07') or 'defer' in r:
        bad.append('an empty defer reason was taken')
    if set_defer(r, 'hooks  differ\nafter level 2', '2026-12-07') or r['defer']['reason'] != 'hooks differ after level 2':
        bad.append('defer reason not one line: %r' % r.get('defer'))
    view = view_status([r, dict(H, name='h', order=2)]).split('\n')
    if not view[3].endswith('| replay IDENTICAL (machine-played; deferred to a person 2026-12-07: hooks differ after '
                            'level 2) | - | - |') or not view[4].endswith('| replay IDENTICAL | - | - |') \
            or LEGEND not in view or '**' in view[3]:
        bad.append('STATUS: %s' % view[3:])
    if '(machine-played; deferred' not in view_checksums([dict(r, outputs={})]):
        bad.append('checksum list: no grade')
    vr = dict(r, inputs=dict(r['inputs'], snapshot={'md5': 's' * 32}), rebuild={}, outputs={},
              rework=[dict(own, outputs={'sprites': {'md5': 'x'}}),
                      dict(own, name='v3', inputs=[{'name': 'h.rzx'}], verify={'rzx': ['h.rzx']},
                           outputs={'sprites': {'md5': 'y'}})])
    got = {v['record']: v.get('grade') for v in view_verified([vr])['snapshots']['s' * 32]['variants']}
    if got != {'g': 'machine-played', 'g rework v2': 'machine-played', 'g rework v3': 'human-played'}:   # B6
        bad.append('verified.json variants: %s' % got)
    if grade_note(rec(U)) != 'player unconfirmed' or not grade_problems(rec(U, grade='human')):
        bad.append('unconfirmed: %r' % grade_note(rec(U)))
    if set_defer(r, None, '') or 'defer' in r or grade_note(H) or grade_note(rec(M, {})):
        bad.append('defer not cleared, or a human record noted')
    return bad


def selfcheck():
    return _selfcheck() + dispatch_selfcheck() + blocked_selfcheck() + games_selfcheck()


def _text_check():
    """changed() on a small repository of its own: text-only edits keep a stamp, every planted code edit does not."""
    py = b'''"""Module text."""
LIMIT = 40


def f(a, b=2):
    """Adds."""
    return a + b          # sum


match LIMIT:
    case None:
        pass
'''
    asm = (b'; header\nV_N     EQU 5\nstart:  ld a,V_N          ; count\n        ex af,af\'            ; swap\n'
           b'        db "a;b",1<<2     ; text\n        INCBIN "x;1.bin"\nloop:   jr nz,loop\n')
    doc = b'"""Help."""\nUSAGE = __doc__\n'
    block = b'/* a */\n        ret\n'
    files = {'nexclash/m.py': py, 'nexclash/d.py': doc, 'asm/g.asm': asm, 'asm/b.asm': block,
             'asm/kosmos_hooks.asm': b'        ret\n'}
    keep = [('nexclash/m.py', b'Module text.', b'Other words,\nmore lines.'), ('nexclash/m.py', b'Adds.', b'Sums.'),
            ('nexclash/m.py', b'# sum', b'# the sum'), ('nexclash/m.py', b'    """Adds."""\n', b''),
            ('nexclash/m.py', b'return a + b ', b'return (a + b) '), ('asm/g.asm', b'; header', b'; another\n\n;'),
            ('asm/g.asm', b'; count', b'; how many'), ('asm/g.asm', b'; swap', b'; "other'),
            ('asm/g.asm', b'; text', b"; it's"), ('asm/g.asm', b'ld a,V_N          ;', b'ld   a,V_N ;'),
            ('nexclash/d.py', b'__doc__\n', b'__doc__  # c\n')]
    stale = [('nexclash/m.py', b'40', b'41'), ('nexclash/m.py', b'a + b', b'a - b'), ('nexclash/m.py', b'b=2', b'b=3'),
             ('nexclash/m.py', b'a + b', b'b + a'), ('nexclash/m.py', b'40', b'40.0'), ('nexclash/m.py', b'case None', b'case False'),
             ('nexclash/m.py', b'def f', b'@staticmethod\ndef f'), ('nexclash/m.py', b'return', b'return  -'),
             ('nexclash/m.py', b'# sum\n', b'# sum\n    f.f_lineno\n'), ('nexclash/m.py', b'return', b'retrun ('),
             ('nexclash/d.py', b'Help.', b'Other.'), ('asm/g.asm', b'EQU 5', b'EQU 6'), ('asm/g.asm', b'ld a,V_N', b'ld b,V_N'),
             ('asm/g.asm', b'loop:   jr', b'loop2:  jr'), ('asm/g.asm', b'jr nz,loop', b'jr z,loop'),
             ('asm/g.asm', b'\nloop:', b'\n loop:'), ('asm/g.asm', b'"a;b"', b'"a;c"'), ('asm/g.asm', b'"a;b"', b'"a; b"'),
             ('asm/g.asm', b'1<<2', b'1<<3'), ('asm/g.asm', b'x;1.bin', b'x;2.bin'), ('asm/g.asm', b'; count', b'\\'),
             ('asm/g.asm', b'; header', b'/* header'), ('asm/g.asm', b'; header', b'  LUA ; header'),
             ('asm/b.asm', b'a */', b'b */'), ('asm/kosmos_hooks.asm', b'ret', b'ret ; c')]
    bad = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        def put(rel, data):
            os.makedirs(os.path.dirname(os.path.join(d, rel)), exist_ok=True)
            with open(os.path.join(d, rel), 'wb') as f:
                f.write(data)
        for rel, data in files.items():
            put(rel, data)
        was = hashes(files, d)
        git = ['-c', 'user.name=x', '-c', 'user.email=x@x', '-c', 'core.autocrlf=false', '-c', 'commit.gpgsign=false']
        _git(d, ['init', '-q'])
        _git(d, git + ['add', '.'])
        _git(d, git + ['commit', '-qm', 'x', '--no-verify'])
        for want, plants in ((False, keep), (True, stale)):
            for rel, old, new in plants:
                assert old in files[rel], (rel, old)
                put(rel, files[rel].replace(old, new, 1))
                if bool(changed(was, hashes(files, d), root=d)) != want:
                    bad.append('code compare: %s %r -> %r must %s' % (rel, old, new, 'be stale' if want else 'keep the stamp'))
                put(rel, files[rel])
        put('nexclash/m.py', py + b'# more\n')
        now = hashes(files, d)
        if changed(was, now, root=d):
            bad.append('code compare: an appended comment made the stamp stale (is git there?)')
        if changed(dict(was, **{'nexclash/m.py': 'f' * 16}), now, root=d) != ['nexclash/m.py']:
            bad.append('code compare: a version the history does not hold must be stale')
        if changed(was, dict(now, **{'nexclash/m.py': 'f' * 16}), root=d) != ['nexclash/m.py']:
            bad.append('code compare: a hash that is not the file on disk must be stale')
        _HISTORY[d], _VERSIONS_OF[d, 'nexclash/m.py'] = {}, {}        # a shallow clone: the old version is not there
        _SAME.clear()
        if changed(was, now, root=d) != ['nexclash/m.py']:
            bad.append('code compare: with no history the file must be stale')
        if d in _CAT:
            _CAT[d].stdin.close()
            _CAT.pop(d).wait()
    return bad


def _selfcheck():
    """plan() on synthetic stamps (no reference files needed), the module docstring's rule case by case: an unchanged
    tree skips everything; a changed file, own or shared, rebuilds its dependants and replays nothing but the
    canaries (shared files only); a replay left due survives a rebuild stamp; a declared verifier fault, a changed
    recording / verify recipe / expected output are due, a changed build argument or module list is not; an excluded
    record is never planned. -> failures"""
    import copy
    recs = [r for r in all_records() if r.get('rebuild') and not r.get('excluded') and not r.get('blocked')]
    base = {r['name']: state(r) for r in recs}
    bad = _text_check()
    for n in CANARIES:                          # the canary set: real records that can be replayed
        r = next((x for x in all_records() if x['name'] == n), None)
        if r is None or not r.get('verify') or not r.get('rebuild') or r.get('excluded'):
            bad.append('CANARIES: %s is not a record with a rebuild and a verify recipe' % n)

    def stamped(edit=None, verified_edit=None, date='2026-01-01'):
        """the records, stamped now; `edit` = a file changed since both stamps, `verified_edit` = since verified only"""
        rs = copy.deepcopy(recs)
        for r in rs:
            c = dict(base[r['name']])
            v = dict(c)
            if edit and edit in c:
                c[edit] = v[edit] = 'old'
            if verified_edit and verified_edit in v:
                v[verified_edit] = 'old'
            r['checked'], r['verified'] = {'deps': c, 'date': date}, {'deps': v, 'date': date}
        return rs

    def run(edit=None, verified_edit=None, **kw):
        return {r['name']: act for r, act, _ in plan(stamped(edit, verified_edit), **kw)[0]}

    def canary(r):
        return r['name'] in CANARIES and r.get('verify')
    p = run()
    if set(p.values()) != {'skip'}:
        bad.append('unchanged tree: %s' % p)
    p = run('nexclash/chuckie.py')              # rule 1: a game's own file (a canary's, even) -> rebuild, no replay
    if p['chuckie_egg'] != 'rebuild' or any(a != 'skip' for n, a in p.items() if n != 'chuckie_egg'):
        bad.append('own file: %s' % {n: a for n, a in p.items() if a != 'skip'})
    p = run('nexclash/z80tonex.py')             # rules 1 + 3: a shared file -> every dependant rebuilt, the canaries replayed
    for r in recs:
        want = 'reverify' if canary(r) else 'rebuild'
        if p[r['name']] != want:
            bad.append('shared file: %s %s, want %s' % (r['name'], p[r['name']], want))
    if sum(1 for a in p.values() if a == 'reverify') != len(CANARIES):
        bad.append('shared file: %d replays, want the %d canaries' % (sum(a == 'reverify' for a in p.values()), len(CANARIES)))
    for f in ('nexclash/engines.py', 'nexclash/detectors.py'):      # REBUILD_ONLY shared files: no canary replays
        p = run(f)
        if any(a != 'rebuild' for a in p.values()):
            bad.append('rebuild-only file (%s): %s' % (f, {n: a for n, a in p.items() if a != 'rebuild'}))
    p = run(verified_edit='nexclash/z80tonex.py')   # the rebuilds stamped: the canaries' replays stay due, nothing else
    for r in recs:
        want = 'reverify' if canary(r) else 'skip'
        if p[r['name']] != want:
            bad.append('canary replay due after a rebuild stamp: %s %s, want %s' % (r['name'], p[r['name']], want))
    p = run(verified_edit='nexclash/chuckie.py')    # an own file differs from the verified stamp only: no reason at all
    if set(p.values()) != {'skip'}:
        bad.append('own file changed since verified, rebuild stamped: %s, want skip' % {n: a for n, a in p.items() if a != 'skip'})
    # rule 2c: a declared verifier fault makes every game that holds the file and was verified before its date due
    fault = [{'file': 'nexclash/z80tonex.py', 'date': '2026-01-02', 'reason': 'selfcheck'}]
    p = run(faults=fault)
    for r in recs:
        want = 'reverify' if r.get('verify') else 'skip'
        if p[r['name']] != want:
            bad.append('verifier fault: %s %s, want %s' % (r['name'], p[r['name']], want))
    p = {r['name']: act for r, act, _ in plan(stamped(date='2026-01-02'), faults=fault)[0]}
    if set(p.values()) != {'skip'}:
        bad.append('verifier fault: games verified on its date are due: %s' % {n: a for n, a in p.items() if a != 'skip'})
    p = run(faults=[{'file': 'nexclash/chuckie.py', 'date': '2026-01-02', 'reason': 'selfcheck'}])
    if p['chuckie_egg'] != 'reverify' or any(a != 'skip' for n, a in p.items() if n != 'chuckie_egg'):
        bad.append('verifier fault in one game\'s file: %s' % {n: a for n, a in p.items() if a != 'skip'})
    # a shared file no canary holds is named (uncovered), one a canary holds is not
    held = set().union(*(set(base[r['name']]) for r in recs if r['name'] in CANARIES))
    lone = next((f for r in recs for f in sorted(base[r['name']]) if f not in held and f not in own(r)
                 and f not in REBUILD_ONLY), None)
    if lone:
        items, now_all = plan(stamped(lone))
        if lone not in uncovered(items, now_all):
            bad.append('uncovered: %s (held by no canary) is not named' % lone)
    items, now_all = plan(stamped('nexclash/z80tonex.py'))
    if uncovered(items, now_all):
        bad.append('uncovered: z80tonex.py (every canary holds it) is named: %s' % uncovered(items, now_all))
    if not summary(items, now_all)[0].startswith('plan: %d reverify, ' % len(CANARIES)):
        bad.append('summary: %s' % summary(items, now_all)[0])
    # INCLUDE keys are repository paths with '/' whatever the platform writes (a Windows source's "lib\\x.asm")
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, 'asm', 'lib'))
        open(os.path.join(d, 'asm', 'g.asm'), 'w').write('        INCLUDE "lib\\y.asm"\n')
        open(os.path.join(d, 'asm', 'lib', 'y.asm'), 'w').write('        INCLUDE "z.inc"\n')
        open(os.path.join(d, 'asm', 'lib', 'z.inc'), 'w').write('')
        got = asm_includes('asm/g.asm', root=d)
        if got != {'asm/lib/y.asm', 'asm/lib/z.inc'}:
            bad.append('asm_includes: %s, want asm/lib/y.asm and asm/lib/z.inc' % sorted(got))
    # exclusion: a record marked "excluded" stays 'none' even when its own and shared files changed
    ex = copy.deepcopy(recs[0])
    ex['excluded'] = 'selfcheck'
    ex['checked'] = ex['verified'] = {'deps': {k: 'old' for k in base[ex['name']]}}
    acts = [a for r, a, _ in plan([ex])[0]]
    if acts != ['none']:
        bad.append('excluded record planned: %s' % acts)
    # rule 2b, recipe and ROM identity (PSEUDO): a stamped record whose recordings, verify recipe or proven outputs
    # change (VERIFY_FIELDS) is due; the rest of the recipe only rebuilds; prose and stamps are not recipe
    by = {r['name']: r for r in recs}

    def one(name, edit, want, env_rom=None, legacy=False):
        r = copy.deepcopy(by[name])
        keep = os.environ.get('NEXCLASH_NEXT_ROM')
        try:
            if env_rom is not None:
                os.environ['NEXCLASH_NEXT_ROM'] = env_rom
            now = state(r)
            if legacy:
                now = {k: v for k, v in now.items() if k not in PSEUDO}
            stamp(r, 'verified', now, 'selfcheck')
            edit(r)
            got = plan([r])[0][0][1]
        finally:
            if keep is None:
                os.environ.pop('NEXCLASH_NEXT_ROM', None)
            else:
                os.environ['NEXCLASH_NEXT_ROM'] = keep
        return got == want or bad.append('recipe: %s %s -> %s, want %s' % (name, edit.__doc__, got, want))

    def rework_arg(r):
        """a rework argument"""
        r['rework'][0]['args'].append('--allow-60hz')

    def pin(r):
        """the pin rom3 -> whole"""
        r['pin']['altrom_fill'] = 'whole'

    def waiver(r):
        """rom_paths_known removed"""
        r.pop('rom_paths_known', None)

    def input_md5(r):
        """a recording's MD5"""
        (r['inputs']['recordings'] or [r['inputs']['snapshot']])[0]['md5'] = '0' * 32

    def tape_md5(r):
        """a tape's MD5 (inputs.tapes)"""
        r['inputs']['tapes'][-1]['files'][0]['md5'] = '0' * 32

    def build_arg(r):
        """a rebuild argument"""
        r['rebuild'].setdefault('args', []).append('--quick')

    def output(r):
        """an expected output MD5"""
        next(iter(r['outputs'].values()))['md5'] = '0' * 32

    def prose(r):
        """a note and a status line (prose)"""
        r['verify']['note'] = 'changed'
        r.setdefault('status', {})['next'] = 'changed'

    def modules(r):
        """the modules list (a helper moved)"""
        r['modules'] = r['modules'] + ['common']
        r['shared_data'] = list(r.get('shared_data', [])) + ['nexclash.py']

    def verify_arg(r):
        """a verify argument"""
        r['verify'].setdefault('args', []).append('--allow-60hz')
    one('jetpac', rework_arg, 'reverify')
    pinned = next((r['name'] for r in recs if (r.get('pin') or {}).get('altrom_fill') == 'rom3' and r.get('verify') and not r.get('excluded')), None)
    if pinned:                                                  # any game still on the old ROM fill (a new version of one leaves it)
        one(pinned, pin, 'reverify')
    one('knight_tyme', waiver, 'reverify')
    one('lunar_jetman', input_md5, 'reverify')
    for r in recs:                              # a tape-set game: its tapes are inputs like any other (rebuild = due)
        if r['inputs'].get('tapes'):
            one(r['name'], tape_md5, 'reverify' if r.get('verify') else 'rebuild')
            break
    one('commando', build_arg, 'rebuild')                      # outputs show a build change: the run decides (2a)
    one('lunar_jetman', modules, 'rebuild')
    one('lunar_jetman', verify_arg, 'reverify')
    one('smash_tv', output, 'reverify')
    one('midnight_resistance', prose, 'skip')
    if pinned:
        one(pinned, pin, 'skip', legacy=True)                  # a stamp before the digest: taken as it is
    # stamps from before 'proof' (whole-recipe digest only): the checked stamp of a passed rebuild vouches for the
    # verification from then on - and never while a replay is due
    def old(r):
        st = state(r)
        r['checked'] = r['verified'] = {'deps': {k: v for k, v in st.items() if k != 'proof'}, 'date': '2026-01-01'}
        return r

    def act(r):
        return plan([r])[0][0][1]
    r = old(copy.deepcopy(by['lunar_jetman']))
    was = copy.deepcopy(r['verified'])
    if act(r) != 'skip':
        bad.append('old stamp, nothing changed: %s, want skip' % act(r))
    modules(r)
    if act(r) != 'reverify':
        bad.append('old stamp, modules changed, no rebuild stamp since: %s, want reverify (it cannot tell)' % act(r))
    r = old(copy.deepcopy(by['lunar_jetman']))
    stamp(r, 'checked', state(r), '2026-01-03')
    if r['verified'] != was or 'proof' not in r['checked']['deps']:
        bad.append('stamp: a rebuild stamp changed the verified stamp, or carries no proof digest')
    modules(r)
    if act(r) != 'rebuild':
        bad.append('old stamp + rebuild stamp, modules changed: %s, want rebuild' % act(r))
    verify_arg(r)
    stamp(r, 'checked', state(r), '2026-01-04')        # the rebuild passes and is stamped: the replay stays due
    modules(r)
    if act(r) != 'reverify' or 'proof' in r['checked']['deps']:
        bad.append('old stamp, verify recipe changed, rebuild stamped: %s, want reverify' % act(r))
    stamp(r, 'verified', state(r), '2026-01-05')
    if act(r) != 'skip' or r['verified']['deps'].get('proof') != proof_digest(r):
        bad.append('re-verified: %s, want skip with the proof digest in the stamp' % act(r))
    r = copy.deepcopy(by['lunar_jetman'])
    r.pop('verified', None)
    if act(r) != 'reverify':
        bad.append('never verified: %s, want reverify' % act(r))
    if [a for _, a, _ in plan(stamped(), full=True)[0] if a != 'reverify'] != ['rebuild'] * sum(1 for x in recs if not x.get('verify')):
        bad.append('--full: every record with a verify recipe replays, the others rebuild')
    rom = os.path.join(ROOT, 'docs', 'records', 'chuckie_egg.json')   # any file: a stand-in "ROM"
    one('chuckie_egg', lambda r: os.environ.__setitem__('NEXCLASH_NEXT_ROM', os.path.join(ROOT, 'README.md')),
        'reverify', env_rom=rom)                                # another ROM supplied
    one('chuckie_egg', lambda r: os.environ.pop('NEXCLASH_NEXT_ROM'), 'skip', env_rom=rom)   # none supplied now
    # Pillow's version: named by the stamps of the builds that import PIL, and by no other
    pil = next((r for r in recs if 'pillow' in deps(r)), None)
    if pil is None or uses_pillow(['hwaddr']) or not uses_pillow(['coloursheet']):   # every record may have the entry: shared code draws
        bad.append('pillow: want a record with the entry, coloursheet.py seen to import PIL and hwaddr.py not')
    else:
        now = state(pil)
        if changed(dict(now, pillow='0'), now) != ['pillow']:
            bad.append('pillow: another version in the stamp is not reported')
        if changed({k: v for k, v in now.items() if k != 'pillow'}, now):
            bad.append('pillow: a stamp from before the entry is reported as changed')
        if 'pillow' in own(pil):
            bad.append('pillow: counted as the game\'s own file (it is shared: rebuild, the canaries replay)')
    # evidence levels: the play test (category 'hardware') has its own three; an old level or a missing scope is refused
    for lvl, scope, want in (('played on hardware', 's', 0), ('played in emulator', 's', 0), ('not played', '', 0),
                             ('played', 's', 1), ('host', 's', 1), ('played on hardware', '', 1), ('played in emulator', '', 1)):
        e = {'name': 'x', 'status': {'evidence': {'hardware': {'level': lvl, 'scope': scope}}}}
        if len(evidence_problems(e)) != want:
            bad.append('evidence: hardware level %r scope %r should give %d problem(s)' % (lvl, scope, want))
    if not evidence_problems({'name': 'x', 'status': {'evidence': {'timing': {'level': 'played on hardware', 'scope': 's'}}}}):
        bad.append('evidence: a play level is accepted outside the hardware category')
    if evidence({'name': 'x'})['hardware']['level'] != 'not played' or evidence({'name': 'x'})['timing']['level'] != 'not assessed':
        bad.append('evidence: defaults are not not played / not assessed')
    bad += [b for r in all_records() for b in evidence_problems(r)]
    # a stamp writes LF only, whatever the platform
    with tempfile.TemporaryDirectory() as d:
        old, globals()['RECORDS'] = RECORDS, d
        try:
            save(recs[0])
            raw = open(os.path.join(d, recs[0]['name'] + '.json'), 'rb').read()
        finally:
            globals()['RECORDS'] = old
    if b'\r' in raw or not raw.endswith(b'}\n') or json.loads(raw.decode('utf-8')) != recs[0]:
        bad.append('save: a record is not written as LF-only UTF-8 that loads back unchanged')
    return bad


def stamp(rec, kind, now, date, extra=None):
    """Record a passed check ('checked') or verification ('verified', implies checked). A check never touches the
    verified stamp. While a re-verification is due for the recipe (proof_changed) the checked stamp leaves 'proof'
    out, so a passed rebuild cannot vouch for recordings that were never replayed."""
    s = {'deps': dict(now), 'date': date}
    s.update(extra or {})
    if kind == 'verified':
        rec['verified'] = {'deps': dict(now), **{k: v for k, v in s.items() if k != 'deps'}}
    elif proof_changed(rec, now):
        s['deps'].pop('proof', None)
    rec['checked'] = s


# -------------------------------------------------------------------------------------- views

GEN_BEGIN = '<!-- generated from docs/records by `python -m nexclash.records views`: do not edit by hand -->'
GEN_END = '<!-- end generated -->'


def _replace_block(text, block, where):
    if GEN_BEGIN in text:
        a = text.index(GEN_BEGIN)
        b = text.index(GEN_END) + len(GEN_END)
        return text[:a] + block + text[b:]
    return text.replace(where, block, 1) if where in text else text + '\n' + block + '\n'


def grouped(recs):
    """The records in view order: by `order`, each edition (record field `edition`: its primary's name) right after its
    primary, editions of one primary by their own order. Without editions this is plain `order`."""
    by = {r['name']: r for r in recs}
    def o(r):                       # a record without `order` (a contributor leaves it out) sorts after the numbered ones
        return (r.get('order') is None, r.get('order') or 0)
    def key(r):
        p = by.get(r.get('edition'))
        return (o(p), 1, o(r), r['name']) if p else (o(r), 0, (False, 0), r['name'])
    return sorted(recs, key=key)


def hardware_cell(rec):
    """STATUS.md's Hardware text: the board results of this build (or the last one, of an earlier build), then the record's own
    words, unless those only say it is untested."""
    said = (rec.get('status') or {}).get('hardware', '-')
    got = ['board %s: %s' % (r, w) for r, w in (('FAIL', board_say(rec, 'fail')), ('pass', board_say(rec, 'pass'))) if w]
    tests = (rec.get('mark') or {}).get('board') or []
    if tests and not got:
        b = tests[-1]
        got = ['board %s: %s %s (an earlier build)' % (b.get('result'), b.get('board'), b.get('date'))]
    return '; '.join(got + ([] if got and UNTESTED.fullmatch(said) else [said]))


UNTESTED = re.compile(r'\s*(?:-|none|untested|not (?:tested|run|tried))?\.?\s*', re.I)
FIRST_ROUND = re.compile(r'\s*(?:a )?hardware (?:round|test)\.?\s*', re.I)       # status.next: done once this build has a pass


MARK_NOTES = (('uncertain', 'uncertain'), ('note', 'no finish proof'))


def mark_cell(rec):
    """The check mark a record's line shows (record field "mark", written by tools/marks.py): '-' without one. The mark
    is the highest any version earned, with that version ("an earlier build": rebuilt since under that number); a proven
    regression shows beta (an alpha stays alpha) and the release with it. An alpha untouched for six months: "looking for someone". BOARD FAIL stands beside any mark while the latest test of this build on
    a board is a fail: a reader never sees the mark alone."""
    m = rec.get('mark') or {}
    failed = board_say(rec, 'fail')
    if failed:
        rest = mark_cell(dict(rec, mark={k: v for k, v in m.items() if k != 'board'}))
        return ('' if rest == '-' else rest + ', ') + 'BOARD FAIL ' + failed
    if m.get('mark') not in ('alpha', 'beta', 'bronze', 'silver', 'gold'):
        return '-'
    f, late = m.get('fault'), alpha.LOOKING if alpha.idle(rec) else ''
    if f and m['mark'] in ('alpha', 'beta'):
        return '%s (regression in v%s; %s before)%s' % (m['mark'], f.get('version'), f.get('over', 'none'), late)
    extra = ['earned on v%s' % m['version']] if m.get('version') else []
    h = m.get('history') or []
    e = next((x for x in reversed(h) if x.get('version') == m.get('version') and x.get('mark') == m['mark']), {})
    tested = (e.get('evidence') or {}).get('build') or e.get('build')     # the .nex the mark was earned on
    now = {x.get('md5') for o in [rec] + (rec.get('rework') or []) for x in (o.get('outputs') or {}).values() if isinstance(x, dict)}
    if tested and now and tested not in now and h[-1].get('version') == m['version'] == str(rec.get('version') or m['version']):
        extra.append('an earlier build')                                  # rebuilt since under the same version number
    if f:
        extra.append('fault open in v%s' % f.get('version'))
    extra += [w for k, w in MARK_NOTES if m.get(k) and (k != 'uncertain' or m['mark'] == 'beta')
              and (k != 'note' or m[k] == 'no finish proof')]
    return m['mark'] + (' (%s)' % ', '.join(extra) if extra else '') + late


def letter(r):
    """The page a record stands on: the first letter or digit of its title (a leading "The" does not count)."""
    t = re.sub(r'^the\s+', '', r.get('status', {}).get('title', r['game']).strip().lower())
    c = next((x for x in t if x.isascii() and x.isalnum()), '0')
    return '0-9' if c.isdigit() else c


def by_letter(recs):
    out = {c: [] for c in LETTERS}
    for r in grouped(recs):
        out[letter(r)].append(r)
    return out


def view_index(recs, folder, wanted=lambda r: True):
    """The links to the letter pages, with how many games stand on each."""
    n = {c: sum(1 for r in rs if wanted(r)) for c, rs in by_letter(recs).items()}
    marks = {}
    for r in recs:
        if wanted(r):
            m = (r.get('mark') or {}).get('mark') or 'no mark'
            marks[m] = marks.get(m, 0) + 1
    say = ', '.join('%d %s' % (marks[m], m) for m in ('gold', 'silver', 'bronze', 'beta', 'alpha', 'no mark') if m in marks)
    return '\n'.join([GEN_BEGIN, '%d records: %s.' % (sum(n.values()), say), '', '| Page | Records |', '|---|---|']
                     + ['| [%s](%s/%s.md) | %d |' % (c.upper(), folder, c, n[c]) for c in LETTERS] + [GEN_END])


def view_page(kind, c, block):
    """One letter page, generated whole."""
    return '# %s: %s\n\n%s\n' % ({'status': 'Status', 'checksums': 'Checksums'}[kind], c.upper(), block)


def view_status(recs):
    rows = ['| Game | Mark | Speed | Engine (file) | Sprite build | Software | Hardware | Next |', '|---|---|---|---|---|---|---|---|']
    for r in grouped(recs):
        if not r.get('in_status', True):
            continue
        st, note = r.get('status', {}), grade_note(r)
        rows.append('| %s | %s | %s | %s | %s | %s | %s | %s |' % (
            st.get('title', r['game']), mark_cell(r), speedtag.text(r), st.get('engine_col', '%s (%s)' % (r['engine'], r['doc'])), st.get('build', '-'),
            note if note and st.get('software') == 'TBD' else st.get('software', '-') + (' (%s)' % note if note else ''),
            hardware_cell(r), '-' if FIRST_ROUND.fullmatch(st.get('next', '-')) and board_say(r, 'pass') and not board_say(r, 'fail')
            else st.get('next', '-')))
    return GEN_BEGIN + '\n' + '\n'.join(rows) + '\n\n' + LEGEND + (ALPHA_LEGEND if any(alpha.shown(r) for r in recs) else '') + '\n' + GEN_END


def view_checksums(recs):
    lines = ['Every game\'s verified outputs (`selftest.py` rebuilds them; the record says how):', '']
    for r in grouped(recs):
        o = r.get('outputs', {})
        parts = ['`%s` %s' % (v['file'], v['md5']) for k, v in o.items()]
        parts += ['`%s --strategy %s` %s%s' % (x['file'], x['strategy'], x['md5'], ' (%s)' % x['note'] if x.get('note') else '')
                  for x in r.get('repro', [])]
        v, note = r.get('verified', {}), grade_note(r)
        lines.append('- %s (%s): %s; verified %s%s%s' % (
            r['game'], r['name'], ', '.join(parts), v.get('date', 'never'),
            '' if r.get('rebuild') else ' (no automated rebuild yet)', ' (%s)' % note if note else '')
            + (' [edition of %s]' % r['edition'] if r.get('edition') else ''))
    return GEN_BEGIN + '\n' + '\n'.join(lines) + '\n' + GEN_END


def _proof(r):
    """How a record's outputs are proven: differential (replayed against a recording), not differential, or rebuild only."""
    v = r.get('verify')
    if not v:
        return 'rebuild only'
    if v.get('superseded'):
        return 'rebuild only (superseded by %s)' % v['superseded']
    return 'not differential' if v.get('differential') is False else 'differential'


def _releases(r):
    """(snapshot MD5, release) for a record and each of its reworks of the same snapshot (Jetpac v1.1, Atic Atac v1.3 /
    v1.4). A rework of another snapshot (a 128K release) is left out: listing it would make `patch` refuse that
    snapshot's default build where the rework needs options (Cauldron v1.1: --altrom-fill whole)."""
    snap = r['inputs']['snapshot']['md5']
    game = r['verified_json_game'] if r.get('verified_json_game') else r['game']
    base = {'record': r['name'], 'game': game, 'doc': r['doc'],
            'args': [x for x in r['rebuild'].get('args', []) if x != '--no-record'], 'proof': _proof(r),
            'nex': {k: v['md5'] for k, v in r['outputs'].items()}, 'grade': SHOWN[grade(r)]}   # every release says
    if (r.get('mark') or {}).get('mark') and not board_say(r, 'fail'):       # its check mark (tools/marks.py): no bare word beside a board fail
        base['mark'] = r['mark']['mark']
    base['speed'] = speedtag.view(r)
    if r.get('defer'):                                                                  # its grade: never implied
        base['deferred'] = dict(r['defer'])
    yield snap, base
    for x in r.get('rework', []):
        if x.get('snapshot') and next((i['md5'] for i in x.get('inputs', []) if i.get('name') == x['snapshot']), None) != snap:
            continue
        if not x.get('outputs'):
            continue
        v = {'record': '%s rework %s' % (r['name'], x['name']), 'game': game, 'doc': r['doc'],
             'args': [a for a in x.get('args', []) if a != '--no-record'], 'proof': _proof(x),
             'nex': {k: o['md5'] for k, o in x['outputs'].items()}, 'rework': True, 'grade': SHOWN[grade(r, x)], 'speed': speedtag.view(x)}
        if x.get('env'):
            v['env'] = dict(x['env'])
        yield snap, v


def view_verified(recs):
    """One entry per snapshot MD5 (the release `patch` builds by default, for its title) with every release of that
    snapshot under 'variants', reworks included: a frozen or alternate release shares the snapshot, and a single
    entry let it overwrite the default. The
    default is a record's own build where there is one, a rework's only for a snapshot no record builds."""
    by = {}
    for r in recs:
        if r.get('verified_json', True) and r['inputs']['snapshot']['md5']:
            for m, v in _releases(r):
                by.setdefault(m, []).append(v)
    snaps = {}
    for m, vs in by.items():
        variants = sorted(vs, key=lambda v: v['record'])
        d = min(variants, key=lambda v: (bool(v.get('rework')), bool(v.get('env')), len(v['game']), v['record']))
        snaps[m] = dict({k: d[k] for k in ('game', 'doc', 'nex', 'proof', 'grade', 'mark', 'speed', 'deferred') if k in d}, variants=variants)
    names = {r['name']: r for r in recs}
    for r in recs:                                  # editions: grouped under their primary (nothing for a game without)
        p = names.get(r.get('edition'))
        e = snaps.get(r['inputs']['snapshot']['md5'])
        if p and e and r.get('verified_json', True):
            e['edition_of'] = p['name']
            if p['inputs']['snapshot']['md5'] in snaps:
                snaps[p['inputs']['snapshot']['md5']].setdefault('editions', []).append(r['name'])
    return {'_note': 'GENERATED from docs/records by `python -m nexclash.records views` - do not edit. '
                     'Snapshots with a recorded build: nex = the MD5s `nexclash.py patch` reproduces for the default '
                     'release; variants = every release of that snapshot (args: how it is selected; proof: '
                     'differential = replayed against a recording, otherwise not; grade: human-played / '
                     'machine-played / none, who played the recordings its verification replays; speed: '
                     'the default build against the original, below 1 = slower; text = the words to show a player).', 'snapshots': snaps}


def verified_selfcheck():
    """verified.json for a snapshot two releases share: both kept, the default the one with the plain title, and
    userflow.match_release taking each release's own outputs and refusing a sprite build neither made. -> failures"""
    from . import userflow
    recs = all_records()
    one = next(r for r in recs if r['name'] == 'jetpac')     # a second release of its snapshot, made up
    two = dict(one, name='jetpac_other', game=one['game'] + ' (other)', rework=[], mark={}, speed=None,
               outputs=dict(one['outputs'], sprites={'file': 'o.nex', 'md5': 'e' * 32}))
    shared = view_verified([two, one])['snapshots']
    snaps = view_verified(recs)['snapshots']
    bad = []
    for default, other in (('jetpac', 'jetpac_other'),):
        e = next((e for e in shared.values() if {default, other} <= {v['record'] for v in e.get('variants', [])}), None)
        if e is None:
            bad.append('verified.json: %s and %s not under one snapshot' % (default, other))
            continue
        rel = {v['record']: v for v in e['variants']}
        if e['nex'] != rel[default]['nex']:
            bad.append('verified.json: the default of %s / %s is not %s' % (default, other, default))
        for name in (default, other):
            got = {k: rel[name]['nex'].get(k) for k in ('plain', 'sprites')}
            hit = userflow.match_release(e, got)
            if not hit or hit['record'] != name:
                bad.append('match_release: %s outputs matched %s' % (name, hit and hit['record']))
        if userflow.match_release(e, {'plain': rel[default]['nex'].get('plain'), 'sprites': 'f' * 32}):
            bad.append('match_release: a sprite build no release made was accepted (%s)' % default)
    by_name = {r['name']: r for r in recs}
    for name, rw in (('jetpac', 'v11'), ('atic_atac', 'v13'), ('atic_atac', 'v14')):    # reworks of the same snapshot
        r = by_name.get(name)
        if not r:
            continue
        x = next(x for x in r['rework'] if x['name'] == rw)
        got = {'plain': (x['outputs'].get('plain') or r['outputs'].get('plain') or {}).get('md5'),   # v1.3 / v1.4 pin no
               'sprites': x['outputs']['sprites']['md5']}                                           # plain build
        hit = userflow.match_release(snaps[r['inputs']['snapshot']['md5']], got)
        if not hit or hit['record'] != '%s rework %s' % (name, rw):
            bad.append('match_release: %s %s outputs matched %s' % (name, rw, hit and hit['record']))
    with tempfile.TemporaryDirectory() as d:                                # userflow.output_paths: declared names
        if userflow.output_paths(d, 'g') != (os.path.join(d, 'g.nex'), os.path.join(d, 'g_sprites.nex')):
            bad.append('output_paths: NAME.nex / NAME_sprites.nex not the default')
        json.dump({'plain': 'g_plain-x.nex', 'default': 'g_sprites-x.nex'}, open(os.path.join(d, 'g_outputs.json'), 'w'))
        if userflow.output_paths(d, 'g') != (os.path.join(d, 'g_plain-x.nex'), os.path.join(d, 'g_sprites-x.nex')):
            bad.append('output_paths: NAME_outputs.json names not used')
        os.utime(os.path.join(d, 'g_outputs.json'), (1, 1))                  # an earlier build's declaration
        if userflow.output_paths(d, 'g', since=2) != (os.path.join(d, 'g.nex'), os.path.join(d, 'g_sprites.nex')):
            bad.append('output_paths: an earlier build\'s NAME_outputs.json was trusted')
    return bad


# GAMES.md: the short game list (name, published patch, mark, month added). What the records do not hold stands in
# docs/games_table.json, one line per record; a new record needs no line.
GAMES_TABLE = os.path.join(ROOT, 'docs', 'games_table.json')
NXC_URL = 'https://github.com/jattree/nxc/blob/main/'
_DATED = re.compile(r'\((?:19|20)[\dx]{2}(?:-\d\d(?:-\d\d)?)?\)\(')
_MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()


def _title_key(text):
    """A title without its brackets, article and punctuation, to compare a file name with a game."""
    t = re.sub(r'\([^)]*\)|\[[^\]]*\]', '', text).strip().lower()
    t = re.sub(r'^(.*), (the|la|el)\b', r'\2 \1', t)
    return re.sub(r'[^a-z0-9]', '', re.sub(r'^(the|la|el) ', '', t))


def database_name(rec, row):
    """The full database name, flags included: the table's `name`; else an edition's title ('X - (year)(publisher)...');
    else a snapshot or tape file name of the game's title carrying year and publisher; else the record's title."""
    if row.get('name'):
        return row['name']
    title = re.sub(r' \(edition\)$', '', (rec.get('status') or {}).get('title', rec['game']))
    if ' - (' in title and _DATED.search(title):
        return title.replace(' - (', ' (', 1)
    inputs = rec.get('inputs') or {}
    files = [inputs.get('snapshot') or {}] + [f for t in inputs.get('tapes') or [] for f in t.get('files', [])]
    for f in files:
        name = re.sub(r'\.\w{2,4}$', '', f.get('name') or '')
        m = _DATED.search(name)
        if m and _title_key(name[:m.start()]) == _title_key(rec['game']):
            return name
    return title


def short_name(full):
    """The database name without dump flags, side and English-language tags; a [128K] / [48-128K] flag stays as (128K)."""
    size = re.search(r'\[(16K|48K|128K|48K?-128K)\]', full)
    name = re.sub(r'\[[^\]]*\]|\((?:Side [AB]|en|en-es)\)', '', full).strip()
    name = re.sub(r' \((?:48K|128K)\)(?= \((?:19|20)\d\d)', '', name)           # 'X (128K) (1987)(...)(128K)'
    if size and 'K)' not in name:
        name += '(%s)' % size.group(1)
    return name


def added_month(rec, row):
    """'Nov 2026': the table's `added` (from git history, which a shallow checkout lacks), else the earliest date the
    record itself holds (its mark history, its check), so a new game needs no hand step."""
    d = row.get('added')
    if not d:
        m = rec.get('mark') or {}
        dates = [e.get(k) for e in [m] + m.get('history', []) for k in ('date', 'earned')]
        dates.append((rec.get('checked') or {}).get('date'))
        d = min((x for x in dates if x), default='')
    return '%s %s' % (_MONTHS[int(d[5:7]) - 1], d[:4]) if d else '-'


def view_games(recs, table):
    """GAMES.md's table: one row per game, sorted by name. An edition (another dump of a game) gets no row: its patches
    stand in the game's own row, its details in STATUS.md. Where two rows have one short name, those keep
    their flags, then the title's own distinction, then a number."""
    rows, others = [], {}
    for r in recs:
        if 'edition' in r:
            others.setdefault(r['edition'], []).extend(table.get(r['name'], {}).get('nxc', []))
    for r in recs:
        if r.get('in_status', True) and 'edition' not in r and not table.get(r['name'], {}).get('hide'):
            row = dict(table.get(r['name'], {}))
            row['nxc'] = row.get('nxc', []) + others.get(r['name'], [])
            full = database_name(r, row)
            rows.append([short_name(full), full, r, row])
    for step in ('flags', 'title', 'number'):
        groups = {}
        for x in sorted(rows, key=lambda x: x[2]['name']):
            groups.setdefault(x[0].casefold(), []).append(x)
        for same in groups.values():
            if len(same) < 2:
                continue
            for n, x in enumerate(same, 1):
                name, full, r, _ = x
                if step == 'flags':
                    if len({y[1] for y in same}) > 1:
                        x[0] = full
                elif step == 'number':
                    x[0] = '%s #%d' % (name, n)
                else:
                    own_words = re.search(r'\(([^()]*)\)$', (r.get('status') or {}).get('title', ''))
                    if own_words and own_words.group(0) not in name:
                        x[0] = '%s %s' % (name, own_words.group(0))
    out = ['| Game | NXC patch | Status | Added |', '|---|---|---|---|']
    for name, _, r, row in sorted(rows, key=lambda x: (x[0].casefold(), x[2]['name'])):
        links = []
        for path in row.get('nxc', []):
            tag = re.search(r'(\[[^\]/]*\])\.nxc$', path)
            label = 'NXC ' + tag.group(1)[1:-1] if tag and len(row['nxc']) > 1 else 'NXC'
            links.append('[%s](%s%s)' % (label, NXC_URL, urllib.parse.quote(path)))
        mark = (r.get('mark') or {}).get('mark')
        status = mark.capitalize() + (alpha.LOOKING if alpha.idle(r) else '') if mark else '-'
        if board_say(r, 'fail'):                            # no mark is shown alone beside a board fail (mark_cell)
            status += ' (BOARD FAIL)'
        out.append('| %s | %s | %s | %s |' % (name, ', '.join(links) or 'not yet', status, added_month(r, row)))
    return GEN_BEGIN + '\n' + '\n'.join(out) + '\n' + GEN_END


def games_table():
    with open(GAMES_TABLE, encoding='utf-8') as f:
        return json.load(f)['games']


def games_selfcheck():
    """view_games() on made-up records, and every line of docs/games_table.json names a record. -> failures"""
    def rec(name, game='Zed', title=None, mark='beta', **kw):
        return dict({'name': name, 'game': game, 'status': {'title': title or game},
                     'mark': {'mark': mark, 'date': '2027-02-03', 'history': [{'date': '2027-01-09'}]}}, **kw)
    tape = {'tapes': [{'files': [{'name': 'Zed (1987)(Acme)(Side A).tzx'}]}]}
    recs = [rec('z', inputs=tape),
            rec('z_ed1', title='Zed - (1987)(Acme)[a] (edition)', mark='gold', edition='z'),
            rec('old', 'Old', 'Old (from the tape)', 'silver'), rec('old2', 'Old', 'Old', 'bronze'),
            rec('gone', 'Gone', in_status=False), rec('hid', 'Hid'),
            rec('y', 'Why'), rec('y_ed1', 'Why', 'Why (edition)', edition='y'), rec('y_ed2', 'Why', 'Why (edition)', edition='y')]
    got = view_games(recs, {'hid': {'hide': True}, 'old': {'name': 'Old', 'added': '2026-10'},
                            'z': {'nxc': ['patches/Zed (1987)(Acme)/Zed [a].nxc']}}).split('\n')[3:-1]
    want = ['| Old | not yet | Bronze | Jan 2027 |',
            '| Old (from the tape) | not yet | Silver | Oct 2026 |',
            '| Zed (1987)(Acme) | [NXC](%spatches/Zed%%20%%281987%%29%%28Acme%%29/Zed%%20%%5Ba%%5D.nxc) | Beta | Jan 2027 |' % NXC_URL,
            '| Why | not yet | Beta | Jan 2027 |']
    want.sort(key=lambda row: row.split(' |')[0].casefold())
    bad = [] if got == want else ['GAMES: %s' % got]
    stray = sorted(set(games_table()) - {r['name'] for r in all_records()})
    if stray:
        bad.append('docs/games_table.json: no record %s' % ', '.join(stray))
    return bad


def _read_keep_eol(path):
    """(text with LF endings, the file's own line ending): a file keeps the endings it has in git."""
    raw = open(path, 'rb').read().decode('utf-8')
    return raw.replace('\r\n', '\n'), ('\r\n' if '\r\n' in raw else '\n')


def _write_eol(path, text, eol):
    with open(path, 'w', encoding='utf-8', newline='') as f:
        f.write(text.replace('\n', eol))


LETTERS = ('0-9',) + tuple('abcdefghijklmnopqrstuvwxyz')
# what views() writes, all of it. One page a letter: GitHub stops showing a page near 512 KB, and thousands of games are to come.
VIEW_FILES = ('STATUS.md', 'docs/VERIFICATION.md', 'docs/profiles/verified.json', 'GAMES.md') + tuple(
    'docs/%s/%s.md' % (d, c) for d in ('status', 'checksums') for c in LETTERS)
PAGE_LIMIT = 450000                        # bytes of a generated page: past it, split that letter


def view_rest(path, text):
    """The hand-written rest of a view's text: what is outside its generated block ('' for a file that is generated whole)."""
    if path.endswith('.json') or path.startswith(('docs/status/', 'docs/checksums/')):
        return ''
    return _replace_block(text.replace('\r\n', '\n'), '', '')


def views(check=False):
    """Regenerate STATUS.md's and GAMES.md's tables, VERIFICATION.md's checksum list and verified.json. check=True:
    write nothing, return the list of files that are out of date. On a game's branch (in a release zip: with one game's work in it) that leaves them alone, as it should:
    nothing is written and nothing is out of date (the group merge writes them)."""
    if not check and _left_to_the_merge():
        print(LEFT)
        return []
    recs = all_records()
    stale = []
    ageless = lambda t: t.replace(alpha.LOOKING, '') if check and t else t       # six months pass by themselves: no check fails for it
    paths = [os.path.join(ROOT, *p.split('/')) for p in VIEW_FILES]
    targets = [
        (paths[0], lambda t: _replace_block(t, view_index(recs, 'docs/status', lambda r: r.get('in_status', True)), '<!-- status table -->')),
        (paths[1],
         lambda t: _replace_block(t, view_index(recs, 'checksums'), '<!-- checksum list -->')),
        (paths[3], lambda t: _replace_block(t, view_games(recs, games_table()), '<!-- games table -->')),
    ]
    for c, rs in by_letter(recs).items():
        for kind, view in (('status', view_status), ('checksums', view_checksums)):
            targets.append((os.path.join(ROOT, 'docs', kind, c + '.md'), lambda t, k=kind, c=c, b=view(rs): view_page(k, c, b)))
    for path, fn in targets:
        old, eol = _read_keep_eol(path) if os.path.exists(path) else (None, '\n')
        new = fn(old)
        if len(new.encode('utf-8')) > PAGE_LIMIT:
            raise SystemExit('records: %s would pass %d bytes, GitHub will soon not show it: split it further' % (
                os.path.relpath(path, ROOT), PAGE_LIMIT))
        if ageless(new) != ageless(old):
            stale.append(os.path.relpath(path, ROOT))
            if not check:
                _write_eol(path, new, eol)
    vp = paths[2]
    new = json.dumps(view_verified(recs), indent=1)
    old, eol = _read_keep_eol(vp)
    if old != new:
        stale.append(os.path.relpath(vp, ROOT))
        if not check:
            _write_eol(vp, new, eol)
    if check and stale and _left_to_the_merge():
        print(LEFT)
        return []
    if check and stale and _old_on_main():
        print('records: %d generated view(s) are out of date on main already, not through this branch; the next group merge, release or '
              'change of a record writes them (`python -m nexclash.records views` does it now)' % len(stale))
        return []
    return stale


LEFT = ('records: the generated views stay as main has them on a game\'s branch: tools/group_merge.py writes them when it merges '
        'the game')


def _left_to_the_merge():
    """Is this checkout a game's branch (or a release zip with one game's work in it) that leaves the views alone (docs/MAINTAIN.md "Merge
    rule")? One rule: tools/ownfiles.py."""
    return _ownfiles('leaves_views')


def _old_on_main():
    """Did main have these views out of date already, and this branch no part in it?"""
    return _ownfiles('views_old_on_main')


def _ownfiles(rule):
    tools = os.path.join(ROOT, 'tools')
    if not os.path.isfile(os.path.join(tools, 'ownfiles.py')) or not any(os.path.exists(os.path.join(ROOT, x)) for x in ('.git', 'MANIFEST.json')):
        return False                                       # neither a clone nor a release zip: nothing to compare with
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import ownfiles
    return getattr(ownfiles, rule)(ROOT)


def main(argv):
    if argv[:1] == ['views']:
        st = views(check='--check' in argv)
        print(('out of date: ' if '--check' in argv else 'updated: ') + (', '.join(st) or 'nothing'))
        return 1 if st and '--check' in argv else 0
    if argv[:1] == ['deps'] and len(argv) > 1:
        r = load(argv[1])
        for p in deps(r):
            print(('own    ' if p in own(r) else 'shared ') + p)
        return 0
    if argv[:1] == ['evidence'] and len(argv) > 1:
        for c, e in evidence(load(argv[1])).items():
            print('%-12s %-13s %s' % (c, e['level'], e.get('scope', '')))
        return 0
    if argv[:1] == ['defer'] and len(argv) > 2 and argv[2] in ('--reason', '--clear'):
        import datetime
        r = load(argv[1])
        bad = set_defer(r, None if argv[2] == '--clear' else ' '.join(argv[3:]), datetime.date.today().isoformat())
        if bad:
            print('\n'.join(bad))
            return 1
        save(r)
        print('%s: %s; now run `python -m nexclash.records views`' % (
            r['name'], 'deferred to a person: %s' % r['defer']['reason'] if r.get('defer') else 'defer cleared'))
        return 0
    if argv[:1] == ['attach']:
        from . import editions
        return editions.main(argv[1:])
    if argv[:1] == ['selfcheck']:
        bad = selfcheck()
        print('\n'.join(bad) or 'plan selfcheck OK')
        return 1 if bad else 0
    if argv[:1] == ['plan']:
        items, now_all = plan(full='--full' in argv)
        for r, act, why in items:
            print('%-9s %-24s %s' % (act, r['name'], why))
        print('\n'.join(summary(items, now_all)))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))

