# -*- coding: utf-8 -*-
# Auto-Aspire script - version v7
# v7 - exports by Address Type (In Pipe -> Hole, End Cap -> End Cap, Test Port -> Test Point, Barb / Capillary ->
#      Capillary, 15' tube); Coupling fittings -> Socket Union
# v6 - several detectors in one ASPIRE file; detectors chosen by Select from List (Panel # and VEP / VES / VEU in the
#      name) or Select in Model
# v5 - NFPA-UL268 limit: VEWFD, EWFD or Other (Other lists the rest of ASPIRE's limits)
# v4 - VEWFD / EWFD written as ASPIRE's own text (UL7_NFPA 76 - VEWFD / EWFD)
# v3 - VEWFD and EWFD in the NFPA-UL268 7th Edition limit choices
# v2 - hole size from the end of the type name; VP-ELB-45 with an Angle other than 90 = Bend 45; Project = the Revit
#      file name, Installer = Nexus
# v1 - new: exports a VESDA detector's pipe runs straight to an ASPIRE project file (.aspire)
__title__ = "Auto-Aspire v7"
__doc__ = ("Exports a VESDA detector's pipe runs as an ASPIRE project file (.aspire), ready to open and calculate in "
           "ASPIRE.\n\n"
           "Select the detectors (or their tags) first, or choose them when asked: Select from List (Fire Alarm "
           "Devices with a Panel # parameter and VEP, VES or VEU in the family or type name) or Select in Model. "
           "Every detector goes into one ASPIRE file. Then tick the pipe types to follow (as VESDA Pipe Lengths). Each run is a pipe (PORT #, the pipe type's number): its elbows "
           "become bends with their direction relative to the detector (F / B / L / R / U / D) and couplings become "
           "socket unions. Sampling families go by their Address Type in VESDA Tools - Config: In Pipe -> Hole, "
           "End Cap -> End Cap, Test Port -> Test Point, Barb / Capillary -> Capillary (at the point on the run the "
           "drop leaves from, in the drop's direction, 15' of tube; a barb and the capillary off it are one). Hole "
           "size comes from the end of the type name (INSERT 5/64\" = 5/64\"). Each item has its distance from the "
           "previous one, rounded up to the next 1/2\".\n\n"
           "A VP-ELB-45 elbow whose Angle isn't 90 degrees is a 45 degree bend; other elbows are 90 degree bends.\n\n"
           "Project = the Revit file name, Installer = Nexus, Date = today. General: Detector Name = Panel #; Detector Type = VEU / VEP / VEP-1 / VES from the detector's family or "
           "type name (asked if not found); End Cap Usage = Create a Balanced Design; NFPA-UL268 7th Edition limit = "
           "asked (VEWFD, EWFD, or Other for the rest of ASPIRE's list); Aspirator Speed = 80% of the type's maximum. Sampling Point Sensitivity: Alert, Action, Fire 1 and "
           "Fire 2 shown, safety factor 0%. ASPIRE recalculates flows, pressures and transport times when the file "
           "is opened.\n\n"
           "Not exported yet: branches off the main run.")

from pyrevit import revit, forms
import System

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_lengths as vpl        # picking and the pipe trace (lib/vesda_pipe_lengths.py)
import aspire_export as ax              # the ASPIRE file (lib/aspire_export.py)

TITLE = "Auto-Aspire"

doc = revit.doc
uidoc = revit.uidoc


def detector_type(device, label):
    try:
        t = doc.GetElement(device.GetTypeId())
        found = ax.match_detector_type(ec.type_name(t), device.Symbol.Family.Name)
    except Exception:
        found = None
    if found:
        return found
    return forms.CommandSwitchWindow.show(
        ax.DETECTOR_TYPES, message="%s: Detector Type of %s not found in its family or type name. Which is it?"
                                   % (TITLE, label))


def ul268_limit():
    """VEWFD, EWFD, or Other (the rest of ASPIRE's limits); None if cancelled."""
    labels = [label for label, _ in ax.UL268_MAIN] + [ax.UL268_OTHER_LABEL]
    picked = forms.CommandSwitchWindow.show(labels, message="%s: NFPA-UL268 7th Edition limit?" % TITLE)
    if picked == ax.UL268_OTHER_LABEL:
        return forms.CommandSwitchWindow.show(ax.UL268_OTHER, message="%s: NFPA-UL268 7th Edition limit:" % TITLE)
    return dict(ax.UL268_MAIN).get(picked) if picked else None


def main():
    devices = vpl.pick_detectors(doc, uidoc, TITLE, several=True)
    if not devices:
        return
    notes = []
    with_pipe = []
    for device in devices:
        label = ec.named_value(device, "Panel #") or "element %d" % ec.eid_int(device.Id)
        if vpl.run_starts(device):
            with_pipe.append(device)
        else:
            notes.append("%s: no pipe is connected to its pipe connectors, so it was left out." % label)
    if not with_pipe:
        ec.alert("No pipe is connected to the chosen detector%s." % ("" if len(devices) == 1 else "s"), title=TITLE)
        return
    allowed = vpl.choose_pipe_types(doc, with_pipe, TITLE)
    if not allowed:
        return
    types = []
    for device in with_pipe:
        label = ec.named_value(device, "Panel #") or "element %d" % ec.eid_int(device.Id)
        dtype = detector_type(device, label)
        if not dtype:
            return
        types.append(dtype)
    limit = ul268_limit()
    if not limit:
        return

    detectors, elements, unnamed = [], [], 0
    for device, dtype in zip(with_pipe, types):
        panel = ec.named_value(device, "Panel #")
        if not panel:
            unnamed += 1
            panel = "VESDA %d" % unnamed
            notes.append("A detector (element %d) has no Panel #, so its Detector Name is %s."
                         % (ec.eid_int(device.Id), panel))
        runs, traced = ax.runs_for_device(doc, device, allowed)
        elements += traced
        pipes = []
        for run in runs:
            items, length, holes, run_notes = ax.run_items(run.entries, run.port)
            notes += [u"%s %s" % (panel, n) for n in run_notes]
            if items:
                pipes.append((run.port, items, length, holes))
        if pipes:
            detectors.append(ax.Detector(panel, dtype, limit, pipes))
        else:
            notes.append("%s: no elbows, sample points or test ports on its runs of the ticked pipe types, so it "
                         "was left out." % panel)
    if not detectors:
        ec.alert("Nothing to export: no elbows, sample points or test ports were found on the chosen detectors' "
                 "runs of the ticked pipe types.", title=TITLE)
        return

    default = ("%s - %s" % (detectors[0].name, doc.Title)) if len(detectors) == 1 else doc.Title
    path = forms.save_file(file_ext="aspire", default_name=default, title="Save " + TITLE)
    if not path:
        return
    text = ax.project_xml(doc.Title, System.DateTime.Now.ToString("yyyy-MM-dd"), detectors)
    try:
        ax.write(path, text)
    except Exception as err:
        ec.alert("Couldn't save the file (is it open in ASPIRE?):\n%s" % err, title=TITLE)
        return

    vpl.select_with_tags(doc, uidoc, devices + elements)
    lines = ["Saved %d detector%s to:\n%s\n" % (len(detectors), "" if len(detectors) == 1 else "s", path)]
    for d in detectors:
        holes = sum(p[3] for p in d.runs)
        lines.append("%s (%s): %d pipe%s, %d sample hole%s, %s of pipe"
                     % (d.name, d.type, len(d.runs), "" if len(d.runs) == 1 else "s", holes,
                        "" if holes == 1 else "s", ax.aspire_length(sum(p[2] for p in d.runs))))
    if notes:
        lines += ["", "Check in ASPIRE:"] + ["- " + n for n in notes]
    ec.alert("\n".join(lines), title=TITLE)


main()
