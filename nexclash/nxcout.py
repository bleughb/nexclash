"""The .nxc output of the user-facing builds: `patch`, `new` and `auto` (refactor plan 23). GPL-3.0-or-later.

A packaged build writes GAME.nxc and its data-only GAME.nxcr beside its report. GAME.nxc is the playable patch. It holds the sprite build as a patch that needs the
player's own copy of the game; the loader and the card setup are at github.com/jattree/nxc. The packager is that
repository's tools/nxc.py, vendored unmodified as nexclash/nxc.py (THIRD-PARTY-NOTICES); this module only feeds its
`make` path, which proves the .nxc rebuilds the .nex byte for byte before it writes anything, and checks that again.

  --nex          keep the .nex files too (default: the .nxc, the report and the outputs the .nxc does not hold)
  --no-nxc       the .nex files only, as before (selftest's rebuilds use it)
  --patch-by N   your name for the menu's credit line: saved once in the config file (config_path()), or
                 $NEXCLASH_PATCH_BY; never asked for
  --title T, --publisher "Ocean, 1986", --target-file NAME, --pok FILE   override what is found (below)

What goes in: title = the game nexclash knows the snapshot as (verified.json, the engine's record, identify);
publisher only from --publisher (the repository has no ZXDB); credit = nxc.py's NexClash default; version = the
record's (a rework's own, Jet Pac v1.1) for a byte-identical recorded build, else 1.0; cheats from --pok or GAME.pok
beside the .z80 (nxc.py import-pok); PRF1 replay = this run's Verify / Unit / Result / Checks lines, else the record
(or rework) of a byte-identical verified build, else "not verified". INF1 mark = the game's shown check mark (tools/marks.py) when
the build is byte-identical to the record's or a rework's, after the menu keys and nxb; a loader that does not know the key skips it. The
notes' "- New feature:" lines go into INF1 notes and the main line's help (nexclash/newfeat.py). This run's structured check status
(NAME_checks.json) decides either way: an open check goes in PRF1 coverage ("this run's checks INCOMPLETE: ...";
nxc.py has no checks key) and a record's proof then reads "historical:". The target = the .z80's own name (TOSEC style
wanted: a note says when it is not) and its MD5, which nxc.py writes. What is packaged: the build's manifest()
(default or loading variant, every colour set, every toggle the engine declares in NAME_outputs.json, alone and with
each colour set); only the .nex files the .nxc holds are removed, the rest are kept and named. A build that failed its
checks, or has no sprite build this run, gets no .nxc and keeps its .nex files.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from nexclash import alpha

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZX0_SRC = os.path.join(ROOT, 'tools', 'zx0')
NXC_PIN = {'repo': 'https://github.com/jattree/nxc', 'path': 'tools/nxc.py',
           'commit': 'be30abdf6b4be583934dec8b894c3bb61415e84a',
           'sha256': '7344a725c86c1779cb18f91b504f8c821562b394310413e37c0840b54d5ed73d'}
VERSION = '1.0'
SHARE = 'github.com/jattree/nxc'
NAME_MAX = 32                   # what a loader keeps of a credit name (nxc.CREDIT_NAME)
TOSEC = re.compile(r'.+ \((19|20)\d\d[^)]*\)\(.+\)')
_START = time.time()            # .nex files written after this are this run's


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def add_args(p):
    g = p.add_argument_group('.nxc output (nexclash/nxcout.py)')
    g.add_argument('--nex', action='store_true', help='keep the .nex files too (default: GAME.nxc, GAME.nxcr and the report)')
    g.add_argument('--no-nxc', action='store_true', help='skip both .nxc and .nxcr, keeping the .nex builds')
    g.add_argument('--patch-by', help='your name for the menu credit; saved once for later builds ($NEXCLASH_PATCH_BY also works)')
    g.add_argument('--title', help='the game\'s title in the .nxc (default: the game nexclash knows the snapshot as)')
    g.add_argument('--publisher', help='the menu\'s publisher line, such as "Ocean, 1986"')
    g.add_argument('--colours-by', help='Enhanced colour artist credit, when a colour set is offered')
    g.add_argument('--fix-label', help='name of the main option (default: Colour clash fix)')
    g.add_argument('--target-file', help='the name players have the game under (default: the .z80\'s own; TOSEC style)')
    g.add_argument('--pok', help='cheats from a .pok (default: GAME.pok beside the .z80, if there)')


# ------------------------------------------------------------------------------------------- settings

def config_path():
    if os.environ.get('NEXCLASH_CONFIG'):
        return os.environ['NEXCLASH_CONFIG']
    base = os.environ.get('APPDATA') if os.name == 'nt' else (os.environ.get('XDG_CONFIG_HOME') or
                                                              os.path.expanduser('~/.config'))
    return os.path.join(base or os.path.expanduser('~'), 'nexclash', 'config.json')


def _config():
    try:
        return json.load(open(config_path()))
    except (OSError, ValueError):
        return {}


def _check_name(n):
    if not (1 <= len(n) <= NAME_MAX and n.isascii() and n.isprintable()):
        raise ValueError('--patch-by must be 1 to %d printable ASCII characters' % NAME_MAX)
    return n


def patch_by(a):
    """-> (name or None, where it came from). A --patch-by is saved, so it is given once."""
    n = getattr(a, 'patch_by', None)
    if n:
        c = _config()
        if c.get('patch_by') != _check_name(n):
            os.makedirs(os.path.dirname(config_path()), exist_ok=True)
            json.dump(dict(c, patch_by=n), open(config_path(), 'w'), indent=1)
        return n, 'saved in %s' % config_path()
    if os.environ.get('NEXCLASH_PATCH_BY'):
        return _check_name(os.environ['NEXCLASH_PATCH_BY']), '$NEXCLASH_PATCH_BY'
    if _config().get('patch_by'):
        return _check_name(_config()['patch_by']), config_path()
    return None, 'not set: add --patch-by "Your Name" once'


# ------------------------------------------------------------------------------------------- zx0

def _pin():
    return json.load(open(os.path.join(ZX0_SRC, 'pin.json')))


def _sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def _golden(exe, pin):
    g = pin['golden']
    data = bytes((i * 7 + (i >> 5)) & 255 for i in range(4096)) + bytes(1024) + b'NexClash .nxc ' * 40
    with tempfile.TemporaryDirectory() as d:
        i, o = os.path.join(d, 'i'), os.path.join(d, 'o')
        open(i, 'wb').write(data)
        try:
            subprocess.run([exe, '-f', i, o], check=True, capture_output=True, timeout=60)
        except (OSError, subprocess.SubprocessError):
            return False
        return md5(o) == g['zx0_md5']


def zx0_dir():
    """The folder holding a zx0 that gives the pinned golden output (tools/zx0/README.md). -> path, or RuntimeError."""
    pin = _pin()
    env = os.environ.get('NXC_ZX0_DIR')
    if env and os.path.exists(os.path.join(env, 'zx0')):
        if not _golden(os.path.join(env, 'zx0'), pin):
            raise RuntimeError('$NXC_ZX0_DIR/zx0 does not give the golden output of ZX0 %s' % pin['commit'][:7])
        return env
    cache = os.path.join(os.environ.get('XDG_CACHE_HOME') or os.path.expanduser('~/.cache'), 'nexclash',
                         'zx0-' + pin['commit'][:7])
    exe = os.path.join(cache, 'zx0.exe' if os.name == 'nt' else 'zx0')
    if os.path.exists(os.path.join(cache, 'zx0')) and _golden(exe, pin):
        return cache
    for f, h in pin['sources'].items():
        if _sha(os.path.join(ZX0_SRC, f)) != h:
            raise RuntimeError('tools/zx0/%s does not match tools/zx0/pin.json' % f)
    os.makedirs(cache, exist_ok=True)
    win = os.path.join(ZX0_SRC, 'zx0.exe')      # Windows: upstream's own build, downloaded (never in Git)
    ccs = [c for c in (os.environ.get('CC'), 'cc', 'gcc', 'clang') if c and shutil.which(c)]
    if os.name == 'nt' and os.path.exists(win):
        if _sha(win) != pin['windows_binary_sha256']:
            raise RuntimeError('tools/zx0/zx0.exe is not upstream\'s build of ZX0 %s (tools/zx0/pin.json)' % pin['commit'][:7])
        shutil.copy(win, exe)
    elif ccs:
        srcs = [os.path.join(ZX0_SRC, f) for f in pin['sources'] if f.endswith('.c')]
        r = subprocess.run([ccs[0], '-O2', '-o', exe + '.tmp'] + srcs, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError('building tools/zx0 with %s failed: %s' % (ccs[0], r.stderr.strip()[-200:]))
        os.replace(exe + '.tmp', exe)
    else:
        raise RuntimeError('no zx0: no C compiler (cc, gcc, clang) to build tools/zx0%s, and $NXC_ZX0_DIR is not set' % (
            ', no tools/zx0/zx0.exe (download: %s)' % pin['windows_binary_url'] if os.name == 'nt' else ''))
    if os.name == 'nt':                         # nxc.py looks for 'zx0'; Windows runs zx0.exe for it
        shutil.copy(exe, os.path.join(cache, 'zx0'))
    if not _golden(exe, pin):
        raise RuntimeError('%s does not give the golden output of ZX0 %s' % (exe, pin['commit'][:7]))
    return cache


# ------------------------------------------------------------------------------------------- metadata

def _ascii(s):
    return ''.join(c if ' ' <= c <= '~' else '?' for c in re.sub(r'\s+', ' ', s).strip())


def _verified():
    try:
        return json.load(open(os.path.join(ROOT, 'docs', 'profiles', 'verified.json'))).get('snapshots', {})
    except (OSError, ValueError):
        return {}


def _records():
    from nexclash import recstore
    return recstore.all_records()


def record_of(a, z80, h):
    """The record of the game this snapshot is, whatever build was made of it: by its MD5, else its engine's -> record or None."""
    recs = _records()
    rec = next((r for r in recs if r['inputs']['snapshot'].get('md5') == h), None)
    if rec is None and any(alpha.shown(r) for r in recs):       # (only an alpha is asked for by its engine)
        try:
            from skoolkit.snapshot import Snapshot
            from nexclash.engines import find
            mod = find(Snapshot.get(str(z80)), a)
        except Exception:                   # noqa: BLE001 - no engine knows it
            mod = None
        short = mod.__name__.split('.')[-1] if mod else None
        rec = next((r for r in recs if short in r.get('own_modules', [])), None)
    return rec


def title(a, z80, h):
    """The title a loader shows (known_title), with an alpha's prefix (nexclash/alpha.py)."""
    rec = record_of(a, z80, h)
    return alpha.title(known_title(a, z80, h) or (rec['game'] if alpha.shown(rec) else None), rec)


def known_title(a, z80, h):
    """--title, else the game nexclash knows this snapshot as: verified.json, the record of the engine that
    builds it, identify's profile. -> title or None."""
    if getattr(a, 'title', None):
        return a.title
    if _verified().get(h):
        return _verified()[h]['game']
    try:
        from skoolkit.snapshot import Snapshot
        from nexclash.engines import find
        from nexclash.identify import identify
        s = Snapshot.get(z80)
        mod = find(s, a)
        if mod is not None:
            short = mod.__name__.split('.')[-1]
            rec = next((r for r in _records() if short in r.get('own_modules', [])), None)
            return rec['game'] if rec else None
        return identify(s.memory[0:65536]).get('game')
    except Exception:                       # noqa: BLE001 - a title is optional
        return None


def target(a, z80):
    """-> (TGT1 file name, note or None). nxc.py adds the MD5 of the .z80."""
    if getattr(a, 'target_file', None):
        return a.target_file, None
    base = os.path.basename(z80)
    if TOSEC.match(os.path.splitext(base)[0]):
        return base, None
    return base, ('%s is not a TOSEC-style name ("Title (Year)(Publisher).z80"): a loader looks for the game under '
                  'this exact name; --target-file NAME sets another' % base)


def record_build(h, nex_md5):
    """The record (and rework, or None) whose verified outputs include this byte-identical build of the snapshot h:
    -> (record, rework) or (None, None). A rework (record "rework") carries its own version and proof."""
    for r in _records():
        if r['inputs']['snapshot'].get('md5') != h:
            continue
        if nex_md5 in [o.get('md5') for o in (r.get('outputs') or {}).values()]:
            return r, None
        for x in r.get('rework', []):
            if nex_md5 in [o.get('md5') for o in (x.get('outputs') or {}).values()]:
                return r, x
    return None, None


def current_version(rec):
    """The version of the record's own build: its `version`, else the latest version the history ties to that build, else 1.0.
    One rule for the marks (tools/marks.py) and the version a .nxc states (version_of)."""
    if rec.get('version'):
        return str(rec['version'])
    own = {o.get('md5') for o in (rec.get('outputs') or {}).values() if isinstance(o, dict)} - {None}
    return next((str(h['version']) for h in reversed((rec.get('mark') or {}).get('history') or []) if h.get('build') in own), '1.0')


def version_of(h, nex_md5):
    """The patch version: a rework's own ("version", Jet Pac v1.1), else the record's, its history's for this build included
    (current_version), else VERSION."""
    r, x = record_build(h, nex_md5)
    return (x or {}).get('version') or (current_version(r) if r else VERSION)


MARK_KEY = 'mark'             # INF1: the game's check mark (tools/marks.py); a reader that does not know the key skips it
MARKS = (alpha.MARK, 'beta', 'bronze', 'silver', 'gold')


def mark_of(h, nex_md5):
    """The game's shown check mark (the highest any version earned; a new release carries it) when the build is
    byte-identical to the record's own or a rework's -> mark or None. None too while the latest test of the record's build
    on a board is a fail: the key has no room to say so."""
    r, x = record_build(h, nex_md5)
    if r:
        from .boardmark import board_say
        if board_say(r, 'fail'):
            return None
    m = ((r or {}).get('mark') or {}).get('mark')
    return m if m in MARKS else None


def mark_inf1(inf1, value):
    """INF1's text with mark=value right after the menu's lines and the pack key (any mark line before taken out)."""
    from nexclash import nxc
    name = lambda line: line.partition(b'=')[0].decode('latin-1')
    lines = [l + b'\n' for l in inf1.split(b'\n') if l and name(l) != MARK_KEY]
    head = [l for l in lines if name(l) in nxc.MENU_KEYS + (nxc.PACK_KEY,)]
    ours = [('%s=%s\n' % (MARK_KEY, value)).encode()] if value else []
    return b''.join(head + ours + [l for l in lines if name(l) not in nxc.MENU_KEYS + (nxc.PACK_KEY,)])


def set_mark(f, game, value):
    """The .nxc f with INF1 mark=value: the same nonce and blocks, a new check value; what it gives is unchanged."""
    from nexclash import nxc
    st, bl = nxc.check_key(f, game)[:2]
    out = [[t, mark_inf1(d, value) if t == b'INF1' else d] for t, d in bl]
    if not any(t == b'INF1' for t, _ in out):
        raise ValueError('the patch has no INF1')
    return nxc.seal(f[:nxc.CHECK_AT], out, st)


QUALIFY = 'coverage'          # PRF1 has no checks key (nxc.PROOF_KEYS): a run's open checks go in its coverage line


def check_status(rep, checks=None, claimed=False):
    """This run's check status -> None when complete, else the text that qualifies its PRF1. The structured status
    (NAME_checks.json, nexclash/runchecks.py) decides whenever there is one, with or without a Verify line; the
    report's Checks line only without it. A run with neither: 'no check status' if it claims a verification
    (claimed), else None (a rebuild claims nothing)."""
    from nexclash import runchecks
    if checks is not None:
        cs = checks.get('checks') or []
        return None if runchecks.complete(cs) else _ascii(runchecks.line(cs))
    line = next((_ascii(l) for l in rep.splitlines() if l.startswith('Checks')), None)
    if line is None:
        return 'INCOMPLETE: no check status' if claimed else None
    st = line.split(':', 1)[1].strip()
    return None if st.startswith('COMPLETE') else st


def _record_proof(h, spr_md5):
    """A byte-identical verified build's record (a rework's own proof line when the build is the rework's) -> PRF1
    replay fields, or None."""
    r, x = record_build(h, spr_md5)
    if r is None or not r.get('verified'):
        return None
    if x is None:
        what = '%s (NexClash record %s' % (r['status'].get('software') or 'checked', r['name'])
    elif x.get('proof'):
        what = '%s (NexClash record %s rework %s, version %s' % (x['proof'], r['name'], x['name'], x.get('version', '?'))
    else:
        return None                         # a rework without its own proof line is not the record's proof
    return {'replay': _ascii('%s, verified %s; this build is byte-identical to it)' % (what, r['verified']['date'])),
            'replay_when': r['verified']['date']}


def proof(rep, h, spr_md5, quick=None, checks=None):
    """PRF1 fields: this run's verification, else a byte-identical verified build's record, else 'not verified'.
    checks = this run's structured status (runchecks.read). Whichever proof is used, this run's open checks
    (check_status) stay in the coverage line; a record's proof then reads 'historical:' - an earlier verification of
    the same bytes, never a new one, and it never hides this run's INCOMPLETE, nor a check of this run that FAILED on a verified build (package()
    makes that patch only for a build that is the verified one, byte for byte)."""
    today = time.strftime('%Y-%m-%d')
    got = [_ascii(l) for l in rep.splitlines() if l.startswith(('Verify', 'Unit', 'Result', 'Checks'))]
    ran = any(l.startswith('Verify') for l in got)
    open_ = check_status(rep, checks, ran)
    cover = []
    failed = ran and any('FAILED' in l for l in got) and _record_proof(h, spr_md5) is not None
    if failed:
        cover.append('a check of this run FAILED (its report)')
    if ran and not failed:
        p = {'replay': '; '.join(got), 'replay_when': today}
        if quick:
            cover.append('the first %d frames of each recording only (--quick)' % quick)
    else:
        p = _record_proof(h, spr_md5) or {'replay': 'not verified'}
        if (open_ or failed) and p['replay'] != 'not verified':
            p['replay'] = 'historical: ' + p['replay']
    if open_:
        cover.append('this run\'s checks %s' % open_)
    if cover:
        p.update({QUALIFY: '; '.join(cover), QUALIFY + '_when': today})
    return p


def qualified(p):
    """Whether PRF1 fields (proof()) carry an open check of this run."""
    return 'this run\'s checks ' in p.get(QUALIFY, '')


NOT_SETS = ('sprites', 'plain', 'diag', 'debug', 'raw', 'joystick')


def manifest(out, name, since=None):
    """The outputs a build wrote, by role (docs/ENGINE_CONTRACT.md "Outputs"):
    {'default', 'loading': file or None, 'colours': {SET: {'default', 'loading'}}, 'plain': file or None,
     'toggles': {NAME: {'logic', 'what', 'default', 'loading', 'colours'}}, 'needs': [[A, B]], 'other': [files],
     'stale': [files]}.
    Names: NAME_sprites.nex the default sprite build; NAME_sprites_loading.nex the same build with the tape's loading
    screen; NAME_SET.nex a colour set (one lower-case word: enhanced -> Enhanced), NAME_SET_loading.nex with the screen;
    NAME.nex the plain conversion; anything else (diagnostic, raw, noring) is other. An engine names its own outputs in
    NAME_outputs.json (the same keys, file names) when it does not follow these; only it can declare a toggle (an
    option a player switches on: "toggles", by its menu name: "logic" true when it changes the game logic, "what" it
    does, its build as "default" / "loading" and with each colour set as "colours"), and "needs": [A, B] pairs, menu
    names, where option A works only with B on (nxc.py --needs, OPR1); "excludes": [A, B] pairs never on together. Only .nex files written since
    `since` (this run's start) count: an older one is stale, never packaged as this build."""
    since = _START - 1 if since is None else since
    m = {'default': None, 'loading': None, 'colours': {}, 'plain': None, 'toggles': {}, 'needs': [], 'excludes': [], 'other': [], 'stale': []}
    if not os.path.isdir(out):
        return m
    fresh = []
    for f in sorted(os.listdir(out)):
        if f.endswith('.nex'):
            (fresh if os.path.getmtime(os.path.join(out, f)) >= since else m['stale']).append(f)
    decl = os.path.join(out, name + '_outputs.json')
    if os.path.exists(decl) and os.path.getmtime(decl) >= since:
        d = json.load(open(decl))
        if d.get('toggles') and not isinstance(d['toggles'], dict):
            raise ValueError('%s: "toggles" is a list; it is {menu name: {logic, what, default ...}}, or {} for none'
                             % os.path.basename(decl))
        m.update({k: d.get(k) for k in ('default', 'loading', 'plain')})
        m['colours'] = {k: {'default': v.get('default'), 'loading': v.get('loading')} for k, v in d.get('colours', {}).items()}
        d['toggles'] = {k: v if isinstance(v, dict) else {'default': v} for k, v in (d.get('toggles') or {}).items()}      # a bare file name
        m['toggles'] = {k: {'logic': bool(v.get('logic')), 'what': v.get('what') or '', 'default': v.get('default'),
                            'loading': v.get('loading'),
                            'colours': {c: {'default': x.get('default'), 'loading': x.get('loading')}
                                        for c, x in (v.get('colours') or {}).items()}}
                        for k, v in (d.get('toggles') or {}).items()}
        m['needs'] = [[str(x), str(y)] for x, y in d.get('needs', [])]
        m['excludes'] = [[str(x), str(y)] for x, y in d.get('excludes', [])]
    else:
        for f in fresh:
            stem = f[:-4]
            rest = stem[len(name) + 1:] if stem.startswith(name + '_') else None
            if stem == name:
                m['plain'] = f
            elif rest == 'sprites':
                m['default'] = f
            elif rest == 'sprites_loading':
                m['loading'] = f
            elif rest and re.fullmatch(r'[a-z0-9]+(_loading)?', rest) and rest.split('_')[0] not in NOT_SETS:
                k = rest.split('_')[0].capitalize()
                m['colours'].setdefault(k, {'default': None, 'loading': None})['loading' if rest.endswith('_loading') else 'default'] = f
        if m['default'] is None and m['loading'] is None:       # an engine outside the naming: its one sprite build
            one = [f for f in fresh if 'sprites' in f and 'diag' not in f]
            m['default'] = one[0] if len(one) == 1 else None
    named = {m['default'], m['loading'], m['plain']} | {v for c in m['colours'].values() for v in c.values()} | \
        set(toggle_files(m))
    m['other'] = [f for f in fresh if f not in named]
    return m


def toggle_files(m):
    """Every file the manifest's toggles name."""
    return [f for t in m.get('toggles', {}).values()
            for f in [t['default'], t['loading']] + [x for c in t['colours'].values() for x in c.values()] if f]


def plain_is_default(rep):
    """True when the engine that made this build (its report) is one whose verified records hold no sprite file: its NAME.nex is the converted
    game (a renderer of its own, or the original look with the colours as an option), not the plain copy of a game nobody converted."""
    engine = re.search(r'^Engine\s*: (\w+)', rep, re.M)
    from . import recstore
    made = [r.get('outputs') or {} for r in recstore.all_records() if r.get('engine') == engine.group(1)] if engine else []
    return bool(made) and all('plain' in o and 'sprites' not in o for o in made)


def adopt_plain(m, rep):
    """manifest() of a build whose game is its NAME.nex (plain_is_default): that file is the default, NAME_loading.nex the same with the screen."""
    if m['default'] is None and m['loading'] is None and m['plain'] and plain_is_default(rep):
        m['default'], m['loading'] = m['plain'], (m['colours'].pop('Loading', None) or {}).get('default')
    return m


def selection(m):
    """What the .nxc carries: (main .nex, {SET: .nex}, [(file, why) not packaged]). The loading variant is the build
    the player gets when there is one (the tape's screen in the .nxc), its colour sets then their loading variants."""
    skip = []
    loading = m['loading'] is not None
    main = m['loading'] if loading else m['default']
    sets = {}
    for k, v in sorted(m['colours'].items()):
        f = v['loading'] if loading else v['default']
        if f:
            sets[k] = f
        else:
            skip += [(x, 'colour set %s has no %s variant to go with %s' % (k, 'loading' if loading else 'default', main))
                     for x in v.values() if x]
    return main, sets, skip


def toggle_selection(m, sets):
    """The toggles the .nxc carries, with the build that goes with the main one (loading or not):
    ({NAME: (file, logic, what, {SET: file with that colour set too})}, [(file, why) not packaged]). sets = the colour
    sets selection() chose."""
    loading = m['loading'] is not None
    v = 'loading' if loading else 'default'
    out, skip = {}, []
    for n, t in m.get('toggles', {}).items():
        if not t[v]:
            skip += [(x, 'toggle %s has no %s variant' % (n, v)) for x in toggle_files({'toggles': {n: t}})]
            continue
        cs = {}
        for k, c in t['colours'].items():
            if c[v] and k in sets:
                cs[k] = c[v]
            else:
                skip += [(x, 'toggle %s with colour set %s: not a set the .nxc carries as %s' % (n, k, v))
                         for x in c.values() if x]
        out[n] = (t[v], t['logic'], t['what'], cs)
    return out, skip


# ------------------------------------------------------------------------------------------- packaging

def _run(nxc, argv):
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        nxc.run(argv)
    return log.getvalue().splitlines()


def language_options(profile, colours):
    """The native build is English. Require a reference for each translated graphics route. `stock` (the English
    original-graphics build) is optional: a game with no colour to clash (a monochrome one) offers no Original graphics."""
    if not profile:
        return [], colours
    stock = 'Original graphics'
    if stock in colours:
        raise ValueError('Declare Original graphics through the language profile only')
    if not profile.get('translations'):
        raise ValueError('The language profile needs translated reference builds')
    argv = ['--game-language', 'en', '--game-language-name', 'English']
    if profile.get('stock'):
        colours = {**colours, stock: profile['stock']}
        argv.append('--stock-graphics')
    for language, item in profile['translations'].items():
        if language.casefold() == 'english' or not item.get('code'):
            raise ValueError('Each alternate language needs a distinct name and a language code')
        if set(item.get('builds', {})) != {None, *colours}:
            raise ValueError('Supply a reference build for every graphics choice for ' + language)
        argv += ['--language', '%s=%s' % (language, item['builds'][None]),
                 '--language-code', '%s=%s' % (language, item['code'])]
    return argv, colours


def verify_languages(profile, data, game, colours):
    from pathlib import Path
    from . import nxc
    stock = 'Original graphics'
    if profile.get('stock') and nxc.stock_graphics(data) != stock:
        raise ValueError('Missing original-graphics profile on the packaged patch')
    if not profile.get('stock') and nxc.stock_graphics(data):
        raise ValueError('An original-graphics profile the language profile does not declare')
    if (nxc.inf1_value(data, 'game_language_name') != b'English'   # a menu line: within what a loader reads
            or nxc.text_fields(data, b'INF1').get('game_language') != 'en'  # no loader reads it: anywhere in INF1
            or {e['name'].decode('ascii') for e in nxc.offered(data, nxc.KIND_LANGUAGE)} != set(profile['translations'])):
        raise ValueError('Packaged language choices differ from the language profile')
    if profile.get('stock') and nxc.apply(data, game=game, colours=stock) != Path(profile['stock']).read_bytes():
        raise ValueError('Original graphics differs from its English reference')
    for language, item in profile['translations'].items():
        for colour in (None, *colours):
            rebuilt = nxc.apply(data, game=game, colours=colour, language=language)
            if rebuilt != Path(item['builds'][colour]).read_bytes():
                raise ValueError('Translation differs from its reference: %s / %s' %
                                 (language, colour or 'base graphics'))


def same_banks(spr, other):
    """An option's build that lists fewer banks than the main one (the original's own drawing: the plain .nex has no hook or pattern
    banks) as a build of the main one's layout: its own banks, the main build's where it has none (it never pages them in).
    None: nothing to do, or not the same start (entry, stack, paging, screen): nxc.py then says why it refuses it."""
    from nexclash import nxc
    if other[:512] == spr[:512] or len(other) > len(spr):
        return None
    bare = lambda h: h[:8] + h[10:18] + h[18 + 112:512]     # noqa: E731      all but memory, number and list of the banks
    if bare(spr) != bare(other) or nxc.nex_screen(spr) != nxc.nex_screen(other):
        return None
    a, b = nxc.nex_banks(spr), nxc.nex_banks(other)
    if set(b) - set(a):
        return None
    return spr[:512] + nxc.nex_screen(spr) + b''.join(b.get(k, v) for k, v in a.items())


def banks_to_pad(spr, colours, toggles):
    """The banks the main build must hold, empty, so that nxc.py takes the options (bytes of each .nex): an option of its own memory
    may only be a colour set, its banks 8 and up, and the same banks with the same bytes in every set of the line. -> [bank]"""
    from nexclash import nxc
    have = set(nxc.nex_banks(spr))
    more = lambda d: {b: v for b, v in nxc.nex_banks(d).items() if b not in have}     # noqa: E731
    sets = [more(d) for d in colours]
    need = {b for x in sets for b in x if b < 8} | {b for d in toggles for b in more(d)}
    rest = [{b: v for b, v in x.items() if b not in need} for x in sets]
    if any(x != rest[0] for x in rest):
        need |= {b for x in rest for b in x}
    return sorted(need)


def with_banks(d, banks):
    """The .nex d with these 16K banks beside its own, empty: nothing else differs. Bytes."""
    from nexclash import nxc
    own, h = nxc.nex_banks(d), bytearray(d[:512])
    for b in banks:
        h[18 + b] = 1
    h[9] = sum(h[18:130])
    if any(b > nxc.NEXT_1MB for b in banks):
        h[8] = 1
    full = bytes(h) + nxc.nex_screen(d) + b''.join(own.get(b, bytes(nxc.BANK)) for b in nxc.ORDER if h[18 + b])
    nxc.check_nex(full)
    return full


def clashes(spr, colours, toggles, needs=()):
    """Options a player could turn on together although both change one byte of the build (the outline away and the original's own
    drawing: both change the patterns): [(A, B)], nxc.py's names. make() lets one turn the other off (nxc.py --excludes); without
    it nxc.py refuses the whole patch. spr: the main build; colours {SET: .nex}, toggles {NAME: .nex}."""
    from nexclash import nxc
    read = lambda f: open(f, 'rb').read()     # noqa: E731
    main = read(spr)
    was, opts = nxc.nex_banks(main), []
    for kind, sets in (('colours', colours), ('toggle', toggles)):
        for n, f in sets.items():
            d = read(f)
            if d[:512] != main[:512] or len(d) != len(main):
                continue                        # a set with banks of its own: nxc.py's rules cannot name it
            now, held = nxc.nex_banks(d), []
            for b in was:
                c = nxc.make_chunk(was[b], now[b])
                held += [(b, *x) for x in nxc.spans(nxc.chunk_offsets(c))] if c is not None else []
            opts.append((kind, n, sorted(held)))
    tied = {frozenset(x) for x in needs}
    return [('%s:%s' % x[:2], '%s:%s' % y[:2]) for i, x in enumerate(opts) for y in opts[i + 1:]
            if 'toggle' in (x[0], y[0]) and frozenset((x[1], y[1])) not in tied and nxc.first_overlap(x[2], y[2])]


def declared_apart(excludes, spr, colours, toggles, needs=()):
    """The pairs an engine or the mouse option declares, as clashes() names them. ValueError: a name no option has, a pair that `needs` ties, or
    two options that are both on by default (each gives the main build itself): the patch's own default would be the forbidden pair."""
    opts = {**{n: ('colours:' + n, f) for n, f in colours.items()}, **{n: ('toggle:' + n, f) for n, f in toggles.items()}}
    main, out = open(spr, 'rb').read(), []
    for x, y in excludes:
        for n in (x, y):
            if n not in opts:
                raise ValueError('"excludes" names %s, no option of this patch (%s)' % (n, ', '.join(opts) or 'it has none'))
        if x == y or {x, y} in [set(p) for p in needs]:
            raise ValueError('"excludes" cannot keep %s and %s apart: one option, or one needs the other' % (x, y))
        if all(open(opts[n][1], 'rb').read() == main for n in (x, y)):
            raise ValueError('"excludes": %s and %s are both on in the default build' % (x, y))
        out.append(tuple(sorted((opts[x][0], opts[y][0]))))              # colours: before toggle:, as clashes() has them
    return out


def make(a, z80, out, name, spr, rep, say, colours=None, toggles=None, checks=None, needs=(), excludes=()):
    """GAME.nxc from the sprite build, its colour sets {SET: .nex path}, its toggles {NAME: (.nex path, logic, what,
    {SET: .nex path})} and the .z80, through nxc.py make (+ import-pok); checks = the run's structured status (PRF1);
    needs = [(A, B)]: option A works only with B on (nxc.py --needs); excludes = [(A, B)]: never on together.
    Every build it holds, each toggle alone and with each colour set, is checked on read-back. -> its path."""
    from nexclash import nxc
    nxc.ZX0_DIR = zx0_dir()
    colours, toggles = colours or {}, toggles or {}
    toggles, skip_sites = _skip_in_make(a, z80, out, spr, colours, toggles, say)

    def rd(f):
        with open(f, 'rb') as g:
            return g.read()

    def put(data, like):                            # under the build's own name, in a folder of its own: the report names it
        f = os.path.join(tempfile.mkdtemp(dir=temp), os.path.basename(like))
        with open(f, 'wb') as g:
            g.write(data)
        return f

    def fit(f, what=None):                          # an option's build in the main build's layout -> a path
        full = same_banks(rd(main), rd(f))
        if full and what:
            say('NXC       : "%s" is %s with the main build\'s further banks beside it, unused' % (what, os.path.basename(f)))
        return put(full, f) if full else f
    with tempfile.TemporaryDirectory() as temp:
        main, banks = spr, banks_to_pad(rd(spr), [rd(f) for f in colours.values()], [rd(x[0]) for x in toggles.values()])
        if banks:
            main = put(with_banks(rd(spr), banks), spr)
            say('NXC       : the patch gives %s with %s beside its own: an option has data there' % (os.path.basename(spr), _empty(banks)))
            colours = {k: fit(f) for k, f in colours.items()}
        toggles = {k: (fit(x[0], None if banks else k),) + tuple(x[1:3]) + ({c: fit(f) for c, f in x[3].items()} if banks else x[3],)
                   for k, x in toggles.items()}
        return _make(a, z80, out, name, main, rep, say, colours, toggles, checks, needs, skip_sites, md5(spr), banks, excludes)


def _empty(banks):
    return 'empty bank%s %s' % ('s' if len(banks) > 1 else '', ', '.join(map(str, banks)))


def _make(a, z80, out, name, spr, rep, say, colours, toggles, checks, needs, skip_sites, spr_md5, banks, excludes=()):
    """make() with every option's build in the main build's layout. spr_md5: the sprite build's own MD5, before any empty banks: its
    record, version, proof and mark are found by it."""
    from nexclash import nxc
    h = md5(z80)
    t = title(a, z80, h)
    who, where = patch_by(a)
    tfile, tnote = target(a, z80)
    prf = proof(rep, h, spr_md5, getattr(a, 'quick', None), checks)
    if banks:
        prf['replay'] = prf['replay'].replace('this build is byte-identical to it', 'this build is it with %s beside its own' % _empty(banks))
    if getattr(a, 'display_model', None):
        prf['display_model'] = a.display_model
    for i, n in enumerate([k for k, x in toggles.items() if x[1]], 1):     # nxc.py: a logic toggle's toggle_N line
        prf['toggle_%d' % i] = _ascii('%s; %s' % (toggles[n][2] or n, 'not verified' if prf['replay'] == 'not verified'
                                                  else 'its builds checked with the others (replay%s)' % (
                                                      ', ' + QUALIFY if qualified(prf) else '')))
    ver = version_of(h, spr_md5)
    dst = os.path.join(out, name + '.nxc')
    argv = ['make', spr, z80, '-o', dst, '--file', tfile, '--patch-version', ver]
    lang_args, colours = language_options(getattr(a, 'nxc_language_profile', None), colours)
    argv += lang_args
    if getattr(a, 'nxc_rom', None):
        argv += ['--rom', str(a.nxc_rom)]
    for k, f in colours.items():
        argv += ['--colours', '%s=%s' % (k, f)]
    for k, (f, logic, _what, _cs) in toggles.items():
        argv += ['--toggle-logic' if logic else '--toggle', '%s=%s' % (k, f)]
    for x, y in needs:
        argv += ['--needs', '%s=%s' % (x, y)]
    builds = {k: x[0] for k, x in toggles.items()}
    apart = clashes(spr, colours, builds, needs)
    told = [p for p in declared_apart(excludes, spr, colours, builds, needs) if p not in apart and p[::-1] not in apart]
    apart += told
    for x, y in apart:
        argv += ['--excludes', '%s=%s' % (x, y)]
    if getattr(a, 'nxc_no_cap', False):        # the builder's options may all be on together (OPR1 with no rule)
        argv += ['--no-cap']
    argv += ['--title', t] if t else []
    argv += ['--publisher', a.publisher] if getattr(a, 'publisher', None) else []
    argv += ['--patch-by', who] if who else []
    for option in ('colours_by','fix_label','colours_label'):
        if getattr(a,option,None):argv += ['--'+option.replace('_','-'),getattr(a,option)]
    for k, v in prf.items():
        argv += ['--proof', '%s=%s' % (k, v)]
    _run(nxc, argv)
    pok = getattr(a, 'pok', None) or os.path.join(os.path.dirname(os.path.abspath(z80)), name + '.pok')
    cheats = None
    if os.path.exists(pok):
        try:
            _run(nxc, ['import-pok', dst, pok, z80, '-o', dst + '.tmp'])
            os.replace(dst + '.tmp', dst)
            cheats = '%d from %s' % (len(nxc.trainers(open(dst, 'rb').read())), os.path.basename(pok))
        except (ValueError, OSError) as e:
            cheats = 'none: %s refused (%s)' % (os.path.basename(pok), e)
    elif getattr(a, 'pok', None):
        raise ValueError('--pok %s: no such file' % a.pok)
    f = open(dst, 'rb').read()
    game = open(z80, 'rb').read()
    # The owner's default (2026-11-27): a patch with a ULA loading screen shows it on the Next while it patches.
    try:
        nxc.check_ula_screen(nxc.blocks(f)[1])
        f = nxc.set_field(f, game, 'build_screen', 'nex')
        open(dst, 'wb').write(f)
        screen = 'its loading screen while patching (build_screen=nex)'
    except nxc.Wrong:
        screen = None
    pack = getattr(a, 'nxc_pack', None)
    if pack:                                    # a picture pack beside the patch (nexclash/nxb.py declare): INF1 nxb,
        from . import nxb                       # after every menu key: build_screen above is the last one set here
        pack['inf1'] = nxb.inf1_value(pack['game_id'], pack['fits'], nxb.pack_toggle(f, pack['toggle']), pack['bank'],
                                      pack['offset'])
        g = nxb.set_inf1(f, game, pack['inf1'])
        if nxc.apply(g, game=game) != nxc.apply(f, game=game):
            os.remove(dst)
            raise ValueError('INF1 nxb changed what the patch gives')
        f = g
        open(dst, 'wb').write(f)
    mark = mark_of(h, spr_md5)
    if mark and mark not in nxc.MARKS:          # the packager of today knows no such word: a loader is told by the title and the notes
        say('            INF1 mark left out: nxc.py does not know "%s" yet' % mark)
        mark = None
    if mark:                                    # the check mark, after the menu keys and nxb (set last, as nxb is)
        g = set_mark(f, game, mark)
        if nxc.apply(g, game=game) != nxc.apply(f, game=game):
            os.remove(dst)
            raise ValueError('INF1 mark changed what the patch gives')
        f = g
        open(dst, 'wb').write(f)
    if nxc.apply(f, game=game) != open(spr, 'rb').read():
        os.remove(dst)
        raise ValueError('applied to %s it does not give %s' % (os.path.basename(z80), os.path.basename(spr)))
    # a set that adds banks is offered as an option needing more memory (SET3): nxc.colour_sets leaves those out
    offered = [e['name'].decode('ascii', 'replace') for e in nxc.offered(f, nxc.KIND_COLOURS, big=True)]
    if sorted(offered) != sorted(colours):
        os.remove(dst)
        raise ValueError('it offers colour sets %s, the build made %s' % (offered, sorted(colours)))
    for k, cf in colours.items():
        if nxc.apply(f, game=game, colours=k) != open(cf, 'rb').read():
            os.remove(dst)
            raise ValueError('with colour set %s it does not give %s' % (k, os.path.basename(cf)))
    if nxc.toggles_of(f) != [(k, x[1]) for k, x in toggles.items()]:
        os.remove(dst)
        raise ValueError('it offers toggles %s, the build made %s' % (nxc.toggles_of(f), list(toggles)))
    need = dict(needs)                          # a toggle that needs a colour set is checked only with that set
    for k, (tf, _logic, _what, cs) in toggles.items():
        for c, g in [(None, tf)] + sorted(cs.items()):
            if k in need and need[k] in colours and c != need[k] or ('colours:%s' % c, 'toggle:%s' % k) in apart:
                continue
            if nxc.apply(f, game=game, colours=c, toggles=[k]) != open(g, 'rb').read():
                os.remove(dst)
                raise ValueError('with toggle %s%s it does not give %s' % (k, ' and colour set %s' % c if c else '',
                                                                           os.path.basename(g)))
    for x, y in apart:
        say('NXC       : "%s" and "%s" %s: turning one on turns the other off' % (
            *(o.split(':', 1)[1] for o in (x, y)), 'do not go together' if (x, y) in told else 'change the same bytes'))
    acc = [l for l in _run(nxc, [dst]) if l.startswith('accepts')]
    say('NXC       : %s  %d bytes; applied to %s it gives %s exactly%s (MD5 %s)' % (
        os.path.basename(dst), len(f), os.path.basename(z80), os.path.basename(spr), ', with ' + _empty(banks) if banks else '', md5(spr)))
    for k, cf in colours.items():
        say('            colour set %s gives %s exactly (MD5 %s)' % (k, os.path.basename(cf), md5(cf)))
    for k, (tf, logic, _what, cs) in toggles.items():
        for c, g in [(None, tf)] + sorted(cs.items()):
            say('            toggle %s%s%s gives %s exactly (MD5 %s)' % (
                k, ' (changes the game logic)' if logic and c is None else '', ' + colour set %s' % c if c else '',
                os.path.basename(g), md5(g)))
        for c in sorted(set(colours) - set(cs)):
            say('            toggle %s + colour set %s: no build of it to check against' % (k, c))
    say('            %s (MD5 %s); title %s; version %s; patch_by %s (%s)' % (
        acc[0] if acc else tfile, h, t or '(none)', ver, who or '(none)', where))
    say('            PRF1 replay=%s' % prf['replay'][:150])
    if qualified(prf):
        say('            PRF1 %s=%s' % (QUALIFY, prf[QUALIFY][:150]))
    if cheats:
        say('            cheats: %s' % cheats)
    if screen:
        say('            shows ' + screen)
    if pack:
        say('            picture pack: %s reads the .nxb beside the patch (%s, %s); INF1 nxb=%s' % (
            pack['toggle'], pack['fits'], pack['codec'], pack['inf1']))
        if pack.get('path'):
            say('            NOT FOR RELEASE: the pack path is written into the builds (%s)' % pack['path'])
    if tnote:
        say('            note: ' + tnote)
    if skip_sites:                              # added for a tape_packager (_skip_in_make): off / on / only the sites
        from nexclash import manualskip
        tf, _lg, _w, cs = toggles[manualskip.MENU]
        probs = check_skip_toggle(dst, z80, spr, colours, {manualskip.MENU: (tf, cs)}, skip_sites, say)
        if probs:
            os.remove(dst)
            raise ValueError('; '.join(probs))
    return dst


def package(a):
    """After a build: GAME.nxc in the output folder, its lines added to the report. The .nxc carries the build's
    manifest (manifest(), selection()): the default or its loading variant and every colour set, each checked on
    read-back. Without --nex only the .nex files the .nxc holds are removed; every other output is kept and named.
    -> the .nxc path or None."""
    from .machine import Refused
    if getattr(a, 'no_nxc', False):
        stem = os.path.splitext(os.path.basename(a.z80))[0]
        folder = a.out or os.path.join(os.path.dirname(os.path.abspath(a.z80)), stem + '_nexclash')
        report = os.path.join(folder, stem + '_report.txt')
        if os.path.isfile(report):
            with open(report, 'a') as f:
                f.write('NXC       : disabled for this build\n')
        return None
    maker = getattr(a, 'tape_packager', make)
    if getattr(a, 'tape', None) and maker is make:  # a tape-set build: the .nxc's targets are the tapes, not the start state
        print('.nxc      : not made for a tape-set build (its targets are the tapes): make it with the nxc repository\'s '
              'tools/nxc.py make SPRITES.nex SIDE_A --also SIDE_B --start START.z80 (games/new_zealand_story.md)')
        return None
    z80 = a.z80
    name = os.path.splitext(os.path.basename(z80))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(z80)), name + '_nexclash')
    rp = os.path.join(out, name + '_report.txt')
    rep = open(rp).read() if os.path.exists(rp) else ''
    lines = []
    m = adopt_plain(manifest(out, name), rep)
    main, sets, skip = selection(m)
    tgl, tskip = toggle_selection(m, sets)
    skip += tskip
    from nexclash import runchecks
    ck = runchecks.read(out, name)          # this run's structured status (a stale file is an earlier run's)
    if ck is not None and os.path.getmtime(runchecks.path(out, name)) < _START - 1:
        ck = None
    dst = None
    if main is None:
        old = [f for f in m['stale'] if 'sprites' in f]
        lines.append('NXC       : not made - no sprite build%s' % (
            ' this run (%s is from an earlier run)' % ', '.join(old) if old else ''))
    elif not getattr(a, 'released', False) and ('FAILED' in rep or 'MISMATCH' in rep or any(     # released: the verified build itself, byte for byte
            c['status'] == 'fail' for c in (ck or {}).get('checks', []))):
        lines.append('NXC       : not made - the build failed its checks (its .nex files are kept)')
    else:
        sites = None
        try:
            if maker is make:                   # a .z80 target: the manual-check skip as a toggle (add_manual_skip)
                sites = add_manual_skip(z80, out, name, m, lines.append)
        except (ValueError, OSError) as e:
            lines.append('NXC       : %s not offered - %s' % (_skip_menu(), e))
        more = []
        if maker is make:                       # a new game's fixed keys on a joystick (nexclash/joyauto)
            from . import joyauto, mouse, newfeat
            try:
                slug = newfeat.slug_of(z80, a)
                notes = newfeat.notes_of(slug) if slug else None
                more = joyauto.add(z80, out, name, m, slug, notes, lines.append)
                more += mouse.add(z80, out, name, m, notes, lines.append)       # only a game whose notes ask (docs/MOUSE.md)
            except (ValueError, OSError) as e:
                lines.append('Joystick  : no option made - %s' % e)
        if sites or more:
            tgl, tskip = toggle_selection(m, sets)
            skip += [x for x in tskip if x not in skip]
        try:
            from . import nxcr
            from pathlib import Path
            with tempfile.TemporaryDirectory(dir=out) as staging:
                produced = maker(a, z80, staging, name, os.path.join(out, main), rep, lines.append,
                                 {k: os.path.join(out, f) for k, f in sets.items()},
                                 {k: (os.path.join(out, f), lg, w, {c: os.path.join(out, g) for c, g in cs.items()})
                                  for k, (f, lg, w, cs) in tgl.items()}, ck, m.get('needs', ()),
                                 m.get('excludes', ()))
                if maker is make:
                    for x in check_main_off(produced, z80) + check_skip_toggle(
                            produced, z80, os.path.join(out, main), {k: os.path.join(out, f) for k, f in sets.items()},
                            {k: (os.path.join(out, f), {c: os.path.join(out, g) for c, g in cs.items()})
                             for k, (f, _lg, _w, cs) in tgl.items()}, sites, lines.append):
                        raise ValueError(x)
                from . import newfeat               # the notes' "- New feature:" lines, for every packager
                newfeat.told_in(produced, a, z80, lines.append, more)
                alpha_told(produced, a, z80, lines.append)
                from . import derived               # what the patch still carries of the game: a notice, never a refusal
                derived.told_in(produced, getattr(a, 'nxcr_media', [z80]), lines.append)
                destination = Path(out) / Path(produced).name
                try:
                    patch_bytes = Path(produced).read_bytes()
                    languages = getattr(a, 'nxc_language_profile', None)
                    if languages:
                        _, routes = language_options(languages, sets)
                        media = getattr(a, 'nxcr_media', [z80])
                        raw = [Path(p).read_bytes() for p in media]
                        from . import nxc
                        game = raw[0] if len(raw) == 1 else nxc.FileSet(raw, [nxc.kind_of_name(p) for p in media])
                        verify_languages(languages, patch_bytes, game, routes)
                    pack = getattr(a, 'nxc_pack', None)
                    packs = pack_name = None
                    if pack:                    # the .nxb ships beside the .nxc, with its stem
                        from . import nxb
                        pack_name = destination.stem + '.nxb'
                        (Path(out) / pack_name).write_bytes(pack['data'])
                        packs = [nxb.nxcr_record(pack, pack_name)]
                    # a.nxcr_pending: the recipe's pending assets (those the nxc tools do not export yet, such as a
                    # picture pack's entries), or a callable (the patch's bytes, the .nxb's file name or None) -> them,
                    # for games whose views are named by stream number, known once the patch is made;
                    # a.nxcr_coverage: nxcr.create's coverage hook
                    pending = getattr(a, 'nxcr_pending', None)
                    recipe = nxcr.publish(destination, patch_bytes,
                                          getattr(a, 'nxcr_media', [z80]),
                                          declarations=getattr(a, 'nxcr_features', {}),
                                          descriptions={k: v[2] for k, v in tgl.items()}, packs=packs,
                                          pending=pending(patch_bytes, pack_name) if callable(pending) else pending,
                                          coverage=getattr(a, 'nxcr_coverage', None),
                                          credits=getattr(a, 'nxcr_credits', None))
                except (ImportError, OSError, ValueError) as e:
                    reason = str(e)
                    if isinstance(e, ImportError):
                        reason += '; install the export dependencies with python -m pip install -r requirements.txt'
                    message = 'NXC pair not published: %s (the .nex inputs are kept)' % reason
                    if os.path.exists(rp):
                        with open(rp, 'a') as report:
                            report.write(message + '\n')
                    raise Refused(message) from e
                dst = str(destination)
                lines.append('NXCR      : ' + recipe.name)
                if packs:
                    lines.append('NXB       : %s  %d bytes, %d entries, SHA-256 %s: ship it beside the .nxc' % (
                        packs[0]['file'], packs[0]['size'], len(packs[0]['entries']), packs[0]['sha256']))
                lines.append('NXC SHA256: ' + nxcr.digest(patch_bytes))
                doc = json.loads(recipe.read_bytes())
                lines.append('            verified layouts %d, mapped assets %d, features without mapped assets %d' % (
                    len(doc['views']), len(doc['assets']), sum(not f.get('assets') for f in doc['features'].values())))
        except Refused:
            raise
        except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, SystemExit) as e:
            lines.append('NXC       : not made - %s (the .nex files are kept)' % e)
    if dst:
        lines.append('            share %s: it needs the player\'s own copy of the game; loader and card setup: %s' % (
            os.path.basename(dst), SHARE))
        held = [main] + list(sets.values()) + [x for f, _lg, _w, cs in tgl.values() for x in [f] + list(cs.values())]
        kept = sorted(f for f in {m['default'], m['plain']} | {v for c in m['colours'].values() for v in c.values()}
                      | set(toggle_files(m)) | set(m['other']) if f and f not in held)
        if not getattr(a, 'nex', False):
            for f in held:
                os.remove(os.path.join(out, f))
            lines.append('            removed %s: the .nxc holds them (--nex keeps the .nex files)' % ', '.join(held))
        why = dict(skip)
        profile = getattr(a, 'nxc_language_profile', None)
        if profile:
            from pathlib import Path
            references = {Path(profile['stock']).resolve()} if profile.get('stock') else set()
            for translation in profile['translations'].values():
                references.update(Path(p).resolve() for p in translation['builds'].values())
            checked_refs = [f for f in kept if (Path(out) / f).resolve() in references]
            if checked_refs:
                lines.append('            verified language references kept: ' + ', '.join(checked_refs))
                kept = [f for f in kept if f not in checked_refs]
        if kept:
            lines.append('            kept %s: not in the .nxc' % ', '.join(
                '%s (%s)' % (f, why.get(f) or ('the plain conversion' if f == m['plain'] else
                                               'the build without the loading screen' if f == m['default'] else 'not a packaged role'))
                for f in kept))
    print('\n'.join(lines))
    if os.path.exists(rp):
        open(rp, 'a').write('\n'.join(lines) + '\n')
    return dst


def alpha_told(path, a, z80, say):
    """package's step for an alpha, after its new features: the warning in the notes and the menu's help (nexclash/alpha.py)."""
    rec = record_of(a, z80, md5(z80))
    if alpha.shown(rec):
        from nexclash import newfeat
        with open(path, 'rb') as f:
            data = f.read()
        data, said = alpha.mark_patch(data, newfeat.media(getattr(a, 'nxcr_media', [z80])), rec)
        with open(path, 'wb') as f:
            f.write(data)
        for x in said:
            say(x)


# ------------------------------------------------------------------------- "Skip manual check" on every build

SKIP_SUFFIX = '_skipmanual'     # NAME_sprites.nex -> NAME_sprites_skipmanual.nex (the SD path names its own: sdauto)


def _skip_menu():
    from nexclash import manualskip
    return manualskip.MENU


def nex_offsets(d):
    """{16K bank: file offset of its first byte} of a .nex (nxc.ORDER, after the header and any screen)."""
    from nexclash import nxc
    nxc.check_nex(d)
    off, out = 512 + nxc.screen_size(d[10]), {}
    for b in nxc.ORDER:
        if d[18 + b]:
            out[b] = off
            off += nxc.BANK
    if off > len(d):
        raise ValueError('the .nex is shorter than the banks it lists')
    return out


def skip_nex(d, sites):
    """A finished build d (.nex bytes) with the manual-check skip written at the snapshot's sites (manualskip.find on
    the .z80) -> (bytes, [file offsets of the bytes changed]); ValueError when the build does not hold them. Engines
    move and patch code, so each site must be found again in the build itself, by manualskip.find on its own banks:
    the same kind, bank, offset and original bytes, the routine's whole shape around it unchanged. Nothing else is
    written, and nothing is moved: the .nex only, never the player's game."""
    from nexclash import manualskip
    at = nex_offsets(d)
    banks = {b: bytes(d[o:o + 0x4000]) for b, o in at.items()}
    have = set(manualskip.find(manualskip._Snap(banks)))
    miss = [s for s in sites if s not in have]
    if miss:
        raise ValueError('the build does not hold the check as the snapshot has it (%s)' % ', '.join(
            '%s bank %d 0x%04X' % (k, b, o) for k, b, o, _x, _y in miss))
    out, pos = bytearray(d), []
    for _k, b, o, orig, new in sites:
        p = at[b] + o
        if bytes(out[p:p + len(orig)]) != orig:         # two sites over one another: never in manualskip's kinds
            raise ValueError('bank %d 0x%04X: not the original bytes' % (b, o))
        out[p:p + len(new)] = new
        pos += [p + i for i in range(len(new)) if orig[i] != new[i]]
    return bytes(out), sorted(pos)


def _snapshot_sites(z80):
    """manualskip's sites in the .z80 the build was made from -> [] for anything else (a tape set, a .sna)."""
    from nexclash import manualskip
    if not str(z80).lower().endswith('.z80'):
        return []
    try:
        from nexclash import z80tonex
        return manualskip.find(z80tonex.Z80Snapshot(str(z80)))
    except (ValueError, IndexError, OSError):
        return []


def add_manual_skip(z80, out, name, m, say):
    """The owner's decision (2026-12-12): every build of a snapshot with a manual check manualskip finds offers
    "Skip manual check", a logic toggle off by default, whatever made it (a dedicated engine, a generic sprite build,
    the SD build). The SD build declares its own (sdauto, built from the patched snapshot): nothing is added then.
    Otherwise each build the .nxc carries (the main one, default or loading, and each colour set) gets a twin
    NAME_..._skipmanual.nex, written by skip_nex from the finished file, added to the manifest m as the toggle. The
    base builds are not touched. Every build carried must hold the sites as the snapshot has them, the engine's own
    toggles too (else their changes and the skip could overlap): if any does not, no toggle, a report line says why.
    -> the sites, or None when nothing is added."""
    from nexclash import manualskip, nxc
    if manualskip.MENU in m['toggles']:
        return None
    sites = _snapshot_sites(z80)
    if not sites:
        return None
    v = 'loading' if m['loading'] is not None else 'default'
    main = m[v]
    if main is None:
        return None
    where = '%s at %s' % (', '.join(sorted({s[0] for s in sites})),
                          ', '.join('bank %d 0x%04X' % (s[1], s[2]) for s in sites))
    if len(m['toggles']) >= nxc.TOGGLES_MAX:
        say('NXC       : %s not offered (%s): the build already has %d toggles, the most a .nxc offers' % (
            manualskip.MENU, where, nxc.TOGGLES_MAX))
        return None
    carried = {None: main}
    carried.update({k: c[v] for k, c in m['colours'].items() if c[v]})
    others = [f for t in m['toggles'].values() for f in [t[v]] + [c[v] for c in t['colours'].values()] if f]
    made = {}
    try:
        for f in others:
            skip_nex(open(os.path.join(out, f), 'rb').read(), sites)
        for k, f in carried.items():
            data, _pos = skip_nex(open(os.path.join(out, f), 'rb').read(), sites)
            made[k] = f[:-4] + SKIP_SUFFIX + '.nex'
            with open(os.path.join(out, made[k]), 'wb') as g:
                g.write(data)
    except ValueError as e:
        for f in made.values():
            os.remove(os.path.join(out, f))
        say('NXC       : %s not offered (%s in the snapshot): %s' % (manualskip.MENU, where, e))
        return None
    t = {'logic': True, 'what': manualskip.WHAT, 'default': None, 'loading': None,
         'colours': {k: {'default': None, 'loading': None} for k in made if k}}
    t[v] = made[None]
    for k in made:
        if k:
            t['colours'][k][v] = made[k]
    m['toggles'][manualskip.MENU] = t
    say('NXC       : %s: %s (%s), the toggle off by default; each build carried holds the check as the '
        'snapshot has it' % (manualskip.MENU, made[None], where))
    return sites


def check_skip_toggle(f, z80, main, colours, toggles, sites, say):
    """After make: the .nxc's "Skip manual check" toggle, if it has one, gives the base build with the option off and
    exactly skip_nex(base) with it on, for the main build and each colour set: the two differ only in the sites'
    bytes. Holds for the SD path's toggle (sdauto builds it from the patched snapshot) as for add_manual_skip's.
    toggles: {NAME: (file, {SET: file})} as make had them. -> problems."""
    from nexclash import manualskip, nxc
    if manualskip.MENU not in toggles:
        return []
    sites = sites or _snapshot_sites(z80)
    if not sites:
        return ['%s offered, but the snapshot has no manual check' % manualskip.MENU]
    data, game = open(f, 'rb').read(), open(z80, 'rb').read()
    tf, tcs = toggles[manualskip.MENU]
    probs = []
    for c, base_f, skip_f in [(None, main, tf)] + [(c, colours[c], g) for c, g in sorted(tcs.items())]:
        off = nxc.apply(data, game=game, colours=c)
        on = nxc.apply(data, game=game, colours=c, toggles=[manualskip.MENU])
        base, twin = (same_banks(full, x) or x for full, x in ((off, open(base_f, 'rb').read()), (on, open(skip_f, 'rb').read())))
        want, pos = skip_nex(base, sites)               # (make() may have put empty banks beside a build's own)
        diff = [i for i in range(min(len(off), len(on))) if off[i] != on[i]]
        what = ' with colour set %s' % c if c else ''
        if off != base:
            probs.append('%s off%s: not %s' % (manualskip.MENU, what, os.path.basename(base_f)))
        if on != want or on != twin:
            probs.append('%s on%s: not %s written at the sites' % (manualskip.MENU, what, os.path.basename(base_f)))
        if len(off) != len(on) or diff != pos:
            probs.append('%s%s: off and on differ at %d bytes, the sites at %d' % (manualskip.MENU, what, len(diff), len(pos)))
        if not probs:
            say('            %s%s: off gives %s, on gives it with only the %d site bytes changed (%s)' % (
                manualskip.MENU, what, os.path.basename(base_f), len(pos),
                ', '.join('%s bank %d 0x%04X' % (k, b, o) for k, b, o, _x, _y in sites)))
    return probs


def check_main_off(f, z80):
    """An SD-only patch (main line "SD Card Support", sdauto.FIX_LABEL): the main line starts on (the format: every
    menu's main line starts [ ON]), and off it gives the player's own game file exactly, which the Next then loads as
    the plain conversion. -> problems."""
    from nexclash import nxc, sdauto
    data = open(f, 'rb').read()
    if nxc.fix_label(data) != sdauto.FIX_LABEL:
        return []
    game = open(z80, 'rb').read()
    if nxc.original_with_pokes(data, game, []) != game:
        return ['%s off does not give %s itself' % (sdauto.FIX_LABEL, os.path.basename(z80))]
    return []


# ------------------------------------------- "Skip manual check" for tape packagers and engines' release commands
# The owner's decision (2026-12-13): builds whose .nxc an engine makes itself (a tape_packager, a release command such
# as `python -m nexclash.cauldron_2 nxc`) offer the toggle as every other build does, wherever manualskip finds a
# check in the state the build starts from (the snapshot, or a tape target's --start). No site: nothing changes.

def skip_twins(state, builds, folder, say, others=()):
    """manualskip's sites in state (the .z80 the build starts from) and a twin of each build in builds {key: .nex
    path} with them written (skip_nex), in folder; every build in others (ones the .nxc also holds) must hold the sites
    too. -> (sites, {key: twin path}); (None, {}) with no site, or with a line said when a build does not hold them."""
    from nexclash import manualskip
    sites = _snapshot_sites(state)
    if not sites:
        return None, {}
    where = '%s at %s' % (', '.join(sorted({s[0] for s in sites})),
                          ', '.join('bank %d 0x%04X' % (s[1], s[2]) for s in sites))
    made = {}
    try:
        for f in others:
            skip_nex(open(f, 'rb').read(), sites)
        for k, f in builds.items():
            data, _pos = skip_nex(open(f, 'rb').read(), sites)
            made[k] = os.path.join(folder, os.path.basename(f)[:-4] + SKIP_SUFFIX + '.nex')
            with open(made[k], 'wb') as g:
                g.write(data)
    except ValueError as e:
        for f in made.values():
            os.remove(f)
        say('NXC       : %s not offered (%s in the start state): %s' % (manualskip.MENU, where, e))
        return None, {}
    say('NXC       : %s: %s (%s), the toggle off by default; each build carried holds the check as the start '
        'state has it' % (manualskip.MENU, os.path.basename(made[None]), where))
    return sites, made


def _skip_in_make(a, z80, out, spr, colours, toggles, say):
    """nxcout.make called by an engine's tape_packager (nxcout.package's own make path adds the toggle before make,
    add_manual_skip): the toggle added here the same way, twins in out. -> (toggles, sites or None)."""
    from nexclash import manualskip
    if not getattr(a, 'tape_packager', None) or manualskip.MENU in toggles:
        return toggles, None
    if len(toggles) >= _toggles_max():
        if _snapshot_sites(z80):
            say('NXC       : %s not offered: the build already has %d toggles, the most a .nxc offers' % (
                manualskip.MENU, len(toggles)))
        return toggles, None
    others = [x for f, _lg, _w, cs in toggles.values() for x in [f] + list(cs.values())]
    sites, made = skip_twins(z80, dict({None: spr}, **colours), out, say, others)
    if not sites:
        return toggles, None
    toggles = dict(toggles)
    toggles[manualskip.MENU] = (made[None], True, manualskip.WHAT, {k: f for k, f in made.items() if k})
    return toggles, sites


def _toggles_max():
    from nexclash import nxc
    return nxc.TOGGLES_MAX


def nxc_make(z80, nex, target, info, say=None, **kw):
    """nxc.make for an engine's own packager or release command, with "Skip manual check" added when manualskip finds
    a check in the start state (kw's start for a tape target, else the .z80 itself) and every build the .nxc holds
    (nex, its colour and language sets, its toggles) holds it unchanged: a twin of nex with the sites written goes in
    as a logic toggle with its PRF1 toggle_N line. Afterwards the .nxc must give nex with the option off and the twin
    with it on, differing only in the sites' bytes, for each colour set too. With no site (or one a build does not
    hold: a line says why) the call is nxc.make's own, unchanged. -> nxc.make's (patch, stats)."""
    from nexclash import manualskip, nxc
    paths = list(z80) if isinstance(z80, (list, tuple)) else [z80]
    toggles = dict(kw.get('toggles') or {})
    state = kw.get('start') or paths[0]
    if manualskip.MENU in toggles or not _snapshot_sites(state):
        return nxc.make(z80, nex, target, info, **kw)
    say = say or print
    if len(toggles) >= nxc.TOGGLES_MAX:
        say('NXC       : %s not offered: the build already has %d toggles, the most a .nxc offers' % (
            manualskip.MENU, len(toggles)))
        return nxc.make(z80, nex, target, info, **kw)
    path_of = lambda v: v[0] if isinstance(v, tuple) else v
    colours = {k: path_of(v) for k, v in (kw.get('colours') or {}).items()}
    others = list(colours.values()) + [path_of(v) for v in (kw.get('languages') or {}).values()] + \
        [p for p, _lg in toggles.values()]
    with tempfile.TemporaryDirectory() as d:
        sites, made = skip_twins(state, {None: str(nex)}, d, say, [str(x) for x in others])
        if not sites:
            return nxc.make(z80, nex, target, info, **kw)
        n = sum(1 for _p, lg in toggles.values() if lg) + 1        # nxc.make numbers logic toggles in order
        proof = dict(kw.get('proof') or {})
        proof['toggle_%d' % n] = _ascii('%s; the build with only the check\'s site bytes changed, checked on read-back'
                                        % manualskip.WHAT)
        toggles[manualskip.MENU] = (made[None], True)
        f, stats = nxc.make(z80, nex, target, info, **dict(kw, toggles=toggles, proof=proof))
        _check_skip_nxc(f, paths, str(nex), colours, sites, say)
        return f, stats


def _check_skip_nxc(f, paths, nex, colours, sites, say):
    """The .nxc f (bytes) made with "Skip manual check": applied to the game (paths: its file, or a set of tapes) it
    gives nex with the option off and skip_nex(nex) with it on, the two differing only in the sites' bytes; each
    colour set {NAME: .nex path} the same way. ValueError otherwise."""
    from nexclash import manualskip, nxc
    datas = [nxc.read_file(p) for p in paths]
    game = datas[0] if len(paths) == 1 else nxc.FileSet(datas, [nxc.kind_of_name(p) for p in paths])
    probs, count = [], None
    for c, base_f in [(None, nex)] + sorted(colours.items()):
        base = open(base_f, 'rb').read()
        want, pos = skip_nex(base, sites)
        count = len(pos) if count is None else count
        off = nxc.apply(f, game=game, colours=c)
        on = nxc.apply(f, game=game, colours=c, toggles=[manualskip.MENU])
        diff = [i for i in range(min(len(off), len(on))) if off[i] != on[i]]
        if off != base or on != want or len(off) != len(on) or diff != pos:
            probs.append('%s%s: off is %s, on is %s, they differ at %d bytes, the sites at %d' % (
                manualskip.MENU, ' with colour set %s' % c if c else '', 'the build' if off == base else 'not the build',
                'the build with the sites written' if on == want else 'not that', len(diff), len(pos)))
    if probs:
        raise ValueError('; '.join(probs))
    say('            %s: off gives %s, on gives it with only the %d site bytes changed%s' % (
        manualskip.MENU, os.path.basename(nex), count, ' (each colour set too)' if colours else ''))


def run_make(nxc, argv, say=None):
    """_run(nxc, argv) for an engine's `nxc.py make NEX GAME ... -o OUT` (tape targets with --start), with "Skip
    manual check" added as nxc_make adds it: when manualskip finds a check in the start state (--start, else GAME) and
    every build the command names holds it, --toggle-logic with a twin of NEX and its PRF1 toggle_N line are added,
    and the written .nxc is checked off / on. With no site argv runs unchanged. -> _run's lines."""
    import argparse
    from nexclash import manualskip
    if argv[:1] != ['make']:
        return _run(nxc, argv)
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('nex'); ap.add_argument('game'); ap.add_argument('-o', '--output')
    ap.add_argument('--start'); ap.add_argument('--also', action='append', default=[])
    for x in ('--colours', '--language', '--toggle', '--toggle-logic'):
        ap.add_argument(x, action='append', default=[])
    a, _rest = ap.parse_known_args(argv[1:])
    named = lambda items: dict(x.split('=', 1) for x in items)
    toggles = dict(named(a.toggle), **named(a.toggle_logic))
    state = a.start or a.game
    if manualskip.MENU in toggles or not _snapshot_sites(state):
        return _run(nxc, argv)
    say = say or print
    if len(toggles) >= nxc.TOGGLES_MAX:
        say('NXC       : %s not offered: the build already has %d toggles, the most a .nxc offers' % (
            manualskip.MENU, len(toggles)))
        return _run(nxc, argv)
    colours = named(a.colours)
    with tempfile.TemporaryDirectory() as d:
        sites, made = skip_twins(state, {None: a.nex}, d, say,
                                 list(colours.values()) + list(named(a.language).values()) + list(toggles.values()))
        if not sites:
            return _run(nxc, argv)
        n = len(a.toggle_logic) + 1                 # nxc.make numbers logic toggles in order
        lines = _run(nxc, list(argv) + [
            '--toggle-logic', '%s=%s' % (manualskip.MENU, made[None]),
            '--proof', 'toggle_%d=%s' % (n, _ascii('%s; the build with only the check\'s site bytes changed, checked on '
                                                   'read-back' % manualskip.WHAT))])
        _check_skip_nxc(open(a.output, 'rb').read(), [a.game] + a.also, a.nex, colours, sites, say)
        return lines


# ------------------------------------------------------------------------------------------- checks

def selfcheck():
    """selftest --tools, no game data: the vendored packager and compressor match their pins, and the metadata
    rules on synthetic input. -> list of failures."""
    bad = []
    if _sha(os.path.join(ROOT, 'nexclash', 'nxc.py')) != NXC_PIN['sha256']:
        bad.append('nexclash/nxc.py differs from %s %s (THIRD-PARTY-NOTICES)' % (NXC_PIN['repo'], NXC_PIN['commit'][:7]))
    from nexclash import nxc
    if nxc.CREDIT != 'Built with NexClash by Dean Woodyatt (Bleugh.biz, bleughb/nexclash, GPL-3.0-or-later)':
        bad.append(('credit', nxc.CREDIT))
    try:
        zx0_dir()
    except RuntimeError as e:
        bad.append(str(e))
    rep = 'Game      : x\nVerify    : x.rzx  100 frames -> IDENTICAL\nUnit      : 5 -> PASS\nResult    : PASSED\n'
    p = proof(rep, 'no-such-md5', 'no-such-md5', 300)
    if not p['replay'].startswith('Verify : x.rzx 100 frames -> IDENTICAL; Unit : 5 -> PASS') or 'coverage' not in p:
        bad.append(('proof from a run', p))
    if proof('Game      : x\n', 'no-such-md5', 'no-such-md5') != {'replay': 'not verified'}:
        bad.append('proof without a verification')
    with tempfile.TemporaryDirectory() as d:                 # outputs.json "toggles": {} or [] mean none, a list is refused
        for toggles, ok in (([], True), ({}, True), ({'Trainer': {'default': 'g.nex'}}, True), (['Trainer'], False)):
            with open(os.path.join(d, 'g_outputs.json'), 'w') as f:
                json.dump({'default': 'g_sprites.nex', 'toggles': toggles}, f)
            try:
                got = sorted(manifest(d, 'g', since=0)['toggles'])
            except ValueError as e:
                got = 'toggles' in str(e) and 'refused'
            if got != (sorted(toggles) if ok else 'refused'):
                bad.append(('outputs.json toggles', toggles, got))
    bad += proof_selfcheck()
    bad += clash_selfcheck()
    bad += layout_selfcheck()
    bad += version_selfcheck()
    inf = b'fix_label=Colour clash fix\nnxb=g 1 2 3:4\nmark=beta\nnotes=n\n'
    if mark_inf1(inf, 'silver') != b'fix_label=Colour clash fix\nnxb=g 1 2 3:4\nmark=silver\nnotes=n\n' or \
            mark_inf1(b'notes=n\nversion=1.0\n', 'gold') != b'version=1.0\nmark=gold\nnotes=n\n' or b'mark' in mark_inf1(inf, ''):
        bad.append('INF1 mark: not right after the menu keys and nxb, or not replaced')
    if mark_of('no-such-md5', 'no-such-md5') is not None:
        bad.append('INF1 mark: a build no record verified got a mark')
    md, keep_r = 'e' * 32, _records
    try:
        for res, want in ((['pass'], 'bronze'), (['pass', 'fail'], None), (['pass', 'fail', 'pass'], 'bronze')):
            rec = {'inputs': {'snapshot': {'md5': 's'}}, 'outputs': {'sprites': {'md5': md}}, 'mark': {'mark': 'bronze', 'board': [
                {'build': md, 'board': 'KS3', 'date': '2026-12-2%d' % i, 'result': x} for i, x in enumerate(res)]}}
            globals()['_records'] = lambda: [rec]
            if mark_of('s', md) != want:
                bad.append('INF1 mark after the board results %s: %r' % (res, mark_of('s', md)))
    finally:
        globals()['_records'] = keep_r
    if target(type('A', (), {})(), 'd/Chuckie Egg (1983)(A\'n\'F)[a3].z80')[1] is not None or \
            target(type('A', (), {})(), 'd/chuckie_egg.z80')[1] is None:
        bad.append('target: TOSEC name test')
    keep = {k: os.environ.get(k) for k in ('NEXCLASH_CONFIG', 'NEXCLASH_PATCH_BY')}
    with tempfile.TemporaryDirectory() as d:
        os.environ['NEXCLASH_CONFIG'] = os.path.join(d, 'sub', 'config.json')
        os.environ.pop('NEXCLASH_PATCH_BY', None)
        try:
            one = patch_by(type('A', (), {'patch_by': 'Ann Author'})())
            two = patch_by(type('A', (), {})())
            if one[0] != 'Ann Author' or two != ('Ann Author', os.environ['NEXCLASH_CONFIG']):
                bad.append(('patch_by saved once', one, two))
        finally:
            for k, v in keep.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    return bad


def version_selfcheck():
    """An updated game's .nxc states the version its history gives that build, not 1.0."""
    keep, bad = globals()['_records'], []
    rec = {'inputs': {'snapshot': {'md5': 's'}}, 'outputs': {'sprites': {'md5': 'b2'}}, 'mark': {'version': '1.0', 'history': [
        {'version': '1.0', 'build': 'b1'}, {'version': '1.2', 'build': 'b2'}]}}
    own = dict(rec, inputs={'snapshot': {'md5': 't'}}, version='2.1')
    new = dict(rec, inputs={'snapshot': {'md5': 'u'}}, mark={})
    globals()['_records'] = lambda: [rec, own, new]
    try:
        got = [version_of(h, 'b2') for h in 'stu'] + [version_of('s', 'b1')]
    finally:
        globals()['_records'] = keep
    if got != ['1.2', '2.1', '1.0', VERSION]:
        bad.append(('the version a .nxc states', got))
    return bad


def clash_selfcheck():
    """Two options that change one byte exclude each other in the patch, a third stays free; the pair on together is refused."""
    from nexclash import nxc
    head = bytearray(512)
    head[:8], head[8], head[9] = b'NextV1.2', 0, 1
    head[12:16], head[18 + 5] = b'\x00\x60\x00\x80', 1
    old, bad = nxc.ZX0_DIR, []

    def nex(*pokes):
        d = bytearray(16384)
        for at, v in pokes:
            d[at] = v
        return bytes(head) + bytes(d)
    with tempfile.TemporaryDirectory() as d:
        f = lambda n: os.path.join(d, n)     # noqa: E731
        builds = {'main': nex((0x2000, 3), (0x2001, 3)), 'off': nex((0x2000, 0), (0x2001, 3)), 'old': nex(), 'far': nex((0x2000, 3), (0x2001, 3), (0x3000, 7))}
        for n, b in builds.items():
            open(f(n), 'wb').write(b)
        got = clashes(f('main'), {'Painted': f('off')}, {'Off': f('off'), 'Old': f('old'), 'Far': f('far')})
        if got != [('colours:Painted', 'toggle:Off'), ('colours:Painted', 'toggle:Old'), ('toggle:Off', 'toggle:Old')]:
            bad.append(('option clashes', got))
        if clashes(f('main'), {}, {'Off': f('off'), 'Old': f('old')}, [('Off', 'Old')]):
            bad.append('option clashes: a pair where one needs the other')
        two = {'Off': f('off'), 'Far': f('far')}                            # two options declared apart, though no byte is shared
        if declared_apart([('Off', 'Far'), ('Far', 'Paint')], f('main'), {'Paint': f('old')}, two) != [('toggle:Far', 'toggle:Off'), ('colours:Paint', 'toggle:Far')] \
                or declared_apart([], f('main'), {}, two):
            bad.append('options declared apart: the pairs')
        for why, pair, tg, need in (('a name no option has', ('Off', 'Gone'), two, ()), ('one that needs the other', ('Off', 'Far'), two, [('Far', 'Off')]),
                                    ('an option and itself', ('Off', 'Off'), two, ()),
                                    ('two that are both on by default', ('Off', 'Far'), {'Off': f('main'), 'Far': f('main')}, ())):
            try:
                declared_apart([pair], f('main'), {}, tg, need)
                bad.append('options declared apart: %s was taken' % why)
            except ValueError:
                pass
        less = nex((0x2000, 9))
        more = bytearray(builds['main'] + b'\5' * 16384)
        more[9], more[18 + 13] = 2, 1
        if same_banks(bytes(more), less) != bytes(more[:512]) + less[512:] + b'\5' * 16384 or same_banks(builds['main'], less) is not None:
            bad.append('option banks: a build with fewer banks is not put in the main layout')
        if same_banks(bytes(more), less[:12] + b'\1' + less[13:]) is not None:
            bad.append('option banks: another stack passed')
        try:
            nxc.ZX0_DIR = zx0_dir()
            game = bytes(16384 * 3 + 27)
            open(f('g.sna'), 'wb').write(game)
            args = ['make', f('main'), f('g.sna'), '-o', f('g.nxc'), '--proof', 'replay=not verified', '--patch-by', 'x']
            for n in ('off', 'old', 'far'):
                args += ['--toggle', '%s=%s' % (n.title(), f(n))]
            for x, y in got[2:]:
                args += ['--excludes', '%s=%s' % (x, y)]
            _run(nxc, args)
            p = open(f('g.nxc'), 'rb').read()
            for n in ('off', 'old', 'far'):
                if nxc.apply(p, game=game, toggles=[n.title()]) != builds[n]:
                    bad.append('option clashes: %s alone is not its build' % n)
            if nxc.apply(p, game=game, toggles=['Off', 'Far']) != nex((0x2001, 3), (0x3000, 7)):
                bad.append('option clashes: two free options are not both on')
            try:
                nxc.apply(p, game=game, toggles=['Off', 'Old'])
                bad.append('option clashes: two that change one byte were both on')
            except ValueError:
                pass
            pairs = declared_apart([('Far', 'Off')], f('main'), {}, two)      # the whole way: a patch with the declared pair
            _run(nxc, args[:args.index('--excludes')] + ['--excludes', '='.join(got[2]), '--excludes', '='.join(pairs[0])])
            p = open(f('g.nxc'), 'rb').read()
            if nxc.apply(p, game=game, toggles=['Far']) != builds['far']:
                bad.append('options declared apart: one alone is not its build')
            try:
                nxc.apply(p, game=game, toggles=['Off', 'Far'])
                bad.append('options declared apart: both were on')
            except ValueError as e:
                if 'excludes' not in str(e):
                    bad.append(('options declared apart: refused for another reason', str(e)))
        except (ValueError, OSError, RuntimeError, SystemExit) as e:
            bad.append(('option clashes: the patch was refused', str(e)))
        finally:
            nxc.ZX0_DIR = old
    return bad


def layout_selfcheck():
    """Options with banks the main build has not: a colour set with data in a bank below 8, a switch with a bank of its own, a switch with
    fewer. make() must give a patch, each choice its own build with the other banks empty, and never write to the builds themselves."""
    from nexclash import nxc
    bad, head = [], bytearray(512)
    head[:8], head[12:16] = b'NextV1.2', b'\x00\x60\x00\x80'

    def nex(**banks):                               # b5=7: bank 5 full of 7
        h, have = bytearray(head), {int(k[1:]): v for k, v in banks.items()}
        for b in have:
            h[18 + b] = 1
        h[9] = len(have)
        return bytes(h) + b''.join(bytes([have[b]]) * nxc.BANK for b in nxc.ORDER if b in have)
    with tempfile.TemporaryDirectory() as d:
        f = lambda n: os.path.join(d, n)     # noqa: E731
        builds = {'T_sprites.nex': nex(b5=1, b12=2), 'T_enhanced.nex': nex(b5=1, b12=3, b4=9), 'T_far.nex': nex(b5=1, b12=2, b13=6),
                  'T_stock.nex': nex(b5=4)}
        for n, b in builds.items():
            open(f(n), 'wb').write(b)
        open(f('T.sna'), 'wb').write(bytes(nxc.BANK * 3 + 27))
        game, lines, a = bytes(nxc.BANK * 3 + 27), [], type('A', (), {'patch_by': None, 'target_file': None, 'pok': None, 'title': 'T'})()
        try:
            got = open(make(a, f('T.sna'), d, 'T', f('T_sprites.nex'), '', lines.append, {'Enhanced': f('T_enhanced.nex')},
                            {'Far': (f('T_far.nex'), False, '', {}), 'Stock': (f('T_stock.nex'), False, '', {})}), 'rb').read()
            for what, kw, want in (('main', {}, nex(b5=1, b12=2, b4=0, b13=0)), ('Enhanced', {'colours': 'Enhanced'}, nex(b5=1, b12=3, b4=9, b13=0)),
                                   ('Far', {'toggles': ['Far']}, nex(b5=1, b12=2, b4=0, b13=6)), ('Stock', {'toggles': ['Stock']}, nex(b5=4, b12=2, b4=0, b13=0))):
                if nxc.apply(got, game=game, **kw) != want:
                    bad.append('option banks: %s is not its build with the other banks empty' % what)
            if not any('T_sprites.nex exactly, with empty banks 4, 13' in x for x in lines):
                bad.append(('option banks: the report does not name the empty banks', lines[:2]))
        except (ValueError, OSError, RuntimeError, SystemExit) as e:
            bad.append(('option banks: no patch of a build with an option\'s bank below 8', str(e)))
        if any(open(f(n), 'rb').read() != b for n, b in builds.items()) or sorted(os.listdir(d)) != sorted([*builds, 'T.nxc', 'T.sna']):
            bad.append('option banks: a build was changed or something was left behind')
    main, far, near = nex(b5=1, b12=2), nex(b5=1, b12=3, b20=5), nex(b5=1, b12=3)
    if (banks_to_pad(main, [far], []), banks_to_pad(main, [far, near], []), banks_to_pad(main, [], [near])) != ([], [20], []):
        bad.append('option banks: a colour set with memory of its own (banks 8 and up) is padded, or two unlike ones are not')
    return bad


def _status(st, required=True):
    return {'schema': 1, 'checks': [dict(check='rom_paths', status=st, why='synthetic', required=required, coverage={})]}


def proof_selfcheck():
    """proof() against a run's structured status (no game data: a verified record's MD5s stand for a byte-identical
    build). An open check is kept whether or not the run has a Verify line, beside a record's proof (labelled
    historical) or 'not verified'; a complete rebuild gets the record's proof unchanged; nxc.py takes every result.
    -> list of failures."""
    from nexclash import nxc
    bad = []
    r0 = next((r for r in _records() if r.get('verified') and record_build(
        r['inputs']['snapshot'].get('md5'), (r.get('outputs') or {}).get('sprites', {}).get('md5')) == (r, None)), None)
    if r0 is None:
        return ['proof: no verified record to stand for a byte-identical build']
    h0, s0 = r0['inputs']['snapshot']['md5'], r0['outputs']['sprites']['md5']
    rebuild = 'Game      : x\nResult    : PASSED (rebuild)\n'
    run = 'Game      : x\nVerify    : x.rzx  100 frames -> IDENTICAL\nResult    : PASSED\n'
    inc, done = _status('incomplete'), _status('not run', False)
    hist = _record_proof(h0, s0)
    cases = [
        ('incomplete, no Verify line, record', proof(rebuild, h0, s0, checks=inc),
         lambda p: p['replay'] == 'historical: ' + hist['replay'] and p['replay_when'] == hist['replay_when']
         and qualified(p) and 'INCOMPLETE' in p[QUALIFY]),
        ('incomplete, no Verify line, no record', proof(rebuild, 'no-such-md5', 'no-such-md5', checks=inc),
         lambda p: p['replay'] == 'not verified' and qualified(p) and 'INCOMPLETE' in p[QUALIFY]),
        ('incomplete, Verify line', proof(run, h0, s0, checks=inc),
         lambda p: p['replay'].startswith('Verify : x.rzx') and qualified(p) and 'INCOMPLETE' in p[QUALIFY]),
        ('failed Verify line, record', proof('Verify    : a.rzx FAILED\n', h0, s0, checks=done),
         lambda p: p['replay'] == 'historical: ' + hist['replay'] and 'FAILED' in p.get(QUALIFY, '')),
        ('failed, no Verify line, record', proof(rebuild, h0, s0, checks=_status('fail')),
         lambda p: p['replay'].startswith('historical: ') and 'FAILED' in p.get(QUALIFY, '')),
        ('complete rebuild, record (unchanged)', proof(rebuild, h0, s0, checks=done), lambda p: p == hist),
        ('rebuild without a status, record (unchanged)', proof(rebuild, h0, s0), lambda p: p == hist),
        ('report Checks line INCOMPLETE, no status file', proof(rebuild + 'Checks    : INCOMPLETE: rom_paths incomplete\n',
                                                                h0, s0), lambda p: qualified(p)),
        ('Verify line, complete', proof(run + 'Checks    : COMPLETE: rom_paths pass\n', h0, s0, checks=_status('pass')),
         lambda p: not qualified(p)),
        ('Verify line, no status at all', proof(run, h0, s0), lambda p: qualified(p))]
    for label, p, ok in cases:
        try:
            nxc.proof_text(p)
        except ValueError as e:
            bad.append(('proof %s: nxc.py refuses it' % label, str(e)))
            continue
        if not ok(p):
            bad.append(('proof %s' % label, p))
    return bad


def chuckie_check(z80, work, nexclash_py, python):
    """selftest --tools with the reference: `patch` on Chuckie Egg writes the NXC/NXCR pair, nxc.py lists the patch, and
    applied to the game it gives exactly the sprite .nex `patch --nex` writes (the record's MD5).
    -> [(name, ok, info)]."""
    env = dict(os.environ, NEXCLASH_CONFIG=os.path.join(work, 'config.json'), NEXCLASH_PATCH_BY='selftest')
    a, b = os.path.join(work, 'nxc_default'), os.path.join(work, 'nxc_nex')
    for o, extra in ((a, []), (b, ['--nex'])):
        subprocess.run([python, nexclash_py, 'patch', z80, '-o', o] + extra, env=env, capture_output=True)
    name = os.path.splitext(os.path.basename(z80))[0]
    pa, spr = os.path.join(a, name + '.nxc'), os.path.join(b, name + '_sprites.nex')
    left = sorted(f for f in os.listdir(a) if f.endswith(('.nex', '.nxc', '.nxcr'))) if os.path.isdir(a) else []
    res = [('nxc: `patch` Chuckie Egg writes the NXC/NXCR pair and keeps only the plain chuckie_egg.nex (not in the .nxc)',
            left == [name + '.nex', name + '.nxc', name + '.nxcr'], left)]
    ls = subprocess.run([python, os.path.join(ROOT, 'nexclash', 'nxc.py'), pa], capture_output=True, text=True).stdout
    from nexclash import recstore
    rec = recstore.load('chuckie_egg')                                      # the record's MD5 and words, not a copy of them here
    rec_md5 = rec['outputs']['sprites']['md5']
    want = ['accepts %s, z80, 19515 bytes' % os.path.basename(z80), 'version=1.0', 'patch_by=selftest',
            'credit=Built with NexClash by Dean Woodyatt (Bleugh.biz, bleughb/nexclash, GPL-3.0-or-later)',
            'replay=%s (NexClash record chuckie_egg' % _ascii(rec['status']['software']), 'nex_md5=' + rec_md5]
    res.append(('nxc: nxc.py lists it (target, version 1.0, patch_by, credit, PRF1 from the record)',
                all(w in ls for w in want), [w for w in want if w not in ls] or ls[-300:]))
    got = None
    if os.path.exists(pa) and os.path.exists(spr):
        from nexclash import nxc
        got = hashlib.md5(nxc.apply(open(pa, 'rb').read(), game=open(z80, 'rb').read())).hexdigest()
    res.append(('nxc: applied to the game it gives the `--nex` sprite build exactly (%s)' % rec_md5[:8],
                got == (md5(spr) if os.path.exists(spr) else None) == rec_md5,
                (got, md5(spr) if os.path.exists(spr) else None)))
    return res


QAOP = 'QAOP + Space'
MULTI = (('nightshade', None, {(None, None): 'sprites', ('Enhanced', None): 'enhanced'}, ['plain']),
         ('starquake', None, {(None, None): 'loading'}, ['plain', 'sprites']),
         ('atic_atac', 'v13', {(None, None): 'sprites', ('Enhanced', None): 'enhanced', (None, QAOP): 'sprites_qaop',
                               ('Enhanced', QAOP): 'enhanced_qaop'}, ['plain']))


def _auto(python, nexclash_py, z80, o, rec, x, work, extra=()):
    """`auto` as the record's (or rework x's) rebuild, default .nxc output unless extra says otherwise."""
    rc = (x or rec)['rebuild']
    cmd = [python, nexclash_py, 'auto', z80, '--no-record', '-o', o] + list((x or {}).get('args', [])) + \
        [v for v in rc.get('args', []) if v != '--no-record'] + list(extra)
    if x is not None and rc.get('decisions'):
        dp = os.path.join(work, 'rework_%s_decisions.json' % x['name'])
        json.dump(rc['decisions'], open(dp, 'w'))
        cmd += ['--decisions', dp]
    env = dict(os.environ, NEXCLASH_CONFIG=os.path.join(work, 'config.json'), NEXCLASH_PATCH_BY='selftest',
               **(x or {}).get('env', {}))
    subprocess.run(cmd, env=env, capture_output=True)


def multi_check(src, work, nexclash_py, python, stage):
    """selftest --tools with the reference: the default output of builds with several outputs (Nightshade: default +
    Enhanced; Starquake: the loading variant; Atic Atac v1.3: default + Enhanced + the QAOP + Space toggle, alone and
    with Enhanced) packages every variant, keeps the outputs the .nxc does not hold, and each variant read back from
    the .nxc is its record's MD5. stage = selftest.stage. -> [(name, ok, info)], or [('SKIP', why)] per record whose
    reference files are missing."""
    from nexclash import nxc, recstore
    res = []
    for game, rw, want, keep in MULTI:
        rec = recstore.load(game)
        d, why = stage(rec, src, os.path.join(work, 'multi'))
        x = next((r for r in rec.get('rework', []) if r['name'] == rw), None) if rw else None
        if d is None or (x or {}).get('_missing'):
            res.append(('SKIP', 'nxc multi-output %s%s: %s' % (game, ' rework %s' % rw if rw else '',
                                                               why or x['_missing'])))
            continue
        label = game + (' v%s' % x.get('version', rw) if x else '')
        outs = (x or rec)['outputs']
        z80 = os.path.join(d, rec['inputs']['snapshot']['name'])
        o = os.path.join(d, 'nxc_default' + ('_' + rw if rw else ''))
        _auto(python, nexclash_py, z80, o, rec, x, d)
        name = os.path.splitext(os.path.basename(z80))[0]
        pa = os.path.join(o, name + '.nxc')
        left = sorted(f for f in os.listdir(o) if f.endswith(('.nex', '.nxc'))) if os.path.isdir(o) else []
        wl = sorted([name + '.nxc'] + [rec['outputs'][k]['file'] for k in keep])
        res.append(('nxc: %s default output = %s (the outputs the .nxc does not hold are kept)' % (label, ', '.join(wl)),
                    left == wl, left))
        f = open(pa, 'rb').read() if os.path.exists(pa) else b''
        sets = sorted({k for k, _ in want if k})
        res.append(('nxc: %s offers colour sets %s' % (label, sets or 'none'), bool(f) and sorted(nxc.colour_sets(f)) == sets,
                    nxc.colour_sets(f) if f else 'no .nxc'))
        tg = [(t, True) for t in sorted({t for _, t in want if t})]
        res.append(('nxc: %s offers toggles %s' % (label, tg or 'none'), bool(f) and nxc.toggles_of(f) == tg,
                    nxc.toggles_of(f) if f else 'no .nxc'))
        if tg:
            prf = _prf1(f) if f else {}
            res.append(('nxc: %s PRF1 toggle_1 says what the toggle changes' % label,
                        prf.get('toggle_1', '').startswith(tg[0][0] + ', changes the game logic'), prf.get('toggle_1')))
        g = open(z80, 'rb').read()
        for (k, t), out_key in want.items():
            exp = outs[out_key]['md5']
            got = hashlib.md5(nxc.apply(f, game=g, colours=k, toggles=[t] if t else ())).hexdigest() if f else None
            res.append(('nxc: %s %s read back = the record\'s %s (%s)' % (
                label, ' + '.join(v for v in (k, t) if v) or 'default', out_key, exp[:8]), got == exp, got))
    return res


def _prf1(f):
    """A .nxc's PRF1 fields, decoded from the file."""
    from nexclash import nxc
    body = b''.join(b for t, b in nxc.blocks(f)[1] if t == b'PRF1').decode('ascii', 'replace')
    return dict(l.split('=', 1) for l in body.splitlines() if '=' in l)


def proof_check(src, work, nexclash_py, python, stage):
    """selftest --tools with the reference: PRF1 decoded from real .nxc files of Nightshade's byte-identical rebuild,
    packaged after a run whose structured status (NAME_checks.json) says: (a) INCOMPLETE, no Verify line, the record
    matching: the record's proof as historical + this run's INCOMPLETE; (b) the same, no record matching: 'not
    verified' + INCOMPLETE; (c) complete, no Verify line: the record's proof exactly as before, nothing added;
    (d) INCOMPLETE with a Verify line: packaged (nxc.py has no checks key) with the INCOMPLETE kept.
    -> [(name, ok, info)] or [('SKIP', why)]."""
    from unittest import mock
    from types import SimpleNamespace
    from nexclash import nxc, recstore, runchecks
    rec = recstore.load('nightshade')
    d, why = stage(rec, src, os.path.join(work, 'proof'))
    if d is None:
        return [('SKIP', 'nxc PRF1 status regressions: %s' % why)]
    z80 = os.path.join(d, rec['inputs']['snapshot']['name'])
    name = os.path.splitext(os.path.basename(z80))[0]
    built = os.path.join(d, 'built')
    _auto(python, nexclash_py, z80, built, rec, None, d, ['--no-nxc'])
    hist = '%s (NexClash record nightshade, verified %s; this build is byte-identical to it)' % (
        _ascii(rec['status']['software']), rec['verified']['date'])
    rebuild = ['Game      : %s' % name, 'Result    : PASSED (no differential verification line)']
    run = ['Game      : %s' % name, 'Verify    : synthetic.rzx  100 frames -> IDENTICAL', 'Result    : PASSED']
    inc, done = _status('incomplete'), _status('not run', False)
    cases = (('a', rebuild, inc, True, lambda p: p.get('replay') == 'historical: ' + hist and
              p.get('replay_when') == rec['verified']['date'] and 'INCOMPLETE' in p.get(QUALIFY, '')),
             ('b', rebuild, inc, False, lambda p: p.get('replay') == 'not verified' and 'INCOMPLETE' in p.get(QUALIFY, '')),
             ('c', rebuild, done, True, lambda p: p == {'replay': hist, 'replay_when': rec['verified']['date']}),
             ('d', run, inc, True, lambda p: p.get('replay', '').startswith('Verify : synthetic.rzx') and
              'INCOMPLETE' in p.get(QUALIFY, '')))
    what = {'a': 'INCOMPLETE, no Verify line, record matching: historical record proof + INCOMPLETE',
            'b': 'INCOMPLETE, no Verify line, no record: not verified + INCOMPLETE',
            'c': 'complete rebuild, no Verify line: the record\'s proof unchanged',
            'd': 'INCOMPLETE with a Verify line: packaged, INCOMPLETE kept'}
    res = []
    keep = {k: os.environ.get(k) for k in ('NEXCLASH_CONFIG', 'NEXCLASH_PATCH_BY')}
    os.environ.update(NEXCLASH_CONFIG=os.path.join(work, 'config.json'), NEXCLASH_PATCH_BY='selftest')
    try:
        for key, rep, st, rec_on, ok in cases:
            o = os.path.join(d, 'case_' + key)
            os.makedirs(o, exist_ok=True)
            for f in os.listdir(built):
                if f.endswith('.nex'):
                    shutil.copy(os.path.join(built, f), o)          # written now: this run's outputs
            st = dict(st, complete=runchecks.complete(st['checks']))
            json.dump(st, open(runchecks.path(o, name), 'w'))
            rep = rep + ['Checks    : %s' % runchecks.line(st['checks'])]
            open(os.path.join(o, name + '_report.txt'), 'w').write('\n'.join(rep) + '\n')
            a = SimpleNamespace(z80=z80, out=o, nex=False, no_nxc=False)
            with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(
                    sys.modules[__name__], '_records', side_effect=lambda: [] if not rec_on else recstore.all_records()):
                dst = package(a)
            p = _prf1(open(dst, 'rb').read()) if dst else {}
            same = bool(dst) and hashlib.md5(nxc.apply(open(dst, 'rb').read(), game=open(z80, 'rb').read())).hexdigest() \
                == rec['outputs']['sprites']['md5']
            res.append(('nxc: PRF1 read from the .nxc, (%s) %s' % (key, what[key]), bool(dst) and same and ok(p), p or 'no .nxc'))
    finally:
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return res
