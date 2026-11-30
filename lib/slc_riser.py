# -*- coding: utf-8 -*-
# slc_riser module - version v27
# Change log (last change first):
#   v27 - Riser - Config v22 / SLC Riser v66: drawing setting "current_phase" (PHASE_KEY) - the phase a riser updated
#         from a drafting view compares devices with ('' = ask).
#   v26 - VESDANET Riser v4: table entries may have a "role" (new_entry / load_table / save_table).
#   v25 - SLC Riser v63: Family Defaults Config is renamed Auto Circuit Config (button folder
#         AutoCircuitConfig.pushbutton) (comments only).
#   v24 - SLC Riser v62 / Riser - Config v18: a table entry may have a "keynote" - a Keynote / Function symbol drawn
#         above the device's (first) symbol; drawing settings "keynote_offset_in" (gap from the top of the device
#         symbol to the keynote symbol) and "panel_text_offset_in" (gap below the Panel # text above a device).
#   v23 - Riser - Config v15: drawing setting "circuit_gap_in" - the least gap kept between two circuits.
"""Shared pieces of the riser tools: SLC Riser's loop kind for the riser engine (LoopKind), the SLC address parameter names, the conduit connections between
elements (from conduit_trace, shared with the addressing tools), and the lookup table that says which
symbol is drawn for each Family : Type.

The table is the user's own file, %APPDATA%\\pyRevit\\EWTestSuite\\riser_symbols.json. It is changed with the
SLC Riser tab of Riser - Config. Updates never overwrite it.

The drawing settings (view scale, device spacing, devices per line, label offset) are the user's own file,
%APPDATA%\\pyRevit\\EWTestSuite\\riser_settings.json, also changed on the SLC Riser tab of Riser - Config. They also
hold the address callouts: a device whose Address Group subgroup (Auto Circuit Config) has a callout symbol is
labeled with that symbol, its parameters filled from the device's same-named ones, instead of the 45 degree text."""
from Autodesk.Revit.DB import BuiltInCategory, FilteredElementCollector, FamilySymbol

import conduit_trace as ct      # the shared conduit tracing (lib/conduit_trace.py)
import ew_common as ec        # shared helpers (lib/ew_common.py)
import slc_addressing as slc   # the SLC address reader and format, shared with the addressing tools
import config_store as cs     # where settings files live, office defaults, safe write (lib/config_store.py)
import circuit_config as cc    # Auto Circuit Config: each type's Address Group and the groups' subgroups

# Set this to a shared path (e.g. r"\\server\share\riser_symbols.json") so everyone uses one table.
# Leave as None for a per-user file in %APPDATA%.
TABLE_PATH = None
SETTINGS_PATH = None    # same idea, for the drawing settings (e.g. r"\\server\share\riser_settings.json")

# Office defaults: a user with no file yet starts from a copy of these, when they are in the repository.
DEFAULT_TABLE = cs.default_file("riser_symbols.default.json")
DEFAULT_SETTINGS_FILE = cs.default_file("riser_settings.default.json")

# A device is on the SLC riser when at least one of its SLC Address parameters (SLC Address, SLC Address 2,
# ...) has a value. They are read with slc_addressing's reader, the same one the addressing tools use.
SLC_ADDRESS_COUNT = 24     # only used in messages ('SLC Address 2 ... 24')
AddressParamReader = slc.AddressParamReader    # from slc_addressing

DEVICE_CATEGORIES = ec.DEVICE_CATEGORIES      # Fire Alarm Devices (lib/ew_common.py)
# Families that can be drawn in a drafting view.
SYMBOL_CATEGORIES = [BuiltInCategory.OST_GenericAnnotation, BuiltInCategory.OST_DetailComponents]


def table_path():
    return cs.user_file("riser_symbols.json", TABLE_PATH)


def settings_path():
    return cs.user_file("riser_settings.json", SETTINGS_PATH)


# ---------- Drawing settings ----------
# Drafting view scales offered in the config window: (label, scale number).
SCALES = [('1/16" = 1\'-0"', 192), ('3/32" = 1\'-0"', 128), ('1/8" = 1\'-0"', 96), ('3/16" = 1\'-0"', 64),
          ('1/4" = 1\'-0"', 48), ('3/8" = 1\'-0"', 32), ('1/2" = 1\'-0"', 24), ('3/4" = 1\'-0"', 16),
          ('1" = 1\'-0"', 12)]
DEFAULT_SETTINGS = {
    "view_scale": 96,           # 1/8" = 1'-0"
    "device_spacing_ft": 4.5,   # device centre to device centre, in feet in the view
    "devices_per_line": 5,      # devices on one line before the row wraps underneath
    "wrap_rounding": 0,         # a line only wraps when it would have more than devices_per_line + this
    "label_offset_in": 1.0,     # address text starts this many inches (in the view) below the riser line
    "label_offset_x_ft": 1.125,  # the circuit label (A, N1-2) sits this far right of the start of the one-line
    "circuit_gap_in": 1.0,      # least gap (inches in the view) between what is drawn for two circuits
    "keynote_offset_in": 6.0,   # gap (inches in the view) from the top of a device symbol up to its keynote symbol
    "panel_text_offset_in": 6.0,    # gap (inches in the view) from the top of a device's symbols up to its Panel #
}
SETTING_LIMITS = {              # (smallest, largest) allowed
    "view_scale": (1, 1000),
    "device_spacing_ft": (0.25, 100.0),
    "devices_per_line": (1, 200),
    "wrap_rounding": (0, 200),
    "label_offset_in": (-120.0, 120.0),    # negative: closer to, or above, the riser line
    "label_offset_x_ft": (0.0, 100.0),
    "circuit_gap_in": (0.0, 120.0),
    "keynote_offset_in": (0.0, 120.0),
    "panel_text_offset_in": (0.0, 120.0),
}


PANEL_FAMILY_KEY = "panel_family"           # settings key: the detail family drawn for the head end
END_SYMBOL_KEY = "end_symbol"               # settings key: Generic Annotation "Family : Type" at the end of the line
PHASE_KEY = "current_phase"                 # settings key: phase name used when updating from a drafting view ('' = ask)
                                            # ('' = the riser's end text, e.g. SLC RETURN)
DEFAULT_PANEL_FAMILY = "NEX2-DETAIL-RISER"
CALLOUTS = "address_callouts"       # settings key: {Address Group: {subgroup name: callout "Family : Type"}}
ADDRESS_CALLOUTS = True             # Riser - Config shows the Address Callouts table on this riser's tab


def clean_callouts(raw):
    """{group: {subgroup: symbol}} with only non-blank text (a group's unnamed only subgroup is '')."""
    out = {}
    if not isinstance(raw, dict):
        return out
    for group, subs in raw.items():
        if not isinstance(subs, dict) or not (group or "").strip():
            continue
        kept = dict(((sub or "").strip(), (sym or "").strip()) for sub, sym in subs.items()
                    if isinstance(sym, ("".__class__, u"".__class__)) and (sym or "").strip())
        if kept:
            out[group.strip()] = kept
    return out


def callout_for(callouts, cfg, key, count):
    """(Address Group, subgroup, callout symbol) for a device type with this many addresses. The subgroup is the
    group's first with that number of addresses (or its only one); the symbol is None for the 45 degree text.
    (None, None, None) when the type has no Address Group in Auto Circuit Config (cfg)."""
    group = cc.setting(cfg, key, "address_group") if cfg else None
    subs = cc.subgroups(cfg, group) if group else None
    if not subs:
        return group, None, None
    sub = next((name for name, number in subs if number == count), None)
    if sub is None and len(subs) == 1:
        sub = subs[0][0]
    if sub is None:
        return group, None, None
    return group, sub, (callouts.get(group) or {}).get(sub or "") or None


def clean_settings(data):
    """DEFAULT_SETTINGS with every valid value from data in place of the default, and its address callouts."""
    out = dict(DEFAULT_SETTINGS)
    out[CALLOUTS] = clean_callouts(data.get(CALLOUTS) if isinstance(data, dict) else None)
    family = data.get(PANEL_FAMILY_KEY) if isinstance(data, dict) else None
    out[PANEL_FAMILY_KEY] = (family or "").strip() or DEFAULT_PANEL_FAMILY
    end_symbol = data.get(END_SYMBOL_KEY) if isinstance(data, dict) else None
    out[END_SYMBOL_KEY] = (end_symbol or "").strip()
    phase = data.get(PHASE_KEY) if isinstance(data, dict) else None
    out[PHASE_KEY] = (phase or "").strip()
    for key, default in DEFAULT_SETTINGS.items():
        try:
            value = data.get(key)
            if value is None:
                continue
            value = int(value) if isinstance(default, int) else float(value)
            lo, hi = SETTING_LIMITS[key]
            if lo <= value <= hi:
                out[key] = value
        except Exception:
            pass
    return out


def load_settings(path=None, start_from=None):
    """The drawing settings, with the defaults for anything missing. Raises if the file can't be read.
    path / start_from: another riser's settings file and the office default it starts from (NAC Riser);
    SLC Riser's own by default."""
    if path is None:
        path = settings_path()
        start_from = None if SETTINGS_PATH else DEFAULT_SETTINGS_FILE
    if start_from:
        cs.start_from(path, [start_from])
    data = cs.read_json(path)
    return clean_settings(data or {})


def save_settings(settings, path=None):
    """Write the drawing settings (to path, or SLC Riser's file), creating the folder if needed. Raises if they
    can't be written."""
    cs.write_json(path or settings_path(), clean_settings(settings))


# ---------- Address text ----------
parse_address = slc.parse_address            # from slc_addressing: (node, loop, M/D, number) or None


def loop_letter(n):
    """Loop number as a letter: 1 = A, 2 = B ... 26 = Z, 27 = AA, 28 = AB ..."""
    text = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        text = chr(ord("A") + r) + text
    return text or str(n)


def address_sort_key(addresses):
    """Sort key for a device by its first readable SLC address: (node, loop, number, M/D). Devices without one
    sort last."""
    for text in addresses or []:
        parsed = parse_address(text)
        if parsed:
            node, loop, kind, number = parsed
            return (0, node, loop, number, kind)
    return (1, 0, 0, 0, "")


def address_loops(addresses):
    """{(node, loop)} named in these addresses."""
    found = set()
    for text in addresses or []:
        parsed = parse_address(text)
        if parsed:
            found.add((parsed[0], parsed[1]))
    return found


def devices_on_loops(doc, loops):
    """[(element, [SLC addresses])] of every Fire Alarm Device in the model with an address on one of these
    (node, loop) pairs, in address order."""
    found = []
    if not loops:
        return found
    reader = AddressParamReader()
    for cat in DEVICE_CATEGORIES:
        for el in FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType().ToElements():
            try:
                addresses = slc_addresses(el, reader)
            except Exception:
                continue
            if addresses and address_loops(addresses) & loops:
                found.append((el, addresses))
    found.sort(key=lambda pair: address_sort_key(pair[1]))
    return found


def loop_label(address_lists):
    """'B' (L2), or 'A, B' for the loops found in those devices' addresses; '' if none can be read."""
    loops = set()
    for addresses in address_lists:
        for text in addresses:
            parsed = parse_address(text)
            if parsed:
                loops.add(parsed[1])
    return ", ".join(loop_letter(n) for n in sorted(loops))


# ---------- Revit helpers ----------
eid_int = ec.eid_int            # from ew_common
is_device = ec.is_device        # from ew_common
type_name = ec.type_name        # from ew_common
type_key = ec.type_key          # from ew_common
family_key = ec.family_key      # from ew_common


def slc_addresses(el, reader=None):
    """The element's SLC addresses that have a value, in order: SLC Address, SLC Address 2, ...
    Pass one reader for a whole run (each type's parameters are then only looked up once)."""
    return slc.address_texts(reader or AddressParamReader(), el)


# ---------- Conduit connections ----------
# The conduit tracing is shared: these are conduit_trace's functions, the one copy every tool uses.
conduit_connectors = ct.conduit_connectors
connected_elements = ct.connected_elements


# ---------- Symbols ----------
def available_symbols(doc):
    """{"Family : Type": FamilySymbol} for every loaded generic annotation and detail item type."""
    found = {}
    for cat in SYMBOL_CATEGORIES:
        for s in FilteredElementCollector(doc).OfCategory(cat).OfClass(FamilySymbol).ToElements():
            try:
                found[type_key(s)] = s
            except Exception:
                pass
    return found


# ---------- Lookup table ----------
def new_entry(symbols=None, keynote="", role=""):
    """A table entry: the riser symbols for one Family : Type, in order, its Keynote / Function symbol ('' for
    none) - drawn above the device - and its role on a riser that has roles ('' for none; VESDANET Riser:
    'detector' or 'power_supply')."""
    return {"symbols": [s for s in (symbols or []) if s], "keynote": (keynote or "").strip(),
            "role": (role or "").strip()}


def load_table(path=None, start_from=None):
    """{"Family : Type" of a device: {"symbols": [its symbols, in order], "keynote": its Keynote / Function symbol
    or ''}}, each symbol a "Family : Type". Older
    tables with a single "symbol" are read as a one-symbol list; their "rules" are ignored. Raises if the file
    can't be read. path / start_from: another riser's table and its office default (NAC Riser); SLC Riser's
    own by default."""
    table = {}
    if path is None:
        path = table_path()
        start_from = None if TABLE_PATH else DEFAULT_TABLE
    if start_from:
        cs.start_from(path, [start_from])
    data = cs.read_json(path, {})
    for key, value in data.items():
        if isinstance(value, dict):
            symbols = value.get("symbols")
            if not isinstance(symbols, list):
                symbols = [value.get("symbol") or ""]
            table[key] = new_entry([(s or "").strip() for s in symbols], value.get("keynote") or "",
                                   value.get("role") or "")
        else:
            table[key] = new_entry([(value or "").strip()])
    return table


def save_table(table, path=None):
    """Write the table (to path, or SLC Riser's file), creating the folder if needed. Raises if it can't be
    written."""
    data = {}
    for key, entry in table.items():
        symbols = list(entry.get("symbols") or [])
        data[key] = {"symbols": symbols, "symbol": symbols[0] if symbols else ""}     # "symbol": read by older versions
        if entry.get("keynote"):
            data[key]["keynote"] = entry["keynote"]
        if entry.get("role"):
            data[key]["role"] = entry["role"]
    cs.write_json(path or table_path(), data)


# ---------- Shared text ----------
def number_text(v):
    """4.5 -> '4.5', 6.0 -> '6' (the riser engine and Riser - Config)."""
    return ("%.4f" % v).rstrip("0").rstrip(".") if isinstance(v, float) else str(v)


# ---------- The SLC loop kind for the riser engine ----------
class LoopKind(object):
    """SLC loops for riser_tool.run(): the head end is the panel, each loop is one row labeled with its letter
    (L1 = A), and loop N lines up with the NEX2-DETAIL-RISER reference line / Loop Spacing N."""
    title = "SLC Riser"
    riser_name = "SLC Riser"            # LEVEL 1 - SLC RISER - FACU-01
    view_tag = "SLC RISER"
    config_name = "Riser - Config (SLC Riser tab)"
    run_word = "Loop"
    return_text = "SLC RETURN"          # written after the last device of every one-line
    address_label = "SLC address"
    address_phrase = "an SLC address"
    head_prompt = "Select Head End Panel"
    head_example = "EX: FACU, NCP, APS, etc."
    # Select from List: a panel is listed when its family name contains one of these words (case ignored) and it is
    # also Head End in Auto Circuit Config or has a Panel # parameter (2 of the 3, the name always one of them).
    head_list_keywords = ["FACU", "FACP", "FAP", "FAC"]
    head_list_keywords_required = True
    head_list_min_matches = 2
    no_address_hint = "have no value in SLC Address (or SLC Address 2 ... %d)" % SLC_ADDRESS_COUNT

    # Files: SLC Riser's own (riser_symbols.json / riser_settings.json).
    table_path = staticmethod(table_path)
    load_table = staticmethod(load_table)
    save_table = staticmethod(save_table)
    settings_path = staticmethod(settings_path)
    load_settings = staticmethod(load_settings)
    save_settings = staticmethod(save_settings)
    DEFAULT_SETTINGS = DEFAULT_SETTINGS
    SETTING_LIMITS = SETTING_LIMITS

    # Addresses.
    new_reader = staticmethod(AddressParamReader)       # reads each type's SLC Address parameters once
    addresses = staticmethod(slc_addresses)             # (el, reader)
    sort_key = staticmethod(address_sort_key)
    groups = staticmethod(address_loops)                # {(node, loop)}
    row_label = staticmethod(loop_label)                # 'B'

    @staticmethod
    def row_number(address_lists):
        """The loop number of a row when all its addresses agree on one, else None."""
        loops = set()
        for addresses in address_lists:
            for node, loop in address_loops(addresses):
                loops.add(loop)
        return loops.pop() if len(loops) == 1 else None

    @staticmethod
    def devices_on_groups(doc, groups):
        return devices_on_loops(doc, groups)
