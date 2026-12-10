# -*- coding: utf-8 -*-
# VESDA Pipe Lengths script - version v11
# v11 - Kind of a sampling family is its Address Type (End Cap, Test Port, In Pipe, Barb, Capillary)
# v10 - the detector chosen by Select from List (Panel # and VEP / VES / VEU in the name) or Select in Model
# v9 - distances written 25'10" (no hyphen between feet and inches)
# v8 - Left and Right swapped: they're now as seen standing in front of the detector
# v7 - fittings only, each with Distance from Previous (the pipe back to the previous fitting); Open End rows;
#      Branch From column removed
# v6 - Kind names the fitting: Elbow, Tee, Cap ... (its Part Type), Sample Point / Test Port (VESDA Tools - Config)
# v5 - Direction uses the detector family's own Front / Back / Left / Right (as Auto Circuit does), not its placement
# v4 - Direction column for elbows and tees, relative to the detector's front, right and up
# v3 - a flex drop (or a sampling point straight on a tee) stays in the section it tees off instead of becoming a new
#      section, matching VESDA Sampling Address's S#; picking and the type checklist come from lib/vesda_pipe_lengths
# v2 - lengths round up to the next 1/2" (5/8" -> 1"); Length (ft) column replaces Length (in); Size column removed
# v1 - new: CSV of a detector's pipe runs in order of connection - each pipe's length (nearest 1/2") with the
#      fittings between the pipes, main run first then its branches, only the pipe types ticked
__title__ = "VESDA\nPipe Lengths v11"
__doc__ = ("Saves a CSV file of the fittings on a VESDA detector's pipe runs (elbows, tees, sampling points, caps "
           "...) in order of connection, each with the length of pipe before it.\n\n"
           "Select the detector (a Fire Alarm Device) or its tag first, or choose it when asked: Select from List "
           "(detectors with a Panel # parameter and VEP, VES or VEU in the family or type name) or Select in Model; it is selected with its "
           "tags. Tick the pipe types to follow (the types joined to the detector are ticked already): a pipe of a "
           "type not ticked ends the run there, as does any equipment or device.\n\n"
           "Each pipe joined to the detector is a run. Where a run splits, it carries on along the side with the most "
           "pipe beyond the tee (section S0) to its end; each branch is listed after it as its own section (S1, S2 "
           "...); a flex drop to a sampling point stays in the section it's on.\n\n"
           "Distance from Previous: the pipe between the fitting and the one before it (the detector for the first, "
           "the tee for the first fitting on a branch, the flex for a flex drop), each pipe rounded up to the next "
           "1/2\" (5/8\" becomes 1\"). A run ending in a pipe with no fitting on its end gets an Open End row; each "
           "run ends with a total row of all its pipe.\n\n"
           "Kind: the family's Address Type in VESDA Tools - Config (End Cap, Test Port, In Pipe, Barb, Capillary), "
           "else the fitting's Part Type (Elbow, Tee, Cap ...), or Accessory.\n\n"
           "Direction (elbows and tees): the way the run leaves the fitting, relative to the detector family's "
           "own Front and Back (as defined in the family, the same way the Auto Circuit tools find a device's "
           "front), Left and Right as seen standing in front of the detector, Up, Down, or two of them for an angle (e.g. "
           "Front-Left, Up-Right; the larger part first). A tee also lists the direction of each branch off it: "
           "Front (branch Left).")

from pyrevit import revit, forms

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_lengths as vpl        # the trace, rows and picking (lib/vesda_pipe_lengths.py)

TITLE = "VESDA Pipe Lengths"

doc = revit.doc
uidoc = revit.uidoc


def main():
    device = vpl.pick_detector(doc, uidoc, TITLE)
    if device is None:
        return

    if not vpl.run_starts(device):
        ec.alert("No pipe is connected to this device's pipe connectors.", title=TITLE)
        return

    allowed = vpl.choose_pipe_types(doc, device, TITLE)
    if not allowed:
        return

    rows, runs, total, elements = vpl.rows_for_device(doc, device, allowed)
    if not runs:
        ec.alert("None of the pipes joined to this device are of the ticked pipe types.", title=TITLE)
        return

    panel = ec.named_value(device, "Panel #") or "VESDA"
    path = forms.save_file(file_ext="csv", default_name="%s Pipe Lengths - %s" % (panel, doc.Title),
                           title="Save " + TITLE)
    if not path:
        return
    try:
        ec.write_csv(path, [vpl.HEADER] + rows)
    except Exception as err:
        ec.alert("Couldn't save the file (is it open in Excel?):\n%s" % err, title=TITLE)
        return

    vpl.select_with_tags(doc, uidoc, [device] + elements)
    fittings = sum(1 for r in rows if r[3] not in (vpl.TOTAL, vpl.OPEN_END))
    ec.alert("Saved %d run%s: %d fitting%s, %s of pipe in all, to:\n%s"
             % (runs, "" if runs == 1 else "s", fittings, "" if fittings == 1 else "s",
                vpl.feet_inches(total), path), title=TITLE)


main()
