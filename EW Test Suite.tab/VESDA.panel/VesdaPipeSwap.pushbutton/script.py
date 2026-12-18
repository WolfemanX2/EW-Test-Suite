# -*- coding: utf-8 -*-
# VESDA Pipe Swap script - version v24
# v24 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: each step of the swap one batch per pipe run
# v23 - code audit: each fitting kind / size / type's replacement is worked out once per swap (Routing Preferences
#      were read for every fitting); shared ew_common.roll_back
# v22 - each step of the swap (pipe types, sizes, fittings, sampling points, ADDRESS, rejoining) runs 10 elements per
#      transaction under a progress bar, all one Undo; cancelling from the bar or choosing Undo rolls the whole swap
#      back
# v21 - optimization check: the 1/2" check only looks at pipe-type elements
# v20 - pipe ends within 1/2" (was 1") count as joined
# v19 - a fitting joined to the next pipe through a shared family nested in it is followed past it (the run used
#       to stop there); its direction is read through the nested part too
# v17 - shared families nested in other families are left out of the runs it swaps (they go with the family
#       they're nested in)
# v16 - code audit: 'Single run' / 'Multiple runs' renamed Select Single Instance / Select Multiple Instances,
#       as in the other tools
# v15 - pipe ADDRESS format '<Panel #>: PORT #' (e.g. VEP-1: PORT 2)
# v14 - pipe ADDRESS written '<Panel #> - PORT 1' (was '<Panel #>: PORT 1'), as VESDA Sampling Address writes it
# v13 - code audit: unused settings code removed from lib/vesda_pipe_swap; no change in use
# v12 - the 1" check also joins a fitting's open port to a pipe running into it (fittings as well as pipes)
# v11 - pipe ends within 1" of each other count as joined (pipes that look joined but aren't)
# v10 - Exclude from Swapping read by type as well as by family (VESDA Tools - Config v9)
# v9 - Multiple runs: select or preselect pipes on any number of runs, then choose Whole connected runs or Selected
#      only; picks and the result are highlighted with their tags
# v8 - fittings keep their family (Revit refuses another family with the error 'Changing the family for a MEP
#      fitting might cause unexpected results'): the new type is the Routing Preferences part in that family, else
#      the family's type named for the new pipe ('90° - Pipe 4' -> '90° - Pipe 1')
# v7 - fix: Revit's 'Changing the family for a MEP fitting might cause unexpected results' popup no longer shows
#      (ew_common v12 - the v6 filter was attached before the transaction started, so it never ran)
# v6 - sampling points at the end of flex pipes get their P# too (flex pipes never change); Revit's 'swapping MEP
#      fittings may cause unexpected results' warning is no longer shown - the tool checks every connection itself
# v4 - faster on long runs: one regenerate for all the pipes' new type (lib/vesda_pipe_swap.py v4)
# v3 - pipe ADDRESS written in full as '<Panel #>: PORT #' from the detector the run connects to ('ASD-##' if none)
# v2 - ADDRESS renumbered to the new pipe type's number: 'PORT #' on pipes, P# of 'P#:S#:H#' on sampling points
# v1 - new: swap a VESDA run's pipe type and its elbows / tees without touching the sampling point families
__title__ = "VESDA\nPipe Swap v24"
__doc__ = ("Changes the pipe type of a VESDA pipe run without breaking it, unlike Revit's Change Type. Pipes get "
           "the new type and keep their size; elbows, tees (and crosses, transitions, unions, caps) are swapped for "
           "the parts set in the new type's Routing Preferences, kept in place and connected. Fittings and "
           "accessories set to Exclude from Swapping in VESDA Tools - Config (the sampling points) are never "
           "changed, nor flex pipes or fittings out on them.\n\n"
           "Select Single Instance (one run): choose 'Whole connected run' (follows the pipe from what you pick; it stops at equipment such "
           "as the detector) or 'Selected only', then pick. Select Multiple Instances: select pipes (or their tags) on as many "
           "runs as you like, or preselect them before starting, then choose to swap every connected run or only "
           "the selected pipes. "
           "Afterwards every connection is checked; any that came apart are rejoined, or left selected and listed.\n\n"
           "ADDRESS is renumbered to the new type's number (the last number in its name, e.g. 'VESDA Pipe 1' = 1): "
           "swapped pipes are set to '<Panel #>: PORT 1', Panel # taken from the detector (Fire Alarm Device) the run "
           "connects to, or 'ASD-##: PORT 1' if it has none; sampling points on a swapped pipe, including those at the end of a flex pipe off a tee, "
           "'P4:S0:H3' become 'P1:S0:H3' (S# and H# are not changed).")

from pyrevit import revit, forms
from Autodesk.Revit.DB import FilteredElementCollector, TransactionGroup, ElementId
from Autodesk.Revit.DB.Plumbing import PipeType
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List

import ew_common as ec              # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps       # the swap (lib/vesda_pipe_swap.py)

TITLE = "VESDA Pipe Swap"
WHOLE_RUN = "Whole connected run"
WHOLE_RUNS = "Whole connected runs"
SELECTED_ONLY = "Selected only"
SINGLE = ec.SELECT_SINGLE         # "Select Single Instance": one run
MULTI = ec.SELECT_MULTIPLE        # "Select Multiple Instances": pipes on any number of runs
CONTINUE = "Continue (no sampling points protected)"
CANCEL = "Cancel"
KEEP = "Keep the swap (problem elements stay selected)"
UNDO = "Undo the swap"

doc = revit.doc
uidoc = revit.uidoc


class _Undo(Exception):
    pass


def _type_name(t):
    return ec.type_name(t)


def picked_now():
    """The current selection, with tags turned into the pipes / fittings they're hosted to."""
    out = []
    for i in uidoc.Selection.GetElementIds():
        el = ec.resolve_pick(doc.GetElement(i), vps.is_run_part)
        if el is not None:
            out.append(el)
    return out


def highlight(elements):
    """Select the elements together with their tags so they show highlighted."""
    elements = [e for e in elements if e is not None]
    if not elements:
        return
    try:
        ids = ec.with_tags(doc, elements, doc.ActiveView)
    except Exception:
        ids = [e.Id for e in elements]
    uidoc.Selection.SetElementIds(List[ElementId](ids))


def ask_multi_picks():
    """Pick pipes (or fittings, or their tags) on any number of runs."""
    refs = ec.pick_or_cancel(lambda: uidoc.Selection.PickObjects(ObjectType.Element, ec.PickFilter(vps.is_run_part),
                                                   "Pick pipes (or their tags) on each run to swap, then Finish"), TITLE)
    if refs is None:
        return []
    return [ec.resolve_pick(doc.GetElement(r), vps.is_run_part) for r in refs]


def ask_picks(follow_run):
    flt = ec.PickFilter(vps.is_run_part)
    try:
        if follow_run:
            ref = uidoc.Selection.PickObject(ObjectType.Element, flt, "Pick a pipe or fitting (or its tag) in the run")
            return [ec.resolve_pick(doc.GetElement(ref), vps.is_run_part)]
        refs = uidoc.Selection.PickObjects(ObjectType.Element, flt,
                                           "Pick the pipes and fittings (or their tags), then Finish")
        return [ec.resolve_pick(doc.GetElement(r), vps.is_run_part) for r in refs]
    except OperationCanceledException:
        return []


def main():
    sampling_lower = vps.excluded_selection()     # by type, else by family
    if not len(sampling_lower):
        answer = ec.choose(
            [CONTINUE, CANCEL], tool=TITLE,
            message="No sampling point families are set yet. Set them in Tool Configs > VESDA Tools - Config so "
                    "they're left alone.")
        if answer != CONTINUE:
            return

    pipe_types = sorted(FilteredElementCollector(doc).OfClass(PipeType).ToElements(), key=_type_name)
    if not pipe_types:
        ec.alert("There are no pipe types in this project.", title=TITLE)
        return

    # Preselected pipes go straight to the multiple-runs choice; otherwise ask single or multiple runs.
    starts = [s for s in picked_now() if s is not None]
    if starts:
        mode = MULTI
    else:
        mode = ec.choose([SINGLE, MULTI], message="%s: swap one run, or several?" % TITLE, tool=TITLE)
        if not mode:
            return
    if mode == MULTI:
        if not starts:
            starts = [s for s in ask_multi_picks() if s is not None]
            if not starts:
                return
        highlight(starts)
        scope = ec.choose(
            [WHOLE_RUNS, SELECTED_ONLY],
            message="%d selected. Swap every run they're on, or only the selected pipes?" % len(starts), tool=TITLE)
        if not scope:
            return
        follow_run = scope == WHOLE_RUNS
    else:
        scope = ec.choose([WHOLE_RUN, SELECTED_ONLY], message="What should be swapped?", tool=TITLE)
        if not scope:
            return
        follow_run = scope == WHOLE_RUN
        starts = [s for s in ask_picks(follow_run) if s is not None]
        if not starts:
            return

    elements = vps.collect_run(starts, follow_run)
    pipes = [e for e in elements if vps.is_pipe(e)]

    # Which of the current pipe types to swap (asked only when the run has more than one).
    current = {}
    for p in pipes:
        t = doc.GetElement(p.GetTypeId())
        key = ec.eid_int(p.GetTypeId())
        current.setdefault(key, [t, 0])[1] += 1
    swap_ids = set(current)
    if len(current) > 1:
        class Choice(object):
            def __init__(self, tid, t, n):
                self.tid, self.name = tid, "%s  (%d pipe%s)" % (_type_name(t), n, "" if n == 1 else "s")
        choices = sorted([Choice(k, v[0], v[1]) for k, v in current.items()], key=lambda c: c.name)
        items = [forms.TemplateListItem(c, checked=True, name_attr="name") for c in choices]
        picked = ec.select_from_list(items, title="%s: pipe types to change" % TITLE, multiselect=True,
                                           button_name="Next", tool=TITLE)
        if not picked:
            return
        swap_ids = set(c.tid for c in picked)

    names = [_type_name(t) for t in pipe_types]
    target_name = ec.choose(names, message="Swap to which pipe type?", tool=TITLE)
    if not target_name:
        return
    target = pipe_types[names.index(target_name)]

    plan = vps.Plan(elements, swap_ids, sampling_lower, picked_fittings_only=not follow_run)
    if not plan.pipes and not plan.fittings:
        ec.alert("Nothing to swap: no pipes of the chosen types or fittings were found.", title=TITLE)
        return

    warned = [False]

    def run(items, fn, label):
        """Each step of the swap: one batch per pipe run under a progress bar (inside the group below); a run with
        over 300 elements is done in parts (warned about once)."""
        groups = ec.group_by(items, plan.run_label)
        big = any(len(g) > ec.GROUP_LIMIT for _n, g in groups)
        done = ec.change_in_groups(doc, groups, fn, TITLE, label, quiet=vps.quiet_warning,
                                   warn=big and not warned[0])
        warned[0] = warned[0] or big
        if done.cancelled:
            raise ec.ToolCancelled()
        if not done.ok:
            raise _Undo("Nothing was swapped: %s" % done.error)

    group = TransactionGroup(doc, TITLE)        # the whole swap is one Undo; Undo / cancel rolls it all back
    group.Start()
    try:
        plan.apply(doc, target, run)
        if plan.sampling_changed:
            raise _Undo("Revit changed or removed %d sampling point(s), so nothing was swapped."
                        % len(plan.sampling_changed))
        if plan.broken or plan.size_problems:
            answer = ec.choose([KEEP, UNDO], message=plan.summary(target_name), tool=TITLE)
            if answer != KEEP:
                raise _Undo("The swap was undone.")
        group.Assimilate()
    except ec.ToolCancelled:
        ec.roll_back(group)
        return
    except Exception as ex:                     # _Undo, or anything unexpected: nothing is kept
        ec.roll_back(group)
        ec.alert("%s" % ex, title=TITLE)
        return

    problems = plan.problem_elements()
    show = problems or plan.changed_elements()
    if show:
        highlight(show)
    if not (plan.broken or plan.size_problems):
        ec.alert(plan.summary(target_name), title=TITLE)


main()
