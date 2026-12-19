#!/usr/bin/env python3
"""Maintainers: check and merge the knowledge of a contribution bundle, and nothing else.

    python tools/merge_knowledge.py BUNDLE.zip            read-only: the KNOWLEDGE.md page, form problems, and for each
                                                          new lesson the closest existing lessons ("extend <id>?")
    python tools/merge_knowledge.py BUNDLE.zip --apply    write the knowledge files only (games/*.md, docs/kb/games,
                                                          docs/kb/cost, docs/kb/lessons), then run doccheck and
                                                          `records views --check` and report; never commits or pushes

A knowledge-only bundle (`nexclash.py contribute NAME --knowledge-only`) is the usual input. Any other path or member in the
bundle is refused (a full bundle goes through tools/merge_contribution.py, which prints the same page and runs the same check).
A file the maintainers changed since the contributor started is never overwritten (same original-hash rule as merge_contribution).
Form problems are those of tools/learncheck.py (game notes and the capture rules); --apply stops on them unless --allow-problems.
Similarity is tools/knowledge.py `alike` (the search `near` uses). Reads the bundle only: no model call.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from nexclash import knowledge_page as KP  # noqa: E402
from nexclash.userflow import GAME_DATA, MAX_FILE  # noqa: E402

SIMILAR = 0.3        # share of the union of words two lessons hold in common that makes one an "extend?" candidate


def read_bundle(archive, strict=True):
    """-> (meta, {relative path: bytes}, page text or None). strict: only knowledge members (the knowledge-only path)."""
    import merge_contribution as MC
    infos = archive.infolist()
    if len({i.filename for i in infos}) != len(infos):
        raise ValueError('duplicate archive members')
    if len(infos) > MC.MAX_MEMBERS or sum(i.file_size for i in infos) > MC.MAX_TOTAL:
        raise ValueError('archive too large')
    meta = json.loads(MC.read_member(archive, archive.getinfo('CONTRIBUTION.json'), MAX_FILE))
    expected = meta.get('files')
    if not isinstance(expected, dict):
        raise ValueError('invalid file manifest')
    files, page = {}, None
    for info in infos:
        name = info.filename
        if name in ('CONTRIBUTION.json', KP.JOURNAL) or info.is_dir():
            if info.file_size > MAX_FILE:
                raise ValueError('archive member too large: ' + name)
            continue                         # the journal is a reserved member: not a knowledge file (its counts are on the page)
        if name == KP.PAGE:
            page = MC.read_member(archive, info, MAX_FILE).decode('utf-8', 'replace')
        elif name.startswith('files/'):
            rel = name[len('files/'):]
            MC.destination(rel)
            if rel.lower().endswith(GAME_DATA) or (strict and not KP.is_knowledge_path(rel)):
                raise ValueError('refused: %s is not a knowledge file (allowed: %s)' % (rel, ', '.join(KP.KNOWLEDGE_PATHS)))
            if MC.name_problem(rel) or MC.type_problem(rel, b''):
                raise ValueError('refused: %s is not a plain text file name' % rel)
            files[rel] = MC.read_member(archive, info, MAX_FILE)
            if MC.type_problem(rel, files[rel]):
                raise ValueError('refused: %s is binary or executable content' % rel)
            if expected.get(rel) != hashlib.md5(files[rel]).hexdigest():
                raise ValueError('file hash mismatch: ' + rel)
        elif strict:
            raise ValueError('refused: bundle member %s is not knowledge (full bundles go through merge_contribution.py)' % name)
    if set(files) != set(expected) and strict:
        raise ValueError('file manifest differs from the archive members')
    if page is not None and meta.get('knowledge_md5') and hashlib.md5(page.encode('utf-8')).hexdigest() != meta['knowledge_md5']:
        raise ValueError('KNOWLEDGE.md does not match the bundle metadata')
    return meta, files, page


def _text(data):
    return data.decode('utf-8', 'replace').replace('\r\n', '\n')


def new_items(files, root):
    """What the bundle adds -> [(file, text)]: notes bullets the maintainer's copy lacks, and every lesson file's claim."""
    out = []
    for rel in sorted(files):
        if rel.startswith('games/') and rel.endswith('.md'):
            have = set()
            if os.path.isfile(os.path.join(root, rel)):
                have = set(KP.lesson_bullets(open(os.path.join(root, rel), encoding='utf-8', errors='replace').read()))
            out += [(rel, b) for b in KP.lesson_bullets(_text(files[rel])) if b not in have]
        elif rel.startswith('docs/kb/lessons/'):
            try:
                x = json.loads(files[rel])
                out.append((rel, '%s: %s' % (x.get('id'), x.get('claim'))))
            except ValueError:
                out.append((rel, 'not JSON'))
    return out


def form_problems(files):
    """The repository's own form rules (tools/learncheck.py) on the bundle's notes and lesson files."""
    import learncheck
    bad = []
    here = os.getcwd()
    try:
        ctx = learncheck._ctx()
    finally:
        os.chdir(here)
    for rel in sorted(files):
        if rel.startswith('games/') and rel.endswith('.md'):
            text = _text(files[rel])
            bad += learncheck.notes_check(rel, text, ctx)
            cost = files.get('docs/kb/cost/%s.json' % os.path.basename(rel)[:-3])
            try:
                cost = json.loads(cost) if cost else None
            except ValueError:
                cost = None
            bad += [x for x in learncheck.game_rules(rel, text, learncheck.cards(), cost)[0] if x not in bad]
        elif rel.startswith('docs/kb/lessons/'):
            try:
                x = json.loads(files[rel])
            except ValueError:
                bad.append('%s: not JSON' % rel)
                continue
            if x.get('id') != 'lesson.' + os.path.basename(rel)[:-5]:
                bad.append('%s: id must be lesson.<file name>' % rel)
            for k in ('kind', 'claim', 'words'):
                if not x.get(k):
                    bad.append('%s: missing %s' % (rel, k))
        elif rel.endswith('.json'):
            try:
                json.loads(files[rel])
            except ValueError:
                bad.append('%s: not JSON' % rel)
    return bad


def candidates(items, rows):
    """-> [(file, text, [(share, lesson id)])]: for each new lesson the existing shared lessons it most resembles."""
    import knowledge
    out = []
    for rel, text in items:
        me = 'lesson.' + os.path.basename(rel)[:-5] if rel.startswith('docs/kb/lessons/') else None
        near = [(s, x['id']) for s, x in knowledge.alike(re.sub(r'^(\[[^\]]*\]\s*)+', '', text), rows, 4)
                if s >= SIMILAR and x['id'] != me]
        out.append((rel, text, near))
    return out


def review(meta, files, page, root=ROOT, rows=None, form=True):
    """-> (page text, problems, candidates). A bundle with no "## Lessons" bullet in its game notes has no knowledge part."""
    import knowledge
    rows = knowledge.shared() if rows is None else rows
    items = new_items(files, root)
    problems = []
    if not any(KP.lesson_bullets(_text(d)) for r, d in files.items() if r.startswith('games/') and r.endswith('.md')):
        problems.append('no knowledge: no game notes with a "## Lessons" bullet in this bundle')
    if form:
        problems += form_problems(files)
    read = lambda rel: _text(files[rel]) if rel in files else None
    shown = page if page is not None else (KP.build(meta.get('game', ''), sorted(files), read, items)
                                           + '\n(this page was built here: the bundle carried no KNOWLEDGE.md)\n')
    return shown, problems, candidates(items, rows)


def report(page, problems, cands):
    print(page)
    print('## Form problems (%d)' % len(problems))
    for p in problems or ['none']:
        print('  ' + p)
    print('\n## New lessons and their closest existing lessons')
    for rel, text, near in cands or [('', 'none', [])]:
        print('  %s  %s' % (os.path.basename(rel), text[:140]))
        for share, lid in near:
            print('      extend %s?  (%d%% of the words in common; read it with: python tools/knowledge.py lessons --show %s)'
                  % (lid, share * 100, lid))


def check_full(archive, meta, root=ROOT):
    """Used by merge_contribution.py: print the page, run the same check on a full bundle's knowledge files; ValueError
    when the knowledge part is absent (so a full bundle cannot skip it)."""
    _, files, page = read_bundle(archive, strict=False)
    files = {r: d for r, d in files.items() if KP.is_knowledge_path(r)}
    shown, problems, cands = review(meta, files, page, root)
    report(shown, problems, cands)
    if any(p.startswith('no knowledge') for p in problems):
        raise ValueError('knowledge missing: add "## Lessons" bullets to games/<game>.md and send the contribution again')


def apply_files(meta, files, root=ROOT):
    """Write the knowledge files only; refuse before writing when a file changed since the contributor started."""
    import merge_contribution as MC
    originals = meta.get('base_files') or {}
    write, clash = {}, []
    for rel, data in files.items():
        target = MC.destination(rel)
        current = target.read_bytes() if target.exists() else None
        if current == data:
            continue
        if current is not None and hashlib.md5(current).hexdigest() != originals.get(rel):
            clash.append(rel)
        write[target] = data
    if clash:
        raise ValueError('newer maintainer file(s), not overwritten (merge by hand or ask for a rebased bundle): '
                         + ', '.join(clash))
    MC.publish(write)
    return sorted(str(p.relative_to(root)).replace(os.sep, '/') for p in write)


def checks(root=ROOT):
    rc = 0
    for cmd in ([sys.executable, 'tools/doccheck.py'], [sys.executable, '-m', 'nexclash.records', 'views', '--check']):
        r = subprocess.run(cmd, cwd=root, capture_output=True, text=True)
        tail = (r.stdout.strip().splitlines() or [''])[-1]
        print('%s: rc=%d  %s' % (' '.join(cmd[1:]), r.returncode, tail[:120]))
        rc = rc or r.returncode
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('bundle')
    ap.add_argument('--apply', action='store_true', help='write the knowledge files (never commits)')
    ap.add_argument('--allow-problems', action='store_true', help='with --apply: write although form problems are listed')
    a = ap.parse_args(argv)
    with zipfile.ZipFile(a.bundle) as z:
        meta, files, page = read_bundle(z)
    shown, problems, cands = review(meta, files, page)
    report(shown, problems, cands)
    if not a.apply:
        return 1 if problems else 0
    if problems and not a.allow_problems:
        print('\nNothing written: fix the problems above (or --allow-problems).')
        return 1
    written = apply_files(meta, files)
    print('\nWritten (not committed): ' + ', '.join(written or ['nothing: the files are already there']))
    return checks()


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError, zipfile.BadZipFile) as error:
        sys.exit('knowledge bundle refused: %s' % error)
