#!/usr/bin/env python3
"""One owner per file: a game's pull request changes only that game's files (docs/MAINTAIN.md "Merge rule").

    python tools/ownfiles.py [--base origin/main] [--head HEAD] [--branch NAME]     exit 0, or 1 with one line per file
    python tools/ownfiles.py --one-game                                             one_game=yes / no, for CI (checks.yml)
    python tools/ownfiles.py --selfcheck                                            made-up repositories, planted faults

A game's pull request may hold: its own files (tools/runner.py OWN_FILES: engine, hooks, sites, profile, notes, record, its
docs/kb files; and what its record alone names as its modules or data), its one row of docs/targets.csv, its own lines ADDED to CREDITS.md, NEW files in docs/kb/lessons/, and evidence of its own added to an existing
lesson. Never a generated view (tools/group_merge.py writes them when it merges the games), a card, a stage page, another
shared page or shared code. The one way round is the label `shared-files` on the pull request, set by a maintainer.

What is judged: a pull request that changes the record of one game (the records of its other dumps, "edition", count as its own) or
brings one new game, whatever its branch is called; and each game of a group (tools/group_merge.py: a merge commit with a `Game:`
line). A group may hold nothing but its games, main, and the generated views. The branch name only breaks a tie: `add-<game>` or
`add-<game>-<what>` (an update: add-gauntlet-painted) names the game among several or before its record is there, and `toolkit-` says
that the change is the toolkit's though it touches a game; that is judged only for this: it brings no new game.
A release zip has no git: there the files are compared with the zip's MANIFEST.json, as `nexclash.py contribute` packs them.
Not a game dependency (docs/records): changing it re-verifies nothing.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
LABEL = 'shared-files'
VIEWS = ('STATUS.md', 'docs/VERIFICATION.md', 'docs/profiles/verified.json', 'GAMES.md') + tuple(
    'docs/%s/%s.md' % (d, c) for d in ('status', 'checksums') for c in ('0-9',) + tuple('abcdefghijklmnopqrstuvwxyz'))   # nexclash/records.py VIEW_FILES (selfcheck: the same)
VIEW_INPUTS = ('VERSION', 'docs/games_table.json') + tuple(             # what the views are made from; VERSION: a release has them current
    'nexclash/%s.py' % m for m in ('records', 'recstore', 'alpha', 'speedtag', 'boardmark', 'editions', 'userflow'))
GENERATED = VIEWS + ('docs/techniques/index.json',)                                # all a group's own commit may write
OWN_TREES = ('nexclash/', 'asm/', 'docs/profiles/', 'docs/sites/', 'games/')        # where a file that only this game's record names is its own
GAME_LINE = re.compile(r'(?m)^Game: ([a-z0-9_]+)$')


class GitError(RuntimeError):
    pass


def git(root, *args, data=None, env=None, ok=(0,)):
    """git's standard output as bytes; a status outside ok raises with its message."""
    r = subprocess.run(['git', '-C', root, *args], input=data, capture_output=True, env=env)
    if r.returncode not in ok:
        raise GitError('git %s: %s' % (' '.join(args[:3]), r.stderr.decode('utf-8', 'replace').strip()[:400]))
    return r.stdout


def text(root, *args, **kw):
    return git(root, *args, **kw).decode('utf-8', 'replace').strip()


# One git process for all the files read, and one answer a question about two commits: starting git costs most of the time here.
READERS, KNOWN, SHA = {}, {}, re.compile(r'[0-9a-f]{40}(\^1)?$')


def once(fn):
    """Remember the answer when every argument after the folder is a commit's full name (it can never change)."""
    def ask(root, *a):
        if not all(SHA.match(x) for x in a):
            return fn(root, *a)
        k = (fn.__name__, root) + a
        if k not in KNOWN:
            KNOWN[k] = fn(root, *a)
        return KNOWN[k]
    return ask


def blob(root, ref, path):
    """The file's text at ref, or None."""
    p = READERS.get(root)
    if p is None or p.poll() is not None:
        p = READERS[root] = subprocess.Popen(['git', '-C', root, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    p.stdin.write(('%s:%s\n' % (ref, path)).encode('utf-8'))
    p.stdin.flush()
    head = p.stdout.readline().split()
    if len(head) != 3 or head[1] != b'blob':
        if len(head) == 3 and head[2].isdigit():
            p.stdout.read(int(head[2]) + 1)                 # a folder, not a file
        return None
    data = p.stdout.read(int(head[2]))
    p.stdout.read(1)
    return data.decode('utf-8', 'replace')


def close():
    """End the reading processes (they keep their folder open on Windows)."""
    while READERS:
        p = READERS.popitem()[1]
        p.stdin.close()
        p.wait()
        p.stdout.close()


@once
def is_ancestor(root, a, b):
    return subprocess.run(['git', '-C', root, 'merge-base', '--is-ancestor', a, b], capture_output=True).returncode == 0


@once
def merge_base(root, a, b):
    return text(root, 'merge-base', a, b)


@once
def changed(root, base, head):
    """-> {path: git's status letter} between two commits; a rename is a deletion and an addition."""
    f = git(root, 'diff', '--name-status', '--no-renames', '-z', base, head).decode('utf-8', 'replace').split('\0')
    return dict(zip(f[1::2], f[0::2]))


def record_slugs(files, status=None):
    return sorted(p[len('docs/records/'):-5] for p, s in files.items()
                  if p.startswith('docs/records/') and p.endswith('.json') and (status is None or s == status))


def games_of_group(root, base, head):
    """-> [(slug, merge commit)] of the group's merge commits between base and head, oldest first ([]: no group)."""
    out = []
    for c in text(root, 'log', '--first-parent', '--merges', '--reverse', '--format=%H', base + '..' + head).split():
        m = GAME_LINE.search(text(root, 'log', '-1', '--format=%B', c))
        if m:
            out.append((m.group(1), c))
    return out


def games_changed(root, base, head, status=None):
    """The games whose records the change touches (status 'A': brings), the record of another dump ("edition") under its game. -> [slug]"""
    out = set()
    for s in record_slugs(changed(root, base, head), status):
        raw = blob(root, head, 'docs/records/%s.json' % s) or blob(root, base, 'docs/records/%s.json' % s)
        try:
            out.add(json.loads(raw).get('edition') or s)
        except (TypeError, ValueError, AttributeError):
            out.add(s)                                      # no record one can read: its own name
    return sorted(out)


def kind(root, base, head, branch=''):
    """-> ('group' | 'game' | 'toolkit' | 'other', the game's slug or None). The records say what it is, the branch name only breaks a tie."""
    if games_of_group(root, base, head):
        return 'group', None
    files = changed(root, base, head)
    if branch.startswith(('toolkit-', 'undo-')):            # undo-: a game taken back out (tools/group_merge.py undo)
        return 'toolkit', None
    games, new = games_changed(root, base, head), games_changed(root, base, head, 'A')
    if len(games) == 1:
        return 'game', games[0]
    if branch.startswith('add-') and files:
        name = branch[4:].replace('-', '_')
        known = games or [p[6:-3] for p in files if re.match(r'games/[a-z0-9_]+\.md$', p)]      # no record yet: its notes
        return 'game', max((g for g in known if (name + '_').startswith(g + '_')), key=len, default=name)
    return ('game', new[0]) if len(new) == 1 else ('other', None)


def record_files(rec):
    """The files a record names as its game's: engine modules, data, notes."""
    return ({'nexclash/%s.py' % m for m in rec.get('own_modules', [])} | set(rec.get('data', []))
            | ({'games/' + rec['doc']} if rec.get('doc') else set()))


def other_dumps(root, slug, base, head):
    """Records of the game's other dumps ("edition": the game's record), at both ends: another game's record is not taken over. -> {path}"""
    out = set()
    for p in changed(root, base, head):
        if p.startswith('docs/records/') and p.endswith('.json'):
            try:
                recs = [json.loads(x) for x in (blob(root, r, p) for r in (base, head)) if x is not None]
            except ValueError:
                continue
            if recs and all(isinstance(x, dict) and x.get('edition') == slug for x in recs):
                out.add(p)
    return out


def named_only_here(root, slug, base, head):
    """Files of another name that this game's record names as its own and no other game's record names (a game of several engine
    files, or of an older name): the game's own too. Shared code is in no record's own list, or in several."""
    try:
        mine = record_files(json.loads(blob(root, head, 'docs/records/%s.json' % slug) or '{}'))
        for p in text(root, 'ls-tree', '--name-only', base, 'docs/records/').splitlines() if mine else ():
            other = json.loads(blob(root, base, p) or '{}') if p != 'docs/records/%s.json' % slug else {}
            if other.get('edition') != slug:                # (another dump of this game names the same files)
                mine -= record_files(other)
    except ValueError:
        return set()
    return {p for p in mine if p.startswith(OWN_TREES) and '/lib/' not in p}


OPEN = 'docs/audit_open.json'


def off_the_lists(root, slug, base, head):
    """The only change in docs/audit_open.json is places of this game (or of its other dumps) going out of it (an update that cures a
    fault must take them out)."""
    try:
        was, now = (json.loads(blob(root, ref, OPEN) or '{}') for ref in (base, head))
        rec = json.loads(blob(root, head, 'docs/records/%s.json' % slug) or '{}')
    except ValueError:
        return False
    names = {slug, rec.get('engine')} | {p.split('/')[-1] for p in named_only_here(root, slug, base, head)} | {
        p.split('/')[-1][:-5] for p in other_dumps(root, slug, base, head)}
    if set(was) != set(now) or was == now:
        return False
    for k, old in was.items():
        new = now[k]
        if new == old:
            continue
        if type(new) is not type(old) or not isinstance(old, (list, dict)):
            return False
        gone = [x for x in old if x not in new]
        if not set(gone) <= names or [x for x in old if x not in gone] != list(new) or (isinstance(old, dict) and any(old[x] != new[x] for x in new)):
            return False
    return True


def game_problems(root, slug, base, head):
    """The files between base and head that the game `slug` does not own. -> [one line each]"""
    import runner
    rows, added, texts = [], {}, {}
    for line in git(root, 'diff', '--numstat', '--no-renames', '-z', base, head).decode('utf-8', 'replace').split('\0'):
        if line:
            a, d, p = line.split('\t', 2)
            rows.append((p, int(a) if a.isdigit() else 0, int(d) if d.isdigit() else 0))
            if runner.learncheck.lesson_file(p):
                texts[p] = (blob(root, base, p) or '', blob(root, head, p))
            if p in runner.ADDED_READ:
                added[p] = [x[1:] for x in text(root, 'diff', '-U0', '--no-renames', base, head, '--', p).splitlines()
                            if x.startswith('+') and not x.startswith('+++')]
    bad = runner.foreign_files(slug, rows, added, texts)
    own = named_only_here(root, slug, base, head) | other_dumps(root, slug, base, head) if bad else ()
    if any(b.split(': ')[0] == OPEN for b in bad) and off_the_lists(root, slug, base, head):
        own = own | {OPEN}
    return [b for b in bad if b.split(': ')[0] not in own]


def same_but_stamps(was, now, path):
    """Two texts of a game's record that differ in its rebuild stamp only (`checked`: who rebuilt it last, not what it is)"""
    if was is None or now is None or not (path.startswith('docs/records/') and path.endswith('.json')):
        return False
    try:
        a, b = ({k: v for k, v in json.loads(x).items() if k != 'checked'} for x in (was, now))
    except (ValueError, AttributeError):
        return False
    return a == b


def stamp_only(root, base, head, path):
    """same_but_stamps between two commits; head None: the file as it lies in the checkout"""
    if head is None:
        try:
            with open(os.path.join(root, *path.split('/')), encoding='utf-8') as f:
                return same_but_stamps(blob(root, base, path), f.read(), path)
        except OSError:
            return False
    return same_but_stamps(blob(root, base, path), blob(root, head, path), path)


def judge(root, base, head, branch=''):
    """-> (kind, what it holds, [problem])."""
    base = merge_base(root, base, head)
    what, slug = kind(root, base, head, branch)
    if what == 'game':
        return what, slug, game_problems(root, slug, base, head)
    if what != 'group':
        new = record_slugs(changed(root, base, head), 'A') if what == 'toolkit' else []
        return what, ', '.join(games_changed(root, base, head)), [
            'docs/records/%s.json: a toolkit pull request brings no new game (its own pull request)' % s for s in new]
    bad, games = [], games_of_group(root, base, head)
    ours = {c for _, c in games}
    for slug, c in games:
        bad += ['%s: %s' % (slug, p) for p in game_problems(root, slug, c + '^1', c)]
    for c in text(root, 'log', '--first-parent', '--format=%H', base + '..' + head).split():
        parents = text(root, 'log', '-1', '--format=%P', c).split()
        if c in ours or len(parents) == 2 and is_ancestor(root, parents[1], 'origin/main'):
            continue                                        # a game, or main merged in
        bad += ['commit %s: %s: a group holds its games, their rebuild stamps and the generated views only (a toolkit change goes alone)' % (c[:8], p)
                for p in sorted(changed(root, parents[0], c)) if p not in GENERATED and not stamp_only(root, parents[0], c, p)]
    return what, ', '.join(s for s, _ in games), bad


def zip_rows(root):
    """A release zip: what differs from its MANIFEST.json, without what `nexclash.py contribute` never packs (the game files beside it, run
    folders). -> [(path, lines added, removed)] as runner.manifest_diff counts them; GitError without a manifest"""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    import runner
    from nexclash import handback, userflow
    got = runner.manifest_diff(root)
    if got is None:
        raise GitError('no git history and no MANIFEST.json in this folder: use a clone, or the release zip as it was unpacked')
    return [(p, a, d) for p, a, d in got[0] if d or not (userflow.generated_path(p) or handback.is_game_data(p, userflow.GAME_DATA))
            and any(fnmatch.fnmatch(p, g) for g in userflow.ALLOWED)]


def judge_zip(root, rows=None):
    """judge() for a release zip: the same question, one game's own files only? The maintainer's merge judges again, with git."""
    rows = zip_rows(root) if rows is None else rows
    import runner

    def rec(path):
        try:
            with open(os.path.join(root, *path.split('/')), encoding='utf-8') as f:
                return dict(json.load(f))
        except (OSError, ValueError, TypeError):
            return {}
    recs = [p for p, _, _ in rows if p.startswith('docs/records/') and p.endswith('.json')]
    games = sorted({rec(p).get('edition') or p[13:-5] for p in recs} or {p[6:-3] for p, _, _ in rows if re.match(r'games/[a-z0-9_]+\.md$', p)})
    if len(games) != 1:
        return 'other', ', '.join(games), []
    slug = games[0]
    bad = runner.foreign_files(slug, rows, {}, runner.lesson_texts(rows, None, root), views=True)       # contribute leaves the views out
    if bad:
        mine, others = record_files(rec('docs/records/%s.json' % slug)), set()
        for n in os.listdir(os.path.join(root, 'docs', 'records')):
            x = rec('docs/records/' + n)
            others |= record_files(x) if n != slug + '.json' and x.get('edition') != slug else set()
        own = {p for p in mine - others if p.startswith(OWN_TREES) and '/lib/' not in p} | {p for p in recs if rec(p).get('edition') == slug}
        bad = [b for b in bad if b.split(': ')[0] not in own]
    return 'game', slug, bad


def has_git(root):
    return os.path.exists(os.path.join(root, '.git'))


def branch_name(root):
    return os.environ.get('GITHUB_HEAD_REF') or text(root, 'branch', '--show-current')


def leaves_views(root):
    """True when this checkout is one game's branch that leaves the generated views as main has them, as it should: they are then
    not out of date, tools/group_merge.py writes them. False on main, on a group, a toolkit branch, or when the branch touched one.
    CI's run on main right after such a branch was merged, shared files let through by the label or not: true as well (the next
    toolkit or group merge writes them), so that a red main means a fault. Main knows no branch name: what the records alone do not
    show as one game's change is not let off on the branch either. A release zip with one game's work in it: true, as on its branch."""
    try:
        if not has_git(root):
            rows = zip_rows(root)
            return judge_zip(root, rows)[0] == 'game' and not {p for p, _, _ in rows} & set(VIEWS)
        head = 'HEAD'
        if os.environ.get('GITHUB_EVENT_NAME') == 'push' and os.environ.get('GITHUB_REF') == 'refs/heads/main':
            return kind(root, 'HEAD^1', head)[0] == 'game' and not set(changed(root, 'HEAD^1', head)) & set(VIEWS)
        parents = text(root, 'log', '-1', '--format=%P', 'HEAD').split()
        if os.environ.get('GITHUB_EVENT_NAME') == 'pull_request' and len(parents) == 2 and is_ancestor(root, parents[0], 'origin/main'):
            head = parents[1]                               # CI checks out main with the pull request merged in
        base, branch = merge_base(root, 'origin/main', head), branch_name(root)
        if (kind(root, base, head, branch)[0] if text(root, 'diff', '--name-only', base, head) or not branch.startswith('add-') else 'game') != 'game':
            return False                                    # (add-<game> before its first commit is the game's too)
        if record_slugs(changed(root, base, head)) and kind(root, base, head)[0] != 'game':
            return False
        return not set(changed(root, base, head)) & set(VIEWS) and not text(root, 'diff', '--name-only', 'HEAD', '--', *VIEWS)
    except (GitError, OSError):
        return False                                        # no git, no origin/main: a release package


def views_old_on_main(root):
    """True when views that are out of date cannot be this branch's doing: nothing they are made from (docs/records, VIEW_INPUTS) and no
    view differs from main's, committed or not. A game's merge leaves them (leaves_views), and the next pull request failed for it: 10 of
    22 failed first runs up to 2026-12-31. The next group merge, release or change of a record writes them. False on main itself, but not in
    CI's run on main right after such a branch was merged."""
    try:
        head = 'HEAD'
        if os.environ.get('GITHUB_EVENT_NAME') == 'push' and os.environ.get('GITHUB_REF') == 'refs/heads/main':
            base = 'HEAD^1'
        else:
            parents = text(root, 'log', '-1', '--format=%P', 'HEAD').split()
            if os.environ.get('GITHUB_EVENT_NAME') == 'pull_request' and len(parents) == 2 and is_ancestor(root, parents[0], 'origin/main'):
                head = parents[1]                           # CI checks out main with the pull request merged in
            base = merge_base(root, 'origin/main', head)
        files = set(changed(root, base, head))
        dirty = text(root, 'status', '--porcelain', '--', 'docs/records', *VIEW_INPUTS + VIEWS)
        return bool(files) and not dirty and not any(f in VIEW_INPUTS + VIEWS or f.startswith('docs/records/') for f in files)
    except (GitError, OSError):
        return False                                        # no git, no origin/main: a release package


def one_game(root, base='origin/main', branch=None):
    """True only for a pull request of one game that holds nothing but the game's own files: CI then leaves out the checks of the tools,
    which such a change cannot break; its group's pull request (tools/group_merge.py) runs them all. Any doubt: False."""
    try:
        if not has_git(root):
            what, slug, bad = judge_zip(root)
            return what == 'game' and not bad
        head, parents = text(root, 'rev-parse', 'HEAD'), text(root, 'log', '-1', '--format=%P', 'HEAD').split()
        if len(parents) == 2 and is_ancestor(root, parents[0], base):
            head = parents[1]                               # CI checks out main with the pull request merged in
        what, slug, bad = judge(root, base, head, branch or branch_name(root))
        return what == 'game' and bool(slug) and not bad
    except (GitError, OSError, ValueError):
        return False


def labels(root, branch):
    """The pull request's labels now (a label set after the run began counts when the run is repeated). [] when there is none."""
    try:
        if os.environ.get('GITHUB_EVENT_PATH') and os.environ.get('GITHUB_REPOSITORY'):
            import urllib.request
            pr = json.load(open(os.environ['GITHUB_EVENT_PATH'], encoding='utf-8'))['pull_request']
            url = '%s/repos/%s/issues/%d/labels' % (os.environ.get('GITHUB_API_URL') or 'https://api.github.com',
                                                    os.environ['GITHUB_REPOSITORY'], pr['number'])
            head = {'Accept': 'application/vnd.github+json'}
            if os.environ.get('GITHUB_TOKEN'):
                head['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=30) as r:
                    return [x['name'] for x in json.load(r)]
            except (OSError, ValueError):
                return [x['name'] for x in pr.get('labels', [])]    # as they were when the run was started
        r = subprocess.run(['gh', 'pr', 'view', branch, '--json', 'labels'], cwd=root, capture_output=True, text=True, timeout=60)
        return [x['name'] for x in json.loads(r.stdout)['labels']] if r.returncode == 0 else []
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        return []


def report(what, holds, bad, allowed, zipped=False):
    """-> (exit status, [lines])"""
    if not bad:
        also = '; it changes the record of %s, whose files nobody judged here' % holds if holds else ''
        return 0, ['ownfiles: PASS (%s)' % {'game': '%s: only its own files' % holds, 'group': 'a group: %s' % holds,
                                            'toolkit': 'a toolkit change, no new game' + also}.get(what, 'not one game\'s pull request' + also)]
    lines = ['  ' + b for b in bad]
    if allowed:
        return 0, ['ownfiles: ALLOWED by the label "%s":' % LABEL] + lines
    if zipped:
        return 1, ['ownfiles: FAIL. Against the release (MANIFEST.json) the game %s changed, and files that are not the game\'s:' % holds] + lines + [
            'Put them back as the zip had them: a lesson goes into the notes, or a new file in docs/kb/lessons/. A shared file that has to '
            'change: say which and why in the notes, the maintainer decides. Rule: docs/stages/RULES.md "Files and shared code".']
    who = {'game': 'This pull request adds or changes the game %s, but also changes files that are not the game\'s' % holds,
           'group': 'This group changes files that are not its games\''}.get(what, 'This toolkit pull request brings a game')
    return 1, ['ownfiles: FAIL. %s:' % who] + lines + [
        'Take them out: a lesson goes into the notes, or a new file in docs/kb/lessons/; a shared change into its own toolkit pull '
        'request; the generated views are written when the games are merged. Only a maintainer\'s label "%s" on the pull request '
        'lets them through (then run the failed check again). Rule: docs/MAINTAIN.md "Merge rule".' % LABEL]


def selfcheck():
    from unittest import mock
    with mock.patch.dict(os.environ):                       # GitHub names the pull request's own branch here, not the made-up ones
        for k in ('GITHUB_HEAD_REF', 'GITHUB_EVENT_NAME', 'GITHUB_REF'):
            os.environ.pop(k, None)
        return _selfcheck()


def _selfcheck():
    import tempfile
    bad = []
    from nexclash import records
    if VIEWS != records.VIEW_FILES:
        bad.append('VIEWS is not records.VIEW_FILES')
    with tempfile.TemporaryDirectory() as t:
        def put(files, msg='x'):
            for p, s in files.items():
                os.makedirs(os.path.dirname(os.path.join(t, p)) or t, exist_ok=True)
                with open(os.path.join(t, p), 'w', encoding='utf-8', newline='\n') as f:
                    f.write(s)
            git(t, 'add', '-A')
            git(t, *ME, 'commit', '-q', '--allow-empty', '-m', msg)

        def places(**k):
            return json.dumps(dict({'note': 'n', 'sd': ['o', 'p'], 'speed': {'o_hooks.asm': 2, 'p_hooks.asm': 1},
                                    'editions_behind': {'o_ed1': 'w', 'p_ed1': 'w'}}, **k)) + '\n'

        def on(branch, files):
            git(t, 'switch', '-q', '-C', branch, 'origin/main')
            put(files)
            what, holds, probs = judge(t, 'origin/main', 'HEAD', branch)
            if one_game(t, branch=branch) != (what == 'game' and not probs):
                bad.append('one_game on %s: %s %s' % (branch, what, probs))
            return what, holds, probs, leaves_views(t)
        ME = ('-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false')
        git(t, 'init', '-q', '-b', 'main')
        old = {'id': 'lesson.a', 'claim': 'c', 'evidence': [{'game': 'games/o.md', 'text': 'x'}]}
        put({'STATUS.md': 's\n', 'docs/records/o.json': '{"own_modules": ["o"]}\n', 'docs/records/o_ed1.json': '{"edition": "o"}\n', 'docs/records/p.json': '{}\n',
             'tools/x.py': 'a\n', 'docs/kb/lessons/a.json': json.dumps(old),
             'docs/techniques/p.md': '# p\n## Evidence\n- a\n', 'docs/BULK.md': 'b\n', 'CREDITS.md': '# C\n\n- o\n\n## D\n', 'docs/targets.csv': 'a\n',
             OPEN: places()})
        git(t, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
        own = {'docs/records/g.json': '{}\n', 'games/g.md': '# g\n', 'nexclash/g.py': 'x\n', 'asm/g_hooks.asm': 'x\n', 'docs/targets.csv': 'a\ng\n',
               'docs/kb/lessons/n.json': json.dumps(dict(old, id='lesson.n'))}
        mine = json.dumps(dict(old, evidence=old['evidence'] + [{'game': 'games/g.md', 'text': 'y'}]))
        upd = {'docs/records/o.json': '{"own_modules": ["o"], "a": 1}\n', 'docs/records/o_ed1.json': '{"edition": "o", "a": 1}\n', 'nexclash/o.py': 'y\n'}
        for name, branch, files, want, n, leaves in (
                ('own files', 'add-g', own, 'game', 0, True),
                ('own evidence added', 'add-g', dict(own, **{'docs/kb/lessons/a.json': mine}), 'game', 0, True),
                ('a second engine file its record names', 'add-g', dict(own, **{'docs/records/g.json': '{"own_modules": ["g", "older"]}\n', 'nexclash/older.py': 'x\n'}), 'game', 0, True),
                ('a file another record names too', 'add-g', dict(own, **{'docs/records/g.json': '{"own_modules": ["o"]}\n', 'nexclash/o.py': 'x\n'}), 'game', 1, True),
                ('its other dumps', 'add-g', dict(own, **{'docs/records/g_ed1.json': '{"edition": "g"}\n', 'docs/records/g_ed2.json': '{"edition": "g"}\n'}), 'game', 0, True),
                ('another game\'s record made a dump of this one', 'add-g', dict(own, **{'docs/records/o.json': '{"edition": "g"}\n'}), 'game', 1, True),
                ('a tool its record names', 'add-g', dict(own, **{'docs/records/g.json': '{"data": ["tools/x.py"]}\n', 'tools/x.py': 'x\n'}), 'game', 1, True),
                ('a view', 'add-g', dict(own, **{'STATUS.md': 't\n'}), 'game', 1, False),
                ('a card row', 'add-g', dict(own, **{'docs/techniques/p.md': '# p\n## Evidence\n- a\n- games/g.md: b\n'}), 'game', 1, True),
                ('its credit', 'add-g', dict(own, **{'CREDITS.md': '# C\n\n- o\n- g (h) - G: map\n\n## D\n'}), 'game', 0, True),
                ('a credit of another changed', 'add-g', dict(own, **{'CREDITS.md': '# C\n\n- g\n\n## D\n'}), 'game', 1, True),
                ('shared code', 'add-g', dict(own, **{'tools/x.py': 'b\n'}), 'game', 1, True),
                ('a shared page, another branch name', 'my-game', dict(own, **{'docs/BULK.md': 'c\n'}), 'game', 1, True),
                ('another game\'s evidence', 'add-g', dict(own, **{'docs/kb/lessons/a.json': json.dumps(dict(old, evidence=[]))}), 'game', 1, True),
                ('an old game, no tool', 'fix-o', {'docs/records/o.json': '{"a": 1}\n', 'docs/BULK.md': 'c\n'}, 'game', 1, True),
                ('its own place taken off a list', 'fix-o', {'docs/records/o.json': '{"engine": "o"}\n', OPEN: places(sd=['p'])},
                 'game', 0, True),
                ('another game taken off a list', 'fix-o', {'docs/records/o.json': '{"engine": "o"}\n', OPEN: places(sd=['o'])},
                 'game', 1, True),
                ('a number on a list changed', 'fix-o', {'docs/records/o.json': '{"engine": "o"}\n',
                                                          OPEN: places(sd=['p'], speed={'o_hooks.asm': 3, 'p_hooks.asm': 1})},
                 'game', 1, True),
                ('a place added to a list', 'fix-o', {'docs/records/o.json': '{"engine": "o"}\n', OPEN: places(sd=['o', 'p', 'q'])},
                 'game', 1, True),
                ('its other dump taken off a list', 'add-o', {'docs/records/o.json': '{"engine": "o"}\n',
                                                              'docs/records/o_ed1.json': '{"edition": "o", "a": 1}\n',
                                                              OPEN: places(editions_behind={'p_ed1': 'w'})}, 'game', 0, True),
                ('another game\'s dump taken off a list', 'add-o', {'docs/records/o.json': '{"engine": "o"}\n',
                                                                    'docs/records/o_ed1.json': '{"edition": "o", "a": 1}\n',
                                                                    OPEN: places(editions_behind={'o_ed1': 'w'})}, 'game', 1, True),
                ('a tool with one record', 'fix-tool', {'docs/records/o.json': '{"a": 1}\n', 'tools/x.py': 'c\n'}, 'game', 1, True),
                ('the same, the toolkit\'s', 'toolkit-o', {'docs/records/o.json': '{"a": 1}\n', 'tools/x.py': 'c\n'}, 'toolkit', 0, False),
                # an update of a game with other dumps: its records say whose it is, the branch name only where they do not
                ('an update, its name with a word more', 'add-o-painted', dict(upd), 'game', 0, True),
                ('an update, any name', 'painted-o', dict(upd), 'game', 0, True),
                ('an update and a tool, any name', 'fix-o', dict(upd, **{'tools/x.py': 'c\n'}), 'game', 1, True),
                ('the first notes of a game, its name with a word more', 'add-o-painted', {'games/o.md': '# o\n'}, 'game', 0, True),
                ('two games, one named', 'add-o-painted', dict(upd, **{'docs/records/p.json': '{"a": 1}\n'}), 'game', 1, False),
                ('two games, none named', 'speed', dict(upd, **{'docs/records/p.json': '{"a": 1}\n'}), 'other', 0, False),
                ('a toolkit branch', 'toolkit-a', {'tools/x.py': 'c\n'}, 'toolkit', 0, False),
                ('a toolkit branch with a game', 'toolkit-a', dict(own, **{'tools/x.py': 'c\n'}), 'toolkit', 1, False)):
            what, holds, probs, lv = on(branch, files)
            if (what, len(probs), lv) != (want, n, leaves):
                bad.append('%s: %s %s, views left to the merge: %s' % (name, what, probs, lv))
        git(t, 'switch', '-q', '-C', 'add-h', 'origin/main')
        if not leaves_views(t):
            bad.append('a game\'s branch before its first commit writes the views')
        git(t, 'switch', '-q', '--detach', 'origin/main')
        if leaves_views(t):
            bad.append('main itself was let off its generated views')
        # as CI sees them: main with the pull request merged in; a game, a game with shared code, a group of one game
        for name, files, msg, yes in (('own', own, 'x', True), ('shared', dict(own, **{'tools/x.py': 'z\n'}), 'x', False), ('group', own, 'g\n\nGame: g', False)):
            git(t, 'switch', '-q', '-C', 'add-g', 'origin/main')
            put(files)
            if name == 'group':
                git(t, 'switch', '-q', '-C', 'games-1', 'origin/main')
                git(t, *ME, 'merge', '-q', '--no-ff', '-m', msg, 'add-g')
            pr = text(t, 'branch', '--show-current')
            git(t, 'switch', '-q', '--detach', 'origin/main')
            git(t, *ME, 'merge', '-q', '--no-ff', '-m', 'Merge pull request', pr)
            if one_game(t, branch=pr) != yes:
                bad.append('one_game as CI sees it: %s' % name)
        # CI on main after the merge (squashed, as merged here): one game leaves the views (its update, and shared files that the label let
        # through, were let off on the branch), anything else must have written them
        from unittest import mock
        for name, files, yes in (('own', own, True), ('shared files let through', dict(own, **{'tools/x.py': 'z\n'}), True), ('toolkit', {'tools/x.py': 'z\n'}, False),
                                 ('an update of a game with other dumps', upd, True), ('two games', dict(upd, **{'docs/records/p.json': '{"a": 1}\n'}), False),
                                 ('view', dict(own, **{'STATUS.md': 't\n'}), False)):
            git(t, 'switch', '-q', '--detach', 'origin/main')
            put(files)
            with mock.patch.dict(os.environ, GITHUB_EVENT_NAME='push', GITHUB_REF='refs/heads/main'):
                if leaves_views(t) != yes:
                    bad.append('the views on main after a merge: %s' % name)
        # old views: not a branch's fault that changed nothing they are made from; its fault once it did, committed or not
        for name, files, yes in (('a tool', {'tools/x.py': 'v\n'}, True), ('a record', {'docs/records/o.json': '{"a": 3}\n'}, False),
                                 ('a view', {'STATUS.md': 'v\n'}, False), ('a release', {'VERSION': '9\n', 'tools/x.py': 'v\n'}, False)):
            git(t, 'switch', '-q', '-C', 'toolkit-v', 'origin/main')
            put(files)
            if views_old_on_main(t) != yes:
                bad.append('old views and a branch with %s' % name)
            git(t, 'switch', '-q', '--detach', 'origin/main')
            git(t, *ME, 'merge', '-q', '--no-ff', '-m', 'Merge pull request', 'toolkit-v')
            with mock.patch.dict(os.environ, GITHUB_EVENT_NAME='pull_request'):
                if views_old_on_main(t) != yes:
                    bad.append('old views as CI sees them, a branch with %s' % name)
            with mock.patch.dict(os.environ, GITHUB_EVENT_NAME='push', GITHUB_REF='refs/heads/main'):
                if views_old_on_main(t) != yes:
                    bad.append('old views on main after the merge of %s' % name)
        git(t, 'switch', '-q', '--detach', 'origin/main')
        if views_old_on_main(t):
            bad.append('main itself was let off its old views')
        got = [report('game', 'g', ['tools/x.py: not a file of this game'], a) for a in (False, True)]
        if [x[0] for x in got] != [1, 0] or LABEL not in got[0][1][-1] or 'ALLOWED' not in got[1][1][0] or 'record of o, p' not in report('other', 'o, p', [], False)[1][0]:
            bad.append('the report: %r' % got)
        # a release zip: no git, the same question asked of its MANIFEST.json
        z = os.path.join(t, 'zip')
        base = {'docs/records/o.json': '{"own_modules": ["o"]}\n', 'docs/records/o_ed1.json': '{"edition": "o"}\n', 'tools/x.py': 'a\n', 'STATUS.md': 's\n', 'nexclash/o.py': 'x\n'}

        def unzip(files):
            import hashlib
            import shutil
            shutil.rmtree(z, ignore_errors=True)
            for p, s in dict(base, **files).items():
                os.makedirs(os.path.dirname(os.path.join(z, p)) or z, exist_ok=True)
                with open(os.path.join(z, p), 'w', encoding='utf-8', newline='\n') as f:
                    f.write(s)
            with open(os.path.join(z, 'MANIFEST.json'), 'w', encoding='utf-8') as f:
                json.dump({'files': {p: hashlib.md5(s.encode()).hexdigest() for p, s in base.items()}}, f)
        new = {'docs/records/g.json': '{"own_modules": ["g", "older"]}\n', 'games/g.md': '# g\n', 'nexclash/g.py': 'x\n', 'nexclash/older.py': 'x\n'}
        for name, files, want, n, leaves in (
                ('untouched', {}, ('other', ''), 0, False),
                ('a new game, its snapshot and run folder beside it', dict(new, **{'g.z80': 'x', 'g_session/a.md': 'x'}), ('game', 'g'), 0, True),
                ('an update with its other dump', {'docs/records/o.json': '{"own_modules": ["o"], "a": 1}\n', 'docs/records/o_ed1.json': '{"edition": "o", "a": 1}\n',
                                                   'nexclash/o.py': 'y\n'}, ('game', 'o'), 0, True),
                ('a new game and a tool', dict(new, **{'tools/x.py': 'b\n'}), ('game', 'g'), 1, True),
                ('a new game and its row in a view', dict(new, **{'STATUS.md': 't\n'}), ('game', 'g'), 0, False)):
            unzip(files)
            what, holds, probs = judge_zip(z)
            if ((what, holds), len(probs), one_game(z), leaves_views(z)) != (want, n, want[0] == 'game' and not n, leaves):
                bad.append('a release zip, %s: %s %s %s, one game %s, views left %s' % (name, what, holds, probs, one_game(z), leaves_views(z)))
        os.remove(os.path.join(z, 'MANIFEST.json'))
        try:
            judge_zip(z)
            bad.append('a folder with neither git nor MANIFEST.json is judged')
        except GitError:
            pass
        close()
    for b in bad:
        print('FAIL ownfiles selfcheck: ' + b)
    print('ownfiles selfcheck: %s' % ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--base', default='origin/main')
    ap.add_argument('--head', default='HEAD')
    ap.add_argument('--branch', help='the branch name (default: the pull request\'s, else the checked out one)')
    ap.add_argument('--one-game', action='store_true')
    ap.add_argument('--selfcheck', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        sys.path.insert(0, ROOT)
        return selfcheck()
    if a.one_game:
        print('one_game=' + ('yes' if os.environ.get('GITHUB_EVENT_NAME') == 'pull_request' and one_game(ROOT, a.base, a.branch) else 'no'))
        return 0
    branch = ''
    try:
        if not has_git(ROOT):
            code, lines = report(*judge_zip(ROOT), False, True)
            print('\n'.join(lines))
            return code
        branch = a.branch or branch_name(ROOT)
        what, holds, bad = judge(ROOT, a.base, a.head, branch)
    except (GitError, OSError) as e:
        print('ownfiles: FAIL, cannot compare with %s: %s' % (a.base if has_git(ROOT) else 'the release', e))
        return 1
    code, lines = report(what, holds, bad, bool(bad) and LABEL in labels(ROOT, branch))
    print('\n'.join(lines))
    return code


if __name__ == '__main__':
    sys.exit(main())
