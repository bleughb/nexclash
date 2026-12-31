"""The Next's own 48K ROM for a check run: found and set, or its absence said loudly.

Without $NEXCLASH_NEXT_ROM every model runs on Sinclair's ROM, and passes builds that hang on the machine (Karnov 1.0: released, every check
green; its ROM paths check names the fault as soon as it is given the Next's ROM). selftest.py and tools/prepush.py ask settle() first."""
import hashlib
import os

VAR = 'NEXCLASH_NEXT_ROM'
WHERE = os.path.join('_common', 'enNextZX.rom')          # in the reference folder; never in the repository
LOUD = "NOT CHECKED AGAINST THE NEXT'S OWN ROM"


def settle(env, folders=(), choose=True):
    """Set env[VAR] from the first of `folders` that holds the ROM, unless it is set (choose False: only look). -> (True, line) with the ROM to be
    used, (False, a loud line) without."""
    path = env.get(VAR)
    if path and not os.path.isfile(path):
        return False, '%s: $%s names %s, which is not there: every model runs on Sinclair\'s ROM' % (LOUD, VAR, os.path.basename(path))
    if not path:
        path = next((p for p in (os.path.join(f, WHERE) for f in folders if f) if os.path.isfile(p)), None)
        if path is None:
            return False, ('%s: no $%s and no %s in the reference folder: every model runs on Sinclair\'s ROM, and a build that hangs on a Next passes. '
                           'The file is on the SD card, /machines/next/enNextZX.rom' % (LOUD, VAR, WHERE.replace(os.sep, '/')))
        if not choose:
            return False, '%s: it is there (%s in the reference folder), but this run does not use it: set $%s to it' % (LOUD, WHERE.replace(os.sep, '/'), VAR)
        env[VAR] = os.path.abspath(path)
    with open(path, 'rb') as f:
        return True, 'the Next\'s ROM: %s, MD5 %s' % (os.path.basename(path), hashlib.md5(f.read()).hexdigest()[:8])


ANYWAY, ANYWAY_ENV = '--no-next-rom', 'NEXCLASH_NO_NEXT_ROM'     # a stamp without the ROM, on purpose (the runner takes the variable)


def refusal(flags, env, given):
    """Why this run may not stamp a game's proof ('' = it may): one game's --verify --stamp without the Next's own ROM is a proof on another ROM,
    and has to be made again. A rebuild check (--stamp alone) and the runs over the whole catalogue are not asked."""
    if given or not {'--game', '--verify', '--stamp'} <= set(flags) or ANYWAY in flags or env.get(ANYWAY_ENV) == '1':
        return ''
    return ("REFUSED: --verify --stamp without the Next's own ROM: the stamp would be a proof on Sinclair's ROM. Set $%s to enNextZX.rom (on the SD card, "
            "/machines/next/enNextZX.rom). Without one: %s (or %s=1), and the run says so" % (VAR, ANYWAY, ANYWAY_ENV))


def selfcheck():
    """-> failures. No game data."""
    import tempfile
    bad = []
    with tempfile.TemporaryDirectory() as d:
        full, empty, rom = os.path.join(d, 'ref'), os.path.join(d, 'none'), os.path.join(d, 'ref', WHERE)
        os.makedirs(os.path.dirname(rom))
        os.makedirs(empty)
        with open(rom, 'wb') as f:
            f.write(bytes(16384))
        other = os.path.join(d, 'other.rom')
        with open(other, 'wb') as f:
            f.write(b'\1' * 16384)
        for what, env, folders, choose, ok, then in (
                ('there', {}, (empty, full), True, True, rom), ('set by the caller', {VAR: other}, (full,), True, True, other), ('nowhere', {}, (empty, None), True, False, None),
                ('there, not used', {}, (full,), False, False, None), ('a name with no file', {VAR: os.path.join(d, 'gone.rom')}, (full,), True, False, os.path.join(d, 'gone.rom'))):
            got, line = settle(env, folders, choose)
            if got != ok or (LOUD in line) == ok or env.get(VAR) != then:
                bad.append('nextrom, %s: %s %r, $%s %r' % (what, got, line, VAR, env.get(VAR)))
    stamp = {'--game', '--verify', '--stamp'}
    for what, flags, env, given, stops in (
            ('a stamp without it', stamp, {}, False, True), ('with it', stamp, {}, True, False), ('the flag', stamp | {ANYWAY}, {}, False, False),
            ('the variable', stamp, {ANYWAY_ENV: '1'}, False, False), ('a rebuild check', stamp - {'--verify'}, {}, False, False),
            ('no stamp', stamp - {'--stamp'}, {}, False, False), ('the whole catalogue', {'--affected', '--verify', '--stamp'}, {}, False, False)):
        got = refusal(flags, env, given)
        if bool(got) != stops or stops and (VAR not in got or ANYWAY not in got):
            bad.append('nextrom.refusal, %s: %r' % (what, got))
    return bad
