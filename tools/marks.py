#!/usr/bin/env python3
"""Check marks: how well a game has been checked, kept per version (owner, 2026-12-21). docs/MARKS.md.

    python tools/marks.py list [--counts]                    every record's shown mark (none: '-')
    python tools/marks.py history GAME                       the game's versions and the mark each earned
    python tools/marks.py derive [GAME ...] [--write] [--force]   the first marks and history from the records' evidence
    python tools/marks.py set GAME MARK [--version V --build MD5 --who W --date D --machine M --frames N --reach TEXT --note TEXT]
    python tools/marks.py version GAME V [--build MD5 --note TEXT]   a new release in the history (the mark carries forward);
                                             refused without its finding: cause, and why no stage saw it (nexclash/findings.py)
    python tools/marks.py demote GAME --reason TEXT --proof TEXT [--version V]   a proven regression in release V
    python tools/marks.py release GAME --beta [--pr N] [--apply]  the beta release of a build that passed B2 (nothing is written
                                                              without --apply)
    python tools/marks.py release GAME --alpha [--pr N] [--apply]  an alpha of this build (tools/alphacheck.py): what its PR says, its label
    python tools/marks.py labels [--apply] [--repo OWNER/NAME]    the `mark: X` label (the shown mark; none with BOARD FAIL)
    python tools/marks.py rules                               the rule register (tools/build_rules.json)
    python tools/marks.py stamp GAME --rules ID,ID | --run FOLDER [--date D]   the rules the current build was shown to meet
    python tools/marks.py board GAME --board NAME --result pass|fail [--output ROLE | --build MD5] [--date D --who W --note TEXT]
    python tools/marks.py flags [GAME ...] [--behind] [--rule ID] [--slow] [--board] [--limit N] [--json]   one line per game
    python tools/marks.py speed [GAME ...] [--all]            the speed tags, slowest first (a tag, never a gate)
    python tools/marks.py speed GAME --reason TEXT | speed --seed    why a game is slower; first tags from the stamped B2 paces
    python tools/marks.py --selfcheck                         synthetic records only, no game data

The marks, highest first:
  gold    a person played it 100% (finished, or reached the ending): who, date, machine
  silver  a whole-recording replay passed (B3): frames, how far the recording reaches; "no finish proof" when the
          record has none (it cannot be rechecked without its recording)
  bronze  a brief test by a person: who, date
  beta    briefly played by machine, automatically tested on more than one emulator of the Next, stages up to B2 passed
          (not B3); no person yet: the reason
  alpha   it starts, it plays, the main figures have their own colours; nobody has checked it properly (nexclash/alpha.py). Only
          tools/alphacheck.py gives it; only a B2 pass raises it (a board pass is kept, and counts from then on)
Each record's "mark" keeps a history: per version its date, build checksum, a note of what changed and the mark that
version earned with its evidence. A build is its default .nex MD5 (a variant's stands in the entry's "builds"): another
build under the same version number is a new entry and inherits nothing. The game shows the highest mark any version
earned, with that version ("bronze (earned on v1.0)", ", an earlier build" when the version was rebuilt since); a new
release carries it forward and does not restart at beta. It drops only on a proven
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
lists the standing defaults that change builds, one line each (id, date, text, shown_by: the check that shows it). mark.rules
is the build stamp: a B2 pass stamps the rules its run showed met (ids), with the build checksum and the date, and says why
of the others (not_met, na: not applicable, not_judged); no stamp, or one for another build, is built under no rules. mark.board holds board results, each tied to the tested .nex MD5 and, for one of the record's
outputs, its name (`--output enhanced`); a pass is bronze for the version whose history holds that MD5, and for none when
no version does. `flags` reads only the records (no emulator): RULES BEHIND (ids not shown met, "(not judged)" where
no check looked), PACE BELOW MINIMUM (a build carried below it), HW PASS (a
board pass on the current default build), NEEDS BOARD TEST (a board result on an earlier build or on a variant only),
BOARD FAIL (the latest result of any current output on any board is a fail: only a later pass of that build on the same board
clears it), HW UNTIED (a hardware note with no build checksum). Flags only report: nothing rebuilds.
While BOARD FAIL stands the history keeps the earned mark, but no place shows it alone: STATUS, `list` and `release` say BOARD
FAIL beside it, and where only the word fits (verified.json, the label, a .nxc's `mark=`) it is left out.
A board result holds the hash of the source files that made the build (`built_from`, by mkrecord; an older record: "source at
the build not recorded"). doccheck accepts a board-tested game while its files are those; a later fail warns once it is on main.
"""
import argparse
import contextlib
import datetime
import io
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARKS = ('alpha', 'beta', 'bronze', 'silver', 'gold')              # lowest first
HUMAN = ('bronze', 'gold')                      # a person's play: never demoted, its faults are listed
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from nexclash import alpha, speedtag  # noqa: E402
from nexclash.boardmark import board_latest, board_say, outputs_of  # noqa: E402

BY = ('derive', 'set', 'stage B2', 'stage B3', 'demote', alpha.BY)
LABEL = 'mark: %s'
LABEL_COLOURS = {'alpha': 'd73a4a', 'beta': 'c5def5', 'bronze': 'cd7f32', 'silver': 'c0c0c0', 'gold': 'ffd700'}
LABEL_TEXT = {'alpha': 'Check mark: EXPERIMENTAL, likely buggy; it starts and plays, not fully checked', 'beta': 'Check mark: machine-played, tested automatically on several Next emulators; no person yet', 'bronze': 'Check mark: a brief test by a person',
              'silver': 'Check mark: a whole-recording replay passed', 'gold': 'Check mark: a person played it 100%'}
SPEED_LABEL_TEXT = 'Works, but its default build runs slower than the original'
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
    """Write rec. Where only its speed tag or mark changed, the file's other bytes stay as they are (its line endings and
    escapes: a record need not be in nexclash.records.save's form) and those two go last; else as records.save does."""
    p = rec_path(rec['name'], root)
    raw = open(p, 'rb').read().decode('utf-8') if os.path.exists(p) else None
    out = None
    if raw is not None and 'mark' in rec:
        eol = '\r\n' if '\r\n' in raw else '\n'
        old = json.loads(raw)
        body = raw.rstrip()
        cut = min((c for c in (body.rfind(eol + ' "%s": ' % k) for k in TAIL if k in old) if c > 0), default=0)
        head = body[:cut].rstrip().rstrip(',') if cut else body[:-1].rstrip()
        rest = lambda d: {k: v for k, v in d.items() if k not in TAIL}
        tail = [k for k in TAIL if k in rec]
        try:
            same = rest(json.loads(head + eol + '}')) == rest(rec) == rest(old)
        except ValueError:
            same = False
        if same and list(rec)[-len(tail):] == tail:
            js = lambda v: json.dumps(v, indent=1, ensure_ascii=False).replace('\n', eol + ' ')
            out = head + ''.join(',' + eol + ' "%s": ' % k + js(rec[k]) for k in tail) + eol + '}' + eol
    if out is None:
        out = json.dumps(rec, indent=1, ensure_ascii=False) + '\n'
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(out)


TAIL = (speedtag.FIELD, 'mark')                 # the last two fields of a record, in this order


def all_records(root=ROOT):
    d = os.path.join(root, 'docs', 'records')
    return [json.load(open(os.path.join(d, f), encoding='utf-8')) for f in sorted(os.listdir(d)) if f.endswith('.json')]


def level(rec):
    return (rec.get('mark') or {}).get('mark')


def public(rec):
    """The mark where only the bare word fits (the PR label): None while a board test of the build failed (board_say)."""
    return None if board_say(rec, 'fail') else level(rec)


def rank(m):
    return MARKS.index(m) if m in MARKS else -1


def cell(rec):
    """The STATUS.md / game list text of a record's mark: '-' without one (nexclash.records.mark_cell)."""
    sys.path.insert(0, ROOT)
    from nexclash.records import mark_cell
    return mark_cell(rec)


def current_version(rec):
    """The version of the record's own build: its `version`, else the latest version the history ties to that build, else 1.0."""
    sys.path.insert(0, ROOT)
    from nexclash import nxcout
    return nxcout.current_version(rec)


def build_of(outputs):
    """The MD5 that names a build: its default output's."""
    return next(iter(outputs_of(outputs).values()), None)


def role_of(outputs, build):
    """The output (sprites, enhanced, ...) whose MD5 is build, any output -> role or None."""
    return next((k for k, x in (outputs or {}).items() if build and isinstance(x, dict) and x.get('md5') == build), None)


def default_roles(outputs):
    """The outputs a board result speaks for the default build on: `sprites` and the same build with the tape's loading
    screen (the same file name + _loading). A record with no `sprites` output does not say which is its default: all."""
    got = outputs_of(outputs)
    if 'sprites' not in got:
        return set(got)
    stem = lambda k: re.sub(r'\.nex$', '', outputs[k].get('file') or k)
    return {k for k in got if k == 'sprites' or stem(k) == stem('sprites') + '_loading'}


def holds(e, build):
    """Does history entry e hold this .nex MD5 (its default build, or a variant of it)?"""
    return bool(build) and (e.get('build') == build or build in (e.get('builds') or {}).values())


def vkey(v):
    return [int(p) if p.isdigit() else -1 for p in re.split(r'\.', str(v))]


def same_build(e, build, builds):
    """Is history entry e this build? Its default MD5 and every variant both know must agree; an entry that earned a mark
    with no MD5 on record is not (what was tested is unknown)."""
    if not build:
        return True
    if not e.get('build'):
        return not e.get('mark')
    return e['build'] == build and all((builds or {}).get(k, v) == v for k, v in (e.get('builds') or {}).items())


def entry(m, version, build=None, note=None, date=None, builds=None):
    """The history entry of version and build (made when missing, in version order) -> the entry. Another build under the
    same version number is a new entry after the old one: it does not take over what that one earned."""
    h = m.setdefault('history', [])
    mine = [x for x in h if x['version'] == version]
    e = next((x for x in reversed(mine) if same_build(x, build, builds)), None)
    builds = {k: v for k, v in (builds or {}).items() if v != build}      # the variants, beside the default build
    if e is None:
        e = {'version': version, 'date': date, 'build': build,
             'note': note or ('rebuilt under the same version number' if mine else 'not recorded')}
        if builds:
            e['builds'] = builds
        h.append(e)
        h.sort(key=lambda x: vkey(x['version']))
    else:
        for k, v in (('build', build), ('date', date)):
            if v and not e.get(k):
                e[k] = v
        if builds:
            e['builds'] = dict(e.get('builds') or {}, **builds)
    return e


def versions(rec):
    """A new mark dict holding a history entry for each build the record knows: its own, and each rework with outputs
    and a numbered version (the earned marks come later)."""
    m = {}
    st = rec.get('verified') or rec.get('checked') or {}
    entry(m, str(rec.get('version') or '1.0'), build_of(rec.get('outputs')), "the record's own build", st.get('date'))
    for x in rec.get('rework', []):
        if x.get('outputs') and re.match(r'\d+(\.\d+)*\Z', str(x.get('version', ''))):
            e = next((h for h in m['history'] if h['version'] == str(x['version'])), None) or entry(
                m, str(x['version']), build_of(x['outputs']), 'rework %s' % x['name'])
            if e['note'] == 'not recorded':
                e['note'] = 'rework %s' % x['name']
            elif x['name'] not in e['note']:
                e['note'] += ', rework %s' % x['name']
    return m


def best(m):
    """The entry whose mark the game shows: the highest earned, the latest version (and build) of those. None: none earned."""
    earned = [e for e in m.get('history', []) if e.get('mark') in MARKS]
    if not earned:
        return None
    top = max(rank(e['mark']) for e in earned)
    return max((e for e in reversed(earned) if rank(e['mark']) == top), key=lambda e: vkey(e['version']))


def refresh(m):
    """Set the shown fields of a mark dict from its history and its fault -> m. A fault (a proven regression) shows
    beta (an alpha stays one) until it is fixed and rechecked, unless a person played the game (bronze or gold): that mark stays, the fault
    listed; every other release carries the highest mark forward."""
    e = best(m)
    for k in ('mark', 'version', 'date', 'by', 'evidence', 'note'):
        m.pop(k, None)
    if m.get('fault') and not (e and e['mark'] in HUMAN):
        f = m['fault']
        m.update(mark='alpha' if e and e['mark'] == 'alpha' else 'beta', version=f['version'], date=f['date'], by='demote',
                 evidence={'reason': 'a proven regression in v%s: %s' % (f['version'], f['reason'])})
    if e and (not m.get('fault') or e['mark'] in HUMAN):     # a person's play is never undone: the fault stays listed
        m.update(mark=e['mark'], version=e['version'], date=e.get('earned'), by=e.get('by'), evidence=e.get('evidence'))
        if e.get('mark_note'):
            m['note'] = e['mark_note']
    order = ('mark', 'version', 'date', 'by', 'evidence', 'note', 'uncertain', 'fault', 'faults_fixed', 'rules', 'board', 'history')
    return dict(sorted(m.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order)))


def earn(m, version, mark, evidence, by, when, mark_note=None, build=None, note=None, builds=None):
    """Version (this build of it) earns mark, never lower than what it already earned -> True when it changed."""
    return grade(entry(m, version, build, note, builds=builds), mark, evidence, by, when, mark_note)


def grade(e, mark, evidence, by, when, mark_note=None):
    if rank(e.get('mark')) >= rank(mark):
        return False
    ran = stage_run(e)
    if ran:                                     # a board pass over a B2 pass: the pass stays on record
        e['passed'] = ran
    e.update(mark=mark, earned=when, by=by, evidence=evidence)
    e.pop('mark_note', None)
    if mark_note:
        e['mark_note'] = mark_note
    return True


def stage_run(e):
    """The runner's B2 or B3 pass a history entry holds ("B2 2026-12-22"), None without one. An old `release` wrote another reason."""
    if e.get('by') == 'stage B3' or e.get('by') == 'stage B2' and str((e.get('evidence') or {}).get('reason')).startswith('B2 passed'):
        return '%s %s' % (e['by'][6:], e.get('earned'))
    return e.get('passed')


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
        if (e['mark'] == alpha.MARK) != (e['by'] == alpha.BY):
            bad.append('%s: v%s: alpha comes from tools/alphacheck.py, and nothing else does' % (n, e['version']))
        need = {alpha.MARK: alpha.EVIDENCE, 'gold': ('who', 'date', 'machine'), 'bronze': ('who', 'date'), 'silver': ('frames', 'reach'),
                'beta': ('reason',)}[e['mark']]
        miss = [k for k in need if k not in (e.get('evidence') or {})]
        if miss:
            bad.append('%s: v%s: a %s mark needs evidence %s' % (n, e['version'], e['mark'], ', '.join(miss)))
        if e['mark'] == 'gold' and e.get('by') != 'set':
            bad.append('%s: v%s: gold only by `set`, from the owner\'s own words' % (n, e['version']))
        if (e.get('evidence') or {}).get('build') and not holds(e, e['evidence']['build']):
            bad.append('%s: v%s: its mark was earned on build %s, not on this entry\'s' % (n, e['version'], e['evidence']['build'][:8]))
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
    m, cur = versions(rec), str(rec.get('version') or '1.0')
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
    fail = board_say(rec, 'fail')
    return ('%s (earned on v%s)' % (m['mark'], m['version']) if m.get('mark') else 'none') + (', BOARD FAIL ' + fail if fail else '')


def recheck(m, version, when):
    """A recheck on version (a B3 pass, or `set`) clears a fault found in that version or an earlier one."""
    f = m.get('fault')
    if f and vkey(f['version']) <= vkey(version):
        m.setdefault('faults_fixed', []).append(dict(f, fixed=when, fixed_in=version))
        m.pop('fault')


def stage_passed(root, slug, stage, when=None, reg=None, facts=None):
    """The runner after a stage passes: the current version earns beta (B2) or silver (B3, also the recheck that clears
    a regression found up to that version). The shown mark is the highest of any version: a new release carries it
    forward. A B2 pass also stamps the build with the rules the run showed met (judge_rules(facts); no facts: none), the
    others with why (mark.rules). -> the lines for the PASS text."""
    if stage not in ('B2', 'B3'):
        return ''
    rec = load(slug, root)
    if rec is None:
        return 'MARK: none set (no docs/records/%s.json)' % slug
    when, ver = when or today(), current_version(rec)
    m = json.loads(json.dumps(rec.get('mark') or {}))
    build, builds = build_of(rec.get('outputs')), outputs_of(rec.get('outputs'))
    if stage == 'B2':
        earn(m, ver, 'beta', {'reason': 'B2 passed; B3 (the optional upgrade to silver) not run'}, 'stage B2', when, build=build, builds=builds)
        m['rules'] = dict(judge_rules(facts, build, when, reg), b2=when)
        speed_of_run(rec, facts, build, when)
    else:
        earn(m, ver, 'silver', silver_evidence(rec), 'stage B3', when, None if rec.get('finish_proof') else NO_FINISH_PROOF, build,
             builds=builds)
        recheck(m, ver, when)
    credit(m)
    put(rec, m, root)
    return 'MARK: %s; v%s passed %s (docs/records/%s.json)%s' % (shown(rec), ver, stage, slug, (
        ''.join('\n' + t for t in rule_lines(m['rules'])) if stage == 'B2' else ''))


def alpha_passed(root, slug, evidence, speed=None, when=None):
    """tools/alphacheck.py after its last item: this build of the current version earns alpha, with what was seen; speed: {pace, how, worst,
    frames, updates} when it was measured. -> the line for its output"""
    rec, when = load(slug, root), when or today()
    build = build_of(rec.get('outputs'))
    if speed:
        speedtag.put(rec, date=when, build=build, **speed)
    m = json.loads(json.dumps(rec.get('mark') or {}))
    evidence, builds = dict(evidence, build=build, sources=source_digest(rec, root)), outputs_of(rec.get('outputs'))
    if not earn(m, current_version(rec), alpha.MARK, evidence, alpha.BY, when, build=build, builds=builds):
        e = entry(m, current_version(rec), build, builds=builds)
        if e['mark'] == alpha.MARK:             # checked again: the newest check stands
            e.update(earned=when, evidence=evidence)
    put(rec, m, root)
    return 'MARK: %s; %s (docs/records/%s.json)' % (shown(rec), speedtag.text(rec), slug)


def alpha_stale(rec, root=ROOT):
    """Why an alpha's check no longer holds: its build or the game's own files are others now; None while it does (or for no alpha)."""
    if not alpha.shown(rec) or rec['mark'].get('fault'):
        return None
    ev = rec['mark'].get('evidence') or {}
    if ev.get('build') != build_of(rec.get('outputs')):
        return 'the record\'s build is not the one the alpha check saw'
    return None if ev.get('sources') == source_digest(rec, root) else 'the game\'s own files changed after the alpha check'


def demote(rec, reason, proof, version=None, when=None, root=ROOT, write=True):
    """A proven regression: a fault in release `version`, shown by `proof` (a failing check, or a dated owner or player
    report), that the version which earned the shown mark did not have. Refused for the marked version itself or an
    earlier one (that is a fault of the marked build, not a regression: `set` a lower mark there if it must go)."""
    m = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    version = version or current_version(rec)
    e, build = best(m), build_of(rec.get('outputs')) if version == current_version(rec) else None
    if not proof or not reason:
        raise ValueError('a demotion needs --proof (a failing check, or a dated owner or player report) and --reason')
    rebuilt = e and version == e['version'] and build and e.get('build') and build != e['build']   # a later build, same number
    if e and vkey(version) <= vkey(e['version']) and not rebuilt:
        raise ValueError('v%s is not newer than v%s, which earned %s: not a regression' % (version, e['version'], e['mark']))
    entry(m, version, build, 'the release with the fault')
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
    if alpha.shown(rec) or mark == alpha.MARK:
        raise ValueError('tools/alphacheck.py gives alpha, and only a B2 pass raises it (runner.py grade beta); a board test: `board`')
    when = getattr(a, 'date', None) or today()
    note = getattr(a, 'note', None) or (NO_FINISH_PROOF if mark == 'silver' and not rec.get('finish_proof') else None)
    build = getattr(a, 'build', None) or (build_of(rec.get('outputs')) if ver == current_version(rec) else None)
    earn(m, ver, mark, ev, 'set', when, note, build)
    recheck(m, ver, when)
    bad = problems(dict(rec, mark=refresh(m)))
    if bad:
        raise ValueError('; '.join(bad))
    return put(rec, m, root, write)


def add_version(rec, version, build=None, note=None, root=ROOT, write=True):
    """A new release in the history: it earns nothing yet and the shown mark carries forward."""
    m = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    entry(m, version, build, note)
    credit(m)                                   # a board pass recorded before its build was known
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


WHY_KEYS = ('not_met', 'na', 'not_judged')      # beside `ids` (shown met): {rule id: reason}
PACE_RULE = 'pace-min-096'


def b2_facts(rundir, notes, run=None, root=ROOT, engine=None):
    """What a passing B2 run knows, for judge_rules(): the look's own file, the notes, the pace builds, the engine's names and
    the build's options."""
    out = os.path.join(rundir, 'out')
    look, toggles = None, set()
    try:
        p = os.path.join(rundir, 'look', 'bulk_look.json')
        look = dict(json.load(open(p, encoding='utf-8')), when=datetime.date.fromtimestamp(os.path.getmtime(p)).isoformat())
    except (OSError, ValueError, TypeError):
        pass
    for f in sorted(os.listdir(out)) if os.path.isdir(out) else ():
        if f.endswith('_outputs.json'):
            try:
                toggles |= set(json.load(open(os.path.join(out, f), encoding='utf-8')).get('toggles') or {})
            except (OSError, ValueError, AttributeError):
                pass
    import bulkmode
    built = [f for f in sorted(os.listdir(out)) if f.endswith('_sprites.nex')] if os.path.isdir(out) else []
    pace, src, _ = bulkmode.worst_pace(rundir, notes=notes)          # single mode has no bulk look to hold it
    measured = {'md5': bulkmode._md5(os.path.join(out, built[0])) if built else None, 'pace': pace, 'pace_source': src,
                'drifted': bulkmode.emu_drifted(rundir)}
    return {'look': look, 'pace': measured, 'notes': notes or '', 'pace_builds': len(((run or {}).get('pace_fix') or {}).get('builds') or []),
            'toggles': toggles, 'names': engine_names(engine, root)}


def engine_names(engine, root=ROOT):
    """The top-level names of the engine's module, None when it cannot be read."""
    import ast
    try:
        t = ast.parse(open(os.path.join(root, 'nexclash', '%s.py' % engine), encoding='utf-8').read())
    except (OSError, SyntaxError):
        return None
    got = set()
    for n in t.body:
        got |= ({n.name} if isinstance(n, (ast.FunctionDef, ast.ClassDef)) else
                {x.id for x in n.targets if isinstance(x, ast.Name)} if isinstance(n, ast.Assign) else
                {(a.asname or a.name).split('.')[0] for a in n.names} if isinstance(n, (ast.Import, ast.ImportFrom)) else set())
    return got


def judge_rules(facts, build, when, reg=None):
    """mark.rules of a build after its B2 pass: `ids` the rules the run showed met; `not_met`, `na` (not applicable) and
    `not_judged` say why for the others in force, by each rule's `shown_by` in the register. A rule with no `shown_by`, or a
    check that did not look, is not judged, never met. facts: b2_facts(), None: nothing is judged."""
    reg = register() if reg is None else reg
    live = [r for r in reg if r['date'] <= when]
    st = dict({'ids': [], 'build': build, 'date': when}, **{k: {} for k in WHY_KEYS})
    for r in live:
        kind, why = _judge(r, facts, build) if facts else ('not_judged', 'the run gave no measurements')
        if kind == 'met':
            st['ids'].append(r['id'])
        else:
            st[kind][r['id']] = why
    look = (facts or {}).get('look') or {}
    if look.get('md5') == build:
        st['look_open'] = look_open(look)
    look = _paced(facts or {}, build)
    if look.get('md5') == build and look.get('pace') is not None:
        st['pace'] = speedtag.cut(look['pace'])
    return {k: v for k, v in st.items() if v or k not in WHY_KEYS}


STAGE_HOW = 'the pace step of its B2 check'


def speed_of_run(rec, facts, build, when):
    """The speed tag from a B2 run's own pace, where that run measured this build; a tag that tools/speedtest.py measured on the
    same build stays (it is the longer run, on the emulator)."""
    f = _paced(facts or {}, build)
    was = speedtag.of(rec)
    if build and f.get('pace') and not (was and not was['how'].startswith(STAGE_HOW)):
        src = f.get('pace_source')
        speedtag.put(rec, f['pace'], STAGE_HOW + (' (%s)' % src if src else ''), when, reason=(was or {}).get('reason'))


def look_open(look):
    """{checklist letter: why} of what the measured look could not judge (bulk_look.json)."""
    said = '\n'.join(look.get('lines') or [])
    got = {k: 'not in the look\'s report' for k, v in (look.get('items') or {}).items() if v is None}
    got.update((k, 'could not judge') for k in re.findall(r'\b([a-z]) not judged', ''.join(re.findall(r'LOOK CHECKLIST:.*', said))))
    got.update((k, str(v)[:160]) for k, v in (look.get('not_judged') or {}).items())
    return dict(sorted(got.items()))


def run_passed_b2(run, build):
    """Did the run in this folder pass B2 with this very build? -> (the date, '') or (None, why not)."""
    import hashlib
    try:
        when = (json.load(open(os.path.join(run, 'RUN.json'), encoding='utf-8')).get('passed') or {}).get('B2')
    except (OSError, ValueError, AttributeError):
        return None, 'no readable RUN.json in %s' % run
    if not when:
        return None, 'the run in %s has no B2 pass' % run
    late = datetime.datetime.strptime(when, '%Y-%m-%dT%H:%M:%SZ').replace(tzinfo=datetime.timezone.utc).timestamp()
    try:                                        # the measured look says which build passed; else the build file, unless newer
        md5 = [json.load(open(os.path.join(run, 'look', 'bulk_look.json'), encoding='utf-8')).get('md5')]
    except (OSError, ValueError, AttributeError):
        out = os.path.join(run, 'out')
        files = [os.path.join(out, f) for f in (os.listdir(out) if os.path.isdir(out) else ()) if f.endswith('.nex')]
        md5 = [hashlib.md5(open(f, 'rb').read()).hexdigest() for f in files if os.path.getmtime(f) <= late]
    if not build or build not in md5:
        return None, 'the run in %s passed B2 with another build (%s; this record\'s is %s)' % (
            run, ', '.join(str(x)[:8] for x in md5) or 'none left from before the pass', str(build)[:8])
    return when[:10], ''


def _paced(f, build):
    """Where this build's pace stands: its look's file, else the run's own meters (single mode); {} when neither is of it."""
    return next((m for m in (f.get('look'), f.get('pace')) if m and m.get('md5') == build and m.get('pace') is not None), {})


def _judge(rule, f, build):
    """One rule against a B2 run's facts -> ('met' | 'not_met' | 'na' | 'not_judged', why)."""
    sys.path[:0] = [p for p in (ROOT, os.path.join(ROOT, 'tools')) if p not in sys.path]
    import bulkmode
    from nexclash import figoutline, playercolour, seethrough
    how, _, letters = (rule.get('shown_by') or '').partition(' ')
    notes, look, rid = f['notes'], f.get('look'), rule['id']
    if how == 'paint':
        import doccheck
        if f.get('names') is None:
            return 'not_judged', 'the engine module was not read'
        miss = doccheck.paint_missing(f['names'])
        return ('not_met', 'the engine lacks ' + ', '.join(miss)) if miss else ('met', '')
    if how not in ('look', 'pace', 'outline', 'options', 'player'):
        return 'not_judged', 'no check reports this rule'
    if how != 'pace' and bulkmode.no_sprite_route(notes):
        return 'na', 'a route with no sprites'
    meters = f.get('pace') or {}
    if how == 'pace' and meters.get('drifted') and meters.get('md5') == build:
        return 'not_judged', meters['drifted']
    if how == 'pace' and _paced(f, build):
        look = _paced(f, build)
    if how in ('look', 'pace', 'player') and not (how == 'player' and playercolour.setting(notes)[0] == 'none'):
        if not look:
            return 'not_judged', 'no measured look (the owner\'s own look, or none)'
        if look.get('md5') != build:
            return 'not_judged', 'the measured look was of another build (%s)' % str(look.get('md5'))[:8]
    if how == 'pace':
        p, src = look.get('pace'), look.get('pace_source') or 'source not recorded'
        if p is None:
            return 'not_judged', 'the pace was not measured'
        if p < bulkmode.PACE_MIN:
            return 'not_met', 'pace %.4f (%s) is below %.2f%s' % (p, src, bulkmode.PACE_MIN, ', carried after %d builds of faster hooks'
                                                                  % f['pace_builds'] if f.get('pace_builds') else '')
        return 'met', ''
    if how == 'player':                 # no tool knows which figure is the player: only the owner's look confirms its colour
        if playercolour.setting(notes)[0] == 'none':
            return 'na', 'no player figure (notes)'
        import runner
        seen = bulkmode.owner_look(notes, runner.approved_ok)
        if seen and look.get('when') and seen[:10] >= look['when']:      # an older one was of an earlier build
            return ('not_met', 'the owner\'s look failed') if bulkmode.owner_look_failed(seen) else ('met', '')
        return 'not_judged', look.get('player_colour') or 'the look has no result for the player\'s colour'
    see = bulkmode.see_through_setting(notes)[0]
    if how == 'options':
        word, _ = seethrough.setting(notes)
        if word == 'no':
            return 'na', 'the original has no see-through effect (notes)'
        if word != 'yes':
            return 'not_judged', 'the notes do not say whether the original has a see-through effect (`%s`)' % seethrough.NOTE_KEY
        why = seethrough.option_problem(notes, f.get('toggles'))
        return ('not_met', 'no `%s` option' % seethrough.option_needed(notes)) if why else ('met', '')
    line = figoutline.setting(notes)[0]
    if how == 'outline':
        if line is None:
            return 'not_judged', 'the notes have no `%s` line' % figoutline.NOTE_KEY
        if line == 'none':
            return 'not_met', 'declared: no outline by default (`%s none`)' % figoutline.NOTE_KEY
        return ('met', '') if figoutline.MENU in (f.get('toggles') or ()) else ('not_met', 'no `%s` option' % figoutline.MENU)
    # the look's checklist items
    if rid == 'outline-1px-4way' and line == 'none':
        return 'na', 'no outline in the default build'
    if see and rid == 'sprites-solid-depth':
        return 'not_met', 'declared: the default build is see-through as the original (`- See-through: yes`)'
    if see and rid == 'figure-holes-see-through':
        return 'na', 'the default build is see-through'
    if rid == 'sprite-colours-fixed':
        why = bulkmode.default4_problem(notes)
        if why:
            return 'not_met', why.split(': owner rule')[0]
        if bulkmode.figure_colours_kind(notes) == 'game' and not bulkmode.figure_colours_names(notes):     # else look item f judges the rest
            return 'not_judged', 'the notes say the game sets its figures\' colours and name no figure (`- Figure colours: game: <figure>: <evidence>`)'
    if rid == 'items-no-attr-squares' and bulkmode.attribute_squares_setting(notes)[0]:
        return 'not_met', 'declared: `- Attribute squares: kept`'
    side = 'outline' if rid == 'outline-1px-4way' else 'body'            # item c holds both rules: each answers for its own
    mine = lambda k, t: k != 'c' or bulkmode.c_part(t) in (side, 'both')  # noqa: E731
    got = [(k, (look.get('items') or {}).get(k)) for k in letters.split()]
    for k, t in got:
        t = [x for x in t or () if mine(k, x)]
        if t:
            return 'not_met', 'look item %s: %s' % (k, t[0][:160])
    for k, t in got:
        # `unsure` also has what an item with a fault could not judge: that fault may be the other rule's
        open_ = ((look.get('unsure') if t else None) or look.get('not_judged') or {}).get(k) or ''
        open_ = '; '.join(x for x in open_.split('; ') if mine(k, x))
        if t is None or open_:
            return 'not_judged', 'look item %s: %s' % (k, open_ or 'not in the look\'s report')
        if not (look.get('not_judged') or {}).get(k) and re.search(r'LOOK CHECKLIST:.*\b%s not judged' % k, '\n'.join(look.get('lines') or [])):
            return 'not_judged', 'look item %s could not judge' % k
    return 'met', ''


def rule_lines(st):
    """A stamp in words, one line per group, for the PASS text and the release text."""
    out = ['RULES: %d shown met%s' % (len(st.get('ids') or []), ': ' + ', '.join(st['ids']) if st.get('ids') else '')]
    for k, word in zip(WHY_KEYS, ('NOT MET', 'not applicable', 'not judged')):
        out += ['RULES %s: %s: %s' % (word, i, why) for i, why in (st.get(k) or {}).items()]
    return out


def stamp_problems(n, m, reg=None):
    """A malformed mark.rules (an unknown rule id included) or mark.board entry -> [problem]."""
    ids, bad = {r['id'] for r in (register() if reg is None else reg)}, []
    st = m.get('rules')
    if st is not None:
        if not isinstance(st, dict) or not isinstance(st.get('ids'), list) or not DATE.fullmatch(str(st.get('date', ''))):
            bad.append('%s: mark.rules needs ids (a list), build and date' % n)
        else:
            unknown = [i for i in list(st['ids']) + [x for k in WHY_KEYS for x in st.get(k) or {}] if i not in ids]
            if unknown:
                bad.append('%s: mark.rules names unknown rule id(s) %s (tools/build_rules.json)' % (n, ', '.join(map(str, unknown))))
    for b in m.get('board') or []:
        if (not isinstance(b, dict) or b.get('result') not in RESULTS or not b.get('board') or not b.get('build')
                or not DATE.fullmatch(str(b.get('date', '')))):
            bad.append('%s: a mark.board entry needs build (the .nex MD5), board, date and result pass|fail: %r' % (n, b))
    return bad


def stamp(rec, ids=None, when=None, reg=None, root=ROOT, write=True, run=None):
    """Stamp the record's current build with the rule ids it was shown to meet: named by hand (refused: none, or an unknown
    one), or read from the folder of its B2 run (run: judge_rules(); a look at another build judges nothing)."""
    reg = register() if reg is None else reg
    when = when or today()
    if run:
        notes = os.path.join(root, 'games', rec.get('doc') or '')
        state = os.path.join(run, 'RUN.json')
        facts = b2_facts(run, open(notes, encoding='utf-8').read() if os.path.isfile(notes) else '',
                         json.load(open(state, encoding='utf-8')) if os.path.isfile(state) else None, root, rec.get('engine'))
        m = json.loads(json.dumps(rec.get('mark') or {})) or derive(rec, when)[0]
        m['rules'] = judge_rules(facts, build_of(rec.get('outputs')), when, reg)
        speed_of_run(rec, facts, build_of(rec.get('outputs')), when)
        passed = run_passed_b2(run, build_of(rec.get('outputs')))[0]
        if passed:
            m['rules']['b2'] = passed
        return put(rec, m, root, write)
    if not ids:
        raise ValueError('name the rules this build was shown to meet: --rules ID,ID, or --run FOLDER (its B2 run)')
    ids = list(ids)
    known = [r['id'] for r in reg]
    unknown = [i for i in ids if i not in known]
    if unknown:
        raise ValueError('unknown rule id(s) %s (tools/build_rules.json: %s)' % (', '.join(unknown), ', '.join(known)))
    m = json.loads(json.dumps(rec.get('mark') or {})) or derive(rec, when)[0]
    m['rules'] = {'ids': [i for i in known if i in ids], 'build': build_of(rec.get('outputs')), 'date': when, 'by': 'hand',
                  'not_judged': {i: 'not named in the hand stamp' for i in in_force(reg, when) if i not in ids}}
    return put(rec, m, root, write)


def credit(m):
    """Each board pass earns bronze (a person's brief test) for the version whose history holds the tested .nex MD5, the
    latest such; a pass on a build no version holds stays listed in mark.board and credits none. A game that is still an alpha
    gets none before its B2 pass: playing it skips no check."""
    if {h['mark'] for h in m.get('history', []) if h.get('mark')} == {alpha.MARK}:
        return
    for b in m.get('board') or []:
        e = next((h for h in reversed(m.get('history', [])) if holds(h, b['build'])), None)
        if e and b['result'] == 'pass':
            grade(e, 'bronze', dict({'who': b.get('who', 'owner'), 'date': b['date'], 'machine': b['board'], 'build': b['build']},
                                    **({'output': b['output']} if b.get('output') else {})), 'set', b['date'])


def tie(rec, build=None, output=None):
    """The .nex a board result is about -> (MD5, the record's output of that MD5 or None). Neither given: the default
    build, refused where the record does not say which output that is."""
    outs = rec.get('outputs') or {}
    if output:
        got = (outs.get(output) or {}).get('md5')
        if not got or (build and build != got):
            raise ValueError('--output %s: %s' % (output, 'not the build given with --build' if got else
                                                 'the record has %s' % (', '.join(outs) or 'no outputs')))
        return got, output
    if not build:
        got = outputs_of(outs)
        if not got:
            raise ValueError('the record has no build checksum (outputs) and no --build was given')
        if len(set(got.values())) > 1 and 'sprites' not in got:
            raise ValueError('which build was tested? give --output %s (or --build MD5)' % '|'.join(got))
        build = next(iter(got.values()))
    return build, role_of(outs, build)


def board(rec, name, result, when=None, who='owner', build=None, note=None, root=ROOT, write=True, output=None):
    """A board result, tied to the .nex MD5 that was tested (default: the current default build; output: another of the
    record's outputs). A pass is also a person's brief test: bronze for the version that holds that build, no other."""
    if result not in RESULTS or not name:
        raise ValueError('a board result needs --board and --result pass|fail')
    when = when or today()
    build, role = tie(rec, build, output)
    if role is None and not re.fullmatch(r'[0-9a-f]{32}', build):
        raise ValueError('--build needs the whole .nex MD5 (32 hex digits), not %r' % build)
    m = json.loads(json.dumps(rec.get('mark') or {})) or derive(rec, when)[0]
    e = {'build': build, 'board': name, 'date': when, 'result': result, 'who': who}
    outs = outputs_of(rec.get('outputs'))
    if role:
        e['output'] = role
    if role in outs:                            # what tested_now() holds the board pass to
        e['builds'] = outs                      # the files that made it: as they were at the build, where that is on record
        e['sources'], known = built_source(rec, root)
        if not known:
            e['sources_from'] = NOT_RECORDED
    if note:
        e['note'] = note
    key = lambda x: tuple(x.get(k) for k in ('build', 'board', 'date', 'result'))
    m['board'] = [x for x in m.get('board') or [] if key(x) != key(e)] + [e]      # the same result again replaces it
    m['board'].sort(key=lambda x: x['date'])
    if role in outs:                            # a build of the current version: its history entry holds it
        entry(m, current_version(rec), build_of(rec.get('outputs')), builds=outs)
    for x in rec.get('rework', []):             # or of a numbered rework, which keeps its own outputs
        if not role and x.get('version') and build in outputs_of(x.get('outputs')).values():
            entry(m, str(x['version']), build_of(x['outputs']), 'rework %s' % x.get('name', '?'), builds=outputs_of(x['outputs']))
    credit(m)
    return put(rec, m, root, write)


def source_digest(rec, root=ROOT):
    """One hash of the game's own files (nexclash.records.own: engine, hooks, profile, sites), not the shared toolkit's."""
    import hashlib
    sys.path.insert(0, ROOT) if ROOT not in sys.path else None
    from nexclash import records
    if not rec.get('modules'):
        return None
    got = records.hashes(sorted(records.own(rec) - set(records.PSEUDO)), root)
    return hashlib.sha256(json.dumps(got, sort_keys=True).encode()).hexdigest()[:16]


NOT_RECORDED = 'source at the build not recorded'


def built_from(rec, root=ROOT):
    """The record field `built_from` (tools/mkrecord.py): the hash of the game's own files a build was made from, with its
    outputs. Not a recipe field: it changes no digest and makes no stamp stale."""
    return {'sources': source_digest(rec, root), 'outputs': outputs_of(rec.get('outputs'))}


def built_source(rec, root=ROOT):
    """The hash of the game's own files that made the recorded outputs -> (hash, known). From `built_from` while it names these
    outputs; the files as they are now when the last rebuild check (the `checked` stamp, the same MD5s) read exactly those;
    else (an older record) the files as they are now, known False: taken as it is, and said (NOT_RECORDED)."""
    now, b = source_digest(rec, root), rec.get('built_from') or {}
    deps = (rec.get('checked') or {}).get('deps') or {}
    from nexclash import records
    mine = records.hashes(sorted(records.own(rec) - set(records.PSEUDO)), root) if rec.get('modules') else {}
    if mine and all(deps.get(k) == v for k, v in mine.items()) and deps.get('recipe') == records.recipe_digest(rec):
        return now, True
    if b.get('sources') and b.get('outputs') == outputs_of(rec.get('outputs')):
        return b['sources'], True
    return now, False


def tested_now(rec, root=ROOT, failed_ok=False):
    """Did a board pass test exactly the build the record holds? -> (True, "board pass ...") or (False, why not). No board's
    latest result may be a fail (failed_ok: a pass is enough, the fail is said), every output a player gets must be the one of
    that day (a rebuilt .nex, a variant included, is untested) and the game's own files those that made it (else a rebuild
    not yet recorded, or an edit after the tested build)."""
    f = flags(rec)
    outs, lead = outputs_of(rec.get('outputs')), default_roles(rec.get('outputs'))
    passes = [x for x in (rec.get('mark') or {}).get('board') or [] if x['result'] == 'pass' and x['build'] in {outs[k] for k in lead}]
    if not passes or not (f['hw'] == 'HW PASS' or (failed_ok and f['hw'] == 'BOARD FAIL')):
        return False, 'no board pass on the current build (%s)' % f['hw']
    b = passes[-1]
    if b.get('builds') != outs:
        return False, 'an output was rebuilt or added since the board pass of %s' % b['date']
    if not b.get('sources') or b['sources'] != source_digest(rec, root):
        return False, 'the game\'s own files are not those of the build in the board pass of %s' % b['date']
    return True, '%sboard pass %s %s on build %s%s' % ('BOARD FAIL %s; ' % f['why'] if f['hw'] == 'BOARD FAIL' else '', b['board'], b['date'],
                                                       b['build'][:8], ' (%s)' % b['sources_from'] if b.get('sources_from') else '')


def board_note(rec, root=ROOT):
    """One line on what the last board result was tied to and credited."""
    m = rec.get('mark') or {}
    b = m['board'][-1]
    e = next((h for h in reversed(m.get('history', [])) if holds(h, b['build'])), None)
    src = '; ' + b['sources_from'] if b.get('sources_from') else ''
    if b.get('sources') and not src and b['sources'] != source_digest(rec, root):
        src = '; the game\'s own files changed after this build: the result is the .nex\'s, not theirs'
    return 'board: %s on build %s%s: %s' % (b['result'], b['build'][:8], ' (%s)' % b['output'] if b.get('output') else '', (
        'v%s' % e['version'] if e else 'a build no player gets: no version credited' if b.get('output') else
        'not in the version history: no version credited (`version GAME V --build MD5` names it)')) + src


def flags(rec, reg=None):
    """The rule and hardware flags of a record, from its fields only -> {build, behind, stamped, hw, why}."""
    reg = register() if reg is None else reg
    m, cur = rec.get('mark') or {}, build_of(rec.get('outputs'))
    st = m.get('rules') or {}
    stamped = bool(st) and st.get('build') == cur
    have = set(st.get('ids') or []) | set(st.get('na') or {}) if stamped else set()
    behind = [r['id'] for r in reg if r['id'] not in have]
    why_not = dict(st.get('not_judged') or {}, **(st.get('not_met') or {})) if stamped else {}
    unjudged = [i for i in behind if stamped and i in (st.get('not_judged') or {})]
    slow = why_not.get(PACE_RULE) if stamped and PACE_RULE in (st.get('not_met') or {}) else None
    tests = m.get('board') or []
    outs, lead = outputs_of(rec.get('outputs')), default_roles(rec.get('outputs'))
    last = board_latest(rec)                                        # {(output, board): the latest result there}
    hw_note = (rec.get('status') or {}).get('evidence', {}).get('hardware', {}).get('level') == 'played on hardware' or human(rec)
    if board_say(rec, 'fail'):                                      # on any board, of any output of this build
        hw, why = 'BOARD FAIL', board_say(rec, 'fail')
    elif any(k in lead for k, _ in last):
        hw, why = 'HW PASS', board_say(rec, 'pass')
    elif last:                                                      # only a variant: it says nothing on the default build
        hw, why = 'NEEDS BOARD TEST', 'passed only on ' + board_say(rec, 'pass')
    elif tests:
        b = tests[-1]
        hw, why = 'NEEDS BOARD TEST', 'last board %s %s %s on build %s' % (b['result'], b['board'], b['date'], str(b['build'])[:8])
    elif hw_note:
        hw, why = 'HW UNTIED', 'a hardware note, no build MD5: `board` ties one'
    else:
        hw, why = 'NO BOARD TEST', ''
    return {'build': cur, 'behind': behind, 'reasons': why_not, 'not_judged': unjudged, 'pace_low': slow, 'pace': st.get('pace') if stamped else None,
            'stamped': stamped, 'hw': hw, 'why': why,
            'stale_stamp': bool(st) and not stamped, **({'alpha': True} if alpha.shown(rec) else {})}


def flag_line(name, f, total):
    if f.get('alpha'):
        rules = 'ALPHA: every rule is open for beta'
    elif not f['behind']:
        rules = 'rules ok'
    elif not f['stamped']:
        rules = 'RULES BEHIND: all %d (%s)' % (total, 'stamp is for another build' if f['stale_stamp'] else 'unstamped')
    else:
        rules = 'RULES BEHIND: ' + ', '.join(i + (' (not judged)' if i in f['not_judged'] else '') for i in f['behind'])
    if f['pace_low']:
        rules = 'PACE BELOW MINIMUM%s; ' % (' %.4f' % f['pace'] if f['pace'] is not None else '') + rules
    return '%-40s %-16s %s%s' % (name, f['hw'], rules, ' [%s]' % f['why'] if f['why'] and f['hw'] != 'NO BOARD TEST' else '')


def cmd_flags(a, recs=None, reg=None, out=print):
    """One line per game, then the counts; --behind / --rule ID / --board pick, --limit N takes a batch."""
    reg = register() if reg is None else reg
    if a.rule and a.rule not in [r['id'] for r in reg]:
        out('flags: unknown rule id %s' % a.rule)
        return 2
    recs = [r for r in (all_records() if recs is None else recs) if not a.games or r['name'] in a.games]
    rows = [(r['name'], flags(r, reg)) for r in recs]
    late = [f for _, f in rows if not f.get('alpha')]                # an alpha is behind on all of them, and in no bulk batch
    pick = [(n, f) for n, f in rows if (not a.behind or f['behind'] and not f.get('alpha')) and (not getattr(a, 'slow', False) or f['pace_low']) and (not a.rule or a.rule in f['behind'])
            and (not a.board or f['hw'] == 'NEEDS BOARD TEST')]
    if a.limit:
        pick = pick[:a.limit]
    if a.json:
        out(json.dumps([dict(f, name=n) for n, f in pick], indent=1))
        return 0
    for n, f in pick:
        out(flag_line(n, f, len(reg)))
    count = lambda k: sum(1 for _, f in rows if f['hw'] == k)
    out('flags: %d game(s), %d shown; rules behind %d (unstamped %d); pace below minimum %d; %s' % (
        len(rows), len(pick), sum(1 for f in late if f['behind']), sum(1 for f in late if not f['stamped']),
        sum(1 for _, f in rows if f['pace_low']),
        ', '.join('%s %d' % (k, count(k)) for k in HW_FLAGS)) + ('; alphas %d' % (len(rows) - len(late)) if len(late) < len(rows) else ''))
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
    """[(PR number, record, label to add or None (a board fail), labels to take off, add the speed label?)] for the PRs whose mark
    or speed label is missing or wrong."""
    found, unclear = game_prs(recs, prs)
    by = {r['name']: r for r in recs}
    plan = []
    for n, p in sorted(found.items(), key=lambda kv: kv[1]['number']):
        if not level(by[n]):
            continue
        m = public(by[n])                       # None: a board fail, no label (an old one comes off)
        lab = LABEL % m if m else None
        have = [x['name'] for x in p.get('labels', [])]
        slow = speedtag.below(by[n])
        off = [x for x in have if x.startswith('mark: ') and x != lab or x == speedtag.LABEL and not slow]
        if (lab and lab not in have) or off or slow and speedtag.LABEL not in have:
            plan.append((p['number'], n, lab, off, slow and speedtag.LABEL not in have))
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
        if speedtag.LABEL not in names:
            gh(['label', 'create', speedtag.LABEL, '-R', repo, '--color', 'fbca04', '--description', SPEED_LABEL_TEXT])
            print('created label %r on %s' % (speedtag.LABEL, repo))
    prs = json.loads(gh(['pr', 'list', '-R', repo, '--state', 'merged', '--limit', '2000',
                         '--json', 'number,headRefName,title,labels']))
    plan, unclear = label_plan(all_records(), prs)
    for num, n, lab, off, slow in plan:
        print('%s #%d %s: %s%s%s' % ('APPLY' if a.apply else 'would label', num, n, lab or 'no mark label (BOARD FAIL)',
                                     ', ' + speedtag.LABEL if slow else '', ' (off: %s)' % ', '.join(off) if off else ''))
        if a.apply:
            gh(['pr', 'edit', str(num), '-R', repo] + (['--add-label', lab] if lab else []) + (['--add-label', speedtag.LABEL] if slow else [])
               + sum((['--remove-label', x] for x in off), []))
    print('labels: %d PR(s) %s; %d branch(es) not matched to one game: %s' % (
        len(plan), 'labelled' if a.apply else 'to label (dry run: --apply)', len(unclear), ', '.join(unclear[:20]) or '-'))
    return 0


# ------------------------------------------------------------------------------------------- speed tag

def seed_speed(rec):
    """The first speed tag of a record without one, from its B2 stamp (mark.rules: a pace, the build's MD5, the date) -> did it?
    A stamp of another build, or without a pace, gives none: no figure is read out of prose."""
    st = (rec.get('mark') or {}).get('rules') or {}
    if speedtag.of(rec) or st.get('pace') is None or st.get('build') != build_of(rec.get('outputs')) or not st.get('build'):
        return False
    speedtag.put(rec, st['pace'], STAGE_HOW, st['date'], build=st['build'])
    return True


def cmd_speed(a, recs=None, out=print, root=ROOT):
    """The list, slowest first: what to make faster next. It fails nothing."""
    recs = all_records(root) if recs is None else recs
    unknown = sorted(set(a.games) - {r['name'] for r in recs})
    if unknown or a.reason and len(a.games) != 1:
        out('speed: %s' % ('no docs/records/%s.json' % unknown[0] if unknown else '--reason needs one GAME'))
        return 1
    recs = [r for r in recs if not a.games or r['name'] in a.games]
    if a.seed:
        done = [r for r in recs if seed_speed(r)]
        for r in done:
            save(r, root)
        out('speed: %d record(s) tagged from their B2 stamp; then python -m nexclash.records views' % len(done))
        return 0
    if a.reason:
        r = recs[0]
        if not speedtag.of(r):
            out('speed: %s: %s, so there is nothing to give a reason for' % (r['name'], speedtag.NONE))
            return 1
        r[speedtag.FIELD]['reason'] = ' '.join(a.reason.split())
        save(r, root)
    import bulkmode
    got = sorted((r for r in recs if speedtag.of(r)), key=lambda r: (speedtag.of(r)['pace'], r['name']))
    for r in got:
        s = speedtag.of(r)
        if s['pace'] < 1 or a.all or a.games:
            out('%-40s %-44s %s%s%s' % (r['name'], speedtag.text(r) + (' (worst third %s)' % s['worst'] if s.get('worst') else ''), '%s, %s' % (
                s['how'], s['date']), '; below %.2f: first to be made faster' % bulkmode.PACE_MIN if s['pace'] < bulkmode.PACE_MIN else '',
                '; reason: ' + s['reason'] if s.get('reason') else ''))
    none = [r['name'] for r in recs if not speedtag.of(r)]
    if a.all or a.games:
        for n in none:
            out('%-40s %s' % (n, speedtag.NONE))
    slow = sum(1 for r in got if speedtag.below(r))
    out('speed: %d game(s): %d below the original, %d at full speed, %d not measured' % (len(recs), slow, len(got) - slow, len(none)))
    return 0


# ------------------------------------------------------------------------------------------- beta release

def release_steps(slug):
    return ['1 stage close for B2, its lessons as new files in docs/kb/lessons (never a shared page): python tools/stage_close.py %s --stage B2 '
            '--note "..." (its doccheck and learncheck pass)' % slug,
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


def b2_proof(rec):
    """What shows that this record's own build passed B2: (what, '') or (None, what is missing and how to get it). The notes' B2
    line is no proof: it stays when the game is built again."""
    build, m = build_of(rec.get('outputs')), rec.get('mark') or {}
    st = m.get('rules') or {}
    if not build:
        return None, 'the record holds no build'
    if st.get('build') == build and st.get('b2'):
        return 'the B2 stamp of this build (%s)' % st['b2'], ''
    for e in m.get('history') or []:            # before the stamps: the runner's own entry
        if e.get('build') == build and stage_run(e):
            return 'the runner\'s pass of this build (%s)' % stage_run(e), ''
    if board_say(rec, 'pass') and not board_say(rec, 'fail') and not alpha.shown(rec):
        return 'a board pass of this build (%s); no B2 pass of it on record: say so in the PR' % board_say(rec, 'pass'), ''
    was = sorted({str(e['build'])[:8] for e in m.get('history') or [] if e.get('by') == 'stage B2' and e.get('build') not in (None, build)})
    return None, ('nothing shows that build %s passed B2%s.\n  The run folder that passed B2 with this build: python tools/marks.py stamp %s '
                  '--run FOLDER, then release again.\n  No such folder (built again since, or never run): pass B2 with this build first '
                  '(python tools/runner.py check B2); it writes the stamp.' % (
                      build[:8], ' (B2 passed with %s)' % ', '.join(was) if was else '', rec.get('name')))


def must_say(rec):
    """What the PR and the release text must name: the rules not met, those nobody judged, and what the look could not judge."""
    st, low = rec['mark']['rules'], flags(rec)['pace_low']
    out = ['PACE BELOW MINIMUM'] if low else []
    out += [t for t in rule_lines(st)[1:] if t.startswith(('RULES NOT MET', 'RULES not judged'))]
    out += ['RULES not judged: %s: newer than the stamp' % i for i in in_force() if i not in st['ids'] and not any(i in (st.get(k) or {}) for k in WHY_KEYS)]
    if 'look_open' in st:
        out += ['LOOK not judged: item %s: %s' % kv for kv in st['look_open'].items()]
    else:
        out.append('LOOK: no measured look of this build on record')
    return out


def own_said(notes):
    """The bytes the game's notes declare as the build's own (nexclash/divergence): the PR must name them, stamp or no stamp."""
    sys.path.insert(0, ROOT)
    from nexclash import divergence
    ranges, wrong = divergence.declared(notes)
    return ['NOT COMPARED by the divergence check, %s: %s' % ('a buffer the figures are left out of' if r.figure else 'the build\'s own bytes', r) for r in ranges] + ['BUILD\'S OWN BYTES line is wrong: %s' % w for w in wrong]


def release_alpha(a, root=ROOT, views=_views):
    """`release GAME --alpha`: what the PR of an alpha says; --apply: the record views and the label."""
    rec = load(a.game, root)
    why = 'no docs/records/%s.json' % a.game if rec is None else 'its mark is %s, no alpha' % shown(rec) if not alpha.shown(rec) else alpha_stale(rec, root)
    if why:
        print('release: refused: %s (python tools/alphacheck.py -d FOLDER)' % why)
        return 1
    print('release (alpha) of %s v%s\n  say in the PR: %s\n  say in the PR: speed: %s\n  say in the PR: the notes\' "Not tested" list\n  say in the PR: open for beta: %s' % (
        a.game, current_version(rec), alpha.WARNING, speedtag.text(rec), '; '.join(alpha.let_off(rec).values())))
    if a.apply:
        print('  record views: %s' % (', '.join(views()) or 'up to date'))
        if a.pr:
            gh(['pr', 'edit', str(a.pr), '-R', a.repo, '--add-label', LABEL % alpha.MARK])
            print('  labelled #%d %s' % (a.pr, LABEL % alpha.MARK))
    return 0


def cmd_release(a, root=ROOT, views=_views):
    if getattr(a, 'alpha', False):
        return release_alpha(a, root, views)
    if not a.beta:
        print('release: only --beta is defined (silver comes from a B3 pass)')
        return 2
    rec = load(a.game, root)
    if rec is None:
        print('release: no docs/records/%s.json' % a.game)
        return 1
    proof, missing = b2_proof(rec)
    if not proof:
        print('release: refused, nothing written: ' + missing)
        return 1
    before = json.dumps(rec.get('mark'), sort_keys=True)
    mk = json.loads(json.dumps(rec.get('mark') or {})) or versions(rec)
    if (mk.get('rules') or {}).get('b2') and mk['rules'].get('build') == build_of(rec.get('outputs')):
        earn(mk, current_version(rec), 'beta', {'reason': 'B2 passed; ' + proof}, 'stage B2', mk['rules']['b2'], build=build_of(rec.get('outputs')),
             builds=outputs_of(rec.get('outputs')))
    credit(mk)
    put(rec, mk, root, write=a.apply)           # a new release carries the game's highest mark forward
    m = public(rec)
    notes = os.path.join(root, 'games', rec['doc']) if rec.get('doc') else None
    text = open(notes, encoding='utf-8').read() if notes and os.path.exists(notes) else ''
    closed = bool(B2_CLOSED.search(text))
    print('release (beta) of %s v%s, mark %s' % (a.game, current_version(rec), shown(rec)))
    print('  B2: ' + proof)
    same = json.dumps(rec.get('mark'), sort_keys=True) == before
    if a.apply:
        stale = views()
        print('  record: %s; record views: %s' % ('no change' if same else 'written', 'rewritten: ' + ', '.join(stale) if stale else 'up to date'))
    else:
        print('  NOTHING WRITTEN (no --apply). With it: docs/records/%s.json %s, the record views%s' % (
            a.game, 'stays as it is' if same else 'gets this mark', ', the label %s on #%d' % (LABEL % m, a.pr) if a.pr and m else ''))
    print('  B2 stage close in games/%s: %s' % (rec.get('doc'), 'found' if closed else 'NOT FOUND'))
    print('  speed: %s%s' % (speedtag.text(rec), ': say it in the PR and the release text; label `%s`' % speedtag.LABEL if speedtag.below(rec) else
                             ': say it in the PR (python tools/speedtest.py %s measures it)' % a.game if not speedtag.of(rec) else ''))
    f = flags(rec)
    print('  hardware: %s%s%s' % (f['hw'], ' [%s]' % f['why'] if f['why'] else '',
                                  ': say BOARD FAIL in the PR and the release text; no mark label' if f['hw'] == 'BOARD FAIL' else ''))
    if f['stamped']:
        said = must_say(rec) + own_said(text)
        print('  say in the PR and the release text: %s' % (' | '.join(said) or 'every rule is met, and the look judged every item'))
        for t in rule_lines(rec['mark']['rules']):
            print('  ' + t)
    else:
        print('  rules: no stamp for this build: say RULES BEHIND in the PR (python tools/marks.py stamp %s --run FOLDER, its B2 run, '
              'says which)' % a.game)
        for t in own_said(text):
            print('  say in the PR and the release text: ' + t)
    for s in release_steps(a.game):
        print('  ' + s)
    if a.pr and a.apply and m:
        gh(['pr', 'edit', str(a.pr), '-R', a.repo, '--add-label', LABEL % m])
        print('  labelled #%d %s' % (a.pr, LABEL % m))
        if speedtag.below(rec):
            gh(['pr', 'edit', str(a.pr), '-R', a.repo, '--add-label', speedtag.LABEL])
            print('  labelled #%d %s' % (a.pr, speedtag.LABEL))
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
    want([p[0:1] + p[2:4] for p in plan] == [(7, 'mark: beta', ['mark: silver']), (9, 'mark: silver', [])],
         'label plan: %s' % plan)
    want(unclear == ['#6 add-cobra-jet-set-willy', '#4 add-someone-else'], 'unmatched branches listed: %s' % unclear)
    # A189 / A190: release finds stage_close's own B2 line and regenerates the record views
    import types
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        os.makedirs(os.path.join(t, 'games'))
        now_, old_ = 'a' * 32, 'b' * 32
        go = types.SimpleNamespace(game='r', beta=True, pr=None, apply=True)
        dry = types.SimpleNamespace(game='r', beta=True, pr=None, apply=False)
        def said(args, **mark):
            save(dict({'name': 'r', 'doc': 'r.md', 'version': '1.0', 'outputs': {'sprites': {'file': 'r.nex', 'md5': now_}}}, **mark), t)
            raw, buf = open(rec_path('r', t), 'rb').read(), io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = cmd_release(args, t, views=lambda: calls.append(1) or ['STATUS.md'])
            return rc, buf.getvalue(), open(rec_path('r', t), 'rb').read() != raw
        open(os.path.join(t, 'games', 'r.md'), 'w').write('# R\n- 2026-12-21 stage B2 (hooks verified): 2 user rounds.\n')
        calls = []
        # the notes' B2 line alone proves nothing of this build; a B2 pass of an older build neither; a hand stamp neither
        ran = lambda md5, why='B2 passed; x', by='stage B2': {'mark': 'beta', 'version': '1.0', 'by': by, 'date': '2026-12-21', 'history': [
            {'version': '1.0', 'date': None, 'build': md5, 'mark': 'beta', 'earned': '2026-12-21', 'by': by, 'evidence': {'reason': why}}]}
        hand = {'ids': in_force(), 'build': now_, 'date': '2026-12-22', 'by': 'hand'}
        for what, mark in (('no mark', {}), ('an older build', {'mark': ran(old_)}), ('an old release', {'mark': ran(now_, 'beta release after B2')}),
                           ('a hand stamp', {'mark': dict(ran(old_), rules=hand)}), ('a stamp of an older build', {'mark': dict(ran(old_), rules=dict(
                               hand, build=old_, b2='2026-12-21'))})):
            rc, text, wrote = said(go, **mark)
            want(rc == 1 and not calls and not wrote and 'marks.py stamp r --run FOLDER' in text and 'runner.py check B2' in text,
                 'release: %s taken as a B2 pass of this build: %s' % (what, text))
        stamped = dict(ran(old_), rules={'ids': in_force()[1:], 'not_judged': {in_force()[0]: 'nobody looked'}, 'build': now_, 'date': '2026-12-22',
                                         'b2': '2026-12-22', 'look_open': {'h': 'no figure of the original'}})
        rc, text, wrote = said(dry, mark=stamped)
        want(rc == 0 and not calls and not wrote and 'NOTHING WRITTEN' in text and 'gets this mark' in text, 'release without --apply: %s' % text)
        line = next((x for x in text.splitlines() if 'say in the PR' in x), '')
        rn, own_ = os.path.join(t, 'games', 'r.md'), 'written by 0x8300-0x8327; read by 0x8300-0x8327: the cell composer, graphics blanked'
        plain_ = open(rn, encoding='utf-8').read()          # the build's own bytes: the PR must name them; no line, nothing said
        open(rn, 'w', encoding='utf-8').write(plain_ + '- Build\'s own bytes: 0x9320-0x9327: %s\n' % own_)
        named = said(dry, mark=stamped)[1]
        buf_ = '0xA000-0xAFFF: drawn by 0x8300-0x8327; copied by 0x8300-0x8327: the figures are sprites'
        open(rn, 'w', encoding='utf-8').write(plain_ + '- Figure buffer: %s\n' % buf_)
        want('NOT COMPARED by the divergence check, a buffer the figures are left out of: ' + buf_ in said(dry, mark=stamped)[1], 'release: the figure buffer is not named')
        open(rn, 'w', encoding='utf-8').write(plain_)
        want('NOT COMPARED' not in text and 'NOT COMPARED by the divergence check, the build\'s own bytes: 0x9320-0x9327: ' + own_ in named,
             'release: the build\'s own bytes are not named: %s' % named)
        want('RULES not judged: %s: nobody looked' % in_force()[0] in line and 'LOOK not judged: item h' in line, 'release: not judged not said: %s' % line)
        rc, text, wrote = said(go, mark=stamped)
        want(rc == 0 and calls == [1] and wrote and best(load('r', t)['mark'])['build'] == now_, 'release --apply on a stamped build: %r %s' % (rc, text))
        full = dict(stamped, rules=dict(stamped['rules'], ids=in_force(), not_judged={}, look_open={}))
        want('every rule is met' in said(dry, mark=full)[1], 'release: a clean stamp still has something to say')
        want(said(go, mark=ran(now_))[0] == 0 and said(go, mark=ran(now_, by='stage B3'))[0] == 0, 'release: a pass from before the stamps is locked out')
        tested = [{'build': now_, 'board': 'KS3', 'date': '2026-12-22', 'result': 'pass'}]
        fails = tested + [{'build': now_, 'board': 'KS3', 'date': '2026-12-23', 'result': 'fail'}]
        want('no B2 pass of it on record' in said(go, mark=dict(ran(old_), board=tested))[1] and said(go, mark=dict(ran(old_), board=fails))[0] == 1,
             'release: a board pass of this build is no way in, or a failed one is')
        both = board(dict({'name': 'r', 'outputs': {'sprites': {'md5': now_}}}, mark=ran(now_)), 'KS3', 'pass', '2026-12-22', write=False)
        want(level(both) == 'bronze' and b2_proof(both)[0] == 'the runner\'s pass of this build (B2 2026-12-21)' and not problems(both),
             'release: a board pass hides the B2 pass before it: %s' % (b2_proof(both),))
        # stamp --run: proof only from a run that passed B2 with this build
        import hashlib
        run = os.path.join(t, 'run')
        os.makedirs(os.path.join(run, 'out')); os.makedirs(os.path.join(run, 'look'))
        nex, lookf = os.path.join(run, 'out', 'r_sprites.nex'), os.path.join(run, 'look', 'bulk_look.json')
        open(nex, 'wb').write(b'nex')
        md5 = hashlib.md5(b'nex').hexdigest()
        for what, passed, look, build, ok in (
                ('its look', {'B2': '2030-01-01T00:00:00Z'}, md5, md5, True), ('no B2 pass', {}, md5, md5, False),
                ('another build', {'B2': '2030-01-01T00:00:00Z'}, md5, now_, False), ('a look at another build', {'B2': '2030-01-01T00:00:00Z'}, old_, md5, False),
                ('no look file', {'B2': '2030-01-01T00:00:00Z'}, None, md5, True), ('built again after the pass', {'B2': '2020-01-01T00:00:00Z'}, None, md5, False)):
            json.dump({'passed': passed}, open(os.path.join(run, 'RUN.json'), 'w'))
            if look:
                json.dump({'md5': look, 'items': {'a': [], 'h': []}, 'not_judged': {'h': 'x'}}, open(lookf, 'w'))
            elif os.path.exists(lookf):
                os.remove(lookf)
            r = stamp({'name': 'r', 'doc': 'r.md', 'version': '1.0', 'outputs': {'sprites': {'md5': build}}}, run=run, root=t, write=False)
            want(bool(b2_proof(r)[0]) == ok and (what != 'its look' or r['mark']['rules']['look_open'] == {'h': 'x'}), 'stamp --run, %s: %s' % (what, b2_proof(r)))
    want(not B2_CLOSED.search('- 2026-12-21 stage B3 (x).') and B2_CLOSED.search('- 2026-12-01 stage 2 (old).'),
         'B2 close pattern: B3 taken, or the old form missed')
    bad += build_selfcheck() + stamp_selfcheck() + rules_selfcheck() + speedtag.selfcheck() + speed_selfcheck()
    return bad


def build_selfcheck():
    """A board pass is credited to the version whose .nex MD5 it was made on, and to no other."""
    bad = []
    def want(ok, what):
        if not ok:
            bad.append('builds: ' + what)
    A, B, C, D, E = (c * 32 for c in 'abcde')
    def rec(sprites=A, **more):
        r = {'name': 'g', 'version': '1.0', 'outputs': dict({'plain': {'file': 'g.nex', 'md5': 'f' * 32},
             'sprites': {'file': 'g_sprites.nex', 'md5': sprites}}, **{k: {'file': 'g_%s.nex' % k, 'md5': v} for k, v in more.items()})}
        return put(r, dict(versions(r)), write=False)
    b2 = lambda r, d='2026-12-20': put(r, (lambda m: (earn(m, current_version(r), 'beta', {'reason': 'x'}, 'stage B2', d,
                 build=build_of(r['outputs']), builds=outputs_of(r['outputs'])), credit(m), m)[-1])(r['mark']), write=False)
    hist = lambda r: [(h['version'], h['build'], h.get('mark')) for h in r['mark']['history']]
    test = lambda r, res='pass', **k: board(json.loads(json.dumps(r)), 'KS3', res, '2026-12-22', write=False, **k)
    r = test(b2(rec()), build=E)
    want(level(r) == 'beta' and hist(r) == [('1.0', A, 'beta')] and r['mark']['board'][0]['build'] == E and 'no version credited' in board_note(r)
         and flags(r)['hw'] == 'NEEDS BOARD TEST' and not problems(r), 'a pass on an unknown build credits no version: %s' % hist(r))
    r = add_version(r, '0.9', E, write=False)
    want(level(r) == 'bronze' and r['mark']['version'] == '0.9' and hist(r)[1] == ('1.0', A, 'beta'), 'once its version is named, that one: %s' % hist(r))
    r = test(b2(rec()))
    want(level(r) == 'bronze' and hist(r) == [('1.0', A, 'bronze')] and cell(r) == 'bronze (earned on v1.0)', 'a pass on the current build: %s' % cell(r))
    r['outputs']['sprites']['md5'] = B                              # rebuilt under the same version number
    want(cell(r) == 'bronze (earned on v1.0, an earlier build)', 'a rebuild is said before any stage runs: %s' % cell(r))
    r = b2(r, '2026-12-23')
    want(hist(r) == [('1.0', A, 'bronze'), ('1.0', B, 'beta')] and cell(r) == 'bronze (earned on v1.0, an earlier build)'
         and flags(r)['hw'] == 'NEEDS BOARD TEST' and not problems(r), 'the rebuild has its own entry; the mark is carried: %s %s' % (hist(r), cell(r)))
    r = test(r, build=A)
    want(hist(r)[1] == ('1.0', B, 'beta'), 'a later pass on the old build leaves the new one: %s' % hist(r))
    r = test(r)
    want(hist(r)[1] == ('1.0', B, 'bronze') and cell(r) == 'bronze (earned on v1.0)' and flags(r)['hw'] == 'HW PASS', 'the rebuild passes: %s' % cell(r))
    r['version'] = '1.1'
    r['outputs']['sprites']['md5'] = C
    r = b2(r, '2026-12-24')
    want(hist(r)[2] == ('1.1', C, 'beta') and cell(r) == 'bronze (earned on v1.0)', 'the next version carries it by name: %s' % cell(r))
    r = test(b2(rec()), 'fail')
    want(level(r) == 'beta' and flags(r)['hw'] == 'BOARD FAIL', 'a fail earns nothing')
    r = test(test(b2(rec())), 'fail')
    want(level(r) == 'bronze' and flags(r)['hw'] == 'BOARD FAIL', 'a human mark never drops')
    # a board fail is said wherever the mark is shown, or the mark is left out; only a pass on the same board clears it
    from nexclash import records
    def row(r):
        r = dict(r, game='G', doc='g.md', engine='g', status={'hardware': 'Not tested.', 'next': 'A hardware round.'}, rebuild={},
                 inputs={'snapshot': {'md5': 's'}, 'recordings': []})
        pr = [{'number': 1, 'headRefName': 'add-g', 'labels': [{'name': 'mark: beta'}]}]
        cols = records.view_status([r]).split('\n')[3].split(' | ')
        return cols[1], cols[6], cols[7], records.view_verified([r])['snapshots']['s'].get('mark'), label_plan([r], pr)[0][0][2:4], shown(r)
    on = lambda r, name, res, day, **k: board(json.loads(json.dumps(r)), name, res, '2026-12-%d' % day, write=False, **k)
    a, b = on(b2(rec()), 'KS3', 'pass', 22), 'BOARD FAIL KS3 2026-12-23'
    want(row(a) == ('bronze (earned on v1.0)', 'board pass: KS3 2026-12-22', '- |', 'bronze', ('mark: bronze', ['mark: beta']),
                    'bronze (earned on v1.0)'), 'a board pass as shown: %s' % (row(a),))
    a = on(a, 'KS3', 'fail', 23)
    want(row(a) == ('bronze (earned on v1.0), ' + b, 'board FAIL: KS3 2026-12-23', 'A hardware round. |', None, (None, ['mark: beta']),
                    'bronze (earned on v1.0), ' + b) and best(a['mark'])['mark'] == 'bronze' and not problems(a), 'a later fail as shown: %s' % (row(a),))
    want(flags(on(a, 'N-Go', 'pass', 24))['hw'] == 'BOARD FAIL' and flags(on(on(b2(rec()), 'N-Go', 'pass', 24), 'KS3', 'fail', 23))['why'] == 'KS3 2026-12-23',
         'a pass on another board hides a fail')
    want(flags(on(a, 'ks3', 'pass', 24))['hw'] == 'HW PASS' and 'BOARD FAIL' not in cell(on(a, 'KS3', 'pass', 24)), 'a later pass on the same board clears it')
    want(flags(on(a, 'KS3', 'pass', 24, build=E))['hw'] == 'BOARD FAIL', 'a pass of another build clears it')
    c = on(on(b2(rec(enhanced=D)), 'KS3', 'fail', 22, output='enhanced'), 'KS3', 'pass', 23)
    want(flags(c)['why'] == 'enhanced: KS3 2026-12-22' and flags(c)['hw'] == 'BOARD FAIL', 'a pass of one output hides the fail of another: %s' % flags(c))
    c = dict(a, outputs={'sprites': {'file': 'g_sprites.nex', 'md5': B}})
    want('BOARD FAIL' not in cell(c) and row(c)[1] == 'board fail: KS3 2026-12-23 (an earlier build)', 'a rebuilt game carries the old fail: %s' % (row(c),))
    # tested_now(): the build of the board pass, and nothing built since
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'nexclash'))
        src = os.path.join(t, 'nexclash', 'g.py')
        open(src, 'w').write('A = 1\n')
        one = dict(b2(rec(enhanced=D)), modules=['g'], own_modules=['g'], data=[])
        r = test(one, root=t)
        now = lambda r: tested_now(r, t)[0]
        want(now(r) and not now(one) and not now(test(one, 'fail', root=t)) and not now(test(one, output='enhanced', root=t)),
             'a board pass on the current build: %s' % (tested_now(r, t),))
        want(not now(test(r, 'fail', root=t)) and len(test(r, root=t)['mark']['board']) == 1, 'a later fail; the same result twice')
        for role in ('sprites', 'enhanced'):
            x = json.loads(json.dumps(r))
            x['outputs'][role]['md5'] = E
            want(not now(x) and not now(b2(x, '2026-12-23')), 'a rebuilt %s .nex uses the old board pass' % role)
        x = json.loads(json.dumps(r))
        x['outputs']['option'] = {'file': 'g_option.nex', 'md5': E}
        want(not now(x), 'an added output uses the old board pass')
        want('not recorded' in tested_now(r, t)[1] and 'not recorded' in board_note(r, t), 'an older record: its source is not on record, not said')
        want(tested_now(test(r, 'fail', root=t), t, True)[0] and 'BOARD FAIL KS3' in tested_now(test(r, 'fail', root=t), t, True)[1]
             and not tested_now(test(one, 'fail', root=t), t, True)[0], 'failed_ok: a fail after a pass, not a fail alone')
        new = dict(one, built_from=built_from(one, t))
        r2 = test(new, root=t)
        want(now(r2) and 'not recorded' not in tested_now(r2, t)[1], 'the build\'s own source: %s' % (tested_now(r2, t),))
        open(src, 'w').write('A = 2\n')
        want(not now(r) and not now(r2), 'an engine changed since the board pass')
        r2 = test(new, root=t)
        want(not now(r2) and 'changed after this build' in board_note(r2, t), 'an engine edited after the build is vouched for: %s' % board_note(r2, t))
        want(now(test(dict(new, built_from=built_from(new, t)), root=t)), 'rebuilt from the edited engine to the same .nex, tested')
        want(now(test(one, root=t)), 'an older record cannot take a board pass any more')
        want('not recorded' in board_note(test(dict(new, built_from=dict(new['built_from'], outputs={'sprites': E})), root=t), t), 'the source of other outputs is used')
        from nexclash import records
        deps = dict(records.hashes(['nexclash/g.py'], t), recipe=records.recipe_digest(new))
        want(now(test(dict(new, checked={'deps': deps}), root=t)) and not now(test(dict(new, checked={'deps': dict(deps, recipe='x')}), root=t)),
             'a passed rebuild check of the edited engine (the same outputs)')
    # variants
    r = test(b2(rec(enhanced=D)), output='enhanced')
    f = flags(r)
    want(r['mark']['board'][0]['output'] == 'enhanced' and r['mark']['board'][0]['build'] == D and level(r) == 'bronze'
         and r['mark']['evidence']['output'] == 'enhanced' and f['hw'] == 'NEEDS BOARD TEST' and 'enhanced' in f['why'] and not problems(r),
         'a variant\'s pass names the variant, not the default build: %s' % f)
    want(flags(test(r))['hw'] == 'HW PASS' and flags(test(r, 'fail', output='enhanced'))['hw'] == 'BOARD FAIL', 'default pass; variant fail')
    r['outputs']['enhanced']['md5'] = E                             # only the variant was rebuilt
    want('an earlier build' in cell(r), 'a rebuilt variant does not inherit: %s' % cell(r))
    r = b2(r, '2026-12-23')
    want([h.get('mark') for h in r['mark']['history']] == ['bronze', 'beta'], 'it has its own entry: %s' % hist(r))
    r = b2(rec())
    r['rework'] = [{'name': 'v11', 'version': '1.1', 'outputs': {'sprites': {'file': 'g_sprites.nex', 'md5': C}}}]
    r = test(r, build=C)
    want(hist(r) == [('1.0', A, 'beta'), ('1.1', C, 'bronze')] and cell(r) == 'bronze (earned on v1.1)', 'a rework\'s build: its version: %s' % cell(r))
    r = test(b2(rec()), output='plain')
    want(level(r) == 'beta' and 'no player gets' in board_note(r), 'the plain conversion beside a sprite build earns nothing')
    r = test(b2(rec(sprites_loading=D)), output='sprites_loading')
    want(flags(r)['hw'] == 'HW PASS', 'the default build with its loading screen is the default build: %s' % flags(r))
    two = rec(enhanced=D)
    del two['outputs']['sprites']
    for k, why in (({}, 'which of two builds'), ({'output': 'smooth'}, 'an unknown output'), ({'build': 'abc'}, 'a cut MD5')):
        try:
            test(two, **k)
            bad.append('builds: %s was accepted' % why)
        except ValueError:
            pass
    want(flags(test(test(two, 'fail', output='plain'), output='enhanced'))['hw'] == 'BOARD FAIL', 'no sprites output: a fail is not hidden by another\'s pass')
    r = b2(rec())
    r['mark']['history'][0].update(mark='silver', earned='2026-12-20', by='stage B3', evidence={'frames': 1, 'reach': 'x'})
    r['outputs']['sprites']['md5'] = B
    want(level(demote(r, 'aliens over the frame', 'owner report', when='2026-12-23', write=False)) == 'beta', 'a fault in the rebuild is a regression')
    h = rec()
    h.pop('version')
    h['mark']['history'].append({'version': '1.1', 'build': B})
    h['outputs']['sprites']['md5'] = B
    want(current_version(h) == '1.1', 'no version field: the history\'s version of that build')
    m = rec()['mark']
    m['history'][0].update(mark='bronze', earned='2026-12-22', by='set', evidence={'who': 'o', 'date': '2026-12-22', 'build': E})
    want(any('earned on build' in x for x in problems({'name': 'g', 'mark': refresh(m)})), 'a mark on another build\'s entry is listed')
    return bad


def stamp_selfcheck():
    """judge_rules() on the real register: a good run meets every rule; a run that shows less is stamped with less, and why."""
    bad = []
    def want(ok, what):
        if not ok:
            bad.append('stamp: ' + what)
    import copy
    import doccheck
    ids = in_force(None, '2026-12-22')
    good = {'look': {'md5': 'm', 'items': {k: [] for k in 'abcdefgh'}, 'pace': 1.0, 'pace_source': 'simulator', 'lines': [], 'when': '2026-12-22',
                     'player_colour': '1 of 3 figures shown have it (dark white, the default), not confirmed as the player: look'},
            'notes': '- Look: 2026-12-22, pass: fine by me\n- Default 4: met: one fixed colour per figure type, set in COLOURS\n- Player colour: dark white\n'
                     '- Figure outline: shape: no mask in the plotter\n- See-through effect: yes: the hero over the ladders\n',
            'toggles': {'No figure outlines', 'Original see-through'}, 'names': set(doccheck.PAINT), 'pace_builds': 0}
    def run(notes=None, **more):
        f = copy.deepcopy(good)
        for k, v in more.items():
            f['look'][k] = v
        f['notes'] = f['notes'] if notes is None else notes
        return judge_rules(f, 'm', '2026-12-22')
    where = lambda st, i: next((k for k in WHY_KEYS if i in st.get(k, {})), 'met' if i in st['ids'] else None)
    st = run()
    want(st['ids'] == ids and not any(st.get(k) for k in WHY_KEYS), 'a good run is not stamped with every rule: %s' % st)
    want('look-align-by-pass' not in ids, 'a check method is a build default')
    slow = copy.deepcopy(good)
    slow['look']['pace'], slow['pace_builds'] = 0.9599, 2
    st = judge_rules(slow, 'm', '2026-12-22')
    rec = {'name': 'g', 'outputs': {'sprites': {'md5': 'm'}}, 'mark': {'rules': st}}
    f = flags(rec)
    want(where(st, PACE_RULE) == 'not_met' and 'after 2 builds' in st['not_met'][PACE_RULE] and f['behind'] == [PACE_RULE]
         and 'PACE BELOW MINIMUM 0.9599; RULES BEHIND: pace-min-096' in flag_line('g', f, 9), 'a build carried below the pace minimum: %s %s'
         % (st, flag_line('g', f, 9)))
    want(not flags(dict(rec, mark={'rules': run()}))['pace_low'], 'a build at the minimum is flagged slow')
    drifted = _judge({'id': PACE_RULE, 'shown_by': 'pace'}, {'pace': {'md5': 'm', 'pace': 0.99, 'drifted': 'NOT MEASURED on the emulator: x'}, 'notes': ''}, 'm')
    want(drifted == ('not_judged', 'NOT MEASURED on the emulator: x'), 'a drifted emulator run was stamped: %r' % (drifted,))
    for md5, pace, group in (('m', 0.80, 'not_met'), ('m', 0.96, 'met'), ('older', 0.80, 'not_judged'), ('m', None, 'not_judged')):   # single mode: no bulk look
        st = judge_rules(dict(copy.deepcopy(good), look=None, pace={'md5': md5, 'pace': pace, 'pace_source': 'simulator'}), 'm', '2026-12-22')
        low = flags({'name': 'g', 'outputs': {'sprites': {'md5': 'm'}}, 'mark': {'rules': st}})['pace_low']
        want(where(st, PACE_RULE) == group and bool(low) == (group == 'not_met'), 'single mode, pace %s of build %s: %s' % (pace, md5, st))
    want(where(run(pace=None), PACE_RULE) == 'not_judged', 'an unmeasured pace is not said')
    n = good['notes']
    for notes, rid, group in ((n + '- Attribute squares: kept: the shared cell block at 0x9000', 'items-no-attr-squares', 'not_met'),
                              (n + '- Figure colours: game: its record byte IX+9 changes', 'sprite-colours-fixed', 'not_judged'),
                              (n + '- Figure colours: game: the boss: its record byte IX+9 changes', 'sprite-colours-fixed', 'met'),
                              (n.replace('one fixed colour per figure type, set in COLOURS', 'the ink of the cell under its middle, per frame'),
                               'sprite-colours-fixed', 'not_met'),
                              (n.replace('- Player colour: dark white\n', ''), 'sprite-colours-fixed', 'met'),
                              (n + '- See-through: yes: ORed over the scenery, no mask', 'sprites-solid-depth', 'not_met'),
                              (n.replace('outline: shape', 'outline: none'), 'outline-1px-4way', 'na'),
                              (n.replace('outline: shape', 'outline: none'), 'outline-default-on', 'not_met'),
                              (n.replace('effect: yes', 'effect: no'), 'taste-calls-as-options', 'na'),
                              (n.replace('effect: yes', 'effect: unsure'), 'taste-calls-as-options', 'not_judged')):
        want(where(run(notes), rid) == group, '%s is %s, not %s' % (rid, where(run(notes), rid), group))
    for t, group in ((n, 'met'), (n.replace('- Look: 2026-12-22, pass: fine by me\n', ''), 'not_judged'), (n.replace('- Look: 2026-12-22', '- Look: 2026-12-21'), 'not_judged'),
                     (n.replace('- Look: 2026-12-22, pass: fine', '- Look: agent-judged 2026-12-22, fine'), 'not_judged'), (n.replace('pass: fine by me', 'fail: wrong colour on him'), 'not_met'),
                     (n.replace('pass: fine by me', 'fine by me'), 'not_judged'),        # no verdict, on the rule's first day too
                     (n.replace('colour: dark white', 'colour: none: the view is from the cockpit'), 'na')):
        want(where(run(t), 'player-colour') == group, 'player-colour is %s, not %s' % (where(run(t), 'player-colour'), group))
    want('not confirmed as the player' in run(n.replace('- Look: 2026-12-22, pass: fine by me\n', ''))['not_judged']['player-colour'], 'the look\'s own words are lost')
    typed = n + '- Figure colours: by type: the guards in green, the thief in cyan, one shape'
    want(where(run(typed), 'sprite-colours-fixed') == 'met' and where(run(typed, not_judged={'f': 'no log'}), 'sprite-colours-fixed') == 'not_judged',
         'colours by type are one fixed colour per figure: item f judges them')
    g = copy.deepcopy(good)
    g['toggles'], g['names'] = set(), {'RECOLOUR', 'recolour'}
    st = judge_rules(g, 'm', '2026-12-22')
    want(set(st['not_met']) == {'paint-required', 'outline-default-on', 'taste-calls-as-options'}, 'options and paint names missing: %s' % st)
    st = run('\n'.join('- Default %d: not covered: the view is lines, no figures' % i for i in (1, 3, 5)))
    want(st['ids'] == [PACE_RULE, 'paint-required'] and len(st['na']) == len(ids) - 2, 'a route with no sprites: %s' % st)
    want(where(run(not_judged={'h': 'the figure is still on the ULA'}), 'figure-holes-see-through') == 'not_judged'
         and where(run(lines=['LOOK CHECKLIST: a pass; h not judged']), 'figure-holes-see-through') == 'not_judged',
         'an item the look could not judge is stamped met')
    # item c holds two rules: an outline fault fails the outline rule only, a hole the solid rule only; no sprite, both
    both = ('outline-1px-4way', 'sprites-solid-depth')
    line, hole = ('frame 9: 8 outline pixel(s) a second pixel out from the figure (an outline is 1 pixel) (first at (7, 83); owner, 2026-12-22)',
                  'frame 9: 6 see-through pixels inside a figure\'s mask where the original draws its figure (first at (7, 83)): sprites are solid')
    lost, holes = 'the outline of 2 of 5 figure(s), never read at any moment (first frame 9)', 'holes in 1 figure(s) the original never shows'
    for c, open_, d, groups in (([line], {}, [], ('not_met', 'met')), ([hole], {}, [], ('met', 'not_met')),
                                (['the sprite build showed no sprite at any moment'], {}, [], ('not_met', 'not_met')),
                                ([], {'c': lost}, [], ('not_judged', 'met')), ([], {'c': holes}, [], ('met', 'not_judged')),
                                ([], {'c': lost + '; ' + holes}, [], ('not_judged', 'not_judged')),
                                ([line], {'c': holes}, [], ('not_met', 'not_judged')), ([hole], {'c': lost}, [], ('not_judged', 'not_met')),
                                ([], {'c': holes}, ['frame 9: 5 pixels in reversed order'], ('met', 'not_met'))):
        st = run(items=dict(good['look']['items'], c=c, d=d), unsure=open_, not_judged={} if c else open_)
        want(tuple(where(st, r) for r in both) == groups, 'item c %s, open %s, d %s: %s, not %s' % (c, open_, d, [where(st, r) for r in both], groups))
    for f in (dict(good, look=None), dict(good, look=dict(good['look'], md5='other'))):
        st = judge_rules(f, 'm', '2026-12-22')
        want(PACE_RULE in st['not_judged'] and 'sprites-solid-depth' in st['not_judged'], 'no look, or a look at another build: %s' % st)
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        for d in ('look', 'out', 'nexclash'):
            os.makedirs(os.path.join(t, d))
        with open(os.path.join(t, 'look', 'bulk_look.json'), 'w') as fh:
            json.dump(good['look'], fh)
        noon = datetime.datetime(2026, 12, 22, 12).timestamp()                       # the look's day is its file time: the day judged here
        os.utime(os.path.join(t, 'look', 'bulk_look.json'), (noon, noon))
        json.dump({'toggles': {k: {} for k in good['toggles']}}, open(os.path.join(t, 'out', 'g_outputs.json'), 'w'))
        open(os.path.join(t, 'nexclash', 'g.py'), 'w').write(
            'from .scenerypaint import ula_map as scenery_map\nRECOLOUR = COLOURS = {}\ndef recolour(n, c): pass\ndef colour_identity(p): pass\n')
        f = b2_facts(t, good['notes'], {'pace_fix': {'builds': ['x', 'y']}}, t, 'g')
        want(judge_rules(f, 'm', '2026-12-22')['ids'] == ids and f['pace_builds'] == 2, 'the facts of a run folder: %s' % judge_rules(f, 'm', '2026-12-22'))
        rec = {'name': 'g', 'doc': 'g.md', 'engine': 'g', 'outputs': {'sprites': {'md5': 'm'}}, 'mark': {}}
        os.makedirs(os.path.join(t, 'games'))
        open(os.path.join(t, 'games', 'g.md'), 'w').write(good['notes'])
        want(stamp(rec, None, '2026-12-22', None, t, False, t)['mark']['rules']['ids'] == ids, 'stamp --run')
        f = b2_facts(os.path.join(t, 'none'), '', None, t, 'none')
        want(not judge_rules(f, 'm', '2026-12-22')['ids'], 'an empty run folder shows a rule met')
    st = judge_rules(good, 'm', '2026-12-22', [{'id': 'new-one', 'date': '2026-12-22', 'text': 't'}])
    want(st['ids'] == [] and 'new-one' in st['not_judged'], 'a rule no check reports is stamped met')
    return bad


def rules_selfcheck():
    """Rule flags on synthetic records and a synthetic register: stamp, rules behind, board results tied to the MD5."""
    import tempfile
    bad = []
    def want(ok, what):
        if not ok:
            bad.append('rules: ' + what)
    reg = [{'id': 'r-old', 'date': '2026-12-01', 'text': 'o', 'shown_by': 'look b'},
           {'id': 'r-mid', 'date': '2026-12-10', 'text': 'm', 'shown_by': 'look e'}]
    newer = reg + [{'id': 'r-new', 'date': '2026-12-22', 'text': 'n', 'shown_by': 'look b'}]
    shown = lambda c: {'look': {'md5': c * 32, 'items': {'b': [], 'e': []}, 'pace': 1.0}, 'notes': ''}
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
        f = flags(load('g', t), reg)
        want(f['stamped'] and f['behind'] == f['not_judged'] == ['r-old', 'r-mid'] and 'RULES not judged: r-old' in line
             and 'r-old (not judged)' in flag_line('g', f, 2), 'a B2 pass with no measurements stamps nothing met: %s' % line)
        line = stage_passed(t, 'g', 'B2', '2026-12-10', reg, shown('a'))
        r = load('g', t)
        want(r['mark']['rules'] == {'ids': ['r-old', 'r-mid'], 'build': 'a' * 32, 'date': '2026-12-10', 'pace': 1.0, 'look_open': {},
                                       'b2': '2026-12-10'} and 'RULES: 2 shown met' in line, 'B2 stamps the rules in force the run showed: %s' % r['mark'].get('rules'))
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
        stage_passed(t, 'g', 'B2', '2026-12-22', newer, shown('b'))
        r = load('g', t)
        f = flags(r, newer)
        want(f['behind'] == [] and f['hw'] == 'NEEDS BOARD TEST', 'a B2 restamp of the new build; the board test is still owed: %s' % f)
        r = board(r, 'KS3', 'fail', '2026-12-23', note='colours wrong', root=t)
        want(flags(r, newer)['hw'] == 'BOARD FAIL' and level(r) == 'bronze', 'a board fail on the current build: %s' % flags(r, newer))
        want(cmd_flags(argparse.Namespace(games=[], behind=False, rule='r-none', board=False, limit=None, json=False),
                       [r], newer, out=lambda *_: None) == 2, 'flags --rule with an unknown id refused')
        for ids in (['r-old', 'r-typo'], ['x'], None):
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

def speed_selfcheck():
    """Made-up records: the seed is bound to the stamped build, the list runs slowest first, the label and STATUS follow the present
    build, a B2 run's pace becomes the tag and does not displace a longer measurement, nothing fails a slow game."""
    import copy
    import tempfile
    import types
    bad = []

    def want(ok, what):
        if not ok:
            bad.append('speed: ' + what)
    A, B = 'a' * 32, 'b' * 32

    def rec(name, pace=None, built=A, **k):
        r = {'name': name, 'doc': name + '.md', 'outputs': {'sprites': {'file': 'g.nex', 'md5': A}}, 'mark': {'mark': 'beta', 'version': '1.0'}}
        if pace is not None:
            r['mark']['rules'] = {'ids': [], 'build': built, 'date': '2026-12-22', 'pace': pace}
        return dict(r, **k)
    slow, full, other, none = rec('slow', 0.9333), rec('full', 1.0), rec('other', 0.9, built=B), rec('none')
    want([seed_speed(r) for r in (slow, full, other, none)] == [True, True, False, False] and not seed_speed(slow), 'the seed took a stamp of another build')
    lines = []
    ask = types.SimpleNamespace(games=[], all=True, reason=None, seed=False)
    want(cmd_speed(ask, [full, none, other, rec('mid', 0.97), slow], lines.append) == 0, 'a slow game failed the list')
    mid = rec('mid', 0.97)
    seed_speed(mid)
    lines = []
    cmd_speed(ask, [full, none, other, mid, slow], lines.append)
    want([x.split()[0] for x in lines] == ['slow', 'mid', 'full', 'none', 'other', 'speed:'] and 'below 0.96: first to be made faster' in lines[0]
         and 'runs at 0.97 of the original\'s speed' in lines[1] and lines[-1].endswith('2 below the original, 1 at full speed, 2 not measured'), 'the list: %s' % lines)
    pr = lambda *lab: [{'number': 1, 'headRefName': 'add-slow', 'labels': [{'name': x} for x in ('mark: beta',) + lab]}]
    rebuilt = dict(copy.deepcopy(slow), outputs={'sprites': {'file': 'g.nex', 'md5': B}})
    want([label_plan([r], p)[0] for r, p in ((slow, pr()), (slow, pr(speedtag.LABEL)), (rebuilt, pr(speedtag.LABEL)))] == [
        [(1, 'slow', 'mark: beta', [], True)], [], [(1, 'slow', 'mark: beta', [speedtag.LABEL], False)]], 'the PR label')
    from nexclash import records
    full_ = lambda r: dict(r, game='G', engine='g', status={}, rebuild={}, inputs={'snapshot': {'md5': 's'}, 'recordings': []})
    shown_ = lambda r: (records.view_status([full_(r)]).split('\n')[3].split(' | ')[2], records.view_verified([full_(r)])['snapshots']['s']['speed'])
    want(shown_(slow) == ('runs at 0.9333 of the original\'s speed', {'text': 'runs at 0.9333 of the original\'s speed', 'pace': 0.9333, 'date': '2026-12-22'})
         and shown_(rebuilt) == (speedtag.NONE, {'text': speedtag.NONE}), 'as shown: %s %s' % (shown_(slow), shown_(rebuilt)))
    from nexclash import userflow
    said = [userflow.speed_line({'speed': speedtag.view(r)}) for r in (slow, full, rebuilt)] + [userflow.speed_line({})]
    want(said == ['Speed: runs at 0.9333 of the original\'s speed.', 'Speed: full speed.'] + ['Speed not measured.'] * 2, 'after patch: %s' % said)
    run = lambda p, md5=A: {'look': {'md5': md5, 'pace': p, 'pace_source': 'emulator'}}
    r = rec('run')
    speed_of_run(r, run(0.97, B), A, '2026-12-24')
    want('speed' not in r, 'a B2 pace of another build became the tag')
    speed_of_run(r, run(0.97), A, '2026-12-24')
    speed_of_run(r, run(0.98), A, '2026-12-25')
    want(speedtag.of(r)['pace'] == 0.98 and speedtag.of(r)['how'] == STAGE_HOW + ' (emulator)', 'the pace of a B2 run: %s' % r.get('speed'))
    speedtag.put(r, 0.95, 'emulator, start + speed test', '2026-12-25')
    speed_of_run(r, run(1.0), A, '2026-12-26')
    want(speedtag.of(r)['pace'] == 0.95, 'a B2 pace displaced the longer measurement')
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(os.path.join(t, 'docs', 'records'))
        raw = ('{\r\n "name": "slow",\r\n "x": "\\u00e9",\r\n "mark": %s\r\n}\r\n' % json.dumps(slow['mark'])).encode()
        open(rec_path('slow', t), 'wb').write(raw)
        for pace in (0.95, 0.96):                        # written, then written over: the other bytes stay
            r = load('slow', t)
            r.pop('speed', None)
            m = r.pop('mark')
            r.update(speed={'pace': pace}, mark=m)
            save(r, t)
            got = open(rec_path('slow', t), 'rb').read()
            want(got.startswith(raw[:raw.index(b' "mark"')]) and got.count(b'"speed"') == 1 and got.count(b'"mark"') == raw.count(b'"mark"')
                 and load('slow', t)['speed'] == {'pace': pace}, 'the record\'s other bytes changed: %r' % got[:120])
    return bad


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
    p.add_argument('mark', choices=MARKS[1:])
    for k in ('who', 'date', 'machine', 'reach', 'note', 'reason', 'version', 'build'):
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
    p.add_argument('--alpha', action='store_true')
    p.add_argument('--pr', type=int)
    p.add_argument('--apply', action='store_true')
    p.add_argument('--repo', default='bleughb/nexclash')
    p = sub.add_parser('labels')
    p.add_argument('--apply', action='store_true')
    p.add_argument('--create', action='store_true', help='create the labels first where missing')
    p.add_argument('--repo', default='bleughb/nexclash')
    sub.add_parser('rules')
    p = sub.add_parser('stamp')
    p.add_argument('game')
    p.add_argument('--rules', help='comma-separated ids of the rules the build was shown to meet')
    p.add_argument('--run', help='the folder of the B2 run of this build: stamp what it showed')
    p.add_argument('--date')
    p = sub.add_parser('board')
    p.add_argument('game')
    p.add_argument('--board', required=True, help='the machine, e.g. KS3')
    p.add_argument('--result', required=True, choices=RESULTS)
    p.add_argument('--date')
    p.add_argument('--who', default='owner')
    p.add_argument('--build', help='the tested .nex MD5 (default: the current default build)')
    p.add_argument('--output', help='the tested output of the current build, e.g. enhanced')
    p.add_argument('--note')
    p = sub.add_parser('speed')
    p.add_argument('games', nargs='*')
    p.add_argument('--all', action='store_true', help='also the games at full speed and those not measured')
    p.add_argument('--reason', help='why this one game is slower (hook cost, the original\'s own waits, ...)')
    p.add_argument('--seed', action='store_true', help='tag records without a figure from their B2 stamp')
    p = sub.add_parser('flags')
    p.add_argument('games', nargs='*')
    p.add_argument('--behind', action='store_true', help='only games with rules behind')
    p.add_argument('--rule', help='only games behind on this rule id')
    p.add_argument('--slow', action='store_true', help='only builds stamped below the pace minimum')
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
                if m == alpha.MARK and not any(level(r) == m for r in recs):
                    continue
                print('%-7s %d' % (m or 'none', sum(1 for r in recs if level(r) == m)))
            print('board fail (whatever the mark): %d' % sum(1 for r in recs if board_say(r, 'fail')))
        else:
            for r in recs:
                print('%-45s %s' % (r['name'], cell(r)))
        bad = [b for r in recs for b in problems(r) + speedtag.problems(r)]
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
            if a.write and (a.force or not cur or cur.get('by') == 'derive') and not alpha.shown(r):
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
    if a.cmd == 'speed':
        return cmd_speed(a)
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
                print('  board %(result)s %(board)s %(date)s on build ' % b + str(b['build'])[:12] + ' ' + b.get('output', ''))
            print('  ' + flag_line('flags', flags(r), len(register())))
            return 0
        if a.cmd == 'version':                      # a repair without its reason is not finished (the CI asks the same of the record)
            sys.path.insert(0, ROOT)
            from nexclash import findings
            why = findings.version_problem(a.game, a.version) or findings.saves_problem(r)
            if why:
                print('version: refused: ' + why)
                return 1
        try:
            r = (stamp(r, a.rules.split(',') if a.rules else None, a.date, run=a.run) if a.cmd == 'stamp' else
                 board(r, a.board, a.result, a.date, a.who, a.build, a.note, output=a.output) if a.cmd == 'board' else
                 set_mark(r, a.mark, a) if a.cmd == 'set' else
                 demote(r, a.reason, a.proof, a.version, a.date) if a.cmd == 'demote' else
                 add_version(r, a.version, a.build, a.note))
        except ValueError as e:
            print('%s: refused: %s' % (a.cmd, e))
            return 1
        print('%s: %s; then python -m nexclash.records views' % (a.game, cell(r)))
        if a.cmd == 'stamp' and a.run and not r['mark']['rules'].get('b2'):
            print('  no proof of a B2 pass, so `release` will not take it: %s' % run_passed_b2(a.run, build_of(r.get('outputs')))[1])
        if a.cmd == 'board':
            print(board_note(r))                # the source files too, where they are not the build's or not on record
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
