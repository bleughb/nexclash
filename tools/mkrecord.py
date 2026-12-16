"""mkrecord.py SPEC.json REFERENCE_DIR [--stamp] [--played-by machine|unconfirmed]: write a new game's evidence record in
one go. `mkrecord.py --example [SLUG]` prints a complete SPEC to copy and fill (EXAMPLE below). --played-by labels every recording of the spec (absent = human; nexclash/records.py grade).
The generated views (STATUS.md, docs/VERIFICATION.md, docs/profiles/verified.json) are left alone, as a trial must not
change them (stage B2): --views regenerates them (a maintainer).

Stages the inputs into REFERENCE_DIR/<name>/ (copied, MD5s taken from the copies), writes docs/records/<name>.json with
the outputs a real rebuild gives, adds the techniques / results / feasibility blocks doccheck asks for, gives
games/<doc> its `Techniques:` line and a `## Friction` skeleton when it has none; --stamp then
runs `selftest.py --game <name> --verify --stamp`. Fill the Friction lines and the feasibility evidence before the PR.

SPEC (JSON):
  name, game, doc, engine               record identity (order: optional, leave it out; a maintainer may set one)
  snapshot: [path, note]                the .z80 the record builds from
  recordings: [[path, staged name, role], ...]
  pok: [path, note]                     optional: the checked cheats
  outputs: {kind: file}                 e.g. {"plain": "<name>.nex", "sprites": "<name>_sprites.nex"}
  data: [...], shared_data: [...]       files the build reads (profile, asm; asm/lib files used)
  minutes, verify_note                  verify cost and what auto checks
  status: {title, engine_col, build, software, hardware, next}
  techniques: [[application, card id, revision, target], ...]
  result: {application, check, scope, evidence}       the main result (build = the sprite output's MD5)
  feasibility: {pacing, dependencies, decision, next_experiment}   (tools/templates/feasibility.json)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# A complete SPEC for a made-up game `zed`: every field mkrecord reads. Paths are the user's own files, outside the checkout.
EXAMPLE = {
    'name': 'zed', 'game': 'Zed (48K)', 'doc': 'zed.md', 'engine': 'zed',
    'snapshot': ['YOUR_FOLDER/Zed.z80', 'the user\'s snapshot, as given to the runner (init --snapshot)'],
    'recordings': [['YOUR_FOLDER/zed_play.rzx', 'zed.rzx', 'verify: one play through two rooms']],
    'outputs': {'plain': 'zed.nex', 'sprites': 'zed_sprites.nex'},
    'data': ['asm/zed_hooks.asm', 'docs/profiles/zed.json', 'docs/sites/zed.json'],
    'shared_data': [],
    'minutes': 4, 'verify_note': 'auto: the replay with registers and RAM at every hook run; the sprite layer against the plotter model',
    'status': {'title': 'Zed (48K)', 'engine_col': 'zed (zed.md)',
               'build': 'zed_sprites.nex (the figures as sprites in front of the unchanged screen)',
               'software': 'Verified against the recording', 'hardware': 'Not tested.', 'next': 'A hardware round.'},
    'techniques': [['zed.figures', 'patch.pixel-ownership', 1, 'the figure plotter: each figure a sprite, its pixels owned']],
    'result': {'application': 'zed.figures', 'check': 'the sprite layer against the plotter model at every plot',
               'scope': 'the recording', 'evidence': 'games/zed.md#results'},
    'feasibility': {'pacing': {'evidence': ['games/zed.md#pacing-measurement'], 'coverage': 'the recording, every frame',
                               'result': 'one update per frame, the hook adds under 3 percent'},
                    'dependencies': {'evidence': ['games/zed.md#dependency-investigation'], 'coverage': 'every plotter caller',
                                     'result': 'nothing reads the screen back'},
                    'decision': 'sprites over the unchanged screen', 'next_experiment': 'hardware: the figures show, exit 0'},
}


def example(slug='zed'):
    """EXAMPLE with the made-up name replaced by SLUG, as JSON text."""
    return json.dumps(EXAMPLE, indent=1).replace('zed', slug).replace('Zed', slug.replace('_', ' ').title())


def md5(p):
    return hashlib.md5(open(p, 'rb').read()).hexdigest()


def stage(spec, ref):
    n = spec['name']
    d = os.path.join(ref, n)
    os.makedirs(d, exist_ok=True)
    shutil.copy(spec['snapshot'][0], os.path.join(d, n + '.z80'))
    snap = {'name': n + '.z80', 'md5': md5(os.path.join(d, n + '.z80')), 'path': '%s/%s.z80' % (n, n),
            'note': spec['snapshot'][1]}
    recs = []
    for src, name, role in spec.get('recordings', []):
        shutil.copy(src, os.path.join(d, name))
        recs.append({'name': name, 'md5': md5(os.path.join(d, name)), 'path': '%s/%s' % (n, name), 'role': role})
    if spec.get('pok'):
        shutil.copy(spec['pok'][0], os.path.join(d, n + '.pok'))
        recs.append({'name': n + '.pok', 'md5': md5(os.path.join(d, n + '.pok')), 'path': '%s/%s.pok' % (n, n),
                     'note': spec['pok'][1]})
    return snap, recs


def record(spec, snap, recs):
    return {'name': spec['name'], **({'order': spec['order']} if spec.get('order') is not None else {}),
            'game': spec['game'], 'doc': spec['doc'], 'engine': spec['engine'], 'reference': spec['name'],
            'inputs': {'snapshot': snap, 'recordings': recs},
            'modules': [spec['engine']], 'own_modules': [spec['engine']],
            'data': spec['data'], 'shared_data': spec.get('shared_data', []),
            'rebuild': {'args': ['--no-record'], 'rzx': [], 'decisions': None},
            'verify': {'args': ['--no-record'], 'rzx': [r[1] for r in spec.get('recordings', [])], 'auto_record': False,
                       'minutes': spec['minutes'], 'note': spec['verify_note']},
            'outputs': {k: {'file': f, 'md5': '0' * 32} for k, f in spec['outputs'].items()},
            'repro': [], 'status': spec['status'], 'checks': ['asm2profile:' + spec.get('profile', spec['engine'])],
            'techniques': [{'application': a, 'id': i, 'revision': v, 'target': t, 'phases': []}
                           for a, i, v, t in spec.get('techniques', [])],
            'feasibility': spec['feasibility']}


def notes(spec):
    """games/<doc>: the Techniques line (doccheck) and Friction / Lesson use skeletons (learncheck), when missing."""
    p = os.path.join(ROOT, 'games', spec['doc'])
    if not os.path.exists(p):
        return
    t = open(p, encoding='utf-8').read()
    ids = ', '.join('`%s`' % x[1] for x in spec.get('techniques', []))
    if ids and not re.search(r'^Techniques: ', t, re.M):
        t = t.replace('\n## ', '\nTechniques: %s\n\n## ' % ids, 1)
    if '## Friction' not in t:
        t = t.rstrip('\n') + ('\n\n## Friction\n- reuse: [local: FILL IN]\n- retries: [local: FILL IN]\n'
                              '- environment: [local: FILL IN]\n- hand-rolled: [none: FILL IN]\n- scratch: [none: FILL IN]\n')
    if '## Lesson use' not in t:                            # docs/LEARNING.md 5: the shared lessons read
        t = t.rstrip('\n') + '\n\n## Lesson use\n- [none: FILL IN, or per lesson read: lesson.<id>: used | helped | no help: why]\n'
    open(p, 'w', encoding='utf-8').write(t)


def main(argv):
    if argv[:1] == ['--example']:
        print(example(argv[1] if len(argv) > 1 else 'zed'))
        return 0
    spec = json.load(open(argv[0]))
    ref = os.path.abspath(argv[1])
    py = sys.executable
    snap, recs = stage(spec, ref)
    if '--played-by' in argv:                   # who played the spec's recordings (nexclash/records.py grade)
        sys.path.insert(0, ROOT)
        from nexclash.records import PLAYED_BY
        k = argv.index('--played-by') + 1
        who = argv[k] if k < len(argv) else ''
        if who not in PLAYED_BY:
            sys.exit('--played-by: one of %s' % ' / '.join(PLAYED_BY))
        names = {x[1] for x in spec.get('recordings', [])}
        for x in recs:
            if x['name'] in names and who != 'human':       # absent = human
                x['played_by'] = who
    rec = record(spec, snap, recs)
    p = os.path.join(ROOT, 'docs', 'records', spec['name'] + '.json')
    json.dump(rec, open(p, 'w'), indent=1)
    if '--views' in argv:
        subprocess.run([py, '-m', 'nexclash.records', 'views'], cwd=ROOT, capture_output=True, text=True)
    out = subprocess.run([py, 'selftest.py', ref, '--game', spec['name']], cwd=ROOT, capture_output=True,
                         text=True).stdout       # the caller's environment: selftest's own access rules apply
    seeded = re.compile(r'FAIL %s rebuild (\S+) \(got ([0-9a-f]{32})\)' % re.escape(spec['name']))
    got = dict(seeded.findall(out))
    other = [l for l in out.splitlines() if l.startswith('FAIL') and not seeded.match(l)]
    missing = [f for f in spec['outputs'].values() if f not in got]
    if other or missing:                         # only the seeded checksum mismatches are expected: a build,
        sys.exit('the rebuild failed (no record written past the inputs):\n%s%s' % (   # boot or NEXLOAD failure stops here
            '\n'.join(other)[:3000], '\nno output for %s' % missing if missing else ''))
    for k, f in spec['outputs'].items():
        rec['outputs'][k]['md5'] = got[f]
    if spec.get('result'):
        sprites = rec['outputs'].get('sprites', next(iter(rec['outputs'].values())))['md5'][:8]
        rec['results'] = [dict(spec['result'], status='pass', build=sprites)]
    json.dump(rec, open(p, 'w'), indent=1)
    notes(spec)
    if '--views' in argv:
        subprocess.run([py, '-m', 'nexclash.records', 'views'], cwd=ROOT, capture_output=True, text=True)
    print('wrote %s; outputs %s' % (os.path.relpath(p, ROOT), {k: v['md5'][:8] for k, v in rec['outputs'].items()}))
    if '--views' not in argv:
        print('the generated views were not touched (a maintainer runs `python -m nexclash.records views`, or add --views)')
    if '--stamp' in argv:
        r = subprocess.run([py, 'selftest.py', ref, '--game', spec['name'], '--verify', '--stamp'], cwd=ROOT,
                           capture_output=True, text=True)
        keep = ('FAIL', 'stamped', 'SELFTEST', 'INCOMPLETE', 'SKIPPED', 'WARNING')
        print('\n'.join(l for l in r.stdout.splitlines() if l.startswith(keep)))
        if r.returncode:                         # 2 = incomplete (a game skipped, nothing stamped): not a verification
            print('selftest exited %d: the record is NOT verified' % r.returncode)
        return r.returncode
    return 0


if __name__ == '__main__':
    if len(sys.argv) < 3 and sys.argv[1:2] != ['--example']:
        sys.exit(__doc__)
    sys.exit(main(sys.argv[1:]))
