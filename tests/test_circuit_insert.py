# -*- coding: utf-8 -*-
"""lib/circuit_insert.py and conduit_trace's run helpers: Add to Existing Circuit (Auto Circuit - SLC / NAC / Voice).

Networks are built from labels as in test_conduit_trace: every link is its own connector on each element. Devices
start with D, conduit with c, fittings with f; anything else (a box) is not passable."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import conduit_trace as ct  # noqa: E402
import circuit_insert as ci  # noqa: E402
import auto_circuit  # noqa: E402,F401  (imports cleanly with the new flows)


class Net(object):
    def __init__(self, *chains):
        self.links = {}
        for chain in chains:
            for a, b in zip(chain, chain[1:]):
                self.links.setdefault(a, []).append([b])
                self.links.setdefault(b, []).append([a])

    def ports(self, i):
        return self.links.get(i, [])

    @staticmethod
    def passable(i):
        return str(i)[:1] in ("c", "f")


class SegmentBetween(unittest.TestCase):
    def test_the_conduit_and_fittings_between_two_devices_in_order(self):
        net = Net(["Dup", "c0", "D1", "c1", "f1", "c2", "D2", "c3", "D3"])
        self.assertEqual(ct.segment_between("D1", "D2", net.ports, net.passable), (["c1", "f1", "c2"], None))

    def test_never_passes_through_another_device_or_a_box(self):
        net = Net(["D1", "c1", "D2", "c2", "D3"])
        path, why = ct.segment_between("D1", "D3", net.ports, net.passable)
        self.assertIsNone(path)
        self.assertIn("not joined by conduit and fittings only", why)
        net = Net(["D1", "c1", "box", "c2", "D2"])
        self.assertIsNone(ct.segment_between("D1", "D2", net.ports, net.passable)[0])

    def test_a_split_between_them_is_refused(self):
        # D1 - c1 - f (tee) - c2 - D2, and the tee's third side goes on to D9
        net = Net(["D1", "c1", "f", "c2", "D2"], ["f", "c9", "D9"])
        path, why = ct.segment_between("D1", "D2", net.ports, net.passable)
        self.assertIsNone(path)
        self.assertIn("splits", why)

    def test_devices_joined_directly_have_nothing_to_remove(self):
        net = Net(["D1", "D2"])
        path, why = ct.segment_between("D1", "D2", net.ports, net.passable)
        self.assertIsNone(path)
        self.assertIn("directly", why)


class SegmentEnds(unittest.TestCase):
    def test_a_run_and_the_two_devices_it_joins(self):
        net = Net(["Dup", "c0", "D1", "c1", "f1", "c2", "D2"])
        run, ends, why = ct.segment_ends("c2", net.ports, net.passable)
        self.assertIsNone(why)
        self.assertEqual(sorted(run), ["c1", "c2", "f1"])
        self.assertEqual(sorted(ends), ["D1", "D2"])

    def test_a_run_that_splits_is_refused(self):
        net = Net(["D1", "c1", "f", "c2", "D2"], ["f", "c9", "D9"])
        self.assertIn("splits", ct.segment_ends("c1", net.ports, net.passable)[2])

    def test_an_open_end_is_refused(self):
        net = Net(["D1", "c1", "f1", "c2"])
        self.assertIn("doesn't join two", ct.segment_ends("c1", net.ports, net.passable)[2])


class WhichWay(unittest.TestCase):
    def test_compare_by_a_kind_both_devices_have(self):
        self.assertEqual(ci.compare({"N": (3, 3)}, {"N": (4, 4)}), 1)
        self.assertEqual(ci.compare({"N": (3, 3)}, {"N": (1, 1)}), -1)
        self.assertEqual(ci.compare({"M": (5, 6)}, {"D": (9, 9)}), 0)      # no kind in common
        self.assertEqual(ci.compare({"M": (5, 6), "D": (2, 2)}, {"D": (1, 1)}), -1)

    def test_the_side_with_a_lower_number_is_upstream(self):
        # side 0 holds N1-2.2 (before the anchor N1-2.3), side 1 holds .4 and .5
        self.assertEqual(ci.downstream_sides([[-1], [1, 1]]), [1])

    def test_end_of_the_run_has_no_downstream_side(self):
        self.assertEqual(ci.downstream_sides([[-1, -1]]), [])
        self.assertEqual(ci.downstream_sides([]), [])

    def test_a_side_with_no_circuit_devices_is_not_downstream_unless_nothing_tells(self):
        self.assertEqual(ci.downstream_sides([[-1], [], [1]]), [2])
        self.assertEqual(ci.downstream_sides([[0], [0]]), [0, 1])          # can't tell: both offered

    def test_one_side_after_the_anchor_wins_over_sides_that_cant_be_told(self):
        self.assertEqual(ci.downstream_sides([[0], [1]]), [1])


class Numbers(unittest.TestCase):
    def test_readdress_full_carries_on_right_after_the_anchor(self):
        # NAC: anchor .3, devices after it .4 .5 .6 (renumbered), highest .10 elsewhere
        self.assertEqual(ci.start_after({"N": (3, 3)}, [{"N": (4, 4)}, {"N": (5, 5)}], {"N": 10}, ["N"]),
                         {"N": 4})

    def test_slc_a_kind_the_anchor_hasnt_carries_on_from_the_first_device_after_it(self):
        first = ci.start_after({"M": (5, 6)}, [{"D": (12, 12)}, {"M": (7, 7)}, {"D": (13, 13)}],
                               {"M": 20, "D": 30}, ["M", "D"])
        self.assertEqual(first, {"M": 7, "D": 12})

    def test_slc_a_kind_nobody_after_has_carries_on_after_the_loops_highest(self):
        self.assertEqual(ci.start_after({"M": (5, 5)}, [{"M": (6, 6)}], {"M": 6, "D": 30}, ["M", "D"]),
                         {"M": 6, "D": 31})

    def test_an_anchor_off_the_circuit_starts_at_the_first_device_after_it(self):
        self.assertEqual(ci.start_after({}, [{"N": (1, 1)}, {"N": (2, 2)}], {"N": 2}, ["N"]), {"N": 1})
        self.assertEqual(ci.start_after({}, [], {"N": None}, ["N"]), {"N": 1})

    def test_after_the_highest(self):
        self.assertEqual(ci.after_highest({"M": 12, "D": None}, ["M", "D"]), {"M": 13, "D": 1})
        self.assertEqual(ci.after_highest({"N": 9}, ["N"]), {"N": 10})


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------- build_insert / add_to_circuit (Revit faked)
class Dev(object):
    def __init__(self, n):
        self.n = n

    def __repr__(self):
        return "Dev%d" % self.n


class Flow(unittest.TestCase):
    """add_to_circuit's steps with the routing, Revit saves and messages replaced."""
    def setUp(self):
        self.saved = {}
        self.addressed, self.alerts, self.routes = [], [], []
        for name, value in (
                ("route_devices", self.fake_route), ("address_in_order", self.fake_address),
                ("finish_session", lambda kind, s: None)):
            self.saved[name] = getattr(auto_circuit, name)
            setattr(auto_circuit, name, value)
        self.saved_pick_key, self.saved_alert = auto_circuit.ec.pick_key, auto_circuit.ec.alert
        self.saved_commit = auto_circuit.ec.commit
        auto_circuit.ec.pick_key = lambda e: e.n
        auto_circuit.ec.alert = lambda msg, **k: self.alerts.append(msg)
        auto_circuit.ec.commit = lambda t, work: None
        self.saved_label = ci.label
        ci.label = lambda el: repr(el)
        self.route_result = None

    def tearDown(self):
        for name, value in self.saved.items():
            setattr(auto_circuit, name, value)
        auto_circuit.ec.pick_key, auto_circuit.ec.alert = self.saved_pick_key, self.saved_alert
        auto_circuit.ec.commit = self.saved_commit
        ci.label = self.saved_label

    def fake_route(self, doc, cfg, chain, title, fixed=(), default_type=None, allow_partial=True, created=None):
        self.routes.append({"chain": chain, "fixed": fixed, "allow_partial": allow_partial})
        created.extend(["conduit-a", "conduit-b"])
        return self.route_result(chain)

    def fake_address(self, kind, session, devices, conduits=()):
        self.addressed.append((list(devices), list(conduits)))

    def build(self, insert, new, session=None, members=()):
        class Doc(object):
            def GetElement(self, i):
                return None

            def Delete(self, ids):
                pass
        return auto_circuit.build_insert(Doc(), {}, "T", "N", insert, new, session, list(members))

    def test_an_insert_that_cant_reach_the_next_device_changes_nothing(self):
        anchor, nxt, a, b = Dev(1), Dev(2), Dev(10), Dev(11)
        insert = ci.Insert(anchor, nxt, path=[], after=[nxt])
        self.route_result = lambda chain: {"seq": chain, "made": 2, "total": 3, "problem": "blocked"}
        self.assertIsNone(self.build(insert, [a, b]))
        self.assertEqual(self.routes[0]["chain"], [anchor, a, b, nxt])
        self.assertFalse(self.routes[0]["allow_partial"])
        self.assertIn("nothing was changed", self.alerts[-1])

    def test_at_the_end_of_a_run_a_partial_route_keeps_the_devices_it_reached(self):
        anchor, a, b = Dev(1), Dev(10), Dev(11)
        insert = ci.Insert(anchor)
        self.route_result = lambda chain: {"seq": chain, "made": 1, "total": 2, "problem": "b blocked"}
        class Session(object):
            runs = []
        done = self.build(insert, [a, b], session=Session())
        self.assertTrue(self.routes[0]["allow_partial"])
        self.assertEqual(done["connected"], [a])
        self.assertEqual(done["skipped"], [b])

    def test_readdress_full_numbers_the_new_devices_then_the_ones_after_them(self):
        anchor, nxt, after2, a, b = Dev(1), Dev(2), Dev(3), Dev(10), Dev(11)
        insert = ci.Insert(anchor, nxt, path=[], after=[nxt, after2])

        class Session(object):
            runs = []
        self.route_result = lambda chain: {"seq": chain, "made": 3, "total": 3, "problem": None}
        self.build(insert, [a, b], Session(), members=[nxt, after2])
        devices, conduits = self.addressed[0]
        self.assertEqual(devices, [a, b, nxt, after2])
        self.assertEqual(conduits, ["conduit-a", "conduit-b"])

    def test_route_conduit_only_addresses_nothing(self):
        anchor, nxt, a = Dev(1), Dev(2), Dev(10)
        insert = ci.Insert(anchor, nxt, path=[], after=[nxt])
        self.route_result = lambda chain: {"seq": chain, "made": 2, "total": 2, "problem": None}
        done = self.build(insert, [a])
        self.assertEqual(self.addressed, [])
        self.assertEqual(done["connected"], [a])
