"""`nexclash.py contribute`: what a finished hand-back holds, checked around the packing in userflow.cmd_contribute.

A game with a record is a finished conversion: its .nxc is always handed back, so a call without one is refused with the way
to make it. A game with no record and no .nxc gets one line saying the zip is analysis notes only. Exit codes are unchanged.
Also here, the leak guards: no game file tracked or staged in the checkout, the zips written outside it, a content screen of
every packed text file (embedded binary), the scrub of private paths in packed notes, and the "where the zips go" text.
Kept out of nexclash.py (a table and a loop) and out of buildcore.py / userflow.py (a change there makes records due).
"""
import fnmatch
import os
import re
import subprocess
from pathlib import Path

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Game and emulator files: none may be tracked or staged in a checkout (.bin .pok .png .gz are legitimate toolkit files).
GAME_FILE_EXT = ('.z80', '.rzx', '.sna', '.szx', '.tap', '.tzx', '.pzx', '.dsk', '.trd', '.scl', '.mgt', '.fdi', '.udi',
                 '.csw', '.sp', '.slt', '.snx', '.nex', '.rom', '.scr', '.zip', '.7z', '.rar', '.exe')
# Refused in a toolkit zip as well (userflow.GAME_DATA is shared with the release packer, so these are kept apart).
EXTRA_DENY = ('.pok', '.trd', '.scl', '.mgt', '.img', '.fdi', '.udi', '.csw', '.wav', '.sp', '.slt', '.snx', '.7z', '.rar',
              '.gz', '.tgz', '.jpg', '.jpeg', '.bmp', '.exe', '.pyc', '.mp3', '.ogg', '.d80', '.sav')
DENY_EXEMPT = ('docs/profiles/*.pok', 'docs/profiles/*.json.gz')       # the toolkit's own profile data
ALLOW_ENV = 'NEXCLASH_ALLOW_CONTENT'


def has_record(name, root=ROOT):
    rec = os.path.join(root, 'docs', 'records')
    stem = re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')       # the name the packer looks the record up by
    return any(os.path.isfile(os.path.join(rec, n + '.json')) for n in {name, name.lower(), stem})


def has_nxc(reports):
    """True when a --report names a .nxc that exists (userflow checks it again when it packs it)."""
    from nexclash import userflow
    for r in reports or []:
        try:
            if userflow.read_report_artifacts(r, Path(r).read_bytes()):
                return True
        except (OSError, ValueError, UnicodeDecodeError):
            return True        # unreadable here: let contribute give its own message
    return False


# ----------------------------------------------------------------------------------------------- leak guards

def is_game_data(rel, base=()):
    """True for a file the toolkit zip never holds by its extension (`base`: userflow.GAME_DATA, shared with the packer)."""
    low = rel.lower()
    if low.endswith(tuple(base)):
        return True
    return low.endswith(EXTRA_DENY) and not any(fnmatch.fnmatch(rel, g) for g in DENY_EXEMPT)


def tracked_game_files(root=ROOT):
    """Game or emulator files that git tracks or has staged in this checkout -> sorted list ([] without git)."""
    if not os.path.exists(os.path.join(root, '.git')):
        return []
    r = subprocess.run(['git', '-C', root, 'ls-files', '-z'], capture_output=True)
    if r.returncode:
        return []
    names = [x.decode('utf-8', 'replace') for x in r.stdout.split(b'\0') if x]
    return sorted(n for n in names if n.lower().endswith(GAME_FILE_EXT))


def tracked_refusal(found):
    return ('No archive written: this checkout tracks or has staged game or emulator file(s): %s. Game files must never be '
            'committed or pushed (this repository is public). Undo it with `git rm --cached -- <file>` for each (the file '
            'stays on disk), keep the files outside the checkout, and add only your own toolkit files by name '
            '(`git add <file>`), never `git add -A` or `git add .`.' % ', '.join(found[:8]) + (' ...' if len(found) > 8 else ''))


def inside(path, root=ROOT):
    a, b = os.path.normcase(os.path.realpath(path)), os.path.normcase(os.path.realpath(root))
    return a == b or a.startswith(b.rstrip('\\/') + os.sep)


def default_dir(root=ROOT, cwd=None):
    """Where the zips go when -o is not given: the current folder, unless that is inside the checkout; then a folder
    beside the checkout (in the home folder when the checkout sits at the top of a drive)."""
    cwd = cwd or os.getcwd()
    if not inside(cwd, root):
        return cwd
    parent = os.path.dirname(os.path.abspath(root))
    base = parent if os.path.dirname(parent) != parent else os.path.expanduser('~')
    return os.path.join(base, 'nexclash_handback')


def choose_output(output, name, root=ROOT, cwd=None):
    """-> (zip path, None) or (None, refusal). An explicit -o inside the checkout is refused."""
    if output:
        p = os.path.abspath(output)
        if inside(p, root):
            return None, ('No archive written: %s is inside the checkout. The zips hold your snapshot or its notes and must '
                          'not sit where `git add` can reach them. Give -o a path outside %s, or leave -o out.' % (p, root))
        return p, None
    d = default_dir(root, cwd)
    try:
        os.makedirs(d, exist_ok=True)
    except OSError as e:
        return None, 'No archive written: cannot make the folder %s (%s). Give -o a path outside the checkout.' % (d, e)
    return os.path.join(d, 'nexclash_contribution_%s.zip' % name), None


_HEXRUN = re.compile(r'[0-9A-Fa-f]{64,}')
_B64 = re.compile(r'[A-Za-z0-9+/]{64,}={0,2}')
_SPACED = re.compile(r'(?:\b[0-9A-Fa-f]{2}\b[ \t:,;-]+){511,}\b[0-9A-Fa-f]{2}\b')
_PREFIXED = re.compile(r'(?:(?:0x|\$|&H)[0-9A-Fa-f]{2}\s*,\s*){511,}')
_DECIMAL = re.compile(r'(?:\b\d{1,3}\s*,\s*){1023,}')
_DB = re.compile(r'^\s*(?:[\w.]+:?\s+)?\.?(?:db|defb|byte|dc\.b|dw|defw|word)\b(.*)$', re.I)
HEX_LIMIT, B64_LIMIT, PROFILE_LIMIT, ASM_ITEMS, TEXT_KB = 2048, 2048, 65536, 5000, 128
CODE_EXT = ('.asm', '.inc', '.s', '.a80', '.c', '.h')


def content_problem(rel, data):
    """A cheap, generic test of one file about to be packed -> why it looks like embedded binary, or None.
    Long runs of hex, base64, decimal bytes or DB data, NUL bytes, text far out of scale. The legitimate toolkit files
    measured below the limits (docs/profiles/*.json hold the one big tier)."""
    if b'\0' in data:
        return 'content screen: binary content (NUL byte at offset %d)' % data.index(b'\0')
    text = data.decode('utf-8', 'replace')
    if len(data) and text.count('�') > max(8, len(text) // 100):
        return 'content screen: binary content (not text)'
    profile = rel.startswith('docs/profiles/') and rel.endswith('.json')
    lim = PROFILE_LIMIT if profile else HEX_LIMIT
    for rx, n, label, unit in ((_HEXRUN, lim, 'hex digits', 1), (_B64, PROFILE_LIMIT if profile else B64_LIMIT, 'base64 characters', 1)):
        for m in rx.finditer(text):
            if len(m.group(0)) >= n:
                return 'content screen: a run of %d %s at offset %d (embedded binary?)' % (len(m.group(0)), label, m.start())
    if not profile:
        for rx, label in ((_SPACED, 'hex bytes'), (_PREFIXED, 'prefixed hex bytes'), (_DECIMAL, 'decimal bytes')):
            m = rx.search(text)
            if m:
                return 'content screen: a run of %s from offset %d, %d characters (embedded binary?)' % (label, m.start(), len(m.group(0)))
    if rel.lower().endswith(CODE_EXT):
        run = 0
        for line in text.splitlines():
            code = line.split(';')[0].strip()
            if not code:
                continue
            m = _DB.match(code)
            run = run + len([x for x in m.group(1).split(',') if x.strip()]) if m else 0
            if run >= ASM_ITEMS:
                return 'content screen: a data table of %d or more bytes (embedded binary?)' % ASM_ITEMS
    if rel.lower().endswith(('.txt', '.md', '.csv')) and len(data) > TEXT_KB * 1024:
        return 'content screen: a text file of %d KB (limit %d KB for its type)' % (len(data) // 1024, TEXT_KB)
    return None


def allowed_content(a):
    """Files the user explicitly allowed past the content screen: a.allow_content or NEXCLASH_ALLOW_CONTENT (comma list)."""
    got = list(getattr(a, 'allow_content', None) or [])
    got += [x.strip() for x in os.environ.get(ALLOW_ENV, '').split(',') if x.strip()]
    return {x.replace('\\', '/') for x in got}


ALLOW_HINT = ('A file the screen refused that really is toolkit text (not game bytes): name it in %s (comma list of the '
              'repository-relative paths) and run again, or --exclude it.' % ALLOW_ENV)


# ---------------------------------------------------------------------------------------------------- the scrub
_SECRET = re.compile(r'\b(?:gh[pousr]_|github_pat_|sk-|xox[abp]-|AKIA)[A-Za-z0-9_\-]{12,}')
_EMAIL = re.compile(r'[\w.+-]+@[\w-]+(?:\.[\w-]+)+')
_DIR = r'(?:[\\/]+[^\\/\r\n:<>"|?*]+(?=[\\/]))*'
_HOME = re.compile(r'(?<![\w.\-])(?:[A-Za-z]:|/mnt/[A-Za-z])?[\\/]+(?:Users|home)[\\/]+[^\\/\r\n:<>"|?*]+' + _DIR, re.I)
_DRIVE = re.compile(r'(?<![\w.\-])[A-Za-z]:[\\/]+(?:[^\\/\r\n:<>"|?*]+[\\/]+)+')
SCRUBBED = ('games/*.md', 'docs/kb/*', 'reports/*')       # the notes and reports as packed; code is never rewritten


def private_roots(root=ROOT, extra=()):
    """The folders whose names must not reach a zip: (path, label), longest first."""
    out = [(root, '<checkout>'), (os.path.expanduser('~'), '<home>'), (os.getcwd(), '<folder>')]
    out += [(os.path.dirname(os.path.abspath(root)), '<folder>')] + [(e, '<folder>') for e in extra]
    seen, res = set(), []
    for p, label in out:
        p = os.path.abspath(p) if p else ''
        if len(p) > 3 and p not in seen:                 # never a drive root
            seen.add(p)
            res.append((p, label))
    return sorted(res, key=lambda x: -len(x[0]))


def scrub_text(text, roots=()):
    """-> (text, number of changes): known private folders (both slash styles), user home folders (names with spaces
    included), other absolute folders, e-mail addresses and token-like strings."""
    n = 0
    for path, label in roots:
        for v in {path, path.replace('\\', '/'), path.replace('/', '\\'), path.replace('\\', '\\\\')}:
            text, k = re.subn(re.escape(v), label, text, flags=re.I if os.name == 'nt' else 0)
            n += k
    for rx, to in ((_SECRET, '<secret>'), (_EMAIL, '<email>'), (_HOME, '<path>'), (_DRIVE, '<path>/')):
        text, k = rx.subn(to, text)
        n += k
    return text, n


def scrub_value(v, roots=()):
    """scrub_text through lists and dicts -> (value, changes)."""
    if isinstance(v, str):
        return scrub_text(v, roots)
    if isinstance(v, list):
        res = [scrub_value(x, roots) for x in v]
        return [x for x, _ in res], sum(k for _, k in res)
    if isinstance(v, dict):
        res = {k: scrub_value(x, roots) for k, x in v.items()}
        return {k: x for k, (x, _) in res.items()}, sum(k for _, k in res.values())
    return v, 0


def packed_copy(rel, data, roots=()):
    """-> (bytes to pack, changes). Notes and reports are scrubbed in the copy; every other file is packed as it is."""
    if not any(fnmatch.fnmatch(rel, g) for g in SCRUBBED):
        return data, 0
    try:
        text = data.decode('utf-8')
    except UnicodeDecodeError:
        return data, 0
    new, n = scrub_text(text, roots)
    return (new.encode('utf-8') if n else data), n


# ------------------------------------------------------------------------------------------ where the zips go

def where_it_goes(zname, refname=None):
    lines = ['Where the files may go (you send them; an AI assistant prepares them and never uploads):',
             '  Zip 1 %s: toolkit files, notes, report and the .nxc patch. It holds no game data (screened). '
             'It may go to the upload link above or to a public pull request.' % os.path.basename(zname)]
    if refname:
        lines += ['  Zip 2 %s: YOUR GAME FILES (snapshot, recordings). NEVER send it to a public pull request or issue. '
                  'Send it through the upload link above (upload only: nobody but the maintainers sees what arrives).'
                  % os.path.basename(refname),
                  '  CONSENT: an AI assistant asks the user "may these game files be uploaded to the maintainers?" and waits '
                  'for a yes. With that yes the maintainers keep them with their reference files.']
    else:
        lines += ['  Game files (your snapshot, recordings) are not in it. If the maintainer wants them, `--reference` makes '
                  'a second zip; that one goes only through the upload link (see CONTRIBUTING.md).']
    return lines


def refusal(name):
    return ('No archive written: %s has a record, and a finished hand-back always holds its .nxc patch, but none came with '
            'this call. Make it with `python nexclash.py patch %s` (it needs a C compiler or the zx0 tool: `python tools/depcheck.py '
            '--for build`), then pass `--report <folder>/%s_report.txt`. `NXC : not made` in that report means zx0 was missing.'
            % (name, name, name))


NOTE = ("Note: this zip is analysis notes only, not a finished conversion. A finished hand-back also holds the game's "
        "record under docs/records and the .nxc patch (see CONTRIBUTING.md).")


def missing_reports(reports):
    return [r for r in reports or [] if not os.path.isfile(r)]


def missing_report_message(gone, name):
    return ('No archive written: the build report %s does not exist. Run `python nexclash.py patch %s.z80` first (it '
            'writes <folder>/%s_report.txt and the .nxc), then pass that report path to --report.'
            % (', '.join(gone), name, name))


def run(a, run_command, root=ROOT):
    gone = missing_reports(a.report)
    if gone:
        print(missing_report_message(gone, a.name))
        return 1
    tracked = tracked_game_files(root)
    if tracked:
        print(tracked_refusal(tracked))
        return 1
    out, why = choose_output(getattr(a, 'output', None), a.name, root)
    if why:
        print(why)
        return 1
    a.output = out
    full = not getattr(a, 'knowledge_only', False)
    rec, nxc = full and has_record(a.name, root), full and has_nxc(a.report)
    if rec and not nxc:
        print(refusal(a.name))
        return 1
    note = full and not rec and not nxc
    a.analysis_note = NOTE if note else None          # contribute prints it before its upload line, then sets note_printed
    try:
        rc = run_command(a)
    except SystemExit as e:               # contribute ends in sys.exit(code)
        if note and e.code in (0, None) and not getattr(a, 'note_printed', False):
            print(NOTE)
        raise
    if note and not rc and not getattr(a, 'note_printed', False):
        print(NOTE)
    return rc


def leak_selfcheck():
    """The leak guards on made-up bytes in temp folders (a planted failure for each) -> failures."""
    import contextlib
    import io
    import tempfile
    from types import SimpleNamespace as NS
    bad = []
    hexrun = '4F' * 40000
    cases = (('nexclash/zed.py', 'GAME_RAM = bytes.fromhex("%s")\n' % hexrun, 'hex'),
             ('tools/probes/zed_dump.txt', 'memory dump 4000-FFFF\n' + hexrun + '\n', 'hex'),
             ('games/zed.md', 'screen: ' + ' '.join('%02X' % (i % 256) for i in range(700)), 'spaced'),
             ('nexclash/zed.py', 'T = [' + ', '.join('0x%02x' % (i % 256) for i in range(700)) + ']', 'prefixed'),
             ('docs/kb/games/zed.json', '[' + ', '.join(str(i % 256) for i in range(1500)) + ']', 'decimal'),
             ('nexclash/zed.py', 'B = "%s"' % ('QUJD' * 700), 'base64'),
             ('asm/zed.asm', 'tab:\n' + '  db ' + ','.join(['1'] * 100) + '\n' + ('  db ' + ','.join(['2'] * 100) + '\n') * 60, 'db table'),
             ('nexclash/zed.py', 'x = 1\0\1\2', 'nul'),
             ('games/zed.md', 'word ' * 40000, 'size'),
             ('docs/profiles/zed.json', '{"ram": "%s"}' % ('0A' * 60000), 'profile hex'))
    for rel, text, label in cases:
        why = content_problem(rel, text.encode('utf-8'))
        if not why or not why.startswith('content screen'):
            bad.append('content screen passed planted %s in %s' % (label, rel))
    fine = (('nexclash/zed.py', 'MD5 = "%s"\nT = [%s]\n' % ('ab' * 16, ', '.join(['7'] * 300))),
            ('asm/zed.asm', 'tab:\n' + ('  db ' + ','.join(['3'] * 64) + '\n') * 64),
            ('docs/profiles/zed.json', '{"hook": "%s"}' % ('0A' * 8000)),
            ('games/zed.md', '# Zed\n\n## Lessons\n- [none: x] failed: -\n' * 50))
    for rel, text in fine:
        why = content_problem(rel, text.encode('utf-8'))
        if why:
            bad.append('content screen refused a legitimate %s: %s' % (rel, why))
    base = ('.z80',)
    for rel, want in (('zed.pok', True), ('zed.TRD', True), ('a/b.exe', True), ('x.pyc', True), ('a.7z', True), ('docs/profiles/t.pok', False),
                      ('docs/profiles/t.json.gz', False), ('nexclash/zed.py', False), ('zed.z80', True)):
        if is_game_data(rel, base) != want:
            bad.append('is_game_data(%s) should be %s' % (rel, want))
    with tempfile.TemporaryDirectory() as t:
        root = os.path.join(t, 'checkout')
        os.makedirs(os.path.join(root, 'sub'))
        out = os.path.join(t, 'elsewhere')
        os.makedirs(out)
        if choose_output(os.path.join(root, 'z.zip'), 'zed', root)[0] or choose_output(os.path.join(root, 'sub', 'z.zip'), 'zed', root)[0]:
            bad.append('-o inside the checkout was accepted')
        if choose_output(os.path.join(out, 'z.zip'), 'zed', root)[1]:
            bad.append('-o outside the checkout was refused')
        d = os.path.dirname(choose_output(None, 'zed', root, cwd=os.path.join(root, 'sub'))[0])
        if inside(d, root) or not os.path.isdir(d) and False:
            bad.append('default zip folder is inside the checkout: ' + d)
        if default_dir(root, out) != out:
            bad.append('default zip folder moved although the current folder is outside the checkout')
        if shutil_which_git():
            subprocess.run(['git', 'init', '-q', root], capture_output=True)
            open(os.path.join(root, 'zed.z80'), 'wb').write(b'\0' * 10)
            open(os.path.join(root, 'ok.py'), 'w').write('x = 1\n')
            subprocess.run(['git', '-C', root, 'add', '-f', 'zed.z80', 'ok.py'], capture_output=True)
            if tracked_game_files(root) != ['zed.z80']:
                bad.append('a staged game file was not found: %r' % (tracked_game_files(root),))
            subprocess.run(['git', '-C', root, 'rm', '-q', '--cached', 'zed.z80'], capture_output=True)
            if tracked_game_files(root):
                bad.append('an unstaged game file is still reported')
            open(os.path.join(root, 'zed.rzx'), 'wb').write(b'RZX!')
            subprocess.run(['git', '-C', root, 'add', '-f', 'zed.rzx'], capture_output=True)
            ran = []
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = run(NS(name='zed', report=None, knowledge_only=False, output=os.path.join(out, 'z.zip')),
                         lambda a: ran.append(1) or 0, root=root)
            if rc != 1 or ran or 'git rm --cached' not in buf.getvalue():
                bad.append('contribute went on with a tracked game file')
        buf = io.StringIO()
        ran = []
        with contextlib.redirect_stdout(buf):
            rc = run(NS(name='zed', report=[os.path.join(t, 'nope_report.txt')], knowledge_only=False, output=os.path.join(out, 'z.zip')),
                     lambda a: ran.append(1) or 0, root=os.path.join(t, 'none'))
        if rc != 1 or ran or 'patch zed.z80' not in buf.getvalue() or 'WinError' in buf.getvalue():
            bad.append('a missing --report is not answered with "run patch first" and exit 1')
    from nexclash import knowledge_page as KP
    tpl = open(KP.TEMPLATE, encoding='utf-8').read() if os.path.isfile(KP.TEMPLATE) else None
    if tpl is not None:
        why = KP.missing('zed', ['games/zed.md'], lambda r: tpl)
        if not why or 'template prompt' not in why:
            bad.append('an unfilled notes template passed the knowledge gate')
        done = '# Zed\n\n## Lessons\n- [none: nothing new] failed: -\n- [process] worked: filled in\n'
        if KP.missing('zed', ['games/zed.md'], lambda r: done):
            bad.append('finished notes were refused: %s' % KP.missing('zed', ['games/zed.md'], lambda r: done))
        resume = done.replace('# Zed\n', '# Zed\nStage: B3 in progress: see RESUME.md in the runner folder\n')
        if 'RESUME.md' not in (KP.missing('zed', ['games/zed.md'], lambda r: resume) or ''):
            bad.append('notes whose Stage line points at RESUME.md passed the knowledge gate')
    for nm, rec_name in (('My Game', 'my_game'), ('MyGame', 'MyGame')):
        with tempfile.TemporaryDirectory() as t2:
            os.makedirs(os.path.join(t2, 'docs', 'records'))
            open(os.path.join(t2, 'docs', 'records', rec_name + '.json'), 'w').write('{}')
            if not has_record(nm, t2):
                bad.append('has_record misses the record %s for the name %r' % (rec_name, nm))
    DR = 'C' + ':'                                       # a made-up drive letter
    home = DR + '\\Users\\John Smith\\Spectrum Games\\Zed (1985)(Ocean).z80'
    roots = [('/work/my game/checkout', '<checkout>')]
    probes = (('see %s now' % home, 'John'), ('see ' + DR + '/Users/John Smith/x/zed.z80 now', 'John'),
              ('see /home/jsmith/work/zed.z80', 'jsmith'), ('at /work/my game/checkout/games/zed.md', 'my game'),
              ('at ' + DR + '\\\\Users\\\\John Smith\\\\x', 'John'), ('mail jo.smith@example.org', 'example.org'),
              ('token ghp_' + 'a1B2' * 9, 'ghp_'), ('in ' + DR + '\\My Spectrum Files\\Games\\zed.sna ok', 'Spectrum Files'))
    for text, gone in probes:
        out_text, n = scrub_text(text, roots)
        if gone in out_text or not n:
            bad.append('scrub kept %r in %r' % (gone, out_text))
    keep_text, n = scrub_text('docs/profiles/zed.json and nexclash/zed.py', roots)
    if n or keep_text != 'docs/profiles/zed.json and nexclash/zed.py':
        bad.append('scrub changed a repository-relative path')
    data, n = packed_copy('games/zed.md', ('# Zed\n' + home + '\n').encode(), roots)
    if not n or b'John' in data:
        bad.append('notes are not scrubbed in the packed copy')
    data, n = packed_copy('nexclash/zed.py', ('# ' + home + '\n').encode(), roots)
    if n or b'John' not in data:
        bad.append('code files must be packed as written')
    val, n = scrub_value({'a': [home, 3], 'b': {'c': 'x'}}, roots)
    if 'John' in repr(val) or not n or val['a'][1] != 3:
        bad.append('scrub_value: %r' % (val,))
    say = ' '.join(where_it_goes('/x/nexclash_contribution_zed.zip', '/x/nexclash_contribution_zed_reference.zip'))
    for must in ('NEVER', 'CONSENT', 'upload link', 'you send them'):
        if must.lower() not in say.lower():
            bad.append('destinations text lacks %r' % must)
    if 'GAME FILES' in ' '.join(where_it_goes('/x/a.zip')) or 'dropbox' in say.lower():
        bad.append('destinations text: zip 1 only must not describe zip 2 / must not name a private address')
    return bad


def shutil_which_git():
    import shutil
    return bool(shutil.which('git'))


def selfcheck():
    """Temp folders and made-up bytes, no game files. -> failures."""
    import contextlib
    import io
    import tempfile
    from types import SimpleNamespace as NS
    bad = []
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        open(os.path.join(t, 'docs', 'records', 'zed.json'), 'w').write('{}')
        rep = os.path.join(t, 'zed_report.txt')                       # a report that names an existing .nxc
        open(rep, 'w').write('NXC       : zed.nxc  4 bytes\n')
        open(os.path.join(t, 'zed.nxc'), 'wb').write(b'NXC!')
        none = os.path.join(t, 'none_report.txt')                     # a report of a build that made none
        open(none, 'w').write('NXC       : not made (no zx0)\n')
        calls = []

        def make(rc, exit_=False):
            def f(a):
                calls.append(a.name)
                if exit_:
                    raise SystemExit(rc)
                return rc
            return f

        def go(name, report, cmd, ko=False):
            buf = io.StringIO()
            calls.clear()
            code = None
            with contextlib.redirect_stdout(buf):
                try:
                    code = run(NS(name=name, report=report, knowledge_only=ko), cmd, root=t)
                except SystemExit as e:
                    code = ('exit', e.code)
            return code, buf.getvalue(), bool(calls)
        for report in (None, [none]):                                 # record, no .nxc: refused, contribute never ran
            code, out, ran = go('zed', report, make(0))
            if code != 1 or ran or 'No archive written' not in out or 'C compiler' not in out:
                bad.append('handback: record without .nxc not refused (%r)' % (report,))
        code, out, ran = go('zed', [rep], make(0))                     # record + .nxc: passes through, silent
        if code != 0 or not ran or out:
            bad.append('handback: record with .nxc not passed through')
        code, out, ran = go('free', None, make(0))                     # no record, no .nxc: the note, rc unchanged
        if code != 0 or not ran or NOTE not in out:
            bad.append('handback: analysis-only note missing')
        def early(a):                                                  # contribute printed the note itself, before its upload line
            print(a.analysis_note)
            a.note_printed = True
            return 0
        code, out, ran = go('free', None, early)
        if code != 0 or out.count(NOTE) != 1:
            bad.append('handback: note printed twice or not handed to contribute')
        code, out, ran = go('free', None, make(1))
        if code != 1 or NOTE in out:
            bad.append('handback: note printed for a failed run or rc changed')
        code, out, ran = go('free', None, make(0, True))               # contribute ends in sys.exit
        if code != ('exit', 0) or NOTE not in out:
            bad.append('handback: note missing after sys.exit(0)')
        code, out, ran = go('zed', None, make(0), ko=True)             # knowledge-only: untouched
        if code != 0 or not ran or out:
            bad.append('handback: knowledge-only changed')
    return bad + leak_selfcheck()


if __name__ == '__main__':
    import sys
    if sys.argv[1:] == ['--selfcheck']:
        problems = selfcheck()
        print('handback selfcheck: %s' % ('PASS' if not problems else 'FAIL'))
        for p_ in problems:
            print('  ' + p_)
        sys.exit(1 if problems else 0)
