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
        self.assertTrue(ax.is_bend_45("NEX-ELBOW-VP-ELB-45", 45.0))
        self.assertFalse(ax.is_bend_45("NEX-ELBOW-VP-ELB-45", 90.0))
        self.assertFalse(ax.is_bend_45("NEX-ELBOW-VP-ELB-90", 45.0))

    def test_direction_letter_takes_the_larger_part(self):
        self.assertEqual(ax.direction_letter("Front"), "F")
        self.assertEqual(ax.direction_letter("Left-Up"), "L")
        self.assertEqual(ax.direction_letter("Down (branch Left)"), "D")
        self.assertEqual(ax.direction_letter(""), None)


class RunItems(unittest.TestCase):
    def test_items_rel_and_distance(self):
        entries = [E("Elbow", "E", "Front", 180.0, 0), E("Coupling", "C", "", 300.0, 0),
                   E("In Pipe", "INSERT 5/64", "", 360.0, 0, "P1:S0:H1"),
                   E("In Pipe", "Ceiling Insert", "", 400.0, 0, "P1:S0:H1"),     # flex end: same address
                   E("In Pipe", "INSERT 5/64", "", 528.0, 0, "P1:S0:H2"),
                   E("Test Port", "Test Point", "", 600.0, 0, "P1:S0:TP")]
        items, length, holes, notes = ax.run_items(entries, 1)
        self.assertEqual([i["type"] for i in items], ["Bend", "Union", "Hole", "Hole", "Testpoint"])
        self.assertEqual([i["rel"] for i in items], [180.0, 120.0, 60.0, 168.0, 72.0])
        self.assertEqual([i["distance"] for i in items], [180.0, 300.0, 360.0, 528.0, 600.0])
        self.assertEqual([i.get("spname") for i in items[2:]], ["1:Section0-1", "1:Section0-2", "1:Section0-3"])
        self.assertEqual(items[2]["hole"], '5/64"')
        self.assertEqual((length, holes), (528.0, 2))      # a pipe's length is to its last hole
        self.assertEqual(notes, [])

    def test_address_types_and_couplings(self):
        entries = [E("Coupling", "C", "", 120.0, 0),
                   E("Barb", "Barb : 1/8\"", "Down", 240.0, 0, "P1:S0:H1", key=7),
                   E("Capillary", "Ceiling : 5/64\"", "Down", 240.0, 0, "P1:S0:H1", key=7),     # same drop: one item
                   E("Capillary", "Ceiling : 5/64\"", "Down", 300.0, 0, "", key=9),             # off a plain tee
                   E("End Cap", "Cap : 1/8\"", "", 400.0, 0, "P1:S0:H3")]
        items, length, holes, _ = ax.run_items(entries, 1)
        self.assertEqual([i["type"] for i in items], ["Union", "Capillary", "Capillary", "Endcap"])
        self.assertEqual([i["rel"] for i in items], [120.0, 120.0, 60.0, 100.0])
        self.assertEqual(items[1]["direction"], "D")
        self.assertEqual((length, holes), (400.0, 3))
        root = ET.fromstring(ax.project_xml("Job", "2026-12-08", [ax.Detector("A", "VEU", "UL7_DUCT",
                                                                              [(1, items, length, holes)])])
                             .encode("iso-8859-1"))
        union, cap, _, cap_end = list(root.iter("item"))
        self.assertEqual((union.get("typedesc"), union.get("bompartid"), union.get("id")),
                         ("Socket Union", "VP-UNION", "UNION"))
        self.assertEqual((cap.get("tubelength"), cap.get("bompartid"), cap.get("holediameter")),
                         ("15'", "E700-CAP-KIT", '1/8"'))
        self.assertEqual((cap_end.get("type"), cap_end.get("id"), cap_end.get("spname")), ("Endcap", "ENDCAP", "1:Section0-3"))

    def test_branches_are_noted_not_exported(self):
        items, _, _, notes = ax.run_items([E("Elbow", "E", "Up", 12.0, 0), E("Elbow", "E", "Left", 30.0, 1)], 2)
        self.assertEqual(len(items), 1)
        self.assertEqual(len(notes), 1)


class Project(unittest.TestCase):
    def test_project_file(self):
        items, length, holes, _ = ax.run_items([E("Elbow", "E", "Right", 180.0, 0),
                                                E("Elbow", "E45", "Right", 180.0, 0, angle=45),
                                                E("In Pipe", "INSERT 5/64", "", 360.0, 0, "P3:S0:H1")], 3)
        text = ax.project_xml("Job", "2026-12-08", [
            ax.Detector("ASD-1", "VEP", "UL7_OA Open Area (Below 300fpm)", [(3, items, length, holes)]),
            ax.Detector("ASD-2", "VEU", "UL7_NFPA 76 - VEWFD", [(1, items, length, holes)])])
        root = ET.fromstring(text.encode("iso-8859-1"))
        dets = root.findall("detectorinstallation")
        self.assertEqual([d.get("name") for d in dets], ["ASD-1", "ASD-2"])      # every detector in one file
        self.assertEqual(dets[1].get("aspiratorspeed"), "8")
        det = dets[0]
        self.assertEqual(det.get("name"), "ASD-1")
        self.assertEqual(det.get("type"), "VEP")
        self.assertEqual(det.get("aspiratorspeed"), "4")
        self.assertEqual(det.get("endcapusage"), "Create a Balanced Design")
        self.assertEqual(det.get("sensitivity.constraint"), "UL7_OA Open Area (Below 300fpm)")
        self.assertEqual(det.get("totalpipelength"), "30'")
        self.assertEqual(root.get("installer"), "Nexus")
        for t in root.iter("threshold"):
            self.assertEqual(t.get("sensitivity.displaythreshold"), "1")
            self.assertEqual(t.get("sensitivity.safetyfactor"), "0%")
        pipe = root.find("detectorinstallation/pipe")
        self.assertEqual(pipe.get("name"), "PORT 3")
        self.assertEqual(pipe.get("sensitivity.safetyfactor_fire1"), "0")
        bend, bend45, hole = list(pipe.iter("item"))
        self.assertEqual((bend45.get("bompartid"), bend45.get("typedesc"), bend45.get("primaryangle")),
                         ("VP-ELB-45", "Bend 45", "45"))
        self.assertEqual((bend.get("direction"), bend.get("directionvector"), bend.get("rel")), ("R", "X-1Y0Z0", "15'"))
        self.assertEqual((hole.get("holediameter"), hole.get("distance")), ('5/64"', "30'"))


if __name__ == "__main__":
    unittest.main()
