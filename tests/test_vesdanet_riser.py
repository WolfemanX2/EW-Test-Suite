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

    def test_settings_start_from_slc_the_table_starts_empty(self):
        sr.save_table({"Smoke : Std": sr.new_entry(["SYM : A"])})
        sr.save_settings(dict(sr.DEFAULT_SETTINGS, device_spacing_ft=9.0))
        self.assertEqual(vr.load_table(), {})                            # the table decides what is drawn
        self.assertEqual(vr.load_settings()["device_spacing_ft"], 9.0)
        vr.save_table({"VESDA : VLC": sr.new_entry(["SYM : B"])})
        self.assertNotIn("VESDA : VLC", sr.load_table())                 # SLC's table is untouched
        self.assertEqual(list(vr.load_table()), ["VESDA : VLC"])

    def test_devices_are_the_table_types_and_all_are_vn1(self):
        vr.save_table({"VESDA : VLC": sr.new_entry(["SYM : B"])})
        reader = vr.Reader()
        old_key, old_addr = vr.ec.family_key, vr.sr.slc_addresses
        vr.ec.family_key = lambda doc, el: el.key
        vr.sr.slc_addresses = lambda el, r: el.slc
        try:
            dev = type("E", (), {"Document": None, "key": "VESDA : VLC", "slc": []})()
            addressed = type("E", (), {"Document": None, "key": "VESDA : VLC", "slc": ["N1L3M001"]})()
            smoke = type("E", (), {"Document": None, "key": "Smoke : Std", "slc": ["N1L1D001"]})()
            self.assertEqual(vr.addresses(dev, reader), [""])                  # drawn, nothing written
            self.assertEqual(vr.addresses(addressed, reader), ["N1L3M001"])    # its address is only text
            self.assertEqual(vr.addresses(smoke, reader), [])                  # not on this riser
        finally:
            vr.ec.family_key, vr.sr.slc_addresses = old_key, old_addr
        kind = vr.VesdanetKind()
        self.assertEqual(kind.groups(["N1L3M001"]), {(1, 1)})                  # loop 1 whatever the address says
        self.assertEqual(kind.groups([]), set())
        self.assertEqual((kind.row_label([["N1L3M001"]]), kind.row_number([[""]])), ("VN1", 1))
        self.assertTrue(kind.shortest_branch_first)

if __name__ == "__main__":
    unittest.main()
