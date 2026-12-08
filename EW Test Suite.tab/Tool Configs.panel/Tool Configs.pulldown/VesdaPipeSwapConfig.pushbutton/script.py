# -*- coding: utf-8 -*-
# VESDA Tools - Config script - version v4
# v4 - renamed from VESDA Pipe Swap - Config; new Sampling Point column (Yes / No): the families VESDA Sampling
#      Address writes P#:S#:H# to (lib/vesda_config_editor v3)
# v3 - the families as a table: Family Name, Fitting Type, Exclude from Swapping (Yes / No) (lib/vesda_config_editor)
# v2 - a new user starts from the office default (config/vesda_pipe_swap.default.json)
# v1 - new: tick which pipe fitting / pipe accessory families are VESDA sampling points
__title__ = "VESDA Tools - Config v4"
__doc__ = ("A table of the Pipe Fitting and Pipe Accessory families in this project (one row per family) with their "
           "Fitting Type. Exclude from Swapping = Yes: VESDA Pipe Swap never changes the family and updates the P# "
           "of its ADDRESS. Sampling Point = Yes: VESDA Sampling Address writes P#:S#:H# to its ADDRESS. Families "
           "saved as Yes that aren't loaded here are listed too so they're kept. Saved per user, by family name, so "
           "it works in every project.")

from pyrevit import revit

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps           # the settings file (lib/vesda_pipe_swap.py)
import vesda_config_editor as editor    # the window (lib/vesda_config_editor.py)

TITLE = "VESDA Tools - Config"


def main():
    try:
        result = editor.show(revit.doc)
    except Exception as ex:
        ec.alert("Could not open the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)
        return
    if result is None:
        return
    excluded, points = result
    try:
        vps.save_families(excluded, points)
    except Exception as ex:
        ec.alert("Could not save the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)
        return
    ec.alert("Saved: %d famil%s excluded from swapping, %d sampling point famil%s."
             % (len(excluded), "y" if len(excluded) == 1 else "ies", len(points), "y" if len(points) == 1 else "ies"),
             title=TITLE)


main()
