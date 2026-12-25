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
                self.assertEqual(result, 1 if outcome == 'failed' else 0 if outcome in ('new', 'identical-rewrite') else 2)
                self.assertEqual(package.called, outcome in ('new', 'identical-rewrite'))
                if outcome in ('failed', 'unchanged'):
                    self.assertEqual(sprite.read_bytes(), b'previous')
                    self.assertNotIn('PATCHED:', output.getvalue())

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
