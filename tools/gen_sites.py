"""Derived sites tables for existing engines (docs/SITES.md): `python tools/gen_sites.py [--check]`.

Writes docs/sites/derived/<engine>.json from data already in the repository and from nothing else:
  - the engine's profile (docs/profiles/<engine>.json) `signature`: its address(es) and the bytes the detector
    compares - the only place the repository holds game bytes (a kb fingerprint is a hash, no bytes);
  - the kb entry (docs/kb/games/<engine>.json): the machine type, and the role of a routine at a signature address.
A derived table is reference data for `python -m nexclash.sites check|list`: it is NOT a dependency of the game and
the engine stays grandfathered. A signature that cannot be proven a site (machine unknown, a 128K address at 0xC000+
whose bank is not recorded, fewer than 4 bytes) is left out; a table that would hold fewer than 16 bytes is not made.
With a reference folder (`--reference DIR`, read-only; the folder the selftest reads its snapshots from) a game's primary
snapshot (the record's, found by its MD5) adds routine sites: a kb routine whose masked instructions (kb.fingerprint)
reproduce the kb hash in the snapshot gives a site of at most 32 bytes, operand bytes masked; the machine type comes
from the snapshot header; a routine above 0xC000 of a 128K snapshot records the bank paged at the snapshot, else is
left out. The tables are committed as made with the folder; without it the generator makes the profile-only tables.
--check: write nothing, exit 3 when the files differ from what the data gives (a stale table).
--regroup: rewrite only the `siblings` lists from the committed tables (no reference folder needed).
Groups are decided here, with the reference folder, and committed: the CI selfcheck trusts the committed `siblings` lists and
tests them locally (sound groups; no two tables of different groups collide), so adding a table never regroups or invalidates
another one. A new table can fail itself or a table it collides with.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from nexclash import sitetable as ST        # noqa: E402

OUT = 'derived'


# engine: the name of its record, profile and kb entry, where it differs (its table came with the engine it replaced)
FILES = {'wally2': 'everyones_a_wally_updated'}


def _num(v):
    return int(v, 0) if isinstance(v, str) else int(v)


def signatures(prof):
    """The profile's signature as [(addr, hex bytes)], in file order; [] when its form is not understood."""
    s = prof.get('signature') if isinstance(prof, dict) else None
    out = []
    for e in s if isinstance(s, list) else [s]:
        try:
            if isinstance(e, dict) and ('addr' in e or 'address' in e):
                h = e.get('bytes', e.get('hex'))
                out.append((_num(e.get('addr', e.get('address'))), h))
            elif isinstance(e, dict):
                out += [(_num(k), h) for k, h in e.items()]
        except (ValueError, TypeError):
            return []
    return [(a, h.lower()) for a, h in out if isinstance(h, str) and re.fullmatch(r'([0-9a-fA-F]{2})+', h)]


MAX_WINDOW = 32                 # bytes of one routine kept in a site
MAX_ROUTINE_SITES = 24
DERIVED_MIN = 32                # compared bytes a derived table needs (the sitetable minimum is 16)
UNIQUE_MIN = 16                 # of them, bytes found in no other derived table (generic library code is no evidence)
SHINGLE = 8
GENERIC_MIN = 4                 # a run found in this many games is generic library code (data: 1556 runs in 1 table, 54 in 2, 1 in 3, then 16 and 17)
SIB_BYTES = 8                   # siblings: shared non-generic compared bytes, at least this many ...
SIB_FORM = 0.15                 # ... and this share of EACH table's compared bytes (data: real pairs 0.16-0.32, next 0.13)
SIB_KEEP = 0.10                 # a pair already in one committed group stays siblings down to this share (hysteresis; next pair 0.09)
PAIR_MIN = 16                   # two tables of different groups: each keeps this many compared bytes the other cannot supply
PROBES = (0x00, 0xFF, 0x55, 0xAA)


def _text(ins_bytes):
    """kb's masked text of one instruction placed at 0x4000."""
    from nexclash import kb
    m = [0] * 0x4010
    m[0x4000:0x4000 + len(ins_bytes)] = ins_bytes
    return kb.masked(m, 0x4000, limit=1)


def _mask(ins_bytes):
    """Per byte of an instruction: 'ff' when changing it changes kb's masked text or length, else '00' (an operand:
    address, number, displacement). Tests four other values per byte."""
    base = _text(ins_bytes)
    out = []
    for i in range(len(ins_bytes)):
        same = True
        for v in PROBES:
            if v == ins_bytes[i]:
                continue
            t = list(ins_bytes)
            t[i] = v
            if _text(t) != base:
                same = False
                break
        out.append('00' if same else 'ff')
    return ''.join(out)


def load_reference_snapshot(root, ref, engine):
    """-> (snapshot, why): the primary snapshot of docs/records/<engine>.json from the reference folder, MD5-checked."""
    import hashlib
    rp = os.path.join(root, 'docs', 'records', FILES.get(engine, engine) + '.json')
    if not ref or not os.path.exists(rp):
        return None, 'no reference snapshot'
    inp = json.load(open(rp, encoding='utf-8')).get('inputs', {}).get('snapshot') or {}
    path = os.path.join(ref, inp.get('path', '?'))
    if not os.path.isfile(path):
        return None, 'snapshot not in the reference folder'
    if hashlib.md5(open(path, 'rb').read()).hexdigest() != inp.get('md5'):
        return None, 'snapshot differs from the record'
    from skoolkit.snapshot import Snapshot
    return Snapshot.get(path), ''


def routine_sites(kb, snap):
    """Sites from the kb routines the snapshot proves (fingerprint reproduced). -> [site]"""
    from nexclash import kb as K
    mem = list(snap.memory[0:0x10000])
    dis = K._disassembler(mem)
    banked = snap.machine == '128K'
    out = []
    for r in kb.get('routines', []):
        if len(out) >= MAX_ROUTINE_SITES:
            break
        addr, want = r.get('routine'), r.get('fingerprint') or {}
        if not isinstance(addr, int) or not 0x4000 <= addr < 0x10000 or not want:
            continue
        if K.fingerprint(mem, addr, dis=dis) != want:
            continue                                        # the snapshot does not hold this routine
        if banked and addr >= 0xC000:
            bank = snap.out7ffd & 7
        else:
            bank = None
        data, mask, a, n = [], '', addr, 0
        while n < want.get('n', 0) and a < 0x10000:
            try:
                ins = dis.disassemble(a, a + 1, 'd')[0]
            except Exception:                               # noqa: BLE001
                break
            b = list(ins.bytes)
            if (banked and addr < 0xC000 < a + len(b)) or len(data) + len(b) > MAX_WINDOW or a + len(b) > 0x10000 or (bank is not None and (a & 0x3FFF) + len(b) > 0x4000):
                break
            data += b
            mask += _mask(b)
            a += len(b)
            n += 1
        if sum(1 for i in range(0, len(mask), 2) if mask[i:i + 2] != '00') < ST.MIN_SITE_BYTES or (n < want.get('n', 0) and n < K.WINDOW):
            continue
        site = {'name': 'local.%s_%04x' % (re.sub(r'\W+', '_', str(r.get('role', 'routine')).strip().lower()) or 'routine', addr),
                'addr': '0x%04X' % addr, 'bytes': bytes(data).hex(), 'mask': mask,
                'note': 'kb routine (%s), fingerprint reproduced in the reference snapshot' % r.get('role', '?')}
        if bank is not None:
            site['bank'] = bank
        out.append(site)
    return out


def table_for(engine, prof, kb, snap=None):
    """-> (table dict or None, reason when None)."""
    machine = snap.machine if snap is not None else ((kb or {}).get('machine') or (prof or {}).get('machine'))
    if machine not in ('48K', '128K'):
        return None, 'machine unknown'
    roles = {r.get('routine'): r.get('role') for r in (kb or {}).get('routines', [])}
    sites, seen = [], set()
    rsites = routine_sites(kb or {}, snap) if snap is not None else []
    for addr, h in signatures(prof):
        if len(h) < 2 * ST.MIN_SITE_BYTES or addr + len(h) // 2 > 0x10000 or addr in seen:
            continue
        if machine == '128K' and (addr >= 0xC000 or addr + len(h) // 2 > 0xC000):
            continue                                       # the bank is not recorded / the window would cross into banked RAM
        if snap is not None:
            got = ST.read(snap, addr, len(h) // 2)
            if got is None or got.hex() != h:
                continue                                   # the signature is not in the reference snapshot
        seen.add(addr)
        plot = prof.get('plotter')
        proved = roles.get(addr) == 'plotter' and isinstance(plot, int) and plot == addr
        sites.append({'name': 'plotter.entry' if proved and 'plotter.entry' not in {s['name'] for s in sites}
                      else 'local.sig_%04x' % addr,
                      'addr': '0x%04X' % addr, 'bytes': h,
                      'note': 'profile signature' + (' (a plotter routine in the kb)' if proved else '')})
    sites += [x for x in rsites if int(x['addr'], 16) not in seen]
    eff = sum(sum(1 for i in range(0, len(x.get('mask', 'ff' * (len(x['bytes']) // 2))), 2)
                  if x.get('mask', 'ff' * (len(x['bytes']) // 2))[i:i + 2] != '00') for x in sites)
    if eff < DERIVED_MIN:
        return None, 'too few proven bytes (%d)' % eff
    sites.sort(key=lambda s: s['addr'])
    t = {'game': (prof.get('game') or (kb or {}).get('title') or engine), 'machine': machine, 'edition_of': None,
         'derived': 'from docs/profiles/%s.json signature, docs/kb/games/%s.json%s; reference only, no build dependency'
                    % (FILES.get(engine, engine), FILES.get(engine, engine), ' and the reference snapshot' if snap is not None else ''),
         'sites': sites}
    probs = ST.Table(t).problems()
    return (None, 'invalid: ' + '; '.join(probs)) if probs else (t, '')


def _stand_in(root, engine):
    """The committed table of an engine, without `siblings` (they are decided anew); None when it has none."""
    try:
        t = json.load(open(os.path.join(root, 'docs', 'sites', OUT, engine + '.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return None
    t.pop('siblings', None)
    return t


def generate(root=ROOT, ref=None):
    """-> ({engine: table}, {engine: reason skipped}) for every engine of nexclash/engines.py.
    Groups and uniqueness compare every table with every other one, so with a folder that lacks a snapshot (an old checkout)
    the committed table of that engine stands in: left out, the games that are there got wrong groups and a table too many."""
    from nexclash import enginerows
    engines = enginerows.names(root)
    gf = json.load(open(os.path.join(root, 'docs', 'sites', 'grandfathered.json'), encoding='utf-8'))['engines']
    if len(engines) < max(1, len(gf) * 9 // 10):
        raise SystemExit('gen_sites: only %d engines found in nexclash/engines.py (grandfather list: %d): the discovery '
                         'pattern no longer matches' % (len(engines), len(gf)))
    made, skipped = {}, {}
    for e in engines:
        if e not in gf or os.path.exists(os.path.join(root, 'docs', 'sites', e + '.json')):
            skipped[e] = 'has its own sites table' if e not in gf else 'has a real table'
            continue
        pp, kp = (os.path.join(root, 'docs', d, FILES.get(e, e) + '.json') for d in ('profiles', 'kb/games'))
        prof = json.load(open(pp, encoding='utf-8')) if os.path.exists(pp) else None
        kb = json.load(open(kp, encoding='utf-8')) if os.path.exists(kp) else None
        if not isinstance(prof, dict):
            prof = {}
        snap, _ = load_reference_snapshot(root, ref, e)
        if snap is not None and snap.machine not in ('48K', '128K'):
            snap = None
        t = _stand_in(root, e) if ref and snap is None else None
        t, why = (t, '') if t else table_for(e, prof, kb, snap)
        if t:
            made[e] = t
        else:
            skipped[e] = why
    prior = committed_siblings(root)
    for e, why in weak_tables(made, root, prior).items():
        skipped[e] = why
        del made[e]
    for e, sib in sibling_lists(made, root, prior).items():
        made[e]['siblings'] = sib
    return made, skipped


def _shingles(t):
    """-> {offset-free key: set of compared byte positions} for a table: SHINGLE-byte runs of compared bytes."""
    out = {}
    for i, x in enumerate(t['sites']):
        b = bytes.fromhex(x['bytes'])
        m = bytes.fromhex(x['mask']) if x.get('mask') else bytes([255]) * len(b)
        for j in range(len(b) - SHINGLE + 1):
            if all(m[j:j + SHINGLE]):
                out.setdefault(b[j:j + SHINGLE], set()).update((i, j + k) for k in range(SHINGLE))
    return out


def twin_groups(tables, root=ROOT):
    """-> {engine: group id}: engines of the same game share a group: the same primary snapshot (record MD5) or the same
    profile game id. Data only."""
    parent = {e: e for e in tables}

    def find(x):
        while parent[x] != x:
            x = parent[x]
        return x
    seen = {}
    for e in sorted(tables):
        keys = []
        rp, pp = (os.path.join(root, 'docs', d, FILES.get(e, e) + '.json') for d in ('records', 'profiles'))
        try:
            keys.append(('snap', json.load(open(rp, encoding='utf-8'))['inputs']['snapshot']['md5']))
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            g = json.load(open(pp, encoding='utf-8')).get('game')
            if isinstance(g, str) and g:
                keys.append(('game', g))
        except (OSError, ValueError, AttributeError):
            pass
        for k in keys:
            if k in seen:
                parent[find(e)] = find(seen[k])
            else:
                seen[k] = e
    return {e: find(e) for e in tables}


def _groups(tables, root=ROOT, prior=None):
    """-> ({engine: group id}, {engine: shingles}, generic): the group of an engine = its twins plus its byte siblings.
    A SHINGLE run found in GENERIC_MIN or more games is generic library code: it is neither sibling nor unique evidence.
    Two games are siblings when the non-generic runs they share cover at least SIB_BYTES compared bytes and at least
    SIB_FORM of EACH table's compared bytes; a pair already in one committed group (`prior`: {engine: its siblings})
    stays siblings down to SIB_KEEP (hysteresis: a two-byte change does not flip a group). The group is the connected set."""
    twin = twin_groups(tables, root)
    sh = {e: _shingles(t) for e, t in tables.items()}
    owners = {}
    for e, d in sh.items():
        for k in d:
            owners.setdefault(k, set()).add(twin[e])
    generic = {k for k, o in owners.items() if len(o) >= GENERIC_MIN}
    parent = {e: twin[e] for e in tables}
    pg = {e: set(prior.get(e, ())) for e in tables} if prior else {}

    def find(x):
        while parent.get(x, x) != x:
            x = parent[x]
        return x
    size = {e: max(1, t_eff(t)) for e, t in tables.items()}
    for a in sorted(tables):
        for b in sorted(tables):
            if a < b and twin[a] != twin[b]:
                ks = (set(sh[a]) & set(sh[b])) - generic
                if not ks:
                    continue
                pa = set().union(*[sh[a][k] for k in ks])
                pb = set().union(*[sh[b][k] for k in ks])
                fr = min(len(pa) / size[a], len(pb) / size[b])
                if min(len(pa), len(pb)) >= SIB_BYTES and (fr >= SIB_FORM or (fr >= SIB_KEEP and (b in pg.get(a, ()) or a in pg.get(b, ())))):
                    parent[find(twin[a])] = find(twin[b])
    return {e: find(twin[e]) for e in tables}, sh, generic


def t_eff(t):
    """Compared bytes of a table (dict)."""
    return sum(sum(1 for i in range(0, len(x['bytes']), 2) if (x.get('mask') or 'ff' * (len(x['bytes']) // 2))[i:i + 2] != '00')
               for x in t['sites'])


def sibling_lists(tables, root=ROOT, prior=None):
    """-> {engine: sorted list of the OTHER engines of its group} (twins and byte siblings), only non-empty ones."""
    grp = _groups(tables, root, prior)[0]
    out = {}
    for e in tables:
        o = sorted(x for x in tables if x != e and grp[x] == grp[e])
        if o:
            out[e] = o
    return out


def committed_siblings(root=ROOT):
    """-> {engine: its committed `siblings` list} for every committed derived table (the prior groups)."""
    d = os.path.join(root, 'docs', 'sites', OUT)
    out = {}
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        try:
            s = json.load(open(os.path.join(d, f), encoding='utf-8')).get('siblings') or []
        except (OSError, ValueError, AttributeError):
            continue
        out[f[:-5]] = [x for x in s if isinstance(x, str)]
    return out


def _cells(t):
    """-> {(bank, address): (value, position)} of the compared bytes of a table."""
    out = {}
    for i, x in enumerate(t['sites']):
        b = bytes.fromhex(x['bytes'])
        m = bytes.fromhex(x['mask']) if x.get('mask') else bytes([255]) * len(b)
        a0 = int(x['addr'], 0)
        for j, v in enumerate(b):
            if m[j]:
                out[(x.get('bank'), a0 + j)] = (v, (i, j))
    return out


def collisions(tables, same):
    """-> [(a, b, n)]: ordered pairs of tables not in one group (`same(a, b)`) where a keeps only n < PAIR_MIN compared
    bytes that b cannot supply, i.e. b's snapshot could (nearly) satisfy a's table."""
    sh = {e: _shingles(t) for e, t in tables.items()}
    ce = {e: _cells(t) for e, t in tables.items()}
    eff = {e: t_eff(t) for e, t in tables.items()}
    out = []
    for a in sorted(tables):
        for b in sorted(tables):
            if a == b or same(a, b):
                continue
            cov = set()
            for k in set(sh[a]) & set(sh[b]):
                cov |= sh[a][k]
            for key, (v, pos) in ce[a].items():
                o = ce[b].get(key)
                if o is not None and o[0] == v:
                    cov.add(pos)
            if eff[a] - len(cov) < PAIR_MIN:
                out.append((a, b, eff[a] - len(cov)))
    return out


def collision_text(a, b, n):
    return ('gen_sites: %s and %s collide: %s keeps %d compared bytes that %s cannot supply (needs %d); tables of one engine '
            'family list each other under `siblings` (tools/gen_sites.py --reference DIR), otherwise one of them is not evidence'
            % (a, b, a, n, b, PAIR_MIN))


def group_problems(tables, root=ROOT, base_sibs=None):
    """-> [problem] of the committed `siblings` lists, from the committed tables alone (no other table matters): every name
    is a table, lists are symmetric and closed (one list per group), and each group is held together by pairs that
    are twins (record data: the same profile game id or primary snapshot, no byte evidence) or share >= SIB_BYTES compared
    bytes and >= SIB_KEEP of EACH table's (all shared runs count). A pair that was not siblings at the merge base
    (`base_sibs`: {engine: siblings}; None = no base known, every pair counts as old) must reach SIB_FORM and does not count
    generic runs, as in generation."""
    bad = []
    lists = {e: list(t.get('siblings') or []) for e, t in tables.items()}
    for e in sorted(tables):
        for x in lists[e]:
            if x == e or x not in tables:
                bad.append('gen_sites: %s: siblings names %s, which is no derived table (python tools/gen_sites.py --regroup)' % (e, x))
            elif set(lists[x]) | {x} != set(lists[e]) | {e}:
                bad.append('gen_sites: %s and %s: the siblings lists differ (one group has one list; python tools/gen_sites.py --regroup)' % (e, x))
    if bad:
        return bad
    twin = twin_groups(tables, root)
    sh = {e: _shingles(t) for e, t in tables.items()}
    size = {e: max(1, t_eff(t)) for e, t in tables.items()}

    owners = {}
    for e, d in sh.items():
        for k in d:
            owners.setdefault(k, set()).add(twin[e])
    generic = {k for k, o in owners.items() if len(o) >= GENERIC_MIN}

    def linked(a, b):
        if twin[a] == twin[b]:
            return True
        old = base_sibs is None or b in base_sibs.get(a, ()) or a in base_sibs.get(b, ())
        ks = set(sh[a]) & set(sh[b]) if old else (set(sh[a]) & set(sh[b])) - generic
        if not ks:
            return False
        pa = set().union(*[sh[a][k] for k in ks])
        pb = set().union(*[sh[b][k] for k in ks])
        return min(len(pa), len(pb)) >= SIB_BYTES and min(len(pa) / size[a], len(pb) / size[b]) >= (SIB_KEEP if old else SIB_FORM)
    for g in sorted({tuple(sorted(set(lists[e]) | {e})) for e in tables if lists[e]}):
        comp = {x: x for x in g}

        def find(x):
            while comp[x] != x:
                x = comp[x]
            return x
        for i, a in enumerate(g):
            for b in g[i + 1:]:
                if linked(a, b):
                    comp[find(a)] = find(b)
        parts = sorted({find(x) for x in g})
        if len(parts) > 1:
            by = {}
            for x in g:
                by.setdefault(find(x), []).append(x)
            bad.append('gen_sites: siblings group %s is not held together by shared bytes (parts: %s); python tools/gen_sites.py --regroup'
                       % (', '.join(g), ' | '.join(' '.join(v) for v in sorted(by.values()))))
    return bad


def committed_problems(tables, root=ROOT, changed=(), base_sibs=None):
    """The CI test of committed tables, local: the stored groups are sound (group_problems) and no two tables of different
    groups collide (collisions). Tables in `changed` (new or changed against the merge base) must also keep UNIQUE_MIN
    compared bytes outside the union of every table not in their group; unchanged tables are never retested against later
    additions. A new table fails itself or a table it collides with (the message names both), no other."""
    bad = group_problems(tables, root, base_sibs)
    if bad:
        return bad
    lists = {e: set(t.get('siblings') or []) for e, t in tables.items()}
    bad = [collision_text(*c) for c in collisions(tables, lambda a, b: b in lists[a])]
    for e in sorted(set(changed) & set(tables)):
        others = {x: t for x, t in tables.items() if x != e and x not in lists[e]}
        sa, ca = _shingles(tables[e]), _cells(tables[e])
        cov = set()
        for x, t in others.items():
            sx, cx = _shingles(t), _cells(t)
            for k in set(sa) & set(sx):
                cov |= sa[k]
            cov |= {pos for key, (v, pos) in ca.items() if key in cx and cx[key][0] == v}
        if t_eff(tables[e]) - len(cov) < UNIQUE_MIN:
            bad.append('gen_sites: %s is new or changed and keeps only %d compared bytes outside the other tables of other groups '
                       'taken together (needs %d)' % (e, t_eff(tables[e]) - len(cov), UNIQUE_MIN))
    return bad


def base_state(root=ROOT):
    """-> (changed, base_sibs) of the derived tables against the merge base with origin/main: engines new or whose file
    differs, and {engine: siblings at the base}. (None, None) when the base cannot be read."""
    import subprocess

    def git(*a):
        r = subprocess.run(('git',) + a, cwd=root, capture_output=True)
        return r.stdout if r.returncode == 0 else None
    mb = git('merge-base', 'HEAD', 'origin/main')
    if not mb:
        return None, None
    mb = mb.decode().strip()
    names = git('ls-tree', '--name-only', mb, 'docs/sites/derived/')
    if names is None:
        return None, None
    old = {}
    for n in names.decode().split():
        b = git('show', mb + ':' + n)
        if b is not None:
            old[os.path.basename(n)[:-5]] = b.decode('utf-8')
    d = os.path.join(root, 'docs', 'sites', OUT)
    changed = []
    for f in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if old.get(f[:-5]) != open(os.path.join(d, f), encoding='utf-8', newline='').read():
            changed.append(f[:-5])
    return changed, {e: (json.loads(b).get('siblings') or []) for e, b in old.items()}


def unique_bytes(tables, root=ROOT, prior=None):
    """-> {engine: number of its compared bytes that lie in a SHINGLE-byte run found in no table outside its group
    (twins and byte siblings) and that is not generic."""
    grp, sh, generic = _groups(tables, root, prior)
    owners = {}
    for e, d in sh.items():
        for k in d:
            owners.setdefault(k, set()).add(grp[e])
    out = {}
    for e, d in sh.items():
        pos = set()
        for k, ps in d.items():
            if k not in generic and owners[k] == {grp[e]}:
                pos |= ps
        out[e] = len(pos)
    return out


def weak_tables(tables, root=ROOT, prior=None):
    """-> {engine: why} for tables whose evidence is generic: fewer than UNIQUE_MIN bytes found in no table outside the
    sibling group, or a collision with a table of another group (collisions). Repeated until stable (dropping a table can
    change groups and generic runs), so the surviving set passes the tests the CI selfcheck re-applies to the committed
    files. Generation only: the CI never recomputes this over the committed set."""
    left, out = dict(tables), {}
    while left:
        u = unique_bytes(left, root, prior)
        weak = {e: 'too few bytes found in no table outside its sibling group (%d)' % n for e, n in sorted(u.items()) if n < UNIQUE_MIN}
        grp = _groups(left, root, prior)[0]
        for a, b, n in collisions(left, lambda x, y: grp[x] == grp[y]):
            weak.setdefault(a, 'collides with %s: only %d compared bytes it cannot supply' % (b, n))
        if not weak:
            break
        out.update(weak)
        for e in weak:
            del left[e]
    return out


def text(table):
    return json.dumps(table, indent=1, sort_keys=False) + '\n'


def instructions(data):
    """-> [bytes of each instruction] when `data` is whole instructions, else None."""
    from nexclash import kb as K
    m = [0] * 0x4000 + list(data) + [0] * 8
    dis, out, a = K._disassembler(m), [], 0x4000
    while a < 0x4000 + len(data):
        b = list(dis.disassemble(a, a + 1, 'd')[0].bytes)
        out.append(b)
        a += len(b)
    return out if a == 0x4000 + len(data) else None


def site_problems(site, routines):
    """Problems of one committed routine site, from the table alone: the mask is the one _mask() gives for its
    instructions, its address is a kb routine, and its bytes reproduce that routine's fingerprint."""
    import hashlib
    from nexclash import kb as K
    addr = int(site['addr'], 0)
    r = next((x for x in routines if x.get('routine') == addr), None)
    if r is None:
        return ['%s: %s is no kb routine address' % (site['name'], site['addr'])]
    ins = instructions(bytes.fromhex(site['bytes']))
    if ins is None:
        return ['%s: bytes are not whole instructions' % site['name']]
    if ''.join(_mask(b) for b in ins) != site.get('mask'):
        return ['%s: mask is not the one the instructions give' % site['name']]
    texts = [_text(b)[0] for b in ins]
    h = lambda xs: hashlib.sha1('|'.join(xs).encode()).hexdigest()[:10]
    want = r.get('fingerprint') or {}
    if len(texts) == want.get('n'):
        ok = h(texts) == want.get('full') and (len(texts) >= K.WINDOW or h(texts) in want.get('win', []))
    else:
        wins = [h(texts[i:i + K.WINDOW]) for i in range(len(texts) - K.WINDOW + 1)]
        ok = bool(wins) and all(w in want.get('win', []) for w in wins)
    return [] if ok else ['%s: bytes do not reproduce the kb fingerprint of %s' % (site['name'], site['addr'])]


def negative_cases(tabs, root):
    """Planted faults the CI check must catch (no snapshot needed)."""
    bad = []
    for e, t in sorted(tabs.items()):
        kp = os.path.join(root, 'docs', 'kb', 'games', FILES.get(e, e) + '.json')
        site = next((x for x in t['sites'] if not x.get('note', '').startswith('profile signature')
                     and len(x['bytes']) >= 16 and os.path.exists(kp)), None)
        if site is None:
            continue
        routines = json.load(open(kp, encoding='utf-8')).get('routines', [])
        ins = instructions(bytes.fromhex(site['bytes'])) or []
        if site_problems(site, routines):
            continue
        b = bytes.fromhex(site['bytes'])
        edits = {'a flipped opcode byte': dict(site, bytes=bytes([b[0] ^ 0x08]).hex() + b[1:].hex()),
                 'a shrunk mask': dict(site, mask='00' + site['mask'][2:] if site['mask'][:2] != '00' else 'ff' + site['mask'][2:]),
                 'a moved address': dict(site, addr='0x%04X' % (int(site['addr'], 0) + 1)),
                 'a cut instruction': dict(site, bytes=b[:-1].hex(), mask=site['mask'][:-2])}
        if len(ins[-1]) == 1:
            del edits['a cut instruction']
        for what, bad_site in edits.items():
            if not site_problems(bad_site, routines):
                bad.append('gen_sites: negative case not caught: %s (%s %s)' % (what, e, site['name']))
        break
    import hashlib

    def blob(tag, n):
        return b''.join(hashlib.sha1((tag + str(i)).encode()).digest() for i in range(n // 20 + 1))[:n]

    def tab(*parts):
        return {'game': 'x', 'machine': '48K', 'sites': [{'name': 'local.a', 'addr': '0x8000', 'bytes': b''.join(parts).hex(), 'note': 'n'}]}
    s28, s40, g32 = blob('s', 28), blob('t', 40), blob('g', 32)
    cases = [('a table whose only non-generic evidence is shared with an unrelated table is not weak',
              {'zz_x': tab(s28, blob('u', 4)), 'zz_y': tab(s28, blob('v', 240))}, {'zz_x'}),
             ('four tables sharing one generic block are all weak',
              {'zz_g%d' % i: tab(g32, blob('o%d' % i, 8)) for i in range(4)}, {'zz_g%d' % i for i in range(4)}),
             ('siblings sharing most of their bytes pass through the group', {'zz_a': tab(s40, blob('a', 4)), 'zz_b': tab(s40, blob('b', 4))}, set()),
             ('two unrelated tables with their own bytes pass', {'zz_a': tab(blob('a', 40)), 'zz_b': tab(blob('b', 40))}, set())]
    for what, tabs_, want in cases:
        if set(weak_tables(tabs_, root)) != want:
            bad.append('gen_sites: planted case failed: %s (weak %s, expected %s)' % (what, sorted(weak_tables(tabs_, root)), sorted(want)))
    if sibling_lists({'zz_a': tab(s40, blob('a', 4)), 'zz_b': tab(s40, blob('b', 4)), 'zz_c': tab(blob('c', 44))}, root) !=             {'zz_a': ['zz_b'], 'zz_b': ['zz_a']}:
        bad.append('gen_sites: planted siblings not grouped as expected')
    bad += planted_group_cases(tabs, root, tab, blob)
    return bad


def planted_group_cases(tabs, root, tab, blob):
    """The CI test over committed tables (committed_problems) on planted faults and planted additions. -> failures"""
    import copy
    bad = []
    if not tabs:
        return bad
    if committed_problems(tabs, root):
        return []                                       # reported by the caller; the planted cases need a sound base
    names = sorted(tabs)
    t0 = names[0]

    def verdict(extra, edit=None):
        tt = copy.deepcopy(tabs)
        tt.update(extra)
        for e, f in (edit or {}).items():
            f(tt[e])
        return committed_problems(tt, root)
    dup = copy.deepcopy(tabs[t0])
    dup.pop('siblings', None)
    got = verdict({'zz_dup': dup})
    if not any(t0 in m and 'zz_dup' in m and 'collide' in m for m in got):
        bad.append('gen_sites: planted case failed: a new table copying %s must fail naming both (got %s)' % (t0, got[:1]))
    s40 = blob('p', 40)
    one, two = tab(s40, blob('q', 12)), tab(s40, blob('r', 60))
    got = committed_problems({'zz_a': one, 'zz_b': two}, root)
    if not (got and 'zz_a' in got[0] and 'zz_b' in got[0]):
        bad.append('gen_sites: planted case failed: two unrelated tables sharing most bytes must fail naming both (got %s)' % got[:1])
    hid = {'zz_a': dict(one, siblings=['zz_c']), 'zz_c': dict(tab(blob('c', 60)), siblings=['zz_a'])}
    if not committed_problems(hid, root):
        bad.append('gen_sites: planted case failed: a siblings list joining two tables that share nothing was accepted')
    if not committed_problems({'zz_a': dict(one, siblings=['zz_b']), 'zz_b': two}, root):
        bad.append('gen_sites: planted case failed: an asymmetric siblings list was accepted')
    grouped = next((e for e in names if tabs[e].get('siblings')), None)
    if grouped:
        got = verdict({}, {grouped: lambda t: t.pop('siblings')})
        if not got:
            bad.append('gen_sites: planted case failed: emptying the siblings list of %s was accepted' % grouped)
    u = unique_bytes(tabs, root, {e: t.get('siblings', []) for e, t in tabs.items()})
    weakest = min(sorted(u), key=lambda e: u[e])
    grp, sh, generic = _groups(tabs, root, {e: t.get('siblings', []) for e, t in tabs.items()})
    own = {k for k in sh[weakest] if k not in generic and all(grp[x] == grp[weakest] or k not in sh[x] for x in tabs)}
    adds = {'zz_other': tab(blob('n', 60)), 'zz_two': tab(blob('m', 80))}
    if own:
        adds['zz_run'] = tab(sorted(own)[0], blob('k', 120))
    got = verdict(adds)
    if got:
        bad.append('gen_sites: planted case failed: adding unrelated tables (one sharing a single %d-byte run with %s) changed the verdict: %s'
                   % (SHINGLE, weakest, got[0]))
    base = {e: list(t.get('siblings') or []) for e, t in tabs.items()}
    sh0 = {e: _shingles(t) for e, t in tabs.items()}

    def keys_of(e, n):
        out, used = [], set()
        for k, ps in sorted(sh0[e].items()):
            if not ps & used:
                out.append(k)
                used |= ps
            if len(out) == n:
                break
        return out
    loners = [e for e in names if not base[e]]
    if len(loners) >= 3:
        mix = b''.join(b''.join(keys_of(e, 3)) for e in loners[:3])
        planted = {'zz_mix': tab(mix)}
        if committed_problems(dict(tabs, **planted), root, ['zz_mix'], base) == []:
            bad.append('gen_sites: planted case failed: a new table made of windows copied from three other tables was accepted')
        if committed_problems(dict(tabs, **planted), root, [], base):
            bad.append('gen_sites: planted case failed: an unchanged table was retested against a later addition')
        small = min(loners, key=lambda e: t_eff(tabs[e]))
        newm = dict(tab(keys_of(small, 1)[0], blob('w', 72)), siblings=[small])
        hand = dict(tabs, zz_new=newm)
        hand[small] = dict(tabs[small], siblings=['zz_new'])
        if not committed_problems(hand, root, ['zz_new', small], base):
            bad.append('gen_sites: planted case failed: a new sibling linked below %.2f was accepted' % SIB_FORM)
        gen_keys = sorted(_groups(tabs, root)[2])
        if gen_keys:
            g1, g2 = dict(tab(gen_keys[0], blob('x', 32)), siblings=['zz_g2']), dict(tab(gen_keys[0], blob('y', 32)), siblings=['zz_g1'])
            if not committed_problems(dict(tabs, zz_g1=g1, zz_g2=g2), root, ['zz_g1', 'zz_g2'], base):
                bad.append('gen_sites: planted case failed: two new siblings linked only by a generic run were accepted')
    tt = copy.deepcopy(tabs)
    tt.update(adds)
    prior = {e: t.get('siblings', []) for e, t in tt.items()}
    sl = sibling_lists(tt, root, prior)
    for e, t in tabs.items():
        if sl.get(e, []) != t.get('siblings', []):
            bad.append('gen_sites: planted case failed: adding unrelated tables regrouped %s' % e)
            break
    return bad


def selfcheck(root=ROOT, ref=None, changed=None):
    """-> failures. Always: the profile-only generation is stable; every derived table loads (sitetable.load_any),
    passes validation (so is not all masked), belongs to a grandfathered engine, is no dependency of any record, and its
    profile-signature sites are the profile's. With the reference folder: regeneration is identical to the files."""
    from nexclash import records as R
    bad = []
    a, b = generate(root), generate(root)
    if [(e, text(t)) for e, t in a[0].items()] != [(e, text(t)) for e, t in b[0].items()] or a[1] != b[1]:
        bad.append('gen_sites: two runs differ')
    d = os.path.join(root, 'docs', 'sites', OUT)
    have = sorted(f[:-5] for f in os.listdir(d)) if os.path.isdir(d) else []
    gf = json.load(open(os.path.join(root, 'docs', 'sites', 'grandfathered.json'), encoding='utf-8'))['engines']
    tabs = {}
    for e in have:
        try:
            t = ST.load_any(e)
            if t.problems():
                bad.append('gen_sites: %s: %s' % (e, t.problems()[0]))
            if e not in gf:
                bad.append('gen_sites: %s is not a grandfathered engine' % e)
            pp = os.path.join(root, 'docs', 'profiles', FILES.get(e, e) + '.json')
            prof = json.load(open(pp, encoding='utf-8')) if os.path.exists(pp) else {}
            sigs = {('0x%04X' % x, h) for x, h in signatures(prof)}
            bad += ['gen_sites: %s %s is not in the profile' % (e, s['name']) for s in t.data['sites']
                    if s.get('note', '').startswith('profile signature') and (s['addr'], s['bytes']) not in sigs]
            kp = os.path.join(root, 'docs', 'kb', 'games', FILES.get(e, e) + '.json')
            routines = json.load(open(kp, encoding='utf-8')).get('routines', []) if os.path.exists(kp) else []
            for x in t.data['sites']:
                if not x.get('note', '').startswith('profile signature'):
                    bad += ['gen_sites: %s %s' % (e, w) for w in site_problems(x, routines)]
            if t.effective_total() < DERIVED_MIN:
                bad.append('gen_sites: %s compares %d bytes, a derived table needs %d' % (e, t.effective_total(), DERIVED_MIN))
            tabs[e] = t.data
            bad += ['gen_sites: %s %s: window over %d bytes' % (e, s['name'], MAX_WINDOW) for s in t.data['sites']
                    if not s.get('note', '').startswith('profile signature') and len(s['bytes']) > 2 * MAX_WINDOW]
        except (OSError, ValueError, KeyError) as x:
            bad.append('gen_sites: %s does not load: %s' % (e, x))
    base_sibs = None
    if changed is None:
        changed, base_sibs = base_state(root)
        if changed is None and os.environ.get('CI'):
            bad.append('gen_sites: the merge base with origin/main cannot be read: new tables cannot be told from old ones '
                       '(fetch origin/main, or give --changed ENGINE...)')
        changed = changed or []
    bad += committed_problems(tabs, root, changed, base_sibs)
    bad += negative_cases(tabs, root)
    import tempfile
    with tempfile.TemporaryDirectory(prefix='nexclash_gen_sites_') as none:     # a folder without any snapshot
        part = generate(root, none)[0]
    bad += ['gen_sites: %s: a reference folder without its snapshot changes its table' % e for e in have
            if tabs.get(e) and (e not in part or text(part[e]) != text(tabs[e]))]
    if ref:                         # the games whose snapshot the folder holds (a partial folder checks fewer: see coverage())
        full = generate(root, ref)
        for e in sorted(set(have) | set(full[0])):
            if load_reference_snapshot(root, ref, e)[0] is None:
                continue
            if e not in have or e not in full[0]:
                bad.append('gen_sites: %s: derived table and regeneration disagree (run tools/gen_sites.py --reference DIR)' % e)
            elif open(os.path.join(d, e + '.json'), encoding='utf-8', newline='').read() != text(full[0][e]):
                bad.append('gen_sites: %s differs from a regeneration' % e)
    masked = {'game': 'x', 'machine': '48K', 'sites': [{'name': 'local.a', 'addr': '0x8000', 'bytes': 'f3c5d5e5aabbccdd',
                                                         'mask': '00000000ffffffff'}]}
    if not ST.Table(masked).problems():
        bad.append('gen_sites: a table with masked sites is not rejected')
    if table_for('x', {'game': 'x', 'signature': {'addr': 0x8000, 'bytes': 'f3c5'}}, {'machine': '48K'})[0]:
        bad.append('gen_sites: a short signature made a table')
    if table_for('x', {'game': 'x', 'signature': {'addr': 0xC000, 'bytes': 'f3' * 20}}, {'machine': '128K'})[0]:
        bad.append('gen_sites: a 128K site without bank made a table')
    bad += ['gen_sites: derived table %s is a dependency of %s' % (f, r['name']) for r in R.all_records()
            for f in R.deps(r) if f.startswith('docs/sites/derived')]
    return bad


def coverage(root=ROOT, ref=None):
    """-> how many of the committed tables this reference folder can regenerate, in words (said with every OK)."""
    d = os.path.join(root, 'docs', 'sites', OUT)
    have = [f[:-5] for f in sorted(os.listdir(d))] if os.path.isdir(d) else []
    n = sum(load_reference_snapshot(root, ref, e)[0] is not None for e in have) if ref else 0
    return '%d of %d tables compared with their snapshot%s' % (
        n, len(have), '' if n == len(have) else '; the others: snapshot not in the reference folder' if ref else '; no reference folder')


def regroup(root=ROOT, check=False):
    """Rewrite only the `siblings` lists of the committed tables from the committed tables (no reference folder, no other
    field changes): the remedy when a table is removed from a group or a group is to change. Hysteresis as in generation
    (the committed groups are the prior). --regroup --check writes nothing, exit 3 when a list would change."""
    d = os.path.join(root, 'docs', 'sites', OUT)
    files = sorted(f for f in os.listdir(d) if f.endswith('.json')) if os.path.isdir(d) else []
    tabs = {f[:-5]: json.load(open(os.path.join(d, f), encoding='utf-8')) for f in files}
    sl = sibling_lists(tabs, root, {e: t.get('siblings') or [] for e, t in tabs.items()})
    ch = []
    for e, t in tabs.items():
        want = sl.get(e, [])
        if (t.get('siblings') or []) == want:
            continue
        ch.append(e)
        t.pop('siblings', None)
        if want:
            t['siblings'] = want
        if not check:
            open(os.path.join(d, e + '.json'), 'w', encoding='utf-8', newline=chr(10)).write(text(t))
    print('%s: %d table(s) %s' % ('gen_sites --regroup', len(ch), ('would change: ' if check else 'changed: ') + ', '.join(ch) if ch else 'unchanged'))
    return 3 if ch and check else 0


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    ref = None
    if '--reference' in a and a.index('--reference') + 1 < len(a):
        i = a.index('--reference')
        ref = os.path.abspath(a[i + 1])
        del a[i:i + 2]
    if a[:1] == ['--selfcheck']:
        bad = selfcheck(ROOT, ref, a[2:] if a[1:2] == ['--changed'] else None)
        print(chr(10).join(bad) or 'gen_sites selfcheck: OK' + (' (%s)' % coverage(ROOT, ref)))
        return 3 if bad else 0
    if a == ['--regroup', '--check'] or a == ['--regroup']:
        return regroup(ROOT, check=a[-1] == '--check')
    prof_only = '--profile-only' in a
    a = [x for x in a if x != '--profile-only']
    d = os.path.join(ROOT, 'docs', 'sites', OUT)
    if ref and os.path.isdir(d):
        gone = [f[:-5] for f in sorted(os.listdir(d)) if load_reference_snapshot(ROOT, ref, f[:-5])[0] is None]
        if gone and a != ['--check']:
            print('gen_sites: the reference folder lacks the snapshot of %d committed table(s) (%s ...): they cannot be '
                  'regenerated; nothing written' % (len(gone), ', '.join(gone[:3])))
            return 1
    made, skipped = generate(ROOT, ref)
    if not ref:
        if a == ['--check']:
            print('gen_sites --check compares with the reference snapshots: give --reference DIR (without it use --selfcheck)')
            return 0
        if not prof_only:
            print('gen_sites: without --reference DIR the routine sites cannot be made and committed tables would be '
                  'downgraded: nothing written. (--profile-only adds a profile-only table for an engine that has none.)')
            return 1
        made = {e: t for e, t in made.items() if not os.path.exists(os.path.join(d, e + '.json'))}
    stale = []
    if a != ['--check']:
        os.makedirs(d, exist_ok=True)
    for e, t in made.items():
        p = os.path.join(d, e + '.json')
        old = open(p, encoding='utf-8', newline='').read() if os.path.exists(p) else None
        if old != text(t):
            stale.append(e)
            if a != ['--check']:
                open(p, 'w', encoding='utf-8', newline='\n').write(text(t))
    extra = [f for f in sorted(os.listdir(d)) if f[:-5] not in made] if os.path.isdir(d) and ref else []
    if a == ['--check']:
        extra and print('not generated any more: ' + ', '.join(extra))
        stale and print('stale: ' + ', '.join(stale))
        print('gen_sites --check: ' + coverage(ROOT, ref))
        return 3 if stale or extra else 0
    for f in extra:
        print('dropped table:', f[:-5], '-', skipped.get(f[:-5], 'no longer generated'))
        os.remove(os.path.join(d, f))
    counts = sorted(len(t['sites']) for t in made.values())
    print('%d tables, %d skipped; sites per table: median %s' % (len(made), len(skipped), counts[len(counts) // 2] if counts else 0))
    reasons = {}
    for e, w in skipped.items():
        reasons.setdefault(re.sub(r'\d+', 'N', w), []).append(e)
    for w, es in sorted(reasons.items()):
        print('  skipped (%s): %d' % (w, len(es)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
