# -*- coding: utf-8 -*-
# Sync Positions script - version v5
# v5 - views are moved 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v3 - the Center / Bottom Center / corner anchors use the view's model crop region, ignoring the annotation crop (lib/sheet_positions v6)
# v2 - a position that holds a view title spot also moves the titles there (lib/sheet_positions v4)
# v1 - new: move every view assigned to a saved position back onto it
__title__ = "Sync\nPositions v5"
__doc__ = ("Moves every view assigned to a saved position (with Save Position or Apply Position) back onto that "
           "position, across all sheets. Use it after a title block or a crop region changed, or after updating a "
           "position (and their titles onto its title spot, when it holds one). Tick which positions to sync; all are "
           "ticked to start with.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import Transaction

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)

TITLE = "Sync Positions"

doc = revit.doc


class Row(object):
    def __init__(self, name, text):
        self.name = name
        self.text = text


def main():
    data = sp.load(doc)
    counts = sp.assigned_count(doc, data)
    used = sorted([n for n, c in counts.items() if c], key=lambda n: n.lower())
    if not used:
        ec.alert("No views are assigned to a saved position in this project.", title=TITLE)
        return

    names = used
    if len(used) > 1:
        items = [forms.TemplateListItem(Row(n, sp.describe(n, data["positions"][n], counts[n])), checked=True,
                                        name_attr="text") for n in used]
        picked = ec.select_from_list(items, title="%s: positions to sync" % TITLE, multiselect=True,
                                           button_name="Sync", tool=TITLE)
        if not picked:
            return
        names = [r.name for r in picked]

    targets = sp.assigned_viewports(doc, data, names)
    failed = []

    def one(job):
        vp, name = job
        reason = sp.move_to(doc, vp, data["positions"][name])
        if reason:
            failed.append("%s: %s" % (sp.label(doc, vp), reason))

    # 10 views per transaction under a progress bar, one Undo; cancelling undoes it all
    done = ec.change_in_batches(doc, targets, one, TITLE, "moving view", size=10)
    if done.cancelled:
        return
    if not done.ok:
        ec.alert("Nothing was moved:\n%s" % done.error, title=TITLE)
        return
    msg = "Synced %d view(s) on %d position(s)." % (len(targets) - len(failed), len(names))
    if failed:
        msg += "\n\nCould not move:\n" + "\n".join(failed)
    ec.alert(msg, title=TITLE)


main()
