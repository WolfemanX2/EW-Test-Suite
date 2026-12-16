# -*- coding: utf-8 -*-
"""lib/duplicate_tags.py: which tags overlap, how they group, and which one is kept (no Revit needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import duplicate_tags as dt  # noqa: E402
import ew_common as ec  # noqa: E402


class Overlaps(unittest.TestCase):
    def test_stacked_tags_overlap(self):
        self.assertTrue(dt.overlaps((0, 0, 2, 1), (0, 0, 2, 1)))

    def test_partial_overlap(self):
        self.assertTrue(dt.overlaps((0, 0, 2, 1), (1.5, 0.5, 3, 2)))

    def test_touching_is_not_overlap(self):
        self.assertFalse(dt.overlaps((0, 0, 2, 1), (2, 0, 4, 1)))

    def test_apart(self):
        self.assertFalse(dt.overlaps((0, 0, 2, 1), (0, 3, 2, 4)))


class Clusters(unittest.TestCase):
    def test_chain_is_one_group(self):
        rects = {1: (0, 0, 2, 1), 2: (1.5, 0, 3.5, 1), 3: (3, 0, 5, 1)}     # 1-2, 2-3 overlap; 1-3 don't
        self.assertEqual(dt.clusters([1, 2, 3], rects), [[1, 2, 3]])

    def test_lone_tag_left_out(self):
        rects = {1: (0, 0, 2, 1), 2: (0.1, 0.1, 2, 1), 3: (10, 10, 12, 11)}
        self.assertEqual(dt.clusters([1, 2, 3], rects), [[1, 2]])

    def test_two_separate_groups(self):
        rects = {1: (0, 0, 1, 1), 2: (0, 0, 1, 1), 3: (5, 5, 6, 6), 4: (5, 5, 6, 6)}
        self.assertEqual(dt.clusters([1, 2, 3, 4], rects), [[1, 2], [3, 4]])

    def test_missing_box_ignored(self):
        self.assertEqual(dt.clusters([1, 2], {1: (0, 0, 1, 1), 2: None}), [])


class Keeper(unittest.TestCase):
    def test_oldest_and_newest(self):
        self.assertEqual(dt.keeper([7, 3, 9]), 3)
        self.assertEqual(dt.keeper([7, 3, 9], dt.KEEP_NEWEST), 9)

    def test_pinned_wins(self):
        self.assertEqual(dt.keeper([7, 3, 9], dt.KEEP_OLDEST, pinned=[9]), 9)
        self.assertEqual(dt.keeper([7, 3, 9], dt.KEEP_NEWEST, pinned=[3, 7]), 7)


class RectOfPoints(unittest.TestCase):
    def test_plan_view(self):
        r = ec.rect_of_points([(1, 2, 0), (3, 5, 9)], (0, 0, 0), (1, 0, 0), (0, 1, 0))
        self.assertEqual(r, (1, 2, 3, 5))

    def test_section_looking_north(self):     # right = +X, up = +Z: Y (depth) is ignored
        r = ec.rect_of_points([(1, 50, 2), (3, -50, 4)], (0, 0, 0), (1, 0, 0), (0, 0, 1))
        self.assertEqual(r, (1, 2, 3, 4))


if __name__ == "__main__":
    unittest.main()
