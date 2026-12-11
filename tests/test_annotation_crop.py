# -*- coding: utf-8 -*-
"""lib/annotation_crop.py: the parts that don't need Revit."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import annotation_crop as ac  # noqa: E402


class Clamp(unittest.TestCase):
    def test_minimum_is_an_eighth_inch(self):
        self.assertAlmostEqual(ac.MIN_OFFSET * 12, 0.125)

    def test_small_values_are_raised(self):
        self.assertEqual(ac.clamp(0.0), (ac.MIN_OFFSET, True))
        self.assertEqual(ac.clamp(0.05 / 12), (ac.MIN_OFFSET, True))

    def test_big_enough_values_are_kept(self):
        self.assertEqual(ac.clamp(0.5 / 12), (0.5 / 12, False))
        self.assertEqual(ac.clamp(ac.MIN_OFFSET), (ac.MIN_OFFSET, False))


if __name__ == "__main__":
    unittest.main()
