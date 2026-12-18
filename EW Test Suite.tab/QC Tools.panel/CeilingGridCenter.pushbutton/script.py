# -*- coding: utf-8 -*-
# Ceiling Grid Center script - version v2
# v2 - grouped grids: tiles grouped with narrow bands between them (e.g. four 2'x2' tiles in a 4'-0" square with a
#      2" band around it) center on their own tile; picked corners are the outer corners of one tile group; a
#      ceiling whose pattern can't be used says why in the summary
# v1 - new: moves selected families to the center of the linked ceiling tile they sit in; the grid is read from the
#      linked ceiling's pattern and hatch lines, or from two tile corners the user picks; review list before moving
__title__ = "Ceiling Grid\nCenter v2"
__doc__ = ("Moves selected families to the center of the ceiling tile they sit in, on a ceiling grid from a linked "
           "model.\n\n"
           "Select the families first, or choose Select Single Instance / Select Multiple Instances (an element or "
           "its tag). Each one is matched to the linked ceiling it sits under (inside the ceiling's outline, "
           "nearest in height), and the tile size and angle are read from that ceiling's grid pattern.\n\n"
           "Find Grid Automatically measures the ceiling's own grid lines (run it from a reflected ceiling plan "
           "where the linked grid shows). If a ceiling's lines can't be measured, or you choose Pick Tile Corners, "
           "you pick two opposite corners of any one tile in that ceiling, once per ceiling. On grouped grids (tiles in "
           "groups with a narrow band between groups) pick the outer corners of one whole group instead.\n\n"
           "Each family moves in plan only to the center of the tile it is already in (height and rotation stay "
           "the same). A review list shows every move before anything changes. One Undo.")

from pyrevit import revit, script
from Autodesk.Revit.DB import (Transaction, ElementId, ElementTransformUtils, XYZ, FamilyInstance, LocationPoint,
                               ViewPlan)
from Autodesk.Revit.UI.Selection import ObjectType, ObjectSnapTypes
from pyrevit import forms
from System.Collections.Generic import List

import ew_common as ec              # shared helpers (lib/ew_common.py)
import ceiling_grid as cg           # linked ceilings and tile math (lib/ceiling_grid.py)

TITLE = "Ceiling Grid Center"
AUTO, CORNERS = "Find Grid Automatically", "Pick Tile Corners"
SKIP_CEILING = "Skip This Ceiling"
PICK_AGAIN, USE_ANYWAY = "Pick Again", "Use These Corners"
SNAPS = ObjectSnapTypes.Intersections | ObjectSnapTypes.Endpoints | ObjectSnapTypes.Nearest

doc = revit.doc
uidoc = revit.uidoc
cfg = script.get_config("CeilingGridCenter")


def fmt(feet):
    return ec.format_length(doc, feet)


def movable(el):
    """A family instance placed at a point (what this tool can move)."""
    return isinstance(el, FamilyInstance) and isinstance(el.Location, LocationPoint)


def select(ids):
    uidoc.Selection.SetElementIds(List[ElementId]([i if isinstance(i, ElementId) else ec.element_id(i)
                                                   for i in ids]))


def get_elements():
    """The families to center (top-level instances, once each); None when the tool is cancelled."""
    pre = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    pre = [ec.resolve_pick(e, movable) for e in pre if e is not None]
    picked = [p for p in pre if p is not None]
    if not picked:
        multiple = ec.ask_single_or_multiple("%s: which families to center on the ceiling grid?" % TITLE, TITLE)
        if multiple is None:
            return None
        flt = ec.PickFilter(movable)
        if multiple:
            refs = ec.pick_or_cancel(lambda: uidoc.Selection.PickObjects(
                ObjectType.Element, flt, "Pick families (or their tags), then Finish"), TITLE)
        else:
            ref = ec.pick_or_cancel(lambda: uidoc.Selection.PickObject(
                ObjectType.Element, flt, "Pick a family (or its tag)"), TITLE)
            refs = [ref] if ref is not None else None
        if not refs:
            return None
        picked = [ec.resolve_pick(doc.GetElement(r), movable) for r in refs]
    out, seen = [], set()
    for el in picked:
        if el is None:
            continue
        root = ec.root_element(el)
        if not movable(root):
            root = el
        if ec.eid_int(root.Id) not in seen:
            seen.add(ec.eid_int(root.Id))
            out.append(root)
    if out:
        select(ec.with_tags(doc, out, doc.ActiveView))       # highlight the pick with its tags
    return out


def ask_mode():
    last = cfg.get_option("mode", AUTO)
    options = sorted([AUTO, CORNERS], key=lambda o: o != last)
    mode = ec.choose(options, message="%s: how to find each ceiling's grid lines?" % TITLE, tool=TITLE)
    if mode:
        cfg.mode = mode
        script.save_config()
    return mode


def read_auto(view, groups):
    """Measure each ceiling's grid from its hatch lines (dimensions made and thrown away again)."""
    t = Transaction(doc, "%s: measure ceiling grids" % TITLE)
    t.Start()
    try:
        for lc, elements in groups:
            p = elements[0].Location.Point
            lc.grid = cg.read_grid(doc, view, lc, (p.X, p.Y))
    finally:
        try:
            t.RollBack()
        except Exception:
            pass


def pick_corners(lc, elements, reason):
    """Two opposite corners of one tile group (one tile on a plain grid) picked by the user: lc.grid located, or
    left as is when skipped. False when the tool is cancelled."""
    angle, pu, pv = lc.axes
    shape = cg.TileGrid(angle, pu, pv)
    grouped = shape.grouped
    what = "tile group (outer corners of the tiles, inside the gap)" if grouped else "tile"
    size = "%s x %s" % (fmt(pu.group_width), fmt(pv.group_width))
    while True:
        select(ec.with_tags(doc, elements, doc.ActiveView))
        answer = ec.choose([CORNERS, SKIP_CEILING],
                           message="%s%s (%s, %d famil%s highlighted): pick two opposite corners of one %s %s?"
                           % (reason, lc.name, shape.describe(fmt), len(elements),
                              "y" if len(elements) == 1 else "ies", size, what), tool=TITLE)
        if not answer:
            return False
        if answer == SKIP_CEILING:
            return True
        word = "tile group" if grouped else "tile"
        p1 = ec.pick_or_cancel(lambda: uidoc.Selection.PickPoint(
            SNAPS, "%s: pick a corner of a %s" % (lc.name, word)), TITLE)
        if p1 is None:
            return False
        p2 = ec.pick_or_cancel(lambda: uidoc.Selection.PickPoint(
            SNAPS, "%s: pick the opposite corner of the same %s" % (lc.name, word)), TITLE)
        if p2 is None:
            return False
        grid, error = cg.grid_from_corners((p1.X, p1.Y), (p2.X, p2.Y), angle, pu, pv)
        if error > 1.0 / 12.0:
            again = ec.alert("The corners picked are %s apart, but a %s %s's corners are %s apart."
                             % (fmt(((p2.X - p1.X) ** 2 + (p2.Y - p1.Y) ** 2) ** 0.5), size, word,
                                fmt((pu.group_width ** 2 + pv.group_width ** 2) ** 0.5)),
                             title=TITLE, options=[PICK_AGAIN, USE_ANYWAY])
            if again != USE_ANYWAY:
                continue
        lc.grid = grid
        return True


class Move(object):
    def __init__(self, el, lc, dx, dy):
        self.el, self.lc, self.dx, self.dy = el, lc, dx, dy
        self.distance = (dx * dx + dy * dy) ** 0.5
        how = "picked corners" if lc.grid.source == cg.PICKED else "grid lines"
        self.name = "%s [%d]  -  %s, %s  -  move %s" % (ec.family_key(doc, el), ec.eid_int(el.Id), lc.name, how,
                                                        fmt(self.distance))


def main():
    view = doc.ActiveView
    if not isinstance(view, ViewPlan) or view.IsTemplate:
        ec.alert("Open a reflected ceiling plan (or floor plan) where the linked ceiling grid shows, then run %s "
                 "again." % TITLE, title=TITLE)
        return

    elements = get_elements()
    if not elements:
        return
    mode = ask_mode()
    if not mode:
        return

    index = cg.CeilingIndex(doc)
    if not index.ceilings:
        ec.alert("No ceilings found in the loaded links.", title=TITLE,
                 sub_msg=("Unloaded links: %s" % ", ".join(index.unloaded)) if index.unloaded else "")
        return

    groups, by_key, no_ceiling = [], {}, []
    for el in elements:
        lc = index.find(el.Location.Point)
        if lc is None:
            no_ceiling.append(el)
            continue
        if lc.key not in by_key:
            by_key[lc.key] = (lc, [])
            groups.append(by_key[lc.key])
        by_key[lc.key][1].append(el)

    no_pattern = [(lc, els) for lc, els in groups if lc.axes is None]
    groups = [(lc, els) for lc, els in groups if lc.axes is not None]

    if mode == AUTO and groups:
        read_auto(view, groups)
    skipped = []
    for lc, els in groups:
        if lc.grid is not None and lc.grid.located:
            continue
        reason = "Couldn't measure the grid lines of " if mode == AUTO else ""
        if pick_corners(lc, els, reason) is False:
            select([e.Id for e in elements])
            return
        if lc.grid is None or not lc.grid.located:
            skipped.append((lc, els))

    moves, centered = [], []
    for lc, els in groups:
        if lc.grid is None or not lc.grid.located:
            continue
        for el in els:
            p = el.Location.Point
            dx, dy = lc.grid.move(p.X, p.Y)
            if (dx * dx + dy * dy) ** 0.5 < cg.CENTERED:
                centered.append(el)
            else:
                moves.append(Move(el, lc, dx, dy))

    notes = report_lines(no_ceiling, no_pattern, skipped, centered)
    if not moves:
        ec.alert("Nothing to move.", title=TITLE, sub_msg="\n".join(notes))
        return

    moves.sort(key=lambda m: (m.lc.name, -m.distance))
    items = [forms.TemplateListItem(m, checked=not m.el.Pinned, name_attr="name") for m in moves]
    picked = ec.select_from_list(items, title="%s: families to move to their tile center (pinned ones unticked)"
                                 % TITLE, multiselect=True, button_name="Move", tool=TITLE, width=1000)
    if not picked:
        return
    pinned = [m for m in picked if m.el.Pinned]
    todo = [m for m in picked if not m.el.Pinned]

    def work():
        for m in todo:
            ElementTransformUtils.MoveElement(doc, m.el.Id, XYZ(m.dx, m.dy, 0))

    error = ec.commit(Transaction(doc, TITLE), work) if todo else None
    if error:
        ec.alert("Nothing was moved:\n%s" % error, title=TITLE)
        return
    select(ec.with_tags(doc, [m.el for m in todo], view))
    if pinned:
        notes.append("%d pinned famil%s left where %s (unpin to move)." % (
            len(pinned), "y" if len(pinned) == 1 else "ies", "it is" if len(pinned) == 1 else "they are"))
    ec.alert("Centered %d famil%s on the ceiling grid; they are selected." % (len(todo), "y" if len(todo) == 1
                                                                               else "ies"),
             title=TITLE, sub_msg="\n".join(notes))


def report_lines(no_ceiling, no_pattern, skipped, centered):
    lines = []
    if centered:
        lines.append("%d already centered." % len(centered))
    if no_ceiling:
        lines.append("%d not under a linked ceiling: %s" % (len(no_ceiling), names(no_ceiling)))
    for lc, els in no_pattern:
        lines.append("%s: no usable grid pattern - %s (%d left alone)." % (lc.name, lc.problem or "unknown", len(els)))
    for lc, els in skipped:
        lines.append("%s skipped (%d left alone)." % (lc.name, len(els)))
    return lines


def names(elements, most=5):
    out = ", ".join("%s [%d]" % (ec.family_key(doc, e), ec.eid_int(e.Id)) for e in elements[:most])
    return out + (" ..." if len(elements) > most else "")


main()
