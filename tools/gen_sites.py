"""Derived sites tables for existing engines (docs/SITES.md): `python tools/gen_sites.py [--check]`.

Writes docs/sites/derived/<engine>.json from data already in the repository and from nothing else:
  - the engine's profile (docs/profiles/<engine>.json) `signature`: its address(es) and the bytes the detector
    compares - the only place the repository holds game bytes (a kb fingerprint is a hash, no bytes);
  - the kb entry (docs/kb/games/<engine>.json): the machine type, and the role of a routine at a signature address.
A derived table is reference data for `python -m nexclash.sites check|list`: it is NOT a dependency of the game and
the engine stays grandfathered. A signature that cannot be proven a site (machine unknown, a 128K address at 0xC000+
whose bank is not recorded, fewer than 4 bytes) is left out; a table that would hold fewer than 16 bytes is not made.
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


def table_for(engine, prof, kb):
    """-> (table dict or None, reason when None)."""
    machine = (kb or {}).get('machine') or (prof or {}).get('machine')
    if machine not in ('48K', '128K'):
        return None, 'machine unknown'
    roles = {r.get('routine'): r.get('role') for r in (kb or {}).get('routines', [])}
    sites, seen = [], set()
    for addr, h in signatures(prof):
        if len(h) < 2 * ST.MIN_SITE_BYTES or addr + len(h) // 2 > 0x10000 or addr in seen:
            continue
        if machine == '128K' and addr >= 0xC000:
            continue                                       # the bank is not recorded
        seen.add(addr)
        plot = prof.get('plotter')
        proved = roles.get(addr) == 'plotter' and isinstance(plot, int) and plot == addr
        sites.append({'name': 'plotter.entry' if proved and 'plotter.entry' not in {s['name'] for s in sites}
                      else 'local.sig_%04x' % addr,
                      'addr': '0x%04X' % addr, 'bytes': h,
                      'note': 'profile signature' + (' (a plotter routine in the kb)' if proved else '')})
    if sum(len(s['bytes']) // 2 for s in sites) < ST.MIN_TABLE_BYTES:
        return None, 'signature too short (%d bytes)' % sum(len(s['bytes']) // 2 for s in sites)
    sites.sort(key=lambda s: s['addr'])
    t = {'game': (prof.get('game') or (kb or {}).get('title') or engine), 'machine': machine, 'edition_of': None,
         'derived': 'from docs/profiles/%s.json signature and docs/kb/games/%s.json; reference only, no build dependency'
                    % (engine, engine),
         'sites': sites}
    probs = ST.Table(t).problems()
    return (None, 'invalid: ' + '; '.join(probs)) if probs else (t, '')


def generate(root=ROOT):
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
            skipped[e] = 'no profile'
            continue
        t, why = table_for(e, prof, kb)
        if t:
            made[e] = t
        else:
            skipped[e] = why
    return made, skipped


def text(table):
    return json.dumps(table, indent=1, sort_keys=False) + '\n'


def selfcheck(root=ROOT):
    """-> failures: the generator is deterministic, every derived table in the repository is what it gives now, loads
    through sitetable.load_any, passes validation, and is no dependency of any record."""
    from nexclash import records as R
    bad = []
    a, b = generate(root), generate(root)
    if [(e, text(t)) for e, t in a[0].items()] != [(e, text(t)) for e, t in b[0].items()] or a[1] != b[1]:
        bad.append('gen_sites: two runs differ')
    d = os.path.join(root, 'docs', 'sites', OUT)
    have = sorted(f[:-5] for f in os.listdir(d)) if os.path.isdir(d) else []
    if have != sorted(a[0]):
        bad.append('gen_sites: docs/sites/derived is stale (run tools/gen_sites.py): %s' % sorted(set(have) ^ set(a[0]))[:5])
    for e in have:
        try:
            t = ST.load_any(e)
            if t.problems():
                bad.append('gen_sites: %s: %s' % (e, t.problems()[0]))
            if open(os.path.join(d, e + '.json'), encoding='utf-8', newline='').read() != text(a[0].get(e, {})):
                bad.append('gen_sites: %s differs from the generator' % e)
        except (OSError, ValueError, KeyError) as x:
            bad.append('gen_sites: %s does not load: %s' % (e, x))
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
    a = sys.argv[1:] if argv is None else argv
    if a == ['--selfcheck']:
        bad = selfcheck()
        print(chr(10).join(bad) or 'gen_sites selfcheck: OK')
        return 3 if bad else 0
    made, skipped = generate()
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
