# -*- coding: utf-8 -*-
"""lib/auto_circuit.py: a Readdress run is one Undo."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import auto_circuit  # noqa: E402


class Group(object):
    """A TransactionGroup that remembers what happened to it."""
    made = []

    def __init__(self, doc, name):
        self.name, self.state = name, "new"
        Group.made.append(self)

    def Start(self):
        self.state = "started"

    def HasStarted(self):
        return self.state != "new"

    def HasEnded(self):
        return self.state in ("merged", "rolled back")

    def Assimilate(self):
        self.state = "merged"

    def RollBack(self):
        self.state = "rolled back"


class Finishes(object):
    def __init__(self, *args):
        pass

    def run(self):
        Finishes.seen = Group.made[-1].state


class Fails(object):
    def __init__(self, *args):
        pass

    def run(self):
        raise RuntimeError("stopped part way")


class OneUndoPerRun(unittest.TestCase):
    def setUp(self):
        self.saved = (auto_circuit.TransactionGroup, auto_circuit.SlcReaddress, auto_circuit.NacReaddress)
        auto_circuit.TransactionGroup = Group
        del Group.made[:]

    def tearDown(self):
        auto_circuit.TransactionGroup, auto_circuit.SlcReaddress, auto_circuit.NacReaddress = self.saved

    def test_the_run_happens_inside_one_group_that_is_merged(self):
        auto_circuit.SlcReaddress = Finishes
        auto_circuit.readdress("SLC", {}, False)
        self.assertEqual(Finishes.seen, "started")
        self.assertEqual([(g.name, g.state) for g in Group.made], [(auto_circuit.TITLES["SLC"], "merged")])

    def test_nac_and_voice_too(self):
        auto_circuit.NacReaddress = Finishes
        for kind in ("N", "V"):
            auto_circuit.readdress(kind, {}, True)
        self.assertEqual([(g.name, g.state) for g in Group.made],
                         [(auto_circuit.TITLES["N"], "merged"), (auto_circuit.TITLES["V"], "merged")])

    def test_a_run_that_stops_keeps_what_it_saved(self):
        auto_circuit.SlcReaddress = Fails
        with self.assertRaises(RuntimeError):
            auto_circuit.readdress("SLC", {}, False)
        self.assertEqual(Group.made[-1].state, "merged")


import conduit_routing as cr  # noqa: E402


class Type(object):
    """A ConduitType: its label is 'Family : Name'."""
    def __init__(self, name, bend=True):
        self.FamilyName, self.Name = "Conduit", name
        self.Elbow = object() if bend else None
        self.RoutingPreferenceManager = None


class Units(object):
    def GetUnits(self):
        raise Exception("no unit parser outside Revit: plain numbers are feet")


class Level(object):
    Name = "Level 1"
    Elevation = 100.0


class LinkElevation(unittest.TestCase):
    def test_one_for_the_chain_or_one_per_link(self):
        self.assertEqual(cr.link_z(12.0, 3), 12.0)
        self.assertEqual(cr.link_z([10.0, 12.0], 1), 12.0)


class RouteSettings(unittest.TestCase):
    def setUp(self):
        self.asked = []
        self.saved = (auto_circuit.forms.ask_for_string, auto_circuit.ec.alert)
        answers = ["abc", "9"]

        def ask(default=None, prompt=None, title=None):
            self.asked.append(default)
            return answers.pop(0)
        auto_circuit.forms.ask_for_string = ask
        auto_circuit.ec.alert = lambda *a, **k: self.asked.append("alert")

    def tearDown(self):
        auto_circuit.forms.ask_for_string, auto_circuit.ec.alert = self.saved

    def test_each_conduit_type_at_its_own_elevation_asking_once_for_one_without(self):
        cfg = {"elevations": {"Conduit : EMT": "15"}}
        emt, pvc = Type("EMT"), Type("PVC")
        got = auto_circuit.elevations(Units(), cfg, [emt, pvc, emt, pvc], Level(), "t")
        self.assertEqual(got, {"Conduit : EMT": 15.0, "Conduit : PVC": 9.0})
        self.assertEqual(self.asked, [cr.DEFAULT_ELEVATION_TEXT, "alert", "abc"])   # unreadable: asked again

    def test_conduit_types_without_a_bend_are_asked_about(self):
        auto_circuit.ec.alert = lambda *a, **k: auto_circuit.ROUTE_ANYWAY
        self.assertTrue(auto_circuit.bends_ok([Type("EMT"), Type("PVC", bend=False)], "t"))
        auto_circuit.ec.alert = lambda *a, **k: auto_circuit.CANCEL_ROUTE
        self.assertFalse(auto_circuit.bends_ok([Type("PVC", bend=False)], "t"))
        auto_circuit.ec.alert = lambda *a, **k: self.fail("no question when every type has a bend")
        self.assertTrue(auto_circuit.bends_ok([Type("EMT")], "t"))


if __name__ == "__main__":
    unittest.main()
