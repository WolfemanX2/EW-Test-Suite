# -*- coding: utf-8 -*-
# vesda_config_editor module - version v2
# Change log (last change first):
#   v2 - VESDA Pipe Swap - Config fix: reference System.Data (and the WPF assemblies) before importing them -
#        the window failed to open with "No module named Data".
#   v1 - VESDA Pipe Swap - Config v3: new - the families as a table (Family Name, Fitting Type, Exclude from
#        Swapping Yes / No) with a search box and Set Selected to Yes / No, in place of the tick list.
"""The VESDA Pipe Swap - Config window: every Pipe Fitting and Pipe Accessory family in a table.

Exclude from Swapping = Yes marks a family as a sampling point: VESDA Pipe Swap never changes it, and renumbers the
P# of its ADDRESS. One row per family (not per type). Families saved as Yes that aren't loaded in this project are
listed too, so they're kept. show(doc) -> the family names set to Yes after Save, else None."""
import clr
clr.AddReference("System.Data")             # needed before System.Data can be imported
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")   # System.Windows.Controls (DataGridEditingUnit)
from System import String
from System.Data import DataTable
from pyrevit import forms

import ew_common as ec              # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps       # the settings (lib/vesda_pipe_swap.py)

TITLE = "VESDA Pipe Swap - Config"
YES, NO = "Yes", "No"
NOT_LOADED = "(not loaded in this project)"

WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="VESDA Pipe Swap - Config" Width="760" Height="560" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Set Exclude from Swapping to Yes for your sampling point families. VESDA Pipe Swap never changes their type, and updates the P# of their ADDRESS. Other fittings are swapped for the new pipe type's Routing Preferences parts."/>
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
            </DataGrid.Columns>
        </DataGrid>
        <DockPanel Grid.Row="3" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Set Selected to Yes" Width="130" Margin="0,0,8,0" Click="yes_click" DockPanel.Dock="Left"/>
            <Button Content="Set Selected to No" Width="130" Click="no_click" DockPanel.Dock="Left"/>
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button Content="Save" Width="80" Margin="0,0,8,0" IsDefault="True" Click="save_click"
                    DockPanel.Dock="Right"/>
            <TextBlock x:Name="status_text" VerticalAlignment="Center" Margin="12,0,0,0" DockPanel.Dock="Left"/>
        </DockPanel>
    </Grid>
</Window>
"""

SHOW_ALL, SHOW_YES, SHOW_NO = "All families", "Excluded (Yes)", "Swapped (No)"


class VesdaConfigWindow(forms.WPFWindow):
    def __init__(self, rows):
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.result = None
        self.table = DataTable("families")
        for col in ("Family", "Kind", "Exclude"):
            self.table.Columns.Add(col, clr.GetClrType(String))
        for name, kind, excluded in rows:
            row = self.table.NewRow()
            row["Family"], row["Kind"], row["Exclude"] = name, kind or NOT_LOADED, YES if excluded else NO
            self.table.Rows.Add(row)
        self.table.AcceptChanges()
        self.view = self.table.DefaultView
        self.view.Sort = "Family ASC"
        self.grid.Columns[2].ItemsSource = [YES, NO]
        self.show_box.ItemsSource = [SHOW_ALL, SHOW_YES, SHOW_NO]
        self.show_box.SelectedIndex = 0
        self.grid.ItemsSource = self.view
        self._status()

    def _commit_edits(self):
        try:
            from System.Windows.Controls import DataGridEditingUnit
            self.grid.CommitEdit(DataGridEditingUnit.Cell, True)
            self.grid.CommitEdit(DataGridEditingUnit.Row, True)
        except Exception:
            pass

    def _status(self):
        yes = sum(1 for r in self.table.Rows if str(r["Exclude"]) == YES)
        self.status_text.Text = "%d families, %d excluded" % (self.table.Rows.Count, yes)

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
        self._commit_edits()
        self.view.RowFilter = " AND ".join(rules)

    def _set_selected(self, value):
        self._commit_edits()
        for item in list(self.grid.SelectedItems):
            item.Row["Exclude"] = value
        self._status()

    def yes_click(self, sender, args):
        self._set_selected(YES)

    def no_click(self, sender, args):
        self._set_selected(NO)

    def save_click(self, sender, args):
        self._commit_edits()
        self.result = [str(r["Family"]) for r in self.table.Rows if str(r["Exclude"]) == YES]
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


def show(doc):
    """Shows the window; the family names set to Yes after Save, else None."""
    rows = vps.config_rows(doc)
    if not rows:
        ec.alert("No Pipe Fitting or Pipe Accessory families are loaded in this project.", title=TITLE)
        return None
    w = VesdaConfigWindow(rows)
    w.ShowDialog()
    return w.result
