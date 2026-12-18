# -*- coding: utf-8 -*-
# Text Style Audit script - version v2
# v2 - merge, delete, replace font, duplicate and edit of several styles, and placing the notes, run 10 elements per
#      transaction under a progress bar (still one change); cancelling from a bar undoes that change and the window
#      stays open
# v1 - new: places one text note of each chosen text style, one under the other and equally spaced, each reading
#      the style's name (optionally followed by sample text), in a new drafting view or the active view. Built like
#      Line Audit: a table of text styles with a filter, tick boxes, a preview, sorting by clicking a column header
#      (remembered; Font and Size add a header and a gap between groups), New Style / Duplicate / Edit / Delete /
#      Merge Selected, a Fonts tab (Replace Selected), and Place / Save and Close / Close in one Undo.
__title__ = "Text Style\nAudit v2"
__doc__ = ("Places one text note of each text style, one under the other and equally spaced, each reading the "
           "style's name in that style - to review a template's text styles at a glance.\n\n"
           "Tick the styles to place in the table and click a column header to sort it: notes are placed in the "
           "order shown. Sorting by Font or Size adds a header and a gap between fonts (sizes). Set the spacing "
           "between notes as a distance on paper and, if you like, sample text to follow each name. Then place "
           "them in a new drafting view (named Text Style Audit) or in the active view, where you pick the "
           "top-left start point. One Undo removes everything.\n\n"
           "Merge Selected combines the highlighted text styles into one: their text notes and schedule text move "
           "onto it and the others are deleted. It is named <Size> <Font> <Bold> ... unless you type another "
           "name; if their looks differ you choose which one to keep.\n\n"
           "New Style, Duplicate Selected, Edit Selected (or double-click a row) and Delete Selected create, copy, "
           "rename, restyle and delete text styles; a deleted style's notes move to a style you pick.\n\n"
           "The Fonts tab lists every font the text styles use, how many styles and notes use it and whether it "
           "is installed on this computer; Replace Selected switches the styles using the highlighted fonts to "
           "another font. Gray rows use a font that isn't installed on this computer.\n\n"
           "Changes made in the table are kept only by Place (keeps them and places the notes) or Save and Close; "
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
    XYZ, Plane, SketchPlane, Transaction, TransactionGroup, FilteredElementCollector, View, ViewDrafting,
    ViewFamily, ViewFamilyType, ViewType, TextNote, TextNoteOptions, HorizontalTextAlignment, VerticalTextAlignment
)
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec                      # lib/ew_common.py
import text_styles as ts                    # lib/text_styles.py
import line_patterns as lpat                # lib/line_patterns.py (parse_inches)
import config_store as cs                   # lib/config_store.py

TITLE = "Text Style Audit"
VIEW_NAME = "Text Style Audit"
SETTINGS_FILE = "text_style_audit.json"     # %APPDATA%\pyRevit\EWTestSuite\ - last spacing, sample, choices
DEFAULT_SPACING = 0.125 / 12.0              # feet on paper between notes (1/8")
MAX_PAPER = 2.0                             # feet on paper - anything longer was surely typed in the wrong units
PREVIEW_TEXT = "AaBbCc 123"
TEXT_VIEW_TYPES = (ViewType.FloorPlan, ViewType.CeilingPlan, ViewType.AreaPlan, ViewType.EngineeringPlan,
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
        "sample": data.get("sample", u""),
        "unused_only": bool(data.get("unused_only", False)),
        "missing_fonts_only": bool(data.get("missing_fonts_only", False)),
        "sort_column": data.get("sort_column", "Text Style"),
        "sort_desc": bool(data.get("sort_desc", False)),
        "target": data.get("target", "new"),
    }


def save_settings(s):
    try:
        cs.write_json(cs.user_file(SETTINGS_FILE), s)
    except Exception:
        pass            # only remembers the last choices; never stop the tool for it


# ---------- Fonts on this computer ----------
_INSTALLED = []
_INSTALLED_LOWER = set()


def installed_fonts():
    """The font family names installed on this computer (A-Z), read once."""
    if not _INSTALLED:
        names = set()
        try:
            from System.Windows.Media import Fonts
            for fam in Fonts.SystemFontFamilies:
                names.add(fam.Source)
        except Exception:
            pass
        _INSTALLED.extend(sorted(names, key=lambda n: n.lower()))
        _INSTALLED_LOWER.update(n.lower() for n in names)
    return _INSTALLED


def is_installed(font):
    installed_fonts()
    return not _INSTALLED_LOWER or (font or u"").lower() in _INSTALLED_LOWER    # can't tell: gray nothing


# ---------- Views ----------
def takes_text(view):
    try:
        return view is not None and not view.IsTemplate and view.ViewType in TEXT_VIEW_TYPES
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
    return ec.commit(Transaction(doc, "Text Style Audit - work plane"), work)


# ---------- The style table ----------
WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Text Style Audit" Width="1080" Height="720" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Window.Resources>
        <Style x:Key="MissingRow" TargetType="DataGridRow">
            <Style.Triggers>
                <DataTrigger Binding="{Binding Missing}" Value="True">
                    <Setter Property="Background" Value="#E6E6E6"/>
                </DataTrigger>
            </Style.Triggers>
        </Style>
        <Style x:Key="Preview" TargetType="TextBlock">
            <Setter Property="VerticalAlignment" Value="Center"/>
            <Setter Property="FontSize" Value="13"/>
            <Style.Triggers>
                <DataTrigger Binding="{Binding Bold}" Value="True">
                    <Setter Property="FontWeight" Value="Bold"/>
                </DataTrigger>
                <DataTrigger Binding="{Binding Italic}" Value="True">
                    <Setter Property="FontStyle" Value="Italic"/>
                </DataTrigger>
                <DataTrigger Binding="{Binding Underline}" Value="True">
                    <Setter Property="TextDecorations" Value="Underline"/>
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
                   Text="Tick the text styles to place. One text note of each is placed, one under the other, reading the style's name, in the order shown - click a column header to sort (Font and Size group the notes with a header for each font / size). To change styles, highlight rows (Ctrl / Shift + click) and use the Text Styles buttons; double-click a row to edit it. Changes are kept only by Place or Save and Close - Close undoes them. Gray rows use a font that isn't installed on this computer."/>
        <TabControl Grid.Row="1">
        <TabItem Header="Text Styles">
        <Grid Margin="6">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <DockPanel Grid.Row="0" Margin="0,0,0,6" LastChildFill="False">
            <TextBlock Text="Filter:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
            <TextBox x:Name="filter_box" Width="200" TextChanged="filter_changed" DockPanel.Dock="Left"/>
            <CheckBox x:Name="unused_box" Content="Show only unused text styles" Margin="14,0,0,0"
                      VerticalAlignment="Center" Checked="filter_changed" Unchecked="filter_changed"
                      DockPanel.Dock="Left"/>
        </DockPanel>
        <DataGrid x:Name="grid" Grid.Row="1" AutoGenerateColumns="False" MouseDoubleClick="grid_double_click"
                  RowStyle="{StaticResource MissingRow}"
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
                <DataGridTextColumn Header="Text Style" Binding="{Binding Name}" IsReadOnly="True" Width="2*"/>
                <DataGridTemplateColumn Header="Preview" Width="120" CanUserSort="False">
                    <DataGridTemplateColumn.CellTemplate>
                        <DataTemplate>
                            <TextBlock Text="AaBbCc 123" Style="{StaticResource Preview}"
                                       FontFamily="{Binding Font}" Foreground="{Binding Swatch}"/>
                        </DataTemplate>
                    </DataGridTemplateColumn.CellTemplate>
                </DataGridTemplateColumn>
                <DataGridTextColumn Header="Font" Binding="{Binding Font}" IsReadOnly="True" Width="1.2*"/>
                <DataGridTextColumn Header="Size" Binding="{Binding Size}" IsReadOnly="True" Width="60"/>
                <DataGridTextColumn Header="Style" Binding="{Binding Style}" IsReadOnly="True" Width="1.1*"/>
                <DataGridTextColumn Header="Width" Binding="{Binding Width}" IsReadOnly="True" Width="50"/>
                <DataGridTemplateColumn Header="Color" Width="1.1*" SortMemberPath="ColorOrder">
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
                <DataGridTextColumn Header="Background" Binding="{Binding Background}" IsReadOnly="True" Width="85"/>
                <DataGridTextColumn Header="Border" Binding="{Binding BorderText}" IsReadOnly="True" Width="55"/>
                <DataGridTextColumn Header="Notes" Binding="{Binding Notes}" IsReadOnly="True" Width="55"/>
                <DataGridTextColumn Header="Schedules" Binding="{Binding Schedules}" IsReadOnly="True" Width="70"/>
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
                <TextBlock Text="Text Styles:" VerticalAlignment="Center" Margin="0,0,8,0" DockPanel.Dock="Left"/>
                <Button Content="New Style" Width="90" Margin="0,0,8,0" Click="new_click" DockPanel.Dock="Left"/>
                <Button Content="Duplicate Selected" Width="125" Margin="0,0,8,0" Click="duplicate_click"
                        DockPanel.Dock="Left" ToolTip="Copy the highlighted styles (one: edit the copy before it is made)"/>
                <Button Content="Edit Selected" Width="100" Margin="0,0,8,0" Click="edit_click" DockPanel.Dock="Left"
                        ToolTip="Rename or change the font, size, style, color ... of the highlighted styles"/>
                <Button Content="Delete Selected" Width="110" Margin="0,0,8,0" Click="delete_click"
                        DockPanel.Dock="Left" ToolTip="Delete the highlighted styles (their notes move to a style you pick)"/>
                <Button Content="Merge Selected" Width="110" Click="merge_click" DockPanel.Dock="Left"
                        ToolTip="Merge the text styles highlighted in the table into one style"/>
                <TextBlock x:Name="changes_text" VerticalAlignment="Center" DockPanel.Dock="Right"/>
            </DockPanel>
        </StackPanel>
        </Grid>
        </TabItem>
        <TabItem Header="Fonts">
        <Grid Margin="6">
            <Grid.RowDefinitions>
                <RowDefinition Height="Auto"/>
                <RowDefinition Height="*"/>
                <RowDefinition Height="Auto"/>
            </Grid.RowDefinitions>
            <DockPanel Grid.Row="0" Margin="0,0,0,6" LastChildFill="False">
                <TextBlock Text="Filter:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
                <TextBox x:Name="font_filter_box" Width="200" TextChanged="font_filter_changed"
                         DockPanel.Dock="Left"/>
                <CheckBox x:Name="missing_box" Content="Show only fonts not installed on this computer"
                          Margin="14,0,0,0" VerticalAlignment="Center" Checked="font_filter_changed"
                          Unchecked="font_filter_changed" DockPanel.Dock="Left"/>
                <TextBlock Text="Click a column header to sort." VerticalAlignment="Center" Foreground="Gray"
                           DockPanel.Dock="Right"/>
            </DockPanel>
            <DataGrid x:Name="font_grid" Grid.Row="1" AutoGenerateColumns="False" IsReadOnly="True"
                      RowStyle="{StaticResource MissingRow}" MouseDoubleClick="font_double_click"
                      CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                      SelectionMode="Extended" SelectionUnit="FullRow"
                      GridLinesVisibility="All" HeadersVisibility="Column">
                <DataGrid.Columns>
                    <DataGridTextColumn Header="Font" Binding="{Binding Font}" Width="1.5*"/>
                    <DataGridTemplateColumn Header="Preview" Width="2*" CanUserSort="False">
                        <DataGridTemplateColumn.CellTemplate>
                            <DataTemplate>
                                <TextBlock Text="AaBbCc 123 The quick brown fox" FontFamily="{Binding Font}"
                                           FontSize="13" VerticalAlignment="Center"/>
                            </DataTemplate>
                        </DataGridTemplateColumn.CellTemplate>
                    </DataGridTemplateColumn>
                    <DataGridTextColumn Header="Text Styles" Binding="{Binding Styles}" Width="80"/>
                    <DataGridTextColumn Header="Notes" Binding="{Binding Notes}" Width="60"/>
                    <DataGridTextColumn Header="Installed" Binding="{Binding InstalledText}" Width="70"/>
                </DataGrid.Columns>
            </DataGrid>
            <DockPanel Grid.Row="2" LastChildFill="False" Margin="0,8,0,0">
                <TextBlock Text="Fonts:" VerticalAlignment="Center" Margin="0,0,8,0" DockPanel.Dock="Left"/>
                <Button Content="Replace Selected" Width="120" Click="font_replace_click" DockPanel.Dock="Left"
                        ToolTip="Switch every text style using the highlighted fonts to another font"/>
                <TextBlock x:Name="font_changes_text" VerticalAlignment="Center" DockPanel.Dock="Right"/>
            </DockPanel>
        </Grid>
        </TabItem>
        </TabControl>
        <Grid Grid.Row="2" Margin="0,10,0,0">
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="*"/>
                <ColumnDefinition Width="*"/>
            </Grid.ColumnDefinitions>
            <GroupBox Grid.Column="0" Header="Notes" Margin="0,0,6,0">
                <Grid Margin="6">
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="Auto"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" Text="Spacing on paper:" VerticalAlignment="Center" Margin="0,0,6,4"/>
                    <TextBox x:Name="spacing_box" Grid.Row="0" Grid.Column="1" Margin="0,0,0,4"/>
                    <TextBlock Grid.Row="1" Text="Sample text after the name:" VerticalAlignment="Center"
                               Margin="0,0,6,0"/>
                    <TextBox x:Name="sample_box" Grid.Row="1" Grid.Column="1"
                             ToolTip="Optional, e.g. The quick brown fox 0123456789"/>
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
                    ToolTip="Keep the changes made in the table and close without placing notes"/>
            <Button x:Name="place_btn" Content="Place" Width="80" Margin="0,0,8,0" IsDefault="True"
                    Click="place_click" DockPanel.Dock="Right"
                    ToolTip="Keep the changes made in the table and place the ticked text styles"/>
        </DockPanel>
    </Grid>
</Window>
"""


# header -> DataView sort ({d} = ASC / DESC); ties go by name
SORTS = {
    "Place": "Place {d}, AlphaOrder ASC",
    "Text Style": "AlphaOrder {d}",
    "Font": "FontOrder {d}",
    "Size": "SizeOrder {d}",
    "Style": "StyleOrder {d}",
    "Width": "WidthOrder {d}",
    "Color": "ColorOrder {d}",
    "Background": "Background {d}, AlphaOrder ASC",
    "Border": "BorderText {d}, AlphaOrder ASC",
    "Notes": "Notes {d}, AlphaOrder ASC",
    "Schedules": "Schedules {d}, AlphaOrder ASC",
}
GROUPED = {"Font": "font", "Size": "size"}      # sorts that place a header and a gap between groups


def _swatch(rgb):
    return "#%02X%02X%02X" % tuple(rgb)


def _positions(styles, key):
    order = sorted(range(len(styles)), key=lambda i: (key(styles[i]), ts.alpha_order(styles[i])))
    return dict((i, n) for n, i in enumerate(order))


def style_label(s):
    return u"%s   |   %s %s %s   |   %d note%s" % (s.name, ts.size_text(s.size), s.font, ts.style_text(s),
                                                   s.notes, "" if s.notes == 1 else "s")


class TextAuditWindow(forms.WPFWindow):
    """.result = (ticked TextStyles, group_by, spacing, sample, target 'new' / 'active') after Place, else None."""
    def __init__(self, styles, settings, active_view):
        self.table = None                           # events fire while the XAML loads
        self.font_view = None
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.result = None
        self.leaving = False                        # True once Place / Save and Close / a confirmed Close
        self.outcome = None                         # 'place', 'save' or None (close without saving)
        self.changes = 0                            # table edits made (undone by Close)

        table = DataTable("styles")
        for col, typ in (("Place", Boolean), ("Index", Int32), ("Name", String), ("Font", String),
                         ("Size", String), ("Style", String), ("Bold", Boolean), ("Italic", Boolean),
                         ("Underline", Boolean), ("Width", String), ("Swatch", String), ("Color", String),
                         ("Background", String), ("BorderText", String), ("Notes", Int32), ("Schedules", Int32),
                         ("Used", Int32), ("Missing", Boolean), ("AlphaOrder", Int32), ("FontOrder", Int32),
                         ("SizeOrder", Int32), ("StyleOrder", Int32), ("WidthOrder", Int32),
                         ("ColorOrder", Int32)):
            table.Columns.Add(col, clr.GetClrType(typ))
        self.table = table
        self._fill(styles, {})
        self.view = table.DefaultView
        self.grid.ItemsSource = self.view
        table.ColumnChanged += self._ticked_changed

        self.fonts = DataTable("fonts")
        for col, typ in (("Index", Int32), ("Font", String), ("Styles", Int32), ("Notes", Int32),
                         ("Missing", Boolean), ("InstalledText", String)):
            self.fonts.Columns.Add(col, clr.GetClrType(typ))
        self._fill_fonts()
        self.font_view = self.fonts.DefaultView
        self.font_view.Sort = "Font ASC"
        self.font_grid.ItemsSource = self.font_view
        self.Closing += self._closing
        self.PreviewKeyDown += self._key_down

        self.spacing_box.Text = ec.format_length(doc, settings["spacing"])
        self.sample_box.Text = settings["sample"] or u""
        self.unused_box.IsChecked = settings["unused_only"]
        self.missing_box.IsChecked = settings["missing_fonts_only"]
        self._filter_fonts()
        self._sort(settings["sort_column"], settings["sort_desc"])

        self.active_ok = takes_text(active_view)
        if self.active_ok:
            self.active_text.Text = "Active view (%s) - pick the start point" % active_view.Name
        else:
            self.active_text.Text = "Active view (this view can't take text notes)"
            self.active_radio.IsEnabled = False
        if settings["target"] == "active" and self.active_ok:
            self.active_radio.IsChecked = True
        else:
            self.new_radio.IsChecked = True
        self._refresh()
        self._show_changes()

    def _fill(self, styles, ticked):
        """(Re)fills the table. ticked: {type id: bool} to keep tick boxes across a refill (new rows: ticked)."""
        self.styles = styles
        alpha = _positions(styles, lambda s: 0)
        font = _positions(styles, ts.font_order)
        size = _positions(styles, ts.size_order)
        style = _positions(styles, lambda s: (ts.style_text(s) != u"Regular", ts.style_text(s)))   # Regular first
        width = _positions(styles, lambda s: round(s.width, 4))
        color = _positions(styles, ts.color_order)
        self.table.Rows.Clear()
        for i, s in enumerate(styles):
            self.table.Rows.Add(ticked.get(s.type_id, True), i, s.name, s.font, ts.size_text(s.size),
                                ts.style_text(s), s.bold, s.italic, s.underline, ts.width_text(s.width),
                                _swatch(s.rgb), ts.color_name(s.rgb), s.background, "Yes" if s.border else "No",
                                s.notes, s.schedules, s.used(), not is_installed(s.font), alpha[i], font[i],
                                size[i], style[i], width[i], color[i])

    def _fill_fonts(self):
        """The Fonts tab: every font the text styles use."""
        self.font_list = ts.fonts_in_use(self.styles)
        self.fonts.Rows.Clear()
        for i, (font, group, notes) in enumerate(self.font_list):
            ok = is_installed(font)
            self.fonts.Rows.Add(i, font, len(group), notes, not ok, "Yes" if ok else "No")

    # --- fonts tab ---
    def _filter_fonts(self):
        if self.font_view is None:
            return
        parts = []
        if self.missing_box.IsChecked:
            parts.append("Missing = true")
        text = (self.font_filter_box.Text or "").strip()
        if text:
            parts.append("Font LIKE '%%%s%%'" % ec.like_text(text))
        self.font_view.RowFilter = " AND ".join(parts)

    def font_filter_changed(self, sender, args):
        self._filter_fonts()

    def font_double_click(self, sender, args):
        if self.font_grid.SelectedItems.Count >= 1:
            self.font_replace_click(sender, args)

    def font_replace_click(self, sender, args):
        chosen = [self.font_list[int(item.Row["Index"])] for item in self.font_grid.SelectedItems]
        if not chosen:
            ec.alert("Highlight one or more fonts in the table, then click Replace Selected.",
                     title="Replace Selected")
            return
        gone = set(f.lower() for f, _, _ in chosen)
        options = [n for n in installed_fonts() if n.lower() not in gone]
        if not options:
            options = sorted(set(f for f, _, _ in self.font_list if f.lower() not in gone), key=lambda n: n.lower())
        picked = forms.SelectFromList.show(options, title="Replace Selected - which font should they use instead?",
                                           multiselect=False, button_name="Use This Font")
        if not picked:
            return
        styles = [s for _, group, _ in chosen for s in group]
        msg = u"Switch %d text style%s from %s to %s?\n\n%s" % (
            len(styles), "" if len(styles) == 1 else "s", u", ".join(f for f, _, _ in chosen), picked,
            u"\n".join(s.name for s in sorted(styles, key=ts.alpha_order)))
        if not ec.alert(msg, title="Replace Selected", yes=True, no=True):
            return
        holder = {}

        def steps(run):
            holder["res"] = ts.replace_font(doc, styles, picked, run)
        if not self._run_batched("Replace Font", steps, "Replace Selected"):
            self._changed(holder["res"], u"%d text style(s) now use %s." % (holder["res"]["moved"], picked),
                          "Replace Selected", always_report=False)

    # --- filtering, order, counts ---
    def _refresh(self):
        if self.table is None:
            return
        parts = []
        if self.unused_box.IsChecked:
            parts.append("Used = 0")
        text = (self.filter_box.Text or "").strip()
        if text:
            like = ec.like_text(text)
            parts.append("(Name LIKE '%%%s%%' OR Font LIKE '%%%s%%')" % (like, like))
        self.view.RowFilter = " AND ".join(parts)
        self._update_count()

    def _sort(self, header, desc):
        """Sorts the table by a column (ties by name) and shows the arrow in its header."""
        from System.ComponentModel import ListSortDirection
        if header not in SORTS:
            header, desc = "Text Style", False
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

    def group_by(self):
        return GROUPED.get(self.sort_column)

    def _picked_rows(self):
        """The ticked rows in the table's sort order - filters or not."""
        from System.Data import DataView
        dv = DataView(self.table)
        dv.Sort = self.view.Sort
        return [item.Row for item in dv if bool(item.Row["Place"])]

    def _update_count(self):
        n = len(self._picked_rows())
        self.count_text.Text = "%d text style%s ticked" % (n, "" if n == 1 else "s")
        self.place_btn.IsEnabled = n > 0

    def _ticked_changed(self, sender, args):
        if args.Column.ColumnName == "Place":
            self._update_count()

    def filter_changed(self, sender, args):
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

    # --- changes ---
    def _selected(self):
        return [self.styles[int(item.Row["Index"])] for item in self.grid.SelectedItems]

    def _changed(self, res, report, title, always_report=True):
        """After a change: count it, re-read the styles into the table, report (always when there are problems)."""
        self.changes += 1
        ticked = dict((s.type_id, bool(r["Place"])) for s, r in zip(self.styles, self.table.Rows))
        self._fill(ts.read_styles(doc), ticked)
        self._fill_fonts()
        self._refresh()
        self._filter_fonts()
        self._show_changes()
        if res and res["problems"]:
            ec.alert(report + u"\n\nProblems:\n" + u"\n".join(res["problems"]), title=title)
        elif always_report:
            ec.alert(report, title=title)

    def _show_changes(self):
        self.changes_text.Text = ("%d unsaved change%s" % (self.changes, "" if self.changes == 1 else "s")
                                  if self.changes else "")
        self.font_changes_text.Text = self.changes_text.Text

    def _run(self, name, work, title):
        """work() in a transaction; the error text (shown) or None."""
        err = ec.commit(Transaction(doc, "Text Style Audit - " + name), work)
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

    # --- merging ---
    def _pick_keeper(self, chosen):
        """The style whose look the merged style keeps. None if cancelled."""
        ranked = sorted(chosen, key=lambda s: (-s.used(), ts.alpha_order(s)))
        if len(set(s.look() for s in chosen)) == 1:
            return ranked[0]                        # all look the same: keep the most used
        labels = [style_label(s) for s in ranked]
        picked = forms.SelectFromList.show(labels, title="Merge Selected - which look should the merged style keep?",
                                           multiselect=False, button_name="Use This Look")
        return ranked[labels.index(picked)] if picked else None

    def _ask_name(self, keeper, chosen):
        """The merged style's name, checked. None if cancelled."""
        text = ts.default_name(keeper)
        while True:
            text = forms.ask_for_string(default=text, title="Merge Selected",
                                        prompt="Name of the merged text style (default <Size> <Font> <Bold> ...):")
            if text is None:
                return None
            text = text.strip()
            problem = ts.check_name(text, self.styles, chosen)
            if problem is None:
                return text
            ec.alert(problem, title="Merge Selected")

    def merge_click(self, sender, args):
        chosen = self._selected()
        if len(chosen) < 2:
            ec.alert("Highlight two or more text styles in the table (Ctrl / Shift + click the rows), then click "
                     "Merge Selected.", title="Merge Selected")
            return
        keeper = self._pick_keeper(chosen)
        if keeper is None:
            return
        name = self._ask_name(keeper, chosen)
        if name is None:
            return
        others = [s for s in chosen if s is not keeper]
        moving = sum(s.used() for s in others)
        msg = (u"Merge %d text styles into '%s' (%s %s %s)?\n\nKept: %s%s\nDeleted: %s\nNotes and schedule "
               u"settings moved onto it: %d" %
               (len(chosen), name, ts.size_text(keeper.size), keeper.font, ts.style_text(keeper), keeper.name,
                u" (renamed)" if name != keeper.name else u"", u", ".join(s.name for s in others), moving))
        if not ec.alert(msg, title="Merge Selected", yes=True, no=True):
            return
        holder = {}

        def steps(run):
            holder["res"] = ts.merge(doc, keeper, others, name, run)
        if not self._run_batched("Merge Text Styles", steps, "Merge Selected"):
            res = holder["res"]
            self._changed(res, u"Merged into '%s': %d note(s) / schedule setting(s) moved, %d style(s) deleted." %
                          (name, res["moved"], len(res["deleted"])), "Merge Selected")

    # --- new / duplicate / edit / delete ---
    def new_click(self, sender, args):
        editor = StyleEditor("New Text Style", [], self.styles)
        editor.ShowDialog()
        r = editor.result
        if r is None:
            return
        holder = {}

        def work():
            holder["res"] = ts.create_style(doc, r["look"], r["name"])
        if not self._run("New Text Style", work, "New Style"):
            self._changed(holder["res"], u"Created '%s'." % r["name"], "New Style", always_report=False)

    def duplicate_click(self, sender, args):
        chosen = self._selected()
        if not chosen:
            ec.alert("Highlight one or more text styles in the table, then click Duplicate Selected.",
                     title="Duplicate Selected")
            return
        if len(chosen) == 1:
            editor = StyleEditor("Duplicate Text Style", [], self.styles, source=chosen[0])
            editor.ShowDialog()
            r = editor.result
            if r is None:
                return
            holder = {}

            def work():
                holder["res"] = ts.duplicate_style(doc, chosen[0], r["name"], r["look"])
            if not self._run("Duplicate Text Style", work, "Duplicate Selected"):
                self._changed(holder["res"], u"Created '%s'." % r["name"], "Duplicate Selected", always_report=False)
            return
        taken = [s.name for s in self.styles]
        plan = []
        for st in chosen:
            name = ts.copy_name(st.name, taken)
            taken.append(name)
            plan.append((st, name))
        holder = {}

        def steps(run):
            res = ts._result()
            for one in run(plan, lambda job: ts.duplicate_style(doc, job[0], job[1]), "duplicating style"):
                res["problems"].extend(one["problems"])
            holder["res"] = res
        if not self._run_batched("Duplicate Text Styles", steps, "Duplicate Selected"):
            self._changed(holder["res"], u"Created %d copies:\n%s" % (len(plan), u"\n".join(n for _, n in plan)),
                          "Duplicate Selected")

    def grid_double_click(self, sender, args):
        if self.grid.SelectedItems.Count == 1:
            self.edit_click(sender, args)

    def edit_click(self, sender, args):
        chosen = self._selected()
        if not chosen:
            ec.alert("Highlight one or more text styles in the table (click a row; Ctrl / Shift + click for "
                     "more), then click Edit Selected.", title="Edit Selected")
            return
        title = "Edit Text Style" if len(chosen) == 1 else "Edit %d Text Styles" % len(chosen)
        editor = StyleEditor(title, chosen, self.styles)
        editor.ShowDialog()
        r = editor.result
        if r is None:
            return
        holder = {}

        def steps(run):
            res = ts._result()
            for one in run(chosen, lambda st: ts.set_look(doc, st, r["look"]), "editing style"):
                res["problems"].extend(one["problems"])
            if len(chosen) == 1 and r["name"] and r["name"] != chosen[0].name:
                run(chosen, lambda st: ts.rename_style(doc, st, r["name"], result=res), "renaming style")
            holder["res"] = res
        if not self._run_batched("Edit Text Styles", steps, "Edit Selected"):
            self._changed(holder["res"], u"Updated %d text style%s." % (len(chosen), "" if len(chosen) == 1 else "s"),
                          "Edit Selected", always_report=False)

    def delete_click(self, sender, args):
        chosen = self._selected()
        if not chosen:
            ec.alert("Highlight one or more text styles in the table, then click Delete Selected.",
                     title="Delete Selected")
            return
        if len(chosen) >= len(self.styles):
            ec.alert("A project needs at least one text style, so they can't all be deleted.",
                     title="Delete Selected")
            return
        used = [s for s in chosen if s.used()]
        replacement = None
        if used:
            gone = set(id(s) for s in chosen)
            options = sorted([s for s in self.styles if id(s) not in gone], key=ts.alpha_order)
            labels = [style_label(s) for s in options]
            n = sum(s.used() for s in used)
            picked = forms.SelectFromList.show(
                labels, title="Delete Selected - move their %d note(s) / schedule setting(s) to which style?" % n,
                multiselect=False, button_name="Move Them Here")
            if not picked:
                return
            replacement = options[labels.index(picked)]
        msg = u"Delete %d text style%s?\n\n%s" % (len(chosen), "" if len(chosen) == 1 else "s",
                                                   u"\n".join(s.name for s in chosen))
        if replacement is not None:
            msg += u"\n\nTheir %d note(s) / schedule setting(s) move to '%s'." % (sum(s.used() for s in used),
                                                                                 replacement.name)
        if not ec.alert(msg, title="Delete Selected", yes=True, no=True):
            return
        holder = {}

        def steps(run):
            holder["res"] = ts.delete_styles(doc, chosen, replacement, run)
        if not self._run_batched("Delete Text Styles", steps, "Delete Selected"):
            res = holder["res"]
            self._changed(res, u"Deleted %d text style(s); %d note(s) / schedule setting(s) moved." %
                          (len(res["deleted"]), res["moved"]), "Delete Selected", always_report=False)

    # --- closing ---
    def _key_down(self, sender, args):
        if str(args.Key) == "Escape":           # by name: Key needs WindowsBase loaded
            args.Handled = True
            self.Close()                            # _closing asks to confirm

    def _closing(self, sender, args):
        """Close, Esc or the window's X: confirm before closing without saving."""
        if self.leaving:
            return
        sub = "Nothing will be saved and no notes will be placed."
        if self.changes:
            sub += " Your %d change%s to text styles will be undone." % (self.changes,
                                                                        "" if self.changes == 1 else "s")
        if ec.alert("Cancel %s?" % TITLE, sub_msg=sub, title=TITLE,
                    options=[ec.CANCEL_TOOL, ec.GO_BACK]) != ec.GO_BACK:
            self.leaving, self.outcome = True, None
        else:
            args.Cancel = True

    # --- finishing ---
    def place_click(self, sender, args):
        value = ec.parse_length(doc, self.spacing_box.Text)
        if value is None or value < 0:
            ec.alert("Couldn't read the spacing '%s'. Type a distance on paper, e.g. 1/8\" or 3mm." %
                     self.spacing_box.Text, title=TITLE)
            return
        if value > MAX_PAPER:
            ec.alert("The spacing '%s' is over %s on paper - did you mean inches (add \")?" %
                     (self.spacing_box.Text, ec.format_length(doc, MAX_PAPER)), title=TITLE)
            return
        picked = [self.styles[int(r["Index"])] for r in self._picked_rows()]
        if not picked:
            ec.alert("Tick at least one text style.", title=TITLE)
            return
        target = "active" if (self.active_radio.IsChecked and self.active_ok) else "new"
        self.result = (picked, self.group_by(), value, (self.sample_box.Text or u"").strip(), target)
        self.leaving, self.outcome = True, "place"
        self.Close()

    def save_click(self, sender, args):
        self.leaving, self.outcome = True, "save"
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()                                # Close: _closing asks to confirm, then undoes the changes


# ---------- The style editor (New Style / Duplicate / Edit Selected) ----------
KEEP = "(keep each)"

EDITOR_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Text Style" Width="460" SizeToContent="Height" WindowStartupLocation="CenterScreen"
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
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock x:Name="note_text" Grid.Row="0" Grid.ColumnSpan="2" TextWrapping="Wrap" Margin="0,0,0,10"/>
        <TextBlock Grid.Row="1" Text="Name:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <TextBox x:Name="name_box" Grid.Row="1" Grid.Column="1" Margin="0,0,0,6"/>
        <TextBlock Grid.Row="2" Text="Font:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <ComboBox x:Name="font_box" Grid.Row="2" Grid.Column="1" Margin="0,0,0,6" IsEditable="True"
                  SelectionChanged="look_changed" LostFocus="look_changed"/>
        <TextBlock Grid.Row="3" Text="Size on paper:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <TextBox x:Name="size_box" Grid.Row="3" Grid.Column="1" Margin="0,0,0,6" LostFocus="look_changed"
                 ToolTip="e.g. 3/32&quot; (a plain number is inches)"/>
        <TextBlock Grid.Row="4" Text="Width factor:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <TextBox x:Name="width_box" Grid.Row="4" Grid.Column="1" Margin="0,0,0,6" LostFocus="look_changed"/>
        <TextBlock Grid.Row="5" Text="Style:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <StackPanel Grid.Row="5" Grid.Column="1" Orientation="Horizontal" Margin="0,0,0,6">
            <CheckBox x:Name="bold_box" Content="Bold" Margin="0,0,14,0" Click="look_changed"/>
            <CheckBox x:Name="italic_box" Content="Italic" Margin="0,0,14,0" Click="look_changed"/>
            <CheckBox x:Name="underline_box" Content="Underline" Click="look_changed"/>
        </StackPanel>
        <TextBlock Grid.Row="6" Text="Color:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <DockPanel Grid.Row="6" Grid.Column="1" Margin="0,0,0,6" LastChildFill="False">
            <Border x:Name="swatch" Width="30" Height="16" BorderBrush="Gray" BorderThickness="1" Margin="0,0,8,0"
                    DockPanel.Dock="Left"/>
            <TextBlock x:Name="color_text" VerticalAlignment="Center" DockPanel.Dock="Left"/>
            <Button Content="Choose Color..." Width="110" Click="color_click" DockPanel.Dock="Right"/>
        </DockPanel>
        <TextBlock Grid.Row="7" Text="Background:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <ComboBox x:Name="background_box" Grid.Row="7" Grid.Column="1" Margin="0,0,0,6"/>
        <TextBlock Grid.Row="8" Text="Border:" VerticalAlignment="Center" Margin="0,0,10,6"/>
        <CheckBox x:Name="border_box" Grid.Row="8" Grid.Column="1" Content="Show border" Margin="0,0,0,6"
                  VerticalAlignment="Center"/>
        <Border Grid.Row="9" Grid.ColumnSpan="2" BorderBrush="LightGray" BorderThickness="1" Padding="6"
                Margin="0,4,0,0">
            <TextBlock x:Name="preview" Text="AaBbCc 123 The quick brown fox" FontSize="16"/>
        </Border>
        <DockPanel Grid.Row="10" Grid.ColumnSpan="2" Margin="0,12,0,0" LastChildFill="False">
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
    """Name and look of a new style (editing=[]), one style, or several (name locked; parts left at '(keep each)'
    or a half-ticked box stay as they are). source: the style a copy starts from (Duplicate Selected).
    .result = {'name', 'look'} - look parts None are left alone - or None if cancelled."""
    def __init__(self, title, editing, all_styles, source=None):
        self.ready = False                          # events fire while the XAML loads
        forms.WPFWindow.__init__(self, EDITOR_XAML, literal_string=True)
        self.Title = title
        self.editing = editing
        self.all_styles = all_styles
        self.result = None
        many = len(editing) > 1

        if source is not None:
            look = source.look_dict()
            self.note_text.Text = "A copy of '%s'. Change anything before it is made." % source.name
        elif not editing:
            look = dict(ts.DEFAULT_LOOK)
            self.note_text.Text = "The name fills in as <Size> <Font> <Bold> ... until you type your own."
        else:
            look = dict((k, _common(getattr(s, k) for s in editing)) for k in ts.LOOK_KEYS)
            if look["font"] is None:
                fonts = set(s.font.lower() for s in editing)
                look["font"] = editing[0].font if len(fonts) == 1 else None
            self.note_text.Text = (("Changes apply to all %d styles; parts left at %s (or a half-ticked box) stay "
                                    "as they are. Names can only be changed one style at a time." %
                                    (len(editing), KEEP)) if many else
                                   "The name follows <Size> <Font> <Bold> ... while it matches it.")

        fonts = list(installed_fonts())
        known = set(f.lower() for f in fonts)
        for s in all_styles:
            if s.font and s.font.lower() not in known:
                fonts.append(s.font)
                known.add(s.font.lower())
        fonts.sort(key=lambda f: f.lower())
        self.font_box.ItemsSource = ([KEEP] if look["font"] is None else []) + fonts
        self.font_box.Text = KEEP if look["font"] is None else look["font"]
        self.size_box.Text = KEEP if look["size"] is None else ts.size_text(look["size"])
        self.width_box.Text = KEEP if look["width"] is None else ts.width_text(look["width"])
        for box, key in ((self.bold_box, "bold"), (self.italic_box, "italic"), (self.underline_box, "underline"),
                         (self.border_box, "border")):
            box.IsThreeState = look[key] is None
            box.IsChecked = look[key]               # None: half-ticked (keep each)
        self.background_box.ItemsSource = ([KEEP] if look["background"] is None else []) + [ts.OPAQUE, ts.TRANSPARENT]
        self.background_box.SelectedItem = KEEP if look["background"] is None else look["background"]
        self.rgb = look["rgb"]

        if many:
            self.name_box.Text = "(each keeps its name)"
            self.name_box.IsEnabled = False
        elif source is not None:
            self.name_box.Text = ts.copy_name(source.name, [s.name for s in all_styles])
        else:
            self.name_box.Text = editing[0].name if editing else (self._auto_name() or u"")
        self.last_auto = self._auto_name()
        self.ready = True
        self._show_color()
        self._show_preview()
        self.PreviewKeyDown += self._key_down

    def _look(self, strict=False):
        """The look as set: parts at '(keep each)' are None. strict: raise ValueError for a size or width that
        can't be read (otherwise None)."""
        picked = self.font_box.SelectedItem              # a pick from the list (Text lags behind it)
        font = (picked if picked is not None else (self.font_box.Text or u"")).strip()
        size_text, width_text = (self.size_box.Text or "").strip(), (self.width_box.Text or "").strip()
        size = None if size_text == KEEP else lpat.parse_inches(size_text)
        try:
            width = None if width_text == KEEP else float(width_text)
        except ValueError:
            width = None
        if strict:
            if size_text != KEEP and (size is None or size <= 0):
                raise ValueError("Couldn't read the size '%s'. Type it in inches on paper, e.g. 3/32\"." % size_text)
            if width_text != KEEP and (width is None or width <= 0):
                raise ValueError("Couldn't read the width factor '%s'. Type a number, e.g. 1 or 0.8." % width_text)
        background = self.background_box.SelectedItem
        return {"font": None if font in (u"", KEEP) else font, "size": size, "width": width,
                "bold": self.bold_box.IsChecked, "italic": self.italic_box.IsChecked,
                "underline": self.underline_box.IsChecked, "rgb": self.rgb,
                "background": None if background in (None, KEEP) else str(background),
                "border": self.border_box.IsChecked}

    def _auto_name(self):
        look = self._look()
        if any(look[k] is None for k in ("font", "size", "width", "bold", "italic", "underline", "rgb")):
            return None
        return ts.default_name(ts.TextStyle(u"", **look))

    def _show_color(self):
        if self.rgb is None:
            self.color_text.Text = KEEP
            self.swatch.Background = None
        else:
            self.color_text.Text = ts.color_name(self.rgb)
            self.swatch.Background = SolidColorBrush(MediaColor.FromRgb(self.rgb[0], self.rgb[1], self.rgb[2]))

    def _show_preview(self):
        from System.Windows import FontWeights, FontStyles, TextDecorations
        from System.Windows.Media import FontFamily
        look = self._look()
        try:
            if look["font"]:
                self.preview.FontFamily = FontFamily(look["font"])
        except Exception:
            pass
        self.preview.FontWeight = FontWeights.Bold if look["bold"] else FontWeights.Normal
        self.preview.FontStyle = FontStyles.Italic if look["italic"] else FontStyles.Normal
        self.preview.TextDecorations = TextDecorations.Underline if look["underline"] else None
        rgb = look["rgb"] or (0, 0, 0)
        self.preview.Foreground = SolidColorBrush(MediaColor.FromRgb(rgb[0], rgb[1], rgb[2]))

    def _follow(self):
        """Keeps the name in step with the look while it still reads <Size> <Font> ..."""
        after = self._auto_name()
        if self.name_box.IsEnabled and after and (self.name_box.Text or "").strip() == self.last_auto:
            self.name_box.Text = after
        self.last_auto = after

    def look_changed(self, sender, args):
        if self.ready:
            self._follow()
            self._show_preview()

    def color_click(self, sender, args):
        picked = ec.pick_color(self.rgb or (0, 0, 0))
        if picked is None:
            return
        self.rgb = picked
        self._show_color()
        self.look_changed(sender, args)

    def ok_click(self, sender, args):
        try:
            look = self._look(strict=True)
        except ValueError as ex:
            ec.alert(str(ex), title=self.Title)
            return
        name = None
        if self.name_box.IsEnabled:
            name = (self.name_box.Text or "").strip()
            problem = ts.check_name(name, self.all_styles, self.editing)
            if problem:
                ec.alert(problem, title=self.Title)
                return
        self.result = {"name": name, "look": look}
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()

    def _key_down(self, sender, args):
        if str(args.Key) == "Escape":
            args.Handled = True
            self.Close()


# ---------- Placing ----------
def text_options(type_id):
    opts = TextNoteOptions(type_id)
    opts.HorizontalAlignment = HorizontalTextAlignment.Left
    try:
        opts.VerticalAlignment = VerticalTextAlignment.Top
    except Exception:
        pass
    return opts


def note_height(view, note, fallback):
    """How far the note reaches down the view (model units), from its bounding box; fallback if unreadable."""
    try:
        doc.Regenerate()
        bb = note.get_BoundingBox(view)
        up = view.UpDirection
        if view.ViewType == ViewType.DraftingView or view.ViewType == ViewType.DrawingSheet:
            up = XYZ.BasisY
        h = abs((bb.Max - bb.Min).DotProduct(up))
        return h if h > 1e-9 else fallback
    except Exception:
        return fallback


def place(view, origin, styles, group_by, spacing, sample, run=None):
    """Places the notes (and group headers) in view from origin (top-left), one under the other, spacing apart
    on paper. Returns ([placed], [(TextStyle, reason)]). run(items, fn, label): how the notes are worked through
    (batched: 10 per transaction under a progress bar); without it, all at once inside the caller's transaction."""
    run = run or (lambda items, fn, label: [fn(i) for i in items])
    scale = view_scale(view)
    up = view.UpDirection
    if view.ViewType == ViewType.DraftingView or view.ViewType == ViewType.DrawingSheet:
        up = XYZ.BasisY
    gap = spacing * scale
    header_type = ts.default_type(doc)
    placed, skipped = [], []
    state = {"y": 0.0}          # where the next note goes, carried from batch to batch

    def one(entry):
        kind, payload = entry
        if kind == "gap":
            state["y"] += gap
            return
        if kind == "header":
            if header_type is None:
                return
            note = TextNote.Create(doc, view.Id, origin - up.Multiply(state["y"]), payload,
                                   text_options(header_type.Id))
            state["y"] += note_height(view, note, ts.DEFAULT_LOOK["size"] * scale * 1.5) + gap
            return
        text = payload.name + ((u"   " + sample) if sample else u"")
        try:
            note = TextNote.Create(doc, view.Id, origin - up.Multiply(state["y"]), text,
                                   text_options(ec.element_id(payload.type_id)))
        except Exception as ex:
            skipped.append((payload, u"%s" % ex))
            return
        state["y"] += note_height(view, note, max(payload.size, 1.0 / 96.0) * scale * 1.5) + gap
        placed.append(payload)
    run(list(ts.plan(styles, group_by)), one, "placing note")
    return placed, skipped


def pick_start(view):
    """The top-left start point picked in the active view; None if cancelled. Raises if Revit can't pick there."""
    try:
        return uidoc.Selection.PickPoint(ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
                                         ObjectSnapTypes.Nearest,
                                         "Text Style Audit: pick the top-left start point for the notes")
    except OperationCanceledException:
        return None


def summary(view, placed, skipped):
    msg = "Placed %d text style%s in '%s'." % (len(placed), "" if len(placed) == 1 else "s", view.Name)
    if skipped:
        lines = [u"%s: %s" % (s.name, why) for s, why in sorted(skipped, key=lambda p: ts.alpha_order(p[0]))]
        more = "\n...and %d more" % (len(lines) - 15) if len(lines) > 15 else ""
        msg += "\n\nCouldn't place %d style(s):\n%s%s" % (len(skipped), "\n".join(lines[:15]), more)
    return msg


def ask_pick_again():
    """Picking the start point was cancelled: True to pick again, False to stop placing (changes stay saved)."""
    return ec.alert("Cancel %s?" % TITLE, sub_msg="No notes will be placed. Your changes to text styles are still "
                                                   "saved.",
                    title=TITLE, options=[ec.CANCEL_TOOL, ec.GO_BACK]) == ec.GO_BACK


def batched(name, steps, title):
    """steps(run) inside one transaction group named 'Text Style Audit - <name>': run(items, fn, label) works
    through items 10 per transaction under a progress bar and returns fn's results. None when done, "cancelled"
    (all of it rolled back) or the error (all of it rolled back)."""
    group = TransactionGroup(doc, "Text Style Audit - " + name)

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


def run_place(window, active):
    """Places the ticked styles inside the tool's transaction group. Returns (view, placed, skipped) or None."""
    picked, group_by, spacing, sample, target = window.result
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
                ec.alert("Couldn't pick a point in '%s':\n%s\n\nYour changes to text styles are still saved." %
                         (view.Name, ex), title=TITLE)
                return None
            if origin is None and not ask_pick_again():
                return None

    def steps(run):
        if target == "new":
            holder["view"] = run([0], lambda _: new_drafting_view(), "making the drafting view")[0]
        holder["result"] = place(holder["view"], origin, picked, group_by, spacing, sample, run)

    # 10 notes per transaction under a progress bar, one change; cancelling undoes the placing (and a new view)
    err = batched("Place Notes", steps, TITLE)
    if err:
        if err != "cancelled":
            ec.alert("Nothing was placed: %s\n\nYour changes to text styles are still saved." % err, title=TITLE)
        return None
    return holder["view"], holder["result"][0], holder["result"][1]


def main():
    styles = ts.read_styles(doc)
    if not styles:
        ec.alert("This project has no text styles.", title=TITLE)
        return
    settings = load_settings()
    active = doc.ActiveView

    # Everything the tool changes is in one group: Close rolls the table's changes back, Save and Close / Place
    # keep them (one Undo).
    tg = TransactionGroup(doc, TITLE)
    tg.Start()
    placed_in = None
    try:
        window = TextAuditWindow(styles, settings, active)
        window.ShowDialog()
        if window.outcome is None:
            tg.RollBack()
            return
        settings["unused_only"] = bool(window.unused_box.IsChecked)
        settings["missing_fonts_only"] = bool(window.missing_box.IsChecked)
        settings["sort_column"], settings["sort_desc"] = window.sort_column, window.sort_desc
        if window.outcome == "place":
            _, group_by, spacing, sample, target = window.result
            settings.update({"spacing": spacing, "sample": sample, "target": target})
            placed_in = run_place(window, active)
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
