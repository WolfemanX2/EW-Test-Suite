# -*- coding: utf-8 -*-
# family_table module - version v1
# Change log (last change first):
#   v1 - Parameter Manager v1: FamilyTable / pick_families moved here from Family Placer (shared by both).
"""The families of a category in a sortable table with tick boxes (Family Placer, Parameter Manager).

FamilyTable      WPF window: tick box, Family Name, a count column; sort by clicking a column header
pick_families    shows it; the ticked family names in the order shown, or None when the tool is cancelled
"""
import clr
clr.AddReference("System.Data")          # needed before System.Data can be imported
from System import Boolean, String, Int32
from System.Data import DataTable
from pyrevit import forms
import ew_common as ec

XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Families" Width="560" Height="520" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock x:Name="intro" Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"/>
        <DataGrid x:Name="grid" Grid.Row="1" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True"
                  SelectionMode="Extended" SelectionUnit="FullRow"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTemplateColumn x:Name="tick_column" Header="Pick" SortMemberPath="Pick" Width="50">
                    <DataGridTemplateColumn.CellTemplate>
                        <DataTemplate>
                            <CheckBox HorizontalAlignment="Center" VerticalAlignment="Center"
                                      IsChecked="{Binding Pick, UpdateSourceTrigger=PropertyChanged}"/>
                        </DataTemplate>
                    </DataGridTemplateColumn.CellTemplate>
                </DataGridTemplateColumn>
                <DataGridTextColumn Header="Family Name" Binding="{Binding Family}" IsReadOnly="True" Width="*"/>
                <DataGridTextColumn x:Name="count_column" Header="Instances Placed" Binding="{Binding Count}"
                                    IsReadOnly="True" Width="110"/>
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
    """Families in a table: tick box, Family Name, a count. Sortable by any column. .result is the ticked family
    names in the order shown when Next was clicked, or None if cancelled."""
    def __init__(self, title, rows, intro, tick_header="Pick", count_header="Instances Placed", tool=None):
        forms.WPFWindow.__init__(self, XAML, literal_string=True)
        self.Title = title
        self.tool = tool or title
        self.intro.Text = intro
        self.tick_column.Header = tick_header
        self.count_column.Header = count_header
        table = DataTable()
        table.Columns.Add("Pick", Boolean)
        table.Columns.Add("Family", String)
        table.Columns.Add("Count", Int32)
        for name, count in rows:
            table.Rows.Add(True, name, count)
        self.table = table
        self.grid.ItemsSource = table.DefaultView
        self.result = None

    def _tick(self, rows, value):
        for row in rows:
            row["Pick"] = value

    def all_click(self, sender, args):
        self._tick(self.table.Rows, True)

    def none_click(self, sender, args):
        self._tick(self.table.Rows, False)

    def selected_click(self, sender, args):
        """Ticks the highlighted rows and unticks the rest."""
        chosen = set(self.table.Rows.IndexOf(item.Row) for item in self.grid.SelectedItems)
        for i in range(self.table.Rows.Count):
            self.table.Rows[i]["Pick"] = i in chosen

    def next_click(self, sender, args):
        picked = [u"%s" % item["Family"] for item in self.grid.Items if bool(item["Pick"])]
        if not picked:
            ec.alert("Tick at least one family.", title=self.tool)
            return
        self.result = picked
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


def pick_families(title, rows, intro, tool, tick_header="Pick", count_header="Instances Placed"):
    """rows: [(family name, count)]. The ticked families, in the table's order; None when the user closes the
    table and confirms cancelling the tool."""
    def show():
        window = FamilyTable(title, rows, intro, tick_header, count_header, tool)
        window.ShowDialog()
        return window.result
    return ec.until_answered(show, tool)
