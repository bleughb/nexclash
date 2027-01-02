"""The build core: everything `nexclash.py` runs that makes a .nex or judges it (auto / patch / new / verify /
convert / recolour / rzx / identify / contribute), and the argument parsers of those commands.

records.ALWAYS names this file: a change here can alter a built .nex or a verification outcome, so every game's
evidence depends on it. Development-only commands (record, inspect, scan, isr, cost, preview) are in devcli.py and
are not dependencies; nexclash.py is only the launcher (command table + routing). Keep this file free of them."""
import argparse, importlib, json, os, sys, tempfile, time

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))     # the repository folder

from skoolkit.snapshot import Snapshot
from nexclash.identify import identify
from nexclash import recorder, rzx as rzxmod, build as B, z80tonex as zt, runchecks
from nexclash.machine import parse_inputs, FAST

def _game(name):
    """A game or engine module by name, imported when the generic path reaches it (like engines.find): the build core
    holds no import of a game module (tools/poolcheck.py). Each record whose games take that path lists the module."""
    return importlib.import_module('nexclash.' + name)


COMMANDS = ('auto', 'patch', 'new', 'contribute', 'identify', 'convert', 'verify', 'recolour', 'rzx')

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




def _record_pin(z80, a):
    """An existing game keeps the shared behaviour it was verified with (Dean, 2026-11-04: games are
    self-contained, validated against what made them): a record whose snapshot this is may carry
    "pin" {"altrom_fill": "rom3"}, applied unless the command line names its own --altrom-fill (the
    opt-in rework to the new standard). New games and other snapshots get the new defaults."""
    import hashlib
    from nexclash import recstore
    h = hashlib.md5(open(z80, 'rb').read()).hexdigest()
    zt.PLAIN_ROM = next((r['plain_rom'] for r in recstore.all_records() if r['inputs']['snapshot'].get('md5') == h and r.get('plain_rom')), None)
    rec = next((r for r in recstore.all_records() if r['inputs']['snapshot'].get('md5') == h and r.get('pin')), None)
    if rec is None:
        return None
    if rec['pin'].get('altrom_fill') and not getattr(a, 'altrom_fill', None):
        zt.ALTROM_FILL = rec['pin']['altrom_fill']
    return rec


def plain_start(nex, z80, remarks=None):
    """The converter's own plain build (build.plain; an engine boots its builds itself: `Boot`) booted to the game and held against its snapshot
    (nextboot.check: registers, memory, ROM, paging). remarks: a list that takes what was not compared
    -> (problems, '' or why the boot was not followed). Nothing else boots a plain build; El Capitan Trueno's first one
    crashed at once (its start-up tail lay above 0xC000)."""
    from nexclash import nextboot
    try:
        _, at, n = nextboot.tail_of(nex)
    except ValueError as e:                                    # not a start-up of z80tonex's: nothing to hold it against
        return [], str(e)[:160]
    try:
        bad = nextboot.check(nex, z80, zt.plain_patch(zt.load_snapshot(z80)), (at, at + n), remarks=remarks)
        own = [b for b in bad if b[0].startswith('MMU') or b[0].startswith('slots 0/1') and b[2][0] >= 0x2000]     # build.plain's own page in slot 1 is no fault
        if own and remarks is not None:
            remarks.append('0x2000-0x3FFF not compared, a page of the build\'s own')
        return [b for b in bad if b not in own], ''
    except (ValueError, RuntimeError, KeyError) as e:          # it ran away: what a crash looks like here
        return [('the start never reaches the game', str(e)[:200])], ''


def plain_selfcheck():
    """plain_start on a made-up snapshot: the plain build passes; a changed byte of memory and another start address are both seen; and a
    recording with an emulator's autosaves is replayed without them, the toolkit's own as it is. -> failures"""
    import contextlib, io
    bad = []
    z80 = bytearray(30 + 49152)
    z80[6:8], z80[8:10], z80[12] = b'\x00\x80', b'\x00\x70', 2              # v1 header: PC 0x8000, SP 0x7000, uncompressed
    z80[30 + 0x4000:30 + 0x4002] = b'\x18\xFE'                     # JR $
    with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()):
        src, nex = os.path.join(d, 'a.z80'), os.path.join(d, 'a.nex')
        with open(src, 'wb') as f:
            f.write(z80)
        B.plain(src, nex)
        finish_outputs([nex], None, src)
        if plain_start(nex, src) != ([], ''):
            bad.append('a good plain build: %s' % (plain_start(nex, src),))
        for what, at, v in (('a changed byte of memory', 30 + 0x5000, 0x55), ('another border and start', 6, 0x04)):
            other = bytearray(z80)
            other[at] ^= v                                            # the build is held against a snapshot it was not made from
            with open(os.path.join(d, 'b.z80'), 'wb') as f:
                f.write(other)
            if plain_line(nex, os.path.join(d, 'b.z80'))[1] and not plain_start(nex, os.path.join(d, 'b.z80'))[1]:
                bad.append('not seen: ' + what)
        # a 128K program saved with ROM 0 paged, on a machine without the system's ROMs: it passes, and the line says what was not compared
        h = bytearray(86)
        h[8:10], h[27], h[28], h[29], h[30], h[32:34], h[34], h[35] = b'\x00\x70', 1, 1, 1, 54, b'\x00\x80', 4, 0
        with open(os.path.join(d, 'c.z80'), 'wb') as f:
            f.write(bytes(h) + b''.join(b'\xFF\xFF' + bytes([b + 3]) + (b'\x18\xFE' if b == 2 else b'').ljust(16384, b'\0') for b in range(8)))
        from nexclash import nextboot
        B.plain(f.name, nex)
        finish_outputs([nex], None, f.name)
        roms, nextboot.system_roms = nextboot.system_roms, lambda: None
        try:
            said = plain_line(nex, f.name)
        finally:
            nextboot.system_roms = roms
        if not said[1] or nextboot.ROM0_UNSEEN not in said[0]:
            bad.append('a ROM that was not compared is not said: %s' % (said,))
        B.plain(src, nex)
        finish_outputs([nex], None, src)
        place, zt.choose_tail_addr = zt.choose_tail_addr, lambda *_, **__: (0xFF00, 'on purpose')      # its own paging takes it away: a crash
        try:
            zt.convert(src, nex, None, True, quiet=True)
        finally:
            zt.choose_tail_addr = place
        if plain_line(nex, src)[1]:
            bad.append('not seen: a start-up tail above 0xC000')
        for creator, same in (('Fuse', False), ('nexclash', True)):
            r = os.path.join(d, creator + '.rzx')
            rzxmod.write_rzx(r, [(bytes(z80), [(10, [])])] * 2, creator=creator)
            got = _no_autosaves(r, d, 0)
            if (got == r) != same or (not same and rzxmod.autosave_snapshots(got)):
                bad.append('autosaves of a recording by %s' % creator)
    return bad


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
    return done


def plain_line(nex, z80):
    """plain_start in words for the report -> (line, good)"""
    left = []
    bad, why = plain_start(nex, z80, left)
    f = os.path.basename(nex)
    if bad:
        return 'Plain boot: %s does NOT start as the snapshot does, do not use it: %s' % (f, str(bad[0])[:300]), False
    return 'Plain boot: %s %s' % (f, 'not followed (%s)' % why if why else 'reaches the game with the snapshot\'s registers%s' % (' and memory; ' + '; '.join(left) if left else ', memory and ROM')), True


def cmd_auto(a):
    """auto, then every output starts with DivMMC automap off (finish_outputs). Also when auto returns False (its
    verification or a check failed, the builds written): the outputs are the builds' bytes, so a failed verification
    is reported once, never also as every output's MD5 (Nodes of Yesod, 2026-12-13). The status stays False."""
    started = time.time() - 2                    # mtime resolution: a build written in this run is at or after this
    r = _cmd_auto(a)
    name = os.path.splitext(os.path.basename(a.z80))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.z80)), name + '_nexclash')
    done = finish_outputs([out], started, a.z80)
    if _AUTO.get('plain') and name + '.nex' in done and not os.environ.get('NEXCLASH_BUILD_ONLY'):      # a rebuild proves the bytes
        print(plain_line(_AUTO['plain'], a.z80)[0])
    return r


def _cmd_auto(a):
    from nexclash.analyse import analyse
    from nexclash.verify import verify
    z80 = a.z80
    from nexclash.recstore import not_supported
    if not_supported(z80):
        sys.exit('Error: ' + not_supported(z80))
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
    _AUTO.update(rzx=[] if getattr(a, 'decisions', None) else list(a.rzx or []),
                 quick=getattr(a, 'quick', None), z80=z80, frozen=frozen, unpacked_pc=None, sd_known=[], plain=None,
                 started=time.time() - 2)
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
        from nexclash import figpaint, steady
        figpaint.option(eng_mod, out, name, say)            # the outline on/off option, from the patterns alone
        steady.option(eng_mod, a, z80, out, name, say)      # "No busy-scene slowdown", when the engine declares it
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
        return _game('dizzy5').auto_generic(sys.modules[__name__], a, s, z80, name, out, rzxs, say, rep, dec)
    if eng == 'tid_mirror' and prof.get('ok'):
        return _game('dizzy6').auto_tid_mirror(sys.modules[__name__], a, s, z80, name, out, rzxs, prof, say, rep, dec)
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
    plain = os.path.join(out, name + '.nex')
    why = B.plain(z80, plain, an)
    _AUTO['plain'] = plain
    if dec is None and an is not None:
        _write_decisions(out, name, an)     # after build.plain: its facts (B.PLAIN_FACTS) go with the decisions
    say('Plain     : %s  %s' % (os.path.basename(plain), why))
    sprites = os.path.join(out, name + '_sprites.nex')
    if eng == 'dizzy1_xor':                                    # Dizzy 1: every figure on Layer 2
        _d1 = _game('dizzy1')
        if a.strategy not in (None, 'altrom'):
            say('            note: the Dizzy 1 engine is altrom-only; --strategy %s ignored' % a.strategy)
        _d1.auto(a, z80, sprites, say, rzxs if dec is None else [], _boot)
    elif eng == 'tid_legacy':
        if a.strategy not in (None, 'printer'):
            say('            note: dedicated builder is printer-only; --strategy %s ignored' % a.strategy)
        mod = _game('dizzy_patch')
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
    from nexclash import sdauto                    # SD save: detection decides (docs/SDSAVE_AUTO.md)
    _AUTO['sd_known'] = sdauto.generic(a, z80, name, out, say, os.path.isfile(sprites) and
                                       os.path.getmtime(sprites) >= _AUTO['started'])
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
            'altrom_hooks_read': any(rd[B.ALTROM_HOOKS[0]:B.ALTROM_HOOKS[1]]),
            **(an.get('plain_facts') or {})}     # build.plain's facts from the access scan, once it has run (B.PLAIN_FACTS)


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
            'printer_buffer_touched': d['printer_buffer_touched'], 'from_decisions': True,
            'plain_facts': {k: d[k] for k in B.PLAIN_FACTS if k in d}}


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
    from nexclash import recstore
    if not z80:
        return ()
    h = hashlib.md5(open(z80, 'rb').read()).hexdigest()
    rec = next((r for r in recstore.all_records() if r['inputs']['snapshot'].get('md5') == h and r.get('rom_paths_known')), None)
    if rec is None:                 # an opt-in rework built from its own snapshot (rework "snapshot", its inputs)
        rec = next((x for r in recstore.all_records() for x in r.get('rework', []) if x.get('rom_paths_known')
                    and any(i.get('md5') == h for i in x.get('inputs', []))), None)
    return [(k['image'], int(k['from'], 16), int(k['to'], 16), k['why']) for k in rec['rom_paths_known']] if rec else ()


def rom_identity():
    """The system ROM verification modelled (NEXCLASH_NEXT_ROM's MD5, else Sinclair's fallback): recstore.rom_identity."""
    from nexclash import recstore
    return recstore.rom_identity() or 'sinclair (no NEXCLASH_NEXT_ROM)'


def _rom_paths(out, rep):
    """docs/REFACTOR.md 7: every ROM byte the original game uses in the recordings against what each
    built .nex gives it on the Next (nextboot.rom_paths; ROM model: nextboot.rom_model()). New builds
    only: a pinned game verifies as it was verified (record pin), but what its pin waives is looked for and said (PIN HIDES: a real
    difference is the game's to fix, never the pin's to hide); a --decisions rebuild replays nothing."""
    import glob
    from nexclash import nextboot
    rzxs, quick = _AUTO.get('rzx'), _AUTO.get('quick')
    # this run's builds only: another game's files left in the -o folder are not this build's to judge
    nexes = sorted(f for f in glob.glob(os.path.join(out, '*.nex')) if os.path.getmtime(f) >= _AUTO.get('started', 0))
    waived = next((c for c in _CHECKS if c['check'] == 'rom_paths'), None)      # the record pin
    if waived and not (rzxs and nexes):
        return
    if not rzxs or not nexes:
        runchecks.add(_CHECKS, 'rom_paths', 'not run', 'no recordings' if not rzxs else 'no .nex built', required=False)
        return
    t = time.time()
    try:
        known = list(_rom_paths_known(_AUTO.get('z80'))) + list(_AUTO.get('sd_known') or [])   # + an SD build's hooks
        res = nextboot.rom_paths(nexes, rzxs, stop=quick, z80=_AUTO.get('z80'), known=known,
                                 unpacked_pc=_AUTO.get('unpacked_pc'))
    except Exception as e:                  # noqa: BLE001 - the check never ends auto (Knight Tyme, 2026-11-04)
        import traceback
        tb = traceback.extract_tb(e.__traceback__)[-1]
        why = 'the check itself failed (%s: %s, %s line %d)' % (type(e).__name__, e, os.path.basename(tb.filename), tb.lineno)
        if waived:
            rep.append('ROM paths : waived (record pin); what it waives is not known: %s' % why)
            print(rep[-1])
            return
        rep.append('ROM paths : NOT CHECKED: %s; the builds above stand, their ROM paths are unproven' % why)
        print(rep[-1])
        runchecks.add(_CHECKS, 'rom_paths', 'incomplete', why)
        return
    st, why, cov = runchecks.rom_paths(res, rzxs, nexes)
    if waived:                                               # status and stamp as before; the difference is in the report and the status text
        hid = [x.replace('MISMATCH: ', '') for nex in nexes for x in res[nex][1] if 'MISMATCH' in x] if st == 'fail' else []
        waived['why'] += '; PIN HIDES: %s' % why if hid else ''
        rep.append('ROM paths : waived (record pin)%s' % (': PIN HIDES %d difference(s) of the ROM the game reads or runs:' % len(hid) if hid else
                                                          ', and no difference found' if st == 'pass' else '; %s' % why))
        rep.extend('            ' + x.strip() for x in hid)
        print('\n'.join(rep[-1 - len(hid):]))
        return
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



# ------------------------------------------------------------------------------- command line

def add_parser(sub, cmd):
    """Add the argument parser of one build command to the launcher's subparsers (nexclash.py)."""
    from nexclash import nxcout                         # .nxc output of patch / new / auto
    if cmd in ('auto', 'patch', 'new'):
        p = sub.add_parser(cmd); p.add_argument('z80'); p.add_argument('--rzx', action='append')
        p.add_argument('--no-record', action='store_true'); p.add_argument('-o', '--out')
        p.add_argument('--tape', action='append', help='a tape file of the game (.tap/.tzx), for a game built from its '
                       'tapes and a start state (nexclash/tapeset.py); repeatable, in order (Side A, then Side B)')
        p.add_argument('--quick', type=int, help='analyse/verify only the first N frames of each recording')
        p.add_argument('--strategy', choices=B.STRATEGIES,
                       help='patch memory: altrom (default where proven), printer or slot1 (reproduce old builds)')
        rec_args(p)
        p.add_argument('--ink', help="Rainbow Islands: sprite ink colour (white, black, blue, #RRGGBB)")
        p.add_argument('--outline', help="Rainbow Islands: mask-only pixels (black, blue, transparent, #RRGGBB)")
        p.add_argument('--class-colours', help='Rainbow Islands: JSON {"pages": {"D6": 1}, "palettes": {"1": {"ink": "#00FF00"}}}')
        p.add_argument('--allow-60hz', action='store_true', help='do not force 50 Hz video (outputs then differ from the verified MD5s)')
        p.add_argument('--next-rom', help="NextZXOS's enNextZX.rom (or its 16K ROM3), copied from your card: the boot "
                       "model and the ROM path check use its ROMs as the Next's (default $NEXCLASH_NEXT_ROM; never in the repo)")
        p.add_argument('--altrom-fill', choices=['whole', 'rom3'], help="alt ROM image 1: whole = Sinclair's ROM + the "
                       "build's bytes (default for new builds), rom3 = NextZXOS's ROM3 + the hook bytes (the games verified "
                       "before 2026-11-04 keep it through their record's pin; naming either here overrides the pin)")
        p.add_argument('--decisions', help='rebuild from stored build decisions (docs/records); no recording, no verification')
        nxcout.add_args(p)
    elif cmd == 'contribute':
        p = sub.add_parser('contribute'); p.add_argument('name', help='game name (zip name)')
        p.add_argument('--report', action='append', help='nexclash report(s) to include (GAME_report.txt)')
        p.add_argument('--note', help='one line for the maintainers'); p.add_argument('--base', help='reviewed ancestor override (default: current merge base with origin/main)'); p.add_argument('-o', '--output')
        p.add_argument('--exclude', action='append', help='explicitly omit an unrelated changed path (repeatable; recorded in metadata)')
    elif cmd == 'identify':
        p = sub.add_parser('identify'); p.add_argument('z80')
    elif cmd == 'convert':
        p = sub.add_parser('convert'); p.add_argument('z80'); p.add_argument('--rzx', action='append'); p.add_argument('-o', '--output')
        p.add_argument('--tail', type=lambda v: int(v, 0), help='start-up tail address (128K: must end below 0xC000)')
        p.add_argument('--allow-60hz', action='store_true', help='do not force 50 Hz video')
    elif cmd == 'verify':
        p = sub.add_parser('verify'); p.add_argument('z80'); p.add_argument('--rzx', action='append', required=True)
        p.add_argument('--allow-60hz', action='store_true', help='do not force 50 Hz video')
        p.add_argument('--strategy', choices=B.STRATEGIES)
    elif cmd == 'recolour':
        p = sub.add_parser('recolour', help='painted colour sheet -> <build>_painted.nex in a second (nexclash/recolour.py)')
        p.add_argument('nex', help='the built <game>_sprites.nex'); p.add_argument('colours', help='the painted <game>_PAINTING_SPRITES.png, or a colours .json')
        p.add_argument('--layout', help='painting layout json (default: next to the PNG)')
        p.add_argument('--game', help='record name (default: the engine that recognises the .nex)'); p.add_argument('-o', '--output')
        p.add_argument('--onto', help='the colour map the build holds now (default: found by reproducing the build)')
        p.add_argument('--replace', action='store_true', help='start from the sheet\'s own map, not the build\'s')
    elif cmd == 'rzx':
        p = sub.add_parser('rzx'); p.add_argument('action', choices=['info', 'merge', 'strip', 'extract']); p.add_argument('files', nargs='+')
        p.add_argument('-o', '--output')
    else:
        raise KeyError(cmd)


def configure(a):
    """The global switches the command line sets for a build (before the command runs)."""
    if getattr(a, 'altrom_fill', None):
        zt.ALTROM_FILL = a.altrom_fill
    if getattr(a, 'next_rom', None):
        from nexclash import nextboot
        nextboot.NEXT_ROM = a.next_rom
    if getattr(a, 'allow_60hz', False):
        zt.ALLOW_60HZ = True
        print('Video     : --allow-60hz: 50 Hz is NOT forced; the .nex MD5s differ from the verified builds')


def _plain_or_stop(nex, z80):
    """`convert`'s exit status: 1 when the one file it makes would not start"""
    line, good = plain_line(nex, z80)
    print(line)
    return 0 if good else 1


def _no_autosaves(r, tmp, i):
    """Recording r, or its copy in tmp without the emulator's autosave snapshots: a replay that goes back to one of them
    runs out of port readings (Chuckie_Egg.rzx, 2026-10-26). The toolkit's own recordings keep theirs."""
    if not rzxmod.autosave_snapshots(r):
        return r
    out = os.path.join(tmp, '%d.rzx' % i)
    print('dropped %d autosave snapshot(s) of %s' % (rzxmod.strip(r, out), os.path.basename(r)))
    return out


def run(a):
    """Run one parsed build command -> the exit status (None = 0)."""
    from nexclash import nxcout
    if a.cmd == 'auto':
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
    elif a.cmd == 'convert':
        from nexclash.analyse import analyse
        out = a.output or os.path.splitext(a.z80)[0] + '.nex'
        try:
            if a.tail is not None:
                zt.convert(a.z80, out, a.tail, True, quiet=True)
                finish_outputs([out])
                print('tail at 0x%04X (requested) ->' % a.tail, out)
                return _plain_or_stop(out, a.z80)
            s = Snapshot.get(a.z80)
            an = None
            if a.rzx:
                with tempfile.TemporaryDirectory() as tmp:
                    an = _combine([analyse(None, _no_autosaves(r, tmp, i), s.sp) for i, r in enumerate(a.rzx)])
            print(B.plain(a.z80, out, an), '->', out)
            finish_outputs([out])
            return _plain_or_stop(out, a.z80)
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
            if (a.output or '').lower().endswith('.z80'):     # a real .z80, whatever the recording holds (Fuse writes SZX)
                print('snapshot 0 -> %s' % rzxmod.extract_z80(a.files[0], a.output))
            else:
                o, ext = rzxmod.extract(a.files[0], a.output)
                print('snapshot 0 (%s) -> %s' % (ext, o))
        elif a.action == 'strip':
            out = a.output or os.path.splitext(a.files[0])[0] + '_stripped.rzx'
            print('dropped %d autosave snapshot(s)' % rzxmod.strip(a.files[0], out))
            print(rzxmod.info(out))
        else:
            rzxmod.merge(a.files, a.output or 'merged.rzx')
            print(rzxmod.info(a.output or 'merged.rzx'))
