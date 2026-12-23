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
    return bad
