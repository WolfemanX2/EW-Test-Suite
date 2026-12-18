# -*- coding: utf-8 -*-
# Apply Position script - version v7
# v7 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per sheet
# v6 - views are moved 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v4 - the Center / Bottom Center / corner anchors use the view's model crop region, ignoring the annotation crop (lib/sheet_positions v6)
# v3 - a position that holds a view title spot also moves the title there (lib/sheet_positions v4)
# v2 - one click picks a viewport and moves on (no Finish); asks whether to apply the position Once or Remember it
# v1 - new: move viewports onto a saved position and keep them assigned to it
__title__ = "Apply\nPosition v7"
__doc__ = ("Moves views on sheets onto a position saved with Save Position.\n\n"
           "Pick a viewport (one click), or select viewports, views or sheets in the Project Browser first to do "
           "several (a sheet stands for the views on it; with more than one view per sheet you tick which, the "
           "largest ticked to start with). Then choose:\n"
           "- Remember: the view is assigned to the position, so Sync Positions keeps it there\n"
           "- Once: the view is just moved; if it was assigned to a position it no longer is, so Sync Positions "
           "won't move it back\n\n"
           "If the position also holds a view title spot, the title moves there too.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)

TITLE = "Apply Position"
REMEMBER = "Remember (assign it, so Sync Positions keeps it there)"
ONCE = "Once (just move it now)"

doc = revit.doc
uidoc = revit.uidoc


class Row(object):
    def __init__(self, vp, name):
        self.vp = vp
        self.name = name


def pick_viewports():
    vps, from_sheets = sp.viewports_from_selection(doc, uidoc)
    if vps:
        return vps, from_sheets
    if not isinstance(doc.ActiveView, ViewSheet):
        ec.alert("Open a sheet and pick a viewport, or select sheets or views in the Project Browser.", title=TITLE)
        return [], False
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, ec.PickFilter(lambda e: isinstance(e, Viewport)),
                                         "Pick the viewport to move")
        return [doc.GetElement(ref)], False
    except OperationCanceledException:
        return [], False


def choose_viewports(vps):
    """Tick which viewports to move; the largest on each sheet starts ticked."""
    largest = {}
    for vp in vps:
        key = ec.eid_int(vp.SheetId)
        if key not in largest or sp.box_area(vp) > sp.box_area(largest[key]):
            largest[key] = vp
    keep = set(ec.eid_int(v.Id) for v in largest.values())
    rows = sorted([Row(vp, sp.label(doc, vp)) for vp in vps], key=lambda r: r.name.lower())
    items = [forms.TemplateListItem(r, checked=ec.eid_int(r.vp.Id) in keep, name_attr="name") for r in rows]
    picked = ec.select_from_list(items, title="%s: views to move" % TITLE, multiselect=True, button_name="Next",
                                 tool=TITLE)
    return [r.vp for r in picked] if picked else []


def main():
    data = sp.load(doc)
    if not data["positions"]:
        ec.alert("No positions are saved in this project yet. Use Save Position on a view first.", title=TITLE)
        return

    vps, from_sheets = pick_viewports()
    if from_sheets and len(vps) > len(set(ec.eid_int(v.SheetId) for v in vps)):
        vps = choose_viewports(vps)
    if not vps:
        return

    what = "this view" if len(vps) == 1 else "these %d views" % len(vps)
    how = ec.choose([REMEMBER, ONCE], message="Apply the position to %s:" % what, tool=TITLE)
    if not how:
        return
    remember = how == REMEMBER

    counts = sp.assigned_count(doc, data)
    names = sorted(data["positions"], key=lambda n: n.lower())
    labels = [sp.describe(n, data["positions"][n], counts.get(n, 0)) for n in names]
    choice = ec.choose(labels, message="Move %s to:" % what, tool=TITLE)
    if not choice:
        return
    name = names[labels.index(choice)]
    position = data["positions"][name]

    failed, unassigned = [], []

    def one(vp):
        if vp is None:                      # last: the positions and assignments saved with the model
            sp.save(doc, data)
            return
        reason = sp.move_to(doc, vp, position)
        if reason:
            failed.append("%s: %s" % (sp.label(doc, vp), reason))
        elif remember:
            data["assigned"][vp.UniqueId] = name
        elif data["assigned"].pop(vp.UniqueId, None) is not None:
            unassigned.append(sp.label(doc, vp))

    # one batch per sheet under a progress bar (a sheet with over 300 views in parts, after a warning), then the
    # positions saved - one Undo; cancelling undoes it all
    groups = ec.group_by(vps, lambda vp: sp.sheet_of(doc, vp)) + [("saving positions", [None])]
    done = ec.change_in_groups(doc, groups, one, TITLE, "moving views", name="%s - %s" % (TITLE, name))
    if done.cancelled:
        return
    if not done.ok:
        ec.alert("Nothing was moved:\n%s" % done.error, title=TITLE)
        return

    msg = "Moved %d view(s) to '%s'%s." % (len(vps) - len(failed), name, "" if remember else " (once)")
    if unassigned:
        msg += "\n\nNo longer assigned to a position (Sync Positions won't move them):\n" + "\n".join(unassigned)
    if failed:
        msg += "\n\nCould not move:\n" + "\n".join(failed)
    ec.alert(msg, title=TITLE)


main()
