# -*- coding: utf-8 -*-
# Auto Circuit - NAC script - version v7
__title__ = "Auto Circuit\nNAC v7"
__doc__ = ("NAC addresses and circuits (N#-#.# / N#-#), and the conduit between the devices.\n\n"
           "Choose what to do:\n"
           "- Readdress: Manually (in order of selection) or Automatically (in order of conduit connection).\n"
           "- Route Conduit: a New Conduit Route, or Add to Existing Circuit (next update).\n"
           "- Reroute and Readdress: a New Conduit Route, or Add to Existing Circuit (next update).\n\n"
           'Readdress: continue a circuit already in the project, continue from a selected device, or start a new one; then Manually (pick each device or its tag in order) or Automatically (pick the first device, then the next device on the circuit, and address to a device you pick, a max device count or a max current). When you finish, the last device gets NAC EOL = Yes and every device gets Circuit Current and Circuit Voltage. Device Types come from Auto Circuit Config; SLC and Head End devices are skipped.' "\n\n"
           "Route Conduit - New Conduit Route: pick the devices (or their tags) in order, then Esc and Finished. Conduit is planned for the whole route and created with bends. Each run uses the Conduit Type set in Auto Circuit Config for the device it leaves, at that conduit type's Conduit Elevation above the view's level (asked for if it has none); Wall devices are entered from the top and approached from the front or back, except that two Wall devices next to each other in the route and within Close wall devices (Auto Circuit Config, 2'-0\" by default) are joined by the shortest route, from any connector at any height.\n\n"
           "A run is one Undo (Ctrl+Z undoes the whole run).\n\n"
           "Settings: Auto Circuit Config (Shift+Click opens it).")

import auto_circuit     # the Auto Circuit tools (lib/auto_circuit.py)

try:
    SHIFT_CLICKED = bool(__shiftclick__)    # noqa: F821 (set by pyRevit)
except NameError:
    SHIFT_CLICKED = False

auto_circuit.main('N', SHIFT_CLICKED)
