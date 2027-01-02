#!/usr/bin/env python3
"""The learning loop's checkable part (docs/LEARNING.md): every lesson has a disposition that
resolves, technique use is recorded, kept probes are complete, new cards carry their evidence.

    python tools/learncheck.py            exit 0 = PASS, 1 = FAIL (doccheck runs check() too)
    python tools/learncheck.py --usage    per card / probe / shared lesson: in how many distinct games, how often
                                          it was used, helped, did not help, was corrected
    python tools/learncheck.py --selfcheck  the parser and counting rules on synthetic notes (CI)

Checks STRUCTURE, never technical truth. Scope (docs/LEARNING.md 6): games/<game>.md files with a
"## Lessons" section, and every game file a record names (docs/records "doc") that changed against
origin/main: it must have "## Lessons" + "## Technique use", and a lesson added or changed since the
merge base - or an explicit `- [none: <why>]` line ("no new findings"). Untouched old files are left
alone. Lessons and technique-use lines are "- " bullets (continuation lines indented); any other
line there fails, so nothing is silently skipped. Under CI ($CI set) a missing merge base fails
instead of skipping the changed-file checks. Kept probes: each is in selftest.py's PROBE_SMOKE
registry with a smoke-test function that tools_check runs (GPT6 review, 2026-10-27).
Not a game dependency (docs/records): changing it re-verifies nothing.
"""
import ast
import collections
import fnmatch
import glob
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TDIR = os.path.join(ROOT, 'docs', 'techniques')
PDIR = os.path.join(ROOT, 'tools', 'probes')
NOT_CARDS = {'STANDARD.md', 'CHANGELOG.md'}
USE = ('used', 'helped', 'no help', 'corrected')
PROBE_FIELDS = ('Invocation:', 'Limits:', 'Origin:', 'Smoke test:')
FRICTION_KEYS = ('reuse', 'retries', 'environment', 'hand-rolled', 'scratch')     # docs/LEARNING.md 2b
# shared modules a [local] lesson may not name. survey / preview / records are English words too ("the survey's table"):
# they count only when written as a name: in backticks, as nexclash.X / nexclash/X / tools/X, or X.py / X.attr
SHARED = re.compile(r'\b(simpool|z80tonex|nextboot|selftest|learncheck|doccheck|memscan|snapinfo|isrinfo|drawcost|simrun|'
                    r'userflow|build\.py|sprites\.py|engines\.py)\b|(?:(?<![\w.])|(?<=nexclash\.))(rzx)\b'
                    r'|(?:`|\bnexclash[./]|\btools/)(survey|preview|records)\b'
                    r'|\b(survey|preview|records)(?=\.py\b|\.(?!md\b|json\b|png\b)[a-z_]\w*|`)')


def shared_name(text):
    """The shared module a lesson's text names, or None."""
    m = SHARED.search(text)
    return next(g for g in m.groups() if g) if m else None
TAG = re.compile(r'\[(card|doc|tool|backlog|probe|kb|local|deferred|repair|none)\b([^\]]*)\]')
KB = os.path.join(ROOT, 'docs', 'kb', 'lessons')       # one file per shared lesson
ALIKE = 0.5         # a new [local] lesson holding this share of a shared lesson's words gets a notice (not a failure:
#                     measured 2026-11-23 on 347 retagged and 384 local bullets: 26% of the first, 3% of the second)


def rediscovered(item, shared_rows):
    """A [local] lesson that reads like a shared one -> (lesson id, share of its words) or None."""
    import knowledge
    if not item.startswith('[local'):
        return None
    best = max(((knowledge.covered(item, x), x['id']) for x in shared_rows), default=(0, ''))
    return (best[1], best[0]) if best[0] >= ALIKE else None

# docs/LEARNING_CAPTURE.md: rules for games added after this cut-off (record "order" >= LEARN_RULES_FROM; older games are
# grandfathered). Measured 2026-12-13: the eleven games merged 2026-12-11..13 (orders 403-428) are all below it.
LEARN_RULES_FROM = 429
LEAD = re.compile(r'^(?:\[[^\]]*\]\s*)+(failed|worked|process)\b\s*:?', re.I)
EMPTY_LOCAL = {'this game only', 'only this game', 'game specific', 'specific to this game', 'this game', 'na', 'n a',
               'none', 'nothing', 'local', 'only here', 'specific', 'not reusable', 'not general'}
LOCAL_MIN = 25      # characters of reason a [local: ...] needs after the cut-off
EDITION = re.compile(r'_ed[0-9a-f]{8}$')


# printed with a refusal of the form: every section filled in, as the checks accept it (selfcheck proves that)
EXAMPLE = """## Lessons
- [local: at B1 verify; cost 2 runs; this game keeps its lives in the byte the first hook used] failed: the first hook's latch
- [local: the room table is copied once per room, so one hook there is enough] worked: one hook in place of nine

## Friction
- reuse: [none: the hooks fit this game's own drawing only]
- retries: [local: at B1 verify; cost 2 runs; the latch above] and [repair: the assembler's message should name the include order] 3 assemblies
- environment: [none: nothing had to be worked round]
- hand-rolled: [none: every step had its command]
- scratch: [none: two throw-away scripts, dropped]

## Technique use
- patch.restore-speed: used

## Lesson use
- lesson.negative-control-must-reach-path: helped
"""
FORM = re.compile(r'games/[\w-]+\.md: .*(lesson|friction|technique use|marker|disposition|[Rr]etries)', re.I)


def example(problems):
    """The filled-in example's lines when a problem is one of the form of a game's notes, else none"""
    return ['How it looks when it is right:'] + ['    ' + x for x in EXAMPLE.splitlines() if x] if any(FORM.match(x) for x in problems) else []


def example_selfcheck():
    bad = ['learncheck.EXAMPLE is refused: ' + x for x in notes_check('games/zed.md', EXAMPLE) + game_rules(
        'games/zed.md', EXAMPLE, cards(), {'stages': [], 'stops': [dict(stage='B1', stop='verify', n=2)]})[0] + fact_problems('games/zed.md', EXAMPLE)]
    broken = notes_check('games/zed.md', EXAMPLE.replace('- scratch: [none', '- scratch: none'))
    if not broken or len(example(broken)) < 10 or example(['docs/x.md: too long']):
        bad.append('learncheck: the example does not come with a refusal: %r' % broken)
    return bad


def lesson_kind(item):
    """'failed' | 'worked' | 'process' when the bullet has that marker right after its tags, else None."""
    m = LEAD.match(item)
    return m.group(1).lower() if m else None


def local_reason_problem(arg):
    r = re.sub(r'[^a-z0-9 ]+', ' ', arg.lower()).strip()
    r = ' '.join(r.split())
    if len(arg.lstrip(': ')) < LOCAL_MIN or r in EMPTY_LOCAL:
        return '[local%s] is not a reason of substance (>= %d characters saying what is true of this game only)' % (
            arg[:40], LOCAL_MIN)
    return None


def game_rules(rel, t, cs, cost=None, kb=None, check_kb=False, verified=True):
    """docs/LEARNING_CAPTURE.md rules of one game added after the cut-off -> (problems, warnings).
    t: the notes text; cost: docs/kb/cost/<game>.json as a dict or None; kb: docs/kb/games/<game>.json as a dict
    or None (checked only with check_kb)."""
    bad, warn = [], []
    lessons = _section(t, 'Lessons') or []
    kinds = [lesson_kind(x) for x in lessons]
    for i, (x, k) in enumerate(zip(lessons, kinds), 1):
        if k is None:
            bad.append('%s: lesson %d has no marker "failed:", "worked:" or "process:" after its tag: %s' % (rel, i, x[:60]))
    for want, what in (('failed', 'an approach, design, probe or estimate that did not work'),
                       ('worked', 'a technique, probe or shortcut that worked')):
        if want not in kinds:
            bad.append('%s: no "%s:" lesson (%s; nothing this stage: "- [none: <why>] %s: -")' % (rel, want, what, want))
    stages = (cost or {}).get('stages', [])
    retries = sum(e.get('retries') or 0 for e in stages)
    causes = sorted({c for e in stages for c in e.get('causes', []) if c != 'none'})
    if retries and not any(k == 'failed' and not x.startswith('[none') for x, k in zip(lessons, kinds)):
        bad.append('%s: the cost log records %d retries (%s) but no "failed:" lesson says what failed' % (rel, retries, ', '.join(causes)))
    fr = {m.group(1): m.group(2) for m in (re.match(r'([\w-]+):\s*(.*)', x) for x in _section(t, 'Friction') or []) if m}
    if retries:
        if fr.get('retries', '[none').startswith('[none'):
            bad.append('%s: the cost log records %d retries but Friction "retries" is [none]' % (rel, retries))
        pool = ' '.join([fr.get('retries', '')] + [x for x, k in zip(lessons, kinds) if k == 'failed'])
        for c in causes:
            if c not in pool:
                bad.append('%s: cost cause "%s" appears in no Friction "retries" line or "failed:" lesson' % (rel, c))
    held = (cost or {}).get('stops', [])
    if held and 'retries' in fr and fr['retries'].startswith('[none'):
        import stoplog
        bad.append('%s: Friction "retries" is [none], but the run was stopped %d time(s): %s. Say which were the game\'s own ("[local: ...]") and '
                   'which the toolkit caused or should have said sooner ("[repair: <what to fix>]")' % (rel, sum(x['n'] for x in held), stoplog.words(held)))
    if {'design-change', 'wrong-hook-site'} & set(causes) and not _section(t, 'Design changes'):
        bad.append('%s: the cost log records %s: add "## Design changes" (what changed, why, the earlier warning sign)'
                   % (rel, ' / '.join(sorted({'design-change', 'wrong-hook-site'} & set(causes)))))
    for x in lessons:
        for kind, arg in TAG.findall(x[:400]):
            p = local_reason_problem(arg) if kind == 'local' else None
            if p:
                bad.append('%s: lesson "%s": %s' % (rel, x[:40], p))
    if lessons and all(k in ('local', 'none') for x in lessons for k, _ in TAG.findall(x[:400])[:1]):
        warn.append('%s: every lesson is [local] or [none]: a reviewer should look (is nothing reusable?)' % rel)
    failed_cards = {m.group(1) for x, k in zip(lessons, kinds) if k == 'failed' for m in re.finditer(r'\[card ([\w.-]+)\s', x)}
    for item in _section(t, 'Technique use') or []:
        m = re.match(r'([\w./-]+):\s*(no help|corrected)\b', item)
        if m and m.group(1) in cs and m.group(1) not in failed_cards:
            bad.append('%s: technique use "%s: %s" needs a "failed:" lesson tagged [card %s §Did not work when] '
                       '(the card shows the failure to the next game)' % (rel, m.group(1), m.group(2), m.group(1)))
    if check_kb:
        if kb is None:
            bad.append('%s: no docs/kb/games/<game>.json (stage_close --survey DIR, or python -m nexclash.kb add DIR --game G)' % rel)
        elif verified and str(kb.get('outcome', '')).lower().startswith('analysed'):
            bad.append('%s: docs/kb/games entry still says outcome "analysed" on a verified record: update it (kb add --game G)' % rel)
    return bad, warn


def rules_apply(rec):
    """True when the learning rules cover this record: order >= LEARN_RULES_FROM, or no `order` at all (a contributor
    leaves it out; a record without one is a new game, never an exempt one)."""
    o = rec.get('order')
    return o is None or o >= LEARN_RULES_FROM


def new_game_records():
    """-> [(name, record)] of records added after the cut-off (editions of a base game excluded)."""
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json'))):
        r = json.load(open(p, encoding='utf-8'))
        n = os.path.basename(p)[:-5]
        if rules_apply(r) and not EDITION.search(n):
            out.append((n, r))
    return out


def _json(path):
    return json.load(open(path, encoding='utf-8')) if os.path.isfile(path) else None


def post_cutoff_problems(cs, cut=None):
    """The game_rules of every record after the cut-off -> (problems, warnings). cut: another order (measuring)."""
    global LEARN_RULES_FROM
    old, bad, warn = LEARN_RULES_FROM, [], []
    LEARN_RULES_FROM = old if cut is None else cut
    try:
        recs = new_game_records()
    finally:
        LEARN_RULES_FROM = old
    late = alpha_docs()
    for n, r in recs:
        g = os.path.join(ROOT, 'games', r.get('doc', n + '.md'))
        if not os.path.isfile(g) or 'games/' + os.path.basename(g) in late:
            continue
        b, w = game_rules('games/' + os.path.basename(g), open(g, encoding='utf-8').read(), cs,
                          _json(os.path.join(ROOT, 'docs', 'kb', 'cost', n + '.json')),
                          _json(os.path.join(ROOT, 'docs', 'kb', 'games', n + '.json')), True, bool(r.get('verified')))
        bad += b
        warn += w
    return bad, warn


def cards():
    """-> {id: (meta dict, [headings], text)}"""
    out = {}
    for p in sorted(glob.glob(os.path.join(TDIR, '*.md'))):
        if os.path.basename(p) in NOT_CARDS:
            continue
        t = open(p, encoding='utf-8').read()
        m = re.search(r'```json\s*(\{.*?\})\s*```', t, re.S)
        meta = json.loads(m.group(1)) if m else {}
        heads = [h.strip('# ').strip() for h in re.findall(r'^#{1,4} .+$', t, re.M)]
        out[os.path.splitext(os.path.basename(p))[0]] = (meta, heads, t)
    return out


def probes():
    """-> {file name: (docstring fields present, listed in README)}"""
    readme = open(os.path.join(PDIR, 'README.md'), encoding='utf-8').read() if os.path.exists(os.path.join(PDIR, 'README.md')) else ''
    out = {}
    for p in sorted(glob.glob(os.path.join(PDIR, '*.py'))):
        n = os.path.basename(p)
        t = open(p, encoding='utf-8').read()
        out[n] = ([f for f in PROBE_FIELDS if f not in t], ('| %s |' % n) in readme)
    return out


def _ctx():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import doccheck
    os.chdir(ROOT)
    heads, c2 = doccheck.headings()
    return {'heads': heads, 'c2': c2, 'mods': doccheck.module_names(), 'cli': doccheck.cli_flags(),
            'has_section': doccheck.has_section}


def _section(text, title, stray=None):
    """Items of the '## title' section: "- " bullets with their indented continuation lines joined.
    stray (a list): every other non-blank line is appended to it (unrecognised formatting)."""
    m = re.search(r'^## %s\s*$(.*?)(?=^## |\Z)' % re.escape(title), text, re.M | re.S)
    if not m:
        return None
    items, cur = [], None
    for line in m.group(1).splitlines():
        if line.startswith('- '):
            cur = [line[2:].strip()]
            items.append(cur)
        elif cur is not None and line.startswith('  ') and line.strip():
            cur.append(line.strip())
        elif not line.strip():
            cur = None
        elif stray is not None:
            stray.append(line.strip())
    return [' '.join(x) for x in items]


def _tool_ok(ref, ctx):
    ref = ref.strip().strip('`')
    m = re.match(r'(?:python3? )?nexclash\.py ([a-z]+)', ref)
    if m:
        return m.group(1) in ctx['cli']
    m = re.match(r'(?:python3? -m )?nexclash\.([a-z_0-9]+)$', ref)
    if m:
        return m.group(1) in ctx['mods']
    m = re.match(r'([a-z_0-9]+)\.([A-Za-z_][A-Za-z_0-9]*)(\(\))?$', ref)
    if m and m.group(1) in ctx['mods']:
        return m.group(2) in ctx['mods'][m.group(1)]
    return os.path.exists(os.path.join(ROOT, ref))


NOT_WHEN = 'Did not work when'         # a failure's lesson file is written for the card; the card itself may have no such section


def _check_tag(kind, arg, game_text, cs, ps, ctx):
    """-> problem text or None"""
    arg = arg.strip()
    if kind == 'card' and re.match(r'lesson\.[\w-]+(\s*:|$)', arg):
        return _check_tag('kb', arg, game_text, cs, ps, ctx)       # a shared lesson named as a card (seen in bulk notes)
    if kind == 'card':
        m = re.match(r'([\w.-]+)\s+§\s*(.+)$', arg)
        if not m:
            return 'card tag needs "[card <id> §<section>]" (a shared lesson is "[kb lesson.<id>]")'
        cid, sec = m.groups()
        if cid not in cs:
            return 'no card %s' % cid
        if sec.strip() != NOT_WHEN and not any(h.lower().startswith(sec.strip().lower()) for h in cs[cid][1]):
            return 'card %s has no section "%s"' % (cid, sec)
    elif kind == 'doc':
        m = re.match(r'(PLAYBOOK|LEARNINGS|BRIEFING|TECHNIQUES)\s+(.+)$', arg)
        if m:
            doc, sec = m.groups()
            n = re.match(r'C2 #(\d+)', sec)
            if n:
                return None if int(n.group(1)) in ctx['c2'] else 'no BRIEFING C2 #%s' % n.group(1)
            return None if ctx['has_section'](ctx['heads'], doc, sec.split()[0]) else 'no %s %s' % (doc, sec)
        m = re.match(r'((?:docs|tools)/[\w./-]+\.md|CLAUDE\.md)\s+§\s*(.+)$', arg)
        if not m:
            return 'doc tag needs "[doc BRIEFING A1]", "[doc docs/X.md §Heading]" or "[doc CLAUDE.md §Heading]"'
        p, sec = m.groups()
        if not os.path.exists(os.path.join(ROOT, p)):
            return 'no file %s' % p
        hs = [h.strip('# ').strip().lower() for h in open(os.path.join(ROOT, p), encoding='utf-8') if h.startswith('#')]
        if not any(h.startswith(sec.strip().lower()) for h in hs):
            return '%s has no section "%s"' % (p, sec)
    elif kind == 'tool':
        if not arg:
            return 'tool tag needs a name: "[tool <runner command or tools/x.py>]" (a request not built yet is [backlog C2 #N])'
        if not _tool_ok(arg, ctx):
            return 'tool "%s" does not resolve (a request not built yet is [backlog C2 #N])' % arg
    elif kind == 'backlog':
        m = re.match(r'C2 #(\d+)$', arg)
        if not m or int(m.group(1)) not in ctx['c2']:
            return 'backlog tag needs an existing "[backlog C2 #N]"'
    elif kind == 'probe':
        n = os.path.basename(arg)
        if not arg.startswith('tools/probes/') or n not in ps:
            return 'no probe %s' % arg
        missing, listed = ps[n]
        if missing or not listed:
            return 'probe %s: %s' % (n, ', '.join(missing + ([] if listed else ['not in tools/probes/README.md'])))
    elif kind == 'kb':
        ids = ctx.get('kb')
        arg = arg.split(':')[0].strip()                     # [kb lesson.<id>: what this game adds]
        if not (arg in ids if ids is not None else re.fullmatch(r'lesson\.[a-z0-9-]+', arg)
                and os.path.exists(os.path.join(KB, arg[7:] + '.json'))):
            if not arg.startswith('lesson.'):
                return 'a shared lesson is tagged with its whole id: [kb lesson.%s], not [kb %s]' % (arg, arg)
            return 'no shared lesson "%s" in docs/kb/lessons/ (add the file in the same change)' % arg
    elif kind == 'none':
        if not re.match(r':\s*\S.{6,}', arg):
            return 'none tag needs a reason of 7+ characters in your own words, written as in the template: "[none: <why no approach failed this stage>]" (replace the angle-bracket text; "n/a" or an empty reason is refused)'
    elif kind == 'local':
        if not re.match(r':\s*\S.{6,}', arg):
            return 'local tag needs a reason "[local: <reason>]"'
    elif kind == 'repair':
        if len(arg.lstrip(': ').split()) < 4:
            return 'repair tag says what the toolkit should do better, 4 words or more: "[repair: <what to fix>]"'
    elif kind == 'deferred':
        m = re.match(r'(C2 #(\d+)|Open)\s*:\s*reconsider when\s+\S.{4,}$', arg)
        if not m:
            return 'deferred tag needs "[deferred C2 #N|Open: reconsider when <condition>]"'
        if m.group(2) and int(m.group(2)) not in ctx['c2']:
            return 'no BRIEFING C2 #%s' % m.group(2)
        if m.group(1) == 'Open' and not re.search(r'^## Open', game_text, re.M):
            return 'no "## Open" section to defer to'
    return None


def check_friction(rel, t, cs, ps, ctx, required):
    """docs/LEARNING.md 2b: the "## Friction" sweep (five keyed bullets, each with a disposition tag)
    and no [local] lesson that names shared code. -> problems."""
    bad = []
    stray = []
    fr = _section(t, 'Friction', stray)
    if fr is None:
        if required:
            bad.append('%s: changed but no "## Friction" sweep (docs/LEARNING.md 2b: %s)' % (rel, ', '.join(FRICTION_KEYS)))
    else:
        for line in stray:
            bad.append('%s: "## Friction": not a "- " bullet: %s' % (rel, line[:70]))
        seen = set()
        for item in fr:
            m = re.match(r'([\w-]+):\s*(\[.*)', item)
            if not m or m.group(1) not in FRICTION_KEYS:
                bad.append('%s: friction line "%s" (want "<%s>: [tag] answer")' % (rel, item[:50], '|'.join(FRICTION_KEYS)))
                continue
            seen.add(m.group(1))
            tags = TAG.findall(m.group(2)[:400])
            if not tags:
                bad.append('%s: friction %s: no disposition tag (want "- %s: [none: why]", or card / doc / tool / local ...)' % (rel, m.group(1), m.group(1)))
            for kind, arg in tags:
                p = _check_tag(kind, arg, t, cs, ps, ctx)
                if p:
                    bad.append('%s: friction %s: %s' % (rel, m.group(1), p))
        for k in FRICTION_KEYS:
            if k not in seen:
                bad.append('%s: "## Friction" has no "- %s: [tag: reason]" line' % (rel, k))
    if required:
        for i, item in enumerate(_section(t, 'Lessons') or [], 1):
            if item.startswith('[local') and shared_name(item):
                bad.append('%s: lesson %d is [local] but names shared code (%s): tag it tool / doc / backlog / kb '
                           '(docs/LEARNING.md 2b)' % (rel, i, shared_name(item)))
    return bad


def trouble_lines(t):
    """-> [(what, key, line)] of the lines that report trouble: Friction retries / environment / hand-rolled, "failed:" lessons."""
    import knowledge
    out = [('friction ' + m.group(1), m.group(1), m.group(2)) for m in (re.match(r'([\w-]+):\s*(\[.*)', x)
           for x in _section(t, 'Friction') or []) if m and m.group(1) in knowledge.TROUBLE_KEYS]
    return out + [('lesson %d' % i, '', x) for i, x in enumerate(_section(t, 'Lessons') or [], 1) if lesson_kind(x) == 'failed']


def fact_problems(rel, t):
    """docs/LEARNING_CAPTURE.md §2b, a new game's notes: a trouble line tagged local or repair states where and what it
    cost, "[local: at STEP; cost N attempts; reason]" (the reviewer judges from that). -> problems."""
    import knowledge
    return ['%s: %s: state the step or tool and the cost inside the tag: "[%s: at <tool or stage step>; cost <runs | attempts | '
            'minutes | not measured>; <what went wrong>]"' % (rel, what, m.group(1))
            for what, _, line in trouble_lines(t) for m in [TAG.match(line)]
            if m and m.group(1) in ('local', 'repair') and not knowledge.FACTS_TAG.match(line)]


def tool_warnings(rel, t, vocab=None):
    """A new game's retries / environment line that names a toolkit tool and is tagged local -> warnings (never a fail)."""
    import knowledge
    vocab = vocab or knowledge.tool_names()
    out = []
    for what, key, line in trouble_lines(t):
        if key in ('retries', 'environment') and line.startswith('[local'):
            tool = knowledge.fault_tool(line, vocab, True)
            if tool:
                out.append('%s: %s is [local] and names %s: a reviewer decides it before the release '
                           '(python tools/knowledge.py review)' % (rel, what, tool))
    return out


def check_lesson_use(rel, t, required, ids):
    """docs/LEARNING.md 5: "## Lesson use" - `- lesson.<id>: used | helped | no help: why | corrected: what` per shared
    lesson read, or `- [none: <why>]`. Required only in notes changed since it was introduced (old notes are left
    as they are); validated wherever it is. ids: the shared lesson ids. -> problems."""
    stray, bad = [], []
    use = _section(t, 'Lesson use', stray)
    if use is None:
        return ['%s: changed but no "## Lesson use" (docs/LEARNING.md 5; none read: "- [none: <why>]")' % rel] if required else []
    bad += ['%s: "## Lesson use": not a "- " bullet: %s' % (rel, line[:70]) for line in stray]
    if not use:
        bad.append('%s: "## Lesson use" is empty (none read: "- [none: <why>]")' % rel)
    for item in use:
        m = re.match(r'(lesson\.[a-z0-9-]+):\s*(used|helped|no help|corrected)\b(.*)', item)
        if item.startswith('[none'):
            p = _check_tag('none', item[5:].split(']')[0], t, {}, {}, {})
            bad += ['%s: lesson use: %s' % (rel, p)] if p else []
        elif not m or (m.group(2) in ('no help', 'corrected') and not re.match(r':\s*\S', m.group(3))):
            bad.append('%s: lesson use line "%s" (want "lesson.<id>: used | helped | no help: why | corrected: what")'
                       % (rel, item[:60]))
        elif m.group(1) not in ids:
            bad.append('%s: lesson use names no shared lesson: %s' % (rel, m.group(1)))
    return bad


BASES = ('origin/main', 'upstream/main', 'main')     # a fork or a single-branch clone has no origin/main


def merge_base(root=ROOT):
    """The merge base with the first of BASES that git knows, or None (no git here / none of them). A release zip unpacked inside
    another checkout is not that checkout."""
    if not os.path.exists(os.path.join(root, '.git')):
        return None
    for ref in BASES:
        try:
            return subprocess.run(['git', 'merge-base', 'HEAD', ref], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            pass
    return None


def manifest_games(root=None):
    """A release zip has no git: the games' notes that are new or differ from the zip's MANIFEST.json (MD5s). None: no manifest."""
    import hashlib
    root = root or ROOT
    try:
        man = json.load(open(os.path.join(root, 'MANIFEST.json'), encoding='utf-8'))['files']
    except (OSError, ValueError, KeyError):
        return None
    out = set()
    for g in glob.glob(os.path.join(root, 'games', '*.md')):
        rel = os.path.relpath(g, root).replace(os.sep, '/')
        if man.get(rel) != hashlib.md5(open(g, 'rb').read()).hexdigest():
            out.add(rel)
    return out


def changed_games(base=None):
    """Game files changed against origin/main (merge base, incl. the working tree); a release zip (no git): against its
    MANIFEST.json; None: neither."""
    base = base or merge_base()
    if not base:
        return manifest_games() if not os.path.isdir(os.path.join(ROOT, '.git')) else None
    try:                                # NUL-delimited (a path with a space is one path), and untracked new notes too:
        out = subprocess.run(['git', 'diff', '--name-only', '-z', base], cwd=ROOT, capture_output=True,     # a new
                             text=True, check=True).stdout.split('\0')                                     # game's
        out += subprocess.run(['git', 'ls-files', '-z', '--others', '--exclude-standard', '--', 'games/'],  # note
                              cwd=ROOT, capture_output=True, text=True, check=True).stdout.split('\0')     # escaped
    except (OSError, subprocess.CalledProcessError):                                                       # (Codex T6)
        return None
    return {f for f in out if f.startswith('games/') and f.endswith('.md')}


def _at_base(base, rel):
    """The file's text at the merge base ('' if it did not exist)."""
    # UTF-8 always: notes carry non-ASCII, and Windows' default (cp1252) fails on it (CI windows job, 2026-12-21).
    r = subprocess.run(['git', 'show', '%s:%s' % (base, rel)], cwd=ROOT, capture_output=True, text=True,
                       encoding='utf-8', errors='replace')
    return r.stdout if r.returncode == 0 else ''


SHARED_KINDS = ('card', 'tool', 'kb', 'doc')
# A game writes no shared page (docs/MAINTAIN.md "Merge rule"): its lessons are its notes, NEW files in docs/kb/lessons/ (one for a
# card or a stage page names it: "card": ID, "stage": ["B1"]), and at most its own evidence in an existing lesson. One definition for
# this check and the own-files check (tools/runner.py foreign_files, tools/ownfiles.py); the selfcheck holds them together.
LESSON_KEYS = ('evidence', 'level', 'as_of', 'words')     # what a game may change in an existing kb lesson
CARD_PAGE = re.compile(r'docs/techniques/(?!STANDARD\.md|CHANGELOG\.md)([\w.-]+)\.md$')
STAGE_PAGE = re.compile(r'docs/stages/(A0|A1|B1|B2|B3)\.md$')


def lesson_file(path):
    """A shared lesson, one file each: what a game's branch may add to."""
    return fnmatch.fnmatchcase(path, 'docs/kb/lessons/*.json')


def shared_page(path):
    """Why a game leaves this page alone and where its lesson goes instead, or None: no card, no stage page, no generated page."""
    if path in ('STATUS.md', 'docs/VERIFICATION.md', 'GAMES.md', 'docs/profiles/verified.json', 'docs/techniques/index.json'):
        return 'a generated page: leave it as main has it, it is written when the games are merged'
    for pat, key in ((CARD_PAGE, '"card": "%s"'), (STAGE_PAGE, '"stage": ["%s"]')):
        m = pat.match(path)
        if m:
            return 'a shared page: write the lesson as a new file in docs/kb/lessons/ with %s' % (key % m.group(1))
    return None


def lesson_edit_problem(path, old, new, slug):
    """Is this change to a shared lesson a game's? old: the text before ('' = a new file; None = unknown, as in a release zip,
    where only the shape is checked); new: the text now. -> None, or why not. A new lesson, or an existing one that keeps every
    key and evidence entry and only adds entries for games/<slug>.md (level, as_of and new search words may change too)."""
    if not lesson_file(path):
        return 'not a shared lesson file'
    try:
        x = json.loads(new)
        o = json.loads(old) if old else None
    except ValueError as e:
        return 'not valid JSON (%s)' % e
    lid = 'lesson.' + path.rsplit('/', 1)[-1][:-5]
    if not isinstance(x, dict) or x.get('id') != lid or not isinstance(x.get('evidence', []), list):
        return 'not a lesson object with "id": "%s" and an evidence list' % lid
    if not isinstance(o, dict):
        return None
    keys = (set(o) | set(x)) - set(LESSON_KEYS)
    changed = sorted(k for k in keys if o.get(k) != x.get(k))
    if changed:
        return 'changes %s of the shared lesson (a game adds evidence only)' % ', '.join(changed)
    if not set(o.get('words', [])) <= set(x.get('words', [])):
        return 'removes search words of the shared lesson'
    oe, ne = o.get('evidence', []), x.get('evidence', [])
    if any(e not in ne for e in oe):
        return 'removes or changes evidence another game gave'
    mine = 'games/%s.md' % slug
    other = [e.get('game') if isinstance(e, dict) else e for e in ne if e not in oe and (not isinstance(e, dict) or e.get('game') != mine)]
    if other:
        return 'adds evidence for %s (a game branch adds its own: %s)' % (', '.join(map(str, other)), mine)
    return None


PAGING = re.compile(r'7FFD|\bbanks?\b|shadow screen|\b128K\b', re.I)


def tag_targets(kind, arg):
    """The repo files a [card]/[tool]/[kb]/[doc] tag names (one of them must change with the lesson). -> list of paths."""
    arg = arg.strip()
    if kind == 'kb' or (kind == 'card' and arg.startswith('lesson.')):
        return ['docs/kb/lessons/%s.json' % re.sub(r'^lesson\.', '', arg.split(':')[0].strip())]
    if kind == 'card':
        return ['docs/techniques/%s.md' % arg.split()[0]] if arg else []
    if kind == 'doc':
        m = re.match(r'(PLAYBOOK|LEARNINGS|BRIEFING|TECHNIQUES)\b', arg)
        return ['docs/%s.md' % m.group(1)] if m else arg.split()[:1]
    ref = re.sub(r'^python3? (-m )?', '', arg.strip('`').split()[0] if arg else '')
    if ref == 'nexclash.py':
        return ['nexclash.py', 'nexclash/', 'tools/']                      # a runner command: its code
    m = re.match(r'nexclash\.([a-z_0-9]+)$', ref) or re.match(r'([a-z_0-9]+)\.[A-Za-z_]\w*(\(\))?$', ref)
    if m and not ref.endswith('.py'):
        return ['nexclash/%s.py' % m.group(1), 'tools/%s.py' % m.group(1)]
    return [ref] if ref else []


def _text_here(rel):
    try:
        return open(os.path.join(ROOT, rel), encoding='utf-8').read()
    except OSError:
        return None


def lessons_for(changed, read=_text_here):
    """The cards and stage pages that the lesson files of this diff are written for ("card", "stage"). -> set of page paths"""
    out = set()
    for p in filter(lesson_file, changed):
        try:
            x = json.loads(read(p) or 'null')
        except ValueError:
            continue
        if isinstance(x, dict):
            out |= {'docs/techniques/%s.md' % x['card']} if x.get('card') else set()
            out |= {'docs/stages/%s.md' % s for s in x.get('stage') or []}
    return out


def unreached(rel, old, new, changed, read=_text_here):
    """docs/LEARNING.md 3: a lesson added or changed in game notes and tagged [card]/[tool]/[doc] must reach the shared target it
    names in the same diff (the target changed, or, for a card or stage page, a lesson file written for it); else it stays buried in
    one game's notes. [kb <id>] of a lesson that is there needs nothing more: the bullet is the evidence, `knowledge.py lessons
    --show` joins it. changed: repo paths ('/'); read(path): a file's text or None. -> problems."""
    return [why for why, _, _ in unreached_items(rel, old, new, changed, read)]


def unreached_items(rel, old, new, changed, read=_text_here):
    """unreached() with each problem's tag kind and target paths. -> [(problem, kind, targets)]"""
    bad, before, written = [], set(_section(old, 'Lessons') or []), None
    for i, item in enumerate(_section(new, 'Lessons') or [], 1):
        if item in before:
            continue
        for kind, arg in TAG.findall(item[:400]):
            if kind not in SHARED_KINDS:
                continue
            ts = tag_targets(kind, arg)
            if not ts or any(c == t or (t.endswith('/') and c.startswith(t)) for t in ts for c in changed):
                continue
            if all(lesson_file(t) for t in ts) and read(ts[0]) is not None:
                continue
            if written is None:
                written = lessons_for(changed, read)
            if set(ts) & written:
                continue
            where = (next((shared_page(t) for t in ts if shared_page(t)), None)
                     or ('add the new lesson file' if any(lesson_file(t) for t in ts)
                         else 'change it in a toolkit PR, or on a game branch, which may not change shared code or docs, tag '
                              'it [backlog ...] / [deferred ...]'))
            bad.append(('%s: lesson %d is tagged [%s%s] but %s is not changed in this diff: %s '
                        '(or tag it [local: why] / [deferred ...]; one that names shared code cannot be [local]: '
                        '[deferred Open: reconsider when ...] and a "## Open" section): %s' % (rel, i, kind, arg, ' or '.join(ts), where, item[:60]),
                        kind, ts))
    return bad


def machine_problem(rel, data):
    """A new shared lesson must decide its machine: 128K paging (7FFD, banks, shadow screen) -> "machine": "128K",
    48K-only -> "48K", neither -> no field (all machines). -> problem or None."""
    try:
        e = json.loads(data)
    except ValueError:
        return None
    text = ' '.join([e.get('claim', ''), e.get('limit', '')] + list(e.get('words', [])))
    if 'machine' not in e and 'machine' not in (e.get('facts') or {}) and PAGING.search(text) and '48K' not in text:
        return ('%s: names 128K paging (7FFD / banks / shadow screen) but has no "machine": set "machine": "128K", or '
                'say in the claim that it holds on 48K too (no field = all machines)' % rel)
    return None


def changed_files(base):
    """Every repo path changed against base, the working tree and untracked files included. -> set, or None."""
    try:
        out = subprocess.run(['git', 'diff', '--name-only', '-z', base], cwd=ROOT, capture_output=True,
                             text=True, check=True).stdout.split('\0')
        out += subprocess.run(['git', 'ls-files', '-z', '--others', '--exclude-standard'], cwd=ROOT,
                              capture_output=True, text=True, check=True).stdout.split('\0')
    except (OSError, subprocess.CalledProcessError):
        return None
    return {f for f in out if f}


def lesson_data_problems(paths):
    """The lesson files of this diff against the knowledge store's own limits (claim and evidence length, quotes copied
    exactly): doccheck and CI check them, so the stage does too. -> problems."""
    import knowledge
    mine = {p for p in paths if lesson_file(p) and os.path.exists(os.path.join(ROOT, p))}
    if not mine:
        return []
    return [x for x in knowledge.check_lessons(knowledge.cards(), knowledge.predicates()) if x.split(': ', 1)[0] in mine]


def change_problems(rel, old, new, paths, added=(), read=_text_here):
    """What the full check would fail on for this change of one game's notes, beyond their format: a tagged lesson that
    reaches no shared target in the diff, and the diff's lesson files (limits; `added`: the new ones, which must also say
    their machine). old: the notes at the merge base; paths: every changed repo path. -> problems."""
    bad = unreached(rel, old, new, paths, read) if rel in paths else []
    bad += lesson_data_problems(paths)
    return bad + [x for x in (machine_problem(p, read(p)) for p in sorted(added) if read(p) is not None) if x]


def record_docs():
    """games/<doc> of every evidence record."""
    return {'games/' + json.load(open(p, encoding='utf-8')).get('doc', '') for p in glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json'))}


def alpha_docs(recs=None):
    """games/<doc> whose every record is an alpha: lessons and the knowledge entry are open for its beta (nexclash/alpha.py). -> set"""
    sys.path[:0] = [ROOT] if ROOT not in sys.path else []
    from nexclash import alpha
    recs = [json.load(open(p, encoding='utf-8')) for p in glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json'))] if recs is None else recs
    late, other = set(), set()
    for r in recs:
        (late if 'intake' in alpha.let_off(r) else other).add('games/' + r.get('doc', ''))
    return late - other


def probe_registry():
    """selftest.py's PROBE_SMOKE (read, not imported) -> ({probe file: smoke function}, module-level
    function names, True when tools_check runs the registry)."""
    tree = ast.parse(open(os.path.join(ROOT, 'selftest.py'), encoding='utf-8').read())
    reg, funcs, runs = {}, set(), False
    for node in tree.body:
        if isinstance(node, ast.FunctionDef):
            funcs.add(node.name)
            if node.name == 'tools_check':
                runs = any(isinstance(n, ast.Name) and n.id == 'PROBE_SMOKE' for n in ast.walk(node))
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'PROBE_SMOKE' for t in node.targets):
            if isinstance(node.value, ast.Dict):
                for k, v in zip(node.value.keys, node.value.values):
                    if isinstance(k, ast.Constant) and isinstance(v, ast.Name):
                        reg[k.value] = v.id
    return reg, funcs, runs


def notes_problems(rel, t, lessons, stray, required, cs, ps, ctx, lesson_ids):
    """The format rules of one game's notes (docs/LEARNING.md): lessons with tags, Friction, Lesson use, Technique use.
    required: the file counts as changed (Friction and Lesson use must be there). -> problems."""
    bad = []
    for line in stray:
        bad.append('%s: "## Lessons": not a "- " bullet (or an indented continuation): %s' % (rel, line[:70]))
    if not lessons:
        bad.append('%s: "## Lessons" is empty (nothing new: "- [none: <why>]")' % rel)
    for i, item in enumerate(lessons, 1):
        tags = TAG.findall(item[:400])
        if not tags or not item.startswith('['):
            bad.append('%s: lesson %d has no disposition tag at its start: %s' % (rel, i, item[:70]))
            continue
        for kind, arg in tags:
            p = _check_tag(kind, arg, t, cs, ps, ctx)
            if p:
                bad.append('%s: lesson %d: %s' % (rel, i, p))
    bad += check_friction(rel, t, cs, ps, ctx, required)
    bad += check_lesson_use(rel, t, required, lesson_ids)
    ustray = []
    use = _section(t, 'Technique use', ustray)
    for line in ustray:
        bad.append('%s: "## Technique use": not a "- " bullet: %s' % (rel, line[:70]))
    if use is None:
        bad.append('%s: "## Lessons" needs "## Technique use" (docs/LEARNING.md 5)' % rel)
    else:
        for item in use:
            if re.match(r'\[none:\s*[^\]]{7,}\]\s*$', item):       # no card or probe used this stage, said in the writer's words
                continue
            m = re.match(r'([\w./-]+):\s*(used|helped|no help|corrected)\b', item)
            if not m:
                bad.append('%s: technique use line "%s" (want "<card id | probe>: used | helped | '
                           'no help: why | corrected: what", or "[none: why]" when none was used)' % (rel, item[:60]))
            elif m.group(1) not in cs and os.path.basename(m.group(1)) not in ps:
                bad.append('%s: technique use names no card or probe: %s' % (rel, m.group(1)))
    return bad


def notes_check(rel, t, ctx=None):
    """One game's notes as stage_close --dry-run checks them (the rules of a changed record game; no git, no writes,
    no other file read): the format problems of text t, each with the expected form. -> problems."""
    ctx = ctx or _ctx()
    stray = []
    lessons = _section(t, 'Lessons', stray)
    if lessons is None:
        return ['%s: no "## Lessons" section (docs/LEARNING.md 2; nothing new: "- [none: <why>]")' % rel]
    ids = {'lesson.' + os.path.basename(p)[:-5] for p in glob.glob(os.path.join(KB, '*.json'))}
    return notes_problems(rel, t, lessons, stray, True, cards(), probes(), ctx, ids)


def check(ctx=None):
    """-> list of problems (strings)."""
    ctx = ctx or _ctx()
    cs, ps = cards(), probes()
    bad = []
    reg, funcs, runs = probe_registry()
    for n, (missing, listed) in ps.items():
        if missing:
            bad.append('tools/probes/%s: docstring lacks %s' % (n, ', '.join(missing)))
        if not listed:
            bad.append('tools/probes/%s: not listed in tools/probes/README.md' % n)
        if n not in reg:
            bad.append('tools/probes/%s: no smoke test in selftest.py PROBE_SMOKE' % n)
        elif reg[n] not in funcs:
            bad.append('tools/probes/%s: PROBE_SMOKE names %s, no such function in selftest.py' % (n, reg[n]))
    for n in sorted(set(reg) - set(ps)):
        bad.append('selftest.py PROBE_SMOKE: %s is not a probe in tools/probes/' % n)
    if reg and not runs:
        bad.append('selftest.py tools_check never runs PROBE_SMOKE (the probes\' smoke tests)')
    base = merge_base()
    import feasibility
    bad += feasibility.check(ROOT, base)
    changed = changed_games(base)
    if changed is None and os.environ.get('CI'):
        bad.append('no merge base with origin/main, upstream/main or main (CI checkout needs fetch-depth: 0): changed game files not checked')
    elif changed is None:
        print('learncheck: no Git merge base (%s); changed-game checks skipped' % ', '.join(BASES))
    elif not base:
        print('learncheck: no git (release zip): changed games found against MANIFEST.json: %d' % len(changed))
    rdocs, alphas = record_docs(), alpha_docs()
    lesson_ids = {'lesson.' + os.path.basename(p)[:-5] for p in glob.glob(os.path.join(KB, '*.json'))}
    for g in sorted(glob.glob(os.path.join(ROOT, 'games', '*.md'))):
        rel = os.path.relpath(g, ROOT).replace(os.sep, '/')    # git's and the records' paths use '/' (Windows)
        t = open(g, encoding='utf-8').read()
        if rel in alphas:
            import notesfill
            bad += [x for x in [notesfill.problem(rel, t)] if x]
            continue
        stray = []
        lessons = _section(t, 'Lessons', stray)
        revisited = changed is not None and rel in changed and rel in rdocs
        if lessons is None:
            if changed is not None and rel in changed and re.search(r'^## Lesson candidates', t, re.M):
                bad.append('%s: changed but still "## Lesson candidates": migrate to "## Lessons" with '
                           'dispositions (docs/LEARNING.md)' % rel)
            elif revisited:
                bad.append('%s: changed but no "## Lessons" section (docs/LEARNING.md 2; nothing new: '
                           '"- [none: <why>]")' % rel)
            continue
        if re.search(r'^## Lesson candidates', t, re.M):
            bad.append('%s: both "## Lessons" and "## Lesson candidates"' % rel)
        bad += notes_problems(rel, t, lessons, stray, revisited, cs, ps, ctx, lesson_ids)
        if base and changed is not None and rel in changed and not _at_base(base, rel):   # a new game's notes only
            for w in fact_problems(rel, t) + tool_warnings(rel, t):
                print('learncheck: WARNING ' + w)
        if changed is not None and rel in changed:
            import notesfill
            bad += [x for x in [notesfill.problem(rel, t)] if x]
        if revisited and base:
            old = set(_section(_at_base(base, rel), 'Lessons') or [])
            import knowledge
            rows = ctx.get('shared')
            rows = knowledge.shared() if rows is None else rows
            for x in lessons:
                hit = x not in old and rediscovered(x, rows)
                if hit:
                    print('learncheck: NOTE %s: new [local] lesson reads like %s (%.0f%% of its words): if it is the '
                          'same finding, tag it [kb %s] and add this game to its evidence. %s'
                          % (rel, hit[0], 100 * hit[1], hit[0], x[:60]))
            if not [x for x in lessons if x not in old]:
                bad.append('%s: changed since %s but no lesson added or changed (nothing new: add '
                           '"- [none: <why>]", docs/LEARNING.md 2)' % (rel, base[:7]))
    paths = changed_files(base) if base and changed else set()
    for rel in sorted(changed or ()):
        if base and os.path.exists(os.path.join(ROOT, rel)):
            bad += unreached(rel, _at_base(base, rel), open(os.path.join(ROOT, rel), encoding='utf-8').read(), paths)
    bad += lesson_data_problems(paths)
    for rel in sorted(p for p in paths if fnmatch.fnmatch(p, 'docs/kb/lessons/*.json') and not _at_base(base, p)):
        if os.path.exists(os.path.join(ROOT, rel)):
            bad += [x for x in [machine_problem(rel, open(os.path.join(ROOT, rel), encoding='utf-8').read())] if x]
    for cid, (meta, heads, text) in cs.items():
        if meta.get('schema', 3) < 4:
            continue                          # migrated when next revised (docs/LEARNING.md 4)
        if meta.get('lifecycle') == 'candidate':
            for k in ('**Assumptions.**', '**Validation gap.**'):
                if k not in text:
                    bad.append('card %s (schema 4 candidate): no %s line' % (cid, k))
            if not meta.get('examples') and not meta.get('sources'):
                bad.append('card %s (schema 4 candidate): no source (examples or sources)' % cid)
        elif meta.get('lifecycle') == 'active' and not _active_evidence(cid):
            bad.append('card %s (active): no record with a "pass" result for an application of it' % cid)
    pb, pw = post_cutoff_problems(cs)
    bad += pb
    sys.path.insert(0, ROOT)
    from nexclash import visiblecheck
    for p in sorted(glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json'))):
        w = visiblecheck.stored_problem(json.load(open(p, encoding='utf-8')))
        if w:
            bad.append('%s: %s' % (os.path.basename(p), w))
    import stoplog
    game = stoplog.branch_game(ROOT) if '--all' not in sys.argv else ''        # on a game's branch: its own, and how many others
    mine = [w for w in pw if not game or re.search(r'games/%s\.md' % re.escape(game), w)]
    for w in mine:
        print('learncheck: WARNING ' + w)
    if len(mine) < len(pw):
        print('learncheck: %d warning(s) on other games (--all shows them)' % (len(pw) - len(mine)))
    return bad


def _active_evidence(cid):
    for p in glob.glob(os.path.join(ROOT, 'docs', 'records', '*.json')):
        r = json.load(open(p, encoding='utf-8'))
        apps = {t.get('application') for t in r.get('techniques', []) if t.get('id') == cid}
        if any(x.get('application') in apps and x.get('status') == 'pass' for x in r.get('results', [])):
            return True
    return False


def usage_counts(texts=None):
    """-> {card, probe or shared lesson: Counter(uses, used, helped, ...)}, {the same: set of games}. A game with
    several lines for one card counts once in the games (cross-game evidence is distinct games). Reads
    "## Technique use" and "## Lesson use". texts: {game file name: text} instead of games/*.md."""
    cnt, games = collections.defaultdict(collections.Counter), collections.defaultdict(set)
    if texts is None:
        texts = {os.path.basename(g): open(g, encoding='utf-8').read() for g in glob.glob(os.path.join(ROOT, 'games', '*.md'))}
    for g, text in texts.items():
        for item in (_section(text, 'Technique use') or []) + (_section(text, 'Lesson use') or []):
            m = re.match(r'([\w./-]+):\s*(used|helped|no help|corrected)\b', item)
            if m:
                cnt[m.group(1)][m.group(2)] += 1
                cnt[m.group(1)]['uses'] += 1
                games[m.group(1)].add(g)
    return cnt, games


def usage():
    cnt, games = usage_counts()
    for k in sorted(cnt):
        print('%-40s games %d (%s), %s' % (k, len(games[k]), ', '.join(sorted(games[k])),
                                          ', '.join('%s %d' % (u, cnt[k][u]) for u in ('uses',) + USE if cnt[k][u])))


def selfcheck():
    """The parser and counting rules on synthetic notes (no git, no game files) -> list of failures."""
    bad = []
    import hashlib
    import tempfile
    with tempfile.TemporaryDirectory() as g:              # the base of a clone without origin/main (made-up repository)
        def git(*a):
            return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-c', 'commit.gpgsign=false'] + list(a),
                                  cwd=g, capture_output=True, text=True, check=True).stdout.strip()
        git('init', '-q')
        git('checkout', '-q', '-b', 'work')
        git('commit', '-q', '--allow-empty', '-m', 'one')
        one = git('rev-parse', 'HEAD')
        none = merge_base(g)
        git('branch', 'main')
        git('commit', '-q', '--allow-empty', '-m', 'two')
        two = git('rev-parse', 'HEAD')
        local = merge_base(g)
        git('update-ref', 'refs/remotes/upstream/main', two)
        if (none, local, merge_base(g)) != (None, one, two):
            bad.append('merge base without origin/main: none %r, local main %r, upstream %r' % (none, local, merge_base(g)))
    with tempfile.TemporaryDirectory() as z:              # a release zip: the changed notes come from MANIFEST.json
        os.makedirs(os.path.join(z, 'games'))
        for n, body in (('same', b'a'), ('edited', b'b'), ('new', b'c')):
            open(os.path.join(z, 'games', n + '.md'), 'wb').write(body)
        json.dump({'files': {'games/same.md': hashlib.md5(b'a').hexdigest(), 'games/edited.md': hashlib.md5(b'x').hexdigest()}},
                  open(os.path.join(z, 'MANIFEST.json'), 'w'))
        if manifest_games(z) != {'games/edited.md', 'games/new.md'} or manifest_games(os.path.join(z, 'games')) is not None:
            bad.append('release zip: changed games against MANIFEST.json: %r' % manifest_games(z))
    stray = []
    t = '## Lessons\n- [local: one line\n  continued here]\n* starred\nplain paragraph\n\n## Open\n- x\n'
    items = _section(t, 'Lessons', stray)
    if items != ['[local: one line continued here]'] or stray != ['* starred', 'plain paragraph']:
        bad.append('lesson parsing: %r / %r' % (items, stray))
    if _section('## Open\n- x\n', 'Lessons') is not None:
        bad.append('missing section not None')
    for arg, ok in ((': hardware report only, nothing new', True), ('', False), (':  ', False)):
        if (_check_tag('none', arg, '', {}, {}, {}) is None) != ok:
            bad.append('none tag %r' % arg)
    row = [dict(id='lesson.a', claim='NEXLOAD overwrites the printer buffer', words=['boot'])]
    if rediscovered('[local: here] NEXLOAD overwrites our printer buffer at boot', row) != ('lesson.a', 1.0) or \
            rediscovered('[local: here] the tune restarts', row) or rediscovered('[kb lesson.a] NEXLOAD printer buffer boot', row):
        bad.append('rediscovered')
    for kind, arg, ok in (('card', 'lesson.a', True), ('card', 'lesson.a: here too', True), ('card', 'lesson.b', False)):
        if (_check_tag(kind, arg, '', {}, {}, {'kb': {'lesson.a'}}) is None) != ok:
            bad.append('a shared lesson tagged as a card: %r' % arg)
    if tag_targets('kb', 'a-r-means-x') != ['docs/kb/lessons/a-r-means-x.json'] \
            or '[kb lesson.a-r-means-x]' not in (_check_tag('kb', 'a-r-means-x', '', {}, {}, {'kb': set()}) or ''):
        bad.append('a [kb] tag without "lesson.": the file name is cut or the form is not said')
    if 'needs a name' not in (_check_tag('tool', ' ', '', {}, {}, {}) or ''):
        bad.append('a bare [tool] tag: no plain message')
    for arg, ok in (('lesson.a', True), (' lesson.a: seen here too', True), ('lesson.b', False), ('', False)):
        if (_check_tag('kb', arg, '', {}, {}, {'kb': {'lesson.a'}}) is None) != ok:
            bad.append('kb tag %r' % arg)
    use = '## Technique use\n- patch.a: helped\n- patch.a: helped (again)\n- patch.b: used\n'
    cnt, games = usage_counts({'g1.md': use, 'g2.md': '## Technique use\n- patch.b: no help: why\n'})
    if (len(games['patch.a']), cnt['patch.a']['uses'], len(games['patch.b']), cnt['patch.b']['uses']) != (1, 2, 2, 2):
        bad.append('usage: distinct games vs uses %r %r' % (dict(cnt), dict(games)))
    lu = '## Lesson use\n- lesson.a: helped\n- lesson.a: no help: too general\n- lesson.a: corrected: the address\n'
    cnt, games = usage_counts({'g1.md': use + '\n' + lu})
    if (len(games['lesson.a']), cnt['lesson.a']['uses'], cnt['lesson.a']['no help']) != (1, 3, 1):
        bad.append('usage: lesson use not counted %r' % dict(cnt))
    for text, req, n in ((lu, True, 0), ('## Lesson use\n- [none: no shared lesson read]\n', True, 0), ('', False, 0),
                         ('', True, 1), ('## Lesson use\n', False, 1), ('## Lesson use\n- lesson.b: used\n', False, 1),
                         ('## Lesson use\n- lesson.a: no help\n', False, 1), ('## Lesson use\n- lesson.a helped\n', False, 1),
                         ('## Lesson use\nlesson.a: used\n', False, 2),('## Lesson use\n- [none: ]\n', False, 1)):
        if len(check_lesson_use('g.md', text, req, {'lesson.a'})) != n:
            bad.append('lesson use %r (required %s): %r' % (text, req, check_lesson_use('g.md', text, req, {'lesson.a'})))
    good = ('## Lessons\n- [none: x]\n\n## Friction\n' +
            ''.join('- %s: [none: nothing]\n' % k for k in FRICTION_KEYS))
    if check_friction('g.md', good, {}, {}, {}, True):
        bad.append('friction: a complete sweep fails %r' % check_friction('g.md', good, {}, {}, {}, True))
    if not check_friction('g.md', good.replace('- scratch: [none: nothing]\n', ''), {}, {}, {}, True):
        bad.append('friction: a missing key passes')
    if not check_friction('g.md', '## Lessons\n- [none: x]\n', {}, {}, {}, True):
        bad.append('friction: a changed file without the section passes')
    if check_friction('g.md', '## Lessons\n- [none: x]\n', {}, {}, {}, False):
        bad.append('friction: an untouched old file fails')
    if not check_friction('g.md', good.replace('[none: x]', '[local: a simpool slot clash]'), {}, {}, {}, True):
        bad.append('friction: a [local] lesson naming shared code passes')
    import notesfill
    tpl = open(notesfill.TEMPLATE, encoding='utf-8').read()
    if not notesfill.problem('g.md', tpl):
        bad.append('template prompts: the untouched template passes')
    if not notesfill.problem('g.md', '# G\n- Decision: <suitable | not suitable: why | needs a recording: what>\n'):
        bad.append('template prompts: a planted prompt passes')
    if notesfill.problem('g.md', '# G\nscreens <8x8 cells> and a <name> in `<why no approach failed this stage>`\n'):
        bad.append('template prompts: ordinary angle brackets or a code span flagged')
    g0 = '## Lessons\n- [local: old one here]\n'
    g1 = g0 + '- [kb lesson.x-y] worked: a general trick\n'
    if not unreached('games/g.md', g0, g1, {'games/g.md'}):
        bad.append('reach: a [kb] lesson without its shared entry in the diff passes')
    if unreached('games/g.md', g0, g1, {'games/g.md', 'docs/kb/lessons/x-y.json'}):
        bad.append('reach: a [kb] lesson with its entry in the diff fails')
    if unreached('games/g.md', g0, g0 + '- [local: this room only] worked: -\n', {'games/g.md'}):
        bad.append('reach: a [local] lesson fails')
    if unreached('games/g.md', g1, g1, set()):
        bad.append('reach: an untouched old lesson is judged')
    for tag, path in (('[card patch.a §Contract]', 'docs/techniques/patch.a.md'), ('[tool nexclash/rzx.py]', 'nexclash/rzx.py'),
                      ('[doc LEARNINGS 2.6]', 'docs/LEARNINGS.md'), ('[tool nexclash.py patch]', 'nexclash/x.py')):
        if bool(unreached('g.md', '', '## Lessons\n- %s x\n' % tag, {path})) or \
                not unreached('g.md', '', '## Lessons\n- %s x\n' % tag, set()):
            bad.append('reach: target of %s' % tag)
    bad += lesson_files_selfcheck()
    for text, name in (("[local: here] the survey's table missed it", None), ('[local: x] `survey` missed it', 'survey'),
                       ('[local: x] nexclash.survey missed it', 'survey'), ('[local: x] the records show it', None),
                       ('[local: x] records.views() is stale', 'records'), ('[local: x] game.rzx frame 9', None),
                       ('[local: x] a simpool slot', 'simpool'), ('[local: x] preview.png shows it', None)):
        if shared_name(text) != name:
            bad.append('names shared code: %r read as %r (want %r)' % (text, shared_name(text), name))
    for e, ok in (({'claim': 'a 7FFD write maps the ROM'}, False), ({'claim': 'a 7FFD write', 'machine': '128K'}, True),
                  ({'claim': 'the cache costs fewer T'}, True)):
        if (machine_problem('l.json', json.dumps(e)) is None) != ok:
            bad.append('machine decision %r' % e)
    bad += capture_selfcheck()
    bad += facts_selfcheck()
    bad += lesson_limits_selfcheck()
    return bad


def lesson_files_selfcheck():
    """learncheck and the own-files check (tools/runner.py) agree, both directions, on synthetic files: (1) what a [kb] / [card] /
    stage-page lesson asks a game for passes the own-files check, and with it the lesson is reached; (2) what the own-files check
    refuses (a page, shared code, another game's evidence) is nothing learncheck sends a game branch to. -> failures"""
    import runner
    bad = []
    lesson = {'id': 'lesson.x-y', 'kind': 'pitfall', 'claim': 'c', 'evidence': [{'game': 'games/other.md', 'text': 't'}],
              'level': 'observed', 'words': ['a']}
    grown = dict(lesson, evidence=lesson['evidence'] + [{'game': 'games/zed.md', 'text': 'u'}], words=['a', 'b'])
    J = lambda x: json.dumps(x, indent=1)      # noqa: E731
    path = 'docs/kb/lessons/x-y.json'
    for tag, old, new in (('[kb lesson.x-y]', '', J(lesson)), ('[card lesson.x-y]', '', J(lesson)),
                          ('[card patch.a §Evidence]', '', J(dict(lesson, card='patch.a'))),
                          ('[doc docs/stages/B1.md §Steps]', '', J(dict(lesson, stage=['B1'])))):
        notes = '## Lessons\n- %s worked: x\n' % tag
        read = lambda p, n=new: n if p == path else None      # noqa: E731
        if not unreached('games/zed.md', '', notes, {'games/zed.md'}, lambda p: None):
            bad.append('lesson files: %s with no lesson file passes' % tag)
        if unreached('games/zed.md', '', notes, {'games/zed.md', path}, read):
            bad.append('lesson files: %s not reached with its lesson file added' % tag)
        if runner.foreign_files('zed', [('games/zed.md', 3, 0), (path, 2, 0)], {}, {path: (old, new)}):
            bad.append('lesson files: own-files refuses the lesson %s asks for' % tag)
    if unreached('games/zed.md', '', '## Lessons\n- [kb lesson.x-y: here too] failed: x\n', {'games/zed.md'}, lambda p: J(lesson)):
        bad.append('lesson files: a known lesson met again needs more than its bullet')
    if not unreached('games/zed.md', '', '## Lessons\n- [card patch.a §Evidence] x\n', {path}, lambda p: J(dict(lesson, card='patch.b'))):
        bad.append('lesson files: a lesson for another card reached patch.a')
    if runner.foreign_files('zed', [(path, 1, 0)], {}, {path: (J(lesson), J(grown))}):
        bad.append('lesson files: own-files refuses a game\'s own evidence')
    refused = [(path, J(lesson), J(dict(grown, claim='changed'))),                                    # the claim itself
               (path, J(lesson), J(dict(lesson, evidence=[]))),                                      # another game's evidence
               (path, J(lesson), J(dict(lesson, evidence=lesson['evidence'] + [{'game': 'games/b.md'}]))),
               (path, J(lesson), '{not json')] + [
                   (p, 'a\n', 'a\n- games/zed.md: b\n') for p in ('docs/techniques/patch.a.md', 'docs/techniques/STANDARD.md', 'docs/stages/B1.md',
                                                                'docs/stages/RULES.md', 'docs/BULK.md', 'nexclash/rzx.py', 'tools/learncheck.py')]
    for p, old, new in refused:
        if not runner.foreign_files('zed', [(p, 1, 0)], {}, {p: (old, new)}):
            bad.append('lesson files: own-files lets a game branch change %s: %r' % (p, new[-40:]))
    import merge_contribution                                # a contribution zip: the same rule
    for p, ok in ((path, True), ('docs/techniques/patch.a.md', False), ('docs/stages/B1.md', False)):
        if (merge_contribution.scope_problem(p, J(lesson).encode(), 'zed', False, runner) is None) != ok:
            bad.append('lesson files: a contribution\'s %s is judged unlike the own-files check' % p)
    for tag in ('[tool nexclash/rzx.py]', '[doc LEARNINGS 2.6]', '[tool learncheck.check()]'):
        for why, _, ts in unreached_items('games/zed.md', '', '## Lessons\n- %s x\n' % tag, set()):
            if any(lesson_file(t) for t in ts) or 'may not change shared code' not in why:
                bad.append('lesson files: %s (shared code / docs) is sent to a game branch: %s' % (tag, why))
    return bad


def lesson_limits_selfcheck():
    """A lesson file of the diff that the knowledge store refuses fails here too, and at stage close (change_problems)."""
    import knowledge
    one = sorted(glob.glob(os.path.join(KB, '*.json')))[0]
    rel = os.path.relpath(one, ROOT).replace(os.sep, '/')
    keep = knowledge.check_lessons
    knowledge.check_lessons = lambda cs, preds: ['%s: claim over the limit' % rel, 'docs/kb/lessons/not-in-diff.json: x']
    try:
        got = change_problems('games/g.md', '', '', {rel})
        none = change_problems('games/g.md', '', '', {'games/h.md'})
    finally:
        knowledge.check_lessons = keep
    return [] if got == ['%s: claim over the limit' % rel] and not none else ['lesson limits of the diff: %r %r' % (got, none)]


def facts_selfcheck():
    """fact_problems / tool_warnings: the bare tag is named, the facts form passes, a released-style line stays valid."""
    bad = []
    vocab = ({'codescan', 'verify'}, set())
    old = '## Friction\n- retries: [local: codescan stopped the run twice]\n## Lessons\n- [local: the box is 3 px wide here] failed: x\n'
    new = old.replace('[local: ', '[local: at A0 codescan; cost 2 stops; ')
    if len(fact_problems('g.md', old)) != 2 or fact_problems('g.md', new):
        bad.append('facts form: %s / %s' % (fact_problems('g.md', old), fact_problems('g.md', new)))
    if fact_problems('g.md', '## Friction\n- retries: [none: nothing]\n## Lessons\n- [kb lesson.x] failed: y\n'):
        bad.append('facts form asked of a [none] or [kb] line')
    for x in (old, new):
        if len(tool_warnings('g.md', x, vocab)) != 1 or _check_tag('local', x.split('[local')[1].split(']')[0], x, {}, {}, {}):
            bad.append('tool warning or grammar: %s' % x)
    if tool_warnings('g.md', old.replace('[local: codescan', '[repair: codescan'), vocab):
        bad.append('a repair line warns')
    return bad


def capture_selfcheck():
    """One failing and one passing case per rule of game_rules (docs/LEARNING_CAPTURE.md)."""
    bad = example_selfcheck()
    F, W = '- [none: nothing failed here] failed: -\n', '- [none: nothing new worked] worked: -\n'
    cs = {'c.one': ({}, [], '')}
    lesson = lambda body: '## Lessons\n' + body + '\n'
    cases = [   # (name, notes, cost, kb, should pass)
        ('both kinds', lesson(F + W), None, None, True),
        ('no marker', lesson('- [none: nothing found at all]\n'), None, None, False),
        ('only failed', lesson(F), None, None, False),
        ('only worked', lesson(W), None, None, False),
        ('local reason empty', lesson(F + W + '- [local: this game only] worked: x\n'), None, None, False),
        ('local reason short', lesson(F + W + '- [local: tiny] worked: x\n'), None, None, False),
        ('local reason ok', lesson(F + W + '- [local: the hit box is 3 px wide in this game only] worked: x\n'), None, None, True),
        ('retries, no failed lesson', lesson(F + W + '\n## Friction\n- retries: [local: the verifier was too weak to see it]\n'),
         {'stages': [{'retries': 2, 'causes': ['verifier-mistake']}]}, None, False),
        ('retries none-line', lesson('- [local: the verifier missed a dead path] failed: x\n' + W) + '\n## Friction\n- retries: [none: nothing]\n',
         {'stages': [{'retries': 2, 'causes': ['verifier-mistake']}]}, None, False),
        ('retries cause missing', lesson('- [local: the verifier missed a dead path] failed: x\n' + W) + '\n## Friction\n- retries: [local: two reruns of the replay]\n',
         {'stages': [{'retries': 2, 'causes': ['verifier-mistake']}]}, None, False),
        ('retries linked', lesson('- [local: the verifier missed a dead path] failed: x\n' + W) + '\n## Friction\n- retries: [local: two reruns, verifier-mistake]\n',
         {'stages': [{'retries': 2, 'causes': ['verifier-mistake']}]}, None, True),
        ('retries [none], the run was stopped', lesson(F + W) + '\n## Friction\n- retries: [none: nothing went wrong]\n',
         {'stages': [], 'stops': [dict(stage='B1', stop='look: item c', n=2)]}, None, False),
        ('retries say what stopped the run', lesson(F + W) + '\n## Friction\n- retries: [repair: ask for the look lines in precheck] two stops\n',
         {'stages': [], 'stops': [dict(stage='B1', stop='look: item c', n=2)]}, None, True),
        ('design change, no section', lesson(F + W) + '\n## Friction\n- retries: [local: reruns, design-change found late]\n',
         {'stages': [{'retries': 1, 'causes': ['design-change']}]}, None, False),
        ('technique corrected, no failed card lesson', lesson(F + W) + '\n## Technique use\n- c.one: corrected: the offset\n', None, None, False),
        ('technique corrected, card lesson', lesson('- [card c.one \u00a7Did not work when] failed: offset was wrong\n' + W) + '\n## Technique use\n- c.one: corrected: the offset\n', None, None, True),
    ]
    for name, text, cost, kb, ok in cases:
        probs = game_rules('g.md', text, cs, cost)[0]
        if name == 'design change, no section':
            probs = [x for x in probs if 'Design changes' in x]
        if name.startswith('retries linked') or name.startswith('retries'):
            probs = [x for x in probs if 'retries' in x or 'cost cause' in x or 'failed:' in x and 'cost log' in x]
        if bool(probs) == ok:
            bad.append('capture rule "%s": %s' % (name, probs or 'passed but should fail'))
    if game_rules('g.md', lesson(F + W) + '\n## Design changes\n- moved the hook\n', cs, {'stages': [{'retries': 1, 'causes': ['design-change']}]})[0] \
            and not [x for x in game_rules('g.md', lesson(F + W) + '\n## Design changes\n- moved the hook\n', cs, {'stages': [{'retries': 1, 'causes': ['design-change']}]})[0] if 'Design changes' not in x]:
        bad.append('design changes section not accepted')
    if not game_rules('g.md', lesson(F + W), cs)[1]:
        bad.append('all-none lessons give no warning')
    if game_rules('g.md', lesson('- [card c.one \u00a7x] failed: a\n- [card c.one \u00a7x] worked: b\n'), cs)[1]:
        bad.append('card lessons warn')
    for kb, verified, ok in ((None, True, False), ({'outcome': 'analysed (x)'}, True, False), ({'outcome': 'analysed (x)'}, False, True),
                             ({'outcome': 'converted (docs/records/g.json)'}, True, True)):
        if bool(game_rules('g.md', lesson(F + W), cs, None, kb, True, verified)[0]) == ok:
            bad.append('kb rule %r verified=%s' % (kb, verified))
    return bad


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selfcheck' in argv:
        bad = selfcheck()
        for b in bad:
            print('FAIL ' + b)
        print('learncheck selfcheck: %s' % ('FAIL' if bad else 'PASS'))
        return 1 if bad else 0
    if '--usage' in argv:
        usage()
        return 0
    bad = check()
    for b in bad:
        print('FAIL ' + b)
    print('learncheck: %s' % ('FAIL' if bad else 'PASS'))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
