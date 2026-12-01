# -*- coding: utf-8 -*-
"""lib/sheet_positions.py: saved view positions on sheets (the parts that don't need Revit)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import sheet_positions as sp  # noqa: E402


class BoxAnchors(unittest.TestCase):
    def test_corners_and_center(self):
        box = (1.0, 2.0, 3.0, 6.0)          # min x, min y, max x, max y
        self.assertEqual(sp.box_anchor(sp.CENTER, *box), (2.0, 4.0))
        self.assertEqual(sp.box_anchor(sp.TOP_LEFT, *box), (1.0, 6.0))
        self.assertEqual(sp.box_anchor(sp.TOP_RIGHT, *box), (3.0, 6.0))
        self.assertEqual(sp.box_anchor(sp.BOTTOM_LEFT, *box), (1.0, 2.0))
        self.assertEqual(sp.box_anchor(sp.BOTTOM_RIGHT, *box), (3.0, 2.0))

    def test_model_origin_is_not_a_box_anchor(self):
        with self.assertRaises(ValueError):
            sp.box_anchor(sp.MODEL_ORIGIN, 0, 0, 1, 1)

    def test_offset(self):
        self.assertEqual(sp.offset_to((1.0, 1.0), (1.5, 0.25)), (0.5, -0.75))


class StoredData(unittest.TestCase):
    def test_clean_keeps_good_entries(self):
        data = {"positions": {"Plan": {"anchor": sp.MODEL_ORIGIN, "x": "1.5", "y": 2},
                              "Bad anchor": {"anchor": "Middle", "x": 0, "y": 0},
                              "No x": {"anchor": sp.CENTER, "y": 0}},
                "assigned": {"uid-1": "Plan", "uid-2": "Bad anchor", "uid-3": "Gone"}}
        out = sp.clean(data)
        self.assertEqual(out["positions"], {"Plan": {"anchor": sp.MODEL_ORIGIN, "x": 1.5, "y": 2.0}})
        self.assertEqual(out["assigned"], {"uid-1": "Plan"})

    def test_clean_of_junk_is_empty(self):
        self.assertEqual(sp.clean(None), sp.empty())
        self.assertEqual(sp.clean({"positions": None}), sp.empty())

    def test_describe(self):
        pos = {"anchor": sp.CENTER, "x": 0, "y": 0}
        self.assertEqual(sp.describe("Plan", pos), "Plan  [Center]")
        self.assertEqual(sp.describe("Plan", pos, 1), "Plan  [Center]  (1 view)")
        self.assertEqual(sp.describe("Plan", pos, 3), "Plan  [Center]  (3 views)")



class TableEdits(unittest.TestCase):
    def data(self):
        return {"positions": {"Plan": {"anchor": sp.MODEL_ORIGIN, "x": 1.0, "y": 2.0},
                              "Detail": {"anchor": sp.TOP_LEFT, "x": 0.5, "y": 0.5}},
                "assigned": {"a": "Plan", "b": "Plan", "c": "Detail"}}

    def test_rename_keeps_assignments_and_anchor(self):
        new, moved = sp.apply_edits(self.data(), [("Plan", "Floor Plan", 1.0, 2.0), ("Detail", "Detail", 0.5, 0.5)])
        self.assertEqual(new["positions"]["Floor Plan"], {"anchor": sp.MODEL_ORIGIN, "x": 1.0, "y": 2.0})
        self.assertEqual(new["assigned"], {"a": "Floor Plan", "b": "Floor Plan", "c": "Detail"})
        self.assertEqual(moved, [])

    def test_changed_offsets_are_reported(self):
        _new, moved = sp.apply_edits(self.data(), [("Plan", "Plan", 1.25, 2.0), ("Detail", "Detail", 0.5, 0.5)])
        self.assertEqual(moved, ["Plan"])

    def test_deleted_row_drops_its_assignments(self):
        new, _ = sp.apply_edits(self.data(), [("Plan", "Plan", 1.0, 2.0)])
        self.assertEqual(sorted(new["positions"]), ["Plan"])
        self.assertEqual(new["assigned"], {"a": "Plan", "b": "Plan"})

    def test_unassign(self):
        new, _ = sp.apply_edits(self.data(), [("Plan", "Plan", 1.0, 2.0), ("Detail", "Detail", 0.5, 0.5)], ["a"])
        self.assertEqual(new["assigned"], {"b": "Plan", "c": "Detail"})

    def test_bad_names(self):
        with self.assertRaises(ValueError):
            sp.apply_edits(self.data(), [("Plan", "  ", 1.0, 2.0)])
        with self.assertRaises(ValueError):
            sp.apply_edits(self.data(), [("Plan", "Same", 1.0, 2.0), ("Detail", "same", 0.5, 0.5)])


if __name__ == "__main__":
    unittest.main()
