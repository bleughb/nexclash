"""SD save in `auto`'s generic path and its .nxc (docs/SDSAVE_AUTO.md; docs/SDSAVE.md "In auto and the NXC").

The generic path (no dedicated engine) calls generic() after its plain conversion. When the scan (sdsave.scan) has a
sure find the SD module takes over, or manualskip finds a manual check, and no sprite build was made, it writes
  NAME_sd.nex              the plain conversion + the SD module (sdsave.build's own placement)
  NAME_sd_skipmanual.nex   the same with the manual check skipped (only when manualskip finds one)
  NAME_outputs.json        default = NAME_sd.nex, plain = NAME.nex, toggle "Skip manual check" (logic) when found
so nxcout.package makes NAME.nxc from the SD build, with the skip as a toggle that starts off. A sprite build made by
the generic path gets no SD yet (reported only); dedicated engines never reach this module.
"""
import json
import os

from . import sdsave, manualskip, z80tonex as zt

SD_SUFFIX = '_sd'
SKIP_SUFFIX = '_sd_skipmanual'
FIX_LABEL = 'SD Card Support'           # the main line of an SD-only .nxc (on: the SD build; off: the plain conversion)


def detect(z80):
    """-> (takes, manual): the scan's sure finds the module takes over, and manualskip's sites."""
    _snap, found = sdsave.scan(z80)
    takes = [f for f in found if f['sure'] and f['handled']]
    return takes, manualskip.find(zt.Z80Snapshot(str(z80)))


def known_rom():
    """The ROM bytes an SD build changes on purpose, as nextboot.rom_paths' known [(image, lo, hi, why)]: alt ROM image
    1's jumps into the module (SA-BYTES, LD-BYTES, PRINT-OUT, COPY, PRINT-A-2, and RST 8 for a program with G+DOS
    file calls). Their behaviour is proven by the module test (sdsave check), not by a replay of the original game."""
    low, _hi = sdsave.alt_images(gdos=True)
    rom = zt.rom48()
    diff = [a for a in range(0x2000) if low[a] != rom[a]]
    out, start = [], None
    for i, a in enumerate(diff):
        if start is None:
            start = a
        if i + 1 == len(diff) or diff[i + 1] != a + 1:
            out.append((1, start, a, 'the SD module\'s hooks (docs/SDSAVE.md; proven by python -m nexclash.sdsave check)'))
            start = None
    return out


def toggle_bytes(base, other, sites):
    """Whether two builds differ only at the manual-check sites' bytes (what an NXC toggle must be): -> problems."""
    if len(base) != len(other):
        return ['the skip build is %d bytes, the SD build %d' % (len(other), len(base))]
    diff = [i for i in range(len(base)) if base[i] != other[i]]
    want = sum(sum(1 for x, y in zip(orig, new) if x != y) for _k, _b, _o, orig, new in sites)
    if len(diff) != want:
        return ['the skip build differs from the SD build in %d bytes, the sites in %d' % (len(diff), want)]
    return []


def _build(z80, path, skip):
    """sdsave.build + the boot check (nextboot.check: NEXLOAD's printer buffer) -> (conv, problems)."""
    from . import nextboot
    conv = sdsave.build(z80, path, quiet=True, skip_manual=skip)
    tail = (conv[1], conv[1] + len(conv[2]))
    bad = nextboot.check(path, z80, sdsave.SdPatch(sdsave.tape_name(z80), skip), tail, nexload=True)
    return conv, bad


def generic(a, z80, name, out, say, sprites=False):
    """The SD build(s) of the generic path -> the known ROM ranges for the ROM path check ([] when no SD build)."""
    takes, manual = detect(z80)
    if not takes and not manual:
        say('SD        : nothing found that saves, loads or prints through the ROM (sdsave scan): no SD build')
        return []
    what = ', '.join(sorted({f['kind'] for f in takes})) or 'no save found'
    if manual:
        what += '; manual check: %s' % ', '.join(sorted({m[0] for m in manual}))
    if sprites:
        say('SD        : %s; not added to the sprite build (SD with sprites is not built yet: docs/SDSAVE.md)' % what)
        return []
    sd = os.path.join(out, name + SD_SUFFIX + '.nex')
    try:
        conv, bad = _build(z80, sd, False)
    except ValueError as e:
        say('SD        : not built - %s (%s)' % (e, what))
        return []
    say('SD        : %s  %s; tail at 0x%04X; boot %s' % (os.path.basename(sd), what, conv[1],
                                                         'OK' if not bad else 'MISMATCH %s' % bad[:3]))
    decl = {'default': os.path.basename(sd), 'plain': name + '.nex',        # adds: no sprite build, only this; `patch` tells the player so
            'adds': ['saving and loading on the SD card'] if takes else []}
    if manual:
        skip = os.path.join(out, name + SKIP_SUFFIX + '.nex')
        try:
            _conv, bad2 = _build(z80, skip, True)
            bad2 += toggle_bytes(open(sd, 'rb').read(), open(skip, 'rb').read(), manual)
        except ValueError as e:
            bad2 = [str(e)]
        if bad2:
            say('            %s: MISMATCH %s' % (manualskip.MENU, bad2[:3]))
        else:
            decl['adds'].append('the option "%s"' % manualskip.MENU)
            decl['toggles'] = {manualskip.MENU: {'logic': True, 'what': manualskip.WHAT,
                                                 'default': os.path.basename(skip)}}
            say('            %s: %s (%s at %s), the NXC option, off by default' % (
                manualskip.MENU, os.path.basename(skip), ', '.join(sorted({m[0] for m in manual})),
                ', '.join('bank %d 0x%04X' % (m[1], m[2]) for m in manual)))
    decl['adds'] = decl['adds'] or ['the SD card module']
    with open(os.path.join(out, name + '_outputs.json'), 'w') as f:
        json.dump(decl, f, indent=1)
    if not getattr(a, 'fix_label', None):
        a.fix_label = FIX_LABEL
    return known_rom()


# ---------------------------------------------------------------------------------------------------- test
def _manual_snapshot(path):
    """sdsave's 48K test snapshot with a Level 9 question routine in manualskip's shape planted at 0xE000 (made here,
    no game data; data the test program never runs)."""
    sdsave._test_snapshot(path)
    d = bytearray(open(path, 'rb').read())
    entry = bytes.fromhex('792000 05 2110 090f20 480021 05 6810 05 6f10'.replace(' ', ''))
    tail = bytes.fromhex('056e10 2105 090f20 480122 02'.replace(' ', ''))
    at = 30 + 0xE000 - 0x4000
    d[at:at + len(entry)] = entry
    d[at + 0x20:at + 0x20 + len(tail)] = tail
    open(path, 'wb').write(bytes(d))


def _no_save_snapshot(path):
    """sdsave's 48K test snapshot without its save call: nothing for the module."""
    sdsave._test_snapshot(path)
    d = bytearray(open(path, 'rb').read())
    d[30 + 0x4010:30 + 0x401B] = bytes(11)               # the save call at 0x8010
    open(path, 'wb').write(bytes(d))


def selfcheck():
    """No game data: a snapshot that saves gets NAME_sd.nex as the default and no toggle; one with a planted manual
    check also gets the skip build as a logic toggle differing only at the site; one that saves nothing gets no SD
    build and no outputs.json. Negative control: a skip build with one more byte changed is refused. -> problems."""
    import tempfile

    class _A:
        fix_label = None
    probs = []
    with tempfile.TemporaryDirectory() as tmp:
        for kind, make in (('saves', sdsave._test_snapshot), ('manual', _manual_snapshot), ('nothing', _no_save_snapshot)):
            d = os.path.join(tmp, kind)
            os.makedirs(d)
            z = os.path.join(d, 'T.z80')
            make(z)
            lines, a = [], _A()
            known = generic(a, z, 'T', d, lines.append)
            decl = os.path.join(d, 'T_outputs.json')
            if kind == 'nothing':
                if known or os.path.exists(decl) or os.path.exists(os.path.join(d, 'T_sd.nex')):
                    probs.append(('sdauto', kind, 'an SD build for a snapshot that saves nothing'))
                continue
            if any('MISMATCH' in x or 'not built' in x for x in lines):
                probs.append(('sdauto', kind, lines))
                continue
            m = json.load(open(decl)) if os.path.exists(decl) else {}
            if m.get('default') != 'T_sd.nex' or m.get('plain') != 'T.nex' or a.fix_label != FIX_LABEL or not known:
                probs.append(('sdauto', kind, 'outputs %s, fix label %s' % (m, a.fix_label)))
            tg = m.get('toggles', {})
            if kind == 'saves' and tg:
                probs.append(('sdauto', kind, 'a toggle with no manual check: %s' % tg))
            if kind == 'manual':
                t = tg.get(manualskip.MENU)
                if not t or not t['logic'] or t['default'] != 'T_sd_skipmanual.nex':
                    probs.append(('sdauto', kind, 'toggle %s' % tg))
                    continue
                base = open(os.path.join(d, 'T_sd.nex'), 'rb').read()
                skip = bytearray(open(os.path.join(d, t['default']), 'rb').read())
                sites = manualskip.find(zt.Z80Snapshot(z))
                if toggle_bytes(base, bytes(skip), sites):
                    probs.append(('sdauto', kind, toggle_bytes(base, bytes(skip), sites)))
                skip[-1] ^= 0xFF                                    # negative control: one byte beyond the sites
                if not toggle_bytes(base, bytes(skip), sites):
                    probs.append(('sdauto', 'negative control passed', 'a skip build with another byte changed'))
    return probs


def any_build_selfcheck():
    """"Skip manual check" on a build that is not an SD build (nxcout.add_manual_skip), no game data: the planted
    Level 9 snapshot's plain conversion stands in for an engine's build (NAME_sprites.nex). The toggle is added with
    its twin written at the site, the .nxc made from them gives the base build with the option off and the twin with
    it on (nxcout.check_skip_toggle), and the base build is not touched. Negative control: a base build whose site
    is not the snapshot's original gets no toggle. -> problems."""
    import tempfile
    from . import build as B, nxcout

    class _A:
        fix_label = title = publisher = patch_by = target_file = pok = quick = None
    probs = []
    with tempfile.TemporaryDirectory() as d:
        z = os.path.join(d, 'T.z80')
        _manual_snapshot(z)
        spr = os.path.join(d, 'T_sprites.nex')
        B.plain(z, spr, log=lambda *x: None)
        before = open(spr, 'rb').read()
        sites = manualskip.find(zt.Z80Snapshot(z))
        m, lines = nxcout.manifest(d, 'T', since=0), []
        if nxcout.add_manual_skip(z, d, 'T', m, lines.append) != sites or manualskip.MENU not in m['toggles']:
            return [('sdauto any build', 'no toggle', lines)]
        t = m['toggles'][manualskip.MENU]
        skip = os.path.join(d, t['default'])
        if open(spr, 'rb').read() != before or t['default'] != 'T_sprites' + nxcout.SKIP_SUFFIX + '.nex':
            probs.append(('sdauto any build', 'the base build changed, or the twin is misnamed', t['default']))
        try:
            f = nxcout.make(_A(), z, d, 'T', spr, '', lines.append, {},
                            {manualskip.MENU: (skip, True, manualskip.WHAT, {})})
            if nxc_toggles(f) != [(manualskip.MENU, True)]:
                probs.append(('sdauto any build', 'toggles', nxc_toggles(f)))
            probs += [('sdauto any build', x) for x in nxcout.check_skip_toggle(
                f, z, spr, {}, {manualskip.MENU: (skip, {})}, sites, lines.append)]
        except (ValueError, RuntimeError) as e:
            probs.append(('sdauto any build', 'make', str(e)))
        os.remove(skip)
        bad = bytearray(before)                     # negative control: the build's site is not the original
        k, b, o, orig, _new = sites[0]
        bad[nxcout.nex_offsets(bad)[b] + o] ^= 0xFF
        open(spr, 'wb').write(bytes(bad))
        m, lines = nxcout.manifest(d, 'T', since=0), []
        if nxcout.add_manual_skip(z, d, 'T', m, lines.append) or manualskip.MENU in m['toggles'] or \
                os.path.exists(skip) or not any('not offered' in x for x in lines):
            probs.append(('sdauto any build', 'negative control passed: a build without the original site', lines))
    return probs


def _tap_of(z80, path):
    """A TAP made here holding a 48K snapshot's RAM (a header and one data block), so the snapshot can stand in for a
    tape target's start state (nxc.make --start): its bytes are all on the tape."""
    ram = zt.Z80Snapshot(z80)
    data = ram.banks[5] + ram.banks[2] + ram.banks[0]

    def block(flag, body):
        b = bytes([flag]) + body
        x = 0
        for v in b:
            x ^= v
        return len(b + bytes([x])).to_bytes(2, 'little') + b + bytes([x])
    head = bytes([3]) + b'T         ' + len(data).to_bytes(2, 'little') + (0x4000).to_bytes(2, 'little') + bytes(2)
    open(path, 'wb').write(block(0, head) + block(0xFF, data))


def tape_skip_selfcheck():
    """"Skip manual check" where an engine makes the .nxc itself (owner, 2026-12-13; nxcout.nxc_make, nxcout.run_make,
    nxcout.make under a tape_packager), no game data: the planted Level 9 snapshot is a tape target's start state, a
    TAP made here holds its 48K, and its plain conversion stands in for the engine's build. Each path offers the toggle:
    off gives the build, on the build with only the site bytes written; the build is not touched. Controls: a start
    state without a check gives nxc.make's own bytes (the same nonce and key); a build whose site is not the original
    gets no toggle; a twin with one more byte changed is refused on read-back; nxcout.make without a tape_packager adds
    nothing (package's make path adds it before, add_manual_skip). -> problems."""
    import tempfile
    from . import build as B, nxc, nxcout

    class _A:
        fix_label = title = publisher = patch_by = target_file = pok = quick = None
    nxc.ZX0_DIR = nxcout.zx0_dir()
    probs, M = [], manualskip.MENU
    fixed = dict(nonce=bytes(range(16)), master=bytes(range(nxc.MASTER_SIZE)))
    target = dict(file='T.tap', title='T')
    quiet = lambda *x: None
    with tempfile.TemporaryDirectory() as d:
        z, z0 = os.path.join(d, 'T.z80'), os.path.join(d, 'U.z80')
        _manual_snapshot(z)
        sdsave._test_snapshot(z0)
        tap, tap0 = os.path.join(d, 'T.tap'), os.path.join(d, 'U.tap')
        _tap_of(z, tap)
        _tap_of(z0, tap0)
        spr, spr0 = os.path.join(d, 'T_sprites.nex'), os.path.join(d, 'U_sprites.nex')
        B.plain(z, spr, log=quiet)
        B.plain(z0, spr0, log=quiet)
        before, game = open(spr, 'rb').read(), open(tap, 'rb').read()
        sites = manualskip.find(zt.Z80Snapshot(z))
        want, pos = nxcout.skip_nex(before, sites)

        def both(f, what):
            if nxc.toggles_of(f) != [(M, True)]:
                probs.append(('tape skip', what, 'toggles', nxc.toggles_of(f)))
                return
            if nxc.apply(f, game=game) != before or nxc.apply(f, game=game, toggles=[M]) != want:
                probs.append(('tape skip', what, 'off is not the build, or on is not the build with the sites written'))
            if open(spr, 'rb').read() != before:
                probs.append(('tape skip', what, 'the build was changed'))
        lines = []
        try:                                        # nxc_make: a tape target with its start state
            f, _ = nxcout.nxc_make(tap, spr, target, {}, say=lines.append, start=z, **fixed)
            both(f, 'nxc_make')
        except (ValueError, OSError) as e:
            probs.append(('tape skip', 'nxc_make', str(e), lines))
        try:                                        # no check in the start state: nxc.make's own bytes
            t0 = dict(target, file='U.tap')
            if nxcout.nxc_make(tap0, spr0, t0, {}, say=lines.append, start=z0, **fixed)[0] != \
                    nxc.make(tap0, spr0, t0, {}, start=z0, **fixed)[0]:
                probs.append(('tape skip', 'no site: nxc_make differs from nxc.make'))
        except (ValueError, OSError) as e:
            probs.append(('tape skip', 'no site', str(e)))
        out = os.path.join(d, 'cli.nxc')            # run_make: nxc.py make NEX TAPE --start START
        try:
            nxcout.run_make(nxc, ['make', spr, tap, '--start', z, '-o', out, '--file', 'T.tap', '--title', 'T'],
                            lines.append)
            both(open(out, 'rb').read(), 'run_make')
        except (ValueError, OSError, SystemExit) as e:
            probs.append(('tape skip', 'run_make', str(e)))
        bad = os.path.join(d, 'T_bad.nex')          # negative control: one more byte changed in the twin
        w = bytearray(want)
        w[pos[-1] + 1] ^= 0x01
        open(bad, 'wb').write(bytes(w))
        try:
            f, _ = nxc.make(tap, spr, target, {}, start=z, toggles={M: (bad, True)},
                            proof={'toggle_1': 'test'}, **fixed)
            nxcout._check_skip_nxc(f, [tap], spr, {}, sites, quiet)
            probs.append(('tape skip', 'negative control passed: a twin with one more byte changed'))
        except ValueError:
            pass
        try:                                        # nxcout.make called by a tape_packager, and without one
            a = _A()
            a.tape_packager = object()
            f = open(nxcout.make(a, z, d, 'T', spr, '', lines.append, {}, {}), 'rb').read()
            if nxc.toggles_of(f) != [(M, True)] or nxc.apply(f, game=open(z, 'rb').read()) != before or \
                    nxc.apply(f, game=open(z, 'rb').read(), toggles=[M]) != want:
                probs.append(('tape skip', 'nxcout.make under a tape_packager', nxc.toggles_of(f)))
            f = open(nxcout.make(_A(), z, d, 'T', spr, '', lines.append, {}, {}), 'rb').read()
            if nxc.toggles_of(f):
                probs.append(('tape skip', 'nxcout.make without a tape_packager added a toggle', nxc.toggles_of(f)))
        except (ValueError, OSError, RuntimeError) as e:
            probs.append(('tape skip', 'nxcout.make', str(e), lines[-3:]))
        b2 = bytearray(before)                      # negative control: the build's site is not the original
        k, b, o, _orig, _new = sites[0]
        b2[nxcout.nex_offsets(b2)[b] + o] ^= 0xFF
        open(spr, 'wb').write(bytes(b2))
        n = len(lines)
        f, _ = nxcout.nxc_make(tap, spr, target, {}, say=lines.append, start=z, **fixed)
        if nxc.toggles_of(f) or not any('not offered' in x for x in lines[n:]):
            probs.append(('tape skip', 'negative control passed: a build without the original site', lines[n:]))
    return probs


def nxc_toggles(f):
    from . import nxc
    return nxc.toggles_of(open(f, 'rb').read())


def nxc_check(z80, work=None):
    """End to end on a real snapshot (the user's own file; nothing kept in the repo): copies z80 into a work folder,
    runs `nexclash.py auto --no-record --nex` there, and checks the .nxc it made: it offers the manual-skip toggle
    (a logic toggle); applied to the snapshot without it, it gives NAME_sd.nex, with it NAME_sd_skipmanual.nex; the
    two differ only at manualskip's sites; NAME_sd.nex equals `sdsave build` made apart; NAME.nex is the plain
    conversion (no SD module bank). -> (problems, lines)."""
    import shutil
    import subprocess
    import sys
    import tempfile
    from . import nxc
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    own = work is None
    work = tempfile.mkdtemp(prefix='sdauto_') if own else work
    probs, lines = [], []
    try:
        os.makedirs(work, exist_ok=True)
        z = os.path.join(work, os.path.basename(str(z80)))
        shutil.copyfile(str(z80), z)
        name = os.path.splitext(os.path.basename(z))[0]
        out = os.path.join(work, 'out')
        r = subprocess.run([sys.executable, os.path.join(root, 'nexclash.py'), 'auto', z, '--no-record', '--nex',
                            '-o', out], capture_output=True, text=True)
        lines += [x for x in r.stdout.splitlines() if x.startswith(('SD ', 'NXC ', '            '))][:12]
        f = os.path.join(out, name + '.nxc')
        sd, skip = (os.path.join(out, name + s + '.nex') for s in (SD_SUFFIX, SKIP_SUFFIX))
        for p in (f, sd, skip):
            if not os.path.exists(p):
                probs.append('auto made no %s (exit %d): %s' % (os.path.basename(p), r.returncode, r.stdout[-600:]))
        if probs:
            return probs, lines
        data, game = open(f, 'rb').read(), open(z, 'rb').read()
        if nxc.fix_label(data) != FIX_LABEL:
            probs.append('the main line is %r, not %r' % (nxc.fix_label(data), FIX_LABEL))
        if nxc.original_with_pokes(data, game, []) != game:
            probs.append('%s off does not give the player\'s own file' % FIX_LABEL)
        from . import nxcout
        probs += nxcout.check_skip_toggle(f, z, sd, {}, {manualskip.MENU: (skip, {})}, None, lines.append)
        if nxc.toggles_of(data) != [(manualskip.MENU, True)]:
            probs.append('toggles %s, want [(%r, True)]' % (nxc.toggles_of(data), manualskip.MENU))
        base, with_skip = nxc.apply(data, game=game), nxc.apply(data, game=game, toggles=[manualskip.MENU])
        probs += ['%s: not %s' % (what, os.path.basename(p)) for what, got, p in
                  (('applied without the option', base, sd), ('applied with the option', with_skip, skip))
                  if got != open(p, 'rb').read()]
        if base == with_skip:
            probs.append('the two variants are the same build')
        sites = manualskip.find(zt.Z80Snapshot(z))
        probs += toggle_bytes(base, with_skip, sites)
        apart = os.path.join(work, 'apart.nex')
        sdsave.build(z, apart, printer_cfg=False)
        if open(apart, 'rb').read() != base:
            probs.append('NAME_sd.nex differs from sdsave build')
        plain = open(os.path.join(out, name + '.nex'), 'rb').read()
        if sdsave.module_page(sdsave.tape_name(z))[:64] in plain:
            probs.append('the plain conversion holds the SD module')
        lines.append('nxc_check: %s: main line %r (starts on; off = the player\'s own file); toggles %s; without the option %s (MD5 %s); with it %s (MD5 %s); sites %s' % (
            os.path.basename(f), nxc.fix_label(data), nxc.toggles_of(data), os.path.basename(sd), _md5(base), os.path.basename(skip),
            _md5(with_skip), ', '.join('%s bank %d 0x%04X %s->%s' % (k, b, o, x.hex(), y.hex()) for k, b, o, x, y in sites)))
        return probs, lines
    finally:
        if own:
            shutil.rmtree(work, ignore_errors=True)


def _md5(b):
    import hashlib
    return hashlib.md5(b).hexdigest()


def main(argv=None):
    import sys
    a = sys.argv[1:] if argv is None else argv
    if a[:1] == ['nxccheck'] and len(a) in (2, 3):
        probs, lines = nxc_check(a[1], a[2] if len(a) == 3 else None)
        print('\n'.join(lines))
        print('sdauto nxccheck: %s' % ('PASSED' if not probs else 'FAILED'))
        for p in probs:
            print('  ', p)
        return 1 if probs else 0
    if a[:1] == ['check']:
        probs = selfcheck() + any_build_selfcheck() + tape_skip_selfcheck()
        print('sdauto check: %s' % ('PASSED' if not probs else 'FAILED %s' % probs[:5]))
        return 1 if probs else 0
    print('python -m nexclash.sdauto check                 the generic path\'s SD builds on synthetic snapshots\n'
          'python -m nexclash.sdauto nxccheck GAME.z80 [WORK]   auto + its .nxc on a snapshot with a manual check: '
          'both variants')
    return 2


if __name__ == '__main__':
    import sys
    sys.exit(main())
