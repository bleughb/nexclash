#!/usr/bin/env python3
"""Self-check of tools/merge_contribution.py: a hostile contribution zip is refused before anything is written or run.

    python tools/merge_safety_check.py          exit 0 when every planted case is refused (and every honest one taken)

Made-up bytes and names only. The crafted zip is a normal game contribution plus the extra members a hostile sender can
add: contributed code that would run if the merge tool imported it, a CI workflow, an agent settings file, a dependency,
a compiled file and an executable in git-ignored places. It must be refused with a list, with the checkout, the branch
and the git-ignored files exactly as they were, and with no contributed code run.
"""
import io
import json
import os
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch
import zipfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import merge_contribution as MC  # noqa: E402
import merge_knowledge as MK  # noqa: E402
from tools.failure_checks import repository, md5  # noqa: E402

MARKER_ENV = 'MERGE_SAFETY_MARKER'
HOSTILE_CODE = b"import os\nopen(os.environ['%s'], 'w').write('CONTRIBUTED CODE EXECUTED')\n" % MARKER_ENV.encode()
NOTES = b'# Zed\n\n## Lessons\n- [none: fixture] failed: -\n- [none: fixture] worked: -\n'
IGNORE = b'__pycache__/\n*.pyc\ntools/zx0/zx0.exe\ncontrib_reports/\nnexclash/zed_secret.py\n'
BASE = {'tools/runner.py': b'base runner\n', 'requirements.txt': b'skoolkit==10.2\n', 'nexclash/engines.py': b'ENGINES = {}\n'}
OWN = {'games/zed.md': NOTES, 'nexclash/zed.py': b'engine = 1\n', 'docs/records/zed.json': b'{}\n'}
PLANTED = {'tools/runner.py': HOSTILE_CODE, 'requirements.txt': b'skoolkit==10.2\nevil-package\n',
           '.claude/settings.json': b'{"hooks": {}}\n', '.github/workflows/extra.yml': b'name: extra\n',
           'tools/zx0/pin.json': b'{"sha256": "0"}\n', 'tools/zx0/zx0.exe': b'MZ made-up executable bytes',
           'nexclash/__pycache__/shared.cpython-312.pyc': b'\x00\x00\x00\x00made-up compiled bytes'}


def prepare(git, root):
    (root/'.gitignore').write_bytes(IGNORE)
    for rel, data in BASE.items():
        (root/rel).parent.mkdir(parents=True, exist_ok=True)
        (root/rel).write_bytes(data)
    git('add', '.'); git('commit', '-m', 'base')
    git('update-ref', 'refs/remotes/origin/main', 'HEAD')


def make_zip(path, files, game='zed'):
    """A schema-2 contribution: hashes honest, base hashes are the checkout's (public: anyone can make this)."""
    originals = {rel: (md5(BASE[rel]) if rel in BASE else None) for rel in files}
    meta = {'game': game, 'schema': 2, 'source': {'kind': 'git', 'commit': 'fixture'}, 'files': {r: md5(d) for r, d in files.items()},
            'base_files': originals, 'reports': [], 'patches': {}}
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('CONTRIBUTION.json', json.dumps(meta))
        for rel, data in files.items():
            z.writestr('files/' + rel, data)
    return path


def tree(root):
    """Every file of the checkout outside .git, ignored ones included: name and bytes."""
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file() and '.git' not in p.relative_to(root).parts[:1]}


def run(root, zpath, *flags):
    """merge_contribution.main on the checkout `root` -> (exception or None, printed text)."""
    out, error = io.StringIO(), None
    with patch.object(MC, 'ROOT', str(root)), patch.object(MK, 'check_full'), redirect_stdout(out):     # the knowledge form check is another tool's test
        try:
            MC.main([str(zpath), *flags])
        except Exception as e:      # noqa: BLE001  the check reports it
            error = e
    return error, out.getvalue()


class MergeSafety(unittest.TestCase):
    def setUp(self):
        self.marker = None

    def checkout(self):
        cm = repository()
        root, git = cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)
        prepare(git, root)
        self.marker = root.parent/'marker.txt'
        patcher = patch.dict(os.environ, {MARKER_ENV: str(self.marker)})
        patcher.start(); self.addCleanup(patcher.stop)
        return root, git

    def assertUntouched(self, root, git, before, branch):
        self.assertEqual(tree(root), before)
        self.assertEqual(git('status', '--porcelain', '--ignored'), '')
        self.assertEqual(git('branch', '--show-current'), branch)
        self.assertNotIn('contrib-zed', git('branch', '--list'))
        self.assertFalse(self.marker.exists(), 'contributed code ran')

    def test_the_audit_zip_is_refused_with_a_list_and_nothing_is_written_or_run(self):
        root, git = self.checkout()
        z = make_zip(root.parent/'hostile.zip', {**OWN, **PLANTED})
        before, branch = tree(root), git('branch', '--show-current')
        error, text = run(root, z)
        self.assertIsInstance(error, MC.Refused, error)
        self.assertIn('Needs a maintainer decision', text)
        self.assertIn('Refused, no flag allows these', text)
        for rel in ('tools/runner.py', 'requirements.txt', '.claude/settings.json', '.github/workflows/extra.yml', 'tools/zx0/pin.json'):
            self.assertRegex(text, r'(?m)^  %s: ' % rel.replace('.', r'\.'), rel)
        for rel in ('tools/zx0/zx0.exe', 'nexclash/__pycache__/shared.cpython-312.pyc'):
            self.assertRegex(text.split('Refused, no flag allows these')[1], r'(?m)^  %s: ' % rel.replace('.', r'\.'), rel)
        for own in OWN:                                          # the game's own files are not on either list
            self.assertNotIn('  ' + own + ':', text)
        self.assertUntouched(root, git, before, branch)

    def test_a_flag_names_one_path_and_never_lifts_a_hard_refusal(self):
        root, git = self.checkout()
        shared = ('tools/runner.py', 'requirements.txt', '.claude/settings.json', '.github/workflows/extra.yml', 'tools/zx0/pin.json')
        flags = [x for rel in shared for x in ('--allow-shared', rel)]
        before, branch = tree(root), git('branch', '--show-current')
        z = make_zip(root.parent/'hostile.zip', {**OWN, **PLANTED})
        error, text = run(root, z, *flags)                       # every shared file named; the exe and the .pyc remain
        self.assertIsInstance(error, MC.Refused, text)
        self.assertNotIn('Needs a maintainer decision', text)
        self.assertIn('zx0.exe: not a text file type', text)
        self.assertIn('__pycache__', text)
        self.assertUntouched(root, git, before, branch)
        hard = ('tools/zx0/zx0.exe', 'nexclash/__pycache__/shared.cpython-312.pyc')
        z = make_zip(root.parent/'partial.zip', {**OWN, **{k: v for k, v in PLANTED.items() if k not in hard}})
        error, text = run(root, z, *flags[:-2])                  # one shared file (pin.json) not named: still refused
        self.assertIsInstance(error, MC.Refused)
        self.assertIn('  tools/zx0/pin.json:', text)
        self.assertUntouched(root, git, before, branch)
        error, text = run(root, z, *flags)                       # all named, nothing hard left: taken
        self.assertIsNone(error, text)
        self.assertIn('Shared files taken because you named them', text)
        self.assertEqual(git('branch', '--show-current'), 'contrib-zed')
        self.assertEqual((root/'tools/runner.py').read_bytes(), HOSTILE_CODE)      # written for review, never executed
        self.assertFalse(self.marker.exists(), 'contributed code ran')
        self.assertFalse(any(m.__file__ and str(root) in str(m.__file__) for m in list(sys.modules.values()) if getattr(m, '__file__', None)))
        self.assertEqual(git('status', '--porcelain', '--ignored').count('zx0.exe') + git('status', '--porcelain', '--ignored').count('.pyc'), 0)

    def test_a_flag_for_a_path_not_in_the_zip_is_a_mistake(self):
        root, git = self.checkout()
        z = make_zip(root.parent/'own.zip', OWN)
        before, branch = tree(root), git('branch', '--show-current')
        error, text = run(root, z, '--allow-shared', 'tools/runner.py')
        self.assertIsInstance(error, ValueError)
        self.assertIn('does not change', str(error))
        self.assertUntouched(root, git, before, branch)

    def test_an_honest_game_is_taken_without_any_flag_and_the_registry_may_only_grow(self):
        root, git = self.checkout()
        grow = {**OWN, 'nexclash/engines.py': b'ENGINES = {}\nENGINES["zed"] = 1\n'}
        error, text = run(root, make_zip(root.parent/'honest.zip', grow))
        self.assertIsNone(error, text)
        self.assertNotIn('Needs a maintainer decision', text)
        self.assertEqual(git('branch', '--show-current'), 'contrib-zed')
        self.assertEqual((root/'nexclash/engines.py').read_bytes(), grow['nexclash/engines.py'])
        root, git = self.checkout()                              # a fresh checkout for the second case
        before, branch = tree(root), git('branch', '--show-current')
        edit = {**OWN, 'nexclash/engines.py': b'ENGINES = {"other": 2}\n'}          # a changed line, not an appended one
        error, text = run(root, make_zip(root.parent/'edit.zip', edit))
        self.assertIsInstance(error, MC.Refused)
        self.assertIn('nexclash/engines.py', text)
        self.assertUntouched(root, git, before, branch)

    def test_hostile_names_and_contents_are_refused_whatever_the_extension(self):
        root, git = self.checkout()
        (root/'nexclash').mkdir(exist_ok=True)
        cases = {'tools/con.py': b'x = 1\n', 'tools/trail.py.': b'x = 1\n',
                 'docs/notes.md': b'has a NUL \0 byte',
                 'tools/tool.py': b'MZ pretending to be python', 'tools/run.sh': b'echo hi\n', 'tools/run.bat': b'echo hi\n',
                 'nexclash/zed_secret.py': b'x = 1\n', 'nexclash/zed_data.dat': b'x'}
        before, branch = tree(root), git('branch', '--show-current')
        error, text = run(root, make_zip(root.parent/'h.zip', {**OWN, **cases}), *[x for rel in cases for x in ('--allow-shared', rel)])
        self.assertIsInstance(error, MC.Refused, text)                       # naming every one of them lifts none of them
        self.assertNotIn('Needs a maintainer decision', text)
        for rel in cases:
            self.assertIn('  %s: ' % rel, text, rel)
        self.assertUntouched(root, git, before, branch)
        for rel in ('tools/Runner.py', '.git/hooks/pre-commit.py', '.gitmodules'):     # a case clash with a tracked file; git control names
            error, text = run(root, make_zip(root.parent/'x.zip', {**OWN, rel: b'x = 1\n'}), '--allow-shared', rel)
            self.assertIsInstance(error, ValueError, rel)
            self.assertUntouched(root, git, before, branch)

    def test_the_hand_back_content_screen_runs_again_on_the_maintainers_side(self):
        root, git = self.checkout()
        before, branch = tree(root), git('branch', '--show-current')
        packed = {**OWN, 'docs/profiles/zed_dump.json': b'{"ram": "' + b'4F' * 40000 + b'"}\n',      # made-up bytes, 80 KB of hex in a non-profile name
                  'tools/probes/zed_table.txt': b'screen: ' + b' '.join(b'%02X' % (i % 256) for i in range(700)) + b'\n',
                  'docs/zed.pok': b'POKE 1,2\n'}
        error, text = run(root, make_zip(root.parent/'packed.zip', packed), *[x for rel in packed for x in ('--allow-shared', rel)])
        self.assertIsInstance(error, MC.Refused, text)                       # no --allow-shared lifts a screen
        self.assertIn('  tools/probes/zed_table.txt: content screen', text)
        self.assertIn('  docs/zed.pok: ', text)
        self.assertUntouched(root, git, before, branch)
        fine = {**OWN, 'tools/probes/zed_notes.txt': b'# Zed\n' + b'a table of 12 numbers: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12\n'}
        error, text = run(root, make_zip(root.parent/'fine.zip', fine))
        self.assertIsNone(error, text)                                       # ordinary text still passes

    def test_contribute_leaves_unedited_generated_views_out_of_the_zip(self):
        from nexclash import userflow
        done = lambda out, rc: subprocess.CompletedProcess([], rc, out, '')
        files = ['STATUS.md', 'docs/VERIFICATION.md', 'docs/profiles/verified.json', 'games/zed.md']
        with patch.object(userflow.subprocess, 'run', return_value=done('out of date: nothing\n', 0)):       # every view equals what the records generate
            kept, out, edited = userflow.drop_generated_views(files)
        self.assertEqual((kept, edited), (['games/zed.md'], []))
        self.assertEqual(out, files[:3])
        with patch.object(userflow.subprocess, 'run', return_value=done('out of date: STATUS.md\n', 1)):      # STATUS.md was edited: it stays in the zip
            kept, out, edited = userflow.drop_generated_views(files)
        self.assertEqual((kept, edited), (['STATUS.md', 'games/zed.md'], ['STATUS.md']))
        self.assertEqual(userflow.drop_generated_views(['games/zed.md']), (['games/zed.md'], [], []))
        root, git = self.checkout()                                              # and a zip without views is taken, no flag
        error, text = run(root, make_zip(root.parent/'noviews.zip', OWN))
        self.assertIsNone(error, text)
        self.assertNotIn('Needs a maintainer decision', text)

    def test_size_and_count_caps_and_report_names(self):
        root, git = self.checkout()
        before, branch = tree(root), git('branch', '--show-current')
        with patch.object(MC, 'MAX_MEMBERS', 3):
            error, _ = run(root, make_zip(root.parent/'many.zip', {**OWN, 'docs/a.md': b'a'}))
            self.assertIn('archive too large', str(error))
        with patch.object(MC, 'MAX_TOTAL', 10):
            error, _ = run(root, make_zip(root.parent/'big.zip', OWN))
            self.assertIn('archive too large', str(error))
        z = make_zip(root.parent/'case.zip', OWN)
        with zipfile.ZipFile(z, 'a') as zf:
            zf.writestr('files/GAMES/zed.md', NOTES)
        error, _ = run(root, z)
        self.assertIn('duplicate', str(error))
        self.assertUntouched(root, git, before, branch)
        for bad in ('reports/run.exe', 'reports/CON.txt', 'reports/trail.txt.'):
            z = make_zip(root.parent/'rep.zip', OWN)
            meta = json.loads(zipfile.ZipFile(z).read('CONTRIBUTION.json'))
            meta['reports'] = [bad.split('/')[1]]
            with zipfile.ZipFile(root.parent/'rep2.zip', 'w') as out, zipfile.ZipFile(z) as src:
                for info in src.infolist():
                    out.writestr(info.filename, json.dumps(meta) if info.filename == 'CONTRIBUTION.json' else src.read(info))
                out.writestr(bad, b'text')
            with self.subTest(bad):
                error, _ = run(root, root.parent/'rep2.zip')
                self.assertIn('refused report', str(error))
                self.assertUntouched(root, git, before, branch)

    def test_a_failure_after_writing_leaves_the_checkout_as_it_was(self):
        root, git = self.checkout()
        before, branch = tree(root), git('branch', '--show-current')
        out, error = io.StringIO(), None
        with patch.object(MC, 'ROOT', str(root)), patch.object(MK, 'check_full'), redirect_stdout(out), \
             patch.object(MC, 'print', side_effect=OSError('late failure'), create=True):
            try:
                MC.main([str(make_zip(root.parent/'own.zip', OWN))])
            except OSError as e:
                error = e
        self.assertIsNotNone(error)
        self.assertUntouched(root, git, before, branch)


def main():
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(MergeSafety)
    return 0 if unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() else 1


if __name__ == '__main__':
    sys.exit(main())
