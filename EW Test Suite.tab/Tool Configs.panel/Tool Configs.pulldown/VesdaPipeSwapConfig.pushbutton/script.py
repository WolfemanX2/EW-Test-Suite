# -*- coding: utf-8 -*-
# VESDA Tools - Config script - version v8
# v8 - Refresh List: adds loaded fitting / accessory families missing from the table, removes ones not loaded here
# v7 - Address Type column (End Cap, Test Port, In Pipe, Barb, Capillary) replaces Sampling Point Yes / No / Test Port
# v6 - Sampling Point Tags: the Pipe Fitting / Pipe Accessory tag VESDA Sampling Address offers after addressing
# v5 - Sampling Point can be Yes, No or Test Port (Test Port addressed P#:S#:TP) (lib/vesda_config_editor v4)
# v4 - renamed from VESDA Pipe Swap - Config; new Sampling Point column (Yes / No): the families VESDA Sampling
#      Address writes P#:S#:H# to (lib/vesda_config_editor v3)
# v3 - the families as a table: Family Name, Fitting Type, Exclude from Swapping (Yes / No) (lib/vesda_config_editor)
# v2 - a new user starts from the office default (config/vesda_pipe_swap.default.json)
# v1 - new: tick which pipe fitting / pipe accessory families are VESDA sampling points
__title__ = "VESDA Tools - Config v8"
__doc__ = ("A table of the Pipe Fitting and Pipe Accessory families in this project (one row per family) with their "
           "Fitting Type. Exclude from Swapping = Yes: VESDA Pipe Swap never changes the family and updates the P# "
           "of its ADDRESS. Address Type (End Cap, Test Port, In Pipe, Barb, Capillary; blank = not a sampling "
           "point): how VESDA Sampling Address addresses it (P#:S#:H#, Test Port P#:S#:TP) and what Auto-Aspire "
           "exports it as (End Cap, Test Point, Hole, Capillary). Sampling Point Tags: the tag (Pipe Fitting / Pipe Accessory) VESDA "
           "Sampling Address offers to place on the sampling points it addressed. Families "
           "saved as excluded or with an Address Type that aren't loaded here are listed too so they're kept; "
           "Refresh List adds loaded families missing from the table and removes the ones not loaded here. Saved per user, by family name, so "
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
    excluded, types, tags = result
    try:
        vps.save_families(excluded, types)
        vps.save_tags(tags)
    except Exception as ex:
        ec.alert("Could not save the settings:\n%s\n\nPath: %s" % (ex, vps.config_path()), title=TITLE)
        return
    def fams(n):
        return "%d famil%s" % (n, "y" if n == 1 else "ies")
    ec.alert("Saved: %s excluded from swapping, %s with an Address Type." % (fams(len(excluded)), fams(len(types))),
             title=TITLE)


main()
