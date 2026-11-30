"""Run with python -m unittest nexclash.pixel_ownership_test."""
import unittest

from .pixel_ownership import EMPTY_ROW, OwnerPlane, Tile, sprite_changes, sprite_tiles


class OwnershipTest(unittest.TestCase):
    def setUp(self):
        self.live = OwnerPlane(2)
        self.saved = OwnerPlane(2)
        self.live.plot(0, 0xf0, 0xa0, 1, 7, 0)
        self.saved.copy(0, self.live, 0, 2)

    def tiles(self):
        return sprite_tiles(self.live, 2, 1, lambda x, y: x, 255)

    def test_owner_and_black_pattern(self):
        expected = bytes([7, 0, 7, 0] + [255] * 252)
        self.assertEqual(self.tiles(), {Tile(1, 0, 0): expected})

    def test_partial_erase_including_unchanged_black(self):
        self.live.plot(0, 0x60, 0, 0, 7, 0)
        self.assertEqual(self.live.rows[0], (263, 0, 0, 256, 0, 0, 0, 0))
        self.assertEqual(self.saved.rows[0][:4], (263, 256, 263, 256))

    def test_masked_restore_from_other_owner(self):
        self.live.plot(0, 255, 255, 2, 3, 0)
        self.live.plot(0, 0x30, 0x20, 3, 6, 0, self.saved.rows[0])
        self.assertEqual(self.live.rows[0], (263, 256, 774, 768, 0, 0, 0, 0))

    def test_or_onto_lit_pixel_and_scenery_colours(self):
        self.live.plot(1, 255, 0x80, 0, 5, 2)
        self.live.plot(1, 0x80, 0x80, 9, 4, 0)
        self.assertEqual(self.live.rows[1], (2308,) + (2,) * 7)

    def test_overlap_directions(self):
        p = OwnerPlane(4)
        for i in range(4):
            p.plot(i, 255, 255, 0, i, 0)
        p.copy(1, p, 0, 3)
        self.assertEqual([row[0] for row in p.rows], [0, 0, 0, 0])
        p.plot(3, 255, 255, 0, 9, 0)
        p.copy(0, p, 1, 3, backwards=True)
        self.assertEqual([row[0] for row in p.rows], [9, 9, 9, 9])

    def test_negative_missed_erase(self):
        # Broken event stream drops the erase. Independent expected pattern has two holes.
        expected = bytes([7, 255, 255, 0] + [255] * 252)
        self.assertNotEqual(self.tiles()[Tile(1, 0, 0)], expected)
        self.live.plot(0, 0x60, 0, 0, 0, 0)
        self.assertEqual(self.tiles()[Tile(1, 0, 0)], expected)

    def test_negative_wrong_owner_on_restore(self):
        self.live.plot(0, 0xf0, 0xa0, 2, 7, 0)
        # Same colours. The broken restore uses live owners as its source.
        self.live.plot(0, 0, 0, 0, 0, 0)
        expected = {Tile(1, 0, 0)}
        self.assertNotEqual(set(self.tiles()), expected)
        self.live.copy(0, self.saved, 0, 1)
        self.assertEqual(set(self.tiles()), expected)

    def test_negative_removed_sprite_still_visible(self):
        screen = self.tiles()
        self.live.plot(0, 0, 0, 0, 0, 0, EMPTY_ROW)
        updates, hides = sprite_changes(screen, self.tiles())
        screen.update(updates)  # broken publisher omits disables
        self.assertNotEqual(screen, {})
        for key in hides:
            del screen[key]
        self.assertEqual(screen, {})

    def test_grouped_particles_share_a_pattern_and_retire(self):
        plane = OwnerPlane(32)
        for pixel in range(172):
            row, col = divmod(pixel, 16)
            index = 2*row + col//8
            mask = 128 >> (col%8)
            plane.plot(index, mask, mask, pixel+1, pixel%15, 0)
        def tiles(group):
            return sprite_tiles(plane, 2, 16, lambda x, y: 2*y+x, 255, group_owners=group)
        self.assertEqual(len(tiles(False)), 172)
        packed = tiles(True)
        self.assertEqual(packed, {Tile(None, 0, 0): bytes(i%15 for i in range(172)) + bytes([255])*84})
        plane.copy(0, OwnerPlane(32), 0, 32)
        self.assertEqual(sprite_changes(packed, tiles(True)), ({}, {Tile(None, 0, 0)}))

    def test_bad_copy_is_atomic(self):
        with self.assertRaises(ValueError):
            self.live.copy(0, self.saved, 1, 2)
        self.assertEqual(self.live.rows, self.saved.rows)
