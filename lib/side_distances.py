# -*- coding: utf-8 -*-
# side_distances module - version v3
# Change log (last change first):
#   v3 - Grid Bubbles v7 / Apply Annotation Crop v3: cancel check names the tool (tool=)
#   v2 - Grid Bubbles / Apply Annotation Crop: closing the side distances window asks before cancelling the tool.
#   v1 - Apply Annotation Crop v1 / Grid Bubbles v5: new - the Top / Bottom / Left / Right distance window, moved here
#        from Grid Bubbles so both tools use the same one.
"""A small window with one distance box per side (Top, Bottom, Left, Right), shared by the Sheet Tools.

ask(title, prompt, defaults)   {side: text} after OK, None when cancelled. The caller reads each text as a length
                               (e.g. grid_bubbles.parse_offset); sides are grid_bubbles.TOP / BOTTOM / LEFT / RIGHT.
"""
from pyrevit import forms
import ew_common as ec      # closing asks before cancelling the tool (lib/ew_common.py)

import grid_bubbles as gb

_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="Distances" SizeToContent="WidthAndHeight" ResizeMode="NoResize"
        WindowStartupLocation="CenterScreen" ShowInTaskbar="False">
    <StackPanel Margin="12">
        <TextBlock x:Name="prompt_text" Margin="0,0,0,10" MaxWidth="380" TextWrapping="Wrap"/>
        <Grid>
            <Grid.ColumnDefinitions>
                <ColumnDefinition Width="Auto"/>
                <ColumnDefinition Width="120"/>
            </Grid.ColumnDefinitions>
            <Grid.RowDefinitions>
                <RowDefinition/><RowDefinition/><RowDefinition/><RowDefinition/>
            </Grid.RowDefinitions>
            <TextBlock Grid.Row="0" Text="Top" VerticalAlignment="Center" Margin="0,0,10,6"/>
            <TextBox x:Name="top_box" Grid.Row="0" Grid.Column="1" Margin="0,0,0,6"/>
            <TextBlock Grid.Row="1" Text="Bottom" VerticalAlignment="Center" Margin="0,0,10,6"/>
            <TextBox x:Name="bottom_box" Grid.Row="1" Grid.Column="1" Margin="0,0,0,6"/>
            <TextBlock Grid.Row="2" Text="Left" VerticalAlignment="Center" Margin="0,0,10,6"/>
            <TextBox x:Name="left_box" Grid.Row="2" Grid.Column="1" Margin="0,0,0,6"/>
            <TextBlock Grid.Row="3" Text="Right" VerticalAlignment="Center" Margin="0,0,10,6"/>
            <TextBox x:Name="right_box" Grid.Row="3" Grid.Column="1" Margin="0,0,0,6"/>
        </Grid>
        <StackPanel Orientation="Horizontal" HorizontalAlignment="Right" Margin="0,8,0,0">
            <Button Content="OK" Width="80" Margin="0,0,8,0" IsDefault="True" Click="ok_click"/>
            <Button Content="Cancel" Width="80" IsCancel="True" Click="cancel_click"/>
        </StackPanel>
    </StackPanel>
</Window>
"""


class _SideDistances(forms.WPFWindow):
    def __init__(self, title, prompt, defaults):
        forms.WPFWindow.__init__(self, _XAML, literal_string=True)
        self.Title = title
        self.prompt_text.Text = prompt
        self.result = None
        self.boxes = {gb.TOP: self.top_box, gb.BOTTOM: self.bottom_box, gb.LEFT: self.left_box,
                      gb.RIGHT: self.right_box}
        for side, box in self.boxes.items():
            box.Text = defaults.get(side, '1/2"')

    def ok_click(self, sender, args):
        self.result = dict((side, (box.Text or "").strip()) for side, box in self.boxes.items())
        self.Close()

    def cancel_click(self, sender, args):
        self.Close()


def ask(title, prompt, defaults, tool=None):
    """{side: text} after OK, None when cancelled. defaults: {side: text} shown in the boxes."""
    def show():
        w = _SideDistances(title, prompt, defaults)
        w.ShowDialog()
        return w.result
    return ec.until_answered(show, tool or title)       # closing asks "Cancel <tool>?"
