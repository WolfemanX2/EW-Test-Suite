# EW Test Suite

pyRevit extension with conduit routing, link clash, device addressing, riser diagram, strobe coverage, project cleanup and family parameter tools for Revit.

Every tool's settings window lives in the **Tool Configs** drop-down (its own panel at the end of the tab) and is named `<Tool Name> - Config`.

The **EW Production Suite** tab holds the **Family QAQC** panel (Family Placer, Family Audit, Family Export, Schedule Import, Parameter Manager), the **Template Cleanup** panel (Line Audit, Text Style Audit - production tools for cleaning up a project template) and the Obsolete panel.

Tools being replaced are kept in the **Obsolete** panel on the separate **EW Production Suite** tab, in three drop-downs:
**Old Tools** (Auto Conduit, Auto-Circuit, Address SLC, Address NAC, Address Voice, NAC Coverage Checker),
**Template Cleanup** (Line Nuke, Consolidate Text Styles) and **Parameter Tools** (the family parameter tools).

## Tools

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Family%20QAQC.panel/FamilyPlacer.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Family%20QAQC.panel/FamilyPlacer.pushbutton/icon.png" width="32" height="32" alt=""></picture> Family Placer
- Places one of every loaded type of a chosen category in a grid in the active plan view: one row per family, one column per type, 6 ft apart unless you enter another spacing. Model families are placed 5.5 ft above the level, and each row is labeled with its family name. Families that need a host or a curve are skipped and listed.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Family%20QAQC.panel/FamilyAudit.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Family%20QAQC.panel/FamilyAudit.pushbutton/icon.png" width="32" height="32" alt=""></picture> Family Audit
- Lists the loaded families of one category (picked like Family Placer) with their number of types, the shared parameters inside each family and the shared parameter file each one is in (matched by GUID against the current file and any other files you add, which are remembered). Also lists the shared families nested in each family and shared parameters with the same name but different GUIDs, and can save the results as a CSV file (offered after the remap step, so it shows the remapped parameters). Shared parameters not found in any file but with a parameter of the same name in one can then be remapped to that file's parameter, as can plain family parameters with a matching name (each is an option). Similar names (fuzzy match) are offered too, but each one must be confirmed; the changed families are saved to a folder you pick and can be reloaded into the project.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Family%20QAQC.panel/ScheduleImport.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Family%20QAQC.panel/ScheduleImport.pushbutton/icon.png" width="32" height="32" alt=""></picture> Schedule Import
- Overwrites type parameter values from an edited schedule export. Export a schedule that has **Family** and **Type** columns (or **Family and Type**) from Revit (File > Export > Reports > Schedule, with column headers), change values in Excel or a text editor and save as CSV or TXT, then run the tool: pick the schedule the file came from (the active schedule is listed first) and the file.
- Columns are matched to the schedule's fields by heading, so renamed headings still map to the right parameter; title rows, group headers / footers, blank lines and totals are ignored. Comma or tab delimited, any encoding Revit or Excel writes.
- Every type parameter value that differs from the model is listed (`Family : Type | Parameter: old -> new`) for review; untick any you don't want, then **Apply to Model**. All changes are one Undo.
- Skipped and listed afterwards: instance and calculated columns (Count, formulas), read-only parameters (set by a formula), values that can't be read (e.g. text in a number column), rows whose Family : Type isn't in the model, and a type whose rows disagree on a value (itemized schedules: rows left at the old value don't count as disagreeing).

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Family%20QAQC.panel/ParameterManager.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Family%20QAQC.panel/ParameterManager.pushbutton/icon.png" width="32" height="32" alt=""></picture> Parameter Manager
- Changes parameters in many families at once. Pick families by selecting instances (or their tags) in the model, or from a category's family table. Line up changes - Add Parameter (from a shared parameter file or a new family parameter), Modify Parameter (Set Value, Set Formula, Rename, Change Group) and Type / Instance - then Apply Changes opens each family, makes them, reloads it into the project and lists what was done. Values set on type parameters are set on the project's types too; for instance parameters you choose whether placed instances get them. What is read from each family is kept between runs and reused until the family changes; Shift+click the button to read every family again.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Template%20Cleanup.panel/LineAudit.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Template%20Cleanup.panel/LineAudit.pushbutton/icon.png" width="32" height="32" alt=""></picture> Line Audit
- Places one detail line of each chosen line style, one under the other and equally spaced, each labeled with the style's name (project's default text type). Styles are ticked in a table showing each one's color, weight, pattern and how many lines use it; Revit's built-in styles (<Thin Lines> ...) are hidden unless **Show Revit built-in line styles** is ticked, and hidden ones are never placed.
- **Line Patterns tab:** every line pattern in the project with a preview, its dashes / spaces / dots (lengths on paper) and how many line styles use it; sortable by header, with a filter box and **Show Revit built-in line patterns** (Solid). The same buttons as the styles tab:
  - **New Pattern / Duplicate Selected / Edit Selected** (or double-click) open the pattern editor: a name, and rows of a dash (or dot) with the space after it, typed in inches on paper (`1/8"`, `1 1/4`, `3mm`), with a live preview. Patterns are edited one at a time; Solid can be duplicated but not changed.
  - **Delete Selected** asks which pattern takes their place (skipped when no line style or object style uses them - as on the styles tab, where a style with no lines is deleted without asking); **Merge Selected** asks which pattern to keep and its name. Either way every line style and object style (projection and cut) using the removed patterns switches to that pattern. View and filter overrides that used them fall back to Solid (Revit's own behaviour).
- Revit's built-in styles and patterns (e.g. `<Thin Lines>`, Solid) have light gray rows.
- **Order:** click a column header to sort the table (again to reverse); the lines are placed in the order shown. Line Style sorts your styles A-Z, then built-in ones. **Color** sorts by color (black, grays, white, then by hue), then weight, then pattern (Solid first), and places a color header and a blank row between colors. The last sort is remembered.
- **Merge Selected:** highlight two or more styles in the table (Ctrl / Shift + click) and they are combined into one: their lines move onto it and the others are deleted. If their color / weight / pattern differ you pick which look to keep; the name defaults to `<Color> - <Weight> - <Pattern>` (e.g. `Red - 3 - Solid`) and can be typed over. One built-in style can be in a merge (the others merge into it, its name stays). The table refreshes after it.
- **Duplicate Selected:** one highlighted style opens the style editor filled in from it, named `<name> Copy` - change the name or look before the copy is made; several highlighted are copied as they are, each named `<name> Copy` (numbered if that name is taken). Built-in styles can be duplicated too.
- **New Style / Edit Selected / Delete Selected:** create a style (name, color, weight 1-16, pattern; the name fills in as `<Color> - <Weight> - <Pattern>` until you type your own), or change the highlighted styles - one at a time for the name, several at once for color / weight / pattern (parts left at "(keep each)" stay as they are; double-click a row to edit it). Built-in styles can be recolored and reweighted but not renamed or deleted. Deleting styles that have lines asks which style their lines move to first.
- **Place / Save and Close / Close:** changes made in the table (new, edited, merged and deleted styles) are only kept by **Place** (keeps them and places the lines) or **Save and Close**. **Close** (also Esc or the window's X) asks to confirm, then undoes them. Everything one run did is one Undo.
- Cancelling a prompt opened from the table (the look list, a name, the editor, the delete list) goes straight back to the table.
- **Spacing / Line length** are distances on paper (default 1/4" and 2"), so the list reads the same at any view scale.
- **Place in:** a new drafting view named Line Audit (numbered if one exists, then opened), or the active view, where you pick the top-left start point. Styles Revit doesn't allow for detail lines (<Room Separation>, <Sketch> ...) are skipped and listed. One Undo removes everything. The last spacing, length and choices are remembered in `%APPDATA%\pyRevit\EWTestSuite\line_audit.json`.


### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Template%20Cleanup.panel/TextStyleAudit.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Template%20Cleanup.panel/TextStyleAudit.pushbutton/icon.png" width="32" height="32" alt=""></picture> Text Style Audit
- Places one text note of each chosen text style, one under the other and equally spaced, each reading the style's name in that style (optionally followed by **sample text**). Styles are ticked in a table showing each one's preview, font, size, Bold / Italic / Underline, width factor, color, background, border and how many text notes and schedules use it. A filter box (name or font) and **Show only unused text styles** narrow the list; filters never change what is placed.
- **Fonts tab:** every font the text styles use, with a preview, how many styles and notes use it and whether it is installed on this computer (**Show only fonts not installed on this computer**); sortable by header. **Replace Selected** (or double-click) switches every style using the highlighted fonts to a font you pick.
- Rows using a font that isn't installed on this computer are light gray, in both tabs.
- **Order:** click a column header to sort the table (again to reverse); the notes are placed in the order shown. **Font** sorts by font, then size, style and width, and places a font header and a gap between fonts; **Size** does the same by size. The last sort is remembered.
- **Merge Selected:** highlight two or more styles and they are combined into one: their text notes and schedule text (title, header and body) move onto it and the others are deleted. If their looks differ you pick which to keep; the name defaults to `<Size> <Font> <Bold> <Italic> <Underline>` (plus width and color when not 1 / black, e.g. `3/32" Arial Bold`) and can be typed over.
- **New Style / Duplicate Selected / Edit Selected / Delete Selected:** like Line Audit. The editor sets the name, font, size (inches on paper), width factor, Bold / Italic / Underline, color, background and border, with a live preview; several styles at once leave parts at "(keep each)" or a half-ticked box as they are. Duplicate copies every setting of the style, also those the table doesn't show. Deleting used styles asks which style their notes and schedule text move to; a deleted default text style hands the default to that style. A style still used by notes that couldn't be moved is kept and reported.
- **Place / Save and Close / Close:** as Line Audit - table changes are kept only by Place or Save and Close; Close (also Esc or the window's X) asks "Cancel Text Style Audit?" and undoes them. Everything one run did is one Undo.
- **Spacing** is the gap between notes on paper (default 1/8"); each note is measured so large and small text stay evenly spaced. **Place in:** a new drafting view named Text Style Audit (numbered if one exists, then opened), or the active view, where you pick the top-left start point. The last spacing, sample text and choices are remembered in `%APPDATA%\pyRevit\EWTestSuite\text_style_audit.json`.
### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitSlc.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitSlc.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Circuit - SLC - Configurable
- Readdresses SLC devices manually or automatically along the conduit, and routes a new conduit run through devices picked in order (Route Conduit - New Conduit Route), using each device type's mounting and conduit type and each conduit type's elevation (close wall devices are joined by the shortest route). Add to Existing Circuit puts new devices after a device on the circuit, or into a run of conduit, rerouting the conduit through them. Reroute and Readdress does the same and also addresses the devices: a new route in order of selection, or new devices after the highest address or with the full circuit readdressed from the device they follow.
- **Tagging:** after addressing, asks whether to tag the devices it addressed in the active view with the tag set in Auto Circuit Config > Device Tags (chosen then and saved if none is set); devices that already have that tag in the view are skipped. The same applies to Auto Circuit - NAC and Voice.
- **Auto Circuit Config:** Device Type, Address Group and rounding for each family and type; Device Tags (SLC / NAC / Voice)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitNac.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitNac.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Circuit - NAC - Configurable
- Readdresses NAC devices manually or automatically along the conduit, then marks the EOL device and fills the circuit totals, and routes a new conduit run through devices picked in order (Route Conduit - New Conduit Route), as Auto Circuit - SLC does, along with Add to Existing Circuit and Reroute and Readdress.
- **Auto Circuit Config:** Device Type for each family and type

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitVoice.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitVoice.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Circuit - Voice - Configurable
- Readdresses Voice devices manually or automatically along the conduit, then marks the EOL device and fills Circuit Wattage, and routes a new conduit run through devices picked in order (Route Conduit - New Conduit Route), as Auto Circuit - SLC does, along with Add to Existing Circuit and Reroute and Readdress.
- **Auto Circuit Config:** Device Type for each family and type

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AutoConduit.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AutoConduit.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Conduit - Configurable
- Automatically draws conduit between devices in order of selection.
- Reads the old settings files (its config window has been removed; Auto Circuit Config replaces it)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AutoCircuit.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AutoCircuit.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto-Circuit - Configurable
- Draws conduit between devices and addresses them based on order of selection. It can also insert new devices into an existing circuit and renumber the devices after them.
- Reads the old settings files (its config window has been removed; Auto Circuit Config replaces it)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Clash.panel/LinkClash.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Clash.panel/LinkClash.pushbutton/icon.png" width="32" height="32" alt=""></picture> Link Clash - Configurable
- Checks selected elements for clashes with MEP and structural elements in loaded Revit links and lists them in a results window with statuses. Auto Fix can shift or jog a clashing conduit to clear it.
- **Link Clash - Config:** sets the distances and allowed fixes that Auto Fix uses

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AddressSlc.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AddressSlc.pushbutton/icon.png" width="32" height="32" alt=""></picture> Address SLC - Configurable
- Fills in the SLC addresses of devices in the order you select them. It can also address them automatically by following the conduit downstream from a selected device.
- Reads the old settings files (its config window has been removed; Auto Circuit Config replaces it)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AddressNac.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AddressNac.pushbutton/icon.png" width="32" height="32" alt=""></picture> Address NAC - Configurable
- Fills in NAC addresses and circuits on devices in the order you select them, or automatically along the conduit from a selected device. It also marks the end-of-line device and fills each device's Circuit Current and estimated Circuit Voltage.
- Reads the old settings files (its config window has been removed; Auto Circuit Config replaces it)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AddressVoice.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/AddressVoice.pushbutton/icon.png" width="32" height="32" alt=""></picture> Address Voice - Configurable
- Fills in Voice addresses and circuits on devices in the order you select them, or automatically along the conduit from a selected device. It also marks the end-of-line device and fills each device's Circuit Wattage.
- Reads the old settings files (its config window has been removed; Auto Circuit Config replaces it)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Riser.panel/SlcRiser.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Riser.panel/SlcRiser.pushbutton/icon.png" width="32" height="32" alt=""></picture> SLC Riser - Configurable
- Draws a one-line SLC riser diagram in a drafting view, with each device shown in order of connection along the conduit and labeled with its SLC address.
- The head end panel is chosen from a list (panels with FACU / FACP / FAP / FAC in the family name that are also Head End in Auto Circuit Config or have a Panel # parameter) or selected in the model. If no conduit is connected to the panel, the conduit is traced from the nearest element within 5' that has conduit connected, a GUTTER-BOX family 1-2' above the panel first.
- **Update Selected One-Line:** run SLC Riser or NAC Riser from a drafting view, pick a one-line group, and its
  circuit is traced again and redrawn in place with the current symbols, callouts and settings. Each one-line ends
  with SLC RETURN / NAC RETURN; the panel detail's Panel Model comes from the panel's Model.
- **Earlier phases:** devices created in a phase before the view's can be drawn halftone (symbols, keynotes,
  callouts and leaders, address and Panel # text, stacked symbols) - the riser asks. Updating from a drafting view uses the
  Current phase set in Riser - Config, or asks (with a switch to keep the choice as that default).
- **VESDANET Riser:** like SLC Riser under its own name (VESDANET RISER / VESDANET RETURN, own Riser - Config tab),
  with no SLC addresses: each table type has a Role - Detectors on the conduit are drawn in order of connection (a
  split shortest branch first), every circuit VN1; a Power Supply under or next to a detector is stacked on it
  (detector symbol, power supply symbol, detector Panel #, power supply Panel #).
- **Keynote / Function symbols:** a type's optional Keynote/Function Symbol (Riser - Config table) is drawn
  above its device; Keynote/Function Symbol Offset and Panel # text offset set the gaps above the symbol.
- **Update Panel:** from the same drafting view options, every one-line of one panel in the view is traced again and
  redrawn (lowest loop / circuit first) as one undo step, with one summary; each question is asked once for all of them.
  NAC Riser (power supplies nested in the panel detail) also deletes circuits no longer in the model, draws new circuits
  on their power supply's output (N2-3 -> line 3 of power supply 2), and marks outputs with no circuit as SPARE.
- **Riser - Config (SLC Riser tab):** sets the drawing settings (including the panel detail family drawn for the head end, the circuit label's offset from the start of the one-line, and the line end: text or a Generic Annotation) and the symbols used for each device type, and an
  optional address callout symbol per Address Group subgroup (Auto Circuit Config) used instead of the 45 degree
  address text, placed in a band below the line's address text with detail lines to the device (build callouts as
  Generic Annotations with their origin at the top); the callout's parameters are filled from the device's same-named
  parameters

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Riser.panel/NacRiser.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Riser.panel/NacRiser.pushbutton/icon.png" width="32" height="32" alt=""></picture> NAC Riser - Configurable
- Draws a one-line NAC riser diagram the same way as SLC Riser: pick the power supply and the first device, and each NAC circuit leaving the power supply is drawn as one row in order of connection, labeled with its circuit (N1-2) and each device with its NAC Address and candela (N1-1.2 / 30CD) as level text centred under the symbol. Circuit N lines up with reference line N of the panel detail (the family set on the NAC Riser tab of Riser - Config), filled in with the power supply's Panel #, Panel Model, Location (room or space name) and Power Supply #1-3 (the number in each, e.g. NACP-01 -> 1).
- The power supply is chosen from a list (NAC / NCP / NACP in the family name, plus Head End in Auto Circuit Config or a Panel # parameter) or selected in the model.
- **Riser - Config (NAC Riser tab):** its own drawing settings (including its own panel detail family) and symbols, kept apart from SLC Riser's

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/VESDA.panel/VesdaPipeSwap.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/VESDA.panel/VesdaPipeSwap.pushbutton/icon.png" width="32" height="32" alt=""></picture> VESDA Pipe Swap - Configurable
- Changes the pipe type of a VESDA run without Revit's Change Type rebuilding it: pipes get the new type and keep their size, and elbows / tees (plus crosses, transitions, unions, caps) are swapped for the parts in the new type's Routing Preferences, in place and still connected.
- Sampling point families are never changed, nor flex pipes or fittings out on them. **Select Single Instance:** pick a pipe, fitting or tag and choose Whole connected run (stops at equipment such as the detector) or Selected only. **Select Multiple Instances:** select (or preselect) pipes on any number of runs, then choose to swap every connected run or only the selected pipes. If the run has several pipe types you choose which to change.
- Every connection is checked afterwards; any that came apart are rejoined, or listed and left selected with the choice to keep or undo the swap.
- ADDRESS follows the new type's number (the last number in the type name): swapped pipes are set to `<Panel #>: PORT 1` from the Panel # of the detector (Fire Alarm Device) the run connects to, or `ASD-##: PORT 1` if it has none, and sampling points on a swapped pipe (including those at the end of a flex pipe off a tee) `P4:S0:H3` → `P1:S0:H3` (S# and H# are not changed).
- **Config tables** (VESDA Tools - Config, Auto Circuit Config): click a column header to sort by it, again to reverse; types stay under their family.
- **VESDA Tools - Config:** a table of the Pipe Fitting / Pipe Accessory families (Family Name, Revit Fitting Type, Aspire Fitting Type, Exclude from Swapping Yes / No). Aspire Fitting Type: Sampling Hole / Capillary / Barb / End Cap / Test Point (the sampling points VESDA Sampling Address addresses), Socket Union, Elbow (45 or 90 from its Angle parameter), Branch / Tee (Auto-Aspire picks per fitting: Branch where the run goes straight through, else Tee), or N/A (left out of the ASPIRE export); blank = not set yet - Auto-Aspire and VESDA Sampling Address zoom to one of that fitting type and ask, and Remember Choice (ticked to start with) saves the answer on the type (old settings carry over: In Pipe → Sampling Hole, Test Port → Test Point, Elbow 90 / 45 → Elbow, Branch / Tee for a saved Branch or Tee). Set the families VESDA Pipe Swap must leave alone to Exclude = Yes. Saved per user by family name and type: double-click a family or Expand All to see its types; setting a family sets all its types, a type can be set on its own and the family then shows `<varies>`. Shared families and families not loaded in this project are hidden unless 'Show shared families' / 'Show families not in this project' is ticked (their settings are kept). Refresh List adds loaded families and types missing from the table and, after asking, removes the ones not loaded in this project (their settings go when you Save). Reset User Config clears every setting (kept only when you Save).

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/VesdaPipeLengths.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/VesdaPipeLengths.pushbutton/icon.png" width="32" height="32" alt=""></picture> VESDA Pipe Lengths (Obsolete: EW Production Suite > Obsolete > Old Tools)
- Saves a CSV of the fittings on a VESDA detector's pipe runs (elbows, tees, sampling points, caps ...) in order of connection, each with the pipe before it: Distance from Previous, back to the previous fitting (the detector for the first, the tee for the first fitting on a branch, the flex for a flex drop), each pipe rounded up to the next 1/2" (5/8" → 1"). A run ending in a bare pipe gets an Open End row; each run ends with a total row of all its pipe.
- Choose Select Single Instance or Select Multiple Instances (skipped when detectors are selected already), then the detector(s) by Select from List (Fire Alarm Devices with a Panel # parameter and VEP / VES / VEU in the family or type name) or Select in Model (or select them, or their tags, first; they're selected with their tags), then tick the pipe types to follow (those joined to the detector come ticked). A pipe of a type not ticked, equipment or another device ends the run.
- Each pipe joined to the detector is a run. At a tee the run carries on along the side with the most pipe beyond it (S0); each branch is listed after it as its own section (S1, S2 ...). A flex drop to a sampling point (or a sampling point straight on a tee) stays in the section it's on.
- Kind is the fitting's Part Type (Elbow, Tee, Cap ...), the family's Aspire Fitting Type (VESDA Tools - Config), or Accessory. Direction (elbows and tees): the way the run leaves the fitting relative to the detector family's own Front and Back (as Auto Circuit reads a device's front), Left and Right as seen standing in front of the detector, Up, Down, or two of them for an angle (Front-Left); a tee also lists its branches: `Front (branch Left)`.
- Columns: Run, Section, Order, Kind, Name, Direction, Distance from Previous, Distance from Previous (ft), ADDRESS, Element ID.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/VESDA.panel/VesdaSamplingAddress.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/VESDA.panel/VesdaSamplingAddress.pushbutton/icon.png" width="32" height="32" alt=""></picture> VESDA Sampling Address - Configurable
- Fills ADDRESS on a detector's sampling points as `P#:S#:H#`, asking first whether to update one detector or several (several are addressed together: one Undo, one tag question); only for families with a sampling Aspire Fitting Type in VESDA Tools - Config (Sampling Hole, Capillary, Barb, End Cap; Test Point: `P#:S#:TP`). Pick the detector (or its tag) and tick the pipe types to follow, as in VESDA Pipe Lengths.
- **P#** pipe number, read as VESDA Pipe Swap does (last number in the pipe type name) from the pipe the sampling point is on. **S#** section: S0 is the main run (the side of each tee with the most pipe), each branch the next number, in the same order as VESDA Pipe Lengths; flex drops stay in their section. **H#** hole: the section's sampling points in order of connection from the detector, from H1 on every section. A sampling point joined by flex pipe to a sampling point on the run copies that one's address (it isn't a hole of its own). Families set to Test Point get `P#:S#:TP` and aren't counted as holes.
- Also fills each rigid pipe's ADDRESS on the runs as `<Panel #>: PORT #` (e.g. `VEP-1: PORT 2`), PORT # being the pipe type's number as above (`ASD-##` when the detector has no Panel #). Tagging afterwards covers Sampling Holes, Capillaries, End Caps and Test Points only (not Barbs).
- **Tagging:** afterwards asks whether to tag the addressed sampling points in the active view with the Pipe Fitting / Pipe Accessory tag set in VESDA Tools - Config (chosen then and saved if none is set); ones already tagged with it in the view are skipped.
- A Capillary joined by flex pipe to an addressed point on the run (e.g. its Barb) copies that address; otherwise it gets its own H#.
- A hole whose size (end of its type name) isn't the Standard Hole Size in VESDA Tools - Config gets the size added: `P#:S#:H#:1/8"`. A Barb with a Capillary off it (and the Capillary) take the size from the Capillary's type name, else the Barb's.
- **VESDA Tools - Config:** Aspire Fitting Type column, sampling point tag, Standard Hole Size

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/VESDA.panel/AutoAspire.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/VESDA.panel/AutoAspire.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto-Aspire
- Exports VESDA detectors' pipe runs straight to an ASPIRE project file (`.aspire`), every chosen detector in one file. Choose Select Single Instance or Select Multiple Instances (skipped when detectors are selected already), then the detectors by Select from List (Fire Alarm Devices with a Panel # parameter and VEP / VES / VEU in the family or type name) or Select in Model, then tick the pipe types to follow, as in VESDA Pipe Lengths.
- Each run is a pipe (PORT #): elbows → Bend 90 or Bend 45 when the elbow's bend, measured between the pipes going into and out of it in the model (its Angle parameter only when that can't be measured), is within 5° of it (93° → 90; other angles are left out and listed under Check in ASPIRE), Union fittings → Socket Union, a tee the run goes straight through → Branch (side outlet in a new section, the run carrying on in another), a tee fed through its side → Tee (each side its own section). Directions relative to the detector: F / B / L / R / U / D or two of them (BL, FR ...).
- By Aspire Fitting Type: Sampling Hole → Hole, End Cap → End Cap, Elbow → Bend (45 or 90, measured between its pipes, within 5°), Socket Union → Union, Branch / Tee → Branch where the run goes straight through, else Tee, N/A → left out, Test Point → Test Point; a fitting type with none set is shown (zoomed to one) and asked for before the export (a run or branch ending in a bare pipe ends in a Test Point too), Barb / Capillary → Capillary (at the point on the run the drop leaves from, in the drop's direction, 15' tube; a barb and the capillary off it are one, sized from the capillary's type name, else the barb's). Hole size from the end of the type name (INSERT 5/64" → 5/64"). Distances rounded up to the next 1/2"; a pipe's length is its pipe out to the last sample point of each section.
- Exhaust: pipe off the pipe connector on the bottom of the detector isn't a sampling run (in all the VESDA tools: no PORT # or sampling addresses); Auto-Aspire writes its total length, rounded up to the inch, as the detector's Exhaust Length.
- Shared families nested in other families are left out of the runs in all the VESDA tools (not asked about, addressed, exported or swapped on their own); a pipe joined to one counts as joined to the family it's nested in, and the run carries on past the family through it.
- Pipe and fitting ends within 1/2" of each other count as joined (pipes that look joined but aren't), as does a fitting's open port with a pipe running into it or stopping just short, here and in VESDA Pipe Swap and Sampling Address. A branch fitting with nothing joined on one side is listed and selected before the export, which goes on only if you choose.
- Sampling points are exported even when a copied branch repeats another branch's ADDRESS values; repeats are listed under Check in ASPIRE (run VESDA Sampling Address to renumber).
- Many detectors: they're read 5 at a time under a progress bar (pipe types, fitting check, export; VESDA Sampling Address too), with memory let go between batches so Revit stays responsive; Cancel on the bar asks "Cancel Auto-Aspire?" first.
- A detector's pipes go in PORT # order. ASPIRE numbers them from 1, so a detector using pipes 2, 3, 4 fills ASPIRE's pipe slots 1, 2, 3, each still named PORT 2, PORT 3, PORT 4 as in Revit (the file has no slot number); the summary notes it.
- Project = the Revit file name, Installer = Nexus, Date = today. Detector Name = Panel #; Detector Type = VEU / VEP / VEP-1 / VES from the family or type name (asked if not found); End Cap Usage = Create a Balanced Design; detection criteria asked (VEWFD, EWFD, or Other: High / Low Sens below / above 300fpm), setting the NFPA-UL268 limit, target and thresholds; with several detectors, asks whether they all use the same criteria; Aspirator Speed 80% of the type's maximum (VEU 8, VEP / VEP-1 4, VES 8); safety factor 0%. ASPIRE recalculates flows, pressures and transport times.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Sheet%20Tools.panel/SavePosition.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Sheet%20Tools.panel/SavePosition.pushbutton/icon.png" width="32" height="32" alt=""></picture> Sheet Positions (Save / Apply / Sync Position) - Configurable
- Saved view positions on sheets, like Revit 2026's Saved Positions, for Revit 2022-2025 (Sheet Tools panel).
- **Save Position:** select one viewport (or the view in the Project Browser), give the position a name and an anchor: **Model Origin** (where the model's internal origin lands on the sheet, so plans of different levels line up even when their crops differ) or the Center / Bottom Center / Top Left / Top Right / Bottom Left / Bottom Right of the view's model crop region on the sheet (the annotation crop, and grids or tags past the crop, are ignored; a view with its crop region off uses its viewport box). Then choose to save **the view and its title** or **the view only**: with the title, views moved onto the position (Apply, Sync, or re-saving) also get their title in the same spot on the sheet. Choosing an existing name updates it and offers to move every other view that uses it - nudge one view into place, save it again, and the rest follow.
- **Apply Position:** pick a viewport (one click, no Finish), or preselect viewports, views or sheets to do several (a sheet stands for its views; with several views per sheet you tick which, the largest ticked to start with). Choose **Remember** (assigned, so Sync Positions keeps it there) or **Once** (just moved; a view assigned before is unassigned so Sync won't move it back), then the position.
- **Sync Positions:** moves every assigned view back onto its position (ticked positions only). Replaces Revit 2026's live move-together.
- Positions are measured from the sheet's title block when it has exactly one, otherwise from the sheet origin, and are kept in the project (Extensible Storage), so they travel with the model. Pinned viewports are unpinned, moved and pinned again.
- **Sheet Positions - Config:** every position in a table - Name, Assigned Views, Horizontal Offset, Vertical Offset, Title Horizontal, Title Vertical (and Anchor). The title values are the saved view title spot, blank when the position doesn't move the title; type both to add one, clear both to remove it. Type over a name or an offset (project length units, measured on the sheet from the title block to the anchor, right / up); Delete Selected; Unassign Selected Views (viewports selected before opening). After saving, views on a position whose offsets changed can be moved straight away.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Sheet%20Tools.panel/GridBubbles.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Sheet%20Tools.panel/GridBubbles.pushbutton/icon.png" width="32" height="32" alt=""></picture> Grid Bubbles
- Select viewports on a sheet (or views / sheets in the Project Browser, or pick them); with nothing selected in a plan, section or elevation, that view is used.
- Tick the sides (Top / Bottom / Left / Right) that show bubbles; the other ends are hidden. Grids and levels (sections, elevations) are both done. Each end's side is where it leaves the view, so angled grids and rotated crops work too.
- Then choose where the ends go: **outside the crop region** by the same distance on every side, or **a different distance for each side** (distances on the sheet: 1/2", 3/8, 6mm; a plain number is inches), **to the annotation crop** (right at its edge), or **keep the ends** (bubbles only). Every straight grid and level seen in the view is adjusted; ends become view-specific (2D) in those views only, curved grids are skipped. Moving ends needs the crop region on.
- Afterwards, for views placed on a sheet, it offers to fit the view title: its line as wide as the grid / level ends, and / or the title a set distance on the sheet below the bottom of the view (Revit 2022+). Grids and titles are one Undo.
- Picking a viewport is one click and moves straight on; preselect viewports to do several at once.
- The last sides, distances and title choices are remembered per user.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Sheet%20Tools.panel/ResetViewTitle.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Sheet%20Tools.panel/ResetViewTitle.pushbutton/icon.png" width="32" height="32" alt=""></picture> Reset View Title
- Puts view titles back the way Revit places them when a view is first dropped on a sheet: the title starts at the view's left edge with its top right under the bottom of the view's extents, and its line runs the view's full width on the sheet (Revit 2022+).
- Select viewports (or views / sheets in the Project Browser) first, or choose Select Single Instance / Select Multiple Instances and pick them.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Sheet%20Tools.panel/ApplyAnnotationCrop.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Sheet%20Tools.panel/ApplyAnnotationCrop.pushbutton/icon.png" width="32" height="32" alt=""></picture> Apply Annotation Crop
- Turns on the annotation crop of many views at once and sets how far it sits outside the crop region, as a distance on the sheet: **the same distance on every side**, **a different distance for each side** (Top / Bottom / Left / Right), or **copied from another view**.
- Select viewports, views or sheets (a sheet stands for every view on it) first. With nothing selected: on a sheet, Select Single Instance / Select Multiple Instances and pick viewports; elsewhere, tick views in a list.
- Distances like 1/2", 3/8 or 6mm (a plain number is inches); anything under Revit's smallest, 1/8", is raised to it. Views with their crop region off are skipped. The last choice and distances are remembered per user.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/QC%20Tools.panel/DuplicateTags.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/QC%20Tools.panel/DuplicateTags.pushbutton/icon.png" width="32" height="32" alt=""></picture> Duplicate Tags
- QC Tools panel. Finds elements in the active view tagged more than once with the same tag family (any type of that family) whose tag heads overlap, and deletes all but one tag of each overlapping set. Leaders are ignored when checking overlap (two tags whose leaders cross but whose text doesn't are not overlapping).
- Look in the **Entire Current View**, or **Select Single Instance** / **Select Multiple Instances** (an element or one of its tags; the pick is highlighted with its tags). The whole view includes tags on elements in Revit links.
- **Keep Oldest Tag** or **Keep Newest Tag** in each set; a pinned tag is always kept first. The choice is remembered.
- A review list shows each set (element, tag family, how many overlap); untick any to leave alone, then **Delete**. One Undo. The remaining tags are selected afterwards.
- Duplicates that don't overlap are left alone and listed in the summary, with **Select Them** to look them over.
- Element, room, space and area tags.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/QC%20Tools.panel/AlignAnnotations.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/QC%20Tools.panel/AlignAnnotations.pushbutton/icon.png" width="32" height="32" alt=""></picture> Align Annotations
- QC Tools panel. Lines up text notes, tags (element, room, space, area, keynote) and generic annotations with each other and sets the spacing between them. Select them first, or pick them in order when asked (then Finish); works in views and on sheets.
- **Alignment:** Left, Center, Right, Top, Middle, Bottom, or none (spacing only).
- **Spacing:** Stack Vertically, Row Horizontally, Grid (horizontal and vertical, with a number of columns), or none. Distances are in the active view, in the project's units - what a dimension in the view would read (e.g. 2'-0"), not the size once on a sheet - and center to center - except along an edge you aligned to, where those edges are the distance apart (left-aligned grid columns have their left edges the horizontal spacing apart).
- **Text box width:** Keep, Match Widest Text Note, Match First Picked Text Note, or Type a Width (a distance in the active view in the project's units, e.g. 2'-0", like the spacing; converted by the view scale to the paper size Revit stores). Revit sets a text note's height from its text, so only the width can be matched; tags and generic annotations keep their size.
- **Which one stays put** (asked each run): the first picked (the others follow in pick order: down a column, right along a row, rows of a grid left to right) or the top-most (left-most for a row), with the others following in the order they sit now. That note doesn't move; the others line up with it.
- Leaders are left out when measuring; tag leaders stay attached to their elements and text note arrows stay where they are. Pinned annotations are unpinned, moved and pinned again. Widths and moves are one Undo; the last choices are remembered.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/NACCoverageChecker.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Old%20Tools.pulldown/NACCoverageChecker.pushbutton/icon.png" width="32" height="32" alt=""></picture> NAC Coverage Checker - Configurable
- Shows strobe coverage on a floor plan, for the whole view or one room, based on each device's candela. Points that a strobe can't see because something in the model or a loaded link is in the way are shown as blocked.
- Reads the old settings files (its config window has been removed; Auto Circuit Config replaces it)

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Template%20Cleanup.pulldown/LineNuke.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Template%20Cleanup.pulldown/LineNuke.pushbutton/icon.png" width="32" height="32" alt=""></picture> Line Nuke
- Creates the 15 standard "Detail Line - Color - Size" line styles and merges any line styles with the same color, weight and pattern into them.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Template%20Cleanup.pulldown/ConsolidateTextStyles.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Template%20Cleanup.pulldown/ConsolidateTextStyles.pushbutton/icon.png" width="32" height="32" alt=""></picture> Consolidate Text Styles
- Merges text styles that have the same text size into one style per size and renames it by size, font and modifiers (e.g. 1/8" Arial Bold).

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Parameter%20Tools.pulldown/DeviceSharedParams.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Parameter%20Tools.pulldown/DeviceSharedParams.pushbutton/icon.png" width="32" height="32" alt=""></picture> Device Shared Params
- Adds a batch of shared parameters to device families, either the family open in the Family Editor or families picked from the project.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Parameter%20Tools.pulldown/TagSharedParams.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Parameter%20Tools.pulldown/TagSharedParams.pushbutton/icon.png" width="32" height="32" alt=""></picture> Tag Shared Params
- Adds a batch of shared parameters to tag families, either for use in labels or as parameters of the tag itself.

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Production%20Suite.tab/Obsolete.panel/Parameter%20Tools.pulldown/TransferFamilyParams.pushbutton/icon.dark.png"><img src="EW%20Production%20Suite.tab/Obsolete.panel/Parameter%20Tools.pulldown/TransferFamilyParams.pushbutton/icon.png" width="32" height="32" alt=""></picture> Transfer Family Params
- Copies the parameters you choose, with their formulas and values if you want, from one open family to one or more other open families.

## Install

This repository is private, so pyRevit needs a GitHub personal access token to download it.

1. Create a token on GitHub: **Settings > Developer settings > Personal access tokens > Fine-grained tokens**.
   Give it access to this repository only, with **Contents: Read-only**.
2. Open a Command Prompt and run (one line):

   ```
   pyrevit extend ui EWTestSuite https://github.com/WolfemanX2/ew-test-suite.git --username=<your GitHub user> --password=<token>
   ```

3. Reload pyRevit (pyRevit tab > Reload). The **EW Test Suite** tab appears.

### Branches

- `main` holds the released tools (Routing and Addressing, Clash, Riser, VESDA and their configs). Installs pull
  this branch by default.
- `dev` holds every tool, including ones still being tested. To test on your own machine, reinstall from it
  (your saved settings are in `%APPDATA%`, so they are kept):

  ```
  pyrevit extensions delete EWTestSuite
  pyrevit extend ui EWTestSuite https://github.com/WolfemanX2/ew-test-suite.git --branch=dev --username=<your GitHub user> --password=<token>
  ```

  Then Reload. pyRevit **Update** then pulls `dev` on that machine.
  When a tool is ready, merge `dev` into `main`.

### Updating

pyRevit tab > **Update** pulls the latest version of this repository along with pyRevit itself.

### Alternative: install with git

```
git clone https://github.com/WolfemanX2/ew-test-suite.git "%APPDATA%\pyRevit\Extensions\EWTestSuite.extension"
```

If that folder isn't already a pyRevit extensions folder, add `%APPDATA%\pyRevit\Extensions` under
pyRevit Settings > Custom Extension Directories. Update later with `git pull` in that folder.

## Saved settings

Every config tool saves each user's settings in `%APPDATA%\pyRevit\EWTestSuite\`, so pyRevit updates and
reinstalls never overwrite or remove them. All of them are read and written by `lib/config_store.py`.

**Office defaults:** put a default file in `config/` and a user with no settings file yet starts from a copy of
it. Users who already have their own file keep it. The default must use the name in the table below (ending `.default.json`): a file uploaded
with the user's file name (e.g. `circuit_config.json`) is not read.

| Config tool | User's file | Office default in `config/` |
|---|---|---|
| Auto Circuit Config | `circuit_config.json` | `circuit_config.default.json` |
| Link Clash - Config | `clash_rules.json` | `clash_rules.default.json` |
| Riser - Config, SLC Riser tab (symbols) | `riser_symbols.json` | `riser_symbols.default.json` |
| Riser - Config, SLC Riser tab (drawing settings) | `riser_settings.json` | `riser_settings.default.json` |
| Riser - Config, NAC Riser tab (symbols) | `nac_riser_symbols.json` | `nac_riser_symbols.default.json` |
| Riser - Config, NAC Riser tab (drawing settings) | `nac_riser_settings.json` | `nac_riser_settings.default.json` |
| VESDA Tools - Config | `vesda_pipe_swap.json` | `vesda_pipe_swap.default.json` |

Auto Circuit Config replaced Auto Conduit - Config, Address SLC - Config and Address NAC / Voice - Config, and is
read by the Auto Circuit tools (the tools in Obsolete still read those three files). The first time it opens, it is
filled from them.

To make everyone share one file instead, set the `*_PATH` setting at the top of that config's `lib` file to a
network location (then no default is copied).

### Auto Fix rules: office default + each user's copy

- `config/clash_rules.default.json` (in this repository) is the starting point. Edit it here on GitHub to
  change what everyone starts with. Lengths are in inches; the settings are the ones in the Link Clash - Config
  window. Valid choices for the text settings:
  - `elevation_mode`: `Never (jogs only)`, `Before trying jogs`, `After trying jogs`
  - `device_mode`: `Ask each time`, `Device remains in place`, `Adjust the device's elevation too`
  - `v_jog_min_angle` / `v_jog_max_angle`: multiples of 5 from 5 to 90
- Each user's own copy is `%APPDATA%\pyRevit\EWTestSuite\clash_rules.json`. It is created from the default
  the first time Link Clash or Link Clash - Config needs it, and after that only the Link Clash - Config tool changes it.
  pyRevit updates never overwrite it.
- Changing the default later does not change existing users' copies, except for settings their copy doesn't
  have yet (new settings in a later version are filled in from the default). Users can pick up the new default
  with **Reset to office defaults** in Link Clash - Config, then Save.
- To make everyone share one rules file instead, set `RULES_PATH` in `lib/clash_rules.py` to a network location.

### Other settings

- Conduit routing settings for Auto Conduit and Auto-Circuit (obstacle avoidance, stub and leg lengths, default
  elevation, highlight color, prompt wording) are at the top of `lib/conduit_routing.py`. Both tools use the same
  routing code from that file, so a change there applies to both.
- Auto Circuit Config: `%APPDATA%\pyRevit\EWTestSuite\circuit_config.json` per user. To share it, set
  `CONFIG_PATH` in `lib/circuit_config.py` to a network location. Its **Detect Types in Project** button fills Mounting,
  Device Type and Conduit Type from each type's family / type name and parameters (asks blanks only or replace, then
  shows the changes to tick before they go in the table). A type that matches more than one kind of device (Head End,
  SLC or NAC - e.g. Panel # and SLC Address) is asked about first, once per family. The rules (keywords, required parameters, and the conduit
  type name for each Device Type) are on its **Detection Rules** tab and saved in the same file; the starting rules
  are in `lib/family_detection.py`.
- Riser symbol table: `%APPDATA%\pyRevit\EWTestSuite\riser_symbols.json` per user. pyRevit updates never
  overwrite it. To share it, set `TABLE_PATH` in `lib/slc_riser.py` to a network location.
- Riser drawing settings (view scale, spacing, devices per line, text offset): `%APPDATA%\pyRevit\EWTestSuite\riser_settings.json`
  per user, changed on the SLC Riser tab of Riser - Config. To share them, set `SETTINGS_PATH` in `lib/slc_riser.py` to a network location.
- NAC Riser symbol table and drawing settings: `nac_riser_symbols.json` and `nac_riser_settings.json` in the same folder,
  changed on the NAC Riser tab of Riser - Config. To share them, set `TABLE_PATH` / `SETTINGS_PATH` in `lib/nac_riser.py`.
- Clash statuses: `%APPDATA%\pyRevit\LinkClash\` per model. To share them, set `STATUS_DIR` in the Link
  Clash script to a network location.

## Versions

Each script has its version on line 2, and each lib file lists its last five changes at the top. Small
helpers every tool uses (ElementId numbers, the Fire Alarm Device check, Family : Type keys, picking an
element or its tag, the pick highlight) are in `lib/ew_common.py`; the windows and menus the addressing tools
share are in `lib/addressing_ui.py`.

| File | Version |
|---|---|
| Auto Circuit - SLC | v14 |
| Auto Circuit - NAC | v13 |
| Auto Circuit - Voice | v13 |
| lib/auto_circuit.py | v14 |
| lib/circuit_rules.py | v3 |
| lib/ew_common.py | v21 |
| lib/addressing_ui.py | v7 |
| lib/config_store.py | v2 |
| Auto Circuit Config | v20 |
| lib/circuit_config.py | v9 |
| lib/circuit_config_editor.py | v21 |
| lib/family_detection.py | v4 |
| Auto Conduit | v6 |
| Auto-Circuit | v12 |
| Link Clash | v16 |
| Link Clash - Config | v8 |
| lib/mounting_rules.py | v2 |
| lib/conduit_routing.py | v9 |
| lib/clash_rules.py | v6 |
| Address SLC | v12 |
| lib/slc_session.py | v9 |
| lib/slc_addressing.py | v8 |
| lib/slc_config_editor.py | v4 |
| Address NAC | v6 |
| Address Voice | v6 |
| lib/nac_voice_addressing.py | v16 |
| lib/nac_voice_eol.py | v1 |
| lib/nac_voice_config_editor.py | v1 |
| lib/nac_voice_types.py | v11 |
| lib/conduit_trace.py | v16 |
| SLC Riser | v68 |
| NAC Riser | v38 |
| VESDANET Riser | v10 |
| Riser - Config (was SLC Riser - Config) | v26 |
| NAC Coverage Checker | v3 |
| lib/slc_riser.py | v27 |
| lib/riser_tool.py | v45 |
| lib/nac_riser.py | v13 |
| lib/vesdanet_riser.py | v5 |
| lib/riser_config_editor.py | v20 |
| lib/riser_layout.py | v34 |
| Line Audit | v14 |
| Text Style Audit | v1 |
| lib/line_styles.py | v6 |
| lib/line_patterns.py | v2 |
| lib/text_styles.py | v1 |
| Line Nuke | v4 |
| Consolidate Text Styles | v5 |
| Device Shared Params | v1 |
| Tag Shared Params | v1 |
| Transfer Family Params | v1 |
| lib/family_shared_params.py | v1 |
| VESDA Pipe Swap | v21 |
| VESDA Tools - Config | v19 |
| lib/vesda_pipe_swap.py | v23 |
| VESDA Pipe Lengths | v11 |
| VESDA Sampling Address | v26 |
| Auto-Aspire | v28 |
| lib/aspire_export.py | v21 |
| lib/vesda_pipe_lengths.py | v32 |
| lib/vesda_config_editor.py | v17 |
| lib/device_tags.py | v2 |
| Save Position | v4 |
| Apply Position | v5 |
| Sync Positions | v4 |
| Sheet Positions - Config | v7 |
| lib/sheet_positions.py | v8 |
| lib/sheet_positions_editor.py | v4 |
| Grid Bubbles | v7 |
| lib/grid_bubbles.py | v3 |
| Reset View Title | v4 |
| Apply Annotation Crop | v3 |
| lib/annotation_crop.py | v1 |
| lib/side_distances.py | v3 |
| Duplicate Tags | v1 |
| lib/duplicate_tags.py | v2 |
| Align Annotations | v3 |
| lib/annotation_align.py | v1 |

## Tests

`tests\` holds checks of the libraries' own logic that run outside Revit with Python 3 (pyRevit ignores the
folder): `python tests/run_tests.py`. `tests/revit_stand_ins.py` stands in for Revit, pyRevit and .NET, so the
tests cover the settings files, the conduit tracing order and the shared helpers, not what Revit does with the
result. Run them after changing a lib file.
