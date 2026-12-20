"""The knowledge part of a contribution (GPL-3.0-or-later): what `contribute` writes as KNOWLEDGE.md and refuses without.

One page for the maintainer, taken only from the contributor's own files (no model call): the game, what was converted and
what is not covered, each new or changed lesson with its tag (failed / worked / process), retries, causes and cost from the
game's cost file, and a plain "nothing recorded" under any heading with no content. The only refusal is a game note with no
"## Lessons" bullet; substance is never judged here (tools/merge_knowledge.py applies the repository's form rules).
`contribute --knowledge-only` zips just the text files below, for a game that was stopped.
"""
import fnmatch
import json
import os
import re

# a knowledge-only bundle (and merge_knowledge --apply) may hold exactly these paths; anything else is refused
KNOWLEDGE_PATHS = ('games/*.md', 'docs/kb/games/*.json', 'docs/kb/cost/*.json', 'docs/kb/lessons/*.json')
PAGE = 'KNOWLEDGE.md'
JOURNAL = 'journal.jsonl'        # reserved top-level bundle member: the scrubbed run journal (contribute writes it; the page counts it)
NOTHING = '- nothing recorded'
LEAD = re.compile(r'^(?:\[[^\]]*\]\s*)+(failed|worked|process)\b', re.I)
NOT_COVERED = r'(?:Not covered|Not verified|Open|Limits|Limitations|Known issues|Blocked|Stopped)'
STOPPED = re.compile(r'^(?:Stopped|Blocked|Abandoned)\s*:\s*(\S.*)$', re.M)


def stem(name):
    return re.sub(r'[^a-z0-9]+', '_', name.lower()).strip('_')


def in_knowledge_dirs(rel):
    """Anything under the knowledge folders, of any type: a knowledge-only bundle refuses a binary there instead of dropping it."""
    return rel.startswith(('games/', 'docs/kb/games/', 'docs/kb/cost/', 'docs/kb/lessons/'))


def is_knowledge_path(rel):
    return any(fnmatch.fnmatch(rel, g) for g in KNOWLEDGE_PATHS)


TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'templates', 'game_notes.md')


def placeholders():
    """The fill-in prompts of the notes template ("<why no approach failed this stage>"): longer than a bare word."""
    try:
        text = open(TEMPLATE, encoding='utf-8').read()
    except OSError:
        return []
    return sorted({m for m in re.findall(r'<[^<>\n]{6,}>', text) if re.search(r'[ |]', m)})


def lesson_bullets(text):
    """The "- " bullets of the "## Lessons" section, one string each ([] when there is no such section)."""
    m = re.search(r'^## Lessons\s*$(.*?)(?=^## |\Z)', text, re.M | re.S)
    return [' '.join(x.split()) for x in re.split(r'^- ', m.group(1), flags=re.M)[1:]] if m else []


def kind(bullet):
    m = LEAD.match(bullet)
    return m.group(1).lower() if m else 'untagged'


def notes_for(name, files):
    """The game's notes among the bundle files (games/<name>.md), or None when there is none or it is ambiguous."""
    notes = [f for f in files if fnmatch.fnmatch(f, 'games/*.md') and f.count('/') == 1]
    exact = [f for f in notes if stem(f[6:-3]) == stem(name)]
    pick = exact or notes
    return pick[0] if len(pick) == 1 else None


def missing(name, files, read, why=None):
    """None when the knowledge part is present, else the one line saying what to add and where.
    read(rel) -> text. why: --note text, which may stand in for a "Stopped:" line (knowledge-only)."""
    rel = notes_for(name, files)
    if rel is None:
        return ('No game notes in this contribution: add games/%s.md with a "## Lessons" section of at least one "- " bullet '
                '(nothing new: "- [none: why]").' % stem(name))
    text = read(rel)
    if not lesson_bullets(text):
        return ('%s has no "## Lessons" bullet: add a "## Lessons" section with at least one "- [tag] failed|worked|process: ..." '
                'bullet (nothing new: "- [none: why] failed: -").' % rel)
    left = [x for x in placeholders() if x in text]
    if left:
        return ('%s still holds %d template prompt(s), e.g. %s: write what happened in their place (nothing new: "[none: why]").'
                % (rel, len(left), left[0]))
    state = next((x for x in text.splitlines()[:60] if re.match(r'(Stage|State):', x) and 'RESUME.md' in x), None)
    if state:
        return ('%s: its Stage line points at RESUME.md, which stays in your runner folder and never reaches the maintainer: '
                'write where the work stands (what passed, what is open) in that line instead.' % rel)
    if why is not None and not STOPPED.search(text) and not why.strip():
        return '%s needs one line saying why the work stopped: "Stopped: <why>" (or pass --note).' % rel
    return None


def _cost(text):
    if not text:
        return []
    try:
        stages = json.loads(text).get('stages', [])
    except (ValueError, AttributeError):
        return ['cost file is not valid JSON']
    fmt = lambda v: 'not measured' if v is None else v
    out, tot = [], 0
    for e in stages:
        tot += e.get('retries') or 0
        out.append('stage %s: retries %s, causes %s, calls %s, tokens %s, hours %s, rounds %s' % (
            e.get('stage'), fmt(e.get('retries')), ', '.join(e.get('causes') or []) or 'none', fmt(e.get('calls')),
            fmt(e.get('tokens')), fmt(e.get('hours')), fmt(e.get('rounds'))))
    return out + (['total retries: %d' % tot] if out else [])


def _section(text, pattern):
    m = re.search(r'^#{2,3} %s\b[^\n]*$(.*?)(?=^#{1,3} |\Z)' % pattern, text, re.M | re.S | re.I)
    return [x.strip()[:200] for x in m.group(1).splitlines() if x.strip()][:12] if m else []


def build(name, files, read, learned, note='', patches=(), knowledge_only=False, journal=None):
    """KNOWLEDGE.md text. files: bundle paths; read(rel) -> text or None; learned: [(file, bullet or lesson line)]."""
    s = stem(name)
    rel = notes_for(name, files)
    notes = (read(rel) or '') if rel else ''
    title = next((x[2:].strip() for x in notes.splitlines() if x.startswith('# ')), '')
    state = next((x.strip() for x in notes.splitlines()[:60] if re.match(r'(Stage|State):', x)), '')
    stopped = STOPPED.findall(notes)
    kb = read('docs/kb/games/%s.json' % s)
    try:
        outcome = json.loads(kb).get('outcome') if kb else None
    except (ValueError, AttributeError):
        outcome = None
    engines = [f for f in files if fnmatch.fnmatch(f, 'nexclash/*.py') or fnmatch.fnmatch(f, 'asm/*')]
    conv = ([title] if title else []) + ([state] if state else []) + (['research outcome: %s' % outcome] if outcome else [])
    if engines:
        conv.append('engine and build files in this bundle: %s' % ', '.join(engines[:12]) + (' ...' if len(engines) > 12 else ''))
    conv += ['patch: ' + p for p in patches]
    if knowledge_only:
        conv.append('knowledge-only bundle: no engine, no asm, no record, no patch was sent')
    cover = (['stopped: ' + x for x in stopped] + ([('note: ' + note)] if note and knowledge_only else [])
             + _section(notes, NOT_COVERED))
    lessons = ['[%s] %s%s' % (kind(x), x[:600], '' if f.startswith('games/') else '  (%s)' % f) for f, x in learned]
    cost = _cost(read('docs/kb/cost/%s.json' % s))
    ran = ['stages passed: %(stages)d, attempts: %(attempts)d, fails: %(fails)d, parks: %(parks)d, wall time: %(wall_s)s s' % journal] if journal else []
    out = ['# Knowledge page: ' + name, '', 'Assembled by code (no model call) from the contributor\'s own files; the notes quoted were written by the contributor or their assistant.']
    if note:
        out.append('Contributor note: ' + note)
    for head, rows in (('What was converted', conv), ('What is not covered', cover),
                       ('Lessons added or changed (%d)' % len(lessons), lessons),
                       ('Retries, causes and cost', cost), ('Run journal', ran)):
        out += ['', '## ' + head] + (['- ' + x for x in rows] if rows else [NOTHING])
    return '\n'.join(out) + '\n'
