# -*- coding: utf-8 -*-
# Grid Bubbles script - version v2
# v2 - grid ends extend OUTSIDE the crop by the distance, or to the annotation crop (less a gap for the bubble);
#      every grid seen in the view is done (v1 wrongly skipped grids near the crop edge); one click picks the view
#      and moves straight on (no Finish)
# v1 - new: grid bubbles on chosen sides of views placed on sheets, grid ends an optional sheet distance inside the crop
__title__ = "Grid\nBubbles v2"
__doc__ = ("Sets which sides of a view show grid bubbles, and optionally pulls every grid end to a set distance "
           "inside the view's crop region.\n\n"
           "Select one or more viewports on a sheet (or views / sheets in the Project Browser), or pick them when "
           "asked (one click; preselect to do several); with nothing selected in a plan, section or elevation, that "
           "view is used. Tick the sides (Top, Bottom, Left, Right) that should show bubbles - the others are hidden. "
           "Then choose where the grid ends go:\n"
           "- Outside the crop region: a distance on the sheet past the view edge (1/2\", 3/8, 6mm; a plain number "
           "is inches)\n"
           "- To the annotation crop: at its edge, less a distance on the sheet so the bubble isn't cut off\n"
           "- Keep the grid ends: only the bubbles change\n\n"
           "Every straight grid seen in the view is adjusted; ends become view-specific (2D) in these views only. "
           "Curved grids are left alone. Moving ends needs the view's crop region on.")

from pyrevit import revit, forms, script
from Autodesk.Revit.DB import Transaction, Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # viewports from the selection (lib/sheet_positions.py)
import grid_bubbles as gb           # the grid work (lib/grid_bubbles.py)

TITLE = "Grid Bubbles"
OUTSIDE = "Outside the crop region by a distance"
ANNOTATION = "To the annotation crop"
KEEP = "Keep the grid ends (bubbles only)"
MODES = {OUTSIDE: gb.OUTSIDE_CROP, ANNOTATION: gb.ANNOTATION_CROP, KEEP: gb.BUBBLES_ONLY}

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
            ref = uidoc.Selection.PickObject(ObjectType.Element, ec.PickFilter(lambda e: isinstance(e, Viewport)),
                                             "Pick the viewport whose grids to adjust")
            vps = [doc.GetElement(ref)]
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

    modes = [OUTSIDE, ANNOTATION, KEEP]
    last_mode = cfg.get_option("mode", OUTSIDE)
    modes.sort(key=lambda m: m != last_mode)
    choice = forms.CommandSwitchWindow.show(modes, message="Grid ends:")
    if not choice:
        return
    mode = MODES[choice]
    distance, text = None, ""
    if mode != gb.BUBBLES_ONLY:
        key = "offset" if mode == gb.OUTSIDE_CROP else "gap"
        prompt = ("Distance past the view edge, on the sheet (e.g. 1/2\"):" if mode == gb.OUTSIDE_CROP else
                  "Gap in from the annotation crop, on the sheet, so the bubble fits (e.g. 1/2\"; 0 = at its edge):")
        text = forms.ask_for_string(default=cfg.get_option(key, '1/2"'), title=TITLE, prompt=prompt)
        if text is None:
            return
        text = text.strip()
        distance = gb.parse_offset(doc, text)
        if distance is None or distance < 0:
            ec.alert("Couldn't read '%s' as a distance." % text, title=TITLE)
            return
        setattr(cfg, key, text)
    cfg.sides = ",".join(s for s in gb.SIDES if s in sides)
    cfg.mode = choice
    script.save_config()

    reports = []

    def work():
        for view, name in views:
            reports.append((name, gb.adjust(doc, view, sides, mode, distance)))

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
