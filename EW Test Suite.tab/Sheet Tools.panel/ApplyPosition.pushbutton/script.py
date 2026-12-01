# -*- coding: utf-8 -*-
# Apply Position script - version v1
# v1 - new: move viewports onto a saved position and keep them assigned to it
__title__ = "Apply\nPosition v1"
__doc__ = ("Moves views on sheets onto a position saved with Save Position, and assigns them to it so Sync Positions "
           "keeps them there.\n\n"
           "Select viewports on a sheet, views or sheets in the Project Browser (a sheet stands for the views on it), "
           "or pick viewports when asked. When sheets hold more than one view you tick which to move; the largest "
           "view on each sheet is ticked to start with.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import Transaction, Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)

TITLE = "Apply Position"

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
        ec.alert("Open a sheet and select viewports, or select sheets or views in the Project Browser.", title=TITLE)
        return [], False
    try:
        refs = uidoc.Selection.PickObjects(ObjectType.Element, ec.PickFilter(lambda e: isinstance(e, Viewport)),
                                           "Pick the viewports to move, then Finish")
        return [doc.GetElement(r) for r in refs], False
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
    picked = forms.SelectFromList.show(items, title="%s: views to move" % TITLE, multiselect=True, button_name="Next")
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

    counts = sp.assigned_count(doc, data)
    names = sorted(data["positions"], key=lambda n: n.lower())
    labels = [sp.describe(n, data["positions"][n], counts.get(n, 0)) for n in names]
    choice = forms.CommandSwitchWindow.show(labels, message="Move %d view(s) to:" % len(vps))
    if not choice:
        return
    name = names[labels.index(choice)]
    position = data["positions"][name]

    failed = []

    def work():
        for vp in vps:
            reason = sp.move_to(doc, vp, position)
            if reason:
                failed.append("%s: %s" % (sp.label(doc, vp), reason))
            else:
                data["assigned"][vp.UniqueId] = name
        sp.save(doc, data)

    error = ec.commit(Transaction(doc, "%s - %s" % (TITLE, name)), work)
    if error:
        ec.alert("Nothing was moved:\n%s" % error, title=TITLE)
        return

    msg = "Moved %d view(s) to '%s'." % (len(vps) - len(failed), name)
    if failed:
        msg += "\n\nCould not move:\n" + "\n".join(failed)
    ec.alert(msg, title=TITLE)


main()
