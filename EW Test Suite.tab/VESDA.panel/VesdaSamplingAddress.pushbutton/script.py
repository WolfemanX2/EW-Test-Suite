# -*- coding: utf-8 -*-
# VESDA Sampling Address script - version v28
# v28 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: ADDRESS written and tags placed one batch per detector
# v27 - detectors are read one at a time (was 5); ADDRESS is written 10 elements per transaction under a progress bar
#      (one Undo), cancelling undoes it; tagging 10 per transaction
# v26 - optimization check: addresses are worked out 5 detectors at a time under a progress bar (memory let go
#       between batches); the 1/2" check only looks at pipe-type elements
# v25 - reading pipe types and checking fitting types go 5 detectors at a time under a progress bar
# v24 - pipe ends within 1/2" (was 1") count as joined
# v23 - a fitting joined to the next pipe through a shared family nested in it is followed past it (the run used
#       to stop there); its direction is read through the nested part too
# v22 - cancel check reads "Cancel <tool>?" (Yes, Cancel / No, Continue); Esc while picking detectors asks too
# v20 - a Barb with a Capillary off it (and the Capillary) get the :size from the Capillary's type name
# v19 - shared families nested in other families are left out of the runs (not asked about, addressed or
#       tagged); a pipe joined to one counts as joined to the family it's nested in
# v18 - Remember Choice starts ticked when asked about a fitting type with no Aspire Fitting Type
# v17 - code audit: Select Single Instance / Select Multiple Instances (as the other tools; skipped when
#       detectors are selected already); each element's pipe links read once for the whole run
# v16 - a fitting type on the runs with no Aspire Fitting Type is shown (the view zoomed to one) and asked for;
#       Remember Choice saves it on the type in VESDA Tools - Config; closing the question stops the tool
# v15 - pipe ADDRESS format '<Panel #>: PORT #' (e.g. VEP-1: PORT 2)
# v14 - also fills the pipes' ADDRESS as '<Panel #> - PORT #' (PORT # = the pipe type's number, as the other VESDA
#       tools read it); tagging only Sampling Holes, Capillaries, End Caps and Test Points (not Barbs)
# v13 - sampling points by Aspire Fitting Type (VESDA Tools - Config v12): Sampling Hole, Capillary, Barb, End Cap -
#       P#:S#:H#; Test Point - P#:S#:TP; the other Aspire Fitting Types aren't addressed
# v12 - code audit: the trace asks Revit about each element once (faster on big runs); no change in use
# v11 - the 1" check also joins a fitting's open port to a pipe running into it (fittings as well as pipes)
# v10 - pipe ends within 1" of each other count as joined (pipes that look joined but aren't)
# v9 - a hole whose size isn't the Standard Hole Size (VESDA Tools - Config) is addressed P#:S#:H#:size
# v8 - asks first whether to address one detector or several; several are addressed together (one Undo, one tag
#      question)
# v7 - Address Types by type as well as by family (VESDA Tools - Config v9)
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
__title__ = "VESDA\nSampling Address v28"
__doc__ = ("Fills the ADDRESS parameter of the sampling points on a VESDA detector's pipe runs as P#:S#:H#. Only "
           "families with a sampling Aspire Fitting Type in Tool Configs > VESDA Tools - Config are changed "
           "(Sampling Hole, Capillary, Barb, End Cap: P#:S#:H#; Test Point: P#:S#:TP).\n\n"
           "P# - the pipe number, read the way VESDA Pipe Swap reads it: the last number in the pipe type's name "
           "('VESDA Pipe 1' = 1), from the pipe the sampling point is on.\n"
           "S# - the section: S0 is the main run, carrying on along the side of each tee with the most pipe; each "
           "branch teed off it is the next section (S1, S2 ...), then branches off a branch. A flex drop to a "
           "sampling point stays in the section it tees off.\n"
           "H# - the hole: counts the sampling points of each section in order of connection from the detector, "
           "starting again at H1 on each section.\n"
           "A hole whose size (the end of its type name, e.g. INSERT 1/8\") isn't the Standard Hole Size set in "
           "VESDA Tools - Config gets its size added: P#:S#:H#:1/8\".\n"
           "Test Points get P#:S#:TP instead, and aren't counted as holes. A Capillary joined by flex pipe to an "
           "addressed point on the run (e.g. its Barb) copies that address; otherwise it gets its own H#.\n"
           "A sampling point at the end of a flex pipe from a sampling point on the run (e.g. a ceiling insert off a "
           "sampling tee) gets the same ADDRESS as that one and isn't counted as a hole of its own.\n\n"
           "First choose Select Single Instance or Select Multiple Instances (skipped when detectors are selected "
           "already). "
           "Select the detector (a Fire Alarm Device) or its tag first, or choose it when asked (Select from List: "
           "detectors with a Panel # parameter and VEP, VES or VEU in the family or type name; or Select in Model), then tick the pipe "
           "types to follow. Sections and holes are numbered the same way VESDA Pipe Lengths lists them.\n\n"
           "Pipes: each rigid pipe on the runs gets ADDRESS '<Panel #>: PORT #' (e.g. VEP-1: PORT 2), PORT # being "
           "the pipe type's number as above (ASD-## when the detector has no Panel #).\n\n"
           "Tagging: afterwards the tool asks whether to tag the addressed Sampling Holes, Capillaries, End Caps and "
           "Test Points (not Barbs) in the active view with "
           "the Pipe Fitting / Pipe Accessory tag set in VESDA Tools - Config (if none is set you choose one, and it "
           "is saved there). Sampling points that already have that tag in the view are skipped." "\n\n"
           "A fitting type on the runs with no Aspire Fitting Type yet is shown (the view zoomed to one) and you're "
           "asked what it is; Remember Choice (ticked to start with) saves the answer on the type in VESDA Tools - Config.")

from pyrevit import revit

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps           # Sampling Point families, ADDRESS (lib/vesda_pipe_swap.py)
import vesda_pipe_lengths as vpl        # the trace, picking and address order (lib/vesda_pipe_lengths.py)
import device_tags as dt                # tagging after addressing (lib/device_tags.py)
import conduit_trace as ct              # link_cache: each element's pipe links read once (lib/conduit_trace.py)

TITLE = "VESDA Sampling Address"

doc = revit.doc
uidoc = revit.uidoc


def main():
    devices = vpl.pick_detectors(doc, uidoc, TITLE, several=None)    # asks Select Single / Multiple Instances
    if not devices:
        return
    with_pipe = [d for d in devices if vpl.run_starts(d)]
    if not with_pipe:
        ec.alert("No pipe is connected to the chosen detector%s' pipe connectors."
                 % ("" if len(devices) == 1 else "s"), title=TITLE)
        return
    skipped_devices = len(devices) - len(with_pipe)

    allowed = vpl.choose_pipe_types(doc, with_pipe, TITLE)
    if not allowed:
        return

    types, remembered, problems = vpl.ask_undefined(doc, uidoc, with_pipe, allowed, TITLE)
    if types is None:
        return

    # one detector at a time under a progress bar (heavy); each detector's model reads are let go before the next
    done = ec.run_in_batches(with_pipe, lambda device: (vpl.address_plan(doc, device, allowed, types),
                                                        vpl.pipe_addresses(doc, device, allowed)),
                             TITLE, "reading detector", size=vpl.DETECTOR_BATCH, cache=ct.link_cache)
    if done is None:
        return
    plan, pipes, groups, detector_of = [], [], [], {}
    for device, (points, piped_here) in zip(with_pipe, done):
        plan += points
        pipes += piped_here
        name = ec.named_value(device, "Panel #") or "element %d" % ec.eid_int(device.Id)
        groups.append((name, [("point", el, address) for _run, el, address in points] +
                       [("pipe", el, address) for el, address in piped_here]))
        for _run, el, _address in points:
            detector_of[ec.eid_int(el.Id)] = name
    if not plan:
        ec.alert("No sampling points (families with a sampling Aspire Fitting Type) were found on the chosen detector%s' runs "
                 "of the ticked pipe types." % ("" if len(with_pipe) == 1 else "s"), title=TITLE)
        return

    result = {"changed": [], "same": [], "skipped": [], "no_port": []}
    piped = {"changed": [], "same": [], "skipped": [], "no_port": []}

    # ADDRESS written one batch per detector (its sampling points and pipes) under a progress bar - one Undo;
    # a detector with over 300 is done in parts after a warning; cancel undoes it all
    def write(job):
        what, el, address = job
        into = result if what == "point" else piped
        return (into, el, "no_port" if address is None else vps.set_address(el, address))

    done = ec.change_in_groups(doc, groups, write, TITLE, "writing ADDRESS")
    if done.cancelled:
        return
    if not done.ok:
        ec.alert(done.error, title=TITLE)
        return
    for into, el, what in done.results:
        into[what].append(el)

    vpl.select_with_tags(doc, uidoc, with_pipe + [el for _, el, _ in plan])
    lines = ["%d sampling point%s on %d detector%s:" % (len(plan), "" if len(plan) == 1 else "s",
                                                       len(with_pipe), "" if len(with_pipe) == 1 else "s"),
             "  %d ADDRESS updated" % len(result["changed"]),
             "  %d already correct" % len(result["same"])]
    if result["skipped"]:
        lines.append("  %d with no ADDRESS parameter (or read-only): %s"
                     % (len(result["skipped"]), ", ".join(str(ec.eid_int(e.Id)) for e in result["skipped"][:20])))
    if result["no_port"]:
        lines.append("  %d not changed - no number in the pipe type's name for P#: %s"
                     % (len(result["no_port"]), ", ".join(str(ec.eid_int(e.Id)) for e in result["no_port"][:20])))
    if pipes:
        lines.append("%d pipe%s (<Panel #>: PORT #): %d ADDRESS updated, %d already correct"
                     % (len(pipes), "" if len(pipes) == 1 else "s", len(piped["changed"]), len(piped["same"])))
        if piped["skipped"]:
            lines.append("  %d with no ADDRESS parameter (or read-only)" % len(piped["skipped"]))
        if piped["no_port"]:
            lines.append("  %d not changed - no number in the pipe type's name: %s"
                         % (len(piped["no_port"]), ", ".join(str(ec.eid_int(e.Id)) for e in piped["no_port"][:20])))
    if remembered:
        lines.append("Remembered in VESDA Tools - Config: " + "; ".join(remembered))
    lines += problems
    if skipped_devices:
        lines.append("  %d detector%s left out - no pipe connected" % (skipped_devices,
                                                                     "" if skipped_devices == 1 else "s"))
    ec.alert("\n".join(lines), title=TITLE)

    addressed = [el for _, el, address in plan if address is not None and el not in result["skipped"]
                 and types.addressed(el) in vps.TAGGED]          # not Barbs
    dt.offer(doc, uidoc, addressed, vps.sampling_tags(), TITLE, "VESDA Tools - Config", save_label=vps.save_tag,
             group_of=lambda el: detector_of.get(ec.eid_int(el.Id), "detector"))      # one batch per detector


main()        # model reads are cached per batch of detectors (ec.run_in_batches), not for the whole run
