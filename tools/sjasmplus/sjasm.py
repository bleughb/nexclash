"""The pinned sjasmplus (tools/sjasmplus/pin.json): find it, check it, or build it.

    python tools/sjasmplus/sjasm.py            print the path of a working pinned sjasmplus
    python tools/sjasmplus/sjasm.py --build    build the pinned tag from source (cache dir): only after the user said yes
    python tools/sjasmplus/sjasm.py --fetch    Windows: fetch the project's own release program (cache dir): only after a yes

Order: the bundled static Linux x86-64 binary (checked by SHA-256 and --version), else a copy named by
NEXCLASH_SJASMPLUS or found on PATH that reports the pinned version, else a previous source build or (Windows) a
previously fetched release program in the cache. It never fetches or builds anything by itself: a build (~15 s; git,
make, a C++ compiler, network to github.com) runs only with --build or NEXCLASH_SJASMPLUS_BUILD=1, and on Windows the
sjasmplus project's own release zip (pin.json "windows": size and SHA-256 of the zip and of the program inside) is
downloaded only with --fetch or NEXCLASH_SJASMPLUS_FETCH=1; an agent sets either only after the user agreed. Any other
sjasmplus version is refused: the hook hex in docs/profiles must come from exactly one assembler version.
"""
import hashlib
import io
import json
import os
import platform
import shutil
import subprocess
import sys
import zipfile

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
            'only after a yes run `python tools/sjasmplus/sjasm.py --build` (or set NEXCLASH_SJASMPLUS_BUILD=1).\n'
            '  Windows: no build needed. The sjasmplus project\'s own release can be downloaded instead (%s, %d bytes; the zip and '
            'the program in it are checked by SHA-256 and nothing else is unpacked). ASK THE USER FIRST; only after a yes run '
            '`python tools/sjasmplus/sjasm.py --fetch` (or set NEXCLASH_SJASMPLUS_FETCH=1).'
            % (PIN['version'], PIN['repo'], PIN['tag'], PIN['version'], PIN['windows']['url'], PIN['windows']['zip_bytes']))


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


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def fetched():
    """Windows: the release program fetched earlier, used only when it is byte for byte the pinned one."""
    exe = os.path.join(CACHE, 'sjasmplus.exe')
    if platform.system() != 'Windows' or not os.path.isfile(exe):
        return None
    return exe if _sha(open(exe, 'rb').read()) == PIN['windows']['exe_sha256'] and _ok(exe) else None


def _download(url):
    import urllib.request
    with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'nexclash-sjasm'}), timeout=120) as r:
        return r.read(PIN['windows']['zip_bytes'] + 1)


def fetch(log=sys.stderr, download=None):
    """Windows only, after the user's yes: download the sjasmplus project's own release zip, check its size and SHA-256,
    take the one program out of it, check that too, and keep it in the cache dir. Anything that differs is refused and
    nothing is written."""
    w = PIN['windows']
    if platform.system() != 'Windows':
        raise RuntimeError('--fetch is for Windows; elsewhere use the bundled copy (Linux x86-64) or --build')
    log.write('fetching %s (%d bytes)\n' % (w['url'], w['zip_bytes']))
    data = (download or _download)(w['url'])
    if len(data) != w['zip_bytes'] or _sha(data) != w['zip_sha256']:
        raise RuntimeError('the downloaded zip is not the pinned one (%d bytes, SHA-256 %s): nothing kept' % (len(data), _sha(data)))
    prog = zipfile.ZipFile(io.BytesIO(data)).read(w['member'])
    if len(prog) != w['exe_bytes'] or _sha(prog) != w['exe_sha256']:
        raise RuntimeError('the program inside the zip is not the pinned one: nothing kept')
    os.makedirs(CACHE, exist_ok=True)
    exe = os.path.join(CACHE, 'sjasmplus.exe')
    with open(exe, 'wb') as f:
        f.write(prog)
    if not _ok(exe):
        os.remove(exe)
        raise RuntimeError('the fetched sjasmplus does not report version %s here: removed' % PIN['version'])
    return exe


def fetch_allowed():
    return platform.system() == 'Windows' and os.environ.get('NEXCLASH_SJASMPLUS_FETCH', '').lower() in ('1', 'yes', 'true')


def build_allowed():
    return os.environ.get('NEXCLASH_SJASMPLUS_BUILD', '').lower() in ('1', 'yes', 'true')


def find(allow_build=False):
    """Path of the pinned sjasmplus (bundled, a copy of the pinned version on PATH or in NEXCLASH_SJASMPLUS, or cached).
    Builds only when allow_build or NEXCLASH_SJASMPLUS_BUILD=1, fetches (Windows) only when NEXCLASH_SJASMPLUS_FETCH=1;
    otherwise raises Missing with what to ask the user."""
    exe = bundled() or external()
    if exe:
        return exe
    cached = os.path.join(CACHE, 'sjasmplus')
    if _ok(cached):
        return cached
    exe = fetched()
    if exe:
        return exe
    if fetch_allowed():
        return fetch()
    if allow_build or build_allowed():
        return build()
    raise Missing(missing_message())


def args(argv):
    """sjasmplus arguments with every backslash turned into a forward slash. sjasmplus warns on a \\ in any file name
    (warning[backslash]) and the builds treat a warning as an error, so Windows paths must reach it as C:/x/y.
    Its options never need a real backslash."""
    return [str(a).replace('\\', '/') for a in argv]


def run(argv, allow_build=False, **kw):
    """subprocess.run of the pinned sjasmplus on argv (paths made forward-slash by args()); keywords go to
    subprocess.run. Every caller runs it through here, so no Windows path reaches it with a backslash."""
    return subprocess.run([find(allow_build)] + args(argv), **kw)


def selfcheck():
    """find() on made-up machines (nothing fetched, no real binary run) -> failures."""
    import tempfile
    bad = []
    if args(['-IC:\\a\\b', 'C:\\a\\x.asm', '--sym=h.sym', 3]) != ['-IC:/a/b', 'C:/a/x.asm', '--sym=h.sym', '3']:
        bad.append('args() left a backslash in a path')
    me = sys.modules[__name__]
    keep = (me._version, me.bundled, me.build, me.CACHE, me.shutil.which, dict(os.environ), me.platform.system, dict(PIN['windows']))
    built = []
    try:
        with tempfile.TemporaryDirectory() as t:
            fake = os.path.join(t, 'sjasmplus')
            open(fake, 'w').write('x')
            me.bundled, me.CACHE = (lambda: None), os.path.join(t, 'none')
            me.build = lambda log=None: built.append(1) or fake
            for k in ('NEXCLASH_SJASMPLUS', 'NEXCLASH_SJASMPLUS_BUILD', 'NEXCLASH_SJASMPLUS_FETCH'):
                os.environ.pop(k, None)
            me.shutil.which = lambda n: None
            try:
                me.find()
                bad.append('nothing found: find() returned instead of raising Missing')
            except Missing as e:
                m = str(e)
                if built or not all(x in m for x in (PIN['version'], PIN['repo'], 'BSD-3-Clause', 'ASK THE USER FIRST', '--fetch',
                                                     PIN['windows']['url'])):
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
            # the Windows fetch, on a made-up zip (no network): the pinned zip is kept, any other zip or program is refused
            w, prog, buf = PIN['windows'], b'made-up program', io.BytesIO()
            with zipfile.ZipFile(buf, 'w') as z:
                z.writestr(w['member'], prog)
                z.writestr('other/file.txt', 'not unpacked')
            zdata = buf.getvalue()
            w.update(zip_bytes=len(zdata), zip_sha256=_sha(zdata), exe_bytes=len(prog), exe_sha256=_sha(prog))
            me.CACHE, me._version, quiet = os.path.join(t, 'cache'), (lambda exe: PIN['version']), io.StringIO()
            me.platform.system = lambda: 'Linux'
            try:
                me.fetch(quiet, lambda url: zdata)
                bad.append('fetch ran on a machine that is not Windows')
            except RuntimeError:
                pass
            me.platform.system = lambda: 'Windows'
            for label, served in (('another zip', zdata + b'x'), ('nothing', b'')):
                try:
                    me.fetch(quiet, lambda url, d=served: d)
                    bad.append('fetch kept %s' % label)
                except RuntimeError:
                    pass
            w['exe_sha256'] = _sha(b'another program')
            try:
                me.fetch(quiet, lambda url: zdata)
                bad.append('fetch kept a program that is not the pinned one')
            except RuntimeError:
                pass
            if os.path.exists(me.CACHE):
                bad.append('a refused fetch left files behind')
            w['exe_sha256'] = _sha(prog)
            try:
                me.find()
                bad.append('Windows without a yes: find() fetched or returned instead of raising Missing')
            except Missing:
                pass
            got = me.fetch(quiet, lambda url: zdata)
            if open(got, 'rb').read() != prog or os.listdir(me.CACHE) != ['sjasmplus.exe'] or me.fetched() != got or me.find() != got:
                bad.append('the pinned zip: the program was not kept alone in the cache and found again')
            open(got, 'ab').write(b'!')
            if me.fetched():
                bad.append('a changed program in the cache was still used')
    finally:
        me._version, me.bundled, me.build, me.CACHE, me.shutil.which = keep[:5]
        me.platform.system = keep[6]
        PIN['windows'].clear()
        PIN['windows'].update(keep[7])
        os.environ.clear()
        os.environ.update(keep[5])
    return bad


if __name__ == '__main__':
    if '--selfcheck' in sys.argv:
        r = selfcheck()
        print('sjasm selfcheck: %s' % ('FAIL %s' % r if r else 'PASS'))
        sys.exit(1 if r else 0)
    try:
        print(build() if '--build' in sys.argv else fetch() if '--fetch' in sys.argv else find())
    except (Missing, RuntimeError) as e:
        sys.exit(str(e))
