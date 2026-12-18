# -*- coding: utf-8 -*-
# Auto-Aspire script - version v29
# v29 - detectors are read one at a time under the progress bar (was 5) - each detector's trace is heavy
# v28 - optimization check: each element's neighbours and ports remembered within a batch; the 1/2" check only
#       looks at pipe-type elements
# v27 - large selections: detectors are read 5 at a time under a progress bar (pipe types, fitting check, export),
#       memory let go between batches, so Revit doesn't white-screen; Cancel on the bar asks first
# v26 - sampling points are no longer dropped when a copied branch repeats an earlier branch's ADDRESS values
#       (the branch used to end at its elbow); repeats are listed under Check in ASPIRE; pipe ends within 1/2"
#       (was 1") count as joined
# v25 - a fitting joined to the next pipe through a shared family nested in it is followed past it (the run used
#       to stop there); its direction is read through the nested part too
# v24 - an elbow's angle is measured between the pipes going into and out of it in the model (its Angle parameter
#       only when that can't be measured); within 5 degrees of 90 / 45
# v23 - an elbow counts as Bend 90 / 45 only within 5 degrees of 90 / 45 (93 -> 90); other angles are left out
#       and listed under Check in ASPIRE
# v22 - the exhaust pipe (off the connector on the bottom of the detector) is no longer a run: its total length,
#       rounded up to the inch, is the detector's Exhaust Length
# v21 - cancel check reads "Cancel <tool>?" (Yes, Cancel / No, Continue); Esc while picking detectors asks too
# v19 - a Barb and its Capillary take the hole size from the Capillary's type name (the Barb's only when the
#       Capillary's has none)
# v18 - Branch and Tee options gone: every tee set to Branch / Tee is read from the model (Branch where the
#       run goes straight through, else Tee)
# v17 - shared families nested in other families are left out of the runs (not asked about or exported); a
#       pipe joined to one counts as joined to the family it's nested in
# v16 - Remember Choice starts ticked when asked about a fitting type with no Aspire Fitting Type
# v15 - code audit: asks Select Single Instance / Select Multiple Instances first (skipped when detectors are
#       selected already); each element's pipe links read once for the whole run; Branch / Tee option
# v14 - a fitting type on the runs with no Aspire Fitting Type is shown (the view zoomed to one) and asked for;
#       Remember Choice saves it on the type; Elbow (45 / 90 from its Angle parameter) and N/A (left out)
# v13 - by Aspire Fitting Type (VESDA Tools - Config v12): Sampling Hole -> Hole, Test Point -> Test Point; a family
#       set to Socket Union, Elbow 90 / 45, Branch or Tee exports as that (blank: read from the model)
# v12 - code audit: the trace asks Revit about each element once (faster on big runs); no change in use
# v11 - the 1" check also joins a fitting's open port to a pipe running into it; a detector's pipes go in PORT #
#       order, and the summary notes when ASPIRE will number them differently (model pipes 2, 3, 4 -> ASPIRE 1, 2, 3)
# v10 - pipe ends within 1" of each other count as joined; a branch with nothing joined on one side is reported
#       (and selected) before the export, which goes on only if you choose
# v9 - Bend 45 or 90 from the elbow's Angle (whichever it is closer to), not its family name
# v8 - branches and tees as ASPIRE Branch / Tee sections; detection criteria (VEWFD, EWFD, Other: High / Low Sens)
#      set the limit too, asked once for all detectors or per detector; only Union fittings are Socket Unions; bare
#      ends become Test Points; two-letter directions
# v7 - exports by Address Type (In Pipe -> Hole, End Cap -> End Cap, Test Port -> Test Point (a run ending in a bare pipe ends in a Test Point too), Barb / Capillary ->
#      Capillary, 15' tube); Coupling fittings -> Socket Union
# v6 - several detectors in one ASPIRE file; detectors chosen by Select from List (Panel # and VEP / VES / VEU in the
#      name) or Select in Model
# v5 - NFPA-UL268 limit: VEWFD, EWFD or Other (Other lists the rest of ASPIRE's limits)
# v4 - VEWFD / EWFD written as ASPIRE's own text (UL7_NFPA 76 - VEWFD / EWFD)
# v3 - VEWFD and EWFD in the NFPA-UL268 7th Edition limit choices
# v2 - hole size from the end of the type name; VP-ELB-45 with an Angle other than 90 = Bend 45; Project = the Revit
#      file name, Installer = Nexus
# v1 - new: exports a VESDA detector's pipe runs straight to an ASPIRE project file (.aspire)
__title__ = "Auto-Aspire v29"
__doc__ = ("Exports a VESDA detector's pipe runs as an ASPIRE project file (.aspire), ready to open and calculate in "
           "ASPIRE.\n\n"
           "Select the detectors (or their tags) first, or choose them when asked: Select from List (Fire Alarm "
           "Devices with a Panel # parameter and VEP, VES or VEU in the family or type name) or Select in Model. "
           "Every detector goes into one ASPIRE file. Then tick the pipe types to follow (as VESDA Pipe Lengths). Each run is a pipe (PORT #, the pipe type's number): its elbows "
           "become bends with their direction relative to the detector (F / B / L / R / U / D, or two of them such "
           "as BL), Union fittings become socket unions, a tee the run goes straight through becomes a Branch and a "
           "tee fed through its side a Tee, each side in its own section. Fittings go by their Aspire Fitting Type in VESDA Tools - Config: Sampling Hole -> Hole, "
           "End Cap -> End Cap, Test Point -> Test Point, Elbow -> Bend (45 or 90 from its Angle parameter), "
           "Socket Union -> Union, Branch / Tee -> Branch where the run goes straight through, else Tee, "
           "N/A -> left out. A fitting type with none set yet is shown "
           "(the view zoomed to one) and asked for; Remember Choice (ticked to start with) saves it on the type, Barb / Capillary -> Capillary (at the point on the run the "
           "drop leaves from, in the drop's direction, 15' of tube; a barb and the capillary off it are one). Hole "
           "size comes from the end of the type name (INSERT 5/64\" = 5/64\"). Each item has its distance from the "
           "previous one, rounded up to the next 1/2\".\n\n"
           "An elbow is a 45 or a 90 degree bend, whichever its Angle parameter is closer to (an elbow with no Angle: "
           "45 if its family is VP-ELB-45).\n\n"
           "Project = the Revit file name, Installer = Nexus, Date = today. General: Detector Name = Panel #; Detector Type = VEU / VEP / VEP-1 / VES from the detector's family or "
           "type name (asked if not found); End Cap Usage = Create a Balanced Design; detection criteria = "
           "asked (VEWFD, EWFD, or Other: High / Low Sens below / above 300fpm), which sets the NFPA-UL268 limit, "
           "target and thresholds too; with several detectors you choose whether they all use the same criteria; Aspirator Speed = 80% of the type's maximum. Sampling Point Sensitivity: Alert, Action, Fire 1 and "
           "Fire 2 shown, safety factor 0%. ASPIRE recalculates flows, pressures and transport times when the file "
           "is opened." "\n\n"
           "Pipe ends within 1/2\" of each other count as joined (a pipe that looks joined but isn't). A branch "
           "fitting with nothing joined on one side is listed and selected before the export, which goes on only if "
           "you choose. ASPIRE numbers a detector's pipes from 1 (model pipes 2, 3, 4 show as 1, 2, 3); the summary "
           "notes it." "\n\n"
           "Exhaust: pipe off the connector on the bottom of the detector isn't a sampling run; its total length "
           "(rounded up to the inch) is the detector's Exhaust Length." "\n\n"
           "Many detectors: they're read 5 at a time under a progress bar (Cancel asks first).")

from pyrevit import revit, forms
import System
import math

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_lengths as vpl        # picking and the pipe trace (lib/vesda_pipe_lengths.py)
import aspire_export as ax              # the ASPIRE file (lib/aspire_export.py)
import conduit_trace as ct              # link_cache: each element's pipe links read once (lib/conduit_trace.py)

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
    return ec.choose(
        ax.DETECTOR_TYPES, tool=TITLE, message="%s: Detector Type of %s not found in its family or type name. Which is it?"
                                   % (TITLE, label))


def choose_criteria(label=None):
    """VEWFD, EWFD, or Other (High / Low Sens below / above 300fpm): the criteria's label, None if cancelled."""
    about = (" for %s" % label) if label else ""
    picked = ec.choose(ax.CRITERIA_MAIN + [ax.CRITERIA_OTHER_LABEL], tool=TITLE,
                                            message="%s: detection criteria%s?" % (TITLE, about))
    if picked == ax.CRITERIA_OTHER_LABEL:
        return ec.choose([c.label for c in ax.CRITERIA if c.label not in ax.CRITERIA_MAIN], tool=TITLE,
                                              message="%s: detection criteria%s:" % (TITLE, about))
    return picked


def criteria_for(labels):
    """{label: criteria label} - asked once when all detectors share it (asked first when there are several),
    else for each; None if cancelled."""
    same = True
    if len(labels) > 1:
        same = ec.alert("Use the same detection criteria for all %d detectors?" % len(labels), title=TITLE,
                        yes=True, no=True)
    if same:
        picked = choose_criteria()
        return dict((l, picked) for l in labels) if picked else None
    out = {}
    for l in labels:
        picked = choose_criteria(l)
        if not picked:
            return None
        out[l] = picked
    return out


def main():
    devices = vpl.pick_detectors(doc, uidoc, TITLE, several=None)    # asks Select Single / Multiple Instances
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
    aspire_types, remembered, problems = vpl.ask_undefined(doc, uidoc, with_pipe, allowed, TITLE)
    if aspire_types is None:
        return
    notes += problems
    types, labels = [], []
    for device in with_pipe:
        label = ec.named_value(device, "Panel #") or "element %d" % ec.eid_int(device.Id)
        dtype = detector_type(device, label)
        if not dtype:
            return
        types.append(dtype)
        labels.append(label)
    chosen = criteria_for(labels)
    if not chosen:
        return

    jobs, unnamed = [], 0
    for device, dtype, label in zip(with_pipe, types, labels):
        panel = ec.named_value(device, "Panel #")
        if not panel:
            unnamed += 1
            panel = "VESDA %d" % unnamed
            notes.append("A detector (element %d) has no Panel #, so its Detector Name is %s."
                         % (ec.eid_int(device.Id), panel))
        jobs.append((device, dtype, label, panel))

    def export_one(job):
        """One detector's runs -> (Detector or None, traced element ids, open branches, notes)."""
        device, dtype, label, panel = job
        runs, traced = ax.runs_for_device(doc, device, allowed, aspire_types)
        pipes, branches, said = [], [], []
        for run in runs:
            branches += [(panel, run.port, b.Id) for b in run.open_branches]
            items, length, holes, run_notes = ax.pipe_sections(run.entries, run.port)
            said += [u"%s %s" % (panel, n) for n in run_notes + run.notes]
            if items:
                pipes.append((run.port, items, length, holes))
        if not pipes:
            said.append("%s: no elbows, sample points or test ports on its runs of the ticked pipe types, so it "
                        "was left out." % panel)
            return None, [e.Id for e in traced], branches, said
        pipes.sort(key=lambda r: (0, int(r[0])) if (u"%s" % r[0]).isdigit() else (1, u"%s" % r[0]))
        moved = ax.aspire_pipe_numbers([r[0] for r in pipes])
        if moved:
            said.append(u"%s: ASPIRE numbers its pipes from 1, so %s (each keeps its PORT # name)."
                        % (panel, u", ".join(u"model pipe %s is ASPIRE pipe %d" % m for m in moved)))
        exhaust = vpl.exhaust_length(device)          # feet off the bottom connector, or None
        exhaust_in = int(math.ceil(exhaust * 12.0 - 1e-6)) if exhaust else 0   # rounded up to the inch
        return ax.Detector(panel, dtype, chosen[label], pipes, exhaust_in), [e.Id for e in traced], branches, said

    # one detector at a time under a progress bar (heavy); each detector's model reads are let go before the next
    done = ec.run_in_batches(jobs, export_one, TITLE, "reading detector", size=vpl.DETECTOR_BATCH,
                             cache=ct.link_cache)
    if done is None:
        return
    detectors, element_ids, open_branches = [], [], []
    for detector, ids, branches, said in done:
        if detector is not None:
            detectors.append(detector)
        element_ids += ids
        open_branches += [(p, port, doc.GetElement(i)) for p, port, i in branches]
        notes += said
    elements = [e for e in (doc.GetElement(i) for i in element_ids) if e is not None]
    if not detectors:
        ec.alert("Nothing to export: no elbows, sample points or test ports were found on the chosen detectors' "
                 "runs of the ticked pipe types.", title=TITLE)
        return

    if open_branches:
        vpl.select_with_tags(doc, uidoc, [b for _, _, b in open_branches])
        listed = ["%s PORT %s: %s (element %d)" % (p, port, vpl.element_name(doc, b), ec.eid_int(b.Id))
                  for p, port, b in open_branches[:15]]
        more = len(open_branches) - len(listed)
        go = ec.alert("%d branch fitting%s with nothing joined on one side (not even within 1/2\"), so that side "
                      "isn't in the export. They're selected in the model:\n\n%s%s"
                      % (len(open_branches), "" if len(open_branches) == 1 else "s", "\n".join(listed),
                         ("\n... and %d more" % more) if more > 0 else ""),
                      sub_msg="Continue the export anyway?", title=TITLE, yes=True, no=True)
        if not go:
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
        lines.append("%s (%s, %s): %d pipe%s, %d sample point%s, %s of pipe"
                     % (d.name, d.type, d.criteria.label, len(d.runs), "" if len(d.runs) == 1 else "s", holes,
                        "" if holes == 1 else "s", ax.aspire_length(sum(p[2] for p in d.runs)))
                     + (", exhaust %s" % ax.aspire_length(d.exhaust) if d.exhaust else ""))
    if remembered:
        lines += ["", "Remembered in VESDA Tools - Config: " + "; ".join(remembered)]
    if notes:
        lines += ["", "Check in ASPIRE:"] + ["- " + n for n in notes]
    ec.alert("\n".join(lines), title=TITLE)


main()        # model reads are cached per batch of detectors (ec.run_in_batches), not for the whole run
