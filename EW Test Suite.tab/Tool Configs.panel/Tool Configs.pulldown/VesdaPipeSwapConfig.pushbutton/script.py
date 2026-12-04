# -*- coding: utf-8 -*-
# VESDA Pipe Swap - Config script - version v3
# v3 - the families as a table: Family Name, Fitting Type, Exclude from Swapping (Yes / No) (lib/vesda_config_editor)
# v2 - a new user starts from the office default (config/vesda_pipe_swap.default.json)
# v1 - new: tick which pipe fitting / pipe accessory families are VESDA sampling points
__title__ = "VESDA Pipe Swap - Config v3"
__doc__ = ("A table of the Pipe Fitting and Pipe Accessory families in this project (one row per family) with their "
           "Fitting Type. Set Exclude from Swapping to Yes for the sampling point families: VESDA Pipe Swap never "
           "changes them, and updates the P# of their ADDRESS. Families saved as Yes that aren't loaded here are "
           "listed too so they're kept. Saved per user, by family name, so it works in every project.")

from pyrevit import revit

import ew_common as ec                  # shared helpers (lib/ew_common.py)
import vesda_pipe_swap as vps           # the settings file (lib/vesda_pipe_swap.py)
import vesda_config_editor as editor    # the window (lib/vesda_config_editor.py)

TITLE = "VESDA Pipe Swap - Config"


def main():
    try:
        names = editor.show(revit.doc)
    except Exception as ex:
        ec.alert("Could not open the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)
        return
    if names is None:
        return
    try:
        vps.save_sampling_families(names)
    except Exception as ex:
        ec.alert("Could not save the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)
        return
    ec.alert("Saved: %d famil%s excluded from swapping." % (len(names), "y" if len(names) == 1 else "ies"),
             title=TITLE)


main()
