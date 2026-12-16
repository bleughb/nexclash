"""Exercise paired NXC/NXCR output with a synthetic Spectrum game."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from nexclash import nxc, nxcout, nxcr, userflow


class RecipeChecks(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.game = self.folder / 'original.z80'
        self.output = self.folder / 'example.nxc'
        header = bytearray(30)
        header[7] = 0x80
        self.game.write_bytes(header + bytes(3 * nxc.BANK))
        header = bytearray(512)
        header[:8] = b'NextV1.2'
        header[9] = 3
        for bank in [0, 2, 5]:
            header[18 + bank] = 1
        self.build = self.folder / 'build.nex'
        self.build.write_bytes(header + bytes(3 * nxc.BANK))
        self.asset = dict(kind='fonts', label='Glyph', file='glyph.png', access='editable',
                          codec='nxcr.mono@1', params=dict(width=8, height=8),
                          spans=[dict(bank=5, offset=0, length=8)])
        self.features = dict(font=dict(binding='base', effect='display', label='Font',
                                       verification='Check glyph', description='Single glyph',
                                       categories=['fonts', 'sprites'], mapped=dict(glyph=self.asset)))

    def make(self, title='Synthetic'):
        with patch.object(nxc, 'ZX0_DIR', nxcout.zx0_dir()):
            return nxc.make(str(self.game), str(self.build),
                            dict(title=title, file=self.game.name), {})[0]

    def publish(self, data):
        return nxcr.publish(self.output, data, [self.game], declarations=self.features)

    def test_untitled_patch_uses_output_stem(self):
        data = self.make(title=None)
        self.assertIsNone(nxc.check_key(data, self.game.read_bytes()).target['title'])
        recipe = json.loads(self.publish(data).read_bytes())
        self.assertEqual(recipe['game']['title'], self.output.stem)
        self.assertEqual(nxc.apply(self.output.read_bytes(), game=self.game.read_bytes()), self.build.read_bytes())

    def test_edited_patch_is_preserved_with_its_original_recipe(self):
        data = self.make()
        recipe = self.publish(data)
        before = recipe.read_bytes()
        edited = bytearray(self.build.read_bytes())
        edited[512] ^= 0x80
        self.build.write_bytes(edited)
        replacement = self.make()
        self.output.write_bytes(replacement)
        with self.assertRaisesRegex(ValueError, 'Keeping existing patch'):
            self.publish(data)
        self.assertEqual(self.output.read_bytes(), replacement)
        self.assertEqual(recipe.read_bytes(), before)

    def test_one_pixel_round_trip_and_mask(self):
        original = self.make()
        recipe = self.publish(original)
        first = json.loads(recipe.read_bytes())
        self.assertEqual(first['views']['base']['coverage']['sprites'], 'unmapped')
        self.assertIn('music', first['catalogue']['unassessed_categories'])
        self.assertEqual(first['assets']['glyph']['owner'], 'base')
        edited = bytearray(nxc.apply(original, game=self.game.read_bytes()))
        edited[512] ^= 0x80
        self.build.write_bytes(edited)
        rebuilt = self.make()
        self.publish(rebuilt)
        second = json.loads(recipe.read_bytes())
        self.assertEqual(nxc.apply(rebuilt, game=self.game.read_bytes()), edited)
        self.assertEqual(first['views'], second['views'])
        self.assertEqual(first['revision'], second['revision'])
        self.assertEqual(second['catalogue']['patch_sha256'], nxcr.digest(rebuilt))
        edited[520] ^= 1  # immediately outside the glyph
        self.build.write_bytes(edited)
        self.publish(self.make())
        third = json.loads(recipe.read_bytes())
        self.assertNotEqual(second['views']['base']['banks_sha256'], third['views']['base']['banks_sha256'])
        self.assertEqual(third['revision'], second['revision'] + 1)

    def test_preserve_previous_pair_and_manual_recipe(self):
        data = self.make()
        recipe = self.publish(data)
        prior = recipe.read_bytes()
        replace = nxcr.os.replace
        def fail_patch(source, dest):
            if dest == self.output:
                raise OSError('simulated publish failure')
            replace(source, dest)
        with patch.object(nxcr.os, 'replace', side_effect=fail_patch), self.assertRaises(OSError):
            self.publish(self.make())
        self.assertEqual(prior, recipe.read_bytes())
        self.assertEqual(data, self.output.read_bytes())
        doc = json.loads(prior)
        doc['credits'].append(dict(who='Artist', role='Contributor'))
        recipe.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, 'Keeping existing contributor'):
            self.publish(self.make())
        self.assertEqual(data, self.output.read_bytes())
        self.assertEqual(json.loads(recipe.read_bytes()), doc)

    def test_contribution_carries_exact_pair(self):
        data = self.make()
        recipe = self.publish(data)
        report = self.folder / 'start_report.txt'
        report.write_text('NXCR      : example.nxcr\n')
        self.assertEqual(userflow.contribution_pair(report), [self.output, recipe])
        self.output.write_bytes(b'other')
        with self.assertRaisesRegex(ValueError, 'does not match'):
            userflow.contribution_pair(report)
        recipe.unlink()
        with self.assertRaisesRegex(ValueError, 'Missing or oversized build artifact'):
            userflow.contribution_pair(report)
        report.write_text('NXC       : disabled (--no-nxc)\n')
        self.assertEqual(userflow.contribution_pair(report), [])

    def test_early_exit_report_cannot_claim_previous_export(self):
        data = self.make()
        self.publish(data)
        report = self.folder / 'example_report.txt'
        for text in ('Result    : PASSED\n', 'Result    : FAILED\n',
                     'NXC       : 5 selections rebuilt\n', ''):
            with self.subTest(report=text):
                report.write_text(text)
                self.assertEqual(userflow.contribution_pair(report), [])
        # Older success reports explicitly name the .nxc. Only that file was published by that run.
        report.write_text(f'NXC       : {self.output.name}  {len(data)} bytes; applied to original.z80\n')
        self.assertEqual(userflow.contribution_pair(report), [self.output])

    def test_older_report_refuses_a_newer_valid_pair(self):
        first = self.make()
        recipe = self.publish(first)
        report = self.folder / 'example_report.txt'
        report.write_text(f'NXCR      : {recipe.name}\nNXC SHA256: {nxcr.digest(first)}\n')
        self.assertEqual(userflow.contribution_pair(report), [self.output, recipe])
        self.publish(self.make())
        with self.assertRaisesRegex(ValueError, 'does not match the build report'):
            userflow.contribution_pair(report)

    def test_translations_without_original_graphics(self):
        """A game with no colour to clash (a monochrome one): English and its language sets, no Original graphics."""
        from types import SimpleNamespace
        def variant(name, edits):
            data = bytearray(self.build.read_bytes())
            for pos, value in edits:
                data[512 + pos] = value
            path = self.folder / (name + '.nex')
            path.write_bytes(data)
            return str(path)
        variant('original_sprites', [])
        builds = {None: variant('ru', [(64, 22)])}
        args = SimpleNamespace(z80=str(self.game), out=str(self.folder), nex=True, title='Example',
                               nxc_language_profile={'translations': {'Russian': {'code': 'ru', 'builds': builds}}})
        dest = Path(nxcout.package(args))
        data = dest.read_bytes()
        self.assertFalse(nxc.stock_graphics(data))
        self.assertEqual({e['name'].decode('ascii') for e in nxc.offered(data, nxc.KIND_LANGUAGE)}, {'Russian'})
        self.assertEqual(nxc.inf1_value(data, 'game_language_name'), b'English')
        doc = json.loads(dest.with_suffix('.nxcr').read_bytes())
        self.assertEqual(set(doc['views']), {'plain', 'base', 'set-0'})   # with the fix off, the player's own game
        builds['Original graphics'] = builds[None]       # a route the patch does not offer
        with self.assertRaisesRegex(ValueError, 'reference build for every graphics choice'):
            nxcout.language_options(args.nxc_language_profile, {})

    def test_package_passes_pending_assets_and_coverage(self):
        """package() gives the recipe the pending assets (made from the finished patch) and the coverage hook."""
        from types import SimpleNamespace
        data = bytearray(self.build.read_bytes())
        data[512 + 64] = 22
        (self.folder / 'ru.nex').write_bytes(data)
        (self.folder / 'original_sprites.nex').write_bytes(self.build.read_bytes())
        seen = []
        table = dict(label='A table', kind='sprites', view='base', owner='base', access='editable', file='table.csv',
                     codec='nxc.u16-table@1', requires=['nxcr.pack-entry@1'], params={},
                     spans=[dict(bank=5, offset=0, length=8)])

        words = dict(table, label='Its words', kind='text', view='set-0', owner=0, file='words.txt',
                     codec='nxc.byte-lines@1', params=dict(terminator=255, lines=1), spans=[dict(bank=5, offset=16, length=4)])

        def pending(patch_bytes, pack_name):
            seen.append((patch_bytes, pack_name))
            return {'table': table, 'words': words}
        args = SimpleNamespace(z80=str(self.game), out=str(self.folder), nex=True, title='Example',
                               nxc_language_profile={'translations': {'Russian': {
                                   'code': 'ru', 'builds': {None: str(self.folder / 'ru.nex')}}}},
                               nxcr_pending=pending, nxcr_coverage=lambda sets, cov: dict(cov, sprites='complete'))
        dest = Path(nxcout.package(args))
        doc = json.loads(dest.with_suffix('.nxcr').read_bytes())
        self.assertEqual(seen, [(dest.read_bytes(), None)])
        self.assertEqual(doc['pending_assets'], {'table': table, 'words': words})
        masks = {v: doc['views'][v]['mask'] for v in ('plain', 'base', 'set-0')}
        self.assertEqual([table['spans'][0] in masks[v] for v in masks], [False, True, True])   # every view it is in
        self.assertEqual([words['spans'][0] in masks[v] for v in masks], [False, False, True])  # its set's views
        self.assertEqual(doc['views']['base']['coverage']['sprites'], 'complete')
        self.assertNotIn('sprites', doc['views']['plain']['coverage'])

    def test_translations_through_normal_paired_export(self):
        from types import SimpleNamespace
        from nexclash.machine import Refused
        def variant(name, edits):
            data = bytearray(self.build.read_bytes())
            for pos, value in edits:
                data[512 + pos] = value
            path = self.folder / (name + '.nex')
            path.write_bytes(data)
            return str(path)
        variant('original_sprites', [])
        painted = [(32, 4)]
        stock = [(32, 7)]
        russian = [(64, 22)]
        variant('original_painted', painted)
        translations = {None: variant('ru', russian),
                        'Painted': variant('ru-paint', painted + russian),
                        'Original graphics': variant('ru-stock', stock + russian)}
        args = SimpleNamespace(z80=str(self.game), out=str(self.folder), nex=True, title='Example',
                               nxc_language_profile={'stock': variant('stock', stock),
                                                     'translations': {'Russian': {'code': 'ru', 'builds': translations}}})
        dest = Path(nxcout.package(args))
        doc = json.loads(dest.with_suffix('.nxcr').read_bytes())
        self.assertEqual(len(doc['views']), 6)
        self.assertNotIn('plain', doc['views'])
        self.assertEqual(doc['catalogue']['patch_info']['game_language_name'], 'English')
        original = dest.read_bytes()
        translations['Original graphics'] = translations['Painted']
        with self.assertRaisesRegex(Refused, 'differs from its reference'):
            nxcout.package(args)
        self.assertEqual(dest.read_bytes(), original)
