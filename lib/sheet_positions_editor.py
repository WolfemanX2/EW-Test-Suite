# -*- coding: utf-8 -*-
# sheet_positions_editor module - version v1
# Change log (last change first):
#   v1 - Sheet Positions - Config v2: new - the saved positions as an editable table (Name, Assigned Views,
#        Horizontal Offset, Vertical Offset, Anchor), with Delete Selected and Unassign Selected Views.
"""The Sheet Positions - Config window: every saved position of the project in a table.

Name and the two offsets can be typed over; offsets are lengths in the project's units, measured on the sheet from
the title block's insertion point (or the sheet origin) to the position's anchor - Horizontal to the right, Vertical
up. Saving returns the edited data; the config script stores it and offers to move the views of changed positions.
"""
import clr
from System import String, Int32
from System.Data import DataTable, DataRowState
from pyrevit import forms

import ew_common as ec
import sheet_positions as sp

WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Sheet Positions - Config" Width="820" Height="460" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Positions saved in this project. Double-click a Name or offset to change it. Offsets are measured on the sheet from the title block's insertion point (the sheet origin when a sheet has no title block or more than one) to the position's anchor: Horizontal to the right, Vertical up, in the project's length units."/>
        <DataGrid x:Name="grid" Grid.Row="1" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTextColumn Header="Name" Binding="{Binding Name}" Width="1.6*"/>
                <DataGridTextColumn Header="Assigned Views" Binding="{Binding Views}" IsReadOnly="True" Width="0.7*"/>
                <DataGridTextColumn Header="Horizontal Offset" Binding="{Binding Horizontal}" Width="*"/>
                <DataGridTextColumn Header="Vertical Offset" Binding="{Binding Vertical}" Width="*"/>
                <DataGridTextColumn Header="Anchor" Binding="{Binding Anchor}" IsReadOnly="True" Width="0.8*"/>
            </DataGrid.Columns>
        </DataGrid>
        <DockPanel Grid.Row="2" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Delete Selected" Width="120" Margin="0,0,8,0" Click="delete_click" DockPanel.Dock="Left"/>
            <Button x:Name="unassign_btn" Content="Unassign Selected Views" Width="190" Click="unassign_click"
                    DockPanel.Dock="Left"/>
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click" DockPanel.Dock="Right"/>
            <Button Content="Save" Width="80" Margin="0,0,8,0" IsDefault="True" Click="save_click"
                    DockPanel.Dock="Right"/>
        </DockPanel>
    </Grid>
</Window>
"""


def _text(value):
    """A cell's text ('' for an emptied cell, which the table holds as DBNull)."""
    try:
        from System import DBNull
        if value is None or value is DBNull.Value or isinstance(value, DBNull):
            return ""
    except Exception:
        pass
    return str(value)


def _live(table):
    for row in table.Rows:
        if row.RowState != DataRowState.Deleted:
            yield row


class SheetPositionsWindow(forms.WPFWindow):
    """self.result = (new data, [names whose offsets changed]) after Save, else None.
    selected_uids: UniqueIds of the viewports selected in Revit (for Unassign Selected Views)."""
    def __init__(self, doc, data, selected_uids):
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.doc = doc
        self.data = data
        self.result = None
        self.unassign = set()
        self.selected = [u for u in selected_uids if u in data["assigned"]]
        self._update_unassign_button()

        counts = sp.assigned_count(doc, data)
        self.table = DataTable("positions")
        for col in ("Original", "Name", "Views", "Horizontal", "Vertical", "Anchor", "H0", "V0"):
            self.table.Columns.Add(col, clr.GetClrType(Int32 if col == "Views" else String))
        for name in sorted(data["positions"], key=lambda n: n.lower()):
            pos = data["positions"][name]
            h, v = ec.format_length(doc, pos["x"]), ec.format_length(doc, pos["y"])
            row = self.table.NewRow()
            row["Original"], row["Name"], row["Views"], row["Anchor"] = name, name, counts.get(name, 0), pos["anchor"]
            row["Horizontal"], row["Vertical"], row["H0"], row["V0"] = h, v, h, v
            self.table.Rows.Add(row)
        self.table.AcceptChanges()
        self.grid.ItemsSource = self.table.DefaultView

    def _update_unassign_button(self):
        left = [u for u in self.selected if u not in self.unassign]
        self.unassign_btn.IsEnabled = bool(left)
        self.unassign_btn.Content = ("Unassign Selected Views (%d)" % len(left) if left
                                     else "Unassign Selected Views")

    def _commit_edits(self):
        try:
            from System.Windows.Controls import DataGridEditingUnit
            self.grid.CommitEdit(DataGridEditingUnit.Cell, True)
            self.grid.CommitEdit(DataGridEditingUnit.Row, True)
        except Exception:
            pass

    def delete_click(self, sender, args):
        self._commit_edits()
        for item in list(self.grid.SelectedItems):
            item.Row.Delete()

    def unassign_click(self, sender, args):
        self.unassign.update(self.selected)
        self._update_unassign_button()
        ec.alert("%d selected view(s) will be unassigned when you Save. They stay where they are." %
                 len(self.selected), title="Sheet Positions - Config")

    def _length(self, row, col, old_col, name):
        """The offset in feet: unchanged text keeps the stored value exactly (no rounding to the display units)."""
        text = _text(row[col]).strip()
        if text == _text(row[old_col]):
            return self.data["positions"][_text(row["Original"])]["x" if col == "Horizontal" else "y"]
        value = ec.parse_length(self.doc, text)
        if value is None:
            raise ValueError("'%s': couldn't read the %s offset '%s'." % (name, col.lower(), text))
        return value

    def save_click(self, sender, args):
        self._commit_edits()
        try:
            rows = []
            for row in _live(self.table):
                name = _text(row["Name"]).strip()
                rows.append((_text(row["Original"]), name, self._length(row, "Horizontal", "H0", name),
                             self._length(row, "Vertical", "V0", name)))
            self.result = sp.apply_edits(self.data, rows, self.unassign)
        except ValueError as ex:
            ec.alert(str(ex), title="Sheet Positions - Config")
            return
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


def edit(doc, data, selected_uids):
    """Shows the window; (new data, [names whose offsets changed]) after Save, else None."""
    w = SheetPositionsWindow(doc, data, selected_uids)
    w.ShowDialog()
    return w.result
