# -*- coding: utf-8 -*-
"""lib/line_patterns.py: typed lengths, segment rules and pattern names (no Revit needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import line_patterns as lp  # noqa: E402
import line_styles as ls  # noqa: E402

IN = 1 / 12.0


class Inches(unittest.TestCase):
    def test_forms(self):
        for text, inches in (('1/8"', 0.125), ("1 1/4", 1.25), ("0.125", 0.125), ("1.5in", 1.5), ("2", 2.0)):
            self.assertAlmostEqual(lp.parse_inches(text), inches * IN, msg=text)
        self.assertAlmostEqual(lp.parse_inches("3.175mm"), 0.125 * IN)

    def test_unreadable(self):
        for text in ("", "abc", "1/0", "1'"):
            self.assertIsNone(lp.parse_inches(text), msg=text)

    def test_round_trip_with_inches_text(self):
        self.assertEqual(ls.inches_text(lp.parse_inches('3/16"')), '3/16"')


class Segments(unittest.TestCase):
    def test_good(self):
        self.assertIsNone(lp.check_segments(lp.DEFAULT_SEGMENTS))
        self.assertIsNone(lp.check_segments([(lp.DASH, IN), (lp.SPACE, IN), (lp.DOT, 0), (lp.SPACE, IN)]))

    def test_bad(self):
        self.assertIn("at least", lp.check_segments([]))
        self.assertIn("even", lp.check_segments([(lp.DASH, IN)]))
        self.assertIn("must be a space", lp.check_segments([(lp.DASH, IN), (lp.DASH, IN)]))
        self.assertIn("dash or a dot", lp.check_segments([(lp.SPACE, IN), (lp.SPACE, IN)]))
        self.assertIn("too short", lp.check_segments([(lp.DASH, 0.0), (lp.SPACE, IN)]))


class Names(unittest.TestCase):
    def test_rules(self):
        a, b = ls.LinePattern("Dash"), ls.LinePattern("Center")
        every = [a, b]
        self.assertIsNone(lp.check_pattern_name("Hidden", every, []))
        self.assertIsNone(lp.check_pattern_name("dash", every, [a]))
        self.assertIn("already", lp.check_pattern_name("CENTER", every, [a]))
        self.assertIn("Solid", lp.check_pattern_name("solid", every, []))
        self.assertIn("contain", lp.check_pattern_name("a:b", every, []))


if __name__ == "__main__":
    unittest.main()
