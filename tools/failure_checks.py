"""Regression checks for command failures, stale builds, contribution imports and Git worktrees."""
from contextlib import contextmanager, redirect_stdout
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load(relative):
    spec = importlib.util.spec_from_file_location('failure_fixture', ROOT/relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def md5(data):
    return hashlib.md5(data).hexdigest()


@contextmanager
def repository():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)/'repo'; root.mkdir()
        def git(*args):
            return subprocess.run(['git', '-C', str(root), *map(str, args)], check=True,
                                  capture_output=True, text=True).stdout.strip()
        git('init'); git('config', 'core.autocrlf', 'false'); git('config', 'user.name', 'Workflow Test'); git('config', 'user.email', 'workflow@example.invalid')
        (root/'nexclash').mkdir(); (root/'nexclash/shared.py').write_bytes(b'original')
        (root/'.gitignore').write_text('contrib_reports/\n')
        git('add', '.'); git('commit', '-m', 'base')
        git('update-ref', 'refs/remotes/origin/main', 'HEAD')
        yield root, git


NOTES = b'# Example\n\n## Lessons\n- [none: fixture] failed: -\n- [none: fixture] worked: -\n'


def add_notes(root):
    """Game notes with Lessons bullets: a contribution without them is refused (nexclash/knowledge_page.py)."""
    (root/'games').mkdir(exist_ok=True); (root/'games/example.md').write_bytes(NOTES)


def archive(path, files=None, originals=None, legacy=False, corrupt=False, extras=None, knowledge=True):
    files = dict(files or {'nexclash/shared.py': b'contributor'})
    originals = dict(originals if originals is not None else {'nexclash/shared.py': md5(b'original')})
    if knowledge and not any(f.startswith('games/') for f in files):
        files['games/example.md'] = NOTES; originals['games/example.md'] = None
    extras = extras or {}
    meta = {'game': 'example', 'files': {p: md5(data) for p, data in files.items()},
            'reports': [p.split('/', 1)[1] for p in extras if p.startswith('reports/')],
            'patches': {p.split('/', 1)[1]: md5(data) for p, data in extras.items() if p.startswith('patches/')}}
    if not legacy:
        meta.update(schema=2, source={'kind': 'git', 'commit': 'fixture'}, base_files=originals)
    if corrupt:
        meta['files'][next(iter(files))] = '0'*32
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('CONTRIBUTION.json', json.dumps(meta))
        for p, data in files.items():
            z.writestr('files/'+p, data)
        for p, data in extras.items():
            z.writestr(p, data)


class FailureChecks(unittest.TestCase):
    def test_engine_refusal_retires_previous_publication_report(self):
        from nexclash import userflow
        entry = load('nexclash/buildcore.py')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            report = root/'game_report.txt'
            report.write_text('NXCR      : game.nxcr\n')
            for name in ('game.nxc', 'game.nxcr'):
                (root/name).write_bytes(b'prior work')
            a = types.SimpleNamespace(z80=str(root/'game.z80'), out=d)
            with patch.object(entry, '_record_pin', side_effect=ValueError('refused input')):
                with self.assertRaisesRegex(ValueError, 'refused input'):
                    entry.cmd_auto(a)
            self.assertEqual(userflow.contribution_pair(report), [])
            for name in ('game.nxc', 'game.nxcr'):
                self.assertEqual((root/name).read_bytes(), b'prior work')

    def test_cli_failure_and_success_exit_status(self):
        from skoolkit.snapshot import write_snapshot
        script = """import runpy, sys, types
entry, success = sys.argv[1], sys.argv[2] == 'success'
from nexclash import engines, nxcout
engines.find = lambda *args: types.SimpleNamespace(auto=lambda *args: success)
nxcout.package = lambda a: print('PACKAGED')
sys.argv = [entry] + sys.argv[3:]
runpy.run_path(entry, run_name='__main__')
"""
        with tempfile.TemporaryDirectory() as d:
            snapshot = Path(d)/'synthetic.z80'
            write_snapshot(str(snapshot), [0]*49152, ['pc=32768', 'sp=65500'], ['im=1'])
            for command in ['auto', 'verify']:
                for success in [False, True]:
                    with self.subTest(command=command, success=success):
                        args = [command, str(snapshot)] + (['--rzx', 'fake.rzx'] if command == 'verify' else [])
                        result = subprocess.run([sys.executable, '-c', script, str(ROOT/'nexclash.py'),
                                                 'success' if success else 'failure', *args], capture_output=True, text=True)
                        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
                        self.assertEqual('PACKAGED' in result.stdout, success and command == 'auto')

    def test_finish_and_engine_failure_are_not_overridden(self):
        entry = load('nexclash/buildcore.py')
        with tempfile.TemporaryDirectory() as d, patch.object(entry, '_rom_paths'), redirect_stdout(io.StringIO()):
            for report, checks, wanted in [(['Result : PASSED'], [], True), (['Boot : MISMATCH'], [], False),
                    (['Result : FAILED'], [], False), ([], [{'check': 'test', 'status': 'fail', 'why': '', 'required': True}], False)]:
                with patch.object(entry, '_CHECKS', checks):
                    self.assertEqual(entry._finish(d, 'game', report), wanted)
            a = types.SimpleNamespace(z80='fake.z80', out=d, rzx=[], quick=None)
            engine = types.SimpleNamespace(auto=lambda *args: False)
            with patch.object(entry, '_record_pin', return_value=None), patch.object(entry.Snapshot, 'get'), \
                 patch('nexclash.engines.find', return_value=engine), patch.object(entry, '_finish', return_value=True):
                self.assertIs(entry.cmd_auto(a), False)

    def test_patch_requires_a_current_sprite_build(self):
        from nexclash import userflow as u
        for outcome in ['failed', 'unchanged', 'new', 'identical-rewrite', 'absent']:
            with self.subTest(outcome=outcome), tempfile.TemporaryDirectory() as d:
                root = Path(d); source = root/'Game.z80'; source.write_bytes(b'synthetic snapshot')
                sprite = root/'Game_sprites.nex'
                if outcome not in ('new', 'absent'):
                    sprite.write_bytes(b'previous')
                a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
                def build(args):
                    if outcome in ('new', 'identical-rewrite'):
                        # A byte-identical rebuild is valid, even with the original mtime preserved.
                        timestamp = sprite.stat().st_mtime_ns if sprite.exists() else None
                        replacement = root/'replacement'; replacement.write_bytes(b'previous')
                        os.replace(replacement, sprite)
                        if timestamp is not None:
                            os.utime(sprite, ns=(timestamp, timestamp))
                    return outcome != 'failed'
                with patch.object(u, 'verified', return_value={}), patch('nexclash.nxcout.package', return_value=None) as package, \
                     redirect_stdout(io.StringIO()) as output:
                    result = u.cmd_patch(a, build)
                # (package gives no .nxc here: a good build without its patch is an exit status of its own, never 0)
                self.assertEqual(result, 1 if outcome == 'failed' else 4 if outcome in ('new', 'identical-rewrite') else 2)
                self.assertEqual(package.called, outcome in ('new', 'identical-rewrite'))
                self.assertEqual('PATCHED:' in output.getvalue(), outcome in ('new', 'identical-rewrite'))
                self.assertEqual('tools/runner.py -d' in output.getvalue(), outcome == 'absent')
                if outcome in ('failed', 'unchanged'):
                    self.assertEqual(sprite.read_bytes(), b'previous')
                    self.assertNotIn('PATCHED:', output.getvalue())

    def test_patch_says_when_it_only_adds_saving(self):
        """A game no engine knows that saves through the ROM: the SD build is no converted game."""
        from nexclash import sdauto, sdsave, userflow as u
        with tempfile.TemporaryDirectory() as d:
            source = Path(d)/'Game.z80'; sdsave._test_snapshot(str(source))
            a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False, fix_label=None)
            build = lambda args: bool(sdauto.generic(args, str(source), 'Game', d, lambda line: None))     # noqa: E731  auto's own step
            for made, wanted in (('Game.nxc', 3), (None, 2)):
                with patch.object(u, 'verified', return_value={}), patch('nexclash.nxcout.package', return_value=made), \
                     redirect_stdout(io.StringIO()) as output:
                    result = u.cmd_patch(a, build)
                said = output.getvalue()
                self.assertEqual(result, wanted, said)
                self.assertNotIn('PATCHED', said); self.assertNotIn('the one we verified', said)
                self.assertIn('NOT converted', said); self.assertIn('tools/runner.py -d', said)
                self.assertEqual('Game.nxc only adds saving' in said, made is not None)
                self.assertEqual(said.strip().count('\n') - said[:said.index('tools/runner.py -d')].strip().count('\n'), 0, 'the next step is not last: ' + said)

    def test_patch_of_no_snapshot_makes_nothing(self):
        """A text named .z80, and a file that is not there: one plain line, exit 1, no folder."""
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'Game.z80').write_text('this is no snapshot')
            for name, said in (('Game.z80', 'is not a Spectrum snapshot'), ('None.z80', 'there is no file')):
                got = subprocess.run([sys.executable, str(ROOT/'nexclash.py'), 'patch', name], cwd=d, capture_output=True, text=True)
                text = (got.stdout + got.stderr).strip()
                self.assertEqual((got.returncode, text.count('\n')), (1, 0), text)
                self.assertIn(said, text); self.assertNotIn('bytes', text)
                self.assertEqual(os.listdir(d), ['Game.z80'])

    def test_patch_gives_the_answer_first_and_one_next_step(self):
        """An unknown game: told at the engine line, and no other first step than the last line's. A build: the patch and its place come last."""
        from nexclash import userflow as u
        with tempfile.TemporaryDirectory() as d:
            source = Path(d)/'Game.z80'; source.write_bytes(b'synthetic snapshot')
            a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
            def unknown(args):
                print('Engine    : unknown'); print('Sprites   : not built - unknown engine. Add it with an AI assistant: python nexclash.py new Game.z80')
            def known(args):
                print('Engine    : chuckie (x)'); (Path(d)/'Game_sprites.nex').write_bytes(b'built')
            for build, code in ((unknown, 2), (known, 0)):
                with patch.object(u, 'verified', return_value={}), patch('nexclash.nxcout.package', return_value=os.path.join(d, 'Game.nxc')), \
                     redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(u.cmd_patch(a, build), code)
                lines = output.getvalue().strip().split('\n')
                if code:
                    self.assertIn('not supported yet', lines[1]); self.assertIn('tools/runner.py -d', lines[-1])
                    self.assertNotIn('nexclash.py new', output.getvalue()); self.assertIn(u.shown(u.ROOT), output.getvalue())
                else:
                    self.assertNotIn('not supported', output.getvalue())
                    self.assertEqual(lines[-3:-1], ['', 'DONE: ' + u.shown(os.path.join(d, 'Game.nxc'))])

    def test_patch_of_a_known_snapshot_without_its_side_files(self):
        """The player has the snapshot alone: still a patch, and the missing file named. Nothing missing and another build: a stop with its reason."""
        from nexclash import recstore, userflow as u
        record = {'inputs': {'snapshot': {}, 'recordings': [{'name': 'x_loading.scr'}, {'name': 'x.rzx'}, {'name': 'enNextZX.rom'}]}}
        for beside in (False, True):
            with self.subTest(beside=beside), tempfile.TemporaryDirectory() as d:
                source = Path(d)/'Game.z80'; source.write_bytes(b'synthetic snapshot')
                if beside:
                    (Path(d)/'x_loading.scr').write_bytes(b'screen')
                known = {'snapshots': {md5(b'synthetic snapshot'): {'game': 'X', 'doc': 'x.md', 'nex': {'sprites': '0'}, 'variants': [
                    {'record': 'x', 'game': 'X', 'args': [], 'nex': {'sprites': '0'}}]}}}
                def build(args):
                    (Path(d)/'Game_sprites.nex').write_bytes(b'built')
                a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
                with patch.object(u, 'verified', return_value=known), patch.object(recstore, 'load', return_value=record), \
                     patch('nexclash.nxcout.package', return_value='Game.nxc'), redirect_stdout(io.StringIO()) as output:
                    result = u.cmd_patch(a, build)
                said = output.getvalue()
                self.assertEqual(result, 1 if beside else 0, said)
                self.assertEqual('    x_loading.scr (the loading screen)' in said, not beside)
                self.assertEqual('NXC       : not made - ' in said, beside)
                self.assertNotIn('x.rzx', said); self.assertNotIn('enNextZX', said)

    def test_a_tape_beside_the_snapshot_that_was_not_read_is_named(self):
        """The engine reads its tape from --tape only, and the tape lies beside the snapshot: a right build with less in it, and the option named."""
        from nexclash import recstore, userflow as u
        record = {'inputs': {'snapshot': {}, 'tapes': [{'files': [{'name': 'x.tap'}]}]}}
        for line, code in (('Tape      : NOT GIVEN: areas 1 and 2 only\n', 0), ('Tape      : x.tap\n', 1)):
            with self.subTest(line=line), tempfile.TemporaryDirectory() as d:
                source = Path(d)/'Game.z80'; source.write_bytes(b'synthetic snapshot'); (Path(d)/'x.tap').write_bytes(b'tape')
                known = {'snapshots': {md5(b'synthetic snapshot'): {'game': 'X', 'doc': 'x.md', 'record': 'x', 'nex': {'sprites': '0'}, 'variants': [
                    {'record': 'x', 'game': 'X', 'args': [], 'nex': {'sprites': '0'}}]}}}
                def build(args):
                    (Path(d)/'Game_sprites.nex').write_bytes(b'built'); (Path(d)/'Game_report.txt').write_text(line)
                a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
                with patch.object(u, 'verified', return_value=known), patch.object(recstore, 'load', return_value=record), \
                     patch('nexclash.nxcout.package', return_value='Game.nxc'), redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(u.cmd_patch(a, build), code, output.getvalue())
                self.assertEqual('x.tap (the tape of the game: give it in the command, --tape FILE)' in output.getvalue(), code == 0)

    def test_patch_of_a_known_snapshot_that_stops_names_the_file(self):
        """An engine that needs a file the player has not put there: one line with the file and what it is, no traceback, and never 'not supported'."""
        from nexclash import recstore, userflow as u
        record = {'inputs': {'snapshot': {}, 'recordings': [{'name': 'c0.rzx'}, {'name': 'x_loading.scr'}, {'name': 'x_art.bin'}], 'tapes': [{'files': [{'name': 'x.tap'}]}]},
                  'rebuild': {'rzx': ['start.rzx']}}
        from skoolkit import SkoolKitError
        def unread(args):
            raise SkoolKitError('a/folder/c0.rzx: file not found')
        def lost(args):
            raise FileNotFoundError(2, 'No such file or directory', 'x_art.bin')
        def refused(args):
            raise ValueError('supply the release tape')
        cases = ((unread, ['c0.rzx (a recording of ours)'], ['x_art.bin', 'x.tap']), (lost, ['x_art.bin'], ['x_loading.scr', 'x.tap']), (refused, ['supply the release tape', 'x.tap', 'start.rzx', 'x_art.bin'], []),
                 (lambda args: False, ['x.tap'], []), (lambda args: None, ['x.tap'], []))
        for n, (build, named, unnamed) in enumerate(cases):
            with self.subTest(case=n), tempfile.TemporaryDirectory() as d:
                source = Path(d)/'Game.z80'; source.write_bytes(b'synthetic snapshot')
                known = {'snapshots': {md5(b'synthetic snapshot'): {'game': 'X', 'doc': 'x.md', 'record': 'x', 'nex': {'sprites': '0'}}}}
                a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
                with patch.object(u, 'verified', return_value=known), patch.object(recstore, 'load', return_value=record), \
                     redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(u.cmd_patch(a, build), 1)
                said = output.getvalue()
                self.assertIn('NXC       : not made - ', said); self.assertNotIn('not supported', said)
                for name in named:
                    self.assertIn(name, said)
                for name in unnamed:
                    self.assertNotIn(name, said)

    def test_patch_of_a_game_whose_plain_build_is_the_game(self):
        """An engine with no sprite file of its own (its released records say so): NAME.nex is the converted game. And a verified build that is older
        than the toolkit does not stop the patch."""
        from nexclash import nxcout, recstore, userflow as u
        made = [{'engine': 'renderer', 'outputs': {'plain': {}, 'enhanced': {}}}, {'engine': 'other', 'outputs': {'plain': {}, 'sprites': {}}}]
        with patch.object(recstore, 'all_records', return_value=made):
            self.assertEqual([nxcout.plain_is_default('Engine    : %s' % x) for x in ('renderer (x)', 'renderer; x', 'other', 'unknown')],
                             [True, True, False, False])
            m = nxcout.adopt_plain({'default': None, 'loading': None, 'plain': 'G.nex', 'colours': {'Loading': {'default': 'G_loading.nex'}, 'Enhanced': {}}},
                                   'Engine    : renderer')
            self.assertEqual((m['default'], m['loading'], list(m['colours'])), ('G.nex', 'G_loading.nex', ['Enhanced']))
            now = hashlib.sha256((ROOT/'nexclash'/'userflow.py').read_bytes()).hexdigest()[:16]      # stands for the engine of this game
            for verified_md5, newer, wanted in ((md5(b'built'), '0', 0), ('0', '0', 0), ('0', now, 1), (None, now, 0)):
                with self.subTest(verified=verified_md5, newer=newer), tempfile.TemporaryDirectory() as d:
                    source = Path(d)/'Game.z80'; source.write_bytes(b'synthetic snapshot')
                    known = {'snapshots': {md5(b'synthetic snapshot'): {'game': 'X', 'doc': 'x.md', 'nex': {'plain': verified_md5} if verified_md5 else {}}}}
                    def build(args):
                        (Path(d)/'Game.nex').write_bytes(b'built'); (Path(d)/'Game_report.txt').write_text('Engine    : renderer (x)\n')
                    a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
                    with patch.object(u, 'verified', return_value=known), patch.object(u, 'record_of', return_value={
                            'modules': ['userflow'], 'checked': {'deps': {'nexclash/userflow.py': newer, 'nexclash/nxcout.py': '0'}}}), \
                         patch.object(nxcout, 'package', return_value='Game.nxc') as package, redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(u.cmd_patch(a, build), wanted, output.getvalue())
                    self.assertEqual(package.called, not wanted)
                    self.assertNotIn('not supported', output.getvalue())
                    self.assertEqual('identical to the reference' in output.getvalue(), verified_md5 == md5(b'built'))

    def test_builds_the_engine_does_not_name_are_not_called_unbuilt(self):
        from nexclash import nxcout, userflow as u
        with tempfile.TemporaryDirectory() as d:
            source = Path(d)/'Other dump.z80'; source.write_bytes(b'synthetic snapshot')
            known = {'snapshots': {md5(b'synthetic snapshot'): {'game': 'X', 'doc': 'x.md', 'nex': {'plain': '0', 'speed': '1'}}}}
            def build(args):
                (Path(d)/'x.nex').write_bytes(b'1'); (Path(d)/'x_speed.nex').write_bytes(b'2')
                (Path(d)/'Other dump_report.txt').write_text('Engine    : x\nResult    : PASSED\n')
            a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
            with patch.object(u, 'verified', return_value=known), redirect_stdout(io.StringIO()) as output:
                self.assertEqual(u.cmd_patch(a, build), 4)
            self.assertIn('x.nex, x_speed.nex', output.getvalue()); self.assertNotIn('not built', output.getvalue())
            (Path(d)/'G_outputs.json').write_text(json.dumps({'default': 'G.nex', 'colours': {}, 'toggles': {'Music': 'G_music.nex'}}))
            self.assertEqual(nxcout.manifest(d, 'G', since=0)['toggles']['Music']['default'], 'G_music.nex')

    def test_a_record_without_a_software_line_still_gives_the_patch(self):
        from nexclash import nxcout
        record = {'name': 'x', 'status': {}, 'verified': {'date': '2026-12-01'}}
        with patch.object(nxcout, 'record_build', return_value=(record, None)):
            self.assertIn('NexClash record x', nxcout._record_proof('0', '0')['replay'])

    def test_patch_keeps_the_verified_build_when_its_own_recording_fails(self):
        """The build is the released one byte for byte, and the check of this run on a recording it made by itself FAILED: the patch is made. Any other
        sprite build with a FAILED line is refused, by `patch` and by the packager."""
        from nexclash import nxcout, userflow as u
        for made, default, wanted in ((b'released', None, 0), (b'other', None, 1), (b'released', 'Game_original_colours.nex', 0)):
            with self.subTest(made=made, default=default), tempfile.TemporaryDirectory() as d:
                source = Path(d)/'Game.z80'; source.write_bytes(b'synthetic snapshot')
                known = {'snapshots': {md5(b'synthetic snapshot'): {'game': 'X', 'doc': 'x.md', 'nex': {'plain': '0', 'sprites': md5(b'released')}}}}
                def build(args):
                    (Path(d)/'Game.nex').write_bytes(b'plain'); (Path(d)/'Game_sprites.nex').write_bytes(made)
                    if default:                 # the engine's default is another build; the record's is its colour set
                        (Path(d)/default).write_bytes(b'the original colours')
                        (Path(d)/'Game_outputs.json').write_text(json.dumps({'default': default, 'plain': 'Game.nex', 'colours': {'E': {'default': 'Game_sprites.nex'}}}))
                    (Path(d)/'Game_report.txt').write_text('Engine    : x\nVerify    : Game_auto.rzx FAILED\n')
                    return default is not None      # some engines also say so to the command
                a = types.SimpleNamespace(z80=str(source), out=d, allow_60hz=False)
                with patch.object(u, 'verified', return_value=known), patch.object(nxcout, 'make', side_effect=ValueError('reached')) as make, \
                     redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(u.cmd_patch(a, build), 4 if not wanted else 1, output.getvalue())     # 4: make() is not here, it was reached
                self.assertEqual(make.called, not wanted, output.getvalue())

    def test_shown_paths_survive_a_shell(self):
        import shlex
        from nexclash import userflow as u
        for path in ('/home/ann/games/x.z80', '/home/John Smith/a b/x (1983)[a].z80', "/tmp/O'Neil/x.z80", '/tmp/a$b/x.z80', '~x/y'):
            self.assertEqual(shlex.split(u.shown(path)), [path])
        with patch.object(u.os, 'name', 'nt'), patch.object(u.os, 'sep', chr(92)):
            self.assertEqual(shlex.split(u.shown(r'C:\My Games\x.z80')), ['C:/My Games/x.z80'])
            self.assertEqual(u.shown(r'C:\games\x.z80'), 'C:/games/x.z80')

    def test_selftest_does_not_accept_outputs_from_failed_command(self):
        entry = load('selftest.py')
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); script = root/'builder.py'
            script.write_text("import pathlib,sys; pathlib.Path(sys.argv[sys.argv.index('-o')+1]).write_bytes(b'expected'); print('failure after output', file=sys.stderr); sys.exit(7)")
            rec = {'name': 'test', 'inputs': {'snapshot': {'name': 'input.z80'}},
                   'rebuild': {'cmd': 'convert'}, 'outputs': {'plain': {'file': 'out.nex', 'md5': md5(b'expected')}}}
            lines = []
            with patch.object(entry, 'NEXCLASH', str(script)), patch.object(entry, 'checks', return_value=0), \
                 patch.object(entry, '_audit_check', return_value=0):
                bad = entry.rebuild(rec, d, lines)
            self.assertEqual(bad, 1, lines)
            self.assertTrue(any(line.startswith('OK') for line in lines))
            log = Path(next(line.split('log: ', 1)[1] for line in lines if line.startswith('FAIL command')))
            try:
                self.assertIn('failure after output', log.read_text())
            finally:
                log.unlink()

    def test_worktree_uses_the_real_git_permission_probe(self):
        entry = load('selftest.py')
        with repository() as (root, git):
            remote, worktree = root.parent/'remote.git', root.parent/'worktree'
            subprocess.run(['git', 'init', '--bare', str(remote)], check=True, capture_output=True)
            git('remote', 'add', 'origin', remote); git('worktree', 'add', '-b', 'linked', worktree)
            environment = dict(os.environ); environment.pop('NEXCLASH_MAINTAINER', None)
            self.assertTrue((worktree/'.git').is_file())
            with patch.object(entry, 'HERE', str(worktree)), patch.object(entry, '_PUSH', None), patch.dict(os.environ, environment, clear=True):
                self.assertTrue(entry.push_access())
            # --dry-run did not create a probe branch.
            result = subprocess.run(['git', '--git-dir', str(remote), 'show-ref', '--verify', 'refs/heads/selftest-push-probe'], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            git('remote', 'remove', 'origin')
            with patch.object(entry, 'HERE', str(worktree)), patch.object(entry, '_PUSH', None), patch.dict(os.environ, environment, clear=True):
                self.assertFalse(entry.push_access())

    def test_import_refusals_do_not_touch_checkout(self):
        module = load('tools/merge_contribution.py')
        for case in ['dirty', 'untracked', 'upstream', 'bad-hash', 'legacy', 'collision', 'bad-patch', 'traversal']:
            with self.subTest(case=case), repository() as (root, git):
                path = root.parent/'contribution.zip'
                kwargs = {}
                if case == 'dirty':
                    (root/'nexclash/shared.py').write_bytes(b'maintainer work')
                if case == 'untracked':
                    (root/'draft.txt').write_text('maintainer draft')
                if case == 'upstream':
                    (root/'nexclash/shared.py').write_bytes(b'upstream'); git('commit', '-am', 'upstream')
                if case == 'bad-hash': kwargs['corrupt'] = True
                if case == 'legacy': kwargs['legacy'] = True
                if case == 'collision': kwargs['originals'] = {'nexclash/shared.py': None}
                if case == 'bad-patch': kwargs['extras'] = {'patches/invalid.txt': b'not a patch'}
                if case == 'traversal':
                    kwargs.update(files={'nexclash/../escaped.py': b'escape'}, originals={'nexclash/../escaped.py': None})
                archive(path, **kwargs)
                before = (root/'nexclash/shared.py').read_bytes(); branch = git('branch', '--show-current')
                with patch.object(module, 'ROOT', str(root)), patch.object(sys, 'argv', ['merge', str(path), '--allow-shared', 'nexclash/shared.py']):
                    with self.assertRaises(ValueError): module.main()
                self.assertEqual((root/'nexclash/shared.py').read_bytes(), before)
                self.assertEqual(git('branch', '--show-current'), branch)
                self.assertNotIn('contrib-example', git('branch', '--list'))
                self.assertFalse((root/'contrib_reports').exists())

    def test_import_success_and_rollback(self):
        module = load('tools/merge_contribution.py')
        for fail in [False, True]:
            with self.subTest(fail=fail), repository() as (root, git):
                path = root.parent/'contribution.zip'; previous = git('branch', '--show-current')
                files = {'nexclash/shared.py': b'contributor', 'docs/new.md': b'new documentation'}
                archive(path, files, {'nexclash/shared.py': md5(b'original'), 'docs/new.md': None},
                        extras={'reports/run.txt': b'proof', 'patches/game.nxc': b'synthetic patch'})
                original = module.os.replace; calls = []
                def replace(source, destination):
                    calls.append(destination)
                    if fail and len(calls) == 2: raise OSError('injected write failure')
                    return original(source, destination)
                with patch.object(module, 'ROOT', str(root)), patch.object(sys, 'argv', ['merge', str(path), '--allow-shared', 'nexclash/shared.py', '--allow-shared', 'docs/new.md']), \
                     patch.object(module.os, 'replace', side_effect=replace), redirect_stdout(io.StringIO()):
                    if fail:
                        with self.assertRaises(OSError): module.main()
                    else: module.main()
                if fail:
                    self.assertEqual((root/'nexclash/shared.py').read_bytes(), b'original')
                    self.assertEqual(git('branch', '--show-current'), previous)
                    self.assertNotIn('contrib-example', git('branch', '--list'))
                    self.assertEqual(git('status', '--porcelain'), '')
                else:
                    self.assertEqual((root/'nexclash/shared.py').read_bytes(), b'contributor')
                    self.assertEqual(git('branch', '--show-current'), 'contrib-example')
                    self.assertEqual((root/'contrib_reports/contrib-example/run.txt').read_bytes(), b'proof')
                    self.assertEqual((root/'contrib_reports/contrib-example/game.nxc').read_bytes(), b'synthetic patch')

    def test_legacy_archive_can_add_a_new_file(self):
        module = load('tools/merge_contribution.py')
        with repository() as (root, git):
            path = root.parent/'legacy.zip'
            archive(path, files={'nexclash/new.py': b'new module'}, legacy=True)
            with patch.object(module, 'ROOT', str(root)), patch.object(sys, 'argv', ['merge', str(path), '--allow-shared', 'nexclash/new.py']), redirect_stdout(io.StringIO()):
                module.main()
            self.assertEqual((root/'nexclash/new.py').read_bytes(), b'new module')
            self.assertEqual((root/'nexclash/shared.py').read_bytes(), b'original')

    def test_import_branch_name_and_next_steps(self):
        module = load('tools/merge_contribution.py')
        with repository() as (root, git):
            path = root.parent/'named.zip'
            archive(path, files={'nexclash/new.py': b'new module'}, legacy=True)
            for bad in ('_x', 'a..b', 'a/b', 'x.lock'):
                with patch.object(module, 'ROOT', str(root)), patch.object(sys, 'argv', ['merge', str(path), '--branch', bad]):
                    with self.assertRaises(ValueError): module.main()
            out = io.StringIO()
            with patch.object(module, 'ROOT', str(root)), patch.object(sys, 'argv', ['merge', str(path), '--allow-shared', 'nexclash/new.py',
                                                                                    '--branch', 'intake-example']), redirect_stdout(out):
                module.main()
            self.assertEqual(git('branch', '--show-current'), 'intake-example')
            self.assertIn('NOT committed', out.getvalue())
            self.assertIn('generated views alone: tools/group_merge.py', out.getvalue())

    def test_export_import_roundtrip_on_another_worktree(self):
        from nexclash import userflow as u
        module = load('tools/merge_contribution.py')
        with repository() as (root, git):
            worktree = root.parent/'receiving'; git('worktree', 'add', '--detach', worktree, 'HEAD')
            (root/'nexclash/shared.py').write_bytes(b'contributor'); add_notes(root); git('add', '.'); git('commit', '-am', 'contribution')
            path = root.parent/'contribution.zip'
            a = types.SimpleNamespace(base=None, output=str(path), name='example', note='', report=[])
            with patch.object(u, 'ROOT', str(root)), patch.object(u, 'MANIFEST', str(root/'MANIFEST.json')), \
                 patch.object(u, 'CONTRIB', str(root/'absent.json')), redirect_stdout(io.StringIO()):
                self.assertEqual(u.cmd_contribute(a), 0)
            with zipfile.ZipFile(path) as z:
                meta = json.loads(z.read('CONTRIBUTION.json'))
                self.assertEqual(meta['base_files'], {'nexclash/shared.py': md5(b'original'), 'games/example.md': None})
                self.assertEqual(meta['source']['kind'], 'git')
            with patch.object(module, 'ROOT', str(worktree)), patch.object(sys, 'argv', ['merge', str(path), '--allow-shared', 'nexclash/shared.py']), redirect_stdout(io.StringIO()):
                module.main()
            self.assertEqual((worktree/'nexclash/shared.py').read_bytes(), b'contributor')


    # ---- review fixes (2026-11-12): data a build would lose, files a run should not touch ----

    @staticmethod
    def _snapshot(folder):
        """A 48K .z80 (version 1, uncompressed): PC 0x8000, SP 0xFF00, empty RAM. No game data."""
        head = bytearray(30)
        head[6:8] = (0x8000).to_bytes(2, 'little'); head[8:10] = (0xFF00).to_bytes(2, 'little')
        path = Path(folder)/'empty.z80'
        path.write_bytes(bytes(head) + bytes(49152))
        return path

    @staticmethod
    def _patch(**changes):
        base = dict(stub_extra=b'', hook_page_data=b'', extra_banks={}, setup_call=None, uses_printer_buffer=False,
                    apply=lambda snap: None)
        return types.SimpleNamespace(**dict(base, **changes))

    def test_convert_refuses_patch_data_it_would_lose(self):
        from nexclash import z80tonex as zt
        with tempfile.TemporaryDirectory() as d:
            z80, out = self._snapshot(d), Path(d)/'out.nex'
            zt.convert(str(z80), str(out), quiet=True, patch=self._patch(
                stub_extra=bytes(0x1000), hook_page_data=bytes(0x2000), extra_banks={11: bytes(16384), 1: b'x', 0: bytes(16384)}))   # 0: a game bank, replaced
            self.assertTrue(out.is_file())
            zt.convert(str(z80), str(out), quiet=True, patch=self._patch(stub_extra=bytes(0x3000)))   # no hook page: fits
            for lost in (dict(stub_extra=bytes(0x1001), hook_page_data=b'x'),      # the hook page would overwrite it
                         dict(stub_extra=bytes(0x3001)),                           # past the end of the stub bank
                         dict(hook_page_data=bytes(0x2001)),
                         dict(extra_banks={zt.STUB_BANK: b'x'}),                   # the stub is written over it
                         dict(extra_banks={11: bytes(16385)})):
                with self.subTest(lost=sorted(lost)), self.assertRaises(ValueError):
                    zt.convert(str(z80), str(out), quiet=True, patch=self._patch(**lost))

    def test_evidence_file_is_rewritten_only_when_something_is_learned(self):
        entry = load('nexclash/buildcore.py')
        with tempfile.TemporaryDirectory() as d:
            evidence = Path(d)/'evidence.json'
            text = '{"fp": {"game": "G", "stack_low_water": 40000, "source": "first"}}'   # not json.dump's layout
            evidence.write_text(text)
            with patch.object(entry, 'EVIDENCE', str(evidence)):
                entry._learn('fp', 'G', 40000, 'same')
                entry._learn('fp', 'G', 41000, 'higher')
                self.assertEqual(evidence.read_text(), text)                    # nothing learned: not a byte changed
                entry._learn('fp', 'G', 39000, 'lower')
                self.assertEqual(json.loads(evidence.read_text())['fp'], {'game': 'G', 'stack_low_water': 39000, 'source': 'lower'})
                entry._learn('new', 'H', 50000, 'first')
                self.assertEqual(json.loads(evidence.read_text())['new']['stack_low_water'], 50000)
            self.assertEqual(sorted(x.name for x in Path(d).iterdir()), ['evidence.json'])   # no temporary file left

    def test_rw_simulator_refuses_a_skoolkit_it_cannot_patch(self):
        from nexclash import dizzy6
        import skoolkit.simulator as sm
        self.assertTrue(dizzy6._rw_simulator_())                                # this SkoolKit: patched
        with tempfile.TemporaryDirectory() as d:
            other = Path(d)/'simulator.py'
            other.write_text(Path(sm.__file__).read_text().replace('> 0x3FFF', '> 16383'))
            with patch.object(sm, '__file__', str(other)), self.assertRaises(RuntimeError):
                dizzy6._rw_simulator_()

    def test_gunrunner_palette_has_no_machine_default(self):
        from nexclash import gunrunner
        with patch.dict(os.environ), self.assertRaises(ValueError):
            os.environ.pop('EMU256', None)
            gunrunner.palette_rgb()


    def test_every_detector_answers_for_48k_and_128k_snapshots(self):
        """engines.find asks each detector in turn, so one that raises on a machine it does not build stops every
        game listed after it (Highway Encounter's, first in the table, read SkoolKit's bank 0, which a version 2 or 3
        48K .z80 does not have: Atic Atac and Starquake no longer built)."""
        from skoolkit.snapshot import Snapshot
        from nexclash import engines
        def z80(folder, name, hardware, modify, pages):
            ext = bytearray(54); ext[0:2] = (0x8000).to_bytes(2, 'little'); ext[2] = hardware; ext[5] = 0x80 if modify else 0
            head = bytearray(30); head[8:10] = (0x7F00).to_bytes(2, 'little')
            body = b''.join(b'\xff\xff' + bytes((page,)) + bytes(16384) for page in pages)
            path = Path(folder)/name
            path.write_bytes(bytes(head) + (54).to_bytes(2, 'little') + bytes(ext) + body)
            return path
        with tempfile.TemporaryDirectory() as d:
            for name, hardware, modify, pages in (('48k.z80', 0, False, (4, 5, 8)), ('128k.z80', 4, False, range(3, 11))):
                snap = Snapshot.get(str(z80(d, name, hardware, modify, pages)))
                args = types.SimpleNamespace(z80=str(Path(d)/name), engine=None, altrom_fill=None)
                with self.subTest(snapshot=name):
                    self.assertIsNone(engines.find(snap, args))             # empty RAM: no engine, and no exception
            version1 = Snapshot.get(str(self._snapshot(d)))                 # SkoolKit keeps its top 16K in bank 0
            self.assertIsNone(engines.find(version1, types.SimpleNamespace(z80='empty.z80', engine=None, altrom_fill=None)))


    def test_iff_audit_takes_a_marked_and_stored_read_of_i_as_a_value(self):
        from nexclash import hooklib
        nops = '        nop\n' * 5                                             # keeps the reads out of each other's window
        with tempfile.TemporaryDirectory() as d:
            (Path(d)/'asm').mkdir()
            (Path(d)/'asm/t.asm').write_text(
                '        ld a,i   ; I as a value\n        push af\n' + nops +     # marked, but pushed: an IFF read
                '        ld a,i\n        ld (V),a\n' + nops +                    # stored, but not marked
                '        ld a,i   ; I as a value\n        ld (V),a\n')           # marked and stored
            self.assertEqual([verdict for *_, verdict in hooklib.iff_audit(d)], ['once', 'once', 'value'])


    # ---- second review (2026-11-12) ----

    def _recording(self, folder, frames=3):
        """An RZX of the empty snapshot (NOPs from 0x8000), `frames` frames of 100 fetches, no port reads."""
        from nexclash import rzx
        path = Path(folder)/'empty.rzx'
        rzx.write_rzx(str(path), [(self._snapshot(folder).read_bytes(), [(100, [])] * frames)])
        return path

    def test_replays_put_skoolkit_rzxplay_back(self):
        import skoolkit.rzxplay as rzxplay
        from nexclash import analyse
        before = rzxplay.Simulator, rzxplay.CSimulator
        with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
            result = analyse.analyse(None, str(self._recording(d)), 0xFF00)
        self.assertTrue(result['rd'][0x8000])                                   # the replay ran
        self.assertEqual((rzxplay.Simulator, rzxplay.CSimulator), before)       # and left no class of its own behind

    def test_read_filter_keeps_the_wanted_reads_and_drops_the_rest(self):
        from nexclash import simrun
        def reads(read_filter):
            seen = set()
            hooks = types.SimpleNamespace(on_read=lambda a, pc, mem: seen.add(a))
            if read_filter:
                hooks.read_filter = read_filter
            with tempfile.TemporaryDirectory() as d, redirect_stdout(io.StringIO()):
                simrun.play_rzx(str(self._recording(d)), hooks)
            return seen
        everything = reads(None)
        self.assertGreater(len(everything), 50)
        self.assertEqual(reads((0x8003, {0x8010, 0x4000})), {a for a in everything if a < 0x8003 or a == 0x8010})

    def test_rzx_walk_refuses_a_damaged_block(self):
        from nexclash import rzx
        with tempfile.TemporaryDirectory() as d:
            good = self._recording(d)
            self.assertEqual(rzx.strip(str(good), str(Path(d)/'s.rzx')), 0)
            bad = Path(d)/'bad.rzx'
            bad.write_bytes(good.read_bytes() + b'\x80\x00\x00\x00\x00')          # a block of length 0: the walk stood still
            for walk in (lambda: rzx.strip(str(bad), str(Path(d)/'o.rzx')), lambda: rzx.merge([str(good), str(bad)], str(Path(d)/'m.rzx'))):
                with self.assertRaises(ValueError):
                    walk()
            none = Path(d)/'none.rzx'
            none.write_bytes(good.read_bytes()[:10])                             # no snapshot at all
            self.assertEqual(rzx.strip(str(none), str(Path(d)/'n.rzx')), 0)

    def test_a_caught_negative_control_does_not_fail_the_report(self):
        for module in ('fwd128', 'magicland128', 'yolk128', 'tid128'):
            source = (ROOT/'nexclash'/(module + '.py')).read_text()
            line = source[source.index("say('Negative  :"):].split('\n\n')[0]
            with self.subTest(module=module):
                self.assertIn("replace('MISMATCH', 'difference')", line)


if __name__ == '__main__':
    unittest.main(verbosity=2)
