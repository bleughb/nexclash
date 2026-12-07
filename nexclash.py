#!/usr/bin/env python3
"""nexclash - ZX Spectrum .z80 -> Spectrum Next .nex, with the player drawn as hardware sprites.
Copyright (C) 2026 the nexclash contributors. GPL-3.0-or-later (see LICENSE).

  python nexclash.py patch GAME.z80                     YOUR game: GAME.nxc to share (--nex: the .nex files too)
  python nexclash.py new GAME.z80                       not supported yet: session folder to add it
  python nexclash.py contribute NAME [--report R]       zip what a session added, for upload
  python nexclash.py auto GAME.z80 [--rzx MY.rzx ...]   everything: GAME.nxc (+ .nex with --nex) + report
      --strategy altrom|printer|slot1   patch memory (default: altrom where proven; old builds: printer/slot1)
      --allow-60hz                      keep the Next's video rate (default: 50 Hz forced, as verified)
      --altrom-fill whole|rom3          alt ROM fill (default whole; existing games: rom3 via their record pin)
      --next-rom enNextZX.rom           the Next's ROMs for the boot model + ROM path check (or $NEXCLASH_NEXT_ROM)
  python nexclash.py identify GAME.z80                  which engine (and the derived profile)
  python nexclash.py record GAME.z80 [-o OUT.rzx]       automatic (or scripted) RZX recording: the search recorder
                                                        (nexclash/search.py: -h; writes OUT.record.json, exit 3 = unproven)
      --classic                         the first recorder (nexclash/recorder.py; GAME_auto.rzx), as `auto` records
  python nexclash.py convert GAME.z80 [--rzx R]         plain .nex only (tail placement checked)
  python nexclash.py verify GAME.z80 --rzx R            differential test of the patched build
  python nexclash.py recolour GAME_sprites.nex PAINTED.png   painted colour sheet -> GAME_sprites_painted.nex
  python nexclash.py rzx info FILE | rzx merge A B -o C | rzx strip A -o B
Analysis (any game; PLAYBOOK 0b / 3 / 3b):
  python nexclash.py inspect GAME.z80                   snapshot kind: loader?, 48K/128K, ROM, IM, stack
  python nexclash.py scan GAME.z80 [--rzx R] [--range LO-HI] [--after PC]   memory read/written/run
  python nexclash.py isr GAME.z80 [--rzx R]             interrupt handler: what hooks must keep intact
  python nexclash.py cost GAME.z80 --rzx R --at ADDR [--group IX]   a routine's cost per call / frame
  python nexclash.py preview GAME.z80 --rzx R [--at F,F] [--plot ADDR] [--buffer A:S:L] -o x.png   contact sheet
  (no --rzx: free run of the snapshot, --frames N --keys "5-14:SPACE; 30-:N"; --stop N frames)

Recording options (record and auto):
  --start "SPACE"            keys that start the game, e.g. "4 5, wait 20, 0 5"
  --script FILE              fully scripted input (see nexclash/recorder.py for the format)
  --keys Z,X,SPACE           inputs to explore with (skip input learning); K:LEFT etc. = Kempston
  --input auto|keyboard|kempston
  --frames N (kept, default 6000)  --budget N (explored, default 20000)  --seed N
Your own recordings: --rzx FILE (repeatable) are analysed and verified too; --no-record skips
the automatic one.
"""
import argparse, json, os, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, 'nexclash'))
try:
    import skoolkit  # noqa
except ImportError:
    for p in (r'C:\skoolkit-10.2', os.path.expanduser('~/skoolkit')):
        if os.path.isdir(p):
            sys.path.insert(0, p)
    import skoolkit  # noqa

from skoolkit.snapshot import Snapshot
from nexclash.identify import identify
from nexclash import recorder, rzx as rzxmod, build as B, z80tonex as zt, runchecks
from nexclash.machine import parse_inputs, FAST


def rec_args(ap):
    ap.add_argument('--start'); ap.add_argument('--script'); ap.add_argument('--keys')
    ap.add_argument('--input', default='auto', choices=['auto', 'keyboard', 'kempston'])
    ap.add_argument('--frames', type=int, default=6000); ap.add_argument('--budget', type=int, default=20000)
    ap.add_argument('--seed', type=int, default=1)
    ap.add_argument('--room-threshold', type=float, default=0.25,
                    help='fraction of attribute cells that must differ for a new room (default 0.25)')


def do_record(a, z80, out):
    keys = [k for s in a.keys.split(',') for k in parse_inputs(s)] if a.keys else None
    script = open(a.script).read() if a.script else None
    budget = a.budget if FAST else min(a.budget, 8000)
    return recorder.record(z80, out, a.start, script, a.input, a.frames, budget, a.seed, keys,
                           room_threshold=getattr(a, 'room_threshold', 0.25))


class _SnapInfo:
    def __init__(self, s):
        self.banks = {5: bytes(s.memory[16384:32768])}
        self.sp = s.sp



def _auto_dizzy6(a, s, z80, name, out, rzxs, prof, say, rep, dec=None):
    """TID engine + mirrored player copy (Dizzy 6): one analysis + one first-access pass per RZX,
    tail in the player's undo buffer (proven write-first), plain + sprite build, verify, mirror selftest."""
    from nexclash.analyse import analyse
    from nexclash.verify import verify
    from nexclash import dizzy6 as D6
    if not rzxs and dec is None:
        say('Sprites   : not built - needs a recording'); return _finish(out, name, rep)
    mem = list(s.memory[0:65536])
    tprof = dict(prof, engine='tid')
    U, USZ = tprof['undo_buffer'], 88
    proven, analyses = True, []
    for r in ([] if dec is not None else rzxs):
        t = time.time()
        an = analyse(tprof, r, s.sp, stop=a.quick)
        fa = D6.first_access(r, U, U + USZ)
        analyses.append((r, an))
        ev = an['events']
        say('Analysis  : %s (%.0fs) plots %d, boxes %d, pixel tests %d, player-dependent %d; undo buffer first access %s' % (
            os.path.basename(r), time.time() - t, ev.get('plot (not drawn)', 0) + ev.get('plot (drawn)', 0),
            ev.get('box (drawn)', 0) + ev.get('box (not drawn)', 0), ev.get('pixel tests', 0),
            ev.get('PIXEL TESTS THAT DEPEND ON THE PLAYER', 0), 'write' if set(fa) == {'w'} else 'NOT write-first: ' + fa))
        proven &= set(fa) == {'w'}
    if dec is not None:
        an, proven = _an_from_decisions(dec), dec['tail_proven']
        vread, smod = dec['virtual_read_needed'], dec['self_modified_sites']
    else:
        an = _combine([x for _, x in analyses])
        vread = any(x['virtual_read_needed'] for _, x in analyses)
        smod = any(bool(x['self_modified_sites']) for _, x in analyses)
        _write_decisions(out, name, an, {'tail_proven': proven, 'virtual_read_needed': vread,
                                         'self_modified_sites': smod})
    tail = U if proven else None
    plain = os.path.join(out, name + '.nex')
    zt.convert(z80, plain, tail, True, quiet=True)
    say('Plain     : %s  %s' % (os.path.basename(plain), ('tail in the player undo buffer at %d (write-first in every RZX)' % U)
                                if proven else 'WARNING: tail unproven; converter default used'))
    sprites = os.path.join(out, name + '_sprites.nex')
    why = []
    if not proven:
        why.append('undo buffer not proven write-first')
    if an['rom_used']:
        why.append('game reads the ROM (slot-1 page would hide it)')
    if vread:
        why.append("game logic reads the player's pixels")
    if smod:
        why.append('the game writes to a patch site')
    if a.strategy not in (None, 'slot1'):
        why.append('--strategy %s: Dizzy 6 keeps its self-modifying plotter copy in the slot-1 RAM page (slot1 only)'
                   % a.strategy)
    if why:
        say('Sprites   : not built - ' + '; '.join(why)); return _finish(out, name, rep)
    patch = D6.Dizzy6Patch(tprof, mem, U, USZ)
    conv = zt.convert(z80, sprites, None, True, quiet=True, patch=patch)
    _boot(say, z80, sprites, patch, conv)
    say('Sprites   : %s  (slot1 + mirror copy at 0x%04X; %d patterns%s)' % (
        os.path.basename(sprites), D6.COPY_ORG, patch.num_patterns, '; rebuilt, not re-verified' if dec else ''))
    if dec is not None:
        return _finish(out, name, rep)
    ok = True
    for r, _ in analyses:
        t = time.time()
        v = verify(tprof, patch, r, stop=a.quick)
        ok &= v['passed']
        say('Verify    : %s %s (%.0fs)' % (os.path.basename(r), 'PASSED' if v['passed'] else 'FAILED', time.time() - t))
        say('            ' + ', '.join('%s %d' % kv for kv in sorted(v['stats'].items())))
        for e in v['examples']:
            say('            example: %s' % (e,))
    p2 = D6.Dizzy6Patch(tprof, mem, U, USZ)
    zs = zt.Z80Snapshot(z80)
    p2.apply(zs)
    pm = [0] * 0x2000 + list(p2.page) + list(zs.banks[5] + zs.banks[2] + zs.banks[0])
    n, bad = D6.mirror_selftest(tprof, p2, mem, pm)
    ok &= not bad
    say('Mirror    : copy vs original plotter/eraser, %d cases, %s' % (n, 'IDENTICAL' if not bad else 'MISMATCH %s' % bad[:3]))
    if not ok:
        say('RESULT    : sprite build FAILED verification - do not use; send this folder to the agent')
    _finish(out, name, rep)

def _record_pin(z80, a):
    """An existing game keeps the shared behaviour it was verified with (Dean, 2026-11-04: games are
    self-contained, validated against what made them): a record whose snapshot this is may carry
    "pin" {"altrom_fill": "rom3"}, applied unless the command line names its own --altrom-fill (the
    opt-in rework to the new standard). New games and other snapshots get the new defaults."""
    import hashlib
    from nexclash import records
    h = hashlib.md5(open(z80, 'rb').read()).hexdigest()
    rec = next((r for r in records.all_records() if r['inputs']['snapshot'].get('md5') == h and r.get('pin')), None)
    if rec is None:
        return None
    if rec['pin'].get('altrom_fill') and not getattr(a, 'altrom_fill', None):
        zt.ALTROM_FILL = rec['pin']['altrom_fill']
    return rec


def finish_outputs(paths, since=None, z80=None):
    """Last step of every build: each .nex starts with DivMMC automap off (z80tonex.automap_off), then is booted from
    NextReg $0A as NextZXOS leaves it (nextboot.automap_check). paths: files or folders (their own .nex files);
    since: only files written at or after this time (a folder may hold older builds). z80: the snapshot they were
    built from: each is also booted with the printer buffer as NEXLOAD leaves it (nextboot.nexload_check)."""
    from nexclash import nextboot
    done, unmodelled, notes = [], [], []
    for p in paths:
        for f in ([os.path.join(p, n) for n in sorted(os.listdir(p)) if n.endswith('.nex')] if os.path.isdir(p)
                  else [p] if os.path.isfile(p) else []):
            if since is not None and os.path.getmtime(f) < since:
                continue
            old = open(f, 'rb').read()
            new = zt.automap_off(old)
            if new != old:
                open(f, 'wb').write(new)
            try:
                bad = nextboot.automap_check(f)
            except (ValueError, RuntimeError, KeyError) as e:      # a start the boot model does not follow
                unmodelled.append('%s (%s)' % (os.path.basename(f), e))
                bad = []
            if bad:
                raise ValueError('%s: %s' % (f, '; '.join(bad)))
            if z80 and str(z80).lower().endswith('.z80'):
                fails, warns = nextboot.nexload_check(f, z80)
                if fails:
                    raise ValueError('%s: %s' % (f, '; '.join(fails)))
                notes += ['%s: %s' % (os.path.basename(f), w) for w in warns]
            done.append(os.path.basename(f))
    if done:
        print('Automap   : DivMMC automap off at start, booted from $0A = 0x11: %d build(s)%s' % (
            len(done), '; boot not followed for %s' % ', '.join(unmodelled) if unmodelled else ''))
    for n in notes:
        print('NEXLOAD   : %s' % n)


def cmd_auto(a):
    """auto, then every output starts with DivMMC automap off (finish_outputs)."""
    started = time.time() - 2                    # mtime resolution: a build written in this run is at or after this
    r = _cmd_auto(a)
    if r is not False:
        name = os.path.splitext(os.path.basename(a.z80))[0]
        finish_outputs([a.out or os.path.join(os.path.dirname(os.path.abspath(a.z80)), name + '_nexclash')], started, a.z80)
    return r


def _cmd_auto(a):
    from nexclash.analyse import analyse
    from nexclash.verify import verify
    z80 = a.z80
    name = os.path.splitext(os.path.basename(z80))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(z80)), name + '_nexclash')
    os.makedirs(out, exist_ok=True)
    # An engine may refuse the input before _finish writes its report. Retire the
    # previous run's publication record immediately, while preserving its files.
    with open(os.path.join(out, name + '_report.txt'), 'w') as report:
        report.write('Build started; no patch published yet.\n')
    rep = []
    say = lambda s='': (rep.append(s), print(s))
    pin = _record_pin(z80, a)
    frozen = pin is not None and not getattr(a, 'altrom_fill', None)
    _AUTO.update(rzx=[] if getattr(a, 'decisions', None) or frozen else list(a.rzx or []),
                 quick=getattr(a, 'quick', None), z80=z80, frozen=frozen, unpacked_pc=None)
    _CHECKS.clear()
    if frozen:
        runchecks.add(_CHECKS, 'rom_paths', 'waived', 'record %s pin: %s' % (pin['name'], pin['pin'].get('note', '')),
                      required=False)
    if pin is not None:
        print('Pinned    : %s: %s' % (pin['name'], '--altrom-fill %s (record pin)' % zt.ALTROM_FILL if frozen else
              'pin %s overridden by --altrom-fill %s: an opt-in rework, not the verified build' % (pin['pin'].get('altrom_fill'), zt.ALTROM_FILL)))
    s = Snapshot.get(z80)
    from nexclash.engines import find                       # dedicated engines: nexclash/engines.py
    eng_mod = find(s, a)
    if eng_mod is None and getattr(a, 'tape', None):            # tape sets: only an engine that reads them takes --tape
        sys.exit('Error: --tape given, but no engine that builds from tapes recognises %s (nexclash/tapeset.py)' % z80)
    if eng_mod is not None:
        _AUTO['unpacked_pc'] = getattr(eng_mod, 'UNPACKED_PC', None)
        ok = eng_mod.auto(a, z80, name, out, say)
        finished = _finish(out, name, rep)
        return finished and ok is not False
    if s.machine != '48K' and len(s.ram()) > 49152:
        say('128K snapshot: sprite patching supports 48K games only; plain conversion only.')
    prof = identify(s.memory[0:65536])
    eng = prof['engine']
    say('Game      : %s' % name)
    say('Engine    : %s%s' % (eng, (' (%s)' % prof['game']) if 'game' in prof else ''))
    for n in prof.get('notes', []):
        say('            note: ' + n)
    if prof.get('hint'):
        say('            ' + prof['hint'])
    json.dump({k: v for k, v in prof.items()}, open(os.path.join(out, name + '_profile.json'), 'w'), indent=1)
    rzxs = list(a.rzx or [])
    dec = json.load(open(a.decisions)) if getattr(a, 'decisions', None) else None
    if dec is not None:
        a.no_record = True
        say('Rebuild   : from stored build decisions %s - no analysis, no verification (the evidence '
            'record holds those)' % os.path.basename(a.decisions))
    if not a.no_record:
        t = time.time()
        auto = os.path.join(out, name + '_auto.rzx')
        r = do_record(a, z80, auto)
        say('Recording : %s  (%.0fs; start=%s; inputs=%s; %s rooms; %d frames)' % (
            os.path.basename(auto), time.time() - t, r['start'], r['inputs'], r.get('rooms', '?'), r['frames']))
        if r['inputs'].startswith('none') or r['start'] == 'none detected':
            say('            weak recording: try --start/--keys, or send your own RZX (--rzx)')
        rzxs.insert(0, auto)
        if not frozen:
            _AUTO['rzx'] = list(rzxs)           # the ROM path check replays the automatic recording too
    if not rzxs and dec is None:
        say('No recording: plain conversion uses the converter default tail (unchecked).')
    if eng in ('dizzy5', 'dizzy5_like'):
        return _auto_dizzy5(a, s, z80, name, out, rzxs, say, rep, dec)
    if eng == 'tid_mirror' and prof.get('ok'):
        return _auto_dizzy6(a, s, z80, name, out, rzxs, prof, say, rep, dec)
    tid = eng == 'tid' and prof.get('ok')
    analyses = []
    for r in ([] if dec is not None else rzxs):
        t = time.time()
        an = analyse(prof if tid else None, r, s.sp, stop=a.quick)
        analyses.append((r, an))
        ev = an['events']
        say('Analysis  : %s (%.0fs) %s' % (os.path.basename(r), time.time() - t,
            ('plots %s, boxes %s, pixel tests %s, player-dependent %s' % (
                ev.get('plot (not drawn)', 0) + ev.get('plot (drawn)', 0), ev.get('box (drawn)', 0) + ev.get('box (not drawn)', 0),
                ev.get('pixel tests', 0), ev.get('PIXEL TESTS THAT DEPEND ON THE PLAYER', 0))) if tid else 'access scan'))
    an = _combine([x for _, x in analyses]) if analyses else None
    fp = _fingerprint(s.memory, prof) if tid and dec is None else None
    if fp:
        for r, x in analyses:
            if not r.endswith('_auto.rzx'):
                _learn(fp, name, x['stack_low_water'], os.path.basename(r))
        ev = _evidence(fp)
        if an is not None and ev.get('stack_low_water', 65536) < an['stack_low_water']:
            an['stack_low_water'] = ev['stack_low_water']
            say('Evidence  : stack used down to 0x%04X (proven by %s)' % (ev['stack_low_water'], ev.get('source')))
    if dec is not None:
        an = _an_from_decisions(dec)
    elif an is not None:
        _write_decisions(out, name, an)
    plain = os.path.join(out, name + '.nex')
    why = B.plain(z80, plain, an)
    say('Plain     : %s  %s' % (os.path.basename(plain), why))
    sprites = os.path.join(out, name + '_sprites.nex')
    if eng == 'dizzy1_xor':                                    # Dizzy 1: every figure on Layer 2
        from nexclash import dizzy1 as _d1
        if a.strategy not in (None, 'altrom'):
            say('            note: the Dizzy 1 engine is altrom-only; --strategy %s ignored' % a.strategy)
        _d1.auto(a, z80, sprites, say, rzxs if dec is None else [], _boot)
    elif eng == 'tid_legacy':
        if a.strategy not in (None, 'printer'):
            say('            note: dedicated builder is printer-only; --strategy %s ignored' % a.strategy)
        mod = __import__('dizzy_patch')
        p = mod.DizzyPatch()
        conv = zt.convert(z80, sprites, None, True, quiet=True, patch=p)
        _boot(say, z80, sprites, p, conv)
        say('Sprites   : %s  (dedicated builder; verified during development)' % os.path.basename(sprites))
    elif tid:
        if an is None:
            say('Sprites   : not built - needs a recording to prove the patch is safe'); return _finish(out, name, rep)
        strat, reason, tail = B.choose_tid_strategy(_SnapInfo(s), an, a.strategy)
        if strat is None:
            say('Sprites   : not built - ' + reason)
            if not an['rom_used'] and s.sp - an['stack_low_water'] < 54:
                say('            the recordings prove only %d bytes of dead stack below SP 0x%04X (54 needed).'
                    % (s.sp - an['stack_low_water'], s.sp))
                say('            Record a longer RZX (open the inventory, talk, lose a life) and rerun with --rzx.')
            return _finish(out, name, rep)
        if dec is not None:
            patch = B.TidPatch(prof, strat, tail)
            conv = zt.convert(z80, sprites, None, True, quiet=True, patch=patch)
            _boot(say, z80, sprites, patch, conv)
            say('Sprites   : %s  (%s: %s; %d patterns; rebuilt, not re-verified)' % (
                os.path.basename(sprites), strat, reason, patch.num_patterns))
            return _finish(out, name, rep)
        if any(x['virtual_read_needed'] for _, x in analyses):
            say('Sprites   : not built - game logic reads the player\'s pixels (needs a virtual read;')
            say('            see PLAYBOOK step 4). Send this report + RZX to the agent.'); return _finish(out, name, rep)
        if any(x['self_modified_sites'] for _, x in analyses):
            say('Sprites   : not built - the game writes to a patch site (self-modifying code)'); return _finish(out, name, rep)
        patch = B.TidPatch(prof, strat, tail)
        conv = zt.convert(z80, sprites, None, True, quiet=True, patch=patch)
        _boot(say, z80, sprites, patch, conv)
        say('Sprites   : %s  (%s: %s; %d patterns%s)' % (os.path.basename(sprites), strat, reason, patch.num_patterns,
                                                       '' if prof.get('box') else '; no box hook'))
        ok = True
        for r, _ in analyses:
            t = time.time()
            v = verify(prof, patch, r, stop=a.quick)
            ok &= v['passed']
            say('Verify    : %s %s (%.0fs)' % (os.path.basename(r), 'PASSED' if v['passed'] else 'FAILED', time.time() - t))
            say('            ' + ', '.join('%s %d' % kv for kv in sorted(v['stats'].items())))
            for e in v['examples']:
                say('            example: %s' % (e,))
        if not ok:
            say('RESULT    : sprite build FAILED verification - do not use; send this folder to the agent')
    else:
        say('Sprites   : not built - unknown engine. Add it with an AI assistant: python nexclash.py new %s' % os.path.basename(z80))
    return _finish(out, name, rep)


def _auto_dizzy5(a, s, z80, name, out, rzxs, say, rep, dec=None):
    """Dizzy V engine: optional loader pre-run, one analysis pass per RZX, plain + sprite build,
    differential verify."""
    from nexclash import dizzy5 as D5
    from nexclash.loader import prerun
    if not rzxs:
        say('Plain     : %s  %s' % (name + '.nex', B.plain(z80, os.path.join(out, name + '.nex'),
                                                     _an_from_decisions(dec) if dec else None)))
        say('Sprites   : not built - needs a recording (%s)' % (
            'the loader start state is replayed from it' if dec else 'to prove the patch is safe'))
        return _finish(out, name, rep)
    src = z80
    prof = D5.identify5(s.memory[0:65536])
    if not (prof and prof.get('engine') == 'dizzy5'):
        pre = os.path.join(out, name + '_start.z80')
        ok = lambda mem: (D5.identify5(mem) or {}).get('engine') == 'dizzy5'
        path, frame, pc = prerun(rzxs[0], ok, pre)
        if path is None:
            say('Start     : engine never appears in %s - send this folder to the agent' % os.path.basename(rzxs[0]))
            return _finish(out, name, rep)
        src = path
        prof = D5.identify5(Snapshot.get(path).memory[0:65536])
        say('Start     : loader snapshot; game relocated by frame %d of %s -> start state PC=%d (%s)'
            % (frame, os.path.basename(rzxs[0]), pc, os.path.basename(path)))
    json.dump({k: v for k, v in prof.items()}, open(os.path.join(out, name + '_profile.json'), 'w'), indent=1)
    if not prof.get('ok'):
        say('Sprites   : not built - profile incomplete: ' + '; '.join(prof.get('notes', [])))
        return _finish(out, name, rep)
    smem = Snapshot.get(src).memory[0:65536]
    if dec is not None:                        # rebuild: start state from the recording, facts stored
        plain = os.path.join(out, name + '.nex')
        say('Plain     : %s  %s' % (os.path.basename(plain), B.plain(z80, plain, _an_from_decisions(dec))))
        patch = D5.D5Patch(prof, prof['undo_buffer'], prof['undo_size'], strategy=a.strategy or 'altrom')
        sprites = os.path.join(out, name + '_sprites.nex')
        conv = zt.convert(src, sprites, None, True, quiet=True, patch=patch)
        _boot(say, src, sprites, patch, conv)
        say('Sprites   : %s  (%s; rebuilt, not re-verified)' % (os.path.basename(sprites), patch.strategy))
        return _finish(out, name, rep)
    ans = []
    for r in rzxs:
        t = time.time()
        x = D5.analyse5(prof, r, s.sp, stop=a.quick)
        ans.append((r, x))
        ev = x['events']
        say('Analysis  : %s (%.0fs) plots %d, erases %d, frames %s, overwrites while drawn %d (visual only)' % (
            os.path.basename(r), time.time() - t, ev.get('plot (not drawn)', 0) + ev.get('plot (DRAWN)', 0),
            ev.get('erase (drawn)', 0) + ev.get('erase (NOT DRAWN)', 0), len(x['frames']),
            sum(n for (pc, cls, when), n in x['diff_writes'] if when == 'drawn' and cls != 'xor')))
    an = _combine([x for _, x in ans])
    an['fa'] = bytes(min(v for v in col if v) if any(col) else 0 for col in zip(*[x['fa'] for _, x in ans])) \
        if len(ans) > 1 else ans[0][1]['fa']
    _write_decisions(out, name, an)
    plain = os.path.join(out, name + '.nex')
    say('Plain     : %s  %s' % (os.path.basename(plain), B.plain(z80, plain, an)))
    why = [w for _, x in ans for w in D5.refusals(prof, x, smem)]
    # hook page = ROM copy; the game must never read the ROM bytes the hooks replace
    patch = D5.D5Patch(prof, prof['undo_buffer'], prof['undo_size'], strategy=a.strategy or 'altrom')
    lo, hi = D5.ORG, D5.ORG + len(patch.code) + 8 * prof['num_frames'] + 20
    if any(x['rd_game'][q] for _, x in ans for q in range(lo, hi)):
        why.append('the game reads ROM 0x%04X-0x%04X (hook page area)' % (lo, hi))
    # start-up tail goes in the undo buffer: written by every plot before the eraser reads it
    U = prof['undo_buffer']
    if any(x['fa_game'][q] == 1 for _, x in ans for q in range(U, U + prof['undo_size'])):
        why.append('undo buffer is read before it is written (tail location not proven)')
    if why:
        say('Sprites   : not built - ' + why[0])
        for w_ in why[1:4]:
            say('            ' + w_)
        return _finish(out, name, rep)
    sprites = os.path.join(out, name + '_sprites.nex')
    conv = zt.convert(src, sprites, None, True, quiet=True, patch=patch)
    _boot(say, src, sprites, patch, conv)
    # every ROM byte the game reads in 0x2000-0x3FFF must read the same from the slot-1 page
    from skoolkit import ROM48, read_bin_file
    rom = read_bin_file(ROM48, 16384)
    wrong = [q for q in range(0x2000, 0x4000) if any(x['rd_game'][q] for _, x in ans)
             and patch.page[q - 0x2000] != rom[q]]
    if wrong:
        os.remove(sprites)
        say('Sprites   : not built - slot-1 page differs from ROM at %d byte(s) the game reads (first 0x%04X)'
            % (len(wrong), wrong[0]))
        return _finish(out, name, rep)
    say('ROM page  : matches the ROM at all %d ROM bytes the recordings read in 0x2000-0x3FFF' % sum(
        1 for q in range(0x2000, 0x4000) if any(x['rd_game'][q] for _, x in ans)))
    say('Sprites   : %s  (%s: hooks in a ROM copy at 0x%04X, tail in the undo buffer 0x%04X; %d patterns)'
        % (os.path.basename(sprites), patch.strategy, D5.ORG, U, patch.num_patterns))
    ok = True
    from nexclash.dizzy5 import verify5
    for r, _ in ans:
        t = time.time()
        v = verify5(prof, patch, r, stop=a.quick)
        ok &= v['passed']
        say('Verify    : %s %s (%.0fs)' % (os.path.basename(r), 'PASSED' if v['passed'] else 'FAILED', time.time() - t))
        say('            ' + ', '.join('%s %d' % kv for kv in sorted(v['stats'].items())))
        for e in v['examples']:
            say('            example: %s' % (e,))
    if not ok:
        say('RESULT    : sprite build FAILED verification - do not use; send this folder to the agent')
    return _finish(out, name, rep)


def _boot(say, src, nex, patch, conv):
    """Simulated Next boot (nextboot.py): stub, alt ROM fill, tail -> registers, RAM, ROM view, paging."""
    from nexclash.nextboot import check
    snap, tail_addr, tail = conv[0], conv[1], conv[2]
    try:
        bad = check(nex, src, patch, (tail_addr, tail_addr + len(tail)))
    except Exception as e:          # noqa: BLE001 - report, do not hide
        bad = [('boot simulation error', str(e))]
    say('Boot      : simulated stub%s + tail: %s' % (' + alt ROM fill' if getattr(patch, 'altrom', None) else '',
        'OK (registers, RAM, ROM view, paging, $8C)' if not bad else 'MISMATCH %s' % bad[:3]))


EVIDENCE = os.path.join(HERE, 'nexclash', 'evidence.json')


def _fingerprint(mem, prof):
    import hashlib
    p = prof.get('plotter')
    if p is None:
        return None
    return hashlib.md5(bytes(mem[p:p + 512])).hexdigest()


def _evidence(fp):
    try:
        return json.load(open(EVIDENCE)).get(fp, {})
    except (OSError, ValueError):
        return {}


def _learn(fp, name, low, source):
    try:
        db = json.load(open(EVIDENCE))
    except (OSError, ValueError):
        db = {}
    e = db.setdefault(fp, {'game': name})
    if low >= e.get('stack_low_water', 65536):
        return                                  # nothing learned: the tracked file stays as it is
    e['stack_low_water'] = low
    e['source'] = source
    tmp = EVIDENCE + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(db, f, indent=1)
    os.replace(tmp, EVIDENCE)                   # whole file or none: an interrupted run leaves the old one


def _combine(ans):
    import copy
    from nexclash.analyse import merge_scans
    c = dict(ans[0])
    for x in ans[1:]:
        merge_scans(c, x)                       # rd / wr and, 128K, rbw / rd128 / wr128
        c['rom_used'] |= x['rom_used']
        c['printer_buffer_touched'] |= x['printer_buffer_touched']
        c['stack_low_water'] = min(c['stack_low_water'], x['stack_low_water'])
    return c


DECISION_KEYS = ('stack_low_water', 'rom_used', 'printer_buffer_touched', 'pb_5b00_5b50_touched', 'altrom_hooks_read')


def _decisions(an):
    """The few analysis facts the plain / sprite builds depend on (build.plain, choose_tid_strategy):
    stored per game (docs/records) so a rebuild needs no recording (`auto --decisions FILE`)."""
    rd, wr = an['rd'], an['wr']
    return {'stack_low_water': an['stack_low_water'], 'rom_used': bool(an['rom_used']),
            'printer_buffer_touched': bool(an['printer_buffer_touched']),
            'pb_5b00_5b50_touched': any(rd[q] or wr[q] for q in range(0x5B00, 0x5B50)),
            'altrom_hooks_read': any(rd[B.ALTROM_HOOKS[0]:B.ALTROM_HOOKS[1]])}


def _an_from_decisions(d):
    """An analysis stand-in with exactly the stored facts (what build.plain and choose_tid_strategy read)."""
    missing = [k for k in DECISION_KEYS if k not in d]
    if missing:
        raise ValueError('decisions file lacks %s' % missing)
    rd, wr = bytearray(65536), bytearray(65536)
    if d['pb_5b00_5b50_touched']:
        rd[0x5B00] = 1
    if d['altrom_hooks_read']:
        rd[B.ALTROM_HOOKS[0]] = 1
    return {'rd': rd, 'wr': wr, 'stack_low_water': d['stack_low_water'], 'rom_used': d['rom_used'],
            'printer_buffer_touched': d['printer_buffer_touched']}


def _write_decisions(out, name, an, extra=None):
    d = dict(_decisions(an), **(extra or {}))
    json.dump(d, open(os.path.join(out, name + '_decisions.json'), 'w'), indent=1)
    return d


_AUTO = {}                  # cmd_auto's recordings, for the ROM path check in _finish
_CHECKS = runchecks.RUN     # this run's check status (nexclash/runchecks.py): NAME_checks.json + the Checks line


def _rom_paths_known(z80):
    """The ROM differences this snapshot's record accepts ("rom_paths_known": [{image, from, to, why}], hex
    addresses; Knight Tyme's Bridge star map), or a rework's whose inputs hold this snapshot (Lode Runner 128K):
    [(image, lo, hi, why)] for nextboot.rom_paths, () when none."""
    import hashlib
    from nexclash import records
    if not z80:
        return ()
    h = hashlib.md5(open(z80, 'rb').read()).hexdigest()
    rec = next((r for r in records.all_records() if r['inputs']['snapshot'].get('md5') == h and r.get('rom_paths_known')), None)
    if rec is None:                 # an opt-in rework built from its own snapshot (rework "snapshot", its inputs)
        rec = next((x for r in records.all_records() for x in r.get('rework', []) if x.get('rom_paths_known')
                    and any(i.get('md5') == h for i in x.get('inputs', []))), None)
    return [(k['image'], int(k['from'], 16), int(k['to'], 16), k['why']) for k in rec['rom_paths_known']] if rec else ()


def rom_identity():
    """The system ROM verification modelled (NEXCLASH_NEXT_ROM's MD5, else Sinclair's fallback): records.rom_identity."""
    from nexclash import records
    return records.rom_identity() or 'sinclair (no NEXCLASH_NEXT_ROM)'


def _rom_paths(out, rep):
    """docs/REFACTOR.md 7: every ROM byte the original game uses in the recordings against what each
    built .nex gives it on the Next (nextboot.rom_paths; ROM model: nextboot.rom_model()). New builds
    only: a pinned game verifies as it was verified (record pin), a --decisions rebuild replays nothing."""
    import glob
    from nexclash import nextboot
    rzxs, quick = _AUTO.get('rzx'), _AUTO.get('quick')
    nexes = sorted(glob.glob(os.path.join(out, '*.nex')))
    if any(c['check'] == 'rom_paths' for c in _CHECKS):      # waived: the record pin
        return
    if not rzxs or not nexes:
        runchecks.add(_CHECKS, 'rom_paths', 'not run', 'no recordings' if not rzxs else 'no .nex built', required=False)
        return
    t = time.time()
    try:
        known = _rom_paths_known(_AUTO.get('z80'))
        res = nextboot.rom_paths(nexes, rzxs, stop=quick, z80=_AUTO.get('z80'), known=known,
                                 unpacked_pc=_AUTO.get('unpacked_pc'))
    except Exception as e:                  # noqa: BLE001 - the check never ends auto (Knight Tyme, 2026-11-04)
        import traceback
        tb = traceback.extract_tb(e.__traceback__)[-1]
        why = 'the check itself failed (%s: %s, %s line %d)' % (type(e).__name__, e, os.path.basename(tb.filename), tb.lineno)
        rep.append('ROM paths : NOT CHECKED: %s; the builds above stand, their ROM paths are unproven' % why)
        print(rep[-1])
        runchecks.add(_CHECKS, 'rom_paths', 'incomplete', why)
        return
    st, why, cov = runchecks.rom_paths(res, rzxs, nexes)
    runchecks.add(_CHECKS, 'rom_paths', st, why, coverage=cov)
    rep.append('ROM paths : ROM model %s (%.0fs)' % (nextboot.rom_model(), time.time() - t))
    for nex in nexes:
        rep.extend('            ' + x for x in res[nex][1])
    print('\n'.join(rep[-1 - sum(len(res[x][1]) for x in nexes):]))


def _finish(out, name, rep):
    _rom_paths(out, rep)
    from nexclash import nextboot
    try:
        model = nextboot.rom_model()
    except Exception as e:                  # noqa: BLE001 - the model's name is information only
        model = 'unknown (%s)' % e
    rep.append('Checks    : %s' % runchecks.line(_CHECKS))
    print(rep[-1])
    runchecks.write(out, name, _CHECKS, {'rom_model': model, 'rom': rom_identity()})
    rep.append('')
    rep.append('Hardware checklist: starts; player visible and animating; hidden in boxes/room changes;')
    rep.append('title music unchanged. Problems: record an RZX (Fuse, autosave OFF) and send it.')
    open(os.path.join(out, name + '_report.txt'), 'w').write('\n'.join(rep) + '\n')
    print('Output    : %s' % out)
    return not any('FAILED' in line or 'MISMATCH' in line for line in rep) and not any(
        c['status'] == 'fail' for c in _CHECKS)


def main():
    if sys.argv[1:2] == ['record'] and '--classic' not in sys.argv[2:]:         # the search recorder: its own options
        from nexclash import search
        return search.main(sys.argv[2:], prog='nexclash.py record')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd', required=True)
    from nexclash import nxcout                         # .nxc output of patch / new / auto
    for cmd in ('auto', 'patch', 'new'):
        p = sub.add_parser(cmd); p.add_argument('z80'); p.add_argument('--rzx', action='append')
        p.add_argument('--no-record', action='store_true'); p.add_argument('-o', '--out')
        p.add_argument('--tape', action='append', help='a tape file of the game (.tap/.tzx), for a game built from its '
                       'tapes and a start state (nexclash/tapeset.py); repeatable, in order (Side A, then Side B)')
        p.add_argument('--quick', type=int, help='analyse/verify only the first N frames of each recording')
        p.add_argument('--strategy', choices=B.STRATEGIES,
                       help='patch memory: altrom (default where proven), printer or slot1 (reproduce old builds)')
        rec_args(p)
        p.add_argument('--ink', help="rainbow engine: sprite ink colour (white, black, blue, #RRGGBB)")
        p.add_argument('--outline', help="rainbow engine: mask-only pixels (black, blue, transparent, #RRGGBB)")
        p.add_argument('--class-colours', help='rainbow engine: JSON {"pages": {"D6": 1}, "palettes": {"1": {"ink": "#00FF00"}}}')
        p.add_argument('--allow-60hz', action='store_true', help='do not force 50 Hz video (outputs then differ from the verified MD5s)')
        p.add_argument('--next-rom', help="NextZXOS's enNextZX.rom (or its 16K ROM3), copied from your card: the boot "
                       "model and the ROM path check use its ROMs as the Next's (default $NEXCLASH_NEXT_ROM; never in the repo)")
        p.add_argument('--altrom-fill', choices=['whole', 'rom3'], help="alt ROM image 1: whole = Sinclair's ROM + the "
                       "build's bytes (default for new builds), rom3 = NextZXOS's ROM3 + the hook bytes (the games verified "
                       "before 2026-11-04 keep it through their record's pin; naming either here overrides the pin)")
        p.add_argument('--decisions', help='rebuild from stored build decisions (docs/records); no recording, no verification')
        p.add_argument('--engine', choices=['wally', 'rainbow'], help="the frozen / deprecated first version instead of its successor: "
                       "wally (record wally) instead of wally2, rainbow (record rainbow) instead of rainbow_z80n")
        nxcout.add_args(p)
    p = sub.add_parser('contribute'); p.add_argument('name', help='game name (zip name)')
    p.add_argument('--report', action='append', help='nexclash report(s) to include (GAME_report.txt)')
    p.add_argument('--note', help='one line for the maintainers'); p.add_argument('--base', help='reviewed ancestor override (default: current merge base with origin/main)'); p.add_argument('-o', '--output')
    p.add_argument('--exclude', action='append', help='explicitly omit an unrelated changed path (repeatable; recorded in metadata)')
    p = sub.add_parser('identify'); p.add_argument('z80')
    p = sub.add_parser('record'); p.add_argument('z80'); p.add_argument('-o', '--output'); rec_args(p)
    p.add_argument('--classic', action='store_true', help='the first recorder (see the module docstring)')
    p = sub.add_parser('convert'); p.add_argument('z80'); p.add_argument('--rzx', action='append'); p.add_argument('-o', '--output')
    p.add_argument('--tail', type=lambda v: int(v, 0), help='start-up tail address (128K: must end below 0xC000)')
    p.add_argument('--allow-60hz', action='store_true', help='do not force 50 Hz video')
    p = sub.add_parser('verify'); p.add_argument('z80'); p.add_argument('--rzx', action='append', required=True)
    p.add_argument('--allow-60hz', action='store_true', help='do not force 50 Hz video')
    p.add_argument('--strategy', choices=B.STRATEGIES)
    p = sub.add_parser('recolour', help='painted colour sheet -> <build>_painted.nex in a second (nexclash/recolour.py)')
    p.add_argument('nex', help='the built <game>_sprites.nex'); p.add_argument('colours', help='the painted <game>_PAINTING_SPRITES.png, or a colours .json')
    p.add_argument('--layout', help='painting layout json (default: next to the PNG)')
    p.add_argument('--game', help='record name (default: the engine that recognises the .nex)'); p.add_argument('-o', '--output')
    p.add_argument('--onto', help='the colour map the build holds now (default: found by reproducing the build)')
    p.add_argument('--replace', action='store_true', help='start from the sheet\'s own map, not the build\'s')
    p = sub.add_parser('rzx'); p.add_argument('action', choices=['info', 'merge', 'strip', 'extract']); p.add_argument('files', nargs='+')
    p.add_argument('-o', '--output')
    for cmd in ('inspect', 'scan', 'isr', 'cost', 'preview'):
        p = sub.add_parser(cmd); p.add_argument('z80')
        if cmd == 'inspect':
            continue
        p.add_argument('--rzx', action='append', help='recording(s) to play (default: free run)')
        p.add_argument('--frames', type=int, help='free run: frames (default 500)')
        p.add_argument('--keys', help='free run: key schedule, e.g. "5-14:SPACE; 30-:N" (K:LEFT... = Kempston)')
        p.add_argument('--stop', type=int, help='RZX: stop after N frames')
        if cmd == 'scan':
            p.add_argument('--range', action='append', help='LO-HI or bankN:0xC000-0xFFFF (repeatable)')
            p.add_argument('--after', type=lambda v: int(v, 0), help='count only once PC reaches this address')
            p.add_argument('--writers', action='store_true', help='per --range: the instructions that write / read it, with counts')
        if cmd == 'cost':
            p.add_argument('--at', type=lambda v: int(v, 0), required=True, help='routine entry address')
            p.add_argument('--group', choices=['A', 'BC', 'DE', 'HL', 'IX', 'IY'], help='break down by register at entry')
        if cmd == 'preview':
            p.add_argument('--at', help='frames to show, e.g. 100,600,1200 (default: 8 evenly spaced)')
            p.add_argument('--every', type=int, help='a shot every N frames (max 24)')
            p.add_argument('--plot', action='append', type=lambda v: int(v, 0), help='plot routine entry: colour what it draws, per caller (repeatable)')
            p.add_argument('--buffer', help='back buffer ADDR:STRIDE:LINES (e.g. 0x5B00:32:128) drawn next to the screen')
            p.add_argument('-o', '--out', default='preview.png', help='contact sheet (PNG)')
    a = ap.parse_args()
    if getattr(a, 'altrom_fill', None):
        zt.ALTROM_FILL = a.altrom_fill
    if getattr(a, 'next_rom', None):
        from nexclash import nextboot
        nextboot.NEXT_ROM = a.next_rom
    if getattr(a, 'allow_60hz', False):
        zt.ALLOW_60HZ = True
        print('Video     : --allow-60hz: 50 Hz is NOT forced; the .nex MD5s differ from the verified builds')
    if a.cmd == 'inspect':
        from nexclash import snapinfo
        print(snapinfo.report(a.z80))
    elif a.cmd == 'scan':
        from nexclash import memscan
        print(memscan.scan(a.z80, a.rzx, a.frames, a.keys, a.range, a.stop, a.after, a.writers)[0])
    elif a.cmd == 'isr':
        from nexclash import isrinfo
        print(isrinfo.isr(a.z80, a.rzx, a.frames, a.keys, a.stop)[0])
    elif a.cmd == 'cost':
        from nexclash import drawcost
        print(drawcost.cost(a.z80, a.at, a.rzx, a.frames, a.keys, a.stop, a.group)[0])
    elif a.cmd == 'preview':
        from nexclash import preview
        buf = tuple(int(x, 0) for x in a.buffer.split(':')) if a.buffer else None
        at = [int(x) for x in a.at.split(',')] if a.at else None
        print(preview.preview(a.z80, a.rzx, a.out, at, a.every, a.plot, buf, a.frames, a.keys, a.stop)[0])
    elif a.cmd == 'auto':
        if cmd_auto(a) is False:
            return 1
        nxcout.package(a)
        return 0
    elif a.cmd in ('patch', 'new', 'contribute'):
        from nexclash import userflow as U
        sys.exit(U.cmd_patch(a, cmd_auto) if a.cmd == 'patch' else U.cmd_new(a, cmd_auto) if a.cmd == 'new'
                 else U.cmd_contribute(a))
    elif a.cmd == 'identify':
        prof = identify(Snapshot.get(a.z80).memory[0:65536])
        print(json.dumps(prof, indent=1))
    elif a.cmd == 'record':
        out = a.output or os.path.splitext(a.z80)[0] + '_auto.rzx'
        print(do_record(a, a.z80, out))
    elif a.cmd == 'convert':
        from nexclash.analyse import analyse
        out = a.output or os.path.splitext(a.z80)[0] + '.nex'
        try:
            if a.tail is not None:
                zt.convert(a.z80, out, a.tail, True, quiet=True)
                finish_outputs([out])
                print('tail at 0x%04X (requested) ->' % a.tail, out)
                return
            s = Snapshot.get(a.z80)
            an = _combine([analyse(None, r, s.sp) for r in a.rzx]) if a.rzx else None
            print(B.plain(a.z80, out, an), '->', out)
            finish_outputs([out])
        except ValueError as e:
            sys.exit('Error: %s' % e)
    elif a.cmd == 'verify':
        a.no_record, a.out, a.quick = True, None, None
        a.start = a.script = a.keys = None
        a.strategy = getattr(a, 'strategy', None)
        return 1 if cmd_auto(a) is False else 0
    elif a.cmd == 'recolour':
        from nexclash import recolour
        try:
            recolour.run(a.nex, a.colours, a.layout, a.game, a.output, onto=a.onto, replace=a.replace)
        except ValueError as e:
            sys.exit('recolour refused: %s' % e)
    elif a.cmd == 'rzx':
        if a.action == 'info':
            for f in a.files:
                print(rzxmod.info(f))
        elif a.action == 'extract':
            o, ext = rzxmod.extract(a.files[0], a.output)
            print('snapshot 0 (%s) -> %s' % (ext, o))
        elif a.action == 'strip':
            out = a.output or os.path.splitext(a.files[0])[0] + '_stripped.rzx'
            print('dropped %d autosave snapshot(s)' % rzxmod.strip(a.files[0], out))
            print(rzxmod.info(out))
        else:
            rzxmod.merge(a.files, a.output or 'merged.rzx')
            print(rzxmod.info(a.output or 'merged.rzx'))


if __name__ == '__main__':
    from nexclash.machine import Refused
    try:
        sys.exit(main())
    except Refused as e:
        sys.exit('nexclash: ' + str(e))
