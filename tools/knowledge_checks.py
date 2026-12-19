"""Knowledge in every contribution: the summary page, the refusal, the knowledge-only bundle, the maintainer merge check.
Synthetic notes and repositories only; no game data."""
from contextlib import redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

from tools.failure_checks import repository, load, archive, add_notes, md5
from nexclash import userflow as u, knowledge_page as KP

sys.path.insert(0, str(Path(__file__).resolve().parent))
HONEST = '# Example\n\n## Lessons\n- [none: nothing failed because the fixture is trivial] failed: -\n- [none: nothing new worked] worked: -\n'
GOOD = ('# Example game\n\nStage: 3    State: converted\n\n## Lessons\n- [local: the fixture plotter is aligned in this game only] failed: first hook site was wrong\n'
        '- [tool] worked: probe over the whole recording found the clear point\n- [none: nothing about the process] process: -\n\n'
        '## Open\n- level 2 colours not checked\n')
COST = json.dumps({'game': 'example', 'stages': [{'stage': '2', 'retries': 3, 'causes': ['wrong-hook-site'], 'calls': None,
                                                   'tokens': 1200, 'hours': None, 'rounds': None}]})


def options(path, **kw):
    return types.SimpleNamespace(base=None, output=str(path), name='example', note='', report=[], exclude=None, **kw)


def run(root, a):
    out = io.StringIO()
    with patch.object(u, 'ROOT', str(root)), patch.object(u, 'MANIFEST', str(root/'MANIFEST.json')), \
         patch.object(u, 'CONTRIB', str(root/'none.json')), redirect_stdout(out):
        rc = u.cmd_contribute(a)
    return rc, out.getvalue()


def put(root, rel, text):
    p = root/rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)


class KnowledgeChecks(unittest.TestCase):
    def test_bundle_with_lessons_carries_the_page(self):
        with repository() as (root, git):
            put(root, 'games/example.md', GOOD); put(root, 'docs/kb/cost/example.json', COST)
            (root/'nexclash/shared.py').write_bytes(b'engine')
            rc, text = run(root, options(root.parent/'c.zip'))
            self.assertEqual(rc, 0, text)
            with zipfile.ZipFile(root.parent/'c.zip') as z:
                self.assertEqual(z.namelist()[0], 'KNOWLEDGE.md')
                page = z.read('KNOWLEDGE.md').decode()
                meta = json.loads(z.read('CONTRIBUTION.json'))
            for want in ('[failed] ', '[worked] ', '[process] ', 'level 2 colours not checked', 'retries 3', 'wrong-hook-site',
                         'tokens 1200', 'hours not measured', 'total retries: 3', 'converted'):
                self.assertIn(want, page)
            self.assertIn('## Run journal\n- nothing recorded', page)      # the journal step is not built yet
            self.assertEqual(meta['knowledge_md5'], hashlib.md5(page.encode()).hexdigest())

    def test_empty_headings_say_nothing_recorded_and_honest_none_is_accepted(self):
        with repository() as (root, git):
            put(root, 'games/example.md', HONEST)
            rc, text = run(root, options(root.parent/'c.zip'))
            self.assertEqual(rc, 0, text)
            with zipfile.ZipFile(root.parent/'c.zip') as z:
                page = z.read('KNOWLEDGE.md').decode()
            self.assertGreaterEqual(page.count('- nothing recorded'), 3)     # converted, not covered, cost, journal
            self.assertIn('Retries, causes and cost\n- nothing recorded', page)

    def test_no_lessons_is_refused_with_one_line(self):
        for name, notes in (('no section', '# Example\n\nNotes only.\n'), ('empty section', '# Example\n\n## Lessons\n\nnone\n'),
                            ('no notes file', None)):
            with self.subTest(name), repository() as (root, git):
                (root/'nexclash/shared.py').write_bytes(b'engine')
                if notes is not None:
                    put(root, 'games/example.md', notes)
                rc, text = run(root, options(root.parent/'c.zip'))
                self.assertEqual(rc, 1)
                self.assertFalse((root.parent/'c.zip').exists())
                line = [x for x in text.splitlines() if 'Knowledge missing' in x]
                self.assertEqual(len(line), 1, text)
                self.assertIn('## Lessons', line[0])
                self.assertIn('games/example.md', line[0])

    def test_knowledge_only_bundle_needs_no_engine_and_holds_text_only(self):
        with repository() as (root, git):
            put(root, 'games/example.md', GOOD + '\nStopped: no clash in this game, figures never write attributes\n')
            put(root, 'docs/kb/cost/example.json', COST); put(root, 'docs/kb/games/example.json', '{"outcome": "no clash"}')
            put(root, 'docs/kb/lessons/new-one.json', '{"id": "lesson.new-one", "claim": "a claim"}')
            (root/'nexclash/shared.py').write_bytes(b'engine'); put(root, 'asm/x.asm', 'nop'); put(root, 'docs/records/example.json', '{}')
            rc, text = run(root, options(root.parent/'k.zip', knowledge_only=True))
            self.assertEqual(rc, 0, text)
            with zipfile.ZipFile(root.parent/'k.zip') as z:
                names = z.namelist()
                self.assertEqual(set(json.loads(z.read('CONTRIBUTION.json'))['files']), {
                    'games/example.md', 'docs/kb/cost/example.json', 'docs/kb/games/example.json', 'docs/kb/lessons/new-one.json'})
                page = z.read('KNOWLEDGE.md').decode()
            self.assertTrue(all(n in ('KNOWLEDGE.md', 'CONTRIBUTION.json') or n.startswith('files/') for n in names), names)
            self.assertFalse([n for n in names if 'nexclash/' in n or 'asm/' in n or 'records' in n], names)
            self.assertIn('stopped: no clash', page)
            self.assertIn('research outcome: no clash', page)
        with repository() as (root, git):      # only a note and nothing else: no engine, no record, no cost file
            put(root, 'games/example.md', HONEST)
            self.assertEqual(run(root, options(root.parent/'k.zip', knowledge_only=True))[0], 1)       # no reason why it stopped
            a = options(root.parent/'k.zip', knowledge_only=True); a.note = 'blocked on a hardware question'
            self.assertEqual(run(root, a)[0], 0)

    def test_binary_or_snapshot_in_a_knowledge_bundle_is_refused(self):
        for rel in ('games/example.z80', 'docs/kb/games/snap.sna', 'docs/kb/cost/disk.dsk'):
            with self.subTest(rel), repository() as (root, git):
                put(root, 'games/example.md', HONEST + '\nStopped: x\n'); (root/rel).parent.mkdir(parents=True, exist_ok=True)
                (root/rel).write_bytes(b'\0snapshot')
                rc, text = run(root, options(root.parent/'k.zip', knowledge_only=True))
                self.assertEqual(rc, 1); self.assertIn(rel, text)
                self.assertFalse((root.parent/'k.zip').exists())
        K = load('tools/merge_knowledge.py')
        with tempfile.TemporaryDirectory() as d:
            for bad in ({'games/example.z80': b'x'}, {'nexclash/shared.py': b'code'}, {'docs/kb/games/a.sna': b'x'}):
                path = Path(d)/'b.zip'; archive(path, bad, {k: None for k in bad})
                with zipfile.ZipFile(path) as z, self.assertRaisesRegex(ValueError, 'refused'):
                    K.read_bundle(z)
            archive(Path(d)/'r.zip', {'games/example.md': b'x'}, {'games/example.md': None}, extras={'reports/a.txt': b'r'}, knowledge=False)
            with zipfile.ZipFile(Path(d)/'r.zip') as z, self.assertRaisesRegex(ValueError, 'not knowledge'):
                K.read_bundle(z)
            archive(Path(d)/'ok.zip', {'games/example.md': GOOD.encode()}, {'games/example.md': None})
            with zipfile.ZipFile(Path(d)/'ok.zip') as z:
                self.assertIn('games/example.md', K.read_bundle(z)[1])

    def test_merge_knowledge_flags_near_duplicate_and_applies_only_knowledge(self):
        K = load('tools/merge_knowledge.py'); import merge_contribution as MC
        rows = [{'id': 'lesson.hook-site', 'claim': 'first hook site was wrong: check the plotter return address before hooking',
                 'words': ['hook', 'plotter']},
                {'id': 'lesson.unrelated', 'claim': 'tape loaders overwrite screen memory', 'words': ['tape']}]
        notes = ('# G\n\n## Lessons\n- [local: this plotter is unusual in this game only] failed: first hook site was wrong, '
                 'check the plotter return address before hooking it\n- [none: nothing else] worked: -\n').encode()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/'repo'; (root/'games').mkdir(parents=True); (root/'games/g.md').write_bytes(b'# G\n')
            meta = {'game': 'g', 'files': {'games/g.md': md5(notes)}, 'base_files': {'games/g.md': md5(b'# G\n')}}
            page, problems, cands = K.review(meta, {'games/g.md': notes}, None, str(root), rows, form=False)
            self.assertIn('built here', page); self.assertEqual(problems, [])
            self.assertEqual([lid for _, _, near in cands for _, lid in near], ['lesson.hook-site'])
            out = io.StringIO()
            with redirect_stdout(out):
                K.report(page, problems, cands)
            self.assertIn('extend lesson.hook-site?', out.getvalue())
            self.assertIn('no knowledge', K.review(meta, {'games/g.md': b'# G\n'}, None, str(root), rows, form=False)[1][0])
            with patch.object(K, 'ROOT', str(root)), patch.object(MC, 'ROOT', str(root)):
                self.assertEqual(K.apply_files(meta, {'games/g.md': notes}, str(root)), ['games/g.md'])
                self.assertEqual((root/'games/g.md').read_bytes(), notes)
                (root/'games/g.md').write_text('# G changed by the maintainer\n')       # a newer maintainer file is never overwritten
                with self.assertRaisesRegex(ValueError, 'newer maintainer'):
                    K.apply_files(meta, {'games/g.md': notes}, str(root))
                self.assertEqual((root/'games/g.md').read_text(), '# G changed by the maintainer\n')
                for bad in ('nexclash/x.py', '../escape.md', 'docs/kb/games/a.sna'):      # the read path refuses what apply must never write
                    path = Path(d)/'bad.zip'; archive(path, {bad: b'x'}, {bad: None})
                    with zipfile.ZipFile(path) as z, self.assertRaises(ValueError):
                        K.read_bundle(z)

    def test_full_bundle_cannot_skip_the_knowledge_check(self):
        module = load('tools/merge_contribution.py')
        for knowledge, wanted in ((False, 'knowledge missing'), (True, None)):
            with self.subTest(knowledge=knowledge), repository() as (root, git):
                path = root.parent/'c.zip'; archive(path, knowledge=knowledge)
                out = io.StringIO()
                with patch.object(module, 'ROOT', str(root)), patch.object(sys, 'argv', ['merge', str(path), '--allow-shared', 'nexclash/shared.py']), redirect_stdout(out):
                    if wanted:
                        with self.assertRaisesRegex(ValueError, wanted):
                            module.main()
                        self.assertNotIn('contrib-example', git('branch', '--list'))
                    else:
                        module.main()
                        self.assertIn('# Knowledge page: example', out.getvalue())
                        self.assertEqual(git('branch', '--show-current'), 'contrib-example')

    def test_doccheck_knows_launcher_flags_only_when_declared(self):
        D = load('tools/doccheck.py')
        src = open(Path(__file__).resolve().parents[1]/'nexclash.py', encoding='utf-8').read()
        self.assertIn('--knowledge-only', D.launcher_flags(src)['contribute'])
        self.assertEqual(D.launcher_flags('x = 1\n'), {})
        self.assertNotIn('--made-up', D.launcher_flags(src)['contribute'])
        self.assertIn('--knowledge-only', D.cli_flags()['contribute'])
        self.assertNotIn('--made-up', D.cli_flags()['contribute'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
