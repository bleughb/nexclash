#!/usr/bin/env python3
"""nexclash self-test, driven by the evidence records (docs/records/<game>.json; nexclash/records.py).

    python selftest.py --smoke             Chuckie Egg rebuilt from its snapshot, MD5s and its checks: seconds.
                                           Game sessions run this after touching shared code.
    python selftest.py --affected          maintainers, per change: rebuild the games whose dependencies
                                           changed since their last check (MD5s); list the re-verifications
                                           now due (--verify runs them)
    python selftest.py                     release: rebuild EVERY game (MD5s) + run the due re-verifications
    python selftest.py --full              every game rebuilt AND re-verified against its recordings (~2.5 h)
    python selftest.py --game NAME [--verify]   one game
    python selftest.py --game NAME --verify --quick N   the working loop while building a game: the same record-driven
                                           run (inputs staged, rebuild MD5s, verify recipe, check status) over the first
                                           N frames of each recording - minutes, not the full replay. Never stamps: the
                                           full run (--verify --stamp) is for the finished build, once.
    python selftest.py --plan              what --affected would do, without running anything
    python selftest.py --tools             the analysis commands (inspect/scan/isr/cost) and the .nxc output
                                           on Chuckie Egg, records.plan() on synthetic stamps, and the shared
                                           hook library's unit tests + negative controls (nexclash/hooklib.py,
                                           nexclash/nxbreader.py: the .nxb reader; nexclash/recipe_codecs.py:
                                           recipe assets both ways)
    python selftest.py --rules             the dependency rule (records.py), no game data; CI runs it.
    python selftest.py --adopt-dispatch    give current checked stamps their dispatch digest and `via` (records.py), no
                                           rebuild; touches nothing else and no record that is due.
    python selftest.py --dispatch-check    maintainers, before a merge that adds an engine row or sites table: engines.find
                                           and every detector over the reference snapshots (~16 s); the accepting engine and
                                           `via` must be the stamps', no unlisted snapshot taken by two detectors.
    python selftest.py --tools-ci          every --tools check that needs no game data (CI runs it); the rest is listed
                                           as SKIPPED with a count, never as passed; the audits docs/audit_open.json pins
                                           are reported as known open, there and in plain --tools; a new file or a higher
                                           count fails both. A red run ends with every failed part and failure.
    python selftest.py --canary            two-stage tool-chain check (Dean, 2026-10-13): stage 1 = the
                                           record marked "canary": 1 (Chuckie Egg) rebuilt, MD5s, seconds;
                                           if it fails, stage 2 = "canary": 2 (Midnight Resistance) rebuilt
                                           + quick differential verify (~2 min) to tell a broken tool chain
                                           from a game-specific fault. Every selftest run that FAILS a game
                                           runs stage 2 too and says which it is.
  options: [FOLDER] (default $NEXCLASH_REFERENCE, else ../specnext/reference; a FOLDER given becomes $NEXCLASH_REFERENCE
  for the whole run, so the checks that read reference files in this process use it too; a recording not there is
  read from $NEXCLASH_RECORDINGS/<folder>/<file>, the owner's local recordings, never in a repository), --stamp (write the
  passed results into the records: 'checked' after a rebuild, 'verified' after a re-verification),
  --jobs N (games in parallel), --human (also verify against the extra recordings a record lists), --recording (replay
  the recordings even when the record has a finish proof: nexclash/finproof.py; else the proof, the recordings, a WARN;
  and a recording of 500,000 frames or more whole: nexclash/longrec.py; else its start and 24 random sections),
  --no-next-rom (stamp a proof without the Next's own ROM: else --game --verify --stamp is refused without it),
  --work DIR (keep the run's folder and the failed commands' logs under DIR instead of the system temp folder, e.g.
  for a session that can only read its workspace; DIR gets a .gitignore of its own: it holds copies of the game files).

Rebuild = the record's recipe: snapshot (+ the recordings it names) + the stored build decisions, no
analysis, no verification - seconds per game. Re-verify = the record's verify recipe: auto recording or
the reference recordings, differential verification, simulated boot, the old-strategy builds (repro),
and a record's opt-in reworks ("rework": [{name, version, args, env, inputs, rebuild, verify, outputs, proof, note}],
rebuilt and re-verified with the record: auto with those args, environment and recipes; only a record that lists one
runs it - Jetpac's v1.1, 2026-11-04). A record input marked "missing" (not in the references) is not staged: the
verification that needs it is skipped (reported, nothing stamped), the rebuild and the reworks still run.
Which games need which is plan() in nexclash/records.py: a verified stamp follows the OUTPUT BYTES. Any file
changed -> rebuild its dependants (the same MD5s keep the verified stamp; other MD5s FAIL the game: re-verify);
a replay only for changed recordings / verify recipe, a declared verifier fault, --full, and the canary set when
shared files changed. Exit 0 = all good; 1 = a failure; 2 = no failure but games skipped (reference files missing).
A record marked "blocked" (records.py) is left out of every run but --game, with a WARN line each time; not run = no skip.

WITHOUT PUSH ACCESS to the nexclash repo (contributors, other users; Dean 2026-10-21) only ONE game
other than your own is ever run: --canary stage 1 (Chuckie Egg rebuilt, MD5s; stage 2 is a maintainer
diagnosis and is skipped). Allowed: --canary, --smoke, --tools, --plan, and --game NAME [--verify]
[--stamp] for a record that is NOT on origin/main yet (your own new game). Everything else - --affected,
--full, a release run, --game for an existing game - stops with exit 3: the maintainers run those.
Push access = `git push --dry-run` to origin succeeds (checked once, ~1-2 s; no git checkout, e.g.
the release zip = no push access). Offline maintainers: NEXCLASH_MAINTAINER=1 skips the check.
"""
import contextlib
import concurrent.futures
import threading
import datetime
import time
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from nexclash import records as R   # noqa: E402

NEXCLASH = os.path.join(HERE, 'nexclash.py')


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def reference_dir(pos):
    """FOLDER given, else nexclash/common.reference_dir() ($NEXCLASH_REFERENCE, else ../specnext/reference)."""
    from nexclash import common
    return pos[0] if pos else (common.reference_dir() if os.path.isdir(common.reference_dir()) else '')


def stage(rec, src, work, *, verify=False):
    """Copy the record's inputs from the reference folder under their canonical names; MD5-checked.
    -> (dir, None) or (None, why)."""
    from nexclash import common
    d = os.path.join(work, rec['name'])
    os.makedirs(d, exist_ok=True)
    rec['_gone'], rec['_notheld'] = [], []
    built_from = set((rec.get('rebuild') or {}).get('rzx', []))
    for it in [rec['inputs']['snapshot']] + rec['inputs']['recordings']:
        if it.get('missing') and not os.path.isfile(common.input_file(it.get('path', ''), src)):
            rec['_gone'].append(it['name'])     # the record says it is not in the references: the verify that
            continue                            # needs it is skipped (reverify), the rest runs
        if it['name'].lower().endswith('.rzx') and it['name'] not in built_from and \
                not os.path.isfile(common.input_file(it.get('path', ''), src)):     # reference folder, else $NEXCLASH_RECORDINGS
            rec['_notheld'].append(it['name'])  # recordings stay on the owner's PC: reverify takes the finish proof
            continue                            # (nexclash/finproof.py) or skips the replay with a WARN
        why = _stage_one(it, src, d)
        if why:
            return None, why
    for it in rec['inputs'].get('assets', []):   # other reference files the build reads (painted art): under assets/,
        from nexclash.reference_pack import safe_relative     # in a folder of their own when the name has one
        os.makedirs(os.path.dirname(os.path.join(d, 'assets', safe_relative(it['name']))), exist_ok=True)
        why = _stage_one(dict(it, name=os.path.join('assets', it['name'])), src, d)
        if why:
            return None, why
    if verify:
        for fixture in (rec.get('verify') or {}).get('files', []):
            why = _stage_one(fixture, src, d)
            if why:
                return None, why
        from nexclash import finproof
        rec['_fp_gone'] = [w for w in (_stage_one(it, src, d) for it in finproof.proof_files(rec)) if w]
    staged = set()
    for k, ts in enumerate(rec['inputs'].get('tapes', [])):   # tape sets (nexclash/tapeset.py): every file of every set
        for it in ts['files']:
            if it['name'] in staged:            # a file two sets share (Side B) is staged once
                continue
            if it.get('missing') and not os.path.isfile(os.path.join(src, it.get('path', ''))):
                rec['_gone'].append(it['name'])
                continue
            why = _stage_one(it, src, d)
            if why:
                return None, why
            staged.add(it['name'])
    for x in rec.get('rework', []):             # a rework's own inputs: missing ones skip the rework, never the base
        miss = [w for w in (_stage_one(it, src, d) for it in x.get('inputs', [])) if w]
        if miss:
            x['_missing'] = '; '.join(miss)
    return d, None


def _stage_one(it, src, d):
    from nexclash import common
    p = common.input_file(it.get('path', ''), src)          # a recording: the reference folder, else $NEXCLASH_RECORDINGS
    if it['name'] in common.FILES and not (it.get('path') and os.path.isfile(p)):
        p = os.path.join(src, '_common', it['name'])     # a common file (enNextZX.rom) lives once, in _common/
        if not os.path.isfile(p) or (it.get('md5') and md5(p) != it['md5']):
            return '%s is missing (MD5 %s): get it from %s and place it at %s' % (
                it['name'], common.FILES[it['name']][0], common.FILES[it['name']][2], p)
    if not it.get('path') or not os.path.isfile(p):
        return 'missing %s' % (it.get('path') or it['name'])
    if it.get('md5') and md5(p) != it['md5']:
        return '%s md5 %s, record says %s' % (it['path'], md5(p), it['md5'])
    shutil.copy(p, os.path.join(d, it['name']))
    return None


def _tapes(rec, d, k=0):
    """auto's --tape arguments for the record's tape set k (inputs.tapes; nexclash/tapeset.py), in order; [] for a
    snapshot-only game or a set with a file the record marks missing (not staged)."""
    sets = rec['inputs'].get('tapes', [])
    if k >= len(sets) or any(it['name'] in rec.get('_gone', []) for it in sets[k]['files']):
        return []
    from nexclash import diskset
    return diskset.arguments([os.path.join(d, it['name']) for it in sets[k]['files']])


QUICK = None        # --quick N: the verify recipes replay only the first N frames (no stamp)
RECORDING = False   # --recording: replay the recordings even when the record has a finish proof (nexclash/finproof.py)
WORKDIR = None      # --work DIR: run folders and command logs go here instead of the system temp folder


def _quick_soft(n, lines, start):
    """A quick run derives its outputs and decisions from the first N frames only: a difference in them (lines from
    `start`) is a NOTE, not a failure - the rebuild before it checked the build's MD5s, and the full run decides."""
    if not QUICK:
        return n
    for i in range(start, len(lines)):
        if lines[i].startswith('FAIL'):
            lines[i] = 'NOTE' + lines[i][4:] + ' [quick: only %d frames analysed; the full run decides]' % QUICK
    return 0


def _run(cmd, env=None, lines=None):
    """Count subprocess failures even if it wrote expected outputs; retain its full diagnostic log."""
    fd, log = tempfile.mkstemp(prefix='nexclash_command_', suffix='.log', dir=WORKDIR)
    with os.fdopen(fd, 'wb') as stream:
        try:
            result = subprocess.run(cmd, stdout=stream, stderr=subprocess.STDOUT, env=env)
            code = result.returncode
        except OSError as error:
            stream.write(('Could not start command: %s\n' % error).encode())
            code = 127
    if not code:
        os.remove(log)
        return 0
    message = 'FAIL command exited %s: %s; log: %s' % (code, cmd, log)
    if lines is None:
        print(message)
    else:
        lines.append(message)
    return 1


def _audit_env(d, tag):
    """Declared inputs only (nexclash/inputaudit.py): the run may read the repository and the staged folder d."""
    log = os.path.join(d, 'input_audit_%s.log' % tag)
    if os.path.exists(log):
        os.remove(log)
    # the rom_paths cache is off here: an audited run replays for itself (a cache hit is a read of an undeclared file)
    # the command log is off too: in a worktree tools/stoplog.py reads the branch from the main clone's .git, a file outside d and the repository
    return dict(os.environ, NEXCLASH_INPUT_AUDIT=log, NEXCLASH_INPUT_ROOT=d, NEXCLASH_ROM_PATHS_CACHE='off', NEXCLASH_COMMAND_LOG='off'), log


def _audit_check(rec, log, lines, tag):
    from nexclash import inputaudit
    extra = inputaudit.read(log)
    if extra:
        lines.append('FAIL %s %s read files the record does not declare: %s' % (rec['name'], tag, ', '.join(extra[:4])))
        return 1
    return 0


def _report(out, name):
    p = os.path.join(out, name + '_report.txt')
    return open(p).read() if os.path.exists(p) else ''


def _snapname(rec):
    return os.path.splitext(rec['inputs']['snapshot']['name'])[0]


def _xname(rec, x):
    """The report name of a rework's build: its own snapshot's when it has one (rework "snapshot")."""
    return os.path.splitext(x['snapshot'])[0] if x.get('snapshot') else _snapname(rec)


def _check_outputs(rec, out, lines, want=None, stage_='rebuild'):
    bad = 0
    for k, o in (want or rec['outputs']).items():
        p = os.path.join(out, o['file'])
        got = md5(p) if os.path.exists(p) else None
        ok = got == o['md5']
        bad += not ok
        lines.append('%-4s %s %s %s%s%s' % ('OK' if ok else 'FAIL', rec['name'], stage_, o['file'],
                                            ' --strategy %s' % o['strategy'] if o.get('strategy') else '',
                                            '' if ok else ' (got %s)' % got))
    return bad


BUILD_CHECKS = (('Boot      :', 'simulated boot'), ('Decrypter :', 'decrypter check'))   # build-time checks in a report


def _boot_ok(rep, lines, label):
    bad = 0
    for key, what in BUILD_CHECKS:
        if key in rep and 'MISMATCH' in rep.split(key, 1)[1].split('\n', 1)[0]:
            lines.append('FAIL %s %s' % (label, what))
            bad += 1
    return bad


_ASM = {}                       # profile -> (ok, tail): one asm2profile --check per profile per run (Codex review P4)
_ASM_LOCKS = {}
_ASM_LOCK = threading.Lock()


def _asm_check(prof):
    """asm2profile --check PROF once per selftest run, its result given to every record that asks (threads)."""
    with _ASM_LOCK:
        lock = _ASM_LOCKS.setdefault(prof, threading.Lock())
    with lock:
        if prof not in _ASM:
            r = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'asm2profile.py'), '--check', prof],
                               capture_output=True, text=True)
            _ASM[prof] = (r.returncode == 0, (r.stdout + r.stderr).strip()[-200:])
        return _ASM[prof]


def checks(rec, lines):
    """Per-game quick checks of the game's own source files (run with every rebuild)."""
    bad = 0
    for c in rec.get('checks', []):
        if c.startswith('asm2profile:'):
            prof = c.split(':', 1)[1]
            ok, tail = _asm_check(prof)
            lines.append('%-4s %s hook profile %s = pinned sjasmplus output of its .asm%s' % (
                'OK' if ok else 'FAIL', rec['name'], prof, '' if ok else ' (%s)' % tail))
        elif c == 'dizzy5_asm':
            ok, info = dizzy5_asm()
            lines.append('%-4s %s asm/dizzy5_hooks.asm (pinned sjasmplus) = dizzy5.hook_code()%s' % (
                'OK' if ok else 'FAIL', rec['name'], '' if ok else ' (%s)' % info))
        else:
            ok = False
            lines.append('FAIL %s unknown check %r' % (rec['name'], c))
        bad += not ok
    return bad


def dizzy5_asm():
    """asm/dizzy5_hooks.asm has no profile hooks section (dizzy5.py emits the bytes itself): the pinned
    sjasmplus must produce exactly what dizzy5.hook_code() emits for the Dizzy V profile."""
    try:
        sys.path.insert(0, os.path.join(HERE, 'tools', 'sjasmplus'))
        import sjasm
        from nexclash import dizzy5
        with tempfile.TemporaryDirectory() as tmp:
            r = sjasm.run(['--zxnext', '--msg=war', os.path.join(HERE, 'asm', 'dizzy5_hooks.asm')],
                          cwd=tmp, capture_output=True, text=True)
            got = open(os.path.join(tmp, 'dizzy5_hooks.bin'), 'rb').read() if not r.returncode else b''
        prof = json.load(open(os.path.join(HERE, 'docs', 'profiles', 'dizzy5_spellbound_dizzy.json')))
        code = dizzy5.hook_code(prof)
        code = bytes(code[0] if isinstance(code, tuple) else code)
        return got == code, (r.stdout + r.stderr)[-200:] or (len(got), len(code))
    except Exception as e:                      # noqa: BLE001
        return False, e


def rebuild(rec, d, lines):
    """The record's rebuild recipe -> outputs (+ repro builds) compared with the verified MD5s."""
    rb = rec['rebuild']
    z80 = os.path.join(d, rec['inputs']['snapshot']['name'])
    out = os.path.join(d, 'rebuild')
    os.makedirs(out, exist_ok=True)
    bad = checks(rec, lines)
    env, alog = _audit_env(d, 'rebuild')
    env['NEXCLASH_BUILD_ONLY'] = '1'           # a rebuild proves the bytes; an engine that tests on every build (Winter Sports) leaves that to verify
    if rb.get('cmd') == 'convert':
        o = next(iter(rec['outputs'].values()))['file']
        bad += _run([sys.executable, NEXCLASH, 'convert', z80, '-o', os.path.join(out, o)] + rb.get('args', []), env, lines)
        return bad + _check_outputs(rec, out, lines) + _audit_check(rec, alog, lines, 'rebuild')
    if rec['inputs'].get('tapes') and not _tapes(rec, d):         # the primary tape set unavailable: no rebuild from the
        ts0 = rec['inputs']['tapes'][0]['set']                      # snapshot alone passed off as the recipe (Codex T5)
        lines.append('SKIP %s rebuild: tape set %s (a file the record marks missing); its reworks run' % (rec['name'], ts0))
        rec.setdefault('_incomplete', []).append('primary tape set %s missing' % ts0)
        return bad + _rebuild_reworks(rec, d, lines, z80, env) + _audit_check(rec, alog, lines, 'rebuild')
    cmd = [sys.executable, NEXCLASH, 'auto', '--no-nxc', z80, '--no-record'] + rb.get('args', []) + _tapes(rec, d)
    cmd = [c for i, c in enumerate(cmd) if c != '--no-record' or i == cmd.index('--no-record')]
    for r in rb.get('rzx', []):
        cmd += ['--rzx', os.path.join(d, r)]
    if rb.get('decisions'):
        dp = os.path.join(d, rec['name'] + '_decisions.json')
        json.dump(rb['decisions'], open(dp, 'w'))
        cmd += ['--decisions', dp]
    bad += _run(cmd + ['-o', out], env, lines)
    rep = _report(out, _snapname(rec))
    bad += _check_outputs(rec, out, lines) + _boot_ok(rep, lines, rec['name'])
    bad += recolour_guard(rec, out, lines, cmd, d)
    bad += delivery_check(rec, out, lines, _tapes(rec, d)[1::2])
    for k, ts in enumerate(rec['inputs'].get('tapes', [])[1:], 1):   # every other tape set: the same outputs
        targs = _tapes(rec, d, k)
        if not targs:
            lines.append('SKIP %s tape set %s (a file the record marks missing)' % (rec['name'], ts['set']))
            rec.setdefault('_incomplete', []).append('tape set %s not rebuilt (missing)' % ts['set'])    # no stamp (Codex T5)
            continue
        base = [c for i, c in enumerate(cmd) if c not in ('--tape', '--disk') and (i == 0 or cmd[i - 1] not in ('--tape', '--disk'))]
        to = os.path.join(d, 'rebuild_tapes_' + ts['set'])
        bad += _run(base + targs + ['-o', to], env, lines)
        bad += _check_outputs(rec, to, lines, stage_='rebuild (tape set %s)' % ts['set'])
    for x in rec.get('repro', []):
        ro = os.path.join(d, 'rebuild_' + x['strategy'])
        bad += _run(cmd + ['-o', ro, '--strategy', x['strategy']], env, lines)
        bad += _check_outputs(rec, ro, lines, {'repro': x}) + _boot_ok(_report(ro, _snapname(rec)), lines, rec['name'])
    return bad + _rebuild_reworks(rec, d, lines, z80, env) + _audit_check(rec, alog, lines, 'rebuild')


def _rebuild_reworks(rec, d, lines, z80, env):
    """Each opt-in rework's rebuild (its own args, environment and inputs: never the record's tape sets)."""
    bad = 0
    for x in rec.get('rework', []):
        if x.get('_missing'):
            lines.append('SKIP %s rework %s (%s)' % (rec['name'], x['name'], x['_missing']))
            continue
        ro = os.path.join(d, 'rebuild_rework_' + x['name'])
        bad += _run(_rework_cmd(z80, x, 'rebuild', d) + ['-o', ro], dict(env, **x.get('env', {})), lines)
        bad += _check_outputs(rec, ro, lines, x['outputs'], 'rebuild rework %s:' % x['name'])
        bad += _boot_ok(_report(ro, _xname(rec, x)), lines, '%s rework %s' % (rec['name'], x['name']))
        bad += rework_recolour_guard(rec, x, ro, lines)
    return bad


def rework_recolour_guard(rec, x, out, lines):
    """An engine whose recolour reads an opt-in rework's build (RECOLOUR 'rework', 'rework_outputs': the Dizzy series'
    Enhanced sets, whose colours are a private input read back from the build): the map read back reproduces the build,
    and the build recoloured to every pixel's default comes back with it (nexclash/recolour.guard_rework)."""
    from nexclash import recolour as rc
    mod = rc.engines().get(rec['name'])
    if not mod or mod.RECOLOUR.get('rework') != x['name']:
        return 0
    bad = 0
    for key in mod.RECOLOUR['rework_outputs']:
        p = os.path.join(out, x['outputs'][key]['file'])
        if not os.path.exists(p):
            lines.append('FAIL %s rework %s recolour: %s not built' % (rec['name'], x['name'], os.path.basename(p)))
            bad += 1
            continue
        ok, info = rc.guard_rework(open(p, 'rb').read(), mod)
        lines.append('%-4s %s rework %s recolour %s: %s' % ('OK' if ok else 'FAIL', rec['name'], x['name'], key, info))
        bad += not ok
    return bad


def _rework_cmd(z80, x, stage_, d):
    """An opt-in rework of an existing game (record "rework"): auto with the rework's own args, e.g.
    `--altrom-fill whole`, which overrides the record pin (Jetpac v1.1: engines.py picks jetpac_v11), plus its own
    "rebuild" / "verify" recipe (args, rzx, stored decisions), as a record's, and its own environment ("env", e.g.
    NEXCLASH_REWORK=atic_atac_v13 for a rework that keeps the pinned fill; the callers add it). "snapshot": the
    name of one of the rework's inputs to build from instead of the record's (a rework on another release of the game)."""
    rc = x.get(stage_) or {}
    if x.get('snapshot'):                       # a rework built from its own snapshot, one of its inputs (Lode Runner 128K)
        z80 = os.path.join(d, x['snapshot'])
    cmd = [sys.executable, NEXCLASH, 'auto', '--no-nxc', z80] + list(x.get('args', [])) + list(rc.get('args', []))
    if stage_ == 'rebuild' and '--no-record' not in cmd:
        cmd.append('--no-record')
    for r in rc.get('rzx', []):
        cmd += ['--rzx', os.path.join(d, r)]
    if stage_ == 'rebuild' and rc.get('decisions'):
        dp = os.path.join(d, 'rework_%s_decisions.json' % x['name'])
        json.dump(rc['decisions'], open(dp, 'w'))
        cmd += ['--decisions', dp]
    return cmd


def delivery_check(rec, out, lines, tapes):
    """docs/ENGINE_CONTRACT.md delivery_tests: a build that declares a tape start (NAME_outputs.json "tape") must load
    every level from start + TAP1 alone (the fix off: no SIT1): the engine's delivery_tests(start, tapes) on the
    rebuilt start, its negative control included. -> failures"""
    import glob
    import importlib
    bad = 0
    for f in sorted(glob.glob(os.path.join(out, '*_outputs.json'))):
        tape = json.load(open(f)).get('tape')
        if not tape:
            continue
        mod = importlib.import_module('nexclash.' + rec['engine'])
        if not hasattr(mod, 'delivery_tests') or not tapes:
            lines.append('FAIL %s delivery: %s' % (rec['name'], 'no tape set staged' if hasattr(mod, 'delivery_tests')
                                                    else 'a tape start without delivery_tests (docs/ENGINE_CONTRACT.md)'))
            bad += 1
            continue
        c = mod.delivery_tests(os.path.join(out, tape['start']), tapes)
        neg = any(k.startswith('negative') for k in c)
        ok = neg and not any(k.endswith('!') for k in c)
        lines.append('%-4s %s delivery %s: %s%s' % ('OK' if ok else 'FAIL', rec['name'], tape['start'],
                                                    ', '.join('%s %d' % kv for kv in sorted(c.items())),
                                                    '' if neg else ' (no negative control)'))
        bad += not ok
    return bad


def recolour_guard(rec, out, lines, cmd, d):
    """Engines with recolour (nexclash/recolour.py guard): the game built again with an empty colour
    map; recolour must turn each build into the other byte for byte, so it never drifts from the builder."""
    from nexclash import figpaint, recolour as rc
    from nexclash import coloursheet as cs
    mod = rc.engines().get(rec['name'])
    if not mod and not rec.get('edition') and getattr(rc.engine_of(rec), 'RECOLOUR', None):        # an edition's pictures are its main game's
        lines.append('OPEN %s recolour: not checked: RECOLOUR names neither this record as its game nor one of its builds as its output' % rec['name'])
    if not mod or not mod.RECOLOUR.get('outputs', (mod.RECOLOUR.get('output'),)):
        return 0                                # none, or only a rework's build (rework_recolour_guard)
    bo = os.path.join(d, 'rebuild_nocolours')
    os.makedirs(bo, exist_ok=True)
    empty = os.path.join(d, 'empty_colours.json')
    cs.save({}, empty, 'selftest: empty colour map')
    if _run(cmd + ['-o', bo], dict(os.environ, NEXCLASH_COLOURS=empty), lines):
        return 1
    bad = 0
    for key in mod.RECOLOUR.get('outputs', (mod.RECOLOUR['output'],)):
        o = rec['outputs'][key]['file']
        p, pb = os.path.join(out, o), os.path.join(bo, o)
        if not (os.path.exists(p) and os.path.exists(pb)):
            lines.append('FAIL %s recolour: %s not built %s' % (rec['name'], o, 'with an empty map' if os.path.exists(p)
                                                                 else 'with its map'))
            bad += 1
            continue
        ok, info = rc.guard(open(p, 'rb').read(), open(pb, 'rb').read(), mod)
        lines.append('%-4s %s recolour %s: %s' % ('OK' if ok else 'FAIL', rec['name'], o, info))
        bad += not ok
        if figpaint.roles(mod):                      # the engine declares its figures' parts (docs/ENGINE_CONTRACT.md)
            wrong, facts = figpaint.check(open(p, 'rb').read(), mod)
            lines.append('%-4s %s figure parts %s: %s' % ('FAIL' if wrong else 'OK', rec['name'], o, '; '.join(wrong) or facts))
            bad += bool(wrong)
    return bad


def _checks_status(out, name, label, lines, had_rzx, rec=None):
    """The run's structured check status (nexclash/runchecks.py, NAME_checks.json) -> failures (int); a check left
    incomplete, or a required one not run (recordings given, ROM path check 'not run'), is listed INCOMPLETE and kept in
    rec['_incomplete']: the run is no full verification and gets no stamp."""
    from nexclash import runchecks
    ck = runchecks.read(out, name)
    if ck is None:
        why = ['no check status (%s)' % os.path.basename(runchecks.path(out, name))]
    else:
        f = [c for c in ck['checks'] if c['status'] == 'fail']
        if f:
            lines.append('FAIL %s checks: %s' % (label, runchecks.line(f)))
            return 1
        why = ['%s %s: %s' % (c['check'], c['status'], c['why'][:200]) for c in ck['checks']
               if c['required'] and c['status'] not in runchecks.DONE]
        if had_rzx:
            why += ['%s not run although recordings were given' % c['check'] for c in ck['checks']
                    if c['status'] == 'not run']
        if QUICK and why and all(' not measured: ' in w for w in why):      # nothing to measure in the first N frames
            lines.append('NOTE %s: %s [quick: only %d frames analysed; the full run decides]' % (label, '; '.join(why), QUICK))
            why = []
    if why:
        lines.append('INCOMPLETE %s: %s' % (label, '; '.join(why)))
        if rec is not None:
            rec.setdefault('_incomplete', []).extend('%s: %s' % (label, w) for w in why)
    return 0


# What visiblecheck.report's four numbers count, for a game whose figures become sprites (said with every refusal; the
# text lives here, not in visiblecheck.py, which every new game's build depends on).
VISIBLE_CELL = ('a visible colour cell is one 8x8 attribute cell of the ULA screen as the player sees it, read after the frame '
                'is drawn (never inside a hook). For a sprite game: run the original and the build from the same state; checked = '
                'the cells a figure covers or its plotter changed in the original; figure = those cells whose attribute in the build '
                'still holds the figure\'s colour instead of the scenery\'s; original = those cells holding the figure\'s colour in the '
                'original (the clash the build removes; 0 only with a stated reason)')


def _visible_gate(rec, out, name, lines):
    """New games (nexclash/visiblecheck.py): no verified stamp without a passing visible-colour-cells report; the
    method and counts go into the stamp (rec['_visible']). -> failures (0: a missing report is INCOMPLETE)."""
    from nexclash import runchecks, visiblecheck
    if QUICK:
        return 0
    why, st = visiblecheck.gate(rec, runchecks.read(out, name))
    if why:
        lines.append('INCOMPLETE %s: %s. What to count: %s' % (rec['name'], why, VISIBLE_CELL))
        rec.setdefault('_incomplete', []).append(why)
    elif st:
        rec['_visible'] = st
    return 0


def _verify_report(rep, label, lines, rec=None):
    if not rep or 'FAILED' in rep or 'MISMATCH' in rep:
        lines.append('FAIL %s verification' % label)
        return 1
    n = rep.count('PASSED')
    boot = 'OK' if 'Boot      : simulated' in rep or 'boot OK' in rep else 'not simulated'
    if n == 0 and rec and rec['verify'].get('differential') is False:
        lines.append('OK   %s analysis + boot %s (no differential verification: %s)' % (label, boot, rec['verify']['note']))
        return 0
    if n == 0:
        lines.append('FAIL %s verification: nothing PASSED (record says it is verified differentially)' % label)
        return 1
    lines.append('OK   %s verification (%d PASSED, boot %s)' % (label, n, boot))
    return 0


def _replay_route(rec, d, lines, rz):
    """nexclash/finproof.py choice(): -> (recordings to replay or None for a skip, expectations or None, failures)."""
    from nexclash import finproof
    fp = rec.get('finish_proof')
    held = not any(r in rec.get('_notheld', []) for r in rz)
    how, why = finproof.choice(rec, bool(fp) and not rec.get('_fp_gone'), held, RECORDING)
    if how == 'proof':
        bad = finproof.unpack(fp, d)
        synth, bad = finproof.synthesize(fp['states'], d, d) if not bad else ([], bad)
        lines.extend('FAIL %s finish proof: %s' % (rec['name'], b) for b in bad)
        lines.append('NOTE %s replays its %s; the recordings are not used' % (rec['name'], why))
        return synth, fp['expect'], len(bad)
    if how == 'skip' and rec.get('_notheld'):
        rec['_vskip'] = rec['_notheld']
        lines.append('WARN %s replay skipped: %s (%s); the rebuild ran, nothing is stamped' % (
            rec['name'], why, ', '.join(rec['_notheld'])))
        return None, None, 0
    if fp:
        lines.append('NOTE %s replays its recordings: %s' % (rec['name'], why))
    paths = [os.path.join(d, r) for r in rz]
    if not QUICK and not RECORDING and all(os.path.exists(p) for p in paths):            # a full run: a very long recording by sample
        from nexclash import longrec
        paths, notes, stamp = longrec.choose(paths, [x['md5'] for x in (rec.get('outputs') or {}).values()], d)
        lines.extend('NOTE %s: %s' % (rec['name'], n) for n in notes)
        if stamp:
            rec['_replay'] = stamp
    return paths, None, 0


def extra_tails(rec, d, out, lines, used=None):
    """The recordings a stamp does not replay (verify.human_rzx, --human alone does): each build's start-up tail against the whole of them, a
    matter of seconds. A plain build has no verifier: its tail is what can be wrong in it (Magicland Dizzy's lay on code the player's
    recording runs at frame 509, and every check agreed). -> failures"""
    import glob
    from nexclash import nextboot
    bad = 0
    for r in rec['verify'].get('human_rzx', []):
        path = os.path.join(d, r)
        if not os.path.isfile(path):
            lines.append('NOTE %s: %s not held: no build\'s start-up tail was looked at in it' % (rec['name'], r))
            continue
        for nex in sorted(glob.glob(os.path.join(out, '*.nex'))):
            try:
                why = (used or nextboot.tail_used)(nex, path)
            except (ValueError, RuntimeError, KeyError) as e:
                lines.append('NOTE %s: %s not looked at in %s: %s' % (rec['name'], os.path.basename(nex), r, str(e)[:120]))
                continue
            if why:
                bad += 1
                lines.append('FAIL %s %s in %s: %s' % (rec['name'], os.path.basename(nex), r, why))
    return bad


def extra_tails_check():
    """extra_tails() on made-up files: a tail the extra recording uses fails, a free one and one not held do not. -> failures"""
    import tempfile
    bad = []
    with tempfile.TemporaryDirectory() as t:
        for n in ('a.nex', 'b.rzx'):
            open(os.path.join(t, n), 'wb').close()
        for held, why, want, word in (('b.rzx', 'the tail is used', 1, 'FAIL'), ('b.rzx', None, 0, ''), ('c.rzx', 'the tail is used', 0, 'not held')):
            lines = []
            got = extra_tails({'name': 'g', 'verify': {'human_rzx': [held]}}, t, t, lines, lambda nex, rzx, why=why: why)
            if got != want or word not in ' '.join(lines):
                bad.append('extra recordings, the tail: %s %s' % (got, lines))
    return bad


def reverify(rec, d, lines, human=False, replay=None):
    """The record's verify recipe: full analysis + differential verification (+ repro builds verified
    from the same recording). Also checks the build decisions it derives equal the stored ones. replay: these
    recordings instead (finproof make); else the finish proof, the recordings or a skip (_replay_route)."""
    v = rec['verify']
    z80 = os.path.join(d, rec['inputs']['snapshot']['name'])
    out = os.path.join(d, 'verify')
    cmd = [sys.executable, NEXCLASH, 'auto', '--no-nxc', z80] + v.get('args', []) + _tapes(rec, d)
    if QUICK:
        cmd += ['--quick', str(QUICK)]
    rz = list(v.get('rzx', [])) + (list(v.get('human_rzx', [])) if human else [])
    expect, bad0 = None, 0
    if replay is None and rz:
        replay, expect, bad0 = _replay_route(rec, d, lines, rz)
        if replay is None or bad0:
            return bad0 + _reverify_reworks(rec, _reworks_start(rec, d, z80), lines, _snapname(rec))
    rz_paths = replay if replay is not None else [os.path.join(d, r) for r in rz]
    for r in rz_paths:
        cmd += ['--rzx', r]
    env, alog = _audit_env(d, 'verify')
    name = _snapname(rec)
    jobs = _reworks_start(rec, d, z80)     # the reworks' runs: beside the base build's, not after it
    gone = [r for r in rz if r in rec.get('_gone', [])] if expect is None else []
    if gone:                                    # inputs the record marks "missing": no base verification, no stamp
        rec['_vskip'] = gone
        lines.append('SKIP %s verification: %s not in the reference folder (record: "missing"); its reworks run' % (
            rec['name'], ', '.join(gone)))
        return _reverify_reworks(rec, jobs, lines, name) + _audit_check(rec, alog, lines, 'verify')
    if rec['inputs'].get('tapes') and not _tapes(rec, d):         # the primary tape set missing (rebuild said so and
        lines.append('SKIP %s verification: tape set %s (a file the record marks missing); its reworks run' % (
            rec['name'], rec['inputs']['tapes'][0]['set']))         # marked the run incomplete): no base verification
        rec.setdefault('_incomplete', []).append('verification without the primary tape set')
        return _reverify_reworks(rec, jobs, lines, name) + _audit_check(rec, alog, lines, 'verify')
    if v.get('superseded'):                     # a build another one replaced: rebuilt (its MD5s), not replayed
        lines.append('SKIP %s verification: superseded by %s (record); its reworks run' % (rec['name'], v['superseded']))
        return _reverify_reworks(rec, jobs, lines, name) + _audit_check(rec, alog, lines, 'verify')
    bad = _run(cmd + ['-o', out], env, lines)
    k = len(lines)
    bad += _quick_soft(_check_outputs(rec, out, lines, stage_='verify'), lines, k)
    bad += _verify_report(_report(out, name), rec['name'], lines, rec)
    bad += _checks_status(out, name, rec['name'], lines, bool(rz), rec)
    bad += _visible_gate(rec, out, name, lines)
    if not human:
        bad += extra_tails(rec, d, out, lines)
    if expect is not None and not QUICK:        # the finish proof's run: as strong as when it was made
        from nexclash import finproof, runchecks
        fpb = finproof.compare(expect, runchecks.read(out, name), _report(out, name))
        lines.extend('FAIL %s finish proof: %s' % (rec['name'], b) for b in fpb)
        if not fpb:
            lines.append('OK   %s finish proof: %d expected check(s) and %d report counters held' % (
                rec['name'], len(expect['checks']), len(expect.get('report', {}))))
        rec['_replay'] = 'finish proof'
        bad += len(fpb)
    dec_p = os.path.join(out, name + '_decisions.json')
    stored = (rec.get('rebuild') or {}).get('decisions')
    if stored is not None:
        got = json.load(open(dec_p)) if os.path.exists(dec_p) else None
        ok = got == stored
        lines.append('%-4s %s build decisions = stored%s' % ('OK' if ok else 'FAIL', rec['name'], '' if ok else ' (got %s)' % got))
        bad += _quick_soft(not ok, lines, len(lines) - 1)
    auto = os.path.join(out, name + '_auto.rzx')
    if v.get('auto_rzx_md5') and os.path.exists(auto) and md5(auto) != v['auto_rzx_md5']:
        lines.append('NOTE %s auto recording %s differs from the recorded one %s (recorder or explorer changed)'
                     % (rec['name'], md5(auto), v['auto_rzx_md5']))
    for x in rec.get('repro', []):
        ro = os.path.join(d, 'verify_' + x['strategy'])
        rcmd = [sys.executable, NEXCLASH, 'auto', '--no-nxc', z80, '--no-record', '--strategy', x['strategy'], '-o', ro]
        if QUICK:
            rcmd += ['--quick', str(QUICK)]
        for r in ([auto] if os.path.exists(auto) else []) + rz_paths:
            rcmd += ['--rzx', r]
        bad += _run(rcmd, env, lines)
        k = len(lines)
        bad += _quick_soft(_check_outputs(rec, ro, lines, {'repro': x}, 'verify'), lines, k)
        bad += _verify_report(_report(ro, name), '%s --strategy %s' % (rec['name'], x['strategy']), lines)
        bad += _checks_status(ro, name, '%s --strategy %s' % (rec['name'], x['strategy']), lines, True, rec)
    return bad + _reverify_reworks(rec, jobs, lines, name) + _audit_check(rec, alog, lines, 'verify')


def _reworks_start(rec, d, z80):
    """Start every replayed rework's verify run now, each in its own process with its own output folder and input
    audit log, so they run beside the base build's verification and each other (a game's builds used to be verified
    one after another: Match Day's three took 131 minutes). -> {rework name: (out folder, its lines, audit log, future)}"""
    todo = [x for x in rec.get('rework', []) if not x.get('_missing') and not (x.get('verify') or {}).get('superseded')]
    jobs = {}
    if todo:
        ex = concurrent.futures.ThreadPoolExecutor(max_workers=len(todo))
        for x in todo:
            ro = os.path.join(d, 'verify_rework_' + x['name'])
            xenv, xlog = _audit_env(d, 'verify_rework_' + x['name'])
            xl = []
            cmd = _rework_cmd(z80, x, 'verify', d) + (['--quick', str(QUICK)] if QUICK else []) + ['-o', ro]
            jobs[x['name']] = (ro, xl, xlog, ex.submit(_run, cmd, dict(xenv, **x.get('env', {})), xl))
        ex.shutdown(wait=False)
    return jobs


def _reverify_reworks(rec, jobs, lines, name):
    """Each opt-in rework: auto with its args, environment and verify recipe (its own recordings), started by
    _reworks_start; here each is waited for and checked, in the record's order (the lines read as a serial run's)."""
    bad = 0
    for x in rec.get('rework', []):
        if x.get('_missing'):
            continue                            # said by rebuild()
        if (x.get('verify') or {}).get('superseded'):
            lines.append('SKIP %s rework %s verification: superseded by %s (record)' % (
                rec['name'], x['name'], x['verify']['superseded']))
            continue
        ro, xl, xlog, fut = jobs[x['name']]
        bad += fut.result()
        lines.extend(xl)
        k = len(lines)
        bad += _quick_soft(_check_outputs(rec, ro, lines, x['outputs'], 'verify rework %s:' % x['name']), lines, k)
        xn = os.path.splitext(x['snapshot'])[0] if x.get('snapshot') else name
        bad += _verify_report(_report(ro, xn), '%s rework %s' % (rec['name'], x['name']), lines)
        bad += _checks_status(ro, xn, '%s rework %s' % (rec['name'], x['name']), lines,
                              bool((x.get('verify') or {}).get('rzx')), rec)
        bad += _audit_check(rec, xlog, lines, 'verify rework %s' % x['name'])
    return bad


def recordings_check():
    """stage() on a made-up record whose recording is only in $NEXCLASH_RECORDINGS (files made here). -> failures"""
    import tempfile
    bad, old = [], os.environ.get('NEXCLASH_RECORDINGS')
    with tempfile.TemporaryDirectory() as t:
        src, loc, work = (os.path.join(t, x) for x in ('ref', 'loc', 'work'))
        for x in (os.path.join(src, 'p'), os.path.join(loc, 'p'), work):
            os.makedirs(x)
        open(os.path.join(src, 'p', 'p.z80'), 'wb').write(b'snap')
        open(os.path.join(loc, 'p', 'p.rzx'), 'wb').write(b'rec')
        rec = {'name': 'planted', 'inputs': {
            'snapshot': {'name': 'p.z80', 'path': 'p/p.z80', 'md5': md5_bytes(b'snap')},
            'recordings': [{'name': 'p.rzx', 'path': 'p/p.rzx', 'md5': md5_bytes(b'rec')}]}}
        try:
            for n, (env, want) in enumerate(((None, 'notheld'), (loc, 'staged'))):
                if env:
                    os.environ['NEXCLASH_RECORDINGS'] = env
                else:
                    os.environ.pop('NEXCLASH_RECORDINGS', None)
                d, why = stage(rec, src, os.path.join(work, str(n)))
                got = 'notheld' if rec.get('_notheld') == ['p.rzx'] else 'staged' if d and \
                    os.path.isfile(os.path.join(d, 'p.rzx')) and not rec.get('_notheld') else 'other'
                if why or got != want:
                    bad.append('NEXCLASH_RECORDINGS=%s: %s (%s), want %s' % (env and 'set', got, why, want))
            open(os.path.join(src, 'p', 'p.rzx'), 'wb').write(b'rec')
            open(os.path.join(loc, 'p', 'p.rzx'), 'wb').write(b'other')
            d, why = stage(rec, src, os.path.join(work, 'r'))
            if why or not d or open(os.path.join(d, 'p.rzx'), 'rb').read() != b'rec':
                bad.append('the reference folder not taken first (%s)' % why)
            os.remove(os.path.join(src, 'p', 'p.rzx'))
            d, why = stage(rec, src, os.path.join(work, 'w'))
            if not why or 'md5' not in why:
                bad.append('a recording with another MD5 in $NEXCLASH_RECORDINGS was taken (%s)' % why)
        finally:
            os.environ.pop('NEXCLASH_RECORDINGS', None)
            if old is not None:
                os.environ['NEXCLASH_RECORDINGS'] = old
    return bad


def md5_bytes(b):
    return hashlib.md5(b).hexdigest()


def blocked_split(items):
    """plan items -> (items to run, WARN lines). A record carrying `blocked` (its reference files are missing; records.py)
    is never run by --affected / --full / a release run (plan gives it the action 'blocked'); `--game NAME` runs it with
    the inputs there are (its action is the requested one). Either way its WARN line is printed, every time."""
    return [x for x in items if x[1] != 'blocked'], [R.blocked_line(r) for r, _, _ in items if r.get('blocked')]


def skip_kind(rec, why):
    """A finished run_one: None (ran in full), 'blocked' (a blocked record not run or run in part: a WARN, not a skip
    or a failure, exit 0) or 'skipped' (exit 2)."""
    return None if not why else 'blocked' if rec.get('blocked') else 'skipped'


def blocked_check():
    """selftest's side of the blocked flag on a made-up record (no game data): --affected / release leave it out with a
    WARN naming the reason and the missing files, --game runs it with the WARN, a blocked game not run is no skip.
    -> failures"""
    import copy
    bad = []
    r = copy.deepcopy(next(x for x in R.all_records() if x.get('rebuild') and not x.get('blocked')))
    b = copy.deepcopy(r)
    b['name'], b['blocked'] = 'planted_blocked', {'reason': 'reference files not available', 'since': '2026-12-19',
                                                   'missing': ['planted/planted.z80']}
    items, _ = R.plan([r, b])
    run, warn = blocked_split(items)
    if [x[0]['name'] for x in run] != [r['name']] or len(warn) != 1 or 'planted_blocked' not in warn[0] \
            or 'reference files not available' not in warn[0] or 'planted/planted.z80' not in warn[0]:
        bad.append('blocked: --affected ran %s, warned %s' % ([x[0]['name'] for x in run], warn))
    run, warn = blocked_split([(b, 'rebuild', 'requested')])
    if len(run) != 1 or len(warn) != 1:
        bad.append('blocked: --game NAME did not run it with a WARN (%s, %s)' % (run, warn))
    if (skip_kind(b, 'missing x'), skip_kind(r, 'missing x'), skip_kind(b, None)) != ('blocked', 'skipped', None):
        bad.append('blocked: a blocked game not run counts as %s' % skip_kind(b, 'missing x'))
    return bad


def run_one(rec, action, src, work, human):
    """-> (record, action, failures, lines, skipped-why). A reference file the game's own checks look up (not one
    the record stages) that is missing skips this game with the reason; any other error fails this game. Neither
    stops the run."""
    lines = []
    try:
        return _run_one(rec, action, src, work, human, lines)
    except FileNotFoundError as e:
        return rec, action, 0, lines, 'a reference file is missing: %s (reference folder: %s)' % (e, src)
    except Exception as e:                      # noqa: BLE001 - one game's fault, reported as its FAIL
        import traceback
        tb = traceback.extract_tb(e.__traceback__)[-1]
        lines.append('FAIL %s: %s: %s (%s line %d)' % (rec['name'], type(e).__name__, e, os.path.basename(tb.filename),
                                                     tb.lineno))
        return rec, action, 1, lines, None


def saves_owed(rec, d, lines):
    """The game's saves go to the SD card, or its notes say why not (nexclash/sdengine.py owed()). -> failures"""
    from nexclash import findings, sdengine
    snap, engine = os.path.join(d, rec['inputs']['snapshot']['name']), rec.get('engine')
    if not engine or not os.path.isfile(snap):
        return 0
    text = lambda *p: open(os.path.join(HERE, *p), encoding='utf-8', errors='replace').read() if os.path.isfile(os.path.join(HERE, *p)) else ''  # noqa: E731
    source = ''.join(text('nexclash', m + '.py') for m in sorted({engine, *(rec.get('own_modules') or [])}))
    late = findings.new_versions(rec['name'], rec, findings.read(os.path.join(HERE, findings.OPEN), {'versions': {}})['versions'])        # the list of old engines helps no new version
    fault, line = sdengine.owed(engine, snap, source, text('games', rec.get('doc') or '-'), [] if late else json.loads(text('docs', 'audit_open.json'))['sd'])
    if fault or line:
        lines.append('%s %s: %s' % ('FAIL' if fault else 'OPEN', rec['name'], fault or line))
    return 1 if fault else 0


def _run_one(rec, action, src, work, human, lines):
    d, why = stage(rec, src, work, verify=action == 'reverify')
    if d is None:
        return rec, action, 0, lines, why
    bad = rebuild(rec, d, lines) + saves_owed(rec, d, lines)
    if any(x.startswith('FAIL') and ' rebuild' in x and '(got ' in x for x in lines):
        # records.py rule 2a: other bytes than the verified ones - the verified stamp does not cover this build
        lines.append('DUE  %s: the rebuilt outputs differ from the verified MD5s, so the verified stamp does not cover '
                     'this build. Unintended -> undo the change. Intended -> put the new MD5s in the record\'s outputs '
                     'and re-verify: `python selftest.py --game %s --verify --stamp`' % (rec['name'], rec['name']))
    if action == 'reverify' and rec.get('verify'):
        for item in rec['verify'].get('files', []):
            why = _stage_one(item, src, d)
            if why:
                return rec, action, bad, lines, why
        bad += reverify(rec, d, lines, human)
    else:
        action = 'rebuild'                      # no verify recipe: only a rebuild was proven
    miss = ['rework %s: %s' % (x['name'], x['_missing']) for x in rec.get('rework', []) if x.get('_missing')]
    if rec.get('_vskip'):
        miss.insert(0, 'verification skipped: %s missing (record)' % ', '.join(rec['_vskip']))
    if rec.get('_incomplete'):
        return rec, action, bad, lines, 'verification incomplete: ' + '; '.join(rec['_incomplete'])
    return rec, action, bad, lines, ('partial: ' + '; '.join(miss)) if miss else None


def smoke_rzx_census(ez, er, ok):
    import rzx_census                           # probe (tools/probes/README.md): C-simulator PC census
    ok('probe rzx_census: callers and frame buckets on a made-up recording', not rzx_census.selfcheck(), rzx_census.selfcheck())
    r = rzx_census.census(er, [40092, 43909], stop=300, sample_frames=[0, 1, 2],
                          memory=[(40092, 4)])
    ok('probe rzx_census (300 frames): ISR 40092 x299 from frame 0, 43909 x141017 (= scan --writers)',
       r['frames'] == 300 and not r['desync'] and r['pcs'][40092]['count'] == 299 and
       r['pcs'][40092]['first'] == 0 and r['pcs'][43909]['count'] == 141017, r)
    ok('probe rzx_census captures first hit per PC/frame before execution, exact code bytes',
       [(s['pc'], s['frame']) for s in r['samples']] ==
       [(pc, f) for f in range(3) for pc in (40092, 43909)] and
       all(s['registers'][24] == s['pc'] and s['memory'] == {'40092': [195, 194, 156, 0]}
           for s in r['samples']), r['samples'])
    bounded = rzx_census.census(er, [40092, 43909], stop=3, sample_frames=[0, 1, 2, 999],
                               sample_limit=2)
    ok('probe rzx_census: two-hit bound per PC/frame, absent frame has no sample',
       [(s['pc'], s['frame']) for s in bounded['samples']] ==
       [(pc, f) for f in range(3) for pc in (40092, 43909, 43909)], bounded['samples'])


# Every tools/probes/<name>.py -> its smoke test on Chuckie Egg (ez, er, ok), run by tools_check;
# learncheck fails a probe that is missing here or names no function (GPT6 review, 2026-10-27).
def smoke_attr_census(ez, er, ok):
    import attr_census                          # probe (tools/probes/README.md): attribute sets per sample
    sets, n = attr_census.census(er, stop=3000)
    k, v = sets.most_common(1)[0]
    ok('probe attr_census (3000 frames, every 50): 60 samples, 35 sets, commonest x6 starting 00 x106',
       (n, len(sets), v, k[0]) == (60, 35, 6, (0, 106)), (n, len(sets), v, k[0]))


def smoke_routine_skip(ez, er, ok):
    import routine_skip                         # probe (tools/probes/README.md): removal experiment
    r = routine_skip.skip(er, 39244, stop=760)  # CALL 38200, attribute refresh: display only
    ok('probe routine_skip: skipping CALL 38200 at 39244 (760 frames) leaves 133/133 updates identical',
       (r['updates'], r['identical'], r['runaway_or_in'], r['pages']) == (133, 133, 0, {}), r)
    n = routine_skip.skip(er, 39238, stop=760)  # CALL 37150, the hens: gameplay (negative control)
    ok('probe routine_skip: skipping the hens (CALL 37150 at 39238) differs in page 0x73 on 44/44 updates',
       (n['updates'], n['identical']) == (44, 0) and '0x73' in n['pages'], n)


def smoke_pacing_census(ez, er, ok):
    import pacing_census                        # probe (tools/probes/README.md): pacing census
    r = pacing_census.census(er, 39241, stop=1000)
    ok('probe pacing_census (1000 frames from loop 39241): 424 updates, frames per update 0/1/2 = 85/329/10 (frame ends), '
       'interrupts accepted 85/330/9, no idle, ISR OUT 0x9CA6 x751',
       r['updates'] == 424 and r['frames_per_update'] == {0: 85, 1: 329, 2: 10} and r['interrupts_per_update'] == {0: 85, 1: 330, 2: 9}
       and r['idle_T']['max'] == 0
       and r['outs'].get('0x9CA6', {}).get('count') == 751, r)
    g = pacing_census.census(er, 0x0001, stop=1000, give_up=200)
    ok('probe pacing_census on an address that never runs stops at --give-up (200 frames), not at the end', g.get('gave_up') == 200, g)


def smoke_cell_writers(ez, er, ok):
    import cell_writers                         # probe (tools/probes/README.md): who writes each screen cell
    attr, pix, frames = cell_writers.census(er, stop=300)
    multi = sum(1 for c in attr if len({v for v, pc in attr[c]}) > 1)
    top = max(((pc, n) for p in pix.values() for pc, n in p.items()), key=lambda x: x[1])
    tot = {}
    for p in pix.values():
        for pc, n in p.items():
            tot[pc] = tot.get(pc, 0) + n
    ok('probe cell_writers (300 frames): 768 cells, 20 with 2+ attribute values, pixel writer 43909 x141017, '
       'no clash cells', (len(attr), multi, tot.get(43909), len(cell_writers.clash_cells(attr, pix))) == (768, 20, 141017, 0),
       (len(attr), multi, tot.get(43909), top))


def smoke_sprite_leftovers(ez, er, ok):
    import sprite_leftovers                     # probe: sprites a build leaves visible (no game data: synthetic logs)
    four = [w for i in range(4) for w in (('nr', 0x34, i), ('nr', 0x38, 0))]
    vis, written = sprite_leftovers.replay(four)
    ok('probe sprite_leftovers: hiding 4 by NEXTREG leaves 4-127', vis == list(range(4, 128)) and written == set(range(4)),
       (vis[:3], sorted(written)))
    ports = [('port', 0x303B, 0)] + [('port', 0x0457, 0)] * 512
    vis, written = sprite_leftovers.replay(ports)
    ok('probe sprite_leftovers: 128 x 4 attribute bytes on port 0x57 hide all', vis == [] and len(written) == 128, vis[:3])
    split = [('nr', 0x34, 0), ('port', 0x303B, 127), ('nr', 0x38, 0)] + [w for i in range(1, 127) for w in (('nr', 0x34, i), ('nr', 0x38, 0))]
    vis, written = sprite_leftovers.replay(split)
    ok('probe sprite_leftovers: port 0x303B and NEXTREG $34 select separately ($09 bit 4 clear)', vis == [127], vis)


PROBE_SMOKE = {'rzx_census.py': smoke_rzx_census, 'attr_census.py': smoke_attr_census,
               'routine_skip.py': smoke_routine_skip, 'pacing_census.py': smoke_pacing_census,
               'sprite_leftovers.py': smoke_sprite_leftovers,
               'cell_writers.py': smoke_cell_writers}


def verification_selfcheck():
    """Fault injection at the stamp and packaging boundary, no game data: nexclash.py's ROM path check (its nextboot
    call replaced) and _finish write the check status; selftest's verification reads it and nxcout's PRF1 says it.
    A checker exception, an early partial replay, no coverage, a ROM select not modelled, recordings given but no check
    run -> INCOMPLETE (no stamp; PRF1 checks=INCOMPLETE, except the last, which only selftest knows); a fault -> FAIL; the record pin (waived) and a last-frame
    truncation -> complete. -> failures"""
    from unittest import mock
    from nexclash import buildcore as cli, nextboot, nxcout
    bad = []
    rep0 = ['Verify    : synthetic.rzx 100 frames -> IDENTICAL', 'Result    : PASSED']

    def cov(how, frames=100, unmodelled=()):
        return {'synthetic.rzx': dict(frames=frames, of=100, how=how, desync=None, rom1='48K machine', segments=False,
                                      unmodelled=list(unmodelled))}

    def res(nex, kind='alt', faults=None, c=None):
        return {nex: (kind, ['synthetic'], faults or {}, cov('as recorded') if c is None else c)}
    cases = [('checker exception', RuntimeError('injected'), False, 'incomplete'),
             ('early partial replay', lambda n: res(n, c=cov('partial', 40)), False, 'incomplete'),
             ('no coverage', lambda n: res(n, c={}), False, 'incomplete'),
             ('ROM select not modelled', lambda n: res(n, c=cov('as recorded', unmodelled=[2])), False, 'incomplete'),
             ('a fault', lambda n: res(n, faults={'synthetic.rzx': [(1, 0x38, 'run')]}), False, 'fail'),
             ('boot failed', lambda n: res(n, kind='boot'), False, 'fail'),
             ('last-frame truncation (accepted)', lambda n: res(n, c=cov('last frame', 99)), False, 'complete'),
             ('record pin (waived)', None, True, 'complete'),
             ('pin-hides a difference: said, the status stays', lambda n: {n: ('alt', ['MISMATCH: reads 9 ROM bytes'], {'synthetic.rzx': [(1, 0x38, 'data')]},
                                                                               cov('as recorded'))}, True, 'complete'),
             ('recordings given, no check run', None, False, 'incomplete')]
    with tempfile.TemporaryDirectory() as d:
        for label, inj, frozen, want in cases:
            out = os.path.join(d, label.split()[0])
            os.makedirs(out, exist_ok=True)
            nex = os.path.join(out, 'synthetic_sprites.nex')
            open(nex, 'wb').write(b'')
            cli._CHECKS.clear()
            cli._AUTO.clear()
            cli._AUTO.update(rzx=[] if inj is None else ['synthetic.rzx'], quick=None, z80=None)
            if frozen:
                cli.runchecks.add(cli._CHECKS, 'rom_paths', 'waived', 'record x pin: synthetic', required=False)
            side = inj if isinstance(inj, Exception) else None
            ret = inj(nex) if callable(inj) else None
            rep = list(rep0)
            with mock.patch.object(nextboot, 'rom_paths', side_effect=side, return_value=ret), \
                    mock.patch.object(cli, 'print', create=True), mock.patch('builtins.print'):
                cli._finish(out, 'synthetic', rep)
            if ('PIN HIDES 1 ' in '\n'.join(rep)) != label.startswith('pin-hides') or frozen and 'MISMATCH' in '\n'.join(rep):
                bad.append('%s: what a pin waives is not said: %s' % (label, rep[-9:]))
            lines, rec = [], {'name': 'synthetic'}
            f = _checks_status(out, 'synthetic', 'synthetic', lines, True, rec)
            got = 'fail' if f else 'incomplete' if rec.get('_incomplete') else 'complete'
            # PRF1: what the run itself knows (its structured status, with and without the Verify line); a run given
            # no recordings cannot know some were expected (free-run engines verify without any): only selftest's
            # boundary, which gave them, catches that case
            ck = cli.runchecks.read(out, 'synthetic')
            for text in ('\n'.join(rep), '\n'.join(l for l in rep if not l.startswith('Verify'))):
                prf = nxcout.proof(text, 'no-such-md5', 'no-such-md5', checks=ck)
                prf_ok = nxcout.qualified(prf) == (want != 'complete' and inj is not None or frozen and want != 'complete')
                if got != want or not prf_ok:
                    bad.append('%s: %s (want %s), PRF1 %s' % (label, got, want, prf.get(nxcout.QUALIFY, 'complete')))
        out = os.path.join(d, 'shared_folder')              # another game's build left in the -o folder is not judged
        os.makedirs(out)
        for f in ('mine_sprites.nex', 'left_behind.nex'):
            open(os.path.join(out, f), 'wb').write(b'')
        os.utime(os.path.join(out, 'left_behind.nex'), (1, 1))
        cli._CHECKS.clear()
        cli._AUTO.clear()
        cli._AUTO.update(rzx=['synthetic.rzx'], quick=None, z80=None, started=os.path.getmtime(os.path.join(out, 'mine_sprites.nex')) - 2)
        with mock.patch.object(nextboot, 'rom_paths', side_effect=OSError('stop here')) as seen, \
                mock.patch.object(cli, 'print', create=True), mock.patch('builtins.print'):
            cli._finish(out, 'mine', list(rep0))
        judged = [os.path.basename(x) for x in seen.call_args[0][0]] if seen.call_args else None
        if judged != ['mine_sprites.nex']:
            bad.append('the ROM path check judges another game\'s build in the folder: %s' % judged)
    return bad


def coverage_stamp_check():
    """'not measured' reaches the stamp boundary as no stamp; 'not applicable' does not block it (no game data). -> failures"""
    from nexclash import nxcout, runchecks
    bad = runchecks.selfcheck()
    with tempfile.TemporaryDirectory() as d:
        for status, want in (('not measured', True), ('incomplete', True), ('not applicable', False), ('pass', False)):
            c = []
            runchecks.add(c, 'timing rows', status, 'synthetic')
            runchecks.write(d, 'g', c)
            lines, rec = [], {'name': 'g'}
            if _checks_status(d, 'g', 'g', lines, False, rec) or bool(rec.get('_incomplete')) != want:
                bad.append('%s at the stamp boundary: %s' % (status, lines))
            prf = nxcout.proof('Result    : PASSED', 'no-such-md5', 'no-such-md5', checks=runchecks.read(d, 'g'))
            if want and not nxcout.qualified(prf):
                bad.append('%s: PRF1 not qualified' % status)
    return bad


def visible_gate_check():
    """The visible-colour-cells gate at the stamp boundary (no game data): missing report, zero cells, figure cells,
    an original with none and no reason -> no verified stamp; a valid report -> stamp; below the cut-off, unaffected.
    -> failures"""
    from nexclash import hiddendots, lookcheck, roomshown, runchecks, setupcheck, shownrun, spritecheck, tilelayer, visiblecheck, windows, zx0pack
    bad = visiblecheck.selfcheck() + spritecheck.selfcheck() + setupcheck.selfcheck() + tilelayer.selfcheck() + lookcheck.selfcheck()
    bad += windows.selfcheck() + zx0pack.selfcheck() + extra_tails_check()
    bad += shownrun.selfcheck() + roomshown.selfcheck() + hiddendots.selfcheck()
    with tempfile.TemporaryDirectory() as d:
        for label, args, want in (('missing', None, True), ('zero cells', ('m', 0, 0, 4), True),
                                  ('figure cells', ('m', 768, 2, 4), True), ('original 0, no reason', ('m', 768, 0, 0), True),
                                  ('valid', ('m', 768, 0, 4), False)):
            for order, gated in ((visiblecheck.CUTOFF, want), (visiblecheck.CUTOFF - 1, False)):
                c = []
                if args:
                    visiblecheck.report(c, *args)
                runchecks.write(d, 'g', c)
                lines, rec = [], {'name': 'g', 'order': order}
                _visible_gate(rec, d, 'g', lines)
                if bool(rec.get('_incomplete')) != gated:
                    bad.append('%s, order %d: stamp %s' % (label, order, 'allowed' if gated else 'blocked'))
                if gated and 'For a sprite game' not in ' '.join(lines):
                    bad.append('%s: the refusal does not say what a visible colour cell is for a sprite game' % label)
                if order >= visiblecheck.CUTOFF and want == bool(rec.get('_visible')):
                    bad.append('%s: stored counts %s' % (label, rec.get('_visible')))
    return bad


def tape_stage_check():
    """stage() and _tapes() on a synthetic record with two tape sets sharing a file (no game bytes) -> failures."""
    bad = []
    with tempfile.TemporaryDirectory() as t:
        src, work = os.path.join(t, 'ref'), os.path.join(t, 'work')
        os.makedirs(os.path.join(src, 'g'))
        files = {'a.tap': b'\x02\x00\x00\x01', 'a.tzx': b'ZXTape!\x1a\x01\x14', 'b.tzx': b'ZXTape!\x1a\x01\x14\x20\x00\x00'}
        for n, b in files.items():
            open(os.path.join(src, 'g', n), 'wb').write(b)
        open(os.path.join(src, 'g', 's.z80'), 'wb').write(b'z80')
        f = {n: {'name': 'g_' + n, 'md5': hashlib.md5(b).hexdigest(), 'path': 'g/' + n} for n, b in files.items()}

        def rec():
            return {'name': 'g', 'inputs': {'snapshot': {'name': 's.z80', 'md5': hashlib.md5(b'z80').hexdigest(),
                                                         'path': 'g/s.z80'}, 'recordings': [],
                                            'tapes': [{'set': 'tap', 'files': [dict(f['a.tap']), dict(f['b.tzx'])]},
                                                      {'set': 'tzx', 'files': [dict(f['a.tzx']), dict(f['b.tzx'])]}]}}
        r = rec()
        d, why = stage(r, src, work)
        if d is None or sorted(os.listdir(d)) != ['g_a.tap', 'g_a.tzx', 'g_b.tzx', 's.z80']:
            bad.append('staging: %s %s' % (why, d and sorted(os.listdir(d))))
        elif _tapes(r, d) != ['--tape', os.path.join(d, 'g_a.tap'), '--tape', os.path.join(d, 'g_b.tzx')] or \
                _tapes(r, d, 1)[1::2] != [os.path.join(d, 'g_a.tzx'), os.path.join(d, 'g_b.tzx')] or _tapes(r, d, 2):
            bad.append('--tape arguments')
        r = rec()
        r['inputs']['tapes'][1]['files'][0]['md5'] = '0' * 32
        if stage(r, src, os.path.join(t, 'w2'))[0] is not None:
            bad.append('a wrong tape MD5 staged')
        os.remove(os.path.join(src, 'g', 'a.tzx'))
        if stage(rec(), src, os.path.join(t, 'w3'))[0] is not None:
            bad.append('a missing tape staged')
        r = rec()
        r['inputs']['tapes'][1]['files'][0]['missing'] = 'not in the references'
        d, why = stage(r, src, os.path.join(t, 'w4'))
        if d is None or _tapes(r, d, 1) or not _tapes(r, d):
            bad.append('a "missing" tape: %s' % why)
        # the primary set missing: neither the base rebuild nor the base verification runs (no snapshot-only build
        # passed off as the recipe), the reworks (their own inputs) still do, and the run is incomplete
        open(os.path.join(src, 'g', 'a.tzx'), 'wb').write(files['a.tzx'])     # removed above
        os.remove(os.path.join(src, 'g', 'a.tap'))
        r = rec()
        r['inputs']['tapes'][0]['files'][0]['missing'] = 'not in the references'
        r.update(rebuild={'args': []}, verify={'rzx': []}, outputs={}, rework=[{'name': 'x', 'args': [], 'outputs': {}}])
        d, why = stage(r, src, os.path.join(t, 'w5'))
        calls, g = [], globals()
        real, g['_run'] = g['_run'], lambda cmd, env=None, lines=None: calls.append(cmd[-1]) or 0
        try:
            if d is None:
                bad.append('primary set missing: not staged (%s)' % why)
            else:
                rebuild(r, d, [])
                reverify(r, d, [])
                runs = sorted(os.path.basename(c) for c in calls)
                if runs != ['rebuild_rework_x', 'verify_rework_x'] or not r.get('_incomplete'):
                    bad.append('primary set missing: ran %s, incomplete %s' % (runs, r.get('_incomplete')))
        finally:
            g['_run'] = real
        # superseded builds (verify "superseded"): never replayed, and not counted as a skipped verification (the
        # run may be stamped); the build that replaced them is replayed
        r = rec()
        r['inputs'].pop('tapes')
        r.update(rebuild={'args': []}, verify={'rzx': [], 'superseded': 'rework y'}, outputs={},
                 rework=[{'name': 'x', 'args': [], 'outputs': {}, 'verify': {'superseded': 'rework y'}},
                         {'name': 'y', 'args': [], 'outputs': {}}])
        d, why = stage(r, src, os.path.join(t, 'w6'))
        calls = []
        real, g['_run'] = g['_run'], lambda cmd, env=None, lines=None: calls.append(cmd[-1]) or 0
        try:
            if d is None:
                bad.append('superseded: not staged (%s)' % why)
            else:
                lines = []
                reverify(r, d, lines)
                runs = sorted(os.path.basename(c) for c in calls)
                if runs != ['verify_rework_y'] or r.get('_vskip') or                         sum(x.startswith('SKIP') and 'superseded by rework y' in x for x in lines) != 2:
                    bad.append('superseded: ran %s, lines %s' % (runs, lines))
        finally:
            g['_run'] = real
    return bad


def _dispatch_run(find, snapshot, args, have, engine_mods):
    """Runs `find(snapshot, args)` (engines.find) and traces it: -> (accepted module name or None, problems).
    Problems: a nexclash module that runs (function or module-level code) or is imported while the detectors run and
    is not in `have` (the stems of the record's dependencies), and any engine module (`engine_mods`: the table's
    modules) imported while the detectors run. The one import engines.find makes after a detector accepted (it is
    called from engines.py) is the engine's own module: it is not traced, and must itself be in `have`."""
    import builtins
    import importlib
    pkg = R.PKG.replace(os.sep, '/') + '/'
    seen, imported, state = set(), set(), {'on': True, 'accepted': None}
    real_import, real_import_module = builtins.__import__, importlib.import_module

    def note(name):
        if state['on'] and name.startswith('nexclash.'):
            imported.add(name.split('.')[1])

    def hook(name, globals=None, locals=None, fromlist=(), level=0):
        full = name
        if level and globals:
            base = (globals.get('__package__') or globals.get('__name__', '')).split('.')
            base = '.'.join(base[:len(base) - level + 1])
            full = base + ('.' + name if name else '')
        note(full)
        for f in fromlist or ():
            note(full + '.' + f)
        return real_import(name, globals, locals, fromlist, level)

    def hook_module(name, package=None):
        caller = sys._getframe(1).f_code.co_filename.replace(os.sep, '/')
        if caller.endswith('nexclash/engines.py'):         # engines.find importing the accepted engine's module
            state['on'] = False
            state['accepted'] = name.split('.')[-1]
        else:
            note(name)
        return real_import_module(name, package)

    def prof(frame, event, arg):
        if state['on'] and event == 'call':
            f = frame.f_code.co_filename.replace(os.sep, '/')
            if f.startswith(pkg):
                seen.add(os.path.basename(f)[:-3])
    builtins.__import__, importlib.import_module = hook, hook_module
    sys.setprofile(prof)
    try:
        mod = find(snapshot, args)
    finally:
        sys.setprofile(None)
        builtins.__import__, importlib.import_module = real_import, real_import_module
    bad = []
    run = (seen | imported)
    miss = sorted(m for m in run if m not in have)
    if miss:
        bad.append('engines.find runs %s, not in the record dependencies (records.DISPATCH_MODULES, detectors.py imports)' % ', '.join(miss))
    eng = sorted((run | seen) & engine_mods)
    if eng:
        bad.append('engines.find runs or imports engine module(s) %s before an engine accepted (detectors.py holds the detectors)' % ', '.join(eng))
    if state['accepted'] and state['accepted'] not in have:
        bad.append('the accepted engine module %s is not in the record dependencies' % state['accepted'])
    return state['accepted'], bad


def dispatch_trace_check(src):
    """Engine dispatch (engines.find) runs every engine's detector ahead of the game's own (nexclash/detectors.py): the
    code they run decides which engine builds a game, so it is a dependency of that game. Traces engines.find for every
    record whose snapshot is in the reference folder and fails on ANY nexclash module it runs or imports that is not in
    deps() (no exception: detectors.py and what it imports are in every record's dependencies, records.DISPATCH_MODULES),
    on an engine module imported before one accepted, and on a detector copy that differs from its source.
    -> (failures, number of games traced)"""
    import argparse
    from skoolkit.snapshot import Snapshot
    from nexclash import engines, buildcore
    ap = argparse.ArgumentParser()
    buildcore.add_parser(ap.add_subparsers(dest='cmd'), 'auto')
    engine_mods = {e[0] for e in engines.ENGINES}
    bad, n = [], 0
    for r in R.all_records():
        it = r['inputs']['snapshot']
        z80 = os.path.join(src, it.get('path', ''))
        if not it.get('path') or not os.path.isfile(z80) or (it.get('md5') and md5(z80) != it['md5']):
            continue
        n += 1
        rb = r.get('rebuild') or {}                 # a record may carry "rebuild": null
        extra = rb.get('args', []) if rb.get('cmd') != 'convert' else []
        a = ap.parse_known_args(['auto', z80, '--no-record'] + extra)[0]
        have = {f[len('nexclash/'):-3] for f in R.deps(r) if f.startswith('nexclash/') and f.endswith('.py')}
        _, b = _dispatch_run(engines.find, Snapshot.get(z80), a, have, engine_mods)
        bad += ['%s: %s' % (r['name'], x) for x in b]
    return bad + dispatch_planted_check(), n


def accepted_via(rec, src):
    """-> (the table module engines.find returns for the record's snapshot, how) or None. '' = none: the generic path.
    how = 'row' (a detector row took it), 'footprint' (no row did, footprint.py named the engine), 'registered' (the
    same, the engine has no row: its table says "register": true), 'none'. Run with the
    record's own auto arguments and each rework's; they must agree, else ('', 'none') (records.dispatch_digest).
    None = cannot tell here (the snapshot is not in the reference folder, or a build that is not `auto`): the stamp then
    carries no dispatch digest and is judged by the file hashes."""
    import argparse
    from skoolkit.snapshot import Snapshot
    from nexclash import engines, buildcore, footprint
    it = rec['inputs']['snapshot']
    z80 = os.path.join(src, it.get('path', ''))
    rb = rec.get('rebuild') or {}
    if rb.get('cmd') or not it.get('path') or not os.path.isfile(z80) or (it.get('md5') and md5(z80) != it['md5']):
        return None
    ap = argparse.ArgumentParser()
    buildcore.add_parser(ap.add_subparsers(dest='cmd'), 'auto')
    snap, got = Snapshot.get(z80), set()
    real, asked = footprint.accepted, []

    def spy(snapshot, rows):
        asked.append(real(snapshot, rows))
        return asked[-1]
    footprint.accepted = spy
    try:
        for args in [rb.get('args', [])] + [(x.get('rebuild') or {}).get('args', x.get('args', [])) for x in rec.get('rework', [])]:
            del asked[:]
            m = engines.find(snap, ap.parse_known_args(['auto', z80, '--no-record'] + list(args))[0])
            how = 'none' if not m else 'row' if not (asked and asked[-1]) else \
                'registered' if asked[-1] in footprint.registered(engines.ENGINES) else 'footprint'
            got.add((m.__name__.split('.')[-1] if m else '', how))
    finally:
        footprint.accepted = real
    return got.pop() if len(got) == 1 else ('', 'none')


def stamp_dispatch(rec, now, src):
    """-> (now with the dispatch digest, the stamp's extra fields) for a stamp written with the reference folder."""
    got = accepted_via(rec, src)
    if got is None:
        return {k: v for k, v in now.items() if k != 'dispatch'}, None
    return dict(now, dispatch=R.dispatch_digest(rec, got[0], via=got[1])), {'accepted': got[0], 'via': got[1]}


def adopt_dispatch(src):
    """One-off, and after it for any stamp made before 2026-12-10 (the digest) or 2026-12-14 (`via`): give a CURRENT
    checked stamp (its record `skip` in the plan, nothing else due) its dispatch digest and `via` without a rebuild.
    Sound only because the stamp is current: its hashes of engines.py and detectors.py are the tree's, so what the
    rebuild proved, it proved with exactly the dispatch read now. Rewrites the dispatch entry, `accepted`, `via` and
    nothing else; a record due for any reason, or whose snapshot is taken by another engine than its stamp says, is
    left as it is. A row-accepted primary needs no `via` (its digest does not change): not rewritten.
    -> number adopted"""
    n = 0
    for r, act, _ in R.plan()[0]:
        c = r.get('checked') or {}
        if act != 'skip' or R.changed(c.get('deps'), R.state(r), build=True):
            continue
        got = accepted_via(r, src)
        if got is None or ('accepted' in c and c['accepted'] != got[0]):
            continue
        digest = R.dispatch_digest(r, got[0], via=got[1])
        if 'accepted' in c and c['deps'].get('dispatch') == digest and (c.get('via') == got[1] or (
                'via' not in c and got[1] == 'row' and not r.get('edition'))):
            continue
        rec = R.load(r['name'])
        rec['checked']['deps']['dispatch'] = digest
        rec['checked'].update({'accepted': got[0], 'via': got[1]})
        R.save(rec)
        n += 1
    return n


# --dispatch-check: engines.find over every reference snapshot the records name. The digest of a footprint / generic-path
# record (records.dispatch_digest) leaves the other rows and tables out; this check is what covers them.
# A snapshot accepted by more than one detector row is a fault unless the pair is listed here, with the reason.
# Pairs are (earlier row, later row) in table order; the earlier one wins in engines.find.
DISPATCH_OVERLAPS = {
    ('cauldron_v11', 'cauldron'): 'opt-in row (a condition on the auto arguments): the rework of the base game',
    ('jetpac_v11', 'jetpac'): 'opt-in row: the rework of the base game',
    ('matchday_v2', 'matchday'): 'opt-in row: the rework of the base game',
    ('incredible_shrinking_fireman_add_opus', 'finders_keepers'):
        'real overlap: table order decides (the Fireman row is first)',
    ('kosmos', 'heartbroken'): 'real overlap: table order decides (Kosmos is first)',
}


def dispatch_overlap_problems(accepting, allowed=None):
    """accepting {snapshot: [detector rows that accept it, in table order]} -> problems: every pair of rows accepting
    one snapshot must be in `allowed` (default DISPATCH_OVERLAPS), and every allowed pair must still occur (a stale
    entry hides nothing today but would excuse a new overlap later)."""
    allowed = DISPATCH_OVERLAPS if allowed is None else allowed
    bad, used = [], set()
    for snap, rows in sorted(accepting.items()):
        for i, a in enumerate(rows):
            for b in rows[i + 1:]:
                if (a, b) in allowed:
                    used.add((a, b))
                else:
                    bad.append('%s is accepted by two detector rows, %s and %s (%s decides): not in the allow-list '
                               '(selftest.DISPATCH_OVERLAPS)' % (snap, a, b, a))
    bad += ['allow-list entry %s -> %s matches no snapshot any more: remove it' % k for k in sorted(set(allowed) - used)]
    return bad


def dispatch_stamp_problems(found, stamped):
    """found / stamped {record: (engine, via)} -> problems: the engine or `via` engines.find gives now is not the stamp's.
    A stamp with no `via` (None) is judged on the engine alone, and listed by the caller."""
    bad = []
    for n in sorted(found):
        want, got = stamped.get(n), found[n]
        if want is None:
            continue
        if got[0] != want[0] or (want[1] is not None and got[1] != want[1]):
            bad.append('%s: engine dispatch now takes its snapshot by %s via %s, the stamp says %s via %s' % (
                n, got[0] or '(nothing)', got[1], want[0] or '(nothing)', want[1] or '(no via)'))
    return bad


def register_check():
    """No game data: footprint.accepted over made-up tables and snapshots. A registered table (\"register\": true, no
    row) is accepted when it is the only one that accepts; two registered tables accepting take nothing; a row's table
    wins over a registered one; an unflagged table and a row's opt-in condition are never taken; machine '+2' reads as
    128K and '48K' does not. Planted: each rule fails when its input is wrong. -> problems"""
    import json
    import tempfile
    import types
    from nexclash import footprint
    bad = []
    d = tempfile.mkdtemp(prefix='nexclash_register_')

    def table(name, byte, machine='128K', register=True):
        data = {'game': name, 'machine': machine, 'sites': [{'name': 'local.x', 'addr': '0x8000', 'bytes': byte * 16}]}
        if register is not None:
            data['register'] = register
        with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as f:
            json.dump(data, f)

    def snap(byte, machine='128K'):
        mem = bytearray(65536)
        mem[0x8000:0x8010] = bytes.fromhex(byte * 16)
        return types.SimpleNamespace(machine=machine, memory=mem)
    saved = (footprint.TABLES, dict(footprint._CACHE))
    footprint.TABLES = d
    footprint._CACHE.clear()
    try:
        table('reg_a', 'aa')
        table('reg_b', 'bb')
        table('reg_c', 'cc', register=None)             # a table without the flag is not registered
        table('reg_d1', 'dd')
        table('reg_d2', 'dd')                           # two registered tables with the same bytes
        table('reg_e', 'ee', '48K')
        table('row_a', 'aa', register=None)             # a row's table, same bytes as reg_a
        table('row_opt', 'ab', register=None)
        rows = [('row_a', 'is_row_a', None), ('row_opt', 'is_row_opt', lambda a: True)]
        for what, rws, sn, want in (
                ('a registered table, the only one', [], snap('bb'), 'reg_b'),
                ('a table without "register"', [], snap('cc'), None),
                ('two registered tables accepting', [], snap('dd'), None),
                ('a row wins over a registered table', rows, snap('aa'), 'row_a'),
                ('an opt-in row is never taken', rows, snap('ab'), None),
                ('a registered table after rows, no row accepting', rows, snap('bb'), 'reg_b'),
                ('a row naming the engine takes it out of the registered', [('reg_b', 'is_reg_b', lambda a: True)], snap('bb'), None),
                ("machine '+2' is 128K", [], snap('bb', '+2'), 'reg_b'),
                ("machine '48K' is not 128K", [], snap('bb', '48K'), None),
                ("a 48K table, a '+2' snapshot", [], snap('ee', '+2'), None),
                ('a 48K table, a 48K snapshot', [], snap('ee', '48K'), 'reg_e'),
                ('another machine, the bytes right', [], snap('bb', '+3'), None)):
            got = footprint.accepted(sn, rws)
            if got != want:
                bad.append('register: %s: got %r, want %r' % (what, got, want))
        table('reg_b', '11')                    # planted: the answer must change when the table does
        footprint._CACHE.clear()
        if footprint.accepted(snap('bb'), []) is not None:
            bad.append('register: a changed table still accepted the old bytes')
        table('reg_b', 'bb')
        table('reg_b2', 'bb')
        footprint._CACHE.clear()
        if footprint.accepted(snap('bb'), []) is not None:
            bad.append('register: a second registered table with the same bytes did not make the snapshot ambiguous')
    finally:
        footprint.TABLES = saved[0]
        footprint._CACHE.clear()
        footprint._CACHE.update(saved[1])
        shutil.rmtree(d, ignore_errors=True)
    return bad


def dispatch_check_logic():
    """No game data: the two judgements above on made-up rows, planted faults included. -> problems"""
    bad = []
    ok = {('a', 'b'): 'x'}
    if dispatch_overlap_problems({'s1': ['a', 'b'], 's2': ['c']}, ok):
        bad.append('dispatch-check: an allowed overlap was reported')
    if len(dispatch_overlap_problems({'s1': ['a', 'b'], 's2': ['c', 'd']}, ok)) != 1:
        bad.append('dispatch-check: an overlap outside the allow-list was not reported once')
    if len(dispatch_overlap_problems({'s1': ['b', 'a']}, ok)) != 2:      # the other order is another pair + a stale entry
        bad.append('dispatch-check: a reversed pair was not refused')
    if len(dispatch_overlap_problems({'s1': ['c']}, ok)) != 1:
        bad.append('dispatch-check: a stale allow-list entry was not reported')
    if dispatch_overlap_problems({'s1': ['a', 'b', 'c'], }, {('a', 'b'): 1, ('a', 'c'): 1, ('b', 'c'): 1}):
        bad.append('dispatch-check: three rows on one snapshot, all pairs allowed, were reported')
    st = {'g': ('eng', 'footprint'), 'h': ('eng2', None), 'i': ('', 'none')}
    if dispatch_stamp_problems({'g': ('eng', 'footprint'), 'h': ('eng2', 'row'), 'i': ('', 'none')}, st):
        bad.append('dispatch-check: a matching stamp was reported')
    for name, found in (('a detector now takes a footprint snapshot', {'g': ('eng', 'row')}),
                        ('another engine', {'g': ('eng9', 'footprint')}),
                        ('a generic game taken by a table', {'i': ('eng', 'footprint')}),
                        ('a via-less stamp, other engine', {'h': ('eng3', 'row')})):
        if len(dispatch_stamp_problems(found, st)) != 1:
            bad.append('dispatch-check: planted fault not reported: %s' % name)
    return bad


def dispatch_check(src):
    """engines.find and every detector over every snapshot the records name (needs the reference folder): the engine and
    `via` must be the stamp's, and no snapshot may be accepted by two detector rows outside DISPATCH_OVERLAPS.
    -> (problems, note lines)"""
    from skoolkit.snapshot import Snapshot
    from nexclash import engines, detectors
    found, stamped, snaps, notes, missing = {}, {}, {}, [], []
    for r in R.all_records():
        if r.get('blocked'):                    # its reference files are missing: skipped, said every time
            notes.append(R.blocked_line(r))
            continue
        c = r.get('checked') or {}
        got = accepted_via(r, src)
        if got is None:
            missing.append(r['name'])
            continue
        found[r['name']] = got
        if 'accepted' in c:
            via = c.get('via') or ('row' if c['accepted'] and not r.get('edition') else None)
            stamped[r['name']] = (c['accepted'], via)
        snaps.setdefault(os.path.join(src, r['inputs']['snapshot']['path']), []).append(r['name'])
    accepting = {}
    for z, names in snaps.items():
        snap = Snapshot.get(z)
        hit = [name for name, det, _ in engines.ENGINES if getattr(detectors, det)(snap)]
        if len(hit) > 1:
            accepting[names[0]] = hit
    bad = dispatch_stamp_problems(found, stamped) + dispatch_overlap_problems(accepting)
    noem = sorted(n for n in found if n in stamped and stamped[n][1] is None)
    notes.append('dispatch-check: %d snapshot(s) of %d record(s) run through %d detector rows and the footprint fallback'
                 % (len(snaps), len(found), len(engines.ENGINES)))
    if noem:
        notes.append('%d record(s) have no `via` stamped (engine checked; --adopt-dispatch stamps it, a record due for another '
                     'reason gets it when it is next rebuilt): %s' % (len(noem), ', '.join(noem)))
    if missing:
        notes.append('%d record(s) not run (no auto rebuild, or the snapshot is not in the folder): %s'
                     % (len(missing), ', '.join(missing)))
    return bad, notes


def dispatch_gate(flags, src, check=None):
    """--affected / --full with the reference folder present: run the dispatch check first, print its result line (and
    each problem). -> 1 when it reports a problem (the run ends, nothing is stamped), else 0; 0 without those flags or
    without the folder (the run is then what it always was). check: the check to call (tests plant one)."""
    if not flags & {'--affected', '--full'} or not os.path.isdir(src):
        return 0
    t0 = time.time()
    bad, _ = (check or dispatch_check)(src)
    for b in bad:
        print('FAIL ' + b)
    print('DISPATCH-CHECK %s (%.0f s)' % ('FAILED: %d problem(s)' % len(bad) if bad else 'PASSED', time.time() - t0))
    return 1 if bad else 0


def z80_machines_check():
    """z80tonex.Z80Snapshot on made-up .z80 files (no game data) of every machine number, versions 2 and 3: eight banks, each
    its own page, with the paging port, for a 128K, +2, +2A, +3 or Pentagon; three for a 48K. A version 2 file of a Pentagon,
    +3, +2 or +2A was read as a 48K: its pages 4, 5 and 8 as the 48K's memory, and a tape or build made from them was
    wrong with no message. Negatives: 3 is a 128K in version 2 only; a 128K file without a page is refused. -> failures"""
    from nexclash import z80tonex as zt
    bad = []

    def made(ext, hw, pages=range(3, 11)):
        h = bytearray(32 + ext)
        h[8:10], h[30:32], h[32:34] = b'\x00\xBF', ext.to_bytes(2, 'little'), b'\x00\x80'
        h[34], h[35] = hw, 0x13
        return bytes(h) + b''.join(b'\xff\xff' + bytes([p]) + bytes([p]) * 16384 for p in pages)

    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'm.z80')

        def read(data):
            open(path, 'wb').write(data)
            return zt.Z80Snapshot(path)
        for version, ext, big in ((2, 23, (3, 4, 7, 9, 12, 13)), (3, 54, (4, 5, 6, 7, 9, 12, 13))):
            for hw in range(16):
                s = read(made(ext, hw))
                want = {b: b + 3 for b in range(8)} if hw in big else {5: 8, 2: 4, 0: 5}
                got = {b: v[0] for b, v in s.banks.items() if len(set(v)) == 1}
                if (s.version, s.is128, s.port7ffd, got) != (version, hw in big, 0x13 if hw in big else 0, want):
                    bad.append('.z80 version %d, machine %d: read as version %d, %s, 7FFD %02X, banks %s' % (
                        version, hw, s.version, '128K' if s.is128 else '48K', s.port7ffd, got))
            try:
                read(made(ext, big[-1], range(3, 10)))
                bad.append('.z80 version %d: a 128K state without its last page was read' % version)
            except ValueError:
                pass
    return bad


def snapshot_types_check():
    """z80tonex.load_snapshot on made-up snapshots written by SkoolKit (no game data): a .szx gives the registers, paging and
    RAM of the same state written as a .z80; loopcheck._ram_of_snapshot and nextboot.boot_restores read it (the_sentinel B1:
    both read a .szx as a .z80, "48K block is too short"). Negatives: Z80Snapshot still refuses the .szx; a tape is a clear
    error, also as the hook-span step's line. -> failures"""
    from skoolkit.snapshot import write_snapshot
    from nexclash import loopcheck, nextboot, z80tonex as zt
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import runner
    bad = []
    regs = ['pc=34567', 'sp=40000', 'a=18', 'f=52', 'bc=4660', 'de=22136', 'hl=39612', 'ix=4097', 'iy=23610', 'i=63', 'r=77',
            '^bc=1', '^de=2', '^hl=3', '^a=4', '^f=5']
    state = ['border=3', 'im=2', 'iff=1']
    with tempfile.TemporaryDirectory() as d:
        for machine, ram, extra in (('48K', [(i * 7 + (i >> 8)) & 255 for i in range(49152)], []),
                                    ('128K', [[(b * 31 + i) & 255 for i in range(16384)] for b in range(8)], ['7ffd=3'])):
            z, s = os.path.join(d, 'm%s.z80' % machine), os.path.join(d, 'm%s.szx' % machine)
            for p in (z, s):
                write_snapshot(p, ram, regs, state + extra, machine)
            a, b = zt.Z80Snapshot(z), zt.load_snapshot(s)
            keys = ('pc', 'sp', 'a', 'f', 'bc', 'de', 'hl', 'ix', 'iy', 'i', 'im', 'iff1', 'a_', 'f_', 'bc_', 'de_', 'hl_',
                    'border', 'is128', 'port7ffd')
            diff = [k for k in keys if getattr(a, k) != getattr(b, k)] + (['banks'] if a.banks != b.banks else []) + \
                (['read'] if any(a.read(x) != b.read(x) for x in (0x4000, 0x8123, 0xC000, 0xFFFF)) else [])
            if diff or zt.load_snapshot(z).banks != a.banks:
                bad.append('%s .szx read differently from its .z80: %s' % (machine, diff))
            if loopcheck._ram_of_snapshot(s) != loopcheck._ram_of_snapshot(z):
                bad.append('%s: loopcheck._ram_of_snapshot reads the .szx differently' % machine)
            try:                                          # the plain conversion: the same .nex from either
                made = []
                for p in (z, s):
                    zt.convert(p, p + '.nex', quiet=True)
                    made.append(open(p + '.nex', 'rb').read())
                if made[0] != made[1] or nextboot.check(s + '.nex', s) != nextboot.check(z + '.nex', z):
                    bad.append('%s: the plain conversion of the .szx differs from the .z80\'s' % machine)
            except ValueError as e:
                bad.append('%s: the plain conversion of a .szx failed: %s' % (machine, e))
            if nextboot.boot_restores(os.path.join(d, 'unused.nex'), a.pc, s) != set():    # tail jumps straight to the game
                bad.append('%s: boot_restores did not read the .szx' % machine)
            try:
                zt.Z80Snapshot(s)
                bad.append('%s: the .z80 reader took a .szx (the negative: it must refuse it)' % machine)
            except (ValueError, IndexError, KeyError):
                pass
        tape = os.path.join(d, 'g.tap')
        open(tape, 'wb').write(bytes([19, 0, 0]) + bytes(19))
        try:
            zt.load_snapshot(tape)
            bad.append('a tape was read as a snapshot')
        except ValueError as e:
            if '.szx' not in str(e):
                bad.append('a tape\'s error does not name the snapshot types: %s' % e)
        os.makedirs(os.path.join(d, 'out'))
        open(os.path.join(d, 'out', 'g.nex'), 'wb').write(b'x')
        line = runner._hook_spans({'rundir': d, 'run': {'snapshot': tape}, 'slug': 'g'})
        if not line or 'could not be read' not in line:
            bad.append('the hook-span step on an unreadable snapshot: %r' % line)
    return bad


def order_optional_check():
    """A record without `order` (no game data): sorts after the numbered ones, by name; the learning rules cover it
    (planted: a verified one without lessons FAILS learncheck and stage_close; an old numbered one is exempt);
    mkrecord writes no order when the spec has none. -> failures"""
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import learncheck, mkrecord, stage_close
    bad, cwd = [], os.getcwd()
    recs = [{'name': 'zz'}, {'name': 'b', 'order': 5}, {'name': 'aa'}, {'name': 'a', 'order': 7.5},
            {'name': 'e', 'edition': 'zz'}, {'name': 'e2', 'edition': 'b', 'order': 9}]
    got = [r['name'] for r in R.grouped(recs)]
    if got != ['b', 'e2', 'a', 'aa', 'zz', 'e']:
        bad.append('views order: %s' % got)
    if not learncheck.rules_apply({}) or learncheck.rules_apply({'order': learncheck.LEARN_RULES_FROM - 1}) \
            or not learncheck.rules_apply({'order': learncheck.LEARN_RULES_FROM}):
        bad.append('rules_apply: no order = rules apply, an old order = exempt')
    notes = '# g\n\n## Lessons\n- [local: nothing yet here at all]\n'
    with tempfile.TemporaryDirectory() as d:
        os.makedirs(os.path.join(d, 'docs', 'records'))
        os.makedirs(os.path.join(d, 'games'))
        with open(os.path.join(d, 'games', 'g.md'), 'w') as f:
            f.write(notes)
        for name, extra, want in (('g', {}, True), ('old', {'order': 100}, False)):
            with open(os.path.join(d, 'docs', 'records', name + '.json'), 'w') as f:
                json.dump(dict({'name': name, 'doc': 'g.md', 'verified': {'deps': {}}}, **extra), f)
        old = learncheck.ROOT, stage_close.ROOT
        learncheck.ROOT = stage_close.ROOT = d
        try:
            shown = [n for n, _ in learncheck.new_game_records()]
            lc = [b for b in learncheck.post_cutoff_problems(learncheck.cards())[0] if '"failed:" lesson' in b]
            sc = [b for b in stage_close.notes_problems('g', notes) if '"failed:" lesson' in b]
            sc_old = [b for b in stage_close.notes_problems('old', notes) if '"failed:" lesson' in b]
        finally:
            learncheck.ROOT, stage_close.ROOT = old
            os.chdir(cwd)                 # the learncheck helpers chdir to their ROOT
    if shown != ['g'] or not lc:
        bad.append('learncheck: a verified record without order and lessons is not refused (%s)' % shown)
    if not sc or sc_old:
        bad.append('stage_close: no order must apply the rules, an old order not (%s / %s)' % (len(sc), len(sc_old)))
    spec = {'name': 'g', 'game': 'G', 'doc': 'g.md', 'engine': 'g', 'data': [], 'minutes': 1, 'verify_note': 'n',
            'outputs': {'plain': 'g.nex'}, 'status': {}, 'feasibility': {}}
    snap = {'name': 'g.z80', 'md5': '0' * 32}
    if 'order' in mkrecord.record(spec, snap, []) or mkrecord.record(dict(spec, order=441), snap, []).get('order') != 441:
        bad.append('mkrecord: order is written when omitted, or lost when given')
    bad += mkrecord_check(mkrecord)
    return bad


def mkrecord_check(mkrecord):
    """mkrecord on planted rebuild output: a stale-views line is no failure, --views makes them after the final record,
    a rerun keeps the record's fields the SPEC does not set (an unknown one too), a failed rebuild puts the old record back (never zeroed checksums), notes keep CRLF and are not rewritten when
    nothing is added. -> failures"""
    bad = []
    with tempfile.TemporaryDirectory() as d:             # who played: our own recorder's file is no person's by default
        from nexclash import rzx
        for n, who in (('own.rzx', 'nexclash'), ('fuse.rzx', 'Fuse'), ('old.rzx', 'nexclash')):
            rzx.write_rzx(os.path.join(d, n), [(b'z', [(1, [])])], creator=who)
        recs = [{'name': n, 'md5': n} for n in ('own.rzx', 'fuse.rzx', 'old.rzx')]
        new = mkrecord.credit(recs, d, {'inputs': {'recordings': [{'name': 'old.rzx', 'md5': 'old.rzx', 'played_by': 'machine'}]}})
        if new != ['own.rzx'] or [r.get('played_by') for r in recs] != ['unconfirmed', None, 'machine']:
            bad.append('mkrecord: who played: %s %s' % (new, recs))
    with tempfile.TemporaryDirectory() as d:
        for sub in ('docs/records', 'games', 'ref'):
            os.makedirs(os.path.join(d, sub))
        open(os.path.join(d, 'g.z80'), 'wb').write(b'z')
        done = '# g\r\n\r\nTechniques: `t.x`\r\n\r\n## Friction\r\n- reuse: x\r\n\r\n## Lesson use\r\n- none\r\n'
        gp, rp = os.path.join(d, 'games', 'g.md'), os.path.join(d, 'docs', 'records', 'g.json')
        open(gp, 'w', newline='').write(done)
        os.utime(gp, (1, 1))
        spec = {'name': 'g', 'game': 'G', 'doc': 'g.md', 'engine': 'g', 'data': [], 'minutes': 1, 'verify_note': 'n',
                'snapshot': [os.path.join(d, 'g.z80'), 'n'], 'outputs': {'plain': 'g.nex'}, 'status': {}, 'feasibility': {},
                'techniques': [['a', 't.x', 1, 't']]}
        json.dump(spec, open(os.path.join(d, 'spec.json'), 'w'))
        calls = []

        def fake(out):
            def run(argv, **k):
                calls.append(argv[1:3])
                return subprocess.CompletedProcess(argv, 0, out, '')
            return run
        ok = 'FAIL g rebuild g.nex (got %s)\nFAIL docs\\VERIFICATION.md is out of date: run `python -m nexclash.records views`\n' % ('a' * 32)
        keep = mkrecord.ROOT
        mkrecord.ROOT = d
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                mkrecord.main([os.path.join(d, 'spec.json'), os.path.join(d, 'ref'), '--views'], run=fake(ok))
            rec = json.load(open(rp))
            if rec['outputs']['plain']['md5'] != 'a' * 32 or calls[-1] != ['-m', 'nexclash.records']:
                bad.append('mkrecord: a stale-views line failed the rebuild, or the views were not made after it: %s' % calls)
            if b'\r\n' in open(rp, 'rb').read() or os.path.getmtime(gp) != 1:
                bad.append('mkrecord: the record was written with CRLF, or the notes were rewritten with nothing to add')
            import marks                    # what a board result is tied to: the source files at the build, no recipe field
            from nexclash import records as R_
            if rec.get('built_from') != {'sources': marks.source_digest(rec, d), 'outputs': {'plain': 'a' * 32}} or not rec['built_from']['sources'] \
                    or R_.recipe_digest(rec) != R_.recipe_digest({k: v for k, v in rec.items() if k != 'built_from'}):
                bad.append('mkrecord: the source hash of the build is not recorded: %s' % rec.get('built_from'))
            held = dict(rec, rom_paths_known=[{'lo': 1}], zz_unknown={'kept': 1}, order=7,
                        techniques=rec['techniques'] + [{'application': 'g.pace', 'id': 't.pace', 'revision': 1}])
            json.dump(held, open(rp, 'w'), indent=1)        # fields a later step added by hand (ant_attack, mikie B2)
            with contextlib.redirect_stdout(io.StringIO()):
                mkrecord.main([os.path.join(d, 'spec.json'), os.path.join(d, 'ref')], run=fake(ok))
            rt = json.load(open(rp))
            if rt.get('rom_paths_known') != [{'lo': 1}] or rt.get('zz_unknown') != {'kept': 1} or rt.get('order') != 7 \
                    or [t['id'] for t in rt['techniques']] != ['t.x', 't.pace'] or rt['outputs']['plain']['md5'] != 'a' * 32:
                bad.append('mkrecord: a rerun dropped a field or entry the record held and the SPEC does not set: %s' % sorted(rt))
            held['inputs'] = dict(held['inputs'], tapes=[{'set': 'old', 'files': []}])       # a tape the SPEC does not name stays
            json.dump(held, open(rp, 'w'), indent=1)
            with contextlib.redirect_stdout(io.StringIO()):
                mkrecord.main([os.path.join(d, 'spec.json'), os.path.join(d, 'ref')], run=fake(ok))
            kept = json.load(open(rp))['inputs'].get('tapes')
            tape = os.path.join(d, 'side.tap')
            open(tape, 'wb').write(b'tape')
            made = mkrecord.stage_tapes(dict(spec, tapes=[{'set': 'new', 'files': [[tape, 'g.tap']]}]), os.path.join(d, 'ref'))
            if kept != [{'set': 'old', 'files': []}] or made != [{'set': 'new', 'files': [
                    {'name': 'g.tap', 'md5': hashlib.md5(b'tape').hexdigest(), 'path': 'g/g.tap'}]}]:
                bad.append('mkrecord: tapes: %s kept, %s made' % (kept, made))
            json.dump(held, open(rp, 'w'), indent=1)
            first = open(rp, 'rb').read()
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    mkrecord.main([os.path.join(d, 'spec.json'), os.path.join(d, 'ref')], run=fake('FAIL g boot: planted\n'))
                bad.append('mkrecord: a failed rebuild did not stop')
            except SystemExit:
                pass
            if open(rp, 'rb').read() != first:
                bad.append('mkrecord: a failed rebuild left a changed record (zeroed checksums)')
            open(gp, 'w', newline='').write(done.replace('## Lesson use\r\n- none\r\n', ''))
            mkrecord.notes(spec)
            t = open(gp, newline='').read()
            if '## Lesson use' not in t or t.replace('\r\n', '') .count('\n'):
                bad.append('mkrecord: notes lost their CRLF endings when a section was added')
        finally:
            mkrecord.ROOT = keep
    return bad


def dispatch_gate_check():
    """dispatch_gate on planted results, and its place in main (before the plan, so before any stamp). -> failures"""
    import inspect
    bad = []
    with tempfile.TemporaryDirectory() as d:
        for flags, chk, want in (({'--affected', '--stamp'}, lambda s: (['planted: engine differs'], []), 1),
                                 ({'--full', '--stamp'}, lambda s: (['planted'], []), 1),
                                 ({'--affected'}, lambda s: ([], []), 0),
                                 ({'--stamp'}, lambda s: (['planted'], []), 0)):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                got = dispatch_gate(flags, d, chk)
            if got != want or (want and 'DISPATCH-CHECK FAILED' not in out.getvalue()):
                bad.append('dispatch gate: %s with %s gave %r' % (sorted(flags), 'a problem' if chk(d)[0] else 'none', got))
        if dispatch_gate({'--affected'}, os.path.join(d, 'absent'), lambda s: (['planted'], [])) != 0:
            bad.append('dispatch gate: without the reference folder the run is not as before')
    src = inspect.getsource(main)
    if src.count('dispatch_gate(') != 1 or not 0 < src.index('dispatch_gate(') < src.rindex('R.plan(full='):
        bad.append('dispatch gate: not called once, before the plan and any stamp')
    return bad


def yolk128_copy_problems(dizzy6_src, detectors_src):
    """detectors.py's yolk128 copy of dizzy6.layout, _ABS_OPS and _w (it may not import an engine module) must equal
    the original: bodies and values compared as ASTs (the names aside)."""
    import ast

    def get(src, name):
        for n in ast.parse(src).body:
            if isinstance(n, ast.FunctionDef) and n.name == name:
                return ast.dump(ast.Module(n.body, []))
            if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == name:
                return ast.dump(n.value)
        return None

    def norm(d):
        return d and d.replace("id='yolk128__ABS_OPS'", "id='_ABS_OPS'").replace("id='yolk128__w'", "id='_w'")

    return ['detectors.%s differs from dizzy6.%s (a verbatim copy)' % (b, a)
            for a, b in (('layout', 'yolk128_layout'), ('_ABS_OPS', 'yolk128__ABS_OPS'), ('_w', 'yolk128__w'))
            if get(dizzy6_src, a) is None or get(dizzy6_src, a) != norm(get(detectors_src, b))]


def dispatch_planted_check():
    """The trace check itself, on planted faults (no game data): a detector that runs a module outside the record's
    dependencies, one that imports an engine module, and one that only imports (never calls) an untracked module are
    reported; the engine table's own detectors are clean for a record; the yolk128 layout copy equals dizzy6's."""
    import ast
    import types
    from nexclash import engines
    bad = []
    rec = R.load('chuckie_egg')
    have = {f[len('nexclash/'):-3] for f in R.deps(rec) if f.startswith('nexclash/') and f.endswith('.py')}
    engine_mods = {e[0] for e in engines.ENGINES}
    probe = types.ModuleType('nexclash.zz_untracked_probe')
    probe.__file__ = os.path.join(R.PKG, 'zz_untracked_probe.py')
    exec(compile('def poke():\n    return 0\n', probe.__file__, 'exec'), probe.__dict__)
    sys.modules['nexclash.zz_untracked_probe'] = probe
    mine = {'__name__': 'nexclash.detectors', '__package__': 'nexclash', '__file__': os.path.join(R.PKG, 'detectors.py')}

    def plant(*lines):
        ns = dict(mine)
        exec(compile(chr(10).join(('def is_planted(snap):',) + lines), mine['__file__'], 'exec'), ns)
        return lambda snapshot, args=None: (ns['is_planted'](snapshot), None)[1]    # a find() that runs the planted detector only
    cases = ((('    from . import zz_untracked_probe', '    return zz_untracked_probe.poke() == 1'), 'zz_untracked_probe', 'a called untracked module'),
             (('    from . import zz_untracked_probe', '    return False'), 'zz_untracked_probe', 'an imported untracked module'),
             (('    import importlib', '    importlib.import_module("nexclash.zz_untracked_probe")', '    return False'),
              'zz_untracked_probe', 'a by-name untracked import'),
             (('    from . import chuckie', '    return False'), 'engine module', 'an engine module import'))
    try:
        for body, want, what in cases:
            _, got = _dispatch_run(plant(*body), object(), None, have, engine_mods)
            if not any(want in g for g in got):
                bad.append('planted fault not reported (%s): %s' % (what, got))
        _, got = _dispatch_run(plant('    return False'), object(), None, have, engine_mods)
        if got:
            bad.append('a clean planted detector reported: %s' % got)
    finally:
        sys.modules.pop('nexclash.zz_untracked_probe', None)
    dz = open(os.path.join(R.PKG, 'dizzy6.py'), encoding='utf-8').read()
    de = open(os.path.join(R.PKG, 'detectors.py'), encoding='utf-8').read()
    for what, old, new_ in (('_ABS_OPS', '0x21}', '0x20}'), ('_w', 'def yolk128__w(m, a):', 'def yolk128__w(m, a):' + chr(10) + '    a ^= 1')):
        if old not in de or yolk128_copy_problems(dz, de.replace(old, new_, 1)) == []:
            bad.append('a planted change to the yolk128 copy of %s was not caught' % what)
    if yolk128_copy_problems(dz, de):
        bad.append('the yolk128 copy differs from dizzy6: %s' % yolk128_copy_problems(dz, de))
    # engine table: every detector is a function of detectors.py, and detectors.py imports no engine module itself
    for name, det, _ in engines.ENGINES:
        f = getattr(engines.D, det, None)
        if getattr(f, '__module__', '') != 'nexclash.detectors':
            bad.append('engine table: %s detector %s is not a function of detectors.py' % (name, det))
    direct = R._module_imports(os.path.join(R.PKG, 'detectors.py')) & engine_mods
    if direct:
        bad.append('detectors.py imports engine module(s) %s' % sorted(direct))
    # the yolk128 detector's copy of dizzy6.layout, _ABS_OPS and _w is the same code
    bad += yolk128_copy_problems(open(os.path.join(R.PKG, 'dizzy6.py'), encoding='utf-8').read(),
                                 open(os.path.join(R.PKG, 'detectors.py'), encoding='utf-8').read())
    return bad



def shared_name_rules(sources=None, own=None):
    """hooklib.shared_names() as `--rules` lines: it takes seconds, so not only inside the tool checks of an upload."""
    from nexclash import hooklib
    return ['nexclash/' + x for x in hooklib.shared_names(sources, own)]


def lint_check(folder=None, module='ruff'):
    """The lint command of .github/workflows/checks.yml, as it stands there, on this checkout -> (failures, the line to print). It first has
    to find an undefined name planted in a file of its own. ruff not installed: skipped, and said."""
    import importlib.util
    import shlex
    folder = folder or HERE
    with open(os.path.join(HERE, '.github', 'workflows', 'checks.yml'), encoding='utf-8') as f:
        m = re.search(r'run: >\n((?: +(?:ruff check|--).*\n)+)', f.read())
    if not m:
        return ['lint: checks.yml has no "ruff check" command to run'], ''
    if importlib.util.find_spec(module) is None:
        return [], 'lint: SKIPPED, ruff is not installed (the online checks run it: an undefined name fails there)'

    def run(at):
        r = subprocess.run([sys.executable, '-m', module] + shlex.split(m.group(1))[1:] + ['--output-format', 'concise', '--no-cache'], cwd=at, capture_output=True, text=True)
        return [] if r.returncode == 0 else [x for x in (r.stdout + r.stderr).splitlines() if re.search(r':\d+:\d+:|rror', x)] or ['ruff ended with %d' % r.returncode]
    with tempfile.TemporaryDirectory() as t:
        with open(os.path.join(t, 'planted.py'), 'w', encoding='utf-8') as f:
            f.write('def f():\n    return nowhere\n')
        if not any('F821' in x for x in run(t)):
            return ['lint: an undefined name planted in a file was not found'], ''
    return ['lint: ' + x for x in run(folder)], 'lint: OK'


def dependency_rule_check():
    """The dependency rule of records.py: no record depends on the launcher or on a development-only module (a change
    to record / survey / scan / ... code never makes a game due); the build core and the engine table are dependencies
    of every record; the launcher is a table and a loop (imports argparse / os / sys, defines main only), its command
    table matches the two command modules in the order --help lists; a development import planted in a game module
    is caught. -> failures"""
    import ast
    from nexclash import records as R, buildcore, devcli
    from nexclash import editions
    bad = list(R.dependency_problems()) + editions.problems()      # an edition record keeps its primary's engine, data, pin
    src = open(os.path.join(HERE, 'nexclash.py'), encoding='utf-8').read()
    tree = ast.parse(src)
    top = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
    if [n.name for n in top] != ['main']:
        bad.append('launcher: defines %s (the build and verify code lives in buildcore.py)' % [n.name for n in top])
    mods = {a.name for n in tree.body if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module for n in tree.body if isinstance(n, ast.ImportFrom)}
    if mods - {'argparse', 'os', 'sys', 'skoolkit'}:
        bad.append('launcher: module-level imports %s' % sorted(mods))
    ns = {}
    exec(compile(ast.Module([n for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id in ('ORDER', 'DEV')], []), 'launcher', 'exec'), ns)
    if sorted(ns['ORDER']) != sorted(buildcore.COMMANDS + devcli.COMMANDS) or             sorted(ns['DEV']) != sorted(devcli.COMMANDS) or len(set(ns['ORDER'])) != len(ns['ORDER']):
        bad.append('launcher: ORDER / DEV differ from the command modules')
    if set(buildcore.COMMANDS) & set(devcli.COMMANDS):
        bad.append('a command is in both command modules')
    # a planted fault: a game module importing a development module is reported
    rec = R.load('chuckie_egg')
    path = os.path.join(R.PKG, rec['modules'][0] + '.py')
    old = R._IMPORTS.get(path)
    try:
        R._IMPORTS[path] = (R._module_imports(path) | {'search'}, False)
        got = R.dependency_problems([rec])
        if not any('development-only search' in g for g in got):
            bad.append('a development module imported by a game module was not reported: %s' % got)
    finally:
        R._IMPORTS.pop(path, None)
        if old is not None:
            R._IMPORTS[path] = old
    # a record that gained the launcher as a file dependency is reported; a clean one is not
    r2 = json.loads(json.dumps(rec))
    r2['shared_data'] = list(r2.get('shared_data', [])) + ['nexclash.py']
    if not any('launcher' in g for g in R.dependency_problems([r2])):
        bad.append('a launcher dependency was not reported')
    if R.dependency_problems([rec]):
        bad.append('a clean record reported: %s' % R.dependency_problems([rec]))
    from nexclash import sites                  # sites tables (docs/SITES.md): the literal / name rules, planted faults
    bad += sites.rules_problems() + sites.selfcheck()
    line, ab = sites.audit_open_check()          # the audits' known offenders (docs/audit_open.json): shrink-only
    print(line)
    bad += ab + sites._t_audit_open_rules()
    from nexclash import hooklib                # the speed pins: also in the tool checks, which say it half an hour later
    bad += ci_known_open(hooklib.speed_audit_check()[1])
    bad += known_open_planted() + listed_planted()
    bad += shared_name_rules()
    planted = {'g': 'from . import hooklib\n\n\nclass Model(hooklib.NextModel):\n    rom = 1\n'}
    got = shared_name_rules(planted, {'rom'})
    if len(got) != 1 or not got[0].startswith('nexclash/g.py'):
        bad.append('planted: a model with the shared model\'s own name was not reported: %s' % got)
    return bad


def record_dispatch_check():
    """`nexclash.py record` goes to nexclash.search unless --classic (then the first recorder, as before); stubs, no
    game data. -> failures"""
    import importlib.util
    from nexclash import search, screentext
    spec = importlib.util.spec_from_file_location('nexclash_cli', os.path.join(HERE, 'nexclash.py'))
    cli = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(cli)
    from nexclash import devcli
    seen, bad = [], []
    saved = (search.main, devcli.do_record, sys.argv, screentext.run_cli, search._main)
    try:
        search.main = lambda argv=None, prog=None: seen.append(('search', list(argv), prog))
        devcli.do_record = lambda a, z80, out: seen.append(('classic', z80, out, a.seed, a.classic)) or 'rec'
        for argv in (['record', 'g.z80', '-o', 'x.rzx', '--poke', '0x8000,1', '--seeds', '1,2'],
                     ['record', 'g.z80'], ['record', '--classic', 'g.z80', '-o', 'y.rzx', '--seed', '3']):
            sys.argv = ['nexclash.py'] + argv
            cli.main()
        want = [('search', ['g.z80', '-o', 'x.rzx', '--poke', '0x8000,1', '--seeds', '1,2'], 'nexclash.py record'),
                ('search', ['g.z80'], 'nexclash.py record'), ('classic', 'g.z80', 'y.rzx', 3, True)]
        if seen != want:
            bad.append('dispatch: %s' % seen)
        # the real search.main with prog: the tool line OUT.record.json carries names the command, base names only
        got = []
        search.main, search._main = saved[0], lambda a, tool=None: got.append(tool)
        screentext.run_cli = lambda fn, z80: fn()
        search.main(['/some/dir/g.z80', '-o', '/some/dir/x.rzx', '--seed', '2'], prog='nexclash.py record')
        if got != ['nexclash.py record g.z80 -o x.rzx --seed 2']:
            bad.append('tool line: %s' % got)
        import subprocess
        out = subprocess.run([sys.executable, os.path.join(HERE, 'nexclash.py'), 'record', '-h'], capture_output=True, text=True)
        if out.returncode or 'usage: nexclash.py record' not in out.stdout or '--poke' not in out.stdout:
            bad.append('record -h is not the search recorder help')
        out = subprocess.run([sys.executable, os.path.join(HERE, 'nexclash.py'), 'auto', '-h'], capture_output=True, text=True)
        if out.returncode or '--no-record' not in out.stdout or '--poke' in out.stdout:
            bad.append('auto -h changed')
    finally:
        search.main, devcli.do_record, sys.argv, screentext.run_cli, search._main = saved
    return bad


ci_skipped = []                                 # --tools-ci: what was not run


OFFENDER = re.compile(r'(?:(?P<iff>IFF read once: )(?P<a>[^:]+):\d+!'
                      r'|fixed speed written in a hook: (?P<b>\S+) line \d+!'
                      r'|(?P<c>\S+) writes a fixed speed \d+ times, \d+ pinned: line \d+ is new!)$')


def ci_known_open(bad, found=None, pins=None):
    """The audit offenders that docs/audit_open.json pins are known open, not failures (--rules, --tools, --tools-ci): those of
    a file with no more than its pinned count. A new file, a higher count and anything else in `bad` (a broken audit rule)
    stay. found / pins: sites.audit_found() and the list, or made-up ones."""
    if found is None:
        from nexclash import sites
        found = sites.audit_found()
        with open(os.path.join(HERE, 'docs', 'audit_open.json'), encoding='utf-8') as f:
            pins = json.load(f)
    offenders = []
    for b in bad:
        m = OFFENDER.match(b)
        if m:
            kind, name = 'iff' if m['iff'] else 'speed', os.path.basename(m['a'] or m['b'] or m['c'])
            if name in pins.get(kind, {}) and found.get(kind, {}).get(name, 0) <= pins[kind][name]:
                offenders.append(b)
    if offenders:
        print('KNOWN OPEN %d audit offender(s), tracked by docs/audit_open.json' % len(offenders))
    return [b for b in bad if b not in offenders]


def known_open_planted():
    """ci_known_open on made-up lists: a new file and a higher count stay failures among the known ones. -> failures"""
    pins = {'speed': {'old.asm': 2, 'more.asm': 1}, 'iff': {'old.asm': 1}}
    found = {'speed': {'old.asm': 2, 'more.asm': 2, 'new.asm': 1}, 'iff': {'old.asm': 1}}
    known = ['fixed speed written in a hook: old.asm line 3!', 'IFF read once: asm/old.asm:9!']
    new = ['fixed speed written in a hook: new.asm line 1!', 'fixed speed written in a hook: more.asm line 2!',
           'IFF read once: new.asm:4!', 'speed audit rule case 1: 0 fixed writes found, 1 expected!']
    old, sys.stdout = sys.stdout, io.StringIO()
    try:
        got = ci_known_open(known + new, found, pins)
    finally:
        sys.stdout = old
    return [] if got == new else ['known open audit offenders: %r' % got]


_WHY = []                       # the whole failure lists of the part line being printed (listed() keeps them)


def part_why(fails, short=None):
    """A part line's short reason; the whole list is kept for listed()'s summary at the end."""
    if not fails:
        return ''
    text = ' (%s)' % (fails if short is None else short,)
    _WHY.append((text, fails))
    return text


class FailedParts:
    """stdout that remembers every 'FAIL' line and, for a part line, its whole list."""

    def __init__(self, out):
        self.out, self.buf, self.parts = out, '', []

    def write(self, s):
        self.buf += s
        while '\n' in self.buf:
            line, self.buf = self.buf.split('\n', 1)
            if line.startswith('FAIL'):
                lists = []
                for text, fails in _WHY:
                    if line.endswith(text):
                        line, lists = line[:-len(text)], fails
                self.parts.append((line, lists))
            if line.startswith(('OK ', 'FAIL')):
                del _WHY[:]
        return self.out.write(s)

    def __getattr__(self, name):
        return getattr(self.out, name)

    def summary(self):
        """-> the lines that name every failed part with all its failures, one each."""
        out = []
        for title, fails in self.parts:
            out.append('FAILED PART: %s' % title[4:].strip())
            if isinstance(fails, dict):
                fails = ['%s: %s' % x for x in fails.items()]
            elif not isinstance(fails, (list, tuple, set)):
                fails = [fails] if fails else []
            out += ['    - %s' % ' '.join(str(f).split()) for f in fails]
        return out


def listed(check):
    """check() -> the same, ending with the summary of its failed parts (the last screen names them all)."""
    def run():
        keep, tee = sys.stdout, FailedParts(sys.stdout)
        sys.stdout = tee
        try:
            return check()
        finally:
            sys.stdout = keep
            for line in tee.summary():
                print(line)
    return run


def listed_planted():
    """Every failure of every failed part is named at the end, uncut. -> failures"""
    def check():
        many = ['file_%02d.asm' % i for i in range(20)]
        print('OK   fine')
        print('%-4s part one%s' % ('FAIL', part_why(many, many[:3])))
        print('FAIL a line of its own')
        return 1
    old, sys.stdout = sys.stdout, io.StringIO()
    try:
        listed(check)()
        got = sys.stdout.getvalue().split('FAILED PART: ', 1)[-1]
    finally:
        sys.stdout = old
    ok = got.startswith('part one\n') and got.count('    - ') == 20 and 'file_19.asm' in got and 'FAILED PART: a line of its own' in got
    return [] if ok else ['failed-parts summary: %r' % got[:200]]


def tools_ci(check=None):
    """--tools-ci: run the checks that need no game data. A crash fails; skipped checks are counted, never passed.
    -> exit status. `check` replaces tools_check (planted tests)."""
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import sidecheck
    try:
        bad = listed(check or sidecheck.timed(lambda: tools_check('', ci=True)))()    # ends with the slowest ten, the failed parts
    except Exception as e:
        import traceback
        traceback.print_exc()
        print('TOOLS-CI CRASHED: %r' % e)
        return 1
    for x in ci_skipped:
        print('SKIPPED tools: %s' % x)
    print('TOOLS-CI %s (%d part(s) SKIPPED: not verified here)' % ('PASSED' if not bad else 'FAILED', len(ci_skipped)))
    return 1 if bad else 0


def tools_ci_planted():
    """A crashing check fails the run; a skipped part is counted as skipped. -> failures"""
    def boom():
        raise RuntimeError('planted')
    def skips():
        ci_skipped[:] = ['planted skip']
        return 0
    out, saved = io.StringIO(), (sys.stdout, sys.stderr)    # the planted crash's traceback too: it read as an error in every CI log
    sys.stdout = sys.stderr = out
    try:
        crash, skip, red = tools_ci(boom), tools_ci(skips), tools_ci(lambda: 1)
    finally:
        sys.stdout, sys.stderr = saved
    text = out.getvalue()
    ci_skipped.clear()
    global _run_one                             # one game's missing reference file or error never stops the run
    keep, got = _run_one, {}
    try:
        for kind, exc in (('missing', FileNotFoundError('planted.json')), ('error', RuntimeError('planted'))):
            def fake(*a, exc=exc):
                raise exc
            _run_one = fake
            got[kind] = run_one({'name': 'planted'}, 'rebuild', 'REF', 'WORK', False)
    finally:
        _run_one = keep
    miss, err = got['missing'], got['error']
    return [m for m, bad in (('crash did not fail', crash != 1 or 'CRASHED' not in text),
                             ('the planted traceback reaches the log', 'Traceback' not in text),
                             ('skip failed the run', skip != 0), ('failure passed', red != 1),
                             ('skip not counted', 'SKIPPED tools: planted skip' not in text
                              or '1 part(s) SKIPPED' not in text),
                             ('a missing reference file did not skip the game', miss[2] != 0
                              or 'reference file is missing: planted.json' not in (miss[4] or '')),
                             ('an error in one game did not fail only that game', err[2] != 1 or err[4]
                              or not err[3] or not err[3][0].startswith('FAIL planted: RuntimeError'))) if bad]


def small_selfchecks():
    """Self-checks that need no game data and had no caller. -> failures"""
    import unittest
    from nexclash import nxb, pausemenu, pixel_ownership_test
    sys.path[:0] = [os.path.join(HERE, 'tools', 'hwtests'), os.path.join(HERE, 'tools')]
    import floatbus_read
    import knowledge
    bad = []
    for name, run in (('nexclash.pausemenu', pausemenu.selfcheck), ('nexclash.nxb', nxb.selftest),
                      ('floatbus_read', lambda: not floatbus_read.selfcheck()), ('knowledge', lambda: not knowledge.selfcheck())):
        try:
            if not run():
                bad.append('%s selfcheck' % name)
        except Exception as e:
            bad.append('%s selfcheck: %r' % (name, e))
    r = unittest.TextTestRunner(stream=io.StringIO()).run(unittest.defaultTestLoader.loadTestsFromModule(pixel_ownership_test))
    return bad + ['pixel_ownership_test: %s' % t.id() for t, _ in r.failures + r.errors]


def tools_check(src, ci=False):
    """The shared analysis commands (inspect / scan / isr / cost / preview / survey) against known Chuckie Egg facts
    (~1 min). Returns the number of failures. A session that improves a command keeps these passing
    and adds a check for what it added (one easy game is enough: the commands are game-independent)."""
    from nexclash import snapinfo, memscan, isrinfo, drawcost
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import sidecheck                            # the slow independent checks start now, side by side (its PIECES);
    side = sidecheck.toolkit(src)               # side.run / side.call hand each one's result over where it was run
    workflow = side.run([sys.executable, os.path.join(HERE, 'tools', 'workflow_check.py')])
    from nexclash import nextboot as _nb
    from nexclash import l2pal as _l2, hooklib as _hl, enginekit as _ek, sk as _sk, simrun as _sr
    from nexclash import leftovers, nextports as _np
    from nexclash import playercolour as _pc, playersheet as _ps, scenerypaint as _sp, cleanscenery as _cs, cleanedges as _ce, designcheck as _dc, gauntlet_art as _ga
    ci_skipped.clear()
    bad = side.call(R.selfcheck) + R.verified_selfcheck() + snapinfo.selfcheck() + leftovers.selfcheck() + _nb.ports_selfcheck() + _np.selfcheck() + _l2.selfcheck() + _hl.drift_selfcheck() + _ek.selfcheck() + _sk.selfcheck() + _sr.selfcheck() + _pc.selfcheck() + _ps.selfcheck() + _sp.selfcheck() + _cs.selfcheck() + _ce.selfcheck() + side.call(_dc.selfcheck) + _ga.pixels_selfcheck() + ([] if workflow.returncode == 0 else ['workflow checks'])
    for mod in ('startpics', 'startauto', 'derived'):        # pictures made at start-up: the Z80 code against its twin, a fault a step; what a patch carries
        bad += [] if side.run([sys.executable, '-W', 'ignore', '-m', 'nexclash.' + mod], cwd=HERE).returncode == 0 else [mod + ' selfcheck']
    bad += [] if side.run([sys.executable, '-W', 'ignore', '-m', 'nexclash.nxcdumps', '--selfcheck'], cwd=HERE).returncode == 0 else ['nxcdumps selfcheck']
    sc = side.run([sys.executable, os.path.join(HERE, 'tools', 'stage_close.py'), '--selfcheck'])   # Stage log + token usage
    bad += [] if sc.returncode == 0 else ['stage_close selfcheck']
    sl = side.run([sys.executable, os.path.join(HERE, 'tools', 'stoplog.py'), '--selfcheck'])      # what stopped a run, for the notes
    bad += [] if sl.returncode == 0 else ['stoplog selfcheck']
    pp = side.run([sys.executable, os.path.join(HERE, 'tools', 'prepush.py'), '--selfcheck'])   # the CI workflow parser + skip rules
    bad += [] if pp.returncode == 0 else ['prepush selfcheck']
    for tool in ('ownfiles', 'group_merge', 'release_check', 'nxc_release'):   # a game's PR holds its own files; the group merge; the release's rebuilds and patches: planted faults
        bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', tool + '.py'), '--selfcheck']).returncode == 0 else [tool + ' selfcheck']
    for mode in ('--selfcheck', ''):                                      # docs/stages briefs: budget, no local path, EXIT line, commands exist
        sg = side.run([sys.executable, os.path.join(HERE, 'tools', 'stagecheck.py')] + ([mode] if mode else []))
        bad += [] if sg.returncode == 0 else ['stagecheck ' + (mode or 'pages')]
    bad += [] if side.run([sys.executable, '-W', 'ignore', os.path.join(HERE, 'tools', 'merge_safety_check.py')]).returncode == 0 else ['merge safety checks']   # a hostile zip is refused, nothing written or run
    dp = side.run([sys.executable, os.path.join(HERE, 'tools', 'depcheck.py'), '--selfcheck'])    # dependency list, table, pins, planted failures
    bad += [] if dp.returncode == 0 else ['depcheck selfcheck']
    ei = side.run([sys.executable, os.path.join(HERE, 'tools', 'export_ingredients.py'), '--selfcheck'])    # ingredients pack writer, made-up game
    bad += [] if ei.returncode == 0 else ['export_ingredients selfcheck']
    rn = side.run([sys.executable, os.path.join(HERE, 'tools', 'runner.py'), '--selfcheck'])    # stage runner: next / check / park / journal scrub
    bad += [] if rn.returncode == 0 else ['runner selfcheck']
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'marks.py'), '--selfcheck']).returncode == 0 else ['marks selfcheck']    # check marks: derive, stage hooks, demote, labels; synthetic records
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'speedtest.py'), '--selfcheck']).returncode == 0 else ['speedtest selfcheck']    # start + speed test: made-up runs, no emulator
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'playtest.py'), '--selfcheck']).returncode == 0 else ['playtest selfcheck']
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'alphacheck.py'), '--selfcheck']).returncode == 0 else ['alphacheck selfcheck']
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'marks.py'), 'list', '--counts']).returncode == 0 else ['marks: a record\'s mark is malformed']
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'tiercheck.py'), '--selfcheck']).returncode == 0 else ['tiercheck selfcheck']    # tier tasks: a right and a wrong answer each
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'asm2profile.py'), '--selfcheck']).returncode == 0 else ['asm2profile selfcheck']    # A151: prefix names, macro labels (pinned sjasmplus)
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'dmalint.py'), '--selfcheck']).returncode == 0 else ['dmalint selfcheck']    # DMA packet lint: a planted fault per check, end to end with the pinned sjasmplus
    bad += [] if side.run([sys.executable, os.path.join(HERE, 'tools', 'sidecheck.py'), '--selfcheck']).returncode == 0 else ['sidecheck selfcheck']    # the side-by-side runner itself: failing, crashing, hanging and never-collected pieces
    for mode in ('--selfcheck', 'rules'):       # closed-loop checks: planted faults fail, clean cases pass; then main's CI part
        lp = side.run([sys.executable, '-m', 'nexclash.loopcheck', mode], cwd=HERE)
        bad += [] if lp.returncode == 0 else ['loopcheck ' + mode]
    hb = side.run([sys.executable, '-m', 'nexclash.handback', '--selfcheck'], cwd=HERE)    # contribute's .nxc refusal and analysis-only note
    bad += [] if hb.returncode == 0 else ['handback selfcheck']
    bad += [] if 'NEXCLASH_REFERENCE' in no_reference_line('') and '\n' not in no_reference_line('') else ['no-reference line']
    gs = side.run([sys.executable, os.path.join(HERE, 'tools', 'gen_sites.py'), '--selfcheck'] + (['--reference', src] if src else []), capture_output=True, text=True)
    bad += [] if gs.returncode == 0 else ['gen_sites selfcheck: ' + gs.stdout.strip()[:300]]      # derived sites tables
    bad += [b for r in R.all_records() for b in R.evidence_problems(r)]
    bad += [b for r in R.all_records() for b in R.include_problems(r)]
    bad += [b for r in R.all_records() for b in R.blocked_problems(r)] + blocked_check()
    print('%-4s tools: records plan() on synthetic stamps (stamps follow outputs, canaries, verifier faults, the blocked flag), recipe digest and ROM identity mutations%s' % (
        'OK' if not bad else 'FAIL', part_why(bad, bad[:3])))
    from nexclash import betadisk, diskcard, diskset, sdengine, tapeset      # tape and disk inputs: reader, set matching, the records' inputs.tapes
    tb = tapeset.selfcheck() + betadisk.selfcheck() + diskset.selfcheck() + diskcard.selfcheck() + sdengine.selfcheck() + [b for r in R.all_records() for b in diskset.check_record(r)] + [
        '%s: %s' % (n, b) for n, t in diskset.tables().items() for b in diskset.table_problems(t)]
    print('%-4s tools: tape sets - .tap / .tzx data blocks alike, damaged tapes refused, set matching (order, unknown file); TR-DOS '
          'disks known by the sectors used, the disk answered from memory as the disk answers; '
          'records\' inputs.tapes well formed%s' % ('OK' if not tb else 'FAIL', part_why(tb, tb[:3])))
    bad = list(bad) + tb
    gb = R.grade_selfcheck() + [b for r in R.all_records() for b in R.grade_problems(r)]   # made-up records, no game data
    print('%-4s tools: recording grade - human / unconfirmed / machine-played / none from what each verification '
          'replays (empty lists, auto recordings, reworks), never human by default; pokes and cheats apart, labels '
          'outside the digests, defer flag and views%s' % (
              'OK' if not gb else 'FAIL', part_why(gb, gb[:3])))
    bad = list(bad) + gb
    from nexclash import editions as _ed
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import nextrom
    nr = nextrom.selfcheck()
    print('%-4s tools: the Next\'s own ROM is found and set; a missing one, or a name with no file, is said loudly%s' % ('OK' if not nr else 'FAIL', part_why(nr, nr[:3])))
    bad = list(bad) + nr
    eb = _ed.selfcheck() + _ed.problems()          # made-up records and snapshots, no game data
    print('%-4s tools: editions - views group an edition under its primary, the edition rules, the record attach makes (machine '
          'recordings labelled), footprint acceptance (never overrides a detector, one table only)%s' % (
              'OK' if not eb else 'FAIL', part_why(eb, eb[:3])))
    bad = list(bad) + eb
    from nexclash import simpool as _pool
    pb = _pool.selfcheck()
    print('%-4s tools: simpool - a long replay leaves no memory behind%s' % ('OK' if not pb else 'FAIL', part_why(pb)))
    bad = list(bad) + pb
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import copy
    import doccheck
    st = []
    srec = next((copy.deepcopy(x) for x in R.all_records() if x.get('verify') and x.get('verified') and not x.get('excluded')
                 and not R.proof_changed(x, R.state(x))), None)
    if srec is None:
        st.append('no record with a verified stamp to test with')
    else:
        R.stamp(srec, 'checked', R.state(srec), 'tools')       # a rebuild check passed now, whatever the tree's state
        rel = 'docs/records/%s.json' % srec['name']
        edited = copy.deepcopy(srec)
        edited['shared_data'] = list(edited.get('shared_data', [])) + ['nexclash.py']
        prose = copy.deepcopy(srec)
        prose['note'] = 'prose only'
        bare = copy.deepcopy(srec)
        del bare['verified']
        vedit = copy.deepcopy(srec)
        vedit['verify'] = dict(vedit['verify'], args=list(vedit['verify'].get('args', [])) + ['--allow-60hz'])
        if doccheck.stale_stamps([srec], manifest=set()) != ([], []):
            st.append('a current stamp is reported')
        f_, w_ = doccheck.stale_stamps([edited], manifest=set())
        if len(f_) != 1 or 'recipe' not in f_[0] or w_ or '--game %s --stamp' % srec['name'] not in f_[0]:
            st.append('a new record edited after its stamp does not FAIL with the rebuild check as the fix')
        f_, w_ = doccheck.stale_stamps([vedit], manifest=set())
        if len(f_) != 1 or w_ or '--verify --stamp' not in f_[0]:
            st.append('a new record whose verify recipe changed does not FAIL with the full verification as the fix')
        held = dict(copy.deepcopy(edited), blocked={'reason': 'reference files not available', 'since': '2026-12-19'})
        f_, w_ = doccheck.stale_stamps([held], manifest=set())
        if f_ or len(w_) != 1:
            st.append('a new blocked record edited after its stamp does not WARN instead of FAIL')
        if doccheck.stale_stamps([prose], manifest=set()) != ([], []):
            st.append('a prose-only edit is reported')
        f_, w_ = doccheck.stale_stamps([bare], manifest=set())
        if f_ or len(w_) != 1:
            st.append('a new record without a stamp does not WARN')
        if doccheck.stale_stamps([edited], manifest={rel}) != ([], []):
            st.append('an untouched existing record is reported')
    global QUICK
    was, QUICK = QUICK, 2000
    ql = ['OK   a', 'FAIL g verify x.nex (got 1)']
    if _quick_soft(1, ql, 1) != 0 or not ql[1].startswith('NOTE g verify') or ql[0] != 'OK   a':
        st.append('--quick: an output difference is not a NOTE')
    QUICK = None
    if _quick_soft(1, ['FAIL x'], 0) != 1:
        st.append('a full run softens a failure')
    QUICK = was
    print('%-4s tools: stale stamps - a new record edited after its verified stamp FAILS doccheck (a blocked one WARNs), prose edits and '
          'untouched records do not, no stamp warns; a --quick run notes output differences and a full run fails them%s' % (
              'OK' if not st else 'FAIL', part_why(st, st[:3])))
    bad = list(bad) + st
    nc = []                                    # doccheck.negatives_contract on made-up engine sources
    srcs = {'good': 'from . import runchecks\ndef auto():\n    runchecks.negatives(runchecks.RUN, {"a": True})\n',
            'named': 'from .runchecks import negatives\ndef auto():\n    negatives([], {"a": None})\n',
            'via_own': 'from . import via_own_verify\n', 'via_own_verify': 'def v():\n    runchecks.negatives([], {})\n',
            'bad': 'def auto():\n    run_negatives()\n    runchecks.measured([], "negative controls", 3)\n',
            'old': 'def auto():\n    pass\n'}
    recs = [{'engine': 'via_own', 'own_modules': ['via_own', 'via_own_verify']}]
    f_, w_ = doccheck.negatives_contract(['good', 'named', 'via_own', 'bad', 'old'], {'old'}, recs, srcs.get)
    if sorted(x for v in f_.values() for x in v) != ['nexclash/bad.py'] or len(w_) != 1:
        nc.append('negatives contract: %s' % dict(f_))
    f_, _ = doccheck.negatives_contract(['good'], {'good', 'gone'}, [], srcs.get)
    if sorted(x for v in f_.values() for x in v) != ['gone', 'good']:
        nc.append('negatives contract: a passing or missing NEG_LEGACY entry is not reported: %s' % dict(f_))
    print('%-4s tools: negatives contract - a new engine must count its negative controls with runchecks.negatives '
          '(in its module or an own module), NEG_LEGACY engines warn, stale NEG_LEGACY entries fail%s' % (
              'OK' if not nc else 'FAIL', part_why(nc, nc[:3])))
    bad = list(bad) + nc
    sb = tape_stage_check()
    print('%-4s tools: tape sets in selftest - every set staged MD5-checked, a shared file once, --tape per set in order, '
          'a wrong MD5 or a missing file refused, a "missing" file skips its set%s' % (
              'OK' if not sb else 'FAIL', part_why(sb, sb[:3])))
    bad = list(bad) + sb
    vb = verification_selfcheck()
    print('%-4s tools: check status at the stamp / PRF1 boundary (checker exception, partial, no coverage, unmodelled '
          'ROM, missing run -> INCOMPLETE; fault, boot -> FAIL; pin, last frame -> complete)%s' % (
              'OK' if not vb else 'FAIL', part_why(vb, vb[:3])))
    bad = list(bad) + vb
    cb = coverage_stamp_check()
    print('%-4s tools: empty evidence (no rows, states or cases) = not measured: no stamp, qualified PRF1; not applicable '
          'stays distinct and does not block%s' % ('OK' if not cb else 'FAIL', part_why(cb, cb[:3])))
    bad = list(bad) + cb
    vg = visible_gate_check()
    print('%-4s tools: visible colour cells - a new game (order >= 440) gets no verified stamp without a passing report '
          '(missing, zero cells, figure cells, original 0 without reason); older records unaffected%s' % (
              'OK' if not vg else 'FAIL', part_why(vg, vg[:3])))
    bad = list(bad) + vg
    from nexclash import rzx as _rzx
    rb = _rzx.selfcheck()
    print('%-4s tools: survey keeps the recorder\'s episode snapshots and strips only emulator autosaves%s' % (
        'OK' if not rb else 'FAIL', part_why(rb, rb[:3])))
    bad = list(bad) + rb
    from nexclash import buildcore as _bc
    pb = _bc.plain_selfcheck()
    print('%-4s tools: a plain build is booted and held against its snapshot (a changed byte and a changed start are seen); convert drops '
          'an emulator\'s autosaves from a recording%s' % ('OK' if not pb else 'FAIL', part_why(pb, pb[:3])))
    bad = list(bad) + pb
    from nexclash import chunkverify as _cv
    cvb = _cv.selfcheck()
    print('%-4s tools: chunkverify plans every frame once (lead-ins at most WARM) and merges chunks: sums, high-water '
          'marks, capped examples and states, the engine\'s own sums%s' % ('OK' if not cvb else 'FAIL', part_why(cvb, cvb[:3])))
    bad = list(bad) + cvb
    from nexclash import bank128 as _b128
    bkb = _b128.selfcheck()
    print('%-4s tools: bank128 reads bankN:0xADDR addresses, flags 0xC000+ entries without a bank on 128K, sees a snapshot saved '
          'mid bank swap and a 7FFD bit 3 screen double buffer, reads the screen on show%s' % (
              'OK' if not bkb else 'FAIL', part_why(bkb, bkb[:3])))
    bad = list(bad) + bkb
    from nexclash import hookdiff as _hd
    hdb = side.call(_hd.selfcheck)
    print('%-4s tools: hookdiff on a made-up game, no recording: a do-nothing build and the fixed hook pass; the hook that hides '
          'the figure under a box and the one that draws it upright in a turned world fail, the turning table writer found '
          'UNPROVEN and run through its room routine; a build that enters the game past a key wait is met there%s' % (
              'OK' if not hdb else 'FAIL', part_why(hdb, hdb[:3])))
    bad = list(bad) + hdb
    import deadcheck                            # registers a hook gives back changed (tools/deadcheck.py)
    ddb = side.call(deadcheck.selfcheck)
    print('%-4s tools: deadcheck on a made-up game: the hook that loses IX, which the loop reads, is a fault; one that leaves BC '
          'changed, loaded anew before any read, passes%s' % ('OK' if not ddb else 'FAIL', part_why(ddb, ddb[:3])))
    bad = list(bad) + ddb
    from nexclash import liveness as _lv        # which registers a game still reads behind an address, from its code
    lvb = side.call(_lv.selfcheck)
    print('%-4s tools: liveness, every instruction against the simulator; made-up programs: a read behind a rare branch, a flag after two jumps, '
          'in the caller\'s caller, through EXX, a computed jump, a changed operand and a handler that saves nothing are found, their good twins '
          'are dead%s' % ('OK' if not lvb else 'FAIL', part_why(lvb, lvb[:3])))
    bad = list(bad) + lvb
    from nexclash import windowcheck as _wc
    wcb = _wc.selfcheck()
    print('%-4s tools: windowcheck on a made-up game whose window covers half a figure: the build that clips the sprite to the kept half '
          'passes, the one that leaves it and the one that hides it all fail, a run with no window is NOT REACHED%s' % (
              'OK' if not wcb else 'FAIL', part_why(wcb, wcb[:3])))
    from nexclash import standcheck as _stc
    stb = side.call(_stc.selfcheck)
    print('%-4s tools: standcheck (sprites left on, or wrongly off) on the same made-up box: quiet on the build that clips, each fault of the '
          'other two found from the original\'s screen alone; a warning until its day, never a stop for a released game%s' % (
              'OK' if not stb else 'FAIL', part_why(stb, stb[:3])))
    wcb = wcb + stb
    from nexclash import beamcheck as _bc
    bcb = _bc.selfcheck()
    print('%-4s tools: beamcheck on a made-up figure of two parts: set together it passes; its second part set after or in the beam, or '
          'left on a new room, fails; an original as slow is no fault%s' % ('OK' if not bcb else 'FAIL', part_why(bcb, bcb[:2])))
    bad = list(bad) + wcb + bcb
    from nexclash import figkit as _fk
    fkb = side.call(_fk.selfcheck)
    print('%-4s tools: figkit contract tests T1-T9 on a made-up game: a model figure kit passes each (hide, depth, solid, '
          'clip, outline, set-up, upload, R/IFF, cost) and each negative fails; hookdiff agrees on clip and set-up%s' % (
              'OK' if not fkb else 'FAIL', part_why(fkb, fkb[:3])))
    bad = list(bad) + fkb
    from nexclash import joystick as _joy
    jyb = _joy.selfcheck()
    print('%-4s tools: joystick option on made-up games: the stub sets joystick 1 (Sinclair / Cursor / keys by core) with '
          '50 Hz in one write, a QAOP patch passes joystick to keys with R and flags kept; wrong bit, missing site, R off '
          'and a wrong mode are caught%s' % ('OK' if not jyb else 'FAIL', part_why(jyb, jyb[:3])))
    bad = list(bad) + jyb
    from nexclash import mouse as _mouse
    mob = _mouse.selfcheck()
    print('%-4s tools: mouse option on made-up programs: a still or missing mouse changes no byte, register, flag or R; steps, walls, scales and '
          'buttons as asked, a fast move not lost; a used place, overlapping sites, a jump in a site and a wrong byte refused%s' % (
              'OK' if not mob else 'FAIL', part_why(mob, mob[:3])))
    bad = list(bad) + mob
    from nexclash import lightgun as _lightgun
    lgb = _lightgun.selfcheck()
    print('%-4s tools: light gun aiming on made-up programs: with both aims off every read is the program\'s own; on, each gun\'s trigger and light, '
          'the sight\'s steps, walls and click, the button as a key; wrong lines and a stop inside a read refused; 128K: both ROMs, every bank, both screens, an interrupt at every step%s' % (
              'OK' if not lgb else 'FAIL', part_why(lgb, lgb[:3])))
    bad = list(bad) + lgb
    from nexclash import artfiles as _artfiles
    arb = _artfiles.selfcheck()
    print('%-4s tools: art files on a made-up program: load by name, the next file picked, a file not on the card, a damaged one, a save and a '
          'refused save%s' % ('OK' if not arb else 'FAIL', part_why(arb, arb[:3])))
    bad = list(bad) + arb
    from nexclash import joyauto as _joyauto
    jab = side.call(_joyauto.selfcheck)
    print('%-4s tools: joystick for new games on made-up data: Kempston reads and menu words found, the route from the '
          'keys, the option made from a finished .nex, released games left alone, the pre-check notice; look-alike bytes, '
          'half a pair of keys and measured-only keys are not taken%s' % ('OK' if not jab else 'FAIL', part_why(jab, jab[:3])))
    bad = list(bad) + jab
    from nexclash import survey as _survey
    hb = side.call(_survey.selfcheck)
    print('%-4s tools: survey on a snapshot from hardware it cannot model (Pentagon, +3) or a cut-short one: a one-line '
          '"not supported" result in survey.md / survey.json, no traceback%s' % (
              'OK' if not hb else 'FAIL', part_why(hb, hb[:3])))
    bad = list(bad) + hb
    from nexclash import codescan as _cs, pokecheck as _pk, memscan as _ms, build as _bd
    from nexclash import nextmodel as _nm
    cb = _cs.selfcheck() + _pk.selfcheck() + _nm.selfcheck()
    rd, wr = bytearray(65536), bytearray(65536)
    rd[0x5B00:0x9000] = b'\x01' * (0x9000 - 0x5B00)
    wr[0x9000 + 100] = 1
    if _bd.untouched_span(rd, wr) != 0x9000 + 101 or _bd.untouched_span(rd, wr, length=0x40000) is not None:
        cb.append('build.untouched_span: %r' % _bd.untouched_span(rd, wr))
    cb += _plain_keeps_5b00(_bd)
    cb += _plain_from_decisions(_bd)
    try:
        xr = _ms.expand_ranges(['0xBF00-0xC0FF', 'bank3:0xC000-0xC0FF'], True)
        if xr[:2] != ['0xBF00-0xBFFF', 'bank0:0xC000-0xC0FF'] or len(xr) != 10 or _ms.expand_ranges(['0xBF00-0xC0FF'], False) != ['0xBF00-0xC0FF']:
            cb.append('memscan.expand_ranges: %r' % xr)
        _ms.expand_ranges(['0xC000'], True)
        cb.append('memscan.expand_ranges took a range with no end')
    except ValueError as e:
        if 'LO-HI' not in str(e):
            cb.append('memscan: unclear range message %s' % e)
    print('%-4s tools: code signatures (routine roles, refs by kind, R use, stack unwinds, beam-chase delays, self-modifying '
          'writes), the POKE check, a tail placed on bytes the recording never touched, bytes read in 0x5B00-0x5BFF kept after '
          'NEXLOAD, the same plain tail rebuilt from stored decisions, plain 128K scan ranges, the start registers of the model%s' % (
              'OK' if not cb else 'FAIL', part_why(cb, cb[:3])))
    bad = list(bad) + cb
    from nexclash import surveyclash as _sc
    cl = _sc.selfcheck() + ['planted wrong tracker passed: %s' % x for x in _sc.planted()]
    print('%-4s tools: survey clash measure - a figure repainting scenery counts, whole-cell moves and monochrome read zero, '
          'wrong trackers fail%s' % ('OK' if not cl else 'FAIL', part_why(cl, cl[:3])))
    bad = list(bad) + cl
    ql = []
    for name, what in (('pictables', 'picture lists found by their sizes'), ('startkeys', 'press, release, press again, a second menu'),
                       ('quicklook', 'dis and cut')):
        r = side.run([sys.executable, '-m', 'nexclash.' + name, '--selfcheck'], cwd=HERE)
        ql += [] if r.returncode == 0 else ['%s (%s)' % (name, what)]
    print('%-4s tools: picture lists, start keys, dis / cut: made-up games, planted faults found%s' % ('OK' if not ql else 'FAIL', part_why(ql)))
    bad = list(bad) + ql
    from nexclash import caseselect
    sb2 = caseselect.selfcheck()
    print('%-4s tools: case selection - failed cases, samples and the full set give each case the same phase and injections%s' % (
        'OK' if not sb2 else 'FAIL', part_why(sb2, sb2[:3])))
    bad = list(bad) + sb2
    sdb = side.call(sidecheck.sdsave_check) + side.call(sidecheck.sdhw_check)
    print('%-4s tools: SD save module - tape SAVE / LOAD to a .TAP on the card, printing to .TXT and COPY to .PBM, every disk call in the hardware-proven '
          'layout, broken builds fail, the hardware test passes on the model (docs/SDSAVE.md)%s' % ('OK' if not sdb else 'FAIL', part_why(sdb, sdb[:3])))
    bad = list(bad) + sdb
    fo = _survey.fanout_check()
    print('%-4s tools: survey fan-out calls every tracker hook with the same arguments in the same order%s' % (
        'OK' if not fo else 'FAIL', part_why(fo, fo[:3])))
    bad = list(bad) + fo
    import collections as _co, itertools as _it
    _tie = {a: 100 for a in (40000, 38000, 39000, 36000)}
    _got = {tuple(_survey.rank_routines(_co.Counter({r: _tie[r] for r in o}), _co.Counter({'top': 100, 'ISR': 100})))
            for o in _it.permutations(_tie)}
    rk = [] if len(_got) == 1 and list(_got)[0] == (36000, 38000, 39000, 40000, 'ISR', 'top') else ['tied routines ranked by input order']
    print('%-4s tools: survey ranks routines with equal screen bytes by address, whatever order they arrive in%s' % (
        'OK' if not rk else 'FAIL', part_why(rk, rk[:3])))
    bad = list(bad) + rk
    from nexclash import gate as _gate
    gb = _gate.selfcheck()
    print('%-4s tools: gate on a made-up snapshot and recording - pixel writes from RAM pass, none rejects (no moving figures, no RAM '
          'plotter), Pentagon header = the survey refusal%s' % ('OK' if not gb else 'FAIL', part_why(gb, gb[:3])))
    bad = list(bad) + gb
    global _PUSH
    keep, _PUSH = _PUSH, False                  # the no-push-access gate (Dean 2026-10-21)
    try:
        g = [contributor_gate(f, n) is None for f, n in (
            ({'--affected'}, None), (set(), None), ({'--full'}, None), ({'--game', '--verify'}, 'chuckie_egg'),
            ({'--canary', '--affected'}, None), ({'--canary'}, None), ({'--tools'}, None), ({'--plan'}, None),
            ({'--game', '--verify', '--stamp'}, 'no_such_record_selftest'))]
    finally:
        _PUSH = keep
    gate_ok = g == [False] * 5 + [True] * 4
    print('%-4s tools: no-push-access gate (refuses other games, allows --canary / own new game)' % ('OK' if gate_ok else 'FAIL'))
    bad = list(bad) + ([] if gate_ok else ['contributor_gate'])
    cbad = coloursheet_check()
    from nexclash import recolour as rc
    rbad = rc.selfcheck()
    print('%-4s tools: recolour .nex offsets / splice / refusals on a synthetic .nex%s' % (
        'OK' if not rbad else 'FAIL', part_why(rbad)))
    cbad += len(rbad)
    from nexclash import paint                  # the shared painter (refactor plan 19-22, docs/COLOURS.md)
    pbad = paint.selfcheck()
    print('%-4s tools: paint - regions closed off by drawn lines, neck split, no straight cut, head guess, labels '
          'carried to a mirrored frame, sheet read-back, row-band control flagged%s' % (
              'OK' if not pbad else 'FAIL', part_why(pbad, pbad[:3])))
    cbad += len(pbad)
    from nexclash import z80n
    zbad = z80n.selfcheck()
    print('%-4s tools: z80n - every Z80N instruction against worked results (core 3.02.05 / guide r3), ED B6 as LDIRX '
          'outside strict mode (boards)%s' % (
        'OK' if not zbad else 'FAIL', part_why(zbad, zbad[:3])))
    cbad += len(zbad)
    import importlib.util                       # nxsuite result intake (tools/hwtests/intake.py): made-up files
    in_spec = importlib.util.spec_from_file_location('nxsuite_intake', os.path.join(HERE, 'tools', 'hwtests', 'intake.py'))
    intake = importlib.util.module_from_spec(in_spec)
    in_spec.loader.exec_module(intake)
    ibad = intake.selfcheck()
    print('%-4s tools: nxsuite intake - good file, truncated / no END / unknown test id / unknown status / CR / damaged '
          'byte refused, a FAIL disproved, one file per board + core, --compare; control: CRC off accepts the damage%s' % (
              'OK' if not ibad else 'FAIL', part_why(ibad, str(ibad)[:200])))
    cbad += len(ibad)
    from nexclash import machine as mach         # 128K in the shared recorder / analyse (lesson recorder-128k-not-in-toolkit)
    m128 = mach.selfcheck()
    print('%-4s tools: 128K paths - the recorder pages a made-up 128K snapshot (banks 1, 3) and its recording replays '
          'in rzxplay to the same state, 128K frame length; analyse places the writes by bank; the TID verifier still '
          'refuses 128K; an engine\'s own machine class is taken%s' % (
              'OK' if not m128 else 'FAIL', part_why(m128, str(m128)[:200])))
    cbad += len(m128)
    from nexclash import beamlog, floatbus, reboot
    fbb = floatbus.selfcheck() + reboot.selfcheck() + beamlog.selfcheck()
    print('%-4s tools: the floating bus (fetch order on both machines, the ports, a wait for the beam ends with it and never without), the '
          'reboot trap (a RET to 0; not straight code, not an interrupt) and the beam log (ahead / behind, ports, interrupts)%s' % (
              'OK' if not fbb else 'FAIL', part_why(fbb, str(fbb)[:200])))
    cbad += len(fbb)
    from nexclash import hookpage
    hpbad = hookpage.selfcheck()
    print('%-4s tools: a hook page left over the ROM round a CALL of the game is found, the ROM mapped back passes' % (
        'OK' if not hpbad else 'FAIL'))
    cbad += hpbad
    from nexclash import longrec
    lrbad = side.call(longrec.selfcheck)
    print('%-4s tools: very long recordings on a made-up one - its parts are the recording, the scan over them answers as over the whole, a damaged '
          'part is made anew, the random sections follow the builds, episodes are played whole%s' % (
              'OK' if not lrbad else 'FAIL', part_why(lrbad, str(lrbad)[:200])))
    cbad += len(lrbad)
    from nexclash import designsim, playstate
    psbad = side.call(playstate.selfcheck)
    print('%-4s tools: a state in play goes into finished builds on made-up 48K and 128K games - registers and RAM as in the state, a wrong byte and a '
          'hook the state has not are told, a line without evidence is refused%s' % ('OK' if not psbad else 'FAIL', part_why(psbad, str(psbad)[:200])))
    dsbad = side.call(designsim.selfcheck)
    print('%-4s tools: the replay walker asks once at a stop, also when a frame ends inside an instruction of two fetches%s' % (
        'OK' if not dsbad else 'FAIL', part_why(dsbad, str(dsbad)[:200])))
    cbad += len(psbad) + len(dsbad)
    from nexclash import finproof
    fpbad = finproof.selfcheck()
    print('%-4s tools: finish proof (nexclash/finproof.py) on a made-up game: sites from a build, keys decoded from a '
          'recording replay its frames, windows reach both sites within the limits; controls: a changed state, script or '
          'digest list, a fallen counter, a lost check are caught; proof / recording / skip choice%s' % (
              'OK' if not fpbad else 'FAIL', part_why(fpbad, str(fpbad)[:200])))
    cbad += len(fpbad)
    rcbad = recordings_check()
    print('%-4s tools: recordings from $NEXCLASH_RECORDINGS (made-up game): staged from there when not in the reference '
          'folder, the reference folder first, a wrong MD5 refused, absent = not held (finish proof or a WARN skip)%s' % (
              'OK' if not rcbad else 'FAIL', part_why(rcbad)))
    cbad += len(rcbad)
    slbad = mach.saveload_selfcheck()
    if not mach.saveload_selfcheck(spoil=lambda m: m.sim.registers.__setitem__(mach.T, m.sim.registers[mach.T] + 1)):
        slbad.append('negative control (one T-state more after each load) passed')
    print('%-4s tools: Machine save -> load -> run = the uninterrupted run, 48K and 128K (a made-up program that halts, '
          'pages all eight banks, writes the AY and re-runs every frame exactly): every register, bank, port state, '
          'fetch count and port read; a halted save restores halted; control: one T-state off is caught%s' % (
              'OK' if not slbad else 'FAIL', part_why(slbad, str(slbad)[:200])))
    cbad += len(slbad)
    rpbad = mach.replay_selfcheck()
    if not mach.replay_selfcheck(spoil=lambda m: setattr(m, '_exact', (lambda f: lambda: (f()[0], m.sim.registers[mach.PC]))(m._exact))):
        rpbad.append('negative control (the frame-end HALT test on the next instruction, not the last run) passed')
    print('%-4s tools: Machine recording = its replay in rzxplay, 48K and 128K, frame for frame (registers, memory, '
          'fetches, port reads; frames that end halted, cut mid-code and just before an unexecuted HALT); control: the '
          'HALT test on the next instruction is caught%s' % ('OK' if not rpbad else 'FAIL', part_why(rpbad, str(rpbad)[:200])))
    cbad += len(rpbad)
    from nexclash import screentext             # `record` reads the screen text (made-up fonts and screens)
    tbad = side.call(screentext.selfcheck)
    print('%-4s tools: screen text - ROM / CHARS / RAM fonts, inverse and hidden cells, no text from graphics; prompt '
          'rules and control hints (ROM menu, any key, quoted keys, FIRE, yes / no, other-language words, key choices '
          'with no verb, tape wording with no key asked for and typed input stop, BASIC noted: each with a near miss); '
          'the recorder starts on the screen\'s key, presses the key asked for next to tape wording, nothing on a tape '
          'swap, ENTER / SPACE / 1 in order where no rule reads and no fixed key starts it, with no text records as '
          'before; one-line refusals%s' % (
              'OK' if not tbad else 'FAIL', part_why(tbad, str(tbad)[:300])))
    cbad += len(tbad)
    from nexclash import search                 # `python -m nexclash.search`: a made-up game, no game data
    sbad = side.call(search.selfcheck)
    print('%-4s tools: search recorder - weighted saved-state search to 4+ rooms as ONE replaying segment, '
          'record.json valid for records (tool by base names, declared cheats), dropped states freed, desync / failed '
          'check / unreached state are WARNINGs (exit 3), old side files cleared, pokes (wrong original or 128K bank '
          'refused), attract, seeds, stuck files%s' % (
              'OK' if not sbad else 'FAIL', part_why(sbad, str(sbad)[:300])))
    cbad += len(sbad)
    from nexclash import discover, screenread    # A0 discovery: made-up font, screens, prompts and game, no game data
    dsb = screenread.selfcheck() + side.call(discover.selfcheck)
    print('%-4s tools: discovery - own font found in memory (odd address, letters-only, inverse, bold, hidden rows), prompt rules with never-press words, a far room aimed at and reached (replay proves it), a dead address NOT REACHED%s' % ('OK' if not dsb else 'FAIL', part_why(dsb, str(dsb)[:300])))
    cbad += len(dsb)
    from nexclash import tape2snap              # `python -m nexclash.tape2snap`: made-up tapes, no game data
    tsb = side.call(tape2snap.selfcheck)
    print('%-4s tools: tape2snap - made-up tapes: loader + code = RUNNING (exit 0; tape left or cut = exit 3 unless --accept-tape-left), '
          'a GO TO loop, DI + JR $, a frozen or undrawn screen are never RUNNING, a wrong checksum / BASIC only / junk / unsupported '
          'first block / bad output name are a WARNING or a refusal, the format comes from the content, --time-cap stops the ladder%s' % (
              'OK' if not tsb else 'FAIL', part_why(tsb, str(tsb)[:300])))
    cbad += len(tsb)
    from nexclash import tapeclass              # `python -m nexclash.tapeclass`: made-up tapes, no game data
    tcb = side.call(tapeclass.selfcheck)
    print('%-4s tools: tapeclass - made-up tapes: one load = single-load, a screen reloaded or a short stub overlapped is not an overlay, '
          'CODE loads sharing one address range (3+) or data over RAM = level-overlay, 3+ BASIC programs over RAM = independent-parts, '
          'headerless data and a TZX block it cannot step over are reported, markers are only a lead, TAP and TZX agree%s' % (
              'OK' if not tcb else 'FAIL', part_why(tcb, str(tcb)[:300])))
    cbad += len(tcb)
    from nexclash import diskboot, foreign, formats, pulses, startstate      # `nexclash.py load`: made-up files of every type, no game data
    ldb = side.call(formats.selfcheck) + foreign.selfcheck() + startstate.selfcheck() + pulses.selfcheck() + diskboot.selfcheck()
    print('%-4s tools: load - each file type named by content, good files read and damaged ones refused in words; a +3 / Pentagon state is '
          'relabelled only when its run used nothing a 128K lacks (1FFD, TR-DOS, other ROM bytes, a recording out of sync: refused); archives, '
          'tapes and .sp / .slt end as a state with the code in it; a CSW gives its ROM blocks back or plays as recorded, generalised TZX data '
          'plays the same edges; the loader on a made-up disk of each kind runs to the game, a missing file, damaged sector, own sector code, '
          '+3DOS paging and a save are refused by name%s' % ('OK' if not ldb else 'FAIL', part_why(ldb, str(ldb)[:300])))
    cbad += len(ldb)
    depbad = dependency_rule_check()
    print('%-4s tools: dependency rule - no record depends on the launcher nexclash.py or a development-only module '
          '(records.DEV_ONLY), the build core buildcore.py and the engine table are dependencies of every record, the '
          'launcher holds only its command table, a planted development import is reported%s' % (
              'OK' if not depbad else 'FAIL', part_why(depbad, str(depbad)[:300])))
    cbad += len(depbad)
    if ci:
        trbad, trn = dispatch_planted_check(), 0
        ci_skipped.append('engine dispatch trace over the records snapshots (planted faults ran)')
    else:
        trbad, trn = dispatch_trace_check(src)
    print('%-4s tools: engine dispatch - engines.find traced for %d game(s) with a snapshot here: every module it runs or '
          'imports is a dependency of the record (detectors.py, records.DISPATCH_MODULES), no engine module is imported '
          'before one accepted; planted faults (an untracked module called / imported / imported by name, an engine module '
          'imported) are reported, the yolk128 layout copy equals dizzy6.layout%s' % (
              'OK' if not trbad else 'FAIL', trn, part_why(trbad, str(trbad)[:300])))
    cbad += len(trbad)
    dbad = record_dispatch_check()
    print('%-4s tools: nexclash.py record - the search recorder by default (its options, tool line starting '
          '"nexclash.py record"), --classic the first recorder, `auto` unchanged%s' % (
              'OK' if not dbad else 'FAIL', part_why(dbad, str(dbad)[:300])))
    cbad += len(dbad)
    kbad = dispatch_check_logic()
    print('%-4s tools: --dispatch-check judgements on made-up rows (an allowed overlap passes; an unlisted one, a reversed '
          'pair, a stale allow-list entry, a changed engine or via fail)%s' % (
              'OK' if not kbad else 'FAIL', part_why(kbad, str(kbad)[:300])))
    cbad += len(kbad)
    obad = order_optional_check()
    print('%-4s tools: record `order` optional - a record without one sorts after the numbered ones, the learning rules cover it '
          '(planted: no lessons fails learncheck and stage_close), mkrecord omits it%s' % (
              'OK' if not obad else 'FAIL', part_why(obad, str(obad)[:300])))
    cbad += len(obad)
    rgbad = register_check()
    print('%-4s tools: engines register by their sites table (docs/sites/<g>.json "register": true, no row): accepted when the only '
          'one, two accept nothing, a row wins, an unflagged table is not taken, machine +2 reads as 128K%s' % (
              'OK' if not rgbad else 'FAIL', part_why(rgbad, str(rgbad)[:300])))
    cbad += len(rgbad)
    mbad = z80_machines_check()
    print('%-4s tools: a made-up .z80 of every machine number, versions 2 and 3, reads as the 128K or 48K it is, banks and paging '
          'port with it (z80tonex.Z80Snapshot); a 128K one without a page is refused%s' % (
              'OK' if not mbad else 'FAIL', part_why(mbad, str(mbad)[:300])))
    cbad += len(mbad)
    sbad = snapshot_types_check()
    print('%-4s tools: a made-up .szx start state (48K and 128K) reads as its .z80 twin in the ROM path check and the hook '
          'spans (z80tonex.load_snapshot); the .z80 reader still refuses it, another file type is a clear error%s' % (
              'OK' if not sbad else 'FAIL', part_why(sbad, str(sbad)[:300])))
    cbad += len(sbad)
    gbad = dispatch_gate_check()
    print('%-4s tools: --affected / --full run the dispatch check first (a planted problem ends the run before any stamp; '
          'no reference folder: as before)%s' % ('OK' if not gbad else 'FAIL', part_why(gbad, str(gbad)[:300])))
    cbad += len(gbad)
    from nexclash import jnext                 # play checks: soak / pace / flicker / looksheet (docs/CHECKS.md)
    for name, jbad in side.call(jnext.selfcheck):
        print('%-4s tools: %s%s' % ('OK' if not jbad else 'FAIL', name, part_why(jbad, str(jbad)[:200])))
        cbad += len(jbad)
    from nexclash import nxcout                 # .nxc output: vendored packager + ZX0 pinned, metadata rules
    nbad = nxcout.selfcheck()
    print('%-4s tools: nxc - nexclash/nxc.py and tools/zx0 match their pins; PRF1, target, patch_by rules%s' % (
        'OK' if not nbad else 'FAIL', part_why(nbad, str(nbad)[:200])))
    cbad += len(nbad)
    from nexclash import newfeat                # the notes' "- New feature:" lines in the .nxc
    nbad = newfeat.selfcheck()
    print('%-4s tools: nxc - new features of the notes are told in the patch, a missing or too long one fails, none: same bytes%s' % (
        'OK' if not nbad else 'FAIL', part_why(nbad, str(nbad)[:200])))
    cbad += len(nbad)
    from nexclash import hooklib                # shared hook library for new engines (asm/lib; refactor plan 26)
    for name, hbad in side.call(hooklib.selfcheck):
        hbad = ci_known_open(hbad)
        print('%-4s tools: %s%s' % ('OK' if not hbad else 'FAIL', name, part_why(hbad, str(hbad)[:200])))
        cbad += len(hbad)
    from nexclash import bankednext             # the Next with its memory banks, for hooks that page
    kbad = bankednext.selfcheck()
    print('%-4s tools: banked Next model - a hook page at slot 0 keeps its variables, 7FFD and 1FFD put the ROM back in slots 0 and 1, a lock '
          'stops both; a ROM write, a page at two slots and code gone astray fail%s' % ('OK' if not kbad else 'FAIL', part_why(kbad, str(kbad)[:200])))
    cbad += len(kbad)
    from nexclash import steady                 # the option "No busy-scene slowdown" (asm/lib/hlib_steady.asm)
    for name, sbad in steady.selfcheck():
        print('%-4s tools: %s%s' % ('OK' if not sbad else 'FAIL', name, part_why(sbad, str(sbad)[:200])))
        cbad += len(sbad)
    from nexclash import recorded               # the player's keys from a recording (made-up replay)
    rbad = recorded.selfcheck()
    print('%-4s tools: recorded keys%s' % ('OK' if not rbad else 'FAIL', part_why(rbad, str(rbad)[:200])))
    cbad += len(rbad)
    from nexclash import looppace               # the pace of the original's own waiting loops from a recording
    lbad = side.call(looppace.selfcheck)
    print('%-4s tools: loop pace from a recording%s' % ('OK' if not lbad else 'FAIL', part_why(lbad, str(lbad)[:200])))
    cbad += len(lbad)
    from nexclash import saveblocks             # nothing of a build in a block the game loads or saves
    vbad = side.call(saveblocks.selfcheck)
    print('%-4s tools: the game\'s own load and save blocks%s' % ('OK' if not vbad else 'FAIL', part_why(vbad, str(vbad)[:200])))
    cbad += len(vbad)
    from nexclash import laterparts             # a start state that lacks parts the game loads later
    pbad = side.call(laterparts.selfcheck)
    print('%-4s tools: parts of a game loaded later%s' % ('OK' if not pbad else 'FAIL', part_why(pbad, str(pbad)[:300])))
    cbad += len(pbad)
    from nexclash import rom48                  # nothing of a build on a ROM byte a 48K reads
    mbad = side.call(rom48.selfcheck)
    print('%-4s tools: ROM reads of a 48K run%s' % ('OK' if not mbad else 'FAIL', part_why(mbad, str(mbad)[:200])))
    cbad += len(mbad)
    from nexclash import startshift             # start keys that reach play by luck of the frame
    kbad = side.call(startshift.selfcheck)
    print('%-4s tools: start keys shifted%s' % ('OK' if not kbad else 'FAIL', part_why(kbad, str(kbad)[:200])))
    cbad += len(kbad)
    from nexclash import glidecheck             # the shared smooth scrolling (asm/lib/glide.asm)
    for name, gbad in glidecheck.selfcheck():
        print('%-4s tools: %s%s' % ('OK' if not gbad else 'FAIL', name, part_why(gbad, str(gbad)[:200])))
        cbad += len(gbad)
    from nexclash import nxbreader              # the shared .nxb reader (asm/lib/nxb_reader.asm)
    for name, xbad in side.call(nxbreader.selfcheck):
        print('%-4s tools: %s%s' % ('OK' if not xbad else 'FAIL', name, part_why(xbad, str(xbad)[:200])))
        cbad += len(xbad)
    from nexclash import recipe_codecs          # recipe assets both ways (docs/formats/NXB.md "Recipes")
    rbad = recipe_codecs.selfcheck()
    print('%-4s tools: recipe codecs both ways (Layer 2 picture, 16-bit table, all 512 Next colours, an unchanged '
          'loading screen)%s' % ('OK' if not rbad else 'FAIL', part_why(rbad, str(rbad)[:200])))
    cbad += len(rbad)
    from nexclash import dma_check
    dbad = side.call(dma_check.selfcheck)
    print('%-4s tools: DMA policies, assembled hooks, functional model, negative controls and profiler%s' % (
        'OK' if not dbad else 'FAIL', part_why(dbad, str(dbad)[:300])))
    cbad += len(dbad)
    from nexclash import dma_simcheck
    sbad = side.call(dma_simcheck.selfcheck)
    print('%-4s tools: the simulator\'s zxnDMA (patterns, timing, pace, divergence; planted faults)%s' % (
        'OK' if not sbad else 'FAIL', part_why(sbad, str(sbad)[:300])))
    cbad += len(sbad)
    from nexclash import tailplace, survey as _sv, z80tonex as _zt   # tail restore fallback (patch.tail-restore)
    tpw = tempfile.mkdtemp(prefix='nexclash_tail_')
    tbad = tailplace.selfcheck(tpw)
    try:
        _zt.convert(os.path.join(tpw, 'tp_hard1.z80'), os.path.join(tpw, 'plain.nex'), quiet=True)
        tbad.append('the plain conversion placed a tail for SP 0xFFF0')
    except ValueError as e:
        tbad += [] if 'patch.tail-restore' in _sv.tail_hint(e, False) and not _sv.tail_hint(e, True) else ['survey hint']
    shutil.rmtree(tpw, ignore_errors=True)
    print('%-4s tools: tail restore - converter refuses SP 0xFFF0, place() restores 0x5B00 (boot = snapshot, IFF on/off), '
          'broken backup caught, converter\'s place byte-identical, no alt ROM refused, survey names the card%s' % (
              'OK' if not tbad else 'FAIL', part_why(tbad, str(tbad)[:300])))
    cbad += len(tbad)
    import importlib.util
    from nexclash import master_palette         # the palette standard (docs/COLOURS.md); off-standard games only warn
    mbad = master_palette.selfcheck()
    try:
        pc_spec = importlib.util.spec_from_file_location('palette_check', os.path.join(HERE, 'tools', 'palette_check.py'))
        pc = importlib.util.module_from_spec(pc_spec)
        pc_spec.loader.exec_module(pc)
        seen, off = pc.report(out=io.StringIO())
        mbad += [] if seen else ['palette_check found no palettes']
    except Exception as e:                      # the report never fails a build; a scanner that cannot run does
        mbad.append('palette_check: %r' % e)
        seen, off = 0, []
    print('%-4s tools: master palette - 256 standard colours match coloursheet.palette_rgb, forms, nearest; '
          'palette_check: %d palettes, %d warn (report only)%s' % (
              'OK' if not mbad else 'FAIL', seen, len(off), part_why(mbad, str(mbad)[:200])))
    cbad += len(mbad)
    rbad = [(n, i) for n, good, i in rom_data_check() + rom0_check() if not good]
    print('%-4s tools: rom paths - a ROM byte the build holds differently and the game reads as data fails; the IM 2 vector, a replaced '
          'instruction and rom_paths_known pass; a game that runs the 128K\'s ROM 0 needs a build that brings it%s' % ('OK' if not rbad else 'FAIL', part_why(rbad, str(rbad)[:400])))
    cbad += len(rbad)
    sbad = small_selfchecks()
    print('%-4s tools: checks that had no caller - pause menu pictures, the .nxb test vector, the floating-bus capture reader, '
          'pixel ownership, the knowledge lookups%s' % ('OK' if not sbad else 'FAIL', part_why(sbad, str(sbad)[:300])))
    cbad += len(sbad)
    cbad += len(side.close())                   # a piece started and never read is a failure
    rec = R.load('chuckie_egg')
    work = tempfile.mkdtemp(prefix='nexclash_tools_')
    if ci:                                      # the rest of this function replays Chuckie Egg from the reference folder
        ci_skipped.append('the reference block (Chuckie Egg replays, survey, rom paths ...), run plain --tools with the reference folder')
        return cbad + len(bad)
    d, why = stage(rec, src, work)
    if d is None:
        print('tools: Chuckie Egg reference not found (%s), nothing checked' % why)
        return 1 + cbad
    ez, er = os.path.join(d, 'chuckie_egg.z80'), os.path.join(d, 'chuckie_egg.rzx')
    checks_ = []

    def ok(name, cond, info=''):
        cond = bool(cond)                       # a falsy [] / 0 / None is a failure too, not only False
        checks_.append(cond)
        print('%-4s tools: %s%s' % ('OK' if cond else 'FAIL', name, part_why(not cond and [info], str(info)[:200])))

    from nexclash import rzx as rzxmod          # rzx extract: the start snapshot when a user sends only an RZX
    xo, xe = rzxmod.extract(er, os.path.join(work, 'extract.bin'))
    ok('rzx extract: Chuckie Egg RZX snapshot 0 = SZX, 11786 bytes, md5 a6c4560d', xe == 'szx'
       and md5(xo) == 'a6c4560df48533e690fffc23c747e489', (xe, md5(xo)))
    old = sys.stderr
    sys.stderr = io.StringIO()                  # SkoolKit's SZX warnings
    try:
        facts, warn = snapinfo.inspect(ez)
        txt = '\n'.join(v for k, v in facts)
        ok('inspect: 48K, IM 2, no loader warning', '48K' in txt and 'IM 2' in txt and not warn, (txt, warn))
        from skoolkit.snapshot import Snapshot, write_snapshot
        imem = snapinfo.addr_view(Snapshot.get(ez))
        imem[23755:23761] = [0, 10, 2, 0, 234, 13]  # 10 REM, retained BASIC loader
        for addr, value in ((23635, 23755), (23627, 23761), (0x9000, 0x8000)):
            imem[addr:addr + 2] = [value & 255, value >> 8]
        ipath = os.path.join(work, 'interrupt.z80')
        write_snapshot(ipath, imem[16384:], ['pc=56', 'sp=36864'], ['im=1'])
        inf, iwarn = snapinfo.inspect(ipath)
        ok('inspect: retained BASIC at IM 1 entry returning to RAM is not a running loader',
           any(k == 'Resume' and '0x8000' in v for k, v in inf) and not iwarn, (inf, iwarn))
        write_snapshot(ipath, imem[16384:], ['pc=4770', 'sp=36864'], ['im=1'])
        _, iwarn = snapinfo.inspect(ipath)
        ok('inspect: BASIC MAIN-EXEC still warns about a loader', any('loader snapshot' in w for w in iwarn), iwarn)
        imem[0x9000:0x9002] = [0xA2, 0x12]
        write_snapshot(ipath, imem[16384:], ['pc=56', 'sp=36864'], ['im=1'])
        _, iwarn = snapinfo.inspect(ipath)
        ok('inspect: IM 1 returning to ROM does not suppress a possible loader warning',
           any('loader snapshot' in w for w in iwarn), iwarn)
        _, r = isrinfo.isr(ez, [er], stop=150)
        ok('isr: handler 40092, no IX/IY reads', 40092 in r['entries'] and not any(r['reads_entry'].values()), r)
        # slot 0 'r' was SkoolKit's EI-test read of memory[prev_pc] at each acknowledge (rzxplay passes prev_pc 0:
        # every slot-0 read was of 0x0000 with the game in RAM); simrun drops that read since 2026-11-22 (#288)
        ok('isr: slots touched 3 r, 4 x, 5 r, 7 rw (slot 2 free for a hook page)',
           r['slots'] == {3: 'r', 4: 'x', 5: 'r', 7: 'rw'}, r['slots'])
        tracker = isrinfo.IsrTracker()
        tracker.on_read(0x6000, 0x9000, None)  # outside an interrupt
        tracker.cur = (0x8000, 0xFF00)
        tracker.on_read(0x9001, 0x9000, None)  # instruction operand
        tracker.on_read(0x6100, 0x9000, None)
        tracker.on_write(0x6200, 1, 0x9000, None)
        ok('isr: exact data footprint excludes non-ISR accesses and instruction bytes',
           tracker.reads == {0x6100} and tracker.writes == {0x6200} and
           bool(r['reads']) and bool(r['writes']), (tracker.reads, tracker.writes))
        _, r = memscan.scan(ez, [er], ranges=['0x5B00-0x5BFF', '0x4000-0x57FF'], stop=300)
        ok('scan RZX (300 frames): printer buffer 0x5B00-0x5BFF untouched, screen written',
           memscan.touched_count(r, '0x5B00-0x5BFF') == 0 and memscan.touched_count(r, '0x4000-0x57FF') > 0, r['ranges'])
        _, r = memscan.scan(ez, [er], ranges=['0x4000-0x57FF'], stop=300, writers=True)
        w = r['ranges']['0x4000-0x57FF']
        ok('scan --writers (300 frames): screen writers 43909 x141017, 43916 x42204, 42409, 40068; 3 readers',
           w['writers'].get(43909) == 141017 and w['writers'].get(43916) == 42204 and
           set(w['writers']) == {43909, 43916, 42409, 40068} and len(w['readers']) == 3, w)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tools', 'probes'))
        for name in sorted(PROBE_SMOKE):        # every kept probe's smoke test (learncheck checks the registry)
            PROBE_SMOKE[name](ez, er, ok)
        sp = memscan.rest_spans({100: 5, 104: 1, 120: 2, 200: 9}, {200})
        ok('scan --writers: writers outside the top 10 joined into routine spans (100-104 x6, 120 x2)',
           [s[:3] for s in sp] == [(100, 104, 6), (120, 120, 2)], sp)
        from nexclash import preview
        pv = os.path.join(work, 'preview.png')
        _, r = preview.preview(ez, [er], pv, at=[400, 800], plots=[39500])
        g = r['groups']
        ok('preview: 2 shots, plotter 39500 in 4 caller groups (40385: 184 calls, 8832 bytes)',
           r['shots'] == [400, 800] and len(g) == 4 and g.get((39500, 40385), {}).get('calls') == 184 and
           g[(39500, 40385)]['bytes'] == 8832 and os.path.getsize(pv) > 1000, g)
        from unittest.mock import patch
        fast_png, slow_png = os.path.join(work, 'frame_fast.png'), os.path.join(work, 'frame_python.png')
        _, fast_frames = preview.preview(ez, [er], fast_png, at=[400, 800], buffer=(0x5B00, 32, 128))
        with patch('skoolkit.rzxplay.CSimulator', None):
            _, slow_frames = preview.preview(ez, [er], slow_png, at=[400, 800], buffer=(0x5B00, 32, 128))
        ok('preview: frame-only C/Python capture identical (autosave RZX, ULA and buffer)',
           fast_frames == slow_frames and md5(fast_png) == md5(slow_png), (fast_frames, slow_frames))
        _, r = drawcost.cost(ez, 39500, [er], stop=1500)
        ok('cost plotter 39500 (1500 frames): 1402 calls, median 19535 T',
           r['calls'] == 1402 and r['median'] == 19535, r)
        for name, cond, info in nxcout.chuckie_check(ez, work, NEXCLASH, sys.executable):
            ok(name, cond, info)                # default output GAME.nxc = the --nex sprite build when applied
        from nexclash import nxb                # a picture pack's INF1 key on that .nxc (docs/formats/NXB.md)
        cpa = os.path.join(work, 'nxc_default', os.path.splitext(os.path.basename(ez))[0] + '.nxc')
        ib = nxb.inf1_check(open(cpa, 'rb').read(), open(ez, 'rb').read()) if os.path.exists(cpa) else ['no .nxc']
        ok('nxb: INF1 nxb=<game_id> <fits> <choice> <bank>:<offset> after every menu key, read back, nothing the patch '
           'gives changed, set again in place, past 252 bytes and malformed values refused', not ib, ib)
        for x in nxcout.multi_check(src, work, NEXCLASH, sys.executable, stage) + \
                nxcout.proof_check(src, work, NEXCLASH, sys.executable, stage):
            if x[0] == 'SKIP':
                print('SKIP tools: %s' % x[1])
            else:
                ok(*x)                          # every variant / toggle packaged and read back; PRF1 keeps open checks
        live = jnext.live_check(ez, work)       # JNext + card ($NEXCLASH_JNEXT_CARD) present
        if live:
            ok(*live)
        else:
            print('SKIP tools: play checks in JNext (no jnext or no $NEXCLASH_JNEXT_CARD)')
        from nexclash import survey
        from types import SimpleNamespace
        flags = bytearray(0x10000)
        flags[0xD9D5] = memscan.EXEC
        flags[0xE37D] = memscan.READ
        ok('survey: nearby 48K upper RAM execution counts, data reads and ambiguous 128K banks do not',
           survey._code_ran_near(flags, 0xD9DB, False) and not survey._code_ran_near(flags, 0xE37D, False)
           and not survey._code_ran_near(flags, 0xD9DB, True), '48K figure call at D9DB')
        tracker = survey.PlotTracker()
        memory, registers = [0] * 65536, [0] * 29
        memory[0x8000:0x8003] = [0xCD, 0, 0x81]
        memory[0x8100:0x8103] = [0xCD, 0, 0x82]
        tracker.on_sim(SimpleNamespace(memory=memory, registers=registers))
        for pc, sp in ((0x8000, 0xFF00), (0x8100, 0xFEFE), (0x8200, 0xFEFC)):
            registers[12] = sp
            tracker.before(pc)
        tracker.on_write(0x4000, 1, 0x8200, memory)
        registers[12] = 0xFEFE
        tracker.before(0x8103)
        tracker.on_write(0x4001, 1, 0x8103, memory)
        ok('survey: entry CALL tracked; nested and outer writes attributed separately',
           tracker.calls[0x8200][0x8100] == 1 and tracker.parents[0x8200][0x8100] == 1 and
           tracker.pix[0x8200] == 1 and tracker.pix[0x8100] == 1,
           (dict(tracker.calls[0x8200]), dict(tracker.pix)))
        # a 128K game that shows the shadow screen from the start keeps its own code and data in bank 5 from 0x4000
        # (La Abadia del Crimen): writes there are not screen writes until the normal screen has been shown
        class _Paged(list):
            o7ffd = 0x1F                                            # bank 7 paged at 0xC000 and shown
        pm = _Paged([0] * 65536)
        st = survey.PlotTracker()
        st.on_sim(SimpleNamespace(memory=pm, registers=[0] * 29))
        st.on_write(0x4000, 1, 0x8000, pm)                          # the game's own data: not a pixel
        st.on_write(0xC000, 1, 0x8000, pm)                          # the shown screen, bank 7
        pix_shadow = sum(st.pix.values())
        pm.o7ffd = 0x17                                             # the normal screen shown
        st.on_write(0x4001, 1, 0x8000, pm)
        gt = _gate.Gate()
        pm.o7ffd = 0x1F
        gt.on_write(0x4000, 1, 0x8000, pm)
        gt.on_write(0xC000, 1, 0x8000, pm)
        g_shadow = sum(gt.pixframe.values())
        pm.o7ffd = 0x17
        gt.on_write(0x4001, 1, 0x8000, pm)
        ok('survey and gate: with the shadow screen shown from the start, 0x4000 writes are the game\'s data, bank 7\'s '
           'are the screen; once the normal screen is shown 0x4000 counts again',
           pix_shadow == 1 and sum(st.pix.values()) == 2 and g_shadow == 1 and sum(gt.pixframe.values()) == 2,
           (pix_shadow, dict(st.pix), g_shadow, dict(gt.pixframe)))
        smd, r = survey.survey(ez, [er], os.path.join(work, 'survey'), stop=600, log=lambda m: None, full=True)
        rt = {x['routine']: x for x in r['routines']}
        ok('survey.md lists the shared lessons that fit the measured facts (docs/kb/lessons)',
           '## Shared lessons that fit (draw one-routine, interrupts on, machine 48K)' in smd and smd.count('- lesson.') == 10,
           [l for l in smd.splitlines() if 'lesson' in l][:3])
        ok('survey (600 frames): engine chuckie, plain boot OK, 43899 x1059 calls on top, 40000 x814 from 6 callers at 665 T',
           r['engine'] == 'chuckie' and r['plain']['boot'].startswith('OK') and r['routines'][0]['routine'] == 43899 and
           rt[43899]['calls'] == 1059 and rt.get(40000, {}).get('calls') == 814 and
           len(rt[40000]['callers_seen']) == 6 and rt[40000]['T_median'] == 665, r['routines'][:2])
        from nexclash import surveypred, kb as _kb  # measured predicates (STANDARD 5): conservative, cut-short replay
        pv = {x['predicate']: x['value'] for x in r.get('predicates', [])}
        m = r.get('measured', {})
        ok('survey predicates (600 frames): LD A,R in RAM 3 / 3 and run at 45394 -> R unknown; ISR slots 3-7, '
           'not whole -> slot unknown; 3043 attribute writes -> unknown; kb entry keeps them',
           pv == dict.fromkeys(surveypred.MEASURED, 'unknown') and m.get('ld_a_r_in_ram') == [3, 3] and
           m.get('ld_a_r_run') == {'45394': 1} and sorted(m.get('isr_slots', {})) == ['3', '4', '5', '6', '7'] and
           m.get('attr_writes') == 3043 and m.get('whole') is False and not surveypred.selfcheck() and
           _kb.from_survey(r).get('predicates') == r.get('predicates'), (m, pv, surveypred.selfcheck()))
        # survey: the suitability warning, the printer buffer line (blind build test, 2026-12)
        fa = survey.figure_activity
        moving = {f: 40 for f in range(0, 3000, 2)}                  # a figure redrawn every other frame
        bursts = {f: 2000 for f in range(0, 3000, 500)}              # a picture every 10 s ...
        bursts.update({f: 8 for f in range(3, 3000, 7)})             # ... and typed letters between
        ok('survey: moving figures - redrawn through most seconds = likely; pictures in bursts + typed letters = none '
           'seen (a WARNING to look, in a recording only); short or half-idle = unclear; Chuckie Egg = likely',
           fa(moving, 3000)['verdict'] == 'likely' and fa(bursts, 3000)['verdict'] == 'none seen' and
           fa(bursts, 600)['verdict'] == 'unclear' and fa({f: 40 for f in range(0, 900, 2)}, 3000)['verdict'] == 'unclear' and
           'WARNING' in survey.figure_line(fa(bursts, 3000), 0.6, True) and
           'WARNING' not in survey.figure_line(fa(bursts, 3000), 0.6, False) and
           r['findings']['figures']['verdict'] == 'likely' and '- Moving figures: likely' in smd,
           (fa(moving, 3000), fa(bursts, 3000), r['findings'].get('figures')))
        from nexclash import memscan as _ms
        pbs = _ms.Scanner()
        pbs.on_read(0x5B10, 30000, None)                             # read first: the snapshot's byte is relied on
        pbs.on_write(0x5B20, 0, 30000, None)
        pbs.on_read(0x5B20, 30003, None)                             # written first: the game's own value
        pj = {}
        pl = survey.memory_notes(pbs, 100, 100, True, pj)
        ok('survey: printer buffer line - a byte read before it is written warns (NEXLOAD, keep_printer_buffer, no tail '
           'at 0x5B00), --stop is named as the limit of "untouched"; Chuckie Egg does not touch it',
           pj['printer_buffer'] == {'read': 2, 'written': 1, 'executed': 0, 'read_before_write': 1, 'first': 0x5B10} and
           'keep_printer_buffer' in pl[1] and '--stop 100' in pl[0] and
           r['printer_buffer']['read'] == 0 and '- Printer buffer 0x5B00-0x5BFF: not touched' in smd, (pj, r.get('printer_buffer')))

        # survey findings, routine fingerprints, the research database (nexclash/kb.py) and result reuse
        from nexclash import kb
        fd, said = r.get('findings', {}), []
        ok('survey findings: 43899 draws most pixels and its data source is found, interrupts on; every RAM routine fingerprinted',
           fd.get('model', '').startswith('one routine draws most pixels') and '43899' in fd.get('sources', {}) and fd.get('pacing') == 'interrupts on' and
           fd.get('interrupts_accepted', 0) > 500 and
           all(x.get('fingerprint', {}).get('n') for x in r['routines'] if isinstance(x['routine'], int) and x['routine'] >= 0x4000),
           fd)
        _, r2 = survey.survey(ez, [er], os.path.join(work, 'survey'), stop=600, log=said.append, full=True)
        ok('survey: same snapshot, recording and arguments -> the stored result is reused, --fresh / other arguments run again',
           r2 == json.load(open(os.path.join(work, 'survey', 'survey.json'))) and any('reusing' in m for m in said) and
           r2['inputs']['args'][0] == 600, said[:1])
        code = [0x21, 0x00, 0x60, 0x06, 0x08, 0x7E, 0xAE, 0x77, 0x23, 0x10, 0xFA, 0x3A, 0x34, 0x12, 0xB7, 0xC8, 0x3C, 0xC9]
        m1, m2 = [0] * 65536, [0] * 65536
        m1[0x8000:0x8000 + len(code)] = code
        moved = list(code)
        moved[1:3], moved[12:14] = [0x40, 0x7A], [0x99, 0x88]            # other table, other variable
        m2[0x9123:0x9123 + len(code)] = moved
        f1, f2 = kb.fingerprint(m1, 0x8000), kb.fingerprint(m2, 0x9123)
        other = kb.fingerprint(r2 and __import__('skoolkit.snapshot', fromlist=['Snapshot']).Snapshot.get(ez).memory[0:65536], 43899)
        ok('kb fingerprint: the same routine at another address with other operands matches (1.0), another routine does not; '
           'no game bytes stored',
           f1['full'] == f2['full'] and kb.similarity(f1, f2) == 1.0 and kb.similarity(f1, other) < 0.5 and f1['n'] == 12 and
           set(f1) == {'n', 'full', 'win'}, (f1, other['n']))
        e = kb.from_survey(r2, {'title': 'kept', 'routines': [{'routine': 43899, 'role': 'hand-written'}]})
        ok('kb entry from a survey: facts copied, hand-written title and role kept, hardware lookup answers (FRAMES, Kempston)',
           e['title'] == 'kept' and e['pacing'] == 'interrupts on' and e['inputs'] == r2['inputs'] and
           next(x for x in e['routines'] if x['routine'] == 43899)['role'] == 'hand-written' and
           any('FRAMES' in x for x in kb.hw(['5C78'])) and any('Kempston' in x for x in kb.hw(['1f', 'joystick'])) and
           not kb.hw(['no-such-thing']), e.get('routines', [])[:1])

        with patch('nexclash.engines.find', return_value=None), patch('nexclash.identify.identify', return_value={'engine': 'unknown'}):
            text, _ = survey.survey(ez, out=os.path.join(work, 'unknown_survey'), frames=1, log=lambda m: None)
        engine_text = text.split('## Engine\n', 1)[1].split('\n## ', 1)[0]
        ok('survey: unknown engine directs stage 1 rather than recommending auto',
           'Unknown: no detector' in engine_text and 'auto' not in engine_text, engine_text)

        rom_paths_check(src, ez, er, work, ok)
        altrom0_check(src, work, ok)
        rom128_check(src, work, ok)
        rom3_v210_check(src, work, ok)
        automap_off_check(src, work, ok)
    finally:
        sys.stderr = old
    shutil.rmtree(work, ignore_errors=True)
    return checks_.count(False) + len(bad) + cbad


def _ref_build(src, game, which):
    """-> (snapshot, {recording name: path}, the record's built .nex) from the reference folder, or None when
    a file is missing or its MD5 is not the record's (the check is then skipped, not failed)."""
    rec = R.load(game)
    base = os.path.dirname(rec['inputs']['snapshot']['path'])
    z80 = os.path.join(src, rec['inputs']['snapshot']['path'])
    rz = {r['name']: os.path.join(src, r['path']) for r in rec['inputs']['recordings']}
    o = rec['outputs'][which]
    nex = os.path.join(src, base, o['file'])
    for p in [z80, nex] + list(rz.values()):
        if not os.path.isfile(p):
            return None
    return (z80, rz, nex) if md5(nex) == o['md5'] else None


def _short_rzx(path, frames, cut_at, out):
    """`out`: the first `frames` frames of `path`, frame `cut_at` (1-based) without its port readings - a
    recording whose input runs out there, as one that ends early does."""
    import skoolkit.rzxplay as rp
    from nexclash import rzx as RZ
    ctx, _ = RZ._replay(path, stop=1)
    tr = ctx.simulator.tracer
    tr.frames = tr.frames[:tr.frame_index + frames]
    f = tr.frames[tr.frame_index + cut_at - 1]
    tr.frames[tr.frame_index + cut_at - 1] = type(f)(f.fetch_counter, f.start, f.start)
    rp.write_rzx(out, ctx, [])


def altrom0_check(src, work, ok):
    """An explicit patch.altrom0 fills alt ROM image 0 for both kinds of image-1 build (refactor plan 2): Chuckie Egg
    (Sinclair's ROM + hooks, altrom_whole) and Knight Tyme (its own complete image 1, altrom_low), each built with the
    new fill and altrom0 = 0x3500-0x3600, booted in the Next model: image 0 = the 128K ROM 0 + the build's bytes."""
    import copy
    from nexclash import chuckie, knight_tyme as kt, nextboot as nb, z80tonex as zt
    for game, mk in (('chuckie_egg', lambda z: chuckie.ChuckiePatch()),
                     ('knight_tyme', lambda z: (kt.use_game(z), kt.KnightTymePatch())[1])):
        rec = R.load(game)
        z80 = os.path.join(src, rec['inputs']['snapshot']['path'])
        if not os.path.isfile(z80) or md5(z80) != rec['inputs']['snapshot']['md5']:
            print('SKIP tools: alt image 0 on %s (reference snapshot not found)' % game)
            continue
        fill, zt.ALTROM_FILL = zt.ALTROM_FILL, 'whole'
        try:
            p = mk(z80)
            p.altrom0 = (0x3500, 0x3600)
            nex = os.path.join(work, 'img0_%s.nex' % game)
            zt.convert(z80, nex, quiet=True, patch=copy.deepcopy(p))
            st = nb.boot(nex, zt.Z80Snapshot(z80).pc, sysrom=nb.system_rom3()[0])
            want = bytearray(zt.rom128_0())
            want[0x3500:0x3600] = p.page[0x1500:0x1600]
            kind = 'Sinclair\'s ROM + hooks' if zt.altrom_whole(p) else 'its own complete image 1'
            ok('alt image 0: %s (%s) with altrom0 0x3500-0x3600 boots with image 0 = the 128K ROM 0 + its bytes'
               % (game, kind), zt.altrom0(p) == (0x3500, 0x3600) and bytes(st['alt'][0]) == bytes(want), zt.altrom0(p))
        finally:
            zt.ALTROM_FILL = fill


def rom128_check(src, work, ok):
    """A build may ask for the 128K's second ROM (patch.rom128 = True, z80tonex.whole_rom): a 128K game that reads ROM bytes as numbers past 0x0B51 needs
    it. Chuckie Egg built with the whole fill: without the wish its ROM bank is Sinclair's 48K one; with it only that bank is another, and booted in the
    Next model it reads the 128K's bytes outside its own, as nextboot.alt_image has them. Negative: the build without the wish is not taken for one.
    A build may also put bytes of its own anywhere into that ROM (patch.rom_bytes): only those differ. Negative: bytes past the ROM's end are refused."""
    import copy
    from nexclash import chuckie, nextboot as nb, z80tonex as zt
    rec = R.load('chuckie_egg')
    z80 = os.path.join(src, rec['inputs']['snapshot']['path'])
    if not os.path.isfile(z80) or md5(z80) != rec['inputs']['snapshot']['md5']:
        print('SKIP tools: the 128K\'s ROM on chuckie_egg (reference snapshot not found)')
        return
    fill, zt.ALTROM_FILL = zt.ALTROM_FILL, 'whole'
    try:
        made = {}
        part = bytes(range(1, 65))
        for wish in (False, True, 'bytes'):
            p = chuckie.ChuckiePatch()
            if wish is True:
                p.rom128 = True
            elif wish:
                p.rom_bytes = {0x0B40: part}
            nex = os.path.join(work, 'rom128_%s.nex' % wish)
            zt.convert(z80, nex, quiet=True, patch=copy.deepcopy(p))
            st = nb.boot(nex, zt.Z80Snapshot(z80).pc, sysrom=nb.system_rom3()[0])
            made[wish] = (nb.load_nex(nex)[0], bytes(st['alt'][1]), bytes(nb.alt_image(p)))
        lo, hi = chuckie.ChuckiePatch().altrom
        out = [a for a in range(0x4000) if not lo <= a < hi]
        old, new = bytes(zt.rom48()), zt.rom128_1()
        same = [b for b in made[True][0] if bytes(made[True][0][b]) != bytes(made[False][0][b])]
        ok('the 128K\'s ROM: a build that does not ask for it has Sinclair\'s 48K ROM in its bank, one that asks differs from it in that bank only',
           bytes(made[False][0][zt.ROM48_BANK]) == old and bytes(made[True][0][zt.ROM48_BANK]) == new and same == [zt.ROM48_BANK], same)
        ok('the 128K\'s ROM: chuckie_egg boots with it (0x0B52: %s), and as alt_image has it; negative: without the wish %s' % (
            made[True][1][0xB52:0xB56].hex(), made[False][1][0xB52:0xB56].hex()),
           all(made[True][1][a] == made[True][2][a] == new[a] for a in out) and all(made[False][1][a] == made[False][2][a] == old[a] for a in out)
           and any(made[False][1][a] != new[a] for a in out), None)
        want = old[:0x0B40] + part + old[0x0B40 + len(part):]
        ok('bytes of its own in the ROM: chuckie_egg boots with them and with the 48K ROM around them, as alt_image has it',
           not lo < 0x0B40 + len(part) <= hi and bytes(made['bytes'][0][zt.ROM48_BANK]) == want and
           all(made['bytes'][1][a] == made['bytes'][2][a] == want[a] for a in out), None)
        p = chuckie.ChuckiePatch()
        p.rom_bytes = {0x3FF0: part}
        try:
            zt.whole_rom(p)
            refused = False
        except ValueError:
            refused = True
        ok('bytes of its own in the ROM: negative: bytes past its end are refused', refused, None)
    finally:
        zt.ALTROM_FILL = fill


def automap_off_check(src, work, ok):
    """DivMMC automap off at start (z80tonex.automap_off, 2026-11-20): Chuckie Egg converted, then automap_off: the
    code at 0xDE00 of the entry bank and the header PC on it, idempotent, undone to the same bytes; booted with
    NextReg $0A as NextZXOS leaves it (0x11) it reaches the game with automap off, and the build without the code
    reaches it with automap still on (negative); a window that is not zero is refused."""
    import copy
    from nexclash import chuckie, nextboot as nb, z80tonex as zt
    rec = R.load('chuckie_egg')
    z80 = os.path.join(src, rec['inputs']['snapshot']['path'])
    if not os.path.isfile(z80) or md5(z80) != rec['inputs']['snapshot']['md5']:
        print('SKIP tools: automap off on chuckie_egg (reference snapshot not found)')
        return
    old_p, new_p = os.path.join(work, 'automap_old.nex'), os.path.join(work, 'automap_new.nex')
    zt.convert(z80, old_p, quiet=True, patch=copy.deepcopy(chuckie.ChuckiePatch()))
    old = open(old_p, 'rb').read()
    new = zt.automap_off(old)
    open(new_p, 'wb').write(new)
    pc = zt.Z80Snapshot(z80).pc
    on = nb.boot(old_p, pc, nr={0x0A: nb.NEXTZXOS_NR0A})['nr'][0x0A]
    off = nb.boot(new_p, pc, nr={0x0A: nb.NEXTZXOS_NR0A})['nr'][0x0A]
    ok('automap off: chuckie_egg: PC 0xDE00, idempotent, undone exactly; booted from $0A = 0x11: 0x%02X at the game '
       '(without the code: 0x%02X)' % (off, on),
       new[14:16] == b'\x00\xde' and zt.automap_off(new) == new and zt.automap_off_undo(new) == old
       and not off & 0x10 and on & 0x10 and nb.automap_check(new_p) == [] and nb.automap_check(old_p) != [],
       (new[14:16].hex(), hex(on), hex(off), nb.automap_check(new_p)))
    full = bytearray(old)
    full[new.index(zt.automap_off_code(old[14] | old[15] << 8))] = 1
    try:
        zt.automap_off(bytes(full))
        refused = False
    except ValueError:
        refused = True
    ok('automap off: a window that is not zero is refused', refused)
    automap_failed_verify_check(old, work, ok)


def automap_failed_verify_check(old, work, ok):
    """buildcore.cmd_auto finishes the outputs (automap off) also when auto returns False (a failed verification):
    a stand-in auto writes an unfinished build and fails; the build must come out finished and the status stay False.
    Negative control: the same run with finish_outputs disabled leaves the build unfinished, and the check sees it."""
    from unittest.mock import patch
    from nexclash import buildcore as bc, z80tonex as zt
    out = os.path.join(work, 'automap_failed_verify')
    os.makedirs(out, exist_ok=True)
    nex = os.path.join(out, 'game.nex')

    def failing_auto(a):
        open(nex, 'wb').write(old)
        return False

    def run(finish):
        a = type('A', (), {'z80': os.path.join(work, 'game.z80'), 'out': out})()
        with patch.object(bc, '_cmd_auto', failing_auto), patch.object(bc, 'finish_outputs', finish), \
                patch('sys.stdout', io.StringIO()):
            r = bc.cmd_auto(a)
        got = open(nex, 'rb').read()
        return r, got == zt.automap_off(old) and got != old

    real = bc.finish_outputs
    r, done = run(lambda paths, since=None, z80=None: real(paths, since))   # no .z80: NEXLOAD's check needs one
    r0, done0 = run(lambda *x, **k: None)
    ok('automap off: applied when verification fails (status stays failed); negative: without it the build is '
       'unfinished and seen', r is False and done and r0 is False and not done0, (r, done, r0, done0))


def rom3_v210_check(src, work, ok):
    """The 'rom3' fill's NextZXOS v2.10 fix-ups (z80tonex.ROM3_V210_FIXUPS, 2026-11-06): Chuckie Egg built as its
    record pin ('rom3') and booted in the Next model over three system ROM3s made from Sinclair's (no NextZXOS
    data): unchanged (no site matches: the image is the plain copy + the build's bytes, as before the fix), every
    site holding v2.10's bytes (the stub restores v2.09's = Sinclair's), and a negative with BEEPER's last byte
    different (that site left alone, the others restored). Each image must equal nextboot.alt_image's model."""
    import copy
    from nexclash import chuckie, nextboot as nb, z80tonex as zt
    rec = R.load('chuckie_egg')
    z80 = os.path.join(src, rec['inputs']['snapshot']['path'])
    if not os.path.isfile(z80) or md5(z80) != rec['inputs']['snapshot']['md5']:
        print('SKIP tools: rom3 v2.10 fix-ups on chuckie_egg (reference snapshot not found)')
        return
    s48 = bytes(zt.rom48())
    v210 = bytearray(s48)
    for at, new, old in zt.ROM3_V210_FIXUPS:
        v210[at:at + len(new)] = new
    near = bytearray(v210)
    near[0x03C4] ^= 0xFF                                   # BEEPER: 3 of its 4 v2.10 bytes
    fill, zt.ALTROM_FILL = zt.ALTROM_FILL, 'rom3'
    try:
        p = chuckie.ChuckiePatch()
        nex = os.path.join(work, 'rom3fix_chuckie.nex')
        zt.convert(z80, nex, quiet=True, patch=copy.deepcopy(p))
        lo, hi = p.altrom
        for label, rom, restored in (('no v2.10 bytes: plain copy', s48, 0),
                                     ('v2.10 bytes at all 11 sites: v2.09 bytes back', bytes(v210), 11),
                                     ('negative: BEEPER 3 of 4 bytes: left alone, 10 sites back', bytes(near), 10)):
            st = nb.boot(nex, zt.Z80Snapshot(z80).pc, sysrom=rom)
            img, model = bytes(st['alt'][1]), bytes(nb.alt_image(p, rom))
            out = [a for a in range(0x4000) if not lo <= a < hi]      # lo..hi: the build's bytes (and its state)
            back = [at for at, new, old in zt.ROM3_V210_FIXUPS if img[at:at + len(old)] == old != rom[at:at + len(old)]]
            diff = [a for a in out if img[a] != rom[a]]
            want_diff = sum(sum(a != b for a, b in zip(new, old)) for at, new, old in zt.ROM3_V210_FIXUPS
                            if rom[at:at + len(new)] == new)
            ok('rom3 v2.10 fix-ups: chuckie_egg boot, %s (outside the hook bytes: %d bytes differ from the system ROM3, '
               'image = alt_image model)' % (label, len(diff)), len(back) == restored and len(diff) == want_diff and
               all(img[a] == model[a] for a in out), (len(back), len(diff), want_diff))
    finally:
        zt.ALTROM_FILL = fill


def keypad_check():
    """The 128K ROM 1 keypad exception is scoped to the keypad code running (no game data: one synthetic replay frame,
    modelled Next image 1 differing from SkoolKit's 128K ROM 1 at its first keypad byte): run or read by the keypad
    code itself (PC inside it) -> listed, not compared; the same byte read as data by game code in RAM (PC 0x8000)
    -> MISMATCH. -> [(name, ok, info)]"""
    from types import SimpleNamespace
    from unittest import mock
    from skoolkit import ROM48, ROM128, read_bin_file
    from nexclash import nextboot as nb, simrun
    r48, r128 = list(read_bin_file(ROM48, 16384)), list(read_bin_file(ROM128[1], 16384))
    a = next(x for x in range(nb.KEYPAD_CODE, 0x4000) if r48[x] != r128[x])
    images = [bytearray(r48), bytearray(r48)]
    images[1][a] = r128[a] ^ 0xFF
    st = dict(nr={0x8C: 0x80}, mmu=[255] * 8, p1ffd=4, alt=images, mem=list(images[1]) + [0] * 49152)

    class Mem(list):
        o7ffd = 0x10
    out = []
    for pc, want in ((a, 'keypad code'), (0x8000, 'game code in RAM')):
        def replay(path, hooks, stop=None, keep_snapshots=False, pc=pc):
            mem = Mem(r128 + [0] * 49152)
            hooks.on_sim(SimpleNamespace(memory=mem))
            hooks.on_frame(1)
            hooks.on_read(a, pc, mem)
            return 1
        with mock.patch.object(nb, 'tail_of', return_value=(0x8000, 0x5B00, 20)), \
                mock.patch.object(nb, 'boot', return_value=st), \
                mock.patch.object(simrun, 'rzx_frames', return_value=(1, 1)), \
                mock.patch.object(simrun, 'play_rzx', replay):
            kind, lines, faults, cover = nb.rom_paths(['k_sprites.nex'], ['k.rzx'], sysrom=bytes(images[1]))['k_sprites.nex']
        if pc == a:
            out.append(('rom paths: the 128K ROM 1 keypad code reading its own byte 0x%04X: listed, not compared' % a,
                        not faults and any('128K ROM 1 only' in x for x in lines), lines[:2]))
        else:
            out.append(('rom paths: negative - game code (PC 0x8000) reading keypad byte 0x%04X as data, the Next\'s '
                        'differing: MISMATCH' % a, bool(faults.get('k.rzx')) and any('MISMATCH' in x for x in lines),
                        lines[:2]))
    return out


def rom0_check():
    """A game that runs the 128K's ROM 0 needs a build that brings it (no game data: one synthetic frame, 0x0018 run with ROM 0 selected): a plain
    build and an alt ROM build with another program there -> MISMATCH; image 0 holding the 128K's ROM 0, only a read of it, or the same address
    run in ROM 1 -> no fault. -> [(name, ok, info)]"""
    from types import SimpleNamespace
    from unittest import mock
    from skoolkit import ROM128, read_bin_file
    from nexclash import nextboot as nb, simrun, z80tonex as zt
    rom0, rom1 = list(read_bin_file(ROM128[0], 16384)), list(read_bin_file(ROM128[1], 16384))
    other = [0] * 16384

    class Mem(list):
        o7ffd = 0
    out = []
    for what, image0, sel, pc, want in (
            ('a plain build', None, 0, 0x0018, True), ('another program in image 0', other, 0, 0x0018, True),
            ('the 128K\'s ROM 0 in image 0', rom0, 0, 0x0018, False), ('a plain build, the byte only read', None, 0, 0x8000, False),
            ('a plain build, ROM 1 selected', None, 0x10, 0x0018, False)):
        st = dict(nr={0x8C: 0x80 if image0 else 0}, mmu=[255] * 8, p1ffd=4, alt=[bytearray(image0 or other), bytearray(rom1)], mem=rom1 + [0] * 49152)

        def replay(path, hooks, stop=None, keep_snapshots=False, sel=sel, pc=pc):
            mem = Mem((rom1 if sel else rom0) + [0] * 49152)
            mem.o7ffd = sel
            hooks.on_sim(SimpleNamespace(memory=mem))
            hooks.on_frame(1)
            hooks.on_read(0x0018, pc, mem)
            return 1
        with mock.patch.object(nb, 'tail_of', return_value=(0x8000, 0x5B00, 20)), mock.patch.object(nb, 'boot', return_value=st), \
                mock.patch.object(simrun, 'rzx_frames', return_value=(1, 1)), mock.patch.object(simrun, 'play_rzx', replay):
            kind, lines, faults, cover = nb.rom_paths(['k.nex'], ['k.rzx'], sysrom=bytes(zt.rom48()))['k.nex']
        named = any("runs the 128K's ROM 0 (1 addresses, first 0x0018)" in x and 'MISMATCH' in x for x in lines)
        out.append(('rom paths: %s: %s' % (what, 'the ROM 0 fault' if want else 'no ROM 0 fault'), named == want and (not want or bool(faults.get('k.rzx'))), lines[:3]))
    # the keypad code of the 128K's ROM 1: its call site 0x004A run with ROM 1 selected
    s48, torn = list(zt.rom48()), list(rom1)
    torn[0x3900] ^= 1                                       # not-address: one byte of the keypad code
    calls = s48[:0x4A] + rom1[0x4A:0x4D] + s48[0x4D:]       # not-address: the CALL alone
    for what, image, want in (('the 128K\'s ROM 1 whole', rom1, False), ('the 48K ROM', s48, False), ('the 128K\'s ROM 1, a keypad byte wrong', torn, True),
                              ('the 48K ROM with the call into nothing', calls, True)):
        st = dict(nr={0x8C: 0x80}, mmu=[255] * 8, p1ffd=4, alt=[bytearray(rom0), bytearray(image)], mem=list(image) + [0] * 49152)

        def replay1(path, hooks, stop=None, keep_snapshots=False):
            mem = Mem(rom1 + [0] * 49152)
            mem.o7ffd = 0x10
            hooks.on_sim(SimpleNamespace(memory=mem))
            hooks.on_frame(1)
            for a in (0x4A, 0x4B, 0x4C):                    # not-address: CALL 0x386E there, CALL 0x02BF in the 48K ROM
                hooks.on_read(a, 0x4A, mem)
            return 1
        with mock.patch.object(nb, 'tail_of', return_value=(0x8000, 0x5B00, 20)), mock.patch.object(nb, 'boot', return_value=st), \
                mock.patch.object(simrun, 'rzx_frames', return_value=(1, 1)), mock.patch.object(simrun, 'play_rzx', replay1):
            kind, lines, faults, cover = nb.rom_paths(['k.nex'], ['k.rzx'], sysrom=bytes(zt.rom48()))['k.nex']
        out.append(('rom paths, the 128K\'s keypad code: %s: %s' % (what, 'a fault' if want else 'no fault'), bool(faults.get('k.rzx')) == want, lines[:3]))
    return out


def runtime_entry_check():
    """A proven loader handoff excludes only its prefix, never later ROM faults."""
    from types import SimpleNamespace
    from unittest import mock
    from nexclash import nextboot as nb, simrun, runchecks, z80tonex as zt
    original=list(zt.rom48());image=bytearray(original);image[0x2C88]^=255
    state=dict(nr={0x8C:0x80},mmu=[255]*8,p1ffd=4,alt=[image,image],mem=list(image)+[0]*49152)
    result=[]
    for mode in('prefix','later','missing'):
        def replay(path,hooks,stop=None,keep_snapshots=False):
            mem=original+[0]*49152;hooks.on_sim(SimpleNamespace(memory=mem))
            hooks.on_read(0x2C88,0x2C88,mem)
            hooks.on_frame(1)
            if mode!='missing':hooks.on_read(0x8000,0x8000,mem)
            if mode=='later':hooks.on_read(0x2C88,0x2C88,mem)
            hooks.on_frame(2)
            return 2
        with mock.patch.object(nb,'tail_of',return_value=(0x7000,0x5B00,20)), \
                mock.patch.object(nb,'boot',return_value=state) as boot, \
                mock.patch.object(simrun,'rzx_frames',return_value=(2,1)), \
                mock.patch.object(simrun,'play_rzx',replay):
            report=nb.rom_paths(['runtime.nex'],['runtime.rzx'],start_pc=0x8000)
            status,why,coverage=runchecks.rom_paths(report,['runtime.rzx'],['runtime.nex'])
            expected={'prefix':'pass','later':'fail','missing':'incomplete'}[mode]
            result.append(('rom paths: explicit runtime entry '+mode,status==expected and boot.call_args.args[1]==0x8000,
                           (status,why,coverage)))
    return result


def rom_data_check():
    """A ROM byte the build holds differently and the game reads as data is a fault, never a listed line (no game data: one
    synthetic frame, the build's hook code over 0x3100, an alt ROM image). Allowed: the IM 2 vector an interrupt reads, a read
    by an instruction the build replaced, a range of the record's rom_paths_known. -> [(name, ok, info)]"""
    from types import SimpleNamespace
    from unittest import mock
    from nexclash import nextboot as nb, simrun, runchecks, z80tonex as zt
    original = list(zt.rom48())
    image = bytearray(original)
    image[0x3100] ^= 255                        # hook code where the game's table was
    image[0x39FF] ^= 255                        # the build's IM 2 vector
    ram = [0] * 49152
    ram[0x9673 - 0x4000] = ram[0x9700 - 0x4000] = 0x4E                      # LD C,(HL), twice
    ram[0x9800 - 0x4000:0x9802 - 0x4000] = [0xED, 0xB0]                     # LDIR
    built = list(image) + ram
    built[0x9700:0x9703] = [0xC3, 0x00, 0x30]                               # the second one is a hook site in the build
    state = dict(nr={0x8C: 0x80}, mmu=[255] * 8, p1ffd=4, alt=[image, image], mem=built)
    game = original + ram
    out = []
    for what, reads, known, want, line in (
            ('game code reads a hook byte as a table', [(0x3100, 0x9673)], (), 'fail', 'MISMATCH: reads 1 ROM bytes held differently on the Next'),
            ('an interrupt reads the build\'s IM 2 vector', ['int'], (), 'pass', 'as an IM 2 vector: image 1 0x39FF'),
            ('game code reads the vector\'s address as data', ['int', (0x39FF, 0x9673)], (), 'fail', 'MISMATCH'),
            ('only an instruction the build replaced reads it', [(0x3100, 0x9700)], (), 'pass', 'only by instructions the build replaced'),
            ('an LDIR copies it onto itself, a delay', ['itself'], (), 'pass', 'onto themselves'),
            ('an LDIR copies it to RAM', [(0x3100, 0x9800)], (), 'fail', 'PC 0x9800'),
            ('a replaced instruction and one still the game\'s', [(0x3100, 0x9700), (0x3100, 0x9673)], (), 'fail', 'PC 0x9673'),
            ('two of the game\'s instructions read it: both are named', [(0x3100, 0x9673), (0x3100, 0x9800)], (), 'fail', 'read by 2 instruction(s): 0x9673, 0x9800'),
            ('the record names it', [(0x3100, 0x9673)], [(1, 0x3100, 0x3100, 'drawn off screen')], 'pass', 'drawn off screen')):
        def replay(path, hooks, stop=None, keep_snapshots=False, reads=reads):
            mem, regs = list(game), [0] * 29
            regs[14], regs[24], regs[27] = 0x39, 0x9673, 2
            sim = SimpleNamespace(memory=mem, registers=regs)
            hooks.on_sim(sim)
            hooks.on_frame(1)
            for r in reads:
                if r == 'int':
                    getattr(hooks, 'on_interrupt', lambda *x: None)(sim, 0)
                    hooks.on_read(0x39FF, regs[24], mem)
                    hooks.on_read(0x3A00, regs[24], mem)
                    regs[25] += 19
                elif r == 'itself':
                    regs[4], regs[5] = 0x31, 0x00
                    hooks.on_read(0x3100, 0x9800, mem)
                else:
                    hooks.on_read(r[0], r[1], mem)
            return 1
        with mock.patch.object(nb, 'tail_of', return_value=(0x8000, 0x5B00, 20)), mock.patch.object(nb, 'boot', return_value=state), \
                mock.patch.object(nb, 'boot_restores', return_value=set()), mock.patch.object(nb, 'rom_missing', return_value=None), \
                mock.patch.object(zt, 'load_snapshot', return_value=SimpleNamespace(read=game.__getitem__)), \
                mock.patch.object(simrun, 'rzx_frames', return_value=(1, 1)), mock.patch.object(simrun, 'play_rzx', replay):
            report = nb.rom_paths(['t_sprites.nex'], ['t.rzx'], z80='t.z80', known=known)
        status = runchecks.rom_paths(report, ['t.rzx'], ['t_sprites.nex'])[0]
        lines = report['t_sprites.nex'][1]
        out.append(('rom paths: %s: %s' % (what, want), status == want and any(line in x for x in lines), (status, lines[:3])))
    rp = dict(first={0x7100: (0x9673, 1)}, only={}, tread={}, data={(0x7100, 0x9673): 1}, ops={0x9673: (0x4E, 0, 0, 0)}, n=1)
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, NEXCLASH_ROM_PATHS_CACHE=d):
        nb._cache_put('k', (1, 1, 1, rp))
        out.append(('rom paths: a cached replay keeps who read each byte', nb._cache_get('k') == (1, 1, 1, rp), nb._cache_get('k')))
    return out


def rom_paths_check(src, ez, er, work, ok):
    """nextboot.rom_paths on what real recordings contain (2026-11-04; BRIEFING A2): input that runs out at the
    end of a recording or before it (Chuckie Egg, cut), a 128K recording made with the 48K ROM as ROM 1 and one
    made of segments with their own snapshots (Knight Tyme), set-ups that hold the loading picture on the raster line (Spellbound, Three Weeks), and the negatives:
    Knight Tyme's real alt image 0 difference (the Bridge star map) and one alt ROM byte changed under Spellbound."""
    from nexclash import nextboot as nb, pagingrun, simrun, z80tonex as zt
    bad = nb.selfcheck() + pagingrun.selfcheck()
    ok('rom paths: nextboot.selfcheck - raster line ends a 250-frame hold (frozen line: never), NR 0x1E/0x1F, '
       'a .nex that does not boot is reported, a NEXLOAD handle call before the start-up tail is served', not bad, bad)
    for x in keypad_check()+runtime_entry_check():
        ok(*x)
    plain = os.path.join(work, 'rp_chuckie.nex')
    zt.convert(ez, plain, None, True, quiet=True)
    for cut, how in ((30, 'last frame'), (12, 'partial')):
        short = os.path.join(work, 'rp_short%d.rzx' % cut)
        _short_rzx(er, 30, cut, short)
        n = simrun.run(None, [short], type('NoHooks', (), {})())       # "Port readings exhausted": warns, no raise
        r = nb.rom_paths([plain], [short])[plain]
        c = r[3].get(os.path.basename(short), {})
        ok('rom paths: input runs out in frame %d of 30 (%s): frames 1-%d checked, no raise' % (cut, how, cut - 1),
           n == cut and c.get('how') == how and c.get('frames') == cut - 1 and not r[2], (n, c, r[1][:3]))
    kt = _ref_build(src, 'knight_tyme', 'sprites')
    if kt:
        z80, rz, nex = kt
        r = nb.rom_paths([nex], [rz['kt_t1.rzx']], stop=940, z80=z80)[nex]
        c, f = r[3]['kt_t1.rzx'], r[2].get('kt_t1.rzx', [])
        if nb.system_roms() is None:                   # the star map differs from NextZXOS's ROM 0 only
            ok('rom paths: Knight Tyme kt_t1 (940 frames) replays on the 48K ROM as ROM 1, in sync',
               c['rom1'] == '48K' and c['how'] == 'as recorded' and c['frames'] == 940, (c, r[1][:3]))
            print("SKIP tools: rom paths: Knight Tyme's Bridge star map MISMATCH (NextZXOS's ROM 0 not modelled: set "
                  "NEXCLASH_NEXT_ROM to the 64K enNextZX.rom, e.g. <reference>/_common/enNextZX.rom)")
        else:
            ok("rom paths: Knight Tyme kt_t1 (940 frames) replays on the 48K ROM as ROM 1; MISMATCH only the Bridge star "
               "map, image 0 0x0D00- read at frame 937 (the Next's ROM 0; REFACTOR 2)",
               c['rom1'] == '48K' and c['how'] == 'as recorded' and c['frames'] == 940 and f and
               all(k[0] == 0 and k[2] == 'next' and 0x0D00 <= k[1] < 0x0E00 for k in f) and
               any('MISMATCH' in x and 'frame 937' in x for x in r[1]), (c, f[:4], r[1][:3]))
        known = [(k['image'], int(k['from'], 16), int(k['to'], 16), k['why']) for k in R.load('knight_tyme')['rom_paths_known']]
        r = nb.rom_paths([nex], [rz['kt_t1.rzx']], stop=940, z80=z80, known=known)[nex]
        ok("rom paths: Knight Tyme with its record's rom_paths_known: the star map KNOWN, no fault, no MISMATCH",
           not r[2] and any('KNOWN' in x for x in r[1]) and not any('MISMATCH' in x for x in r[1]), r[1][:3])
        r = nb.rom_paths([nex], [rz['kt_rooms.rzx']], stop=300, z80=z80, known=known)[nex]
        c = r[3]['kt_rooms.rzx']
        ok('rom paths: Knight Tyme kt_rooms (300 frames, a room per segment by poke): replayed per segment, in sync',
           c['segments'] and c['how'] == 'as recorded' and c['frames'] == 300 and not r[2], (c, r[1][:3]))
    else:
        print('SKIP tools: rom paths on Knight Tyme (reference files not found)')
    sb = _ref_build(src, 'spellbound_magic_knight', 'sprites')
    if sb:
        z80, rz, nex = sb
        r = nb.rom_paths([nex], [rz['t1.rzx']], stop=30, z80=z80)[nex]
        ok("rom paths: Spellbound boots through its picture hold; t1 (30 frames) every byte as recorded, the 128K "
           "ROM 1's keypad code listed, not compared", r[0] == 'alt' and not r[2] and
           any('every byte the game runs is as recorded' in x for x in r[1]) and
           any('128K ROM 1 only' in x for x in r[1]), r[1][:3])
        boot = nb.boot

        def flipped(*a, **k):                    # negative: alt image 1 0x0038 (IM 1, run every frame) changed
            st = boot(*a, **k)
            st['alt'][1][0x38] ^= 0xFF
            return st
        nb.boot = flipped
        try:
            r = nb.rom_paths([nex], [rz['t1.rzx']], stop=30, z80=z80)[nex]
        finally:
            nb.boot = boot
        ok('rom paths: negative - Spellbound with alt image 1 0x0038 changed: MISMATCH at 0x0038 (run)',
           (1, 0x38, 'run') in r[2].get('t1.rzx', []) and any('MISMATCH' in x and '0x0038 run' in x for x in r[1]),
           r[1][:2])
    else:
        print('SKIP tools: rom paths on Spellbound (reference files not found)')
    tw = _ref_build(src, 'three_weeks', 'sprites')
    if tw:
        from nexclash import three_weeks
        z80, rz, nex = tw
        fill, zt.ALTROM_FILL = zt.ALTROM_FILL, 'rom3'     # its record pin
        try:
            _, ta, tn = nb.tail_of(nex)
            chk = nb.check(nex, z80, three_weeks.ThreeWeeksPatch(), (ta, ta + tn))
        finally:
            zt.ALTROM_FILL = fill
        r = nb.rom_paths([nex], [rz['t128_r6.rzx']], stop=30, z80=z80)[nex]
        ok('rom paths: Three Weeks boots through its picture hold; nextboot.check OK (128K paging as saved); '
           't128_r6 (30 frames) checked', not chk and r[0] == 'alt' and r[3]['t128_r6.rzx']['frames'] == 30, (chk, r[1][:2]))
    else:
        print('SKIP tools: rom paths on Three Weeks (reference files not found)')


def coloursheet_check():
    """nexclash/coloursheet.py on synthetic parts (no game data): a two-part figure drawn normally
    and mirrored is ONE composite, 1:1 sheet with the 8x8 swatches, read-back of one painted pixel,
    a painted clear pixel ignored, a resized sheet refused."""
    from nexclash import coloursheet as cs
    from PIL import Image
    work = tempfile.mkdtemp(prefix='nexclash_sheet_')
    pal = cs.palette_rgb([0x00, 0x02, 0xA0, 0xA2, 0x14, 0x16, 0xB4, 0xB6, 0x00, 0x03, 0xE0, 0xE7, 0x1C, 0x1F,
                          0xFC, 0xFF])

    def part(pid, x, y, mir, w=8, h=4):
        px = [(c, r, '%s%d' % (pid, r), c, 1 if (c + r) % 3 else 0, 12 if (c + r) % 3 else 0)
              for r in range(h) for c in range(w)]
        return dict(id=pid, size=h, w=w, h=h, x=x, y=y, mir=mir, group='Fig', pixels=px,
                    entries={'%s%d' % (pid, r): [r, 1] for r in range(h)})
    col = cs.Collector()
    col.add_frame([part('B', 40, 10, 0), part('L', 40, 14, 0), part('K', 90, 10, 0)])
    # same role twice (two overlapping explosions): two figures, not one
    col2 = cs.Collector()
    col2.add_frame([dict(part('E', 10, 10, 0), role=1), dict(part('F', 12, 11, 0), role=1)])
    col2.add_frame([dict(part('W', 10, 60, 0), role=2, repeat=True), dict(part('W', 18, 60, 0), role=2, repeat=True)])
    col.add_frame([part('B', 70, 20, 1), part('L', 70, 24, 1)])
    comps = col.composites(['Fig'])
    png, lay = os.path.join(work, 's.png'), os.path.join(work, 's_layout.json')
    cs.write(comps, png, lay, pal)
    img = Image.open(png).convert('RGB')
    L = json.load(open(lay))
    res = []
    # Two figures may share a pattern nibble while taking different RGB colours.
    groups = [pal, list(pal)]
    groups[1][10] = (212, 111, 19)
    group_parts = []
    for bank in range(2):
        fig = cs.Collector()
        fig.add_frame([dict(part(str(bank), 0, 0, 0), group=bank)])
        group_parts.extend(fig.composites())
    gp, gl = os.path.join(work, 'banks.png'), os.path.join(work, 'banks.json')
    cs.write(group_parts, gp, gl, pal, group_palettes=groups)
    layout = cs.load_layout(gl)
    image = Image.open(gp).convert('RGB')
    for comp in layout['composites']:
        image.putpixel((comp['x'] + 1, comp['y']), groups[comp['group']][10])
    image.save(gp)
    cmap, _ = cs.read(gp, gl)
    _, chg, _, conflicts, _ = cs.changes(gp, gl)
    cs.redraw(gl, cmap, gp, gl)
    res.append(('4-bit banks: local swatches, nibble imports and exact redraw',
                chg == {('00', 1): ('C', 10), ('10', 1): ('C', 10)} and not conflicts and
                image.tobytes() == Image.open(gp).convert('RGB').tobytes() and
                all(image.getpixel((x, y)) == groups[g][n] for x, y, n, g in layout['swatches'])))
    widepal = pal + [(123, 45, 67), (17, 181, 91)]
    wp = dict(part('wide', 0, 0, 0))
    wp['pixels'] = [(c,r,k,b,code,16 if code else 0) for c,r,k,b,code,d in wp['pixels']]
    wc = cs.Collector(); wc.add_frame([wp])
    widepng, widelay = os.path.join(work,'wide.png'), os.path.join(work,'wide_layout.json')
    cs.write(wc.composites(), widepng, widelay, widepal)
    _, widechanges, _, wideconflicts, _ = cs.changes(widepng, widelay)
    wideimage = Image.open(widepng).convert('RGB')
    widebox = json.load(open(widelay))['composites'][0]
    wideimage.putpixel((widebox['x']+1,widebox['y']),widepal[17]); wideimage.save(widepng)
    _, wideedit, _, wideeditconflicts, _ = cs.changes(widepng,widelay)
    res.append(('8-bit palette: unchanged colour16 retained; edit to17 read exactly',
                not widechanges and not wideconflicts and not wideeditconflicts and wideedit=={('wide0',1):('C',17)}))
    wide_map = {'wide0': [255, 1, [0, 1, 15, 16, 17, 127, 254, 255], 0x40],
                'legacy': [85, 2, [0, 1, 2, 3, 4, 5, 14, 15]]}
    wide_map_file = os.path.join(work, 'wide_colours.json')
    cs.save(wide_map, wide_map_file, 'wide palette regression')
    wide_encoded = json.load(open(wide_map_file))['entries']
    res.append(('wide palette saved and reloaded without merging pixel indices',
                cs.load(wide_map_file) == wide_map and
                wide_encoded['wide0'][2] == wide_map['wide0'][2] and
                wide_encoded['legacy'][2] == '012345EF'))
    aliaspal = pal + [pal[2], widepal[17]]
    cs.write(wc.composites(), widepng, widelay, aliaspal)
    _, aliaschanges, _, aliasconflicts, _ = cs.changes(widepng, widelay)
    res.append(('unchanged equal-RGB palette aliases preserve their displayed index',
                not aliaschanges and not aliasconflicts))
    res.append(('2 figures (body + legs joined, mirrored copy the same one), 1:1', len(comps) == 2 and
                sorted(len(c['parts']) for c in comps) == [1, 2] and comps[0]['count'] + comps[1]['count'] == 3))
    res.append(('same role again -> two figures; a repeating role (wheels) -> one',
                sorted(len(c['parts']) for c in col2.comps.values()) == [1, 1, 2]))
    res.append(('8x8 swatches 1-15 in palette order', all(img.getpixel((1 + (i - 1) * 10 + 7, 8)) == pal[i]
                                                          for i in range(1, 16))))
    c0 = [c for c in L['composites'] if len(c['parts']) == 2][0]
    img.putpixel((c0['x'] + 1, c0['y']), pal[10])           # body line 0, column 1: ink -> red
    img.putpixel((c0['x'], c0['y']), pal[10])               # column 0 line 0: clear -> ignored
    img.save(png)
    ent, rep = cs.read(png, lay)
    res.append(('read-back: 1 key, bit 1 = 10, clear pixel ignored', ent == {'B0': [0, 1, [0, 10, 0, 0, 0, 0, 0, 0]]}
                and rep['painted transparent pixels (ignored)'] == 1))
    res.append(('read-back: no copy-spread reported for a figure shown once',
                not any(k.startswith('pixels left unpainted') for k in rep)))
    # painting sheet (unique): a figure sharing graphics shows only its new pixels; an untouched
    # sheet drawn with a map reads back to that same map; a repaint edits only what changed
    col3 = cs.Collector()
    col3.add_frame([part('B', 40, 10, 0), part('L', 40, 14, 0)])
    col3.add_frame([part('B', 70, 10, 0), part('M', 70, 14, 0)])
    pp, pl = os.path.join(work, 'p.png'), os.path.join(work, 'p_layout.json')
    cmap = {'B0': [0, 1, [0, 10, 0, 0, 0, 0, 0, 0]]}
    cs.write(col3.composites(['Fig']), pp, pl, pal, cmap, unique=True)
    P = json.load(open(pl))
    res.append(('painting sheet: shared body once (2 figures, the second only its new legs)',
                len(P['composites']) == 2 and sorted(c['h'] for c in P['composites']) == [4, 8]))
    e2, _ = cs.read(pp, pl)
    res.append(('painting sheet: untouched -> the same map', e2 == cmap))
    im2 = Image.open(pp).convert('RGB')
    c1 = [c for c in P['composites'] if c['h'] == 8][0]
    im2.putpixel((c1['x'] + 1, c1['y']), pal[13])             # repaint the painted pixel: 10 -> 13
    im2.save(pp)
    e3, _ = cs.read(pp, pl)
    res.append(('painting sheet: repaint edits only that pixel', e3 == {'B0': [0, 1, [0, 13, 0, 0, 0, 0, 0, 0]]}))
    im2.putpixel((c1['x'] + 1, c1['y']), pal[12])             # back to its default (12): entry gone
    im2.save(pp)
    e4, _ = cs.read(pp, pl)
    res.append(('painting sheet: painted back to the default -> no entry', e4 == {}))
    # transparent painting (opt-in, Dizzy 1): grey on an opaque pixel
    im2.putpixel((c1['x'] + 2, c1['y']), cs.TRANSP_RGB)         # B0 bit 2 -> transparent
    im2.save(pp)
    e5, r5 = cs.read(pp, pl)
    res.append(('grey on an opaque pixel without clear=True: kept default', e5 == {} and
                r5['opaque pixels painted grey (kept default)'] == 1))
    e6, r6 = cs.read(pp, pl, clear=True)
    res.append(('clear=True: grey -> transparent mask bit', e6 == {'B0': [0, 1, [0] * 8, 0x20]} and
                r6['pixels painted transparent'] == 1))
    cf = os.path.join(work, 'c.json')
    cs.save(e6, cf, 'test')
    res.append(('clear mask survives save / load', cs.load(cf) == e6))
    cs.write(col3.composites(['Fig']), pp, pl, pal, e6, unique=True)
    e7, _ = cs.read(pp, pl, clear=True)
    im3 = Image.open(pp).convert('RGB')
    res.append(('sheet drawn with the mask: that pixel grey, re-read -> the same map',
                im3.getpixel((c1['x'] + 2, c1['y'])) == cs.TRANSP_RGB and e7 == e6))
    im3.putpixel((c1['x'] + 2, c1['y']), pal[12])               # painted back to its default
    im3.save(pp)
    e8, _ = cs.read(pp, pl, clear=True)
    res.append(('transparent pixel painted back to its default -> no entry', e8 == {}))
    # outlines (paint_clear, Dizzy 1 2026-10-14): clear pixels inside the box are paintable
    qp, ql = os.path.join(work, 'q.png'), os.path.join(work, 'q_layout.json')
    cs.write(col3.composites(['Fig']), pp, pl, pal, unique=True)
    cs.write(col3.composites(['Fig']), qp, ql, pal, unique=True, paint_clear=True)
    Q = json.load(open(ql))
    a_, b_ = Image.open(pp).convert('RGB'), Image.open(qp).convert('RGB')
    q1 = [c for c in Q['composites'] if c['h'] == 8][0]
    res.append(('paint_clear: same boxes, layout marked', Q.get('paint_clear') is True and
                [(c['x'], c['y'], c['w'], c['h']) for c in Q['composites']] ==
                [(c['x'], c['y'], c['w'], c['h']) for c in json.load(open(pl))['composites']]))
    # only paintable pixels are grey: B0 bit 0 is clear -> background without paint_clear, grey with
    # it; the PNGs differ exactly at the clear pixels; an untouched sheet reports no ignored paint
    allpx = [(x, y) for y in range(a_.size[1]) for x in range(a_.size[0])]
    diff = [q for q in allpx if a_.getpixel(q) != b_.getpixel(q)]
    res.append(('paintable only: clear pixel background without paint_clear, grey with it; PNGs '
                'differ only there', a_.getpixel((q1['x'], q1['y'])) == cs.BG_RGB and
                b_.getpixel((q1['x'], q1['y'])) == cs.TRANSP_RGB and diff and
                all(a_.getpixel(q) == cs.BG_RGB and b_.getpixel(q) == cs.TRANSP_RGB for q in diff)))
    _, ra = cs.read(pp, pl, clear=True)
    res.append(('paintable only: untouched sheet -> no ignored paint (background is not paint)',
                not any('ignored' in k for k in ra)))
    b_.putpixel((q1['x'], q1['y']), pal[8])                      # B0 bit 0 (clear) -> black outline
    b_.save(qp)
    e9, r9 = cs.read(qp, ql, clear=True)
    res.append(('paint_clear: a clear pixel painted -> its nibble', e9 == {'B0': [0, 1, [8, 0, 0, 0, 0, 0, 0, 0]]}
                and r9['clear pixels painted opaque (outline)'] == 1 and not any('ignored' in k for k in r9)))
    cs.write(col3.composites(['Fig']), qp, ql, pal, e9, unique=True, paint_clear=True)
    e10, _ = cs.read(qp, ql, clear=True)
    b2 = Image.open(qp).convert('RGB')
    res.append(('paint_clear: sheet drawn with it shows it, re-read -> the same map',
                b2.getpixel((q1['x'], q1['y'])) == pal[8] and e10 == e9))
    b2.putpixel((q1['x'], q1['y']), cs.TRANSP_RGB)               # grey again: transparent, entry gone
    b2.save(qp)
    e11, r11 = cs.read(qp, ql, clear=True)
    res.append(('paint_clear: painted grey again -> no entry', e11 == {} and
                r11['painted clear pixels set back to transparent'] == 1))
    img.resize((img.size[0] * 2, img.size[1] * 2)).save(png)
    try:
        cs.read(png, lay)
        res.append(('resized sheet refused', False))
    except ValueError:
        res.append(('resized sheet refused', True))
    # recolour bundle (GPT6 review 2026-10-27): changes against the sheet's map, three-way merge on
    # pixel states, redraw from the layout, two copies of one pixel painted differently
    m = {}
    cs.set_state(m, 'B0', 1, ('C', 10), [0, 1])
    cs.set_state(m, 'B0', 2, 'T', [0, 1])
    res.append(('set_state: colour + transparent', m == {'B0': [0, 1, [0, 10, 0, 0, 0, 0, 0, 0], 0x20]}))
    cs.set_state(m, 'B0', 1, 'D', [0, 1])
    cs.set_state(m, 'B0', 2, 'D', [0, 1])
    res.append(('set_state: back to default removes the override (entry gone)', m == {}))
    base = {'B0': [0, 1, [0, 10, 0, 0, 0, 0, 0, 0]], 'B1': [1, 1, [3, 0, 0, 0, 0, 0, 0, 0]]}
    cur = {'B0': [0, 1, [0, 10, 0, 0, 0, 0, 0, 0]], 'B1': [1, 1, [5, 0, 0, 0, 0, 0, 0, 0]],
           'B2': [2, 1, [0, 0, 7, 0, 0, 0, 0, 0]]}
    meta = {'B0': [0, 1], 'B1': [1, 1], 'B2': [2, 1], 'B3': [3, 1]}
    mg, mc = cs.merge(base, {('B0', 1): 'D', ('B3', 0): 'T'}, meta, cur)
    res.append(('merge: user reset + transparent applied, newer current entries kept',
                not mc and mg == {'B1': cur['B1'], 'B2': cur['B2'], 'B3': [3, 1, [0] * 8, 0x80]}))
    mg, mc = cs.merge(base, {('B1', 0): ('C', 9)}, meta, cur)
    res.append(('merge: changed on the sheet AND since -> conflict, nothing applied',
                len(mc) == 1 and mc[0][1:] == (('C', 3), ('C', 9), ('C', 5)) and mg == cur))
    mg, mc = cs.merge(base, {('B1', 0): ('C', 5)}, meta, cur)
    res.append(('merge: the same change on both sides -> no conflict', not mc and mg == cur))
    rp, rl = os.path.join(work, 'r.png'), os.path.join(work, 'r_layout.json')
    cs.write(col3.composites(['Fig']), rp, rl, pal, base, unique=False)       # body B shown in 2 figures
    rp2, rl2 = os.path.join(work, 'r2.png'), os.path.join(work, 'r2_layout.json')
    cs.redraw(rl, base, rp2, rl2)
    res.append(('redraw from the layout with its own map = the written sheet, same layout',
                list(Image.open(rp).getdata()) == list(Image.open(rp2).getdata()) and
                json.load(open(rl)) == json.load(open(rl2))))
    R_ = json.load(open(rl))
    figs = [c for c in R_['composites'] if any(p['id'] == 'B' for p in c['parts'])]
    imr = Image.open(rp).convert('RGB')
    for c, colr in zip(figs, (pal[4], pal[6])):
        imr.putpixel((c['x'] + 1, c['y']), colr)                # B0 bit 1 (ink) in both figures
    imr.save(rp)
    _, ch, _, cf_, _ = cs.changes(rp, rl)
    res.append(('changes: one pixel painted two ways in two figures -> conflict', len(figs) == 2 and
                len(cf_) == 1 and cf_[0][0] == ('B0', 1) and ('B0', 1) not in ch))
    imr.putpixel((figs[1]['x'] + 1, figs[1]['y']), pal[4])
    imr.save(rp)
    _, ch, _, cf_, _ = cs.changes(rp, rl)
    res.append(('changes: painted the same in both copies -> one change', not cf_ and ch == {('B0', 1): ('C', 4)}))
    cs.redraw(rl, cs.merge(base, ch, {'B0': [0, 1]}, base)[0], rp2, rl2)
    _, ch2, _, _, _ = cs.changes(rp2, rl2)
    res.append(('redrawn with the merged map, read back -> no changes', ch2 == {}))
    shutil.rmtree(work, ignore_errors=True)
    for name, cond in res:
        print('%-4s tools: coloursheet: %s' % ('OK' if cond else 'FAIL', name))
    return sum(1 for _, cond in res if not cond)


def smoke(src):
    """--smoke: rebuild the simplest game (Chuckie Egg, stateless alt-ROM hooks) from its snapshot alone
    and compare both .nex MD5s - seconds, catches any shared-code change that alters a build, and a hook source
    edited without its profile (the record's own checks run)."""
    rec = R.load('chuckie_egg')
    work = tempfile.mkdtemp(prefix='nexclash_smoke_')
    d, why = stage(rec, src, work)
    if d is None:
        sys.exit('SMOKE: %s under %s' % (why, src))
    lines = []
    bad = rebuild(rec, d, lines)
    print('\n'.join(lines))
    print('SMOKE %s' % ('PASSED' if not bad else 'FAILED'))
    shutil.rmtree(work, ignore_errors=True)
    sys.exit(1 if bad else 0)


def _canary_rec(stage_):
    return next((r for r in R.all_records() if r.get('canary') == stage_), None)


def canary2(src):
    """Stage 2: the canary-2 game (128K, alt ROM, interrupts on, paged hook RAM, pattern cache) rebuilt
    (MD5s) and verified differentially against the first `canary_quick` frames of its recording.
    -> (failures, lines); failures None if the references are missing."""
    rec = _canary_rec(2)
    lines = []
    if rec is None:
        return None, ['canary 2: no record marked "canary": 2']
    if rec.get('blocked'):                      # records.blocked_problems refuses it; said all the same
        lines.append(R.blocked_line(rec))
    work = tempfile.mkdtemp(prefix='nexclash_canary2_')
    d, why = stage(rec, src, work)
    if d is None:
        return None, ['canary 2 (%s): %s' % (rec['name'], why)]
    bad = rebuild(rec, d, lines)
    v = rec['verify']
    out = os.path.join(d, 'canary')
    cmd = [sys.executable, NEXCLASH, 'auto', '--no-nxc', os.path.join(d, rec['inputs']['snapshot']['name'])] + \
        v.get('args', []) + ['--quick', str(rec.get('canary_quick', 300)), '-o', out]
    for r in v.get('rzx', []):
        cmd += ['--rzx', os.path.join(d, r)]
    bad += _run(cmd, lines=lines)
    bad += _verify_report(_report(out, _snapname(rec)), '%s quick (%d frames)' % (rec['name'], rec.get('canary_quick', 300)),
                          lines, rec)
    shutil.rmtree(work, ignore_errors=True)
    return bad, lines


def canary(src):
    """--canary: stage 1 (seconds); stage 2 only when stage 1 fails."""
    rec = _canary_rec(1)
    if rec.get('blocked'):                      # records.blocked_problems refuses it; said all the same
        print(R.blocked_line(rec))
    work = tempfile.mkdtemp(prefix='nexclash_canary1_')
    d, why = stage(rec, src, work)
    if d is None:
        sys.exit('CANARY 1 (%s): %s under %s' % (rec['name'], why, src))
    lines = []
    bad = rebuild(dict(rec, checks=[]), d, lines)
    shutil.rmtree(work, ignore_errors=True)
    print('\n'.join(lines))
    if not bad:
        print('CANARY PASSED (stage 1: %s)' % rec['name'])
        return 0
    if not push_access():
        print('CANARY FAILED (stage 1: %s). Stage 2 (tool chain vs game) is a maintainer check: report '
              'this failure in your contribution note.' % rec['name'])
        return 1
    print('CANARY stage 1 FAILED (%s) - running stage 2' % rec['name'])
    b2, l2 = canary2(src)
    print('\n'.join(l2))
    if b2 is None:
        print('CANARY FAILED: stage 2 could not run - treat the tool chain as broken')
    elif b2:
        print('CANARY FAILED: stage 2 failed too - the TOOL CHAIN is broken (fix it before any game work)')
    else:
        print('CANARY: stage 2 PASSED - the tool chain works; the stage-1 fault is specific to %s' % rec['name'])
    return 1


def diagnose(src, failed):
    """After a selftest run with failures: stage 2 tells a broken tool chain from game faults."""
    if not push_access():
        print('DIAGNOSE: skipped (canary stage 2 is a maintainer check; no push access)')
        return
    print('DIAGNOSE: %d problem(s) in %s - running canary stage 2' % (len(failed), ', '.join(sorted(failed))))
    b2, l2 = canary2(src)
    print('\n'.join(l2))
    if b2 is None:
        print('DIAGNOSE: canary stage 2 could not run - cause unknown')
    elif b2:
        print('DIAGNOSE: canary stage 2 FAILED - the TOOL CHAIN is broken; fix it first')
    else:
        print('DIAGNOSE: canary stage 2 PASSED - the tool chain works; the failures are specific to those games')


_PUSH = None


def push_access():
    """True when this checkout can push to its origin (the maintainers). Cached."""
    global _PUSH
    if _PUSH is None:
        if os.environ.get('NEXCLASH_MAINTAINER') == '1':
            _PUSH = True
        else:
            try:
                checkout = subprocess.run(['git', 'rev-parse', '--is-inside-work-tree'], cwd=HERE,
                                          capture_output=True, text=True, timeout=30)
                if checkout.returncode or checkout.stdout.strip() != 'true':
                    _PUSH = False
                    return _PUSH
                r = subprocess.run(['git', 'push', '--dry-run', '--porcelain', 'origin',
                                    'HEAD:refs/heads/selftest-push-probe'], cwd=HERE,
                                   capture_output=True, text=True, timeout=30)
                _PUSH = r.returncode == 0
            except (OSError, subprocess.TimeoutExpired):
                _PUSH = False
    return _PUSH


def record_is_new(name):
    """True when docs/records/<name>.json is not on origin/main (or in the release MANIFEST): the
    caller's own new game."""
    rel = 'docs/records/%s.json' % name
    man = os.path.join(HERE, 'MANIFEST.json')
    if os.path.exists(man):
        return rel not in json.load(open(man)).get('files', {})
    r = subprocess.run(['git', 'cat-file', '-e', 'origin/main:' + rel], cwd=HERE, capture_output=True)
    return r.returncode != 0


def contributor_gate(flags, game):
    """None when the run is allowed, else the reason it is not (no push access)."""
    if flags & {'--plan', '--canary', '--smoke', '--tools', '--dispatch-check'} and not flags & {'--affected', '--full'}:
        return None
    if game and record_is_new(game) and not flags & {'--affected', '--full'}:
        return None
    if push_access():
        return None
    what = ('--game %s (a game already in the repo)' % game) if game else \
        ' '.join(sorted(flags & {'--affected', '--full', '--verify', '--stamp'})) or 'a release run (every game)'
    return ('selftest: %s needs push access to the nexclash repo - it rebuilds or re-verifies OTHER games, '
            'which the maintainers do before merging. Without push access run only:\n'
            '  python selftest.py --canary                   (one other game: Chuckie Egg, MD5s)\n'
            '  python selftest.py --game <your new record> --verify\n'
            'and say in your contribution note that shared code changed (CONTRIBUTING.md).' % what)


def _arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[:-1] else default


def no_reference_line(src):
    """The one line printed when there is no reference folder (instead of the docstring)."""
    return ('selftest: no reference folder%s: the game files these runs need are missing. Set NEXCLASH_REFERENCE to that folder or pass it '
            'as FOLDER (without game data: --rules, --tools-ci, --help).' % (' (%s)' % src if src else ''))


def _plain_keeps_5b00(bd):
    """build.plain: code or data the game reads in 0x5B00-0x5BFF is put back after NEXLOAD (keep_printer_buffer) and the tail
    goes at or above 0x5C00; an empty printer buffer keeps the old choice."""
    import tempfile
    from skoolkit.snapshot import write_snapshot
    bad, calls, real = [], [], bd.zt.convert
    with tempfile.TemporaryDirectory() as t:
        for code in (True, False):
            ram = [0] * 0xC000
            if code:
                ram[0x5B5B - 0x4000:0x5B5E - 0x4000] = [0xC3, 0x00, 0x80]      # JP 0x8000 at 0x5B5B
            z = os.path.join(t, 'g.z80')
            write_snapshot(z, ram, ['PC=32768', 'SP=65000'], [])
            rd, wr = bytearray(65536), bytearray(65536)
            rd[0x5B5B:0x5B5E] = b'\1\1\1'
            rd[0x8000:0x8100] = b'\1' * 256
            an = {'rd': rd, 'wr': wr, 'stack_low_water': 64990, 'rom_used': True}
            calls.clear()
            bd.zt.convert = lambda *a, **k: calls.append((a, k))
            try:
                why = bd.plain(z, os.path.join(t, 'g.nex'), an)
            finally:
                bd.zt.convert = real
            (a, k) = calls[0]
            tail = a[2] if len(a) > 2 else None
            if code and not (k.get('keep_printer_buffer') and tail is not None and tail >= 0x5C00 and '0x5B5B' in why):
                bad.append('build.plain: code at 0x5B5B not kept after NEXLOAD: %r %r %r' % (why, tail, k))
            if not code and k.get('keep_printer_buffer'):
                bad.append('build.plain: an empty printer buffer was kept: %r' % why)
    return bad


def _plain_from_decisions(bd):
    """A rebuild from stored decisions (no access scan) places the plain tail where the analysis did: build.plain's facts
    (untouched span, 0x5B00 page kept) go into the decisions and come back from them. Negative control: decisions stored
    without those facts never let the stand-in's blank access map 'prove' a tail (seen: 0x5B01, a byte the game reads);
    the step is skipped, as when the decisions were stored."""
    import tempfile
    from skoolkit.snapshot import write_snapshot
    from nexclash import buildcore as bc
    bad, calls, real = [], [], bd.zt.convert

    def run(z, an):
        calls.clear()
        bd.zt.convert = lambda *a, **k: calls.append((a, k))
        try:
            why = bd.plain(z, z + '.nex', an)
        finally:
            bd.zt.convert = real
        a, k = calls[0]
        return (a[2] if len(a) > 2 else None, bool(k.get('keep_printer_buffer')), type(k.get('patch')).__name__), why
    with tempfile.TemporaryDirectory() as t:
        for case in ('keep', 'untouched'):
            ram = [0] * 0xC000
            if case == 'keep':
                ram[0x5B5B - 0x4000:0x5B5E - 0x4000] = [0xC3, 0x00, 0x80]      # JP 0x8000 at 0x5B5B
            z = os.path.join(t, case + '.z80')
            write_snapshot(z, ram, ['PC=32768', 'SP=65000'], [])
            rd, wr = bytearray(65536), bytearray(65536)
            rd[0x5B00:0x5B10] = b'\1' * 16                     # the printer buffer read (zeros, or the code at 0x5B5B)
            rd[0x5B5B:0x5B5E] = b'\1\1\1'
            rd[0x8000:0x8100] = b'\1' * 256
            an = {'rd': rd, 'wr': wr, 'stack_low_water': 64990, 'rom_used': False, 'printer_buffer_touched': True}
            got, why = run(z, an)
            dec = bc._decisions(an)
            if not all(k in dec for k in ('untouched_tail',) + (('pb_page_kept',) if case == 'keep' else ())):
                bad.append('build decisions (%s): no plain facts stored: %r' % (case, dec))
            back, why2 = run(z, bc._an_from_decisions(json.loads(json.dumps(dec))))
            if back != got or why2 != why:
                bad.append('rebuild from decisions (%s): %r %r, the analysis %r %r' % (case, back, why2, got, why))
            old = {k: v for k, v in dec.items() if k not in bd.PLAIN_FACTS}
            neg, why3 = run(z, bc._an_from_decisions(old))
            if neg[0] is not None and 0x5B00 <= neg[0] < 0x5C00:
                bad.append('rebuild from decisions without plain facts (%s): tail at 0x%04X: %r' % (case, neg[0], why3))
            # 60 bytes of dead stack below SP 0xA2F9: the tail goes there, not on bytes this play merely never touched
            write_snapshot(z, ram, ['PC=32768', 'SP=41721'], [])
            got, why = run(z, dict(an, stack_low_water=41661, plain_facts={}))
            if got[::2] != (None, '_PlainCompact') or '0xA2BD (dead stack)' not in why or ('kept' in why) != (case == 'keep'):
                bad.append('build.plain (%s): untouched bytes taken before the dead stack: %r %r' % (case, got, why))
    return bad


def main():
    global QUICK, WORKDIR, RECORDING
    if hasattr(sys.stdout, 'reconfigure') and not sys.stdout.isatty():   # logged to a file: line by line, so the log shows progress
        sys.stdout.reconfigure(line_buffering=True)
    vals = {_arg(x) for x in ('--game', '--jobs', '--quick', '--work')}
    pos = [x for x in sys.argv[1:] if not x.startswith('--') and x not in vals]
    src = reference_dir(pos)
    if pos and os.path.isdir(src):              # one reference folder for the whole run: the checks that look a file
        os.environ['NEXCLASH_REFERENCE'] = os.path.abspath(src)     # up here (common.reference_dir) and the builds
    flags = set(x for x in sys.argv[1:] if x.startswith('--'))
    known = {'--plan', '--full', '--smoke', '--canary', '--tools', '--game', '--affected', '--verify',
             '--stamp', '--jobs', '--human', '--quick', '--work', '--rules', '--tools-ci', '--adopt-dispatch',
             '--dispatch-check', '--recording', '--no-next-rom'}
    if '-h' in sys.argv[1:] or flags - known:   # an unknown flag used to start a release run
        print(__doc__)
        bad = sorted(flags - known - {'--help'})
        return 2 if bad else 0
    if '--rules' in flags:                      # no game data: the dependency rule (CI runs it on every pull request)
        import gc
        gc.disable()                            # as in tools/rulecheck.py
        bad = dependency_rule_check()
        print(chr(10).join(bad) or 'dependency rule: OK')
        lint, said = lint_check()
        print(chr(10).join(lint) or said)
        bad += lint
        return 1 if bad else 0
    if '--tools-ci' in flags:                   # no game data, whatever folder is given
        pl = tools_ci_planted()
        print(chr(10).join(pl) or 'tools-ci planted tests: OK')
        return 1 if pl else tools_ci()
    if '--plan' in flags:
        items, now_all = R.plan(full='--full' in flags)
        for r, act, why in items:
            print('%-9s %-24s %s' % (act, r['name'], why))
        print('\n'.join(R.summary(items, now_all)))
        return 0
    if '--quick' in flags:
        q = _arg('--quick') or ''
        if not q.isdigit() or not int(q) or not {'--game', '--verify'} <= flags or flags & {'--stamp', '--affected', '--full'}:
            print('selftest: --quick N is the working loop for one game: `python selftest.py --game NAME --verify --quick 2000`.\n'
                  'It replays only the first N frames, so it proves nothing and never stamps: --stamp needs the full run\n'
                  '(`python selftest.py --game NAME --verify --stamp`, once, on the finished build).')
            return 2
        QUICK = int(q)
    if '--work' in flags:
        WORKDIR = os.path.abspath(_arg('--work') or '')
        os.makedirs(WORKDIR, exist_ok=True)
        ig = os.path.join(WORKDIR, '.gitignore')
        if not os.path.exists(ig):              # the run folder holds copies of the game files: never committed
            open(ig, 'w').write('*\n')
    RECORDING = '--recording' in flags
    gate = contributor_gate(flags, _arg('--game'))
    if gate:
        print(gate)
        return 3
    if '--dispatch-check' in flags and not os.path.isdir(src):
        print('selftest: --dispatch-check needs the reference folder (the snapshots the records name): set NEXCLASH_REFERENCE '
              'or pass FOLDER. It is a maintainer check; without game data `--tools-ci` tests its logic on made-up rows.')
        return 1
    if not os.path.isdir(src):
        sys.exit(no_reference_line(src))
    # one game: checked against the Next's own ROM whenever it is there; the whole catalogue only when the caller sets it (most stamps were
    # made on Sinclair's ROM: all of those replays would be due). Without it the run says so, first and last
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import nextrom
    given, line = nextrom.settle(os.environ, (src,), choose='--game' in flags)
    print(line, flush=True)
    if not given:
        import atexit
        atexit.register(print, '\n' + line)
        no = nextrom.refusal(flags, os.environ, given)
        if no:
            print(no)
            return 2
    if '--smoke' in flags:
        smoke(src)
    if '--canary' in flags:
        return canary(src)
    if '--tools' in flags:
        bad = listed(lambda: tools_check(src))()
        print('TOOLS %s' % ('PASSED' if not bad else 'FAILED'))
        return 1 if bad else 0
    if '--dispatch-check' in flags:
        t0 = time.time()
        bad, notes = dispatch_check(src)
        print('\n'.join(notes + ['FAIL ' + b for b in bad]))
        print('DISPATCH-CHECK %s (%.0f s)' % ('FAILED: %d problem(s)' % len(bad) if bad else 'PASSED', time.time() - t0))
        return 1 if bad else 0
    if '--adopt-dispatch' in flags:
        print('adopted: %d current checked stamp(s) now carry their dispatch digest' % adopt_dispatch(src))
        return 0
    if dispatch_gate(flags, src):          # --affected / --full: the dispatch check first; a problem ends the run, nothing stamped
        return 1
    items, now_all = R.plan(full='--full' in flags)
    game = _arg('--game')
    if game:
        items = [(r, 'reverify' if '--verify' in flags else 'rebuild', 'requested') for r, _, _ in items if r['name'] == game]
        if not items:
            sys.exit('no record docs/records/%s.json' % game)
    elif '--affected' in flags:
        due = [(r, why) for r, act, why in items if act == 'reverify']
        if '--verify' not in flags:
            items = [(r, 'rebuild' if act == 'reverify' else act, why) for r, act, why in items]
            for r, why in due:
                print('DUE  re-verify %s: %s (--verify runs it)' % (r['name'], why))
        items = [x for x in items if x[1] not in ('skip',)]
    else:                                       # release: every game at least rebuilt
        items = [(r, 'rebuild' if act == 'skip' else act, why) for r, act, why in items]
    items, warn = blocked_split(items)
    todo = [x for x in items if x[1] in ('rebuild', 'reverify')]
    for r, act, why in items:
        if act == 'none':
            print('--   %s: %s' % (r['name'], why))
    for w in warn:
        print(w, flush=True)
    work = tempfile.mkdtemp(prefix='nexclash_selftest_', dir=WORKDIR)
    fails, skipped, passed, failed = 0, [], [], []
    human = '--human' in flags
    jobs = int(_arg('--jobs', '1'))
    print('plan: %s' % (', '.join('%s %s' % (act, r['name']) for r, act, _ in todo) or 'nothing to do'))
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
        futs = [ex.submit(run_one, r, act, src, work, human) for r, act, _ in todo]
        for f in concurrent.futures.as_completed(futs):
            rec, act, bad, lines, why = f.result()
            if lines:
                print('\n'.join(lines), flush=True)
            if why:                             # not run, or run in part (a rework's inputs missing): no stamp
                if skip_kind(rec, why) == 'blocked':
                    print('%s: %s' % (R.blocked_line(rec), why), flush=True)
                else:
                    skipped.append('%s (%s)' % (rec['name'], why))
                fails += bad
                if bad:
                    failed.append(rec['name'])
                continue
            fails += bad
            if bad:
                failed.append(rec['name'])
            if not bad:
                passed.append((rec, act))
    if '--stamp' not in flags:                 # --stamp regenerates them below
        stale = R.views(check=True)
        for s in stale:
            print('FAIL %s is out of date: run `python -m nexclash.records views`' % s)
        fails += len(stale)
    if '--stamp' in flags:
        today = datetime.date.today().isoformat()
        for rec, act in passed:
            r = R.load(rec['name'])
            now, extra = stamp_dispatch(r, now_all[rec['name']], src)
            if act == 'reverify' and rec.get('_visible'):
                extra = dict(extra or {}, visible_colour=rec['_visible'])
            if act == 'reverify' and rec.get('_replay'):
                extra = dict(extra or {}, replay=rec['_replay'])
            R.stamp(r, 'verified' if act == 'reverify' else 'checked', now, today, extra)
            R.save(r)
        print('stamped: %s' % ', '.join('%s (%s)' % (r['name'], 'verified' if a == 'reverify' else 'checked')
                                        for r, a in passed) or 'nothing')
        R.views()
    if failed and not (len(failed) == 1 and failed[0] == (_canary_rec(2) or {}).get('name')):
        diagnose(src, failed)
    if skipped:
        print('SKIPPED: %s' % '; '.join(skipped))
    if warn:
        print('BLOCKED (WARN, not failed: reference files missing): %s' % ', '.join(
            sorted({w.split()[1] for w in warn})))
    res = 'FAILED: %d problem(s)' % fails if fails else 'PASSED' if not skipped else \
        'PASSED for the games run (%d skipped)' % len(skipped)
    if QUICK:
        print('QUICK run: first %d frames of each recording. Not a verification, nothing stamped; the finished build '
              'needs the full run once: python selftest.py --game %s --verify --stamp' % (QUICK, game))
    print('SELFTEST %s (run folder, reports and logs: %s)' % (res, work))
    return 1 if fails else 2 if skipped else 0


if __name__ == '__main__':
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import stoplog
    sys.exit(stoplog.logged('selftest', _arg('--game') or '', main))
