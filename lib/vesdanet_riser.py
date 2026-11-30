# -*- coding: utf-8 -*-
# vesdanet_riser module - version v3
# Change log (last change first):
#   v3 - VESDANET Riser v3: stack_nearby - a listed device with no conduit, touching or below a drawn device in the
#        model, is drawn above that device (its symbol and Panel #).
#   v2 - VESDANET Riser v2: devices are the types listed in VESDANET Riser's table (not those with an SLC address);
#        order is by connection only - a split is taken shortest branch first - and every circuit is VN1 (loop 1);
#        an SLC address is only written under its device. The table starts empty (no copy of SLC Riser's).
#   v1 - VESDANET Riser v1: new - SLC Riser under its own name (VESDANET RISER in the view name, VESDANET RETURN at
#        the end of each one-line) with its own symbol table and drawing settings.
"""VESDANET Riser: works like SLC Riser (the NEX2-DETAIL-RISER panel detail, symbols, address callouts, Update
Panel), with its own name, view name (LEVEL 1 - VESDANET RISER - FACU-01), line end (VESDANET RETURN) and files -
and SLC addresses play no part in what is drawn:
    - the devices drawn are the Family : Types listed in VESDANET Riser's symbol table (Riser - Config, VESDANET
      Riser tab, Add Types From Project...); every other device on the conduit is passed through;
    - they are drawn purely in order of connection; where the conduit splits, the side with the fewest devices
      beyond the split is drawn first (out and back), the longest last;
    - every circuit is VN1: loop 1 (reference line 1 / Loop Spacing 1), labelled VN1, grouped as <PANEL #> - Loop
      VN1;
    - a device's SLC address, if it has one, is still written under it (text only);
    - a listed device with no conduit connected that touches or sits below a drawn device in the model (within 6" in
      plan, up to 10' below) is drawn above that device - its first symbol, with its Panel # over it.
Its files:

    %APPDATA%\\pyRevit\\EWTestSuite\\vesdanet_riser_symbols.json
    %APPDATA%\\pyRevit\\EWTestSuite\\vesdanet_riser_settings.json

The settings start as a copy of SLC Riser's (an office default of their own in
config\\vesdanet_riser_settings.default.json first); the table starts from its own office default
(config\\vesdanet_riser_symbols.default.json) or empty, since it decides which devices are drawn. Both are changed on
the VESDANET Riser tab of Riser - Config."""
import slc_riser as sr          # SLC Riser: the loop kind, and table / settings reading and writing (lib/slc_riser.py)
import config_store as cs       # where settings files live, office defaults (lib/config_store.py)
import ew_common as ec          # family_key (lib/ew_common.py)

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
    return sr.load_table(table_path(), None if TABLE_PATH else DEFAULT_TABLE)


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


LOOP = (1, 1)           # every VESDANET circuit: loop 1
LABEL = "VN1"


class Reader(object):
    """Read once per run: the types listed in the table (the devices drawn) and SLC Riser's address reader."""
    def __init__(self):
        try:
            self.keys = set(load_table().keys())
        except Exception:
            self.keys = set()
        self.slc = sr.AddressParamReader()


def addresses(el, reader=None):
    """[] for a device that isn't drawn on this riser (its type isn't in the table); otherwise the SLC addresses
    to write under it, or [''] (drawn, nothing written)."""
    reader = reader or Reader()
    if ec.family_key(el.Document, el) not in reader.keys:
        return []
    return list(sr.slc_addresses(el, reader.slc)) or [""]


def groups(addresses):
    """{loop 1} for a device on the riser (any addresses list, '' included), else nothing."""
    return set([LOOP]) if addresses else set()


class VesdanetKind(sr.LoopKind):
    """SLC Riser's loop kind under the VESDANET Riser name, with its own files; devices by table type, order by
    connection only, every circuit VN1."""
    title = "VESDANET Riser"
    riser_name = "VESDANET Riser"
    view_tag = "VESDANET RISER"         # LEVEL 1 - VESDANET RISER - FACU-01
    config_name = "Riser - Config (VESDANET Riser tab)"
    return_text = "VESDANET RETURN"     # written after the last device of every one-line
    address_label = "VESDANET Riser table type"
    address_phrase = "a type listed in the VESDANET Riser table"
    no_address_hint = "are not types listed in the VESDANET Riser table (Riser - Config)"
    shortest_branch_first = True        # a split: fewest devices beyond it first (riser_layout.flat_rows)
    report_unaddressed = False          # other devices on the conduit are simply passed
    stack_nearby = True                 # listed devices next to / below a drawn one: drawn above it (riser_tool)

    new_reader = staticmethod(Reader)
    addresses = staticmethod(addresses)
    groups = staticmethod(groups)

    @staticmethod
    def sort_key(addresses):
        return 0                        # no address order: connection only

    @staticmethod
    def row_label(address_lists):
        return LABEL

    @staticmethod
    def row_number(address_lists):
        return LOOP[1]

    @staticmethod
    def devices_on_groups(doc, wanted):
        """[(device, its addresses)] for every device of a type in the table (all are on VN1)."""
        if LOOP not in (wanted or set()):
            return []
        reader = Reader()
        found = []
        for cat in sr.DEVICE_CATEGORIES:
            for el in sr.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType().ToElements():
                try:
                    a = addresses(el, reader)
                except Exception:
                    continue
                if a:
                    found.append((el, a))
        return found

    table_path = staticmethod(table_path)
    load_table = staticmethod(load_table)
    save_table = staticmethod(save_table)
    settings_path = staticmethod(settings_path)
    load_settings = staticmethod(load_settings)
    save_settings = staticmethod(save_settings)
