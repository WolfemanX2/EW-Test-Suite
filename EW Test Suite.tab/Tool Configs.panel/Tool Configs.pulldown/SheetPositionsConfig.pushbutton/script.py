# -*- coding: utf-8 -*-
# Sheet Positions - Config script - version v1
# v1 - new: list, rename and delete saved sheet positions; unassign selected views
__title__ = "Sheet Positions - Config v1"
__doc__ = ("Manage the positions saved with Save Position in this project: list them with the views that use them, "
           "rename or delete them, or unassign the selected views (they stay where they are but Sync Positions no "
           "longer moves them).")

from pyrevit import revit, forms, script
from Autodesk.Revit.DB import Transaction

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)

TITLE = "Sheet Positions - Config"
LIST = "List positions and their views"
RENAME = "Rename a position"
DELETE = "Delete positions"
UNASSIGN = "Unassign the selected views"

doc = revit.doc
uidoc = revit.uidoc


class Row(object):
    def __init__(self, name, text):
        self.name = name
        self.text = text


def store(data, what):
    error = ec.commit(Transaction(doc, "%s - %s" % (TITLE, what)), lambda: sp.save(doc, data))
    if error:
        ec.alert("Not saved:\n%s" % error, title=TITLE)
    return not error


def list_positions(data):
    out = script.get_output()
    out.print_md("## Saved sheet positions")
    by_name = {}
    for vp, name in sp.assigned_viewports(doc, data):
        by_name.setdefault(name, []).append(vp)
    for name in sorted(data["positions"], key=lambda n: n.lower()):
        pos = data["positions"][name]
        vps = sorted(by_name.get(name, []), key=lambda v: sp.label(doc, v))
        out.print_md("**%s** - %s, x %.4f ft, y %.4f ft from the title block" % (name, pos["anchor"], pos["x"], pos["y"]))
        for vp in vps:
            print("    %s  %s" % (out.linkify(vp.Id), sp.label(doc, vp)))
        if not vps:
            print("    (no views)")


def main():
    data = sp.load(doc)
    if not data["positions"]:
        ec.alert("No positions are saved in this project yet. Use Save Position on a view first.", title=TITLE)
        return
    action = forms.CommandSwitchWindow.show([LIST, RENAME, DELETE, UNASSIGN], message="Sheet positions:")
    counts = sp.assigned_count(doc, data)
    names = sorted(data["positions"], key=lambda n: n.lower())

    if action == LIST:
        list_positions(data)

    elif action == RENAME:
        labels = [sp.describe(n, data["positions"][n], counts.get(n, 0)) for n in names]
        choice = forms.CommandSwitchWindow.show(labels, message="Rename which position?")
        if not choice:
            return
        old = names[labels.index(choice)]
        new = (forms.ask_for_string(default=old, prompt="New name:", title=TITLE) or "").strip()
        if not new or new == old:
            return
        if new in data["positions"]:
            ec.alert("There is already a position named '%s'." % new, title=TITLE)
            return
        data["positions"][new] = data["positions"].pop(old)
        for uid, n in list(data["assigned"].items()):
            if n == old:
                data["assigned"][uid] = new
        store(data, "rename")

    elif action == DELETE:
        items = [forms.TemplateListItem(Row(n, sp.describe(n, data["positions"][n], counts.get(n, 0))),
                                        name_attr="text") for n in names]
        picked = forms.SelectFromList.show(items, title="%s: positions to delete" % TITLE, multiselect=True,
                                           button_name="Delete")
        if not picked:
            return
        for r in picked:
            data["positions"].pop(r.name, None)
        if store(data, "delete"):
            ec.alert("Deleted %d position(s). The views stay where they are." % len(picked), title=TITLE)

    elif action == UNASSIGN:
        vps, _ = sp.viewports_from_selection(doc, uidoc)
        hit = [vp for vp in vps if vp.UniqueId in data["assigned"]]
        if not hit:
            ec.alert("Select viewports, views or sheets that use a saved position first.", title=TITLE)
            return
        for vp in hit:
            data["assigned"].pop(vp.UniqueId, None)
        if store(data, "unassign"):
            ec.alert("Unassigned %d view(s)." % len(hit), title=TITLE)


main()
