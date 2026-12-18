# -*- coding: utf-8 -*-
# NAC Riser script - version v40
# v40 - fix: Cancel on the progress bar is handled while a long circuit is being drawn (it waited until the circuit
#      was finished)
# v39 - each circuit's one-line is drawn in its own transaction under a progress bar (still one Undo); cancelling
#      from the bar undoes the riser
__title__ = "NAC\nRiser v40"
__doc__ = ("Devices created in an earlier phase than the view's (from a drafting view - Update - the Current phase set in Riser - Config, or you are asked, with a switch to keep your choice as that default) - you are asked whether to draw everything shown for them halftone (symbols, keynotes, callouts and leaders, address text, Panel # text, stacked symbols).\n\n"
           "Draws a one-line NAC riser diagram in a new drafting view named "
           "<LEVEL> - NAC RISER - <PANEL #> (the power supply's level and its Panel # parameter, in capitals). "
           "The circuits go on the power supplies nested in the panel detail: circuit N#-C on reference line C of the "
           "nested power supply whose Power Supply # is N# (locked to it); a circuit whose power supply isn't in the "
           "panel is skipped and named at the end.\n\n"
           "It works the same way as SLC Riser, following NAC circuits instead of SLC loops, except that each "
           "device's NAC Address is level text centred under its symbol, with its candela on the line below (N1-1.2 / "
           "30CD - from the Candela parameter, else the end of the type name). When a circuit would overlap the "
           "circuit below or above it, you choose: redraw it with a different wrap length, make room (raise Loop "
           "Spacing), or keep it as drawn.\n\n"
           "If a new circuit (its text and callouts included) would overlap the circuit below or above it, the "
           "panel's Loop Spacing is raised to make room and the circuits above move up with it. Loop Spacing 1 is never left below 10'.\n\n"
           "If no conduit is connected to the power supply, it is traced from the nearest element within 5' that has conduit "
           "connected - a GUTTER-BOX family 1-2' above the power supply first.\n\n"
           "Every one-line ends with 'NAC RETURN'. The panel detail's Panel Model is the panel's Model.\n\n"
           "When you pick the first device, only devices on its circuit are drawn: devices of other circuits on shared "
           "conduit are passed through.\n\n"
           "Run it from a drafting view instead to get the drafting view options: Update Selected One-Line - "
           "select a one-line group and its circuit is traced again in the model and redrawn in place (same "
           "group name, locked to the same reference line) with the current symbols, callouts and Riser - Config "
           "settings; the panel detail's Panel #, Location and Panel Model are refreshed too. Hand edits inside "
           "the group are replaced. One-lines drawn before v10 are worked out from their group name (Panel #) and "
           "the addresses written in them.\n\n"
           "Update Panel - every one-line of one panel in the view (the only panel there, else chosen from a list) is updated the same way, lowest circuit first, as one undo step with one summary at the end; a question (devices with no conduit path, a type without a symbol) is asked once for all of them, and cancelling one leaves the view as it was. With power supplies nested in the panel detail, Update Panel also keeps the outputs in step with the model: the one-line of a circuit no longer in the model is deleted, a circuit new in the model is drawn on the output (reference line) of the power supply with its number (N2-3 -> line 3 of power supply 2), and an output with no circuit in the model gets a one-line with just its circuit label and SPARE at the end. A circuit with no output on the riser is named in the summary.\n\n"
           "Steps: choose the NAC power supply (FACU, NAC panel, booster ...) from a list - panels with NAC / NCP / NACP "
           "in the family name that are also set to Head End in Auto Circuit Config or have a Panel # parameter - "
           "or select it in the model, then the first device in the circuit "
           "(either can be picked by its tag) - or Trace Selected Circuits: choose circuits from a list of the NAC "
           "circuits on the selected panel's power supplies (Power Supply #1-3: NACP-01 -> N1; every circuit in the "
           "project if it names none), shown as N#-# (X devices), each traced from the power supply as its own one-line - choose the conduit types to trace, check the device count and "
           "adjust spacing / wrapping, then generate a new drafting view (with the panel detail) or add the "
           "circuit to an existing one (joined to the panel detail already there). Press Esc instead of picking "
           "a first device to follow every conduit run leaving the power supply.\n\n"
           "Every Fire Alarm Device with a NAC Address (N#-#.#) is drawn in order of connection, one row per "
           "circuit, with its address under it (45 degrees, right justified, hanging below the riser line). "
           "Each row is labeled with its circuit (N1-2) and made into a detail group named "
           "<PANEL #> - Circuit N1-2. The power supply is drawn with the panel detail family set on the NAC Riser tab of Riser - Config (NEX2-DETAIL-RISER by "
           "default), filled in from the power supply: Panel #, Panel Model (its Model), Location (the name of the room "
           "or space it is in) and Power Supply #1 / #2 / #3 as numbers (NACP-01 -> 1); circuit N "
           "leaves it in line with the reference line numbered N (1, L1, Loop 1, Circuit 1 ...) at the height of "
           "its Loop Spacing N (each Loop Spacing measured from the line below it, so circuit N is Loop Spacing 1 + "
           "... + N above the bottom of the panel), and the first line is locked to that reference line.\n\n"
           "A conduit teeing off the main run is drawn at the tee, out and back, then the main run carries on. "
           "Devices on the circuit (same N#-#) that no conduit reaches: "
           "you are asked whether to add them in address order, add them at the end of the line, or leave them off. Devices on the conduit without a NAC Address are passed through and listed "
           "afterwards.\n\n"
           "Symbols for each Family : Type, and the view scale, spacing, devices per line, wrap rounding and label "
           "offset, are set on the NAC tab of Riser - Config (kept apart from SLC Riser's). A type without a "
           "symbol is asked about when the tool runs, and the choice is saved.")

import riser_tool        # the riser engine, shared by the risers (lib/riser_tool.py)
import nac_riser         # the NAC circuit kind (lib/nac_riser.py)

riser_tool.run(nac_riser.CircuitKind("N"))
