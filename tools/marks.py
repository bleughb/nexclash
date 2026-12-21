#!/usr/bin/env python3
"""Check marks: how well a game has been checked, kept per version (owner, 2026-12-21). docs/BULK.md "Check marks".

    python tools/marks.py list [--counts]                    every record's shown mark (none: '-')
    python tools/marks.py history GAME                       the game's versions and the mark each earned
    python tools/marks.py derive [GAME ...] [--write] [--force]   the first marks and history from the records' evidence
    python tools/marks.py set GAME MARK [--version V --who W --date D --machine M --frames N --reach TEXT --note TEXT]
    python tools/marks.py version GAME V [--build MD5 --note TEXT]   a new release in the history (the mark carries forward)
    python tools/marks.py demote GAME --reason TEXT --proof TEXT [--version V]   a proven regression in release V
    python tools/marks.py release GAME --beta [--pr N] [--apply]  the beta release after B2 (the default since 2026-12-21)
    python tools/marks.py labels [--apply] [--repo OWNER/NAME]    the `mark: X` label (the shown mark) on each game's PR
    python tools/marks.py rules                               the rule register (tools/build_rules.json)
    python tools/marks.py stamp GAME [--rules ID,ID] [--date D]   the rules the current build was built under
    python tools/marks.py board GAME --board NAME --result pass|fail [--date D --who W --build MD5 --note TEXT]
    python tools/marks.py flags [GAME ...] [--behind] [--rule ID] [--board] [--limit N] [--json]   one line per game
    python tools/marks.py --selfcheck                         synthetic records only, no game data

The marks, highest first:
  gold    a person played it 100% (finished, or reached the ending): who, date, machine
  silver  a whole-recording replay passed (B3): frames, how far the recording reaches; "no finish proof" when the
          record has none (it cannot be rechecked without its recording)
  bronze  a brief test by a person: who, date
  beta    passed the stages up to B2, not B3: the reason
Each record's "mark" keeps a history: per version its date, build checksum, a note of what changed and the mark that
version earned with its evidence. The game shows the highest mark any version earned, with that version ("bronze
(earned on v1.0)"); a new release carries it forward and does not restart at beta. It drops only on a proven
regression: a fault in a newer release than the marked one, shown by a failing check or a dated owner or player report
(`demote --proof`). Then beta, with the proof, until a recheck of a release with the fix (a B3 pass, or `set`). A
human mark (bronze, gold) never drops: the fault is listed with it (owner 2026-12-21). A fault in the marked build
itself is not a regression. The field is written by this tool and the runner, never by hand,
and is outside the recipe digests: setting it rebuilds and replays nothing.

derive reads only what the records already say: verified.replay "finish proof" -> silver; a stamped record whose
status.software states a whole-recording replay that passed (IDENTICAL, or a frame count) -> silver, "no finish
proof"; a pending stamp, chapter-only coverage, PARTIAL / unstamped builds or an open B3 -> uncertain (no silver);
owner-dated play or check notes in status.hardware -> bronze, on the version a note names (else the record's own);
"(to be fixed)" there is listed as a known fault, not a regression. It never derives gold (only `set`, from the
owner's own words). Without --write it changes nothing; with it, only records with no mark or a derived one are
written (--force: every one).

Rule flags (owner 2026-12-22: "this needs to scale for 100's of games, so, flags are needed"). tools/build_rules.json
lists the standing defaults that change builds, one line each (id, date, text). mark.rules is the build stamp: the rule
ids, the build checksum and the date; a B2 pass stamps the rules in force that day; no stamp, or one for another build,
is built under no rules. mark.board holds board results, each tied to a build's .nex MD5. `flags` reads only the
records (no emulator): RULES BEHIND (ids the build does not meet), HW PASS (a board pass on the current build), NEEDS
BOARD TEST (a board result on an earlier build only), BOARD FAIL, HW UNTIED (a hardware note with no build checksum).
Flags only report: nothing rebuilds.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKS = ('beta', 'bronze', 'silver', 'gold')                       # lowest first
HUMAN = ('bronze', 'gold')                      # a person's play: never demoted, its faults are listed
BY = ('derive', 'set', 'stage B2', 'stage B3', 'demote')
LABEL = 'mark: %s'
LABEL_COLOURS = {'beta': 'c5def5', 'bronze': 'cd7f32', 'silver': 'c0c0c0', 'gold': 'ffd700'}
LABEL_TEXT = {'beta': 'Check mark: passed up to B2, not B3', 'bronze': 'Check mark: a brief test by a person',
              'silver': 'Check mark: a whole-recording replay passed', 'gold': 'Check mark: a person played it 100%'}
NO_FINISH_PROOF = 'no finish proof'

WHOLE = re.compile(r'whole(?: [\w-]+){0,2} (?:recordings?|playthrough|RZX)|whole-recording|whole RZX|full RZX|'
                   r'full [\d,]+-frame replay', re.I)
PASSED = re.compile(r'IDENTICAL|\d[\d,]*(?: (?:\w+ )?frames|-frame)')
FRAMES = re.compile(r'(\d[\d,]*)(?: (?:\w+ )?frames|-frame)')
UNCERTAIN = ((re.compile(r'stamp[^;.]{0,40}pending|pending[^;.]{0,20}stamp'), 'the whole-recording stamp is pending'),
             (re.compile(r'\bPARTIAL\b|\bunstamped\b|not yet stamped'), 'PARTIAL or unstamped builds'),
             (re.compile(r'^chapters?\b', re.I), 'chapter-only coverage'))
OWNER = re.compile(r'by the (?:owner|user)\b|\((?:user|owner|[A-Z][a-z]+),? \d{4}-|\b[Uu]ser (?:reports|Next)\b')
DATE = re.compile(r'\d{4}-\d{2}-\d{2}')
MACHINE = re.compile(r'Kickstarter 3 Next|KS[23]\b|OverSpec|Tang board|real Next|Spectrum Next|a Next\b')
FAULT = re.compile(r'\(to be fixed\)')


def today():
    return datetime.date.today().isoformat()


def rec_path(name, root=ROOT):
    return os.path.join(root, 'docs', 'records', name + '.json')


def load(name, root=ROOT):
    p = rec_path(name, root)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else None


def save(rec, root=ROOT):
    """Write rec. Where only its mark changed, the file's other bytes stay as they are (its line endings and escapes:
    a record need not be in nexclash.records.save's form) and the mark goes last; else as records.save does."""
    p = rec_path(rec['name'], root)
    raw = open(p, 'rb').read().decode('utf-8') if os.path.exists(p) else None
    out = None
    if raw is not None and 'mark' in rec:
        eol = '\r\n' if '\r\n' in raw else '\n'
        old = json.loads(raw)
        body = raw.rstrip()
        cut = body.rfind(eol + ' "mark": ')
        head = body[:cut].rstrip().rstrip(',') if 'mark' in old and cut > 0 else body[:-1].rstrip()
        rest = lambda d: {k: v for k, v in d.items() if k != 'mark'}
        try:
            same = rest(json.loads(head + eol + '}')) == rest(rec) == rest(old)
        except ValueError:
            same = False
        if same and list(rec)[-1] == 'mark':
            m = json.dumps(rec['mark'], indent=1, ensure_ascii=False).replace('\n', eol + ' ')
            out = head + ',' + eol + ' "mark": ' + m + eol + '}' + eol
    if out is None:
        out = json.dumps(rec, indent=1, ensure_ascii=False) + '\n'
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(out)


def all_records(root=ROOT):
    d = os.path.join(root, 'docs', 'records')
    return [json.load(open(os.path.join(d, f), encoding='utf-8')) for f in sorted(os.listdir(d)) if f.endswith('.json')]


def level(rec):
    return (rec.get('mark') or {}).get('mark')


def rank(m):
    return MARKS.index(m) if m in MARKS else -1


def cell(rec):
    """The STATUS.md / game list text of a record's mark: '-' without one (nexclash.records.mark_cell)."""
    sys.path.insert(0, ROOT)
    from nexclash.records import mark_cell
    return mark_cell(rec)


def current_version(rec):
    """The version of the record's own build: its `version`, else 1.0."""
    return str(rec.get('version') or '1.0')


def build_of(outputs):
    o = outputs or {}
    x = o.get('sprites') or next(iter(o.values()), None) or {}
    return x.get('md5') if isinstance(x, dict) else None


def vkey(v):
    return [int(p) if p.isdigit() else -1 for p in re.split(r'\.', str(v))]


def entry(m, version, build=None, note=None, date=None):
    """The history entry of version (made when missing, in version order) -> the entry."""
    h = m.setdefault('history', [])
    e = next((x for x in h if x['version'] == version), None)
    if e is None:
        e = {'version': version, 'date': date, 'build': build, 'note': note or 'not recorded'}
        h.append(e)
        h.sort(key=lambda x: vkey(x['version']))
    else:
        for k, v in (('build', build), ('date', date)):
            if v and not e.get(k):
                e[k] = v
    return e


def versions(rec):
    """A new mark dict holding a history entry for each build the record knows: its own, and each rework with outputs
    and a numbered version (the earned marks come later)."""
    m = {}
    st = rec.get('verified') or rec.get('checked') or {}
    entry(m, current_version(rec), build_of(rec.get('outputs')), "the record's own build", st.get('date'))
    for x in rec.get('rework', []):
        if x.get('outputs') and re.match(r'\d+(\.\d+)*\Z', str(x.get('version', ''))):
            e = entry(m, str(x['version']), build_of(x['outputs']), 'rework %s' % x['name'])
            if e['note'] == 'not recorded':
                e['note'] = 'rework %s' % x['name']
            elif x['name'] not in e['note']:
                e['note'] += ', rework %s' % x['name']
    return m


def best(m):
    """The entry whose mark the game shows: the highest earned, the latest version of those. None: no mark earned."""
    earned = [e for e in m.get('history', []) if e.get('mark') in MARKS]
    if not earned:
        return None
    top = max(rank(e['mark']) for e in earned)
    return max((e for e in earned if rank(e['mark']) == top), key=lambda e: vkey(e['version']))


def refresh(m):
    """Set the shown fields of a mark dict from its history and its fault -> m. A fault (a proven regression) shows
    beta until it is fixed and rechecked, unless a person played the game (bronze or gold): that mark stays, the fault
    listed; every other release carries the highest mark forward."""
    e = best(m)
    for k in ('mark', 'version', 'date', 'by', 'evidence', 'note'):
        m.pop(k, None)
    if m.get('fault') and not (e and e['mark'] in HUMAN):
        f = m['fault']
        m.update(mark='beta', version=f['version'], date=f['date'], by='demote',
                 evidence={'reason': 'a proven regression in v%s: %s' % (f['version'], f['reason'])})
    if e and (not m.get('fault') or e['mark'] in HUMAN):     # a person's play is never undone: the fault stays listed
        m.update(mark=e['mark'], version=e['version'], date=e.get('earned'), by=e.get('by'), evidence=e.get('evidence'))
        if e.get('mark_note'):
            m['note'] = e['mark_note']
    order = ('mark', 'version', 'date', 'by', 'evidence', 'note', 'uncertain', 'fault', 'faults_fixed', 'rules', 'board', 'history')
    return dict(sorted(m.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order)))


def earn(m, version, mark, evidence, by, when, mark_note=None, build=None, note=None):
    """Version earns mark (never lower than what that version already earned) -> True when it changed."""
    e = entry(m, version, build, note)
    if rank(e.get('mark')) >= rank(mark):
        return False
    e.update(mark=mark, earned=when, by=by, evidence=evidence)
    e.pop('mark_note', None)
    if mark_note:
        e['mark_note'] = mark_note
    return True


def problems(rec, reg=None):
    """What is wrong with a record's mark: [] for none or a well-formed one (reg: the rule register, default the file)."""
    m = rec.get('mark')
    if m is None:
        return []
    n, bad = rec.get('name', '?'), []
    if not isinstance(m, dict) or m.get('mark') not in MARKS:
        return ['%s: mark is not one of %s' % (n, ', '.join(MARKS))]
    h = m.get('history') or []
    if not h:
        bad.append('%s: mark has no version history' % n)
    for e in h:
        if e.get('mark') is None:
            continue
        if e['mark'] not in MARKS or e.get('by') not in BY or not DATE.fullmatch(str(e.get('earned', ''))):
            bad.append('%s: v%s: mark, by or earned date malformed' % (n, e.get('version')))
            continue
        need = {'gold': ('who', 'date', 'machine'), 'bronze': ('who', 'date'), 'silver': ('frames', 'reach'),
                'beta': ('reason',)}[e['mark']]
        miss = [k for k in need if k not in (e.get('evidence') or {})]
        if miss:
            bad.append('%s: v%s: a %s mark needs evidence %s' % (n, e['version'], e['mark'], ', '.join(miss)))
        if e['mark'] == 'gold' and e.get('by') != 'set':
            bad.append('%s: v%s: gold only by `set`, from the owner\'s own words' % (n, e['version']))
    f = m.get('fault')
    if f and not (f.get('proof') and f.get('version') and f.get('reason')):
        bad.append('%s: a demotion needs its proof, the version and the reason' % n)
    bad += stamp_problems(n, m, reg)
    want = refresh(json.loads(json.dumps(m)))
    if any(want.get(k) != m.get(k) for k in ('mark', 'version')):
        bad.append('%s: the shown mark %s v%s is not the history\'s %s v%s' % (n, m.get('mark'), m.get('version'),
                                                                              want.get('mark'), want.get('version')))
    return bad


VERSION_IN = re.compile(r'(?<![\w.])v?(\d+\.\d+)\b(?![.\d])')


def human(rec):
    """Owner-dated play or check notes in status.hardware -> {version or None: {who, date, machine, text}}, the latest
    note of each version (None: the note names no version)."""
    hw = (rec.get('status') or {}).get('hardware') or ''
    out = {}
    for part in re.split(r';\s*|\.\s+(?=[A-Z])', hw):
        dates = DATE.findall(part)
        if not dates or not OWNER.search(part):
            continue
        mach = MACHINE.search(part) or MACHINE.search(hw.split(':')[0])
        clean = re.sub(r'System/Next [\d.]+\w*|core [\d.]+|NXC [\d.]+', '', part.split(' by the ')[0])
        ver = VERSION_IN.search(clean)
        got = {'who': 'owner', 'date': max(dates), 'machine': mach.group(0) if mach else 'not stated', 'text': part.strip()[:200]}
        k = ver.group(1) if ver else None
        if k not in out or got['date'] > out[k]['date']:
            out[k] = got
    return out


def gold_hint(rec):
    """A hardware note that may describe a full play: listed for the owner, never turned into gold."""
    hw = (rec.get('status') or {}).get('hardware') or ''
    return bool(OWNER.search(hw) and re.search(r'\b(finished|completed|to the end(ing)?|reached the ending)\b', hw, re.I))


def silver_evidence(rec, sw=None):
    """{frames, reach, replay, date} of a record's whole-recording replay (frames None when the record does not say)."""
    sw = (rec.get('status') or {}).get('software', '') if sw is None else sw
    texts = [sw] + [x.get('scope', '') for x in rec.get('results') or [] if isinstance(x, dict)]
    frames = next((int(m.group(1).replace(',', '')) for t in texts for m in [FRAMES.search(t or '')] if m), None)
    roles = [i.get('role', '') for i in (rec.get('inputs') or {}).get('recordings', []) if i.get('role')]
    return {'frames': frames, 'reach': (roles[0] if roles else sw)[:200],
            'replay': (rec.get('verified') or {}).get('replay') or 'differential', 'date': (rec.get('verified') or {}).get('date')}


def derive(rec, when=None):
    """The mark the record's existing evidence gives, with its version history -> (mark dict, uncertain reasons)."""
    when = when or today()
    st = rec.get('status') or {}
    sw, nx, hw = st.get('software', '') or '', st.get('next', '') or '', st.get('hardware', '') or ''
    v = rec.get('verified') or {}
    fp = v.get('replay') == 'finish proof'
    unc = [why for rx, why in UNCERTAIN if rx.search(sw) or (why.startswith('the whole') and rx.search(nx))]
    if fp and re.match(r'B3\b', nx):
        unc.append('a finish proof, but B3 is still open (status.next)')
    whole = bool(v) and (fp or (WHOLE.search(sw) and PASSED.search(sw)))
    m, cur = versions(rec), current_version(rec)
    if unc:
        m['uncertain'] = '; '.join(unc)
    if whole and not unc:
        earn(m, cur, 'silver', silver_evidence(rec), 'derive', when, None if rec.get('finish_proof') else NO_FINISH_PROOF)
    for ver, h in human(rec).items():
        earn(m, ver or cur, 'bronze', h, 'derive', when, note='named in the hardware notes' if ver else None)
    fault = FAULT.search(hw)
    if fault:                                   # a fault noted with the play itself: not a regression of an earlier version
        m['known_fault'] = hw[max(0, fault.start() - 120):fault.end()].strip()
    if best(m) is None:
        why = 'uncertain: ' + m['uncertain'] if unc else (
            'an edition: built from another dump, not verified' if rec.get('edition') and not v else
            'not verified' if not v else 'no whole-recording replay on record')
        earn(m, cur, 'beta', {'reason': why}, 'derive', when)
    return refresh(m), unc


def put(rec, mark, root=ROOT, write=True):
    """Set rec's mark (the dict, its shown fields refreshed from the history), keeping the mark field last; -> rec."""
    rec.pop('mark', None)
    rec['mark'] = refresh(mark)
    if write:
        save(rec, root)
    return rec


def shown(rec):
    m = rec.get('mark') or {}
    return '%s (earned on v%s)' % (m['mark'], m['version']) if m.get('mark') else 'none'


def recheck(m, version, when):
    """A recheck on version (a B3 pass, or `set`) clears a fault found in that version or an earlier one."""
    f = m.get('fault')
    if f and vkey(f['version']) <= vkey(version):
        m.setdefault('faults_fixed', []).append(dict(f, fixed=when, fixed_in=version))
        m.pop('fault')


def stage_passed(root, slug, stage, when=None, reg=None):
    """The runner after a stage passes: the current version earns beta (B2) or silver (B3, also the recheck that clears
    a regression found up to that version). The shown mark is the highest of any version: a new release carries it
    forward. A B2 pass also stamps the build with the rules in force that day (mark.rules). -> one line for the PASS text."""
    if stage not in ('B2', 'B3'):
        return ''
    rec = load(slug, root)
    if rec is None:
        return 'MARK: none set (no docs/records/%s.json)' % slug
    when, ver = when or today(), current_version(rec)
    m = json.loads(json.dumps(rec.get('mark') or {}))
    build = build_of(rec.get('outputs'))
    if stage == 'B2':
        earn(m, ver, 'beta', {'reason': 'B2 passed; B3 (the optional upgrade to silver) not run'}, 'stage B2', when, build=build)
        m['rules'] = {'ids': in_force(reg, when), 'build': build, 'date': when}
    else:
        earn(m, ver, 'silver', silver_evidence(rec), 'stage B3', when, None if rec.get('finish_proof') else NO_FINISH_PROOF, build)
        recheck(m, ver, when)
    put(rec, m, root)
    return 'MARK: %s; v%s passed %s (docs/records/%s.json)%s' % (shown(rec), ver, stage, slug, (
        '; RULES: stamped %d (python tools/marks.py flags %s)' % (len(m['rules']['ids']), slug) if stage == 'B2' else ''))


def demote(rec, reason, proof, version=None, when=None, root=ROOT, write=True):
    """A proven regression: a fault in release `version`, shown by `proof` (a failing check, or a dated owner or player
    report), that the version which earned the shown mark did not have. Refused for the marked version itself or an
    earlier one (that is a fault of the marked build, not a regression: `set` a lower mark there if it must go)."""
    m = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    version = version or current_version(rec)
    e = best(m)
    if not proof or not reason:
        raise ValueError('a demotion needs --proof (a failing check, or a dated owner or player report) and --reason')
    if e and vkey(version) <= vkey(e['version']):
        raise ValueError('v%s is not newer than v%s, which earned %s: not a regression' % (version, e['version'], e['mark']))
    entry(m, version, note='the release with the fault')
    m['fault'] = {'reason': reason, 'proof': proof, 'version': version, 'date': when or today(),
                  'over': '%s on v%s' % (e['mark'], e['version']) if e else 'none'}
    return put(rec, m, root, write)


def set_mark(rec, mark, a, root=ROOT, write=True):
    """`set`: version (default the current) earns mark from the owner's words or a check; also a recheck."""
    ev = {k: getattr(a, k) for k in ('who', 'date', 'machine', 'frames', 'reach', 'reason') if getattr(a, k, None) not in (None, '')}
    if mark == 'silver':
        ev = dict(silver_evidence(rec), **ev)
    m = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    ver = getattr(a, 'version', None) or current_version(rec)
    when = getattr(a, 'date', None) or today()
    note = getattr(a, 'note', None) or (NO_FINISH_PROOF if mark == 'silver' and not rec.get('finish_proof') else None)
    earn(m, ver, mark, ev, 'set', when, note)
    recheck(m, ver, when)
    bad = problems(dict(rec, mark=refresh(m)))
    if bad:
        raise ValueError('; '.join(bad))
    return put(rec, m, root, write)


def add_version(rec, version, build=None, note=None, root=ROOT, write=True):
    """A new release in the history: it earns nothing yet and the shown mark carries forward."""
    m = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    entry(m, version, build, note)
    return put(rec, m, root, write)


# ------------------------------------------------------------------------------------------- rule flags

RULES_FILE = os.path.join(ROOT, 'tools', 'build_rules.json')
RULE_ID = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
RESULTS = ('pass', 'fail')
HW_FLAGS = ('HW PASS', 'NEEDS BOARD TEST', 'BOARD FAIL', 'HW UNTIED', 'NO BOARD TEST')
_REG = {}


def register(path=RULES_FILE):
    """The rule register: [{id, date, text}] in file order (adding a rule is one line there). Refused: a malformed or
    repeated id, a date not YYYY-MM-DD, no text."""
    if path not in _REG:
        reg = json.load(open(path, encoding='utf-8'))
        seen = set()
        for r in reg:
            if not RULE_ID.fullmatch(str(r.get('id', ''))) or r['id'] in seen:
                raise ValueError('%s: rule id %r malformed or repeated' % (path, r.get('id')))
            if not DATE.fullmatch(str(r.get('date', ''))) or not r.get('text'):
                raise ValueError('%s: rule %s needs a date YYYY-MM-DD and a text' % (path, r['id']))
            seen.add(r['id'])
        _REG[path] = reg
    return _REG[path]


def in_force(reg=None, when=None):
    """The rule ids dated on or before `when` (default today), in register order."""
    reg, when = register() if reg is None else reg, when or today()
    return [r['id'] for r in reg if r['date'] <= when]


def stamp_problems(n, m, reg=None):
    """A malformed mark.rules (an unknown rule id included) or mark.board entry -> [problem]."""
    ids, bad = {r['id'] for r in (register() if reg is None else reg)}, []
    st = m.get('rules')
    if st is not None:
        if not isinstance(st, dict) or not isinstance(st.get('ids'), list) or not DATE.fullmatch(str(st.get('date', ''))):
            bad.append('%s: mark.rules needs ids (a list), build and date' % n)
        else:
            unknown = [i for i in st['ids'] if i not in ids]
            if unknown:
                bad.append('%s: mark.rules names unknown rule id(s) %s (tools/build_rules.json)' % (n, ', '.join(map(str, unknown))))
    for b in m.get('board') or []:
        if (not isinstance(b, dict) or b.get('result') not in RESULTS or not b.get('board') or not b.get('build')
                or not DATE.fullmatch(str(b.get('date', '')))):
            bad.append('%s: a mark.board entry needs build (the .nex MD5), board, date and result pass|fail: %r' % (n, b))
    return bad


def stamp(rec, ids=None, when=None, reg=None, root=ROOT, write=True):
    """Stamp the record's current build with rule ids (default: every rule in force on `when`). Refused: an unknown id."""
    reg = register() if reg is None else reg
    when = when or today()
    ids = in_force(reg, when) if ids is None else list(ids)
    known = [r['id'] for r in reg]
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise ValueError('unknown rule id(s) %s (tools/build_rules.json: %s)' % (', '.join(unknown), ', '.join(known)))
    m = json.loads(json.dumps(rec.get('mark') or {})) or derive(rec, when)[0]
    m['rules'] = {'ids': [i for i in known if i in ids], 'build': build_of(rec.get('outputs')), 'date': when}
    return put(rec, m, root, write)


def board(rec, name, result, when=None, who='owner', build=None, note=None, root=ROOT, write=True):
    """A board result for a build (default the current), tied to its .nex MD5. A pass is also a person's brief test: the
    version of that build earns bronze (who, date, machine), as the hardware notes do."""
    if result not in RESULTS or not name:
        raise ValueError('a board result needs --board and --result pass|fail')
    when = when or today()
    build = build or build_of(rec.get('outputs'))
    if not build:
        raise ValueError('the record has no build checksum (outputs) and no --build was given')
    m = json.loads(json.dumps(rec.get('mark') or {})) or derive(rec, when)[0]
    e = {'build': build, 'board': name, 'date': when, 'result': result, 'who': who}
    if note:
        e['note'] = note
    m.setdefault('board', []).append(e)
    m['board'].sort(key=lambda x: x['date'])
    if result == 'pass':
        ver = next((h['version'] for h in m.get('history', []) if h.get('build') == build), current_version(rec))
        earn(m, ver, 'bronze', {'who': who, 'date': when, 'machine': name}, 'set', when, build=build)
    return put(rec, m, root, write)


def flags(rec, reg=None):
    """The rule and hardware flags of a record, from its fields only -> {build, behind, stamped, hw, why}."""
    reg = register() if reg is None else reg
    m, cur = rec.get('mark') or {}, build_of(rec.get('outputs'))
    st = m.get('rules') or {}
    stamped = bool(st) and st.get('build') == cur
    have = set(st.get('ids') or []) if stamped else set()
    behind = [r['id'] for r in reg if r['id'] not in have]
    tests = m.get('board') or []
    mine = [b for b in tests if b.get('build') == cur]
    hw_note = (rec.get('status') or {}).get('evidence', {}).get('hardware', {}).get('level') == 'played on hardware' or human(rec)
    if mine:
        b = mine[-1]
        hw, why = ('HW PASS' if b['result'] == 'pass' else 'BOARD FAIL'), '%s %s' % (b['board'], b['date'])
    elif tests:
        b = tests[-1]
        hw, why = 'NEEDS BOARD TEST', 'last board %s %s %s on build %s' % (b['result'], b['board'], b['date'], str(b['build'])[:8])
    elif hw_note:
        hw, why = 'HW UNTIED', 'a hardware note, no build MD5: `board` ties one'
    else:
        hw, why = 'NO BOARD TEST', ''
    return {'build': cur, 'behind': behind, 'stamped': stamped, 'hw': hw, 'why': why,
            'stale_stamp': bool(st) and not stamped}


def flag_line(name, f, total):
    if not f['behind']:
        rules = 'rules ok'
    elif not f['stamped']:
        rules = 'RULES BEHIND: all %d (%s)' % (total, 'stamp is for another build' if f['stale_stamp'] else 'unstamped')
    else:
        rules = 'RULES BEHIND: ' + ', '.join(f['behind'])
    return '%-40s %-16s %s%s' % (name, f['hw'], rules, ' [%s]' % f['why'] if f['why'] and f['hw'] != 'NO BOARD TEST' else '')


def cmd_flags(a, recs=None, reg=None, out=print):
    """One line per game, then the counts; --behind / --rule ID / --board pick, --limit N takes a batch."""
    reg = register() if reg is None else reg
    if a.rule and a.rule not in [r['id'] for r in reg]:
        out('flags: unknown rule id %s' % a.rule)
        return 2
    recs = [r for r in (all_records() if recs is None else recs) if not a.games or r['name'] in a.games]
    rows = [(r['name'], flags(r, reg)) for r in recs]
    pick = [(n, f) for n, f in rows if (not a.behind or f['behind']) and (not a.rule or a.rule in f['behind'])
            and (not a.board or f['hw'] == 'NEEDS BOARD TEST')]
    if a.limit:
        pick = pick[:a.limit]
    if a.json:
        out(json.dumps([dict(f, name=n) for n, f in pick], indent=1))
        return 0
    for n, f in pick:
        out(flag_line(n, f, len(reg)))
    count = lambda k: sum(1 for _, f in rows if f['hw'] == k)
    out('flags: %d game(s), %d shown; rules behind %d (unstamped %d); %s' % (
        len(rows), len(pick), sum(1 for _, f in rows if f['behind']), sum(1 for _, f in rows if not f['stamped']),
        ', '.join('%s %d' % (k, count(k)) for k in HW_FLAGS)))
    return 0


# ------------------------------------------------------------------------------------------- GitHub labels

def gh(args, check=True):
    p = subprocess.run(['gh'] + args, capture_output=True, text=True)
    if check and p.returncode:
        raise RuntimeError('gh %s: %s' % (' '.join(args[:3]), p.stderr.strip()[:300]))
    return p.stdout


def norm(s):
    return re.sub(r'[^a-z0-9]+', '_', s.lower()).strip('_')


def game_prs(recs, prs):
    """{record name: PR} for each game's merged PR: head branch add-NAME (or add-NAME-SUFFIX, contrib-NAME), the latest
    merged; a branch two records could claim is left out. -> (matches, [unclear])."""
    names = {norm(r['name']): r['name'] for r in recs if not r.get('edition')}
    found, unclear = {}, []
    for p in prs:
        h = p['headRefName']
        m = re.match(r'(?:add|contrib)-(.+)$', h)
        if not m:
            continue
        key = norm(m.group(1))
        hits = [n for k, n in names.items() if key == k or key.startswith(k + '_')]
        if len(hits) > 1:
            hits = [n for k, n in names.items() if key == k]
        if len(hits) == 1 and key != norm(hits[0]) and any(k in key[len(norm(hits[0])):] for k in names if len(k) > 3):
            hits = []                                   # add-automania-dingo: two games in one PR, no one mark
        if len(hits) != 1:
            if hits or len(key) > 3:
                unclear.append('#%d %s' % (p['number'], h))
            continue
        n = hits[0]
        if n not in found or p['number'] > found[n]['number']:
            found[n] = p
    return found, unclear


def label_plan(recs, prs):
    """[(PR number, record, label to add, labels to take off)] for the PRs whose mark label is missing or wrong."""
    found, unclear = game_prs(recs, prs)
    by = {r['name']: r for r in recs}
    plan = []
    for n, p in sorted(found.items(), key=lambda kv: kv[1]['number']):
        m = level(by[n])
        if not m:
            continue
        have = [x['name'] for x in p.get('labels', [])]
        off = [x for x in have if x.startswith('mark: ') and x != LABEL % m]
        if LABEL % m not in have or off:
            plan.append((p['number'], n, LABEL % m, off))
    return plan, unclear


def cmd_labels(a):
    repo = a.repo
    if a.create:
        have = gh(['label', 'list', '-R', repo, '--limit', '200', '--json', 'name'])
        names = {x['name'] for x in json.loads(have or '[]')}
        for m in MARKS:
            if LABEL % m not in names:
                gh(['label', 'create', LABEL % m, '-R', repo, '--color', LABEL_COLOURS[m], '--description', LABEL_TEXT[m]])
                print('created label %r on %s' % (LABEL % m, repo))
    prs = json.loads(gh(['pr', 'list', '-R', repo, '--state', 'merged', '--limit', '2000',
                         '--json', 'number,headRefName,title,labels']))
    plan, unclear = label_plan(all_records(), prs)
    for num, n, lab, off in plan:
        print('%s #%d %s: %s%s' % ('APPLY' if a.apply else 'would label', num, n, lab, ' (off: %s)' % ', '.join(off) if off else ''))
        if a.apply:
            gh(['pr', 'edit', str(num), '-R', repo, '--add-label', lab] + sum((['--remove-label', x] for x in off), []))
    print('labels: %d PR(s) %s; %d branch(es) not matched to one game: %s' % (
        len(plan), 'labelled' if a.apply else 'to label (dry run: --apply)', len(unclear), ', '.join(unclear[:20]) or '-'))
    return 0


# ------------------------------------------------------------------------------------------- beta release

def release_steps(slug):
    return ['1 stage close for B2 and the lessons into the shared files: python tools/stage_close.py %s --stage B2 --note "..." '
            '(its doccheck and learncheck pass)' % slug,
            '2 the game PR on nexclash (record, notes, engine; the version and its mark in docs/records/%s.json; main merged in and '
            'python tools/prepush.py passing before the push) and the game\'s reference files on specnext' % slug,
            '3 the label (the shown mark: the highest any version earned): python tools/marks.py release %s --beta --pr N --apply' % slug,
            'B3 is optional: the upgrade to silver, gated on the owner\'s look, run later in bulk']


# stage_close's log line is "- DATE stage B2 (note)..." (older notes: "- DATE stage 2" or "- DATE B2"; A189)
B2_CLOSED = re.compile(r'^- \d{4}-\d{2}-\d{2} (?:stage (?:2|B2)|B2)\b', re.M)


def _views():
    """The record views (STATUS.md, VERIFICATION.md, verified.json) after a record changed: a game PR whose views are stale
    fails doccheck (A190). -> the files rewritten."""
    sys.path.insert(0, ROOT)
    from nexclash import records
    return records.views()


def cmd_release(a, root=ROOT, views=_views):
    if not a.beta:
        print('release: only --beta is defined (silver comes from a B3 pass)')
        return 2
    rec = load(a.game, root)
    if rec is None:
        print('release: no docs/records/%s.json' % a.game)
        return 1
    mk = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    earn(mk, current_version(rec), 'beta', {'reason': 'beta release after B2'}, 'stage B2', today(), build=build_of(rec.get('outputs')))
    put(rec, mk, root)                          # a new release carries the game's highest mark forward
    stale = views()
    m = level(rec)
    notes = os.path.join(root, 'games', rec['doc']) if rec.get('doc') else None
    closed = bool(notes and os.path.exists(notes) and B2_CLOSED.search(open(notes, encoding='utf-8').read()))
    print('release (beta) of %s v%s, mark %s' % (a.game, current_version(rec), shown(rec)))
    print('  record views: %s' % ('rewritten: ' + ', '.join(stale) if stale else 'up to date'))
    print('  B2 stage close in games/%s: %s' % (rec.get('doc'), 'found' if closed else 'NOT FOUND'))
    for s in release_steps(a.game):
        print('  ' + s)
    if a.pr and a.apply:
        gh(['pr', 'edit', str(a.pr), '-R', a.repo, '--add-label', LABEL % m])
        print('  labelled #%d %s' % (a.pr, LABEL % m))
    return 0 if closed else 1


# ------------------------------------------------------------------------------------------- selfcheck

def selfcheck():
    """Synthetic records in a temporary folder: derive, versions, carry-forward, regression, the stage hooks, labels."""
    import tempfile
    bad = []
    def want(ok, what):
        if not ok:
            bad.append(what)
    fp = {'name': 'fp', 'status': {'software': 'Verified against the recording', 'next': 'hardware'},
          'verified': {'date': '2026-12-01', 'replay': 'finish proof'}, 'finish_proof': {'made': '2026-12-01'},
          'inputs': {'recordings': [{'name': 'a.rzx', 'role': 'verify: a play to the ending'}]}}
    whole = {'name': 'wh', 'status': {'software': 'replay of the whole recording (12,345 frames), unit cases',
                                      'hardware': 'KS3: played by the owner 2026-11-26, good'}, 'verified': {'date': '2026-12-02'}}
    pend = {'name': 'pe', 'status': {'software': 'RZX replay verify; the whole recording on the final build: the stamp, pending'},
            'verified': {'date': '2026-12-02'}}
    chap = {'name': 'ch', 'status': {'software': 'Chapters 4 to 6 match every frame', 'hardware': 'not tried'}, 'verified': {'date': '2026-12-02'}}
    open3 = dict(fp, name='o3', status={'software': 'Verified against the recording', 'next': 'B3: the full replay'})
    brz = {'name': 'bz', 'version': '1.0', 'outputs': {'sprites': {'md5': 'aa'}},
           'rework': [{'name': 'v11', 'version': '1.1', 'outputs': {'sprites': {'md5': 'bb'}}, 'note': 'colour fix'}],
           'status': {'software': 'verified (2 RZX)', 'hardware': 'KS3 (System/Next 26.11a): played by the owner '
                      '2026-11-27, good; 1.1 checked by the owner in OverSpec 2026-11-30, good'}, 'verified': {'date': '2026-11-01'}}
    flt = dict(brz, name='fl', rework=[], status=dict(brz['status'], hardware='KS3: played by the owner 2026-11-27, the text is garbled (to be fixed)'))
    gold_text = dict(brz, name='gt', status=dict(brz['status'], hardware='KS3: finished by the owner 2026-12-01, good'))
    unv = {'name': 'ed', 'edition': 'fp', 'status': {'software': 'Built, NOT verified', 'hardware': 'Not tested.'}}
    got = {r['name']: derive(r, '2026-12-21') for r in (fp, whole, pend, chap, open3, brz, flt, gold_text, unv)}
    want(got['fp'][0]['mark'] == 'silver' and 'note' not in got['fp'][0] and got['fp'][0]['evidence']['reach'].endswith('ending'),
         'finish proof -> silver with its reach')
    want(got['wh'][0]['mark'] == 'silver' and got['wh'][0].get('note') == NO_FINISH_PROOF and got['wh'][0]['evidence']['frames'] == 12345,
         'whole-recording text -> silver, no finish proof, frames read')
    want(got['pe'][0]['mark'] == 'beta' and got['pe'][1], 'a pending stamp is uncertain beta')
    want(got['ch'][0]['mark'] == 'beta' and 'chapter' in got['ch'][0]['uncertain'], 'chapter-only coverage is uncertain')
    want(got['o3'][0]['mark'] == 'beta' and got['o3'][1], 'a finish proof with B3 open is uncertain')
    b = got['bz'][0]
    want(b['mark'] == 'bronze' and b['version'] == '1.1' and [e['version'] for e in b['history']] == ['1.0', '1.1']
         and all(e['mark'] == 'bronze' for e in b['history']) and b['history'][0]['evidence']['date'] == '2026-11-27'
         and b['history'][1]['build'] == 'bb', 'owner notes -> bronze on each version they name: %s' % b)
    want(got['fl'][0]['mark'] == 'bronze' and got['fl'][0].get('known_fault') and not got['fl'][0].get('fault'),
         'a fault noted with the marked play is listed, not a regression')
    want(all(m['mark'] != 'gold' for m, _ in got.values()) and gold_hint(gold_text), 'derive never gives gold; the hint is listed')
    want(got['ed'][0]['mark'] == 'beta' and 'edition' in got['ed'][0]['evidence']['reason'], 'an unverified edition is beta')
    want(not [x for n, (m, _) in got.items() for x in problems({'name': n, 'mark': m})], 'derived marks well formed: %s'
         % [x for n, (m, _) in got.items() for x in problems({'name': n, 'mark': m})])
    hb = refresh({'history': [{'version': '1.0', 'mark': 'bronze', 'earned': '2026-11-27', 'by': 'derive', 'evidence': {'who': 'owner', 'date': '2026-11-27'}},
                              {'version': '1.1', 'mark': None}],
                  'fault': {'reason': 'r', 'proof': 'a player report', 'version': '1.1', 'date': '2026-12-20', 'over': 'bronze on v1.0'}})
    want(hb['mark'] == 'bronze' and hb.get('fault') and cell({'mark': hb}) == 'bronze (earned on v1.0, fault open in v1.1)',
         'a human mark is never demoted; the fault is listed: %s' % cell({'mark': hb}))
    g = refresh({'history': [{'version': '1.0', 'mark': 'gold', 'earned': '2026-12-21', 'by': 'derive', 'evidence': {}}]})
    want(problems({'name': 'x', 'mark': g}), 'a derived gold without who/date/machine was accepted')
    want(cell({'mark': got['wh'][0]}) == 'silver (earned on v1.0, no finish proof)' and cell({}) == '-'
         and cell({'mark': got['pe'][0]}) == 'beta (earned on v1.0, uncertain)', 'status cell text: %s' % cell({'mark': got['wh'][0]}))
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        save(dict(whole, name='g', doc='g.md', version='1.0'), t)
        want(stage_passed(t, 'g', 'B2', '2026-12-21').startswith('MARK: beta') and level(load('g', t)) == 'beta', 'B2 -> beta')
        want(stage_passed(t, 'g', 'B3', '2026-12-22').startswith('MARK: silver') and level(load('g', t)) == 'silver', 'B3 -> silver')
        r = load('g', t)
        r['version'] = '1.1'
        save(r, t)
        line = stage_passed(t, 'g', 'B2', '2026-12-23')
        r = load('g', t)
        want(level(r) == 'silver' and r['mark']['version'] == '1.0' and 'earned on v1.0' in line
             and [(e['version'], e['mark']) for e in r['mark']['history']] == [('1.0', 'silver'), ('1.1', 'beta')],
             'a new release carries the highest mark forward: %s' % line)
        try:
            demote(r, 'aliens over the frame', 'owner report 2026-12-23', '1.0', '2026-12-23', t)
            bad.append('a fault in the marked version itself was taken as a regression')
        except ValueError:
            pass
        try:
            demote(r, 'aliens over the frame', '', '1.1', '2026-12-23', t)
            bad.append('a demotion with no proof was accepted')
        except ValueError:
            pass
        r = demote(r, 'aliens over the frame', 'owner report 2026-12-23 (KS3)', '1.1', '2026-12-23', t)
        want(level(r) == 'beta' and r['mark']['fault']['over'] == 'silver on v1.0' and cell(r) == 'beta (regression in v1.1; silver on v1.0 before)'
             and not problems(r), 'a proven regression demotes to beta with its proof: %s %s' % (cell(r), problems(r)))
        want('MARK: beta' in stage_passed(t, 'g', 'B2', '2026-12-24'), 'B2 does not clear a regression')
        r['version'] = '1.2'
        save(r, t)
        stage_passed(t, 'g', 'B3', '2026-12-24')
        r = load('g', t)
        want(level(r) == 'silver' and r['mark']['version'] == '1.2' and not r['mark'].get('fault')
             and r['mark']['faults_fixed'][0]['fixed_in'] == '1.2', 'a B3 recheck on the fixed release clears it')
        want(list(r)[-1] == 'mark', 'the mark is the last field')
        a = argparse.Namespace(who='owner', date='2026-12-25', machine=None, frames=None, reach=None, reason=None, note=None, version=None)
        try:
            set_mark(r, 'gold', a, t)
            bad.append('gold without a machine was set')
        except ValueError:
            pass
        a.machine = 'KS3'
        r = set_mark(r, 'gold', a, t)
        stage_passed(t, 'g', 'B3', '2026-12-26')
        want(level(load('g', t)) == 'gold', 'gold by set; a later B3 keeps it')
        r = add_version(load('g', t), '1.3', 'cc', 'new loader', t)
        want(level(r) == 'gold' and r['mark']['version'] == '1.2' and r['mark']['history'][-1]['version'] == '1.3',
             'add_version carries gold forward')
        want(stage_passed(t, 'nope', 'B2').startswith('MARK: none'), 'a game with no record')
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        raw = '{\r\n "name": "c",\r\n "doc": "Owner\\u2019s"\r\n}\r\n'
        open(rec_path('c', t), 'w', newline='').write(raw)
        stage_passed(t, 'c', 'B2', '2026-12-21')
        stage_passed(t, 'c', 'B3', '2026-12-22')
        got_raw = open(rec_path('c', t), 'rb').read().decode()
        want(got_raw.startswith(raw[:-5]) and '\n' not in got_raw.replace('\r\n', '') and got_raw.count('"mark": {') == 1
             and level(load('c', t)) == 'silver', 'a CRLF record with escapes kept its bytes: %r' % got_raw[:80])
    recs = [{'name': 'cobra', 'mark': {'mark': 'silver'}}, {'name': 'cobra_ed1', 'edition': 'cobra', 'mark': {'mark': 'beta'}},
            {'name': 'jet_set_willy', 'mark': {'mark': 'bronze'}}, {'name': 'jet_set_willy_2', 'mark': {'mark': 'beta'}},
            {'name': 'x', 'mark': None}]
    prs = [{'number': 5, 'headRefName': 'add-cobra', 'labels': []}, {'number': 9, 'headRefName': 'add-cobra-b2', 'labels': []},
           {'number': 7, 'headRefName': 'add-jet-set-willy-2', 'labels': [{'name': 'mark: silver'}]},
           {'number': 8, 'headRefName': 'add-jet_set_willy', 'labels': [{'name': 'mark: bronze'}]},
           {'number': 3, 'headRefName': 'fix-cobra', 'labels': []}, {'number': 6, 'headRefName': 'add-cobra-jet-set-willy', 'labels': []},
           {'number': 4, 'headRefName': 'add-someone-else', 'labels': []}]
    plan, unclear = label_plan(recs, prs)
    want([(p[0], p[2], p[3]) for p in plan] == [(7, 'mark: beta', ['mark: silver']), (9, 'mark: silver', [])],
         'label plan: %s' % plan)
    want(unclear == ['#6 add-cobra-jet-set-willy', '#4 add-someone-else'], 'unmatched branches listed: %s' % unclear)
    # A189 / A190: release finds stage_close's own B2 line and regenerates the record views
    import types
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        os.makedirs(os.path.join(t, 'games'))
        save({'name': 'r', 'doc': 'r.md', 'version': '1.0'}, t)
        open(os.path.join(t, 'games', 'r.md'), 'w').write('# R\n- 2026-12-21 stage B2 (hooks verified): 2 user rounds.\n')
        calls = []
        rc = cmd_release(types.SimpleNamespace(game='r', beta=True, pr=None, apply=False), t,
                         views=lambda: calls.append(1) or ['STATUS.md'])
        want(rc == 0 and calls == [1] and level(load('r', t)) == 'beta', 'release: B2 line found, views run: %r %r' % (rc, calls))
    want(not B2_CLOSED.search('- 2026-12-21 stage B3 (x).') and B2_CLOSED.search('- 2026-12-01 stage 2 (old).'),
         'B2 close pattern: B3 taken, or the old form missed')
    bad += rules_selfcheck()
    return bad


def rules_selfcheck():
    """Rule flags on synthetic records and a synthetic register: stamp, rules behind, board results tied to the MD5."""
    import tempfile
    bad = []
    def want(ok, what):
        if not ok:
            bad.append('rules: ' + what)
    reg = [{'id': 'r-old', 'date': '2026-12-01', 'text': 'o'}, {'id': 'r-mid', 'date': '2026-12-10', 'text': 'm'}]
    newer = reg + [{'id': 'r-new', 'date': '2026-12-22', 'text': 'n'}]
    want(in_force(newer, '2026-12-10') == ['r-old', 'r-mid'], 'in force by date')
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        open(os.path.join(t, 'bad.json'), 'w').write('[{"id": "a", "date": "2026-12-01", "text": "x"}, {"id": "a", "date": "2026-12-02", "text": "y"}]')
        try:
            register(os.path.join(t, 'bad.json'))
            bad.append('rules: a repeated rule id in the register was accepted')
        except ValueError:
            pass
        save({'name': 'g', 'doc': 'g.md', 'version': '1.0', 'outputs': {'sprites': {'file': 'g.nex', 'md5': 'a' * 32}}}, t)
        line = stage_passed(t, 'g', 'B2', '2026-12-10', reg)
        r = load('g', t)
        want(r['mark']['rules'] == {'ids': ['r-old', 'r-mid'], 'build': 'a' * 32, 'date': '2026-12-10'} and 'RULES: stamped 2' in line,
             'B2 stamps the rules in force: %s' % r['mark'].get('rules'))
        f = flags(r, reg)
        want(f['behind'] == [] and f['hw'] == 'NO BOARD TEST', 'a stamped build meets its rules: %s' % f)
        f = flags(r, newer)                                         # a newer rule in the register
        want(f['behind'] == ['r-new'] and 'RULES BEHIND: r-new' in flag_line('g', f, 3), 'a newer rule shows RULES BEHIND: %s' % f)
        r = board(r, 'KS3', 'pass', '2026-12-11', root=t)
        f = flags(r, reg)
        want(f['hw'] == 'HW PASS' and level(r) == 'bronze' and r['mark']['evidence']['machine'] == 'KS3' and not problems(r, reg),
             'a board pass on the build: HW PASS, bronze: %s %s' % (f, problems(r, reg)))
        r = load('g', t)
        r['outputs']['sprites']['md5'] = 'a' * 32                   # the same MD5 (a rebuild to the same bytes)
        want(flags(r, reg)['hw'] == 'HW PASS', 'the same MD5 keeps HW PASS')
        r['outputs']['sprites']['md5'] = 'b' * 32                   # a rebuild with a new MD5
        save(r, t)
        f = flags(r, reg)
        want(f['hw'] == 'NEEDS BOARD TEST' and f['behind'] == ['r-old', 'r-mid'] and f['stale_stamp'],
             'a new MD5 clears HW PASS and the stamp: %s' % f)
        stage_passed(t, 'g', 'B2', '2026-12-22', newer)
        r = load('g', t)
        f = flags(r, newer)
        want(f['behind'] == [] and f['hw'] == 'NEEDS BOARD TEST', 'a B2 restamp of the new build; the board test is still owed: %s' % f)
        r = board(r, 'KS3', 'fail', '2026-12-23', note='colours wrong', root=t)
        want(flags(r, newer)['hw'] == 'BOARD FAIL' and level(r) == 'bronze', 'a board fail on the current build: %s' % flags(r, newer))
        want(cmd_flags(argparse.Namespace(games=[], behind=False, rule='r-none', board=False, limit=None, json=False),
                       [r], newer, out=lambda *_: None) == 2, 'flags --rule with an unknown id refused')
        for ids in (['r-old', 'r-typo'], ['x']):
            try:
                stamp(r, ids, '2026-12-23', newer, t)
                bad.append('rules: an unknown rule id in a stamp was accepted: %s' % ids)
            except ValueError:
                pass
        want(stamp_problems('g', {'rules': {'ids': ['r-typo'], 'build': 'b', 'date': '2026-12-23'}}, newer),
             'an unknown rule id in a stored stamp is not listed as a problem')
        want(stamp_problems('g', {'board': [{'build': 'b', 'board': 'KS3', 'date': '2026-12-23', 'result': 'good'}]}, newer),
             'a board result other than pass|fail accepted')
        r = stamp(r, ['r-old'], '2026-12-23', newer, t)
        want(flags(r, newer)['behind'] == ['r-mid', 'r-new'], 'a partial stamp: %s' % flags(r, newer))
        try:
            board(dict(r, outputs={}), 'KS3', 'pass', '2026-12-23', root=t, write=False)
            bad.append('rules: a board result with no build checksum was accepted')
        except ValueError:
            pass
    old = {'name': 'u', 'outputs': {'sprites': {'md5': 'c' * 32}}, 'status': {'hardware': 'KS3: played by the owner 2026-11-27, good'},
           'mark': {'mark': 'bronze'}}
    f = flags(old, newer)
    want(f['behind'] == ['r-old', 'r-mid', 'r-new'] and not f['stamped'] and f['hw'] == 'HW UNTIED'
         and 'all 3 (unstamped)' in flag_line('u', f, 3), 'an unstamped game is behind on every rule; its note is untied: %s' % f)
    want(flags({'name': 'n', 'outputs': {}}, newer)['hw'] == 'NO BOARD TEST', 'no hardware note: NO BOARD TEST')
    seen = []
    cmd_flags(argparse.Namespace(games=[], behind=True, rule='r-new', board=False, limit=1, json=False),
              [old, dict(old, name='v'), {'name': 'w', 'outputs': {}, 'mark': {'rules': {'ids': ['r-new'], 'build': None, 'date': '2026-12-22'}}}],
              newer, out=seen.append)
    want(len(seen) == 2 and seen[0].startswith('u ') and 'rules behind 3 (unstamped 2)' in seen[1], 'flags --rule --limit takes a batch: %s' % seen)
    try:
        want(not stamp_problems('real', {'rules': {'ids': in_force(), 'build': 'x', 'date': today()}}), 'the register rules stamp clean')
    except ValueError as e:
        bad.append('rules: tools/build_rules.json: %s' % e)
    return bad


# ------------------------------------------------------------------------------------------- commands

def main(argv=None):
    ap = argparse.ArgumentParser(prog='marks.py', description=__doc__.split('\n')[0])
    ap.add_argument('--selfcheck', action='store_true')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('list')
    p.add_argument('--counts', action='store_true')
    p = sub.add_parser('derive')
    p.add_argument('games', nargs='*')
    p.add_argument('--write', action='store_true')
    p.add_argument('--force', action='store_true')
    p = sub.add_parser('set')
    p.add_argument('game')
    p.add_argument('mark', choices=MARKS)
    for k in ('who', 'date', 'machine', 'reach', 'note', 'reason', 'version'):
        p.add_argument('--' + k)
    p.add_argument('--frames', type=int)
    p = sub.add_parser('demote')
    p.add_argument('game')
    p.add_argument('--reason', required=True)
    p.add_argument('--proof', required=True, help='the failing check, or the dated owner or player report')
    p.add_argument('--version', help='the release with the fault (default: the current)')
    p.add_argument('--date')
    p = sub.add_parser('version')
    p.add_argument('game')
    p.add_argument('version')
    p.add_argument('--build')
    p.add_argument('--note')
    p = sub.add_parser('history')
    p.add_argument('game')
    p = sub.add_parser('release')
    p.add_argument('game')
    p.add_argument('--beta', action='store_true')
    p.add_argument('--pr', type=int)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--repo', default='bleughb/nexclash')
    p = sub.add_parser('labels')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--create', action='store_true', help='create the four labels first where missing')
    p.add_argument('--repo', default='bleughb/nexclash')
    sub.add_parser('rules')
    p = sub.add_parser('stamp')
    p.add_argument('game')
    p.add_argument('--rules', help='comma-separated rule ids (default: every rule in force on --date)')
    p.add_argument('--date')
    p = sub.add_parser('board')
    p.add_argument('game')
    p.add_argument('--board', required=True, help='the machine, e.g. KS3')
    p.add_argument('--result', required=True, choices=RESULTS)
    p.add_argument('--date')
    p.add_argument('--who', default='owner')
    p.add_argument('--build', help='the tested .nex MD5 (default: the current build)')
    p.add_argument('--note')
    p = sub.add_parser('flags')
    p.add_argument('games', nargs='*')
    p.add_argument('--behind', action='store_true', help='only games with rules behind')
    p.add_argument('--rule', help='only games behind on this rule id')
    p.add_argument('--board', action='store_true', help='only NEEDS BOARD TEST (the owner\'s list)')
    p.add_argument('--limit', type=int, help='the first N picked (a bulk batch)')
    p.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    if a.selfcheck:
        bad = selfcheck()
        print('marks selfcheck %s%s' % ('PASSED' if not bad else 'FAILED', ''.join('\n  ' + b for b in bad)))
        return 1 if bad else 0
    if a.cmd == 'list':
        recs = all_records()
        if a.counts:
            for m in MARKS[::-1] + (None,):
                print('%-7s %d' % (m or 'none', sum(1 for r in recs if level(r) == m)))
        else:
            for r in recs:
                print('%-45s %s' % (r['name'], cell(r)))
        bad = [b for r in recs for b in problems(r)]
        for b in bad:
            print('PROBLEM ' + b)
        return 1 if bad else 0
    if a.cmd == 'derive':
        recs = [r for r in all_records() if not a.games or r['name'] in a.games]
        counts, unc, wrote, hints, known = {}, [], 0, [], []
        for r in recs:
            m, u = derive(r)
            kind = '%s%s' % (m['mark'], ' (edition)' if r.get('edition') else '')
            counts[kind] = counts.get(kind, 0) + 1
            if u:
                unc.append('%s: %s -> %s' % (r['name'], '; '.join(u), m['mark']))
            if m.get('known_fault'):
                known.append(r['name'])
            if gold_hint(r):
                hints.append(r['name'])
            print('%-45s %-30s %s' % (r['name'], cell({'mark': m}), m.get('uncertain') or m['evidence'].get('reason')
                                      or m['evidence'].get('date') or ''))
            cur = r.get('mark') or {}
            if a.write and (a.force or not cur or cur.get('by') == 'derive'):
                m.update({k: cur[k] for k in ('rules', 'board') if k in cur})     # the stamp and board results stay
                put(r, m)
                wrote += 1
        print('counts: ' + ', '.join('%s %d' % kv for kv in sorted(counts.items())))
        print('uncertain (%d): %s' % (len(unc), '; '.join(unc) or '-'))
        print('faults noted with the marked play, not regressions (%d): %s' % (len(known), ', '.join(known) or '-'))
        print('gold candidates for the owner (never derived): %s' % (', '.join(hints) or 'none'))
        print('%s' % ('written: %d record(s); then python -m nexclash.records views' % wrote if a.write else 'dry run: --write writes them'))
        return 0
    if a.cmd == 'rules':
        for r in register():
            print('%-26s %s  %s' % (r['id'], r['date'], r['text']))
        return 0
    if a.cmd == 'flags':
        return cmd_flags(a)
    if a.cmd in ('set', 'demote', 'version', 'history', 'stamp', 'board'):
        r = load(a.game)
        if r is None:
            print('%s: no docs/records/%s.json' % (a.cmd, a.game))
            return 1
        if a.cmd == 'history':
            m = r.get('mark') or {}
            print('%s: %s' % (a.game, cell(r)))
            for e in m.get('history', []):
                print('  v%-6s %-10s %-8s %s  %s' % (e['version'], e.get('date') or '-', e.get('mark') or '-',
                                                    (e.get('build') or '-')[:12], e.get('note', '')))
            if m.get('fault'):
                print('  regression in v%(version)s: %(reason)s (proof: %(proof)s)' % m['fault'])
            for b in m.get('board', []):
                print('  board %(result)s %(board)s %(date)s on build ' % b + str(b['build'])[:12])
            print('  ' + flag_line('flags', flags(r), len(register())))
            return 0
        try:
            r = (stamp(r, a.rules.split(',') if a.rules else None, a.date) if a.cmd == 'stamp' else
                 board(r, a.board, a.result, a.date, a.who, a.build, a.note) if a.cmd == 'board' else
                 set_mark(r, a.mark, a) if a.cmd == 'set' else
                 demote(r, a.reason, a.proof, a.version, a.date) if a.cmd == 'demote' else
                 add_version(r, a.version, a.build, a.note))
        except ValueError as e:
            print('%s: refused: %s' % (a.cmd, e))
            return 1
        print('%s: %s; then python -m nexclash.records views' % (a.game, cell(r)))
        if a.cmd in ('stamp', 'board'):
            print(flag_line(a.game, flags(r), len(register())))
        return 0
    if a.cmd == 'release':
        return cmd_release(a)
    if a.cmd == 'labels':
        return cmd_labels(a)
    ap.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())
