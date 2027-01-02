#!/usr/bin/env python3
"""Validate a contribution and its original hashes before importing on a new branch.

    python tools/merge_contribution.py nexclash_contribution_GAME.zip [--allow-shared PATH ...] [--land-tool-lesson PATH ...]
                                       [--branch NAME]

Writes the files on a new branch (default contrib-<game>) and leaves them uncommitted; then prints the next steps
(generated views, reference pack, verify, commit, PR: docs/MAINTAIN.md "A contribution arrived").

Requires a clean checkout. Legacy archives can add files, but cannot replace existing files.
Reports and .nxc patches stay outside git in contrib_reports/.

Nothing from the zip is run, and nothing is written until every check has passed: all checks use this checkout's own
reviewed code (compiled files lying in the checkout are never loaded). A game's own files (runner.OWN_FILES), its
appended registry lines, the generated views and shared lessons (docs/kb/lessons) are taken. Anything else (tools/, .github/, .claude/,
requirements, shared engine code) is printed under "Needs a maintainer decision" and refused, unless you name that exact
path with --allow-shared after reading the contributed file. Never allowed by any flag: compiled or executable files,
anything not text, git-ignored paths, .git* names, case clashes, hostile names, a game's notes whose look is owed (a bulk run's
B2 with no `- Look:` line of the owner yet: docs/MARKS.md), a new [card]/[tool]/[kb]/[doc] lesson whose target the zip
leaves unchanged (docs/LEARNING.md 3), except a [tool] lesson whose tool the maintainer names with --land-tool-lesson PATH:
the maintainer changes that tool on the branch before the commit (the branch's learncheck fails until then). Review the branch diff before running
any python from it; a new engine is arbitrary code by design: first run it in a sandbox (docs/MAINTAIN.md says what counts).
"""
import argparse
import fnmatch
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if __name__ == '__main__':          # a compiled file lying in the checkout (git-ignored, unchecked) is never loaded by this tool
    import atexit
    import shutil
    sys.pycache_prefix = tempfile.mkdtemp(prefix='merge_pyc_')
    atexit.register(shutil.rmtree, sys.pycache_prefix, True)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nexclash import handback as HB  # noqa: E402  this checkout's own code: the contributor's content screen, run again here
from nexclash.userflow import ALLOWED, GAME_DATA, MAX_FILE, MAX_NXC  # noqa: E402


MAX_MEMBERS = 2000                  # archive members
MAX_TOTAL = 64 * 1024 * 1024        # declared bytes of all members together
TEXT_EXT = ('.py', '.asm', '.json', '.md', '.txt', '.planned')      # the only file types a contribution may bring
CONFIG_EXT = ('.yml', '.yaml', '.toml', '.cfg', '.ini')             # text, but never a game's own: shared, by decision only
GIT_CONTROL = ('.git', '.gitattributes', '.gitmodules', '.gitconfig')
BARE_NAMES = ('VERSION', 'LICENSE', 'THIRD-PARTY-NOTICES', '.gitignore')
REPORT_EXT = ('.txt', '.md', '.json', '.log')
VIEWS = ('STATUS.md', 'docs/VERIFICATION.md', 'docs/profiles/verified.json', 'GAMES.md') + tuple(
    'docs/%s/%s.md' % (d, c) for d in ('status', 'checksums') for c in ('0-9',) + tuple('abcdefghijklmnopqrstuvwxyz'))       # generated: expected in a bundle
WIN_RESERVED = {'con', 'prn', 'aux', 'nul'} | {'com%d' % i for i in range(1, 10)} | {'lpt%d' % i for i in range(1, 10)}
BINARY_MAGIC = (b'MZ', b'\x7fELF', b'\xca\xfe\xba\xbe', b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa', b'PK\x03\x04', b'\x1f\x8b',
                b'7z\xbc\xaf', b'Rar!')


class Refused(ValueError):
    """Files were refused; the list was printed and nothing was written."""


def git(*args):
    return subprocess.run(['git', '-C', ROOT, *args], check=True, capture_output=True, text=True).stdout.strip()


def digest(data):
    return hashlib.md5(data).hexdigest()


def read_member(archive, info, limit):
    """A member's bytes, never more than `limit` and exactly the size its header says (a lying header cannot get past)."""
    if info.file_size > limit:
        raise ValueError('archive member too large: ' + info.filename)
    with archive.open(info) as stream:
        data = stream.read(limit + 1)
    if len(data) != info.file_size:
        raise ValueError('archive member differs from its header: ' + info.filename)
    return data


def name_problem(relative):
    """Why a path may never be written (None when fine): hostile names, git control names, compiled folders."""
    if len(relative) > 200:
        return 'path longer than 200 characters'
    for part in relative.split('/'):
        low = part.lower()
        if part != part.rstrip('. ') or any(ord(c) < 32 or c in '<>"|?*' for c in part):
            return 'name with a trailing dot or space, a control character or a Windows-forbidden character'
        if low.split('.')[0] in WIN_RESERVED:
            return 'Windows device name'
        if low == '__pycache__':
            return 'compiled-code folder'
        if low in GIT_CONTROL:
            return 'git control name'
    return None


def type_problem(relative, data):
    name = relative.rsplit('/', 1)[-1]
    if name not in BARE_NAMES and PurePosixPath(name).suffix.lower() not in TEXT_EXT + CONFIG_EXT:
        return 'not a text file type (allowed: %s)' % ' '.join(TEXT_EXT + CONFIG_EXT)
    if b'\0' in data or data.startswith(BINARY_MAGIC):
        return 'binary or executable content'
    return None


def screen_problem(relative, data):
    """The hand-back screens again, on the maintainer's side and from this checkout's code (a zip not made by `contribute` skipped
    them): a game-data file type, or text that holds embedded binary. NEXCLASH_ALLOW_CONTENT (the maintainer's own, after
    reading the file) lifts the content screen only."""
    if HB.is_game_data(relative, GAME_DATA):
        return 'game data or binary file type (never imported)'
    return None if relative in HB.allowed_content(None) else HB.content_problem(relative, data)


def destination(relative):
    parts = relative.split('/')
    if not relative or any(p in ('', '.', '..') for p in parts) or '\\' in relative or ':' in relative \
            or any(ord(c) < 32 for c in relative):
        raise ValueError('refused path: ' + relative)
    root = Path(ROOT).resolve()
    path = root.joinpath(*parts)
    if any(p.is_symlink() for p in (path, *path.parents) if p.is_relative_to(root)):
        raise ValueError('refused symlink destination: ' + relative)
    if path.exists() and not path.is_file():
        raise ValueError('destination is not a file: ' + relative)
    if any(p.exists() and not p.is_dir() for p in path.parents):
        raise ValueError('destination parent is not a directory: ' + relative)
    return path


BRANCH = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,99}')


def validate(archive, branch=None):
    """Read and validate the whole archive before creating a branch or writing files. branch: --branch NAME or None."""
    infos = archive.infolist()
    if len(infos) != len({i.filename for i in infos}) or len(infos) != len({i.filename.lower() for i in infos}):
        raise ValueError('duplicate archive members')
    if len(infos) > MAX_MEMBERS or sum(i.file_size for i in infos) > MAX_TOTAL:
        raise ValueError('archive too large (limit %d members, %d MB)' % (MAX_MEMBERS, MAX_TOTAL >> 20))
    meta = json.loads(read_member(archive, archive.getinfo('CONTRIBUTION.json'), MAX_FILE))
    expected, originals = meta['files'], meta.get('base_files')
    if not isinstance(expected, dict):
        raise ValueError('invalid file manifest')
    if originals is not None and (not isinstance(originals, dict) or set(originals) != set(expected)):
        raise ValueError('original-file manifest differs from contributed files')
    if meta.get('schema', 1) >= 2 and (originals is None or not meta.get('source')):
        raise ValueError('missing contribution baseline')
    if not ''.join(c for c in meta['game'] if c.isalnum()):
        raise ValueError('empty game name')
    if branch is None:
        branch = 'contrib-' + ''.join(c if c.isalnum() else '-' for c in meta['game'].lower())
    elif not BRANCH.fullmatch(branch) or branch.endswith(('.lock', '.')) or '..' in branch:
        raise ValueError('--branch: letters, digits, ".", "_" and "-" only (got %r)' % branch)
    files, extras, seen, reports, patches = {}, {}, set(), set(), set()
    for info in infos:
        name = info.filename
        if name in ('CONTRIBUTION.json', 'KNOWLEDGE.md', 'journal.jsonl') or info.is_dir():
            if info.file_size > MAX_FILE:
                raise ValueError('archive member too large: ' + name)
            continue        # the knowledge page and the reserved run journal: checked by merge_knowledge, not imported
        if stat.S_ISLNK(info.external_attr >> 16):
            raise ValueError('refused archive symlink: ' + name)
        if name.startswith('files/'):
            rel = name[len('files/'):]
            target = destination(rel)
            if rel.lower().endswith(GAME_DATA) or not any(fnmatch.fnmatch(rel, g) for g in ALLOWED):
                raise ValueError('refused toolkit file: ' + rel)
            if info.file_size > MAX_FILE:
                raise ValueError('toolkit file too large: ' + rel)
            data = read_member(archive, info, MAX_FILE)
            if expected.get(rel) != digest(data):
                raise ValueError('file hash mismatch: ' + rel)
            current = target.read_bytes() if target.exists() else None
            base = originals[rel] if originals is not None else None
            if base is not None and (not isinstance(base, str) or not re.fullmatch(r'[0-9a-f]{32}', base)):
                raise ValueError('invalid original hash: ' + rel)
            if current != data:
                if originals is None and current is not None:
                    raise ValueError('legacy archive cannot replace %s; regenerate with current contribute or use a PR' % rel)
                if (digest(current) if current is not None else None) != base:
                    raise ValueError('baseline conflict: %s changed since the contribution started; use a PR' % rel)
                files[target] = data
            seen.add(rel)
        elif name.startswith(('reports/', 'patches/')):
            kind, rel = name.split('/', 1)
            if PurePosixPath(rel).name != rel or '\\' in rel or name_problem(rel):
                raise ValueError('refused report/patch name: ' + name)
            target = destination('contrib_reports/' + branch + '/' + rel)
            if target in extras or target.exists():
                raise ValueError('report/patch already exists: ' + rel)
            is_patch = kind == 'patches'
            if info.file_size > (MAX_NXC if is_patch else MAX_FILE):
                raise ValueError('report/patch too large: ' + name)
            data = read_member(archive, info, MAX_NXC if is_patch else MAX_FILE)
            if is_patch:
                if not rel.lower().endswith(('.nxc', '.nxcr')) or meta.get('patches', {}).get(rel) != digest(data):
                    raise ValueError('patch hash/type mismatch: ' + rel)
                patches.add(rel)
            else:
                if rel.lower().endswith(GAME_DATA) or not rel.lower().endswith(REPORT_EXT) or b'\0' in data:
                    raise ValueError('refused report type: ' + rel)
                reports.add(rel)
            extras[target] = data
        else:
            raise ValueError('unknown archive member: ' + name)
    if seen != set(expected) or not seen:
        raise ValueError('file manifest differs from archive members, or has no toolkit files')
    for rel in patches:
        if rel.lower().endswith('.nxcr'):
            companion = rel[:-5] + '.nxc'
            if companion not in patches:
                raise ValueError('NXCR missing its NXC: ' + rel)
            recipe = json.loads(extras[destination('contrib_reports/' + branch + '/' + rel)])
            if not isinstance(recipe, dict) or not isinstance(recipe.get('catalogue', {}), dict):
                raise ValueError('Invalid contributor recipe: ' + rel)
            fingerprint = recipe.get('catalogue', {}).get('patch_sha256')
            patch = extras[destination('contrib_reports/' + branch + '/' + companion)]
            if recipe.get('format') != 'NXCR' or (fingerprint and hashlib.sha256(patch).hexdigest() != fingerprint):
                raise ValueError('NXCR does not identify its companion: ' + rel)
    if reports != set(meta.get('reports', [])) or patches != set(meta.get('patches', {})):
        raise ValueError('report/patch manifest differs from archive members')
    return meta, branch, {**files, **extras}


def publish(files):
    """Replace files atomically; restore prior bytes if any write fails. -> what rollback() needs to undo it."""
    backups = {p: p.read_bytes() if p.exists() else None for p in files}
    created_dirs = []
    try:
        for path, data in files.items():
            missing = [p for p in path.parents if not p.exists()]
            path.parent.mkdir(parents=True, exist_ok=True)
            created_dirs.extend(reversed(missing))
            fd, temporary = tempfile.mkstemp(prefix='.contribution_', dir=path.parent)
            try:
                with os.fdopen(fd, 'wb') as stream:
                    stream.write(data)
                if path.exists():
                    os.chmod(temporary, path.stat().st_mode)
                os.replace(temporary, path)
            finally:
                if os.path.exists(temporary):
                    os.remove(temporary)
    except BaseException:
        rollback((backups, created_dirs))
        raise
    return backups, created_dirs


def rollback(undo):
    backups, created_dirs = undo
    for path, data in backups.items():
        if data is None:
            path.unlink(missing_ok=True)
        elif not path.exists() or path.read_bytes() != data:
            path.write_bytes(data)
    for directory in reversed(created_dirs):
        directory.rmdir()


def ignored_paths(relatives):
    """Which of these paths git ignores (a path git ignores never shows in a branch diff)."""
    if not relatives:
        return set()
    r = subprocess.run(['git', '-C', ROOT, 'check-ignore', '-z', '--stdin'], input=b'\0'.join(p.encode() for p in relatives),
                       capture_output=True)
    if r.returncode not in (0, 1):
        raise ValueError('git check-ignore failed: ' + r.stderr.decode('utf-8', 'replace').strip())
    return {x.decode() for x in r.stdout.split(b'\0') if x}


def scope_problem(relative, data, slug, has_record, runner):
    """None when a contribution for `slug` may bring this file as it is; else why it needs a maintainer decision."""
    if relative in VIEWS or fnmatch.fnmatch(relative, 'docs/kb/lessons/*.json'):
        return None                                  # generated views and shared lesson cards: expected (reviewed as knowledge)
    if runner.learncheck.shared_page(relative):      # a technique card or stage page: its lessons are files of their own
        return runner.learncheck.shared_page(relative)
    if relative in runner.REGISTRY:                  # two registry files: only the appended entry of this game
        problems = runner.bundle_foreign(slug, {relative: data}, ROOT)
        return problems[0].split(': ', 1)[-1] if problems else None
    if runner.own_file(relative, slug):
        if relative.startswith('tools/probes/') and not relative.rsplit('/', 1)[-1].startswith(slug + '_'):
            return 'a probe not named %s_*: probes are shared code' % slug
        if not has_record and relative.startswith(('nexclash/', 'asm/', 'tools/')) and os.path.isfile(os.path.join(ROOT, *relative.split('/'))):
            return 'replaces a file already in the checkout, and %s has no record here' % slug
        return None
    if PurePosixPath(relative).suffix.lower() in CONFIG_EXT or relative.startswith(('.github/', '.claude/')):
        return 'CI / agent configuration'
    if relative.startswith('tools/') or relative in ('requirements.txt', 'selftest.py', 'nexclash.py', '.gitignore'):
        return 'shared tool, requirement or checkout setting'
    return 'shared file, not this game\'s own'


def owed_problem(relative, data, runner):
    """A game's notes that mark the look as owed (a bulk run's B2) and hold no passing `- Look:` answer of the owner: not merged."""
    if fnmatch.fnmatch(relative, 'games/*.md') and runner.look_owed(data.decode('utf-8', 'replace')):
        return 'look owed: a bulk run passed B2 on automatic picture checks; the owner\'s passing `- Look: YYYY-MM-DD, pass: <words>` line is missing'
    return None


def decide(meta, files, allow):
    """Before anything is written: -> (refused outright {path: why}, needing a decision {path: why}, allowed by flag {path: why}).
    Only this checkout's own code runs here. `allow`: the paths the maintainer named with --allow-shared."""
    import runner                                    # tools/runner.py of THIS checkout, as reviewed: the zip has not been written
    from nexclash.reference_pack import stem
    root = Path(ROOT).resolve()
    slug = stem(meta['game'])
    new = {p.relative_to(root).as_posix(): d for p, d in files.items() if p.relative_to(root).parts[0] != 'contrib_reports'}
    unknown = sorted(set(allow) - set(new))
    if unknown:
        raise ValueError('--allow-shared names a file the contribution does not change: ' + ', '.join(unknown))
    tracked = {t.lower(): t for t in git('ls-files', '-z').split('\0') if t}
    lowered = {}
    for rel in new:
        lowered.setdefault(rel.lower(), []).append(rel)
    ignored = ignored_paths(sorted(new))
    has_record = os.path.isfile(os.path.join(ROOT, 'docs', 'records', slug + '.json'))
    hard, needs, allowed = {}, {}, {}
    for rel, data in sorted(new.items()):
        why = name_problem(rel) or type_problem(rel, data) or screen_problem(rel, data)
        if not why:
            why = owed_problem(rel, data, runner)                  # no flag publishes a look nobody has had
        if not why and rel in ignored:
            why = 'git-ignored path (it would never show in the branch diff)'
        if not why and (len(lowered[rel.lower()]) > 1 or tracked.get(rel.lower(), rel) != rel):
            why = 'differs only by letter case from another path'
        if why:
            hard[rel] = why
            continue
        why = scope_problem(rel, data, slug, has_record, runner)
        if why:
            (allowed if rel in allow else needs)[rel] = why
    return hard, needs, allowed


def unreached_lessons(files, land=()):
    """docs/LEARNING.md 3: a new [card]/[tool]/[kb]/[doc] lesson in the game's notes whose shared target the zip does not
    change stays buried in one game: refused. The maintainer path: a [tool] lesson whose target tool is named in `land`
    (--land-tool-lesson; a tool file of this checkout) is owed on the branch instead (a contributor's zip may not change
    tools/). -> (problems, owed: {tool path: [lesson problem]})."""
    import learncheck
    root = Path(ROOT).resolve()
    new = {p.relative_to(root).as_posix(): d for p, d in files.items()}
    bad, owed = [], {}

    def read(rel):                                   # as the branch will hold it: the zip's file, else the checkout's
        return new[rel].decode('utf-8', 'replace') if rel in new else learncheck._text_here(rel)
    for rel, data in sorted(new.items()):
        if fnmatch.fnmatch(rel, 'games/*.md'):
            old = Path(ROOT, rel).read_text(encoding='utf-8') if Path(ROOT, rel).is_file() else ''
            for why, kind, ts in learncheck.unreached_items(rel, old, data.decode('utf-8', 'replace'), set(new), read):
                hit = [t for t in ts if t in land] if kind == 'tool' else []
                if hit:
                    owed.setdefault(hit[0], []).append(why)
                else:
                    bad.append(why)
        elif fnmatch.fnmatch(rel, 'docs/kb/lessons/*.json') and not Path(ROOT, rel).is_file():
            bad += [x for x in [learncheck.machine_problem(rel, data.decode('utf-8', 'replace'))] if x]
    unused = sorted(set(land) - set(owed))
    if unused:
        raise ValueError('--land-tool-lesson names a tool no new [tool] lesson of the zip names: ' + ', '.join(unused))
    return bad, owed


def print_decisions(hard, needs):
    if needs:
        print('Needs a maintainer decision (files that are not this game\'s own; read each contributed file, then name it with '
              '--allow-shared PATH):')
        for rel, why in needs.items():
            print('  %s: %s' % (rel, why))
    if hard:
        print('Refused, no flag allows these:')
        for rel, why in hard.items():
            print('  %s: %s' % (rel, why))


def next_steps(meta, archive_path, owed=None):
    """What the maintainer does after the files are written (docs/MAINTAIN.md "A contribution arrived" has the why)."""
    from nexclash.reference_pack import stem
    game = stem(meta['game'])
    return '\n'.join([
        'Next (docs/MAINTAIN.md "A contribution arrived"):'] + [
        '  0. owed [tool] lesson: change %s on this branch so it acts on the lesson, before the commit (learncheck in '
        'tools/doccheck.py fails until it is changed): %s' % (t, ws[0]) for t, ws in sorted((owed or {}).items())] + [
        '  1. read `git status` and `git diff` before running any python from this branch; a new engine: sandbox first',
        '  2. leave the generated views alone: tools/group_merge.py writes them when it merges the game',
        '  3. second zip (reference pack), if one came: python tools/import_reference.py PACK_reference.zip '
        '--into <reference checkout>/reference --toolkit-zip %s   (then --apply)' % archive_path.name,
        '  4. python selftest.py --game %s --verify --stamp' % game,
        '  5. python selftest.py --plan   (what --affected would run, with minutes, before you start it)',
        '  6. commit, push, open a PR; CI runs the checks (`gh pr checks N --watch`)'])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('archive')
    ap.add_argument('--allow-shared', action='append', default=[], metavar='PATH',
                    help='take this one shared file of the zip (repeat per file; read it first)')
    ap.add_argument('--land-tool-lesson', action='append', default=[], metavar='PATH',
                    help='maintainer path: a new [tool PATH] lesson of the zip that leaves PATH unchanged is taken, and PATH is '
                         'owed on the branch: you change it before the commit (repeat per tool)')
    ap.add_argument('--branch', metavar='NAME', help='name of the new branch (default contrib-<game>)')
    a = ap.parse_args(argv)
    allow = {x.replace('\\', '/') for x in a.allow_shared}
    land = {x.replace('\\', '/') for x in a.land_tool_lesson}
    missing = sorted(t for t in land if not Path(ROOT, t).is_file())
    if missing:
        raise ValueError('--land-tool-lesson names no tool file of this checkout: ' + ', '.join(missing))
    archive_path = Path(a.archive).resolve()
    status = git('status', '--porcelain=v1', '-z', '--untracked-files=all')
    dirty = [s for s in status.split('\0') if s and not (
        s.startswith('?? ') and Path(ROOT, s[3:]).resolve() == archive_path)]
    if dirty:
        raise ValueError('checkout has local changes; commit/stash them or use a clean worktree')
    with zipfile.ZipFile(archive_path) as archive:
        meta, branch, files = validate(archive, a.branch)
        hard, needs, allowed = decide(meta, files, allow)
        reach, owed = unreached_lessons(files, land)
        for why in reach:
            print('Refused: ' + why)
        if hard or needs or reach:
            print_decisions(hard, needs)
            raise Refused('%d file(s) refused; nothing was written and nothing from the zip was run' % (len(hard) + len(needs) + len(reach)))
        import merge_knowledge        # the same check and page as `merge_knowledge.py BUNDLE`; refuses a bundle with no lessons
        merge_knowledge.check_full(archive, meta, ROOT)
    previous = git('branch', '--show-current') or git('rev-parse', 'HEAD')
    git('checkout', '-b', branch)
    undo = None
    try:
        undo = publish(files)
        print('game %s, package %s, note: %s' % (meta['game'], meta.get('package_version'), meta.get('note')))
        if allowed:
            print('Shared files taken because you named them (review the diff before running ANY python on the branch):')
            for rel, why in allowed.items():
                print('  %s: %s' % (rel, why))
        print('branch %s; validated files (written, NOT committed):' % branch)
        for path in files:
            print('  ' + str(path.relative_to(Path(ROOT).resolve())))
        print(next_steps(meta, archive_path, owed))
    except BaseException:
        if undo:
            rollback(undo)
        git('checkout', previous)
        git('branch', '-D', branch)
        raise


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, zipfile.BadZipFile, subprocess.CalledProcessError) as error:
        sys.exit('contribution refused: %s' % error)
