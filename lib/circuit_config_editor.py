# -*- coding: utf-8 -*-
# circuit_config_editor module - version v21
# Change log (last change first):
#   v21 - Auto Circuit Config: click a column header to sort by it, again to reverse (families keep their types under
#         them; the Sort by box follows); _sort_rows uses ew_common.sort_grouped.
#   v20 - Auto Circuit Config v19: Detect Types popups are sub-menus (no cancel check); close asks Save Changes to
#         ...? Yes / No / Cancel
#   v19 - Auto Circuit Config v18: Save / Save and Close / Close buttons; Close with unsaved changes asks Save and
#         Close / Close Without Saving / Keep Editing
#   v18 - Auto Circuit - SLC / NAC / Voice: cancel check: closing or Esc on a popup that ends the tool asks 'Cancel
#         <tool>?' (Cancel the Tool / Go Back) first, via ew_common's choose / select_from_list / ask_string /
#         pick_or_cancel / until_answered.
#   v17 - Auto Circuit Config v16: families and types not loaded in this project are hidden by default (still saved);
#         'Show families not in this project' shows them, as does choosing '(not in project)' in the Category filter.
"""The Auto Circuit Config window (lib/circuit_config.py holds the settings). show_editor(doc).

Family Defaults tab: every Fire Alarm Device and Electrical Equipment family in the project (and any in the settings
that aren't loaded), each with its types under it (double-click a family, or Expand All). Setting a value on a family
sets it on all its types; a family whose types differ shows <varies>. A blank value is not set. Several rows can be
selected and edited together (a cell edited in a selected row sets that column on every selected row); the list can be filtered and sorted (families keep their types under them). The Circuit
column: SLC = the family has SLC Address parameters, NAC = it has a Notification Circuit parameter (families that
aren't placed are opened in the background to check, the first time Circuit Type is filtered or sorted on).
Address and Routing Defaults tab: conduit elevations per conduit type, the Address Groups with their subgroups, and
the Device Tags each Auto Circuit tool offers to place after addressing.
Detection Rules tab: the rules Detect Types in Project uses (lib/family_detection.py) and the default conduit type for
each Device Type."""
import os

import clr
clr.AddReference("System.Data")
from System import String, Boolean, DBNull
from System.Data import DataTable, DataRowState
from Microsoft.Win32 import OpenFileDialog
from System.Windows import LogicalTreeHelper
from System.Windows.Controls import DataGridCell, DataGridRow, DataGridCellInfo
from System.Windows.Input import Keyboard, ModifierKeys
from System.Windows.Media import VisualTreeHelper

NO_KEYS = getattr(ModifierKeys, "None")     # no Ctrl / Shift / Alt held ('None' can't be written as an attribute)
from Autodesk.Revit.DB import BuiltInCategory, FilteredElementCollector
from pyrevit import forms

import circuit_config as cc
import slc_addressing as slc  # which parameters are SLC Address parameters
import mounting_rules         # conduit type labels in the project
import ew_common as ec        # shared helpers (lib/ew_common.py)
import family_detection as fd  # Detect Types in Project rules (lib/family_detection.py)

TITLE = "Auto Circuit Config"
VARIES = "<varies>"
NOT_LOADED = "(not in project)"
CATEGORIES = [(BuiltInCategory.OST_FireAlarmDevices, "Fire Alarm Device"),
              (BuiltInCategory.OST_ElectricalEquipment, "Electrical Equipment")]
OPEN, CLOSED = u"▾", u"▸"
# (DataTable column, settings field)
SETTINGS = [("Mounting", "mounting"), ("DeviceType", "device_type"), ("ConduitType", "conduit_type"),
            ("AddressGroup", "address_group"), ("RoundTo", "round_to")]
SETTING_COLUMNS = dict(SETTINGS)
ANY, BLANK = "(any)", "(blank)"
NAC_PARAM = "notification circuit"      # a family with this parameter is a NAC device (Circuit Type filter)
SLC_DEVICES, NAC_DEVICES, NEITHER = "SLC Devices", "NAC Devices", "Neither"
NOT_CHECKED = "?"
# filter drop-down -> column; Category and Circuit Type are about the family, the rest also show matching types
FILTERS = [("f_category", "Category"), ("f_circuit", "Circuit"), ("f_mounting", "Mounting"),
           ("f_device", "DeviceType"), ("f_conduit", "ConduitType"), ("f_group", "AddressGroup")]
FAMILY_FILTERS = ("Category", "Circuit")
FILL_BLANKS = "Fill blank cells only"
REPLACE = "Replace existing values too"
SKIP_DEVICE = "Skip - leave its Device Type as it is"
STOP_DETECT = "Stop Detect Types"
RULE_COLUMNS = ("Setting", "Value", "Keywords", "Parameters")
SORTS = [("Family", None), ("Category", "Category"), ("Circuit Type", "Circuit"), ("Mounting", "Mounting"),
         ("Device Type", "DeviceType"), ("Conduit Type", "ConduitType"), ("Address Group", "AddressGroup"),
         ("Round To", "RoundTo")]

def cell_text(v):
    if v is None or isinstance(v, DBNull):
        return u""
    return (u"%s" % v).strip()


def _like(text):
    """Text made safe inside a DataView LIKE pattern (ew_common)."""
    return ec.like_text(text)


def project_types(doc):
    """{family name: (category label, set of 'Family : Type' keys, the Family)} for the loaded device and equipment
    types."""
    found = {}
    for cat, label in CATEGORIES:
        for t in FilteredElementCollector(doc).OfCategory(cat).WhereElementIsElementType().ToElements():
            try:
                family, key = t.FamilyName, ec.type_key(t)
            except Exception:
                continue
            entry = found.setdefault(family, (label, set(), getattr(t, "Family", None)))
            entry[1].add(key)
    return found


def circuit_text(names):
    """'SLC', 'NAC', 'SLC + NAC' or 'None' for a family with these parameter names."""
    found = []
    if any(slc.param_position(n) is not None for n in names):
        found.append("SLC")
    if any((n or u"").strip().lower() == NAC_PARAM for n in names):
        found.append("NAC")
    return " + ".join(found) or "None"


def _param_names(element):
    names = []
    try:
        for p in element.Parameters:
            try:
                names.append(p.Definition.Name)
            except Exception:
                pass
    except Exception:
        pass
    return names


def placed_params(doc):
    """{family name: [parameter names]} from a placed instance of each family (its instance and type parameters)."""
    found = {}
    for cat, _label in CATEGORIES:
        for el in FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType().ToElements():
            try:
                symbol = doc.GetElement(el.GetTypeId())
                family = symbol.FamilyName
            except Exception:
                continue
            if family not in found:
                found[family] = _param_names(el) + _param_names(symbol)
    return found


def family_file_params(doc, family):
    """[parameter names] of a family that isn't placed, from its family file opened in the background (nothing is
    changed or reloaded), or None if it can't be opened."""
    fdoc = None
    try:
        if family is None or family.IsInPlace or not family.IsEditable:
            return None
        fdoc = doc.EditFamily(family)
        return [fp.Definition.Name for fp in fdoc.FamilyManager.Parameters]
    except Exception:
        return None
    finally:
        try:
            if fdoc is not None:
                fdoc.Close(False)
        except Exception:
            pass


EDITOR_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Auto Circuit Config"
        Width="1180" Height="640" MinWidth="980" MinHeight="420"
        WindowStartupLocation="CenterScreen"
        Closing="window_closing">
    <Grid Margin="12">
        <Grid.RowDefinitions>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TabControl Grid.Row="0">
            <TabItem Header="Family Defaults">
                <Grid Margin="8">
                    <Grid.RowDefinitions>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="Auto"/>
                        <RowDefinition Height="*"/>
                    </Grid.RowDefinitions>
                    <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                               Text="Double-click a family to show or hide its types. A value set on a family is set on all its types; &lt;varies&gt; means its types differ. Blank = not set: the conduit type is asked for, the Device Type is asked when the device is addressed, and Address Group blank asks how many addresses. Address Group and Round To are for Module and Detector types: the groups are on the Address and Routing Defaults tab; Round To is a number you type (5: M004 becomes M005). Ctrl+click or Shift+click to select several rows; changing a cell in one of them changes that column on all of them. Circuit: SLC = the family has SLC Address parameters, NAC = it has a Notification Circuit parameter. Detect Types in Project (bottom bar) fills Mounting, Device Type and Conduit Type from the rules on the Detection Rules tab."/>
                    <DockPanel Grid.Row="1" Margin="0,0,0,8" LastChildFill="False">
                        <TextBlock Text="Search:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
                        <TextBox x:Name="search_box" Width="240" TextChanged="search_changed" DockPanel.Dock="Left"/>
                        <Button Content="Expand All" Width="90" Margin="12,0,6,0" Click="expand_click" DockPanel.Dock="Left"/>
                        <Button Content="Collapse All" Width="90" Click="collapse_click" DockPanel.Dock="Left"/>
                        <TextBlock Text="Sort by:" VerticalAlignment="Center" Margin="18,0,6,0" DockPanel.Dock="Left"/>
                        <ComboBox x:Name="sort_box" Width="130" SelectionChanged="sort_changed" DockPanel.Dock="Left"/>
                    </DockPanel>
                    <WrapPanel Grid.Row="2" Margin="0,0,0,8">
                        <TextBlock Text="Filter -" VerticalAlignment="Center" FontWeight="SemiBold" Margin="0,0,8,0"/>
                        <TextBlock Text="Category:" VerticalAlignment="Center" Margin="0,0,4,0"/>
                        <ComboBox x:Name="f_category" Width="140" Margin="0,0,10,0" SelectionChanged="filter_changed"/>
                        <TextBlock Text="Circuit Type:" VerticalAlignment="Center" Margin="0,0,4,0"/>
                        <ComboBox x:Name="f_circuit" Width="100" Margin="0,0,10,0" SelectionChanged="filter_changed"/>
                        <TextBlock Text="Mounting:" VerticalAlignment="Center" Margin="0,0,4,0"/>
                        <ComboBox x:Name="f_mounting" Width="80" Margin="0,0,10,0" SelectionChanged="filter_changed"/>
                        <TextBlock Text="Device Type:" VerticalAlignment="Center" Margin="0,0,4,0"/>
                        <ComboBox x:Name="f_device" Width="110" Margin="0,0,10,0" SelectionChanged="filter_changed"/>
                        <TextBlock Text="Conduit Type:" VerticalAlignment="Center" Margin="0,0,4,0"/>
                        <ComboBox x:Name="f_conduit" Width="160" Margin="0,0,10,0" SelectionChanged="filter_changed"/>
                        <TextBlock Text="Address Group:" VerticalAlignment="Center" Margin="0,0,4,0"/>
                        <ComboBox x:Name="f_group" Width="120" Margin="0,0,10,0" SelectionChanged="filter_changed"/>
                        <Button Content="Clear Filters" Width="90" Click="clear_filters_click"/>
                        <CheckBox x:Name="show_unloaded" Content="Show families not in this project" Margin="14,0,0,0"
                                  VerticalAlignment="Center" Checked="unloaded_changed" Unchecked="unloaded_changed"
                                  ToolTip="Saved families and types that aren't loaded in this project are hidden unless this is ticked. They are kept either way."/>
                    </WrapPanel>
                    <DataGrid x:Name="grid" Grid.Row="3" AutoGenerateColumns="False"
                              CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                              Sorting="grid_sorting"
                              SelectionMode="Extended" SelectionUnit="FullRow" GridLinesVisibility="All"
                              HeadersVisibility="Column" MouseDoubleClick="grid_double_click"
                              PreviewMouseLeftButtonDown="grid_mouse_down" BeginningEdit="grid_beginning_edit">
                        <DataGrid.RowStyle>
                            <Style TargetType="DataGridRow">
                                <Style.Triggers>
                                    <DataTrigger Binding="{Binding IsFamily}" Value="True">
                                        <Setter Property="FontWeight" Value="SemiBold"/>
                                        <Setter Property="Background" Value="#FFEFEFEF"/>
                                    </DataTrigger>
                                </Style.Triggers>
                            </Style>
                        </DataGrid.RowStyle>
                        <DataGrid.Columns>
                            <DataGridTextColumn Header="" Binding="{Binding Arrow}" Width="22" IsReadOnly="True" CanUserSort="False"/>
                            <DataGridTextColumn Header="Family / Type" Binding="{Binding Name}" Width="*" IsReadOnly="True" SortMemberPath="Name"/>
                            <DataGridTextColumn Header="Category" Binding="{Binding Category}" Width="130" IsReadOnly="True" SortMemberPath="Category"/>
                            <DataGridTextColumn Header="Circuit" Binding="{Binding Circuit}" Width="80" IsReadOnly="True" SortMemberPath="Circuit"/>
                            <DataGridComboBoxColumn Header="Mounting" SelectedItemBinding="{Binding Mounting}" Width="90" SortMemberPath="Mounting"/>
                            <DataGridComboBoxColumn Header="Device Type" SelectedItemBinding="{Binding DeviceType}" Width="120" SortMemberPath="DeviceType"/>
                            <DataGridComboBoxColumn Header="Conduit Type" SelectedItemBinding="{Binding ConduitType}" Width="220" SortMemberPath="ConduitType"/>
                            <DataGridComboBoxColumn Header="Address Group" SelectedItemBinding="{Binding AddressGroup}" Width="140" SortMemberPath="AddressGroup"/>
                            <DataGridTextColumn Header="Round To" Binding="{Binding RoundTo}" Width="80" SortMemberPath="RoundTo"/>
                        </DataGrid.Columns>
                    </DataGrid>
                </Grid>
            </TabItem>
            <TabItem Header="Address and Routing Defaults">
                <Grid Margin="8">
                    <Grid.RowDefinitions>
                        <RowDefinition Height="*"/>
                        <RowDefinition Height="Auto"/>
                    </Grid.RowDefinitions>
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="*"/>
                        <ColumnDefinition Width="16"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <GroupBox Grid.Column="0" Header="Conduit Elevations">
                        <Grid Margin="6">
                            <Grid.RowDefinitions>
                                <RowDefinition Height="Auto"/>
                                <RowDefinition Height="*"/>
                                <RowDefinition Height="Auto"/>
                            </Grid.RowDefinitions>
                            <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,6"
                                       Text="Height above the level that runs of each conduit type are drawn at, e.g. 15'-0&quot; or 180&quot;. Blank = asked when the conduit is created."/>
                            <DataGrid x:Name="elev_grid" Grid.Row="1" AutoGenerateColumns="False"
                                      CanUserAddRows="False" CanUserDeleteRows="False" HeadersVisibility="Column"
                                      GridLinesVisibility="All">
                                <DataGrid.Columns>
                                    <DataGridTextColumn Header="Conduit Type" Binding="{Binding ConduitType}" Width="*" IsReadOnly="True"/>
                                    <DataGridTextColumn Header="Elevation" Binding="{Binding Elevation}" Width="110"/>
                                </DataGrid.Columns>
                            </DataGrid>
                            <Grid Grid.Row="2" Margin="0,8,0,0">
                                <Grid.ColumnDefinitions>
                                    <ColumnDefinition Width="*"/>
                                    <ColumnDefinition Width="110"/>
                                </Grid.ColumnDefinitions>
                                <TextBlock Grid.Column="0" TextWrapping="Wrap" VerticalAlignment="Center" Margin="0,0,8,0"
                                           Text="Close wall devices: two Wall devices next to each other in a route and at most this far apart are joined by the shortest route, from any connector at any height (their mounting, connectors and the elevation above are ignored). 0 = never; blank = 2'-0&quot;."/>
                                <TextBox x:Name="close_wall_box" Grid.Column="1" VerticalAlignment="Center"
                                         TextChanged="close_wall_changed"/>
                            </Grid>
                        </Grid>
                    </GroupBox>
                    <GroupBox Grid.Column="2" Header="Address Groups">
                        <Grid Margin="6">
                            <Grid.RowDefinitions>
                                <RowDefinition Height="Auto"/>
                                <RowDefinition Height="*"/>
                                <RowDefinition Height="Auto"/>
                            </Grid.RowDefinitions>
                            <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,6"
                                       Text="One row per subgroup: rows with the same Group name make one group, e.g. MMS Cabinet: Single Zone 6, Dual Zone 12, Triple Zone 18, Quad Zone 24. A device whose Address Group has several subgroups chooses one when it is addressed; a group with one subgroup always fills that many addresses (its Subgroup can be left blank). Addresses: 1-24. Type in the blank bottom row to add one."/>
                            <DataGrid x:Name="group_grid" Grid.Row="1" AutoGenerateColumns="False"
                                      CanUserAddRows="True" CanUserDeleteRows="True" HeadersVisibility="Column"
                                      GridLinesVisibility="All">
                                <DataGrid.Columns>
                                    <DataGridTextColumn Header="Group" Binding="{Binding Group}" Width="*"/>
                                    <DataGridTextColumn Header="Subgroup" Binding="{Binding Subgroup}" Width="*"/>
                                    <DataGridTextColumn Header="Addresses" Binding="{Binding Count}" Width="80"/>
                                </DataGrid.Columns>
                            </DataGrid>
                            <Button Grid.Row="2" Content="Delete Selected Rows" Width="160" Margin="0,6,0,0"
                                    HorizontalAlignment="Left" Click="delete_group_click"/>
                        </Grid>
                    </GroupBox>
                    <GroupBox Grid.Row="1" Grid.Column="0" Grid.ColumnSpan="3" Header="Device Tags" Margin="0,10,0,0">
                        <StackPanel Margin="6">
                            <TextBlock TextWrapping="Wrap" Margin="0,0,0,6"
                                       Text="After addressing, each Auto Circuit tool asks whether to tag the devices it addressed in the active view with this tag. Devices that already have this tag in the view are skipped. (none) = choose the tag when tagging (it is then saved here)."/>
                            <StackPanel Orientation="Horizontal">
                                <TextBlock Text="SLC:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                                <ComboBox x:Name="tag_slc_box" Width="260" Margin="0,0,16,0" SelectionChanged="tag_changed"/>
                                <TextBlock Text="NAC:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                                <ComboBox x:Name="tag_nac_box" Width="260" Margin="0,0,16,0" SelectionChanged="tag_changed"/>
                                <TextBlock Text="Voice:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                                <ComboBox x:Name="tag_voice_box" Width="260" SelectionChanged="tag_changed"/>
                            </StackPanel>
                        </StackPanel>
                    </GroupBox>
                </Grid>
            </TabItem>
            <TabItem Header="Detection Rules">
                <Grid Margin="8">
                    <Grid.ColumnDefinitions>
                        <ColumnDefinition Width="2*"/>
                        <ColumnDefinition Width="16"/>
                        <ColumnDefinition Width="*"/>
                    </Grid.ColumnDefinitions>
                    <GroupBox Grid.Column="0" Header="Detection Rules (Detect Types in Project)">
                        <Grid Margin="6">
                            <Grid.RowDefinitions>
                                <RowDefinition Height="Auto"/>
                                <RowDefinition Height="*"/>
                                <RowDefinition Height="Auto"/>
                            </Grid.RowDefinitions>
                            <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,6"
                                       Text="Checked top to bottom: for each setting, the first rule that matches gives the value, so put the more specific rules first (speaker+strobe before speaker). A rule matches a type when one of its Keywords is in the family or type name (case ignored; separate keywords with commas; speaker+strobe needs both words; blank = any name) and the family has one of its Parameters (separate with commas; blank = any family). A rule needs Keywords or Parameters. Type in the blank bottom row to add one."/>
                            <DataGrid x:Name="rule_grid" Grid.Row="1" AutoGenerateColumns="False"
                                      CanUserAddRows="True" CanUserDeleteRows="True" CanUserSortColumns="False"
                                      SelectionMode="Single" HeadersVisibility="Column" GridLinesVisibility="All">
                                <DataGrid.Columns>
                                    <DataGridComboBoxColumn Header="Setting" SelectedItemBinding="{Binding Setting}" Width="100"/>
                                    <DataGridComboBoxColumn Header="Value" SelectedItemBinding="{Binding Value}" Width="115"/>
                                    <DataGridTextColumn Header="Keywords in family / type name" Binding="{Binding Keywords}" Width="*"/>
                                    <DataGridTextColumn Header="Has one of these parameters" Binding="{Binding Parameters}" Width="*"/>
                                </DataGrid.Columns>
                            </DataGrid>
                            <StackPanel Grid.Row="2" Orientation="Horizontal" Margin="0,6,0,0">
                                <Button Content="Move Up" Width="80" Margin="0,0,6,0" Click="rule_up_click"/>
                                <Button Content="Move Down" Width="80" Margin="0,0,6,0" Click="rule_down_click"/>
                                <Button Content="Delete Selected Row" Width="130" Margin="0,0,6,0" Click="rule_delete_click"/>
                                <Button Content="Reset to Starting Rules" Width="150" Click="rule_reset_click"/>
                            </StackPanel>
                        </Grid>
                    </GroupBox>
                    <GroupBox Grid.Column="2" Header="Default Conduit Type by Device Type">
                        <Grid Margin="6">
                            <Grid.RowDefinitions>
                                <RowDefinition Height="Auto"/>
                                <RowDefinition Height="*"/>
                            </Grid.RowDefinitions>
                            <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,6"
                                       Text="Detect Types in Project gives a type the project's conduit type whose name contains this text (several separated by commas, earlier ones preferred; one with it in its Type name first). Blank = the conduit type is left as it is."/>
                            <DataGrid x:Name="conduit_rule_grid" Grid.Row="1" AutoGenerateColumns="False"
                                      CanUserAddRows="False" CanUserDeleteRows="False" HeadersVisibility="Column"
                                      GridLinesVisibility="All">
                                <DataGrid.Columns>
                                    <DataGridTextColumn Header="Device Type" Binding="{Binding DeviceType}" Width="120" IsReadOnly="True"/>
                                    <DataGridTextColumn Header="Conduit type name contains" Binding="{Binding Contains}" Width="*"/>
                                </DataGrid.Columns>
                            </DataGrid>
                        </Grid>
                    </GroupBox>
                </Grid>
            </TabItem>
        </TabControl>
        <DockPanel Grid.Row="1" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Open File" Width="90" Margin="0,0,8,0" Click="open_click" DockPanel.Dock="Left"/>
            <Button Content="Load Default Config..." Width="150" Margin="0,0,8,0" Click="load_default_click" DockPanel.Dock="Left"/>
            <Button Content="Detect Types in Project..." Width="170" Click="detect_click" DockPanel.Dock="Left"
                    ToolTip="Fill Mounting, Device Type and Conduit Type from each type's family / type name and parameters, using the rules on the Detection Rules tab. You choose blanks only or replace, and review the changes first."/>
            <TextBlock x:Name="status_text" VerticalAlignment="Center" Margin="12,0,0,0" DockPanel.Dock="Left"/>
            <Button Content="Close" Width="80" Click="close_click" DockPanel.Dock="Right"/>
            <Button Content="Save and Close" Width="110" Margin="0,0,8,0" Click="save_close_click" DockPanel.Dock="Right"/>
            <Button Content="Save" Width="80" Margin="0,0,8,0" Click="save_click" DockPanel.Dock="Right"/>
        </DockPanel>
    </Grid>
</Window>
"""


class DetectedChange(object):
    """One value Detect Types in Project would put in the table (a line of the review list)."""
    LABELS = {"DeviceType": "Device Type", "Mounting": "Mounting", "ConduitType": "Conduit Type"}

    def __init__(self, row, key, column, old, value):
        self.row, self.key, self.column, self.old, self.value = row, key, column, old, value
        self.text = u"%s   |   %s: %s  ->  %s" % (key, self.LABELS[column], old or u"(blank)", value)


class ConfigEditor(forms.WPFWindow):
    def __init__(self, doc, cfg):
        forms.WPFWindow.__init__(self, EDITOR_XAML, literal_string=True)
        self.doc = doc
        self._busy = False      # True while values are copied between a family and its types, or filled in
        self._ready = False     # the drop-downs' events wait until the window is filled
        self._dirty = False     # an edit not saved yet
        self._spreading = False  # True while an edit is copied to the other selected rows
        self._selection = []    # the rows selected when the last edit started
        self.circuits = {}      # family name -> circuit text ('SLC', 'NAC', 'SLC + NAC', 'None', NOT_CHECKED)
        self.conduit_labels = mounting_rules.list_conduit_type_labels(doc)

        text = clr.GetClrType(String)
        self.dt = DataTable("Families")
        for name in (("Arrow", "Name", "Category", "Circuit", "Family", "Key", "Search", "SortKey")
                     + tuple(c for c, _f in SETTINGS)):
            self.dt.Columns.Add(name, text)
        for name in ("IsFamily", "Expanded", "Match"):
            self.dt.Columns.Add(name, clr.GetClrType(Boolean))
        self.dt_elev = DataTable("Elevations")
        self.dt_elev.Columns.Add("ConduitType", text)
        self.dt_elev.Columns.Add("Elevation", text)
        self.dt_groups = DataTable("Groups")
        for name in ("Group", "Subgroup", "Count"):
            self.dt_groups.Columns.Add(name, text)
        self.dt_rules = DataTable("DetectionRules")
        for name in RULE_COLUMNS:
            self.dt_rules.Columns.Add(name, text)
        self.dt_conduit_rules = DataTable("DetectionConduits")
        for name in ("DeviceType", "Contains"):
            self.dt_conduit_rules.Columns.Add(name, text)
        self.params = {}        # family name -> [parameter names] (None: the family file couldn't be read)
        self.rule_grid.Columns[0].ItemsSource = list(fd.SETTINGS)
        self.rule_grid.Columns[1].ItemsSource = list(cc.DEVICE_TYPES) + list(cc.MOUNTINGS)

        self._fill(cfg)
        self.dt.ColumnChanging += self._column_changing
        self.dt.ColumnChanged += self._column_changed
        self.dt_groups.RowChanged += self._lists_changed
        self.dt_groups.RowDeleted += self._lists_changed
        self.dt_elev.ColumnChanged += self._mark_dirty
        for table in (self.dt_rules, self.dt_conduit_rules):
            table.RowChanged += self._mark_dirty
            table.RowDeleted += self._mark_dirty
        self._ready = True
        if cfg["notes"]:
            self.Loaded += lambda sender, args: ec.alert(
                "Your settings were filled from the configs this one replaces (they are left as they were):\n\n- "
                + "\n- ".join(cfg["notes"]), title=TITLE)

    # ---------- Filling the window ----------
    def _fill(self, cfg):
        self._busy = True
        try:
            self.dt.Clear()
            self.dt_elev.Clear()
            self.dt_groups.Clear()
            self.dt_rules.Clear()
            self.dt_conduit_rules.Clear()
            in_project = project_types(self.doc)
            try:
                for family, names in placed_params(self.doc).items():
                    self.params.setdefault(family, names)
            except Exception:
                pass
            placed = dict((f, circuit_text(n)) for f, n in self.params.items() if n is not None)
            families = set(in_project) | set(cfg["families"]) | set(cc.family_of(k) for k in cfg["types"])
            self.family_rows, self.type_rows, self.family_elements = {}, {}, {}
            for family in sorted(families, key=lambda f: f.lower()):
                category, keys, element = in_project.get(family, (NOT_LOADED, set(), None))
                self.family_elements[family] = element
                if family not in self.circuits:
                    self.circuits[family] = placed.get(family, NOT_CHECKED if element is not None else u"")
                keys = sorted(set(keys) | set(k for k in cfg["types"] if cc.family_of(k) == family))
                frow = self._new_row(family, family, category, "", True)
                self.family_rows[family] = frow
                self.type_rows[family] = []
                for key in keys:
                    label = category if key in in_project.get(family, ("", set()))[1] else NOT_LOADED
                    trow = self._new_row(u"      " + key.split(" : ", 1)[-1], family, label, key, False)
                    for column, field in SETTINGS:
                        trow[column] = self._shown(cc.setting(cfg, key, field, family))
                    self.type_rows[family].append(trow)
                for column, field in SETTINGS:
                    if keys:
                        frow[column] = self._summary(self.type_rows[family], column)
                    else:
                        frow[column] = self._shown((cfg["families"].get(family) or {}).get(field))
            for name, subs in cfg["address_groups"]:
                for sub, count in subs:
                    row = self.dt_groups.NewRow()
                    row["Group"], row["Subgroup"], row["Count"] = name, sub, str(count)
                    self.dt_groups.Rows.Add(row)
            labels = list(self.conduit_labels) + sorted(l for l in cfg["elevations"] if l not in self.conduit_labels)
            for label in labels:
                row = self.dt_elev.NewRow()
                row["ConduitType"], row["Elevation"] = label, cfg["elevations"].get(label, u"")
                self.dt_elev.Rows.Add(row)
            self._show_detection(cfg.get("detection") or fd.default_detection())
            self.close_wall_box.Text = cfg.get("close_wall_distance") or cc.CLOSE_WALL_DEFAULT
            self._show_tags(cfg.get("tags") or {})
            self.notes = list(cfg["notes"])
            for table in (self.dt, self.dt_elev, self.dt_groups, self.dt_rules, self.dt_conduit_rules):
                table.AcceptChanges()
            self._dirty = False
        finally:
            self._busy = False
        self.view = self.dt.DefaultView
        self._ready = False
        try:
            self._set_choices(cfg)
            self._sort_rows()
            self._match_rows()
        finally:
            self._ready = True
        self._filter()
        self.grid.ItemsSource = self.view
        self.elev_grid.ItemsSource = self.dt_elev.DefaultView
        self.group_grid.ItemsSource = self.dt_groups.DefaultView
        self.rule_grid.ItemsSource = self.dt_rules.DefaultView
        self.conduit_rule_grid.ItemsSource = self.dt_conduit_rules.DefaultView
        self.status_text.Text = "%d families, %d types" % (len(self.family_rows),
                                                           sum(len(v) for v in self.type_rows.values()))

    def _new_row(self, name, family, category, key, is_family):
        row = self.dt.NewRow()
        row["Arrow"] = CLOSED if is_family else u""
        row["Name"], row["Family"], row["Category"], row["Key"] = name, family, category, key
        row["Circuit"] = self.circuits.get(family, u"")
        row["Search"] = (key or family).lower()
        row["SortKey"] = u""
        row["IsFamily"], row["Expanded"], row["Match"] = is_family, False, True
        for column, _f in SETTINGS:
            row[column] = u""
        self.dt.Rows.Add(row)
        return row

    @staticmethod
    def _shown(value):
        return u"" if value is None else u"%s" % value

    @staticmethod
    def _summary(rows, column):
        values = set(cell_text(r[column]) for r in rows)
        return values.pop() if len(values) == 1 else VARIES

    def _set_choices(self, cfg=None):
        """The values each drop-down offers (the Address Groups as they are in the window now)."""
        groups = []
        for r in self._live(self.dt_groups):
            name = cell_text(r["Group"])
            if name and name not in groups:
                groups.append(name)
        used = dict((c, set(cell_text(r[c]) for r in self._live(self.dt))) for c, _f in SETTINGS)

        def choices(base, column):
            extra = sorted(v for v in used[column] if v and v != VARIES and v not in base)
            return [u""] + base + extra + [VARIES]

        columns = self.grid.Columns
        mountings, devices = list(cc.MOUNTINGS), list(cc.DEVICE_TYPES)
        conduits = list(self.conduit_labels) + sorted(v for v in used["ConduitType"]
                                                      if v and v != VARIES and v not in self.conduit_labels)
        columns[4].ItemsSource = choices(mountings, "Mounting")
        columns[5].ItemsSource = choices(devices, "DeviceType")
        columns[6].ItemsSource = choices(list(self.conduit_labels), "ConduitType")
        columns[7].ItemsSource = choices(groups, "AddressGroup")

        was_ready, self._ready = self._ready, False
        try:
            categories = sorted(set(cell_text(r["Category"]) for r in self._live(self.dt)) - set([u""]))
            for name, items in (("f_category", [ANY] + categories),
                                ("f_circuit", [ANY, SLC_DEVICES, NAC_DEVICES, NEITHER]),
                                ("f_mounting", [ANY, BLANK] + mountings), ("f_device", [ANY, BLANK] + devices),
                                ("f_conduit", [ANY, BLANK] + conduits), ("f_group", [ANY, BLANK] + groups),
                                ("sort_box", [label for label, _c in SORTS])):
                self._set_items(getattr(self, name), items)
        finally:
            self._ready = was_ready

    @staticmethod
    def _set_items(box, items):
        """New items for a drop-down, keeping what was chosen when it is still there."""
        current = box.SelectedItem
        box.ItemsSource = items
        box.SelectedItem = current if current in items else items[0]

    @staticmethod
    def _live(table):
        for row in table.Rows:
            if row.RowState != DataRowState.Deleted and row.RowState != DataRowState.Detached:
                yield row

    def _filter(self):
        """What the grid shows: families and their open types, narrowed by the filters and the search."""
        text = (self.search_box.Text or u"").strip().lower()
        show_types = any(column not in FAMILY_FILTERS for column in self._wanted())
        rule = "Match = True AND (IsFamily = True OR Expanded = True%s)" % (" OR IsFamily = False" if show_types else "")
        if text:
            rule += " AND Search LIKE '*%s*'" % _like(text)
        if not self.show_unloaded.IsChecked and self._wanted().get("Category") != NOT_LOADED:
            rule += " AND Category <> '%s'" % NOT_LOADED.replace("'", "''")    # not loaded here: hidden, still saved
        self.view.RowFilter = rule

    def unloaded_changed(self, sender, args):
        if self._ready:
            self._filter()

    def _wanted(self):
        """{column: value chosen in its filter}."""
        wanted = {}
        for name, column in FILTERS:
            value = cell_text(getattr(self, name).SelectedItem)
            if value and value != ANY:
                wanted[column] = value
        return wanted

    @staticmethod
    def _matches(row, wanted):
        for column, value in wanted.items():
            have = cell_text(row[column])
            if column == "Circuit":
                ok = {SLC_DEVICES: "SLC" in have.split(" + "), NAC_DEVICES: "NAC" in have.split(" + "),
                      NEITHER: have == "None"}.get(value, False)
            elif value == BLANK:
                ok = have == u""
            else:
                ok = have == value
            if not ok:
                return False
        return True

    def _match_rows(self):
        """Match = the row passes the filters; a family passes when any of its types does."""
        wanted = self._wanted()
        for family, frow in self.family_rows.items():
            trows = self.type_rows[family]
            hits = [self._matches(t, wanted) for t in trows]
            for trow, hit in zip(trows, hits):
                trow["Match"] = hit
            frow["Match"] = any(hits) if trows else self._matches(frow, wanted)

    def _sort_rows(self):
        """Families in the chosen order (Sort by box or a column header; blank last), each with its types under it."""
        column = dict(SORTS).get(cell_text(self.sort_box.SelectedItem)) or "Family"
        ec.sort_grouped(self.family_rows, self.type_rows, lambda r: cell_text(r[column]),
                        getattr(self, "_sort_desc", False))
        self.view.Sort = "SortKey ASC"

    def grid_sorting(self, sender, args):
        """Click a column header to sort by it, again to reverse; the Sort by box follows."""
        member, descending = ec.header_sort(self.grid, args)
        label = next((l for l, c in SORTS if (c or "Name") == member), None)
        if label is None:
            return
        self._sort_desc = descending
        if cell_text(self.sort_box.SelectedItem) != label:
            self._from_header = True
            self.sort_box.SelectedItem = label          # sort_changed sorts
        else:
            self._commit()
            self._sort_rows()

    def _check_circuits(self):
        """Opens the families that aren't placed to see their parameters (once). False if cancelled."""
        todo = [f for f, c in self.circuits.items() if c == NOT_CHECKED and self.family_elements.get(f) is not None]
        if not todo:
            return True
        cancelled = False
        with forms.ProgressBar(title="Checking families that aren't placed ({value} of {max_value})",
                               cancellable=True) as pb:
            for i, family in enumerate(todo, start=1):
                if pb.cancelled:
                    cancelled = True
                    break
                names = self._params_of(family)
                self.circuits[family] = NOT_CHECKED if names is None else circuit_text(names)
                pb.update_progress(i, len(todo))
        self._busy = True
        try:
            for family in todo:
                self.family_rows[family]["Circuit"] = self.circuits[family]
                for trow in self.type_rows[family]:
                    trow["Circuit"] = self.circuits[family]
        finally:
            self._busy = False
        return not cancelled

    def filter_changed(self, sender, args):
        if not self._ready:
            return
        self._commit()
        if "Circuit" in self._wanted():
            self._check_circuits()
        self._match_rows()
        self._filter()

    def sort_changed(self, sender, args):
        if not getattr(self, "_from_header", False):    # picked in the Sort by box: ascending, no header arrow
            self._sort_desc = False
            for c in self.grid.Columns:
                c.SortDirection = None
        self._from_header = False
        if not self._ready:
            return
        self._commit()
        if dict(SORTS).get(cell_text(self.sort_box.SelectedItem)) == "Circuit":
            self._check_circuits()
        self._sort_rows()

    def clear_filters_click(self, sender, args):
        self._ready = False
        try:
            for name, _column in FILTERS:
                box = getattr(self, name)
                box.SelectedIndex = 0
        finally:
            self._ready = True
        self._match_rows()
        self._filter()

    def _commit(self):
        for grid in (self.grid, self.elev_grid, self.group_grid, self.rule_grid, self.conduit_rule_grid):
            try:
                grid.CommitEdit()       # the cell being typed in
                grid.CommitEdit()       # its row
            except Exception:
                pass

    # ---------- Editing several rows at once ----------
    @staticmethod
    def _ancestor(element, kind):
        """The nearest element of that kind containing element (or element itself), or None."""
        while element is not None and not isinstance(element, kind):
            try:
                element = VisualTreeHelper.GetParent(element)
            except Exception:
                try:
                    element = LogicalTreeHelper.GetParent(element)
                except Exception:
                    return None
        return element

    def grid_mouse_down(self, sender, args):
        """A plain click on a cell of one of several selected rows: edit that cell and keep the rows selected (the
        grid would narrow the selection to the clicked row)."""
        try:
            if self.grid.SelectedItems.Count < 2 or Keyboard.Modifiers != NO_KEYS:
                return
            cell = self._ancestor(args.OriginalSource, DataGridCell)
            if cell is None or cell.IsEditing or cell.IsReadOnly:
                return
            row = self._ancestor(cell, DataGridRow)
            if row is None or not row.IsSelected:
                return
            args.Handled = True
            cell.Focus()
            self.grid.CurrentCell = DataGridCellInfo(cell)
            self.grid.BeginEdit()
        except Exception:
            pass        # the grid handles the click as usual

    def grid_beginning_edit(self, sender, args):
        """The rows selected when an edit starts: the edit is copied to all of them."""
        self._selection = self._selected_rows()

    def _selected_rows(self):
        return [item.Row for item in list(self.grid.SelectedItems) if getattr(item, "Row", None) is not None]

    def _edit_group(self, row):
        """The other selected rows an edit of this row also applies to."""
        if any(r is row for r in self._selection):
            return [r for r in self._selection if r is not row]
        return []

    # ---------- A family sets its types; a type updates its family ----------
    def _column_changing(self, sender, e):
        if self._busy or e.Column.ColumnName not in SETTING_COLUMNS:
            return
        if cell_text(e.ProposedValue) != VARIES:
            return
        row, column = e.Row, e.Column.ColumnName
        if row["IsFamily"]:
            types = self.type_rows.get(cell_text(row["Family"])) or []
            e.ProposedValue = self._summary(types, column) if types else u""
        else:
            e.ProposedValue = cell_text(row[column])     # a type can't be <varies>: keep its value

    def _column_changed(self, sender, e):
        column = e.Column.ColumnName
        if self._busy or column not in SETTING_COLUMNS:
            return
        self._dirty = True
        row = e.Row
        family = cell_text(row["Family"])
        value = cell_text(row[column])
        self._busy = True
        try:
            if row["IsFamily"]:
                if value != VARIES:
                    for trow in self.type_rows.get(family) or []:
                        trow[column] = value
            else:
                self.family_rows[family][column] = self._summary(self.type_rows[family], column)
        finally:
            self._busy = False
        if self._spreading or value == VARIES:
            return
        others = self._edit_group(row)          # the same value on every other selected row
        if not others:
            return
        self._spreading = True
        try:
            for other in others:
                if cell_text(other[column]) != value:
                    other[column] = value
        finally:
            self._spreading = False
        self.status_text.Text = "Set on %d selected row(s) (unsaved)" % (len(others) + 1)

    def _lists_changed(self, sender, e):
        if not self._busy:
            self._dirty = True
        try:
            self._set_choices()
        except Exception:
            pass

    def _mark_dirty(self, sender, e):
        if not self._busy:
            self._dirty = True

    def close_wall_changed(self, sender, args):
        if self._ready:
            self._mark_dirty(sender, args)

    # ---------- Device Tags ----------
    def _tag_boxes(self):
        return {"SLC": self.tag_slc_box, "N": self.tag_nac_box, "V": self.tag_voice_box}

    def _show_tags(self, tags):
        import device_tags as dt
        loaded = dt.tag_labels(self.doc, [dt.FIRE_ALARM])
        for kind, box in self._tag_boxes().items():
            saved = tags.get(kind)
            items = [dt.NONE_LABEL] + loaded
            if saved and saved not in loaded:
                items.append(saved)         # kept even when it isn't loaded in this project
            box.ItemsSource = items
            box.SelectedItem = saved if saved else dt.NONE_LABEL

    def tag_changed(self, sender, args):
        if self._ready:
            self._mark_dirty(sender, args)

    def _tags(self):
        import device_tags as dt
        out = {}
        for kind, box in self._tag_boxes().items():
            value = box.SelectedItem
            if value and value != dt.NONE_LABEL:
                out[kind] = u"%s" % value
        return out

    # ---------- Showing types ----------
    def _expand(self, family, expanded):
        frow = self.family_rows[family]
        if not self.type_rows.get(family):
            return
        frow["Expanded"], frow["Arrow"] = expanded, (OPEN if expanded else CLOSED)
        for trow in self.type_rows[family]:
            trow["Expanded"] = expanded

    def grid_double_click(self, sender, args):
        column = self.grid.CurrentColumn
        if column is not None and column.DisplayIndex > 3:
            return      # a double-click on a setting opens its drop-down instead
        item = self.grid.CurrentItem
        row = getattr(item, "Row", None)
        if row is None or not row["IsFamily"]:
            return
        self._commit()
        self._busy = True
        try:
            self._expand(cell_text(row["Family"]), not row["Expanded"])
        finally:
            self._busy = False

    def expand_click(self, sender, args):
        self._expand_all(True)

    def collapse_click(self, sender, args):
        self._expand_all(False)

    def _expand_all(self, expanded):
        self._commit()
        self._busy = True
        try:
            for family in self.family_rows:
                self._expand(family, expanded)
        finally:
            self._busy = False

    def search_changed(self, sender, args):
        self._commit()
        self._filter()


    # ---------- Lists on the second tab ----------
    def _delete_selected(self, grid):
        self._commit()
        victims = [i for i in list(grid.SelectedItems) if hasattr(i, "Row")]
        for item in victims:
            item.Row.Delete()
        if victims:
            self._dirty = True
        self.status_text.Text = "%d row(s) deleted (unsaved)" % len(victims)

    def delete_group_click(self, sender, args):
        self._delete_selected(self.group_grid)

    # ---------- Saving ----------
    def _collect(self):
        """(config, [errors]) from the window."""
        cfg, errors = cc.empty(), []
        groups, order = {}, []
        for n, row in enumerate(self._live(self.dt_groups), start=1):
            name, sub, count = cell_text(row["Group"]), cell_text(row["Subgroup"]), cell_text(row["Count"])
            if not name and not sub and not count:
                continue
            where = "Address Groups row %d%s" % (n, (" (%s)" % name) if name else "")
            if not name:
                errors.append("%s: the Group name is blank." % where)
                continue
            if name == VARIES:
                errors.append("%s: '%s' can't be a group name." % (where, name))
                continue
            if not count.isdigit() or not 1 <= int(count) <= cc.MAX_ADDRESSES:
                errors.append("%s: Addresses must be a whole number from 1 to %d." % (where, cc.MAX_ADDRESSES))
                continue
            if name not in groups:
                groups[name] = []
                order.append(name)
            if sub in [s_ for s_, _c in groups[name]]:
                errors.append("%s: the subgroup '%s' is in the group twice." % (where, sub or "(blank)"))
                continue
            groups[name].append((sub, int(count)))
        for name in order:
            if len(groups[name]) > 1 and any(not sub for sub, _c in groups[name]):
                errors.append("Address Groups (%s): a group with several subgroups needs a name for each, so it can "
                              "be chosen." % name)
            cfg["address_groups"].append((name, groups[name]))
        for row in self._live(self.dt_elev):
            label, text = cell_text(row["ConduitType"]), cell_text(row["Elevation"])
            if not text:
                continue
            if ec.parse_length(self.doc, text) is None:
                errors.append("Conduit Elevations (%s): '%s' can't be read as a length, e.g. 15'-0\"." % (label, text))
                continue
            cfg["elevations"][label] = text
        close = (self.close_wall_box.Text or u"").strip() or cc.CLOSE_WALL_DEFAULT
        if ec.parse_length(self.doc, close) is None:
            errors.append("Close wall devices: '%s' can't be read as a length, e.g. 2'-0\" (0 = never)." % close)
        else:
            cfg["close_wall_distance"] = close
        cfg["detection"] = self._detection(errors)
        cfg["tags"] = self._tags()

        for family in sorted(self.family_rows, key=lambda f: f.lower()):
            frow, trows = self.family_rows[family], self.type_rows[family]
            for column, field in SETTINGS:
                rows = trows or [frow]
                for row in rows:
                    value = cell_text(row[column])
                    where = cell_text(row["Key"]) or family
                    if field == "address_group" and value and value not in groups and value != VARIES:
                        errors.append("%s: Address Group '%s' is not one of the Address Groups." % (where, value))
                    if field == "round_to" and value and value != VARIES and (not value.isdigit() or int(value) < 2):
                        errors.append("%s: Round To '%s' must be a whole number, 2 or more." % (where, value))
                values = set(cell_text(r[column]) for r in rows)
                if len(values) == 1:
                    value = values.pop()        # the same on every type: kept on the family
                    if value:
                        cfg["families"].setdefault(family, {})[field] = (
                            int(value) if field == "round_to" and value.isdigit() else value)
                    continue
                for row in trows:
                    value = cell_text(row[column])
                    if value:
                        cfg["types"].setdefault(cell_text(row["Key"]), {})[field] = (
                            int(value) if field == "round_to" and value.isdigit() else value)
        return cfg, errors

    def save_click(self, sender, args):
        self._save()

    def save_close_click(self, sender, args):
        if self._save():
            self.closing_ok = True
            self.Close()

    def _save(self):
        """Save the settings; True when saved (the window stays open)."""
        self._commit()
        cfg, errors = self._collect()
        if errors:
            ec.alert("Nothing was saved. Please fix:\n\n" + "\n".join(errors[:25]) +
                        ("\n... and %d more" % (len(errors) - 25) if len(errors) > 25 else ""), title=TITLE)
            return False
        try:
            cc.save(cfg)
        except Exception as ex:
            ec.alert("Could not save the settings:\n%s\n\nPath: %s" % (ex, cc.config_path()), title=TITLE)
            return False
        for table in (self.dt, self.dt_elev, self.dt_groups, self.dt_rules, self.dt_conduit_rules):
            table.AcceptChanges()
        self._dirty = False
        self.status_text.Text = "Saved"
        return True

    # ---------- Detection Rules tab ----------
    def _show_detection(self, detection):
        """Fill the Detection Rules tab (call with _busy set)."""
        self.dt_rules.Clear()
        for rule in detection["rules"]:
            row = self.dt_rules.NewRow()
            for column in RULE_COLUMNS:
                row[column] = rule.get(column.lower(), u"")
            self.dt_rules.Rows.Add(row)
        self.dt_conduit_rules.Clear()
        for device in cc.DEVICE_TYPES:
            row = self.dt_conduit_rules.NewRow()
            row["DeviceType"], row["Contains"] = device, detection["conduits"].get(device, u"")
            self.dt_conduit_rules.Rows.Add(row)

    def _detection(self, errors):
        """The detection settings typed on the Detection Rules tab, adding a message to errors for each bad rule."""
        rules = []
        for n, row in enumerate(self._live(self.dt_rules), start=1):
            values = dict((c, cell_text(row[c])) for c in RULE_COLUMNS)
            if not any(values.values()):
                continue
            where = "Detection Rules row %d" % n
            allowed = cc.DETECTION_VALUES.get(values["Setting"])
            if allowed is None:
                errors.append("%s: choose the Setting (%s)." % (where, " or ".join(fd.SETTINGS)))
                continue
            if values["Value"] not in allowed:
                errors.append("%s: a %s rule's Value must be one of %s." % (where, values["Setting"], ", ".join(allowed)))
                continue
            if not values["Keywords"] and not values["Parameters"]:
                errors.append("%s: give Keywords or Parameters (a rule with neither would match every type)." % where)
                continue
            rules.append(dict((c.lower(), values[c]) for c in RULE_COLUMNS))
        conduits = dict((cell_text(r["DeviceType"]), cell_text(r["Contains"])) for r in self._live(self.dt_conduit_rules))
        return {"rules": rules, "conduits": conduits}

    def _move_rule(self, step):
        self._commit()
        item = self.rule_grid.SelectedItem
        row = getattr(item, "Row", None)
        rows = list(self._live(self.dt_rules))
        index = next((i for i, r in enumerate(rows) if r is row), -1)
        target = index + step
        if index < 0 or not 0 <= target < len(rows):
            return
        a, b = rows[index], rows[target]
        for column in RULE_COLUMNS:
            a[column], b[column] = b[column], a[column]
        self.rule_grid.SelectedIndex = target

    def rule_up_click(self, sender, args):
        self._move_rule(-1)

    def rule_down_click(self, sender, args):
        self._move_rule(1)

    def rule_delete_click(self, sender, args):
        self._delete_selected(self.rule_grid)

    def rule_reset_click(self, sender, args):
        self._commit()
        if not ec.alert("Replace the detection rules and default conduit types with the starting ones?\n\n"
                           "(Not saved until you press Save.)", title=TITLE, yes=True, no=True):
            return
        self._show_detection(fd.default_detection())
        self._dirty = True
        self.status_text.Text = "Starting detection rules shown (unsaved)"

    # ---------- Detect Types in Project ----------
    def _params_of(self, family):
        """The family's parameter names: from a placed instance, else read once from its family file (None if it
        can't be opened)."""
        if family not in self.params:
            self.params[family] = family_file_params(self.doc, self.family_elements.get(family))
        return self.params[family]

    def _read_all_params(self, families):
        """Reads the parameters of the families that aren't placed (opening each family file once). False if
        cancelled."""
        todo = [f for f in families if f not in self.params]
        if not todo:
            return True
        with forms.ProgressBar(title="Reading family parameters ({value} of {max_value})", cancellable=True) as pb:
            for i, family in enumerate(todo, start=1):
                if pb.cancelled:
                    return False
                self._params_of(family)
                pb.update_progress(i, len(todo))
        self._busy = True
        try:        # the Circuit column gets what was read
            for family in todo:
                names = self.params.get(family)
                if names is not None and self.circuits.get(family) == NOT_CHECKED:
                    self.circuits[family] = circuit_text(names)
                    self.family_rows[family]["Circuit"] = self.circuits[family]
                    for trow in self.type_rows[family]:
                        trow["Circuit"] = self.circuits[family]
        finally:
            self._busy = False
        return True

    def detect_click(self, sender, args):
        self._commit()
        errors = []
        detection = self._detection(errors)
        if errors:
            ec.alert("Fix the Detection Rules first:\n\n" + "\n".join(errors[:20]), title=TITLE)
            return
        mode = forms.CommandSwitchWindow.show([FILL_BLANKS, REPLACE],
                                              message="Detect Types in Project: where should detected values go?")
        if not mode:
            return
        families = [f for f in self.family_rows if self.family_elements.get(f) is not None]
        if not self._read_all_params(families):
            return
        found_types, unread = [], []       # [(family, row, key, {field: value}, [(device type, why)])]
        for family in sorted(families, key=lambda f: f.lower()):
            names = self.params.get(family)
            if names is None:
                unread.append(family)
                names = []          # name keywords still work; parameter rules can't match
            for trow in self.type_rows[family]:
                if cell_text(trow["Category"]) == NOT_LOADED:
                    continue
                key = cell_text(trow["Key"])
                hits = fd.matches(key.replace(" : ", " "), names, detection["rules"])
                found = fd.first_values(hits)
                partial = fd.parameter_only_matches(key.replace(" : ", " "), names, detection["rules"])
                found_types.append((family, trow, key, found, fd.device_choices(hits, partial)))
        if not self._resolve_device_conflicts(found_types, mode):
            return
        changes = []
        for family, trow, key, found, _choices in found_types:
            new = {}
            for column, field in (("DeviceType", "device_type"), ("Mounting", "mounting")):
                value, current = found.get(field), cell_text(trow[column])
                if value and value != current and (mode == REPLACE or not current):
                    new[column] = value
            device = new.get("DeviceType") or cell_text(trow["DeviceType"])
            conduit = fd.conduit_for(device, detection["conduits"], self.conduit_labels)
            current = cell_text(trow["ConduitType"])
            if conduit and conduit != current and (mode == REPLACE or not current):
                new["ConduitType"] = conduit
            for column in ("DeviceType", "Mounting", "ConduitType"):
                if column in new:
                    changes.append(DetectedChange(trow, key, column, cell_text(trow[column]), new[column]))
        note = ("\n\n%d famil(ies) couldn't be opened to read their parameters, so only their names were used: %s"
                % (len(unread), ", ".join(unread[:10]) + (" ..." if len(unread) > 10 else ""))) if unread else ""
        if not changes:
            ec.alert("Nothing to change: no rule gave a new value for %s.%s"
                        % ("a blank cell" if mode == FILL_BLANKS else "any type", note), title=TITLE)
            return
        items = [forms.TemplateListItem(c, checked=True, name_attr="text") for c in changes]
        picked = forms.SelectFromList.show(
            items, title="Detect Types in Project - %d change(s). Untick any you don't want." % len(changes),
            button_name="Apply to Table", multiselect=True, width=900, height=640)
        if not picked:
            return
        self._apply_changes(picked)
        self.status_text.Text = ("Detect Types in Project: %d change(s) put in the table (unsaved - press Save)"
                                 % len(picked))
        if note:
            ec.alert(note.strip(), title=TITLE)

    def _resolve_device_conflicts(self, found_types, mode):
        """A type matching Device Type rules of more than one group (Panel # and SLC Address, say): ask which is right,
        once per family and set of matches, and keep the answer in its found values (Skip leaves the Device Type as
        it is). Only asked when the Device Type would be filled in. False if the user stopped."""
        asks = {}       # (family, (device types)) -> [(row, key, found, choices)]
        order = []
        for family, trow, key, found, choices in found_types:
            if not fd.needs_asking(choices) or (mode != REPLACE and cell_text(trow["DeviceType"])):
                continue
            group = (family, tuple(v for v, _w in choices))
            if group not in asks:
                asks[group] = []
                order.append(group)
            asks[group].append((trow, key, found, choices))
        for n, group in enumerate(order, start=1):
            family, values = group
            members = asks[group]
            options, by_label = [], {}
            for value, why in members[0][3]:
                kind = fd.DEVICE_GROUPS.get(value, value)
                label = u"%s%s  -  %s" % (value, u"" if kind == value else u" (%s device)" % kind, why or u"matched")
                options.append(label)
                by_label[label] = value
            options += [SKIP_DEVICE, STOP_DETECT]
            types = [k.split(" : ", 1)[-1] for _r, k, _f, _c in members]
            answer = forms.CommandSwitchWindow.show(
                options, message=u"%s matches more than one kind of device (%s%s). Which Device Type is correct?%s"
                % (family, ", ".join(types[:4]), u" ..." if len(types) > 4 else u"",
                   u"   (%d of %d)" % (n, len(order)) if len(order) > 1 else u""))
            if not answer or answer == STOP_DETECT:
                return False
            for _row, _key, found, _choices in members:
                if answer == SKIP_DEVICE:
                    found.pop("device_type", None)
                else:
                    found["device_type"] = by_label[answer]
        return True

    def _apply_changes(self, changes):
        touched = {}
        self._busy = True
        try:
            for c in changes:
                c.row[c.column] = c.value
                touched.setdefault(cell_text(c.row["Family"]), set()).add(c.column)
            for family, columns in touched.items():
                for column in columns:
                    self.family_rows[family][column] = self._summary(self.type_rows[family], column)
        finally:
            self._busy = False
        self._dirty = True
        self._set_choices()
        self._sort_rows()
        self._match_rows()
        self._filter()

    # ---------- File ----------
    def open_click(self, sender, args):
        path = cc.config_path()
        try:
            if not os.path.isfile(path):
                cc.save(cc.empty())
            os.startfile(path)
        except Exception as ex:
            ec.alert("Could not open the file:\n%s\n\nPath: %s" % (ex, path), title=TITLE)

    def load_default_click(self, sender, args):
        """Replace the settings with a default config file's. The default is only read."""
        self._commit()
        dialog = OpenFileDialog()
        dialog.Title = "Select the default config file"
        dialog.Filter = "Config files (*.json)|*.json|All files (*.*)|*.*"
        dialog.CheckFileExists = True
        if os.path.isfile(cc.DEFAULT_CONFIG):
            dialog.InitialDirectory = os.path.dirname(cc.DEFAULT_CONFIG)
            dialog.FileName = os.path.basename(cc.DEFAULT_CONFIG)
        if not dialog.ShowDialog(self):
            return
        source = dialog.FileName
        try:
            if os.path.normcase(os.path.abspath(source)) == os.path.normcase(os.path.abspath(cc.config_path())):
                ec.alert("That file is your own settings file, the one this window saves to.\n\nChoose the "
                            "default config file instead.", title=TITLE)
                return
            cfg = cc.read(source)
        except Exception as ex:
            ec.alert("Could not read the default config:\n%s\n\nPath: %s" % (ex, source), title=TITLE)
            return
        go_on = ec.alert("Replace your settings with the ones in:\n%s\n\nThe default file is only read. Your "
                            "current settings are saved as a backup next to them.%s"
                            % (source, "\n\nYour unsaved changes in this window will be lost." if self._dirty
                               else ""), title=TITLE, yes=True, no=True)
        if not go_on:
            return
        try:
            mine = cc.config_path()
            if os.path.isfile(mine):
                cc.write(mine + ".bak", cc.read(mine))
            cfg["notes"] = []
            cc.save(cfg)
        except Exception as ex:
            ec.alert("Could not write your settings:\n%s\n\nPath: %s" % (ex, cc.config_path()), title=TITLE)
            return
        self._fill(cfg)
        self.status_text.Text = "Loaded the default config and saved it"

    # ---------- Closing ----------
    def close_click(self, sender, args):
        self.Close()

    def window_closing(self, sender, args):
        self._commit()
        ec.closing_config(self, args, lambda: self._dirty, self._save, TITLE)


def show_editor(doc):
    """Open the window. Refuses when the settings file can't be read, so a broken file is never overwritten."""
    try:
        cfg = cc.load()
    except Exception as ex:
        ec.alert("Could not read the settings:\n%s\n\nPath: %s\n\nFix or remove the file, then try again."
                    % (ex, cc.config_path()), title=TITLE)
        return
    ConfigEditor(doc, cfg).ShowDialog()
