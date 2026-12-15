# EW Test Suite

pyRevit extension with conduit routing and device addressing (Auto Circuit), link clash, riser diagram and VESDA pipe tools for Revit.

Every tool's settings window lives in the **Tool Configs** drop-down (its own panel at the end of the tab).

## Tools

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitSlc.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitSlc.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Circuit - SLC - Configurable
- Readdresses SLC devices manually or automatically along the conduit, and routes a new conduit run through devices picked in order (Route Conduit - New Conduit Route), using each device type's mounting and conduit type and each conduit type's elevation (close wall devices are joined by the shortest route). Add to Existing Circuit puts new devices after a device on the circuit, or into a run of conduit, rerouting the conduit through them. Reroute and Readdress does the same and also addresses the devices: a new route in order of selection, or new devices after the highest address or with the full circuit readdressed from the device they follow.
- **Auto Circuit Config:** Device Type, Address Group and rounding for each family and type

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitNac.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitNac.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Circuit - NAC - Configurable
- Readdresses NAC devices manually or automatically along the conduit, then marks the EOL device and fills the circuit totals, and routes a new conduit run through devices picked in order (Route Conduit - New Conduit Route), as Auto Circuit - SLC does, along with Add to Existing Circuit and Reroute and Readdress.
- **Auto Circuit Config:** Device Type for each family and type

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitVoice.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Routing%20and%20Addressing.panel/AutoCircuitVoice.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto Circuit - Voice - Configurable
- Readdresses Voice devices manually or automatically along the conduit, then marks the EOL device and fills Circuit Wattage, and routes a new conduit run through devices picked in order (Route Conduit - New Conduit Route), as Auto Circuit - SLC does, along with Add to Existing Circuit and Reroute and Readdress.
- **Auto Circuit Config:** Device Type for each family and type

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Clash.panel/LinkClash.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Clash.panel/LinkClash.pushbutton/icon.png" width="32" height="32" alt=""></picture> Link Clash - Configurable
- Checks selected elements for clashes with MEP and structural elements in loaded Revit links and lists them in a results window with statuses. Auto Fix can shift or jog a clashing conduit to clear it.
- **Link Clash - Config:** sets the distances and allowed fixes that Auto Fix uses

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/Riser.panel/SlcRiser.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/Riser.panel/SlcRiser.pushbutton/icon.png" width="32" height="32" alt=""></picture> SLC Riser - Configurable
- Draws a one-line SLC riser diagram in a drafting view, with each device shown in order of connection along the conduit and labeled with its SLC address.
- The head end panel is chosen from a list (panels with FACU / FACP / FAP / FAC in the family name that are also Head End in Auto Circuit Config or have a Panel # parameter) or selected in the model. If no conduit is connected to the panel, the conduit is traced from the nearest element within 5' that has conduit connected, a GUTTER-BOX family 1-2' above the panel first.
- **Update Selected One-Line:** run SLC Riser or NAC Riser from a drafting view, pick a one-line group, and its
  circuit is traced again and redrawn in place with the current symbols, callouts and settings. Each one-line ends
  with SLC RETURN / NAC RETURN; the panel detail's Panel Model comes from the panel's Model.
- **Earlier phases:** devices created in a phase before the view's can be drawn halftone (symbols, keynotes,
  callouts and leaders, address and Panel # text, stacked symbols) - the riser asks. Updating from a drafting view uses the
  Current phase set in Riser - Config, or asks (with a switch to keep the choice as that default).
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

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/VESDA.panel/VesdaSamplingAddress.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/VESDA.panel/VesdaSamplingAddress.pushbutton/icon.png" width="32" height="32" alt=""></picture> VESDA Sampling Address - Configurable
- Fills ADDRESS on a detector's sampling points as `P#:S#:H#`, asking first Select Single Instance or Select Multiple Instances (skipped when detectors are selected already; several are addressed together: one Undo, one tag question); only for families with a sampling Aspire Fitting Type in VESDA Tools - Config (Sampling Hole, Capillary, Barb, End Cap; Test Point: `P#:S#:TP`). Pick the detector (or its tag) and tick the pipe types to follow, as in VESDA Sampling Address.
- **P#** pipe number, read as VESDA Pipe Swap does (last number in the pipe type name) from the pipe the sampling point is on. **S#** section: S0 is the main run (the side of each tee with the most pipe), each branch the next number, in the same order as VESDA Pipe Lengths; flex drops stay in their section. **H#** hole: the section's sampling points in order of connection from the detector, from H1 on every section. A sampling point joined by flex pipe to a sampling point on the run copies that one's address (it isn't a hole of its own). Families set to Test Point get `P#:S#:TP` and aren't counted as holes.
- Also fills each rigid pipe's ADDRESS on the runs as `<Panel #>: PORT #` (e.g. `VEP-1: PORT 2`), PORT # being the pipe type's number as above (`ASD-##` when the detector has no Panel #). Tagging afterwards covers Sampling Holes, Capillaries, End Caps and Test Points only (not Barbs).
- **Tagging:** afterwards asks whether to tag the addressed sampling points in the active view with the Pipe Fitting / Pipe Accessory tag set in VESDA Tools - Config (chosen then and saved if none is set); ones already tagged with it in the view are skipped.
- A Capillary joined by flex pipe to an addressed point on the run (e.g. its Barb) copies that address; otherwise it gets its own H#.
- A hole whose size (end of its type name) isn't the Standard Hole Size in VESDA Tools - Config gets the size added: `P#:S#:H#:1/8"`. A Barb with a Capillary off it (and the Capillary) take the size from the Capillary's type name, else the Barb's.
- **VESDA Tools - Config:** Aspire Fitting Type column, sampling point tag, Standard Hole Size

### <picture><source media="(prefers-color-scheme: dark)" srcset="EW%20Test%20Suite.tab/VESDA.panel/AutoAspire.pushbutton/icon.dark.png"><img src="EW%20Test%20Suite.tab/VESDA.panel/AutoAspire.pushbutton/icon.png" width="32" height="32" alt=""></picture> Auto-Aspire
- Exports VESDA detectors' pipe runs straight to an ASPIRE project file (`.aspire`), every chosen detector in one file. Choose Select Single Instance or Select Multiple Instances (skipped when detectors are selected already), then the detectors by Select from List (Fire Alarm Devices with a Panel # parameter and VEP / VES / VEU in the family or type name) or Select in Model, then tick the pipe types to follow, as in VESDA Sampling Address.
- Each run is a pipe (PORT #): elbows → Bend 90 or Bend 45 when the elbow's bend, measured between the pipes going into and out of it in the model (its Angle parameter only when that can't be measured), is within 5° of it (93° → 90; other angles are left out and listed under Check in ASPIRE), Union fittings → Socket Union, a tee the run goes straight through → Branch (side outlet in a new section, the run carrying on in another), a tee fed through its side → Tee (each side its own section). Directions relative to the detector: F / B / L / R / U / D or two of them (BL, FR ...).
- By Aspire Fitting Type: Sampling Hole → Hole, End Cap → End Cap, Elbow → Bend (45 or 90, measured between its pipes, within 5°), Socket Union → Union, Branch / Tee → Branch where the run goes straight through, else Tee, N/A → left out, Test Point → Test Point; a fitting type with none set is shown (zoomed to one) and asked for before the export (a run or branch ending in a bare pipe ends in a Test Point too), Barb / Capillary → Capillary (at the point on the run the drop leaves from, in the drop's direction, 15' tube; a barb and the capillary off it are one, sized from the capillary's type name, else the barb's). Hole size from the end of the type name (INSERT 5/64" → 5/64"). Distances rounded up to the next 1/2"; a pipe's length is its pipe out to the last sample point of each section.
- Exhaust: pipe off the pipe connector on the bottom of the detector isn't a sampling run (in all the VESDA tools: no PORT # or sampling addresses); Auto-Aspire writes its total length, rounded up to the inch, as the detector's Exhaust Length.
- Shared families nested in other families are left out of the runs in all the VESDA tools (not asked about, addressed, exported or swapped on their own); a pipe joined to one counts as joined to the family it's nested in, and the run carries on past the family through it.
- Pipe and fitting ends within 1/2" of each other count as joined (pipes that look joined but aren't), as does a fitting's open port with a pipe running into it or stopping just short, here and in VESDA Pipe Swap and Sampling Address. A branch fitting with nothing joined on one side is listed and selected before the export, which goes on only if you choose.
- Sampling points are exported even when a copied branch repeats another branch's ADDRESS values; repeats are listed under Check in ASPIRE (run VESDA Sampling Address to renumber).
- A detector's pipes go in PORT # order. ASPIRE numbers them from 1, so a detector using pipes 2, 3, 4 fills ASPIRE's pipe slots 1, 2, 3, each still named PORT 2, PORT 3, PORT 4 as in Revit (the file has no slot number); the summary notes it.
- Project = the Revit file name, Installer = Nexus, Date = today. Detector Name = Panel #; Detector Type = VEU / VEP / VEP-1 / VES from the family or type name (asked if not found); End Cap Usage = Create a Balanced Design; detection criteria asked (VEWFD, EWFD, or Other: High / Low Sens below / above 300fpm), setting the NFPA-UL268 limit, target and thresholds; with several detectors, asks whether they all use the same criteria; Aspirator Speed 80% of the type's maximum (VEU 8, VEP / VEP-1 4, VES 8); safety factor 0%. ASPIRE recalculates flows, pressures and transport times.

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

Auto Circuit Config replaced Routing Preferences (Auto Conduit) and NAC / Voice Types, and is read by the Auto
Circuit tools. The first time it opens, it is filled from their saved settings (including an old
`lib\mounting_rules.json`).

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

- Conduit routing settings for Auto Circuit's Route Conduit (obstacle avoidance, stub and leg lengths, default
  elevation, highlight color, prompt wording) are at the top of `lib/conduit_routing.py`.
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

Each script has its version on line 2, and each lib file lists its last five changes at the top. Tool names on
`main` have no version number; the `dev` branch shows it in each name.

| File | Version |
|---|---|
| Link Clash | v14 |
| NAC Riser | v36 |
| SLC Riser | v66 |
| Auto Circuit - NAC | v9 |
| Auto Circuit - SLC | v10 |
| Auto Circuit - Voice | v9 |
| Auto Circuit Config | v20 |
| Link Clash - Config | v6 |
| Riser - Config | v23 |
| VESDA Tools - Config | v19 |
| VESDA Pipe Swap | v20 |
| VESDA Sampling Address | v24 |
| Auto-Aspire | v26 |
| lib/addressing_ui.py | v4 |
| lib/aspire_export.py | v21 |
| lib/auto_circuit.py | v10 |
| lib/circuit_config.py | v7 |
| lib/circuit_config_editor.py | v21 |
| lib/circuit_insert.py | v1 |
| lib/circuit_rules.py | v2 |
| lib/clash_rules.py | v6 |
| lib/conduit_routing.py | v8 |
| lib/conduit_trace.py | v15 |
| lib/config_store.py | v2 |
| lib/device_tags.py | v1 |
| lib/ew_common.py | v19 |
| lib/family_detection.py | v4 |
| lib/mounting_rules.py | v2 |
| lib/nac_riser.py | v13 |
| lib/nac_voice_addressing.py | v13 |
| lib/nac_voice_config_editor.py | v1 |
| lib/nac_voice_eol.py | v1 |
| lib/nac_voice_types.py | v11 |
| lib/riser_config_editor.py | v17 |
| lib/riser_layout.py | v34 |
| lib/riser_tool.py | v43 |
| lib/slc_addressing.py | v8 |
| lib/slc_config_editor.py | v4 |
| lib/slc_riser.py | v27 |
| lib/slc_session.py | v7 |
| lib/vesda_config_editor.py | v17 |
| lib/vesda_pipe_lengths.py | v30 |
| lib/vesda_pipe_swap.py | v23 |
| lib/vesdanet_riser.py | v5 |
