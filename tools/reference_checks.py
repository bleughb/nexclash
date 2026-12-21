"""Reference pack, importer, run journal and own-files checks. Made-up bytes and names only; no game data."""
import contextlib
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import types
import unittest
import warnings
from unittest.mock import patch
import zipfile

from tools.failure_checks import repository, md5
from nexclash import userflow as u, knowledge_page as KP, reference_pack as RP

sys.path.insert(0, str(Path(__file__).resolve().parent))
import import_reference as IR  # noqa: E402
import merge_contribution as MC  # noqa: E402
import runner  # noqa: E402

NOTES = ('# Example\n\n## Lessons\n- [none: fixture] failed: -\n- [none: fixture] worked: -\n')
BYTES = {'example/example.z80': b'made-up snapshot bytes', 'example/play.rzx': b'RZX!made-up recording bytes',
         'example/tapes/side.tap': b'made-up tape bytes', 'example/art/sheet.png': b'\x89PNG\r\n\x1a\nmade-up asset bytes'}


def record(extra_missing=False):
    e = lambda p, **k: dict({'name': p.rsplit('/', 1)[-1], 'path': p, 'md5': md5(BYTES[p])}, **k)
    rec = {'name': 'example', 'reference': 'example', 'inputs': {
        'snapshot': e('example/example.z80'),
        'recordings': [e('example/play.rzx', role='the scripted play')],
        'tapes': [{'set': 'A', 'files': [e('example/tapes/side.tap')]}],
        'assets': [e('example/art/sheet.png')]}}
    if extra_missing:
        rec['inputs']['recordings'].append({'name': 'gone.rzx', 'path': 'example/gone.rzx', 'md5': md5(b'gone')})
    return rec


def setup(root, ref, rec=None):
    (root/'docs/records').mkdir(parents=True, exist_ok=True)
    (root/'docs/records/example.json').write_text(json.dumps(rec or record()))
    (root/'games').mkdir(exist_ok=True)
    (root/'games/example.md').write_text(NOTES)
    (root/'nexclash/example.py').write_bytes(b'engine')
    for p, data in BYTES.items():
        (ref/p).parent.mkdir(parents=True, exist_ok=True)
        (ref/p).write_bytes(data)


def contribute(root, ref, **kw):
    a = types.SimpleNamespace(base=None, output=str(root.parent/'c.zip'), name='example', note='', report=[], exclude=None, **kw)
    out = io.StringIO()
    with patch.object(u, 'ROOT', str(root)), patch.object(u, 'MANIFEST', str(root/'MANIFEST.json')), \
         patch.object(u, 'CONTRIB', str(root/'none.json')), patch.dict(os.environ, {'NEXCLASH_REFERENCE': str(ref)}), \
         redirect_stdout(out):
        rc = u.cmd_contribute(a)
    return rc, out.getvalue()


def toolkit_zip(path, game='example'):
    """A stand-in for the first zip; the same bytes every time, so its MD5 is a constant."""
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr(zipfile.ZipInfo('CONTRIBUTION.json', (2026, 1, 1, 0, 0, 0)), json.dumps({'game': game}))
    return str(path)


def pack(path, files=None, manifest=None, extra=None, rec=None):
    """A reference pack, honest by default; every planted fault is one argument."""
    rec = rec or record()
    files = BYTES if files is None else files
    m = {'schema': 1, 'game': 'example', 'reference': 'example', 'toolkit_zip': 'c.zip', 'toolkit_zip_md5': md5(Path(toolkit_zip(Path(path).parent/'first.zip')).read_bytes()),
         'files': [{'role': 'x', 'name': p.rsplit('/', 1)[-1], 'path': p, 'size': len(d), 'md5': md5(rec_bytes(p, d))} for p, d in files.items()]}
    m.update(manifest or {})
    with warnings.catch_warnings(), zipfile.ZipFile(path, 'w') as z:
        warnings.simplefilter('ignore')
        z.writestr(RP.MANIFEST, json.dumps(m))
        for p, d in files.items():
            z.writestr('files/' + p, d)
        for name, d in (extra or []):
            z.writestr(name, d)
    return Path(path)


def rec_bytes(p, d):
    return d


def refuse(case, zpath, root, into, **kw):
    with zipfile.ZipFile(zpath) as z:
        case.assertRaises(ValueError, IR.plan, z, str(root), str(into), **kw)


class ReferenceChecks(unittest.TestCase):
    def test_second_zip_only_with_reference_and_holds_exactly_the_inputs(self):
        with repository() as (root, git):
            ref = root.parent/'ref'
            setup(root, ref)
            rc, text = contribute(root, ref)
            self.assertEqual(rc, 0, text)
            second = Path(RP.pack_name(str(root.parent/'c.zip')))
            self.assertFalse(second.exists())
            self.assertNotIn('GAME FILES', text)
            rc, text = contribute(root, ref, reference=True)
            self.assertEqual(rc, 0, text)
            self.assertTrue(second.exists())
            self.assertIn('CONTAINS GAME FILES', text)
            self.assertIn('Do NOT attach it to a public pull request or issue', text)
            self.assertIn('maintainer privately', text)
            with zipfile.ZipFile(second) as z:
                names = z.namelist()
                m = json.loads(z.read(RP.MANIFEST))
                self.assertEqual(sorted(names), sorted([RP.MANIFEST] + ['files/' + p for p in BYTES]))
                for p, d in BYTES.items():
                    self.assertEqual(z.read('files/' + p), d)
            self.assertEqual(m['game'], 'example')
            self.assertEqual(m['toolkit_zip_md5'], hashlib.md5((root.parent/'c.zip').read_bytes()).hexdigest())
            self.assertEqual({f['path'] for f in m['files']}, set(BYTES))
            self.assertTrue(all(f['size'] and len(f['md5']) == 32 and f['role'] for f in m['files']))
            with zipfile.ZipFile(root.parent/'c.zip') as z:          # the first zip holds no game data
                self.assertFalse([n for n in z.namelist() if n.lower().endswith(u.GAME_DATA)], z.namelist())
                blob = b''.join(z.read(n) for n in z.namelist())
            for d in BYTES.values():
                self.assertNotIn(d, blob)

    def test_pack_leaves_out_missing_or_wrong_files_and_needs_a_record(self):
        with repository() as (root, git):
            ref = root.parent/'ref'
            setup(root, ref, record(extra_missing=True))
            (ref/'example/play.rzx').write_bytes(b'a different recording')
            rc, text = contribute(root, ref, reference=True)
            self.assertEqual(rc, 0, text)
            self.assertIn('left out: example/play.rzx (found but its MD5', text)
            self.assertIn('left out: example/gone.rzx (not found', text)
            with zipfile.ZipFile(RP.pack_name(str(root.parent/'c.zip'))) as z:
                self.assertNotIn('files/example/play.rzx', z.namelist())
        with repository() as (root, git):
            setup(root, root.parent/'ref')
            (root/'docs/records/example.json').unlink()
            rc, text = contribute(root, root.parent/'ref', reference=True)
            self.assertIn('no record docs/records/example.json', text)

    def test_importer_applies_a_good_pack_and_refuses_each_bad_one(self):
        with repository() as (root, git):
            setup(root, root.parent/'ref')
            into = root.parent/'into'; into.mkdir()
            recs = root.parent/'recs'; recs.mkdir()               # recordings: never under the reference folder
            good = pack(root.parent/'good.zip')
            with zipfile.ZipFile(good) as z:                            # dry run writes nothing
                _, out = IR.plan(z, str(root), str(into))
            self.assertEqual(len(out), 4)
            self.assertFalse(any(into.rglob('*.*')))
            tk = str(root.parent/'first.zip')
            with patch.object(IR, 'ROOT', str(root)):
                with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    IR.main([str(good), '--into', str(into)])               # --toolkit-zip is required
                self.assertEqual(IR.main([str(good), '--into', str(into), '--toolkit-zip', tk]), 0)
                self.assertFalse(any(into.rglob('*.*')))
                with redirect_stdout(io.StringIO()) as shown:
                    self.assertEqual(IR.main([str(good), '--into', str(into), '--toolkit-zip', toolkit_zip(root.parent/'other.zip', 'other')]), 1)
                self.assertIn('not the toolkit zip this pack belongs to', shown.getvalue())   # a different first zip: its MD5 differs
                with patch.dict(os.environ):
                    os.environ.pop('NEXCLASH_RECORDINGS', None)
                    with redirect_stdout(io.StringIO()) as shown:
                        self.assertEqual(IR.main([str(good), '--into', str(into), '--toolkit-zip', tk]), 0)
                    self.assertIn('held  example/play.rzx', shown.getvalue())   # no recordings folder: held back
                    with self.assertRaises(SystemExit), redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                        IR.main([str(good), '--into', str(into), '--toolkit-zip', tk, '--recordings', str(into/'example')])
                    nor = pack(root.parent/'norec.zip', files={k: v for k, v in BYTES.items() if not k.endswith('.rzx')},
                               rec=record())             # no recording in the pack: a missing recordings folder is no stop
                    with redirect_stdout(io.StringIO()):
                        self.assertEqual(IR.main([str(nor), '--into', str(into), '--toolkit-zip', tk, '--recordings',
                                                  str(root.parent/'no_such_folder')]), 0)
                rargs = ['--recordings', str(recs)]
                self.assertEqual(IR.main([str(good), '--into', str(into), '--toolkit-zip', tk, '--apply'] + rargs), 0)
                for p, d in BYTES.items():
                    self.assertEqual(((recs if p.endswith('.rzx') else into)/p).read_bytes(), d)
                self.assertFalse(list(into.rglob('*.rzx')))                     # no recording in the reference folder
                self.assertEqual(IR.main([str(good), '--into', str(into), '--toolkit-zip', tk, '--apply'] + rargs), 0)    # again: identical files stay
            self.assertFalse(list(into.rglob('*.part')))
            self.assertFalse((into/'.git').exists())

            def bad(name, **kw):
                z = pack(root.parent/(name + '.zip'), **kw)
                with self.subTest(name):
                    refuse(self, z, root, root.parent/'empty')
            (root.parent/'empty').mkdir()
            one = {'example/example.z80': BYTES['example/example.z80']}
            bad('escape_member', files={'example/../../evil.bin': b'x'})
            bad('escape_manifest', files=one, manifest={'files': [{'path': 'example/../x', 'md5': md5(b'x')}]})
            bad('backslash', files={'example\\x.bin': b'x'})
            bad('absolute', files={'/etc/x': b'x'})
            bad('drive', files={'C:/x': b'x'})
            bad('other_folder', files={'elsewhere/x.bin': b'x'})
            bad('wrong_md5_manifest', files=one, manifest={'files': [{'path': 'example/example.z80', 'md5': md5(b'zzz')}]})
            z = pack(root.parent/'w.zip', files=one)                     # member bytes changed after the manifest was made
            with zipfile.ZipFile(z, 'a') as zf, warnings.catch_warnings():
                warnings.simplefilter('ignore')
                zf.writestr('files/example/example.z80', b'tampered')
            with self.subTest('duplicate'):
                refuse(self, z, root, root.parent/'empty')
            bad('unknown_game', files=one, manifest={'game': 'nogame', 'reference': 'nogame'})
            bad('not_in_record', files={'example/extra.bin': b'x'})
            bad('record_md5_differs', files={'example/example.z80': b'other bytes'})
            bad('unknown_member', files=one, extra=[('notes.txt', b'x')])
            bad('case_duplicate', files=one, extra=[('FILES/example/example.z80', b'x')])
            with self.subTest('oversize'):
                refuse(self, good, root, root.parent/'empty', max_file=5)
                refuse(self, good, root, root.parent/'empty', max_total=40)
            with self.subTest('different existing file'):
                other = root.parent/'other'; (other/'example').mkdir(parents=True)
                orec = root.parent/'other_recs'; (orec/'example').mkdir(parents=True)
                (orec/'example/play.rzx').write_bytes(b'someone else\'s file')
                refuse(self, good, root, other, recordings=str(orec))
                with patch.object(IR, 'ROOT', str(root)), redirect_stdout(io.StringIO()):
                    self.assertEqual(IR.main([str(good), '--into', str(other), '--toolkit-zip', tk, '--apply',
                                              '--recordings', str(orec)]), 1)
                self.assertFalse((other/'example/example.z80').exists())              # all or nothing
                self.assertEqual((orec/'example/play.rzx').read_bytes(), b'someone else\'s file')
            with self.subTest('record not in the checkout'):
                (root/'docs/records/example.json').unlink()
                with zipfile.ZipFile(good) as zf:
                    with self.assertRaisesRegex(ValueError, 'merge the toolkit zip first'):
                        IR.plan(zf, str(root), str(into))

    def test_importer_takes_data_files_only_by_type_name_magic_and_size(self):
        data = {'example/example.z80': b'made-up snapshot bytes', 'example/tool.exe': b'MZ made-up',
                'example/run.py': b'print(1)\n', 'example/data.xyz': b'made-up', 'example/bad.png': b'not a picture',
                'example/bad.rzx': b'not a recording', 'example/disk.bin': b'MZ\x90\0' + b'x' * 60 + b'This program cannot be run in DOS mode',
                'example/CON.bin': b'x', 'example/trail.bin.': b'x', 'example/lib.bin': b'\x7fELF made-up'}
        rec = {'name': 'example', 'reference': 'example', 'inputs': {'snapshot': {'name': 'example.z80', 'path': 'example/example.z80', 'md5': md5(data['example/example.z80'])},
               'assets': [{'name': p.rsplit('/', 1)[-1], 'path': p, 'md5': md5(d)} for p, d in data.items() if p != 'example/example.z80']}}
        with repository() as (root, git):
            setup(root, root.parent/'ref', rec)
            into = root.parent/'into'; into.mkdir()
            ok = pack(root.parent/'ok.zip', files={'example/example.z80': data['example/example.z80']}, rec=rec)
            with zipfile.ZipFile(ok) as z:
                _, out = IR.plan(z, str(root), str(into))
            self.assertEqual([o[4] for o in out], ['z80'])
            for path, text in (('example/tool.exe', 'script or executable'), ('example/run.py', 'script or executable'),
                               ('example/data.xyz', 'not a game-data type'), ('example/bad.png', 'magic bytes'),
                               ('example/bad.rzx', 'magic bytes'), ('example/disk.bin', 'script or executable'),
                               ('example/CON.bin', 'Windows device name'), ('example/trail.bin.', 'trailing dot'),
                               ('example/lib.bin', 'script or executable')):
                with self.subTest(path):
                    z = pack(root.parent/'bad.zip', files={path: data[path]}, rec=rec)
                    with zipfile.ZipFile(z) as zf, self.assertRaisesRegex(ValueError, text):
                        IR.plan(zf, str(root), str(into))
            z = pack(root.parent/'odd.zip', files={'example/data.xyz': data['example/data.xyz']}, rec=rec)
            with zipfile.ZipFile(z) as zf:                                  # a named type is taken, an executable one never
                self.assertEqual(IR.plan(zf, str(root), str(into), allow=('.xyz',))[1][0][4], 'type allowed by flag .xyz')
            z = pack(root.parent/'exe.zip', files={'example/tool.exe': data['example/tool.exe']}, rec=rec)
            with zipfile.ZipFile(z) as zf, self.assertRaisesRegex(ValueError, 'script or executable'):
                IR.plan(zf, str(root), str(into), allow=('.exe',))
            self.assertFalse(any(into.rglob('*.*')))

    def test_journal_member_is_scrubbed_counted_and_accepted_by_the_merge_tools(self):
        lines = [{'command': 'init', 'stage': 'F1', 'result': 'INIT', 'exit': 0, 'wall_s': None, 'line': None},
                 {'command': 'check', 'stage': 'F1', 'result': 'FAIL', 'exit': 1, 'wall_s': 2.5, 'line': 'x ' + 'C:' + chr(92) + 'Users' + chr(92) + 'me' + chr(92) + 'g.z80 ' + 'ab' * 20},
                 {'command': 'check', 'stage': 'F1', 'result': 'FAIL', 'exit': 3, 'wall_s': 1.5, 'line': 'again'},
                 {'command': 'unpark', 'stage': 'F1', 'result': 'UNPARKED', 'exit': 0, 'wall_s': 0.1, 'line': None},
                 {'command': 'check', 'stage': 'F1', 'result': 'PASS', 'exit': 0, 'wall_s': 4.0, 'line': None},
                 {'command': 'check', 'stage': 'F2', 'result': 'RUNNING', 'exit': 124, 'wall_s': 1.0, 'line': None}]
        with repository() as (root, git):
            ref = root.parent/'ref'
            setup(root, ref)
            j = root.parent/'journal.jsonl'
            j.write_text('\n'.join(json.dumps(x) for x in lines) + '\nnot json\n')
            rc, text = contribute(root, ref, journal=str(j))
            self.assertEqual(rc, 0, text)
            with zipfile.ZipFile(root.parent/'c.zip') as z:
                page = z.read('KNOWLEDGE.md').decode()
                member = z.read(KP.JOURNAL).decode()
                self.assertEqual(z.namelist()[0], 'KNOWLEDGE.md')
                self.assertEqual(len(z.namelist()), len(set(z.namelist())))
                self.assertEqual(json.loads(z.read('CONTRIBUTION.json'))['knowledge_md5'], md5(page.encode()))
            self.assertNotIn('Users', member)
            self.assertNotIn('abababab', member)
            self.assertIn('<path>', member)
            self.assertEqual(len(member.splitlines()), 6)
            self.assertIn('## Run journal\n- stages passed: 1, attempts: 3, fails: 2, parks: 1, wall time: 9.1 s', page)
            with zipfile.ZipFile(root.parent/'c.zip') as z:             # the merge tools accept the reserved member
                import merge_knowledge
                meta, files, _ = merge_knowledge.read_bundle(z, strict=False)
                self.assertNotIn(KP.JOURNAL, files)
            # found in the runner's own folder only when it is this game's
            here = os.getcwd()
            folder = root.parent/'runfolder'; folder.mkdir()
            try:
                os.chdir(folder)
                self.assertIsNone(RP.journal_file(None, 'example'))
                (folder/'journal.jsonl').write_text(j.read_text())
                (folder/'RUN.json').write_text(json.dumps({'game': 'other'}))
                self.assertIsNone(RP.journal_file(None, 'example'))
                (folder/'RUN.json').write_text(json.dumps({'game': 'example'}))
                self.assertEqual(os.path.realpath(RP.journal_file(None, 'example')), os.path.realpath(folder/'journal.jsonl'))
                rc, text = contribute(root, ref)
            finally:
                os.chdir(here)
            self.assertIn('Run journal: journal.jsonl', text)
            with zipfile.ZipFile(root.parent/'c.zip') as z:
                self.assertIn(KP.JOURNAL, z.namelist())
            rc, text = contribute(root, ref, journal=str(root.parent/'nope.jsonl'))
            self.assertEqual(rc, 1)
            self.assertIn('--journal file not found', text)

    def test_tool_lesson_owed_on_the_branch_by_the_maintainer(self):
        with repository() as (root, git):
            setup(root, root.parent/'ref')
            (root/'tools').mkdir(exist_ok=True)
            (root/'tools/sometool.py').write_text('x = 1\n')
            key = (root/'games/example.md').resolve()
            tool = {key: (NOTES + '- [tool tools/sometool.py] worked: a general check the tool should make\n').encode()}
            card = {key: (NOTES + '- [card patch.a] worked: a general trick\n').encode()}
            with patch.object(MC, 'ROOT', str(root)):
                bad, owed = MC.unreached_lessons(tool)
                self.assertTrue(bad and not owed)                   # no flag: refused, as before
                bad, owed = MC.unreached_lessons(tool, {'tools/sometool.py'})
                self.assertEqual((bad, sorted(owed)), ([], ['tools/sometool.py']))
                self.assertIn('owed [tool] lesson: change tools/sometool.py', MC.next_steps({'game': 'example'}, Path('c.zip'), owed))
                self.assertTrue(MC.unreached_lessons(card, set())[0])   # only [tool] lessons have the maintainer path
                with self.assertRaises(ValueError):
                    MC.unreached_lessons(card, {'tools/sometool.py'})   # a flag no lesson needs is refused

    def test_own_files_list_catches_a_shared_edit_and_accepts_a_sibling_module(self):
        files = {'nexclash/example.py': b'x', 'nexclash/example_art.py': b'x', 'tools/example_checks.py': b'x', 'games/example.md': b'x'}
        with repository() as (root, git):
            self.assertEqual(runner.bundle_foreign('example', files, str(root)), [])
            files['nexclash/shared.py'] = b'edited'                   # the base file holds b'original'
            self.assertEqual(runner.bundle_foreign('example', files, str(root)), ['nexclash/shared.py: not a file of this game'])
            meta = {'game': 'Example'}
            as_paths = {root/p: d for p, d in files.items()}
            as_paths[root/'contrib_reports/example/r.txt'] = b'report'
            with patch.object(MC, 'ROOT', str(root)):
                hard, needs, allowed = MC.decide(meta, as_paths, set())
                self.assertEqual((hard, list(needs), allowed), ({}, ['nexclash/shared.py'], {}))
            # the CI command: exit 1 with the list, 0 for own files only
            (root/'nexclash/example_art.py').write_bytes(b'x'); (root/'tools').mkdir(exist_ok=True); (root/'tools/example_checks.py').write_bytes(b'x')
            with patch.object(runner, 'ROOT', str(root)):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(runner.main(['ownfiles', '--slug', 'example', '--base', 'origin/main']), 0)
                (root/'nexclash/shared.py').write_bytes(b'edited')
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(runner.main(['ownfiles', '--slug', 'example', '--base', 'origin/main']), 1)
                self.assertIn('needs a maintainer decision: nexclash/shared.py', out.getvalue())
                self.assertNotIn('example_art', out.getvalue())


if __name__ == '__main__':
    unittest.main()
