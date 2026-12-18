# -*- coding: utf-8 -*-
# Reset View Title script - version v4
# v4 - the title also moves vertically: its top just under the bottom of the view's extents, as Revit places it;
#      cancelling the pick or the Single / Multiple question asks "Cancel Reset View Title?"
# v3 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per sheet
# v2 - titles are reset 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v1 - new: put view titles back as Revit does when a view is first placed - at the view's left edge, the title line
#      as wide as the view on the sheet
__title__ = "Reset\nView Title v4"
__doc__ = ("Puts view titles back the way Revit places them when a view is first dropped on a sheet: the title starts "
           "at the left edge of the view, right under the bottom of the view's extents, and its line is stretched to "
           "the view's full width on the sheet.\n\n"
           "Select viewports (or views / sheets in the Project Browser) first, or choose Select Single Instance / "
           "Select Multiple Instances and pick them on the sheet. Needs Revit 2022 or later.")

from pyrevit import revit
from Autodesk.Revit.DB import Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # viewports and titles (lib/sheet_positions.py)

TITLE = "Reset View Title"

doc = revit.doc
uidoc = revit.uidoc


def pick_viewports():
    vps, _ = sp.viewports_from_selection(doc, uidoc)
    if vps:
        return vps
    if not isinstance(doc.ActiveView, ViewSheet):
        ec.alert("Open a sheet and pick viewports, or select views or sheets in the Project Browser.", title=TITLE)
        return []
    several = ec.ask_single_or_multiple("View titles to reset:", tool=TITLE)
    if several is None:
        return []
    only_viewports = ec.PickFilter(lambda e: isinstance(e, Viewport))
    if several:
        refs = ec.pick_or_cancel(lambda: uidoc.Selection.PickObjects(
            ObjectType.Element, only_viewports, "Pick the viewports whose titles to reset, then Finish"), TITLE)
        return [doc.GetElement(r) for r in refs] if refs else []
    ref = ec.pick_or_cancel(lambda: uidoc.Selection.PickObject(
        ObjectType.Element, only_viewports, "Pick the viewport whose title to reset"), TITLE)
    return [doc.GetElement(ref)] if ref else []


def main():
    vps = pick_viewports()
    if not vps:
        return
    failed = []

    def one(vp):
        reason = sp.reset_title(vp)
        if reason:
            failed.append("%s: %s" % (sp.label(doc, vp), reason))

    # one batch per sheet under a progress bar (over 300 views in parts, after a warning) - one Undo; cancelling
    # undoes it all
    done = ec.change_in_groups(doc, ec.group_by(vps, lambda vp: sp.sheet_of(doc, vp)), one, TITLE,
                               "resetting titles")
    if done.cancelled:
        return
    if not done.ok:
        ec.alert("Nothing was changed:\n%s" % done.error, title=TITLE)
        return
    if failed:
        ec.alert("Reset %d title(s).\n\nCould not reset:\n%s" % (len(vps) - len(failed), "\n".join(failed)),
                 title=TITLE)


main()
