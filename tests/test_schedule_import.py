# -*- coding: utf-8 -*-
"""lib/schedule_import.py: reading an edited schedule export (no Revit needed)."""
import codecs
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import schedule_import as si  # noqa: E402

HEADINGS = [u"Family", u"Type", u"Candela", u"Mounting Height", u"Count"]

# What Revit writes with its default options: tab-delimited, quoted text, title row, blank line, group header
REVIT_EXPORT = (u'"FA Device Schedule"\n'
                u'"Family"\t"Type"\t"Candela"\t"Mounting Height"\t"Count"\n'
                u'""\t""\t""\t""\t""\n'
                u'"Horn Strobe"\t\t\t\t\n'
                u'"Horn Strobe"\t"Wall 15cd"\t"15"\t"6\' - 8""\t"12"\n'
                u'"Horn Strobe"\t"Wall 75cd"\t"75"\t"6\' - 8""\t"3"\n'
                u'"Grand total: 15"\t\t\t\t\n')


class Encodings(unittest.TestCase):
    def test_boms_and_plain(self):
        text = u"Family,Type,Note\r\nA,B,90\u00b0\r\n"
        for raw in (codecs.BOM_UTF8 + text.encode("utf-8"),
                    text.encode("utf-16"),                  # BOM added by the codec
                    text.encode("utf-16-le"),               # no BOM
                    text.encode("utf-8"),
                    text.encode("cp1252")):
            self.assertEqual(si.decode_bytes(raw), text)


class Parsing(unittest.TestCase):
    def test_revit_tab_export(self):
        rows = si.parse_rows(REVIT_EXPORT)
        self.assertEqual(rows[1], HEADINGS)
        self.assertEqual(rows[4], [u"Horn Strobe", u"Wall 15cd", u"15", u'6\' - 8"', u"12"])

    def test_excel_csv(self):
        rows = si.parse_rows(u'Family,Type,Note\r\n"Smoke, Ceiling",Std,"line1\nline2"\r\n')
        self.assertEqual(rows[1], [u"Smoke, Ceiling", u"Std", u"line1\nline2"])

    def test_inch_mark_quoting(self):
        # Excel doubles the inch mark properly; Revit leaves it single before the closing quote
        self.assertEqual(si.parse_rows(u'A,"6\' - 8""",B\n')[0], [u"A", u'6\' - 8"', u"B"])
        self.assertEqual(si.parse_rows(u'"A"\t"6\' - 8""\t""\n')[0], [u"A", u'6\' - 8"', u""])

    def test_heading_row_and_columns(self):
        rows = si.parse_rows(REVIT_EXPORT)
        h = si.find_heading_row(rows, HEADINGS)
        self.assertEqual(h, 1)
        self.assertEqual(si.map_columns(rows[h], HEADINGS), {0: 0, 1: 1, 2: 2, 3: 3, 4: 4})

    def test_columns_by_name_when_reordered(self):
        cols = si.map_columns([u"type", u" FAMILY ", u"Extra", u"Candela"], HEADINGS)
        self.assertEqual(cols, {0: 1, 1: 0, 3: 2})

    def test_repeated_headings_stay_apart(self):
        cols = si.map_columns([u"Note", u"Family", u"Note"], [u"Family", u"Note", u"Note"])
        self.assertEqual(cols, {0: 1, 1: 0, 2: 2})

    def test_no_heading_row(self):
        self.assertIsNone(si.find_heading_row([[u"a", u"b"], [u"Family", u"x"]], HEADINGS))


class Values(unittest.TestCase):
    def test_family_and_type(self):
        self.assertEqual(si.split_family_type(u"Horn Strobe: Wall 15cd"), (u"Horn Strobe", u"Wall 15cd"))
        self.assertEqual(si.split_family_type(u"Odd : A: B"), (u"Odd", u"A: B"))

    def test_yes_no(self):
        self.assertEqual([si.parse_yes_no(t) for t in (u"Yes", u"no", u"TRUE", u"0", u"", u"x", u"maybe")],
                         [1, 0, 1, 0, 0, 1, None])


if __name__ == "__main__":
    unittest.main()
