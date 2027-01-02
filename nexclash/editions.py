"""Editions: another dump of a converted game, built with that game's engine (docs/EDITIONS.md). Development only.

An edition is its own record (docs/records/<name>.json, field `edition` = the PRIMARY record's name): its own snapshot,
recordings, outputs, build and verification. It is built by the primary's engine; nothing is merged, and the engine and
the primary's record are not touched. The record copies what makes the build the primary's (engine, modules, data, pin,
rebuild args); problems() fails when a copy drifts, or a repair of
the engine reached the primary alone (behind()). Without a verify recipe an edition is built, NOT verified, and its
status says so.

    python -m nexclash.records attach PRIMARY SNAPSHOT [--name NAME] [--label TEXT] [--work DIR]
                                      [--rzx FILE ... --played-by human|machine|unconfirmed [--machine-tool TEXT]]
creates the record from SNAPSHOT, builds it exactly as `selftest.py` rebuilds a record (primary's rebuild args, the
engine's own build checks and boot), fills the inputs and the outputs' MD5s and saves the record (nothing is saved when
the build fails). It stamps nothing: put SNAPSHOT at the record's path in the reference folder, then
`python selftest.py --game NAME --stamp` and `python -m nexclash.records views`. A recording needs its own
`--played-by`; a machine-made one needs `--machine-tool` and stays labelled machine-played (records.grade) - never a
human playthrough. The verify recipe is the primary's with the recordings replaced; it is replayed by
`selftest.py --game NAME --verify --stamp`.
How a snapshot reaches the primary's engine when its detector misses it: nexclash/footprint.py (engines.find).
"""
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile

from . import records as R

SAME = ('engine', 'modules', 'data', 'shared_data', 'pin', 'checks', 'rom_paths_known')   # copied from the primary, kept equal
BEHIND = 'docs/audit_open.json editions_behind'
NAME_RE = re.compile(r'^[a-z][a-z0-9_]*$')


# ------------------------------------------------------------------------------------ problems
def dump_problems(recs, rows):
    """The dumps not supported (docs/unsupported_dumps.json): of a game there is, none that a record builds, none twice, a message a .nxc can hold
    (64 printable characters), and a reason with a hint for the next attempt. -> [message]"""
    names, built, bad, seen = {r['name'] for r in recs}, {r.get('inputs', {}).get('snapshot', {}).get('md5'): r['name'] for r in recs}, [], set()
    for x in rows:
        n = x.get('name')
        if x.get('of') not in names:
            bad.append('not supported dump %s: of %r, which names no record' % (n, x.get('of')))
        if x.get('md5') in built:
            bad.append('not supported dump %s: record %s builds it' % (n, built[x['md5']]))
        if not isinstance(x.get('md5'), str) or len(x['md5']) != 32 or x['md5'] in seen:
            bad.append('not supported dump %s: no MD5, or one named twice' % n)
        seen.add(x.get('md5'))
        m = x.get('message') or ''
        if not 1 <= len(m) <= 64 or not (m.isascii() and m.isprintable()) or not all(x.get(k) for k in ('dump', 'why', 'hint', 'date')):
            bad.append('not supported dump %s: a message of 1 to 64 printable characters, dump, why, hint and date' % n)
    return bad


def version(rec):
    """The newest version in a record's history as numbers, [] for none"""
    rows = (rec.get('mark') or {}).get('history') or ()
    return max(([int(p) if p.isdigit() else -1 for p in str(h.get('version')).split('.')] for h in rows), default=[])


def unlisted(rec):
    """Is the record's main build in no row of its own history (a new build that got no version of its own)?"""
    rows = [h['build'] for h in (rec.get('mark') or {}).get('history') or () if h.get('build')]
    out = {k: v for k, v in (rec.get('outputs') or {}).items() if isinstance(v, dict) and v.get('md5')}
    now = out.get('sprites') or out.get('enhanced') or next(iter(out.values()), None)
    return bool(rows and now) and now['md5'] not in rows


def behind(rec, primary):
    """The engine files (the primary's asm, profiles and modules) that an edition was last built with in another form than its primary, by the two
    records' own stamps, when the primary has a newer version, or a newer build its history does not name (Bomb Jack 1.7, 2026-12-31: nine
    editions left with the older engine): a repair of the engine that never reached the edition. No build is made. The version alone says
    nothing (each record counts its own), nor do other files of the toolkit. -> [path]"""
    if version(primary) <= version(rec) and not unlisted(primary):
        return []
    mine, its = ((r.get('checked') or {}).get('deps') or {} for r in (rec, primary))
    files = {*primary.get('data', ()), *('nexclash/%s.py' % m for m in {*primary.get('modules', ()), *primary.get('own_modules', ())})}
    return sorted(f for f in files if f in its and its[f] != mine.get(f))


def behind_problems(recs, known, base=None):
    """behind() over all records. known: docs/audit_open.json "editions_behind" {edition: why it waits}, shrink-only against `base`, the merge
    base's list (None: not compared). -> [message]"""
    by, bad, late = {r['name']: r for r in recs}, [], set()
    for r in recs:
        files = behind(r, by[r['edition']]) if r.get('edition') in by else []
        if files:
            late.add(r['name'])
            if r['name'] not in known:
                its, own = ('.'.join(map(str, version(x))) or 'none' for x in (by[r['edition']], r))
                bad.append('%s: %s has version %s or a newer build, and this edition (%s) was last built with an older %s: a repair of the engine may not have '
                           'reached it. Build it again, look at it, new version, `selftest.py --game %s --stamp`' % (
                               r['name'], r['edition'], its, own, ', '.join(files), r['name']))
    bad += ['%s: %s needs its place no more: take it out!' % (BEHIND, n) for n in known if n not in late]
    return bad + ['%s: %s was added since the merge base (shrink-only)!' % (BEHIND, n) for n in known if base is not None and n not in base]


def problems(recs=None):
    """The rules of an edition record (selftest --rules). -> [message]"""
    bad = []
    if recs is None:
        recs = R.all_records()
        with open(os.path.join(R.ROOT, 'docs', 'audit_open.json'), encoding='utf-8') as f:
            known = json.load(f).get('editions_behind', {})
        from .sites import base_file
        got, was = base_file(R.ROOT, 'docs/audit_open.json')
        bad += behind_problems(recs, known, json.loads(was).get('editions_behind') if got == 'ok' else None)
        with open(os.path.join(R.ROOT, 'docs', 'unsupported_dumps.json'), encoding='utf-8') as f:
            bad += dump_problems(recs, json.load(f))
    by = {r['name']: r for r in recs}
    for r in recs:
        p = r.get('edition')
        if p is None:
            continue
        n = r['name']
        if not isinstance(p, str) or p not in by:
            bad.append('%s: edition %r names no record' % (n, p))
            continue
        q = by[p]
        if q.get('edition'):
            bad.append('%s: edition of %s, which is itself an edition (name the primary)' % (n, p))
        for k in SAME:
            if (r.get(k) or None) != (q.get(k) or None):
                bad.append('%s: %s differs from its primary %s (an edition is built by the primary\'s engine: copy it)' % (n, k, p))
        if (r.get('rebuild') or {}).get('args') != (q.get('rebuild') or {}).get('args') or not r.get('rebuild'):
            bad.append('%s: rebuild args differ from its primary %s' % (n, p))
        for k in ('rzx', 'decisions'):
            if (r.get('rebuild') or {}).get(k):
                bad.append('%s: rebuild %s (the primary\'s analysis is not this dump\'s: an edition rebuilds from the snapshot alone)' % (n, k))
        if r.get('own_modules'):
            bad.append('%s: own_modules (an edition has no engine of its own)' % n)
        for k in ('rework', 'repro', 'canary'):
            if r.get(k):
                bad.append('%s: %s (not for an edition)' % (n, k))
        if r.get('inputs', {}).get('tapes') or r.get('inputs', {}).get('assets'):
            bad.append('%s: tape sets / assets (not supported for an edition yet)' % n)
        md5 = r['inputs']['snapshot'].get('md5')
        if not md5 or md5 == q['inputs']['snapshot'].get('md5') or any(
                o['name'] != n and o['inputs']['snapshot'].get('md5') == md5 for o in recs):
            bad.append('%s: snapshot md5 %s is missing or is another record\'s (an edition is a different dump)' % (n, md5))
        if not r.get('outputs') or any(len(str(o.get('md5', ''))) != 32 for o in r['outputs'].values()):
            bad.append('%s: outputs missing or without MD5s' % n)
        for i in r['inputs'].get('recordings', []):
            if i['name'].lower().endswith('.rzx') and i.get('played_by') not in R.PLAYED_BY:
                bad.append('%s: recording %s needs played_by (%s): an edition never defaults to a human playthrough' % (
                    n, i.get('name'), ' / '.join(R.PLAYED_BY)))
        if not r.get('verify') and 'not verified' not in str((r.get('status') or {}).get('software', '')).lower():
            bad.append('%s: no verify recipe, so status.software must say plainly "NOT verified"' % n)
    return bad


# ------------------------------------------------------------------------------------ the record
def new_record(primary, path, name=None, label=None, recordings=None, order=None, md5=None):
    """The edition record for the snapshot file `path` (not saved, not built: outputs {}). `recordings`: [{name, md5,
    played_by, machine_run?}] -> a verify recipe (the primary's, with these recordings). Raises ValueError when the
    primary cannot take an edition."""
    why = unsupported(primary)
    if why:
        raise ValueError('%s: %s' % (primary['name'], why))
    md5 = md5 or hashlib.md5(open(path, 'rb').read()).hexdigest()
    base, ext = os.path.splitext(os.path.basename(path))
    name = name or '%s_ed%s' % (primary['name'], md5[:6])
    if not NAME_RE.match(name):
        raise ValueError('name %r: lower-case letters, digits and _, starting with a letter' % name)
    label = label or base
    rec = {'name': name, 'order': order or 0, 'game': primary['game'], 'doc': primary['doc'], 'engine': primary['engine'],
           'edition': primary['name'], 'reference': primary['reference'],
           'inputs': {'snapshot': {'name': name + ext.lower(), 'md5': md5,
                                   'path': '%s/%s' % (primary['reference'], os.path.basename(path)),
                                   'note': 'another dump of %s: %s' % (primary['game'], base)},
                      'recordings': companions(primary) + [dict(i) for i in recordings or []]},
           'modules': list(primary['modules']), 'own_modules': [], 'data': list(primary.get('data', [])),
           'shared_data': list(primary.get('shared_data', [])),
           'rebuild': {'args': list(primary['rebuild'].get('args', [])), 'rzx': []}, 'outputs': {}, 'repro': []}
    for k in ('pin', 'checks', 'rom_paths_known'):
        if primary.get(k) is not None:
            rec[k] = json.loads(json.dumps(primary[k]))
    pst = (primary.get('status') or {}).get('title', primary['game'])
    rec['status'] = {'title': '%s - %s (edition)' % (pst, label),
                     'engine_col': 'built with the engine of %s (%s)' % (pst, primary['doc']),
                     'build': 'Built with the engine of %s from another dump (%s), built the same way.' % (pst, label),
                     'software': 'Built, NOT verified: no recording of this dump yet.',
                     'hardware': 'Not tested.',
                     'next': 'Record a play of this dump (a machine recording is allowed for a first round) and add it to the verify recipe.'}
    if recordings:
        v = json.loads(json.dumps(primary.get('verify') or {}))
        v.update(rzx=[i['name'] for i in recordings])
        v.pop('superseded', None)
        v.pop('human_rzx', None)
        rec['verify'] = v
        rec['status']['software'] = 'Built, NOT verified: the recordings are listed, the replay has not passed yet.'
    return rec


def companions(primary):
    """The primary's staged-beside-the-snapshot files that are not recordings (loading screen, colour set: fixed names the
    engine reads from the input folder; game data, in the reference folder): an edition's build needs the same ones."""
    return [{k: v for k, v in i.items() if k not in ('played_by', 'machine_run')}
            for i in primary['inputs'].get('recordings', []) if not i['name'].lower().endswith('.rzx')]


def unsupported(primary):
    """Why a record cannot take an edition yet, or ''."""
    rb = primary.get('rebuild') or {}
    if primary.get('edition'):
        return 'is itself an edition: attach to its primary %s' % primary['edition']
    if not rb or rb.get('cmd'):
        return 'has no `auto` rebuild recipe'
    if rb.get('rzx') or rb.get('decisions'):
        return 'its rebuild uses recordings / stored decisions of the primary dump: not this dump\'s (not supported yet)'
    if primary.get('inputs', {}).get('tapes') or primary.get('inputs', {}).get('assets'):
        return 'builds from tape sets / assets (not supported yet)'
    return ''


# ------------------------------------------------------------------------------------ the build
def attach(primary_name, path, name=None, label=None, rzx=None, played_by=None, machine_tool=None, work=None, save=True):
    """Create, build and (when it built) save the edition record. -> (record, lines, failures)"""
    sys.path.insert(0, R.ROOT)
    import selftest as S
    primary = R.load(primary_name)
    recordings = []
    if rzx:
        if played_by not in R.PLAYED_BY:
            raise ValueError('--rzx needs --played-by %s' % ' | '.join(R.PLAYED_BY))
        if played_by == 'machine' and not machine_tool:
            raise ValueError('a machine-made recording needs --machine-tool (the script that played it)')
        for f in rzx:
            e = {'name': os.path.basename(f), 'md5': hashlib.md5(open(f, 'rb').read()).hexdigest(),
                 'path': '%s/%s' % (primary['reference'], os.path.basename(f)), 'played_by': played_by}
            if played_by == 'machine':
                e['machine_run'] = {'tool': machine_tool}
            recordings.append(e)
    recs = R.all_records()
    rec = new_record(primary, path, name, label, recordings, order=max(r.get('order') or 0 for r in recs) + 1)
    if os.path.exists(os.path.join(R.RECORDS, rec['name'] + '.json')):
        raise ValueError('record %s exists' % rec['name'])
    if any(r['inputs']['snapshot'].get('md5') == rec['inputs']['snapshot']['md5'] for r in recs):
        raise ValueError('a record already builds this snapshot (md5 %s)' % rec['inputs']['snapshot']['md5'])
    pst = os.path.splitext(primary['inputs']['snapshot']['name'])[0]
    work = tempfile.mkdtemp(prefix='nexclash_attach_', dir=work)
    src = os.path.join(work, 'reference')                       # a reference folder of one file: stage() reads it
    os.makedirs(os.path.join(src, primary['reference']))
    shutil.copy(path, os.path.join(src, rec['inputs']['snapshot']['path']))
    for i in recordings:
        shutil.copy(next(f for f in rzx if os.path.basename(f) == i['name']), os.path.join(src, i['path']))
    from . import common
    for i in companions(primary):                               # game data of the primary, from the real reference folder
        have = os.path.join(common.reference_dir(), i['path'])
        if not os.path.isfile(have):
            raise ValueError('%s is not in the reference folder (%s): the build reads it beside the snapshot' % (i['path'], have))
        os.makedirs(os.path.dirname(os.path.join(src, i['path'])), exist_ok=True)
        shutil.copy(have, os.path.join(src, i['path']))
    d, why = S.stage(rec, src, work)
    if d is None:
        raise ValueError(why)
    lines = []
    bad = S.rebuild(rec, d, lines)
    out = os.path.join(d, 'rebuild')
    est = os.path.splitext(rec['inputs']['snapshot']['name'])[0]
    for k, o in primary['outputs'].items():
        mine = (est + o['file'][len(pst):]) if o['file'].startswith(pst) else None
        f = next((x for x in (mine, o['file']) if x and os.path.exists(os.path.join(out, x))), None)
        if f is None:
            lines.append('FAIL %s: the build made no %s output (looked for %s)' % (rec['name'], k, ' / '.join(
                x for x in (mine, o['file']) if x)))
            bad += 1
            continue
        rec['outputs'][k] = {'file': f, 'md5': hashlib.md5(open(os.path.join(out, f), 'rb').read()).hexdigest()}
    if not bad and save:
        R.save(rec)
    return rec, lines, bad


def main(argv):
    a = list(argv)

    def opt(flag, many=False):
        vals = []
        while flag in a:
            i = a.index(flag)
            if i + 1 >= len(a):
                raise ValueError('%s needs a value' % flag)
            vals.append(a[i + 1])
            del a[i:i + 2]
        return vals if many else (vals[-1] if vals else None)
    try:
        name, label, work, tool, played = opt('--name'), opt('--label'), opt('--work'), opt('--machine-tool'), opt('--played-by')
        rzx = opt('--rzx', many=True)
        if len(a) != 2:
            print(__doc__)
            return 2
        rec, lines, bad = attach(a[0], a[1], name, label, rzx, played, tool, work)
    except (ValueError, KeyError, OSError) as e:
        print('attach: %s' % e)
        return 1
    print('\n'.join(lines))
    if bad:
        print('attach FAILED (%d problem(s)): %s not saved' % (bad, rec['name']))
        return 1
    print('attached %s (edition of %s; outputs %s)\nnext: put %s at %s in the reference folder, then\n'
          '  python selftest.py --game %s --stamp\n  python -m nexclash.records views' % (
              rec['name'], rec['edition'], ', '.join('%s %s' % (v['file'], v['md5'][:8]) for v in rec['outputs'].values()),
              os.path.basename(a[1]), rec['inputs']['snapshot']['path'], rec['name']))
    return 0


# ------------------------------------------------------------------------------------ planted self-checks
def _syn_record(name, order, **kw):
    r = {'name': name, 'order': order, 'game': 'Game ' + name, 'doc': name + '.md', 'engine': 'eng_' + name[0],
         'reference': name, 'inputs': {'snapshot': {'name': name + '.z80', 'md5': (name[0] * 32)[:32]}, 'recordings': []},
         'modules': ['eng_' + name[0]], 'own_modules': ['eng_' + name[0]], 'data': ['docs/profiles/x.json'],
         'rebuild': {'args': ['--no-record'], 'rzx': []}, 'outputs': {'plain': {'file': name + '.nex', 'md5': name[0] * 32}},
         'status': {'title': 'Game ' + name, 'engine_col': 'e', 'build': 'b', 'software': 'sw', 'hardware': 'hw', 'next': 'n'},
         'verify': {'rzx': [], 'auto_record': False}}
    r.update(kw)
    return r


def _syn_edition(primary, name, order, md5, **kw):
    e = new_record(primary, '/x/Some Dump (1985)[a].z80', name, None, None, order, md5)
    e['outputs'] = {'plain': {'file': name + '.nex', 'md5': md5}}
    e.update(kw)
    return e


def selfcheck():
    """Editions on made-up records and snapshots (no game data): the views, the rules, the record `attach` builds, and
    footprint acceptance through engines.find. -> failures"""
    import types
    from . import buildcore, engines, footprint, gate, recstore, sitetable as ST
    bad = []
    # a dump not supported: the list's rules both ways; its file refused by the build and by the gate with nothing made, another file not
    row = dict(name='aa_x', of='aa', md5='0' * 32, dump='x.z80', message='Use another copy.', why='it hangs', hint='start later', date='2026-01-01')
    recs = [{'name': 'aa', 'inputs': {'snapshot': {'md5': '1' * 32}}}]
    for what, rows, want in (('a good row', [row], 0), ('another game', [dict(row, of='zz')], 1), ('a dump a record builds', [dict(row, md5='1' * 32)], 1), ('twice', [row, row], 1),
                             ('a long message', [dict(row, message='x' * 65)], 1), ('no reason', [dict(row, why='')], 1), ('no MD5', [dict(row, md5='')], 1)):
        got = dump_problems(recs, rows)
        if len(got) != want:
            bad.append('dumps not supported, %s: %s' % (what, got))
    with tempfile.TemporaryDirectory() as d:
        z, out, kept = os.path.join(d, 'x.z80'), os.path.join(d, 'out'), recstore.not_supported
        with open(z, 'wb') as f:
            f.write(b'a dump')
        rows = [dict(row, md5=hashlib.md5(b'a dump').hexdigest())]
        if 'it hangs' not in str(kept(z, rows)) or kept(z, [row]) is not None:
            bad.append('dumps not supported: %r, %r' % (kept(z, rows), kept(z, [row])))
        recstore.not_supported = lambda path: kept(path, rows)
        try:
            try:
                buildcore._cmd_auto(types.SimpleNamespace(z80=z, out=out))
                bad.append('a dump not supported was built')
            except SystemExit as e:
                if 'not supported' not in str(e) or os.path.exists(out):
                    bad.append('a dump not supported: %s, folder made: %s' % (e, os.path.exists(out)))
            if (gate.refusal(z) or ('', ''))[1] != 'known-bad-dump':
                bad.append('the gate took a dump not supported: %s' % (gate.refusal(z),))
        finally:
            recstore.not_supported = kept
    a, b, c = _syn_record('aa', 1), _syn_record('bb', 2), _syn_record('cc', 3)
    e1 = _syn_edition(a, 'aa_ed1', 4, '1' * 32)
    e2 = _syn_edition(a, 'aa_ed2', 5, '2' * 32)
    plain = [a, b, c]
    if [r['name'] for r in R.grouped(plain)] != ['aa', 'bb', 'cc'] or R.view_status(plain).count('\n') != R.view_status(
            [r for r in plain]).count('\n'):
        bad.append('views: records without editions are not in plain order')
    got = [r['name'] for r in R.grouped([c, e2, b, e1, a])]
    if got != ['aa', 'aa_ed1', 'aa_ed2', 'bb', 'cc']:
        bad.append('views: editions not grouped under their primary: %s' % got)
    rows = R.view_status([c, e2, b, e1, a]).splitlines()
    if [r.split('|')[1].strip() for r in rows[3:7]] != ['Game aa', 'Game aa - Some Dump (1985)[a] (edition)',
                                                        'Game aa - Some Dump (1985)[a] (edition)', 'Game bb']:
        bad.append('views: STATUS rows %s' % [r.split('|')[1].strip() for r in rows[3:7]])
    if 'NOT verified' not in rows[4]:
        bad.append('views: an unverified edition row does not say so')
    if R.view_checksums(plain) != R.view_checksums([r for r in plain]) or '[edition of aa]' not in R.view_checksums([a, e1]):
        bad.append('views: VERIFICATION line of an edition')
    vv = R.view_verified([a, b, e1, e2])['snapshots']
    if vv['1' * 32].get('edition_of') != 'aa' or vv['a' * 32].get('editions') != ['aa_ed1', 'aa_ed2'] or 'editions' in vv['b' * 32] \
            or 'edition_of' in vv['b' * 32] or vv['1' * 32]['grade'] != 'none' or vv['1' * 32]['proof'] != 'rebuild only':
        bad.append('verified.json: edition entries %s' % {k: (v.get('edition_of'), v.get('editions')) for k, v in vv.items()})
    if R.view_verified(plain) != R.view_verified([a, b, c, ]) or any('edition' in str(v) for v in R.view_verified(plain)['snapshots'].values()):
        bad.append('verified.json: changed for games without editions')
    # the rules
    if problems([a, b, e1, e2]):
        bad.append('editions.problems reports a clean pair: %s' % problems([a, b, e1, e2]))
    for what, rs, want in (
            ('missing primary', [e1], 'names no record'),
            ('edition of an edition', [a, e1, dict(e2, edition='aa_ed1')], 'itself an edition'),
            ('another engine', [a, dict(e1, engine='eng_z')], 'engine differs'),
            ('another modules', [a, dict(e1, modules=['q'])], 'modules differs'),
            ('another pin', [a, dict(e1, pin={'altrom_fill': 'rom3'})], 'pin differs'),
            ('other rebuild args', [a, dict(e1, rebuild={'args': ['--x'], 'rzx': []})], 'rebuild args'),
            ('rebuild decisions', [a, dict(e1, rebuild={'args': ['--no-record'], 'rzx': [], 'decisions': {'x': 1}})], 'decisions'),
            ('own modules', [a, dict(e1, own_modules=['x'])], 'own_modules'),
            ('a rework', [a, dict(e1, rework=[{'name': 'r'}])], 'rework'),
            ('the primary\'s snapshot', [a, dict(e1, inputs={'snapshot': dict(a['inputs']['snapshot']), 'recordings': []})], 'different dump'),
            ('another record\'s snapshot', [a, b, dict(e1, inputs={'snapshot': dict(b['inputs']['snapshot']), 'recordings': []})], 'different dump'),
            ('no outputs', [a, dict(e1, outputs={})], 'outputs'),
            ('a recording that does not say who played it',
             [a, dict(e1, inputs={'snapshot': e1['inputs']['snapshot'], 'recordings': [{'name': 'x.rzx', 'md5': 'f' * 32}]})], 'never defaults'),
            ('unverified without saying so', [a, dict(e1, status=dict(e1['status'], software='fine'))], 'NOT verified')):
        got = problems(rs)
        if not any(want in g for g in got):
            bad.append('editions.problems did not report %s (%s): %s' % (what, want, got))
    # a repair of the engine that reached the main record alone, by versions and stamps
    def at(r, ver, **files):
        return dict(r, mark={'history': [{'version': v} for v in ver]},
                    checked={'deps': dict({'docs/profiles/x.json': 'p1', 'nexclash/eng_a.py': 'm1', 'nexclash/common.py': 'c1'}, **files)})
    asm = 'nexclash/eng_a.py'
    new = {asm: 'm2'}
    for what, main_, ed, known, base, want in (
            ('the planted fault: main 1.2, edition 1.1, another engine module', at(a, ('1.0', '1.2'), **new), at(e1, ('1.0', '1.1')), {}, None, asm),
            ('its profile alone', at(a, ('1.2',), **{'docs/profiles/x.json': 'p2'}), at(e1, ('1.1',)), {}, None, 'x.json'),
            ('1.10 is newer than 1.9', at(a, ('1.10',), **new), at(e1, ('1.9',)), {}, None, asm),
            ('an edition without a stamp', at(a, ('1.2',)), dict(e1, mark={'history': [{'version': '1.0'}]}), {}, None, asm),
            ('built again with the same files', at(a, ('1.2',), **new), at(e1, ('1.1',), **new), {}, None, None),
            ('a toolkit file of no engine', at(a, ('1.2',), **{'nexclash/common.py': 'c2'}), at(e1, ('1.1',)), {}, None, None),
            ('no newer version', at(a, ('1.1',), **new), at(e1, ('1.1',)), {}, None, None),
            ('no newer version, the build in no row of the history', dict(at(a, ('1.1',), **new), outputs={'plain': {'md5': '1' * 32}, 'sprites': {'md5': '2' * 32}},
                                                                       mark={'history': [{'version': '1.1', 'build': '1' * 32}]}),
             at(e1, ('1.1',)), {}, None, asm),
            ('the build in its history', dict(at(a, ('1.1',), **new), outputs={'sprites': {'md5': '2' * 32}}, mark={'history': [{'version': '1.1', 'build': '2' * 32}]}),
             at(e1, ('1.1',)), {}, None, None),
            ('known open', at(a, ('1.2',), **new), at(e1, ('1.1',)), {'aa_ed1': 'waits'}, {'aa_ed1': 'waits'}, None),
            ('on the list and cured', at(a, ('1.2',), **new), at(e1, ('1.2',), **new), {'aa_ed1': 'waits'}, None, 'no more'),
            ('put on the list', at(a, ('1.2',), **new), at(e1, ('1.1',)), {'aa_ed1': 'waits'}, {}, 'shrink-only')):
        got = behind_problems([main_, ed], known, base)
        if (len(got), want is None or want in got[0]) != (want is not None, True):
            bad.append('an edition behind its primary, %s: %s' % (what, got))
    # the record `attach` makes
    try:
        new_record(dict(a, rebuild={'args': [], 'rzx': ['x.rzx']}), '/x/d.z80', 'q', None, None, 9, '3' * 32)
        bad.append('attach: a primary whose rebuild reads its own recordings was taken')
    except ValueError:
        pass
    for pr in (dict(a, edition='zz'), dict(a, rebuild={'cmd': 'convert'}), dict(a, rebuild=None),
               dict(a, inputs=dict(a['inputs'], assets=[{'name': 'x'}]))):
        if not unsupported(pr):
            bad.append('attach: an unsupported primary was taken: %s' % sorted(pr))
    try:
        new_record(a, '/x/d.z80', 'Bad Name', None, None, 9, '3' * 32)
        bad.append('attach: a bad record name was taken')
    except ValueError:
        pass
    m = [{'name': 'm.rzx', 'md5': '4' * 32, 'path': 'aa/m.rzx', 'played_by': 'machine', 'machine_run': {'tool': 'script'}}]
    em = new_record(dict(a, pin={'altrom_fill': 'rom3'}), '/x/d.z80', 'aa_m', None, m, 9, '3' * 32)
    em['outputs'] = {'plain': {'file': 'aa_m.nex', 'md5': 'c' * 32}}
    if R.grade(em) != 'machine' or 'machine-played' not in R.grade_note(em) or R.grade_problems(em) or problems([dict(a, pin=em['pin']), em]) \
            or em['verify']['rzx'] != ['m.rzx'] or em['pin'] != {'altrom_fill': 'rom3'} or em['inputs']['snapshot']['name'] != 'aa_m.z80':
        bad.append('attach: a machine recording is not labelled machine-played, or the record is wrong: %s' % (
            problems([dict(a, pin=em['pin']), em]) or R.grade(em)))
    # footprint acceptance, through engines.find
    syn = {'machine': '48K', 'sites': [{'name': 'plotter.entry', 'addr': '0x8000', 'bytes': 'f3c5d5e5aabbccdd'},
                                         {'name': 'local.x', 'addr': '0x9000', 'bytes': '0102030405060708'}]}
    weak = {'machine': '48K', 'sites': [{'name': 'plotter.entry', 'addr': '0x8000', 'bytes': 'f3c5d5e5'}]}

    class Snap:
        def __init__(self, machine='48K', patch=None):
            self.machine, self.memory = machine, bytearray(65536)
            for x, y in ((0x8000, bytes.fromhex('f3c5d5e5aabbccdd')), (0x9000, bytes.fromhex('0102030405060708'))):
                self.memory[x:x + len(y)] = y
            for x, y in (patch or {}).items():
                self.memory[x] = y
    saved = (engines.ENGINES, engines.D, footprint.TABLES, dict(footprint._CACHE))
    names = ['syn_a', 'syn_b', 'syn_c', 'syn_d', 'syn_e', 'syn_f', 'syn_w']
    accept = set()
    try:
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, 'derived'))
            for n, t, sub in (('syn_a', syn, ''), ('syn_c', syn, ''), ('syn_e', syn, 'derived'), ('syn_w', weak, ''),
                              ('syn_d', dict(syn, sites=syn['sites'] + [{'name': 'local.y', 'addr': '0xA000', 'bytes': 'ff' * 8}]), '')):
                json.dump(dict(t, game=n), open(os.path.join(d, sub, n + '.json'), 'w'))
            for n in names:
                sys.modules['nexclash.' + n] = types.ModuleType('nexclash.' + n)
            engines.D = types.SimpleNamespace(**{'is_' + n: (lambda s, n=n: n in accept) for n in names})
            footprint.TABLES = d

            def find(rows, snap):
                engines.ENGINES = [(n, 'is_' + n, cond) for n, cond in rows]
                footprint._CACHE.clear()
                m = engines.find(snap, None)
                return m.__name__.split('.')[-1] if m else None
            accept.clear()
            one = [('syn_a', None), ('syn_b', None)]
            for what, got, want in (
                    ('a dump the detectors miss, taken for its table', find(one, Snap()), 'syn_a'),
                    ('a dump with one site byte changed', find(one, Snap(patch={0x9003: 0})), None),
                    ('a snapshot of another machine type', find(one, Snap('128K')), None),
                    ('an engine without a table', find([('syn_b', None)], Snap()), None),
                    ('a derived table', find([('syn_e', None)], Snap()), 'syn_e'),
                    ('two tables that both accept', find([('syn_a', None), ('syn_c', None)], Snap()), None),
                    ('an opt-in row (condition)', find([('syn_c', lambda a: True)], Snap()), None),
                    ('a table too weak to identify a game', find([('syn_w', None)], Snap()), None),
                    ('the one table that accepts among several', find([('syn_d', None), ('syn_a', None)], Snap()), 'syn_a')):
                if got != want:
                    bad.append('footprint: %s -> %s, want %s' % (what, got, want))
            accept.add('syn_b')                           # a detector accepts another engine: it wins, always
            if find([('syn_b', None), ('syn_a', None)], Snap()) != 'syn_b':
                bad.append('footprint: overrode a detector that accepts a different engine')
            if find([('syn_a', None), ('syn_b', None)], Snap()) != 'syn_b':
                bad.append('footprint: a table ahead of the accepting detector took the snapshot')
    finally:
        engines.ENGINES, engines.D, footprint.TABLES = saved[:3]
        footprint._CACHE.clear()
        footprint._CACHE.update(saved[3])
        for n in names:
            sys.modules.pop('nexclash.' + n, None)
    return bad


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
