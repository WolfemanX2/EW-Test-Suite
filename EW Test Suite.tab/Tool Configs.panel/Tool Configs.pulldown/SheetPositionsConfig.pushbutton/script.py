# -*- coding: utf-8 -*-
# Sheet Positions - Config script - version v7
# v7 - close with unsaved changes asks "Save Changes to Sheet Positions - Config?" (Yes / No / Cancel); the "move
#       now?" question after Save no longer asks to cancel the tool
# v6 - Save / Save and Close / Close buttons; closing with unsaved changes asks Save and Close / Close Without Saving / Keep Editing
# v4 - fix: the window failed to open with "No module named Data" (lib/sheet_positions_editor v3)
# v3 - Title Horizontal / Title Vertical columns: the view title spot a position holds (blank = none)
# v2 - all positions in one editable table: Name, Assigned Views, Horizontal Offset, Vertical Offset (and Anchor);
#      Delete Selected and Unassign Selected Views; offers to move the views of positions whose offsets changed
# v1 - new: list, rename and delete saved sheet positions; unassign selected views
__title__ = "Sheet Positions - Config v7"
__doc__ = ("Every position saved with Save Position in this project, in a table: Name, Assigned Views, Horizontal "
           "Offset, Vertical Offset, Title Horizontal, Title Vertical and Anchor. Type over a name or an offset to "
           "change it (offsets are in the "
           "project's length units, measured on the sheet from the title block to the anchor; the title values are where "
           "the view title goes, blank when the position doesn't move it). Delete Selected "
           "removes positions; Unassign Selected Views stops Sync Positions moving the viewports selected in Revit "
           "before opening (they stay where they are). After saving, views on a position whose offsets changed can "
           "be moved to it straight away.")

from pyrevit import revit, forms
from Autodesk.Revit.DB import Transaction

import ew_common as ec              # shared helpers (lib/ew_common.py)
import sheet_positions as sp        # saved positions (lib/sheet_positions.py)
import sheet_positions_editor as spe    # the table window (lib/sheet_positions_editor.py)

TITLE = "Sheet Positions - Config"
MOVE_NOW = "Move them now"
LATER = "Not now (Sync Positions moves them later)"

doc = revit.doc
uidoc = revit.uidoc


def main():
    data = sp.load(doc)
    if not data["positions"]:
        ec.alert("No positions are saved in this project yet. Use Save Position on a view first.", title=TITLE)
        return
    selected, _ = sp.viewports_from_selection(doc, uidoc)
    spe.edit(doc, data, [vp.UniqueId for vp in selected], save)      # Save / Save and Close write through save()


def save(new, moved):
    """Save the edited positions (offering to move the views using a moved one). True when saved."""
    targets = sp.assigned_viewports(doc, new, moved) if moved else []
    move = False
    if targets:
        answer = forms.CommandSwitchWindow.show(
            [MOVE_NOW, LATER], message="%d view(s) use the position(s) whose offsets changed. Move them (and their "
                                       "titles)?" % len(targets))
        if answer is None:
            return False        # cancelled: nothing saved
        move = answer == MOVE_NOW

    failed = []

    def work():
        sp.save(doc, new)
        if move:
            for vp, name in targets:
                reason = sp.move_to(doc, vp, new["positions"][name])
                if reason:
                    failed.append("%s: %s" % (sp.label(doc, vp), reason))

    error = ec.commit(Transaction(doc, TITLE), work)
    if error:
        ec.alert("Not saved:\n%s" % error, title=TITLE)
        return False
    if move:
        msg = "Saved, and moved %d view(s)." % (len(targets) - len(failed))
        if failed:
            msg += "\n\nCould not move:\n" + "\n".join(failed)
        ec.alert(msg, title=TITLE)
    return True

main()
