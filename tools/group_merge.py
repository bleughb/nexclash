#!/usr/bin/env python3
"""Merge finished games as one group: one branch, one merge commit a game, one pull request, one check run (maintainers;
docs/MAINTAIN.md "Merge rule").

    python tools/group_merge.py make PR [PR ...]   up to ten open game pull requests, on a new branch from main
        --branch NAME      the group's branch (default group-DATE); made again from nothing at every run, so after main moved: run it again
        --allow PR,PR      these may change files that are not their game's (or their pull request has the label `shared-files`)
        --each CMD         a check of every game's own head, in a checkout of it; a game that fails is left out
        --check CMD        one more check of the whole group (always: the views, doccheck, `selftest.py --rules`)
        --game-check CMD   a check of every game on the finished group's head, for example a rebuild
                           ({slug} {pr} {main} {python} in a CMD are filled in; an exit status other than 0 is a failure)
        --body FILE        write the pull request's text there; --body-check CMD  a check of it ({body}: the file) before anything is pushed
        --open             push the branch and open (or renew) the pull request
        --work DIR         where the group is checked out (default: a new temporary folder)
        --no-stamps        leave the rebuild stamps as they are (doccheck then names the games that need one)
        PR=REF             take this commit for the pull request (no network with a REF for each and --main REF)
    python tools/group_merge.py undo GAME          take one merged game back out, on a new branch undo-GAME from main
    python tools/group_merge.py --selfcheck        made-up repositories with planted faults (no network, no game data)

What every game shares is settled by its structure, never by hand: the generated views and the card index are main's until all games
are in, then written once; a lesson's evidence of all games is kept, item by item; rows that games only added are all kept (the target
list, the probe list; cards too, for branches from before 2026-12-23). A game whose `checked` stamp no longer fits, because main moved while
it waited, is rebuilt in the group (no replay) when the reference files are there ($NEXCLASH_REFERENCE) and its new stamp goes in with the
views; other bytes leave it out. Anything else that both sides changed, and any file that is not
the game's own (tools/ownfiles.py), leaves the game out, with the reason. A check that fails on the group is traced to its game, that
one is left out, and the group is made and checked again without it. A game left out keeps its pull request untouched: nothing here pushes
to it, closes it, or holds its commits.

The group's pull request must be merged with "Create a merge commit" (`gh pr merge N --merge`). Then every game's own head is part
of main, so GitHub marks the games' pull requests as merged, and every game keeps its own entry (`git log --merges --grep "^Game: "`)
that `undo` can take back. A squash or a rebase loses both. This tool never merges into main.
Not a game dependency (docs/records): changing it re-verifies nothing.
"""
import argparse
import collections
import datetime
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ownfiles  # noqa: E402
from ownfiles import GENERATED, blob, changed, git, is_ancestor, merge_base, text  # noqa: E402

MOST = 10
# pages where a game only adds rows: both games' rows stay (settle_rows proves it)
ROWS = ('docs/targets.csv', 'CREDITS.md', 'tools/probes/README.md', 'docs/techniques/*.md', 'docs/stages/*.md')
# never in the history of main, not even added and removed again on the branch (a merge commit brings the whole branch)
GAME_DATA = ('.nex', '.nxc', '.z80', '.sna', '.szx', '.rzx', '.tap', '.tzx', '.pzx', '.csw', '.dsk', '.trd', '.scl', '.rom', '.zip')
OURS = 'a check of the maintainers: '      # what follows is printed here only, never in the pull request: it may quote what it found
KEPT = 'evidence of %s, which this branch removed, is kept'
Game = collections.namedtuple('Game', 'pr ref title allow slug')


class Refused(Exception):
    """This game cannot go into the group; the text says why."""


class MainFails(Exception):
    """The checks fail with no game in the group."""


# ------------------------------------------------------------------------------------------------ settling
def dump(x):
    return json.dumps(x, indent=1, ensure_ascii=False) + '\n'


def settle_lesson(path, base, line, head, slug):
    """Three texts of one lesson file -> (the settled text, [note]). Evidence of every game stays; a key changed on one side is taken
    from it; a key both changed differently refuses the game."""
    if head is None:
        raise Refused('%s: the branch deletes a shared lesson' % path)
    if line is None or base is None:
        if line is not None and line != head:
            raise Refused('%s: main has another lesson of this name since' % path)
        if base is not None:
            raise Refused('%s: main has deleted this lesson since' % path)
        return head, []
    b, o, t = json.loads(base), json.loads(line), json.loads(head)
    be, oe, te = (x.get('evidence', []) for x in (b, o, t))
    mine = 'games/%s.md' % slug
    kept = [e for e in oe if not (e in be and e not in te and e.get('game') == mine)]        # its own old item, rewritten
    lost = sorted({str(e.get('game')) for e in be if e not in te and e.get('game') != mine})
    notes = [path + ': ' + KEPT % ', '.join(lost)] if lost else []
    out = dict(o, evidence=kept + [e for e in te if e not in be and e not in kept])
    for k in sorted(set(b) | set(t)):
        if k == 'evidence' or t.get(k) == b.get(k):
            continue
        if o.get(k) == b.get(k) or o.get(k) == t.get(k):
            if k in t:
                out[k] = t[k]
            else:
                out.pop(k, None)
        elif k == 'words':
            out[k] = o.get(k, []) + [w for w in t.get(k, []) if w not in o.get(k, [])]
        elif k in ('level', 'as_of'):
            notes.append('%s: "%s" stays as main has it' % (path, k))
        else:
            raise Refused('%s: both main and this branch changed "%s" of the lesson' % (path, k))
    return (line if out == o else dump(out)), notes


def settle_rows(root, path, base, line, head):
    """Rows added on both sides: all stay, and nothing else may differ (counted line by line)."""
    if None in (base, line, head):
        raise Refused('%s: added or deleted on one side, changed on the other' % path)
    with tempfile.TemporaryDirectory() as t:
        names = []
        for i, s in enumerate((line, base, head)):
            names.append(os.path.join(t, str(i)))
            with open(names[-1], 'w', encoding='utf-8', newline='') as f:
                f.write(s)
        got = git(root, 'merge-file', '-p', '--union', *names).decode('utf-8')
    n = lambda s: collections.Counter(s.splitlines())      # noqa: E731
    want = n(line)
    want.update(n(head))
    want.subtract(n(base))
    if +want != n(got) or any(v < 0 for v in want.values()):
        raise Refused('%s: both main and this branch changed the same lines' % path)
    return got


# ------------------------------------------------------------------------------------------------ one game
def slug_of(root, main, ref, branch):
    base = merge_base(root, main, ref)
    what, slug = ownfiles.kind(root, base, ref, branch)
    return slug if what == 'game' else None


def history_problem(root, main, ref):
    names = git(root, 'log', '--no-renames', '--diff-filter=A', '--name-only', '--format=', '-z', main + '..' + ref).decode('utf-8', 'replace')
    bad = sorted({p.strip() for p in names.split('\0') if p.strip().lower().endswith(GAME_DATA)})
    return 'its branch once held game data, which a merge would put into main\'s history for good: %s' % ', '.join(bad[:4]) if bad else None


def add_game(root, line, g, index):
    """One merge commit with parents (line, the game's head) -> (commit, [note]). Every path the branch changed is taken, kept or
    settled one by one; Refused when that is not possible."""
    base = merge_base(root, line, g.ref)
    theirs = changed(root, base, g.ref)
    if not theirs:
        raise Refused('its branch changes nothing that main does not have')
    foreign = [p for p in ownfiles.game_problems(root, g.slug, base, g.ref) if p.split(':')[0] not in GENERATED]
    if foreign and not g.allow:
        raise Refused('it changes files that are not its own: ' + '; '.join(foreign))
    notes = ['allowed: ' + p for p in foreign]
    ours, env = changed(root, base, line), dict(os.environ, GIT_INDEX_FILE=index)
    modes = {}
    for row in git(root, 'ls-tree', '-r', '-z', g.ref).decode('utf-8', 'replace').split('\0'):
        if row:
            meta, p = row.split('\t', 1)
            modes[p] = meta.split()
    git(root, 'read-tree', line, env=env)
    rows = []                                               # git update-index --index-info: one call for all paths
    for p in sorted(theirs):
        if p in GENERATED:
            continue
        lesson = fnmatch.fnmatchcase(p, 'docs/kb/lessons/*.json')
        if lesson and (p in ours or theirs[p] != 'A'):
            settled, more = settle_lesson(p, *(blob(root, r, p) for r in (base, line, g.ref)), g.slug)
            notes += more
        elif p in ours:
            sides = [blob(root, r, p) for r in (base, line, g.ref)]
            if sides[1] == sides[2]:
                continue
            if not any(fnmatch.fnmatchcase(p, x) for x in ROWS):
                raise Refused('%s: main changed it too since this branch was made (merge main into the branch, look, then try again)' % p)
            settled = settle_rows(root, p, *sides)
        else:
            settled = None
        if settled is not None:
            h = text(root, 'hash-object', '-w', '--stdin', data=settled.encode('utf-8'))
            rows.append('100644 %s\t%s' % (h, p))
        elif p in modes:
            rows.append('%s %s\t%s' % (modes[p][0], modes[p][2], p))
        else:
            rows.append('0 %s\t%s' % ('0' * 40, p))
    git(root, 'update-index', '-z', '--index-info', data=''.join(x + '\0' for x in rows).encode('utf-8'), env=env)
    tree = text(root, 'write-tree', env=env)
    msg = '%s%s\n\nGame: %s\n' % (g.title, '' if '(#%s)' % g.pr in g.title or not str(g.pr).isdigit() else ' (#%s)' % g.pr, g.slug)
    return text(root, 'commit-tree', tree, '-p', line, '-p', g.ref, '-F', '-', data=msg.encode('utf-8')), notes


# ------------------------------------------------------------------------------------------------ the group
def write_views(work):
    """The generated files of the checked out group, by the group's own tools."""
    for cmd in (['-m', 'nexclash.records', 'views'], ['tools/techindex.py']):
        r = subprocess.run([sys.executable, *cmd], cwd=work, capture_output=True, text=True, encoding='utf-8', errors='replace')
        if r.returncode:
            raise MainFails('%s: %s' % (' '.join(cmd), (r.stdout + r.stderr)[-600:]))


def changed_here(work):
    return [x[3:].strip('"') for x in git(work, 'status', '--porcelain', '--no-renames').decode('utf-8', 'replace').splitlines()]


def tell(line):
    print(line, flush=True)                                 # a run takes long: each line at once, into a log too


def due_stamps(work, main):
    """The games whose rebuild stamp does not fit the checked out group, as its own tools/doccheck.py stale_stamps says. -> [slug]"""
    code = 'import json, sys; sys.path[:0] = [".", "tools"]; import doccheck; print("@@" + json.dumps(doccheck.stale_stamps(base=sys.argv[1])[0]))'
    r = subprocess.run([sys.executable, '-W', 'ignore', '-c', code, main], cwd=work, capture_output=True, text=True, encoding='utf-8', errors='replace')
    said = [x for x in r.stdout.splitlines() if x.startswith('@@')]
    if not said:
        raise MainFails('the stamps of the group cannot be read: %s' % r.stderr[-600:])
    return [m.group(1) for m in (re.search(r'selftest\.py --game (\S+) --stamp`', x) for x in json.loads(said[0][2:])) if m]


NOT_RUN = 'not rebuilt: '


def rebuild_stamp(work, slug):
    """Rebuild one game in the checkout and stamp it -> None, or why it was not stamped"""
    from nexclash import common
    env = dict(os.environ, PYTHONIOENCODING='utf-8', NEXCLASH_REFERENCE=common.reference_dir())
    r = subprocess.run([sys.executable, '-W', 'ignore', 'selftest.py', '--game', slug, '--stamp'], cwd=work, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    lines = [x for x in (r.stdout + '\n' + r.stderr).splitlines() if x.strip()]
    why = ' | '.join([x for x in lines if x.startswith(('FAIL', 'SKIPPED'))][:4] or lines[-3:])[:500]
    return None if r.returncode == 0 else why if r.returncode == 1 else NOT_RUN + why       # 2: files missing, 3: no push access


class Stamps:
    """renew(work, main, slugs of the group) -> {slug: why its rebuild fails}: brings the `checked` stamps of a group up to date. A record stamped
    once is kept for the next time the group is made."""

    def __init__(self, due=due_stamps, rebuild=rebuild_stamp, say=tell):
        self.due, self.rebuild, self.say, self.kept = due, rebuild, say, {}

    def __call__(self, work, main, slugs):
        path = lambda n: os.path.join(work, 'docs', 'records', n + '.json')      # noqa: E731

        def owner(n):                                       # another dump of a game goes with its game
            with open(path(n), encoding='utf-8') as f:
                return json.load(f).get('edition') or n
        due = {n: owner(n) for n in self.due(work, main)}
        again = [n for n in due if n in self.kept and due[n] in slugs]
        for n in again:
            with open(path(n), 'w', encoding='utf-8', newline='') as f:
                f.write(self.kept[n])
        if again:                                           # does the stamp of the last time fit this group too?
            due = {n: owner(n) for n in self.due(work, main)}
        bad = {}
        for n, slug in due.items():
            if slug not in slugs or slug in bad:
                continue
            t, why = time.time(), self.rebuild(work, n)
            self.say('group: %s rebuilt on the group in %.0f s: %s' % (n, time.time() - t, 'the same bytes, stamped' if why is None else why))
            if why is None:
                with open(path(n), encoding='utf-8', newline='') as f:
                    self.kept[n] = f.read()
            elif why.startswith(NOT_RUN):
                self.say('group: its stamp stays old. Missing files: set NEXCLASH_REFERENCE to the folder that holds them and run this again')
            else:
                bad[slug] = 'its rebuild on today\'s main fails: %s' % why
        return bad


class Group:
    """games: the candidates in order. views(work) writes the generated files; check(work) -> None or the failure's text; stamps: Stamps."""

    def __init__(self, root, main, games, work, views=write_views, check=None, say=tell, stamps=None):
        self.root, self.main, self.games, self.work = root, text(root, 'rev-parse', main), list(games), work
        self.views, self.check, self.say, self.stamps = views, check or (lambda work: None), say, stamps or (lambda work, main, slugs: {})
        self.failed, self.verdicts, self.merged = {}, {}, {}        # pr -> why a check left it out; tree -> check result; made commits
        if not os.path.isdir(os.path.join(work, '.git')) and not os.path.isfile(os.path.join(work, '.git')):
            git(root, 'worktree', 'add', '-q', '--detach', work, self.main)
        self.index = os.path.join(text(work, 'rev-parse', '--absolute-git-dir'), 'group_index')     # goes with the checkout

    def make(self, games):
        """-> (head, [(game, merge commit)], {pr: why left out}, {pr: [note]}); the head is checked out in self.work."""
        line, held, out, notes = self.main, [], {}, {}
        for g in games:
            try:
                for pr, ref in [(x.pr, x.ref) for x in self.games if x.pr in out or x.pr in self.failed]:
                    if is_ancestor(self.root, ref, g.ref) and not is_ancestor(self.root, ref, self.main):
                        raise Refused('its branch holds the commits of #%s, which is left out' % pr)
                if (line, g) not in self.merged:            # the same game on the same games before it: the same commit
                    why = history_problem(self.root, self.main, g.ref)
                    if why:
                        raise Refused(why)
                    self.merged[line, g] = add_game(self.root, line, g, self.index)
                line, notes[g.pr] = self.merged[line, g]
                held.append((g, line))
            except Refused as e:
                out[g.pr] = str(e)
            except ValueError as e:
                out[g.pr] = 'a lesson file is not valid JSON: %s' % e
        git(self.work, 'checkout', '-q', '--force', '--detach', line)
        git(self.work, 'clean', '-q', '-f', '-d')
        bad = self.stamps(self.work, self.main, [g.slug for g, _ in held]) if held else {}
        if bad:
            self.failed.update({g.pr: bad[g.slug] for g, _ in held if g.slug in bad})
            return self.make([g for g in games if g.pr not in self.failed])
        records = [p for p in changed_here(self.work) if p not in GENERATED]
        other = [p for p in records if not ownfiles.stamp_only(self.work, line, None, p)]
        if other:
            raise MainFails('the rebuild for the stamps changed other files: %s' % ', '.join(other[:5]))
        if records:
            git(self.work, 'add', '--', *records)
            git(self.work, 'commit', '-q', '-m', 'Rebuild stamps: %s' % ', '.join(p[13:-5] for p in records))
        self.views(self.work)
        dirty = text(self.work, 'status', '--porcelain', '--no-renames').splitlines()
        other = [x for x in dirty if x.split(None, 1)[-1] not in GENERATED]
        if other:
            raise MainFails('writing the views changed other files: %s' % ', '.join(other[:5]))
        if dirty:
            git(self.work, 'add', '--', *[x.split(None, 1)[-1] for x in dirty])
        if text(self.work, 'diff', '--cached', '--name-only'):      # not only another time stamp or line ending
            git(self.work, 'commit', '-q', '-m', 'Generated views: %s' % (', '.join(g.slug for g, _ in held) or 'main'))
        return text(self.work, 'rev-parse', 'HEAD'), held, out, notes

    def verdict(self, games):
        head = self.make(games)[0]
        tree = text(self.root, 'rev-parse', head + '^{tree}')
        if tree not in self.verdicts:
            self.verdicts[tree] = self.check(self.work)
        return self.verdicts[tree]

    def culprit(self, games, why):
        """The game a failed check belongs to: the only one its text names, else the first whose arrival makes the check fail."""
        named = [g for g in games if re.search(r'(?<![a-z0-9_])%s(?![a-z0-9]|_[a-z0-9])' % re.escape(g.slug), why)]
        if len(named) == 1 and len(games) > 1 and self.verdict([g for g in games if g is not named[0]]) != why:
            return named[0], why
        good, bad = 0, len(games)
        while bad - good > 1:
            mid = (good + bad) // 2
            got = self.verdict(games[:mid])
            good, bad, why = (mid, bad, why) if got is None else (good, mid, got)
        if bad == 1 and self.verdict([]) is not None:
            raise MainFails('the checks fail on main itself, with no game in the group:\n' + self.verdict([]))
        return games[bad - 1], why

    def run(self):
        """Make the group, check it, leave out what fails, until the rest passes. -> make()'s result"""
        while True:
            games = [g for g in self.games if g.pr not in self.failed]
            head, held, out, notes = self.make(games)
            if not held:
                return head, held, dict(self.failed, **out), notes
            t = time.time()
            why = self.verdict([g for g, _ in held])
            self.say('group: %d game(s) checked in %.0f s: %s' % (len(held), time.time() - t, 'pass' if why is None else 'FAIL, looking for the game:\n' + why))
            if why is None:
                head, held, out, notes = self.make(games)
                self.prove(head, held, dict(self.failed, **out))
                return head, held, dict(self.failed, **out), notes
            g, why = self.culprit([g for g, _ in held], why)
            self.failed[g.pr] = 'a check fails with it: ' + ' | '.join(x.strip() for x in why.strip().splitlines()[:6])[:700]
            self.say('group: #%s %s left out, made again without it' % (g.pr, g.slug))

    def prove(self, head, held, out):
        """What the group promises, tested on the commits themselves."""
        refs = {g.pr: g.ref for g in self.games}
        for g, c in held:
            if not is_ancestor(self.root, g.ref, head):
                raise MainFails('#%s is not part of the group' % g.pr)
            for p in changed(self.root, merge_base(self.root, self.main, g.ref), g.ref):
                if fnmatch.fnmatchcase(p, 'docs/kb/lessons/*.json'):
                    now = json.loads(blob(self.root, head, p))['evidence']
                    for ref in (self.main, g.ref):
                        for e in json.loads(blob(self.root, ref, p) or '{}').get('evidence', []):
                            if e not in now and not any(e.get('game') == 'games/%s.md' % x.slug for x, _ in held):
                                raise MainFails('%s: evidence of %s was lost' % (p, e.get('game')))
        for pr in out:
            if is_ancestor(self.root, refs[pr], head) and not is_ancestor(self.root, refs[pr], self.main):
                raise MainFails('#%s was left out, but its commits are in the group' % pr)


# ------------------------------------------------------------------------------------------------ the report
def lessons_of(root, main, held):
    """-> ({lesson path: [(game, [its evidence texts])]} met by two or more games, [new lesson path])"""
    met, new = collections.defaultdict(list), []
    for g, c in held:
        for p, s in changed(root, c + '^1', c).items():
            if fnmatch.fnmatchcase(p, 'docs/kb/lessons/*.json'):
                old = json.loads(blob(root, c + '^1', p) or '{}').get('evidence', [])
                met[p].append((g, [e.get('text', '') for e in json.loads(blob(root, c, p)).get('evidence', []) if e not in old]))
                if s == 'A':
                    new.append(p)
        for i in set(re.findall(r'\[kb (lesson\.[a-z0-9-]+)[^\n]*', blob(root, c, 'games/%s.md' % g.slug) or '')):
            p = 'docs/kb/lessons/%s.json' % i[7:]
            if not any(x is g for x, _ in met[p]):
                was = blob(root, c + '^1', 'games/%s.md' % g.slug) or ''
                said = [x.strip()[:300] for x in (blob(root, c, 'games/%s.md' % g.slug) or '').splitlines() if '[kb %s' % i in x and x not in was]
                if said:
                    met[p].append((g, said))
    return {p: v for p, v in sorted(met.items()) if len(v) > 1}, sorted(new)


def nearest(work, new):
    """The three lessons most like each new one, for the reviewer: a second file for a known lesson is merged by hand. -> [line]"""
    import knowledge
    rows = [json.load(open(os.path.join(work, 'docs', 'kb', 'lessons', n), encoding='utf-8'))
            for n in sorted(os.listdir(os.path.join(work, 'docs', 'kb', 'lessons'))) if n.endswith('.json')]
    out = []
    for p in new:
        x = next(r for r in rows if r['id'] == 'lesson.' + os.path.basename(p)[:-5])
        near = knowledge.alike(x['claim'] + ' ' + ' '.join(x.get('words', [])), [r for r in rows if r is not x], 3)
        out += ['- `%s`: %s' % (x['id'], x['claim'])] + ['  - %.2f `%s`: %s' % (s, r['id'], r['claim']) for s, r in near]
    return out


def body(root, main, held, out, notes, games, near=()):
    """The pull request's text."""
    link = lambda pr: '#%s' % pr if str(pr).isdigit() else str(pr)      # noqa: E731
    L = ['**Merge this with "Create a merge commit"** (`gh pr merge N --merge`), never a squash or a rebase: each game below then keeps '
         'its own entry and its own pull request is marked as merged.', '', '%d finished game(s), one merge commit each:' % len(held)]
    L += ['- %s `%s` %s' % (link(g.pr), g.slug, re.sub(r'\s*\(#\d+\)$', '', g.title)) for g, _ in held]
    if out:
        L += ['', 'Left out, their pull requests stay open as they are:']
        L += ['- %s: %s' % (link(pr), why.split(OURS)[0].replace('\n', ' ') + OURS.rstrip(': ') * (OURS in why)) for pr, why in out.items()]
    said = [(g, n) for g, _ in held for n in notes.get(g.pr, [])]
    if said:
        L += ['', 'To look at (shared files changed by permission, evidence kept):'] + ['- `%s`: %s' % (g.slug, n) for g, n in said]
    met, new = lessons_of(root, main, held)
    if met:
        L += ['', 'Lessons that two or more of these games met. Do they say the same? If not, the claim needs a condition:']
        for p, who in met.items():
            L.append('- `%s`: %s' % (os.path.basename(p)[:-5], json.loads(blob(root, held[-1][1], p) or '{}').get('claim', '')))
            L += ['  - `%s`: %s' % (g.slug, ' / '.join(t) or 'changed the lesson') for g, t in who]
    if near:
        L += ['', '%d new lesson(s), each with the three nearest there are:' % len(new)] + list(near)
    L += ['', 'One game taken back out later: `python tools/group_merge.py undo GAME`.']
    return '\n'.join(L) + '\n'


# ------------------------------------------------------------------------------------------------ undo
def undo(root, slug, main, work, views=write_views, commit=None, say=tell):
    """Take the last merge of a game out again, on a checkout of main in `work` (a commit there, nothing pushed). A file nobody
    changed since goes back to what it was; in a lesson only this game's evidence goes; what else changed since is undone when
    git can, else refused by name. -> (commit, [note])"""
    c = commit or text(root, 'log', '-1', '--format=%H', '--grep', '^Game: %s$' % slug, main)
    if not c:
        raise Refused('no merge of the game %s in %s (a game merged alone, before the groups: name its commit with --commit)' % (slug, main))
    git(work, 'checkout', '-q', '--force', '--detach', main)
    notes, n = [], lambda s: collections.Counter(s.splitlines())
    for p, s in sorted(changed(root, c + '^1', c).items()):
        if p in GENERATED:
            continue
        was, then, now = (blob(root, r, p) for r in (c + '^1', c, main))
        if now == then or now == was or ownfiles.same_but_stamps(then, now, p):       # nobody changed it since: git puts the old file back, byte for byte
            git(work, *(['rm', '-q', '-f', '--ignore-unmatch', '--', p] if was is None else ['checkout', '-q', c + '^1', '--', p]))
            continue
        if now is None:
            raise Refused('%s: deleted since' % p)
        elif fnmatch.fnmatchcase(p, 'docs/kb/lessons/*.json'):
            x, old = json.loads(now), json.loads(was) if was else {}
            gone = [e for e in json.loads(then).get('evidence', []) if e not in old.get('evidence', []) and (was or e.get('game') == 'games/%s.md' % slug)]
            x['evidence'] = [e for e in x['evidence'] if e not in gone] + [e for e in old.get('evidence', []) if e not in x['evidence']]
            notes.append('%s: stays, %d item(s) of %s taken out' % (p, len(gone), slug))
            new = dump(x) if x['evidence'] else None
        elif any(fnmatch.fnmatchcase(p, x) for x in ROWS) and was is not None and not (n(was) - n(then)) and not (n(then) - n(was) - n(now)):
            drop, new = n(then) - n(was), ''                # the game only added rows and they are all there: they go
            for y in now.splitlines(True):
                k = y.rstrip('\r\n')
                drop[k] -= 1
                new += '' if drop[k] >= 0 else y
            notes.append('%s: rows of later games kept' % p)
        else:
            with tempfile.TemporaryDirectory() as t:
                names = []
                for i, y in enumerate((now, then or '', was or '')):
                    names.append(os.path.join(t, str(i)))
                    with open(names[-1], 'w', encoding='utf-8', newline='') as f:
                        f.write(y)
                r = subprocess.run(['git', 'merge-file', '-p', *names], capture_output=True)
            if r.returncode:
                raise Refused('%s: later changes stand on this game\'s; undo it by hand' % p)
            new = r.stdout.decode('utf-8')
            notes.append('%s: later changes kept' % p)
        path = os.path.join(work, *p.split('/'))
        if new is None:
            os.remove(path)
        else:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='') as f:
                f.write(new)
        git(work, 'add', '-A', '--', p)
    left = [p for p in text(work, 'grep', '--cached', '-l', '-F', 'games/%s.md' % slug, '--', 'docs/kb/lessons', ok=(0, 1)).splitlines()]
    if left and not os.path.exists(os.path.join(work, 'games', slug + '.md')):
        raise Refused('lessons written later still quote games/%s.md: %s' % (slug, ', '.join(left)))
    if not text(work, 'diff', '--cached', '--name-only'):
        raise Refused('%s is already out of %s' % (slug, main))
    git(work, 'commit', '-q', '-m', 'Undo the game %s\n\nTakes back %s. To bring the game in again: merge main into its branch, then revert '
        'this commit there (git counts its old commits as merged).\n' % (slug, c[:12]))
    views(work)                                             # a commit of its own: the revert above then leaves the views alone
    git(work, 'add', '--', *[p for p in GENERATED if os.path.exists(os.path.join(work, *p.split('/')))])
    if text(work, 'diff', '--cached', '--name-only'):
        git(work, 'commit', '-q', '-m', 'Generated views: without %s' % slug)
    say('undo: %s taken out' % slug)
    return text(work, 'rev-parse', 'HEAD'), notes


# ------------------------------------------------------------------------------------------------ commands
def fill(cmd, **kw):
    for k, v in dict(kw, python='"%s"' % sys.executable).items():
        cmd = cmd.replace('{%s}' % k, str(v))
    return cmd


def shell(cmd, cwd):
    """-> None when it passes, else the part of its output that says why."""
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    r = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
    if r.returncode == 0:
        return None
    lines = [x for x in (r.stdout + '\n' + r.stderr).splitlines() if x.strip() and not x.startswith(('OK', 'learncheck: NOTE'))]
    at = next((i for i, x in enumerate(lines) if re.match(r'\s*(FAIL|NO:|Traceback)', x)), max(0, len(lines) - 12))
    return '\n'.join(lines[at:at + 25]) or 'exit %d with no output: %s' % (r.returncode, cmd)


STANDARD = (['-m', 'nexclash.records', 'views', '--check'], ['tools/doccheck.py'], ['selftest.py', '--rules'])


def checks(extra, game_checks, main):
    """-> the group's check function: the standard ones, then each extra, then each game's own on this very head."""
    def run(work):
        for c in STANDARD:
            why = shell([sys.executable, *c], work)
            if why:
                return ' '.join(c) + ':\n' + why
        for c in extra:
            why = shell(fill(c, main=main), work)
            if why:
                return OURS + why
        for slug, m in ownfiles.games_of_group(work, main, 'HEAD'):
            pr = re.search(r'\(#(\d+)\)', text(work, 'log', '-1', '--format=%s', m))
            for c in game_checks:
                why = shell(fill(c, slug=slug, pr=pr.group(1) if pr else slug, main=main), work)
                if why:
                    return '%sgame %s on the group: %s' % (OURS, slug, why)
        return None
    return run


def gh(*args):
    r = subprocess.run(['gh', *args], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
    if r.returncode:
        raise SystemExit('gh %s: %s' % (' '.join(args[:3]), r.stderr.strip()[:300]))
    return r.stdout


def candidates(root, items, main, allow):
    """The command line's PR or PR=REF -> ([Game], {pr: why it is no candidate})"""
    games, out = [], {}
    for it in items:
        pr, _, ref = it.partition('=')
        if ref:
            ref, branch, labels = text(root, 'rev-parse', ref + '^{commit}'), '', []
            title = text(root, 'log', '-1', '--format=%s', ref)
        else:
            x = json.loads(gh('pr', 'view', pr, '--json', 'title,headRefName,headRefOid,labels,state,isDraft'))
            if x['state'] != 'OPEN' or x['isDraft']:
                out[pr] = 'the pull request is %s' % ('a draft' if x['isDraft'] else x['state'].lower())
                continue
            git(root, 'fetch', '-q', 'origin', 'refs/pull/%s/head' % pr)
            ref, title, branch, labels = x['headRefOid'], x['title'], x['headRefName'], [y['name'] for y in x['labels']]
        if branch.startswith('toolkit-'):
            out[pr] = 'a toolkit change goes alone, never in a group of games'
            continue
        slug = slug_of(root, main, ref, branch)
        if slug is None:
            out[pr] = 'not one game\'s pull request (no game record, or shared tools): it goes alone'
            continue
        rec = json.loads(blob(root, ref, 'docs/records/%s.json' % slug) or '{}')
        if not ref or it != pr:
            title = '%s: %s' % (rec.get('game', slug), title) if rec.get('game', slug) not in title else title
        games.append(Game(pr, ref, title, pr in allow or ownfiles.LABEL in labels, slug))
    twice = [s for s, n in collections.Counter(g.slug for g in games).items() if n > 1]
    for g in [g for g in games if g.slug in twice]:
        out[g.pr] = 'two pull requests of this list change the game %s' % g.slug
    return [g for g in games if g.slug not in twice], out


def cmd_make(a):
    work = os.path.abspath(a.work) if a.work else os.path.join(tempfile.mkdtemp(prefix='group_'), 'nexclash')
    try:
        return make_group(a, work)
    finally:
        ownfiles.close()
        if not a.work:
            drop(work)


def drop(work):
    """The temporary checkout goes; the branch made in it stays."""
    subprocess.run(['git', '-C', ROOT, 'worktree', 'remove', '--force', work], capture_output=True)
    shutil.rmtree(os.path.dirname(work), ignore_errors=True)


def make_group(a, work):
    t0 = time.time()
    offline = all('=' in x for x in a.items)
    if not offline:
        git(ROOT, 'fetch', '-q', 'origin', 'main:refs/remotes/origin/main')
    main = text(ROOT, 'rev-parse', a.main)
    if len(a.items) > MOST:
        raise SystemExit('group: %d pull requests, at most %d in a group' % (len(a.items), MOST))
    games, early = candidates(ROOT, a.items, main, set(','.join(a.allow or []).split(',')))
    group = Group(ROOT, main, games, work, check=None if a.no_checks else checks(a.check or [], a.game_check or [], main), stamps=None if a.no_stamps else Stamps())
    for g in games:
        for c in a.each or []:
            git(work, 'checkout', '-q', '--force', '--detach', g.ref)
            why = shell(fill(c, slug=g.slug, pr=g.pr, main=main), work)
            if why:
                group.failed[g.pr] = OURS + ' | '.join(why.splitlines()[:6])[:700]
                break
    try:
        head, held, out, notes = group.run()
    except MainFails as e:
        print('group: STOPPED, no branch made: %s' % e)
        return 2
    out = dict(early, **out)
    for g, c in held:
        print('IN   #%s %s %s%s' % (g.pr, g.slug, c[:9], ''.join('\n       ' + n for n in notes.get(g.pr, []))))
    for pr, why in out.items():
        print('OUT  #%s %s' % (pr, why))
    if not held:
        print('group: no game can go in; no branch made')
        return 1
    page = body(ROOT, main, held, out, notes, games, nearest(work, lessons_of(ROOT, main, held)[1]))
    body_file = os.path.abspath(a.body or os.path.join(tempfile.mkdtemp(prefix='group_body_'), 'body.md'))
    with open(body_file, 'w', encoding='utf-8', newline='\n') as f:
        f.write(page)
    why = a.body_check and shell(fill(a.body_check, body=body_file, main=main), work)
    if why:
        print('group: STOPPED, no branch made: the text of the pull request fails its check: ' + why)
        return 2
    git(ROOT, 'branch', '-f', a.branch, head)
    title = '%d game%s: %s' % (len(held), 's' * (len(held) > 1), ', '.join(re.split(r':\s', g.title)[0] for g, _ in held))
    print('group: %s at %s holds %d game(s), %d left out, %.0f s' % (a.branch, head[:9], len(held), len(out), time.time() - t0))
    if a.open:
        git(ROOT, 'push', '-q', '--force-with-lease', 'origin', '%s:refs/heads/%s' % (head, a.branch))
        there = json.loads(gh('pr', 'list', '--head', a.branch, '--state', 'open', '--json', 'number'))
        if there:
            gh('pr', 'edit', str(there[0]['number']), '--title', title[:250], '--body-file', body_file)
            print('group: pull request #%d renewed' % there[0]['number'])
        else:
            print(gh('pr', 'create', '--base', 'main', '--head', a.branch, '--title', title[:250], '--body-file', body_file).strip())
    else:
        print('not pushed. Then: the same command with --open; merge only with `gh pr merge N --merge --match-head-commit %s`' % head)
    return 0


def cmd_undo(a):
    main = text(ROOT, 'rev-parse', a.main)
    work = os.path.abspath(a.work) if a.work else os.path.join(tempfile.mkdtemp(prefix='undo_'), 'nexclash')
    try:
        return undo_game(a, main, work)
    finally:
        ownfiles.close()
        if not a.work:
            drop(work)


def undo_game(a, main, work):
    git(ROOT, 'worktree', 'add', '-q', '--detach', work, main)
    try:
        head, notes = undo(ROOT, a.items[0], main, work, commit=a.commit)
    except (Refused, MainFails) as e:
        print('undo: REFUSED, nothing made: %s' % e)
        return 1
    branch = 'undo-' + a.items[0]
    git(ROOT, 'branch', '-f', branch, head)
    print('\n'.join('  ' + n for n in notes))
    why = None if a.no_checks else checks([], [], main)(work)
    print('undo: branch %s at %s, checks %s' % (branch, head[:9], 'not run' if a.no_checks else 'pass' if why is None else 'FAIL:\n' + why))
    return 1 if why else 0


def selfcheck():
    """A made-up main and games with one planted fault each. -> failures"""
    bad = []
    want = lambda ok, why: None if ok else bad.append(why)      # noqa: E731
    who = {'GIT_AUTHOR_NAME': 't', 'GIT_AUTHOR_EMAIL': 't@t', 'GIT_COMMITTER_NAME': 't', 'GIT_COMMITTER_EMAIL': 't@t', 'GIT_CONFIG_COUNT': '2',
           'GIT_CONFIG_KEY_0': 'commit.gpgsign', 'GIT_CONFIG_VALUE_0': 'false', 'GIT_CONFIG_KEY_1': 'core.autocrlf', 'GIT_CONFIG_VALUE_1': 'false'}
    saved = {k: os.environ.get(k) for k in who}
    os.environ.update(who)
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    r = os.path.join(tmp.name, 'repo')
    os.makedirs(r)

    def put(files, msg='x'):
        for p, s in files.items():
            path = os.path.join(r, *p.split('/'))
            if s is None:
                os.remove(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(s)
        git(r, 'add', '-A')
        git(r, 'commit', '-q', '-m', msg)
        return text(r, 'rev-parse', 'HEAD')

    def views(work):
        d = os.path.join(work, 'docs', 'records')
        with open(os.path.join(work, 'STATUS.md'), 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(sorted(os.listdir(d))) + '\n')

    ran = []

    def check(work):
        ran.append(1)
        for n in sorted(os.listdir(os.path.join(work, 'nexclash'))):
            s = open(os.path.join(work, 'nexclash', n), encoding='utf-8').read()
            if 'BROKEN' in s or 'PRIVATE' in s:
                return 'FAIL nexclash/%s: planted' % n if 'NAMED' in s else 'FAIL: planted, nobody named'
        return None
    ev = lambda *g: [{'game': 'games/%s.md' % x, 'text': 'seen in ' + x} for x in g]      # noqa: E731
    les = lambda i, e, **k: dump(dict({'id': 'lesson.' + i, 'claim': 'c', 'evidence': e, 'words': ['w']}, **k))      # noqa: E731
    try:
        git(r, 'init', '-q', '-b', 'main')
        put({'STATUS.md': 'o.json\n', 'docs/records/o.json': '{}\n', 'nexclash/o.py': 'x\n', 'games/o.md': '# o\n', 'tools/x.py': 'a\n', 'docs/targets.csv': 'h\no\n', 'CREDITS.md': '# C\n\n- o\n\n## D\n',
             'docs/techniques/p.md': '# p\n## Evidence\n- a\n', 'docs/kb/lessons/a.json': les('a', ev('o')), 'docs/kb/lessons/b.json': les('b', ev('o'))})
        old = text(r, 'rev-parse', 'HEAD')

        def game(n, files=None, src='x\n', base=None):
            git(r, 'switch', '-q', '-C', 'add-' + n, base or old)
            return put(dict({'docs/records/%s.json' % n: '{"game": "%s"}\n' % n, 'games/%s.md' % n: '# %s\n- [kb lesson.b] worked: %s\n' % (n, n),
                             'nexclash/%s.py' % n: src, 'STATUS.md': 'stale %s\n' % n}, **(files or {})), 'work on ' + n)
        rows, cred = 'h\no\n%s\n', '# C\n\n- o\n- %s\n\n## D\n'
        heads = {
            'one': game('one', {'docs/kb/lessons/a.json': les('a', ev('o', 'one'), words=['w', 'v']), 'docs/targets.csv': rows % 'one', 'CREDITS.md': cred % 'one'}),
            'two': game('two', {'docs/kb/lessons/a.json': les('a', ev('o', 'two')), 'docs/targets.csv': rows % 'two', 'CREDITS.md': cred % 'two',
                                'docs/kb/lessons/new.json': les('new', ev('two'))}),
            'gap': game('gap', {'docs/kb/lessons/a.json': les('a', ev('gap'))}),                         # it took o's evidence out
            'faulty': game('faulty', src='BROKEN NAMED\n'), 'mute': game('mute', src='PRIVATE word\n'),
            'sly': game('sly', {'tools/x.py': 'hidden\n'}), 'claim': game('claim', {'docs/kb/lessons/a.json': les('a', ev('o'), claim='mine')}),
            'clash': game('clash', {'docs/kb/lessons/new.json': les('new', ev('clash'))}), 'card1': game('card1', {'docs/techniques/p.md': '# p\n## Evidence\n- a\n- card1\n'}),
            'card2': game('card2', {'docs/techniques/p.md': '# p\n## Evidence\n- a\n- card2\n'})}
        heads['stacked'] = game('stacked', base=heads['faulty'])
        git(r, 'switch', '-q', '-C', 'add-data', old)
        put({'nexclash/data.nex': 'x'})
        heads['data'] = put({'nexclash/data.nex': None, 'docs/records/data.json': '{}\n', 'games/data.md': '# d\n', 'nexclash/data.py': 'x\n'})
        git(r, 'switch', '-q', 'main')
        main = put({'nexclash/later.py': 'x\n', 'docs/kb/lessons/b.json': les('b', ev('o'), claim='c2')}, 'main moved')
        git(r, 'update-ref', 'refs/remotes/origin/main', main)
        n = [0]

        def group(names, allow=(), stamps=None, check=check):
            n[0] += 1
            G = [Game(x, heads[x], x + ' done', x in allow, x) for x in names]
            grp = Group(r, main, G, os.path.join(tmp.name, 'w%d' % n[0]), views, check, say=lambda s: None, stamps=stamps)
            return grp, grp.run()
        # a clean group: everything of both, evidence united, removed evidence kept, one merge commit a game, heads inside, views last
        _, (head, held, out, notes) = group(['one', 'two', 'gap'], allow=('gap',))
        a = json.loads(blob(r, head, 'docs/kb/lessons/a.json'))
        want([g.pr for g, _ in held] == ['one', 'two', 'gap'] and not out, 'clean group: %s %s' % (held, out))
        want([e['game'][6:-3] for e in a['evidence']] == ['o', 'one', 'two', 'gap'] and a['words'] == ['w', 'v'], 'evidence united: %s' % a)
        want('evidence of games/o.md' in str(notes['gap']), 'removed evidence is not reported: %s' % notes)
        want(blob(r, head, 'docs/targets.csv') == 'h\no\none\ntwo\n', 'rows: %r' % blob(r, head, 'docs/targets.csv'))
        want(blob(r, head, 'CREDITS.md') == '# C\n\n- o\n- one\n- two\n\n## D\n', 'credits of two games: %r' % blob(r, head, 'CREDITS.md'))
        want(blob(r, head, 'STATUS.md').split() == ['gap.json', 'o.json', 'one.json', 'two.json'], 'views: %r' % blob(r, head, 'STATUS.md'))
        want([s for s, _ in ownfiles.games_of_group(r, main, head)] == ['one', 'two', 'gap'] and all(is_ancestor(r, heads[x], head) for x in ('one', 'two', 'gap')),
             'each game has no merge commit of its own, or its head is not inside')
        want(ownfiles.judge(r, main, head)[0::2] == ('group', []), 'the own-files check of a clean group: %s' % (ownfiles.judge(r, main, head),))
        met, new = lessons_of(r, main, held)
        want(list(met) == ['docs/kb/lessons/a.json', 'docs/kb/lessons/b.json'] and new == ['docs/kb/lessons/new.json'], 'lessons side by side: %s %s' % (met, new))
        page = body(r, main, held, {'x': 'why', 'y': 'a check fails with it: ' + OURS + 'secret'}, notes, [])
        want('secret' not in page and 'y: a check fails with it: a check of the maintainers' in page and 'Create a merge commit' in page and '`one`' in page and 'x: why' in page and 'seen in two' in page, 'the text of the pull request: %s' % page)
        # planted faults: each is left out by name and reason, the rest goes in, and nothing of it is in the group
        grp, (head, held, out, _) = group(['one', 'faulty', 'sly', 'two', 'mute', 'claim', 'clash', 'stacked', 'data'])
        want([g.pr for g, _ in held] == ['one', 'two'], 'faulty group holds %s' % [g.pr for g, _ in held])
        for pr, say in (('faulty', 'a check fails with it'), ('sly', 'tools/x.py'), ('mute', 'a check fails with it'), ('claim', 'claim'), ('clash', 'another lesson of this name'),
                        ('stacked', 'commits of #faulty'), ('data', 'nexclash/data.nex')):
            want(say in out.get(pr, ''), '%s: %r' % (pr, out.get(pr)))
            want(not is_ancestor(r, heads[pr], head) and text(r, 'rev-parse', 'add-' + pr) == heads[pr], '%s: its commits are in the group, or its branch moved' % pr)
        # main moved while they waited: each stale game is rebuilt once on the group, its stamp goes in as a commit of its own; other bytes leave
        # the game out; without the reference files nothing is stamped and the check of the group names the game
        rec = lambda work, x: os.path.join(work, 'docs', 'records', x + '.json')      # noqa: E731
        read = lambda work, x: json.load(open(rec(work, x), encoding='utf-8'))      # noqa: E731
        built = []

        def rebuild(work, x):
            built.append(x)
            if x in ('two', 'mute'):
                return 'FAIL %s rebuild x.nex (got 1)' % x if x == 'two' else NOT_RUN + 'SKIPPED: mute (missing mute/mute.z80)'
            with open(rec(work, x), 'w', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps({'game': x, 'checked': {'date': 'today'}}) + '\n')

        def due(work, main):
            return [x for x in ('one', 'two', 'gap', 'mute') if os.path.exists(rec(work, x)) and 'checked' not in read(work, x)]
        renew = lambda: Stamps(due, rebuild, say=lambda s: None)      # noqa: E731
        names = lambda work: 'FAIL stale: %s' % due(work, '')[0] if due(work, '') else None      # noqa: E731
        _, (head, held, out, _) = group(['one', 'two', 'gap', 'mute'], allow=('gap',), stamps=renew(), check=names)
        want(held and [g.pr for g, _ in held] == ['one', 'gap'] and 'got 1' in out['two'] and 'FAIL stale: mute' in out['mute'], 'stamps: %s %s' % (held, out))
        want(json.loads(blob(r, head, 'docs/records/one.json')).get('checked') and sorted(set(built)) == ['gap', 'mute', 'one', 'two'] and built.count('one') == 1, 'stamps: the rebuilds were %s' % built)
        want(ownfiles.judge(r, main, head)[0::2] == ('group', []), 'the own-files check of a group with renewed stamps: %s' % (ownfiles.judge(r, main, head),))
        git(r, 'switch', '-q', '-C', 'stamped', head)
        want('docs/records/one.json' in str(ownfiles.judge(r, main, put({'docs/records/one.json': '{"game": "other", "checked": {"date": "today"}}\n'}))[2]), 'a record changed inside a group passes as a stamp')
        u = os.path.join(tmp.name, 'u0')
        git(r, 'worktree', 'add', '-q', '--detach', u, head)
        want(blob(r, undo(r, 'one', head, u, views, say=lambda s: None)[0], 'docs/records/one.json') is None, 'undo of a game stamped since')
        # two games on one card: left out, unless allowed; then both rows stay
        want(sorted(group(['card1', 'card2'])[1][2]) == ['card1', 'card2'], 'a card row passes without permission')
        head = group(['card1', 'card2'], allow=('card1', 'card2'))[1][0]
        want(blob(r, head, 'docs/techniques/p.md').endswith('- a\n- card1\n- card2\n'), 'two games on one card: %r' % blob(r, head, 'docs/techniques/p.md'))
        # the same line changed on main and on a permitted branch: refused, not guessed
        want('tools/x.py' in str(ownfiles.judge(r, main, heads['sly'], 'add-sly')[2]), 'sly passes the own-files check')
        git(r, 'switch', '-q', 'main')
        main = put({'tools/x.py': 'main\n'})
        want('main changed it too' in group(['sly'], allow=('sly',))[1][2].get('sly', ''), 'a shared file changed on both sides was merged')
        # a shared commit slipped into the group itself
        git(r, 'update-ref', 'refs/remotes/origin/main', main)
        head = group(['one', 'two'])[1][0]
        git(r, 'switch', '-q', '-C', 'group-x', head)
        want('a group holds its games' in str(ownfiles.judge(r, main, put({'tools/x.py': 'slipped\n'}))[2]), 'a toolkit commit inside a group passes')
        # main itself broken: no game is blamed
        git(r, 'switch', '-q', 'main')
        keep, main = main, put({'nexclash/later.py': 'BROKEN\n'})
        try:
            group(['one', 'two'])
            want(False, 'a broken main blamed a game')
        except MainFails:
            pass
        # undo: one game out of the middle, with a later game on the same lesson; the others stay whole
        git(r, 'switch', '-q', '-C', 'main', keep)
        git(r, 'merge', '-q', '--no-ff', '-m', 'the group', head)
        main = put({'docs/kb/lessons/new.json': les('new', ev('two') + ev('o'))}, 'a later lesson')
        u = os.path.join(tmp.name, 'u')
        git(r, 'worktree', 'add', '-q', '--detach', u, main)
        got, notes = undo(r, 'one', main, u, views, say=lambda s: None)
        want(blob(r, got, 'games/one.md') is None and blob(r, got, 'games/two.md') and blob(r, got, 'docs/targets.csv') == 'h\no\ntwo\n'
             and [e['game'] for e in json.loads(blob(r, got, 'docs/kb/lessons/a.json'))['evidence']] == ['games/o.md', 'games/two.md']
             and 'one' not in blob(r, got, 'STATUS.md'), 'undo one: %s' % notes)
        want(json.loads(blob(r, undo(r, 'two', main, u, views, say=lambda s: None)[0], 'docs/kb/lessons/new.json'))['evidence'] == ev('o'), 'undo two: a lesson later games use went too')
        # and back in: its branch with main merged in and the undo reverted is a game's pull request like any other
        git(r, 'switch', '-q', '-C', 'main', got)
        git(r, 'switch', '-q', 'add-one')
        git(r, 'merge', '-q', '-m', 'main', 'main')
        git(r, 'revert', '--no-edit', text(r, 'log', '-1', '--format=%H', '--grep', '^Undo the game one'))
        heads['one'], main = text(r, 'rev-parse', 'HEAD'), got
        want(not ownfiles.judge(r, main, heads['one'], 'add-one')[2], 'a game brought back breaks the own-files rule: %s' % (ownfiles.judge(r, main, heads['one'], 'add-one'),))
        _, (head, held, out, _) = group(['one'])
        want(held and blob(r, head, 'games/one.md') and sorted(blob(r, head, 'docs/targets.csv').split()) == ['h', 'o', 'one', 'two'], 'a game brought back: %s' % out)
        try:
            undo(r, 'nobody', main, u, views)
            want(False, 'undo of an unknown game passes')
        except Refused:
            pass
    finally:
        for k, v in saved.items():
            os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        ownfiles.close()
        tmp.cleanup()
    for b in bad:
        print('FAIL group_merge selfcheck: ' + b)
    print('group_merge selfcheck: %s' % ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cmd', nargs='?', choices=('make', 'undo'))
    ap.add_argument('items', nargs='*')
    ap.add_argument('--main', default='origin/main')
    ap.add_argument('--branch', default='group-' + datetime.date.today().isoformat())
    for x in ('--allow', '--each', '--check', '--game-check'):
        ap.add_argument(x, action='append')
    for x in ('--work', '--body', '--body-check', '--commit'):
        ap.add_argument(x)
    for x in ('--open', '--no-checks', '--no-stamps', '--selfcheck'):
        ap.add_argument(x, action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        return selfcheck()
    if not a.cmd or not a.items or a.cmd == 'undo' and len(a.items) != 1:
        ap.error('make PR [PR ...], or undo GAME')
    return cmd_make(a) if a.cmd == 'make' else cmd_undo(a)


if __name__ == '__main__':
    sys.exit(main())
