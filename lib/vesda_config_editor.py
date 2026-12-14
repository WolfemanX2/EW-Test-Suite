# -*- coding: utf-8 -*-
# vesda_config_editor module - version v17
# Change log (last change first):
#   v17 - VESDA Tools - Config: click a column header to sort by it (again to reverse); families keep their types
#         under them (ew_common.header_sort / sort_grouped).
#   v16 - VESDA Tools - Config v17: Save / Save and Close / Close buttons; Close with unsaved changes asks Save and
#         Close / Close Without Saving / Keep Editing; saving moved into the window (saver), status shows what was
#         saved
#   v15 - VESDA Tools - Config v16: help text - Branch and Tee options removed (Branch / Tee covers both).
#   v14 - VESDA Tools - Config v15: help text names the Branch / Tee option (Auto-Aspire picks per fitting).
#   v13 - VESDA Tools - Config v14: columns Family / Type | Revit Fitting Type | Aspire Fitting Type | Exclude
#         from Swapping; Aspire Fitting Type Elbow (one option) and N/A; blank = not set yet; Reset User Config
#         (clears every setting, kept when you Save); 'Show shared families' (hidden by default).
"""The VESDA Tools - Config window: every Pipe Fitting and Pipe Accessory family in a table, each with its types under
it (double-click a family's name, or Expand All), as in Auto Circuit Config.

Exclude from Swapping = Yes: VESDA Pipe Swap never changes the fitting and renumbers the P# of its ADDRESS. Aspire
Fitting Type: what Auto-Aspire exports it as; the sampling kinds are addressed by VESDA Sampling Address. Setting a family sets all its
types; a type can be set on its own, and its family then shows <varies>. A type's setting wins over its family's.
Families and types with settings that aren't loaded in this project are listed too, so they're kept (Refresh List
removes them, after asking). VESDA Sampling Address: the tag offered after addressing, and the Standard Hole Size (a hole of any other size is
addressed P#:S#:H#:size).
show(doc) -> (families excluded, {family: Aspire Fitting Type}, {'Family : Type': excluded}, {'Family : Type': Aspire Fitting Type},
{category id: tag label}, Standard Hole Size or None) after Save, else None."""
import clr
clr.AddReference("System.Data")             # needed before System.Data can be imported
clr.AddReference("PresentationCore")
clr.AddReference("PresentationFramework")   # System.Windows.Controls (DataGridEditingUnit)
from System import String, Boolean
from System.Data import DataTable
from pyrevit import forms

import ew_common as ec              # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps       # the settings (lib/vesda_pipe_swap.py)

TITLE = "VESDA Tools - Config"
YES, NO = "Yes", "No"
VARIES = "<varies>"
NOT_LOADED = "(not loaded in this project)"
OPEN, CLOSED = u"▾", u"▸"
INDENT = u"      "
NO_STANDARD = "(none)"
HOLE_SIZE_CHOICES = ['5/64"', '3/32"', '1/8"', '9/64"', '5/32"', '11/64"', '3/16"', '13/64"', '1/4"']

WINDOW_XAML = """
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
        xmlns:x="http://schemas.microsoft.com/winfx/2006/xaml"
        Title="VESDA Tools - Config" Width="1000" Height="640" WindowStartupLocation="CenterScreen"
        ShowInTaskbar="False" ResizeMode="CanResizeWithGrip" Closing="window_closing">
    <Grid Margin="10">
        <Grid.RowDefinitions>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="*"/>
            <RowDefinition Height="Auto"/>
            <RowDefinition Height="Auto"/>
        </Grid.RowDefinitions>
        <TextBlock Grid.Row="0" TextWrapping="Wrap" Margin="0,0,0,8"
                   Text="Aspire Fitting Type: what Auto-Aspire exports the fitting as. Sampling Hole, Capillary, Barb (a capillary on a flex drop) and End Cap are sampling points, addressed P#:S#:H# by VESDA Sampling Address (a Capillary joined by flex to an addressed point on the run copies its address); Test Point is addressed P#:S#:TP. Elbow: 45 or 90 from its Angle parameter. Branch / Tee: Auto-Aspire picks Branch where the run goes straight through, else Tee (a saved Branch or Tee reads as Branch / Tee). N/A: left out of the ASPIRE export. Blank = not set yet: Auto-Aspire and VESDA Sampling Address show you the fitting and ask (Remember Choice saves the answer here, on its type). Exclude from Swapping = Yes: VESDA Pipe Swap never changes the fitting's type, and updates the P# of its ADDRESS. Click a column header to sort by it (again to reverse). Double-click a family to see its types: setting a family sets all its types; a type can be set on its own (the family then shows &lt;varies&gt;)."/>
        <DockPanel Grid.Row="1" Margin="0,0,0,6">
            <TextBlock Text="Search:" VerticalAlignment="Center" Margin="0,0,6,0" DockPanel.Dock="Left"/>
            <ComboBox x:Name="show_box" Width="170" Margin="10,0,0,0" DockPanel.Dock="Right"
                      SelectionChanged="filter_changed"/>
            <TextBlock Text="Show:" VerticalAlignment="Center" Margin="10,0,0,0" DockPanel.Dock="Right"/>
            <CheckBox x:Name="unloaded_box" Content="Show families not in this project" VerticalAlignment="Center"
                      Margin="10,0,0,0" DockPanel.Dock="Right" Checked="filter_changed" Unchecked="filter_changed"
                      ToolTip="Families and types that aren't loaded in this project are hidden unless this is ticked. Their settings are kept either way."/>
            <CheckBox x:Name="shared_box" Content="Show shared families" VerticalAlignment="Center"
                      Margin="10,0,0,0" DockPanel.Dock="Right" Checked="filter_changed" Unchecked="filter_changed"
                      ToolTip="Shared families (usually nested in other fittings) are hidden unless this is ticked. Their settings are kept either way."/>
            <Button Content="Collapse All" Width="90" Margin="6,0,0,0" Click="collapse_click" DockPanel.Dock="Right"/>
            <Button Content="Expand All" Width="90" Margin="10,0,0,0" Click="expand_click" DockPanel.Dock="Right"/>
            <TextBox x:Name="search_box" TextChanged="filter_changed"/>
        </DockPanel>
        <DataGrid x:Name="grid" Grid.Row="2" AutoGenerateColumns="False"
                  CanUserAddRows="False" CanUserDeleteRows="False" CanUserSortColumns="True" Sorting="grid_sorting"
                  SelectionMode="Extended" SelectionUnit="FullRow" MouseDoubleClick="grid_double_click"
                  GridLinesVisibility="All" HeadersVisibility="Column">
            <DataGrid.Columns>
                <DataGridTextColumn Header="" Binding="{Binding Arrow}" Width="24" IsReadOnly="True" CanUserSort="False"/>
                <DataGridTextColumn Header="Family / Type" Binding="{Binding Name}" Width="*" IsReadOnly="True"
                                    SortMemberPath="Name"/>
                <DataGridTextColumn Header="Revit Fitting Type" Binding="{Binding Kind}" Width="160" IsReadOnly="True"
                                    SortMemberPath="Kind"/>
                <DataGridComboBoxColumn Header="Aspire Fitting Type" SelectedItemBinding="{Binding Sampling}"
                                        Width="140" SortMemberPath="Sampling"/>
                <DataGridComboBoxColumn Header="Exclude from Swapping" SelectedItemBinding="{Binding Exclude}"
                                        Width="150" SortMemberPath="Exclude"/>
            </DataGrid.Columns>
        </DataGrid>
        <GroupBox Grid.Row="3" Header="VESDA Sampling Address" Margin="0,10,0,0">
            <StackPanel Orientation="Horizontal" Margin="6">
                <TextBlock Text="Sampling point tag:" VerticalAlignment="Center" Margin="0,0,6,0"
                           ToolTip="Offered after addressing; sampling points that already have it in the view are skipped"/>
                <ComboBox x:Name="tag_fitting_box" Width="300" Margin="0,0,16,0"/>
                <TextBlock Text="Standard Hole Size:" VerticalAlignment="Center" Margin="0,0,6,0"
                           ToolTip="A hole of any other size is addressed P#:S#:H#:size, e.g. P1:S0:H3:1/8&quot;"/>
                <ComboBox x:Name="hole_size_box" Width="100"/>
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
                    ToolTip="Add families and types loaded in this project that are missing from the table, and remove the ones that aren't loaded here"/>
            <Button Content="Reset User Config" Width="120" Margin="8,0,0,0" Click="reset_click" DockPanel.Dock="Left"
                    ToolTip="Clear every setting: all Aspire Fitting Types blank, nothing excluded, no tag, no Standard Hole Size (kept only when you Save)"/>
            <Button Content="Close" Width="80" Click="close_click" DockPanel.Dock="Right"/>
            <Button Content="Save and Close" Width="110" Margin="0,0,8,0" Click="save_close_click" DockPanel.Dock="Right"/>
            <Button Content="Save" Width="80" Margin="0,0,8,0" Click="save_click" DockPanel.Dock="Right"/>
            <TextBlock x:Name="status_text" VerticalAlignment="Center" Margin="12,0,0,0" DockPanel.Dock="Left"/>
        </DockPanel>
    </Grid>
</Window>
"""

SHOW_ALL, SHOW_YES, SHOW_NO = "All families", "Excluded (Yes)", "Swapped (No)"
SHOW_POINTS, SHOW_NONE = "Any Aspire Fitting Type", "Not set (blank)"
NOT_ADDRESSED = ""           # a blank Aspire Fitting Type: not set yet (the tools ask)
COL_EXCLUDE, COL_SAMPLING = "Exclude from Swapping", "Aspire Fitting Type"
COLUMNS = {COL_EXCLUDE: "Exclude", COL_SAMPLING: "Sampling"}
DEFAULTS = {"Exclude": NO, "Sampling": NOT_ADDRESSED}


class VesdaConfigWindow(forms.WPFWindow):
    def __init__(self, rows, doc=None, shared=None, saver=None):
        forms.WPFWindow.__init__(self, WINDOW_XAML, literal_string=True)
        self.result = None
        self.saver = saver      # saver(result): writes the settings, returns a short note of what was saved
        self.doc = doc
        self._busy = False                  # True while a family's value is copied to its types (or back)
        self.family_rows, self.type_rows = {}, {}
        self.shared = shared or set()       # shared families (lower case), hidden unless Show shared families
        self.table = DataTable("families")
        text = clr.GetClrType(String)
        for col in ("Arrow", "Name", "Family", "Type", "Kind", "Exclude", "Sampling", "Shared", "SortKey"):
            self.table.Columns.Add(col, text)
        for col in ("IsFamily", "Expanded"):
            self.table.Columns.Add(col, clr.GetClrType(Boolean))
        for r in rows:
            self._add_family(r["family"], r["kind"], YES if r["excluded"] else NO, r["address"] or NOT_ADDRESSED)
            for t in r["types"]:
                self._add_type(r["family"], t["name"], t["loaded"], YES if t["excluded"] else NO,
                               t["address"] or NOT_ADDRESSED)
            self._summarise(r["family"])
        self.table.AcceptChanges()
        self.table.ColumnChanged += self._value_changed
        self.view = self.table.DefaultView
        self.sort_by = ("Name", False)      # header click: (column, descending)
        self._resort()
        self.view.Sort = "SortKey ASC"
        self.grid.Columns[3].ItemsSource = [NOT_ADDRESSED] + list(vps.ADDRESS_TYPES) + [VARIES]
        self.grid.Columns[4].ItemsSource = [YES, NO, VARIES]
        self.column_box.ItemsSource = [COL_SAMPLING, COL_EXCLUDE]
        self.column_box.SelectedIndex = 0
        self.show_box.ItemsSource = [SHOW_ALL, SHOW_YES, SHOW_NO, SHOW_POINTS, SHOW_NONE] + list(vps.ADDRESS_TYPES)
        self.column_changed(None, None)
        self.show_box.SelectedIndex = 0
        self.grid.ItemsSource = self.view
        self.filter_changed(None, None)
        self._status()
        self._show_tags(doc)
        self.saved = self._collect()        # what Close compares against, to ask about unsaved changes

    # ---------- Rows ----------
    def _add_family(self, family, kind, excluded, address):
        row = self.table.NewRow()
        row["Arrow"], row["Name"], row["Family"], row["Type"] = u"", family, family, u""
        row["Kind"] = kind or NOT_LOADED
        row["Exclude"], row["Sampling"] = excluded, address
        row["Shared"] = YES if family.lower() in self.shared else NO
        row["IsFamily"], row["Expanded"] = True, False
        self.table.Rows.Add(row)
        self.family_rows[family] = row
        self.type_rows.setdefault(family, [])
        return row

    def _add_type(self, family, type_name, loaded, excluded, address):
        row = self.table.NewRow()
        frow = self.family_rows[family]
        row["Arrow"], row["Name"], row["Family"], row["Type"] = u"", INDENT + type_name, family, type_name
        row["Kind"] = u"" if loaded else NOT_LOADED
        row["Exclude"], row["Sampling"] = excluded, address
        row["Shared"] = frow["Shared"]
        row["IsFamily"], row["Expanded"] = False, bool(frow["Expanded"])
        self.table.Rows.Add(row)
        self.type_rows[family].append(row)
        frow["Arrow"] = OPEN if frow["Expanded"] else CLOSED
        return row

    def _summarise(self, family):
        """The family row shows its types' value, or <varies> when they differ."""
        types = self.type_rows.get(family) or []
        if not types:
            return
        frow = self.family_rows[family]
        for col in ("Exclude", "Sampling"):
            values = set(str(t[col]) for t in types)
            frow[col] = values.pop() if len(values) == 1 else VARIES

    def _value_changed(self, sender, e):
        """Setting a family sets all its types; setting a type updates its family's summary."""
        col = e.Column.ColumnName
        if self._busy or col not in ("Exclude", "Sampling"):
            return
        row = e.Row
        family = str(row["Family"])
        self._busy = True
        try:
            if row["IsFamily"]:
                value = str(row[col])
                if value == VARIES:
                    self._summarise(family)          # <varies> isn't a value to set
                else:
                    for t in self.type_rows.get(family) or []:
                        t[col] = value
            else:
                if str(row[col]) == VARIES:
                    row[col] = DEFAULTS[col]
                self._summarise(family)
        finally:
            self._busy = False
        self._status()

    # ---------- Showing types ----------
    def _expand(self, family, expanded):
        frow = self.family_rows.get(family)
        if frow is None or not self.type_rows.get(family):
            return
        frow["Expanded"], frow["Arrow"] = expanded, (OPEN if expanded else CLOSED)
        for t in self.type_rows[family]:
            t["Expanded"] = expanded

    def grid_double_click(self, sender, args):
        column = self.grid.CurrentColumn
        if column is not None and column.DisplayIndex > 2:
            return              # a double-click on a setting opens its drop-down instead
        row = getattr(self.grid.CurrentItem, "Row", None)
        if row is None or not row["IsFamily"]:
            return
        self._commit_edits()
        self._expand(str(row["Family"]), not row["Expanded"])

    def expand_click(self, sender, args):
        self._commit_edits()
        for family in list(self.family_rows):
            self._expand(family, True)

    def collapse_click(self, sender, args):
        self._commit_edits()
        for family in list(self.family_rows):
            self._expand(family, False)

    # ---------- Tags ----------
    def _tag_boxes(self):
        import device_tags as dt
        return {dt.PIPE_FITTING: self.tag_fitting_box}

    def _show_tags(self, doc):
        import device_tags as dt
        saved = vps.sampling_tags()
        for cat, box in self._tag_boxes().items():
            items = [dt.NONE_LABEL] + (dt.tag_labels(doc, [cat]) if doc is not None else [])
            if saved.get(cat) and saved[cat] not in items:
                items.append(saved[cat])        # kept even when it isn't loaded in this project
            box.ItemsSource = items
            box.SelectedItem = saved.get(cat) or dt.NONE_LABEL
        self.hole_size_box.ItemsSource = [NO_STANDARD] + HOLE_SIZE_CHOICES
        self.hole_size_box.SelectedItem = vps.standard_hole_size() or NO_STANDARD

    def _tags(self):
        import device_tags as dt
        return dict((cat, u"%s" % box.SelectedItem) for cat, box in self._tag_boxes().items()
                    if box.SelectedItem and box.SelectedItem != dt.NONE_LABEL)

    # ---------- Filter, status, editing ----------
    def _commit_edits(self):
        try:
            from System.Windows.Controls import DataGridEditingUnit
            self.grid.CommitEdit(DataGridEditingUnit.Cell, True)
            self.grid.CommitEdit(DataGridEditingUnit.Row, True)
        except Exception:
            pass

    def _status(self):
        families = list(self.family_rows.values())
        types = sum(len(v) for v in self.type_rows.values())
        yes = sum(1 for r in families if str(r["Exclude"]) in (YES, VARIES))
        typed = sum(1 for r in families if str(r["Sampling"]))
        self.status_text.Text = "%d families (%d types), %d excluded, %d with an Aspire Fitting Type" % (
            len(families), types, yes, typed)
        if self.shared:
            self.status_text.Text += ", %d shared" % sum(1 for r in families if str(r["Shared"]) == YES)

    def filter_changed(self, sender, args):
        rules = ["(IsFamily = True OR Expanded = True)"]
        text = (self.search_box.Text or "").strip()
        if text:
            like = ec.like_text(text)
            rules.append("(Family LIKE '*%s*' OR Type LIKE '*%s*' OR Kind LIKE '*%s*')" % (like, like, like))
        if not self.unloaded_box.IsChecked:
            rules.append("Kind <> '%s'" % NOT_LOADED.replace("'", "''"))    # not loaded here: hidden, still saved
        if not self.shared_box.IsChecked:
            rules.append("Shared <> '%s'" % YES)                            # shared families: hidden, still saved
        show = self.show_box.SelectedItem

        def value(col, wanted):
            return "(%s = '%s' OR (IsFamily = True AND %s = '%s'))" % (col, wanted, col, VARIES)
        if show == SHOW_YES:
            rules.append(value("Exclude", YES))
        elif show == SHOW_NO:
            rules.append(value("Exclude", NO))
        elif show == SHOW_POINTS:
            rules.append("Sampling <> ''")
        elif show == SHOW_NONE:
            rules.append(value("Sampling", ""))
        elif show in vps.ADDRESS_TYPES:
            rules.append(value("Sampling", show))
        self._commit_edits()
        self.view.RowFilter = " AND ".join(rules)

    def _set_selected(self, value, column=None):
        self._commit_edits()
        column = column or COLUMNS.get(self.column_box.SelectedItem, "Exclude")
        for item in list(self.grid.SelectedItems):
            item.Row[column] = value
        self._status()

    def column_changed(self, sender, args):
        """The values the chosen column takes: Yes / No, or the Aspire Fitting Types ((none) = blank)."""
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

    # ---------- Refresh, save ----------
    def refresh_click(self, sender, args):
        """Add loaded families and types missing from the table; remove (after asking) the ones not loaded here."""
        if self.doc is None:
            return
        self._commit_edits()
        loaded = dict((name.lower(), (name, kind, types)) for name, kind, types in vps.loaded_families(self.doc))
        try:
            self.shared = vps.shared_families(self.doc)
        except Exception:
            pass
        added = 0
        self._busy = True
        try:
            by_lower = dict((f.lower(), f) for f in self.family_rows)
            for low, (name, kind, types) in loaded.items():
                if low not in by_lower:
                    self._add_family(name, kind, NO, NOT_ADDRESSED)
                    family = name
                    added += 1
                else:
                    family = by_lower[low]
                    self.family_rows[family]["Kind"] = kind      # loaded again since: show its kind
                frow = self.family_rows[family]
                have = dict((str(t["Type"]).lower(), t) for t in self.type_rows[family])
                for tname in types:
                    if tname.lower() in have:
                        have[tname.lower()]["Kind"] = u""
                        continue
                    inherit = dict((c, str(frow[c]) if str(frow[c]) != VARIES else DEFAULTS[c])
                                   for c in ("Exclude", "Sampling"))
                    self._add_type(family, tname, True, inherit["Exclude"], inherit["Sampling"])
                    added += 1
                self._summarise(family)
        finally:
            self._busy = False
        missing_families = [f for f in self.family_rows if f.lower() not in loaded]
        missing_types = []
        for f, trows in self.type_rows.items():
            if f.lower() in loaded:
                here = set(t.lower() for t in loaded[f.lower()][2])
                missing_types += [t for t in trows if str(t["Type"]).lower() not in here]
        removed = 0
        if missing_families or missing_types:
            rows = [self.family_rows[f] for f in missing_families] + missing_types
            set_up = sum(1 for r in rows if str(r["Exclude"]) in (YES, VARIES) or str(r["Sampling"]))
            go = ec.alert("Remove %d famil%s and %d type%s not loaded in this project from the list?"
                          % (len(missing_families), "y" if len(missing_families) == 1 else "ies",
                             len(missing_types), "" if len(missing_types) == 1 else "s"),
                          sub_msg=("%d of them have settings, which are deleted when you Save (for every project)."
                                   % set_up) if set_up else "",
                          title=TITLE, yes=True, no=True)
            if go:
                self._busy = True
                try:
                    for f in missing_families:
                        for t in self.type_rows.pop(f, []):
                            self.table.Rows.Remove(t)
                        self.table.Rows.Remove(self.family_rows.pop(f))
                        removed += 1
                    for t in missing_types:
                        f = str(t["Family"])
                        if f in self.type_rows and t in self.type_rows[f]:
                            self.type_rows[f].remove(t)
                            self.table.Rows.Remove(t)
                            removed += 1
                            if not self.type_rows[f]:
                                self.family_rows[f]["Arrow"] = u""
                            self._summarise(f)
                finally:
                    self._busy = False
        self._resort()
        self._status()
        self.status_text.Text += "  |  Refreshed: %d added, %d removed" % (added, removed)

    # ---------- Sorting ----------
    def _resort(self):
        """Families in the order of the sorted column, each with its types under it."""
        column, descending = self.sort_by
        ec.sort_grouped(self.family_rows, self.type_rows, lambda r: r[column], descending)

    def grid_sorting(self, sender, args):
        """Click a column header to sort by it, again to reverse."""
        self._commit_edits()
        self.sort_by = ec.header_sort(self.grid, args)
        self._resort()

    def reset_click(self, sender, args):
        """Reset User Config: every Aspire Fitting Type blank, nothing excluded, no tag, no Standard Hole Size."""
        go = ec.alert("Reset your VESDA Tools - Config?",
                      sub_msg="Every Aspire Fitting Type is cleared (the tools will ask again), nothing is Excluded from "
                              "Swapping, and the tag and Standard Hole Size are cleared. Nothing is saved until you "
                              "click Save; Cancel keeps your current settings.",
                      title=TITLE, yes=True, no=True)
        if not go:
            return
        import device_tags as dt
        self._commit_edits()
        self._busy = True
        try:
            for rows in [list(self.family_rows.values())] + list(self.type_rows.values()):
                for r in rows:
                    r["Exclude"], r["Sampling"] = NO, NOT_ADDRESSED
        finally:
            self._busy = False
        self.tag_fitting_box.SelectedItem = dt.NONE_LABEL
        self.hole_size_box.SelectedItem = NO_STANDARD
        self._status()
        self.status_text.Text += "  |  Reset - click Save to keep it"

    def save_click(self, sender, args):
        self._save()

    def save_close_click(self, sender, args):
        if self._save():
            self.closing_ok = True
            self.Close()

    def close_click(self, sender, args):
        self.Close()

    def window_closing(self, sender, args):
        ec.closing_config(self, args, lambda: self._collect() != self.saved, self._save, TITLE)

    def _save(self):
        """Save through self.saver; True when saved (the window stays open)."""
        result = self._collect()
        try:
            note = self.saver(result)
        except Exception as ex:
            ec.alert("Could not save the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)
            return False
        self.result, self.saved = result, result
        self.status_text.Text = "Saved" + (": " + note if note else "")
        return True

    def _collect(self):
        """What Save writes: (families excluded, {family: Aspire Fitting Type}, {'Family : Type': excluded},
        {'Family : Type': Aspire Fitting Type}, {category id: tag}, Standard Hole Size or None)."""
        self._commit_edits()
        fam_excluded, fam_types, type_excluded, type_types = [], {}, {}, {}
        for family, frow in self.family_rows.items():
            types = self.type_rows.get(family) or []
            excl, addr = str(frow["Exclude"]), str(frow["Sampling"])
            if excl == VARIES:
                for t in types:
                    type_excluded[vps.type_key(family, str(t["Type"]))] = str(t["Exclude"]) == YES
            elif excl == YES:
                fam_excluded.append(family)
            if addr == VARIES:
                for t in types:
                    type_types[vps.type_key(family, str(t["Type"]))] = str(t["Sampling"])
            elif addr:
                fam_types[family] = addr
        size = self.hole_size_box.SelectedItem
        return (fam_excluded, fam_types, type_excluded, type_types, self._tags(),
                None if size in (None, NO_STANDARD) else u"%s" % size)


def show(doc, saver):
    """Shows the window. Save and Save and Close call saver(result) with (families excluded, {family: Aspire Fitting
    Type}, {'Family : Type': excluded}, {'Family : Type': Aspire Fitting Type}, {category id: tag}, Standard Hole
    Size or None); saver writes it and returns a short note of what was saved. Returns the last saved result, or
    None."""
    rows = vps.config_rows(doc)
    if not rows:
        ec.alert("No Pipe Fitting or Pipe Accessory families are loaded in this project.", title=TITLE)
        return None
    try:
        shared = vps.shared_families(doc)
    except Exception:
        shared = set()
    w = VesdaConfigWindow(rows, doc, shared, saver)
    w.ShowDialog()
    return w.result
