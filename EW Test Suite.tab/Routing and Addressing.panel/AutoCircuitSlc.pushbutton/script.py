# -*- coding: utf-8 -*-
# Auto Circuit - SLC script - version v16
# v16 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: addresses, EOL / circuit totals and tags one batch per circuit / loop
# v15 - progress bars on multi-element work: automatic addressing, conduit links, saving NAC / Voice addresses and
#      EOL totals (10 per transaction), tagging (10 per transaction); cancelling from a progress bar undoes the whole
#      run
# v14 - cancel check reads "Cancel <tool>?" (Yes, Cancel / No, Continue), only where cancelling ends the tool
# v11 - asks whether to tag the devices addressed (tag set in Auto Circuit Config > Device Tags; devices
#      that already have it in the view are skipped)
__title__ = "Auto Circuit\nSLC v16"
__doc__ = ("SLC addresses (N#L#M000 / N#L#D000), and the conduit between the devices.\n\n"
           "Choose what to do:\n"
           "- Readdress: Manually (in order of selection) or Automatically (in order of conduit connection).\n"
           "- Route Conduit: a New Conduit Route, or Add to Existing Circuit (conduit only, no address changes).\n"
           "- Reroute and Readdress: a New Conduit Route (then the devices are addressed in order of selection), or "
           "Add to Existing Circuit (then the new devices are addressed after the highest address on the circuit, or "
           "the full circuit is readdressed from the device they follow).\n\n"
           'Readdress: continue a loop already in the project, continue from a selected device, or start a new one; then Manually (pick each device or its tag in order) or Automatically (pick the first device, then the next device on the circuit: the devices along the conduit towards it are addressed in order of connection). Each Family : Type is addressed by its Device Type and Address Group in Auto Circuit Config: a group with several subgroups asks which one; no group asks how many. NAC / Voice and Head End devices are skipped.' "\n\n"
           "Route Conduit - New Conduit Route: pick the devices (or their tags) in order, then Esc and Finished. Conduit is planned for the whole route and created with bends. Each run uses the Conduit Type set in Auto Circuit Config for the device it leaves, at that conduit type's Conduit Elevation above the view's level (asked for if it has none); Wall devices are entered from the top and approached from the front or back, except that two Wall devices next to each other in the route and within Close wall devices (Auto Circuit Config, 2'-0\" by default) are joined by the shortest route, from any connector at any height.\n\n"
           "Add to Existing Circuit: pick the new devices (or their tags) in order, then Esc and Finished; then pick the "
           "device on the circuit they go after (or its tag), or a conduit on the run to add them into. The conduit "
           "between that device and the next one is removed and new conduit runs through the new devices back to the "
           "next one (at the end of a run, on from the device). If the route can't reach the next device, nothing is "
           "changed.\n\n"
           "Reroute and Readdress - New Conduit Route: choose the loop / circuit as Readdress does, then pick the "
           "devices in order; continuing from a selected device starts the route there.\n\n"
           "When a device's type has no default in Auto Circuit Config (its address count or Device Type, or its "
           "conduit type), the question offers Remember Choice: it saves your answer on that type (not its whole "
           "family) in Auto Circuit Config.\n\n"
           "A run is one Undo (Ctrl+Z undoes the whole run).\n\n"
           "Settings: Auto Circuit Config (Shift+Click opens it)." "\n\n"
           "Tagging: after addressing, the tool asks whether to tag the devices it addressed in the active view with the tag set for it in Auto Circuit Config (Address and Routing Defaults > Device Tags; if none is set you choose one, and it is saved there). Devices that already have that tag in the view are skipped.")

import auto_circuit     # the Auto Circuit tools (lib/auto_circuit.py)

try:
    SHIFT_CLICKED = bool(__shiftclick__)    # noqa: F821 (set by pyRevit)
except NameError:
    SHIFT_CLICKED = False

auto_circuit.main('SLC', SHIFT_CLICKED)
