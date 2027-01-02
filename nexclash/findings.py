"""What was found wrong with a design, a build or a released game: one file a game, answered before the work goes on, counted by class.

    python -m nexclash.loopcheck findings                                  the overview, a line for each class of fault
    python -m nexclash.loopcheck findings looked TARGET --by WHO --what TEXT              somebody looked (also when nothing was found)
    python -m nexclash.loopcheck findings add TARGET --by WHO --class CLASS --what TEXT --evidence TEXT [--fatal] [--stage A1] [--version 1.1]
    python -m nexclash.loopcheck findings answer TARGET F1 --state planned --repair TEXT [--cause TEXT] [--caught B2=TEXT ...] [--missed TEXT]
    python -m nexclash.loopcheck findings check TARGET [--gate build|finish]
    python -m nexclash.loopcheck findings take GAME FOLDER/design/findings.json           the design's findings into the game's own file
TARGET: a file (FOLDER/design/findings.json, beside the design) or a game's name (docs/kb/findings/GAME.json). docs/DESIGN_CHECK.md "Findings".

Rules. A build does not start while a finding has no answer (`build`); a game is not finished while one has no class or no cause (`finish`).
A new version of a game names a finding with its cause and, for each stage that could have seen it, why it did not (`--feature`: the
version repairs nothing). "not known yet" is allowed and stays on the overview. A class that was fatal once or hit two games has a check
(docs/fault_classes.json "enforced_by") or a dated task with its owner. A finding of a class that has a check says why the check missed it
(unless `--by check`: an automatic check said it). A rule in a document is no check. Findings and versions before STRICT are counted, not judged.

A check that is not reliable yet is a WARNING and stops nothing; it becomes a stop once it is. Each entry of "enforced_by" is
{"by": the program, "since": day, "state": "warning" or "strict", "proof": the real case it failed on and the repaired one it passed,
"good": good designs or games it was run on, "false": false alarms among them, "strict_from": the day a warning is decided on again}.
The overview counts a class whose checks are all warnings as not closed. "task": {"date": the day it is done or decided on again, "owner", "what",
"missing": why it is not done yet}; a class may have both. What is past its day is OVERDUE: overdue() gives it, the overview tells it first, a
release stops on it (tools/release_check.py); CI does not, or a day alone would stop other work.
"also": other names of the same class: a finding may use them, it is counted under the one name.
"""
import datetime
import glob
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR, REGISTER, OPEN = 'docs/kb/findings', 'docs/fault_classes.json', 'docs/findings_open.json'
STRICT = '2026-12-31'                                    # findings and versions from this day on are judged
STATES = ('open', 'planned', 'repaired', 'left', 'no fault', 'counted')      # counted: taken over from older notes, before STRICT only
BY = ('builder', 'design check', 'check', 'look', 'board', 'player', 'owner', 'reviewer', 'later repair')
STAGES = ('A0', 'A1', 'B1', 'B2', 'B3', 'board', 'released')
DESPITE = ('none', 'rule', 'check')
UNKNOWN = 'not known yet'
FIELDS = {'id', 'date', 'by', 'stage', 'version', 'class', 'new_class', 'fatal', 'feature', 'what', 'evidence', 'repair', 'state', 'cause', 'why_not_caught',
          'why_missed', 'despite'}
MAX = 400                                                # characters a text


def today():
    return datetime.date.today().isoformat()


def words(text, n=3):
    return len(str(text or '').split()) >= n


def read(path, empty=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except FileNotFoundError:
        return empty


def write(path, data):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(json.dumps(data, indent=1, ensure_ascii=False) + '\n')


def place(target, root=ROOT):
    """A file, or a game's name -> the file"""
    return target if target.endswith('.json') else os.path.join(root, DIR, target + '.json')


def register(root=ROOT):
    return read(os.path.join(root, REGISTER), {'classes': {}})['classes']


def ready(ref):
    """"python nexclash/designstep_gaps.py" and the like: is the check named a program that exists?"""
    import sys
    sys.path.insert(0, os.path.join(ROOT, 'tools'))
    import knowledge
    return not ref.endswith(('.md', '.json')) and knowledge.resolves(ref)


def main_name(name, reg):
    """The class a name stands for: itself, or the one that has it under "also\""""
    return name if name in reg else next((k for k, c in reg.items() if name in c.get('also', ())), name)


def checks(cls):
    return (cls or {}).get('enforced_by') or []


def since(cls):
    return min((c.get('since') or '9' for c in checks(cls)), default='9')


def step_state(step, begun=None, reg=None):
    """A step of the design check: 'strict' or 'warning'. begun: the day a run began; a check that came later only warns there."""
    for cls in (register() if reg is None else reg).values():
        for c in checks(cls):
            if c['by'] == 'nexclash/designstep_%s.py' % step and (c['state'] == 'warning' or (begun or '9')[:10] < c['since']):
                return 'warning'
    return 'strict'


def check_problems(name, cls):
    out = []
    for c in checks(cls):
        if not ready(str(c.get('by'))):
            out.append('%s: enforced_by %s is no program here (a rule in a document is no check)' % (name, c.get('by')))
        if not re.fullmatch(r'20\d\d-\d\d-\d\d', c.get('since') or '') or c.get('state') not in ('warning', 'strict'):
            out.append('%s: %s: "since", a day, and "state", warning or strict' % (name, c.get('by')))
        elif c['since'] >= STRICT and not (words(c.get('proof'), 4) and isinstance(c.get('good'), int) and isinstance(c.get('false'), int)):
            out.append('%s: %s: "proof" (the real case), "good" and "false" (good games run, false alarms)' % (name, c['by']))
        elif c['state'] == 'strict' and c.get('false'):
            out.append('%s: %s gave %d false alarms on good games: "state" warning until it gives none' % (name, c['by'], c['false']))
        elif c['state'] == 'warning' and not re.fullmatch(r'20\d\d-\d\d-\d\d', c.get('strict_from') or ''):
            out.append('%s: %s: a warning needs "strict_from", the day it is decided on again' % (name, c['by']))
    return out


# --- one file ---------------------------------------------------------------------------------------------------------------------------
def form(data):
    """-> what is wrong with the file's form"""
    if not isinstance(data, dict) or not isinstance(data.get('findings'), list):
        return ['one object with "findings", a list']
    bad, ids = [], set()
    for i, f in enumerate(data['findings']):
        at = f.get('id') or 'findings[%d]' % i

        def no(text, at=at):
            bad.append('%s: %s' % (at, text))
        if not re.fullmatch(r'F\d+', f.get('id') or '') or f['id'] in ids:
            no('"id" F1, F2, .., each once')
        ids.add(f.get('id'))
        if set(f) - FIELDS:
            no('unknown field ' + ', '.join(sorted(set(f) - FIELDS)))
        for k, allowed in (('by', BY), ('state', STATES), ('stage', STAGES), ('despite', DESPITE)):
            if (k in ('by', 'state') or k in f) and f.get(k) not in allowed:
                no('"%s" is one of %s' % (k, ', '.join(allowed)))
        if f.get('state') == 'counted' and (f.get('date') or '9') >= STRICT:
            no('"counted" is for findings before %s' % STRICT)
        if not re.fullmatch(r'20\d\d-\d\d-\d\d', f.get('date') or ''):
            no('"date" 2026-12-31')
        if not words(f.get('what'), 2) and not f.get('version'):
            no('"what" was found (left out only for a version, when its notes section says it)')
        if not isinstance(f.get('why_not_caught', {}), dict) or set(f.get('why_not_caught') or {}) - set(STAGES):
            no('"why_not_caught" {"B2": "why this stage did not see it"}, stages %s' % ' '.join(STAGES))
        if any(len(str(f.get(k) or '')) > MAX for k in ('what', 'evidence', 'repair', 'cause', 'why_missed')):
            no('a text is at most %d characters' % MAX)
    return bad


def lacking(f, gate, reg, notes=None):
    """-> what one finding still lacks at a gate: 'build', 'finish' or 'version'"""
    out, cls = [], reg.get(main_name(f.get('class'), reg))
    if f.get('feature'):
        return [] if words(f.get('what')) else ['"what" the version adds']
    if f['state'] in ('open', 'counted') or not words(f.get('repair')):
        out.append('no answer: "state" %s and "repair" (what is done about it, or why it is none)' % ' / '.join(STATES[1:5]))
    if gate == 'build':
        return out
    if f['state'] == 'planned':
        out.append('its repair is still "planned"')
    own = f.get('new_class') or {}
    if cls is None and not words(own.get('means')):
        out.append('no class: one of %s, or a name of your own with "new_class": {"means": ".."}' % REGISTER)
    if cls is None and own and f.get('fatal') and not words(own.get('next_check')):
        out.append('a fatal new class: "new_class" needs "next_check", what a check could test')
    if not f.get('cause'):
        out.append('no "cause": what made it arise (or "%s")' % UNKNOWN)
    if not words(f.get('evidence')):
        out.append('no "evidence": address, frame, picture or measured number')
    if despite(f, cls) == 'check' and f['by'] != 'check' and not words(f.get('why_missed')):
        out.append('its class has a check (%s): "why_missed", why that check did not say it' % ', '.join(c['by'] for c in checks(cls)[:2]))
    if gate == 'version':
        if not f.get('why_not_caught'):
            out.append('no "why_not_caught": for each stage that could have seen it, why it did not (or "%s")' % UNKNOWN)
        if not words(f.get('what'), 2) and not re.search(r'(?m)^## (?:.*\()?%s\b' % re.escape(str(f.get('version'))), notes or ''):
            out.append('neither "what" nor a notes section "## %s ..."' % f.get('version'))
    return out


def despite(f, cls):
    """What stood against this fault when it was found: 'check', 'rule' (words only) or 'none'"""
    if f.get('despite'):
        return f['despite']
    if not cls:
        return 'none'
    if since(cls) < f['date']:
        return 'check'
    return 'rule' if (cls.get('rule_since') or '9') < f['date'] else 'none'


def gate(path, which, reg=None, looked=True):
    """-> why the work does not go on, or None. which: 'build' or 'finish'. looked: somebody must have written that he looked."""
    data, reg = read(path), register() if reg is None else reg
    how = 'python -m nexclash.loopcheck findings '
    if data is None or not (data.get('looked') or data.get('findings')):
        return ('nobody wrote down a look at this design: whoever checks it (a second pair of eyes, or you after a break) writes `%slooked %s --by "design check" '
                '--what ".."`, and `add` for each fault' % (how, path)) if looked else None
    bad = form(data)
    if bad:
        return '%s: %s' % (path, '; '.join(bad[:4]))
    rows = ['%s: %s' % (f['id'], x) for f in data['findings'] for x in lacking(f, which, reg)]
    return '%d finding%s of %s not settled: %s (`%sanswer`)' % (len({r.split(':')[0] for r in rows}), 's'[:len(rows) > 1], path, '; '.join(rows[:4]), how) if rows else None


def missing(source, target):
    """How many findings beside the design the game's own file does not hold as they are"""
    old = [{k: v for k, v in f.items() if k != 'id'} for f in read(target, {'findings': []})['findings']]
    return sum({k: v for k, v in f.items() if k != 'id'} not in old for f in read(source, {'findings': []})['findings'])


def merge(source, target):
    """The findings kept beside a design go into the game's own file: the same text is not taken twice. -> how many were new"""
    old, new = read(target, {'looked': [], 'findings': []}), read(source, {'findings': []})
    n = 0

    def key(f):
        return f.get('date'), f.get('what'), f.get('version')
    have = {key(f): f for f in old['findings']}
    for f in new.get('findings', []):
        if key(f) in have:
            q = have[key(f)]
            q.update(f, id=q['id'])
        else:
            n += 1
            have[key(f)] = dict(f, id='F%d' % (1 + max([int(q['id'][1:]) for q in old['findings']], default=0)))
            old['findings'].append(have[key(f)])
    old['looked'] = old.get('looked', []) + [x for x in new.get('looked', []) if x not in old.get('looked', [])]
    write(target, old)
    return n


# --- the repository -------------------------------------------------------------------------------------------------------------------
def files(root=ROOT, also=()):
    """-> {game: data}; also: more folders with files of the same form"""
    out = {}
    for d in (os.path.join(root, DIR), *also):
        for p in sorted(glob.glob(os.path.join(d, '*.json'))):
            q, g = read(p), os.path.basename(p)[:-5]
            out[g] = dict(q, findings=out[g]['findings'] + q['findings']) if g in out else q
    return out


def home(game, root=ROOT):
    """The game whose notes and findings a record shares: another dump of a game (an edition) has no games/<record>.md of its own"""
    if os.path.isfile(os.path.join(root, 'games', game + '.md')):
        return game
    doc = str(read(os.path.join(root, 'docs', 'records', game + '.json'), {}).get('doc') or '')
    return doc[:-3] if doc.endswith('.md') else game


def version_problem(game, version, root=ROOT, data=None):
    """-> why this version of the game may not be raised, or None"""
    game = home(game, root)
    data = read(place(game, root), {'findings': []}) if data is None else data
    mine = [f for f in data['findings'] if str(f.get('version')) == str(version)]
    if not mine:
        return ('%s %s has no finding: what was wrong with the version before, what made it arise and why no stage saw it. `python -m nexclash.loopcheck findings add '
                '%s --version %s ..`, then `answer`; a version that repairs nothing: `add .. --version %s --feature --what ".."`' % (game, version, game, version, version))
    reg = register(root)
    doc = os.path.join(root, 'games', game + '.md')
    notes = open(doc, encoding='utf-8').read() if os.path.isfile(doc) else ''
    rows = form(data) or ['%s: %s' % (f['id'], x) for f in mine for x in lacking(f, 'version', reg, notes)]
    return '%s %s: %s' % (game, version, '; '.join(rows[:4])) if rows else None


def later_versions(rec):
    """The versions after a record's first, with their day: [(version, date or '')]"""
    h = {}
    for e in (rec.get('mark') or {}).get('history') or []:
        h.setdefault(str(e['version']), e.get('date') or '')
    order = sorted(h, key=lambda v: [int(x) for x in re.findall(r'\d+', v)])
    return [(v, h[v]) for v in order[1:]]


def new_versions(game, rec, kept):
    """Those of them this rule asks about: dated from STRICT on, or with no day and not on the list `kept` of the older ones"""
    return [v for v, day in later_versions(rec) if v not in kept.get(game, ()) and not (day and day < STRICT)]


def tally(all_files, reg):
    """-> {class: {games, fatal, n, rule, check, open, unknown}}"""
    out = {}
    for game, data in all_files.items():
        for f in data['findings']:
            if f.get('feature'):
                continue
            name = main_name(f.get('class'), reg)
            c = out.setdefault(name or '(no class)', dict(games=set(), fatal=0, n=0, rule=0, check=0, open=0, unknown=0))
            c['games'].add(game)
            c['n'] += 1
            c['fatal'] += bool(f.get('fatal'))
            c['open'] += f['state'] in ('open', 'planned')
            c['unknown'] += (f.get('cause') or UNKNOWN) == UNKNOWN
            for k in ('rule', 'check'):
                c[k] += despite(f, reg.get(name)) == k
    return out


def due(row, cls):
    """A class that was fatal once or hit two games has neither a check nor a task"""
    if row['fatal'] < 1 and len(row['games']) < 2 or cls.get('enforced_by'):
        return False
    t = cls.get('task') or {}
    return not (t.get('owner') and words(t.get('what'), 4) and re.fullmatch(r'20\d\d-\d\d-\d\d', t.get('date') or ''))


def overdue(root=ROOT, day=None, rows=None):
    """What docs/fault_classes.json promised for a day before `day` (today): tasks not done, warnings not decided on -> lines, the most fatal
    first. The release check stops on them."""
    day, reg = day or today(), register(root)
    rows, out = tally(files(root), reg) if rows is None else rows, []
    for k, c in reg.items():
        r, t = rows.get(k, dict(fatal=0, games=())), c.get('task') or {}
        late = ['task of %s, %s: %s%s' % (t['date'], t.get('owner'), t.get('what'), '; missing: ' + t['missing'] if t.get('missing') else '')] if (t.get('date') or '9') < day else []
        late += ['%s, a warning to be made strict on %s, or a new day with its reason' % (q['by'], q['strict_from'])
                 for q in checks(c) if q.get('state') == 'warning' and (q.get('strict_from') or '9') < day]
        out += [(-r['fatal'], -len(r['games']), '%s (fatal %d, games %d): %s' % (k, r['fatal'], len(r['games']), x)) for x in late]
    return [x for _, _, x in sorted(out)]


def problems(root=ROOT):
    """The CI part -> what is wrong"""
    bad, reg = [], register(root)
    names = list(reg) + [n for c in reg.values() for n in c.get('also', ())]
    bad += ['%s: the name %s stands for two classes' % (REGISTER, n) for n in sorted({n for n in names if names.count(n) > 1})]
    for k, c in reg.items():
        if not re.fullmatch(r'[A-Z0-9]+(-[A-Z0-9]+)*', k) or not words(c.get('means'), 2):
            bad.append('%s: %s: a name in capitals and "means"' % (REGISTER, k))
        bad += ['%s: %s' % (REGISTER, x) for x in check_problems(k, c)]
    everyone = files(root)
    for game, data in everyone.items():
        where = '%s/%s.json' % (DIR, game)
        if not os.path.isfile(os.path.join(root, 'games', game + '.md')):
            bad.append('%s: no games/%s.md' % (where, game))
        wrong = form(data)
        bad += ['%s: %s' % (where, x) for x in wrong]
        if not wrong and os.path.isfile(os.path.join(root, 'docs', 'records', game + '.json')):      # a held game's may stay open
            bad += ['%s: %s: %s' % (where, f['id'], x) for f in data['findings'] if f['date'] >= STRICT for x in lacking(f, 'finish', reg)]
    if not bad:
        for k, row in sorted(tally(everyone, reg).items()):
            if k in reg and due(row, reg[k]):
                bad.append('%s: %s was fatal %d times in %d games and has neither "enforced_by" nor a "task" {date, owner, what}' % (
                    REGISTER, k, row['fatal'], len(row['games'])))
    kept = read(os.path.join(root, OPEN), {'versions': {}})['versions']
    for p in sorted(glob.glob(os.path.join(root, 'docs', 'records', '*.json'))):
        game = os.path.basename(p)[:-5]
        if re.search(r'_ed[0-9a-f]{8}$', game):          # an edition: its base game's finding says it
            continue
        for v in new_versions(game, read(p), kept):
            why = version_problem(game, v, root, everyone.get(home(game, root), {'findings': []}))
            if why:
                bad.append('docs/records/%s.json: %s' % (game, why))
            why = saves_problem(read(p), root)
            if why:
                bad.append('docs/records/%s.json: %s: %s' % (game, v, why))
    return bad


def saves_problem(rec, root=ROOT):
    """A new version of a game whose saves still go to tape (nexclash/sdengine.py update_problem) -> why it is refused, or None"""
    p = os.path.join(root, 'docs', 'audit_open.json')
    if not os.path.isfile(p) or rec.get('engine') not in read(p).get('sd', ()):
        return None
    from . import sdengine
    return sdengine.update_problem(rec, root)


def module_of(ref):
    """'nexclash/designstep_gaps.py' or 'nexclash.gate.judge' -> 'designstep_gaps', 'gate'"""
    return os.path.basename(ref)[:-3] if ref.endswith('.py') else (ref.split('.') + [''])[1]


def called(root=ROOT):
    """The modules a run or CI reaches: from the runner, the auto command, the merge checks and every engine, through their imports."""
    src = {}
    for d in ('nexclash', 'tools', '.'):
        for p in glob.glob(os.path.join(root, d, '*.py')):
            src[os.path.basename(p)[:-3]] = open(p, encoding='utf-8', errors='replace').read()
    todo = ['runner', 'prepush', 'doccheck', 'gate', 'designcheck'] + [n for n in src if n.startswith('designstep')] + [n for n in src if n + '_hooks.asm' in src[n]]
    seen = set()
    while todo:
        n = todo.pop()
        if n in seen or n not in src:
            continue
        seen.add(n)
        for a, b in re.findall(r'^\s*(?:from\s+([\w.]+)\s+)?import\s+\(?([^\n#)]+)', src[n], re.M):
            todo += [w for w in re.findall(r'\w+', a.replace('.', ' ') + ' ' + re.sub(r'\bas \w+', '', b))]
        todo += re.findall(r'(?:nexclash\.|tools/|nexclash/)(\w+)', '\n'.join(x for x in src[n].splitlines() if 'argv' in x or "'-m'" in x or 'sys.executable' in x))
    return seen


def overview(root=ROOT, also=()):
    """-> the lines"""
    reg, all_files = register(root), files(root, also)
    rows, live = tally(all_files, reg), called(root)
    n = sum(r['n'] for r in rows.values())
    out = ['%d findings of %d games, %d fatal. Came back although a rule stood in a document: %d; although a check existed: %d.' % (
        n, len(all_files), sum(r['fatal'] for r in rows.values()), sum(r['rule'] for r in rows.values()), sum(r['check'] for r in rows.values())),
        '%-26s %5s %5s %5s %6s %6s %5s %6s  %s' % ('class', 'games', 'cases', 'fatal', 'b.rule', 'b.chk', 'open', 'cause?', 'check')]
    past = overdue(root, rows=rows)
    if past:
        out = ['OVERDUE, %d: do it, or give it a new day and say what is missing (docs/fault_classes.json):' % len(past)] + ['  ' + x for x in past] + out
    dead, closed = [], 0
    for k, r in sorted(rows.items(), key=lambda kv: (-kv[1]['fatal'], -len(kv[1]['games']), kv[0])):
        c = reg.get(k, {})
        refs = checks(c)
        warn = [q for q in refs if q.get('state') == 'warning']
        closed += bool(refs) and len(warn) < len(refs)
        dead += ['%s (%s)' % (x['by'], k) for x in refs if module_of(x['by']) not in live]
        t = c.get('task') or {}
        out.append('%-26s %5d %5d %5d %6d %6d %5d %6d  %s' % (k, len(r['games']), r['n'], r['fatal'], r['rule'], r['check'], r['open'], r['unknown'], (
            '%s%s since %s' % ('WARNING only: ' if len(warn) == len(refs) else '', ', '.join(module_of(x['by']) for x in refs[:3]), since(c)) if refs else
            'none; task of %s, %s' % (t['date'], t['owner']) if t else 'none')))
    out.append('b.rule / b.chk: cases that came although a rule stood in a document / although a check existed. cause?: "%s".' % UNKNOWN)
    out.append('%d of %d classes are closed (a check that stops the work); the others: a warning, a task or nothing.' % (closed, len(rows)))
    if dead:
        out.append('A check exists, but no stage, engine or CI step calls it: ' + ', '.join(sorted(set(dead))))
    late = [(g, f) for g, q in sorted(all_files.items()) for f in q['findings'] if f.get('version') and f['date'] >= STRICT and UNKNOWN in (
        [f.get('cause')] + list((f.get('why_not_caught') or {}).values()))]
    out += ['Later repair whose reason is still to be found: %s %s %s' % (g, f['version'], f['id']) for g, f in late]
    return out


# --- commands ---------------------------------------------------------------------------------------------------------------------------
def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog='loopcheck findings', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('what_to_do', nargs='?', default='overview', choices=('overview', 'looked', 'add', 'answer', 'check', 'take'))
    ap.add_argument('target', nargs='?')
    ap.add_argument('id', nargs='?')
    ap.add_argument('--also', action='append', default=[], metavar='DIR')
    for k in ('by', 'class', 'what', 'evidence', 'stage', 'version', 'state', 'repair', 'cause', 'missed', 'means', 'next-check', 'date'):
        ap.add_argument('--' + k)
    ap.add_argument('--caught', action='append', default=[], metavar='STAGE=WHY')
    ap.add_argument('--gate', choices=('build', 'finish'), default='finish')
    ap.add_argument('--fatal', action='store_true')
    ap.add_argument('--feature', action='store_true')
    a = ap.parse_args(argv)
    if a.what_to_do == 'overview':
        print('\n'.join(overview(also=a.also)))
        return 0
    if not a.target:
        ap.error('which file or game?')
    path = place(a.target)
    if a.what_to_do == 'take':
        if not a.id or not os.path.isfile(a.id):
            ap.error('take GAME FILE')
        print('%s: %d new' % (path, merge(a.id, path)))
        return 0
    if a.what_to_do == 'check':
        why = gate(path, a.gate)
        print('findings: ' + (why or 'every finding is settled (%s)' % a.gate))
        return 1 if why else 0
    data, day = read(path, {'looked': [], 'findings': []}), a.date or today()
    if a.what_to_do == 'looked':
        if a.by not in BY or not words(a.what):
            ap.error('--by one of %s, and --what was looked at' % ', '.join(BY))
        data.setdefault('looked', []).append({'date': day, 'by': a.by, 'what': a.what})
        said = 'looked'
    else:
        if a.what_to_do == 'add':
            f = {'id': 'F%d' % (1 + max([int(q['id'][1:]) for q in data['findings']], default=0)), 'date': day, 'state': 'open'}
            data['findings'].append(f)
        else:
            f = next((q for q in data['findings'] if q['id'] == a.id), None)
            if f is None:
                ap.error('no finding %s in %s' % (a.id, path))
        new = {'by': a.by, 'stage': a.stage, 'version': a.version, 'class': getattr(a, 'class'), 'what': a.what, 'evidence': a.evidence, 'repair': a.repair, 'state': a.state,
               'cause': a.cause, 'why_missed': a.missed}
        f.update({k: v for k, v in new.items() if v is not None})
        for k in ('fatal', 'feature'):
            if getattr(a, k):
                f[k] = True
        if a.feature:
            f.update(state='no fault', by=f.get('by') or 'builder')
        if a.means:
            f['new_class'] = {'means': a.means, **({'next_check': a.next_check} if a.next_check else {})}
        if a.caught:
            f.setdefault('why_not_caught', {}).update(dict(x.split('=', 1) for x in a.caught))
        said, reg = f['id'], register()
        if f.get('class') and main_name(f['class'], reg) != f['class']:
            print('%s is another name of %s: written as that' % (f['class'], main_name(f['class'], reg)))
            f['class'] = main_name(f['class'], reg)
        cls = reg.get(f.get('class'))
        if f.get('class') and cls is None and not f.get('new_class'):
            ap.error('no class %s in %s: one of %s, or --means ".." for a new one' % (f['class'], REGISTER, ' '.join(sorted(reg))))
        if despite(f, cls) == 'check' and f['by'] != 'check' and not f.get('why_missed'):
            print('%s has a check (%s): say why it missed this one (--missed ".."): the check needs a repair, or the design never went through it' % (f['class'], ', '.join(c['by'] for c in checks(cls))))
    bad = form(data)
    if bad:
        ap.error('; '.join(bad[:3]))
    write(path, data)
    print('%s: %s written' % (path, said))
    return 0


def selfcheck():
    """-> failures"""
    import tempfile
    bad = []

    def want(ok, what):
        if not ok:
            bad.append('findings: ' + what)
    ok = {'by': 'nexclash/gate.py', 'since': '2026-12-31', 'state': 'strict', 'proof': 'fails the design as it was', 'good': 2, 'false': 0}
    reg = {'GAPS': {'means': 'a gap is filled', 'enforced_by': [ok], 'rule_since': '2026-12-01'}, 'WIPE': {'means': 'left on a wipe'}}
    f = {'id': 'F1', 'date': '2026-12-31', 'by': 'design check', 'state': 'open', 'what': 'the gap between the legs is filled'}
    want(lacking(f, 'build', reg), 'an unanswered finding lets the build start')
    f.update(state='planned', repair='the gap is opened')
    want(not lacking(f, 'build', reg), 'an answered finding stops the build')
    want(len(lacking(f, 'finish', reg)) == 4, 'no class, cause and evidence, a planned repair: %s' % lacking(f, 'finish', reg))
    f.update(state='repaired', cause='size rule', evidence='picture 0x9400, line 12', **{'class': 'GAPS'})
    want(not lacking(f, 'finish', reg), 'a settled finding: %s' % lacking(f, 'finish', reg))
    want(despite(f, reg['GAPS']) == 'rule' and despite(dict(f, date='2027-01-02'), reg['GAPS']) == 'check', 'what stood against it')
    want(any('why_missed' in x for x in lacking(dict(f, date='2027-01-02'), 'finish', reg)), 'a check that missed is not asked about')
    want(not lacking(dict(f, date='2027-01-02', why_missed='the picture was not listed'), 'finish', reg), 'a reason why the check missed is refused')
    want(any('class' in x for x in lacking(dict(f, **{'class': 'NEW'}), 'finish', reg)) and not lacking(
        dict(f, new_class={'means': 'a kind of its own'}, **{'class': 'NEW'}), 'finish', reg), 'a class of the finder\'s own')
    want(any('why_not_caught' in x for x in lacking(dict(f, version='1.1'), 'version', reg)) and not lacking(
        dict(f, version='1.1', why_not_caught={'B2': UNKNOWN}), 'version', reg), 'a later repair and its two answers')
    g = {k: v for k, v in dict(f, version='1.1', why_not_caught={'B2': 'x'}).items() if k != 'what'}
    want(lacking(g, 'version', reg, '## 1.2 (x)') and not lacking(g, 'version', reg, '## 1.1 (2026-12-30): gaps'), 'the notes section stands for "what"')
    want(due(dict(fatal=1, games={'a'}), {}) and due(dict(fatal=0, games={'a', 'b'}), {}) and not due(dict(fatal=0, games={'a'}), {}) and not due(
        dict(fatal=1, games={'a'}), {'task': {'date': '2026-12-31', 'owner': 'toolkit', 'what': 'test every wipe in the replay'}}), 'which class needs a check')
    want(form({'findings': [dict(f, state='done')]}) and form({'findings': [f, f]}) and not form({'findings': [f]}), 'the form')
    with tempfile.TemporaryDirectory() as t:
        a, b = os.path.join(t, 'a.json'), os.path.join(t, 'sub', 'b.json')
        want('nobody' in str(gate(a, 'build', reg)) and gate(a, 'build', reg, looked=False) is None, 'no look written down')
        write(a, {'looked': [{'date': '2026-12-31', 'by': 'builder', 'what': 'all pictures'}], 'findings': []})
        want(gate(a, 'build', reg) is None, 'a look that found nothing')
        write(a, {'findings': [f, dict(f, id='F2', state='open')]})
        want('F2' in str(gate(a, 'build', reg)) and 'F1' not in str(gate(a, 'build', reg)), 'the gate names the open one')
        want((missing(a, b), merge(a, b), merge(a, b)) == (2, 1, 0) and missing(b, b) == 0, 'the same finding taken twice')
        for d in ('docs/records', 'games', DIR):
            os.makedirs(os.path.join(t, d))
        write(os.path.join(t, REGISTER), {'classes': reg})
        rec = {'mark': {'history': [{'version': '1.0', 'date': '2026-12-01'}, {'version': '1.1', 'date': '2026-12-02'}, {'version': '1.2', 'date': None}]}}
        write(os.path.join(t, 'docs', 'records', 'g.json'), rec)
        with open(os.path.join(t, 'games', 'g.md'), 'w') as q:
            q.write('## 1.2 (2026-12-31): gaps\n')
        got = problems(t)
        want(len(got) == 1 and 'g 1.2 has no finding' in got[0], 'a new version without a finding: %s' % got)
        write(os.path.join(t, OPEN), {'versions': {'g': ['1.2']}})
        want(not problems(t), 'a version on the open list: %s' % problems(t))
        os.remove(os.path.join(t, OPEN))
        write(os.path.join(t, DIR, 'g.json'), {'findings': [dict(f, version='1.2', why_not_caught={'A1': UNKNOWN})]})
        want(not problems(t), 'a new version with its finding: %s' % problems(t))
        h = os.path.join(t, 'docs', 'records', 'h.json')             # another dump of g, with g's notes: its finding stands in g's file
        write(h, dict(rec, doc='g.md'))
        want(not problems(t), "an edition's new version with the finding in the game's file: %s" % problems(t))
        write(h, dict(rec, doc='k.md'))
        want(any('k 1.2 has no finding' in x for x in problems(t)), "an edition's new version with no finding: %s" % problems(t))
        os.remove(h)
        os.mkdir(os.path.join(t, 'nexclash'))                        # its engine is on the list of those that still save to tape
        for src, sd, n in (('', ['g'], 1), ('sdengine.install(self, X)', ['g'], 0), ('', [], 0)):
            write(os.path.join(t, 'docs', 'audit_open.json'), {'sd': sd})
            write(os.path.join(t, 'docs', 'records', 'g.json'), dict(rec, engine='g'))
            with open(os.path.join(t, 'nexclash', 'g.py'), 'w') as q:
                q.write(src)
            want(len(problems(t)) == n, 'a new version that saves to tape (%s, %s): %s' % (src, sd, problems(t)))
        write(os.path.join(t, DIR, 'g.json'), {'findings': [dict(f, version='1.2', why_not_caught={'A1': 'x'}, fatal=True, **{'class': 'WIPE'})]})
        want(any('WIPE was fatal' in x for x in problems(t)), 'a fatal class with neither check nor task: %s' % problems(t))
        # a day that has passed: told first, the most fatal first, and no red for it
        soft = dict(ok, state='warning', strict_from='2027-01-15')
        late = {'WIPE': {'means': 'left on a wipe', 'also': ['LEFT-ON'], 'task': {'date': '2027-01-02', 'owner': 'toolkit', 'what': 'test every wipe in the replay', 'missing': 'no list of them'}},
                'GAPS': {'means': 'a gap is filled', 'enforced_by': [soft]}, 'OTHER': {'means': 'not yet due', 'task': {'date': '2027-02-01', 'owner': 'toolkit', 'what': 'later'}}}
        write(os.path.join(t, REGISTER), {'classes': late})
        write(os.path.join(t, DIR, 'g.json'), {'findings': [dict(f, version='1.2', why_not_caught={'A1': 'x'}, fatal=True, **{'class': 'LEFT-ON'})]})
        got = [overdue(t, day) for day in ('2027-01-02', '2027-01-03', '2027-01-16')]
        want([len(x) for x in got] == [0, 1, 2] and got[1][0].startswith('WIPE (fatal 1, games 1): task of 2027-01-02') and 'missing: no list' in got[1][0] and
             'GAPS' in got[2][1], 'what is past its day: %s' % got)
        want(not problems(t) and tally(files(t), late)['WIPE']['fatal'] == 1, "a finding under a class's other name: %s" % problems(t))
        late['GAPS']['also'] = ['LEFT-ON']
        write(os.path.join(t, REGISTER), {'classes': late})
        want(any('LEFT-ON stands for two' in x for x in problems(t)), 'one name for two classes')
        write(os.path.join(t, REGISTER), {'classes': {'X': {'means': 'a made-up one', 'enforced_by': [dict(ok, by='docs/DESIGN_CHECK.md')]}}})
        want(any('is no program' in x for x in problems(t)), 'a document taken for a check')
    want(not check_problems('X', {'enforced_by': [ok]}) and all(check_problems('X', {'enforced_by': [dict(ok, **q)]}) for q in (
        {'false': 1}, {'state': 'warning'}, {'proof': ''}, {'state': 'maybe'})), 'a strict check with false alarms, a warning without a day, no proof')
    w = {'S': {'enforced_by': [dict(ok, by='nexclash/designstep_gaps.py')]}}
    want((step_state('gaps', None, w), step_state('gaps', '2026-12-30T10:00', w), step_state('hooks', None, w)) == ('strict', 'warning', 'strict'), 'a run begun before the check')
    return bad
