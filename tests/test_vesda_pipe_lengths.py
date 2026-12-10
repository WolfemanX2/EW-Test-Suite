# -*- coding: utf-8 -*-
"""lib/vesda_pipe_lengths.py: the order pipes and fittings are listed in, and the 1/2" rounding.

Networks are built from labels: P = pipe (length in the table), Q = flex pipe, F = fitting, S = sampling point
(a fitting), X = a pipe of a type not ticked, DET = the detector."""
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
        if i.startswith("Q"):
            return vpl.FLEX
        if i.startswith("F") or i.startswith("S"):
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
        self.assertEqual(vpl.feet_inches(147.5), u"12'3 1/2\"")
        self.assertEqual(vpl.feet_inches(24.0), u"2'0\"")
        self.assertEqual(vpl.feet_inches(0.5), u"0'1/2\"")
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


    def test_flex_drop_stays_in_its_section(self):
        # FT1 tees a flex drop to sampling point S1; FT2 has a sampling point straight on it (S2); main carries on
        net = Net({"Pm": 10.0, "Pm2": 10.0}, ["DET", "P1", "FT1", "Pm", "FT2", "Pm2", "Scap"],
                  ["FT1", "Q1", "S1"], ["FT2", "S2"])
        self.assertEqual(net.run("P1"), [("P1", 0, None), ("FT1", 0, None), ("Q1", 0, None), ("S1", 0, None),
                                         ("Pm", 0, None), ("FT2", 0, None), ("S2", 0, None), ("Pm2", 0, None),
                                         ("Scap", 0, None)])

    def test_flex_drop_on_a_branch_stays_on_the_branch(self):
        net = Net({"Pm": 20.0, "Pb": 5.0}, ["DET", "P1", "FT1", "Pm", "Sa"], ["FT1", "Pb", "FT2", "Pb2", "Sb"],
                  ["FT2", "Q1", "Sd"])
        sections = dict((i, s) for i, s, _ in net.run("P1"))
        self.assertEqual(sections["Sd"], 1)
        self.assertEqual(sections["Sb"], 1)
        self.assertEqual(sections["Sa"], 0)


class Links(unittest.TestCase):
    def test_tee_records_main_and_branches(self):
        net = Net({"Pb": 2.0, "Pm1": 10.0}, ["DET", "P1", "FT", "Pm1"], ["FT", "Pb"], ["FT", "Q1", "Sd"])
        links = {}
        vpl.ordered_run("P1", "DET", lambda i: net.links.get(i, []), net.kind, lambda i: net.lengths.get(i, 0.0),
                        links=links)
        self.assertEqual(links["FT"], ("Pm1", ["Pb", "Q1"]))
        self.assertEqual(links["P1"], ("FT", []))


class FittingSteps(unittest.TestCase):
    def steps(self, net, start="P1"):
        links = {}
        order = vpl.ordered_run(start, "DET", lambda i: net.links.get(i, []), net.kind,
                                lambda i: net.lengths.get(i, 0.0), links=links)
        return vpl.fitting_steps(order, links, lambda i: net.kind(i) in (vpl.PIPE, vpl.FLEX),
                                 lambda i: net.lengths.get(i, 0.0) * 12)

    def test_distance_is_the_pipe_back_to_the_previous_fitting(self):
        # DET - P1 2' - FE - Pm 10' - FT - Pm2 6' - Fcap ; FT - Pb 5' - Fb ; FT - Q1 1' - Sd (flex drop)
        net = Net({"P1": 2.0, "Pm": 10.0, "Pm2": 6.0, "Pb": 5.0, "Q1": 1.0},
                  ["DET", "P1", "FE", "Pm", "FT", "Pm2", "Fcap"], ["FT", "Pb", "Fb"], ["FT", "Q1", "Sd"])
        self.assertEqual(self.steps(net), [("FE", 0, 24.0, False), ("FT", 0, 120.0, False), ("Sd", 0, 12.0, False),
                                           ("Fcap", 0, 72.0, False), ("Fb", 1, 60.0, False)])

    def test_fittings_back_to_back_are_zero_and_pipes_add_up(self):
        net = Net({"P1": 1.0, "P2": 2.0}, ["DET", "P1", "P2", "F1", "F2"])
        self.assertEqual(self.steps(net), [("F1", 0, 36.0, False), ("F2", 0, 0.0, False)])

    def test_a_run_ending_in_a_pipe_gets_an_open_end(self):
        net = Net({"P1": 1.0, "P2": 4.0}, ["DET", "P1", "F1", "P2"])
        self.assertEqual(self.steps(net), [("F1", 0, 12.0, False), ("P2", 0, 48.0, True)])


class Direction(unittest.TestCase):
    F, R, U = (0, 1, 0), (1, 0, 0), (0, 0, 1)     # detector facing +Y, right +X

    def name(self, v):
        return vpl.direction_name(v, self.F, self.R, self.U)

    def test_straight_directions(self):
        self.assertEqual(self.name((0, 1, 0)), "Front")
        self.assertEqual(self.name((0, -1, 0)), "Back")
        self.assertEqual(self.name((1, 0, 0)), "Right")
        self.assertEqual(self.name((-1, 0, 0)), "Left")
        self.assertEqual(self.name((0, 0, 1)), "Up")
        self.assertEqual(self.name((0, 0, -2)), "Down")

    def test_angles_combine_two_larger_first(self):
        self.assertEqual(self.name((-1, 1, 0)), "Front-Left")
        self.assertEqual(self.name((0.5, 0, 0.87)), "Up-Right")
        self.assertEqual(self.name((0.2, 1, 0)), "Front")          # about 11 degrees off: still Front

    def test_reference_is_the_detector_not_the_project(self):
        # detector facing +X: its right is -Y
        self.assertEqual(vpl.direction_name((0, -1, 0), (1, 0, 0), (0, -1, 0), (0, 0, 1)), "Right")

    def test_tee_text(self):
        self.assertEqual(vpl.direction_text("Front", ["Left", "Down"]), "Front (branch Left, Down)")
        self.assertEqual(vpl.direction_text("Up", []), "Up")
        self.assertEqual(vpl.direction_text("", ["Left"]), "branch Left")


class DetectorList(unittest.TestCase):
    def test_vesda_names(self):
        for name in ("VESDA VEU-A10", "VEP-A00-1P", "VEP-1", "vep1", "VES-A10-P", "ASD_VEU", "VESDA-E VEP"):
            self.assertTrue(vpl.is_vesda_name(name), name)
        for name in ("VESDA", "VESDA-E", "Smoke Detector", "REVERSE", "VEUX"):
            self.assertFalse(vpl.is_vesda_name(name), name)
        self.assertTrue(vpl.is_vesda_name("ASD Detector", "VEU Standard"))     # family or type name


class Addresses(unittest.TestCase):
    def test_holes_count_per_section_from_one(self):
        order = [("P1", 0, None), ("S1", 0, None), ("P2", 0, None), ("S2", 0, None), ("Pb", 1, "FT"),
                 ("S3", 1, None), ("S5", 1, None), ("Pc", 2, "FT"), ("S6", 2, None)]
        out = vpl.sampling_addresses(order, lambda i: i.startswith("S"), lambda i, n: 3)
        self.assertEqual(out, {"S1": "P3:S0:H1", "S2": "P3:S0:H2", "S3": "P3:S1:H1", "S5": "P3:S1:H2",
                               "S6": "P3:S2:H1"})

    def test_flex_end_copies_its_tee_and_is_not_a_hole(self):
        order = [("P1", 0, None), ("S1", 0, None), ("Q1", 0, None), ("Sx", 0, None), ("P2", 0, None),
                 ("S2", 0, None)]
        out = vpl.sampling_addresses(order, lambda i: i.startswith("S"), lambda i, n: 1,
                                     lambda i: "S1" if i == "Sx" else None)
        self.assertEqual(out, {"S1": "P1:S0:H1", "Sx": "P1:S0:H1", "S2": "P1:S0:H2"})

    def test_test_port_is_tp_and_not_a_hole(self):
        order = [("S1", 0, None), ("T1", 0, None), ("S2", 0, None), ("T2", 1, "FT")]
        out = vpl.sampling_addresses(order, lambda i: i[0] in "ST", lambda i, n: 2, None,
                                     lambda i: i.startswith("T"))
        self.assertEqual(out, {"S1": "P2:S0:H1", "T1": "P2:S0:TP", "S2": "P2:S0:H2", "T2": "P2:S1:TP"})

    def test_hole_of_another_size_gets_its_size(self):
        order = [("S1", 0, None), ("S2", 0, None), ("T1", 0, None), ("Sx", 0, None)]
        out = vpl.sampling_addresses(order, lambda i: i[0] in "ST", lambda i, n: 2,
                                     lambda i: "S2" if i == "Sx" else None, lambda i: i.startswith("T"),
                                     lambda i: u'1/8"' if i in ("S2", "T1") else None)
        self.assertEqual(out, {"S1": "P2:S0:H1", "S2": u'P2:S0:H2:1/8"', "T1": "P2:S0:TP",
                               "Sx": u'P2:S0:H2:1/8"'})           # a flex end copies the size too

    def test_no_pipe_number_leaves_it_out(self):
        out = vpl.sampling_addresses([("S1", 0, None)], lambda i: True, lambda i, n: None)
        self.assertEqual(out, {})


if __name__ == "__main__":
    unittest.main()
