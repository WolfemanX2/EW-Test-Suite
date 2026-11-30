# -*- coding: utf-8 -*-
"""Close wall devices (Auto Circuit - Route Conduit): joined by the shortest route from any connector at any height;
the distance comes from Family Defaults Config (default 2'-0")."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import conduit_routing as cr  # noqa: E402
import auto_circuit  # noqa: E402
import circuit_config as cc  # noqa: E402


class P(object):
    def __init__(self, x, y, z):
        self.X, self.Y, self.Z = x, y, z


class Conn(object):
    def __init__(self, origin, direction, connected=False):
        self.Origin = P(*origin)
        self.CoordinateSystem = type("CS", (), {"BasisZ": P(*direction)})()
        self.IsConnected = connected


class Device(object):
    count = 0

    def __init__(self, at, connectors):
        Device.count += 1
        self.Id = type("Id", (), {"Value": Device.count})()
        self.Location = type("L", (), {"Point": P(*at)})()
        self.connectors = connectors


class Patched(unittest.TestCase):
    def setUp(self):
        self.saved = cr.conduit_connectors
        cr.conduit_connectors = lambda el: el.connectors

    def tearDown(self):
        cr.conduit_connectors = self.saved


class CloseLink(Patched):
    def test_connectors_facing_each_other_on_one_line_go_straight_across(self):
        a = Device((0, 0, 4), [Conn((0.25, 0, 4), (1, 0, 0)), Conn((0, 0, 4.25), (0, 0, 1))])
        b = Device((1.5, 0, 4), [Conn((1.25, 0, 4), (-1, 0, 0)), Conn((1.5, 0, 4.25), (0, 0, 1))])
        opts, why = cr.close_link_options(a, b, frozenset())
        self.assertIsNone(why)
        self.assertEqual(opts[0]["pts"], [(0.25, 0, 4), (1.25, 0, 4)])     # no bends, 1 ft
        self.assertEqual(opts[0]["cost"], 1.0)

    def test_top_connectors_side_by_side_go_up_across_and_down_at_their_own_height(self):
        a = Device((0, 0, 4), [Conn((0, 0, 4.25), (0, 0, 1))])
        b = Device((1.5, 0, 4), [Conn((1.5, 0, 4.25), (0, 0, 1))])
        opts, _ = cr.close_link_options(a, b, frozenset())
        best = opts[0]["pts"]
        self.assertEqual(len(best), 4)                         # two bends
        self.assertEqual(best[1][2], best[2][2])               # across at one height ...
        self.assertLess(best[1][2], 6.0)                       # ... just above the boxes, not at a conduit elevation

    def test_used_or_connected_connectors_are_not_used(self):
        a = Device((0, 0, 4), [Conn((0.25, 0, 4), (1, 0, 0), connected=True)])
        b = Device((1.5, 0, 4), [Conn((1.25, 0, 4), (-1, 0, 0))])
        opts, why = cr.close_link_options(a, b, frozenset())
        self.assertEqual(opts, [])
        self.assertIn("no free conduit connector", why)


class WhichLinks(Patched):
    def test_only_two_wall_devices_next_to_each_other_within_the_distance(self):
        a, b, c, d = (Device((0, 0, 4), []), Device((1.5, 0, 4), []), Device((5, 0, 4), []),
                      Device((6, 0, 4), []))
        walls = set(cr.eid(e) for e in (a, b, c))                # d is a ceiling device
        self.assertEqual(auto_circuit.close_wall_links([a, b, c, d], walls, 2.0), {0})
        self.assertEqual(auto_circuit.close_wall_links([a, b, c, d], walls, 0.0), set())
        self.assertEqual(auto_circuit.close_wall_links([a, b, c, d], walls, None), set())

    def test_a_close_link_needs_no_top_connector(self):
        up = (0, 0, 1)
        a = Device((0, 0, 4), [Conn((0, 0, 4.25), up)])
        b = Device((1.5, 0, 4), [Conn((1.5, 0, 4.25), up)])  # one top connector: enough for the link after it only
        c = Device((9, 0, 4), [Conn((9, 0, 4.25), up)])
        saved, cr.free_top_count = cr.free_top_count, lambda el: len(el.connectors)
        try:
            walls = set(cr.eid(e) for e in (a, b, c))
            seq, fallback = cr.wall_connectors([a, b, c], walls, "t", close={0})
        finally:
            cr.free_top_count = saved
        self.assertEqual((len(seq), fallback), (3, set()))   # no question asked


class Config(unittest.TestCase):
    def test_default_two_feet_and_kept_when_saved(self):
        self.assertEqual(cc.empty()["close_wall_distance"], u"2'-0\"")
        self.assertEqual(cc.normalize({})["close_wall_distance"], u"2'-0\"")
        cfg = cc.normalize({"close_wall_distance": "18\""})
        self.assertEqual(cc.normalize(cc.to_data(cfg))["close_wall_distance"], u"18\"")


if __name__ == "__main__":
    unittest.main()
