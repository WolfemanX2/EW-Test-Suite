# -*- coding: utf-8 -*-
"""lib/circuit_config.py: the Auto Circuit Config settings the Auto Circuit tools read."""
import os
import shutil
import tempfile
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import circuit_config as cc  # noqa: E402


def config():
    cfg = cc.empty()
    cfg["families"]["Horn Strobe"] = {"mounting": cc.WALL, "round_to": 5}
    cfg["types"]["Horn Strobe : Ceiling"] = {"mounting": cc.CEILING}
    cfg["address_groups"] = [("MMS Cabinet", [("Single Zone", 1), ("Dual Zone", 2)]), ("Relay", [("", 1)])]
    return cfg


class Setting(unittest.TestCase):
    def test_a_types_own_value_comes_first(self):
        self.assertEqual(cc.setting(config(), "Horn Strobe : Ceiling", "mounting"), cc.CEILING)

    def test_otherwise_the_familys_value(self):
        self.assertEqual(cc.setting(config(), "Horn Strobe : Wall", "mounting"), cc.WALL)
        self.assertEqual(cc.setting(config(), "Horn Strobe : Ceiling", "round_to"), 5)

    def test_none_when_neither_has_it(self):
        self.assertIsNone(cc.setting(config(), "Smoke : Standard", "mounting"))
        self.assertIsNone(cc.setting(config(), "Horn Strobe : Wall", "device_type"))


class Subgroups(unittest.TestCase):
    def test_a_groups_subgroups_with_their_address_counts(self):
        self.assertEqual(cc.subgroups(config(), "MMS Cabinet"), [("Single Zone", 1), ("Dual Zone", 2)])

    def test_none_for_a_group_that_does_not_exist(self):
        self.assertIsNone(cc.subgroups(config(), "Nothing"))


class Entries(unittest.TestCase):
    def test_only_values_that_make_sense_are_kept(self):
        raw = {"mounting": "Sideways", "device_type": cc.MODULE, "conduit_type": "  EMT  ", "address_group": "",
               "round_to": "10"}
        self.assertEqual(cc._entry(raw), {"device_type": cc.MODULE, "conduit_type": "EMT", "round_to": 10})

    def test_round_to_must_be_more_than_one(self):
        for raw in (1, 0, -5, "x", True):
            self.assertNotIn("round_to", cc._entry({"round_to": raw}))


if __name__ == "__main__":
    unittest.main()


class DeviceTags(unittest.TestCase):
    def test_tags_are_kept_per_tool_through_a_save(self):
        cfg = cc.empty()
        cfg["tags"] = {"SLC": u"FA Tag : SLC Address", "N": u"FA Tag : NAC"}
        again = cc.normalize(cc.to_data(cfg))
        self.assertEqual(again["tags"], {"SLC": u"FA Tag : SLC Address", "N": u"FA Tag : NAC"})

    def test_unknown_tools_and_blank_tags_are_dropped(self):
        cfg = cc.normalize({"tags": {"SLC": "  ", "X": "Tag : A", "V": "Tag : Voice"}})
        self.assertEqual(cfg["tags"], {"V": "Tag : Voice"})

    def test_a_file_without_tags_has_none(self):
        self.assertEqual(cc.normalize({})["tags"], {})


class RememberChoice(unittest.TestCase):
    """Remember Choice (Auto Circuit tools): an answer for a type with no default is saved on that type only."""
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "circuit_config.json")
        self.saved_path = cc.config_path
        cc.config_path = lambda: self.path
        disk = cc.empty()
        disk["families"]["Horn Strobe"] = {"mounting": "Wall"}
        disk["types"]["Horn Strobe : 75cd"] = {"device_type": cc.NAC_ONLY}
        cc.write(self.path, disk)

    def tearDown(self):
        cc.config_path = self.saved_path
        shutil.rmtree(self.folder, ignore_errors=True)

    def test_saved_on_the_type_not_its_family(self):
        cfg = cc.load()
        self.assertIsNone(cc.remember(cfg, "Horn Strobe : 15cd", device_type=cc.NAC_AND_VOICE))
        disk = cc.load()
        self.assertEqual(disk["types"]["Horn Strobe : 15cd"]["device_type"], cc.NAC_AND_VOICE)
        self.assertEqual(disk["families"]["Horn Strobe"], {"mounting": "Wall"})       # family untouched
        self.assertEqual(cc.setting(disk, "Horn Strobe : 75cd", "device_type"), cc.NAC_ONLY)  # sibling untouched
        self.assertEqual(cc.setting(cfg, "Horn Strobe : 15cd", "device_type"), cc.NAC_AND_VOICE)  # running cfg

    def test_slc_count_becomes_a_one_subgroup_address_group(self):
        cfg = cc.load()
        self.assertIsNone(cc.remember(cfg, "Monitor : Dual", device_type=cc.MODULE, count=2))
        disk = cc.load()
        group = disk["types"]["Monitor : Dual"]["address_group"]
        self.assertEqual(cc.subgroups(disk, group), [(u"", 2)])
        self.assertEqual(cc.subgroups(cfg, group), [(u"", 2)])
        self.assertNotIn("Monitor", disk["families"])

    def test_conduit_type_and_the_rest_of_the_file_kept(self):
        cfg = cc.load()
        self.assertIsNone(cc.remember(cfg, "Horn Strobe : 15cd", conduit_type="Conduit with Fittings: EMT - NAC"))
        disk = cc.load()
        self.assertEqual(disk["types"]["Horn Strobe : 15cd"], {"conduit_type": "Conduit with Fittings: EMT - NAC"})
        self.assertEqual(disk["types"]["Horn Strobe : 75cd"], {"device_type": cc.NAC_ONLY})
