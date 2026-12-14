# -*- coding: utf-8 -*-
"""lib/line_styles.py: color names, the two placement orders and the audit layout (no Revit needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import line_styles as ls  # noqa: E402

S = ls.LineStyle
RED, BLUE, BLACK, GRAY = (255, 0, 0), (0, 0, 255), (0, 0, 0), (128, 128, 128)


def names(rows):
    return [p.name if k == "line" else "[%s]" % p for k, p, _ in rows]


class ColorNames(unittest.TestCase):
    def test_named_and_rgb(self):
        self.assertEqual(ls.color_name(RED), "Red")
        self.assertEqual(ls.color_name((12, 34, 56)), "RGB 12-34-56")


class ColorOrder(unittest.TestCase):
    def test_black_grays_white_then_hues(self):
        colors = [(255, 0, 255), (255, 255, 255), (0, 0, 255), (0, 255, 0), BLACK, GRAY, (255, 165, 0), RED]
        got = [ls.color_name(c) for c in sorted(colors, key=ls.color_sort_key)]
        self.assertEqual(got, ["Black", "Gray", "White", "Red", "Orange", "Green", "Blue", "Magenta"])

    def test_near_gray_has_no_hue(self):
        self.assertEqual(ls.color_sort_key((100, 104, 100))[0], 0)


class Orders(unittest.TestCase):
    def test_alpha_puts_builtin_last(self):
        styles = [S("<Thin Lines>", builtin=True), S("zebra"), S("Apple"), S("<Hidden>", builtin=True)]
        self.assertEqual([s.name for s in sorted(styles, key=ls.alpha_order)],
                         ["Apple", "zebra", "<Hidden>", "<Thin Lines>"])

    def test_similarity_color_then_weight_then_pattern(self):
        styles = [S("r6", RED, 6), S("b1dash", BLACK, 1, "Dash"), S("b1", BLACK, 1), S("b3", BLACK, 3),
                  S("r1", RED, 1), S("b1center", BLACK, 1, "Center")]
        self.assertEqual([s.name for s in sorted(styles, key=ls.similarity_order)],
                         ["b1", "b1center", "b1dash", "b3", "r1", "r6"])


class MergeNames(unittest.TestCase):
    def test_default_name(self):
        self.assertEqual(ls.default_name(S("x", RED, 3)), "Red - 3 - Solid")
        self.assertEqual(ls.default_name(S("x", (12, 34, 56), 1, "Dash 1/8\"")), "RGB 12-34-56 - 1 - Dash 1/8\"")

    def test_name_rules(self):
        a, b, c = S("A"), S("B"), S("Red - 3 - Solid")
        everything = [a, b, c]
        self.assertIsNone(ls.check_name("New", everything, [a, b]))
        self.assertIsNone(ls.check_name("a", everything, [a, b]))           # a merged style's name is free
        self.assertIn("already", ls.check_name("red - 3 - solid", everything, [a, b]))
        self.assertIn("blank", ls.check_name("  ", everything, [a, b]))
        self.assertIn("contain", ls.check_name("A:B", everything, [a, b]))

    def test_copy_name(self):
        self.assertEqual(ls.copy_name("Red", ["Red"]), "Red Copy")
        self.assertEqual(ls.copy_name("Red", ["Red", "red copy", "Red Copy 2"]), "Red Copy 3")
        self.assertEqual(ls.copy_name("<Thin Lines>", []), "Thin Lines Copy")

    def test_look(self):
        self.assertEqual(S("a", RED, 1, "Solid").look(), S("b", RED, 1, "solid").look())
        self.assertNotEqual(S("a", RED, 1).look(), S("b", RED, 2).look())


class Patterns(unittest.TestCase):
    def test_inches(self):
        self.assertEqual(ls.inches_text(1.25 / 12), '1 1/4"')
        self.assertEqual(ls.inches_text(0.0625 / 12), '1/16"')
        self.assertEqual(ls.inches_text(1.0), '12"')

    def test_segments_text(self):
        segs = [("Dash", 0.125 / 12), ("Space", 0.0625 / 12), ("Dot", 0.0), ("Space", 0.0625 / 12)]
        self.assertEqual(ls.segments_text(segs), 'Dash 1/8", Space 1/16", Dot, Space 1/16"')
        self.assertEqual(ls.segments_text([]), "Solid")

    def test_dash_array_alternates(self):
        segs = [("Dash", 0.125 / 12), ("Space", 0.0625 / 12), ("Dot", 0.0), ("Space", 0.0625 / 12)]
        self.assertEqual(ls.dash_array(segs), "3 1.5 0.6 1.5")
        self.assertEqual(ls.dash_array([]), "1 0")
        self.assertEqual(len(ls.dash_array([("Dash", 0.01)]).split()) % 2, 0)


class Layout(unittest.TestCase):
    def test_keeps_given_order_equal_spacing(self):
        rows = ls.layout([S("B"), S("A"), S("C")], False, 2.0)
        self.assertEqual(names(rows), ["B", "A", "C"])
        self.assertEqual([y for _, _, y in rows], [0.0, 2.0, 4.0])

    def test_grouped_headers_and_gaps(self):
        styles = [S("r1", RED, 1), S("b3", BLACK, 3), S("b1", BLACK, 1), S("u1", BLUE, 1)]
        rows = ls.layout(sorted(styles, key=ls.similarity_order), True, 1.0)
        self.assertEqual(names(rows), ["[Black]", "b1", "b3", "[Red]", "r1", "[Blue]", "u1"])
        # header, two lines, blank row, header, line, blank row, header, line
        self.assertEqual([y for _, _, y in rows], [0, 1, 2, 4, 5, 7, 8])

    def test_empty(self):
        self.assertEqual(ls.layout([], True, 1.0), [])


if __name__ == "__main__":
    unittest.main()
