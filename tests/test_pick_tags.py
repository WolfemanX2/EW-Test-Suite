# -*- coding: utf-8 -*-
"""lib/ew_common.py: a picked element and its tags are one pick, and are highlighted together."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins as rs  # noqa: E402  (fake Revit modules; puts lib\ on the path)
import ew_common as ec  # noqa: E402


class Element(object):
    def __init__(self, doc, n, parent=None):
        self.Id, self.Document, self.SuperComponent, self.subs = rs.Id(n), doc, parent, []
        doc.els[n] = self
        if parent is not None:
            parent.subs.append(self)

    def GetSubComponentIds(self):
        return [s.Id for s in self.subs]


class Tag(ec.IndependentTag):
    def __init__(self, doc, n, *hosts):
        self.Id, self.Document, self.hosts = rs.Id(n), doc, list(hosts)
        doc.els[n] = self
        doc.tags.append(self)

    def GetTaggedLocalElementIds(self):
        return [h.Id for h in self.hosts]


class Doc(object):
    def __init__(self):
        self.els, self.tags = {}, []

    def GetElement(self, i):
        return self.els.get(ec.eid_int(i))


class Collector(object):
    def __init__(self, doc, view_id=None):
        self.doc = doc

    def OfClass(self, cls):
        return list(self.doc.tags)


class PickKeyAndTags(unittest.TestCase):
    def setUp(self):
        self.old = ec.FilteredElementCollector
        ec.FilteredElementCollector = Collector
        self.doc = Doc()
        self.device = Element(self.doc, 10)
        self.nested = Element(self.doc, 11, parent=self.device)
        self.other = Element(self.doc, 20)
        self.tag_a = Tag(self.doc, 100, self.device)
        self.tag_b = Tag(self.doc, 101, self.device)
        self.tag_nested = Tag(self.doc, 102, self.nested)
        self.tag_other = Tag(self.doc, 200, self.other)

    def tearDown(self):
        ec.FilteredElementCollector = self.old

    def test_a_device_its_nested_family_and_its_tags_are_one_pick(self):
        keys = set(ec.pick_key(x) for x in (self.device, self.nested, self.tag_a, self.tag_b, self.tag_nested))
        self.assertEqual(keys, {10})
        self.assertEqual(ec.pick_key(self.tag_other), 20)

    def test_a_picked_device_is_marked_with_all_of_its_tags(self):
        ids = sorted(ec.eid_int(i) for i in ec.with_tags(self.doc, self.device))
        self.assertEqual(ids, [10, 11, 100, 101, 102])

    def test_a_picked_tag_marks_its_device_and_the_other_tags(self):
        host = ec.resolve_pick(self.tag_b, lambda e: isinstance(e, Element))
        ids = sorted(ec.eid_int(i) for i in ec.with_tags(self.doc, host))
        self.assertEqual(ids, [10, 11, 100, 101, 102])

    def test_several_elements_each_once(self):
        ids = [ec.eid_int(i) for i in ec.with_tags(self.doc, [self.device, self.other, self.device])]
        self.assertEqual(sorted(ids), [10, 11, 20, 100, 101, 102, 200])


if __name__ == "__main__":
    unittest.main()
