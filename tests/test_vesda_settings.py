# -*- coding: utf-8 -*-
"""lib/vesda_pipe_swap.py: VESDA Tools - Config's settings by family and by type (a type's setting wins)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import vesda_pipe_swap as vps  # noqa: E402


class _Family(object):
    def __init__(self, name):
        self.Name = name


class _Symbol(object):
    def __init__(self, family, type_name):
        self.Family = _Family(family)
        self.Name = type_name


class Fitting(vps.FamilyInstance):
    def __init__(self, family, type_name):
        self.Symbol = _Symbol(family, type_name)


class ByType(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        self.path = os.path.join(self.folder, "vesda.json")
        self._config_path = vps.config_path
        vps.config_path = lambda: self.path
        self._type_name = vps.ec.type_name
        vps.ec.type_name = lambda t: t.Name

    def tearDown(self):
        vps.config_path = self._config_path
        vps.ec.type_name = self._type_name
        shutil.rmtree(self.folder)

    def save(self, *args):
        vps.save_settings(*args)
        with open(self.path) as f:
            return json.load(f)

    def test_type_wins_over_family(self):
        self.save(["Sampling Tee"], {"Sampling Tee": "In Pipe", "Cap": "End Cap"},
                  {"Sampling Tee : 3/4 Tee": False}, {"Sampling Tee : Test Tee": "Test Port", "Cap : Plain": ""})
        excluded = vps.excluded_selection()
        self.assertTrue(vps.is_sampling(Fitting("Sampling Tee", "1/8 Tee"), excluded))      # from the family
        self.assertFalse(vps.is_sampling(Fitting("Sampling Tee", "3/4 Tee"), excluded))     # its type says No
        types = vps.address_types_resolver()
        self.assertEqual(types.of(Fitting("Sampling Tee", "1/8 Tee")), "Sampling Hole")       # saved as In Pipe
        self.assertEqual(types.of(Fitting("sampling tee", "TEST TEE")), "Test Point")         # names ignore case
        self.assertEqual(types.of(Fitting("Cap", "Hole 5/32")), "End Cap")
        self.assertEqual(types.of(Fitting("Cap", "Plain")), "End Cap")                        # blank type: its family
        self.assertIsNone(types.of(Fitting("Elbow", "90")))

    def test_aspire_fitting_types(self):
        data = self.save([], {"Elbow": "Elbow 45", "Hole": "Sampling Hole"}, {}, {"Tee : Run": "Branch",
                                                                                 "Old : A": "In Pipe"})
        self.assertEqual(data["type_address_types"]["Old : A"], "Sampling Hole")              # old name saved as new
        types = vps.address_types_resolver()
        self.assertEqual(types.of(Fitting("Elbow", "45")), "Elbow")                           # Elbow 45 -> Elbow
        self.assertIsNone(types.addressed(Fitting("Elbow", "45")))                             # not a sampling point
        self.assertIsNone(types.addressed(Fitting("Tee", "Run")))
        self.assertEqual(types.of(Fitting("Tee", "Run")), "Branch / Tee")                     # saved as Branch
        self.assertEqual(types.addressed(Fitting("Hole", "1/8")), "Sampling Hole")
        self.save([], {"Tee": "Branch / Tee"}, {}, {})
        self.assertEqual(vps.address_types_resolver().of(Fitting("Tee", "Run")), "Branch / Tee")   # picked per fitting
        self.assertIsNone(vps.address_types_resolver().addressed(Fitting("Tee", "Run")))

    def test_undefined_asked_and_remembered(self):
        self.save([], {"Elbow": "Elbow"}, {}, {"Tee : Run": "N/A"})
        types = vps.address_types_resolver()
        self.assertFalse(types.undefined(Fitting("Elbow", "90")))
        self.assertEqual(types.of(Fitting("Tee", "Run")), "N/A")
        self.assertTrue(types.undefined(Fitting("Tee", "Side")))
        types.set("Tee : Side", "Branch / Tee")                              # this run only
        self.assertEqual(types.of(Fitting("Tee", "Side")), "Branch / Tee")
        self.assertTrue(vps.address_types_resolver().undefined(Fitting("Tee", "Side")))
        self.assertIsNone(vps.remember_type("Tee : Side", "Branch / Tee"))   # Remember Choice: on the type
        self.assertEqual(vps.address_types_resolver().of(Fitting("Tee", "Side")), "Branch / Tee")
        self.assertTrue(vps.address_types_resolver().undefined(Fitting("Tee", "Other")))

    def test_older_callers_still_work(self):
        self.save(["Sampling Tee"], {}, {}, {})
        self.assertIn("sampling tee", vps.excluded_selection())                                # family name in set
        self.assertTrue(vps.is_sampling(Fitting("Sampling Tee", "A"), set(["sampling tee"])))  # plain set of names



class PipeAddress(unittest.TestCase):
    def test_format(self):
        real = vps.ec.named_value
        try:
            vps.ec.named_value = lambda el, name: "VEP-1" if name == "Panel #" else ""
            self.assertEqual(vps.pipe_address(object(), 2), "VEP-1: PORT 2")
            vps.ec.named_value = lambda el, name: ""
            self.assertEqual(vps.pipe_address(object(), 3), "ASD-##: PORT 3")
        finally:
            vps.ec.named_value = real
        self.assertEqual(vps.pipe_address(None, 1), "ASD-##: PORT 1")

    def test_tagged_kinds(self):
        self.assertNotIn(vps.BARB, vps.TAGGED)
        self.assertEqual(set(vps.TAGGED), set([vps.SAMPLING_HOLE, vps.CAPILLARY, vps.END_CAP, vps.TEST_POINT]))

if __name__ == "__main__":
    unittest.main()
