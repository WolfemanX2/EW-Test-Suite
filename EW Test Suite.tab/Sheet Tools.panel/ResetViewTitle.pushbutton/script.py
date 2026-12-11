# -*- coding: utf-8 -*-
# Reset View Title script - version v1
# v1 - new: put view titles back as Revit does when a view is first placed - at the view's left edge, the title line
#      as wide as the view on the sheet
__title__ = "Reset\nView Title v1"
__doc__ = ("Puts view titles back the way Revit places them when a view is first dropped on a sheet: the title starts "
           "at the left edge of the view and its line is stretched to the view's full width on the sheet. The "
           "title's height below the view is kept.\n\n"
           "Select viewports (or views / sheets in the Project Browser) first, or choose Select Single Instance / "
           "Select Multiple Instances and pick them on the sheet. Needs Revit 2022 or later.")

from pyrevit import revit
from Autodesk.Revit.DB import Transaction, Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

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
    several = ec.ask_single_or_multiple("View titles to reset:")
    if several is None:
        return []
    only_viewports = ec.PickFilter(lambda e: isinstance(e, Viewport))
    try:
        if several:
            refs = uidoc.Selection.PickObjects(ObjectType.Element, only_viewports,
                                               "Pick the viewports whose titles to reset, then Finish")
            return [doc.GetElement(r) for r in refs]
        return [doc.GetElement(uidoc.Selection.PickObject(ObjectType.Element, only_viewports,
                                                          "Pick the viewport whose title to reset"))]
    except OperationCanceledException:
        return []


def main():
    vps = pick_viewports()
    if not vps:
        return
    failed = []

    def work():
        for vp in vps:
            reason = sp.reset_title(vp)
            if reason:
                failed.append("%s: %s" % (sp.label(doc, vp), reason))

    error = ec.commit(Transaction(doc, TITLE), work)
    if error:
        ec.alert("Nothing was changed:\n%s" % error, title=TITLE)
        return
    if failed:
        ec.alert("Reset %d title(s).\n\nCould not reset:\n%s" % (len(vps) - len(failed), "\n".join(failed)),
                 title=TITLE)


main()
