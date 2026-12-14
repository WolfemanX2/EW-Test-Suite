# -*- coding: utf-8 -*-
"""lib/text_styles.py: names, sort orders, the audit plan and font list (no Revit needed)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import text_styles as ts  # noqa: E402

IN = 1.0 / 12.0


def T(name, font="Arial", size=3.0 / 32, **kw):
    return ts.TextStyle(name, font, size * IN, **kw)


def names(rows):
    return [p.name if k == "note" else ("[%s]" % p if k == "header" else "-") for k, p in rows]


class Names(unittest.TestCase):
    def test_default_name(self):
        self.assertEqual(ts.default_name(T("x")), u'3/32" Arial')
        self.assertEqual(ts.default_name(T("x", bold=True, italic=True)), u'3/32" Arial Bold Italic')
        self.assertEqual(ts.default_name(T("x", "Arial Narrow", 1.0 / 8, width=0.8, rgb=(255, 0, 0))),
                         u'1/8" Arial Narrow Width 0.8 Red')

    def test_style_and_width_text(self):
        self.assertEqual(ts.style_text(T("x")), u"Regular")
        self.assertEqual(ts.style_text(T("x", underline=True, bold=True)), u"Bold Underline")
        self.assertEqual(ts.width_text(1.0), "1")
        self.assertEqual(ts.width_text(0.75), "0.75")

    def test_check_name(self):
        a, b = T("A"), T("B")
        self.assertEqual(ts.check_name("", [a, b], []), "The name can't be blank.")
        self.assertIn("already called", ts.check_name("b", [a, b], [a]))
        self.assertIsNone(ts.check_name("b", [a, b], [a, b]))       # merging: a merged style's name is free
        self.assertIn("can't contain", ts.check_name("a:b", [a, b], []))

    def test_copy_name(self):
        self.assertEqual(ts.copy_name("Note", ["Note", "Note Copy"]), "Note Copy 2")


class Colors(unittest.TestCase):
    def test_round_trip(self):
        for rgb in ((0, 0, 0), (255, 0, 0), (12, 34, 56), (255, 255, 255)):
            self.assertEqual(ts.int_to_rgb(ts.rgb_to_int(rgb)), rgb)
        self.assertEqual(ts.rgb_to_int((0, 0, 255)), 255 * 65536)


class Order(unittest.TestCase):
    def setUp(self):
        self.styles = [T("b big", "Arial", 1.0 / 4), T("a small", "Arial", 1.0 / 16),
                       T("c calibri", "Calibri", 1.0 / 16), T("d arial bold", "arial", 1.0 / 16, bold=True)]

    def test_font_order_ignores_case_then_size_then_style(self):
        got = [s.name for s in sorted(self.styles, key=ts.font_order)]
        self.assertEqual(got, ["a small", "d arial bold", "b big", "c calibri"])

    def test_size_order(self):
        got = [s.name for s in sorted(self.styles, key=ts.size_order)]
        self.assertEqual(got, ["a small", "d arial bold", "c calibri", "b big"])

    def test_plan_ungrouped(self):
        self.assertEqual(names(ts.plan(self.styles)), ["b big", "a small", "c calibri", "d arial bold"])

    def test_plan_by_font(self):
        rows = ts.plan(sorted(self.styles, key=ts.font_order), "font")
        self.assertEqual(names(rows), ["[Arial]", "a small", "d arial bold", "b big", "-", "[Calibri]", "c calibri"])

    def test_plan_by_size(self):
        rows = ts.plan(sorted(self.styles, key=ts.size_order), "size")
        self.assertEqual(names(rows), ['[1/16"]', "a small", "d arial bold", "c calibri", "-", '[1/4"]', "b big"])


class Fonts(unittest.TestCase):
    def test_fonts_in_use(self):
        styles = [T("a", "Arial", notes=3), T("b", "arial", notes=1), T("c", "Calibri")]
        got = [(f, [s.name for s in g], n) for f, g, n in ts.fonts_in_use(styles)]
        self.assertEqual(got, [("Arial", ["a", "b"], 4), ("Calibri", ["c"], 0)])

    def test_look_compares_font_case_free(self):
        self.assertEqual(T("a", "Arial").look(), T("b", "ARIAL").look())
        self.assertNotEqual(T("a").look(), T("b", bold=True).look())


if __name__ == "__main__":
    unittest.main()
