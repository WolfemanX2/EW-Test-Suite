# -*- coding: utf-8 -*-
"""lib/annotation_align.py: where each annotation moves for an alignment and spacing (no Revit needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import annotation_align as aa  # noqa: E402

# three notes of different widths, scattered: (minx, miny, maxx, maxy)
A = (0.0, 10.0, 4.0, 11.0)      # top
B = (2.0, 5.0, 3.0, 6.0)        # middle, narrow
C = (-1.0, 0.0, 5.0, 1.0)       # bottom, wide


def after(rects, moves):
    return [(r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy) for r, (dx, dy) in zip(rects, moves)]


def close(a, b):
    return all(abs(x - y) < 1e-9 for x, y in zip(a, b))


class AlignOnly(unittest.TestCase):
    def test_left_to_first_picked(self):
        out = after([B, A, C], aa.layout([B, A, C], aa.LEFT))
        self.assertEqual([r[0] for r in out], [2.0, 2.0, 2.0])
        self.assertEqual([r[1] for r in out], [5.0, 10.0, 0.0])         # y untouched

    def test_column_lines_up_with_top_most(self):
        out = after([B, C, A], aa.layout([B, C, A], aa.LEFT, anchor=aa.TOP_LEFT))
        self.assertEqual([r[0] for r in out], [0.0, 0.0, 0.0])         # A's left edge; A doesn't move
        out = after([B, C, A], aa.layout([B, C, A], aa.RIGHT, anchor=aa.TOP_LEFT))
        self.assertEqual([r[2] for r in out], [4.0, 4.0, 4.0])

    def test_row_lines_up_with_left_most(self):
        out = after([A, B, C], aa.layout([A, B, C], aa.BOTTOM, anchor=aa.TOP_LEFT))
        self.assertEqual([r[1] for r in out], [0.0, 0.0, 0.0])         # C is left-most

    def test_top_to_first(self):
        out = after([C, A], aa.layout([C, A], aa.TOP))
        self.assertEqual([r[3] for r in out], [1.0, 1.0])


class Spacing(unittest.TestCase):
    def test_stack_center_to_center_from_first_picked(self):
        rects = [C, A, B]                                                # picked bottom first
        out = after(rects, aa.layout(rects, aa.LEFT, aa.VERTICAL, v=2.0))
        self.assertTrue(close(out[0], C))                               # first picked stays
        self.assertEqual([(r[1] + r[3]) / 2 for r in out], [0.5, -1.5, -3.5])
        self.assertEqual([r[0] for r in out], [-1.0, -1.0, -1.0])

    def test_stack_from_top_most_in_current_order(self):
        rects = [C, A, B]
        out = after(rects, aa.layout(rects, aa.CENTER, aa.VERTICAL, v=2.0, anchor=aa.TOP_LEFT))
        self.assertTrue(close(out[1], (0.0, 10.0, 4.0, 11.0)))          # A (top-most) stays...
        self.assertEqual([(r[1] + r[3]) / 2 for r in out], [6.5, 10.5, 8.5])   # ...then B, then C

    def test_row_with_top_edges_spaced_by_centers(self):
        rects = [A, B]
        out = after(rects, aa.layout(rects, aa.TOP, aa.HORIZONTAL, h=10.0))
        self.assertEqual([r[3] for r in out], [11.0, 11.0])
        self.assertEqual([(r[0] + r[2]) / 2 for r in out], [2.0, 12.0])

    def test_spacing_only_keeps_other_axis(self):
        out = after([A, B], aa.layout([A, B], None, aa.VERTICAL, v=3.0))
        self.assertEqual([r[0] for r in out], [0.0, 2.0])

    def test_grid_left_aligned_columns(self):
        rects = [A, B, C, A]
        out = after(rects, aa.layout(rects, aa.LEFT, aa.GRID, h=10.0, v=2.0, columns=2))
        self.assertEqual([r[0] for r in out], [0.0, 10.0, 0.0, 10.0])  # left edges 10 apart
        self.assertEqual([(r[1] + r[3]) / 2 for r in out], [10.5, 10.5, 8.5, 8.5])


class Widths(unittest.TestCase):
    def test_modes(self):
        w = [0.2, 0.5, 0.3]
        self.assertEqual(aa.target_width(w, aa.WIDEST), 0.5)
        self.assertEqual(aa.target_width(w, aa.FIRST_WIDTH), 0.2)
        self.assertEqual(aa.target_width(w, aa.TYPED_WIDTH, 0.25), 0.25)
        self.assertIsNone(aa.target_width(w, aa.KEEP_WIDTH))
        self.assertIsNone(aa.target_width([], aa.WIDEST))


class Order(unittest.TestCase):
    def test_rows_read_like_text(self):
        rects = [(5, 0, 6, 1), (0, 0, 1, 1), (3, 5, 4, 6)]
        self.assertEqual(aa.order_by_position(rects), [2, 1, 0])


if __name__ == "__main__":
    unittest.main()
