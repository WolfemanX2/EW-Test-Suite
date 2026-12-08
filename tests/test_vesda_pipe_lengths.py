# -*- coding: utf-8 -*-
"""lib/vesda_pipe_lengths.py: the order pipes and fittings are listed in, and the 1/2" rounding.

Networks are built from labels: P = pipe (length in the table), F = fitting, X = a pipe of a type not ticked,
DET = the detector."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\\ on the path)
import vesda_pipe_lengths as vpl  # noqa: E402


class Net(object):
    def __init__(self, lengths, *chains):
        self.lengths = lengths
        self.links = {}
        for chain in chains:
            for a, b in zip(chain, chain[1:]):
                self.links.setdefault(a, []).append(b)
                self.links.setdefault(b, []).append(a)

    def kind(self, i):
        if i.startswith("P"):
            return vpl.PIPE
        if i.startswith("F"):
            return vpl.FITTING
        return None

    def run(self, start):
        return vpl.ordered_run(start, "DET", lambda i: self.links.get(i, []), self.kind,
                               lambda i: self.lengths.get(i, 0.0))


class Rounding(unittest.TestCase):
    def test_always_rounds_up_to_the_next_half_inch(self):
        self.assertEqual(vpl.round_half_inch(1.0), 12.0)                 # already on a 1/2": unchanged
        self.assertEqual(vpl.round_half_inch((12.5 + 1e-9) / 12), 12.5)  # floating point hair over: unchanged
        self.assertEqual(vpl.round_half_inch(12.1 / 12), 12.5)
        self.assertEqual(vpl.round_half_inch(0.625 / 12), 1.0)           # 5/8" -> 1"
        self.assertEqual(vpl.round_half_inch(12.51 / 12), 13.0)

    def test_feet_inches_text(self):
        self.assertEqual(vpl.feet_inches(147.5), u"12' - 3 1/2\"")
        self.assertEqual(vpl.feet_inches(24.0), u"2' - 0\"")
        self.assertEqual(vpl.feet_inches(0.5), u"0' - 1/2\"")
        self.assertEqual(vpl.feet_text(147.5), u"12.2917")
        self.assertEqual(vpl.feet_text(144.0), u"12")
        self.assertEqual(vpl.feet_text(6.0), u"0.5")


class Order(unittest.TestCase):
    def test_straight_run_lists_fittings_between_pipes(self):
        net = Net({}, ["DET", "P1", "F1", "P2", "F2", "P3"])
        self.assertEqual(net.run("P1"), [("P1", 0, None), ("F1", 0, None), ("P2", 0, None),
                                         ("F2", 0, None), ("P3", 0, None)])

    def test_main_run_is_the_longer_side_and_branches_follow_as_sections(self):
        # tee T: short branch Pb (2 ft), long main Pm1 - E - Pm2 (10 + 10 ft)
        net = Net({"Pb": 2.0, "Pm1": 10.0, "Pm2": 10.0},
                  ["DET", "P1", "FT", "Pm1", "FE", "Pm2"], ["FT", "Pb", "Fcap"])
        self.assertEqual(net.run("P1"), [("P1", 0, None), ("FT", 0, None), ("Pm1", 0, None), ("FE", 0, None),
                                         ("Pm2", 0, None), ("Pb", 1, "FT"), ("Fcap", 1, None)])

    def test_branches_off_a_branch_come_after(self):
        net = Net({"Pm": 50.0, "Pb": 10.0, "Pbb": 1.0, "Pb2": 5.0},
                  ["DET", "P1", "FT1", "Pm", "FT2", "Pm2"], ["FT1", "Pb", "FT3", "Pb2"], ["FT3", "Pbb"],
                  ["FT2", "Pc"])
        # S0 main run, then sections in the order their tees were reached: S1 off FT1, S2 off FT2, S3 off FT3
        self.assertEqual(net.run("P1"), [("P1", 0, None), ("FT1", 0, None), ("Pm", 0, None), ("FT2", 0, None),
                                         ("Pm2", 0, None), ("Pb", 1, "FT1"), ("FT3", 1, None), ("Pb2", 1, None),
                                         ("Pc", 2, "FT2"), ("Pbb", 3, "FT3")])

    def test_untick_pipe_type_ends_the_run(self):
        net = Net({}, ["DET", "P1", "F1", "X1", "P2"])
        self.assertEqual([i for i, _, _ in net.run("P1")], ["P1", "F1"])

    def test_loop_is_listed_once(self):
        net = Net({}, ["DET", "P1", "FA", "P2", "FB", "P3", "FA"])
        ids = [i for i, _, _ in net.run("P1")]
        self.assertEqual(sorted(ids), sorted(set(ids)))
        self.assertEqual(len(ids), 5)


if __name__ == "__main__":
    unittest.main()
