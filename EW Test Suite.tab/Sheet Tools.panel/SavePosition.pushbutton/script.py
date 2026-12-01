# -*- coding: utf-8 -*-
# Save Position script - version v1
# v1 - new: save a viewport's place on its sheet as a named position (like Revit 2026's Saved Positions)
__title__ = "Save\nPosition v1"
__doc__ = ("Saves where a view sits on its sheet as a named position, so other views can be put in exactly the same "
           "place with Apply Position (like Revit 2026's Saved Positions, for Revit 2022-2025).\n\n"
           "Select one viewport (on a sheet, or the view in the Project Browser), or pick it when asked. Choose a new "
           "name and an anchor - Model Origin lines up plans of different levels even when their crops differ; "
           "Center or a corner uses the viewport box. Choose an existing name to update it: nudge one of its views "
           "into place, save it again, and the tool offers to move every other view that uses it.\n\n"
           "Positions are measured from the sheet's title block, and are kept in the project.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import Transaction, Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)

TITLE = "Save Position"
NEW = "+ New position"
MOVE_NOW = "Move them now"
LATER = "Not now (Sync Positions moves them later)"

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
    choice = forms.CommandSwitchWindow.show(labels, message="Save %s as:" % sp.label(doc, vp))
    if not choice:
        return

    if choice == NEW:
        name = forms.ask_for_string(default=doc.GetElement(vp.ViewId).Name, prompt="Name of the new position:",
                                    title=TITLE)
        name = (name or "").strip()
        if not name:
            return
        if name in data["positions"]:
            ec.alert("There is already a position named '%s'. Choose it from the list to update it." % name,
                     title=TITLE)
            return
        anchor = forms.CommandSwitchWindow.show(sp.ANCHORS, message="Line views up by their:")
        if not anchor:
            return
    else:
        name = names[labels.index(choice) - 1]
        anchor = data["positions"][name]["anchor"]

    try:
        x, y = sp.anchor_point(doc, vp, anchor)
    except Exception as ex:
        ec.alert("Could not find the %s of this view:\n%s" % (anchor, ex), title=TITLE)
        return
    data["positions"][name] = {"anchor": anchor, "x": x, "y": y}
    data["assigned"][vp.UniqueId] = name

    others = [(o, n) for o, n in sp.assigned_viewports(doc, data, [name]) if o.UniqueId != vp.UniqueId]
    move = False
    if others and choice != NEW:
        answer = forms.CommandSwitchWindow.show(
            [MOVE_NOW, LATER], message="%d other view(s) use '%s'. Move them to the new position?" % (len(others), name))
        move = answer == MOVE_NOW

    failed = []

    def work():
        sp.save(doc, data)
        if move:
            for o, _n in others:
                reason = sp.move_to(doc, o, data["positions"][name])
                if reason:
                    failed.append("%s: %s" % (sp.label(doc, o), reason))

    error = ec.commit(Transaction(doc, "%s - %s" % (TITLE, name)), work)
    if error:
        ec.alert("The position was not saved:\n%s" % error, title=TITLE)
        return

    sheet = doc.GetElement(vp.SheetId)
    how = sp.sheet_reference(doc, sheet)[2]
    msg = "Saved '%s' (%s, measured from the %s)." % (name, anchor, how)
    if move:
        msg += "\nMoved %d other view(s)." % (len(others) - len(failed))
    if failed:
        msg += "\n\nCould not move:\n" + "\n".join(failed)
    ec.alert(msg, title=TITLE)


main()
