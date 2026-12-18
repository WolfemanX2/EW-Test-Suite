# -*- coding: utf-8 -*-
# Save Position script - version v6
# v6 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per sheet
# v5 - the other views are moved 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v3 - the Center / Bottom Center / corner anchors use the view's model crop region, ignoring the annotation crop (lib/sheet_positions v6)
# v2 - Bottom Center anchor; asks whether to save the view title's spot on the sheet with the position
# v1 - new: save a viewport's place on its sheet as a named position (like Revit 2026's Saved Positions)
__title__ = "Save\nPosition v6"
__doc__ = ("Saves where a view sits on its sheet as a named position, so other views can be put in exactly the same "
           "place with Apply Position (like Revit 2026's Saved Positions, for Revit 2022-2025).\n\n"
           "Select one viewport (on a sheet, or the view in the Project Browser), or pick it when asked. Choose a new "
           "name and an anchor - Model Origin lines up plans of different levels even when their crops differ; "
           "Center, Bottom Center or a corner uses the view's crop region (the annotation crop is ignored). You can also save where the view's title sits on "
           "the sheet: views moved onto the position then get their title in the same spot. Choose an existing name to update it: nudge one of its views "
           "into place, save it again, and the tool offers to move every other view that uses it.\n\n"
           "Positions are measured from the sheet's title block, and are kept in the project.")

from pyrevit import revit
from Autodesk.Revit.DB import Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)

TITLE = "Save Position"
NEW = "+ New position"
MOVE_NOW = "Move them now"
LATER = "Not now (Sync Positions moves them later)"
WITH_TITLE = "The view and its title"
VIEW_ONLY = "The view only"

doc = revit.doc
uidoc = revit.uidoc


def pick_viewport():
    vps, _ = sp.viewports_from_selection(doc, uidoc)
    if len(vps) == 1:
        return vps[0]
    if len(vps) > 1:
        ec.alert("Select just one viewport: the one whose position should be saved.", title=TITLE)
        return None
    if not isinstance(doc.ActiveView, ViewSheet):
        ec.alert("Open a sheet and select a viewport, or select the view in the Project Browser.", title=TITLE)
        return None
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, ec.PickFilter(lambda e: isinstance(e, Viewport)),
                                         "Pick the viewport whose position should be saved")
        return doc.GetElement(ref)
    except OperationCanceledException:
        return None


def main():
    vp = pick_viewport()
    if vp is None:
        return
    data = sp.load(doc)
    counts = sp.assigned_count(doc, data)
    current = data["assigned"].get(vp.UniqueId)

    names = sorted(data["positions"], key=lambda n: (n != current, n.lower()))
    labels = [NEW] + [sp.describe(n, data["positions"][n], counts.get(n, 0)) for n in names]
    choice = ec.choose(labels, message="Save %s as:" % sp.label(doc, vp), tool=TITLE)
    if not choice:
        return

    if choice == NEW:
        name = ec.ask_string(default=doc.GetElement(vp.ViewId).Name, prompt="Name of the new position:",
                                    title=TITLE, tool=TITLE)
        name = (name or "").strip()
        if not name:
            return
        if name in data["positions"]:
            ec.alert("There is already a position named '%s'. Choose it from the list to update it." % name,
                     title=TITLE)
            return
        anchor = ec.choose(sp.ANCHORS, message="Line views up by their:", tool=TITLE)
        if not anchor:
            return
    else:
        name = names[labels.index(choice) - 1]
        anchor = data["positions"][name]["anchor"]

    had_title = choice != NEW and bool(data["positions"][name].get("title"))
    options = [WITH_TITLE, VIEW_ONLY] if had_title or choice == NEW else [VIEW_ONLY, WITH_TITLE]
    what = ec.choose(options, message="Save the position of:", tool=TITLE)
    if not what:
        return

    try:
        x, y = sp.anchor_point(doc, vp, anchor)
        position = {"anchor": anchor, "x": x, "y": y}
        if what == WITH_TITLE:
            tx, ty = sp.title_point(doc, vp)
            position["title"] = {"x": tx, "y": ty}
    except Exception as ex:
        ec.alert("Could not read where this view sits:\n%s" % ex, title=TITLE)
        return
    data["positions"][name] = position
    data["assigned"][vp.UniqueId] = name

    others = [(o, n) for o, n in sp.assigned_viewports(doc, data, [name]) if o.UniqueId != vp.UniqueId]
    move = False
    if others and choice != NEW:
        answer = ec.choose(
            [MOVE_NOW, LATER], message="%d other view(s) use '%s'. Move them to the new position?" % (len(others), name),
            tool=TITLE)
        if answer is None:
            return      # cancelled: nothing saved
        move = answer == MOVE_NOW

    failed = []

    def one(job):
        if job is None:                     # first: the position saved with the model
            sp.save(doc, data)
            return
        o = job[0]
        reason = sp.move_to(doc, o, data["positions"][name])
        if reason:
            failed.append("%s: %s" % (sp.label(doc, o), reason))

    # the position saved, then one batch per sheet under a progress bar (a sheet with over 300 views in parts,
    # after a warning) - one Undo; cancelling undoes it all
    groups = [("saving position", [None])] + ec.group_by(list(others) if move else [],
                                                         lambda job: sp.sheet_of(doc, job[0]))
    done = ec.change_in_groups(doc, groups, one, TITLE, "moving views", name="%s - %s" % (TITLE, name))
    if done.cancelled:
        return
    if not done.ok:
        ec.alert("The position was not saved:\n%s" % done.error, title=TITLE)
        return

    sheet = doc.GetElement(vp.SheetId)
    how = sp.sheet_reference(doc, sheet)[2]
    msg = "Saved '%s' (%s%s, measured from the %s)." % (name, anchor, " and the view title" if
                                                         what == WITH_TITLE else "", how)
    if move:
        msg += "\nMoved %d other view(s)." % (len(others) - len(failed))
    if failed:
        msg += "\n\nCould not move:\n" + "\n".join(failed)
    ec.alert(msg, title=TITLE)


main()
