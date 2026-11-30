# -*- coding: utf-8 -*-
"""lib/vesdanet_riser.py: SLC Riser under the VESDANET name, with its own files started from SLC Riser's."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import slc_riser as sr  # noqa: E402
import vesdanet_riser as vr  # noqa: E402


class Vesdanet(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.saved = (sr.TABLE_PATH, sr.SETTINGS_PATH, vr.DEFAULT_TABLE, vr.DEFAULT_SETTINGS_FILE)
        sr.TABLE_PATH = os.path.join(self.folder, "riser_symbols.json")
        sr.SETTINGS_PATH = os.path.join(self.folder, "riser_settings.json")
        vr.DEFAULT_TABLE = os.path.join(self.folder, "missing_default.json")
        vr.DEFAULT_SETTINGS_FILE = os.path.join(self.folder, "missing_settings_default.json")
        self.paths = (vr.table_path, vr.settings_path)
        vr.table_path = lambda: os.path.join(self.folder, "vesdanet_riser_symbols.json")
        vr.settings_path = lambda: os.path.join(self.folder, "vesdanet_riser_settings.json")

    def tearDown(self):
        sr.TABLE_PATH, sr.SETTINGS_PATH, vr.DEFAULT_TABLE, vr.DEFAULT_SETTINGS_FILE = self.saved
        vr.table_path, vr.settings_path = self.paths
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_names(self):
        kind = vr.VesdanetKind()
        self.assertEqual((kind.title, kind.view_tag, kind.return_text),
                         ("VESDANET Riser", "VESDANET RISER", "VESDANET RETURN"))
        self.assertEqual(kind.riser_name.upper(), "VESDANET RISER")
        self.assertEqual(kind.run_word, sr.LoopKind.run_word)        # otherwise SLC Riser

    def test_starts_from_slc_then_keeps_its_own(self):
        sr.save_table({"Smoke : Std": sr.new_entry(["SYM : A"])})
        sr.save_settings(dict(sr.DEFAULT_SETTINGS, device_spacing_ft=9.0))
        self.assertEqual(vr.load_table()["Smoke : Std"]["symbols"], ["SYM : A"])
        self.assertEqual(vr.load_settings()["device_spacing_ft"], 9.0)
        vr.save_table({"Heat : Std": sr.new_entry(["SYM : B"])})
        self.assertNotIn("Heat : Std", sr.load_table())                # SLC's table is untouched
        self.assertEqual(list(vr.load_table()), ["Heat : Std"])


if __name__ == "__main__":
    unittest.main()
