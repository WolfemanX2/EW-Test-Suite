# -*- coding: utf-8 -*-
"""lib/aspire_export.py: the ASPIRE project file Auto-Aspire writes."""
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import aspire_export as ax  # noqa: E402

E = ax.Entry


class Lengths(unittest.TestCase):
    def test_aspire_length_text(self):
        self.assertEqual(ax.aspire_length(188.0), u"15' 8\"")
        self.assertEqual(ax.aspire_length(6.0), u"6\"")
        self.assertEqual(ax.aspire_length(180.0), u"15'")
        self.assertEqual(ax.aspire_length(192.5), u"16' 1/2\"")
        self.assertEqual(ax.aspire_length(167.5), u"13' 11 1/2\"")
        self.assertEqual(ax.aspire_length(7.5), u"7 1/2\"")
        self.assertEqual(ax.aspire_length(0.0), u"0'")


class Matching(unittest.TestCase):
    def test_detector_type_from_names(self):
        self.assertEqual(ax.match_detector_type("VESDA VEU-A10"), "VEU")
        self.assertEqual(ax.match_detector_type("VEP-A00-1P"), "VEP")
        self.assertEqual(ax.match_detector_type("VESDA-E VEP-1 Pipe"), "VEP-1")
        self.assertEqual(ax.match_detector_type("vep1"), "VEP-1")
        self.assertEqual(ax.match_detector_type("VES-A00-P"), "VES")
        self.assertEqual(ax.match_detector_type("Smoke Detector", "ASD Unit"), None)
        self.assertEqual(ax.match_detector_type("", "VEU Detector"), "VEU")

    def test_hole_size_from_name(self):
        self.assertEqual(ax.match_hole_size("ASD-ConnectPointPro_Coupler_R22 : INSERT 5/64"), '5/64"')
        self.assertEqual(ax.match_hole_size("ASD-ConnectPointPro_Coupler_R22 : INSERT 5/64\""), '5/64"')
        self.assertEqual(ax.match_hole_size("Sampling Tee 3/4 : Hole 13/64\""), '13/64"')
        self.assertEqual(ax.match_hole_size("Sampling Tee 3/4 : Standard"), '1/8"')   # only the end of the type
        self.assertEqual(ax.match_hole_size("Test Point"), '1/8"')

    def test_45_elbow_only_when_its_angle_is_not_90(self):
        self.assertEqual(ax.bend_angle("NEX-ELBOW-VP-ELB-45", 45.0), 45)
        self.assertEqual(ax.bend_angle("NEX-ELBOW-VP-ELB-45", 90.0), 90)
        self.assertEqual(ax.bend_angle("NEX-ELBOW-VP-ELB-90", 45.0), 45)        # the Angle decides, not the family
        self.assertEqual(ax.bend_angle("Elbow", 93.0), 90)                      # within 5 degrees
        self.assertEqual(ax.bend_angle("Elbow", 85.0), 90)
        self.assertEqual(ax.bend_angle("Elbow", 41.0), 45)
        self.assertIsNone(ax.bend_angle("Elbow", 60.0))                         # neither: left out
        self.assertIsNone(ax.bend_angle("Elbow", 96.0))
        self.assertEqual(ax.bend_angle("NEX-ELBOW-VP-ELB-45", None), 45)        # no Angle: the family name
        self.assertEqual(ax.bend_angle("NEX-ELBOW-VP-ELB-90", None), 90)


def ft(feet, inches=0.0):
    return feet * 12.0 + inches


def port4():
    """PORT 4 of the VEWFD detector in the ASD-2B16 reference: a Branch dropping to an End Cap, then a Tee whose
    long side has a 45, a capillary, holes and bends to a test point, and whose short side ends in an End Cap."""
    def bend(cum, d, angle=90):
        return E("Elbow", "Elbow", d, cum, angle=angle)

    def hole(cum):
        return E("Sampling Hole", 'Insert : 1/8"', "", cum)
    side_a = [bend(ft(62, 5.5), "Back-Left", 45), E("Capillary", 'Ceiling : 1/8"', "Down", ft(65, 5.5), key=1),
              hole(ft(71, 5.5)), hole(ft(83, 5.5)), hole(ft(95, 5.5)), bend(ft(101, 5), "Back-Right"),
              bend(ft(101, 7), "Down"), bend(ft(103, 10.5), "Left-Back"), bend(ft(105, 1.5), "Up"),
              bend(ft(107, 5), "Front-Left"), bend(ft(107, 7), "Back-Left"), hole(ft(112, 2.5)), hole(ft(124, 2.5)),
              hole(ft(136, 2.5)), hole(ft(148, 2.5)), hole(ft(160, 2.5)), bend(ft(164, 4), "Front-Left"),
              bend(ft(170), "Down"), bend(ft(172, 4), "Front-Left"), bend(ft(195, 10.5), "Back-Left"),
              bend(ft(197, 5.5), "Down"), E("Test Point", "", "", ft(213, 6))]
    tee = E(ax.SPLIT, "Tee", "Left", ft(60, 11.5), split=ax.TBRANCH, first=side_a,
            second=[E("End Cap", 'Cap : 5/32"', "", ft(63, 11.5))])
    branch = E(ax.SPLIT, "Tee", "Down", ft(60, 2.5), split=ax.BRANCH,
               first=[E("End Cap", 'Cap : 5/32"', "", ft(63, 2.5))], second=[tee])
    return [bend(ft(13, 2), "Front"), bend(ft(29, 1), "Left"), bend(ft(30, 5.5), "Up"), bend(ft(35, 2), "Left"),
            bend(ft(40, 10.5), "Front"), hole(ft(45)), bend(ft(53, 3), "Left"), bend(ft(53, 5), "Down"),
            bend(ft(54, 6.5), "Front"), bend(ft(55, 5.5), "Up"), bend(ft(56, 7.5), "Right"), bend(ft(56, 9.5), "Front"),
            hole(ft(59, 5.5)), E("Union", "Union", "", ft(59, 10)), branch]


class Branches(unittest.TestCase):
    def test_matches_the_aspire_reference(self):
        items, length, holes, notes = ax.pipe_sections(port4(), 4)
        self.assertEqual(ax.aspire_length(length), "166' 2 1/2\"")          # ASPIRE's pipelength for PORT 4
        self.assertEqual(holes, 13)
        root = ET.fromstring(ax.project_xml("Job", "2026-12-09", [ax.Detector("A", "VEU", "VEWFD",
                                                                              [(4, items, length, holes)])])
                             .encode("iso-8859-1"))

        def walk(section, out, depth=0):
            for child in section:
                if child.tag == "pipesection":
                    out.append((depth, "SECTION", child.get("name")))
                    walk(child, out, depth + 1)
                else:
                    out.append((depth, child.get("type"), child.get("direction") or child.get("spname") or "",
                                child.get("rel"), child.get("distance")))
            return out
        got = walk(root.find("detectorinstallation/pipe/pipesection"), [])
        expect_start = [(0, "Bend", "F", "13' 2\"", "13' 2\""), (0, "Bend", "L", "15' 11\"", "29' 1\""),
                        (0, "Bend", "U", "1' 4 1/2\"", "30' 5 1/2\"")]
        self.assertEqual(got[:3], expect_start)
        names = [g for g in got if g[1] in ("SECTION", "Branch", "Tbranch", "Union", "Endcap", "Capillary",
                                              "Testpoint")]
        self.assertEqual([n[:3] for n in names], [
            (0, "Union", "4 1/2\"" and ""), (0, "Branch", "D"), (0, "SECTION", "Section1"),
            (1, "Endcap", "4:Section1-1"), (0, "SECTION", "Section2"), (1, "Tbranch", "L"),
            (1, "SECTION", "Section2"), (2, "Capillary", "D"), (2, "Testpoint", "4:Section2-10"),
            (1, "SECTION", "Section3"), (2, "Endcap", "4:Section3-1")])
        bends = [g for g in got if g[1] == "Bend"]
        self.assertIn((2, "Bend", "BL", "1' 6\"", "62' 5 1/2\""), bends)
        self.assertIn((2, "Bend", "FL", "2' 3 1/2\"", "107' 5\""), bends)
        holes_a = [g for g in walk(root.find("detectorinstallation/pipe/pipesection"), []) if g[1] == "Hole" and g[0] == 2]
        self.assertEqual([h[2] for h in holes_a], ["4:Section2-%d" % n for n in range(2, 10)])
        b45 = [i for i in root.iter("item") if i.get("id") == "BEND_45"]
        self.assertEqual((b45[0].get("directionvector"), b45[0].get("typedesc")), ("X1Y0Z-1", "Bend 45"))
        self.assertEqual(notes, [])

    def test_carry_on_after_a_branch_keeps_its_hole_numbers(self):
        # second reference: after a Branch the run carries on in Section2, its holes still numbered Section0-n
        entries = [E("Sampling Hole", "H", "", 120.0),
                   E(ax.SPLIT, "Tee", "Right", 240.0, split=ax.BRANCH, first=[E("Sampling Hole", "H", "", 258.0)],
                     second=[E("Sampling Hole", "H", "", 300.0), E("Test Point", "", "", 420.0)])]
        items, _, _, _ = ax.pipe_sections(entries, 1)
        names = [i.get("spname") for i in items[1]["sections"][1][1]]
        self.assertEqual(items[1]["sections"][0][0], "Section1")
        self.assertEqual(items[1]["sections"][1][0], "Section2")
        self.assertEqual(names, ["1:Section0-2", "1:Section0-3"])

    def test_split_kind(self):
        # run comes in from the back (out of the tee toward it: -Y); straight on is +Y
        self.assertEqual(ax.split_kind((0, -1, 0), {"a": (0, 1, 0), "b": (1, 0, 0)}), (ax.BRANCH, "a"))
        # fed through the side: both outlets at right angles to the pipe coming in
        self.assertEqual(ax.split_kind((0, -1, 0), {"a": (1, 0, 0), "b": (-1, 0, 0)}), (ax.TBRANCH, None))

    def test_direction_letters(self):
        self.assertEqual(ax.direction_letters("Left-Back"), "BL")
        self.assertEqual(ax.direction_letters("Front (branch Left)"), "F")
        self.assertEqual(ax.direction_vector("BL"), "X1Y0Z-1")
        self.assertEqual(ax.direction_vector("FR"), "X-1Y0Z1")


class Criteria(unittest.TestCase):
    def test_each_criterion_sets_limit_target_and_thresholds(self):
        for c in ax.CRITERIA:
            root = ET.fromstring(ax.project_xml("Job", "2026-12-09", [ax.Detector("A", "VEU", c.label, [])])
                                 .encode("iso-8859-1"))
            det = root.find("detectorinstallation")
            self.assertEqual((det.get("sensitivity.constraint"), det.get("displayen54target")), (c.limit, c.target))
            fire1 = [t for t in det.iter("threshold") if t.get("name") == "Fire 1"][0]
            self.assertEqual((fire1.get("maximumtransporttime"), fire1.get("sensitivity.minimumholesensitivity")),
                             (c.fire1_time, c.minimum[2]))
        self.assertEqual([c.label for c in ax.CRITERIA if c.label not in ax.CRITERIA_MAIN],
                         ["High Sens (Below 300fpm)", "High Sens (Above 300fpm)", "Low Sens (Below 300fpm)",
                          "Low Sens (Above 300fpm)"])


class RunItems(unittest.TestCase):
    def test_items_rel_and_distance(self):
        entries = [E("Elbow", "E", "Front", 180.0), E("Coupling", "C", "", 300.0),       # couplings are passed over
                   E("Sampling Hole", "INSERT 5/64", "", 360.0, address="P1:S0:H1", key=5),
                   E("Sampling Hole", "Ceiling Insert", "", 400.0, address="P1:S0:H1", key=5),  # flex end: same point
                   E("Sampling Hole", "INSERT 5/64", "", 528.0, address="P1:S0:H2"),
                   E("Test Point", "Test Point", "", 600.0, address="P1:S0:TP")]
        items, length, holes, notes = ax.pipe_sections(entries, 1)
        self.assertEqual([i["type"] for i in items], ["Bend", "Hole", "Hole", "Testpoint"])
        self.assertEqual([i["rel"] for i in items], [180.0, 180.0, 168.0, 72.0])
        self.assertEqual([i["distance"] for i in items], [180.0, 360.0, 528.0, 600.0])
        self.assertEqual([i.get("spname") for i in items[1:]], ["1:Section0-1", "1:Section0-2", "1:Section0-3"])
        self.assertEqual(items[1]["hole"], '5/64"')
        self.assertEqual((length, holes), (528.0, 2))      # a pipe's length is to its last sample point
        self.assertEqual(notes, [])

    def test_address_types_and_unions(self):
        entries = [E("Union", "U", "", 120.0),
                   E("Barb", "Barb : 1/8\"", "Down", 240.0, address="P1:S0:H1", key=7),
                   E("Capillary", "Ceiling : 5/64\"", "Down", 240.0, address="P1:S0:H1", key=7),    # same drop: one
                   E("Capillary", "Ceiling : 5/64\"", "Down", 300.0, key=9),                         # off a plain tee
                   E("End Cap", "Cap : 1/8\"", "", 400.0, address="P1:S0:H3")]
        items, length, holes, _ = ax.pipe_sections(entries, 1)
        self.assertEqual([i["type"] for i in items], ["Union", "Capillary", "Capillary", "Endcap"])
        self.assertEqual([i["rel"] for i in items], [120.0, 120.0, 60.0, 100.0])
        self.assertEqual((length, holes), (400.0, 3))
        root = ET.fromstring(ax.project_xml("Job", "2026-12-08", [ax.Detector("A", "VEU", "EWFD",
                                                                              [(1, items, length, holes)])])
                             .encode("iso-8859-1"))
        union, cap, _, cap_end = list(root.iter("item"))
        self.assertEqual((union.get("typedesc"), union.get("bompartid"), union.get("id")),
                         ("Socket Union", "VP-UNION", "UNION"))
        self.assertEqual((cap.get("tubelength"), cap.get("bompartid"), cap.get("holediameter"), cap.get("direction")),
                         ("15'", "E700-CAP-KIT", '5/64"', "D"))     # the Capillary's size, not the Barb's
        self.assertEqual((cap_end.get("type"), cap_end.get("id"), cap_end.get("spname")),
                         ("Endcap", "ENDCAP", "1:Section0-3"))


class Project(unittest.TestCase):
    def test_project_file(self):
        items, length, holes, _ = ax.pipe_sections([E("Elbow", "E", "Right", 180.0),
                                                    E("Elbow", "E45", "Right", 180.0, angle=45),
                                                    E("Sampling Hole", "INSERT 5/64", "", 360.0, address="P3:S0:H1")], 3)
        text = ax.project_xml("Job", "2026-12-08", [
            ax.Detector("ASD-1", "VEP", "High Sens (Below 300fpm)", [(3, items, length, holes)]),
            ax.Detector("ASD-2", "VEU", "VEWFD", [(1, items, length, holes)])])
        root = ET.fromstring(text.encode("iso-8859-1"))
        dets = root.findall("detectorinstallation")
        self.assertEqual([d.get("name") for d in dets], ["ASD-1", "ASD-2"])      # every detector in one file
        self.assertEqual(dets[1].get("aspiratorspeed"), "8")
        det = dets[0]
        self.assertEqual(det.get("type"), "VEP")
        self.assertEqual(det.get("aspiratorspeed"), "4")
        self.assertEqual(det.get("endcapusage"), "Create a Balanced Design")
        self.assertEqual(det.get("sensitivity.constraint"), "UL7_SA High Sens (Below 300fpm)")
        self.assertEqual(det.get("totalpipelength"), "30'")
        self.assertEqual(root.get("installer"), "Nexus")
        for t in root.iter("threshold"):
            self.assertEqual(t.get("sensitivity.displaythreshold"), "1")
            self.assertEqual(t.get("sensitivity.safetyfactor"), "0%")
        pipe = det.find("pipe")
        self.assertEqual(pipe.get("name"), "PORT 3")
        self.assertEqual(pipe.get("sensitivity.safetyfactor_fire1"), "0")
        bend, bend45, hole = list(pipe.iter("item"))
        self.assertEqual((bend.get("direction"), bend.get("directionvector"), bend.get("rel"), bend.get("id")),
                         ("R", "X-1Y0Z0", "15'", "BEND"))
        self.assertEqual((bend45.get("bompartid"), bend45.get("typedesc"), bend45.get("primaryangle"), bend45.get("id")),
                         ("VP-ELB-45", "Bend 45", "45", "BEND_45"))
        self.assertEqual((hole.get("holediameter"), hole.get("distance")), ('5/64"', "30'"))


class PipeNumbers(unittest.TestCase):
    def test_model_pipes_two_to_four(self):
        self.assertEqual(ax.aspire_pipe_numbers([2, 3, 4]), [(2, 1), (3, 2), (4, 3)])
        self.assertEqual(ax.aspire_pipe_numbers([1, 2]), [])
        self.assertEqual(ax.aspire_pipe_numbers([1, 3]), [(3, 2)])


class CapillaryHoleSize(unittest.TestCase):
    """A Barb and the Capillary off it are one ASPIRE Capillary: the Capillary's hole size wins."""
    def test_capillary_size_over_barb(self):
        entries = [E("Barb", "Coupler : BARB_INS", "Down", 240.0, address="P1:S0:H1", key=7),
                   E("Capillary", 'Anchor : 3/16"', "Down", 240.0, address="P1:S0:H1", key=7),
                   E("Barb", 'Coupler : BARB 1/8"', "Down", 300.0, key=8),
                   E("Capillary", "Anchor : Plain", "Down", 300.0, key=8),
                   E("Capillary", 'Anchor : 9/64"', "Down", 360.0, key=9)]
        items, _, holes, _ = ax.pipe_sections(entries, 1)
        self.assertEqual([i["hole"] for i in items], ['3/16"', '1/8"', '9/64"'])
        self.assertEqual(holes, 3)

    def test_capillary_first_then_barb(self):
        entries = [E("Capillary", 'Anchor : 5/32"', "Down", 240.0, key=7),
                   E("Barb", 'Coupler : BARB 1/8"', "Down", 240.0, key=7)]
        items, _, _, _ = ax.pipe_sections(entries, 1)
        self.assertEqual([i["hole"] for i in items], ['5/32"'])


class ExhaustLength(unittest.TestCase):
    def test_written_as_exhaustlength(self):
        def length_of(d):
            root = ET.fromstring(ax.project_xml("Job", "2026-12-14", [d]).encode("iso-8859-1"))
            return list(root.iter("detectorinstallation"))[0].get("exhaustlength")
        self.assertEqual(length_of(ax.Detector("A", "VEU", "EWFD", [], 149)), "12' 5\"")
        self.assertEqual(length_of(ax.Detector("A", "VEU", "EWFD", [])), "0'")


class MeasuredBend(unittest.TestCase):
    def test_bend_between_pipes(self):
        import math
        self.assertAlmostEqual(ax.bend_from_directions((0, 0, 1), (1, 0, 0)), 90.0)      # square
        self.assertAlmostEqual(ax.bend_from_directions((0, 0, 1), (0, 0, -1)), 0.0)      # straight through
        r = math.radians(135)
        self.assertAlmostEqual(ax.bend_from_directions((1, 0, 0), (math.cos(r), math.sin(r), 0)), 45.0)
        r = math.radians(87)                                                               # a 93 degree bend
        self.assertEqual(ax.bend_angle("Elbow", ax.bend_from_directions((1, 0, 0), (math.cos(r), math.sin(r), 0))), 90)
        self.assertIsNone(ax.bend_from_directions(None, (1, 0, 0)))


class CopiedBranches(unittest.TestCase):
    """A branch copied from another keeps the same ADDRESS values: its points are still exported (flagged)."""
    def test_same_address_different_points(self):
        entries = [E("Sampling Hole", "INSERT", "", 100.0, address="P1:S1:H1", key=1),
                   E("Sampling Hole", "INSERT", "", 200.0, address="P1:S1:H1", key=2),
                   E("End Cap", "CAP", "", 300.0, address="P1:S1:H2", key=3)]
        items, _, holes, notes = ax.pipe_sections(entries, 1)
        self.assertEqual([i["type"] for i in items], ["Hole", "Hole", "Endcap"])
        self.assertEqual(holes, 3)
        self.assertEqual(len(notes), 1)
        self.assertIn("P1:S1:H1", notes[0])


if __name__ == "__main__":
    unittest.main()
