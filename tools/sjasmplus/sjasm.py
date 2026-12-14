"""The pinned sjasmplus (tools/sjasmplus/pin.json): find it, check it, or build it.

    python tools/sjasmplus/sjasm.py            print the path of a working pinned sjasmplus
    python tools/sjasmplus/sjasm.py --build    build the pinned tag from source (cache dir): only after the user said yes

Order: the bundled static Linux x86-64 binary (checked by SHA-256 and --version), else a copy named by
NEXCLASH_SJASMPLUS or found on PATH that reports the pinned version, else a previous source build in the cache.
It never fetches or builds anything by itself: a build (~15 s; git, make, a C++ compiler, network to github.com)
runs only with --build or NEXCLASH_SJASMPLUS_BUILD=1, which an agent sets only after the user agreed. Any other
sjasmplus version is refused: the hook hex in docs/profiles must come from exactly one assembler version.
"""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PIN = json.load(open(os.path.join(HERE, 'pin.json')))
CACHE = os.path.join(os.environ.get('XDG_CACHE_HOME', os.path.expanduser('~/.cache')), 'nexclash',
                     'sjasmplus-' + PIN['version'])


def _version(exe):
    try:
        out = subprocess.run([exe, '--version'], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    for line in (out.stdout + out.stderr).splitlines():
        if 'SjASMPlus' in line and ' v' in line:
            return line.split(' v', 1)[1].split()[0]
    return None


def _ok(exe):
    return exe and os.path.isfile(exe) and _version(exe) == PIN['version']


class Missing(RuntimeError):
    """The pinned assembler is not here and nothing may be fetched without the user's yes."""


def missing_message():
    return ('sjasmplus %s is missing. Needed to assemble hook sources (asm/) and the few builds that assemble at build time.\n'
            '  Where it comes from: %s (tag %s), BSD-3-Clause (tools/sjasmplus/LICENSE-sjasmplus.md); a bundled copy exists only for '
            'Linux x86-64.\n'
            '  Have a copy already? Put it on PATH or set NEXCLASH_SJASMPLUS to it: it is used when it reports exactly %s.\n'
            '  Otherwise it must be built from that source (git, make, a C++ compiler; network). An AI agent must ASK THE USER FIRST; '
            'only after a yes run `python tools/sjasmplus/sjasm.py --build` (or set NEXCLASH_SJASMPLUS_BUILD=1).'
            % (PIN['version'], PIN['repo'], PIN['tag'], PIN['version']))


def external():
    """A copy the user already has: NEXCLASH_SJASMPLUS, else PATH; used only when it reports the pinned version."""
    for exe in (os.environ.get('NEXCLASH_SJASMPLUS'), shutil.which('sjasmplus')):
        if exe and _ok(exe):
            return exe
    return None


def bundled():
    exe = os.path.join(HERE, PIN['binary'])
    if platform.system() != 'Linux' or platform.machine() not in ('x86_64', 'AMD64'):
        return None
    if not os.path.isfile(exe):
        return None
    if hashlib.sha256(open(exe, 'rb').read()).hexdigest() != PIN['binary_sha256']:
        raise RuntimeError('%s does not match pin.json binary_sha256' % exe)
    if not os.access(exe, os.X_OK):
        os.chmod(exe, 0o755)
    return exe if _ok(exe) else None


def build(log=sys.stderr):
    """Build the pinned tag into the cache dir; returns the executable path."""
    src = CACHE + '-src'
    if os.path.isdir(src):
        shutil.rmtree(src)
    os.makedirs(os.path.dirname(src), exist_ok=True)
    subprocess.run(['git', '-c', 'advice.detachedHead=false', 'clone', '-q', '--depth', '1', '--branch', PIN['tag'], PIN['repo'], src],
                   check=True)
    head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=src, capture_output=True, text=True,
                          check=True).stdout.strip()
    if head != PIN['commit']:
        raise RuntimeError('tag %s is commit %s, pin.json says %s' % (PIN['tag'], head, PIN['commit']))
    r = subprocess.run(['make', '-j2', 'USE_LUA=0'], cwd=src, capture_output=True, text=True)
    if r.returncode:
        log.write(r.stdout[-2000:] + r.stderr[-2000:])
        raise RuntimeError('sjasmplus build failed')
    os.makedirs(CACHE, exist_ok=True)
    exe = os.path.join(CACHE, 'sjasmplus')
    shutil.copy2(os.path.join(src, 'sjasmplus'), exe)
    shutil.rmtree(src)
    if not _ok(exe):
        raise RuntimeError('built sjasmplus does not report version %s' % PIN['version'])
    return exe


def build_allowed():
    return os.environ.get('NEXCLASH_SJASMPLUS_BUILD', '').lower() in ('1', 'yes', 'true')


def find(allow_build=False):
    """Path of the pinned sjasmplus (bundled, a copy of the pinned version on PATH or in NEXCLASH_SJASMPLUS, or cached).
    Builds only when allow_build or NEXCLASH_SJASMPLUS_BUILD=1; otherwise raises Missing with what to ask the user."""
    exe = bundled() or external()
    if exe:
        return exe
    cached = os.path.join(CACHE, 'sjasmplus')
    if _ok(cached):
        return cached
    if allow_build or build_allowed():
        return build()
    raise Missing(missing_message())


def selfcheck():
    """find() on made-up machines (nothing fetched, no real binary run) -> failures."""
    import tempfile
    bad = []
    me = sys.modules[__name__]
    keep = (me._version, me.bundled, me.build, me.CACHE, me.shutil.which, dict(os.environ))
    built = []
    try:
        with tempfile.TemporaryDirectory() as t:
            fake = os.path.join(t, 'sjasmplus')
            open(fake, 'w').write('x')
            me.bundled, me.CACHE = (lambda: None), os.path.join(t, 'none')
            me.build = lambda log=None: built.append(1) or fake
            for k in ('NEXCLASH_SJASMPLUS', 'NEXCLASH_SJASMPLUS_BUILD'):
                os.environ.pop(k, None)
            me.shutil.which = lambda n: None
            try:
                me.find()
                bad.append('nothing found: find() returned instead of raising Missing')
            except Missing as e:
                m = str(e)
                if built or not all(x in m for x in (PIN['version'], PIN['repo'], 'BSD-3-Clause', 'ASK THE USER FIRST')):
                    bad.append('missing message lacks what/where/licence/ask-first, or a build ran: %r' % m[:80])
            os.environ['NEXCLASH_SJASMPLUS_BUILD'] = '1'
            if me.find() != fake or not built:
                bad.append('NEXCLASH_SJASMPLUS_BUILD=1 did not turn the build on')
            del os.environ['NEXCLASH_SJASMPLUS_BUILD']
            for ver, want in ((PIN['version'], fake), ('0.0.1', None)):
                me._version = lambda exe, v=ver: v
                os.environ['NEXCLASH_SJASMPLUS'] = fake
                got = me.external()
                me.shutil.which = lambda n: fake
                os.environ.pop('NEXCLASH_SJASMPLUS')
                if got != want or me.external() != want:
                    bad.append('a copy reporting %s: external() gave %r, wanted %r' % (ver, got, want))
                me.shutil.which = lambda n: None
    finally:
        me._version, me.bundled, me.build, me.CACHE, me.shutil.which = keep[:5]
        os.environ.clear()
        os.environ.update(keep[5])
    return bad


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        r = selfcheck()
        print('sjasm selfcheck: %s' % ('FAIL %s' % r if r else 'PASS'))
        sys.exit(1 if r else 0)
    try:
        print(build() if '--build' in sys.argv else find())
    except Missing as e:
        sys.exit(str(e))
