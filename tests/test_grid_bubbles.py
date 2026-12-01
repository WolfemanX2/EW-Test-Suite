# -*- coding: utf-8 -*-
"""lib/grid_bubbles.py: which side each grid end is on, and where its ends go (no Revit needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import grid_bubbles as gb  # noqa: E402

RECT = (0.0, 0.0, 10.0, 6.0)


def close(a, b):
    return abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9


class PlanGrid(unittest.TestCase):
    def test_vertical_grid_drawn_upwards(self):
        p0, s0, p1, s1 = gb.plan_grid((4, -20), (4, 50), RECT)
        self.assertEqual((s0, s1), (gb.BOTTOM, gb.TOP))
        self.assertTrue(close(p0, (4, 0)) and close(p1, (4, 6)))

    def test_direction_is_kept(self):
        p0, s0, p1, s1 = gb.plan_grid((4, 50), (4, 1), RECT)       # drawn downwards, short of the edge
        self.assertEqual((s0, s1), (gb.TOP, gb.BOTTOM))
        self.assertTrue(close(p0, (4, 6)) and close(p1, (4, 0)))

    def test_horizontal_grid(self):
        p0, s0, p1, s1 = gb.plan_grid((12, 3), (-1, 3), RECT)
        self.assertEqual((s0, s1), (gb.RIGHT, gb.LEFT))
        self.assertTrue(close(p0, (10, 3)) and close(p1, (0, 3)))

    def test_angled_grid_leaves_through_the_edges_it_crosses(self):
        _p0, s0, _p1, s1 = gb.plan_grid((0, 1), (1, 2), RECT)       # y = x + 1: enters left, leaves top
        self.assertEqual((s0, s1), (gb.LEFT, gb.TOP))

    def test_grid_outside(self):
        self.assertIsNone(gb.plan_grid((20, 0), (20, 1), RECT))
        self.assertIsNone(gb.plan_grid((0, 0), (0, 0), RECT))


class Grow(unittest.TestCase):
    def test_grow_and_shrink(self):
        self.assertEqual(gb.grow(RECT, 1.0), (-1.0, -1.0, 11.0, 7.0))
        self.assertEqual(gb.grow(RECT, -1.0), (1.0, 1.0, 9.0, 5.0))
        self.assertIsNone(gb.grow(RECT, -3.0))

    def test_grid_near_the_edge_reaches_past_it(self):
        # v1 bug: a grid 0.5 ft inside the crop was called "outside" once the crop shrank by the offset
        p0, s0, p1, s1 = gb.plan_grid((9.5, 1), (9.5, 2), gb.grow(RECT, 4.0))
        self.assertEqual((s0, s1), (gb.BOTTOM, gb.TOP))
        self.assertTrue(close(p0, (9.5, -4)) and close(p1, (9.5, 10)))

    def test_bounds(self):
        self.assertEqual(gb.bounds([(1, 5), (-2, 3), (4, -1)]), (-2, -1, 4, 5))
        self.assertIsNone(gb.bounds([]))


class PerSide(unittest.TestCase):
    def test_grow_per_side(self):
        d = {gb.LEFT: 1.0, gb.RIGHT: 2.0, gb.TOP: 3.0, gb.BOTTOM: 0.5}
        self.assertEqual(gb.grow(RECT, d), (-1.0, -0.5, 12.0, 9.0))

    def test_missing_sides_are_zero(self):
        self.assertEqual(gb.grow(RECT, {gb.TOP: 1.0}), (0.0, 0.0, 10.0, 7.0))

    def test_scale(self):
        self.assertEqual(gb.scale_distances(0.5, 96)[gb.LEFT], 48.0)
        self.assertEqual(gb.scale_distances({gb.TOP: 0.25}, 48)[gb.TOP], 12.0)
        self.assertEqual(gb.scale_distances({gb.TOP: 0.25}, 48)[gb.BOTTOM], 0.0)


class Title(unittest.TestCase):
    def test_width_matches_the_ends(self):
        ox, oy, length = gb.title_layout((1.0, 2.0), [1.5, 3.0, 2.0], (0.1, -0.05), 0.4, True, None)
        self.assertAlmostEqual(ox, 0.5)
        self.assertAlmostEqual(length, 1.5)
        self.assertEqual(oy, -0.05)                 # height kept

    def test_gap_only(self):
        self.assertEqual(gb.title_layout((1.0, 2.0), [], (0.1, -0.05), 0.4, False, 0.02), (0.1, -0.02, 0.4))


class Offset(unittest.TestCase):
    def test_plain_numbers_are_inches(self):
        self.assertAlmostEqual(gb.parse_offset(None, "0.5"), 0.5 / 12)
        self.assertAlmostEqual(gb.parse_offset(None, "3/8"), 0.375 / 12)
        self.assertEqual(gb.parse_offset(None, ""), 0.0)


if __name__ == "__main__":
    unittest.main()
