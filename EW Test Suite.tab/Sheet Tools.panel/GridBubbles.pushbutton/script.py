# -*- coding: utf-8 -*-
# Grid Bubbles script - version v9
# v9 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per view
# v8 - grids are adjusted 5 views per transaction and view titles fitted 10 per transaction, under progress bars (one
#      Undo); cancelling undoes it all
# v7 - cancel check reads "Cancel Grid Bubbles?" (Yes, Cancel / No, Continue)
# v5 - the per-side distance window now comes from lib/side_distances.py (shared with Apply Annotation Crop)
# v4 - levels seen in the view (sections, elevations) are done like grids; after the sides, choose the same distance
#      outside the crop on every side or a different distance for each side; afterwards, optionally fit each view
#      title: line as wide as the grid / level ends, and a set distance below the view (one Undo for it all)
# v3 - To the annotation crop: grid ends always at its edge (0"), no gap question
# v2 - grid ends extend OUTSIDE the crop by the distance, or to the annotation crop (less a gap for the bubble);
#      every grid seen in the view is done (v1 wrongly skipped grids near the crop edge); one click picks the view
#      and moves straight on (no Finish)
# v1 - new: grid bubbles on chosen sides of views placed on sheets, grid ends an optional sheet distance inside the crop
__title__ = "Grid\nBubbles v9"
__doc__ = ("Sets which sides of a view show grid and level bubbles, and where their ends go.\n\n"
           "Select one or more viewports on a sheet (or views / sheets in the Project Browser), or pick one when "
           "asked (one click; preselect to do several); with nothing selected in a plan, section or elevation, that "
           "view is used. Tick the sides (Top, Bottom, Left, Right) that should show bubbles - the others are hidden. "
           "Then choose where the ends go:\n"
           "- Outside the crop region, the same distance on every side, or\n"
           "- Outside the crop region, a different distance for each side: distances on the sheet past the view "
           "edge (1/2\", 3/8, 6mm; a plain number is inches)\n"
           "- To the annotation crop: right at its edge\n"
           "- Keep the ends: only the bubbles change\n\n"
           "Every straight grid and level seen in the view is adjusted; ends become view-specific (2D) in these views "
           "only. Curved grids are left alone. Moving ends needs the view's crop region on.\n\n"
           "Then, for views placed on a sheet, you can fit the view title: its line as wide as the grid / level ends, "
           "and / or the title a set distance on the sheet below the bottom of the view.")

from pyrevit import revit, forms, script
from Autodesk.Revit.DB import TransactionGroup, Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # viewports from the selection (lib/sheet_positions.py)
import grid_bubbles as gb           # the grid work (lib/grid_bubbles.py)
import side_distances as sd         # the per-side distance window (lib/side_distances.py)

TITLE = "Grid Bubbles"
OUTSIDE = "Outside the crop region - same distance on every side"
PER_SIDE = "Outside the crop region - a different distance for each side"
ANNOTATION = "To the annotation crop"
KEEP = "Keep the ends (bubbles only)"
TITLE_WIDTH = "Match the title line's width to the grid / level extents"
TITLE_GAP = "Set the title's distance below the bottom of the view"
MODES = {OUTSIDE: gb.OUTSIDE_CROP, PER_SIDE: gb.OUTSIDE_CROP, ANNOTATION: gb.ANNOTATION_CROP, KEEP: gb.BUBBLES_ONLY}

def read_distance(text, side=None):
    """Feet on the sheet, or None after telling the user it couldn't be read."""
    value = gb.parse_offset(doc, text)
    if value is None or value < 0:
        where = " (%s)" % side if side else ""
        ec.alert("Couldn't read '%s'%s as a distance." % (text, where), title=TITLE)
        return None
    return value

doc = revit.doc
uidoc = revit.uidoc
cfg = script.get_config("GridBubbles")


class Side(object):
    def __init__(self, name):
        self.name = name


class Option(object):
    def __init__(self, name):
        self.name = name


def pick_views():
    """[(view, label, viewport or None)] to work on."""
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
        return [(doc.GetElement(vp.ViewId), sp.label(doc, vp), vp) for vp in vps]
    if active is not None and not isinstance(active, ViewSheet):
        return [(active, active.Name, sp.viewport_of_view(doc, active))]
    return []


def main():
    views = pick_views()
    if not views:
        return

    last = (cfg.get_option("sides", "Top,Left") or "").split(",")
    items = [forms.TemplateListItem(Side(s), checked=s in last, name_attr="name") for s in gb.SIDES]
    picked = ec.select_from_list(items, title="%s: sides that show bubbles" % TITLE, multiselect=True,
                                       button_name="Next", tool=TITLE)
    if picked is None:
        return
    sides = set(s.name for s in picked)

    modes = [OUTSIDE, PER_SIDE, ANNOTATION, KEEP]
    last_mode = cfg.get_option("mode", OUTSIDE)
    modes.sort(key=lambda m: m != last_mode)
    choice = ec.choose(modes, message="Grid and level ends:", tool=TITLE)
    if not choice:
        return
    mode = MODES[choice]
    distance = 0.0 if mode == gb.ANNOTATION_CROP else None
    if choice == OUTSIDE:
        text = ec.ask_string(default=cfg.get_option("offset", '1/2"'), title=TITLE,
                                    prompt="Distance past the view edge, on the sheet (e.g. 1/2\"):", tool=TITLE)
        if text is None:
            return
        text = text.strip()
        distance = read_distance(text)
        if distance is None:
            return
        cfg.offset = text
    elif choice == PER_SIDE:
        defaults = dict((side, cfg.get_option("offset_" + side.lower(), cfg.get_option("offset", '1/2"')))
                        for side in gb.SIDES)
        texts = sd.ask("Grid Bubbles: distance past each edge",
                       "Distance on the sheet past each view edge (e.g. 1/2\"; a plain number is inches):", defaults,
                       tool=TITLE)
        if texts is None:
            return
        distance = {}
        for side in gb.SIDES:
            value = read_distance(texts[side], side)
            if value is None:
                return
            distance[side] = value
            setattr(cfg, "offset_" + side.lower(), texts[side])
    cfg.sides = ",".join(s for s in gb.SIDES if s in sides)
    cfg.mode = choice
    script.save_config()

    reports = []

    def one(job):
        view, name, _vp = job
        reports.append((name, gb.adjust(doc, view, sides, mode, distance)))

    group = TransactionGroup(doc, TITLE)
    group.Start()
    try:
        # one batch per view (every grid and level in it) under a progress bar; cancel undoes it all
        done = ec.change_in_groups(doc, [(job[1], [job]) for job in views], one, TITLE, "adjusting grids")
        if done.cancelled:
            group.RollBack()
            return
        if not done.ok:
            group.RollBack()
            ec.alert("Nothing was changed:\n%s" % done.error, title=TITLE)
            return
        lines = []
        for name, rep in reports:
            done = "%d grid(s)" % rep["grids"]
            if rep["levels"]:
                done += ", %d level(s)" % rep["levels"]
            lines.append("%s: %s done" % (name, done))
            for grid, reason in rep["skipped"]:
                lines.append("    skipped %s - %s" % (grid, reason))
        summary = "Bubbles on: %s\n\n%s" % (", ".join(s for s in gb.SIDES if s in sides) or "no sides",
                                             "\n".join(lines))
        try:
            title_lines = fit_titles(views, reports)
        except ec.ToolCancelled:
            group.RollBack()            # cancelled from the progress bar: undo the grids too
            return
        if title_lines:
            summary += "\n\nView titles:\n" + "\n".join(title_lines)
        ec.alert(summary, title=TITLE)
    finally:
        if group.HasStarted() and not group.HasEnded():
            group.Assimilate()


def fit_titles(views, reports):
    """Asks whether to fit the titles of the views placed on sheets, and does it. Lines for the summary."""
    placed = [(view, name, vp, rep) for (view, name, vp), (_n, rep) in zip(views, reports) if vp is not None]
    if not placed:
        return []
    last = (cfg.get_option("title_options", "") or "").split("|")
    items = [forms.TemplateListItem(Option(o), checked=o in last, name_attr="name") for o in (TITLE_WIDTH, TITLE_GAP)]
    picked = forms.SelectFromList.show(items, title="%s: adjust the view title%s? (Cancel to skip)"
                                       % (TITLE, "" if len(placed) == 1 else "s"),
                                       multiselect=True, button_name="Adjust")
    chosen = set(o.name for o in picked) if picked else set()
    if not chosen:
        return []
    match_width = TITLE_WIDTH in chosen
    gap = None
    if TITLE_GAP in chosen:
        text = ec.ask_string(default=cfg.get_option("title_gap", '1/4"'), title=TITLE,
                                    prompt="Distance from the bottom of the view down to the title, on the sheet "
                                           "(e.g. 1/4\"; a plain number is inches):", tool=TITLE)
        if text is None:
            return []
        gap = read_distance(text.strip())
        if gap is None:
            return []
        cfg.title_gap = text.strip()
    cfg.title_options = "|".join(o for o in (TITLE_WIDTH, TITLE_GAP) if o in chosen)
    script.save_config()

    out = []

    def one(job):
        view, name, vp, rep = job
        reason = gb.fit_title(doc, vp, view, rep["ends"], match_width, gap)
        out.append("%s: %s" % (name, "adjusted" if reason is None else "not adjusted - " + reason))

    # the grid changes are committed (and so regenerated) already: the viewport box and title follow the new ends
    done = ec.change_in_groups(doc, [(job[1], [job]) for job in placed], one, TITLE, "fitting view titles",
                               name="%s - view titles" % TITLE)       # one batch per view
    if done.cancelled:
        raise ec.ToolCancelled()
    if not done.ok:
        return ["not adjusted - " + done.error]
    return out

main()
