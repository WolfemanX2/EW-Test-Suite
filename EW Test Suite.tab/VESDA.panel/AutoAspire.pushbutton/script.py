# -*- coding: utf-8 -*-
# Auto-Aspire script - version v5
# v5 - NFPA-UL268 limit: VEWFD, EWFD or Other (Other lists the rest of ASPIRE's limits)
# v4 - VEWFD / EWFD written as ASPIRE's own text (UL7_NFPA 76 - VEWFD / EWFD)
# v3 - VEWFD and EWFD in the NFPA-UL268 7th Edition limit choices
# v2 - hole size from the end of the type name; VP-ELB-45 with an Angle other than 90 = Bend 45; Project = the Revit
#      file name, Installer = Nexus
# v1 - new: exports a VESDA detector's pipe runs straight to an ASPIRE project file (.aspire)
__title__ = "Auto-Aspire v5"
__doc__ = ("Exports a VESDA detector's pipe runs as an ASPIRE project file (.aspire), ready to open and calculate in "
           "ASPIRE.\n\n"
           "Select the detector (a Fire Alarm Device) or its tag first, or pick it when asked, then tick the pipe "
           "types to follow (as VESDA Pipe Lengths). Each run is a pipe (PORT #, the pipe type's number): its elbows "
           "become bends with their direction relative to the detector (F / B / L / R / U / D), sample points become "
           "holes (size from the end of the type name, e.g. INSERT 5/64\" = 5/64\"), test ports become test points, each with its "
           "distance from the previous item, rounded up to the next 1/2\".\n\n"
           "A VP-ELB-45 elbow whose Angle isn't 90 degrees is a 45 degree bend; other elbows are 90 degree bends.\n\n"
           "Project = the Revit file name, Installer = Nexus, Date = today. General: Detector Name = Panel #; Detector Type = VEU / VEP / VEP-1 / VES from the detector's family or "
           "type name (asked if not found); End Cap Usage = Create a Balanced Design; NFPA-UL268 7th Edition limit = "
           "asked (VEWFD, EWFD, or Other for the rest of ASPIRE's list); Aspirator Speed = 80% of the type's maximum. Sampling Point Sensitivity: Alert, Action, Fire 1 and "
           "Fire 2 shown, safety factor 0%. ASPIRE recalculates flows, pressures and transport times when the file "
           "is opened.\n\n"
           "Not exported yet: branches off the main run, and the sampling point at the end of a flex drop (the hole "
           "it drops from is exported).")

from pyrevit import revit, forms
import System

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_lengths as vpl        # picking and the pipe trace (lib/vesda_pipe_lengths.py)
import aspire_export as ax              # the ASPIRE file (lib/aspire_export.py)

TITLE = "Auto-Aspire"

doc = revit.doc
uidoc = revit.uidoc


def detector_type(device):
    try:
        t = doc.GetElement(device.GetTypeId())
        found = ax.match_detector_type(ec.type_name(t), device.Symbol.Family.Name)
    except Exception:
        found = None
    if found:
        return found
    return forms.CommandSwitchWindow.show(
        ax.DETECTOR_TYPES, message="%s: Detector Type not found in the family or type name. Which is it?" % TITLE)


def ul268_limit():
    """VEWFD, EWFD, or Other (the rest of ASPIRE's limits); None if cancelled."""
    labels = [label for label, _ in ax.UL268_MAIN] + [ax.UL268_OTHER_LABEL]
    picked = forms.CommandSwitchWindow.show(labels, message="%s: NFPA-UL268 7th Edition limit?" % TITLE)
    if picked == ax.UL268_OTHER_LABEL:
        return forms.CommandSwitchWindow.show(ax.UL268_OTHER, message="%s: NFPA-UL268 7th Edition limit:" % TITLE)
    return dict(ax.UL268_MAIN).get(picked) if picked else None


def main():
    device = vpl.pick_detector(doc, uidoc)
    if device is None:
        return
    if not vpl.run_starts(device):
        ec.alert("No pipe is connected to this device's pipe connectors.", title=TITLE)
        return
    allowed = vpl.choose_pipe_types(doc, device, TITLE)
    if not allowed:
        return
    dtype = detector_type(device)
    if not dtype:
        return
    limit = ul268_limit()
    if not limit:
        return

    runs, elements = ax.runs_for_device(doc, device, allowed)
    pipes, notes = [], []
    for run in runs:
        items, length, holes, run_notes = ax.run_items(run.entries, run.port)
        notes += run_notes
        if items:
            pipes.append((run.port, items, length, holes))
    if not pipes:
        ec.alert("Nothing to export: no elbows, sample points or test ports were found on this detector's runs of "
                 "the ticked pipe types.", title=TITLE)
        return

    panel = ec.named_value(device, "Panel #")
    if not panel:
        notes.append("The detector has no Panel #, so the Detector Name is VESDA.")
    name = panel or "VESDA"
    path = forms.save_file(file_ext="aspire", default_name="%s - %s" % (name, doc.Title), title="Save " + TITLE)
    if not path:
        return
    project = doc.Title
    text = ax.project_xml(project, System.DateTime.Now.ToString("yyyy-MM-dd"), name, dtype, limit, pipes)
    try:
        ax.write(path, text)
    except Exception as err:
        ec.alert("Couldn't save the file (is it open in ASPIRE?):\n%s" % err, title=TITLE)
        return

    vpl.select_with_tags(doc, uidoc, [device] + elements)
    holes = sum(p[3] for p in pipes)
    lines = ["Saved %s (%s): %d pipe%s, %d sample hole%s, %s of pipe, to:\n%s"
             % (name, dtype, len(pipes), "" if len(pipes) == 1 else "s", holes, "" if holes == 1 else "s",
                ax.aspire_length(sum(p[2] for p in pipes)), path)]
    if notes:
        lines += ["", "Check in ASPIRE:"] + ["- " + n for n in notes]
    ec.alert("\n".join(lines), title=TITLE)


main()
