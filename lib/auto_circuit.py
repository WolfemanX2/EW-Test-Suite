# -*- coding: utf-8 -*-
# auto_circuit module - version v9
# Change log (last change first):
#   v9 - Auto Circuit - SLC v9 / NAC v8 / Voice v8: Automatic's next-device pick skips the device just addressed
#        picked again by its tag (ew_common.pick_key); picks are marked with their tags (conduit_routing,
#        slc_session, nac_voice_addressing).
#   v8 - Auto Circuit - SLC v8 / NAC v7 / Voice v7: Route Conduit - New Conduit Route for NAC and Voice too
#        (ROUTE_KINDS removed); Family Defaults Config is renamed Auto Circuit Config (button folder
#        AutoCircuitConfig.pushbutton).
#   v7 - Auto Circuit - SLC v7: close wall devices - two Wall devices next to each other in a route whose insertion
#        points are within Family Defaults Config's Close wall devices (default 2'-0", 0 = never) are joined by the
#        shortest route from any connector at any height (close_wall_links, device_point); they need no top connector
#        for that link.
#   v6 - Auto Circuit - SLC v6: Route Conduit - New Conduit Route (route_new): pick devices in order; conduit planned
#        and created by conduit_routing with Family Defaults Config's mounting and conduit type per device type and
#        each conduit type's elevation (asked for when it has none); conduit types without a Bend are named before
#        routing; one run is one Undo. NAC / Voice keep the 'next update' message (ROUTE_KINDS).
#   v5 - Auto Circuit - SLC v5 / NAC v6 / Voice v6: a Readdress run is one Undo - readdress() holds the run in one
#        transaction group, always merged when it ends (each save is still its own checked transaction inside it, and
#        a run that stops early keeps what it saved).
"""Auto Circuit - SLC, Auto Circuit - NAC and Auto Circuit - Voice: one tool per kind of circuit, each running
main(kind) with kind "SLC", "N" (NAC) or "V" (Voice). Shift+Click opens Auto Circuit Config.

What to do:
  Readdress              Manually (in order of selection) or Automatically (in order of conduit connection)
  Route Conduit          New Conduit Route / Add to Existing Circuit             (Add: next update)
  Reroute and Readdress  New Conduit Route / Add to Existing Circuit             (next update)

Readdress runs the Address SLC session (slc_session) or the Address NAC / Voice session (nac_voice_addressing)
with Auto Circuit Config (lib/circuit_rules.py) instead of their old tables, and with Manual or Automatic chosen
at the start instead of after the first device.

Route Conduit - New Conduit Route (route_new) picks devices in order and routes conduit through them with the
routing engine (lib/conduit_routing.py): mounting and conduit type per device type, and each conduit type's
elevation, from Auto Circuit Config."""
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.DB import TransactionGroup
from Autodesk.Revit.DB.Electrical import Conduit
from pyrevit import revit, forms, script

import circuit_config as cc
import circuit_rules as rules
import slc_session
import slc_addressing as slc
import nac_voice_addressing as nva
import ew_common as ec        # shared helpers (lib/ew_common.py)
import conduit_trace as ct    # following conduit from a device (lib/conduit_trace.py)
import conduit_routing as cr  # planning and creating conduit (lib/conduit_routing.py)
import mounting_rules         # conduit type labels, as Auto Circuit Config shows them

TITLES = {"SLC": "Auto Circuit - SLC", "N": "Auto Circuit - NAC", "V": "Auto Circuit - Voice"}
CONFIG_NAME = "Auto Circuit Config"

READDRESS = "Readdress"
ROUTE = "Route Conduit"
REROUTE = "Reroute and Readdress"
MANUAL = "Readdress Manually (in order of selection)"
AUTOMATIC = "Readdress Automatically (in order of conduit connection)"
NEW_ROUTE = "New Conduit Route"
ADD_TO_CIRCUIT = "Add to Existing Circuit"

NEXT_DEVICE_EXPLAINED = "Please select Next device to be added to Circuit"
NEXT_DEVICE_PROMPT = "Please select Next device to be added to Circuit (or its tag) - Esc to pick devices manually"


def main(kind, shift_clicked=False):
    """Runs Auto Circuit - SLC ("SLC"), - NAC ("N") or - Voice ("V")."""
    doc = revit.doc
    if shift_clicked:
        import circuit_config_editor    # Auto Circuit Config: loaded only for Shift+Click
        circuit_config_editor.show_editor(doc)
        return
    title = TITLES[kind]
    try:
        cfg = cc.load()
    except Exception as ex:
        ec.alert("Could not read %s:\n%s\n\nPath: %s\n\nFix or remove the file, then try again."
                    % (CONFIG_NAME, ex, cc.config_path()), title=title)
        return
    what = forms.CommandSwitchWindow.show([READDRESS, ROUTE, REROUTE], message="%s: what do you want to do?" % title)
    if not what:
        return
    if what == READDRESS:
        how = forms.CommandSwitchWindow.show([MANUAL, AUTOMATIC], message="%s: how do you want to readdress?" % title)
        if how:
            readdress(kind, cfg, how == AUTOMATIC)
        return
    how = forms.CommandSwitchWindow.show([NEW_ROUTE, ADD_TO_CIRCUIT], message="%s - %s:" % (title, what))
    if not how:
        return
    if what == ROUTE and how == NEW_ROUTE:
        route_new(kind, cfg)
        return
    ec.alert("%s - %s is coming in the next update of the dev branch." % (what, how), title=title)


# ---------- Route Conduit ----------
def route_new(kind, cfg):
    """Route Conduit - New Conduit Route: pick the devices (or their tags) in order, and conduit is planned for the
    whole route, then created. Wall devices (Auto Circuit Config mounting) are entered from the top and
    approached from the front or back. Each run uses the conduit type set for the device it leaves, at that conduit
    type's elevation above the view's level (asked for when Auto Circuit Config has none). One run is one Undo."""
    title = TITLES[kind]
    doc, uidoc = revit.doc, revit.uidoc
    cr.bind(doc, uidoc, title)
    elems = cr.pick_chain(title)
    if not elems:
        return
    keys = dict((ec.eid(e), ec.family_key(doc, e)) for e in elems)
    walls = set(k for k, key in keys.items() if cc.setting(cfg, key, "mounting") == cc.WALL)
    close_distance = ec.parse_length(doc, cfg.get("close_wall_distance") or cc.CLOSE_WALL_DEFAULT)
    checked = cr.wall_connectors(elems, walls, title, close_wall_links(elems, walls, close_distance))
    if checked is None:
        return
    seq, fallback = checked
    if len(seq) < 2:
        ec.alert("Fewer than two devices are left after skipping devices.", title=title)
        return
    level = cr.chain_level(seq)
    if level is None:
        ec.alert("Could not find a level. Run this from a plan or section view that has one.", title=title)
        return
    link_types = conduit_types(doc, cfg, seq, keys, title)
    if link_types is None:
        return
    offsets = elevations(doc, cfg, link_types, level, title)
    if offsets is None or not bends_ok(link_types, title):
        return
    z_links = [level.Elevation + offsets[mounting_rules.conduit_type_label(t)] for t in link_types]
    close = close_wall_links(seq, walls, close_distance)     # again: skipped devices change the pairs
    group = TransactionGroup(doc, title)
    group.Start()
    try:
        made, total, problem = cr.route_chain(seq, walls, fallback, z_links, link_types, level, title, close)
    finally:
        keep_run(group)
    if problem:
        ec.alert(problem, title=title)


def device_point(el):
    """Where a device is: its insertion point, else the middle of its bounding box (None if neither)."""
    try:
        p = el.Location.Point
        return (p.X, p.Y, p.Z)
    except Exception:
        pass
    try:
        bb = el.get_BoundingBox(None)
        return tuple((getattr(bb.Min, a) + getattr(bb.Max, a)) / 2.0 for a in ("X", "Y", "Z"))
    except Exception:
        return None


def close_wall_links(seq, walls, distance):
    """The links (by index) between two Wall devices next to each other in the route whose insertion points are at
    most distance apart (Auto Circuit Config's Close wall devices; 0 or None = never). Those are joined by the
    shortest route from any connector at any height, whatever the other settings say."""
    if not distance or distance <= 0:
        return set()
    out = set()
    for i in range(len(seq) - 1):
        a, b = seq[i], seq[i + 1]
        if ec.eid(a) not in walls or ec.eid(b) not in walls:
            continue
        pa, pb = device_point(a), device_point(b)
        if pa is not None and pb is not None and cr.dist(pa, pb) <= distance + 1e-6:
            out.add(i)
    return out


def conduit_types(doc, cfg, seq, keys, title):
    """The ConduitType of each run: the one Auto Circuit Config sets for the device the run leaves, else one
    chosen for the runs without (asked once). None if cancelled."""
    found, missing, out = {}, [], []
    for el in seq[:-1]:
        label = cc.setting(cfg, keys[ec.eid(el)], "conduit_type")
        t = None
        if label:
            if label not in found:
                found[label] = mounting_rules.find_conduit_type(doc, label)
                if found[label] is None:
                    missing.append(label)
            t = found[label]
        out.append(t)
    if missing:
        ec.alert("These conduit types from %s are not in this project:\n\n%s\n\nRuns that use them will use the "
                 "conduit type you choose next." % (CONFIG_NAME, "\n".join(missing)), title=title)
    if any(t is None for t in out):
        default = cr.choose_default_type()
        if default is None:
            return None
        out = [t if t is not None else default for t in out]
    return out


def elevations(doc, cfg, link_types, level, title):
    """{conduit type label: elevation above the level, in feet} for the conduit types used: from Family Defaults
    Config's Conduit Elevations, asked for (once per type) where it has none or can't be read. None if cancelled."""
    out = {}
    for t in link_types:
        label = mounting_rules.conduit_type_label(t)
        if label in out:
            continue
        value = ec.parse_length(doc, cfg["elevations"].get(label))
        default = cfg["elevations"].get(label) or cr.DEFAULT_ELEVATION_TEXT
        while value is None:
            text = forms.ask_for_string(default=default, title=title,
                                        prompt="%s has no Conduit Elevation in %s.\n\nElevation above '%s' for "
                                               "this route:" % (label, CONFIG_NAME, level.Name))
            if text is None:
                return None
            value = ec.parse_length(doc, text)
            if value is None:
                ec.alert("'%s' can't be read as a length. Try something like 15'-0\" or 180." % text, title=title)
                default = text
        out[label] = value
    return out


ROUTE_ANYWAY = "Route anyway (the runs are joined without bends)"
CANCEL_ROUTE = "Cancel"


def bends_ok(link_types, title):
    """Revit can only make a bend with a conduit type that has one. Asks before routing when a type has none."""
    labels = sorted(set(mounting_rules.conduit_type_label(t) for t in link_types if ec.bend_fitting(t) is None))
    if not labels:
        return True
    choice = ec.alert("These conduit types have no Bend fitting (Edit Type > Fittings > Bend), so Revit can't make "
                      "the bends of their runs:\n\n%s" % "\n".join(labels), title=title,
                      options=[ROUTE_ANYWAY, CANCEL_ROUTE])
    return choice == ROUTE_ANYWAY


# ---------- Readdress ----------
def readdress(kind, cfg, automatic):
    """One run is one Undo: every device saved, every automatic run and the EOL update is still its own
    transaction (each is checked as it is saved), all inside one group that is merged when the run ends."""
    title = TITLES[kind]
    group = TransactionGroup(revit.doc, title)
    group.Start()
    try:
        if kind == "SLC":
            slc_session.doc, slc_session.uidoc, slc_session.output = revit.doc, revit.uidoc, script.get_output()
            slc_session.TITLE = title
            SlcReaddress(cfg, automatic, title).run()
        else:
            nva.doc, nva.uidoc, nva.output = revit.doc, revit.uidoc, script.get_output()
            nva.TITLE = title
            NacReaddress(kind, cfg, automatic, title).run()
    finally:
        keep_run(group)


def keep_run(group):
    """Merge what the run changed into one Undo. Always kept, never rolled back: a run that stops early keeps
    what it already saved, as each save did before (a run that changed nothing leaves no Undo)."""
    try:
        if group.HasStarted() and not group.HasEnded():
            group.Assimilate()
    except Exception:
        pass


class _Preset(object):
    """Manual or Automatic chosen at the start: Manual never offers Automatic; Automatic follows the conduit from
    each device addressed by hand (the first one, or one after a run). Esc on the conduit pick switches to Manual."""
    def _preset(self, automatic):
        self.automatic, self.explained = automatic, False
        self.manual = not automatic

    def _pick_conduit(self, module):
        """Asks for the next device on the circuit (or its tag; a conduit is also accepted) and returns the conduit
        leaving the anchor device towards it, or None (Esc: Manual from now on)."""
        if not self.explained:
            ec.alert(NEXT_DEVICE_EXPLAINED, title=module.TITLE)
            self.explained = True
        while True:
            try:
                ref = module.uidoc.Selection.PickObject(ObjectType.Element, ec.DeviceOrTagFilter(conduit=True),
                                                        NEXT_DEVICE_PROMPT)
            except OperationCanceledException:
                self.manual = True
                return None
            picked = module.doc.GetElement(ref.ElementId)
            if isinstance(picked, Conduit):
                self.prefer = ()
                return picked
            device = ec.resolve_device(picked)
            if device is not None and ec.pick_key(device) == ec.pick_key(self.anchor):
                forms.toast("That is the device just addressed (or its tag). Select the next device on the "
                            "circuit.", title=module.TITLE)
                continue
            conduit = None if device is None else _conduit_towards(module.doc, self.anchor, device)
            if conduit is not None:
                # At a split the run goes down the next device's side first (not the tee rule's order).
                self.prefer = (ec.eid_int(device.Id),)
                return conduit
            ec.alert("That device is not connected by conduit downstream of element %d.\n\nSelect the next device "
                     "on the circuit, or press Esc to pick devices manually." % ec.eid_int(self.anchor.Id),
                     title=module.TITLE)


def _conduit_towards(doc, anchor, device):
    """The conduit leaving the anchor device whose downstream run reaches the device, or None."""
    anchor_id, target = ec.eid_int(anchor.Id), ec.eid_int(device.Id)
    if anchor_id == target:
        return None
    candidates, seen = [], set()
    for group in ct.connected_elements(anchor):
        for el in group:
            # Conduit joined to the device, or joined through a fitting / box on its connector.
            near = [el] if isinstance(el, Conduit) else [n for g in ct.connected_elements(el) for n in g
                                                        if isinstance(n, Conduit)]
            for c in near:
                i = ec.eid_int(c.Id)
                if i not in seen:
                    seen.add(i)
                    candidates.append(c)
    for c in candidates:
        found, problem = ct.follow(doc, anchor, c, ec.is_device)
        if not problem and any(ec.eid_int(f.Id) == target for f in found):
            return c
    return None


class SlcReaddress(_Preset, slc_session.Session):
    CONFIG_NAME = CONFIG_NAME           # named in the count / kind questions (addressing_ui.SlcCountRules)
    SKIP_TEXT = "Skip Device"

    def __init__(self, cfg, automatic, title):
        slc_session.Session.__init__(self)
        self.cfg = cfg
        self.COUNT_TITLE = title
        self._preset(automatic)

    def load_table(self):
        self.table = rules.SlcRules(self.cfg)
        return True

    def settings_line(self):
        return "%s: `%s`" % (CONFIG_NAME, cc.config_path())

    def ask_mode(self):
        if self.manual or self.anchor is None:
            return True
        return self.start_automatic()

    def start_automatic(self):
        conduit = self._pick_conduit(slc_session)
        return True if conduit is None else self.run_automatic(conduit)

    def address_device(self, device):
        """NAC / Voice devices are not SLC devices: skipped."""
        key = slc.family_key(slc_session.doc, device)
        label = rules.device_type(self.cfg, key)
        if label in cc.NAC_TYPES:
            self.problems.append("Element %d (%s): a %s device, not addressed by %s."
                                 % (ec.eid_int(device.Id), key, label, slc_session.TITLE))
            forms.toast("%s device - not an SLC device. Skipped." % label, title=slc_session.TITLE)
            return True
        return slc_session.Session.address_device(self, device)


class NacReaddress(_Preset, nva.Session):
    CONFIG_HINT = "define it in %s, or Shift+Click the tool button, to keep it" % CONFIG_NAME

    def __init__(self, kind, cfg, automatic, title):
        nva.Session.__init__(self, kind)
        self.cfg = cfg
        self._preset(automatic)

    def load_table(self):
        return rules.NacLabels(self.cfg)

    def settings_line(self):
        return "%s: `%s`" % (CONFIG_NAME, cc.config_path())

    def ask_mode(self):
        if self.manual or self.anchor is None:
            return
        self.start_automatic()

    def start_automatic(self):
        conduit = self._pick_conduit(nva)
        if conduit is not None:
            self.run_automatic(conduit)

    def device_label(self, el, key, show=False):
        """Module and Detector types are SLC devices: never asked about here, not addressed."""
        if rules.device_type(self.cfg, key) in cc.SLC_TYPES:
            return None
        return nva.Session.device_label(self, el, key, show)

    def address_device(self, el):
        key = nva.nv.family_key(nva.doc, el)
        label = rules.device_type(self.cfg, key)
        if label in cc.SLC_TYPES:
            self.not_this_run.append((ec.eid_int(el.Id), key, label))
            forms.toast("%s device - an SLC device, not addressed by %s. Skipped." % (label, nva.TITLE),
                        title=nva.TITLE)
            return None
        return nva.Session.address_device(self, el)
