# -*- coding: utf-8 -*-
# VESDA Sampling Address script - version v6
# v6 - families picked by Address Type (End Cap, In Pipe, Barb, Capillary: P#:S#:H#; Test Port: P#:S#:TP); a
#      Capillary joined by flex to an addressed point on the run copies its address, else gets its own H#
# v5 - the detector chosen by Select from List (Panel # and VEP / VES / VEU in the name) or Select in Model
# v4 - asks whether to tag the sampling points addressed (tags set in VESDA Tools - Config; ones that already have
#      the tag in the view are skipped)
# v3 - families set to Sampling Point = Test Port are addressed P#:S#:TP (not counted as holes)
# v2 - a sampling point joined by flex pipe to a sampling point on the run copies that one's ADDRESS (not a hole of
#      its own)
# v1 - new: fills ADDRESS on a detector's sampling points as P#:S#:H# - pipe number, section, hole - in order of
#      connection, only for families set to Sampling Point = Yes in VESDA Tools - Config
__title__ = "VESDA\nSampling Address v6"
__doc__ = ("Fills the ADDRESS parameter of the sampling points on a VESDA detector's pipe runs as P#:S#:H#. Only "
           "families with an Address Type in Tool Configs > VESDA Tools - Config are changed (End Cap, In Pipe, Barb, "
           "Capillary: P#:S#:H#; Test Port: P#:S#:TP).\n\n"
           "P# - the pipe number, read the way VESDA Pipe Swap reads it: the last number in the pipe type's name "
           "('VESDA Pipe 1' = 1), from the pipe the sampling point is on.\n"
           "S# - the section: S0 is the main run, carrying on along the side of each tee with the most pipe; each "
           "branch teed off it is the next section (S1, S2 ...), then branches off a branch. A flex drop to a "
           "sampling point stays in the section it tees off.\n"
           "H# - the hole: counts the sampling points of each section in order of connection from the detector, "
           "starting again at H1 on each section.\n"
           "Test Ports get P#:S#:TP instead, and aren't counted as holes. A Capillary joined by flex pipe to an "
           "addressed point on the run (e.g. its Barb) copies that address; otherwise it gets its own H#.\n"
           "A sampling point at the end of a flex pipe from a sampling point on the run (e.g. a ceiling insert off a "
           "sampling tee) gets the same ADDRESS as that one and isn't counted as a hole of its own.\n\n"
           "Select the detector (a Fire Alarm Device) or its tag first, or choose it when asked (Select from List: "
           "detectors with a Panel # parameter and VEP, VES or VEU in the family or type name; or Select in Model), then tick the pipe "
           "types to follow. Sections and holes are numbered the same way VESDA Pipe Lengths lists them.\n\n"
           "Tagging: afterwards the tool asks whether to tag the addressed sampling points in the active view with "
           "the Pipe Fitting / Pipe Accessory tag set in VESDA Tools - Config (if none is set you choose one, and it "
           "is saved there). Sampling points that already have that tag in the view are skipped.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import Transaction

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps           # Sampling Point families, ADDRESS (lib/vesda_pipe_swap.py)
import vesda_pipe_lengths as vpl        # the trace, picking and address order (lib/vesda_pipe_lengths.py)
import device_tags as dt                # tagging after addressing (lib/device_tags.py)

TITLE = "VESDA Sampling Address"

doc = revit.doc
uidoc = revit.uidoc


def main():
    points = vps.sampling_point_families()
    ports = vps.test_port_families()
    if not points and not ports:
        ec.alert("No families have an Address Type yet. Set them in Tool Configs > VESDA Tools - Config.",
                 title=TITLE)
        return
    points_lower = set(n.lower() for n in points)

    device = vpl.pick_detector(doc, uidoc, TITLE)
    if device is None:
        return
    if not vpl.run_starts(device):
        ec.alert("No pipe is connected to this device's pipe connectors.", title=TITLE)
        return

    allowed = vpl.choose_pipe_types(doc, device, TITLE)
    if not allowed:
        return

    plan = vpl.address_plan(doc, device, allowed, points_lower, set(n.lower() for n in ports))
    if not plan:
        ec.alert("No sampling points (families with an Address Type) were found on this detector's runs of "
                 "the ticked pipe types.", title=TITLE)
        return

    result = {"changed": [], "same": [], "skipped": [], "no_port": []}

    def work():
        for run, el, address in plan:
            if address is None:
                result["no_port"].append(el)
                continue
            result[vps.set_address(el, address)].append(el)

    error = ec.commit(Transaction(doc, TITLE), work)
    if error:
        ec.alert(error, title=TITLE)
        return

    runs = len(set(r for r, _, _ in plan))
    vpl.select_with_tags(doc, uidoc, [device] + [el for _, el, _ in plan])
    lines = ["%d sampling point%s on %d run%s:" % (len(plan), "" if len(plan) == 1 else "s",
                                                  runs, "" if runs == 1 else "s"),
             "  %d ADDRESS updated" % len(result["changed"]),
             "  %d already correct" % len(result["same"])]
    if result["skipped"]:
        lines.append("  %d with no ADDRESS parameter (or read-only): %s"
                     % (len(result["skipped"]), ", ".join(str(ec.eid_int(e.Id)) for e in result["skipped"][:20])))
    if result["no_port"]:
        lines.append("  %d not changed - no number in the pipe type's name for P#: %s"
                     % (len(result["no_port"]), ", ".join(str(ec.eid_int(e.Id)) for e in result["no_port"][:20])))
    ec.alert("\n".join(lines), title=TITLE)

    addressed = [el for _, el, address in plan if address is not None and el not in result["skipped"]]
    dt.offer(doc, uidoc, addressed, vps.sampling_tags(), TITLE, "VESDA Tools - Config", save_label=vps.save_tag)


main()
