# -*- coding: utf-8 -*-
# Line Audit script - version v15
# v15 - merge, delete, duplicate and edit of several styles, and placing the lines, run 10 elements per transaction
#      under a progress bar (still one change); cancelling from a bar undoes that change and the window stays open
# v14 - the color picker is now the shared one in lib/ew_common.py (also used by Text Style Audit); no change in use
# v13 - cancel check reads "Cancel Line Audit?" (Yes, Cancel / No, Continue)
# v12 - Delete Selected on the Line Patterns tab skips the 'what should use instead' question when no line style or
#       object style uses the patterns being deleted (as the styles tab already does for styles with no lines)
# v11 - Line Patterns tab: filter box, Show Revit built-in line patterns toggle, and New Pattern / Duplicate / Edit /
#       Delete / Merge Selected like the styles tab. The pattern editor sets the name and the dashes, dots and
#       spaces (lengths on paper) with a preview. Deleting or merging switches everything using those patterns
#       (line styles and object styles) to the pattern kept
# v10 - the table has two tabs: Line Styles (as before) and Line Patterns (every pattern with a preview, its dashes
#       and spaces, and how many line styles use it; sortable by header). Built-in styles and patterns have light
#       gray rows
# v9 - Duplicate Selected: one highlighted style opens the style editor filled in from it (name '<name> Copy',
#      everything editable); several are copied as they are, each named '<name> Copy' (numbered if taken)
# v8 - sort by clicking a column header (click again to reverse) instead of the Order buttons; lines are placed in
#      the order shown. Sorting by Color sorts by color, then weight, then pattern and places a header and a gap
#      between colors (the old Grouped by Similarity). The last sort is remembered
# v7 - sub-menus (Merge Selected's look list and name prompt, the style editor, Delete Selected's list) close
#      straight back to the table without a confirm question; only closing the table / the start-point pick ask
# v6 - cancel questions use the shared wording (ew_common v15): Cancel the Tool / Go Back for closing the table or
#      the start-point pick, Cancel the <Merge / Edit / ...> / Go Back for prompts opened from the table
# v5 - edit line styles in the table: New Style, Edit Selected (name, color, weight, pattern - several at once
#      changes only what you set; double-click a row too) and Delete Selected (their lines move to a style you
#      pick). Buttons are now Place / Save and Close / Close: table changes (edits, merges, deletes) stay pending
#      until Place or Save and Close keeps them; Close (or Esc / X) undoes them after confirming
# v4 - cancel check: the Cancel button now asks to confirm cancelling the tool too (as Esc and the window's X do),
#      and cancelling Merge Selected's look list or name prompt asks to confirm cancelling the merge
# v3 - fix: "cannot import name Key" on start - Esc is now checked by the key's name, no import needed
# v2 - Merge Selected: the line styles highlighted in the table are merged into one (lines moved onto it, the
#      rest deleted), named '<Color> - <Weight> - <Pattern>' unless another name is typed; when their looks differ,
#      you pick which style's color / weight / pattern is kept. New Lines column (lines using each style). Esc or
#      closing the table asks to confirm cancelling the tool.
# v1 - new: places one detail line of each chosen line style, spaced equally, labeled with the style's name, in a
#      new drafting view or the active view (asked each run). Styles are ticked in a table (Revit's built-in
#      styles hidden unless shown); order is alphabetical or grouped by similarity (color > weight > pattern,
#      a header and a blank row between colors). Spacing and line length are distances on paper.
__title__ = "Line\nAudit v15"
__doc__ = ("Places one detail line of each line style, one under the other and equally spaced, each labeled with "
           "the style's name - to review a template's line styles at a glance.\n\n"
           "Tick the styles to place in the table (Revit's built-in styles such as <Thin Lines> are hidden unless "
           "you show them) and click a column header to sort it: lines are placed in the order shown. Sorting by "
           "Color sorts by color, then weight, then pattern, with a header and a gap between colors. Set the "
           "spacing and line length as distances on paper. Then place them in a new drafting view (named Line Audit) or in the active view, where you "
           "pick the top-left start point. Styles Revit doesn't allow for detail lines (<Room Separation>, "
           "<Sketch> ...) are skipped and listed. One Undo removes everything.\n\n"
           "Merge Selected (in the table) combines the highlighted line styles into one: their lines move onto "
           "it and the others are deleted. It is named <Color> - <Weight> - <Pattern> unless you type another "
           "name; if their looks differ you choose which one to keep.\n\n"
           "New Style, Duplicate Selected, Edit Selected (or double-click a row) and Delete Selected create, "
           "copy, rename, recolor, "
           "reweight, repattern and delete line styles; a deleted style's lines move to a style you pick.\n\n"
           "The Line Patterns tab lists every line pattern with a preview and how many styles use it, with the "
           "same New / Duplicate / Edit / Delete / Merge buttons; deleting or merging patterns switches the line "
           "styles and object styles using them to the pattern kept. Built-in styles and patterns have gray rows.\n\n"
           "Changes made in the table are kept only by Place (keeps them and places the lines) or Save and Close; "
           "Close undoes them. Everything the tool did is one Undo.")

import clr
clr.AddReference("System.Data")             # needed before System.Data can be imported
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")
from System import Boolean, String, Int32
from System.Data import DataTable
from System.Windows.Media import SolidColorBrush, Color as MediaColor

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
import line_patterns as lpat                # lib/line_patterns.py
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
        "show_builtin_patterns": bool(data.get("show_builtin_patterns", False)),
        "sort_column": data.get("sort_column", "Line Style"),
        "sort_desc": bool(data.get("sort_desc", False)),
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
        Title="Line Audit" Width="860" Height="720" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Window.Resources>
        <Style x:Key="BuiltinRow" TargetType="DataGridRow">
            <Style.Triggers>
                <DataTrigger Binding="{Binding Builtin}" Value="True">
                    <Setter Property="Background" Value="#E6E6E6"/>
                </DataTrigger>
            </Style.Triggers>
        </Style>
    </Window.Resources>
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Tick the line styles to place. One detail line of each is placed, one under the other, labeled with the style's name, in the order shown - click a column header to sort (Color groups by color, then weight, then pattern). Hidden built-in styles are never placed. To change styles, highlight rows (Ctrl / Shift + click) and use the Line Styles buttons; double-click a row to edit it. Changes are kept only by Place or Save and Close - Close undoes them. Gray rows are Revit's built-in styles and patterns."/>
        <TabControl Grid.Row="1">
        <TabItem Header="Line Styles">
        <Grid Margin="6">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <DockPanel Grid.Row="0" Margin="0,0,0,6" LastChildFill="False">
            <TextBlock Text="Filter:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
            <TextBox x:Name="filter_box" Width="200" TextChanged="filter_changed" DockPanel.Dock="Left"/>
            <CheckBox x:Name="builtin_box" Content="Show Revit built-in line styles" Margin="14,0,0,0"
                      VerticalAlignment="Center" Checked="builtin_changed" Unchecked="builtin_changed"
                      DockPanel.Dock="Left"/>
        </DockPanel>
        <DataGrid x:Name="grid" Grid.Row="1" AutoGenerateColumns="False" MouseDoubleClick="grid_double_click"
                  RowStyle="{StaticResource BuiltinRow}"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True" Sorting="grid_sorting"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTemplateColumn Header="Place" Width="50" SortMemberPath="Place">
                    <DataGridTemplateColumn.CellTemplate>
                        <DataTemplate>
                            <CheckBox HorizontalAlignment="Center" VerticalAlignment="Center"
                                      IsChecked="{Binding Place, UpdateSourceTrigger=PropertyChanged}"/>
                        </DataTemplate>
                    </DataGridTemplateColumn.CellTemplate>
                </DataGridTemplateColumn>
                <DataGridTextColumn Header="Line Style" Binding="{Binding Name}" IsReadOnly="True" Width="2*"/>
                <DataGridTemplateColumn Header="Color" Width="1.2*" SortMemberPath="GroupOrder">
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
                <DataGridTextColumn Header="Lines" Binding="{Binding Lines}" IsReadOnly="True" Width="55"/>
                <DataGridTextColumn Header="Built-in" Binding="{Binding BuiltinText}" IsReadOnly="True" Width="60"/>
            </DataGrid.Columns>
        </DataGrid>
        <StackPanel Grid.Row="2" Margin="0,8,0,0">
            <DockPanel LastChildFill="False">
                <Button Content="Tick All" Width="80" Margin="0,0,8,0" Click="all_click" DockPanel.Dock="Left"/>
                <Button Content="Tick None" Width="80" Margin="0,0,8,0" Click="none_click" DockPanel.Dock="Left"/>
                <Button Content="Tick Selected" Width="90" Click="selected_click" DockPanel.Dock="Left"/>
                <TextBlock x:Name="count_text" VerticalAlignment="Center" DockPanel.Dock="Right"/>
            </DockPanel>
            <DockPanel LastChildFill="False" Margin="0,6,0,0">
                <TextBlock Text="Line Styles:" VerticalAlignment="Center" Margin="0,0,8,0" DockPanel.Dock="Left"/>
                <Button Content="New Style" Width="90" Margin="0,0,8,0" Click="new_click" DockPanel.Dock="Left"/>
                <Button Content="Duplicate Selected" Width="125" Margin="0,0,8,0" Click="duplicate_click"
                        DockPanel.Dock="Left" ToolTip="Copy the highlighted styles (one: edit the copy before it is made)"/>
                <Button Content="Edit Selected" Width="100" Margin="0,0,8,0" Click="edit_click" DockPanel.Dock="Left"
                        ToolTip="Rename or change the color, weight or pattern of the highlighted styles"/>
                <Button Content="Delete Selected" Width="110" Margin="0,0,8,0" Click="delete_click"
                        DockPanel.Dock="Left" ToolTip="Delete the highlighted styles (their lines move to a style you pick)"/>
                <Button Content="Merge Selected" Width="110" Click="merge_click" DockPanel.Dock="Left"
                        ToolTip="Merge the line styles highlighted in the table into one style"/>
                <TextBlock x:Name="changes_text" VerticalAlignment="Center" DockPanel.Dock="Right"/>
            </DockPanel>
        </StackPanel>
        </Grid>
        </TabItem>
        <TabItem Header="Line Patterns">
        <Grid Margin="6">
            <Grid.RowDefinitions>
                <RowDefinition Height="Auto"/>
                <RowDefinition Height="*"/>
                <RowDefinition Height="Auto"/>
            </Grid.RowDefinitions>
            <DockPanel Grid.Row="0" Margin="0,0,0,6" LastChildFill="False">
                <TextBlock Text="Filter:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
                <TextBox x:Name="pattern_filter_box" Width="200" TextChanged="pattern_filter_changed"
                         DockPanel.Dock="Left"/>
                <CheckBox x:Name="pattern_builtin_box" Content="Show Revit built-in line patterns" Margin="14,0,0,0"
                          VerticalAlignment="Center" Checked="pattern_filter_changed"
                          Unchecked="pattern_filter_changed" DockPanel.Dock="Left"/>
                <TextBlock Text="Segment lengths are on paper. Click a column header to sort." VerticalAlignment="Center"
                           Foreground="Gray" DockPanel.Dock="Right"/>
            </DockPanel>
            <DataGrid x:Name="pattern_grid" Grid.Row="1" AutoGenerateColumns="False" IsReadOnly="True"
                      RowStyle="{StaticResource BuiltinRow}" MouseDoubleClick="pattern_double_click"
                      CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                      SelectionMode="Extended" SelectionUnit="FullRow"
                      GridLinesVisibility="All" HeadersVisibility="Column">
                <DataGrid.Columns>
                    <DataGridTextColumn Header="Line Pattern" Binding="{Binding Name}" Width="1.5*"/>
                    <DataGridTemplateColumn Header="Preview" Width="150" CanUserSort="False">
                        <DataGridTemplateColumn.CellTemplate>
                            <DataTemplate>
                                <Line X1="4" Y1="8" X2="140" Y2="8" Height="16" Stroke="Black" StrokeThickness="2"
                                      StrokeDashArray="{Binding Dashes}"/>
                            </DataTemplate>
                        </DataGridTemplateColumn.CellTemplate>
                    </DataGridTemplateColumn>
                    <DataGridTextColumn Header="Segments" Binding="{Binding Segments}" Width="2*"/>
                    <DataGridTextColumn Header="Line Styles" Binding="{Binding Used}" Width="80"/>
                    <DataGridTextColumn Header="Built-in" Binding="{Binding BuiltinText}" Width="60"/>
                </DataGrid.Columns>
            </DataGrid>
            <DockPanel Grid.Row="2" LastChildFill="False" Margin="0,8,0,0">
                <TextBlock Text="Line Patterns:" VerticalAlignment="Center" Margin="0,0,8,0" DockPanel.Dock="Left"/>
                <Button Content="New Pattern" Width="90" Margin="0,0,8,0" Click="pattern_new_click" DockPanel.Dock="Left"/>
                <Button Content="Duplicate Selected" Width="125" Margin="0,0,8,0" Click="pattern_duplicate_click"
                        DockPanel.Dock="Left" ToolTip="Copy the highlighted patterns (one: edit the copy before it is made)"/>
                <Button Content="Edit Selected" Width="100" Margin="0,0,8,0" Click="pattern_edit_click"
                        DockPanel.Dock="Left" ToolTip="Rename the highlighted pattern or change its dashes and spaces"/>
                <Button Content="Delete Selected" Width="110" Margin="0,0,8,0" Click="pattern_delete_click"
                        DockPanel.Dock="Left" ToolTip="Delete the highlighted patterns (what uses them switches to a pattern you pick)"/>
                <Button Content="Merge Selected" Width="110" Click="pattern_merge_click" DockPanel.Dock="Left"
                        ToolTip="Merge the highlighted patterns into one"/>
                <TextBlock x:Name="pattern_changes_text" VerticalAlignment="Center" DockPanel.Dock="Right"/>
            </DockPanel>
        </Grid>
        </TabItem>
        </TabControl>
        <Grid Grid.Row="2" Margin="0,10,0,0">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>
            <GroupBox Grid.Column="0" Header="Distances on paper" Margin="0,0,6,0">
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
            <GroupBox Grid.Column="1" Header="Place in">
                <StackPanel Margin="6">
                    <RadioButton x:Name="new_radio" Content="New drafting view" GroupName="target" Margin="0,0,0,4"/>
                    <RadioButton x:Name="active_radio" GroupName="target">
                        <TextBlock x:Name="active_text" TextWrapping="Wrap" Text="Active view"/>
                    </RadioButton>
                </StackPanel>
            </GroupBox>
        </Grid>
        <DockPanel Grid.Row="3" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Close" Width="80" Click="cancel_click" DockPanel.Dock="Right"
                    ToolTip="Close without saving: undoes the changes made in the table"/>
            <Button Content="Save and Close" Width="110" Margin="0,0,8,0" Click="save_click" DockPanel.Dock="Right"
                    ToolTip="Keep the changes made in the table and close without placing lines"/>
            <Button x:Name="place_btn" Content="Place" Width="80" Margin="0,0,8,0" IsDefault="True"
                    Click="place_click" DockPanel.Dock="Right"
                    ToolTip="Keep the changes made in the table and place the ticked line styles"/>
        </DockPanel>
    </Grid>
</Window>
"""


# header -> DataView sort ({d} = ASC / DESC); ties go by name
SORTS = {
    "Place": "Place {d}, AlphaOrder ASC",
    "Line Style": "AlphaOrder {d}",
    "Color": "GroupOrder {d}",
    "Weight": "Weight {d}, AlphaOrder ASC",
    "Pattern": "PatternOrder {d}",
    "Lines": "Lines {d}, AlphaOrder ASC",
    "Built-in": "Builtin {d}, AlphaOrder ASC",
}


def _swatch(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


class LineAuditWindow(forms.WPFWindow):
    """.result = (ticked LineStyles, grouped, spacing, length, target 'new' / 'active') after Place, else None."""
    def __init__(self, styles, settings, active_view):
        self.table = None                           # events fire while the XAML loads
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.result = None
        self.leaving = False                        # True once Place / Save and Close / a confirmed Close
        self.outcome = None                         # 'place', 'save' or None (close without saving)
        self.changes = 0                            # table edits made (undone by Close)

        table = DataTable("styles")
        for col, typ in (("Place", Boolean), ("Index", Int32), ("Name", String), ("Swatch", String),
                         ("Color", String), ("Weight", Int32), ("Pattern", String), ("Lines", Int32),
                         ("Builtin", Boolean), ("BuiltinText", String), ("AlphaOrder", Int32),
                         ("GroupOrder", Int32), ("PatternOrder", Int32)):
            table.Columns.Add(col, clr.GetClrType(typ))
        self.table = table
        self._fill(styles, {})
        self.view = table.DefaultView
        self.grid.ItemsSource = self.view
        table.ColumnChanged += self._ticked_changed
        self.patterns = DataTable("patterns")
        for col, typ in (("Index", Int32), ("Name", String), ("Dashes", String), ("Segments", String),
                         ("Used", Int32), ("Builtin", Boolean), ("BuiltinText", String)):
            self.patterns.Columns.Add(col, clr.GetClrType(typ))
        self._fill_patterns()
        self.pattern_view = self.patterns.DefaultView
        self.pattern_view.Sort = "Name ASC"
        self.pattern_grid.ItemsSource = self.pattern_view
        self.Closing += self._closing
        self.PreviewKeyDown += self._key_down

        self.spacing_box.Text = ec.format_length(doc, settings["spacing"])
        self.length_box.Text = ec.format_length(doc, settings["length"])
        self.builtin_box.IsChecked = settings["show_builtin"]
        self.pattern_builtin_box.IsChecked = settings["show_builtin_patterns"]
        self._filter_patterns()
        self._sort(settings["sort_column"], settings["sort_desc"])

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
        self._show_changes()

    def _fill(self, styles, ticked):
        """(Re)fills the table. ticked: {cat_id: bool} to keep tick boxes across a refill (new rows: ticked)."""
        self.styles = styles
        alpha = sorted(range(len(styles)), key=lambda i: ls.alpha_order(styles[i]))
        similar = sorted(range(len(styles)), key=lambda i: ls.similarity_order(styles[i]))
        alpha_pos = dict((i, n) for n, i in enumerate(alpha))
        similar_pos = dict((i, n) for n, i in enumerate(similar))
        by_pattern = sorted(range(len(styles)), key=lambda i: (ls.pattern_sort_key(styles[i].pattern),
                                                               ls.alpha_order(styles[i])))
        pattern_pos = dict((i, n) for n, i in enumerate(by_pattern))
        self.table.Rows.Clear()
        for i, s in enumerate(styles):
            self.table.Rows.Add(ticked.get(s.cat_id, True), i, s.name, _swatch(s.rgb), ls.color_name(s.rgb),
                                s.weight, s.pattern, s.lines, s.builtin, "Yes" if s.builtin else "No",
                                alpha_pos[i], similar_pos[i], pattern_pos[i])

    def _fill_patterns(self):
        """The Line Patterns tab: every pattern and how many line styles use it."""
        used = {}
        for st in self.styles:
            used[st.pattern.lower()] = used.get(st.pattern.lower(), 0) + 1
        self.pattern_list = ls.read_patterns(doc)
        self.patterns.Rows.Clear()
        for i, lp in enumerate(self.pattern_list):
            lp.used = used.get(lp.name.lower(), 0)
            self.patterns.Rows.Add(i, lp.name, ls.dash_array(lp.segments), ls.segments_text(lp.segments),
                                   lp.used, lp.builtin, "Yes" if lp.builtin else "No")

    def _filter_patterns(self):
        if getattr(self, "pattern_view", None) is None:
            return
        parts = []
        if not self.pattern_builtin_box.IsChecked:
            parts.append("Builtin = false")
        text = (self.pattern_filter_box.Text or "").strip()
        if text:
            parts.append("Name LIKE '%%%s%%'" % ec.like_text(text))
        self.pattern_view.RowFilter = " AND ".join(parts)

    def pattern_filter_changed(self, sender, args):
        self._filter_patterns()

    # --- pattern buttons ---
    def _pattern_selected(self):
        return [self.pattern_list[int(item.Row["Index"])] for item in self.pattern_grid.SelectedItems]

    def _pattern_label(self, p):
        return u"%s   |   %s   |   %d line style%s" % (p.name, ls.segments_text(p.segments), p.used,
                                                        "" if p.used == 1 else "s")

    def pattern_new_click(self, sender, args):
        editor = PatternEditor("New Line Pattern", self.pattern_list)
        editor.ShowDialog()
        r = editor.result
        if r is None:
            return
        holder = {}

        def work():
            holder["res"] = lpat.create_pattern(doc, r["name"], r["segs"])
        if not self._run("New Line Pattern", work, "New Pattern"):
            self._changed(holder["res"], u"Created '%s'." % r["name"], "New Pattern", always_report=False)

    def pattern_double_click(self, sender, args):
        if self.pattern_grid.SelectedItems.Count == 1:
            self.pattern_edit_click(sender, args)

    def pattern_edit_click(self, sender, args):
        chosen = self._pattern_selected()
        if len(chosen) != 1:
            ec.alert("Highlight one line pattern in the table, then click Edit Selected (patterns are edited one at "
                     "a time).", title="Edit Selected")
            return
        p = chosen[0]
        if p.builtin:
            ec.alert("'%s' is Revit's own pattern and can't be changed. Duplicate it to make one you can edit." %
                     p.name, title="Edit Selected")
            return
        editor = PatternEditor("Edit Line Pattern", self.pattern_list, editing=p)
        editor.ShowDialog()
        r = editor.result
        if r is None:
            return
        holder = {}

        def work():
            holder["res"] = lpat.edit_pattern(doc, p, r["name"], r["segs"])
        if not self._run("Edit Line Pattern", work, "Edit Selected"):
            self._changed(holder["res"], u"Updated '%s'." % r["name"], "Edit Selected", always_report=False)

    def pattern_duplicate_click(self, sender, args):
        chosen = self._pattern_selected()
        if not chosen:
            ec.alert("Highlight one or more line patterns in the table, then click Duplicate Selected.",
                     title="Duplicate Selected")
            return
        if len(chosen) == 1:
            editor = PatternEditor("Duplicate Line Pattern", self.pattern_list, source=chosen[0])
            editor.ShowDialog()
            r = editor.result
            if r is None:
                return
            plan = [(r["name"], r["segs"])]
        else:
            taken = [p.name for p in self.pattern_list]
            plan = []
            for p in chosen:
                name = ls.copy_name(p.name, taken)
                taken.append(name)
                plan.append((name, p.segments or lpat.DEFAULT_SEGMENTS))
        holder = {}

        def work():
            res = None
            for name, segs in plan:
                one = lpat.create_pattern(doc, name, segs)
                if res is None:
                    res = one
                else:
                    res["problems"].extend(one["problems"])
            holder["res"] = res
        if not self._run("Duplicate Line Patterns", work, "Duplicate Selected"):
            self._changed(holder["res"], u"Created:\n%s" % u"\n".join(n for n, _ in plan), "Duplicate Selected",
                          always_report=len(plan) > 1)

    def pattern_delete_click(self, sender, args):
        chosen = self._pattern_selected()
        builtins = [p for p in chosen if p.builtin]
        chosen = [p for p in chosen if not p.builtin]
        if not chosen:
            ec.alert("Highlight one or more of the project's line patterns, then click Delete Selected. Revit's own "
                     "patterns (Solid) can't be deleted.", title="Delete Selected")
            return
        uses = lpat.pattern_uses(doc)
        replacement = None
        if any(uses.get(p.pattern_id, 0) for p in chosen):      # only ask when something uses them
            gone = set(id(p) for p in chosen)
            options = [p for p in self.pattern_list if id(p) not in gone]
            options.sort(key=lambda p: (not p.builtin, p.name.lower()))          # Solid first
            labels = [self._pattern_label(p) for p in options]
            picked = forms.SelectFromList.show(
                labels, title="Delete Selected - what should use instead of the deleted patterns?",
                multiselect=False, button_name="Use This Pattern")
            if not picked:
                return
            replacement = options[labels.index(picked)]
        msg = u"Delete %d line pattern%s?\n\n%s" % (len(chosen), "" if len(chosen) == 1 else "s",
                                                     u"\n".join(p.name for p in chosen))
        if replacement is not None:
            msg += (u"\n\nLine styles and object styles using them switch to '%s'. View and filter overrides that "
                    u"used them fall back to Solid." % replacement.name)
        if builtins:
            msg += u"\n\nSkipped (built-in): %s" % u", ".join(p.name for p in builtins)
        if not ec.alert(msg, title="Delete Selected", yes=True, no=True):
            return
        holder = {}

        def work():
            holder["res"] = lpat.delete_patterns(doc, chosen, replacement)
        if not self._run("Delete Line Patterns", work, "Delete Selected"):
            res = holder["res"]
            switched = (u"; %d style setting(s) switched to '%s'" % (res["changed"], replacement.name)
                        if replacement is not None else u"")
            self._changed(res, u"Deleted %d pattern(s)%s." % (len(res["deleted"]), switched), "Delete Selected",
                          always_report=False)

    def pattern_merge_click(self, sender, args):
        chosen = self._pattern_selected()
        if len(chosen) < 2:
            ec.alert("Highlight two or more line patterns in the table (Ctrl / Shift + click the rows), then click "
                     "Merge Selected.", title="Merge Selected")
            return
        builtins = [p for p in chosen if p.builtin]
        if builtins:
            keeper, name = builtins[0], None        # merge into Solid; its name can't change
        else:
            ranked = sorted(chosen, key=lambda p: (-p.used, p.name.lower()))
            labels = [self._pattern_label(p) for p in ranked]
            picked = forms.SelectFromList.show(labels, title="Merge Selected - which pattern should be kept?",
                                               multiselect=False, button_name="Keep This Pattern")
            if not picked:
                return
            keeper = ranked[labels.index(picked)]
            name = keeper.name
            while True:
                name = forms.ask_for_string(default=name, title="Merge Selected",
                                            prompt="Name of the merged line pattern:")
                if name is None:
                    return
                name = name.strip()
                problem = lpat.check_pattern_name(name, self.pattern_list, chosen)
                if problem is None:
                    break
                ec.alert(problem, title="Merge Selected")
        others = [p for p in chosen if p is not keeper]
        final = name or keeper.name
        msg = (u"Merge %d line patterns into '%s' (%s)?\n\nKept: %s%s\nDeleted: %s\n\nLine styles and object "
               u"styles using the deleted patterns switch to it." %
               (len(chosen), final, ls.segments_text(keeper.segments), keeper.name,
                u" (renamed)" if name and name != keeper.name else u"", u", ".join(p.name for p in others)))
        if not ec.alert(msg, title="Merge Selected", yes=True, no=True):
            return
        holder = {}

        def work():
            holder["res"] = lpat.merge_patterns(doc, keeper, others, name)
        if not self._run("Merge Line Patterns", work, "Merge Selected"):
            res = holder["res"]
            self._changed(res, u"Merged into '%s': %d pattern(s) deleted, %d style setting(s) switched." %
                          (final, len(res["deleted"]), res["changed"]), "Merge Selected")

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
        self._update_count()

    def _sort(self, header, desc):
        """Sorts the table by a column (ties by name) and shows the arrow in its header."""
        from System.ComponentModel import ListSortDirection
        if header not in SORTS:
            header, desc = "Line Style", False
        self.sort_column, self.sort_desc = header, desc
        self.view.Sort = SORTS[header].format(d="DESC" if desc else "ASC")
        for col in self.grid.Columns:
            if str(col.Header) == header:
                col.SortDirection = ListSortDirection.Descending if desc else ListSortDirection.Ascending
            else:
                col.SortDirection = None

    def grid_sorting(self, sender, args):
        """Header click: sort by that column, again to reverse."""
        args.Handled = True
        header = str(args.Column.Header)
        self._sort(header, not self.sort_desc if header == self.sort_column else False)

    def grouped(self):
        return self.sort_column == "Color"

    def _picked_rows(self):
        """The ticked rows (hidden built-in styles left out) in the table's sort order - text filter or not."""
        from System.Data import DataView
        dv = DataView(self.table)
        if not self.builtin_box.IsChecked:
            dv.RowFilter = "Builtin = false"
        dv.Sort = self.view.Sort
        return [item.Row for item in dv if bool(item.Row["Place"])]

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

    # --- merging ---
    def _pick_keeper(self, chosen):
        """The style whose color / weight / pattern the merged style keeps. None if cancelled."""
        ranked = sorted(chosen, key=lambda s: (-s.lines, ls.alpha_order(s)))
        if len(set(s.look() for s in chosen)) == 1:
            return ranked[0]                        # all look the same: keep the most used
        labels = []
        for s in ranked:
            labels.append(u"%s   |   %s - %d - %s   |   %d line%s" % (s.name, ls.color_name(s.rgb), s.weight,
                                                                     s.pattern, s.lines, "" if s.lines == 1 else "s"))
        picked = forms.SelectFromList.show(labels, title="Merge Selected - which look should the merged style keep?",
                                           multiselect=False, button_name="Use This Look")
        return ranked[labels.index(picked)] if picked else None

    def _ask_name(self, keeper, chosen):
        """The merged style's name, checked. None if cancelled."""
        text = ls.default_name(keeper)
        while True:
            text = forms.ask_for_string(default=text, title="Merge Selected",
                                        prompt="Name of the merged line style (default <Color> - <Weight> - <Pattern>):")
            if text is None:
                return None
            text = text.strip()
            problem = ls.check_name(text, self.styles, chosen)
            if problem is None:
                return text
            ec.alert(problem, title="Merge Selected")

    def merge_click(self, sender, args):
        chosen = [self.styles[int(item.Row["Index"])] for item in self.grid.SelectedItems]
        if len(chosen) < 2:
            ec.alert("Highlight two or more line styles in the table (Ctrl / Shift + click the rows), then click "
                     "Merge Selected.", title="Merge Selected")
            return
        builtins = [s for s in chosen if s.builtin]
        if len(builtins) > 1:
            ec.alert("Only one Revit built-in style can be in a merge (built-in styles can't be deleted):\n%s" %
                     "\n".join(s.name for s in builtins), title="Merge Selected")
            return
        if builtins:
            keeper, name = builtins[0], None        # merge into the built-in style; its name can't change
        else:
            keeper = self._pick_keeper(chosen)
            if keeper is None:
                return
            name = self._ask_name(keeper, chosen)
            if name is None:
                return
        others = [s for s in chosen if s is not keeper]
        final = name or keeper.name
        total = sum(s.lines for s in chosen)
        msg = (u"Merge %d line styles into '%s' (%s - %d - %s)?\n\nKept: %s%s\nDeleted: %s\nLines moved onto it: %d" %
               (len(chosen), final, ls.color_name(keeper.rgb), keeper.weight, keeper.pattern, keeper.name,
                u" (renamed)" if name and name != keeper.name else u"", u", ".join(s.name for s in others),
                total - keeper.lines))
        if not ec.alert(msg, title="Merge Selected", yes=True, no=True):
            return

        holder = {}

        def steps(run):
            holder["result"] = ls.merge(doc, keeper, others, name, run)
        if self._run_batched("Merge Line Styles", steps, "Merge Selected"):
            return
        res = holder["result"]
        self._changed(res, u"Merged into '%s': %d line(s) moved, %d style(s) deleted." %
                      (final, res["moved"], len(res["deleted"])), "Merge Selected")

    # --- new / edit / delete ---
    def _selected(self):
        return [self.styles[int(item.Row["Index"])] for item in self.grid.SelectedItems]

    def _changed(self, res, report, title, always_report=True):
        """After a change: count it, re-read the styles into the table, report (always when there are problems)."""
        self.changes += 1
        ticked = dict((s.cat_id, bool(r["Place"])) for s, r in zip(self.styles, self.table.Rows))
        self._fill(ls.read_styles(doc), ticked)
        self._fill_patterns()
        self._refresh()
        self._filter_patterns()
        self._show_changes()
        if res and res["problems"]:
            ec.alert(report + u"\n\nProblems:\n" + u"\n".join(res["problems"]), title=title)
        elif always_report:
            ec.alert(report, title=title)

    def _show_changes(self):
        self.changes_text.Text = ("%d unsaved change%s" % (self.changes, "" if self.changes == 1 else "s")
                                  if self.changes else "")
        self.pattern_changes_text.Text = self.changes_text.Text

    def _run(self, name, work, title):
        """work() in a transaction; the error text (shown) or None."""
        err = ec.commit(Transaction(doc, "Line Audit - " + name), work)
        if err:
            ec.alert("Nothing was changed: %s" % err, title=title)
        return err

    def _run_batched(self, name, steps, title):
        """steps(run) changes many elements through run(items, fn, label): 10 per transaction under a progress bar,
        all in one transaction group (one change, one Undo). Cancelling from a bar undoes this change (the window
        stays open). The error text (shown), "cancelled", or None."""
        err = batched(name, steps, title)
        if err and err != "cancelled":
            ec.alert("Nothing was changed: %s" % err, title=title)
        return err

    def new_click(self, sender, args):
        editor = StyleEditor("New Line Style", [], self.styles)
        editor.ShowDialog()
        r = editor.result
        if r is None:
            return
        holder = {}

        def work():
            holder["res"] = ls.create_style(doc, r["name"], r["rgb"], r["weight"], r["pattern"])
        if not self._run("New Line Style", work, "New Style"):
            self._changed(holder["res"], u"Created '%s'." % r["name"], "New Style", always_report=False)

    def duplicate_click(self, sender, args):
        chosen = self._selected()
        if not chosen:
            ec.alert("Highlight one or more line styles in the table, then click Duplicate Selected.",
                     title="Duplicate Selected")
            return
        if len(chosen) == 1:
            editor = StyleEditor("Duplicate Line Style", [], self.styles, source=chosen[0])
            editor.ShowDialog()
            r = editor.result
            if r is None:
                return
            holder = {}

            def work():
                holder["res"] = ls.create_style(doc, r["name"], r["rgb"], r["weight"], r["pattern"])
            if not self._run("Duplicate Line Style", work, "Duplicate Selected"):
                self._changed(holder["res"], u"Created '%s'." % r["name"], "Duplicate Selected", always_report=False)
            return
        taken = [s.name for s in self.styles]
        plan = []
        for st in chosen:
            name = ls.copy_name(st.name, taken)
            taken.append(name)
            plan.append((st, name))
        holder = {}

        def steps(run):
            res = ls._result()
            for one in run(plan, lambda job: ls.duplicate_style(doc, job[0], job[1]), "duplicating style"):
                res["problems"].extend(one["problems"])
            holder["res"] = res
        if not self._run_batched("Duplicate Line Styles", steps, "Duplicate Selected"):
            self._changed(holder["res"], u"Created %d copies:\n%s" % (len(plan), u"\n".join(n for _, n in plan)),
                          "Duplicate Selected")

    def grid_double_click(self, sender, args):
        if self.grid.SelectedItems.Count == 1:
            self.edit_click(sender, args)

    def edit_click(self, sender, args):
        chosen = self._selected()
        if not chosen:
            ec.alert("Highlight one or more line styles in the table (click a row; Ctrl / Shift + click for "
                     "more), then click Edit Selected.", title="Edit Selected")
            return
        title = "Edit Line Style" if len(chosen) == 1 else "Edit %d Line Styles" % len(chosen)
        editor = StyleEditor(title, chosen, self.styles)
        editor.ShowDialog()
        r = editor.result
        if r is None:
            return
        holder = {"res": None}

        def steps(run):
            res = ls._result()
            for one in run(chosen, lambda st: ls.set_look(doc, st, r["rgb"], r["weight"], r["pattern"]),
                           "editing style"):
                res["problems"].extend(one["problems"])
            if len(chosen) == 1 and r["name"] and r["name"] != chosen[0].name:
                run(chosen, lambda st: ls.rename_style(doc, st, r["name"], result=res), "renaming style")
            holder["res"] = res
        if not self._run_batched("Edit Line Styles", steps, "Edit Selected"):
            self._changed(holder["res"], u"Updated %d line style%s." % (len(chosen), "" if len(chosen) == 1 else "s"),
                          "Edit Selected", always_report=False)

    def delete_click(self, sender, args):
        chosen = self._selected()
        builtins = [s for s in chosen if s.builtin]
        chosen = [s for s in chosen if not s.builtin]
        if not chosen:
            ec.alert("Highlight one or more of your line styles in the table, then click Delete Selected. "
                     "Revit's built-in styles can't be deleted.", title="Delete Selected")
            return
        with_lines = [s for s in chosen if s.lines]
        replacement = None
        if with_lines:
            gone = set(id(s) for s in chosen)
            options = sorted([s for s in self.styles if id(s) not in gone], key=ls.alpha_order)
            labels = [u"%s   |   %s - %d - %s" % (s.name, ls.color_name(s.rgb), s.weight, s.pattern) for s in options]
            n = sum(s.lines for s in with_lines)
            picked = forms.SelectFromList.show(
                labels, title="Delete Selected - move their %d line%s to which style?" % (n, "" if n == 1 else "s"),
                multiselect=False, button_name="Move Lines Here")
            if not picked:
                return
            replacement = options[labels.index(picked)]
        msg = u"Delete %d line style%s?\n\n%s" % (len(chosen), "" if len(chosen) == 1 else "s",
                                                   u"\n".join(s.name for s in chosen))
        if replacement is not None:
            msg += u"\n\nTheir %d line(s) move to '%s'." % (sum(s.lines for s in with_lines), replacement.name)
        if builtins:
            msg += u"\n\nSkipped (built-in): %s" % u", ".join(s.name for s in builtins)
        if not ec.alert(msg, title="Delete Selected", yes=True, no=True):
            return
        holder = {}

        def steps(run):
            holder["res"] = ls.delete_styles(doc, chosen, replacement, run)
        if not self._run_batched("Delete Line Styles", steps, "Delete Selected"):
            res = holder["res"]
            self._changed(res, u"Deleted %d line style(s); %d line(s) moved." % (len(res["deleted"]), res["moved"]),
                          "Delete Selected", always_report=False)

    # --- closing ---
    def _key_down(self, sender, args):
        if str(args.Key) == "Escape":           # by name: Key needs WindowsBase loaded
            args.Handled = True
            self.Close()                            # _closing asks to confirm

    def _closing(self, sender, args):
        """Close, Esc or the window's X: confirm before closing without saving."""
        if self.leaving:
            return
        sub = "Nothing will be saved and no lines will be placed."
        if self.changes:
            sub += " Your %d change%s to line styles will be undone." % (self.changes,
                                                                        "" if self.changes == 1 else "s")
        if ec.alert("Cancel %s?" % TITLE, sub_msg=sub, title=TITLE,
                    options=[ec.CANCEL_TOOL, ec.GO_BACK]) != ec.GO_BACK:
            self.leaving, self.outcome = True, None
        else:
            args.Cancel = True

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
        self.result = (picked, self.grouped(), spacing, length, target)
        self.leaving, self.outcome = True, "place"
        self.Close()

    def save_click(self, sender, args):
        self.leaving, self.outcome = True, "save"
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()                                # Close: _closing asks to confirm, then undoes the changes


# ---------- The style editor (New Style / Edit Selected) ----------
KEEP = "(keep each)"
WEIGHTS = [str(w) for w in range(1, 17)]

EDITOR_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Line Style" Width="430" SizeToContent="Height" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="NoResize">
    <Grid Margin="12">
        <Grid.ColumnDefinitions>
            <ColumnDefinition Width="Auto"/>
            <ColumnDefinition Width="*"/>
        </Grid.ColumnDefinitions>
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock x:Name="note_text" Grid.Row="0" Grid.ColumnSpan="2" TextWrapping="Wrap" Margin="0,0,0,10"/>
        <TextBlock Grid.Row="1" Text="Name:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <TextBox x:Name="name_box" Grid.Row="1" Grid.Column="1" Margin="0,0,0,6"/>
        <TextBlock Grid.Row="2" Text="Color:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <DockPanel Grid.Row="2" Grid.Column="1" Margin="0,0,0,6" LastChildFill="False">
            <Border x:Name="swatch" Width="30" Height="16" BorderBrush="Gray" BorderThickness="1" Margin="0,0,8,0"
                    DockPanel.Dock="Left"/>
            <TextBlock x:Name="color_text" VerticalAlignment="Center" DockPanel.Dock="Left"/>
            <Button Content="Choose Color..." Width="110" Click="color_click" DockPanel.Dock="Right"/>
        </DockPanel>
        <TextBlock Grid.Row="3" Text="Line weight:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <ComboBox x:Name="weight_box" Grid.Row="3" Grid.Column="1" Margin="0,0,0,6" SelectionChanged="look_changed"/>
        <TextBlock Grid.Row="4" Text="Line pattern:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <ComboBox x:Name="pattern_box" Grid.Row="4" Grid.Column="1" Margin="0,0,0,6" SelectionChanged="look_changed"/>
        <DockPanel Grid.Row="5" Grid.ColumnSpan="2" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Cancel" Width="80" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button Content="OK" Width="80" Margin="0,0,8,0" IsDefault="True" Click="ok_click" DockPanel.Dock="Right"/>
        </DockPanel>
    </Grid>
</Window>
"""


def _common(values):
    values = list(values)
    return values[0] if values and all(v == values[0] for v in values) else None


class StyleEditor(forms.WPFWindow):
    """Name, color, weight and pattern of a new style (editing=[]), one style, or several (name locked; parts
    left at '(keep each)' stay as they are). source: a style to start a new one from (Duplicate Selected). .result = {'name', 'rgb', 'weight', 'pattern' (ElementId)} with None
    for parts to leave alone, or None if cancelled."""
    def __init__(self, title, editing, all_styles, source=None):
        self.ready = False                          # events fire while the XAML loads
        forms.WPFWindow.__init__(self, EDITOR_XAML, literal_string=True)
        self.Title = title
        self.editing = editing
        self.all_styles = all_styles
        self.result = None
        self.patterns = ls.line_patterns(doc)
        many = len(editing) > 1
        locked = many or (len(editing) == 1 and editing[0].builtin)

        if source is not None:
            self.rgb, weight, pattern = source.rgb, source.weight, source.pattern
            self.note_text.Text = "A copy of '%s'. Change anything before it is made." % source.name
        elif not editing:
            self.rgb, weight, pattern = (0, 0, 0), 1, ls.SOLID
            self.note_text.Text = "The name fills in as Color - Weight - Pattern until you type your own."
        else:
            self.rgb = _common(s.rgb for s in editing)
            weight = _common(s.weight for s in editing)
            pattern = _common(s.pattern.lower() for s in editing)
            if many:
                self.note_text.Text = ("Changes apply to all %d styles; parts left at %s stay as they are. "
                                       "Names can only be changed one style at a time." % (len(editing), KEEP))
            elif editing[0].builtin:
                self.note_text.Text = "Revit's built-in styles can't be renamed."
            else:
                self.note_text.Text = "The name follows Color - Weight - Pattern while it matches it."

        self.weight_box.ItemsSource = ([KEEP] if weight is None else []) + WEIGHTS
        self.weight_box.SelectedItem = KEEP if weight is None else str(weight)
        names = [n for n, _ in self.patterns]
        match = [n for n in names if pattern is not None and n.lower() == pattern.lower()]
        if not match and editing:
            pattern = None                          # a pattern not in the list: leave it as it is
        self.pattern_box.ItemsSource = ([KEEP] if pattern is None else []) + names
        self.pattern_box.SelectedItem = match[0] if match else (KEEP if pattern is None else names[0])

        if locked:
            self.name_box.Text = "(each keeps its name)" if many else editing[0].name
            self.name_box.IsEnabled = False
        else:
            if source is not None:
                self.name_box.Text = ls.copy_name(source.name, [s.name for s in all_styles])
            else:
                self.name_box.Text = editing[0].name if editing else self._auto_name()
        self.last_auto = self._auto_name()
        self.ready = True
        self._show_color()
        self.PreviewKeyDown += self._key_down

    def _look(self):
        w = self.weight_box.SelectedItem
        p = self.pattern_box.SelectedItem
        return (self.rgb, None if w in (None, KEEP) else int(w), None if p in (None, KEEP) else p)

    def _auto_name(self):
        rgb, w, p = self._look()
        if rgb is None or w is None or p is None:
            return None
        return ls.default_name(ls.LineStyle("", rgb, w, p))

    def _show_color(self):
        if self.rgb is None:
            self.color_text.Text = KEEP
            self.swatch.Background = None
        else:
            self.color_text.Text = ls.color_name(self.rgb)
            self.swatch.Background = SolidColorBrush(MediaColor.FromRgb(self.rgb[0], self.rgb[1], self.rgb[2]))

    def _follow(self):
        """Keeps the name in step with the look while it still reads Color - Weight - Pattern."""
        after = self._auto_name()
        if self.name_box.IsEnabled and after and (self.name_box.Text or "").strip() == self.last_auto:
            self.name_box.Text = after
        self.last_auto = after

    def look_changed(self, sender, args):
        if self.ready:
            self._follow()

    def color_click(self, sender, args):
        picked = ec.pick_color(self.rgb or (0, 0, 0))
        if picked is None:
            return
        self.rgb = picked
        self._show_color()
        self._follow()

    def ok_click(self, sender, args):
        rgb, w, p = self._look()
        name = None
        if self.name_box.IsEnabled:
            name = (self.name_box.Text or "").strip()
            problem = ls.check_name(name, self.all_styles, self.editing)
            if problem:
                ec.alert(problem, title=self.Title)
                return
        pid = None
        if p is not None:
            pid = [i for n, i in self.patterns if n == p][0]
        if not self.editing:                        # a new style needs every part
            w = w or 1
            rgb = rgb or (0, 0, 0)
            pid = pid if pid is not None else self.patterns[0][1]
        self.result = {"name": name, "rgb": rgb, "weight": w, "pattern": pid}
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()

    def _key_down(self, sender, args):
        if str(args.Key) == "Escape":
            args.Handled = True
            self.Close()


# ---------- The pattern editor (New Pattern / Duplicate / Edit Selected) ----------
PATTERN_EDITOR_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Line Pattern" Width="460" Height="460" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="12">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock x:Name="note_text" Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,10"/>
        <DockPanel Grid.Row="1" Margin="0,0,0,8">
            <TextBlock Text="Name:" VerticalAlignment="Center" Margin="0,0,10,0" DockPanel.Dock="Left"/>
            <TextBox x:Name="name_box"/>
        </DockPanel>
        <Border Grid.Row="2" BorderBrush="LightGray" BorderThickness="1" Padding="4" Margin="0,0,0,8">
            <Line x:Name="preview" X1="4" Y1="8" X2="400" Y2="8" Height="16" Stroke="Black" StrokeThickness="2"/>
        </Border>
        <DataGrid x:Name="seg_grid" Grid.Row="3" AutoGenerateColumns="False" CanUserAddRows="False"
                  CanUserDeleteRows="False" CanUserSortColumns="False" SelectionMode="Single"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridComboBoxColumn Header="Mark" SelectedItemBinding="{Binding Mark}" Width="80"/>
                <DataGridTextColumn Header="Dash Length" Binding="{Binding DashLength}" Width="*"/>
                <DataGridTextColumn Header="Space After" Binding="{Binding Space}" Width="*"/>
            </DataGrid.Columns>
        </DataGrid>
        <DockPanel Grid.Row="4" Margin="0,6,0,0" LastChildFill="False">
            <Button Content="Add Row" Width="75" Margin="0,0,6,0" Click="add_click" DockPanel.Dock="Left"/>
            <Button Content="Remove Row" Width="85" Margin="0,0,6,0" Click="remove_click" DockPanel.Dock="Left"/>
            <Button Content="Move Up" Width="70" Margin="0,0,6,0" Click="up_click" DockPanel.Dock="Left"/>
            <Button Content="Move Down" Width="80" Click="down_click" DockPanel.Dock="Left"/>
        </DockPanel>
        <DockPanel Grid.Row="5" Margin="0,12,0,0" LastChildFill="False">
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button Content="OK" Width="80" Margin="0,0,8,0" IsDefault="True" Click="ok_click" DockPanel.Dock="Right"/>
        </DockPanel>
    </Grid>
</Window>
"""


def _pairs(segs):
    """Segments as rows of (mark, dash length text, space text): each dash or dot with the space after it."""
    rows = []
    for i in range(0, len(segs), 2):
        kind, length = segs[i]
        space = segs[i + 1][1] if i + 1 < len(segs) else lpat.DEFAULT_SEGMENTS[1][1]
        rows.append((kind, "" if kind == lpat.DOT else ls.inches_text(length), ls.inches_text(space)))
    return rows


class PatternEditor(forms.WPFWindow):
    """A pattern's name and segments, as rows of a dash or dot and the space after it (lengths in inches on paper).
    editing: the pattern changed; source: the pattern a new one is copied from. .result = {'name', 'segs'} or None."""
    def __init__(self, title, all_patterns, editing=None, source=None):
        self.ready = False
        forms.WPFWindow.__init__(self, PATTERN_EDITOR_XAML, literal_string=True)
        from System.Collections.Generic import List
        self.Title = title
        self.all_patterns = all_patterns
        self.editing = editing
        self.result = None
        marks = List[String]()
        marks.Add(lpat.DASH)
        marks.Add(lpat.DOT)
        self.seg_grid.Columns[0].ItemsSource = marks   # the Mark column's choices

        base = editing or source
        segs = (base.segments if base is not None else []) or lpat.DEFAULT_SEGMENTS
        if editing is not None:
            self.name_box.Text = editing.name
            self.note_text.Text = ("Each row is a dash (or dot) and the space after it, in inches on paper "
                                   "(e.g. 1/8\"). Line styles using this pattern change with it.")
        elif source is not None:
            self.name_box.Text = ls.copy_name(source.name, [p.name for p in all_patterns])
            self.note_text.Text = ("A copy of '%s'. Each row is a dash (or dot) and the space after it, in inches "
                                   "on paper (e.g. 1/8\")." % source.name)
        else:
            taken = set(p.name.lower() for p in all_patterns)
            name, i = "New Pattern", 2
            while name.lower() in taken:
                name, i = "New Pattern %d" % i, i + 1
            self.name_box.Text = name
            self.note_text.Text = ("Each row is a dash (or dot) and the space after it, in inches on paper "
                                   "(e.g. 1/8\"). Add rows for more dashes.")

        self.table = DataTable("segments")
        for col in ("Mark", "DashLength", "Space"):
            self.table.Columns.Add(col, clr.GetClrType(String))
        for mark, dash, space in _pairs(segs):
            self.table.Rows.Add(mark, dash, space)
        self.seg_grid.ItemsSource = self.table.DefaultView
        self.table.ColumnChanged += self._update_preview
        self.table.RowDeleted += self._update_preview
        self.ready = True
        self._update_preview()

    def _segments(self):
        """The rows as segments; raises ValueError with the reason for a length it can't read."""
        segs = []
        for n, row in enumerate(self.table.Rows):
            mark = str(row["Mark"]) if row["Mark"] is not None else lpat.DASH
            mark = lpat.DOT if mark == lpat.DOT else lpat.DASH
            if mark == lpat.DOT:
                segs.append((lpat.DOT, 0.0))
            else:
                length = lpat.parse_inches(str(row["DashLength"] or ""))
                if length is None:
                    raise ValueError("Row %d: couldn't read the dash length '%s'." % (n + 1, row["DashLength"]))
                segs.append((lpat.DASH, length))
            space = lpat.parse_inches(str(row["Space"] or ""))
            if space is None:
                raise ValueError("Row %d: couldn't read the space '%s'." % (n + 1, row["Space"]))
            segs.append((lpat.SPACE, space))
        return segs

    def _update_preview(self, *args):
        if not self.ready:
            return
        try:
            dashes = ls.dash_array(self._segments())
        except Exception:
            return                                  # mid-edit; keep the last preview
        from System.Windows.Media import DoubleCollection
        self.preview.StrokeDashArray = DoubleCollection.Parse(dashes)

    def _commit(self):
        try:
            from System.Windows.Controls import DataGridEditingUnit
            self.seg_grid.CommitEdit(DataGridEditingUnit.Cell, True)
            self.seg_grid.CommitEdit(DataGridEditingUnit.Row, True)
        except Exception:
            pass

    def _row_index(self):
        item = self.seg_grid.SelectedItem
        return self.table.Rows.IndexOf(item.Row) if item is not None else -1

    def add_click(self, sender, args):
        self._commit()
        self.table.Rows.Add(lpat.DASH, ls.inches_text(lpat.DEFAULT_SEGMENTS[0][1]),
                            ls.inches_text(lpat.DEFAULT_SEGMENTS[1][1]))
        self._update_preview()

    def remove_click(self, sender, args):
        self._commit()
        i = self._row_index()
        if i >= 0:
            self.table.Rows.RemoveAt(i)
            self._update_preview()

    def _move(self, step):
        self._commit()
        i = self._row_index()
        j = i + step
        if i < 0 or j < 0 or j >= self.table.Rows.Count:
            return
        a = [self.table.Rows[i][c] for c in ("Mark", "DashLength", "Space")]
        b = [self.table.Rows[j][c] for c in ("Mark", "DashLength", "Space")]
        for c, v in zip(("Mark", "DashLength", "Space"), b):
            self.table.Rows[i][c] = v
        for c, v in zip(("Mark", "DashLength", "Space"), a):
            self.table.Rows[j][c] = v
        self.seg_grid.SelectedIndex = j
        self._update_preview()

    def up_click(self, sender, args):
        self._move(-1)

    def down_click(self, sender, args):
        self._move(1)

    def ok_click(self, sender, args):
        self._commit()
        name = (self.name_box.Text or "").strip()
        exempt = [self.editing] if self.editing is not None else []
        problem = lpat.check_pattern_name(name, self.all_patterns, exempt)
        if problem is None:
            try:
                segs = self._segments()
                problem = lpat.check_segments(segs)
            except ValueError as ex:
                problem = str(ex)
        if problem:
            ec.alert(problem, title=self.Title)
            return
        self.result = {"name": name, "segs": segs}
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()                                # also Esc (IsCancel), unless a cell is being edited


# ---------- Placing ----------
def place(view, origin, styles, grouped, spacing, length, run=None):
    """Draws the lines and labels in view from origin (top-left). Returns ([placed], [skipped]) LineStyles.
    run(items, fn, label): how the drawing is worked through (batched: 10 per transaction under a progress bar);
    without it everything is drawn at once inside the caller's transaction."""
    run = run or (lambda items, fn, label: [fn(i) for i in items])
    scale = view_scale(view)
    right, up = view.RightDirection, view.UpDirection
    if view.ViewType == ViewType.DraftingView or view.ViewType == ViewType.DrawingSheet:
        right, up = XYZ.BasisX, XYZ.BasisY
    step, run_len, gap = spacing * scale, length * scale, LABEL_GAP * scale
    type_id = text_type_id()

    def probe_styles(_):
        """Which styles Revit allows for a detail line in this view (not <Room Separation>, <Sketch> ...)."""
        probe = doc.Create.NewDetailCurve(view, Line.CreateBound(origin, origin + right.Multiply(run_len)))
        allowed = set(ec.eid_int(i) for i in probe.GetLineStyleIds())
        doc.Delete(probe.Id)
        return allowed
    allowed = run([0], probe_styles, "checking line styles")[0]
    ok = [s for s in styles if s.gs_id is not None and s.gs_id in allowed]
    skipped = [s for s in styles if s not in ok]

    def draw(entry):
        kind, payload, offset = entry
        start = origin - up.Multiply(offset)
        if kind == "header":
            if type_id is not None:
                label(view, start, payload, type_id)
            return
        curve = doc.Create.NewDetailCurve(view, Line.CreateBound(start, start + right.Multiply(run_len)))
        curve.LineStyle = doc.GetElement(ec.element_id(payload.gs_id))
        if type_id is not None:
            label(view, start + right.Multiply(run_len + gap), payload.name, type_id)
    run(list(ls.layout(ok, grouped, step)), draw, "placing line")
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


def ask_pick_again():
    """Picking the start point was cancelled: True to pick again, False to stop placing (changes stay saved)."""
    return ec.alert("Cancel %s?" % TITLE, sub_msg="No more lines will be placed. Your changes to line styles are "
                                                   "still saved.",
                    title=TITLE, options=[ec.CANCEL_TOOL, ec.GO_BACK]) == ec.GO_BACK


def batched(name, steps, title):
    """steps(run) inside one transaction group named 'Line Audit - <name>': run(items, fn, label) works through
    items 10 per transaction under a progress bar and returns fn's results. None when done, "cancelled" (all of it
    rolled back) or the error (all of it rolled back)."""
    group = TransactionGroup(doc, "Line Audit - " + name)

    def run(items, fn, label):
        done = ec.change_in_batches(doc, items, fn, title, label, size=10)
        if done.cancelled:
            raise ec.ToolCancelled()
        if not done.ok:
            raise Exception(done.error)
        return done.results
    try:
        group.Start()
        steps(run)
        group.Assimilate()
        return None
    except ec.ToolCancelled:
        _roll_back(group)
        return "cancelled"
    except Exception as ex:
        _roll_back(group)
        return str(ex)


def _roll_back(group):
    try:
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()
    except Exception:
        pass


def run_place(window, settings, active):
    """Places the ticked styles inside the tool's transaction group. Returns (view, placed, skipped) or None."""
    picked, grouped, spacing, length, target = window.result
    holder = {}
    if target == "new":
        origin = XYZ.Zero
    else:
        view = active
        holder["view"] = view
        ensure_work_plane(view)             # if it fails, picking says why
        origin = None
        while origin is None:
            try:
                origin = pick_start(view)
            except Exception as ex:
                ec.alert("Couldn't pick a point in '%s':\n%s\n\nYour changes to line styles are still saved." %
                         (view.Name, ex), title=TITLE)
                return None
            if origin is None and not ask_pick_again():
                return None

    def steps(run):
        if target == "new":
            holder["view"] = run([0], lambda _: new_drafting_view(), "making the drafting view")[0]
        holder["result"] = place(holder["view"], origin, picked, grouped, spacing, length, run)

    # 10 lines per transaction under a progress bar, one change; cancelling undoes the placing (and a new view)
    err = batched("Place Lines", steps, TITLE)
    if err:
        if err != "cancelled":
            ec.alert("Nothing was placed: %s\n\nYour changes to line styles are still saved." % err, title=TITLE)
        return None
    return holder["view"], holder["result"][0], holder["result"][1]


def main():
    styles = ls.read_styles(doc)
    if not styles:
        ec.alert("This project has no line styles.", title=TITLE)
        return
    settings = load_settings()
    active = doc.ActiveView

    # Everything the tool changes is in one group: Close rolls the table's changes back, Save and Close / Place
    # keep them (one Undo).
    tg = TransactionGroup(doc, TITLE)
    tg.Start()
    placed_in = None
    try:
        window = LineAuditWindow(styles, settings, active)
        window.ShowDialog()
        if window.outcome is None:
            tg.RollBack()
            return
        settings["show_builtin"] = bool(window.builtin_box.IsChecked)
        settings["show_builtin_patterns"] = bool(window.pattern_builtin_box.IsChecked)
        settings["sort_column"], settings["sort_desc"] = window.sort_column, window.sort_desc
        if window.outcome == "place":
            _, grouped, spacing, length, target = window.result
            settings.update({"spacing": spacing, "length": length, "target": target})
            placed_in = run_place(window, settings, active)
        save_settings(settings)
        tg.Assimilate()
    except Exception:
        if tg.HasStarted() and not tg.HasEnded():
            tg.RollBack()
        raise

    if placed_in is None:
        return
    view, placed, skipped = placed_in
    if view.Id != active.Id:
        try:
            uidoc.ActiveView = view
        except Exception:
            pass
    ec.alert(summary(view, placed, skipped), title=TITLE)

main()
