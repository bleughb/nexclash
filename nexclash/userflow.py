"""User-facing commands of the nexclash package (GPL-3.0-or-later).

  patch GAME.z80        build a supported game (your own snapshot): GAME.nxc, the file to share
                        (it needs the player's own game; --nex keeps the plain + sprite .nex too)
  new GAME.z80          unsupported game: make a session folder to add it with an AI assistant
  contribute NAME       zip what a session added (code, profiles, docs, results, the game's .nxc -
                        never game data) for upload, so everyone gets the game in the next release

Your snapshot never has to match ours byte for byte: every engine checks the ORIGINAL bytes at
each patch site and refuses if they differ. A snapshot identical to one we verified is reported
as VERIFIED (the output .nex MD5s are compared too); any other snapshot of a supported game is
PATCHED (sites checked, not differentially tested against a recording of YOUR snapshot - run
`nexclash.py verify GAME.z80 --rzx YOUR.rzx` for that).
"""
import fnmatch
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import zipfile

from nexclash import handback as HB

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERIFIED = os.path.join(ROOT, 'docs', 'profiles', 'verified.json')
CONTRIB = os.path.join(ROOT, 'docs', 'contribute.json')
MANIFEST = os.path.join(ROOT, 'MANIFEST.json')
# what a contribution may contain (package-relative), and what it never may
ALLOWED = ('nexclash/*', 'asm/*', 'docs/*', 'games/*', 'tools/*', '.github/*', '.claude/*',
           'nexclash.py', 'selftest.py', 'STATUS.md', 'GAMES.md', 'README.md', 'CLAUDE.md', 'CONTRIBUTING.md',
           'requirements.txt', 'VERSION', 'LICENSE', 'THIRD-PARTY-NOTICES', '.gitignore')
GAME_DATA = ('.z80', '.rzx', '.nex', '.sna', '.szx', '.tap', '.tzx', '.dsk', '.scr', '.bin', '.rom', '.pzx',
             '.zip', '.png', '.gif')
CACHE_DIRS = ('.git', '__pycache__', '.venv', '.tox', '.nox', '.pytest_cache', '.mypy_cache', '.ruff_cache')
GENERATED_ROOTS = ('venv', 'env', 'node_modules', 'dist', 'build', 'htmlcov', 'contrib_reports',
                   '*_nexclash', '*_out', '*_session', '*_survey', 'out_*', '.recolour_*')
GENERATED_FILES = ('*.pyc', '*.pyo', '*.log', '.coverage')
DISCOVERY_EXCLUDES = tuple(x + '/' for x in CACHE_DIRS) + tuple('/' + x + '/' for x in GENERATED_ROOTS) + GENERATED_FILES


MAX_FILE = 512 * 1024
MAX_NXC = 4 * 1024 * 1024        # a .nxc: the patch to share (encrypted with the game; no game data in clear)


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def verified():
    return json.load(open(VERIFIED)) if os.path.exists(VERIFIED) else {}


# ------------------------------------------------------------------------------------------ patch

def artifact_state(path):
    """Distinguish this run's writes, including byte-identical rebuilds, from old outputs."""
    try:
        st = os.stat(path)
        return st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns
    except FileNotFoundError:
        return None


def output_paths(out, name, since=None):
    """(plain, sprite build) of a build in `out`: NAME.nex and NAME_sprites.nex, or the names its engine declared in
    NAME_outputs.json (docs/ENGINE_CONTRACT.md "Outputs"; Fireman ASTRA). since: a declaration written before it is
    an earlier build's, not this one's (nxcout.manifest's rule), and is ignored."""
    plain, spr = name + '.nex', name + '_sprites.nex'
    decl = os.path.join(out, name + '_outputs.json')
    if os.path.exists(decl) and (since is None or os.path.getmtime(decl) >= since):
        d = json.load(open(decl))
        plain, spr = d.get('plain') or plain, d.get('default') or spr
    return os.path.join(out, plain), os.path.join(out, spr)


def match_release(known, got):
    """The release of this snapshot whose outputs `got` ({kind: md5}) reproduces, or None. Every release counts: a
    frozen or alternate release shares the snapshot (Everyone's a Wally, Fireman OPUS / ASTRA, Rainbow)."""
    variants = known.get('variants') or [dict(known, record=known.get('doc'), args=[])]

    def same(v):                                # its sprite build, and every other build it pins (a rework may pin no
        n = v['nex']                            # plain one: Atic Atac v1.3 / v1.4)
        default = n.get('sprites', n.get('plain'))  # an original-display engine can declare plain as its default
        return default is not None and default == got.get('sprites') and \
            all(n[k] == got[k] for k in got if k != 'sprites' and k in n)
    return next((v for v in variants if same(v)), None)


def speed_line(release):
    """What a player is told of the speed of a release of verified.json (nexclash/speedtag.py)."""
    from nexclash import speedtag
    words = (release.get('speed') or {}).get('text') or speedtag.NONE
    return 'Speed not measured.' if words == speedtag.NONE else 'Speed: %s.' % words


def cmd_patch(a, cmd_auto):
    """Build for the user's own snapshot; then say how much of it is proven."""
    z80 = a.z80
    name = os.path.splitext(os.path.basename(z80))[0]
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(z80)), name + '_nexclash')
    h = md5(z80)
    known = verified().get('snapshots', {}).get(h)
    started = time.time() - 1                   # mtime granularity: a file this run writes is newer
    before = {f: artifact_state(os.path.join(out, f)) for f in (os.listdir(out) if os.path.isdir(out) else ())
              if f.endswith('.nex')}            # every output's state: the one this run selects is compared with its own
    try:
        if cmd_auto(a) is False:
            print('Sprite build FAILED its checks; previous output files are not a new build.')
            return 1
    except ValueError as e:                     # an engine's site check refused this snapshot
        print()
        print('Not patched: %s' % e)
        print('This version of the game differs where the patch goes. Start a session to add it:')
        print('    python nexclash.py new %s' % z80)
        return 1
    rep = open(os.path.join(out, name + '_report.txt')).read() if os.path.exists(
        os.path.join(out, name + '_report.txt')) else ''
    print()
    plain, spr = output_paths(out, name, started)   # an engine declares its own names (NAME_outputs.json), this run
    current, previous = artifact_state(spr), before.get(os.path.basename(spr))
    if current is not None and current == previous:
        print('No sprite build from this run: %s is an earlier output, kept unchanged. Do not use it as this run\'s result.' % spr)
        return 2
    if current is None:
        print('No sprite build: this game is not supported yet (plain .nex only: %s).' % (
            'built' if os.path.exists(plain) else 'not built'))
        print('Add it with an AI assistant session: `python nexclash.py new %s` writes its SESSION.md (the prompt to start with).' % z80)
        return 2
    if 'FAILED' in rep or 'MISMATCH' in rep:
        print('Sprite build FAILED its checks - do not use it. Start a session: python nexclash.py new %s' % z80)
        return 1
    if known and getattr(a, 'allow_60hz', False):
        print('Recognised snapshot: %s (games/%s); --allow-60hz output has not been compared to the reference.' % (known['game'], known.get('doc', '?')))
        print(speed_line({}))
    elif known:
        got = {'plain': md5(plain) if os.path.exists(plain) else None, 'sprites': md5(spr)}
        hit = match_release(known, got)
        same = hit is not None
        if same:
            known = hit
        print('Recognised snapshot: %s (games/%s). Output %s the reference build%s.' % (
            known['game'], known.get('doc', '?'), 'is identical to' if same else 'DIFFERS from',
            (' (%s)' % ' '.join(hit['args'] + ['%s=%s' % kv for kv in sorted(hit.get('env', {}).items())])
             if hit.get('args') or hit.get('env') else '') if same else ' (report this: %s)' % got))
        if same:
            print(speed_line(hit))
    else:
        print('PATCHED: your snapshot is not byte-identical to the one we verified, but every patch site')
        print('held the original bytes, so the same patch applied. To prove it for YOUR snapshot, record')
        print('an RZX in Fuse (docs/RECORDING_CHECKLIST.md) and run:')
        print('    python nexclash.py verify %s --rzx YOUR.rzx' % z80)
        print(speed_line({}))
    if known and not getattr(a, 'allow_60hz', False) and not same:
        return 1
    from nexclash import nxcout                 # GAME.nxc (nexclash/nxcout.py); the .nex files only with --nex
    nxc = nxcout.package(a)
    print('Share %s; to play it, the loader and card setup: %s. Hardware checklist: games/ (your game\'s file).' % (
        os.path.basename(nxc), nxcout.SHARE) if nxc else 'Copy %s to the Next\'s SD card. Hardware checklist: games/ '
        '(your game\'s file).' % os.path.basename(spr))
    return 0


# -------------------------------------------------------------------------------------------- new

SESSION = '''# Adding {game} to nexclash - session brief

Made by `nexclash.py new` on {date}. Your snapshot: {z80} (md5 {md5}).
nexclash could not patch it: {why}

## What you need
- This folder, and the nexclash package it came from (or `git clone` of the public repo).
- A recording: open {z80} in Fuse, Options -> RZX: autosave OFF, "Record from snapshot", then play
  3-5 minutes covering what docs/RECORDING_CHECKLIST.md lists. Save it as {game}.rzx in this folder.
- An AI assistant session that can run code and read files (any assistant; the instructions are AGENTS.md).

## The path (the same lines as AGENTS.md)
Do not walk docs/PLAYBOOK.md by hand. Keep FOLDER outside the checkout, then, attaching {z80} and {game}.rzx:
`python tools/runner.py -d FOLDER init {game} --snapshot {z80} --rzx {game}.rzx`
`python tools/runner.py -d FOLDER next` prints the stage's page and exit test; `... check` runs that exit test.
Stages: A0 survey, A1 design (the user answers the design question: "defaults" or the numbers to change), B1 hooks,
B2 verifier, B3 prove and hand in. Details: docs/stages/README.md.
Start the assistant with: "Add the game {game} to nexclash (GPL, Spectrum Next colour-clash remover): the package is
attached / at <path or repo URL>; follow its AGENTS.md. Snapshot and RZX attached. Ask me before anything that changes
what I see." A new chat per stage; each stage's RESUME.md is in FOLDER.

## When the session is done
1. `python nexclash.py patch "{z80path}"` builds {game}.nxc and {game}.nxcr (add `--nex` for the .nex files to test on
   the Next with the session's checklist; the .nxc loader: github.com/jattree/nxc).
2. `python nexclash.py contribute "{game}" --report "{report}"`
   makes nexclash_contribution_{game}.zip: code, profile, notes, results and the NXC/NXCR pair - no game data.
3. Upload that zip (sending is your own action, not the assistant's): {upload}
'''


def cmd_new(a, cmd_auto):
    z80 = a.z80
    game = os.path.splitext(os.path.basename(z80))[0]
    folder = a.out or os.path.join(os.path.dirname(os.path.abspath(z80)), game + '_session')
    os.makedirs(folder, exist_ok=True)
    a.out = os.path.join(folder, game + '_nexclash')
    why = 'unknown engine'
    try:
        cmd_auto(a)
        from nexclash import nxcout             # a game an engine already builds still gets its .nxc
        nxcout.package(a)
        rep = os.path.join(a.out, game + '_report.txt')
        if os.path.exists(rep):
            lines = [x for x in open(rep).read().split('\n') if x.startswith(('Engine', 'Sprites'))]
            parts = [x.split(':', 1)[1].split('. Add it')[0].strip() for x in lines]
            why = '; '.join(p_ for p_ in parts if p_ != 'unknown') or why          # 'unknown' engine: said by the Sprites line
    except Exception as e:                      # the plain conversion may still be there
        why = 'nexclash stopped: %s' % e
    c = json.load(open(CONTRIB)) if os.path.exists(CONTRIB) else {}
    upload = c.get('upload_url') or 'see CONTRIBUTING.md in the package'
    open(os.path.join(folder, 'SESSION.md'), 'w').write(SESSION.format(
        game=game, z80=os.path.basename(z80), z80path=os.path.abspath(z80),
        report=os.path.join(a.out, game + '_report.txt'),
        md5=md5(z80), why=why, upload=upload,
        date=time.strftime('%Y-%m-%d')))
    rc = os.path.join(ROOT, 'docs', 'RECORDING_CHECKLIST.md')
    if os.path.exists(rc):
        open(os.path.join(folder, 'RECORDING_CHECKLIST.md'), 'w').write(open(rc).read())
    print()
    print('Session folder: %s' % folder)
    print('Next: read SESSION.md there (record an RZX, then start an AI assistant session with its prompt).')
    return 0


# ------------------------------------------------------------------------------------- contribute

def generated_path(relative, directory=False):
    """Generated files are excluded from discovery; tracked/manifest changes are still checked."""
    parts = relative.split('/')
    directories = parts if directory else parts[:-1]
    return (any(p in CACHE_DIRS for p in directories)
            or bool(directories and any(fnmatch.fnmatch(parts[0], g) for g in GENERATED_ROOTS))
            or (not directory and any(fnmatch.fnmatch(parts[-1], g) for g in GENERATED_FILES)))


def resolve_git_base(base_ref=None):
    """A reviewed ancestor of HEAD, never a stale starting point that re-exports merged upstream work."""
    def git(*args):
        return subprocess.run(['git', '-C', ROOT, *args], capture_output=True, text=True)
    default = git('merge-base', 'HEAD', 'origin/main')
    if base_ref is None and default.returncode:
        sys.exit('Cannot find origin/main merge base; fetch main or provide a reviewed ancestor with --base.')
    chosen = git('rev-parse', '--verify', (base_ref or default.stdout.strip()) + '^{commit}')
    if chosen.returncode:
        sys.exit('Invalid contribution baseline: ' + (base_ref or 'origin/main'))
    base = chosen.stdout.strip()
    if git('merge-base', '--is-ancestor', base, 'HEAD').returncode:
        sys.exit('Contribution --base must be an ancestor of HEAD.')
    current = default.stdout.strip()
    if base_ref and not default.returncode and base != current and git('merge-base', '--is-ancestor', current, base).returncode:
        sys.exit('--base does not include the current merge base and would include upstream changes; omit --base after refreshing main.')
    return base


def changed_files(base_ref=None):
    """Committed/uncommitted toolkit work, with generated directories pruned before discovery/hashing."""
    if os.path.exists(MANIFEST):
        if base_ref:
            sys.exit('--base applies only to Git checkouts; release packages use their original manifest.')
        base = json.load(open(MANIFEST))['files']
        deleted = [f for f in base if not os.path.isfile(os.path.join(ROOT, f))]
        if deleted:
            sys.exit('Contribution contains deletions (including renames); submit a pull request: ' + ', '.join(deleted))
        # Always inspect original files, even if they now match an ignore pattern.
        out = {f for f, h in base.items() if md5(os.path.join(ROOT, f)) != h}
        for d, dirs, fs in os.walk(ROOT):
            relative = os.path.relpath(d, ROOT).replace(os.sep, '/')
            prefix = '' if relative == '.' else relative + '/'
            dirs[:] = [x for x in dirs if not generated_path(prefix + x, directory=True)]
            for f in fs:
                rel = prefix + f
                if rel not in base and rel != 'MANIFEST.json' and not generated_path(rel):
                    out.add(rel)  # New files need no hash until they pass the export policy.
        return sorted(out)
    if os.path.exists(os.path.join(ROOT, '.git')):
        def git(*args):
            result = subprocess.run(['git', '-C', ROOT, *args], capture_output=True, text=True)
            if result.returncode:
                sys.exit('Cannot determine contribution changes: ' + result.stderr.strip())
            return result.stdout
        base = resolve_git_base(base_ref)
        changed = git('diff', '--name-only', '-z', '--no-renames', base).split('\0')
        untracked = git('ls-files', '--others', '--exclude-standard', '-z',
                        *['--exclude=' + g for g in DISCOVERY_EXCLUDES]).split('\0')
        files = sorted(set(filter(None, changed + untracked)))
        deleted = [f for f in files if not os.path.isfile(os.path.join(ROOT, f))]
        if deleted:
            sys.exit('Contribution contains deletions (including renames); submit a pull request: ' + ', '.join(deleted))
        print('Contribution baseline: ' + base)
        return files
    sys.exit('No MANIFEST.json and not a git checkout: cannot tell what the session changed.')


def screen(files, allow=()):
    """(kept, refused-with-reason). A kept text file also passes the content screen (handback.content_problem) unless the
    user named it in `allow`."""
    keep, refused = [], []
    for f in files:
        p = os.path.join(ROOT, f)
        if HB.is_game_data(f, GAME_DATA):
            refused.append((f, 'game data or binary (never uploaded)'))
        elif not any(fnmatch.fnmatch(f, g) for g in ALLOWED):
            refused.append((f, 'outside the toolkit folders'))
        elif os.path.isfile(p) and os.path.getsize(p) > MAX_FILE:
            refused.append((f, 'larger than %d KB' % (MAX_FILE // 1024)))
        elif os.path.isfile(p):
            why = None if f in allow else HB.content_problem(f, Path(p).read_bytes())
            if why:
                refused.append((f, why))
            else:
                keep.append(f)
    return keep, refused


def contribution_base(files, base_ref=None):
    """Original hashes let the importer refuse replacements of newer maintainer files."""
    if os.path.exists(MANIFEST):
        manifest = json.load(open(MANIFEST))
        return ({'kind': 'package', 'version': manifest.get('version'), 'manifest_md5': md5(MANIFEST)},
                {f: manifest['files'].get(f) for f in files})
    def git(*args):
        return subprocess.run(['git', '-C', ROOT, *args], capture_output=True)
    base = resolve_git_base(base_ref)
    originals = {}
    for f in files:
        result = git('show', base + ':' + f)
        originals[f] = hashlib.md5(result.stdout).hexdigest() if not result.returncode else None
    return {'kind': 'git', 'commit': base}, originals


def new_lessons(files, source):
    """What a contribution teaches -> [(file, text)]: "## Lessons" bullets of its game notes that the base does not
    hold (every bullet when there is no Git base to compare), and its shared-lesson files."""
    import re
    def bullets(text):
        m = re.search(r'^## Lessons\s*$(.*?)(?=^## |\Z)', text, re.M | re.S)
        return [' '.join(x.split()) for x in re.split(r'^- ', m.group(1), flags=re.M)[1:]] if m else []
    out = []
    for f in files:
        if fnmatch.fnmatch(f, 'games/*.md'):
            old = ''
            if source.get('kind') == 'git':
                r = subprocess.run(['git', '-C', ROOT, 'show', '%s:%s' % (source['commit'], f)], capture_output=True)
                old = r.stdout.decode('utf-8', 'replace') if not r.returncode else ''
            have = set(bullets(old))
            out += [(f, x) for x in bullets(open(os.path.join(ROOT, f), encoding='utf-8').read()) if x not in have]
        elif fnmatch.fnmatch(f, 'docs/kb/lessons/*.json'):
            try:
                x = json.load(open(os.path.join(ROOT, f), encoding='utf-8'))
                out.append((f, '%s: %s' % (x.get('id'), x.get('claim'))))
            except ValueError:
                out.append((f, 'not JSON'))
    return out


def read_report_artifacts(report, report_data):
    """Snapshot only the artifacts the build reports producing. Old NXC-only reports name their patch."""
    path = Path(report)
    filenames = []
    reported_hash = None
    for line in report_data.decode().splitlines():
        if line.startswith(('NXC       : not made', 'NXC pair not published:', 'NXC       : disabled')):
            return {}
        if line.startswith('NXCR      : '):
            name = line.removeprefix('NXCR      : ')
            if not name.endswith('.nxcr'):
                raise ValueError('Invalid recipe filename in build report')
            filenames = [name[:-5] + '.nxc', name]
        elif line.startswith('NXC SHA256: '):
            reported_hash = line.removeprefix('NXC SHA256: ')
        elif not filenames:
            legacy = re.fullmatch(r'NXC       : (.+?\.nxc)(?:, .*|  \d+ bytes.*)?', line)
            if legacy:
                filenames = [legacy[1]]
    if not filenames:
        return {}
    artifacts = {}
    for name in filenames:
        if Path(name).name != name or '/' in name or chr(92) in name or ':' in name:
            raise ValueError('Invalid artifact filename in build report: ' + name)
        artifact = path.with_name(name)
        if not artifact.is_file() or artifact.stat().st_size > MAX_NXC:
            raise ValueError('Missing or oversized build artifact: ' + name)
        artifacts[artifact] = artifact.read_bytes()
    patch = path.with_name(filenames[0])
    fingerprint = hashlib.sha256(artifacts[patch]).hexdigest()
    if reported_hash is not None and reported_hash != fingerprint:
        raise ValueError('Patch does not match the build report: ' + patch.name)
    if len(filenames) == 2:
        recipe = path.with_name(filenames[1])
        doc = json.loads(artifacts[recipe])
        if not isinstance(doc, dict) or not isinstance(doc.get('catalogue', {}), dict):
            raise ValueError('Invalid contributor recipe: ' + recipe.name)
        expected = doc.get('catalogue', {}).get('patch_sha256')
        if doc.get('format') != 'NXCR' or ((expected is not None or reported_hash is not None) and expected != fingerprint):
            raise ValueError('Contributor recipe does not match ' + patch.name)
    return artifacts


def contribution_pair(report):
    return list(read_report_artifacts(report, Path(report).read_bytes()))


GENERATED_VIEWS = ('STATUS.md', 'docs/VERIFICATION.md', 'docs/profiles/verified.json', 'GAMES.md') + tuple(
    'docs/%s/%s.md' % (d, c) for d in ('status', 'checksums') for c in ('0-9',) + tuple('abcdefghijklmnopqrstuvwxyz'))      # nexclash/records.py VIEW_FILES


def drop_generated_views(files):
    """(files without the generated views, the views left out). A view the records regenerate exactly is not the contributor's
    work and would conflict after another game lands; one that differs (hand-edited, or not regenerated) stays in."""
    mine = [f for f in files if f in GENERATED_VIEWS]
    if not mine:
        return files, [], []
    try:                                    # a subprocess: the build core never imports the development-only records module
        r = subprocess.run([sys.executable, '-m', 'nexclash.records', 'views', '--check'], cwd=ROOT, capture_output=True, text=True,
                           timeout=120)
        if r.returncode not in (0, 1) or not r.stdout.startswith('out of date: '):
            raise ValueError(r.stderr)
        stale = {x.strip() for x in r.stdout[len('out of date: '):].split(',')}
    except (OSError, ValueError, subprocess.SubprocessError):      # no records to compare with: leave the files as they are
        return files, [], []
    out = [f for f in mine if f not in stale]
    return [f for f in files if f not in out], out, [f for f in mine if f in stale]


def cmd_contribute(a):
    from nexclash import knowledge_page as KP
    knowledge_only = getattr(a, 'knowledge_only', False)
    files = changed_files(getattr(a, 'base', None))
    excluded = sorted(set(getattr(a, 'exclude', None) or []))
    if set(excluded) - set(files):
        sys.exit('--exclude does not name changed files: ' + ', '.join(sorted(set(excluded) - set(files))))
    files = [f for f in files if f not in excluded]
    if knowledge_only:      # text only: game notes, research entry, cost file, lesson files; the rest stays out, game data is still refused
        print('Knowledge-only: left out %d changed file(s) outside the knowledge folders.' % sum(not KP.in_knowledge_dirs(f) for f in files))
        files = [f for f in files if KP.in_knowledge_dirs(f)]
    files, views_out, views_kept = drop_generated_views(files)
    if views_out:
        print('Left out the generated view(s) %s (the maintainer regenerates them).' % ', '.join(views_out))
    if views_kept:
        print('Kept %s: it differs from what `python -m nexclash.records views` writes (hand-edited? run it, then contribute again).'
              % ', '.join(views_kept))
    allow = HB.allowed_content(a)
    keep, refused = screen(files, allow)
    for f in sorted(allow & set(keep)):
        print('Content screen waived for %s (you allowed it).' % f)
    if knowledge_only:
        refused += [(f, 'not a text knowledge file (games/*.md, docs/kb/{games,cost,lessons}/*.json)') for f in keep if not KP.is_knowledge_path(f)]
        keep = [f for f in keep if KP.is_knowledge_path(f)]
    # Player inputs outside toolkit paths are expected; unsupported source changes require a decision.
    data = [f for f, _ in refused if HB.is_game_data(f, GAME_DATA) and not f.startswith('assets/')
            and not any(fnmatch.fnmatch(f, g) for g in ALLOWED)]
    blocked = [(f, why) for f, why in refused if f not in data]
    if data:
        print('Excluded %d game-data/binary file(s); these are never exported.' % len(data))
    for f in excluded:
        print('Explicitly excluded: ' + f)
    if blocked:
        for f, why in blocked[:10]:
            print('Cannot include: %s (%s)' % (f, why))
        if len(blocked) > 10:
            print('... %d more unsupported changes' % (len(blocked) - 10))
        print('No archive written: move unrelated files out, explicitly --exclude them, or use a PR for required unsupported files.')
        if any(why.startswith('content screen') for _, why in blocked):
            print(HB.ALLOW_HINT)
        return 1
    if not keep:
        print('Nothing to contribute: no toolkit file was added or changed.')
        return 1
    def read(rel):
        p = os.path.join(ROOT, rel)
        return open(p, encoding='utf-8', errors='replace').read() if os.path.isfile(p) else None
    problem = KP.missing(a.name, keep, read, (a.note or '') if knowledge_only else None)
    if problem:
        print('No archive written. Knowledge missing: ' + problem)
        return 1
    source, originals = contribution_base(keep, getattr(a, 'base', None))
    zname = os.path.abspath(a.output or os.path.join(HB.default_dir(), 'nexclash_contribution_%s.zip' % a.name))
    roots = HB.private_roots(ROOT, [os.path.dirname(os.path.abspath(r)) for r in a.report or []])
    packed = {}                  # what each kept file is packed as: notes are scrubbed in the copy, never on disk
    for f in keep:
        packed[f] = HB.packed_copy(f, Path(os.path.join(ROOT, f)).read_bytes(), roots)
    note, note_n = HB.scrub_text(a.note or '', roots)
    meta = {'schema': 2, 'source': source, 'base_files': originals, 'excluded': excluded, 'game': a.name, 'date': time.strftime('%Y-%m-%d'), 'note': note,
            'package_version': open(os.path.join(ROOT, 'VERSION')).read().strip()
            if os.path.exists(os.path.join(ROOT, 'VERSION')) else 'git',
            'files': {f: hashlib.md5(packed[f][0]).hexdigest() for f in keep}, 'reports': [], 'patches': {}}
    learned = new_lessons(keep, source)
    meta['lessons'] = [dict(file=f, text=x[:300]) for f, x in learned]
    # Validate and snapshot pairs before opening the output archive. A later rebuild
    # cannot mix one run's patch with another run's recipe in the contribution.
    artifacts = {}
    reports = {}
    try:
        from nexclash import reference_pack as RP
        journal, jstats = RP.journal_member(getattr(a, 'journal', None), a.name)
        for r in a.report or []:
            path = Path(r)
            if path.stat().st_size > MAX_FILE or path.name.lower().endswith(GAME_DATA):
                continue
            data = path.read_bytes()
            if path.name in reports and reports[path.name] != data:
                raise ValueError('Two reports have the same contribution filename: ' + path.name)
            reports[path.name] = data
            if path.name.endswith('_report.txt'):
                for artifact, content in read_report_artifacts(path, data).items():
                    if artifact.name in artifacts and artifacts[artifact.name] != content:
                        raise ValueError('Two builds claim the same contribution filename: ' + artifact.name)
                    artifacts[artifact.name] = content
    except (OSError, ValueError) as exc:
        print('Cannot package contribution: ' + str(exc))
        return 1
    page = KP.build(a.name, keep, lambda rel: HB.scrub_text(read(rel), roots)[0] if read(rel) is not None else None,
                    learned, note, sorted(artifacts), knowledge_only, jstats)
    page = HB.scrub_text(page, roots)[0]          # the lessons come from the files as written
    meta['knowledge_only'] = bool(knowledge_only)
    meta['knowledge_md5'] = hashlib.md5(page.encode('utf-8')).hexdigest()
    with zipfile.ZipFile(zname, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(KP.PAGE, page)
        if journal:
            z.writestr(KP.JOURNAL, journal)
        for f in keep:
            z.writestr('files/' + f, packed[f][0])
        scrubbed = {f: n for f, (_, n) in packed.items() if n}
        for filename, data in reports.items():
            data, n = HB.packed_copy('reports/' + filename, data, roots)
            if n:
                scrubbed['reports/' + filename] = n
            z.writestr('reports/' + filename, data)
            meta['reports'].append(filename)
        for filename, data in artifacts.items():
            z.writestr('patches/' + filename, data)
            meta['patches'][filename] = hashlib.md5(data).hexdigest()
        z.writestr('CONTRIBUTION.json', json.dumps(meta, indent=1))
    c = json.load(open(CONTRIB)) if os.path.exists(CONTRIB) else {}
    print('Contribution: %s (%d files%s%s)' % (zname, len(keep), ', %d reports' % len(meta['reports'])
                                               if meta['reports'] else '', ', %s' % ', '.join(meta['patches'])
                                               if meta['patches'] else ''))
    for f in keep:
        print('  ' + f)
    print('Knowledge page: %s at the top of the zip (read it before you upload)' % KP.PAGE)
    print('Lessons added or changed: %d%s' % (len(learned), '' if learned else
                                              ' (none: say what this game taught in games/<game>.md "## Lessons")'))
    for f, x in learned[:8]:
        print('  %s  %s' % (os.path.basename(f), x[:110]))
    if len(learned) > 8:
        print('  ... %d more' % (len(learned) - 8))
    for f, n in sorted(scrubbed.items()):
        print('Scrubbed %d private path / address / token item(s) in the zip copy of %s (your file is unchanged).' % (n, f))
    if note_n:
        print('Scrubbed %d item(s) in --note.' % note_n)
    if getattr(a, 'analysis_note', None):
        print(a.analysis_note)
        a.note_printed = True
    print('Upload it: %s' % (c.get('upload_url') or 'see CONTRIBUTING.md'))
    if c.get('pull_requests'):
        print('(GitHub users can open a pull request instead, with the toolkit files only: %s)' % c['pull_requests'])
    rc = RP.write_pack(a.name, zname, ROOT) if getattr(a, 'reference', False) and not knowledge_only else 0
    for line in HB.where_it_goes(zname, RP.pack_name(zname) if getattr(a, 'reference', False) and not knowledge_only and rc == 0 else None):
        print(line)
    return rc
