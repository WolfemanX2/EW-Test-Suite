# -*- coding: utf-8 -*-
# sheet_positions_editor module - version v4
# Change log (last change first):
#   v4 - Sheet Positions - Config v6: Save / Save and Close / Close buttons; Close with unsaved changes asks Save and
#        Close / Close Without Saving / Keep Editing; saving through the script's saver, table refilled after Save
#   v3 - Sheet Positions - Config v4: load System.Data / PresentationCore / PresentationFramework before importing
#        from them (the window failed with "No module named Data").
#   v2 - Sheet Positions - Config v3: Title Horizontal / Title Vertical columns (the saved view title spot; blank =
#        none); a new title spot can be typed in, and clearing both removes it.
#   v1 - Sheet Positions - Config v2: new - the saved positions as an editable table (Name, Assigned Views,
#        Horizontal Offset, Vertical Offset, Anchor), with Delete Selected and Unassign Selected Views.
"""The Sheet Positions - Config window: every saved position of the project in a table.

Name and the two offsets can be typed over; offsets are lengths in the project's units, measured on the sheet from
the title block's insertion point (or the sheet origin) to the position's anchor - Horizontal to the right, Vertical
up. Title Horizontal / Title Vertical are the saved view title spot, measured the same way to the title's
insertion point (blank when the position doesn't hold one). Saving returns the edited data; the config script
stores it and offers to move the views of changed positions.
"""
import clr
clr.AddReference("System.Data")             # needed before System.Data can be imported
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")   # System.Windows.Controls (DataGridEditingUnit)
from System import String, Int32
from System.Data import DataTable, DataRowState
from pyrevit import forms

import ew_common as ec
import sheet_positions as sp

WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Sheet Positions - Config" Width="1000" Height="460" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip" Closing="window_closing">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Positions saved in this project. Double-click a Name or offset to change it. Offsets are measured on the sheet from the title block's insertion point (the sheet origin when a sheet has no title block or more than one) to the position's anchor: Horizontal to the right, Vertical up, in the project's length units. Title Horizontal / Vertical are where the view title goes, measured the same way; leave both blank for a position that doesn't move the title."/>
        <DataGrid x:Name="grid" Grid.Row="1" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTextColumn Header="Name" Binding="{Binding Name}" Width="1.6*"/>
                <DataGridTextColumn Header="Assigned Views" Binding="{Binding Views}" IsReadOnly="True" Width="0.7*"/>
                <DataGridTextColumn Header="Horizontal Offset" Binding="{Binding Horizontal}" Width="*"/>
                <DataGridTextColumn Header="Vertical Offset" Binding="{Binding Vertical}" Width="*"/>
                <DataGridTextColumn Header="Title Horizontal" Binding="{Binding TitleH}" Width="*"/>
                <DataGridTextColumn Header="Title Vertical" Binding="{Binding TitleV}" Width="*"/>
                <DataGridTextColumn Header="Anchor" Binding="{Binding Anchor}" IsReadOnly="True" Width="0.8*"/>
            </DataGrid.Columns>
        </DataGrid>
        <DockPanel Grid.Row="2" Margin="0,10,0,0" LastChildFill="False">
            <Button Content="Delete Selected" Width="120" Margin="0,0,8,0" Click="delete_click" DockPanel.Dock="Left"/>
            <Button x:Name="unassign_btn" Content="Unassign Selected Views" Width="190" Click="unassign_click"
                    DockPanel.Dock="Left"/>
            <Button Content="Close" Width="80" Click="close_click" DockPanel.Dock="Right"/>
            <Button Content="Save and Close" Width="110" Margin="0,0,8,0" Click="save_close_click" DockPanel.Dock="Right"/>
            <Button Content="Save" Width="80" Margin="0,0,8,0" Click="save_click" DockPanel.Dock="Right"/>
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
    def __init__(self, doc, data, selected_uids, saver=None):
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.doc = doc
        self.result = None
        self.saver = saver      # saver(new data, [names moved]): True when saved
        self.selected_uids = selected_uids
        self.table = DataTable("positions")
        for col in ("Original", "Name", "Views", "Horizontal", "Vertical", "TitleH", "TitleV", "Anchor",
                    "H0", "V0", "TH0", "TV0"):
            self.table.Columns.Add(col, clr.GetClrType(Int32 if col == "Views" else String))
        self._fill(data)
        self.grid.ItemsSource = self.table.DefaultView

    def _fill(self, data):
        """The table from data (again after each Save)."""
        doc = self.doc
        self.data = data
        self.unassign = set()
        self.selected = [u for u in self.selected_uids if u in data["assigned"]]
        self._update_unassign_button()
        self.table.Rows.Clear()
        counts = sp.assigned_count(doc, data)
        for name in sorted(data["positions"], key=lambda n: n.lower()):
            pos = data["positions"][name]
            h, v = ec.format_length(doc, pos["x"]), ec.format_length(doc, pos["y"])
            row = self.table.NewRow()
            row["Original"], row["Name"], row["Views"], row["Anchor"] = name, name, counts.get(name, 0), pos["anchor"]
            row["Horizontal"], row["Vertical"], row["H0"], row["V0"] = h, v, h, v
            title = pos.get("title")
            th = ec.format_length(doc, title["x"]) if title else ""
            tv = ec.format_length(doc, title["y"]) if title else ""
            row["TitleH"], row["TitleV"], row["TH0"], row["TV0"] = th, tv, th, tv
            self.table.Rows.Add(row)
        self.table.AcceptChanges()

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

    def _length(self, row, col, old_col, name, label, stored):
        """The value in feet: unchanged text keeps the stored value exactly (no rounding to the display units);
        None for a blank cell."""
        text = _text(row[col]).strip()
        if text == _text(row[old_col]) and stored is not None:
            return stored
        if not text:
            return None
        value = ec.parse_length(self.doc, text)
        if value is None:
            raise ValueError("'%s': couldn't read the %s '%s'." % (name, label, text))
        return value

    def save_click(self, sender, args):
        self._save()

    def save_close_click(self, sender, args):
        if self._save():
            self.closing_ok = True
            self.Close()

    def close_click(self, sender, args):
        self.Close()

    def window_closing(self, sender, args):
        self._commit_edits()
        ec.closing_config(self, args, lambda: self.table.GetChanges() is not None or bool(self.unassign),
                          self._save, "Sheet Positions - Config")

    def _save(self):
        """Save through self.saver; True when saved (the table then shows the saved positions)."""
        self._commit_edits()
        try:
            rows = []
            for row in _live(self.table):
                name = _text(row["Name"]).strip()
                pos = self.data["positions"][_text(row["Original"])]
                old_title = pos.get("title") or {}
                x = self._length(row, "Horizontal", "H0", name, "horizontal offset", pos["x"])
                y = self._length(row, "Vertical", "V0", name, "vertical offset", pos["y"])
                if x is None or y is None:
                    raise ValueError("'%s': the horizontal and vertical offsets can't be blank." % name)
                tx = self._length(row, "TitleH", "TH0", name, "title horizontal", old_title.get("x"))
                ty = self._length(row, "TitleV", "TV0", name, "title vertical", old_title.get("y"))
                if (tx is None) != (ty is None):
                    raise ValueError("'%s': fill in both title values, or leave both blank." % name)
                rows.append((_text(row["Original"]), name, x, y, None if tx is None else (tx, ty)))
            result = sp.apply_edits(self.data, rows, self.unassign)
        except ValueError as ex:
            ec.alert(str(ex), title="Sheet Positions - Config")
            return False
        if not self.saver(*result):
            return False
        self.result = result
        self._fill(result[0])
        return True


def edit(doc, data, selected_uids, saver):
    """Shows the window. Save and Save and Close call saver(new data, [names whose offsets changed]), which saves
    (and offers to move the views) and returns True when saved. Returns the last saved result, or None."""
    w = SheetPositionsWindow(doc, data, selected_uids, saver)
    w.ShowDialog()
    return w.result
