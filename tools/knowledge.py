#!/usr/bin/env python3
"""The repository's knowledge as data: one deterministic export, and lookups over it.

  python tools/knowledge.py export [-o FILE]     JSON lines (stdout by default)
  python tools/knowledge.py coverage             what is recorded as data, and what is not yet
  python tools/knowledge.py cost [GAME]          stage cost per game (docs/kb/cost/, written by tools/stage_close.py) and
                                                 by failure cause (docs/kb/cost-causes.json); says when there is no data
  python tools/knowledge.py repairs [-n N]       what the games' runs say the toolkit should repair: the open [repair: ...]
                                                 tags of their notes, and the stops that N+ games met (3), written by the
                                                 stage tool itself (tools/stoplog.py); docs/kb/repairs.json holds the done ones
  python tools/knowledge.py review [--games a,b | --since REF | --notes FILE ...] [--seed N] [-o SHEET]
                                                 before a release: the [local] / [none] trouble lines of those games that
                                                 name toolkit code, repeat across games, or were sampled, as one sheet
                                                 (docs/BATCH_REVIEW.md); --apply SHEET writes its verdicts into the notes
  python tools/knowledge.py eligible GAME        cards eligible / excluded / deferred (STANDARD 5)
  python tools/knowledge.py precedent GAME [-n N]  games whose predicate values agree most
  python tools/knowledge.py risks GAME           hardware-risk items that apply (docs/risks.json)
  python tools/knowledge.py lessons WORD ...     shared lessons (docs/kb/lessons/) holding every word, one line
                                                 each, and the games' own lessons; -n N caps each list (12)
  python tools/knowledge.py lessons --show ID    one shared lesson: claim, limit and its strongest evidence, the games' own
                                                 bullets included, what speaks against it first (--all: every item)
  python tools/knowledge.py lessons --facts GAME the shared lessons to read before designing GAME, ranked: of those whose
                                                 `facts` fit docs/kb/games/GAME.json (or a FILE: survey.json), the first
                                                 -n N (10; --all: every one) by score, its parts printed (rank())
  python tools/knowledge.py lessons --game GAME  shared lessons whose `when` predicates do not rule GAME out
  python tools/knowledge.py near WORD ...        before adding a lesson: the shared lessons most like the text
  python tools/knowledge.py evidence ID --game GAME --quote "WORDS FROM ITS NOTES" [--text T] [--shown WHERE]
                                                 add GAME to a shared lesson's evidence (the quote is checked);
                                                 not needed: the [kb ID: ...] bullet in its notes is evidence
  python tools/knowledge.py duplicates [-n PCT]  maintainers: pairs of shared lessons that share PCT% (60) of
                                                 the smaller one's words - merge, or retire one
  python tools/knowledge.py recurring [-n N]     maintainers: terms the [local] lessons of N+ games share
                                                 (default 3) and no shared lesson names - sweep candidates
  python tools/knowledge.py gate                 maintainers: lessons whose numbers are not in their sources
  python tools/knowledge.py promote [-n N]       maintainers: lessons N+ games met (5) with no card and no
                                                 enforced_by - make them a check
  python tools/knowledge.py stale                maintainers: toolkit lessons written for an older VERSION
  python tools/knowledge.py eval                 leave-one-out: do precedents predict the cards used? are a game's
                                                 lessons in the first 10 when its evidence is hidden (rank_recall)?
  python tools/knowledge.py check                structure only (also run by tools/doccheck.py)

GAME is a record name (docs/records/<name>.json), a docs/kb/games entry name, or `--values FILE`: a JSON
object {predicate: "true" | "false" | "unknown"}, or a survey.json / kb entry (its `predicates`).

The export reads only files in this repository and writes no dates, so the same commit gives the
same bytes. Every row has `type`, `id` and `src` (path + first 16 hex digits of its SHA-256, as
nexclash.records hashes dependencies); the first row carries the commit. Any index built from it
can be rebuilt from any commit: the files stay the source, nothing here is edited by hand.

Row types: export, game, card, predicate, application, result, predicate_value, predicate_implied,
lesson, shared_lesson, technique_use, lesson_use, friction, learning, backlog, risk.

Predicate values. A record may state them (STANDARD 5, tools/templates/predicates.json):
  "predicates": [{"predicate": id, "value": true|false|unknown|conflicted, "scope": ..., "basis": ...,
                  "source": survey|scan|disassembly|verify|hardware|design, "evidence": optional}]
The survey states the predicates it measures (nexclash.surveypred; evaluation "auto" in predicates.json) in
docs/kb/games/<game>.json `predicates` (source survey; no game's dependency, so no stamp moves): they count as
stated values of the record of that name (or whose notes the entry names) beside the record's own.
`predicate_implied` rows are NOT statements: an applied card implies someone judged its `requires`
true and its `rejects` false. They help retrieval and are never used by `eval` (the cards would
predict themselves). Lookups name which kind each value is.

Shared lessons: docs/kb/lessons/<name>.json, one lesson per file (tools/templates/lesson.json), id
lesson.<name>. One claim each, and the evidence per game that met it. `review` says how far to trust it:
extracted (written from the notes, unchecked) < source-checked (each evidence game's notes were read, and
every address / number in it is in those notes: `gate` checks that part; an evidence `quote`, the
notes' own words, is checked to be in the file) < reviewed (a maintainer agrees).
A lesson that stops being true is not deleted: status "retired" with superseded_by or retired_why.
Evidence `game` is a games/<game>.md file, or a docs/<file>.md that states it (with a `quote`, checked like a
game's), or notes / sessions (no file to check), or reference: published
documentation, with `source` (its URL or title); a lesson with only reference evidence is level inferred
until a game shows it on a machine. Or hardware: a board record of the hardware test suite, with `record`
(docs/kb/hardware/<board>-<core>.json, written by tools/hwtests/intake.py) and `test` (a test id in it),
shown_on hardware; the text names the board and core, since a result holds for that board and core. The games that met a lesson are those
plus every games/<game>.md that tags it [kb lesson.<name>] (counted, never stored: `promote`, `--facts`).
`enforced_by` names the shared code that now checks the lesson (nexclash.<module>.<function>, or a file):
such a lesson is kept for its evidence, and `promote` lists the well-met lessons that have none yet, each
with its `next_check`: what a check for it could test (one sentence), or why a machine cannot check it.
`facts` are measurable properties of a game (machine, interrupts, draw, pace, tape, xor: see FACTS;
the replay's counts judged by nexclash.surveypred.facts) that a lesson needs;
`lessons --facts` leaves out a lesson only when the survey measured the opposite, and ranks the rest (rank()).
Lesson use: games/<game>.md "## Lesson use", `- lesson.<id>: used | helped | no help: <why> | corrected: <what>`
(the grammar of "## Technique use"); helped / no help / corrected move the lesson's rank for other games.

Checks STRUCTURE, never truth (as techindex / learncheck).
"""
import collections
import glob
import hashlib
import json
import math
import os
import random
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = 1
VALUES = ('true', 'false', 'unknown', 'conflicted')
SOURCES = ('survey', 'scan', 'disassembly', 'verify', 'hardware', 'design')
LEVELS = ('observed', 'inferred', 'demonstrated')
TAG = re.compile(r'\[(card|doc|tool|backlog|probe|kb|local|deferred|repair|none)\b:?\s*([^\]]*)\]')
USE = re.compile(r'([\w./-]+):\s*(used|helped|no help|corrected)\b:?\s*(.*)')
LUSE = re.compile(r'(lesson\.[a-z0-9-]+):\s*(used|helped|no help|corrected)\b:?\s*(.*)')   # "## Lesson use" lines
RISKS = 'docs/risks.json'
KBGAMES = 'docs/kb/games'           # survey facts per game; `predicates` = the measured ones (source survey)
LESSONS = 'docs/kb/lessons'          # one file per shared lesson: <name>.json holds id lesson.<name>
TYPES = ('fact', 'pitfall', 'failed-approach', 'method', 'owner-rule', 'open')
AREAS = ('platform', 'emulator', 'toolkit', 'method', 'design', 'process')
SHOWN = ('simulator', 'jnext', 'cspect', 'mame', 'hardware', 'analysis', 'documentation', 'unknown')
REVIEW = ('extracted', 'source-checked', 'reviewed')
FACTS = {'machine': ('48K', '128K'), 'interrupts': ('on', 'off'),
         'draw': ('back-buffer', 'cell-copier', 'one-routine', 'direct'),
         'pace': ('frame-wait', 'cpu'), 'tape': ('loads',), 'xor': ('yes', 'no')}
CLAIM_MAX, EVIDENCE_MAX, SHOW_ITEMS = 240, 300, 6     # SHOW_ITEMS: what a reader is shown; what is stored has no limit
NUMBER = re.compile(r'(?:0x|\$|#)?\b(?=[0-9A-Fa-f]*[0-9])[0-9A-Fa-f]{4}\b|\b\d{1,3}(?:,\d{3})+\b|\b\d{3,}\b')
STOP = set('the a an of to in is and or for it on at by be as that this with not from are was its can must before '
           'after when which one two only than then into does do no any each all so if but has have had will would '
           'where what how why game games'.split())
ORIGINS = ('notes', 'sessions', 'reference', 'hardware')   # no games/<game>.md holds it: maintainers' notes /
#   working sessions / published documentation (the item names its `source`) / a board record (`record`, `test`)
HWREC = re.compile(r'docs/kb/hardware/[\w.-]+\.json')


def hw_evidence_problem(e, load=None):
    """A `hardware` evidence item -> what is wrong with it, or None: its `record` is a board record that exists
    and holds `test`, and shown_on is hardware. load(rel) -> the record's JSON or None (default: the file)."""
    rec, test = e.get('record') or '', e.get('test') or ''
    if not HWREC.fullmatch(rec):
        return 'hardware evidence: record %r is not docs/kb/hardware/<name>.json' % rec
    if load is None:
        def load(rel):
            try:
                return json.loads(_read(rel))
            except (OSError, ValueError):
                return None
    doc = load(rec)
    if not isinstance(doc, dict):
        return 'hardware evidence: record %s not found' % rec
    if test not in (doc.get('run') or {}).get('tests', {}):
        return 'hardware evidence: test %r is not in %s' % (test, rec)
    if e.get('shown_on') != 'hardware':
        return 'hardware evidence: shown_on must be hardware'
    return None
KBTAG = re.compile(r'\[kb (lesson\.[a-z0-9-]+)')
TERM = re.compile(r'\b(?:0x[0-9A-Fa-f]{4}|(?=[0-9]*[A-F])[0-9A-F]{4}|[A-Za-z]+_[A-Za-z_]+|[A-Z][A-Z0-9]{3,}|[A-Z][a-z]+[A-Z]\w*)\b')


def _read(rel):
    with open(os.path.join(ROOT, rel), encoding='utf-8', newline='') as f:
        return f.read().replace('\r\n', '\n')           # as committed (LF), whatever the checkout


def _sha(rel):
    return hashlib.sha256(_read(rel).encode('utf-8')).hexdigest()[:16]


def _rels(pattern):
    return sorted(os.path.relpath(p, ROOT).replace(os.sep, '/') for p in glob.glob(os.path.join(ROOT, pattern)))


def _hid(text):
    return hashlib.sha256(' '.join(text.split()).encode('utf-8')).hexdigest()[:10]


def _bullets(text, title):
    """'## title' section -> its "- " bullets, continuation lines joined (learncheck._section)."""
    m = re.search(r'^## %s\s*$(.*?)(?=^## |\Z)' % re.escape(title), text, re.M | re.S)
    items, cur = [], None
    for line in (m.group(1).splitlines() if m else []):
        if line.startswith('- '):
            cur = [line[2:].strip()]
            items.append(cur)
        elif cur is not None and line.startswith('  ') and line.strip():
            cur.append(line.strip())
        elif not line.strip():
            cur = None
    return [' '.join(x) for x in items]


def _commit():
    try:
        out = lambda *a: subprocess.run(('git', '-C', ROOT) + a, capture_output=True, text=True, check=True).stdout
        return out('rev-parse', 'HEAD').strip(), bool(out('status', '--porcelain').strip())
    except (OSError, subprocess.CalledProcessError):
        return None, None                                   # a package without Git


def _value(v):
    return {True: 'true', False: 'false'}.get(v, v) if isinstance(v, (bool, str)) else None


def cost_rows():
    """One dict per stage of every docs/kb/cost/GAME.json (tools/stage_close.py writes them), with its game."""
    return [dict(x, game=json.loads(_read(rel)).get('game') or os.path.basename(rel)[:-5], _rel=rel)
            for rel in _rels('docs/kb/cost/*.json') for x in json.loads(_read(rel)).get('stages', [])]


def repairs_done():
    """docs/kb/repairs.json: {"<id>": "<what was done>"}, the id as `repairs` prints it. Maintainers write it, no game does."""
    try:
        return json.loads(_read('docs/kb/repairs.json'))
    except OSError:
        return {}


# ---- batch review of [local] tags (docs/BATCH_REVIEW.md): the game's agent records facts, one reviewer per batch judges them
FACTS_TAG = re.compile(r'\[(?:local|repair):\s*at [^;\]]+;\s*cost [^;\]]+;[^\]]{4,}\]')     # [local: at STEP; cost N runs; why]
FACTS_AT = re.compile(r'^\s*:?\s*at [^;]+;\s*cost [^;]+;\s*')
TROUBLE_KEYS = ('retries', 'environment', 'hand-rolled')      # "## Friction" lines that report trouble
SHOWN_DOCS = ('PLAYBOOK', 'BRIEFING', 'CHECKS', 'MAINTAIN', 'BULK', 'ENGINE_CONTRACT', 'DESIGN_CHECK', 'stages/*',
              'NOTES_LINES', 'LOOK', 'PACE', 'DIVERGENCE', 'MARKS')
# a fault of a tool, not a tool doing its work: looked for in the same clause as the name
FAULT = re.compile(r"\b(crash\w*|traceback|\w+Error\b|refus\w+|reject\w+|drop(?:s|ped)\b|stop(?:s|ped)\b|park(?:s|ed)\b|could not|cannot|can't|"
                   r"no (?:command|way|flag|option|bucket)|by hand|miss(?:es|ed)\b|pass(?:es|ed)\b|false\b|wrong\w*|misread\w*|"
                   r"read \S+ as|call(?:s|ed) .{1,30} an? |gives? no|did not|does not|never|too (?:weak|slow|long|big)|workaround|"
                   r"tim(?:es|ed) out|over ?ran|exceeds?|lacks?|not (?:credit|judg|see|reach|accept|count|resolv)\w*|blind|snag|"
                   r"reported ghosts|toolkit (?:fault|snag)|slow\b|limit\b|exit \d+|labels? named|only\b)", re.I)
CAUGHT = re.compile(r'\b(caught|found (?:it|by|the)|showed|saw)\b', re.I)            # the tool did its work
SELF = re.compile(r"\btoolkit\b|\bshared (?:command|code|tool)\b|\blook(?:'s)? item\b|\bthe look's\b", re.I)   # it says so itself
NOTHING = re.compile(r'^\[none:\s*(?:no|nothing|none|not)\b[^\]]*\]\s*(?:(?:failed|worked)\s*:\s*)?(?:-|nothing[^.;]{0,30})?\.?\s*$', re.I)


def tool_names(root=None):
    """-> (names, words): the toolkit's own names, read from the repository: tools and probes, the shared modules of
    nexclash/ (imported by 5+ modules, or named as code in the shared docs), asm/lib, the docs and stages, runner and
    launcher commands, and the play checks' headings in docs/CHECKS.md. A game's own engine is none of these."""
    root = root or ROOT

    def read(p):
        with open(p, encoding='utf-8', errors='replace') as f:
            return f.read()

    def stems(*pats):
        return {os.path.basename(p).rsplit('.', 1)[0] for x in pats for p in glob.glob(os.path.join(root, *x.split('/')))}
    names = stems('tools/*.py', 'tools/probes/*.py', 'asm/lib/*', 'docs/*.md', 'docs/stages/*.md')
    mods = {m: read(os.path.join(root, 'nexclash', m + '.py')) for m in stems('nexclash/*.py')}
    users = collections.defaultdict(set)
    for m, t in mods.items():
        for a, b in re.findall(r'^\s*from (?:\.|nexclash)\s+import ([\w, ()]+)|^\s*(?:from|import) (?:\.|nexclash\.)(\w+)', t, re.M):
            for n in re.split(r'[,()\s]+', a or b):
                if n in mods and n != m:
                    users[n].add(m)
    docs = ' '.join(read(p) for d in SHOWN_DOCS for p in glob.glob(os.path.join(root, 'docs', *(d + '.md').split('/'))))
    named = {a or b for a, b in re.findall(r'\bnexclash[./](\w+)|`(\w+)(?:\.py|\.\w+\(\))`', docs)}
    names |= {m for m in mods if len(users[m]) >= 5 or m in named}
    for p, pat in (('tools/runner.py', r"add_parser\('([\w-]+)'"), ('docs/CHECKS.md', r'^## ([a-z]+)\b')):
        if os.path.isfile(os.path.join(root, p)):
            names |= set(re.findall(pat, read(os.path.join(root, p)), re.M))
    if os.path.isfile(os.path.join(root, 'nexclash.py')):
        m = re.search(r'^DEV\s*=\s*[\(\{\[]([^)\]}]*)', read(os.path.join(root, 'nexclash.py')), re.M)
        names |= set(re.findall(r"'(\w+)'", m.group(1))) if m else set()
    names -= {'__init__', 'README'}
    # ordinary words (a command or module called "build", "back", "name"): they count only when written as code
    words = {'analyse', 'back', 'build', 'check', 'common', 'engines', 'formats', 'identify', 'init', 'machine', 'marks', 'mode',
             'name', 'next', 'player', 'refs', 'report', 'search', 'session', 'sprites', 'status', 'stop', 'watch', 'dis',
             'records', 'record', 'load', 'preview', 'cost', 'scan', 'inspect', 'knowledge', 'recorder', 'runner', 'controls', 'dma', 'sk'}
    return names, words & names


def named_tools(text, vocab):
    """-> [(tool name, position)] the toolkit names a line holds (vocab: tool_names())."""
    names, words = vocab
    out = []
    for n in names:
        e = re.escape(n)
        if n in words:
            pat = r'(?:`|\bnexclash[./]|\btools/|\brunner\.py |\bnexclash\.py )%s(?![\w-])|(?<![\w-])%s(?=\.py\b)' % (e, e)
        else:
            pat = r'(?<![\w-])%s(?![\w-])' % e
        m = re.search(pat, text, 0 if n.isupper() or len(n) <= 3 or re.match(r'[AB]\d$', n) else re.I)
        if m:
            out.append((n, m.start()))
    return sorted(out, key=lambda x: x[1])


def fault_tool(text, vocab, trouble=False):
    """The tool a line says failed it: a toolkit name (or "toolkit", "shared command") and a fault word in one clause; a
    stage name alone is no tool. trouble: the line reports trouble by itself (Friction), so the name is enough. None."""
    for clause in re.split(r'[;]|(?<=\.)\s|\bwarning sign\b', text):
        m = SELF.search(clause)
        got = [n for n, _ in named_tools(clause, vocab) if not re.match(r'[AB]\d$', n)] + ([m.group(0).lower()] if m else [])
        if got and (trouble or FAULT.search(clause) and not CAUGHT.search(clause)):
            return got[0]
    return None


# something got through that should not have: always on the sheet, whatever its tag
FOOLED = re.compile(r'\bpass(?:es|ed)\b|\bcould not see (?:it|them|this|that)\b|\bplanted faults?\b', re.I)


def fooled_lines(notes):
    """notes: [(game, text)] -> the trouble lines of any tag that say a check let something through (FOOLED)."""
    out = []
    for game, text in notes:
        for sec in ('Friction', 'Lessons'):
            for item in _bullets(text, sec):
                key = item.split(':', 1)[0] if sec == 'Friction' else ''
                body = item[len(key) + 1:].strip() if key else item
                if (key and key not in TROUBLE_KEYS) or NOTHING.match(body) or not FOOLED.search(body):
                    continue
                if not key and not re.search(r'\bfail(?:ed)?\s*(?:\([^)]*\))?\s*:', body, re.I):
                    continue
                tags = TAG.findall(body)
                out.append(dict(id='%s#%s' % (game, _hid(item)), game=game, tag=tags[0][0] if tags else '-', sec=sec, key=key, text=body))
    return out


def review_lines(notes):
    """notes: [(game, text)] -> [dict(id, game, tag, sec, key, text)] the trouble lines tagged local or none."""
    out = []
    for game, text in notes:
        for sec in ('Friction', 'Lessons'):
            for item in _bullets(text, sec):
                key = item.split(':', 1)[0] if sec == 'Friction' else ''
                body = item[len(key) + 1:].strip() if key else item
                tags = TAG.findall(body)
                if not tags or tags[0][0] not in ('local', 'none') or NOTHING.match(body):
                    continue
                if key and key not in TROUBLE_KEYS or not key and re.match(r'(?:\[[^\]]*\]\s*)+worked\b', body, re.I):
                    continue
                if tags[0][0] == 'none' and len(body) < 90:
                    continue
                out.append(dict(id='%s#%s' % (game, _hid(item)), game=game, tag=tags[0][0], sec=sec, key=key, text=body))
    return out


def _words(text):
    text = re.sub(r'\[[^\]:]*:?', ' ', text.lower())
    return {re.sub(r'(?:ing|ed|es|s)$', '', w) for w in re.findall(r'[a-z][a-z-]{3,}', text) if w not in STOP} - {
        'fail', 'work', 'game', 'local', 'warn', 'sign', 'cost', 'fix', 'one', 'run', 'first', 'frame', 'figure', 'hook', 'sprite',
        'build', 'only', 'none', 'process', 'screen', 'byte', 'evidence'}


def groups(lines, floor=0.3):
    """The same trouble in 2+ games: lines whose rarer words overlap (weighted cosine >= floor, 4+ words shared) with the
    group's first line -> [[line, ...]], most games first."""
    words = [_words(x['text']) for x in lines]
    df = collections.Counter(w for s in words for w in s)
    wt = {w: math.log(1 + len(lines) / n) for w, n in df.items()}
    size = [math.sqrt(sum(wt[w] ** 2 for w in s)) or 1.0 for s in words]

    def sim(i, j):
        both = words[i] & words[j]
        return sum(wt[w] ** 2 for w in both) / (size[i] * size[j]) if len(both) >= 4 else 0.0
    near = {i: [j for j in range(len(lines)) if lines[j]['game'] != lines[i]['game'] and sim(i, j) >= floor]
            for i in range(len(lines))}
    out, used = [], set()
    for i in sorted(near, key=lambda i: (-len(near[i]), i)):
        g = [i] + [j for j in near[i] if j not in used]
        if i not in used and len({lines[j]['game'] for j in g}) > 1:
            used.update(g)
            out.append([lines[j] for j in g])
    return sorted(out, key=lambda g: (-len({x['game'] for x in g}), g[0]['id']))


def review_pick(notes, vocab, seed=1):
    """-> ([(why, line)], counts): the lines a reviewer reads: named (a toolkit tool and a fault), grouped (2+ games),
    and a random sample of the rest (10 %, at least 5)."""
    lines = review_lines(notes)
    why = {}
    for n, g in enumerate(groups(lines), 1):
        for x in g:
            why[x['id']] = 'G%d' % n
    grouped = len(why)
    named = 0
    for x in lines:
        t = fault_tool(x['text'], vocab, x['key'] in TROUBLE_KEYS)
        if not t and x['key'] in TROUBLE_KEYS[1:] and x['tag'] == 'local':
            t = x['key']                                   # a workaround or a command done by hand is the toolkit's gap
        if t:
            named += 1
            why[x['id']] = (why[x['id']] + ' ' if x['id'] in why else '') + t
    rest = [x for x in lines if x['id'] not in why]
    fooled = {x['id']: x for x in fooled_lines(notes)}
    mine = {x['id'] for x in lines}
    for k, x in fooled.items():
        why[k] = (why[k] + ' ' if k in why else '') + 'passed-wrong'
        if k not in mine:
            lines.append(x)
    rest = [x for x in rest if x['id'] not in why]
    take = min(len(rest), max(5, round(len(rest) / 10)))
    for x in random.Random(seed).sample(rest, take):
        why[x['id']] = 'sample'
    rank = lambda x: (0, int(why[x['id']].split()[0][1:])) if re.match(r'G\d', why[x['id']]) else (1 + (why[x['id']] == 'sample'), 0)
    got = sorted((x for x in lines if x['id'] in why), key=lambda x: (rank(x), x['game'], x['id']))
    return [(why[x['id']], x) for x in got], dict(lines=len(lines), named=named, grouped=grouped, sampled=take, fooled=len(fooled))


def _line_of(text, key, body):
    """The line of the notes where a bullet starts (1-based), 0 when not found."""
    want = ((key + ': ' if key else '') + body)[:40]
    lines = text.replace('\r\n', '\n').split('\n')
    for i, line in enumerate(lines):
        if line.startswith('- ') and ' '.join([line[2:].strip()] + [x.strip() for x in lines[i + 1:i + 4]]).startswith(want):
            return i + 1
    return 0


def review_sheet(picked, paths, seed, width=420, texts=None):
    """The sheet as text: comment lines (where the notes are), then id, game, tag, why, text, empty verdict."""
    head = ['# verdict: local | repair: <what to fix, 4+ words> | done in <tool or file> | duplicate of <id>  (docs/BATCH_REVIEW.md)',
            '# sample seed %d' % seed] + ['# notes\t%s\t%s' % kv for kv in sorted(paths.items())]
    rows_ = ['id\tgame\ttag\twhy\ttext\tverdict']
    for why, x in picked:
        t = ' '.join(((x['key'] + ': ' if x['key'] else '') + x['text']).split())
        if len(t) > width:                                  # a cut text says where the whole of it stands
            n = _line_of((texts or {}).get(x['game'], ''), x['key'], x['text'])
            more = '... [whole: %s notes%s]' % (x['game'], ' line %d' % n if n else '')
            t = t[:width - len(more)] + more
        rows_.append('\t'.join((x['id'], x['game'], x['tag'], why, t, '')))
    return '\n'.join(head + rows_) + '\n'


def sheet_rows(text):
    """-> ({game: notes path}, [(id, game, verdict)])"""
    paths, got = {}, []
    for line in text.lstrip('\ufeff').splitlines():
        c = line.split('\t')
        if c[0] == '# notes' and len(c) == 3:
            paths[c[1]] = c[2]
        elif len(c) >= 6 and '#' in c[0] and not line.startswith('#'):
            got.append((c[0], c[1], c[5].strip().strip('"').strip()))
    return paths, got


def verdicts(rows_):
    """-> ({id: (kind, text)}, [problems]); "duplicate of ID" takes that line's verdict."""
    out, dup, bad = {}, {}, []
    for k, _, v in rows_:
        if not v:
            continue
        m = re.match(r'(local\b|repair\s*:|done in\b|duplicate of\b|being fixed\b)\s*:?\s*(.*)$', v, re.I)
        kind = m.group(1).lower().rstrip(' :') if m else ''
        arg = ' '.join(m.group(2).replace('[', '(').replace(']', ')').split()) if m else ''
        if not m or (kind == 'repair' and len(arg.split()) < 4) or (kind in ('done in', 'duplicate of') and not arg):
            bad.append('%s: verdict not understood: %s' % (k, v))
        elif kind == 'duplicate of':
            dup[k] = arg.split()[0]
        else:
            out[k] = (kind, arg)
    for k, to in dup.items():
        seen = {k}
        while to in dup and to not in seen:
            seen.add(to)
            to = dup[to]
        if to in out:
            out[k] = out[to]
        else:
            bad.append('%s: duplicate of %s, which has no verdict' % (k, to))
    return out, bad


def retag(text, got, tool_ok):
    """One game's notes with the verdicts {id: (kind, text)} applied -> (new text, ids changed, ids not written).
    repair: the tag becomes [repair: ...] (its step and cost kept), the old reason follows the line; done in X:
    [tool X] when X resolves. Everything else stays byte for byte."""
    nl = '\r\n' if '\r\n' in text else '\n'
    lines = text.replace('\r\n', '\n').split('\n')
    spans, sec, cur = [], None, None
    for i, line in enumerate(lines):
        if line.startswith('## '):
            sec, cur = line[3:].strip(), None
        elif sec in ('Friction', 'Lessons') and line.startswith('- '):
            cur = [i, i + 1]
            spans.append(cur)
        elif cur and line.startswith('  ') and line.strip():
            cur[1] = i + 1
        else:
            cur = None
    done, left = [], []
    game_ids = {k.rsplit('#', 1)[1]: (k, v) for k, v in got.items()}
    for a, b in reversed(spans):
        item = ' '.join([lines[a][2:].strip()] + [x.strip() for x in lines[a + 1:b]])
        hit = game_ids.get(_hid(item))
        if not hit:
            continue
        k, (kind, arg) = hit
        if kind in ('local', 'being fixed'):                   # being fixed: the line stays until the cure is in
            done.append(k)
            continue
        block = '\n'.join(lines[a:b])
        m = re.search(r'\[(local|none)\b:?\s*([^\]]*)\]', block)
        more = ''
        if kind == 'done in' and not tool_ok(arg) and arg.split()[1:]:          # words after the tool's path: kept beside the tag
            first = arg.split()[0].rstrip(':,;')
            arg, more = first, ' ' + ' '.join(arg.split()[1:])
        if not m or (kind == 'done in' and not tool_ok(arg)):
            left.append(k)
            continue
        old = ' '.join(m.group(2).split())
        facts = FACTS_AT.match(old)
        if kind == 'repair':
            tag = '[repair: %s%s]' % (facts.group(0) if facts else '', arg)
        else:
            tag = '[tool %s]%s' % (arg, more)
        was = old[facts.end():] if facts else old
        lines[a:b] = (block[:m.start()] + tag + block[m.end():] + ' (was %s: %s)' % (m.group(1), was)).split('\n')
        done.append(k)
    return nl.join(lines), done, left


def review(rest):
    """`knowledge.py review` (module docstring)."""
    opt = lambda f: rest[rest.index(f) + 1] if f in rest and rest.index(f) + 1 < len(rest) else None
    if '--apply' in rest:
        with open(opt('--apply'), encoding='utf-8-sig') as f:
            paths, rows_ = sheet_rows(f.read())
        got, bad = verdicts(rows_)
        paths = {g: os.path.abspath(p) for g, p in paths.items()}     # before learncheck's context, which changes folder
        import learncheck
        ctx = learncheck._ctx()
        written, left = 0, []
        for game in sorted({k.split('#')[0] for k in got}):
            mine = {k: v for k, v in got.items() if k.split('#')[0] == game}
            p = paths.get(game) or os.path.join(ROOT, 'games', game + '.md')
            if not os.path.isfile(p):
                left += list(mine)
                continue
            with open(p, encoding='utf-8', newline='') as f:
                text = f.read()
            new, done, no = retag(text, mine, lambda a: learncheck._tool_ok(a, ctx))
            left += no + [k for k in mine if k not in done and k not in no]
            if new != text and '--dry-run' not in rest:
                try:
                    with open(p, 'w', encoding='utf-8', newline='') as f:
                        f.write(new)
                except OSError:
                    left += [k for k in done if mine[k][0] not in ('local', 'being fixed')]
                    continue
            written += sum(mine[k][0] not in ('local', 'being fixed') for k in done)
        for b in bad:
            print('BAD  ' + b)
        for k in sorted(left):
            print('LEFT %s  %s %s  (change by hand: notes not reached, line changed, or "done in" names no tool)' % ((k,) + got[k]))
        print('review --apply: %d verdicts, %d tags %s, %d left, %d not understood, %d rows without a verdict' % (
            len(got), written, 'would change' if '--dry-run' in rest else 'changed', len(left), len(bad),
            sum(not v for _, _, v in rows_)))
        return 1 if bad else 0
    paths = {}
    if '--notes' in rest:
        for p in rest[rest.index('--notes') + 1:]:
            if p.startswith('-'):
                break
            paths[os.path.basename(p)[:-3]] = os.path.abspath(p)
    for g in (opt('--games') or '').split(','):
        if g.strip():
            paths[g.strip()] = os.path.join(ROOT, 'games', g.strip() + '.md')
    if not paths or '--since' in rest:
        ref = opt('--since') or 'origin/main'
        out = []
        for a in (('diff', '--name-only', ref, '--', 'games/'), ('ls-files', '--others', '--exclude-standard', '--', 'games/')):
            r = subprocess.run(('git', '-C', ROOT) + a, capture_output=True, text=True)
            if r.returncode:
                sys.exit('review --since %s: %s' % (ref, r.stderr.strip()[:200]))
            out += r.stdout.split()
        paths.update({os.path.basename(p)[:-3]: os.path.join(ROOT, p) for p in out
                      if p.endswith('.md') and os.path.isfile(os.path.join(ROOT, p))})
    missing = sorted(p for p in paths.values() if not os.path.isfile(p))
    if missing or not paths:
        sys.exit('review: no notes %s' % (', '.join(missing) or 'in this selection'))
    seed = int(opt('--seed') or 1)
    notes = []
    for g, p in sorted(paths.items()):
        with open(p, encoding='utf-8') as f:
            notes.append((g, f.read()))
    picked, n = review_pick(notes, tool_names(), seed)
    sheet = review_sheet(picked, paths, seed, texts=dict(notes))
    out = opt('-o') or 'review_sheet.tsv'
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        f.write(sheet)
    print('%s: %d games, %d trouble lines tagged local/none; on the sheet %d (names toolkit code %d, repeats across games %d, '
          'sampled %d, seed %d, something passed that should not %d); %d characters' % (out, len(paths), n['lines'], len(picked), n['named'], n['grouped'],
                                                   n['sampled'], seed, n['fooled'], len(sheet)))
    return 0


def repair_groups(asked):
    """[(id, game, request)] -> [(request, [games], [ids])], the same request once, most games first."""
    by = {}
    for k, game, what in asked:
        what = FACTS_AT.sub('', what)
        g = by.setdefault(' '.join(what.lower().split()).rstrip('.'), (what, set(), []))
        g[1].add(game)
        g[2].append(k)
    return sorted(((w, sorted(g), ids) for w, g, ids in by.values()), key=lambda x: (-len(x[1]), x[2][0]))


def repairs(notes, costs, done=(), floor=3):
    """notes: [(game, notes text)]; costs: [docs/kb/cost dicts] -> ([(id, game, request)], [(stop, games, times)]), what is done left
    out. A stop's id is its name."""
    asked, met_by = [], {}
    for game, text in notes:
        for sec in ('Friction', 'Lessons'):
            for item in _bullets(text, sec):
                for kind, arg in TAG.findall(item):
                    if kind == 'repair':
                        k = '%s#%s' % (game, _hid(arg.strip()))
                        if k not in done:
                            asked.append((k, game, ' '.join(arg.split())))
    for c in costs:
        for x in c.get('stops', []):
            met_by.setdefault(x['stop'], {}).setdefault(c.get('game'), 0)
            met_by[x['stop']][c.get('game')] += x['n']
    often = [(s, len(g), sum(g.values())) for s, g in met_by.items() if len(g) >= floor and s not in done]
    return sorted(asked), sorted(often, key=lambda x: (-x[1], -x[2], x[0]))


def cost_problems():
    try:
        vocab = json.loads(_read('docs/kb/cost-causes.json'))['causes']
    except (OSError, ValueError, KeyError) as e:
        return ['docs/kb/cost-causes.json: %s' % e]
    out = []
    for x in cost_rows():
        where = '%s stage %s' % (x['_rel'], x.get('stage'))
        out += ['%s: cause %r not in docs/kb/cost-causes.json' % (where, c) for c in x.get('causes', []) if c not in vocab]
        if x.get('retries') and not [c for c in x.get('causes', []) if c != 'none']:
            out.append('%s: retries %s without a cause' % (where, x['retries']))
        out += ['%s: no %s' % (where, k) for k in ('stage', 'date') if not x.get(k)]
    return out


def cost_summary(rows):
    """(per game {game: [stages, hours, calls, rounds, units, retries]}, per cause {cause: [stages, retries, units]})."""
    games, by = {}, {}
    for x in rows:
        g = games.setdefault(x['game'], [0, 0.0, 0, 0, 0.0, 0])
        for i, v in enumerate((1, x.get('hours'), x.get('calls'), x.get('rounds'), x.get('units_total'), x.get('retries'))):
            g[i] += v or 0
        for c in x.get('causes') or ['none']:
            t = by.setdefault(c, [0, 0, 0.0])
            t[0] += 1
            t[1] += x.get('retries') or 0
            t[2] += x.get('units_total') or 0
    return games, by


def records():
    """(rel, record) per docs/records file; `_survey` = the kb entry's measured predicates, `_survey_src` its file."""
    out, kb = [], surveyed()
    for rel in _rels('docs/records/*.json'):
        r = json.loads(_read(rel))
        k = r.get('name') if r.get('name') in kb else os.path.splitext(r.get('doc') or '')[0]
        if k in kb:
            r['_survey_src'], r['_survey'] = kb[k]
        out.append((rel, r))
    return out


def surveyed():
    """-> {kb entry name: (its path, [measured predicate statements])} for docs/kb/games entries that hold any."""
    out = {}
    for rel in _rels(KBGAMES + '/*.json'):
        ps = json.loads(_read(rel)).get('predicates')
        if ps:
            out[os.path.basename(rel)[:-5]] = (rel, ps)
    return out


def cards():
    out = {}
    for rel in _rels('docs/techniques/*.md'):
        m = re.search(r'```json\n(.*?)\n```', _read(rel), re.S)
        if m and os.path.basename(rel) not in ('STANDARD.md', 'CHANGELOG.md'):
            meta = json.loads(m.group(1))
            out[meta['id']] = (rel, meta)
    return out


def predicates():
    return {k: v for k, v in json.loads(_read('docs/techniques/predicates.json')).items() if not k.startswith('_')}


def risks():
    return json.loads(_read(RISKS))['risks'] if os.path.exists(os.path.join(ROOT, RISKS)) else []


def shared(retired=False):
    """The shared lessons, by id; retired ones only on request."""
    out = [json.loads(_read(rel)) for rel in _rels(LESSONS + '/*.json')]
    return [x for x in out if retired or x.get('status') != 'retired']


def _games(x):
    return [e['game'] for e in x.get('evidence', []) if e.get('game', '').startswith('games/')]


def tagged(read=None):
    """{lesson id: the games/<game>.md files that tag it [kb lesson.<name>]}."""
    out = collections.defaultdict(set)
    for rel in _rels('games/*.md'):
        for i in KBTAG.findall((read or _read)(rel)):
            out[i].add(rel)
    return out


def met(x, tags):
    """The games that met a lesson: its evidence games and the notes that tag it."""
    return set(_games(x)) | set(tags.get(x.get('id'), ()))


def add_evidence(x, game, quote, text=None, shown='unknown', read=None):
    """Add games/<game>.md to a lesson's evidence -> (changed, message). The quote must be in that file."""
    rel = game if game.startswith(('games/', 'docs/')) else 'games/%s.md' % game
    q = ' '.join((quote or '').split())
    try:
        notes = ' '.join((read or _read)(rel).split())
    except (IOError, OSError):
        return False, 'no %s' % rel
    if len(q) < 20 or q not in notes:
        return False, 'the quote must be 20+ characters copied exactly from %s' % rel
    tag = 'tag the lesson in %s: [kb %s: what this game adds]' % (rel, x['id'])
    if rel in [e.get('game') for e in x.get('evidence', [])]:
        return False, '%s is already in the evidence of %s' % (rel, x['id'])
    if shown not in SHOWN:
        return False, '--shown: one of %s' % ', '.join(SHOWN)
    x.setdefault('evidence', []).append(dict(game=rel, text=(text or q)[:EVIDENCE_MAX], quote=q, shown_on=shown))
    return True, 'added; ' + tag


def strongest(x, notes, read=None):
    """A lesson's evidence as a reader needs it, one line each: its own items and the bullets of the notes that tag it ([kb ID] in
    "## Lessons", "## Lesson use" lines that found it wrong or no help). First what speaks against it, then what a machine showed,
    then the rest; one game's second item after every other game's first. notes: the games/<game>.md paths to read."""
    rows = []
    for e in x.get('evidence', []):
        rank = {'hardware': 1, 'jnext': 1, 'cspect': 1, 'mame': 1, 'simulator': 2}.get(e.get('shown_on'), 4)
        rows.append((rank, e['game'], e.get('shown_on'), e.get('text', '') + (' [%s]' % e['source'] if e.get('source') else '')))
    for rel in notes:
        t = (read or _read)(rel)
        for b in _bullets(t, 'Lessons'):
            if x['id'] in KBTAG.findall(b):
                m = re.search(r'\]\s*(failed|worked|process)\b', b)
                what = m.group(1) if m else 'noted'
                rows.append((0 if what == 'failed' else 3, rel, what, re.sub(r'^\[kb %s:?\s*([^\]]*)\]\s*' % re.escape(x['id']),
                                                                         lambda g: g.group(1) + '. ' if g.group(1) else '', b).replace(what + ': ', '', 1)))
        for b in _bullets(t, 'Lesson use'):
            m = LUSE.match(b)
            if m and m.group(1) == x['id'] and m.group(2) in ('corrected', 'no help'):
                rows.append((-1 if m.group(2) == 'corrected' else 0, rel, m.group(2), m.group(3)))
    seen, first, more = set(), [], []
    for r in sorted(rows, key=lambda r: r[0]):
        (more if r[1] in seen and r[0] > 0 else first).append(r)
        seen.add(r[1])
    return ['%s (%s): %s' % (os.path.basename(g).replace('.md', ''), what, ' '.join(s.split())[:EVIDENCE_MAX]) for _, g, what, s in first + more]


def duplicates(shared_rows, floor=0.6):
    """Pairs of lessons that hold `floor` of the smaller one's words (claim and search words) -> [(share, a, b)]."""
    toks = [(x, _tokens(x.get('claim', '') + ' ' + ' '.join(x.get('words', [])))) for x in shared_rows]
    where = collections.defaultdict(list)
    for i, (_, tk) in enumerate(toks):
        for w in tk:
            where[w].append(i)
    both = collections.Counter()
    for ids in where.values():
        if len(ids) <= 200:                                 # a word 200 lessons share tells no two of them apart
            for a in range(len(ids)):
                for b in range(a + 1, len(ids)):
                    both[ids[a], ids[b]] += 1
    out = []
    for (a, b), n in both.items():
        small = min(len(toks[a][1]), len(toks[b][1]))
        if small >= 4 and len(toks[a][1] & toks[b][1]) / float(small) >= floor:
            out.append((len(toks[a][1] & toks[b][1]) / float(small), toks[a][0], toks[b][0]))
    return sorted(out, key=lambda s: (-s[0], s[1]['id'], s[2]['id']))


def _hay(x):
    return ' '.join([x.get('id', ''), x.get('claim', ''), x.get('limit', ''), x.get('card') or ''] + x.get('words', [])
                    + [e.get('text', '') for e in x.get('evidence', [])]).lower()


def _line(x):
    return '%-44s %s: %s' % (x['id'], x.get('kind'), x.get('claim'))


def find(words, shared_rows, game_rows):
    """-> (shared lessons, games' lesson rows) that hold every word (case ignored)."""
    ws = [w.lower() for w in words]
    return ([x for x in shared_rows if all(w in _hay(x) for w in ws)],
            [r for r in game_rows if all(w in r['text'].lower() for w in ws)])


def covered(text, x):
    """Share of a lesson's own words (claim and search words) that the text holds: 0..1."""
    have = _tokens(x.get('claim', '') + ' ' + ' '.join(x.get('words', [])))
    return len(_tokens(text) & have) / float(len(have) or 1)


def resolves(ref):
    """An enforced_by reference: a file in the repository, or nexclash.<module>.<function> / tools.<module>.<function>
    whose module file defines that name."""
    if os.path.exists(os.path.join(ROOT, ref)):
        return True
    m = re.fullmatch(r'(nexclash|tools)\.(\w+)\.(\w+)', ref or '')
    rel = m and '%s/%s.py' % (m.group(1), m.group(2))
    return bool(m and os.path.exists(os.path.join(ROOT, rel))
                and re.search(r'^(def|class) %s\b|^%s\s*=' % (m.group(3), m.group(3)), _read(rel), re.M))


def _tokens(text):
    return {w for w in re.findall(r'[a-z0-9_]{3,}', text.lower()) if w not in STOP}


def alike(text, shared_rows, top=5):
    """-> [(share of words in common, lesson)]: the lessons most like the text. Before adding one, read these."""
    want = _tokens(text)
    out = []
    for x in shared_rows:
        have = _tokens(x.get('claim', '') + ' ' + ' '.join(x.get('words', [])))
        if want & have:
            out.append((len(want & have) / float(len(want | have)), x))
    return sorted(out, key=lambda s: (-s[0], s[1]['id']))[:top]


def game_facts(entry):
    """docs/kb/games/<game>.json or a survey.json -> {fact: value} in the FACTS vocabulary; a fact not measured is left out."""
    found = entry.get('findings') or {}                     # a survey.json keeps model and pacing under findings
    f, model, pacing = {}, (entry.get('model') or found.get('model') or '').lower(), entry.get('pacing') or found.get('pacing') or ''
    if entry.get('machine') in FACTS['machine']:
        f['machine'] = entry['machine']
    if 'interrupts' in pacing:
        f['interrupts'] = 'off' if pacing.startswith('no ') else 'on'
    for word, v in (('back buffer', 'back-buffer'), ('double-buffered', 'back-buffer'), ('cell copier', 'cell-copier'),
                    ('one routine', 'one-routine'), ('directly', 'direct')):
        if word in model:
            f['draw'] = v
            break
    m = entry.get('measured')
    if m:                                                   # the replay's counts (STANDARD 5) win over the model text
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from nexclash import surveypred
        mf = surveypred.facts(m)
        bb = mf.pop('back_buffer', None)
        if bb == 'yes':
            f['draw'] = 'back-buffer'
        elif bb == 'no' and f.get('draw') == 'back-buffer':
            del f['draw']
        f.update(mf)
    return f


def fits(lesson, facts):
    """A lesson fits unless the survey measured the opposite of one of its `facts` (not measured is not absent).
    draw 'one-routine' is "a copier, or the only plotter" (survey): it rules out no other draw value - it hid the
    back-buffer lessons from copier games (Jack the Nipper, Stormlord; 2026-12-03)."""
    return not any(k in facts and facts[k] != v and not (k == 'draw' and facts[k] == 'one-routine')
                   for k, v in (lesson.get('facts') or {}).items())


def briefing(facts, shared_rows, top=25, tags=None):
    """The lessons to read first for a game with these facts: most of its facts named, then best shown, then
    most games (evidence, and notes that tag it). -> (the first `top`, how many fit)."""
    ok = [x for x in shared_rows if fits(x, facts)]
    tags = tagged() if tags is None else tags
    ok.sort(key=lambda x: (-sum(facts.get(k) == v for k, v in (x.get('facts') or {}).items()),
                           -LEVELS.index(x.get('level')) if x.get('level') in LEVELS else 0,
                           -len(met(x, tags)), x['id']))
    return ok[:top], len(ok)


LEVEL_W, REVIEW_W = {'demonstrated': 1.0, 'observed': 0.5}, {'reviewed': 1.0, 'source-checked': 0.5}
USE_W = {'helped': 1.0, 'no help': -1.0, 'corrected': -0.5}


def lesson_uses(read=None):
    """{games/<game>.md: [(lesson id, outcome)]} from the notes' "## Lesson use" lines."""
    out = {}
    for rel in _rels('games/*.md'):
        got = [m.group(1, 2) for m in (LUSE.match(i) for i in _bullets((read or _read)(rel), 'Lesson use')) if m]
        if got:
            out[rel] = got
    return out


def rarity(kb):
    """kb {game: facts} -> {(fact, value): weight}: 1 + log2(games that measured the fact / games with that value)."""
    import math
    have = collections.Counter(kv for f in kb.values() for kv in f.items())
    n = collections.Counter(k for f in kb.values() for k in f)
    return {kv: 1 + math.log2(n[kv[0]] / float(c)) for kv, c in have.items()}


def rank(facts, shared_rows, tags, rare=None, near=(), uses=None, hide=None, top=10):
    """The shared lessons for a game, scored -> ([(score, parts, lesson)] best first, how many fit).
    parts: spec (each matched fact, rarer values weigh more; no `facts` = 0: being general earns nothing),
    games (log2(1 + games met)), level, review, prec (games met that are among `near`, the game's precedents;
    2 at most), use (per "## Lesson use" line: helped +1, no help -1, corrected -0.5). hide: a games/<g>.md
    left out of every count (eval: the game itself)."""
    import math
    tally = collections.defaultdict(float)
    for g, got in (uses or {}).items():
        for i, o in got:
            tally[i] += USE_W.get(o, 0.0) if g != hide else 0.0
    out = []
    for x in shared_rows:
        if not fits(x, facts):
            continue
        gs = met(x, tags) - {hide}
        p = dict(spec=sum((rare or {}).get((k, v), 1.0) for k, v in (x.get('facts') or {}).items() if facts.get(k) == v),
                 games=math.log2(1 + len(gs)), level=LEVEL_W.get(x.get('level'), 0.0),
                 review=REVIEW_W.get(x.get('review'), 0.0), prec=min(2.0, len(gs & set(near))), use=tally[x['id']])
        out.append((sum(p.values()), p, x))
    out.sort(key=lambda s: (-s[0], s[2]['id']))
    return out[:top], len(out)


def kb_facts():
    """{games/<game>.md: facts} for every docs/kb/games/<game>.json."""
    return {'games/%s.md' % os.path.basename(rel)[:-5]: game_facts(json.loads(_read(rel))) for rel in _rels('docs/kb/games/*.json')}


def precedent_docs(name, cs, top=5):
    """games/<doc>.md of a record's `top` precedents that agree on 2+ more predicates than they differ; () if no record."""
    recs = dict((r['name'], r) for _, r in records())
    if name not in recs:
        return ()
    vals = {k: v[0] for k, v in values(recs[name], cs).items()}
    pool = {n: {k: v[0] for k, v in values(r, cs).items()} for n, r in recs.items() if n != name}
    return {'games/' + (recs[g].get('doc') or g + '.md') for s, _, _, g in precedent(vals, pool, top) if s >= 2}


def rank_recall(shared_rows, kb, tags, uses, near=None, top=10):
    """Leave one game out: for each surveyed game hide its evidence, tags and lesson use, rank, and count the
    lessons it met that come back. -> Counter(pairs, fit (anywhere in the fit list), old (first `top` in
    briefing order), new (rank's first `top`), chance (expected if `top` were drawn from the fit list), and
    cross / cross_new: the pairs whose lesson another game also met, and how many of those rank finds)."""
    rare, r = rarity(kb), collections.Counter()
    for g, f in sorted(kb.items()):
        want = {x['id'] for x in shared_rows if g in met(x, tags)}
        if not want:
            continue
        hidden = {i: s - {g} for i, s in tags.items()}
        rows_h = [dict(x, evidence=[e for e in x.get('evidence', []) if e.get('game') != g]) for x in shared_rows]
        old = briefing(f, rows_h, 10 ** 6, hidden)[0]
        new = {s[2]['id'] for s in rank(f, rows_h, hidden, rare, (near or {}).get(g, ()), uses, g, top)[0]}
        fit = want & {x['id'] for x in old}
        cross = {x['id'] for x in rows_h if x['id'] in want and met(x, hidden) - {g}}
        r['pairs'] += len(want)
        r['fit'] += len(fit)
        r['old'] += len(want & {x['id'] for x in old[:top]})
        r['new'] += len(want & new)
        r['chance'] += len(fit) * min(1.0, top / float(max(1, len(old))))
        r['cross'] += len(cross)
        r['cross_new'] += len(cross & new)
    return r


def _norm(tok):
    tok = tok.lower().replace(',', '').lstrip('$#')
    return tok[2:] if tok.startswith('0x') else tok


def gate(x, read=None):
    """Addresses and numbers (4 hex digits, or 3+ decimal digits) in a lesson that its sources do not hold ->
    [(where, token)]. An evidence text is held to its own game's notes; the claim and limit to any of them and
    to the evidence. Notes / sessions evidence has no file to check. Mechanical: it cannot tell a wrong meaning."""
    read = read or _read
    notes, bad = {}, []
    for g in set(_games(x)):
        try:
            notes[g] = {_norm(m) for m in NUMBER.findall(read(g))}
        except (IOError, OSError):
            notes[g] = set()
    every = set().union(*notes.values()) if notes else set()
    for e in x.get('evidence', []):
        toks = {_norm(m) for m in NUMBER.findall(e.get('text', ''))}
        every |= toks
        if e.get('game') in notes:
            bad.extend((e['game'], tok) for tok in sorted(toks - notes[e['game']]))
    if notes:
        for k in ('claim', 'limit'):
            bad.extend((k, tok) for tok in sorted({_norm(m) for m in NUMBER.findall(x.get(k) or '')} - every))
    return bad


def trigger_recall(shared_rows, kb):
    """Do `facts` find the lessons again for the games that taught them? kb = {games/<g>.md: facts}.
    -> (pairs of lesson and evidence game that has measured facts, pairs where the lesson fits)."""
    n = hit = 0
    for x in shared_rows:
        if x.get('facts'):
            for g in set(_games(x)):
                if g in kb:
                    n, hit = n + 1, hit + fits(x, kb[g])
    return n, hit


def recurring(game_rows, shared_rows, floor=3):
    """Terms (addresses, identifiers, names) in the [local] lessons of `floor`+ game files that no shared lesson
    holds -> [(term, [docs])], most games first. A sweep list for a reader: a term is a lead, not a finding."""
    known = ' '.join(_hay(x) for x in shared_rows)
    where = collections.defaultdict(set)
    for r in game_rows:
        if any(t['kind'] == 'local' for t in r['tags']):
            for term in set(TERM.findall(re.sub(r'^\[[^\]]*\]', '', r['text']))):
                where[term].add(r['doc'])
    return sorted(((t, sorted(d)) for t, d in where.items() if len(d) >= floor and t.lower() not in known),
                  key=lambda x: (-len(x[1]), x[0]))


def stated(rec):
    """-> {predicate: value over its scopes}: one value, 'conflicted' when scopes disagree. A survey 'unknown' is
    "not measured": it neither counts nor hides a value an applied card implies."""
    seen = collections.defaultdict(set)
    for p in rec.get('predicates', []) + [x for x in rec.get('_survey', []) if _value(x.get('value')) in ('true', 'false')]:
        seen[p.get('predicate')].add(_value(p.get('value')))
    out = {}
    for k, vs in seen.items():
        known = vs & {'true', 'false'}
        out[k] = 'conflicted' if len(known) == 2 or 'conflicted' in vs else (known.pop() if known else 'unknown')
    return out


def implied(rec, cs):
    """-> {predicate: (value, [card ids])} from the cards the record applies."""
    why = collections.defaultdict(lambda: collections.defaultdict(list))
    for a in rec.get('techniques', []):
        if a.get('id') in cs:
            meta = cs[a['id']][1]
            for k, v in (('requires', 'true'), ('rejects', 'false')):
                for p in meta.get(k, []):
                    why[p][v].append(a['id'])
    return {p: ('conflicted' if len(v) == 2 else list(v)[0], sorted({c for x in v.values() for c in x}))
            for p, v in why.items()}


def values(rec, cs, with_implied=True):
    """-> {predicate: (value, 'stated' | 'implied')}; a stated value always wins."""
    out = {p: (v, 'implied') for p, (v, _) in implied(rec, cs).items()} if with_implied else {}
    out.update({p: (v, 'stated') for p, v in stated(rec).items()})
    return out


def rows():
    commit, dirty = _commit()
    cs, preds = cards(), predicates()
    yield dict(type='export', id='export', schema=SCHEMA, commit=commit, dirty=dirty,
               version=_read('VERSION').strip())
    docs = {}
    for rel, r in records():
        src = dict(path=rel, sha=_sha(rel))
        name = r['name']
        doc = 'games/' + (r.get('doc') or name + '.md')
        docs.setdefault(doc, []).append(name)
        snap = (r.get('inputs') or {}).get('snapshot') or {}
        yield dict(type='game', id=name, title=r.get('game'), engine=r.get('engine'), doc=doc,
                   reference=r.get('reference'), snapshot_md5=snap.get('md5'),
                   strategy=((r.get('rebuild') or {}).get('decisions') or {}).get('strategy'),
                   status={k: (r.get('status') or {}).get(k) for k in ('software', 'hardware', 'next')}, src=src)
        for a in r.get('techniques', []):
            yield dict(type='application', id='%s/%s' % (name, a.get('application')), game=name, card=a.get('id'),
                       revision=a.get('revision'), target=a.get('target'), src=src)
        for i, x in enumerate(r.get('results', [])):
            yield dict(type='result', id='%s/%s/%d' % (name, x.get('application'), i), game=name,
                       application=x.get('application'), check=x.get('check'), status=x.get('status'),
                       scope=x.get('scope'), evidence=x.get('evidence'), src=src)
        for i, p in enumerate(r.get('predicates', [])):
            yield dict(type='predicate_value', id='%s/%s/%d' % (name, p.get('predicate'), i), game=name,
                       predicate=p.get('predicate'), value=_value(p.get('value')), scope=p.get('scope'),
                       basis=p.get('basis'), source=p.get('source'), evidence=p.get('evidence'), src=src)
        for i, p in enumerate(r.get('_survey', [])):
            yield dict(type='predicate_value', id='%s/%s/survey%d' % (name, p.get('predicate'), i), game=name,
                       predicate=p.get('predicate'), value=_value(p.get('value')), scope=p.get('scope'),
                       basis=p.get('basis'), source=p.get('source'), evidence=None,
                       src=dict(path=r['_survey_src'], sha=_sha(r['_survey_src'])))
        for p, (v, why) in sorted(implied(r, cs).items()):
            if p not in stated(r):
                yield dict(type='predicate_implied', id='%s/%s' % (name, p), game=name, predicate=p, value=v,
                           cards=why, src=src)
    for cid, (rel, m) in sorted(cs.items()):
        yield dict(type='card', id=cid, kind=m.get('kind'), title=m.get('title'), question=m.get('question'),
                   lifecycle=m.get('lifecycle'), revision=m.get('revision'), requires=m.get('requires', []),
                   rejects=m.get('rejects', []), conflicts=m.get('conflicts', []), tags=m.get('tags', []),
                   src=dict(path=rel, sha=_sha(rel)))
    psrc = dict(path='docs/techniques/predicates.json', sha=_sha('docs/techniques/predicates.json'))
    for pid, p in sorted(preds.items()):
        yield dict(type='predicate', id=pid, means=p.get('means'), evaluation=p.get('evaluation'),
                   survey_field=p.get('survey_field'), probe=p.get('probe'), src=psrc)
    for rel in _rels('games/*.md'):
        text, src, stem = _read(rel), dict(path=rel, sha=_sha(rel)), os.path.basename(rel)[:-3]
        recs = docs.get(rel, [])
        for item in _bullets(text, 'Lessons'):
            yield dict(type='lesson', id='%s#%s' % (stem, _hid(item)), doc=rel, games=recs,
                       tags=[dict(kind=k, ref=a.strip()) for k, a in TAG.findall(item)],
                       evidence=[w for w in LEVELS if re.search(r'\b%s\b' % w, item)], text=item, src=src)
        for item in _bullets(text, 'Technique use'):
            m = USE.match(item)
            if m:
                yield dict(type='technique_use', id='%s#%s' % (stem, _hid(item)), doc=rel, games=recs,
                           ref=m.group(1), outcome=m.group(2), note=m.group(3), src=src)
        for item in _bullets(text, 'Lesson use'):
            m = LUSE.match(item)
            if m:
                yield dict(type='lesson_use', id='%s#%s' % (stem, _hid(item)), doc=rel, games=recs,
                           ref=m.group(1), outcome=m.group(2), note=m.group(3), src=src)
        for item in _bullets(text, 'Friction'):
            key, _, rest = item.partition(':')
            yield dict(type='friction', id='%s#%s' % (stem, _hid(item)), doc=rel, games=recs, key=key.strip(),
                       text=rest.strip(), src=src)
    rel = 'docs/LEARNINGS.md'
    src, sec = dict(path=rel, sha=_sha(rel)), None
    for block in re.split(r'\n(?=#{1,3} |- )', _read(rel)):
        h = re.match(r'#{1,3} (\S+)\s*(.*)', block)
        if h:
            sec = h.group(1) if re.match(r'\d', h.group(1)) else None
        elif block.startswith('- ') and sec:
            text = ' '.join(block[2:].split())
            yield dict(type='learning', id='L%s#%s' % (sec, _hid(text)), section=sec, text=text, src=src)
    rel = 'docs/BRIEFING.md'
    m = re.search(r'^### C2\..*?$(.*?)(?=^### )', _read(rel), re.M | re.S)
    src = dict(path=rel, sha=_sha(rel))
    seen = collections.Counter()
    for n, text in re.findall(r'^(\d+)\. (.*?)(?=^\d+\. |^\S|\Z)', m.group(1) if m else '', re.M | re.S):
        seen[n] += 1                                        # a number given twice: the later item is C2#N~2
        yield dict(type='backlog', id='C2#' + n + ('~%d' % seen[n] if seen[n] > 1 else ''), number=int(n),
                   text=' '.join(text.split()), src=src)
    if risks():
        src = dict(path=RISKS, sha=_sha(RISKS))
        for x in risks():
            yield dict(type='risk', src=src, **x)
    for rel in _rels(LESSONS + '/*.json'):
        yield dict(type='shared_lesson', src=dict(path=rel, sha=_sha(rel)), **json.loads(_read(rel)))
    yield from cost_export()


def cost_export():
    for x in sorted(cost_rows(), key=lambda x: (x['game'], x['date'], x['stage'], x.get('until') or '')):
        rel = x.pop('_rel')
        yield dict(type='cost', id='%s/%s/%s/%s' % (x['game'], x['stage'], x['date'], x.get('until') or ''),
                   src=dict(path=rel, sha=_sha(rel)), **x)


def export():
    return ''.join(json.dumps(r, sort_keys=True, ensure_ascii=False) + '\n' for r in rows())


def eligible(vals, cs, preds):
    """vals {predicate: value} -> [(card id, 'eligible' | 'excluded' | 'deferred', reason)] (STANDARD 5)."""
    out = []
    for cid, (_, m) in sorted(cs.items()):
        if not (m.get('requires') or m.get('rejects')):
            continue
        need = [(p, 'true') for p in m.get('requires', [])] + [(p, 'false') for p in m.get('rejects', [])]
        got = [(p, want, vals.get(p, 'unknown')) for p, want in need]
        wrong = [p for p, want, v in got if v in ('true', 'false') and v != want]
        open_ = [p for p, want, v in got if v not in ('true', 'false')]
        if wrong:
            out.append((cid, 'excluded', ', '.join('%s is %s' % (p, vals[p]) for p in wrong)))
        elif open_:
            out.append((cid, 'deferred', '; '.join('%s: %s' % (p, preds.get(p, {}).get('probe', '?')) for p in open_)))
        else:
            out.append((cid, 'eligible', 'every requires true, every rejects false'))
    return out


def eligible_advice(rows, top=3):
    """eligible()'s rows -> what to do when no card is eligible and some are deferred (deferred = a predicate is unknown for
    this game, not that the card does not fit). [] otherwise."""
    n = collections.Counter(s for _, s, _ in rows)
    if n['eligible'] or not n['deferred']:
        return []
    waits = collections.Counter()
    probe = {}
    for _, s, why in rows:
        if s == 'deferred':
            for part in why.split('; '):
                p, _, pr = part.partition(': ')
                waits[p] += 1
                probe[p] = pr
    lines = ['0 eligible, %d deferred, %d excluded: a deferred card waits on a predicate nobody has settled for this game; it '
             'is not ruled out. Do not stop, and do not choose a deferred card on trust:' % (n['deferred'], n['excluded'])]
    lines += ['  - %s (%d cards wait on it): %s' % (p, c, probe[p] or 'no probe named') for p, c in waits.most_common(top)]
    lines += ['  Settle these from the code (`runner.py dis`, `nexclash.py scan`), then name each card with the values and their '
              'evidence: `- Chosen: <card id> (<predicate> true: 0xADDR <instruction>)`. If none fits once they are settled: '
              '`- Chosen: none: <why>` (A1 accepts it). An unknown engine: feasibility first (docs/PLAYBOOK.md 3d).']
    return lines


def precedent(vals, pool, top=5):
    """vals {predicate: value}; pool {game: {predicate: value}} -> [(score, agree, differ, game)], best first.
    Only predicates known (true / false) on both sides count; unknown is never a match."""
    out = []
    for g, other in pool.items():
        both = [p for p in vals if vals[p] in ('true', 'false') and other.get(p) in ('true', 'false')]
        agree = sum(vals[p] == other[p] for p in both)
        if both:
            out.append((agree - (len(both) - agree), agree, len(both) - agree, g))
    return sorted(out, key=lambda x: (-x[0], -x[1], x[3]))[:top]


def applies(risk, vals):
    """A risk applies unless one of its `when` predicates is known false (not seen is not absent)."""
    return not any(vals.get(p) == 'false' for p in risk.get('when', []))


def evaluate(recs, cs, top=3):
    """Leave one out over records with STATED values and applied cards: are the game's patch cards among
    those its `top` precedents applied? -> (games scored, cards hit, cards wanted)."""
    data = {r['name']: (stated(r), {a['id'] for a in r.get('techniques', []) if a.get('id', '').startswith('patch.')})
            for _, r in recs if stated(r) and r.get('techniques')}
    n = hit = want = 0
    for g, (vals, used) in data.items():
        near = precedent(vals, {k: v[0] for k, v in data.items() if k != g}, top)
        if not near or not used:
            continue
        guess = set().union(*(data[x[3]][1] for x in near))
        n, hit, want = n + 1, hit + len(used & guess), want + len(used)
    return n, hit, want


def check():
    """-> list of FAIL strings (empty = PASS)."""
    fail, cs, preds = [], cards(), predicates()
    for rel, r in records():
        ps = r.get('predicates', [])
        if not isinstance(ps, list):
            fail.append('%s: predicates must be a list (tools/templates/predicates.json)' % rel)
            continue
        seen = set()
        for p in ps:
            where = '%s: predicate %s' % (rel, p.get('predicate'))
            if p.get('predicate') not in preds:
                fail.append('%s not in docs/techniques/predicates.json' % where)
            if _value(p.get('value')) not in VALUES:
                fail.append('%s: value %r (one of %s)' % (where, p.get('value'), ', '.join(VALUES)))
            if p.get('source') not in SOURCES:
                fail.append('%s: source %r (one of %s)' % (where, p.get('source'), ', '.join(SOURCES)))
            for k in ('scope', 'basis'):
                if not p.get(k):
                    fail.append('%s needs %s' % (where, k))
            if (p.get('predicate'), p.get('scope')) in seen:
                fail.append('%s: scope %r given twice' % (where, p.get('scope')))
            seen.add((p.get('predicate'), p.get('scope')))
            ev = (p.get('evidence') or '').split('#')[0]
            if ev and not ev.startswith('http') and not os.path.exists(os.path.join(ROOT, ev)):
                fail.append('%s: evidence file %s not found' % (where, ev))
    for rel, ps in surveyed().values():
        for p in ps if isinstance(ps, list) else [{}]:
            where = '%s: predicate %s' % (rel, p.get('predicate'))
            if preds.get(p.get('predicate'), {}).get('evaluation') != 'auto':
                fail.append('%s is not a measured (auto) predicate in docs/techniques/predicates.json' % where)
            if _value(p.get('value')) not in VALUES or p.get('source') != 'survey' or not p.get('scope') or not p.get('basis'):
                fail.append('%s: needs value (%s), source survey, scope and basis' % (where, ', '.join(VALUES)))
    ids = set()
    for x in risks():
        where = '%s: risk %s' % (RISKS, x.get('id'))
        if not re.fullmatch(r'risk\.[a-z0-9-]+', x.get('id') or '') or x['id'] in ids:
            fail.append('%s: id must be unique risk.<name>' % where)
        ids.add(x.get('id'))
        for k in ('title', 'source', 'cover'):
            if not x.get(k):
                fail.append('%s needs %s' % (where, k))
        for p in x.get('when', []):
            if p not in preds:
                fail.append('%s: when %r not in predicates.json' % (where, p))
        doc, _, phrase = (x.get('source') or '').partition('#')
        if doc and not os.path.exists(os.path.join(ROOT, doc)):
            fail.append('%s: source file %s not found' % (where, doc))
        elif phrase and phrase not in _read(doc):
            fail.append('%s: source text %r not in %s' % (where, phrase, doc))
    fail.extend(check_lessons(cs, preds))
    fail.extend(cost_problems())
    try:
        text = export()
        seen = collections.Counter((json.loads(l)['type'], json.loads(l)['id']) for l in text.splitlines())
        fail.extend('export: id %s/%s given %d times' % (t, i, n) for (t, i), n in sorted(seen.items()) if n > 1)
        if text != export():
            fail.append('export: two runs differ')
    except Exception as e:                                  # a malformed source file: say which stage
        fail.append('export failed: %s: %s' % (type(e).__name__, e))
    fail.extend(selfcheck())
    return fail


def check_lessons(cs, preds):
    fail, everyone = [], {}
    for rel in _rels(LESSONS + '/*.json'):
        try:
            everyone[rel] = json.loads(_read(rel))
        except ValueError as e:
            fail.append('%s: not JSON (%s)' % (rel, e))
    ids = {x.get('id') for x in everyone.values()}
    for rel, x in sorted(everyone.items()):
        def bad(msg):
            fail.append('%s: %s' % (rel, msg))
        if x.get('id') != 'lesson.' + os.path.basename(rel)[:-5] or not re.fullmatch(r'lesson\.[a-z0-9-]+', x.get('id') or ''):
            bad('id must be lesson.<file name>, lower case, digits and hyphens')
        for k, allowed in (('kind', TYPES), ('level', LEVELS), ('area', AREAS), ('review', REVIEW)):
            if x.get(k) not in allowed:
                bad('%s %r (one of %s)' % (k, x.get(k), ', '.join(allowed)))
        if not x.get('claim') or len(x['claim']) > CLAIM_MAX or len(x.get('limit') or '') > CLAIM_MAX:
            bad('needs claim; claim and limit at most %d characters each (one claim: split, or move detail to evidence)' % CLAIM_MAX)
        if not x.get('words') or not x.get('as_of'):
            bad('needs words and as_of (the VERSION it was written for)')
        ev = x.get('evidence') or []
        if not ev:
            bad('needs an evidence item')
        for e in ev:
            g = e.get('game') or ''
            doc = bool(re.fullmatch(r'docs/[\w./-]+\.md', g)) and '..' not in g and os.path.exists(os.path.join(ROOT, g))
            if doc and not e.get('quote'):
                bad('evidence %s: a docs file needs a quote' % g)
            if g not in ORIGINS and not doc and not (re.fullmatch(r'games/[\w.-]+\.md', g) and os.path.exists(os.path.join(ROOT, g))):
                bad('evidence game %r: a games/<game>.md file, a docs/<file>.md with a quote, or %s' % (g, ' | '.join(ORIGINS)))
            if g == 'hardware' or e.get('record') or e.get('test'):
                why = hw_evidence_problem(e) if g == 'hardware' else 'record / test belong to hardware evidence only'
                if why:
                    bad(why)
            if (g == 'reference') != bool(e.get('source')) or (g == 'reference' and len(e['source']) < 10):
                bad('evidence %r: reference evidence names its `source` (URL or title); other evidence has none' % g)
            if not e.get('text') or len(e['text']) > EVIDENCE_MAX:
                bad('evidence for %s needs text of at most %d characters' % (g, EVIDENCE_MAX))
            if e.get('quote') is not None:
                q = ' '.join(e['quote'].split())
                if g == 'reference':
                    if len(q) < 20:
                        bad('evidence for reference: quote must be 20+ characters of the source')
                elif len(q) < 20 or not os.path.exists(os.path.join(ROOT, g)) or q not in ' '.join(_read(g).split()):
                    bad('evidence for %s: quote must be 20+ characters copied exactly from that file: %r' % (g, q[:60]))
            if e.get('shown_on') not in SHOWN:
                bad('evidence for %s: shown_on %r (one of %s)' % (g, e.get('shown_on'), ', '.join(SHOWN)))
        if ev and all(e.get('game') == 'reference' for e in ev) and (x.get('level') != 'inferred' or x.get('review') == 'source-checked'):
            bad('only reference evidence: level inferred, review extracted or reviewed, until a game shows it')
        for k, v in (x.get('facts') or {}).items():
            if v not in FACTS.get(k, ()):
                bad('facts %s=%r (%s)' % (k, v, '; '.join('%s: %s' % (a, ' | '.join(b)) for a, b in sorted(FACTS.items()))))
        for q in x.get('when', []):
            if q not in preds:
                bad('when %r not in predicates.json' % q)
        if len(x.get('next_check') or '') > CLAIM_MAX:
            bad('next_check at most %d characters' % CLAIM_MAX)
        if x.get('card') and x['card'] not in cs:
            bad('no card %s' % x['card'])
        for ref in x.get('enforced_by', []):
            if not resolves(ref):
                bad('enforced_by %r: not a file, nor nexclash.<module>.<function> that exists' % ref)
        if x.get('status', 'active') not in ('active', 'retired'):
            bad('status %r (active | retired)' % x.get('status'))
        if x.get('superseded_by') and x['superseded_by'] not in ids:
            bad('superseded_by %s: no such lesson' % x['superseded_by'])
        if x.get('status') == 'retired' and not (x.get('superseded_by') or x.get('retired_why')):
            bad('a retired lesson needs superseded_by or retired_why')
        if x.get('review') in REVIEW[1:]:
            miss = gate(x)
            if miss:
                bad('review %s, but not in its sources: %s (correct it, or review "extracted")' % (
                    x['review'], ', '.join('%s in %s' % (tok, w) for w, tok in miss[:6])))
    return fail


def _cost_roundtrip():
    """stage_close's data file in a scratch tree: read back, exported, an unknown cause found."""
    import argparse
    import shutil
    import tempfile
    global ROOT
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import stage_close
    old, tmp, bad = ROOT, tempfile.mkdtemp(), []
    try:
        os.makedirs(os.path.join(tmp, 'docs', 'kb', 'cost'))
        shutil.copy(os.path.join(old, 'docs', 'kb', 'cost-causes.json'), os.path.join(tmp, 'docs', 'kb'))
        a = argparse.Namespace(stage='2', hours=1.5, calls=9, rounds=1, retries=1, cause=['pacing'])
        data = stage_close.add_cost(None, 'g', stage_close.cost_entry(a, '2026-01-02', {'m': [1, 0, 0, 2]}, 'T'))
        path = os.path.join(tmp, 'docs', 'kb', 'cost', 'g.json')
        for cause in ('pacing', 'bogus'):
            data['stages'][0]['causes'] = [cause]
            with open(path, 'w', encoding='utf-8') as f:
                json.dump(data, f)
            ROOT = tmp
            rows_, probs = list(cost_export()), cost_problems()
            ROOT = old
            if cause == 'pacing' and (probs or [(r['type'], r['id'], r['game'], r['units_total'], r['retries']) for r in rows_]
                                      != [('cost', 'g/2/2026-01-02/T', 'g', 11.0, 1)]):
                bad.append('selfcheck cost export: %s %s' % (probs, rows_))
            if cause == 'bogus' and not any('bogus' in x for x in probs):
                bad.append('selfcheck cost unknown cause not found: %s' % probs)
    finally:
        ROOT = old
        shutil.rmtree(tmp, ignore_errors=True)
    return bad


def lesson_named(name, rows):
    """The lesson called `name`, with or without `lesson.` in front."""
    by = {x['id']: x for x in rows}
    return by.get(name) or by.get('lesson.' + name)


def selfcheck():
    """The lookups on made-up values (no repository data)."""
    bad = []
    rows = [{'id': 'lesson.a-b'}]
    if [lesson_named(n, rows) for n in ('a-b', 'lesson.a-b', 'c', '')] != [rows[0], rows[0], None, None]:
        bad.append('selfcheck lesson_named')
    g, c = cost_summary([dict(game='a', hours=1.5, calls=10, rounds=1, units_total=100.0, retries=2, causes=['pacing']),
                         dict(game='a', hours=None, calls=5, rounds=0, units_total=None, retries=0, causes=[]),
                         dict(game='b', hours=1, calls=1, rounds=1, units_total=50.0, retries=1, causes=['pacing', 'environment'])])
    bad += _cost_roundtrip()
    if g != {'a': [2, 1.5, 15, 1, 100.0, 2], 'b': [1, 1, 1, 1, 50.0, 1]} or c != {
            'pacing': [2, 3, 150.0], 'none': [1, 0, 0.0], 'environment': [1, 1, 50.0]}:
        bad.append('selfcheck cost_summary: %s %s' % (g, c))
    said = '# g\n\n## Friction\n- retries: [repair: name the wrong key in the message] twice\n- scratch: [none: no script was written]\n'
    cost = [dict(game=x, stops=[dict(stage='B1', stop='look: item c', n=2)]) for x in ('a', 'b', 'c')] + [dict(game='a', stops=[dict(stage='B2', stop='x', n=9)])]
    asked, often = repairs([('a', said)], cost)
    if [x[1:] for x in asked] != [('a', 'name the wrong key in the message')] or often != [('look: item c', 3, 6)] \
            or repairs([('a', said)], cost, {asked[0][0]: 'done', 'look: item c': 'done'}) != ([], []):
        bad.append('selfcheck repairs: %s %s' % (asked, often))
    cs = {'patch.a': ('', dict(requires=['p.x'], rejects=['p.y'])), 'patch.b': ('', dict(requires=['p.z'], rejects=[]))}
    got = {c: s for c, s, _ in eligible({'p.x': 'true', 'p.y': 'false'}, cs, {})}
    if got != {'patch.a': 'eligible', 'patch.b': 'deferred'}:
        bad.append('selfcheck eligible: %s' % got)
    adv = eligible_advice(eligible({}, cs, {'p.x': {'probe': 'read the plotter'}}))
    if not adv or '0 eligible, 2 deferred' not in adv[0] or 'read the plotter' not in '\n'.join(adv) or 'Chosen: none' not in adv[-1] \
            or eligible_advice(eligible({'p.x': 'true', 'p.y': 'false'}, cs, {})):
        bad.append('selfcheck eligible advice (0 eligible, all deferred): %s' % adv)
    if {c: s for c, s, _ in eligible({'p.x': 'true', 'p.y': 'true', 'p.z': 'false'}, cs, {})} != {
            'patch.a': 'excluded', 'patch.b': 'excluded'}:
        bad.append('selfcheck excluded')
    near = precedent({'p.x': 'true', 'p.y': 'false', 'p.z': 'unknown'},
                     {'g1': {'p.x': 'true', 'p.y': 'false'}, 'g2': {'p.x': 'false', 'p.y': 'false'}, 'g3': {'p.z': 'true'}})
    if [x[3] for x in near] != ['g1', 'g2'] or near[0][:3] != (2, 2, 0):
        bad.append('selfcheck precedent: %s' % near)
    if stated({'predicates': [dict(predicate='p', value=True), dict(predicate='p', value='false')]}) != {'p': 'conflicted'} \
            or stated({'predicates': [dict(predicate='p', value=True)], '_survey': [dict(predicate='q', value=False),
                                                                                   dict(predicate='p', value='unknown')]}) != {
            'p': 'true', 'q': 'false'}:
        bad.append('selfcheck stated (record + survey)')
    sys.path.insert(0, ROOT)
    from nexclash import surveypred
    bad.extend(surveypred.selfcheck())
    if applies({'when': ['p.x']}, {'p.x': 'false'}) or not applies({'when': ['p.x']}, {}):
        bad.append('selfcheck applies')
    rec = {'docs/kb/hardware/b-1.json': {'run': {'tests': {'T1': {}}}}}
    hw = dict(game='hardware', record='docs/kb/hardware/b-1.json', test='T1', text='x', shown_on='hardware')
    if hw_evidence_problem(hw, rec.get) or not hw_evidence_problem(dict(hw, test='T2'), rec.get)             or not hw_evidence_problem(dict(hw, record='games/b.md'), rec.get)             or not hw_evidence_problem(dict(hw, shown_on='jnext'), rec.get)             or not hw_evidence_problem(dict(hw, record='docs/kb/hardware/none.json'), rec.get):
        bad.append('selfcheck hw_evidence_problem')
    sh = [dict(id='lesson.a', claim='NEXLOAD overwrites 5B00', words=['boot'], level='observed', facts={'machine': '128K'},
               evidence=[dict(game='games/g1.md', text='tail at 0x5B00, 1,234 bytes and 999 more'), dict(game='notes', text='7777')]),
          dict(id='lesson.b', claim='Pace windows hold the hook time', words=['pace'], level='demonstrated',
               evidence=[dict(game='games/g1.md', text='x'), dict(game='games/g2.md', text='y')])]
    gl = [dict(doc='games/g%d.md' % i, text='[local: here] NEXLOAD and frame_serial at 0xBD40', tags=[dict(kind='local')])
          for i in range(3)] + [dict(doc='games/g9.md', text='[card c] NEXLOAD frame_serial', tags=[dict(kind='card')])]
    a, b = find(['nexload', 'BOOT'], sh, gl)
    if [x['id'] for x in a] != ['lesson.a'] or b or len(find(['nexload'], sh, gl)[1]) != 4:
        bad.append('selfcheck find')
    if [x['id'] for _, x in alike('the pace window and the hook', sh)] != ['lesson.b']:
        bad.append('selfcheck near')
    kf = game_facts(dict(machine='48K', pacing='no interrupts', model='Back buffer, block copy to the screen'))
    if kf != {'machine': '48K', 'interrupts': 'off', 'draw': 'back-buffer'} or game_facts({}) != {} or game_facts(
            dict(machine='128K', findings=dict(pacing='interrupts on', model='several routines draw to the screen directly'))) != {
            'machine': '128K', 'interrupts': 'on', 'draw': 'direct'}:
        bad.append('selfcheck game_facts: %s' % kf)
    ms = dict(frames=2000, recordings=1, whole=True, interrupts_accepted=0, pace={}, wait_gaps={}, compose={'over': 50000},
              copies={'fresh': 30000, 'static': 10000}, same_source={'written': 36000})
    if game_facts(dict(model='one routine draws most pixels', measured=ms)) != {'draw': 'back-buffer', 'pace': 'cpu'} or \
            game_facts(dict(model='Back buffer', measured=dict(ms, same_source={}, copies={'static': 40000}))) != {
            'pace': 'cpu', 'xor': 'no'}:
        bad.append('selfcheck game_facts from the replay counts')
    if fits(sh[0], kf) or not fits(sh[0], {}) or [x['id'] for x in briefing({'machine': '128K'}, sh)[0]] != ['lesson.a', 'lesson.b'] \
            or briefing(kf, sh) != ([sh[1]], 1):
        bad.append('selfcheck fits / briefing')
    rk = [dict(id='lesson.m', level='observed', facts={'machine': '128K'}, evidence=[dict(game='games/g1.md')]),
          dict(id='lesson.n', level='observed', evidence=[dict(game='games/g1.md')]),
          dict(id='lesson.o', level='observed', facts={'machine': '48K'}, evidence=[dict(game='games/g2.md')])]
    rare = rarity({'a': {'machine': '128K'}, 'b': {'machine': '48K'}, 'c': {'machine': '48K'}, 'd': {'machine': '48K'}})
    got = lambda *a, **k: [(s[2]['id'], round(s[0], 2)) for s in rank({'machine': '128K'}, rk, {}, *a, **k)[0]]
    if got() != [('lesson.m', 2.5), ('lesson.n', 1.5)] or rank({'machine': '128K'}, rk, {})[1] != 2 \
            or got(rare) != [('lesson.m', 4.5), ('lesson.n', 1.5)] or got(hide='games/g1.md') != [('lesson.m', 1.5), ('lesson.n', 0.5)] \
            or got(near={'games/g1.md'})[1] != ('lesson.n', 2.5) \
            or got(uses={'games/g5.md': [('lesson.n', 'helped')] * 2, 'games/g6.md': [('lesson.m', 'no help')]}) != [
                ('lesson.n', 3.5), ('lesson.m', 1.5)] \
            or got(uses={'games/g5.md': [('lesson.n', 'helped')]}, hide='games/g5.md')[0][0] != 'lesson.m':
        bad.append('selfcheck rank (a lesson without facts must not outrank a matched one by being general): %s' % got())
    lu = lesson_uses(lambda rel: '## Lesson use\n- lesson.m: no help: too general\n- patch.a: used\n')
    if [m.group(1, 2) for m in map(LUSE.match, ('lesson.m: corrected: x', 'patch.a: used'))
            if m] != [('lesson.m', 'corrected')] or any(v != [('lesson.m', 'no help')] for v in lu.values()):
        bad.append('selfcheck lesson use')
    rr = rank_recall(rk, {'games/g1.md': {'machine': '128K'}, 'games/g2.md': {'machine': '128K'}}, {'lesson.m': {'games/g2.md'}}, {}, top=1)
    if (rr['pairs'], rr['fit'], rr['new'], rr['cross'], rr['cross_new']) != (4, 3, 2, 2, 2):
        bad.append('selfcheck rank_recall: %s' % dict(rr))
    if gate(sh[0], lambda g: 'the tail is at $5b00; 1234 bytes') != [('games/g1.md', '999')] or \
            gate(dict(sh[0], claim='at 6000'), lambda g: '5B00 1234 999') != [('claim', '6000')]:
        bad.append('selfcheck gate: %s' % gate(sh[0], lambda g: 'the tail is at $5b00; 1234 bytes'))
    if covered('NEXLOAD overwrites the boot at 5B00, they say', sh[0]) != 1.0 or covered('nothing alike', sh[0]) != 0 \
            or not resolves('tools.knowledge.resolves') or resolves('tools.knowledge.no_such') or resolves('nexclash.nope.x'):
        bad.append('selfcheck covered / resolves')
    tg = tagged(lambda rel: '- [kb lesson.b: here too] x') if _rels('games/*.md') else {'lesson.b': {'games/g3.md'}}
    notes = lambda rel: 'the tail  is at $5B00 and the loader moved it'
    if not met(sh[1], {'lesson.b': {'games/g3.md', 'games/g1.md'}}) == {'games/g1.md', 'games/g2.md', 'games/g3.md'} \
            or 'lesson.b' not in tg or 'lesson.a' in tg:
        bad.append('selfcheck tagged / met')
    one = json.loads(json.dumps(sh[0]))
    if add_evidence(one, 'g7', 'tail is at $5B00 and the loader', read=notes)[0] is not True or one['evidence'][-1]['game'] != 'games/g7.md' \
            or add_evidence(one, 'g7', 'tail is at $5B00 and the loader', read=notes)[0] \
            or add_evidence(one, 'g8', 'not in the notes at all, no', read=notes)[0] \
            or not add_evidence(dict(one, evidence=[{}] * 40), 'g8', 'tail is at $5B00 and the loader', read=notes)[0]:
        bad.append('selfcheck add_evidence')
    n9 = {'games/g8.md': '## Lessons\n- [kb lesson.a: at the title] worked: fine\n- [kb lesson.a] failed: it did not hold\n- [local: x] y\n'
                         '## Lesson use\n- lesson.a: corrected: the address\n- lesson.b: helped\n', 'games/g1.md': '## Lessons\n- [kb lesson.a] worked: z\n'}
    seen = strongest(dict(sh[0], id='lesson.a', evidence=[{'game': 'games/g1.md', 'shown_on': 'analysis', 'text': 'weak'},
                                                          {'game': 'games/g2.md', 'shown_on': 'hardware', 'text': 'strong'}]), list(n9), n9.get)
    if [s.split(':')[0] for s in seen] != ['g8 (corrected)', 'g8 (failed)', 'g2 (hardware)', 'g1 (worked)', 'g8 (worked)', 'g1 (analysis)']:
        bad.append('selfcheck strongest: %s' % seen)
    dup = duplicates(sh + [dict(id='lesson.c', claim='NEXLOAD overwrites 5B00 at boot', words=['printer'])])
    if [(a['id'], b['id']) for _, a, b in dup] != [('lesson.a', 'lesson.c')]:
        bad.append('selfcheck duplicates: %s' % [(a['id'], b['id']) for _, a, b in dup])
    if trigger_recall(sh, {'games/g1.md': {'machine': '128K'}}) != (1, 1) or trigger_recall(sh, {'games/g1.md': kf}) != (1, 0):
        bad.append('selfcheck trigger_recall')
    if [t for t, _ in recurring(gl, sh)] != ['0xBD40', 'frame_serial'] or recurring(gl, sh, 4):
        bad.append('selfcheck recurring: %s' % recurring(gl, sh))
    recs = [('', dict(name=n, predicates=[dict(predicate='p.x', value=v)], techniques=[dict(id=c)]))
            for n, v, c in (('a', True, 'patch.a'), ('b', True, 'patch.a'), ('c', False, 'patch.b'))]
    if evaluate(recs, cs, 1) != (3, 2, 3):
        bad.append('selfcheck evaluate: %s' % (evaluate(recs, cs, 1),))
    surv = [(x, dict(r, _survey=r.pop('predicates'))) for x, r in recs]    # the same values, measured by the survey
    if evaluate(surv, cs, 1) != (3, 2, 3):
        bad.append('selfcheck evaluate (survey values): %s' % (evaluate(surv, cs, 1),))
    return bad + review_selfcheck()


def review_selfcheck():
    """review: planted lines are flagged and grouped, a sample is taken, verdicts apply and group; released notes stay."""
    bad = []
    vocab = tool_names()
    for want in ('learncheck', 'codescan', 'hookdiff', 'precheck', 'rzx_census', 'B2'):
        if want not in vocab[0]:
            bad.append('review: the repository names no %s' % want)
    if named_tools('we build the back buffer', vocab) or not named_tools('`build` failed', vocab):
        bad.append('review: an ordinary word counts as a tool only when written as code')
    note = ('## Friction\n- retries: [local: at A0; cost 1 stop; codescan dropped the recording]\n'
            '- hand-rolled: [none: nothing was done by hand]\n## Lessons\n'
            '- [local: the lamp is three pixels wide in this game] failed: nothing to do with tools, the box was cut\n'
            '- [local: side-by-side picture sheet made by script] failed: a side-by-side picture sheet from simulator states\n'
            '  kept outside\n- [local: codescan role] worked: codescan showed the copier at once\n'
            '- [kb lesson.x] failed: codescan was wrong\n')
    other = ('## Lessons\n- [local: picture sheet scripted again] failed: a side-by-side picture sheet from simulator states\n'
             + ''.join('- [local: detail number %d of this game, nothing shared] failed: value %s\n' % (i, c * 5)
                       for i, c in enumerate('qwertyu')))
    notes = [('g1', note), ('g2', other)]
    picked, n = review_pick(notes, vocab, 3)
    why = {x['text'][:60]: w for w, x in picked}
    has = lambda part: [w for t, w in why.items() if part in t]
    if has('at A0') != ['codescan'] or len([w for _, x in picked for w in [x] if 'side-by-side' in x['text']]) != 2 \
            or n['grouped'] != 2 or n['sampled'] != 5 or [x for _, x in picked if 'showed the copier' in x['text']] \
            or review_pick(notes, vocab, 3)[0] != picked:
        bad.append('review: picked %s %s' % (n, sorted(why.items())))
    ids = {x['text'][:12]: x['id'] for _, x in picked}
    a, b = ids['[local: at A'], [x['id'] for _, x in picked if x['game'] == 'g2' and 'side-by' in x['text']][0]
    sheet = review_sheet(picked, {'g1': 'a', 'g2': 'b'}, 3)
    paths, rows_ = sheet_rows(sheet)
    rows_ = [(k, g, 'repair: keep the person recording' if k == a else 'duplicate of %s' % a if k == b else '') for k, g, _ in rows_]
    got, probs = verdicts(rows_)
    if probs or paths != {'g1': 'a', 'g2': 'b'} or got.get(b) != got.get(a):
        bad.append('review: verdicts %s %s' % (got, probs))
    if not verdicts([('g#1', 'g', 'repair: too short'), ('g#2', 'g', 'duplicate of g#9')])[1]:
        bad.append('review: a bad verdict is taken')
    new = []
    for game, text in notes:
        t, done, left = retag(text.replace('\n', '\r\n'), {k: v for k, v in got.items() if k.startswith(game + '#')}, lambda x: False)
        if len(done) != 1 or left or '\r\n' not in t or '\n' in t.replace('\r\n', ''):
            bad.append('review: retag %s %s %s' % (game, done, left))
        new.append((game, t.replace('\r\n', '\n')))
    if '- retries: [repair: at A0; cost 1 stop; keep the person recording] (was local: codescan dropped' not in new[0][1]:
        bad.append('review: the facts are lost: %s' % new[0][1])
    grouped = repair_groups(repairs(new, [])[0])
    if [(w, g) for w, g, _ in grouped] != [('keep the person recording', ['g1', 'g2'])]:
        bad.append('review: repairs not grouped: %s' % grouped)
    fool = ('## Friction\n- retries: [kb lesson.x] the verify passed a wrong build\n## Lessons\n'
            '- [tool tools/runner.py] failed: ' + 'a long story ' * 40 + 'and the look could not see it\n'
            '- [local: one game] worked: the planted faults caught it\n- [local: the box was wrong] failed: the box was cut\n')
    got_ = [(w, x) for w, x in review_pick([('g3', fool)], vocab, 3)[0] if 'passed-wrong' in w]
    cut = review_sheet(got_, {'g3': 'c'}, 3, texts={'g3': fool})
    if sorted(x['tag'] for _, x in got_) != ['kb', 'tool'] or '... [whole: g3 notes line 4]' not in cut \
            or max(len(r.split('\t')[4]) for r in cut.splitlines() if r.startswith('g3#')) > 420:
        bad.append('review: a line where something passed that should not have, or its cut: %s %s' % ([x['tag'] for _, x in got_], cut[-300:]))
    words, probs = verdicts([('g#1', 'g', 'done in tools/runner.py capture timing'), ('g#2', 'g', 'being fixed: in the look')])
    fixed = retag(note, {a: words['g#1']}, lambda x: x == 'tools/runner.py')
    if probs or words['g#2'] != ('being fixed', 'in the look') or fixed[1] != [a] or '[tool tools/runner.py] capture timing (was local:' not in fixed[0] \
            or retag(note, {a: words['g#2']}, bool)[:2] != (note, [a]):
        bad.append('review: "done in" with words behind the path, or "being fixed": %s %s %s' % (words, probs, fixed[1:]))
    if retag(note, {}, bool)[0] != note or retag(note, {a: ('local', '')}, bool)[0] != note:
        bad.append('review: notes without a repair verdict are changed')
    return bad


def _vals(argv, cs):
    """-> (label, {predicate: value}, {predicate: 'stated' | 'implied'})"""
    if argv[:1] == ['--values']:
        raw = json.load(open(argv[1], encoding='utf-8'))
        if isinstance(raw.get('predicates'), list) or 'inputs' in raw:     # a survey.json or a docs/kb/games entry
            raw = stated({'_survey': raw.get('predicates') or []})
        return argv[1], {k: _value(v) for k, v in raw.items()}, {k: 'stated' for k in raw}
    rec = dict((r['name'], r) for _, r in records()).get(argv[0] if argv else '')
    if rec is None and (argv[0] if argv else '') in surveyed():
        rec = {'name': argv[0], '_survey': surveyed()[argv[0]][1]}  # surveyed, no record yet
    if rec is None:
        sys.exit('no record or surveyed kb entry %r (or use --values FILE)' % (argv[0] if argv else ''))
    v = values(rec, cs)
    return rec['name'], {k: x[0] for k, x in v.items()}, {k: x[1] for k, x in v.items()}


def main(argv):
    cmd, rest = (argv[0] if argv else ''), argv[1:]
    if cmd == 'review':
        sys.stdout.reconfigure(encoding='utf-8')
        return review(rest)
    cs, preds = cards(), predicates()
    if cmd == 'export':
        text = export()
        if rest[:1] == ['-o']:
            with open(rest[1], 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
            print('%s: %d rows' % (rest[1], text.count('\n')))
        else:
            sys.stdout.reconfigure(encoding='utf-8', newline='\n')
            sys.stdout.write(text)
        return 0
    if cmd == 'check':
        bad = check()
        print('\n'.join(bad) or 'knowledge check OK')
        return 1 if bad else 0
    if cmd == 'coverage':
        recs = [r for _, r in records()]
        kinds = collections.Counter(r['type'] for r in rows())
        print('records %d: with techniques %d, with stated predicates %d (by hand %d, by survey %d; with a true / false '
              'value %d), with feasibility %d' % (
                  len(recs), sum(bool(r.get('techniques')) for r in recs), sum(bool(stated(r)) for r in recs),
                  sum(bool(r.get('predicates')) for r in recs), sum(bool(r.get('_survey')) for r in recs),
                  sum(any(v in ('true', 'false') for v in stated(r).values()) for r in recs),
                  sum(bool(r.get('feasibility')) for r in recs)))
        print('cards %d: %s' % (len(cs), ', '.join('%s %d' % kv for kv in sorted(
            collections.Counter(m['lifecycle'] for _, m in cs.values()).items()))))
        print('predicates %d: %s' % (len(preds), ', '.join('%s %d' % kv for kv in sorted(
            collections.Counter(p['evaluation'] for p in preds.values()).items()))))
        print('rows: ' + ', '.join('%s %d' % kv for kv in sorted(kinds.items())))
        sh, tags = shared(), tagged()
        print('shared lessons %d: %s; review: %s; met by 1 game %d, 2-4 %d, 5+ %d' % (
            len(sh), ', '.join('%s %d' % kv for kv in sorted(collections.Counter(x.get('area') for x in sh).items())),
            ', '.join('%s %d' % kv for kv in sorted(collections.Counter(x.get('review') for x in sh).items())),
            sum(len(met(x, tags)) <= 1 for x in sh), sum(2 <= len(met(x, tags)) <= 4 for x in sh),
            sum(len(met(x, tags)) >= 5 for x in sh)))
        if ROOT not in sys.path:
            sys.path.insert(0, ROOT)
        from nexclash import records as R           # recording grade (records.grade): who played the verified recordings
        mach = [r for r in recs if R.row_grade(r) == 'machine']   # the grade each record's STATUS line shows

        def runs(r, key):                           # a machine-played record whose replayed runs state pokes / cheats
            return any((i.get('machine_run') or {}).get(key) for i in R.replayed(r, R.row_variant(r)))
        print('records by grade: %s; of machine: %d with pokes, %d with cheats; deferred to a person %d' % (
            ', '.join('%s %d' % (g, sum(R.row_grade(r) == g for r in recs)) for g in reversed(R.GRADES)),
            sum(runs(r, 'pokes') for r in mach), sum(runs(r, 'cheats') for r in mach), sum(bool(r.get('defer')) for r in recs)))
        cr = cost_rows()
        print('cost data: %d stages of %d games (docs/kb/cost/; tools/stage_close.py writes them)%s' % (
            len(cr), len({x['game'] for x in cr}), '' if cr else ': none yet'))
        twice = sorted(r['number'] for r in rows() if r['type'] == 'backlog' and '~' in r['id'])
        if twice:
            print('WARN BRIEFING C2 numbers given twice (a [backlog C2 #N] tag cannot tell them apart): %s' % twice)
        return 0
    if cmd == 'repairs':
        asked, often = repairs([(os.path.basename(r)[:-3], _read(r)) for r in _rels('games/*.md')],
                               [json.loads(_read(r)) for r in _rels('docs/kb/cost/*.json')], repairs_done(),
                               int(rest[rest.index('-n') + 1]) if '-n' in rest else 3)
        grouped = repair_groups(asked)
        print('asked for in the notes, still open: %d lines, %d requests' % (len(asked), len(grouped)))
        for what, games, ids in grouped:
            print('  %3d game%s  %s\n             %s' % (len(games), ' ' if len(games) == 1 else 's', what, ' '.join(ids)))
        print('stops that held up several games: %d' % len(often))
        for s, games, n in often:
            print('  %3d games %4d times  %s' % (games, n, s))
        return 0
    if cmd == 'cost':
        rs = [x for x in cost_rows() if not rest or x['game'] == rest[0]]
        if not rs:
            print('no cost data%s yet: tools/stage_close.py writes docs/kb/cost/GAME.json at each stage close' % (
                ' for %s' % rest[0] if rest else ''))
            return 0
        g, c = cost_summary(rs)
        print('%-30s %6s %6s %6s %6s %12s %7s' % ('game', 'stages', 'hours', 'calls', 'rounds', 'cost units', 'retries'))
        for k, v in sorted(g.items()):
            print('%-30s %6d %6.1f %6d %6d %12.0f %7d' % ((k,) + tuple(v)))
        print('%-30s %6s %6s %6s %6s %12s %7s' % ('by cause', 'stages', '', '', '', 'cost units', 'retries'))
        for k, v in sorted(c.items(), key=lambda kv: (-kv[1][1], kv[0])):
            print('%-30s %6d %6s %6s %6s %12.0f %7d' % (k, v[0], '', '', '', v[2], v[1]))
        unmeasured = sum(x.get('units_total') is None for x in rs)
        if unmeasured:
            print('%d of %d stages have no token figures (cost units counted as 0)' % (unmeasured, len(rs)))
        return 0
    if cmd == 'eval':
        n, hit, want = evaluate(records(), cs)
        if n < 2:
            print('eval: %d games with stated predicates and applied cards - nothing to score yet' % n)
        else:
            print('eval: %d games, %d of %d patch cards found among the 3 nearest precedents (%.0f%%)' % (
                n, hit, want, 100.0 * hit / want))
        kb = {}
        for rel in _rels('docs/kb/games/*.json'):
            kb['games/%s.md' % os.path.basename(rel)[:-5]] = game_facts(json.loads(_read(rel)))
        n, hit = trigger_recall(shared(), kb)
        sizes = sorted(briefing(f, shared(), 10 ** 6)[1] for f in kb.values())
        print('lessons: %d shared; %d lesson/game pairs with `facts` and a survey, %d found again by --facts; '
              'lessons that fit a surveyed game: %s to %s' % (len(shared()), n, hit, sizes[0] if sizes else 0, sizes[-1] if sizes else 0))
        near = {g: precedent_docs(g[6:-3], cs) for g in kb}
        r = rank_recall(shared(), kb, tagged(), lesson_uses(), near)
        pc = lambda a, b: 100.0 * a / b if b else 0.0
        print('lessons ranked, leave one game out (its evidence, tags, lesson use hidden): %d lesson/game pairs, %d fit; '
              'in the first 10: ranked %d (%.1f%%), old order %d (%.1f%%), 10 drawn from the fit list %.1f (%.1f%%); '
              'lessons another game also met: %d, ranked first 10 %d (%.1f%%)' % (
                  r['pairs'], r['fit'], r['new'], pc(r['new'], r['pairs']), r['old'], pc(r['old'], r['pairs']),
                  r['chance'], pc(r['chance'], r['pairs']), r['cross'], r['cross_new'], pc(r['cross_new'], r['cross'])))
        return 0
    if cmd in ('lessons', 'near', 'gate', 'promote', 'stale', 'evidence', 'duplicates'):
        sys.stdout.reconfigure(encoding='utf-8')
    top = int(rest[rest.index('-n') + 1]) if '-n' in rest else None
    words = [w for i, w in enumerate(rest) if w != '-n' and (i == 0 or rest[i - 1] != '-n')]
    if cmd == 'lessons' and words[:1] == ['--show']:
        x = lesson_named(words[1] if len(words) > 1 else '', shared(True))
        if x is None:
            sys.exit('no shared lesson %r in %s' % (' '.join(words[1:]), LESSONS))
        if x.get('status') == 'retired':
            print('RETIRED: %s' % (x.get('superseded_by') or x.get('retired_why')))
        print('%s  [%s; %s; %s; %s; as of %s]\n  %s' % (x['id'], x['kind'], x['level'], x['area'], x['review'], x['as_of'], x['claim']))
        if x.get('limit'):
            print('  limit: %s' % x['limit'])
        for k in ('facts', 'when', 'enforced_by', 'card', 'next_check'):
            if x.get(k):
                print('  %s: %s' % (k, json.dumps(x[k]) if k not in ('card', 'next_check') else x[k]))
        rows_ = strongest(x, [g for g in _rels('games/*.md') if x['id'] in _read(g)])
        shown = rows_ if '--all' in words else rows_[:SHOW_ITEMS]
        for line in shown:
            print('  - ' + line)
        if len(rows_) > len(shown):
            print('  %d more (--all); met by %d games' % (len(rows_) - len(shown), len(met(x, tagged()))))
        return 0
    if cmd == 'evidence':
        opt = {rest[i]: rest[i + 1] for i in range(1, len(rest) - 1) if rest[i] in ('--game', '--quote', '--text', '--shown')}
        x = dict((x['id'], x) for x in shared(True)).get(rest[0] if rest else '')
        if x is None or '--game' not in opt or '--quote' not in opt:
            sys.exit('evidence ID --game GAME --quote "WORDS FROM ITS NOTES" [--text T] [--shown %s]' % ' | '.join(SHOWN))
        ok, msg = add_evidence(x, opt['--game'], opt['--quote'], opt.get('--text'), opt.get('--shown', 'unknown'))
        if ok:
            with open(os.path.join(ROOT, LESSONS, x['id'][7:] + '.json'), 'w', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps(x, indent=1, ensure_ascii=False) + '\n')
        print(msg)
        return 0 if ok else 1
    if cmd == 'duplicates':
        sh = shared()
        got = duplicates(sh, (top or 60) / 100.0)
        for score, a, b in got:
            print('%3.0f%%  %s\n      %s' % (100 * score, _line(a), _line(b)))
        print('%d pairs among %d lessons' % (len(got), len(sh)))
        return 0
    if cmd == 'lessons' and words[:1] == ['--facts']:
        name = ([w for w in words[1:] if w != '--all'] or [''])[0]
        path = name if os.path.exists(name) else os.path.join(ROOT, 'docs', 'kb', 'games', name + '.json')
        if not os.path.exists(path):
            sys.exit('lessons --facts GAME: no docs/kb/games/%s.json, and no such file' % name)
        entry = json.load(open(path, encoding='utf-8'))
        f, kb = game_facts(entry), kb_facts()
        near = precedent_docs(entry.get('game') or name, cs)
        got, n = rank(f, shared(), tagged(), rarity(kb), near, lesson_uses(), None, 10 ** 6 if '--all' in words else top or 10)
        print('%s: %s; %d precedents' % (name, ', '.join('%s %s' % kv for kv in sorted(f.items())) or 'no facts measured', len(near)))
        for score, p, x in got:
            print('%4.1f = %s  %s' % (score, ' '.join('%s %.1f' % (k[0], p[k]) for k in ('spec', 'games', 'level', 'review',
                                                                                     'prec', 'use')), _line(x)))
        print('%d of the %d that fit, best first (-n N, --all; lessons --show ID for the evidence). Score = s: facts matched '
              '(rarer weighs more) + g: log2(1+games met) + l: level + r: review + p: precedents that met it + u: lesson use'
              % (len(got), n))
        return 0
    if cmd == 'near':
        if not words:
            sys.exit('near WORD ...')
        for score, x in alike(' '.join(words), shared(), top or 5):
            print('%.2f  %s' % (score, _line(x)))
        return 0
    if cmd == 'gate':
        n = 0
        for x in shared():
            miss = gate(x)
            if miss:
                n += 1
                print('%-44s %-14s %s' % (x['id'], x.get('review'), ', '.join('%s (%s)' % (tok, os.path.basename(w)) for w, tok in miss)))
        print('%d of %d lessons hold a number their sources do not' % (n, len(shared())))
        return 0
    if cmd == 'promote':
        tags = tagged()
        for x in sorted(shared(), key=lambda x: (-len(met(x, tags)), x['id'])):
            if len(met(x, tags)) >= (top or 5) and not x.get('card') and not x.get('enforced_by'):
                print('%2d games  %s%s' % (len(met(x, tags)), _line(x),
                                           '\n          next check: ' + x['next_check'] if x.get('next_check') else ''))
        return 0
    if cmd == 'stale':
        now = _read('VERSION').strip()
        for x in shared():
            if x.get('area') == 'toolkit' and x.get('as_of') != now:
                print('as of %-8s %s' % (x.get('as_of'), _line(x)))
        return 0
    if cmd == 'lessons' and words[:1] not in (['--game'], ['--values']):
        top = top or 12
        if not words:
            sys.exit('lessons WORD ... | --show ID | --facts GAME | --game GAME | --values FILE')
        sh, own = find(words, shared(), [r for r in rows() if r['type'] == 'lesson'])
        for x in sh[:top]:
            print(_line(x))
        for r in own[:top]:
            print('%s  %s' % (r['doc'], r['text'][:300]))
        more = ' (first %d of each: -n N for more)' % top if max(len(own), len(sh)) > top else ''
        print("%d shared (lessons --show ID for one), %d in the games' notes%s" % (len(sh), len(own), more))
        return 0
    if cmd == 'recurring':
        floor = int(rest[rest.index('-n') + 1]) if '-n' in rest else 3
        for term, docs in recurring([r for r in rows() if r['type'] == 'lesson'], shared(), floor):
            print('%-24s %2d  %s' % (term, len(docs), ' '.join(os.path.basename(d)[:-3] for d in docs)))
        return 0
    if cmd == 'lessons':
        rest = rest[1:] if rest[0] == '--game' else rest
        cmd = 'lessons-for'
    if cmd in ('eligible', 'precedent', 'risks', 'lessons-for'):
        top = int(rest[rest.index('-n') + 1]) if '-n' in rest else 5
        name, vals, kind = _vals(rest, cs)
        print('%s: %d predicates known (%d stated, %d implied by applied cards)' % (
            name, sum(v in ('true', 'false') for v in vals.values()),
            sum(k == 'stated' for k in kind.values()), sum(k == 'implied' for k in kind.values())))
        if cmd == 'eligible':
            rows_ = eligible(vals, cs, preds)
            for cid, state, why in rows_:
                print('%-9s %-34s %s' % (state, cid, why))
            for line in eligible_advice(rows_):
                print(line)
        elif cmd == 'precedent':
            pool = {r['name']: {k: x[0] for k, x in values(r, cs).items()} for _, r in records() if r['name'] != name}
            used = {r['name']: sorted({a['id'] for a in r.get('techniques', []) if a.get('id')}) for _, r in records()}
            for score, agree, differ, g in precedent(vals, pool, top):
                print('%+3d  agree %d differ %d  %-28s %s' % (score, agree, differ, g, ', '.join(used[g])))
        elif cmd == 'lessons-for':
            sys.stdout.reconfigure(encoding='utf-8')
            for x in shared():
                if applies(x, vals):
                    unknown = [p for p in x.get('when', []) if vals.get(p) != 'true']
                    print('%s%s' % (_line(x), ' (not ruled out: %s)' % ', '.join(unknown) if unknown else ''))
        else:
            for x in risks():
                if applies(x, vals):
                    unknown = [p for p in x.get('when', []) if vals.get(p) != 'true']
                    print('%-28s %s%s\n    cover: %s' % (x['id'], x['title'],
                                                         ' (not ruled out: %s)' % ', '.join(unknown) if unknown else '', x['cover']))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
