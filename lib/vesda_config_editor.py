# -*- coding: utf-8 -*-
# vesda_config_editor module - version v7
# Change log (last change first):
#   v7 - VESDA Tools - Config v8: Refresh List - adds fitting / accessory families loaded in the project but missing
#        from the table and, after asking, removes the rows of families not loaded here (their settings go on Save).
#   v6 - VESDA Tools - Config v7: Sampling Point column replaced by Address Type (End Cap, Test Port, In Pipe, Barb,
#        Capillary, blank = not addressed); Set Selected sets the chosen column to the chosen value; show() returns
#        (excluded, {family: Address Type}, tags).
#   v5 - VESDA Tools - Config v6: Sampling Point Tags - the Pipe Fitting and Pipe Accessory tag VESDA Sampling
#        Address offers to place after addressing; show() returns the tags too.
#   v4 - VESDA Tools - Config v5: Sampling Point can be Yes, No or Test Port (Set Selected to Test Port button, Show
#        Test Ports); show() returns (excluded, sampling points, test ports).
"""The VESDA Tools - Config window: every Pipe Fitting and Pipe Accessory family in a table.

Exclude from Swapping = Yes marks a family as a sampling point: VESDA Pipe Swap never changes it, and renumbers the
P# of its ADDRESS. Sampling Point = Yes: VESDA Sampling Address writes P#:S#:H# to its ADDRESS. One row per family
(not per type). Families saved as Yes that aren't loaded in this project are listed too, so they're kept.
Address Type: how VESDA Sampling Address and Auto-Aspire treat the family (blank = not a sampling point).
Sampling Point Tags: the tags offered after addressing.
show(doc) -> (Exclude from Swapping names, {family name: Address Type}, {category id: tag label}) after Save, else
None."""
import clr
clr.AddReference("System.Data")             # needed before System.Data can be imported
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")   # System.Windows.Controls (DataGridEditingUnit)
from System import String
from System.Data import DataTable
from pyrevit import forms

import ew_common as ec              # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps       # the settings (lib/vesda_pipe_swap.py)

TITLE = "VESDA Tools - Config"
YES, NO = "Yes", "No"
NOT_LOADED = "(not loaded in this project)"

WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="VESDA Tools - Config" Width="1000" Height="620" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Exclude from Swapping = Yes: VESDA Pipe Swap never changes the family's type, and updates the P# of its ADDRESS (other fittings are swapped for the new pipe type's Routing Preferences parts). Address Type: End Cap, In Pipe, Barb and Capillary are addressed P#:S#:H# by VESDA Sampling Address (a Capillary joined by flex to an addressed point on the run copies its address), Test Port P#:S#:TP; Auto-Aspire exports them as ASPIRE's End Cap, Hole, Capillary and Test Point. Blank = not a sampling point."/>
        <DockPanel Grid.Row="1" Margin="0,0,0,6">
            <TextBlock Text="Search:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
            <ComboBox x:Name="show_box" Width="150" Margin="10,0,0,0" DockPanel.Dock="Right"
                      SelectionChanged="filter_changed"/>
            <TextBlock Text="Show:" VerticalAlignment="Center" Margin="10,0,0,0" DockPanel.Dock="Right"/>
            <TextBox x:Name="search_box" TextChanged="filter_changed"/>
        </DockPanel>
        <DataGrid x:Name="grid" Grid.Row="2" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTextColumn Header="Family Name" Binding="{Binding Family}" Width="*" IsReadOnly="True"/>
                <DataGridTextColumn Header="Fitting Type" Binding="{Binding Kind}" Width="190" IsReadOnly="True"/>
                <DataGridComboBoxColumn Header="Exclude from Swapping" SelectedItemBinding="{Binding Exclude}"
                                        Width="150"/>
                <DataGridComboBoxColumn Header="Address Type" SelectedItemBinding="{Binding Sampling}"
                                        Width="120"/>
            </DataGrid.Columns>
        </DataGrid>
        <GroupBox Grid.Row="3" Header="Sampling Point Tags (offered after VESDA Sampling Address; skipped where already tagged)" Margin="0,10,0,0">
            <StackPanel Orientation="Horizontal" Margin="6">
                <TextBlock Text="Pipe Fitting tag:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                <ComboBox x:Name="tag_fitting_box" Width="300" Margin="0,0,16,0"/>
                <TextBlock Text="Pipe Accessory tag:" VerticalAlignment="Center" Margin="0,0,6,0"/>
                <ComboBox x:Name="tag_accessory_box" Width="300"/>
            </StackPanel>
        </GroupBox>
        <DockPanel Grid.Row="4" Margin="0,10,0,0" LastChildFill="False">
            <TextBlock Text="Set selected rows' " VerticalAlignment="Center" DockPanel.Dock="Left"/>
            <ComboBox x:Name="column_box" Width="150" Margin="0,0,6,0" DockPanel.Dock="Left"
                      SelectionChanged="column_changed"/>
            <TextBlock Text="to" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
            <ComboBox x:Name="value_box" Width="110" Margin="0,0,8,0" DockPanel.Dock="Left"/>
            <Button Content="Set Selected" Width="100" Click="set_click" DockPanel.Dock="Left"/>
            <Button Content="Refresh List" Width="100" Margin="16,0,0,0" Click="refresh_click" DockPanel.Dock="Left"
                    ToolTip="Add families loaded in this project that are missing from the table, and remove the families that aren't loaded here"/>
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button Content="Save" Width="80" Margin="0,0,8,0" IsDefault="True" Click="save_click"
                    DockPanel.Dock="Right"/>
            <TextBlock x:Name="status_text" VerticalAlignment="Center" Margin="12,0,0,0" DockPanel.Dock="Left"/>
        </DockPanel>
    </Grid>
</Window>
"""

SHOW_ALL, SHOW_YES, SHOW_NO = "All families", "Excluded (Yes)", "Swapped (No)"
SHOW_POINTS, SHOW_NONE = "Any Address Type", "No Address Type"
NOT_ADDRESSED = ""           # a blank Address Type
COL_EXCLUDE, COL_SAMPLING = "Exclude from Swapping", "Address Type"
COLUMNS = {COL_EXCLUDE: "Exclude", COL_SAMPLING: "Sampling"}


class VesdaConfigWindow(forms.WPFWindow):
    def __init__(self, rows, doc=None):
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.result = None
        self.doc = doc
        self.table = DataTable("families")
        for col in ("Family", "Kind", "Exclude", "Sampling"):
            self.table.Columns.Add(col, clr.GetClrType(String))
        for name, kind, excluded, sampling in rows:
            row = self.table.NewRow()
            row["Family"], row["Kind"] = name, kind or NOT_LOADED
            row["Exclude"], row["Sampling"] = YES if excluded else NO, sampling or NOT_ADDRESSED
            self.table.Rows.Add(row)
        self.table.AcceptChanges()
        self.view = self.table.DefaultView
        self.view.Sort = "Family ASC"
        self.grid.Columns[2].ItemsSource = [YES, NO]
        self.grid.Columns[3].ItemsSource = [NOT_ADDRESSED] + list(vps.ADDRESS_TYPES)
        self.column_box.ItemsSource = [COL_EXCLUDE, COL_SAMPLING]
        self.column_box.SelectedIndex = 0
        self.show_box.ItemsSource = [SHOW_ALL, SHOW_YES, SHOW_NO, SHOW_POINTS, SHOW_NONE] + list(vps.ADDRESS_TYPES)
        self.column_changed(None, None)
        self.show_box.SelectedIndex = 0
        self.grid.ItemsSource = self.view
        self._status()
        self._show_tags(doc)

    def _tag_boxes(self):
        import device_tags as dt
        return {dt.PIPE_FITTING: self.tag_fitting_box, dt.PIPE_ACCESSORY: self.tag_accessory_box}

    def _show_tags(self, doc):
        import device_tags as dt
        saved = vps.sampling_tags()
        for cat, box in self._tag_boxes().items():
            items = [dt.NONE_LABEL] + (dt.tag_labels(doc, [cat]) if doc is not None else [])
            if saved.get(cat) and saved[cat] not in items:
                items.append(saved[cat])        # kept even when it isn't loaded in this project
            box.ItemsSource = items
            box.SelectedItem = saved.get(cat) or dt.NONE_LABEL

    def _tags(self):
        import device_tags as dt
        return dict((cat, u"%s" % box.SelectedItem) for cat, box in self._tag_boxes().items()
                    if box.SelectedItem and box.SelectedItem != dt.NONE_LABEL)

    def _commit_edits(self):
        try:
            from System.Windows.Controls import DataGridEditingUnit
            self.grid.CommitEdit(DataGridEditingUnit.Cell, True)
            self.grid.CommitEdit(DataGridEditingUnit.Row, True)
        except Exception:
            pass

    def _status(self):
        yes = sum(1 for r in self.table.Rows if str(r["Exclude"]) == YES)
        typed = sum(1 for r in self.table.Rows if str(r["Sampling"]))
        self.status_text.Text = "%d families, %d excluded, %d with an Address Type" % (
            self.table.Rows.Count, yes, typed)

    def filter_changed(self, sender, args):
        rules = []
        text = (self.search_box.Text or "").strip()
        if text:
            rules.append("(Family LIKE '*%s*' OR Kind LIKE '*%s*')" % (ec.like_text(text), ec.like_text(text)))
        show = self.show_box.SelectedItem
        if show == SHOW_YES:
            rules.append("Exclude = '%s'" % YES)
        elif show == SHOW_NO:
            rules.append("Exclude = '%s'" % NO)
        elif show == SHOW_POINTS:
            rules.append("Sampling <> ''")
        elif show == SHOW_NONE:
            rules.append("Sampling = ''")
        elif show in vps.ADDRESS_TYPES:
            rules.append("Sampling = '%s'" % show)
        self._commit_edits()
        self.view.RowFilter = " AND ".join(rules)

    def _set_selected(self, value, column=None):
        self._commit_edits()
        column = column or COLUMNS.get(self.column_box.SelectedItem, "Exclude")
        for item in list(self.grid.SelectedItems):
            item.Row[column] = value
        self._status()

    def column_changed(self, sender, args):
        """The values the chosen column takes: Yes / No, or the Address Types ((none) = blank)."""
        if self.column_box.SelectedItem == COL_SAMPLING:
            self.value_box.ItemsSource = ["(none)"] + list(vps.ADDRESS_TYPES)
        else:
            self.value_box.ItemsSource = [YES, NO]
        self.value_box.SelectedIndex = 0

    def set_click(self, sender, args):
        value = self.value_box.SelectedItem
        if value is None:
            return
        self._set_selected(NOT_ADDRESSED if value == "(none)" else value)

    def save_click(self, sender, args):
        self._commit_edits()
        self.result = ([str(r["Family"]) for r in self.table.Rows if str(r["Exclude"]) == YES],
                       dict((str(r["Family"]), str(r["Sampling"])) for r in self.table.Rows if str(r["Sampling"])),
                       self._tags())
        self.Close()

    def refresh_click(self, sender, args):
        """Add loaded families missing from the table; remove (after asking) the rows of families not loaded here."""
        if self.doc is None:
            return
        self._commit_edits()
        loaded = dict((name.lower(), (name, kind)) for name, kind in vps.loaded_families(self.doc))
        rows = dict((str(r["Family"]).lower(), r) for r in self.table.Rows)
        added = 0
        for low, (name, kind) in loaded.items():
            if low in rows:
                rows[low]["Kind"] = kind                    # loaded again since: show its kind
                continue
            row = self.table.NewRow()
            row["Family"], row["Kind"], row["Exclude"], row["Sampling"] = name, kind, NO, NOT_ADDRESSED
            self.table.Rows.Add(row)
            added += 1
        missing = [r for low, r in rows.items() if low not in loaded]
        removed = 0
        if missing:
            set_up = sum(1 for r in missing if str(r["Exclude"]) == YES or str(r["Sampling"]))
            go = ec.alert("Remove %d famil%s not loaded in this project from the list?"
                          % (len(missing), "y" if len(missing) == 1 else "ies"),
                          sub_msg=("%d of them have settings, which are deleted when you Save (for every project)."
                                   % set_up) if set_up else "",
                          title=TITLE, yes=True, no=True)
            if go:
                for r in missing:
                    self.table.Rows.Remove(r)
                removed = len(missing)
        self._status()
        self.status_text.Text += "  |  Refreshed: %d added, %d removed" % (added, removed)

    def cancel_click(self, sender, args):
        self.Close()


def show(doc):
    """Shows the window; (Exclude from Swapping names, {family: Address Type}, {category id: tag}) after Save, else
    None."""
    rows = vps.config_rows(doc)
    if not rows:
        ec.alert("No Pipe Fitting or Pipe Accessory families are loaded in this project.", title=TITLE)
        return None
    w = VesdaConfigWindow(rows, doc)
    w.ShowDialog()
    return w.result
