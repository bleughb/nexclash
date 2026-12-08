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
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from nexclash import sitetable as ST        # noqa: E402

OUT = 'derived'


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
    rp = os.path.join(root, 'docs', 'records', engine + '.json')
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
            if len(data) + len(b) > MAX_WINDOW or a + len(b) > 0x10000 or (bank is not None and (a & 0x3FFF) + len(b) > 0x4000):
                break
            data += b
            mask += _mask(b)
            a += len(b)
            n += 1
        if sum(1 for i in range(0, len(mask), 2) if mask[i:i + 2] != '00') < ST.MIN_SITE_BYTES:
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
        if machine == '128K' and addr >= 0xC000:
            continue                                       # the bank is not recorded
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
    if eff < ST.MIN_TABLE_BYTES:
        return None, 'too few proven bytes (%d)' % eff
    sites.sort(key=lambda s: s['addr'])
    t = {'game': (prof.get('game') or (kb or {}).get('title') or engine), 'machine': machine, 'edition_of': None,
         'derived': 'from docs/profiles/%s.json signature, docs/kb/games/%s.json%s; reference only, no build dependency'
                    % (engine, engine, ' and the reference snapshot' if snap is not None else ''),
         'sites': sites}
    probs = ST.Table(t).problems()
    return (None, 'invalid: ' + '; '.join(probs)) if probs else (t, '')


def generate(root=ROOT, ref=None):
    """-> ({engine: table}, {engine: reason skipped}) for every engine of nexclash/engines.py."""
    src = open(os.path.join(root, 'nexclash', 'engines.py'), encoding='utf-8').read()
    engines = sorted(set(re.findall(r"^\s*\('(\w+)',\s*'is_", src, re.M)))
    gf = json.load(open(os.path.join(root, 'docs', 'sites', 'grandfathered.json'), encoding='utf-8'))['engines']
    made, skipped = {}, {}
    for e in engines:
        if e not in gf or os.path.exists(os.path.join(root, 'docs', 'sites', e + '.json')):
            skipped[e] = 'has its own sites table' if e not in gf else 'has a real table'
            continue
        pp, kp = (os.path.join(root, 'docs', d, e + '.json') for d in ('profiles', 'kb/games'))
        prof = json.load(open(pp, encoding='utf-8')) if os.path.exists(pp) else None
        kb = json.load(open(kp, encoding='utf-8')) if os.path.exists(kp) else None
        if not isinstance(prof, dict):
            prof = {}
        snap, _ = load_reference_snapshot(root, ref, e)
        if snap is not None and snap.machine not in ('48K', '128K'):
            snap = None
        t, why = table_for(e, prof, kb, snap)
        if t:
            made[e] = t
        else:
            skipped[e] = why
    return made, skipped


def text(table):
    return json.dumps(table, indent=1, sort_keys=False) + '\n'


def selfcheck(root=ROOT, ref=None):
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
    for e in have:
        try:
            t = ST.load_any(e)
            if t.problems():
                bad.append('gen_sites: %s: %s' % (e, t.problems()[0]))
            if e not in gf:
                bad.append('gen_sites: %s is not a grandfathered engine' % e)
            pp = os.path.join(root, 'docs', 'profiles', e + '.json')
            prof = json.load(open(pp, encoding='utf-8')) if os.path.exists(pp) else {}
            sigs = {('0x%04X' % x, h) for x, h in signatures(prof)}
            bad += ['gen_sites: %s %s is not in the profile' % (e, s['name']) for s in t.data['sites']
                    if s.get('note', '').startswith('profile signature') and (s['addr'], s['bytes']) not in sigs]
            bad += ['gen_sites: %s %s: window over %d bytes' % (e, s['name'], MAX_WINDOW) for s in t.data['sites']
                    if not s.get('note', '').startswith('profile signature') and len(s['bytes']) > 2 * MAX_WINDOW]
        except (OSError, ValueError, KeyError) as x:
            bad.append('gen_sites: %s does not load: %s' % (e, x))
    if ref:                         # the games whose snapshot the folder holds (a partial folder checks fewer)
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


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    ref = None
    if '--reference' in a and a.index('--reference') + 1 < len(a):
        i = a.index('--reference')
        ref = os.path.abspath(a[i + 1])
        del a[i:i + 2]
    if a == ['--selfcheck']:
        bad = selfcheck(ROOT, ref)
        print(chr(10).join(bad) or 'gen_sites selfcheck: OK')
        return 3 if bad else 0
    made, skipped = generate(ROOT, ref)
    d = os.path.join(ROOT, 'docs', 'sites', OUT)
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
    extra = [f for f in sorted(os.listdir(d)) if os.path.isdir(d) and f[:-5] not in made] if os.path.isdir(d) else []
    if a == ['--check']:
        extra and print('not generated any more: ' + ', '.join(extra))
        stale and print('stale: ' + ', '.join(stale))
        return 3 if stale or extra else 0
    for f in extra:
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
