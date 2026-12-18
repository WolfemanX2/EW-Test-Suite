# -*- coding: utf-8 -*-
"""lib/ceiling_grid.py: pattern line profiles, tile centers, grids from picked corners and from measured hatch lines
(no Revit needed)."""
import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import ceiling_grid as cg  # noqa: E402

IN = 1.0 / 12.0
H = math.pi / 2


def close(a, b, tol=1e-9):
    return all(abs(x - y) < tol for x, y in zip(a, b))


def plain(wu, wv):
    """A plain grid: lines at 0 deg every wv, lines at 90 deg every wu (grid tuples: angle, ou, ov, offset, segs)."""
    return [(0.0, 0.0, 0.0, wv, 0), (H, 0.0, 0.0, wu, 0)]


# four 2'x2' tiles in a 4'-0" square, 2" band all round, repeating every 4'-2" - band lines at 0 and 2",
# tile lines at 2'-2" (middle) - drawn as three grids per direction, each spaced 4'-2"
P = 4.0 + 2 * IN


def grouped():
    out = []
    for a in (0.0, H):
        for d in (0.0, 2 * IN, 2.0 + 2 * IN):
            # origin d across the lines: for 0 deg lines that's v, for 90 deg lines it's -u
            out.append((a, -d if a else 0.0, 0.0 if a else d, P, 0))
    return out


class Profiles(unittest.TestCase):
    def test_plain_2x4(self):
        (a0, across0, across1), why = cg.pattern_profiles(plain(4.0, 2.0))
        self.assertIsNone(why)
        self.assertEqual((across0.period, across0.tiles), (2.0, [(1.0, 2.0)]))
        self.assertEqual((across1.period, across1.tiles), (4.0, [(2.0, 4.0)]))
        self.assertFalse(across0.grouped)

    def test_grouped(self):
        (a0, across0, across1), why = cg.pattern_profiles(grouped())
        self.assertIsNone(why)
        for prof in (across0, across1):
            self.assertAlmostEqual(prof.period, P)
            self.assertTrue(prof.grouped)
            self.assertEqual(len(prof.tiles), 2)
            self.assertTrue(close(sorted(c for c, _w in prof.tiles), [1.0 + 2 * IN, 3.0 + 2 * IN]))
            self.assertTrue(close([w for _c, w in prof.groups], [4.0]))
            self.assertTrue(close([c for c, _w in prof.groups], [2.0 + 2 * IN]))

    def test_mixed_spacings_repeat(self):
        prof = cg.Profile(cg.common_period([2.0, 4.0]), [0.0, 0.0, 2.0])
        self.assertEqual(prof.period, 4.0)
        self.assertEqual(prof.lines, [0.0, 2.0])

    def test_reasons(self):
        self.assertIn("90", cg.pattern_profiles([(0.0, 0, 0, 2.0, 0)])[1])
        self.assertIn("90", cg.pattern_profiles([(0.0, 0, 0, 2.0, 0), (math.pi / 4, 0, 0, 2.0, 0)])[1])


class Tiles(unittest.TestCase):
    def test_plain(self):
        pu, pv = cg.Profile(4.0, [0.0]), cg.Profile(2.0, [0.0])
        g = cg.TileGrid(0.0, pu, pv, su=-1.0, sv=-0.5)    # centers at x = 1 + 4k, y = 0.5 + 2k
        self.assertTrue(close(g.move(2.6, 1.2), (-1.6, -0.7)))
        self.assertTrue(close(g.center_of_tile(3.2, 1.6), (5.0, 2.5)))

    def test_grouped_tiles_not_bands(self):
        (a0, across0, across1), _ = cg.pattern_profiles(grouped())
        g = cg.TileGrid(0.0, across1, across0, su=0.0, sv=0.0)
        self.assertTrue(close(g.center_of_tile(1.5, 3.0), (1.0 + 2 * IN, 3.0 + 2 * IN)))
        self.assertTrue(close(g.center_of_tile(P + 0.5, 0.5), (P + 1.0 + 2 * IN, 1.0 + 2 * IN)))
        # inside the 2" band: goes to the nearest tile, not the band's middle
        cx, _cy = g.center_of_tile(P + 1 * IN, 1.0)
        self.assertTrue(abs(cx - (P + 1.0 + 2 * IN)) < 1e-9 or abs(cx - (3.0 + 2 * IN)) < 1e-9)

    def test_rotated(self):
        pr = cg.Profile(2.0, [0.0])
        g = cg.TileGrid(math.radians(30), pr, pr, su=-1.0, sv=-1.0)
        x, y = g.point(4.3, -1.8)
        self.assertTrue(close(g.center_of_tile(x, y), g.point(4.0, -2.0)))


class Corners(unittest.TestCase):
    def test_square_tile(self):
        pr = cg.Profile(2.0, [0.0])
        g, err = cg.grid_from_corners((1.0, 1.0), (3.0, 3.0), 0.0, pr, pr)
        self.assertLess(err, 1e-9)
        self.assertTrue(close(g.center_of_tile(2.4, 1.1), (2.0, 2.0)))
        self.assertTrue(close(g.center_of_tile(5.1, -0.4), (6.0, 0.0)))

    def test_2x4_either_diagonal(self):
        pu, pv = cg.Profile(4.0, [0.0]), cg.Profile(2.0, [0.0])
        for p1, p2 in (((0.0, 0.0), (4.0, 2.0)), ((4.0, 0.0), (0.0, 2.0)), ((0.0, 2.0), (4.0, 0.0))):
            g, err = cg.grid_from_corners(p1, p2, 0.0, pu, pv)
            self.assertLess(err, 1e-9)
            self.assertTrue(close(g.center_of_tile(9.0, 3.0), (10.0, 3.0)))

    def test_grouped_group_corners(self):
        (a0, across0, across1), _ = cg.pattern_profiles(grouped())
        # a group whose outer tile corners are at (10, 20) and (14, 24)
        g, err = cg.grid_from_corners((10.0, 20.0), (14.0, 24.0), 0.0, across1, across0)
        self.assertLess(err, 1e-9)
        self.assertTrue(close(g.center_of_tile(10.3, 23.9), (11.0, 23.0)))
        self.assertTrue(close(g.center_of_tile(14.0 + 2 * IN + 0.4, 20.2), (15.0 + 2 * IN, 21.0)))

    def test_turned_grid(self):
        pu, pv = cg.Profile(4.0, [0.0]), cg.Profile(2.0, [0.0])
        g0 = cg.TileGrid(math.radians(12), pu, pv, su=-2.0, sv=-1.0)
        g, err = cg.grid_from_corners(g0.point(-2.0, -1.0), g0.point(2.0, 1.0), 0.0, pu, pv)
        self.assertLess(err, 1e-9)
        self.assertTrue(close(g.center_of_tile(*g0.point(8.7, 3.2)), g0.point(8.0, 4.0)))

    def test_wrong_size_reported(self):
        pu, pv = cg.Profile(4.0, [0.0]), cg.Profile(2.0, [0.0])
        _g, err = cg.grid_from_corners((0.0, 0.0), (2.0, 2.0), 0.0, pu, pv)
        self.assertGreater(err, 1.0)


class MeasuredLines(unittest.TestCase):
    def test_phase_from_band_and_tile(self):
        (a0, across0, _a1), _ = cg.pattern_profiles(grouped())
        s = 7.3
        measured = [s + 2 * IN, s + 2.0 + 2 * IN, s + P, s + P + 2 * IN]     # a tile then a band
        self.assertAlmostEqual(cg.solve_phase(across0, measured), s % P)

    def test_ambiguous_returns_none(self):
        (a0, across0, _a1), _ = cg.pattern_profiles(grouped())
        # one tile's two lines can't tell which of the group's two tiles it is
        self.assertIsNone(cg.solve_phase(across0, [5.0, 7.0]))


class BothSides(unittest.TestCase):
    def setUp(self):
        (_a0, self.grouped, _a1), _ = cg.pattern_profiles(grouped())
        self.plain = cg.Profile(2.0, [0.0])

    def test_plain_between_two_lines(self):
        self.assertAlmostEqual(cg.center_between(5.3, [4.0, 6.0], self.plain), 5.0)

    def test_grouped_tile_without_knowing_which(self):
        # a tile's two lines: center between them, whichever tile of the group it is
        self.assertAlmostEqual(cg.center_between(10.2, [9.5, 11.5], self.grouped), 10.5)

    def test_in_band_uses_nearer_tile(self):
        b = 2 * IN
        lines = [8.0, 10.0, 10.0 + b, 12.0 + b]
        self.assertAlmostEqual(cg.center_between(10.0 + 0.5 * IN, lines, self.grouped), 9.0)
        self.assertAlmostEqual(cg.center_between(10.0 + 1.5 * IN, lines, self.grouped), 11.0 + b)

    def test_missing_lines(self):
        self.assertIsNone(cg.center_between(5.0, [4.0], self.plain))                 # nothing on the right
        self.assertIsNone(cg.center_between(5.0, [1.0, 9.0], self.plain))            # not a tile apart
        self.assertIsNone(cg.center_between(10.0 + IN, [10.0, 10.0 + 2 * IN], self.grouped))   # band, no tiles

    def test_duplicates_ignored(self):
        self.assertAlmostEqual(cg.center_between(5.3, [4.0, 4.0, 6.0, 6.0], self.plain), 5.0)


class LinkTurn(unittest.TestCase):
    def test_host_angle(self):
        c, s = math.cos(0.5), math.sin(0.5)
        self.assertAlmostEqual(cg.host_angle(0.2, (c, s), (-s, c)), 0.7)
        self.assertAlmostEqual(cg.host_angle(0.2, (1.0, 0.0), (0.0, -1.0)), -0.2)


if __name__ == "__main__":
    unittest.main()
