# -*- coding: utf-8 -*-
# VESDA Tools - Config script - version v19
# v19 - click a column header to sort by it (again to reverse); types stay under their family
# v18 - close with unsaved changes asks "Save Changes to VESDA Tools - Config?" (Yes / No / Cancel)
# v17 - Save / Save and Close / Close buttons; closing with unsaved changes asks Save and Close / Close Without Saving / Keep Editing
# v16 - Branch and Tee options removed from Aspire Fitting Type (Branch / Tee covers both; saved ones read
#       as Branch / Tee)
# v15 - Aspire Fitting Type 'Branch / Tee': Auto-Aspire picks Branch or Tee per fitting from the model
# v14 - columns Family / Type, Revit Fitting Type, Aspire Fitting Type, Exclude from Swapping; Aspire Fitting Type
#       Elbow (one option) and N/A, blank = not set yet (the tools ask); Reset User Config; shared families hidden
#       unless 'Show shared families' is ticked
# v12 - columns renamed Revit Fitting Type and Aspire Fitting Type; Aspire Fitting Type choices are ASPIRE's fittings
#       (Sampling Hole, Capillary, Barb, End Cap, Test Point, Socket Union, Elbow 90 / 45, Branch, Tee); old settings
#       carry over (In Pipe -> Sampling Hole, Test Port -> Test Point)
# v11 - 3/32" in the Standard Hole Size choices
# v10 - Pipe Accessory tag removed; Standard Hole Size (a hole of another size is addressed P#:S#:H#:size)
# v9 - each family's types under it, set by family or by type (as in Auto Circuit Config)
# v8 - Refresh List: adds loaded fitting / accessory families missing from the table, removes ones not loaded here
# v7 - Address Type column (End Cap, Test Port, In Pipe, Barb, Capillary) replaces Sampling Point Yes / No / Test Port
# v6 - Sampling Point Tags: the Pipe Fitting / Pipe Accessory tag VESDA Sampling Address offers after addressing
# v5 - Sampling Point can be Yes, No or Test Port (Test Port addressed P#:S#:TP) (lib/vesda_config_editor v4)
# v4 - renamed from VESDA Pipe Swap - Config; new Sampling Point column (Yes / No): the families VESDA Sampling
#      Address writes P#:S#:H# to (lib/vesda_config_editor v3)
# v3 - the families as a table: Family Name, Fitting Type, Exclude from Swapping (Yes / No) (lib/vesda_config_editor)
# v2 - a new user starts from the office default (config/vesda_pipe_swap.default.json)
# v1 - new: tick which pipe fitting / pipe accessory families are VESDA sampling points
__title__ = "VESDA Tools - Config v19"
__doc__ = ("A table of the Pipe Fitting and Pipe Accessory families in this project (one row per family) with their "
           "Revit Fitting Type, Aspire Fitting Type and Exclude from Swapping. Aspire Fitting Type: what Auto-Aspire "
           "exports it as - Sampling Hole, Capillary, Barb (a capillary on a flex drop), End Cap and Test Point are "
           "sampling points, addressed by VESDA Sampling Address (P#:S#:H#, Test Point P#:S#:TP); Elbow (45 or 90 "
           "from its Angle parameter), Socket Union and Branch / Tee (Branch or Tee picked per fitting from the "
           "model); N/A is left out of the export. Blank = not set "
           "yet: Auto-Aspire and VESDA Sampling Address show you the fitting and ask (Remember Choice saves the "
           "answer on its type). Exclude from Swapping = Yes: VESDA Pipe Swap never changes the family and updates "
           "the P# of its ADDRESS. Shared families and families not loaded here are hidden unless their boxes are "
           "ticked. Reset User Config clears every setting (kept when you Save). VESDA Sampling Address: the tag VESDA "
           "Sampling Address offers to place on the sampling points it addressed. Families "
           "saved as excluded or with an Aspire Fitting Type that aren't loaded here are listed too so they're kept; "
           "Refresh List adds loaded families missing from the table and removes the ones not loaded here. Saved per user, by family name, so "
           "it works in every project." "\n\n"
           "Double-click a family (or Expand All) to see its types: setting a family sets all its types; a type can "
           "be set on its own, and the family then shows <varies>. A type's setting wins over its family's." "\n\n"
           "Standard Hole Size: VESDA Sampling Address adds the size to the address of a hole of any other size "
           "(P#:S#:H#:1/8\").")

from pyrevit import revit

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps           # the settings file (lib/vesda_pipe_swap.py)
import vesda_config_editor as editor    # the window (lib/vesda_config_editor.py)

TITLE = "VESDA Tools - Config"


def save(result):
    """Write what the window's Save collected; a short note of what was saved."""
    excluded, types, type_excluded, type_types, tags, hole_size = result
    vps.save_settings(excluded, types, type_excluded, type_types)
    vps.save_tags(tags)
    vps.save_standard_hole_size(hole_size)

    def fams(n):
        return "%d famil%s" % (n, "y" if n == 1 else "ies")
    by_type = len(set(list(type_excluded) + list(type_types)))
    return ("%s excluded from swapping, %s with an Aspire Fitting Type%s"
            % (fams(len(excluded)), fams(len(types)),
               (", %d type%s set on their own" % (by_type, "" if by_type == 1 else "s")) if by_type else ""))


def main():
    try:
        editor.show(revit.doc, save)        # Save / Save and Close write through save()
    except Exception as ex:
        ec.alert("Could not open the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)

main()
