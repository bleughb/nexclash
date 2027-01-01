"""mkrecord.py SPEC.json REFERENCE_DIR [--stamp] [--views] [--played-by machine|unconfirmed]: write a new game's evidence record in
one go. `mkrecord.py --example [SLUG]` prints a complete SPEC to copy and fill (EXAMPLE below). --played-by labels every recording of the spec (absent = human, but `unconfirmed` for one the toolkit's own recorder wrote; nexclash/records.py grade).
The generated views (STATUS.md, docs/VERIFICATION.md, docs/profiles/verified.json) are left alone, as a trial must not
change them (stage B2): --views regenerates them after the final record. Stale views never stop the rebuild here; selftest
fails on them until `python -m nexclash.records views` runs (after mkrecord). A failed rebuild puts the previous record back
(never a record with zeroed output checksums). Files keep their line endings. A record that exists keeps every field the
SPEC does not set (carry(): `rom_paths_known`, `pin`, stamps, technique entries the SPEC does not list).

Stages the inputs into REFERENCE_DIR/<name>/ (copied, MD5s taken from the copies), writes docs/records/<name>.json with
the outputs a real rebuild gives, adds the techniques / results / feasibility blocks doccheck asks for, gives
games/<doc> its `Techniques:` line and a `## Friction` skeleton when it has none; --stamp then
runs `selftest.py --game <name> --verify --stamp`. Fill the Friction lines and the feasibility evidence before the PR.

SPEC (JSON):
  name, game, doc, engine               record identity (order: optional, leave it out; a maintainer may set one)
  snapshot: [path, note]                the .z80 the record builds from
  recordings: [[path, staged name, role], ...]
  pok: [path, note]                     optional: the checked cheats
  tapes: [{"set": label, "files": [[path, staged name], ...]}]   optional: a game built from its tape files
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
import stat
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


def put(src, dst):
    """Copy the bytes only (shutil.copy kept a read-only bit, and the next run could not overwrite the staged copy)."""
    if os.path.exists(dst):
        os.chmod(dst, stat.S_IREAD | stat.S_IWRITE)
    shutil.copyfile(src, dst)


def stage(spec, ref):
    n = spec['name']
    d = os.path.join(ref, n)
    os.makedirs(d, exist_ok=True)
    put(spec['snapshot'][0], os.path.join(d, n + '.z80'))
    snap = {'name': n + '.z80', 'md5': md5(os.path.join(d, n + '.z80')), 'path': '%s/%s.z80' % (n, n),
            'note': spec['snapshot'][1]}
    recs = []
    for src, name, role in spec.get('recordings', []):
        put(src, os.path.join(d, name))
        recs.append({'name': name, 'md5': md5(os.path.join(d, name)), 'path': '%s/%s' % (n, name), 'role': role})
    if spec.get('pok'):
        put(spec['pok'][0], os.path.join(d, n + '.pok'))
        recs.append({'name': n + '.pok', 'md5': md5(os.path.join(d, n + '.pok')), 'path': '%s/%s.pok' % (n, n),
                     'note': spec['pok'][1]})
    return snap, recs


def stage_tapes(spec, ref):
    """The SPEC's tape sets, copied like the other inputs -> the record's inputs.tapes (nexclash/tapeset.py), [] without."""
    n, out = spec['name'], []
    d = os.path.join(ref, n)
    for t in spec.get('tapes', []):
        files = []
        for src, name in t['files']:
            put(src, os.path.join(d, name))
            files.append({'name': name, 'md5': md5(os.path.join(d, name)), 'path': '%s/%s' % (n, name)})
        out.append({'set': t['set'], 'files': files})
    return out


def credit(recs, folder, prior):
    """Nobody said who played (no --played-by): a recording this toolkit's own recorder wrote is never a person's by default. It
    is labelled `unconfirmed`, unless the record had it already (same MD5: its label, or none, stays). -> the names labelled"""
    sys.path.insert(0, ROOT)
    from nexclash.rzx import creator
    had = {x.get('md5'): x for x in ((prior or {}).get('inputs') or {}).get('recordings') or []}
    out = []
    for x in recs:
        if x['md5'] in had:
            x.update({k: had[x['md5']][k] for k in ('played_by', 'machine_run') if k in had[x['md5']]})
        elif x['name'].lower().endswith('.rzx') and creator(os.path.join(folder, x['name'])) == 'nexclash':
            x['played_by'] = 'unconfirmed'
            out.append(x['name'])
    return out


def record(spec, snap, recs):
    return {'name': spec['name'], **({'order': spec['order']} if spec.get('order') is not None else {}), **({'plain_rom': spec['plain_rom']} if spec.get('plain_rom') else {}),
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
            **({} if spec.get('alpha') else {'feasibility': spec['feasibility']})}         # an alpha has it open (nexclash/alpha.py)


def carry(old, new):
    """NEW (record() from the SPEC) with what the OLD record holds that the SPEC does not set: every top-level field
    record() does not write (`rom_paths_known`, `pin`, `rework`, `finish_proof`, stamps, ...), technique entries for an
    (application, id) the SPEC does not list, `checks` the SPEC does not name, and results for other applications.
    A rerun of mkrecord never drops a field a later step added by hand (ant_attack, mikie B2). -> the merged record"""
    if not old:
        return new
    out = dict(new)
    for k, v in old.items():
        if k not in out:
            out[k] = v
    if old.get('inputs'):                                  # tapes, assets ...: inputs the SPEC does not name stay
        out['inputs'] = dict(old['inputs'], **new.get('inputs', {}))
    have = {(t.get('application'), t.get('id')) for t in new.get('techniques', [])}
    out['techniques'] = new.get('techniques', []) + [t for t in old.get('techniques', [])
                                                     if (t.get('application'), t.get('id')) not in have]
    out['checks'] = new.get('checks', []) + [c for c in old.get('checks', []) if c not in new.get('checks', [])]
    return out


def keep_results(old, results):
    """The new main result first, then the old record's results for any other application."""
    apps = {r.get('application') for r in results}
    return results + [r for r in (old or {}).get('results', []) if r.get('application') not in apps]


def write_text(p, text):
    """Write text with the line endings the file has (a new file: LF), and only when it changed. -> True if written."""
    try:
        old = open(p, encoding='utf-8', newline='').read()
    except OSError:
        old = None
    nl = '\r\n' if old and '\r\n' in old else '\n'
    text = text.replace('\r\n', '\n').replace('\n', nl)
    if text == old:
        return False
    with open(p, 'w', encoding='utf-8', newline='') as f:
        f.write(text)
    return True


def write_json(p, obj):
    return write_text(p, json.dumps(obj, indent=1))


def notes(spec):
    """games/<doc>: the Techniques line (doccheck) and Friction / Lesson use skeletons (learncheck), when missing."""
    p = os.path.join(ROOT, 'games', spec['doc'])
    if not os.path.exists(p):
        return
    t = open(p, encoding='utf-8', newline='').read().replace('\r\n', '\n')
    ids = ', '.join('`%s`' % x[1] for x in spec.get('techniques', []))
    if ids and not re.search(r'^Techniques: ', t, re.M):
        t = t.replace('\n## ', '\nTechniques: %s\n\n## ' % ids, 1)
    if '## Friction' not in t:
        t = t.rstrip('\n') + ('\n\n## Friction\n- reuse: [local: FILL IN]\n- retries: [local: FILL IN]\n'
                              '- environment: [local: FILL IN]\n- hand-rolled: [none: FILL IN]\n- scratch: [none: FILL IN]\n')
    if '## Lesson use' not in t:                            # docs/LEARNING.md 5: the shared lessons read
        t = t.rstrip('\n') + '\n\n## Lesson use\n- [none: FILL IN, or per lesson read: lesson.<id>: used | helped | no help: why]\n'
    write_text(p, t)


STALE_VIEW = re.compile(r'FAIL \S+ is out of date: run `python -m nexclash\.records views`')


def main(argv, run=subprocess.run):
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
    p = os.path.join(ROOT, 'docs', 'records', spec['name'] + '.json')
    before = open(p, 'rb').read() if os.path.exists(p) else None
    try:
        prior = json.loads(before) if before else None
    except ValueError:
        prior = None
    if '--played-by' not in argv:
        new = credit(recs, os.path.join(ref, spec['name']), prior)
        if new:
            print('NOTE: %s written by the toolkit\'s recorder and nobody said who played: labelled `unconfirmed` '
                  '(--played-by human | machine says it)' % ', '.join(new))
    sys.path[:0] = [x for x in (ROOT, os.path.dirname(os.path.abspath(__file__))) if x not in sys.path]
    import marks
    new = record(spec, snap, recs)
    tapes = stage_tapes(spec, ref)
    if tapes:
        new['inputs']['tapes'] = tapes
    rec = carry(prior, new)    # before the rebuild: a carried `pin` or `rework` can change the build
    write_json(p, rec)                           # zeroed checksums for one rebuild only: put back below if it fails
    source = marks.source_digest(rec, ROOT)      # before the build: an edit while it runs is not this build's
    out = run([py, 'selftest.py', ref, '--game', spec['name']], cwd=ROOT, capture_output=True,
              text=True).stdout       # the caller's environment: selftest's own access rules apply
    seeded = re.compile(r'FAIL %s rebuild (\S+) \(got ([0-9a-f]{32})\)' % re.escape(spec['name']))
    got = dict(seeded.findall(out))
    other = [l for l in out.splitlines() if l.startswith('FAIL') and not seeded.match(l) and not STALE_VIEW.match(l)]
    missing = [f for f in spec['outputs'].values() if f not in got]
    if other or missing:                         # only the seeded checksum mismatches are expected: a build,
        if before is None:                       # boot or NEXLOAD failure stops here, and no zeroed record stays
            os.remove(p)
        else:
            open(p, 'wb').write(before)
        sys.exit('the rebuild failed (%s):\n%s%s' % (
            'the record was put back as it was' if before else 'no record written',
            '\n'.join(other)[:3000], '\nno output for %s' % missing if missing else ''))
    for k, f in spec['outputs'].items():
        rec['outputs'][k]['md5'] = got[f]
    mark, speed = rec.pop('mark', None), rec.pop('speed', None)
    rec['built_from'] = dict(marks.built_from(rec, ROOT), sources=source)      # what a board result is tied to (tools/marks.py)
    if speed is not None:
        rec['speed'] = speed                     # of another build now: every view says "not measured"
    if mark is not None:
        rec['mark'] = mark                       # the last field (marks.save)
    if spec.get('result'):
        sprites = rec['outputs'].get('sprites', next(iter(rec['outputs'].values())))['md5'][:8]
        rec['results'] = keep_results(prior, [dict(spec['result'], status='pass', build=sprites)])
    write_json(p, rec)
    notes(spec)
    print('wrote %s; outputs %s' % (os.path.relpath(p, ROOT), {k: v['md5'][:8] for k, v in rec['outputs'].items()}))
    if '--views' in argv:                        # after the final record: selftest checks the views against the records
        r = run([py, '-m', 'nexclash.records', 'views'], cwd=ROOT, capture_output=True, text=True)
        print('the generated views were made again%s; commit your record, not the views (a maintainer makes them)' % (
            '' if not r.returncode else ' (FAILED: %s)' % (r.stdout + r.stderr).strip()[-300:]))
    else:
        print('the generated views were not touched: next `python -m nexclash.records views` (selftest fails until then; '
              'commit your record, not the views)')
    if '--stamp' in argv:
        r = run([py, 'selftest.py', ref, '--game', spec['name'], '--verify', '--stamp'], cwd=ROOT,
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
