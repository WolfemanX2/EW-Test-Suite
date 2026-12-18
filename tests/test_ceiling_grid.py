# -*- coding: utf-8 -*-
"""lib/ceiling_grid.py: tile size from a pattern, tile centers, and a grid from two picked corners (no Revit needed)."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import ceiling_grid as cg  # noqa: E402


def close(a, b, tol=1e-9):
    return all(abs(x - y) < tol for x, y in zip(a, b))


class PatternAxes(unittest.TestCase):
    def test_2x4(self):
        self.assertEqual(cg.pattern_axes([(0.0, 2.0, 0), (math.pi / 2, 4.0, 0)]), (0.0, 2.0, 4.0))

    def test_needs_crossing_grids(self):
        self.assertIsNone(cg.pattern_axes([(0.0, 2.0, 0)]))
        self.assertIsNone(cg.pattern_axes([(0.0, 2.0, 0), (math.pi / 4, 2.0, 0)]))

    def test_plain_grids_preferred_over_dashed(self):
        grids = [(0.0, 0.5, 2), (0.0, 2.0, 0), (math.pi / 2, 2.0, 0)]
        self.assertEqual(cg.pattern_axes(grids), (0.0, 2.0, 2.0))


class Tiles(unittest.TestCase):
    def test_move_to_center_of_own_tile(self):
        g = cg.TileGrid(0.0, 4.0, 2.0, cu=1.0, cv=0.5)      # tile centers at x = 1 + 4k, y = 0.5 + 2k
        self.assertTrue(close(g.move(2.6, 1.2), (-1.6, -0.7)))
        self.assertTrue(close(g.center_of_tile(3.2, 1.6), (5.0, 2.5)))   # past the line at x = 3 -> next tile
        self.assertTrue(close(g.move(-7.0, 0.5), (0.0, 0.0)))

    def test_rotated(self):
        g = cg.TileGrid(math.radians(30), 2.0, 2.0, cu=0.0, cv=0.0)
        x, y = g.point(4.3, -1.8)
        self.assertTrue(close(g.center_of_tile(x, y), g.point(4.0, -2.0)))


class Corners(unittest.TestCase):
    def test_square_tile(self):
        g, err = cg.grid_from_corners((1.0, 1.0), (3.0, 3.0), 0.0, 2.0, 2.0)
        self.assertLess(err, 1e-9)
        self.assertLess(abs(g.angle), 1e-9)
        self.assertTrue(close(g.center_of_tile(2.4, 1.1), (2.0, 2.0)))
        self.assertTrue(close(g.center_of_tile(5.1, -0.4), (6.0, 0.0)))

    def test_2x4_either_diagonal(self):
        for p1, p2 in (((0.0, 0.0), (4.0, 2.0)), ((4.0, 0.0), (0.0, 2.0)), ((0.0, 2.0), (4.0, 0.0))):
            g, err = cg.grid_from_corners(p1, p2, 0.0, 4.0, 2.0)
            self.assertLess(err, 1e-9)
            self.assertLess(abs(g.angle % math.pi), 1e-9)
            self.assertTrue(close(g.center_of_tile(9.0, 3.0), (10.0, 3.0)))

    def test_turned_grid(self):
        turn = math.radians(12)
        g0 = cg.TileGrid(turn, 4.0, 2.0, cu=0.0, cv=0.0)
        g, err = cg.grid_from_corners(g0.point(-2.0, -1.0), g0.point(2.0, 1.0), 0.0, 4.0, 2.0)
        self.assertLess(err, 1e-9)
        self.assertTrue(close(g.center_of_tile(*g0.point(8.7, 3.2)), g0.point(8.0, 4.0)))

    def test_wrong_size_reported(self):
        _g, err = cg.grid_from_corners((0.0, 0.0), (2.0, 2.0), 0.0, 4.0, 2.0)
        self.assertGreater(err, 1.0)


class LinkTurn(unittest.TestCase):
    def test_host_angle(self):
        c, s = math.cos(0.5), math.sin(0.5)
        self.assertAlmostEqual(cg.host_angle(0.2, (c, s), (-s, c)), 0.7)
        self.assertAlmostEqual(cg.host_angle(0.2, (1.0, 0.0), (0.0, -1.0)), -0.2)   # mirrored link


if __name__ == "__main__":
    unittest.main()
