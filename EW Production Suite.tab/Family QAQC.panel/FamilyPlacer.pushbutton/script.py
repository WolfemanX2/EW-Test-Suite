# -*- coding: utf-8 -*-
# Family Placer script - version v10
# v10 - fix: "cannot import name Keyboard" on start (lib/ew_common.py now loads WPF's PresentationCore itself)
# v8 - fix: "No module named Data" on start - System.Data is now referenced before it is imported
# v7 - families are picked in a table (tick box, Family Name, Instances Placed) instead of a list; click a column
#      header to sort, and the grid rows follow the table's order. Replaces v6's sort question
# v6 - works in legend and drafting views as well as plans; categories (and families) that can't be placed in the
#      active view are left out of the lists. Model families go into legends as legend components (copied from
#      one already in the project). Families can be sorted by name or by instances placed in the project
#      (legends included); the grid rows follow the same order
# v5 - spacing choice: "Set Distance" (fixed spacing, as before) or "Avoid Overlap" (each column as wide as its
#      widest element and each row as tall as its tallest, plus a gap the user sets, measured from the placed
#      elements' sizes in the view)
# v4 - loaded families by category now come from lib/family_qaqc.py (shared with Family Audit)
# v3 - model families placed 5.5 ft above the level; type name labels removed (family names only)
# v2 - text labels: family name to the left of each row, type name above each instance
__title__ = "Family\nPlacer v10"
__doc__ = ("Places one of every loaded type of a chosen category in a grid, like a table: each row is a family "
           "and each column is one of that family's types. Pick the category, then the families to include from a table that shows the instances placed in the project (legends included) and sorts by clicking a column header - rows are placed in the table's order. Then the "
           "spacing - a set distance (6 ft by default) or Avoid Overlap, which sizes each column and row to the "
           "placed elements plus a gap (1 ft by default) - and the top-left corner of the grid in the active plan, legend or drafting view. Only categories that can be placed in that view are listed: plans take model and annotation families, drafting views take detail items and annotation families, and legends take those plus model families as legend components (needs one legend component already in the project). Model families are placed 5.5 ft above the level. Each row is labeled with its family name, using the project's default text type. Families that need a "
           "host (wall, ceiling, etc.) or a curve are skipped and listed at the end.")

import re
import ew_common as ec      # popups that confirm before cancelling (lib/ew_common.py)
from pyrevit import revit, forms
from Autodesk.Revit.DB import (
    XYZ, FilteredElementCollector, FamilySymbol, FamilyPlacementType, ViewPlan,
    Transaction, SubTransaction, ElementTransformUtils, LocationPoint, ViewType, BuiltInCategory, Transform,
    CopyPasteOptions, ElementId, BuiltInParameter, ElementTypeGroup, TextNote, TextNoteType, TextNoteOptions,
    HorizontalTextAlignment, VerticalTextAlignment
)
from Autodesk.Revit.DB.Structure import StructuralType
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List
import clr
clr.AddReference("System.Data")          # needed before System.Data can be imported
from System import Boolean, String, Int32
from System.Data import DataTable
from ew_common import type_name, commit     # shared helpers (lib/ew_common.py)
from ew_common import eid_int
from family_qaqc import natural, loaded_by_category, instance_counts     # lib/family_qaqc.py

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
FAMILY_TABLE_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Family Placer" Width="560" Height="520" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Tick the families to place. Instances Placed counts every instance in the project, legends included. Click a column header to sort: the grid's rows are placed in the order shown."/>
        <DataGrid x:Name="grid" Grid.Row="1" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTemplateColumn Header="Place" SortMemberPath="Place" Width="50">
                    <DataGridTemplateColumn.CellTemplate>
                        <DataTemplate>
                            <CheckBox HorizontalAlignment="Center" VerticalAlignment="Center"
                                      IsChecked="{Binding Place, UpdateSourceTrigger=PropertyChanged}"/>
                        </DataTemplate>
                    </DataGridTemplateColumn.CellTemplate>
                </DataGridTemplateColumn>
                <DataGridTextColumn Header="Family Name" Binding="{Binding Family}" IsReadOnly="True" Width="*"/>
                <DataGridTextColumn Header="Instances Placed" Binding="{Binding Placed}" IsReadOnly="True"
                                    Width="110"/>
            </DataGrid.Columns>
        </DataGrid>
        <DockPanel Grid.Row="2" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Tick All" Width="80" Margin="0,0,8,0" Click="all_click" DockPanel.Dock="Left"/>
            <Button Content="Tick None" Width="80" Margin="0,0,8,0" Click="none_click" DockPanel.Dock="Left"/>
            <Button Content="Tick Selected" Width="90" Click="selected_click" DockPanel.Dock="Left"/>
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button Content="Next" Width="80" Margin="0,0,8,0" IsDefault="True" Click="next_click"
                    DockPanel.Dock="Right"/>
        </DockPanel>
    </Grid>
</Window>
"""


class FamilyTable(forms.WPFWindow):
    """The families of a category in a table: tick box, Family Name, Instances Placed. Sortable by any column.
    .result is the ticked family names in the order shown when Next was clicked, or None if cancelled."""
    def __init__(self, title, rows):
        forms.WPFWindow.__init__(self, FAMILY_TABLE_XAML, literal_string=True)
        self.Title = title
        table = DataTable()
        table.Columns.Add("Place", Boolean)
        table.Columns.Add("Family", String)
        table.Columns.Add("Placed", Int32)
        for name, placed in rows:
            table.Rows.Add(True, name, placed)
        self.table = table
        self.grid.ItemsSource = table.DefaultView
        self.result = None

    def _tick(self, rows, value):
        for row in rows:
            row["Place"] = value

    def all_click(self, sender, args):
        self._tick(self.table.Rows, True)

    def none_click(self, sender, args):
        self._tick(self.table.Rows, False)

    def selected_click(self, sender, args):
        """Ticks the highlighted rows and unticks the rest."""
        chosen = set(self.table.Rows.IndexOf(item.Row) for item in self.grid.SelectedItems)
        for i in range(self.table.Rows.Count):
            self.table.Rows[i]["Place"] = i in chosen

    def next_click(self, sender, args):
        picked = [u"%s" % item["Family"] for item in self.grid.Items if bool(item["Place"])]
        if not picked:
            forms.alert("Tick at least one family.", title=TITLE)
            return
        self.result = picked
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


def pick_families(cat, names, placed_count):
    """The ticked families, in the table's order. None if cancelled."""
    def show():
        window = FamilyTable(TITLE + " - Families in " + cat, [(n, placed_count(n)) for n in names])
        window.ShowDialog()
        return window.result
    return ec.until_answered(show, TITLE)       # closing the table asks before cancelling the tool


# ---------- What the active view can take ----------
def view_kind(view):
    """'plan', 'legend' or 'drafting'; None for any other view."""
    if view.ViewType == ViewType.Legend:
        return "legend"
    if view.ViewType == ViewType.DraftingView:
        return "drafting"
    if isinstance(view, ViewPlan) and view.GenLevel is not None:
        return "plan"
    return None


def legend_seed():
    """A legend component anywhere in the project, to copy for model families in a legend. None if there is none
    (Revit's API can't create one from scratch)."""
    return FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_LegendComponents) \
        .WhereElementIsNotElementType().FirstElement()


def can_place(fam, kind, seed):
    """True if the family can be placed in this kind of view."""
    try:
        pt = fam.FamilyPlacementType
    except Exception:
        return False
    if pt == FamilyPlacementType.ViewBased:                 # detail items, generic annotations, symbols
        return True
    if kind == "plan":
        return pt in PLAIN or pt == FamilyPlacementType.WorkPlaneBased
    if kind == "legend":                                    # model families as legend components
        return seed is not None and (pt in PLAIN or pt in (FamilyPlacementType.WorkPlaneBased,
                                                             FamilyPlacementType.OneLevelBasedHosted))
    return False


def placeable(kind, seed):
    """{category: {family: [FamilySymbol]}} of what can be placed in this kind of view."""
    out = {}
    for cat, fams in loaded_by_category(doc).items():
        keep = dict((n, syms) for n, syms in fams.items() if syms and can_place(syms[0].Family, kind, seed))
        if keep:
            out[cat] = keep
    return out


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
        text = ec.ask_string(default=text, prompt=prompt, title=TITLE, tool=TITLE)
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
def extents(inst, base, view, right, down):
    """(left, right, top, bottom) of an element around its base point, measured along the view's right and
    down directions (feet; left and top are negative or zero). All zeros if Revit gives no box."""
    box = None
    for v in (view, None):
        try:
            box = inst.get_BoundingBox(v)
        except Exception:
            box = None
        if box is not None:
            break
    if box is None:
        return 0.0, 0.0, 0.0, 0.0
    lo, hi, tf = box.Min, box.Max, box.Transform
    xs, ys = [], []
    for x in (lo.X, hi.X):
        for y in (lo.Y, hi.Y):
            for z in (lo.Z, hi.Z):
                c = tf.OfPoint(XYZ(x, y, z)) - base
                xs.append(c.DotProduct(right))
                ys.append(c.DotProduct(down))
    return min(xs), max(xs), min(ys), max(ys)


def fit_grid(cells, rows, cols, origin, view, right, down, gap):
    """Moves the placed elements ({(row, col): (element, base point)}) so no two overlap: each column is as wide as its widest
    element and each row as tall as its tallest, with gap between them; elements sit at the top-left of their cell.
    Returns the distance from the grid's top to each row's middle, for the row labels."""
    size = dict((key, extents(inst, base, view, right, down)) for key, (inst, base) in cells.items())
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
    for (r, c), (inst, now) in cells.items():
        left, _, top, _ = size[(r, c)]
        # where the insertion point goes, in the grid's (right, down) terms, against where it is now
        want_x, want_y = col_start[c] - left, row_start[r] - top
        have_x = (now - origin).DotProduct(right)
        have_y = (now - origin).DotProduct(down)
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


def place_legend_component(symbol, pt, view, seed):
    """A legend component showing symbol, centred on pt: a copy of seed (any legend component) switched to the
    symbol. Raises with the reason if Revit won't show that type as a legend component."""
    ids = List[ElementId]()
    ids.Add(seed.Id)
    new = ElementTransformUtils.CopyElements(doc.GetElement(seed.OwnerViewId), ids, view, Transform.Identity,
                                             CopyPasteOptions())
    comp = doc.GetElement(list(new)[0])
    p = comp.get_Parameter(BuiltInParameter.LEGEND_COMPONENT)
    if p is None or not p.Set(symbol.Id):
        raise Exception("can't be shown as a legend component")
    doc.Regenerate()
    box = comp.get_BoundingBox(view)
    if box is not None:
        mid = (box.Min + box.Max).Multiply(0.5)
        ElementTransformUtils.MoveElement(doc, comp.Id, XYZ(pt.X - mid.X, pt.Y - mid.Y, 0))
    return comp


def place(symbol, pt, level, level_ref, view, kind_of_view, seed):
    """Places one instance of symbol at pt. Returns the new element; raises with the reason if it can't."""
    kind = symbol.Family.FamilyPlacementType
    if kind == FamilyPlacementType.ViewBased:               # detail items and generic annotations
        return doc.Create.NewFamilyInstance(pt, symbol, view)
    if kind_of_view == "legend":
        return place_legend_component(symbol, pt, view, seed)
    if kind_of_view != "plan":
        raise Exception("can't be placed in this view")
    if kind in PLAIN:
        return doc.Create.NewFamilyInstance(pt, symbol, level, StructuralType.NonStructural)
    if kind == FamilyPlacementType.WorkPlaneBased:          # work plane and face based: on the level's plane
        try:
            return doc.Create.NewFamilyInstance(level_ref, pt, XYZ.BasisX, symbol)
        except Exception:
            return doc.Create.NewFamilyInstance(pt, symbol, level, StructuralType.NonStructural)
    if kind == FamilyPlacementType.OneLevelBasedHosted:
        raise Exception("needs a host (wall, ceiling, floor...)")
    raise Exception("placement type %s isn't supported" % kind)


def main():
    view = doc.ActiveView
    kind = view_kind(view)
    if kind is None:
        forms.alert("Open a plan (tied to a level), legend or drafting view first.", title=TITLE)
        return
    level = view.GenLevel if kind == "plan" else None
    seed = legend_seed() if kind == "legend" else None

    cats = placeable(kind, seed)
    if not cats:
        msg = "No loaded families can be placed in this %s view." % kind
        if kind == "legend":
            msg += ("\nTo place model families in a legend, add one legend component to any legend first "
                    "(Annotate > Component > Legend Component).")
        forms.alert(msg, title=TITLE)
        return
    cat = ec.select_from_list(sorted(cats, key=natural), title=TITLE + " - Category",
                                    button_name="Next", multiselect=False, tool=TITLE)
    if not cat:
        return

    fams = cats[cat]
    counts = instance_counts(doc, list(fams.values())[0][0].Category.Id)

    def placed_count(name):
        return sum(counts.get(eid_int(s.Id), [0, 0])[0] for s in fams[name])

    names = sorted(fams, key=natural)
    if len(names) > 1:
        names = pick_families(cat, names, placed_count)
        if not names:
            return

    mode = ec.choose([SET_DISTANCE, AVOID_OVERLAP], message="Spacing:", tool=TITLE)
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

    z = level.ProjectElevation if level is not None else corner.Z
    origin = XYZ(corner.X, corner.Y, z)
    right = XYZ(view.RightDirection.X, view.RightDirection.Y, 0).Normalize()       # columns: types
    down = XYZ(-view.UpDirection.X, -view.UpDirection.Y, 0).Normalize()            # rows: families
    try:
        level_ref = level.GetPlaneReference() if level is not None else None
    except Exception:
        level_ref = None

    placed = List[ElementId]()
    skipped = []
    labels = [0]
    label_errors = []
    tid = text_type_id()
    no_offset = []
    cells = {}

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
                    inst = place(sym, pt, level, level_ref, view, kind, seed)
                    if kind == "plan" and sym.Family.FamilyPlacementType != FamilyPlacementType.ViewBased \
                            and not set_offset(inst, OFFSET):
                        no_offset.append("%s : %s" % (fam_name, type_name(sym)))
                    st.Commit()
                    placed.Add(inst.Id)
                    cells[(row, col)] = (inst, pt)
                except Exception as ex:
                    st.RollBack()
                    skipped.append("%s : %s - %s" % (fam_name, type_name(sym), ex))
                    continue
        row_mid = [row * spacing for row in range(len(names))]
        label_x = spacing * 0.6
        if gap is not None and cells:
            doc.Regenerate()
            row_mid = fit_grid(cells, len(names), max(len(fams[n]) for n in names), origin, view,
                               right, down, gap)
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
