"""Close a stage in one command (CLAUDE.md "End of every stage"): the Stage log line, then the checks.

    python tools/stage_close.py GAME --stage 2 --note "engine + quick verify" [--hours 1.5] [--calls 120]
                                [--rounds 1] [--retries N --cause CAUSE ...] (--survey DIR | --no-survey REASON) [--usage TEXT | --usage-from-claude]
    python tools/stage_close.py --dry-run GAME      the format checks of games/GAME.md alone (template: tools/templates/game_notes.md)

Writes ONE line under "## Stage log" in games/GAME.md (date, stage, note, wall time, tool calls, user rounds,
token usage), then runs, and prints one result line for each: `python -m nexclash.kb add DIR --game GAME` (with --survey),
`python -m nexclash.records views`, `python tools/doccheck.py`. Exit 1 when any of them fails; the full output
of a failing step is printed, a passing one only its last line. --survey is required (docs/kb/games/GAME.json must exist at the game's last stage); --no-survey REASON (at least 12 characters,
not an empty phrase) closes without it and the reason goes to the Stage log line and the cost sidecar. --dry-run writes and runs nothing else: it prints every format rule
games/GAME.md breaks (lessons and their tags, Friction, Technique use, Lesson use, size budget) with the expected form, exit 1
when there is one; no Stage log line, cost data, views or other game's notes. It writes nothing else: facts, decisions,
lessons and the Next session block stay the session's to write, before this command.

The figures are also stored as data, docs/kb/cost/GAME.json (a sidecar: no record, stamp or dependency changes; a game
without a record works), one entry per stage: date, hours, calls, rounds, tokens by model, cost units, retries, causes.
--retries N (attempts lost to a toolkit / verifier mistake, the Friction "retries" key) needs one or more --cause CAUSE,
from the vocabulary in docs/kb/cost-causes.json (an unknown cause is refused). `python tools/knowledge.py cost` reads it.

Usage (the cost per game is how NexClash measures whether it gets cheaper as games are added): NOT recorded by default.
`--usage-from-claude` reads this session's Claude Code transcript (~/.claude/projects/<folder>/<session>.jsonl and its subagents),
counted from the previous stage close of the same session (its "until" time in any games/*.md), tokens by model, plus cost
units = input + 0.1 x cache read + 1.25 x cache write + 5 x output (in units of that model's input price). Kept in the
files you hand back: model names, token counts, the "until" time and a one-way 8-character tag of the session (to find the
previous close); the session id itself is not written. Other tools: --usage "what your tool reports". The notes and the
cost file ARE handed back by `contribute`: read them before sending.
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAUSES = os.path.join('docs', 'kb', 'cost-causes.json')     # {"causes": {name: meaning}}: the failure-cause vocabulary
COST_DIR = os.path.join('docs', 'kb', 'cost')


def causes(root=ROOT):
    return json.load(open(os.path.join(root, CAUSES), encoding='utf-8'))['causes']


def cause_problem(retries, given, vocab):
    """Why these --retries / --cause values are refused, or None."""
    bad = [c for c in given if c not in vocab]
    if bad:
        return 'unknown cause %s (one of: %s)' % (', '.join(bad), ', '.join(vocab))
    if retries and not [c for c in given if c != 'none']:
        return '--retries %d needs --cause CAUSE (not none), one of: %s' % (retries, ', '.join(vocab))
    if retries is not None and retries < 0:
        return '--retries cannot be negative'
    return None


NO_SURVEY_MIN = 12


def survey_problem(survey, why):
    """Why this --survey / --no-survey pair is refused, or None."""
    if survey and why:
        return 'give --survey DIR or --no-survey REASON, not both'
    if not survey and not (why or '').strip():
        return ('--survey DIR is required (the research database entry docs/kb/games/GAME.json); '
                'without a survey say why: --no-survey REASON (e.g. "stage 1 design, survey not run yet")')
    if why is not None and (len(why.strip()) < NO_SURVEY_MIN or why.strip().lower().rstrip('.') in ('none', 'n/a', 'na', 'skip', 'later', 'no survey')):
        return '--no-survey needs a reason of substance (>= %d characters)' % NO_SURVEY_MIN
    return None


def log_line(a, today=None):
    parts = [p for p in ('about %g h' % a.hours if a.hours is not None else '',
                         'about %d tool calls' % a.calls if a.calls is not None else '',
                         '%d user round%s' % (a.rounds, '' if a.rounds == 1 else 's') if a.rounds is not None else '',
                         '%d retr%s (%s)' % (a.retries, 'y' if a.retries == 1 else 'ies', ', '.join(sorted(set(a.cause))))
                         if getattr(a, 'retries', None) else '',
                         'survey skipped: %s' % a.no_survey.strip() if getattr(a, 'no_survey', None) else '',
                         getattr(a, 'usage', None) or '') if p]
    return '- %s stage %s (%s)%s.' % (today or datetime.date.today().isoformat(), a.stage, a.note.strip().rstrip('.'),
                                      ': ' + ', '.join(parts) if parts else '')


def project_dirs(folders):
    """Claude Code's transcript folders for these working folders (every character not a letter or digit -> '-')."""
    base = os.path.join(os.environ.get('CLAUDE_CONFIG_DIR') or os.path.join(os.path.expanduser('~'), '.claude'), 'projects')
    return [os.path.join(base, re.sub(r'[^A-Za-z0-9]', '-', os.path.abspath(f))) for f in folders]


def session_file(folders, now=None, fresh=900):
    """The live session transcript: the newest .jsonl in those folders, written in the last `fresh` seconds."""
    cands = [f for d in project_dirs(folders) for f in glob.glob(os.path.join(d, '*.jsonl'))]
    cands = [f for f in cands if (now or datetime.datetime.now().timestamp()) - os.path.getmtime(f) < fresh]
    return max(cands, key=os.path.getmtime) if cands else None


def usage_of(lines, since=''):
    """{model: [in, cache read, cache write, out]} and the last timestamp, one count per message id, after `since`."""
    seen, last = {}, ''
    for l in lines:
        try:
            d = json.loads(l)
        except ValueError:
            continue
        m = d.get('message') if d.get('type') == 'assistant' else None
        ts = d.get('timestamp') or ''
        if not isinstance(m, dict) or not m.get('usage') or ts <= since or m.get('model') == '<synthetic>':
            continue
        u = m['usage']
        seen[m.get('id') or ts] = (m.get('model') or '?', [u.get('input_tokens') or 0, u.get('cache_read_input_tokens') or 0,
                                                          u.get('cache_creation_input_tokens') or 0, u.get('output_tokens') or 0])
        last = max(last, ts)
    tot = {}
    for model, v in seen.values():
        t = tot.setdefault(model, [0, 0, 0, 0])
        for i in range(4):
            t[i] += v[i]
    return tot, last


def session_tag(sid):
    """What the notes keep of a session id: a short one-way tag, enough to know where the previous close ended (the
    id itself identifies the user's session and is not written to files that are handed back)."""
    return hashlib.sha256(sid.encode('utf-8')).hexdigest()[:8]


def usage_text(tot, sid, last):
    m = lambda n: '%.2fM' % (n / 1e6)
    parts = ['%s %s in + %s cache read + %s cache write + %s out = %s units' % (
        k, m(v[0]), m(v[1]), m(v[2]), m(v[3]), m(v[0] + 0.1 * v[1] + 1.25 * v[2] + 5 * v[3])) for k, v in sorted(tot.items())]
    return 'usage %s (session %s until %s)' % ('; '.join(parts), session_tag(sid), last[:19] + 'Z')


def units_of(v):
    return v[0] + 0.1 * v[1] + 1.25 * v[2] + 5 * v[3]


def cost_entry(a, today, tot=None, until=None):
    """The data row for one stage (tot: {model: [in, cache read, cache write, out]} or None; None values = not measured)."""
    units = {k: round(units_of(v), 1) for k, v in sorted((tot or {}).items())}
    return {'stage': str(a.stage), 'date': today, 'hours': a.hours, 'calls': a.calls, 'rounds': a.rounds,
            'retries': a.retries or 0, 'causes': sorted(set(a.cause)),
            'tokens': {k: v for k, v in sorted((tot or {}).items())} or None,
            'units': units or None, 'units_total': round(sum(units.values()), 1) if units else None, 'until': until,
            **({'survey_skipped': a.no_survey.strip()} if getattr(a, 'no_survey', None) else {})}


def add_cost(data, game, entry):
    """The sidecar dict with entry added; an entry of the same stage, date and until replaces its earlier run."""
    data = data or {'game': game, 'stages': []}
    key = lambda e: (e['stage'], e['date'], e.get('until'))
    data['stages'] = [e for e in data['stages'] if key(e) != key(entry)] + [entry]
    return data


def session_usage(folders):
    """(usage text, tot, last) for this session since its previous stage close; (None, None, None) without a transcript."""
    f = session_file(folders)
    if not f:
        return None, None, None
    sid = os.path.splitext(os.path.basename(f))[0]
    since = ''
    for g in glob.glob(os.path.join(ROOT, 'games', '*.md')):
        for t in re.findall(r'\(session (?:%s|%s) until (\S+?)Z\)' % (re.escape(session_tag(sid)), re.escape(sid[:8])),
                            open(g, encoding='utf-8', errors='replace').read()):         # the tag; older notes hold the id prefix
            since = max(since, t)
    files = [f] + glob.glob(os.path.join(os.path.splitext(f)[0], 'subagents', '*.jsonl'))
    tot, last = {}, ''
    for x in files:
        t, l = usage_of(open(x, encoding='utf-8', errors='replace'), since)
        last = max(last, l)
        for k, v in t.items():
            tot[k] = [a + b for a, b in zip(tot.get(k, [0, 0, 0, 0]), v)]
    return (usage_text(tot, sid, last), tot, last) if tot else (None, None, None)


def add_line(text, line):
    """games/<game>.md text with line as the last bullet of "## Stage log" (the section is made when missing)."""
    nl = '\r\n' if '\r\n' in text else '\n'
    m = re.search(r'(?m)^## Stage log[^\n]*\n', text)
    if not m:
        return text.rstrip('\r\n') + nl + nl + '## Stage log' + nl + line + nl
    nxt = re.search(r'(?m)^## ', text[m.end():])
    end = m.end() + nxt.start() if nxt else len(text)
    body = text[m.end():end].rstrip('\r\n')
    return text[:m.end()] + (body + nl if body else '') + line + nl + (nl if nxt else '') + text[end:]


# a `Stage:` line that still speaks of a counted check that failed or is open, or of a parked stage
STALE_STAGE = re.compile(r'(?i)\b(?:(?:failed|open) counted (?:check|attempt)|counted (?:check|attempt)s?\b[^.;]{0,30}?\b(?:failed|fails|open|left)\b|'
                         r'(?:game|stage|[AB][0-3]) (?:is )?parked\b|parked at [AB][0-3])')
STAGE_PARA = re.compile(r'(?m)^Stage:[^\n]*(?:\n(?!\s*\n|#|[-*] |[A-Z][\w ]{0,30}:)[^\n]+)*')       # the line and what it wraps onto


def stale_stage(notes):
    """The words of the notes' `Stage:` line(s) that speak of a failed or open counted check, else None."""
    for m in STAGE_PARA.finditer((notes or '').replace('\r\n', '\n')):
        w = STALE_STAGE.search(' '.join(m.group(0).split()))
        if w:
            return w.group(0)
    return None


def put_stage_line(notes, state):
    """The notes with every old `Stage:` line replaced by one `Stage: <state>`; what the old one said of the inputs stays.
    Notes without one are left as they are."""
    crlf, text = '\r\n' in notes, notes.replace('\r\n', '\n')
    old = [' '.join(m.group(0).split()) for m in STAGE_PARA.finditer(text)]
    if not old:
        return notes
    kept = next((m.group(0).strip() for m in (re.search(r'Inputs:.*?(?=\s*Start with:|$)', o) for o in old) if m), '')
    line = 'Stage: %s' % state + (' ' + kept.rstrip('.') + '.' if kept else '')
    first = [True]

    def swap(m):
        out, first[0] = line if first[0] else '', False
        return out
    text = STAGE_PARA.sub(swap, text)
    return text.replace('\n', '\r\n') if crlf else text


def diff_of(learncheck, rel):
    """(the notes at the merge base, every changed path, the new lesson files), or None without a merge base."""
    base = learncheck.merge_base()
    paths = learncheck.changed_files(base) if base else None
    if paths is None:
        return None
    added = [p for p in paths if learncheck.lesson_file(p) and not learncheck._at_base(base, p)]
    return learncheck._at_base(base, rel), paths, added


def notes_problems(game, text=None, diff=None):
    """The problems of games/GAME.md that stage close would fail on, each with the expected form: the format, and for the
    file itself (or a given diff) the rules of the change. text: that notes text instead of the file; diff: diff_of()'s
    triple instead of git's."""
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import doccheck
    import learncheck
    import stoplog
    rel = 'games/%s.md' % game
    if text is None:
        text = open(os.path.join(ROOT, rel), encoding='utf-8', newline='').read()
        diff = diff or diff_of(learncheck, rel)
    import notesfill
    bad = learncheck.notes_check(rel, text)
    if diff:                                                    # a tag or a lesson file the full check refuses
        old, paths, added = diff
        bad += learncheck.change_problems(rel, old.replace('\r\n', '\n'), text.replace('\r\n', '\n'), paths, added)
        if not old:                                             # a new game: its trouble lines state step and cost
            bad += learncheck.fact_problems(rel, text)
    bad += [x for x in [notesfill.problem(rel, text)] if x]
    rec = os.path.join(ROOT, 'docs', 'records', game + '.json')
    if not os.path.isfile(rec) or learncheck.rules_apply(json.load(open(rec, encoding='utf-8'))):
        cost = os.path.join(ROOT, COST_DIR, game + '.json')                  # a game still being built, or added after the cut-off
        bad += learncheck.game_rules(rel, text, learncheck.cards(), stoplog.with_commands(
            json.load(open(cost, encoding='utf-8')) if os.path.isfile(cost) else None, game))[0]
    if not os.path.isfile(rec):                                 # a finished game's old lines are never refused
        sys.path.insert(0, ROOT) if ROOT not in sys.path else None
        from nexclash import windowcheck
        bad += ['%s: %s' % (rel, x) for x in windowcheck.half_read(text)]
    cap = doccheck.GAME_BUDGET
    size = len(text.replace('\r\n', '\n').encode('utf-8'))
    return bad + (['%s: %d > %d bytes (size budget: consolidate, docs/MAINTAIN.md)' % (rel, size, cap)] if size > cap else [])


def selfcheck():
    a = argparse.Namespace(stage='2', note='engine.', hours=1.5, calls=120, rounds=1)
    line = log_line(a, '2026-01-02')
    bad = [] if line == '- 2026-01-02 stage 2 (engine): about 1.5 h, about 120 tool calls, 1 user round.' else [line]
    for src, want in (('# G\n\n## Stage log\n- a\n\n## Next session\nx\n', '# G\n\n## Stage log\n- a\nL\n\n## Next session\nx\n'),
                      ('# G\n', '# G\n\n## Stage log\nL\n'), ('## Stage log\n', '## Stage log\nL\n')):
        if add_line(src, 'L') != want:
            bad.append(repr(add_line(src, 'L')))
    rec = lambda ts, mid, model, i, cr, cw, o: json.dumps({'type': 'assistant', 'timestamp': ts, 'message': {
        'id': mid, 'model': model, 'usage': {'input_tokens': i, 'cache_read_input_tokens': cr,
                                             'cache_creation_input_tokens': cw, 'output_tokens': o}}})
    lines = [rec('2026-01-02T10:00:00.000Z', 'a', 'opus', 10, 1000000, 100000, 2000),
             rec('2026-01-02T10:00:01.000Z', 'a', 'opus', 10, 1000000, 100000, 2000),   # same message id: once
             rec('2026-01-02T11:00:00.000Z', 'b', 'opus', 0, 2000000, 0, 8000), '{"type": "user"}', 'not json']
    tot, last = usage_of(lines)
    if tot != {'opus': [10, 3000000, 100000, 10000]} or last != '2026-01-02T11:00:00.000Z':
        bad.append('usage_of %r %r' % (tot, last))
    if usage_of(lines, '2026-01-02T10:30:00Z')[0] != {'opus': [0, 2000000, 0, 8000]}:
        bad.append('usage_of since')
    want = 'usage opus 0.00M in + 3.00M cache read + 0.10M cache write + 0.01M out = 0.48M units (session %s until 2026-01-02T11:00:00Z)' % session_tag('abcdef12-3456')
    if usage_text(tot, 'abcdef12-3456', last) != want or 'abcdef12' in usage_text(tot, 'abcdef12-3456', last):
        bad.append('usage text must carry the one-way tag, not the session id: ' + usage_text(tot, 'abcdef12-3456', last))
    if not project_dirs(['C:/work/x.y'])[0].endswith('C--work-x-y') and os.name == 'nt':
        bad.append(project_dirs(['C:/work/x.y'])[0])
    vocab = {'none': '', 'pacing': '', 'toolkit-gap': ''}
    a = argparse.Namespace(stage='2', note='n', hours=1.5, calls=120, rounds=1, retries=2, cause=['pacing', 'pacing'])
    if cause_problem(2, ['pacing'], vocab) or cause_problem(0, [], vocab) or cause_problem(None, ['none'], vocab):
        bad.append('cause_problem accepts')
    for r, g, word in ((2, [], 'needs'), (2, ['none'], 'needs'), (1, ['bogus'], 'unknown'), (0, ['bogus'], 'unknown')):
        if word not in (cause_problem(r, g, vocab) or ''):
            bad.append('cause_problem refusal %r %r' % (r, g))
    if not log_line(a, '2026-01-02').endswith('1 user round, 2 retries (pacing).'):
        bad.append(log_line(a, '2026-01-02'))
    e = cost_entry(a, '2026-01-02', tot, last)
    if e['causes'] != ['pacing'] or e['units'] != {'opus': 475010.0} \
            or e['units_total'] != e['units']['opus'] or e['retries'] != 2 or e['tokens'] != {'opus': [10, 3000000, 100000, 10000]}:
        bad.append('cost_entry %r' % e)
    d = add_cost(None, 'g', e)
    d = add_cost(d, 'g', dict(e, calls=7))                       # the same stage, date and until: replaced, not doubled
    d = add_cost(d, 'g', dict(e, stage='3'))
    if [(x['stage'], x['calls']) for x in d['stages']] != [('2', 7), ('3', 120)]:
        bad.append('add_cost %r' % d)
    if cost_entry(a, '2026-01-02')['units'] is not None:
        bad.append('cost_entry without usage')
    tpl = open(os.path.join(ROOT, 'tools', 'templates', 'game_notes.md'), encoding='utf-8').read()
    rest = [x for x in notes_problems('g', tpl) if 'fill-in prompts' not in x]       # the template: right format, prompts unfilled
    if rest or len(rest) == len(notes_problems('g', tpl)):
        bad.append('notes template: format problems %r, or its unfilled prompts pass' % rest)
    broken = tpl.replace('- retries: [none:', '- retries: [nope:').replace('## Technique use', '## Technique usage')
    if len(notes_problems('g', broken)) < 2:
        bad.append('--dry-run misses a broken retries line / Technique use heading: %r' % notes_problems('g', broken))
    if not notes_problems('g', '# g\n'):
        bad.append('--dry-run passes notes without ## Lessons')
    for sv, ns, ok in ((None, None, False), ('d', None, True), (None, 'stage 1 design, survey not run', True), ('d', 'because', False),
                       (None, 'later', False), (None, '', False)):
        if (survey_problem(sv, ns) is None) != ok:
            bad.append('survey_problem %r %r' % (sv, ns))
    sk = argparse.Namespace(stage='1', note='n', hours=None, calls=None, rounds=None, retries=0, cause=[], no_survey='design only, no survey yet')
    if 'survey skipped: design only, no survey yet' not in log_line(sk, '2026-01-02') or cost_entry(sk, '2026-01-02')['survey_skipped'] != 'design only, no survey yet':
        bad.append('--no-survey reason not recorded')
    old = '## Next session\nStage: B2; one counted check\nfailed. Inputs: a.z80. Start with: fix it.\n\n## X\n'
    new = put_stage_line(old, 'B2 passed.')
    if not stale_stage(old) or new != '## Next session\nStage: B2 passed. Inputs: a.z80.\n\n## X\n' or stale_stage(new):
        bad.append('stale Stage line: %r' % new)
    if any(stale_stage('Stage: %s\n' % s) for s in ('B2 unparked; B3 next.', 'B2 passed. SD save (parked, Build).', 'B2 passed, one counted check passed.')):
        bad.append('a finished Stage line read as stale')
    if put_stage_line('# g\n', 'x') != '# g\n' or put_stage_line('Stage: a\r\n- b\r\n', 'c.') != 'Stage: c.\r\n- b\r\n':
        bad.append('put_stage_line line ends / no line')
    lesson = '## Lessons\n- [tool tools/runner.py] failed: a planted lesson for a tool that is not changed\n'
    reach = lambda paths: [x for x in notes_problems('g', lesson, ('', paths, [])) if 'not changed in this diff' in x]
    if not reach({'games/g.md'}) or reach({'games/g.md', 'tools/runner.py'}):
        bad.append('--dry-run passes a [tool] lesson whose tool the diff does not change (or refuses one it does): %r'
                   % reach({'games/g.md'}))
    told = '## Friction\n- retries: [local: the start keys tried four times]\n'
    asked = lambda old, t: [x for x in notes_problems('g', t, (old, set(), [])) if 'the cost inside the tag' in x]
    if not asked('', told) or asked('# g\n', told) or asked('', told.replace('[local: ', '[local: at B1; cost 4 runs; ')):
        bad.append('the step-and-cost form: not asked of a new game, asked of a released one, or refused when given')
    try:
        causes()
    except (OSError, ValueError, KeyError) as x:
        bad.append('vocabulary %s: %s' % (CAUSES, x))
    return bad


def main(argv):
    if argv == ['--selfcheck']:
        bad = selfcheck()
        print('stage_close selfcheck: %s' % ('OK' if not bad else 'FAIL %s' % bad))
        return 1 if bad else 0
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('game')
    ap.add_argument('--stage')
    ap.add_argument('--note', help='what the session did, a few words')
    ap.add_argument('--hours', type=float)
    ap.add_argument('--calls', type=int)
    ap.add_argument('--rounds', type=int)
    ap.add_argument('--retries', type=int, help='attempts lost to a toolkit / verifier mistake (needs --cause)')
    ap.add_argument('--cause', action='append', default=[], metavar='CAUSE', help='why (repeatable): `stage_close.py --causes` lists them')
    ap.add_argument('--survey', help='the survey folder, for the research database')
    ap.add_argument('--no-survey', metavar='REASON', help='close without a survey; the reason is recorded')
    ap.add_argument('--usage', help='token usage as another tool reports it (written to the notes as given)')
    ap.add_argument('--usage-from-claude', action='store_true', help="read this Claude Code session's token usage from its local transcript "
                    "(off by default: it opens your transcripts; writes model names, token counts and a one-way session tag into files you hand back)")
    ap.add_argument('--no-usage', action='store_true', help='leave usage out (the default)')
    ap.add_argument('--dry-run', action='store_true', help='only check games/GAME.md against the format rules (no --stage / --note needed); write and run nothing else')
    if argv == ['--causes']:     # the --cause vocabulary, one per line (A155)
        for k, v in sorted(causes().items()):
            print('%-16s %s' % (k, v))
        return 0
    a = ap.parse_args(argv)
    if a.dry_run:
        if not os.path.isfile(os.path.join(ROOT, 'games', a.game + '.md')):
            print('no games/%s.md: copy tools/templates/game_notes.md there first' % a.game)
            return 1
        bad = notes_problems(a.game)
        for b in bad:
            print('FAIL ' + b)
        import learncheck
        print(''.join(x + '\n' for x in learncheck.example(bad)), end='')
        print('stage_close --dry-run %s: %s (nothing written)' % (a.game, 'FAIL' if bad else 'PASS'))
        return 1 if bad else 0
    if not (a.stage and a.note):
        ap.error('--stage and --note are required (except with --dry-run)')
    why = survey_problem(a.survey, a.no_survey) or cause_problem(a.retries, a.cause, causes())
    if why:
        print(why)
        return 1
    tot = until = None
    if a.usage:
        a.usage = 'usage ' + a.usage
    elif a.usage_from_claude and not a.no_usage:
        a.usage, tot, until = session_usage([os.getcwd(), ROOT, os.path.dirname(ROOT)])
        if not a.usage:
            print('usage: no Claude Code transcript found for this folder; nothing recorded (--usage TEXT to give your own)')
    path = os.path.join(ROOT, 'games', a.game + '.md')
    if not os.path.isfile(path):
        print('no games/%s.md: write the game notes first' % a.game)
        return 1
    line = log_line(a)
    print(line)
    text = open(path, encoding='utf-8', newline='').read()
    new = add_line(text, line)
    if stale_stage(new):                 # a closed stage never leaves a failed or open counted check in the Stage line
        new = put_stage_line(new, '%s closed %s: %s.' % (a.stage, datetime.date.today().isoformat(), a.note.rstrip('.')))
        print('the old `Stage:` line spoke of a failed or open check: replaced')
    open(path, 'w', encoding='utf-8', newline='').write(new)
    cpath = os.path.join(ROOT, COST_DIR, a.game + '.json')
    old_cost = open(cpath, encoding='utf-8', newline='').read() if os.path.isfile(cpath) else None
    old = json.loads(old_cost) if old_cost is not None else None
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import stoplog                       # what failed in commands run without the runner: a fact of the run, not of memory
    os.makedirs(os.path.dirname(cpath), exist_ok=True)
    with open(cpath, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(stoplog.with_commands(add_cost(old, a.game, cost_entry(a, datetime.date.today().isoformat(), tot, until)), a.game),
                           indent=1, sort_keys=True) + '\n')
    steps = ([('kb add', [sys.executable, '-m', 'nexclash.kb', 'add', a.survey, '--game', a.game])] if a.survey else []) + [
        ('records views', [sys.executable, '-m', 'nexclash.records', 'views']),
        ('doccheck', [sys.executable, os.path.join('tools', 'doccheck.py')])]
    failed = []
    for name, cmd in steps:
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, encoding='utf-8', errors='replace')
        out = (r.stdout + r.stderr).strip()
        print('%-4s %s: %s' % ('OK' if r.returncode == 0 else 'FAIL', name, out if r.returncode else out.splitlines()[-1:] or ''))
        failed += [name] * (r.returncode != 0)
    if failed:   # a failed close writes nothing: a re-run after the fix must not double the log line / cost entry (A154)
        open(path, 'w', encoding='utf-8', newline='').write(text)
        if old_cost is None:
            os.remove(cpath)
        else:
            open(cpath, 'w', encoding='utf-8', newline='').write(old_cost)
        print('stage close: FAIL (%s); log line and cost entry taken back out: fix and run it again' % ', '.join(failed))
        return 1
    print('stage close: PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
