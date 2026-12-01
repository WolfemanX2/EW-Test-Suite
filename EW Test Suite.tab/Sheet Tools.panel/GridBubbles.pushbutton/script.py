# -*- coding: utf-8 -*-
# Grid Bubbles script - version v1
# v1 - new: grid bubbles on chosen sides of views placed on sheets, grid ends an optional sheet distance inside the crop
__title__ = "Grid\nBubbles v1"
__doc__ = ("Sets which sides of a view show grid bubbles, and optionally pulls every grid end to a set distance "
           "inside the view's crop region.\n\n"
           "Select one or more viewports on a sheet (or views / sheets in the Project Browser), or pick them when "
           "asked; with nothing selected in a plan, section or elevation, that view is used. Tick the sides (Top, "
           "Bottom, Left, Right) that should show bubbles - the others are hidden. Then type the offset as a "
           "distance on the sheet (1/2\", 3/8, 6mm; a plain number is inches), or leave it blank to only change "
           "the bubbles. Grid ends become view-specific (2D) in these views only. Curved grids are left alone. "
           "The view's crop region must be on.")

from pyrevit import revit, forms, script
from Autodesk.Revit.DB import Transaction, Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # viewports from the selection (lib/sheet_positions.py)
import grid_bubbles as gb           # the grid work (lib/grid_bubbles.py)

TITLE = "Grid Bubbles"

doc = revit.doc
uidoc = revit.uidoc
cfg = script.get_config("GridBubbles")


class Side(object):
    def __init__(self, name):
        self.name = name


def pick_views():
    """[(view, label)] to work on."""
    vps, _ = sp.viewports_from_selection(doc, uidoc)
    active = doc.ActiveView
    if not vps and isinstance(active, ViewSheet):
        try:
            refs = uidoc.Selection.PickObjects(ObjectType.Element, ec.PickFilter(lambda e: isinstance(e, Viewport)),
                                               "Pick the viewports whose grids to adjust, then Finish")
            vps = [doc.GetElement(r) for r in refs]
        except OperationCanceledException:
            return []
    if vps:
        return [(doc.GetElement(vp.ViewId), sp.label(doc, vp)) for vp in vps]
    if active is not None and not isinstance(active, ViewSheet):
        return [(active, active.Name)]
    return []


def main():
    views = pick_views()
    if not views:
        return

    last = (cfg.get_option("sides", "Top,Left") or "").split(",")
    items = [forms.TemplateListItem(Side(s), checked=s in last, name_attr="name") for s in gb.SIDES]
    picked = forms.SelectFromList.show(items, title="%s: sides that show bubbles" % TITLE, multiselect=True,
                                       button_name="Next")
    if picked is None:
        return
    sides = set(s.name for s in picked)

    text = forms.ask_for_string(default=cfg.get_option("offset", '1/2"'), title=TITLE,
                                prompt="Grid ends: distance inside the view edge, on the sheet (e.g. 1/2\").\n"
                                       "Leave blank to change only the bubbles.")
    if text is None:
        return
    text = text.strip()
    offset = None
    if text:
        offset = gb.parse_offset(doc, text)
        if offset is None or offset < 0:
            ec.alert("Couldn't read '%s' as a distance." % text, title=TITLE)
            return
    cfg.sides = ",".join(s for s in gb.SIDES if s in sides)
    cfg.offset = text
    script.save_config()

    reports = []

    def work():
        for view, name in views:
            reports.append((name, gb.adjust(doc, view, sides, offset)))

    error = ec.commit(Transaction(doc, TITLE), work)
    if error:
        ec.alert("Nothing was changed:\n%s" % error, title=TITLE)
        return

    lines = []
    for name, rep in reports:
        lines.append("%s: %d grid(s) done" % (name, rep["done"]))
        for grid, reason in rep["skipped"]:
            lines.append("    skipped %s - %s" % (grid, reason))
    ec.alert("Bubbles on: %s\n\n%s" % (", ".join(s for s in gb.SIDES if s in sides) or "no sides",
                                        "\n".join(lines)), title=TITLE)


main()
