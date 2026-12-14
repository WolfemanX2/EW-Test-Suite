# -*- coding: utf-8 -*-
# Line Audit script - version v1
# v1 - new: places one detail line of each chosen line style, spaced equally, labeled with the style's name, in a
#      new drafting view or the active view (asked each run). Styles are ticked in a table (Revit's built-in
#      styles hidden unless shown); order is alphabetical or grouped by similarity (color > weight > pattern,
#      a header and a blank row between colors). Spacing and line length are distances on paper.
__title__ = "Line\nAudit v1"
__doc__ = ("Places one detail line of each line style, one under the other and equally spaced, each labeled with "
           "the style's name - to review a template's line styles at a glance.\n\n"
           "Tick the styles to place in the table (Revit's built-in styles such as <Thin Lines> are hidden unless "
           "you show them), choose Alphabetical or Grouped by Similarity (sorted by color, then weight, then "
           "pattern, with a header and a gap between colors), and set the spacing and line length as distances "
           "on paper. Then place them in a new drafting view (named Line Audit) or in the active view, where you "
           "pick the top-left start point. Styles Revit doesn't allow for detail lines (<Room Separation>, "
           "<Sketch> ...) are skipped and listed. One Undo removes everything.")

import clr
clr.AddReference("System.Data")             # needed before System.Data can be imported
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
from System import Boolean, String, Int32
from System.Data import DataTable

from pyrevit import revit, forms
from Autodesk.Revit.DB import (
    XYZ, Line, Plane, SketchPlane, Transaction, TransactionGroup, FilteredElementCollector, View, ViewDrafting,
    ViewFamily, ViewFamilyType, ViewType, ElementTypeGroup, ElementId, TextNote, TextNoteType, TextNoteOptions,
    HorizontalTextAlignment, VerticalTextAlignment
)
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec                      # lib/ew_common.py
import line_styles as ls                    # lib/line_styles.py
import config_store as cs                   # lib/config_store.py

TITLE = "Line Audit"
VIEW_NAME = "Line Audit"
SETTINGS_FILE = "line_audit.json"           # %APPDATA%\pyRevit\EWTestSuite\ - last spacing, length, choices
DEFAULT_SPACING = 0.25 / 12.0               # feet on paper (1/4")
DEFAULT_LENGTH = 2.0 / 12.0                 # feet on paper (2")
LABEL_GAP = 0.125 / 12.0                    # feet on paper between a line's end and its label (1/8")
MAX_PAPER = 2.0                             # feet on paper - anything longer was surely typed in the wrong units
DETAIL_VIEW_TYPES = (ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.AreaPlan, ViewType.EngineeringPlan,
                     ViewType.Section, ViewType.Elevation, ViewType.Detail, ViewType.DraftingView,
                     ViewType.Legend, ViewType.DrawingSheet)
NEEDS_WORK_PLANE = (ViewType.Section, ViewType.Elevation, ViewType.Detail)

doc = revit.doc
uidoc = revit.uidoc


# ---------- Settings ----------
def load_settings():
    try:
        data = cs.read_json(cs.user_file(SETTINGS_FILE), {}) or {}
    except Exception:
        data = {}
    return {
        "spacing": float(data.get("spacing", DEFAULT_SPACING)),
        "length": float(data.get("length", DEFAULT_LENGTH)),
        "show_builtin": bool(data.get("show_builtin", False)),
        "grouped": bool(data.get("grouped", False)),
        "target": data.get("target", "new"),
    }


def save_settings(s):
    try:
        cs.write_json(cs.user_file(SETTINGS_FILE), s)
    except Exception:
        pass            # only remembers the last choices; never stop the tool for it


# ---------- Views ----------
def takes_detail_lines(view):
    try:
        return view is not None and not view.IsTemplate and view.ViewType in DETAIL_VIEW_TYPES
    except Exception:
        return False


def view_scale(view):
    try:
        return max(1, int(view.Scale))
    except Exception:
        return 1        # sheets


def unique_view_name(base):
    taken = set((v.Name or "").lower() for v in FilteredElementCollector(doc).OfClass(View))
    name, i = base, 2
    while name.lower() in taken:
        name = "%s %d" % (base, i)
        i += 1
    return name


def new_drafting_view():
    vft = None
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if t.ViewFamily == ViewFamily.Drafting:
            vft = t
            break
    if vft is None:
        raise Exception("this project has no drafting view type")
    view = ViewDrafting.Create(doc, vft.Id)
    view.Name = unique_view_name(VIEW_NAME)
    return view


def ensure_work_plane(view):
    """Sections and elevations need a work plane to pick a point; give the view one on its own plane (part of the
    tool's Undo). None when done or not needed, otherwise the reason it failed."""
    if view.ViewType not in NEEDS_WORK_PLANE or view.SketchPlane is not None:
        return None

    def work():
        view.SketchPlane = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(view.ViewDirection, view.Origin))
    return ec.commit(Transaction(doc, "Line Audit - work plane"), work)


# ---------- Text ----------
def text_type_id():
    tid = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType)
    if tid is not None and tid != ElementId.InvalidElementId:
        return tid
    tt = FilteredElementCollector(doc).OfClass(TextNoteType).FirstElement()
    return tt.Id if tt is not None else None


def label(view, pt, text, type_id):
    opts = TextNoteOptions(type_id)
    opts.HorizontalAlignment = HorizontalTextAlignment.Left
    try:
        opts.VerticalAlignment = VerticalTextAlignment.Middle
    except Exception:
        pass
    return TextNote.Create(doc, view.Id, pt, text, opts)


# ---------- The style table ----------
WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Line Audit" Width="780" Height="640" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Tick the line styles to place. One detail line of each is placed, one under the other, labeled with the style's name, in the order shown. Hidden built-in styles are never placed."/>
        <DockPanel Grid.Row="1" Margin="0,0,0,6" LastChildFill="False">
            <TextBlock Text="Filter:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
            <TextBox x:Name="filter_box" Width="200" TextChanged="filter_changed" DockPanel.Dock="Left"/>
            <CheckBox x:Name="builtin_box" Content="Show Revit built-in line styles" Margin="14,0,0,0"
                      VerticalAlignment="Center" Checked="builtin_changed" Unchecked="builtin_changed"
                      DockPanel.Dock="Left"/>
        </DockPanel>
        <DataGrid x:Name="grid" Grid.Row="2" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="False"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTemplateColumn Header="Place" Width="50">
                    <DataGridTemplateColumn.CellTemplate>
                        <DataTemplate>
                            <CheckBox HorizontalAlignment="Center" VerticalAlignment="Center"
                                      IsChecked="{Binding Place, UpdateSourceTrigger=PropertyChanged}"/>
                        </DataTemplate>
                    </DataGridTemplateColumn.CellTemplate>
                </DataGridTemplateColumn>
                <DataGridTextColumn Header="Line Style" Binding="{Binding Name}" IsReadOnly="True" Width="2*"/>
                <DataGridTemplateColumn Header="Color" Width="1.2*">
                    <DataGridTemplateColumn.CellTemplate>
                        <DataTemplate>
                            <StackPanel Orientation="Horizontal" VerticalAlignment="Center">
                                <Border Width="22" Height="12" Margin="2,0,6,0" BorderBrush="Gray" BorderThickness="1"
                                        Background="{Binding Swatch}"/>
                                <TextBlock Text="{Binding Color}"/>
                            </StackPanel>
                        </DataTemplate>
                    </DataGridTemplateColumn.CellTemplate>
                </DataGridTemplateColumn>
                <DataGridTextColumn Header="Weight" Binding="{Binding Weight}" IsReadOnly="True" Width="60"/>
                <DataGridTextColumn Header="Pattern" Binding="{Binding Pattern}" IsReadOnly="True" Width="*"/>
                <DataGridTextColumn Header="Built-in" Binding="{Binding BuiltinText}" IsReadOnly="True" Width="60"/>
            </DataGrid.Columns>
        </DataGrid>
        <DockPanel Grid.Row="3" Margin="0,8,0,0" LastChildFill="False">
            <Button Content="Tick All" Width="80" Margin="0,0,8,0" Click="all_click" DockPanel.Dock="Left"/>
            <Button Content="Tick None" Width="80" Margin="0,0,8,0" Click="none_click" DockPanel.Dock="Left"/>
            <Button Content="Tick Selected" Width="90" Click="selected_click" DockPanel.Dock="Left"/>
            <TextBlock x:Name="count_text" VerticalAlignment="Center" DockPanel.Dock="Right"/>
        </DockPanel>
        <Grid Grid.Row="4" Margin="0,10,0,0">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>
            <GroupBox Grid.Column="0" Header="Order" Margin="0,0,6,0">
                <StackPanel Margin="6">
                    <RadioButton x:Name="alpha_radio" Content="Alphabetical" GroupName="order" Margin="0,0,0,4"
                                 Checked="order_changed"/>
                    <RadioButton x:Name="grouped_radio" GroupName="order" Checked="order_changed">
                        <TextBlock TextWrapping="Wrap" Text="Grouped by Similarity (color, then weight, then pattern)"/>
                    </RadioButton>
                </StackPanel>
            </GroupBox>
            <GroupBox Grid.Column="1" Header="Distances on paper" Margin="0,0,6,0">
                <Grid Margin="6">
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="Auto"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="Spacing:" VerticalAlignment="Center" Margin="0,0,6,4"/>
                    <TextBox x:Name="spacing_box" Grid.Row="0" Grid.Column="1" Margin="0,0,0,4"/>
                    <TextBlock Grid.Row="1" Text="Line length:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                    <TextBox x:Name="length_box" Grid.Row="1" Grid.Column="1"/>
                </Grid>
            </GroupBox>
            <GroupBox Grid.Column="2" Header="Place in">
                <StackPanel Margin="6">
                    <RadioButton x:Name="new_radio" Content="New drafting view" GroupName="target" Margin="0,0,0,4"/>
                    <RadioButton x:Name="active_radio" GroupName="target">
                        <TextBlock x:Name="active_text" TextWrapping="Wrap" Text="Active view"/>
                    </RadioButton>
                </StackPanel>
            </GroupBox>
        </Grid>
        <DockPanel Grid.Row="5" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button x:Name="place_btn" Content="Place" Width="80" Margin="0,0,8,0" IsDefault="True"
                    Click="place_click" DockPanel.Dock="Right"/>
        </DockPanel>
    </Grid>
</Window>
"""


def _swatch(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


class LineAuditWindow(forms.WPFWindow):
    """.result = (ticked LineStyles, grouped, spacing, length, target 'new' / 'active') after Place, else None."""
    def __init__(self, styles, settings, active_view):
        self.table = None                           # events fire while the XAML loads
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.result = None
        self.styles = styles

        alpha = sorted(range(len(styles)), key=lambda i: ls.alpha_order(styles[i]))
        similar = sorted(range(len(styles)), key=lambda i: ls.similarity_order(styles[i]))
        alpha_pos = dict((i, n) for n, i in enumerate(alpha))
        similar_pos = dict((i, n) for n, i in enumerate(similar))

        table = DataTable("styles")
        for col, typ in (("Place", Boolean), ("Index", Int32), ("Name", String), ("Swatch", String),
                         ("Color", String), ("Weight", Int32), ("Pattern", String), ("Builtin", Boolean),
                         ("BuiltinText", String), ("AlphaOrder", Int32), ("GroupOrder", Int32)):
            table.Columns.Add(col, clr.GetClrType(typ))
        for i, s in enumerate(styles):
            table.Rows.Add(True, i, s.name, _swatch(s.rgb), ls.color_name(s.rgb), s.weight, s.pattern,
                           s.builtin, "Yes" if s.builtin else "No", alpha_pos[i], similar_pos[i])
        self.table = table
        self.view = table.DefaultView
        self.grid.ItemsSource = self.view
        table.ColumnChanged += self._ticked_changed

        self.spacing_box.Text = ec.format_length(doc, settings["spacing"])
        self.length_box.Text = ec.format_length(doc, settings["length"])
        self.builtin_box.IsChecked = settings["show_builtin"]
        if settings["grouped"]:
            self.grouped_radio.IsChecked = True
        else:
            self.alpha_radio.IsChecked = True

        self.active_ok = takes_detail_lines(active_view)
        if self.active_ok:
            self.active_text.Text = "Active view (%s) - pick the start point" % active_view.Name
        else:
            self.active_text.Text = "Active view (this view can't take detail lines)"
            self.active_radio.IsEnabled = False
        if settings["target"] == "active" and self.active_ok:
            self.active_radio.IsChecked = True
        else:
            self.new_radio.IsChecked = True
        self._refresh()

    # --- filtering, order, counts ---
    def _refresh(self):
        if self.table is None:
            return
        parts = []
        if not self.builtin_box.IsChecked:
            parts.append("Builtin = false")
        text = (self.filter_box.Text or "").strip()
        if text:
            parts.append("Name LIKE '%%%s%%'" % ec.like_text(text))
        self.view.RowFilter = " AND ".join(parts)
        self.view.Sort = "GroupOrder ASC" if self.grouped_radio.IsChecked else "AlphaOrder ASC"
        self._update_count()

    def _picked_rows(self):
        show_builtin = bool(self.builtin_box.IsChecked)
        return [r for r in self.table.Rows if bool(r["Place"]) and (show_builtin or not bool(r["Builtin"]))]

    def _update_count(self):
        n = len(self._picked_rows())
        self.count_text.Text = "%d line style%s ticked" % (n, "" if n == 1 else "s")
        self.place_btn.IsEnabled = n > 0

    def _ticked_changed(self, sender, args):
        if args.Column.ColumnName == "Place":
            self._update_count()

    def filter_changed(self, sender, args):
        self._refresh()

    def builtin_changed(self, sender, args):
        self._refresh()

    def order_changed(self, sender, args):
        self._refresh()

    # --- ticking (acts on the rows shown) ---
    def _tick_shown(self, value):
        for item in list(self.view):
            item.Row["Place"] = value

    def all_click(self, sender, args):
        self._tick_shown(True)

    def none_click(self, sender, args):
        self._tick_shown(False)

    def selected_click(self, sender, args):
        """Ticks the highlighted rows and unticks the other rows shown."""
        chosen = set(int(item.Row["Index"]) for item in self.grid.SelectedItems)
        for item in list(self.view):
            item.Row["Place"] = int(item.Row["Index"]) in chosen

    # --- finishing ---
    def _distance(self, box, label):
        value = ec.parse_length(doc, box.Text)
        if value is None or value <= 0:
            raise ValueError("Couldn't read the %s '%s'. Type a distance on paper, e.g. 1/4\" or 6mm." %
                             (label, box.Text))
        if value > MAX_PAPER:
            raise ValueError("The %s '%s' is over %s on paper - did you mean inches (add \")?" %
                             (label, box.Text, ec.format_length(doc, MAX_PAPER)))
        return value

    def place_click(self, sender, args):
        try:
            spacing = self._distance(self.spacing_box, "spacing")
            length = self._distance(self.length_box, "line length")
        except ValueError as ex:
            ec.alert(str(ex), title=TITLE)
            return
        picked = [self.styles[int(r["Index"])] for r in self._picked_rows()]
        if not picked:
            ec.alert("Tick at least one line style.", title=TITLE)
            return
        target = "active" if (self.active_radio.IsChecked and self.active_ok) else "new"
        self.result = (picked, bool(self.grouped_radio.IsChecked), spacing, length, target)
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


# ---------- Placing ----------
def place(view, origin, styles, grouped, spacing, length):
    """Draws the lines and labels in view from origin (top-left). Returns ([placed], [skipped]) LineStyles.
    Runs inside a transaction."""
    scale = view_scale(view)
    right, up = view.RightDirection, view.UpDirection
    if view.ViewType == ViewType.DraftingView or view.ViewType == ViewType.DrawingSheet:
        right, up = XYZ.BasisX, XYZ.BasisY
    step, run, gap = spacing * scale, length * scale, LABEL_GAP * scale
    type_id = text_type_id()

    # which styles Revit allows for a detail line in this view (not <Room Separation>, <Sketch> ...)
    probe = doc.Create.NewDetailCurve(view, Line.CreateBound(origin, origin + right.Multiply(run)))
    allowed = set(ec.eid_int(i) for i in probe.GetLineStyleIds())
    doc.Delete(probe.Id)
    ok = [s for s in styles if s.gs_id is not None and s.gs_id in allowed]
    skipped = [s for s in styles if s not in ok]

    for kind, payload, offset in ls.layout(ok, grouped, step):
        start = origin - up.Multiply(offset)
        if kind == "header":
            if type_id is not None:
                label(view, start, payload, type_id)
            continue
        curve = doc.Create.NewDetailCurve(view, Line.CreateBound(start, start + right.Multiply(run)))
        curve.LineStyle = doc.GetElement(ec.element_id(payload.gs_id))
        if type_id is not None:
            label(view, start + right.Multiply(run + gap), payload.name, type_id)
    return ok, skipped


def pick_start(view):
    """The top-left start point picked in the active view; None if cancelled. Raises if Revit can't pick there."""
    try:
        return uidoc.Selection.PickPoint(ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
                                         ObjectSnapTypes.Nearest,
                                         "Line Audit: pick the top-left start point for the lines")
    except OperationCanceledException:
        return None


def summary(view, placed, skipped):
    msg = "Placed %d line style%s in '%s'." % (len(placed), "" if len(placed) == 1 else "s", view.Name)
    if skipped:
        names = [s.name for s in sorted(skipped, key=ls.alpha_order)]
        shown = names[:15]
        more = "\n...and %d more" % (len(names) - 15) if len(names) > 15 else ""
        msg += ("\n\nSkipped %d style(s) Revit doesn't allow for detail lines:\n%s%s" %
                (len(skipped), "\n".join(shown), more))
    return msg


def main():
    styles = ls.read_styles(doc)
    if not styles:
        ec.alert("This project has no line styles.", title=TITLE)
        return
    settings = load_settings()
    active = doc.ActiveView
    window = LineAuditWindow(styles, settings, active)
    window.ShowDialog()
    if window.result is None:
        return
    picked, grouped, spacing, length, target = window.result
    settings.update({"spacing": spacing, "length": length, "grouped": grouped, "target": target,
                     "show_builtin": bool(window.builtin_box.IsChecked)})
    save_settings(settings)

    tg = TransactionGroup(doc, TITLE)
    tg.Start()
    try:
        holder = {}
        if target == "new":
            def work():
                view = new_drafting_view()
                holder["view"] = view
                holder["result"] = place(view, XYZ.Zero, picked, grouped, spacing, length)
        else:
            view = active
            ensure_work_plane(view)             # if it fails, picking says why
            try:
                origin = pick_start(view)
            except Exception as ex:
                tg.RollBack()
                ec.alert("Couldn't pick a point in '%s':\n%s" % (view.Name, ex), title=TITLE)
                return
            if origin is None:
                tg.RollBack()
                return
            holder["view"] = view

            def work():
                holder["result"] = place(view, origin, picked, grouped, spacing, length)
        err = ec.commit(Transaction(doc, TITLE), work)
        if err:
            tg.RollBack()
            ec.alert("Nothing was placed: %s" % err, title=TITLE)
            return
        tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise

    view = holder["view"]
    placed, skipped = holder["result"]
    if target == "new":
        try:
            uidoc.ActiveView = view
        except Exception:
            pass
    ec.alert(summary(view, placed, skipped), title=TITLE)


main()
