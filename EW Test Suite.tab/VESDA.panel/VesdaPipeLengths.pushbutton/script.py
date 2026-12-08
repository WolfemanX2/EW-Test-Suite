# -*- coding: utf-8 -*-
# VESDA Pipe Lengths script - version v2
# v2 - lengths round up to the next 1/2" (5/8" -> 1"); Length (ft) column replaces Length (in); Size column removed
# v1 - new: CSV of a detector's pipe runs in order of connection - each pipe's length (nearest 1/2") with the
#      fittings between the pipes, main run first then its branches, only the pipe types ticked
__title__ = "VESDA\nPipe Lengths v2"
__doc__ = ("Saves a CSV file of the pipe lengths of a VESDA detector's runs, in order of connection, with the name of "
           "every fitting (elbows, tees, sampling points, caps) between the pipes.\n\n"
           "Select the detector (a Fire Alarm Device) or its tag first, or pick it when asked; it is selected with its "
           "tags. Tick the pipe types to follow (the types joined to the detector are ticked already): a pipe of a "
           "type not ticked ends the run there, as does any equipment or device.\n\n"
           "Each pipe joined to the detector is a run. Where a run splits, it carries on along the side with the most "
           "pipe beyond the tee (section S0) to its end; each branch is listed after it as its own section (S1, S2 "
           "...) with the row it tees off from. Lengths are rounded up to the next 1/2\" (5/8\" becomes 1\"), and each run ends with a "
           "total row.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import FilteredElementCollector, ElementId
from Autodesk.Revit.DB.Plumbing import PipeType, FlexPipeType
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from System.Collections.Generic import List

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_lengths as vpl        # the trace and rows (lib/vesda_pipe_lengths.py)

TITLE = "VESDA Pipe Lengths"

doc = revit.doc
uidoc = revit.uidoc


def select(elements):
    """Select the elements with their nested families and every tag hosted to them in the active view."""
    try:
        uidoc.Selection.SetElementIds(List[ElementId](ec.with_tags(doc, elements, doc.ActiveView)))
    except Exception:
        pass


def pick_device():
    for i in uidoc.Selection.GetElementIds():
        dev = ec.resolve_device(doc.GetElement(i))
        if dev is not None:
            return dev
    try:
        ref = uidoc.Selection.PickObject(ObjectType.Element, ec.DeviceOrTagFilter(),
                                         "Pick the VESDA detector (or its tag)")
    except OperationCanceledException:
        return None
    return ec.resolve_device(doc.GetElement(ref))


class TypeChoice(object):
    def __init__(self, tid, t, flex):
        self.tid = tid
        self.name = ec.type_name(t) + ("  (flex)" if flex else "")


def choose_types(device):
    connected = vpl.connected_pipe_types(doc, device)
    choices = []
    for cls, flex in ((PipeType, False), (FlexPipeType, True)):
        for t in FilteredElementCollector(doc).OfClass(cls).ToElements():
            choices.append(TypeChoice(ec.eid_int(t.Id), t, flex))
    # the types this detector's runs use first, then the rest
    choices.sort(key=lambda c: (c.tid not in connected, c.name.lower()))
    items = [forms.TemplateListItem(c, checked=c.tid in connected, name_attr="name") for c in choices]
    picked = forms.SelectFromList.show(items, title="%s: pipe types to follow" % TITLE, multiselect=True,
                                       button_name="Next")
    return set(c.tid for c in picked) if picked else None


def main():
    device = pick_device()
    if device is None:
        return
    select([device])

    if not vpl.run_starts(device):
        ec.alert("No pipe is connected to this device's pipe connectors.", title=TITLE)
        return

    allowed = choose_types(device)
    if not allowed:
        return

    rows, runs, total = vpl.rows_for_device(doc, device, allowed)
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

    traced = [doc.GetElement(ec.element_id(r[-1])) for r in rows if r[-1] != u""]
    select([device] + [e for e in traced if e is not None])
    pipes = sum(1 for r in rows if r[4] in (vpl.PIPE, vpl.FLEX))
    fittings = sum(1 for r in rows if r[4] in (vpl.FITTING, vpl.ACCESSORY))
    ec.alert("Saved %d run%s: %d pipe%s, %d fitting%s, %s of pipe in all, to:\n%s"
             % (runs, "" if runs == 1 else "s", pipes, "" if pipes == 1 else "s", fittings,
                "" if fittings == 1 else "s", vpl.feet_inches(total), path), title=TITLE)


main()
