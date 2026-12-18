# -*- coding: utf-8 -*-
"""lib/ew_common.py: the small shared helpers."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import revit_stand_ins  # noqa: F401,E402  (fake Revit modules; puts lib\ on the path)
import ew_common as ec  # noqa: E402


class NewId(object):            # Revit 2024+: .Value
    def __init__(self, n):
        self.Value = n


class OldId(object):            # before 2024: only .IntegerValue
    def __init__(self, n):
        self.IntegerValue = n


class Element(object):
    def __init__(self, i):
        self.Id = i


class ElementIdNumbers(unittest.TestCase):
    def test_any_revit_version(self):
        self.assertEqual(ec.eid_int(NewId(5)), 5)
        self.assertEqual(ec.eid_int(OldId(6)), 6)
        self.assertEqual(ec.eid(Element(NewId(7))), 7)
        self.assertEqual(ec.eid(OldId(8)), 8)


class NoUnits(object):
    def GetUnits(self):
        raise Exception("Revit's unit parser isn't available outside Revit")


class ParseLength(unittest.TestCase):
    def test_plain_numbers_are_feet(self):
        self.assertEqual(ec.parse_length(NoUnits(), " 12.5 "), 12.5)

    def test_blank_or_unreadable_is_none(self):
        for text in ("", None, "   ", "abc"):
            self.assertIsNone(ec.parse_length(NoUnits(), text))


class Symbol(object):
    pass


class ConduitType(object):
    def __init__(self, elbow=None, rules=0, elbow_fails=False):
        self._elbow, self._fails = elbow, elbow_fails
        self.RoutingPreferenceManager = Rules(rules) if rules is not None else None
        self.Document = self

    @property
    def Elbow(self):
        if self._fails:
            raise Exception("no default elbow on this type")
        return self._elbow

    def GetElement(self, part_id):
        return ("part", part_id)


class Rule(object):
    MEPPartId = 42


class Rules(object):
    def __init__(self, n):
        self.n = n

    def GetNumberOfRules(self, group):
        return self.n

    def GetRule(self, group, index):
        return Rule()


class BendFitting(unittest.TestCase):
    def test_the_types_bend(self):
        bend = Symbol()
        self.assertIs(ec.bend_fitting(ConduitType(elbow=bend)), bend)

    def test_an_elbow_rule_in_routing_preferences(self):
        self.assertEqual(ec.bend_fitting(ConduitType(elbow_fails=True, rules=1)), ("part", 42))

    def test_none_when_the_type_has_no_bend(self):
        self.assertIsNone(ec.bend_fitting(ConduitType()))
        self.assertIsNone(ec.bend_fitting(ConduitType(rules=None)))
        self.assertIsNone(ec.bend_fitting(None))



class CancelConfirm(unittest.TestCase):
    def setUp(self):
        self.saved = ec.alert
        self.asked = []

    def tearDown(self):
        ec.alert = self.saved

    def answers(self, *replies):
        replies = list(replies)
        ec.alert = lambda *a, **k: (self.asked.append(k.get("options")), replies.pop(0))[1]

    def test_an_answer_is_returned_without_asking(self):
        self.answers()
        self.assertEqual(ec.until_answered(lambda: "A", "Tool"), "A")
        self.assertEqual(self.asked, [])

    def test_go_back_shows_the_popup_again(self):
        self.answers(ec.GO_BACK)
        shown = [None, "B"]
        self.assertEqual(ec.until_answered(lambda: shown.pop(0), "Tool"), "B")
        self.assertEqual(self.asked, [[ec.CANCEL_TOOL, ec.GO_BACK]])

    def test_wording(self):
        said = []
        ec.alert = lambda msg, **k: (said.append((msg, k.get("options"))), ec.CANCEL_TOOL)[1]
        ec.until_answered(lambda: None, "Grid Bubbles")
        self.assertEqual(said, [("Cancel Grid Bubbles?", ["Yes, Cancel", "No, Continue"])])

    def test_cancel_the_tool_returns_none(self):
        self.answers(ec.CANCEL_TOOL)
        self.assertIsNone(ec.until_answered(lambda: None, "Tool"))

    def test_closing_the_question_also_cancels(self):
        self.answers(None)
        self.assertIsNone(ec.until_answered(lambda: None, "Tool"))

    def test_an_option_bar_with_switches_closed(self):
        self.answers(ec.CANCEL_TOOL)
        self.assertEqual(ec.until_answered(lambda: (None, {}), "Tool"), (None, {}))
        self.assertEqual(len(self.asked), 1)


class ConfigClosing(unittest.TestCase):
    """Config windows: Save / Save and Close / Close, and the unsaved-changes question on Close."""
    class Window(object):
        pass

    class Args(object):
        Cancel = False

    def setUp(self):
        self.saved_alert = ec.alert
        self.asked = []
        self.saves = []

    def tearDown(self):
        ec.alert = self.saved_alert

    def answer(self, reply):
        ec.alert = lambda *a, **k: (self.asked.append(k.get("options")), reply)[1]

    def close(self, changed=True, saves=True, window=None):
        args = self.Args()
        ec.closing_config(window or self.Window(), args, lambda: changed,
                          lambda: (self.saves.append(1), saves)[1], "Some - Config")
        return args.Cancel

    def test_nothing_changed_closes_without_asking(self):
        self.answer(None)
        self.assertFalse(self.close(changed=False))
        self.assertEqual(self.asked, [])

    def test_options_offered(self):
        self.answer(ec.SAVE_CANCEL)
        self.close()
        self.assertEqual(self.asked, [["Yes", "No", "Cancel"]])

    def test_wording(self):
        said = []
        ec.alert = lambda msg, **k: (said.append(msg), None)[1]
        self.close()
        self.assertEqual(said, ["Save Changes to Some - Config?"])

    def test_keep_editing_and_closing_the_question_stay_open(self):
        for reply in (ec.SAVE_CANCEL, None):
            self.answer(reply)
            self.assertTrue(self.close())
        self.assertEqual(self.saves, [])

    def test_close_without_saving(self):
        self.answer(ec.SAVE_NO)
        self.assertFalse(self.close())
        self.assertEqual(self.saves, [])

    def test_save_and_close_saves(self):
        self.answer(ec.SAVE_YES)
        self.assertFalse(self.close())
        self.assertEqual(self.saves, [1])

    def test_a_failed_save_stays_open(self):
        self.answer(ec.SAVE_YES)
        self.assertTrue(self.close(saves=False))

    def test_the_save_and_close_button_closes_without_asking(self):
        self.answer(None)
        window = self.Window()
        window.closing_ok = True
        self.assertFalse(self.close(window=window))
        self.assertEqual(self.asked, [])

class SortGrouped(unittest.TestCase):
    """Header sorting in the config tables: families by a column, each with its types under it."""
    def test_families_then_their_types(self):
        fam = {"B": {"Name": "B", "V": "Tee"}, "A": {"Name": "A", "V": ""}, "C": {"Name": "C", "V": "Elbow"}}
        types = {"B": [{"Name": "  t2", "V": "Tee"}, {"Name": "  t1", "V": "Barb"}], "A": [], "C": []}
        ec.sort_grouped(fam, types, lambda r: r["V"])
        rows = sorted(list(fam.values()) + types["B"], key=lambda r: r["SortKey"])
        self.assertEqual([r["Name"] for r in rows], ["C", "B", "  t1", "  t2", "A"])      # blank last
        ec.sort_grouped(fam, types, lambda r: r["V"], descending=True)
        rows = sorted(list(fam.values()) + types["B"], key=lambda r: r["SortKey"])
        self.assertEqual([r["Name"] for r in rows], ["B", "  t2", "  t1", "C", "A"])      # still blank last

    def test_numbers_sort_as_numbers(self):
        fam = {"x": {"Name": "x", "V": "10"}, "y": {"Name": "y", "V": "9"}}
        ec.sort_grouped(fam, {}, lambda r: r["V"])
        self.assertLess(fam["y"]["SortKey"], fam["x"]["SortKey"])


class RunInBatches(unittest.TestCase):
    """Many detectors: worked through 5 at a time under a progress bar, a fresh cache per batch."""
    def setUp(self):
        test = self

        class Bar(object):
            cancel_at = None

            def __init__(self, title=None, cancellable=False):
                self.title, self.cancelled, self.done = title, False, 0
                test.bars.append(self)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def update_progress(self, value, total):
                self.done = value
                if Bar.cancel_at == value:
                    self.cancelled = True
        self.bars, self.Bar = [], Bar
        self.real = getattr(revit_stand_ins.forms, "ProgressBar", None)
        revit_stand_ins.forms.ProgressBar = Bar

    def tearDown(self):
        revit_stand_ins.forms.ProgressBar = self.real

    def test_batches_of_five_with_a_cache_each(self):
        opened = []

        class Cache(object):
            def __enter__(self):
                opened.append(1)
                return self

            def __exit__(self, *args):
                return False
        out = ec.run_in_batches(range(12), lambda n: n * 2, "Tool", "reading", cache=Cache)
        self.assertEqual(out, [n * 2 for n in range(12)])
        self.assertEqual(len(opened), 3)                       # 5 + 5 + 2
        self.assertEqual(self.bars[-1].title, "Tool: reading 12 of 12")

    def test_cancel_asks_and_stops(self):
        self.Bar.cancel_at = 3
        real = ec.confirm_cancel
        try:
            ec.confirm_cancel = lambda tool=None: True
            self.assertIsNone(ec.run_in_batches(range(8), lambda n: n, "Tool", "reading"))
            ec.confirm_cancel = lambda tool=None: False             # No, Continue: carries on where it was
            self.Bar.cancel_at = 3
            out = ec.run_in_batches(range(8), lambda n: n, "Tool", "reading")
            self.assertEqual(out, list(range(8)))
        finally:
            ec.confirm_cancel = real
            self.Bar.cancel_at = None


    def test_size_as_given(self):
        seen = []

        class Cache(object):
            def __enter__(self):
                seen.append(0)
                return self

            def __exit__(self, *args):
                return False
        ec.run_in_batches(range(120), lambda n: n, "Tool", "reading", size=50, cache=Cache)
        self.assertEqual(len(seen), 3)                         # 50 + 50 + 20 (no cap)


class ChangeInBatches(RunInBatches):
    """Changes: a transaction per batch (at most 10), all in one group (one Undo); cancel / error undo it all."""
    def setUp(self):
        RunInBatches.setUp(self)
        revit_stand_ins.Scenario.mode = "ok"
        revit_stand_ins.Scenario.names = []

    def tearDown(self):
        RunInBatches.tearDown(self)
        revit_stand_ins.Scenario.mode = "ok"

    def test_batches_in_one_group(self):
        made = []
        res = ec.change_in_batches(None, range(23), lambda n: made.append(n) or n * 2, "Tool", "moving")
        self.assertTrue(res.ok)
        self.assertEqual(res.results, [n * 2 for n in range(23)])
        names = revit_stand_ins.Scenario.names
        self.assertEqual(names, ["Tool", "Tool 1-10", "Tool 11-20", "Tool 21-23"])   # group, then 3 batches
        self.assertEqual(self.bars[-1].title, "Tool: moving 21-23 of 23")

    def test_size_can_be_smaller(self):
        ec.change_in_batches(None, range(5), lambda n: n, "Tool", "x", size=2)
        self.assertEqual(revit_stand_ins.Scenario.names[1:], ["Tool 1-2", "Tool 3-4", "Tool 5-5"])

    def test_cancel_undoes_everything(self):
        self.Bar.cancel_at = 10
        real = ec.confirm_cancel
        try:
            ec.confirm_cancel = lambda tool=None: True
            res = ec.change_in_batches(None, range(30), lambda n: n, "Tool", "x")
            self.assertFalse(res.ok)
            self.assertTrue(res.cancelled)
        finally:
            ec.confirm_cancel = real
            self.Bar.cancel_at = None

    def test_error_undoes_everything(self):
        def work(n):
            if n == 14:
                raise Exception("boom")
            return n
        res = ec.change_in_batches(None, range(30), work, "Tool", "x")
        self.assertFalse(res.ok)
        self.assertIn("boom", res.error)


class CancelInsideLongWork(ChangeInBatches):
    """A Cancel click during one long element is handled by check_cancel inside it, not only after it."""
    def _long_work(self, clicked_at):
        seen = []

        def work(n):
            for step in range(100):                 # a long element: check_cancel inside its loop
                if n == clicked_at and step == 50:
                    self.bars[-1].cancelled = True  # the user clicks Cancel halfway through this element
                ec.check_cancel(force=True)
                seen.append((n, step))
            return n
        return work, seen

    def test_yes_stops_inside_the_element(self):
        real = ec.confirm_cancel
        try:
            ec.confirm_cancel = lambda tool=None: True
            work, seen = self._long_work(2)
            self.assertIsNone(ec.run_in_batches(range(5), work, "Tool", "reading"))
            self.assertEqual(seen[-1], (2, 49))     # stopped at the click, not at the end of element 2
            work, seen = self._long_work(1)
            res = ec.change_in_batches(None, range(5), work, "Tool", "moving")
            self.assertTrue(res.cancelled)
            self.assertEqual(seen[-1], (1, 49))
            work, seen = self._long_work(0)
            self.assertEqual(ec.with_progress(range(3), work, "Tool", "x"), "cancelled")
        finally:
            ec.confirm_cancel = real

    def test_no_continue_carries_on(self):
        real = ec.confirm_cancel
        try:
            ec.confirm_cancel = lambda tool=None: False
            work, seen = self._long_work(1)
            self.assertEqual(ec.run_in_batches(range(3), work, "Tool", "reading"), [0, 1, 2])
            self.assertEqual(len(seen), 300)
        finally:
            ec.confirm_cancel = real

    def test_no_bar_open_is_a_no_op(self):
        ec.check_cancel(force=True)


class Groups(ChangeInBatches):
    """One batch per group; a group over 300 in parts of 300 after a 'may take longer' warning."""
    def test_group_by_keeps_first_seen_order(self):
        out = ec.group_by(["b1", "a1", "b2", "c1", "a2"], lambda t: t[0], label=lambda k: "Group " + k.upper())
        self.assertEqual(out, [("Group B", ["b1", "b2"]), ("Group A", ["a1", "a2"]), ("Group C", ["c1"])])

    def test_one_transaction_per_group(self):
        res = ec.change_in_groups(None, [("Ceiling A", range(150)), ("Ceiling B", range(50))], lambda n: n,
                                  "Tool", "moving")
        self.assertTrue(res.ok)
        self.assertEqual(len(res.results), 200)
        self.assertEqual(revit_stand_ins.Scenario.names, ["Tool", "Tool - Ceiling A", "Tool - Ceiling B"])

    def test_big_group_warns_and_splits(self):
        asked = []
        real = ec.alert
        try:
            ec.alert = lambda msg, **k: asked.append(msg) or ec.CONTINUE
            res = ec.change_in_groups(None, [("Style X", range(700))], lambda n: n, "Tool", "moving")
        finally:
            ec.alert = real
        self.assertTrue(res.ok)
        self.assertEqual(len(asked), 1)
        self.assertIn("may take longer than usual", asked[0])
        self.assertEqual(revit_stand_ins.Scenario.names[1:], ["Tool - Style X (part 1 of 3)",
                                                               "Tool - Style X (part 2 of 3)",
                                                               "Tool - Style X (part 3 of 3)"])

    def test_cancel_at_the_warning(self):
        real_alert, real_confirm = ec.alert, ec.confirm_cancel
        try:
            ec.alert = lambda msg, **k: ec.CANCEL_TOOL
            ec.confirm_cancel = lambda tool=None: True
            res = ec.change_in_groups(None, [("X", range(301))], lambda n: n, "Tool", "x")
            self.assertTrue(res.cancelled)
            self.assertIsNone(ec.run_in_groups([("X", range(301))], lambda n: n, "Tool", "x"))
        finally:
            ec.alert, ec.confirm_cancel = real_alert, real_confirm

    def test_read_groups(self):
        self.assertEqual(ec.run_in_groups([("A", [1, 2]), ("B", [3])], lambda n: n * 10, "Tool", "x"), [10, 20, 30])


class InOneChange(ChangeInBatches):
    """Several lists batched through run(), all in one group: done / cancelled / error, everything undone if not done."""
    def test_steps_run_several_lists(self):
        out = []

        def steps(run):
            out.extend(run(range(12), lambda n: n + 1, "first"))
            out.extend(run(range(3), lambda n: -n, "second"))
        self.assertIsNone(ec.in_one_change(None, "Tool - Thing", steps, "Tool"))
        self.assertEqual(out, list(range(1, 13)) + [0, -1, -2])
        names = revit_stand_ins.Scenario.names
        self.assertEqual(names[0], "Tool - Thing")                  # the outer group names the Undo

    def test_error_and_cancel(self):
        def boom(run):
            run(range(5), lambda n: 1 / 0 if n == 3 else n, "x")
        self.assertIn("division", ec.in_one_change(None, "T", boom, "Tool"))
        self.Bar.cancel_at = 10
        real = ec.confirm_cancel
        try:
            ec.confirm_cancel = lambda tool=None: True
            self.assertEqual(ec.in_one_change(None, "T", lambda run: run(range(30), lambda n: n, "x"), "Tool"),
                             "cancelled")
        finally:
            ec.confirm_cancel = real
            self.Bar.cancel_at = None

    def test_roll_back_is_safe(self):
        ec.roll_back(None)
        t = revit_stand_ins.FakeTransaction(None, "t")
        ec.roll_back(t)                                             # never started: left alone
        self.assertEqual(t.status, revit_stand_ins.TransactionStatus.Uninitialized)
        t.Start()
        ec.roll_back(t)
        self.assertEqual(t.status, revit_stand_ins.TransactionStatus.RolledBack)


if __name__ == "__main__":
    unittest.main()
