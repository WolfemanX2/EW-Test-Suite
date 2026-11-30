# -*- coding: utf-8 -*-
# vesdanet_riser module - version v1
# Change log (last change first):
#   v1 - VESDANET Riser v1: new - SLC Riser under its own name (VESDANET RISER in the view name, VESDANET RETURN at
#        the end of each one-line) with its own symbol table and drawing settings.
"""VESDANET Riser: works exactly like SLC Riser (SLC addresses, loops, the NEX2-DETAIL-RISER panel detail, address
callouts) - only its name, its view name (LEVEL 1 - VESDANET RISER - FACU-01), its line end (VESDANET RETURN) and
its files differ:

    %APPDATA%\\pyRevit\\EWTestSuite\\vesdanet_riser_symbols.json
    %APPDATA%\\pyRevit\\EWTestSuite\\vesdanet_riser_settings.json

They start as a copy of SLC Riser's (the user's own, else the office default; an office default of their own in
config\\vesdanet_riser_*.default.json is used first) and are changed on the VESDANET Riser tab of Riser - Config."""
import slc_riser as sr          # SLC Riser: the loop kind, and table / settings reading and writing (lib/slc_riser.py)
import config_store as cs       # where settings files live, office defaults (lib/config_store.py)

# Set these to shared paths (e.g. r"\\server\share\vesdanet_riser_symbols.json") so everyone uses one table /
# settings. Leave as None for a per-user file in %APPDATA%.
TABLE_PATH = None
SETTINGS_PATH = None

DEFAULT_TABLE = cs.default_file("vesdanet_riser_symbols.default.json")
DEFAULT_SETTINGS_FILE = cs.default_file("vesdanet_riser_settings.default.json")

# The drawing settings have the same keys, defaults and limits as SLC Riser's.
SCALES = sr.SCALES
DEFAULT_SETTINGS = sr.DEFAULT_SETTINGS
SETTING_LIMITS = sr.SETTING_LIMITS
ADDRESS_CALLOUTS = True     # Riser - Config shows the Address Callouts table on the VESDANET tab, as on SLC's


def table_path():
    return cs.user_file("vesdanet_riser_symbols.json", TABLE_PATH)


def settings_path():
    return cs.user_file("vesdanet_riser_settings.json", SETTINGS_PATH)


def _start(path, own_default, slc_user, slc_default):
    """The first time: start from this riser's office default, else SLC Riser's file, else SLC's office default."""
    cs.start_from(path, [own_default, slc_user, slc_default])


def load_table():
    """VESDANET Riser's symbol table (same format as SLC Riser's). Raises if the file can't be read."""
    if not TABLE_PATH:
        _start(table_path(), DEFAULT_TABLE, sr.table_path(), sr.DEFAULT_TABLE)
    return sr.load_table(table_path())


def save_table(table):
    sr.save_table(table, table_path())


def load_settings():
    """VESDANET Riser's drawing settings, with the defaults for anything missing. Raises if the file can't be
    read."""
    if not SETTINGS_PATH:
        _start(settings_path(), DEFAULT_SETTINGS_FILE, sr.settings_path(), sr.DEFAULT_SETTINGS_FILE)
    return sr.load_settings(settings_path())


def save_settings(settings):
    sr.save_settings(settings, settings_path())


class VesdanetKind(sr.LoopKind):
    """SLC Riser's loop kind under the VESDANET Riser name, with its own files."""
    title = "VESDANET Riser"
    riser_name = "VESDANET Riser"
    view_tag = "VESDANET RISER"         # LEVEL 1 - VESDANET RISER - FACU-01
    config_name = "Riser - Config (VESDANET Riser tab)"
    return_text = "VESDANET RETURN"     # written after the last device of every one-line

    table_path = staticmethod(table_path)
    load_table = staticmethod(load_table)
    save_table = staticmethod(save_table)
    settings_path = staticmethod(settings_path)
    load_settings = staticmethod(load_settings)
    save_settings = staticmethod(save_settings)
