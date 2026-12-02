# -*- coding: utf-8 -*-
# Family Placer script - version v5
# v5 - spacing choice: "Set Distance" (fixed spacing, as before) or "Avoid Overlap" (each column as wide as its
#      widest element and each row as tall as its tallest, plus a gap the user sets, measured from the placed
#      elements' sizes in the view)
# v4 - loaded families by category now come from lib/family_qaqc.py (shared with Family Audit)
# v3 - model families placed 5.5 ft above the level; type name labels removed (family names only)
# v2 - text labels: family name to the left of each row, type name above each instance
__title__ = "Family\nPlacer v5"
__doc__ = ("Places one of every loaded type of a chosen category in a grid, like a table: each row is a family "
           "and each column is one of that family's types. Pick the category, the families to include, the "
           "spacing - a set distance (6 ft by default) or Avoid Overlap, which sizes each column and row to the "
           "placed elements plus a gap (1 ft by default) - and the top-left corner of the grid in a plan view. Model families are placed 5.5 ft above the level. Each row is labeled with its family name, using the project's default text type. Families that need a "
           "host (wall, ceiling, etc.) or a curve are skipped and listed at the end.")

import re
from pyrevit import revit, forms
from Autodesk.Revit.DB import (
    XYZ, FilteredElementCollector, FamilySymbol, FamilyPlacementType, ViewPlan,
    Transaction, SubTransaction, ElementTransformUtils, LocationPoint, ElementId, BuiltInParameter, ElementTypeGroup, TextNote, TextNoteType, TextNoteOptions,
    HorizontalTextAlignment, VerticalTextAlignment
)
from Autodesk.Revit.DB.Structure import StructuralType
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List
from ew_common import type_name, commit     # shared helpers (lib/ew_common.py)
from family_qaqc import natural, loaded_by_category     # lib/family_qaqc.py

TITLE = "Family Placer"
DEFAULT_SPACING = "6'"
DEFAULT_GAP = "1'"
SET_DISTANCE = "Set Distance"
AVOID_OVERLAP = "Avoid Overlap"
MANY = 300          # ask before placing more instances than this
OFFSET = 5.5        # feet above the level for model families (annotations and detail items stay on the view)
OFFSET_PARAMS = (BuiltInParameter.INSTANCE_ELEVATION_PARAM,          # Elevation from Level
                 BuiltInParameter.INSTANCE_FREE_HOST_OFFSET_PARAM)   # Offset from Host (on the level's plane)

doc = revit.doc
uidoc = revit.uidoc

PLAIN = (FamilyPlacementType.OneLevelBased, FamilyPlacementType.TwoLevelsBased)


# ---------- Picking families ----------
class FamilyItem(forms.TemplateListItem):
    """A family in the pick list, shown with its type count."""
    def __init__(self, name, count):
        super(FamilyItem, self).__init__(name, checked=True)
        self.count = count

    @property
    def name(self):
        return "%s  (%d type%s)" % (self.item, self.count, "" if self.count == 1 else "s")


# ---------- Spacing ----------
def parse_feet(text):
    """Feet from text like 6, 6', 6 ft, 72", 4'-6", 4' 6" or 1.5m. None if it can't be read."""
    t = (text or "").strip().lower().replace("feet", "'").replace("foot", "'").replace("ft", "'")
    t = t.replace("inches", '"').replace("inch", '"').replace("in", '"')
    try:
        if t.endswith("mm"):
            return float(t[:-2]) / 304.8
        if t.endswith("m"):
            return float(t[:-1]) / 0.3048
        m = re.match(r"^\s*(?:([\d.]+)\s*')?\s*-?\s*(?:([\d.]+)\s*\"?)?\s*$", t)
        if not m or (m.group(1) is None and m.group(2) is None):
            return None
        if m.group(1) is None:                       # one number on its own
            return float(m.group(2)) / 12.0 if t.endswith('"') else float(m.group(2))
        return float(m.group(1)) + (float(m.group(2)) / 12.0 if m.group(2) else 0.0)
    except ValueError:
        return None


def ask_spacing(default=DEFAULT_SPACING, prompt="Spacing between rows and columns (default 6'):"):
    """A distance in feet, or None if cancelled."""
    text = default
    while True:
        text = forms.ask_for_string(default=text, prompt=prompt, title=TITLE)
        if text is None:
            return None
        ft = parse_feet(text)
        if ft and ft > 0:
            return ft
        forms.alert("Couldn't read '%s' as a distance. Try 6, 6', 72\" or 4'-6\"." % text, title=TITLE)


# ---------- Labels ----------
def text_type_id():
    """The project's default text type, or any text type. None if there are none."""
    tid = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType)
    if tid is not None and tid != ElementId.InvalidElementId:
        return tid
    tt = FilteredElementCollector(doc).OfClass(TextNoteType).FirstElement()
    return tt.Id if tt is not None else None


def label(view, pt, text, type_id, h_align, v_align, width=None):
    """A text note in view at pt. width is in model feet (wraps the text); None for no wrapping."""
    opts = TextNoteOptions(type_id)
    opts.HorizontalAlignment = h_align
    try:
        opts.VerticalAlignment = v_align
    except Exception:
        pass
    if width:
        try:
            return TextNote.Create(doc, view.Id, pt, width / float(view.Scale), text, opts)
        except Exception:
            pass        # narrower than Revit allows: fall back to a note that doesn't wrap
    return TextNote.Create(doc, view.Id, pt, text, opts)


# ---------- Avoid Overlap ----------
def extents(inst, view, right, down):
    """(left, right, top, bottom) of an instance around its insertion point, measured along the view's right and
    down directions (feet; left and top are negative or zero). All zeros if Revit gives no box."""
    box = None
    for v in (view, None):
        try:
            box = inst.get_BoundingBox(v)
        except Exception:
            box = None
        if box is not None:
            break
    if box is None or not isinstance(inst.Location, LocationPoint):
        return 0.0, 0.0, 0.0, 0.0
    base = inst.Location.Point
    lo, hi, tf = box.Min, box.Max, box.Transform
    xs, ys = [], []
    for x in (lo.X, hi.X):
        for y in (lo.Y, hi.Y):
            for z in (lo.Z, hi.Z):
                c = tf.OfPoint(XYZ(x, y, z)) - base
                xs.append(c.DotProduct(right))
                ys.append(c.DotProduct(down))
    return min(xs), max(xs), min(ys), max(ys)


def fit_grid(cells, view, right, down, gap):
    """Moves the placed instances ({(row, col): instance}) so no two overlap: each column is as wide as its widest
    element and each row as tall as its tallest, with gap between them; elements sit at the top-left of their cell.
    Returns the distance from the grid's top to each row's middle, for the row labels."""
    size = dict((key, extents(inst, view, right, down)) for key, inst in cells.items())
    rows = max(r for r, c in cells) + 1
    cols = max(c for r, c in cells) + 1
    widths = [max([size[k][1] - size[k][0] for k in size if k[1] == c] or [0.0]) for c in range(cols)]
    heights = [max([size[k][3] - size[k][2] for k in size if k[0] == r] or [0.0]) for r in range(rows)]
    col_start, x = [], 0.0
    for w in widths:
        col_start.append(x)
        x += w + gap
    row_start, y = [], 0.0
    for h in heights:
        row_start.append(y)
        y += h + gap
    for (r, c), inst in cells.items():
        left, _, top, _ = size[(r, c)]
        now = inst.Location.Point if isinstance(inst.Location, LocationPoint) else None
        if now is None:
            continue
        # where the insertion point goes, in the grid's (right, down) terms, against where it is now
        want_x, want_y = col_start[c] - left, row_start[r] - top
        have_x = (now - fit_grid.origin).DotProduct(right)
        have_y = (now - fit_grid.origin).DotProduct(down)
        move = right.Multiply(want_x - have_x) + down.Multiply(want_y - have_y)
        if move.GetLength() > 1e-6:
            ElementTransformUtils.MoveElement(doc, inst.Id, move)
    return [row_start[r] + heights[r] / 2.0 for r in range(rows)]


# ---------- Placing ----------
def set_offset(inst, offset):
    """Sets the instance's height above its level / work plane. Returns False if it has no such parameter."""
    for bip in OFFSET_PARAMS:
        p = inst.get_Parameter(bip)
        if p is not None and not p.IsReadOnly:
            p.Set(offset)
            return True
    return False


def place(symbol, pt, level, level_ref, view):
    """Places one instance of symbol at pt. Returns the new instance; raises with the reason if it can't."""
    kind = symbol.Family.FamilyPlacementType
    if kind in PLAIN:
        return doc.Create.NewFamilyInstance(pt, symbol, level, StructuralType.NonStructural)
    if kind == FamilyPlacementType.WorkPlaneBased:          # work plane and face based: on the level's plane
        try:
            return doc.Create.NewFamilyInstance(level_ref, pt, XYZ.BasisX, symbol)
        except Exception:
            return doc.Create.NewFamilyInstance(pt, symbol, level, StructuralType.NonStructural)
    if kind == FamilyPlacementType.ViewBased:               # detail items and generic annotations
        return doc.Create.NewFamilyInstance(pt, symbol, view)
    if kind == FamilyPlacementType.OneLevelBasedHosted:
        raise Exception("needs a host (wall, ceiling, floor...)")
    raise Exception("placement type %s isn't supported" % kind)


def main():
    view = doc.ActiveView
    if not isinstance(view, ViewPlan) or view.GenLevel is None:
        forms.alert("Open a floor plan (or other plan view tied to a level) first.", title=TITLE)
        return
    level = view.GenLevel

    cats = loaded_by_category(doc)
    if not cats:
        forms.alert("No placeable families are loaded in this model.", title=TITLE)
        return
    cat = forms.SelectFromList.show(sorted(cats, key=natural), title=TITLE + " - Category",
                                    button_name="Next", multiselect=False)
    if not cat:
        return

    fams = cats[cat]
    names = sorted(fams, key=natural)
    if len(names) > 1:
        picked = forms.SelectFromList.show([FamilyItem(n, len(fams[n])) for n in names],
                                           title=TITLE + " - Families in " + cat,
                                           button_name="Next", multiselect=True)
        if not picked:
            return
        names = [n for n in names if n in picked]

    mode = forms.CommandSwitchWindow.show([SET_DISTANCE, AVOID_OVERLAP], message="Spacing:")
    if not mode:
        return
    if mode == SET_DISTANCE:
        spacing = ask_spacing()
        gap = None
    else:
        gap = ask_spacing(DEFAULT_GAP, "Gap between elements (default 1'):")
        spacing = parse_feet(DEFAULT_SPACING)       # first placement only; moved to fit after measuring
    if spacing is None or (mode == AVOID_OVERLAP and gap is None):
        return

    total = sum(len(fams[n]) for n in names)
    if total > MANY and not forms.alert("This will place %d instances. Continue?" % total,
                                        title=TITLE, yes=True, no=True):
        return

    try:
        corner = uidoc.Selection.PickPoint(ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
                                           ObjectSnapTypes.Nearest,
                                           "Pick the top-left corner of the grid (first family, first type)")
    except OperationCanceledException:
        return
    except Exception as ex:
        forms.alert("Could not pick a point in '%s':\n%s" % (view.Name, ex), title=TITLE)
        return

    z = level.ProjectElevation
    origin = XYZ(corner.X, corner.Y, z)
    right = XYZ(view.RightDirection.X, view.RightDirection.Y, 0).Normalize()       # columns: types
    down = XYZ(-view.UpDirection.X, -view.UpDirection.Y, 0).Normalize()            # rows: families
    try:
        level_ref = level.GetPlaneReference()
    except Exception:
        level_ref = None

    placed = List[ElementId]()
    skipped = []
    labels = [0]
    label_errors = []
    tid = text_type_id()
    no_offset = []
    cells = {}
    fit_grid.origin = origin

    def work():
        for row, fam_name in enumerate(names):
            for col, sym in enumerate(fams[fam_name]):
                pt = origin + right.Multiply(col * spacing) + down.Multiply(row * spacing)
                st = SubTransaction(doc)
                st.Start()
                try:
                    if not sym.IsActive:
                        sym.Activate()
                        doc.Regenerate()
                    inst = place(sym, pt, level, level_ref, view)
                    if sym.Family.FamilyPlacementType != FamilyPlacementType.ViewBased \
                            and not set_offset(inst, OFFSET):
                        no_offset.append("%s : %s" % (fam_name, type_name(sym)))
                    st.Commit()
                    placed.Add(inst.Id)
                    cells[(row, col)] = inst
                except Exception as ex:
                    st.RollBack()
                    skipped.append("%s : %s - %s" % (fam_name, type_name(sym), ex))
                    continue
        row_mid = [row * spacing for row in range(len(names))]
        label_x = spacing * 0.6
        if gap is not None and cells:
            doc.Regenerate()
            row_mid = fit_grid(cells, view, right, down, gap)
            label_x = max(gap, 1.0)
        for row, fam_name in enumerate(names):
            if tid is not None:             # family name to the left of the row
                try:
                    row_pt = origin + down.Multiply(row_mid[row]) - right.Multiply(label_x)
                    label(view, row_pt, fam_name, tid, HorizontalTextAlignment.Right, VerticalTextAlignment.Middle)
                    labels[0] += 1
                except Exception as ex:
                    label_errors.append(str(ex))

    err = commit(Transaction(doc, TITLE), work)
    if err:
        forms.alert("Nothing was placed: %s" % err, title=TITLE)
        return

    if placed.Count:
        try:
            uidoc.Selection.SetElementIds(placed)
        except Exception:
            pass
    msg = "Placed %d instance%s of %d famil%s in %s %s." % (
        placed.Count, "" if placed.Count == 1 else "s", len(names), "y" if len(names) == 1 else "ies", cat,
        "at %s spacing" % feet_text(spacing) if gap is None else "avoiding overlap with a %s gap" % feet_text(gap))
    if no_offset:
        msg += "\n%d placed at the level: no Elevation from Level / Offset parameter (%s%s)." % (
            len(no_offset), ", ".join(no_offset[:5]), ", ..." if len(no_offset) > 5 else "")
    if labels[0]:
        msg += "\nAdded %d text label%s." % (labels[0], "" if labels[0] == 1 else "s")
    if tid is None:
        msg += "\nNo labels were added: this project has no text types."
    elif label_errors:
        msg += "\n%d label%s couldn't be added (%s)." % (len(label_errors), "" if len(label_errors) == 1 else "s",
                                                       label_errors[0])
    if skipped:
        shown = skipped[:25]
        more = "\n...and %d more" % (len(skipped) - 25) if len(skipped) > 25 else ""
        forms.alert(msg, sub_msg="Skipped %d:\n%s%s" % (len(skipped), "\n".join(shown), more), title=TITLE)
    else:
        forms.alert(msg, title=TITLE)


def feet_text(ft):
    """4.5 -> 4'-6"."""
    whole = int(ft)
    inches = round((ft - whole) * 12, 2)
    if inches >= 12:
        whole, inches = whole + 1, 0
    return "%d'" % whole if not inches else "%d'-%s\"" % (whole, ("%g" % inches))


if __name__ == "__main__":
    main()
