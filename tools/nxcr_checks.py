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

    def make(self):
        with patch.object(nxc, 'ZX0_DIR', nxcout.zx0_dir()):
            return nxc.make(str(self.game), str(self.build),
                            dict(title='Synthetic', file=self.game.name), {})[0]

    def publish(self, data):
        return nxcr.publish(self.output, data, [self.game], declarations=self.features)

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
        with self.assertRaisesRegex(ValueError, 'Missing contributor recipe'):
            userflow.contribution_pair(report)
        report.write_text('NXC       : disabled (--no-nxc)\n')
        self.assertEqual(userflow.contribution_pair(report), [])
