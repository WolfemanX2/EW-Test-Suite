# -*- coding: utf-8 -*-
# auto_circuit module - version v16
# Change log (last change first):
#   v16 - Batches by group - Auto Circuit SLC v16 / NAC v15 / Voice v15: tagging goes one batch per circuit / loop
#         (circuit_of), the new conduit's Notification Circuit in one batch.
#   v15 - Project rule (progress bar, max 10 at a time) - Auto Circuit SLC v15 / NAC v14 / Voice v14: SLC devices
#         addressed after a route show a progress bar (still one per transaction); cancelling from any progress
#         bar (routing, addressing, tagging) ends the tool and undoes the whole run (ec.ToolCancelled -> drop_run).
#   v14 - Auto Circuit - SLC v14 / NAC v13 / Voice v13: cancel check: "Cancel <tool>?" (Yes, Cancel / No, Continue),
#         only where cancelling ends the tool; every check names the tool
#   v13 - Auto Circuit - SLC / NAC / Voice: cancel check: closing or Esc on a popup that ends the tool asks 'Cancel
#         <tool>?' (Cancel the Tool / Go Back) first, via ew_common's choose / select_from_list / ask_string /
#         pick_or_cancel / until_answered.
#   v12 - Auto Circuit - SLC v12 / NAC v11 / Voice v11: Remember Choice on the questions about a type with no default (SLC
#        kind / count, NAC / Voice device type, conduit type: choose_conduit_type) saves it on that type.
"""Auto Circuit - SLC, Auto Circuit - NAC and Auto Circuit - Voice: one tool per kind of circuit, each running
main(kind) with kind "SLC", "N" (NAC) or "V" (Voice). Shift+Click opens Auto Circuit Config.

What to do:
  Readdress              Manually (in order of selection) or Automatically (in order of conduit connection)
  Route Conduit          New Conduit Route / Add to Existing Circuit (conduit only, no address changes)
  Reroute and Readdress  New Conduit Route (conduit, then the devices addressed in order of selection) /
                         Add to Existing Circuit: Address after the highest address on the circuit, or Readdress
                         full circuit (the new devices after the device they follow, then everything after them)

Readdress runs the Address SLC session (slc_session) or the Address NAC / Voice session (nac_voice_addressing)
with Auto Circuit Config (lib/circuit_rules.py) instead of their old tables, and with Manual or Automatic chosen
at the start instead of after the first device.

Route Conduit - New Conduit Route (route_new) picks devices in order and routes conduit through them with the
routing engine (lib/conduit_routing.py): mounting and conduit type per device type, and each conduit type's
elevation, from Auto Circuit Config. Reroute and Readdress - New Conduit Route (reroute_new) starts like Readdress
(which loop / circuit), routes the same way, then addresses the connected devices in the order they were picked.

Add to Existing Circuit (add_to_circuit) picks the new devices, then where they go (lib/circuit_insert.py): after a
device on the circuit, or into a run of conduit. The conduit between that device and the next one is removed and
new conduit runs through the new devices back to it (or on from the device, at the end of a run); if the route
can't reach the next device, nothing is changed. Route Conduit stops there; Reroute and Readdress then addresses
the new devices after the highest address on the circuit, or readdresses the full circuit from the device they
follow. Each run is one Undo.

After any run that addressed devices, the tool asks whether to tag them in the active view with the tag set for it
in Auto Circuit Config's Device Tags (offer_tags; devices already carrying that tag in the view are skipped)."""
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
import re

from Autodesk.Revit.DB import TransactionGroup, Transaction, ElementId, FilteredElementCollector
from Autodesk.Revit.DB.Electrical import Conduit, ConduitType
from System.Collections.Generic import List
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
import circuit_insert as ci   # Add to Existing Circuit: where the new devices go (lib/circuit_insert.py)

TITLES = {"SLC": "Auto Circuit - SLC", "N": "Auto Circuit - NAC", "V": "Auto Circuit - Voice"}
CONFIG_NAME = "Auto Circuit Config"

READDRESS = "Readdress"
ROUTE = "Route Conduit"
REROUTE = "Reroute and Readdress"
MANUAL = "Readdress Manually (in order of selection)"
AUTOMATIC = "Readdress Automatically (in order of conduit connection)"
NEW_ROUTE = "New Conduit Route"
ADD_TO_CIRCUIT = "Add to Existing Circuit"
REMEMBER = "Remember Choice"    # saves an answer for a type that has no default into Auto Circuit Config
AFTER_HIGHEST = "Address new devices after the highest address on the circuit"
READDRESS_FULL = "Readdress full circuit (from the device they follow, then everything after them)"

NEXT_DEVICE_EXPLAINED = "Please select Next device to be added to Circuit"
NEXT_DEVICE_PROMPT = "Please select Next device to be added to Circuit (or its tag) - Esc to pick devices manually"


def main(kind, shift_clicked=False):
    """Runs Auto Circuit - SLC ("SLC"), - NAC ("N") or - Voice ("V")."""
    try:
        _main(kind, shift_clicked)
    except ec.ToolCancelled:
        pass                            # cancelled from a progress bar; the run function undid its changes


def _main(kind, shift_clicked=False):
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
    what = ec.choose([READDRESS, ROUTE, REROUTE], message="%s: what do you want to do?" % title, tool=title)
    if not what:
        return
    if what == READDRESS:
        how = ec.choose([MANUAL, AUTOMATIC], message="%s: how do you want to readdress?" % title, tool=title)
        if how:
            readdress(kind, cfg, how == AUTOMATIC)
        return
    how = ec.choose([NEW_ROUTE, ADD_TO_CIRCUIT], message="%s - %s:" % (title, what), tool=title)
    if not how:
        return
    if what == ROUTE:
        if how == NEW_ROUTE:
            route_new(kind, cfg)
        else:
            add_to_circuit(kind, cfg)
        return
    if how == NEW_ROUTE:
        reroute_new(kind, cfg)
        return
    numbering = ec.choose(
        [AFTER_HIGHEST, READDRESS_FULL], tool=title, message="%s - %s - %s: how are the new devices addressed?"
                                                % (title, what, how))
    if numbering:
        add_to_circuit(kind, cfg, numbering)


# ---------- Route Conduit ----------
def route_new(kind, cfg):
    """Route Conduit - New Conduit Route: pick the devices (or their tags) in order, and conduit is planned for the
    whole route, then created. One run is one Undo."""
    title = TITLES[kind]
    doc, uidoc = revit.doc, revit.uidoc
    cr.bind(doc, uidoc, title)
    elems = cr.pick_chain(title)
    if not elems:
        return
    group = TransactionGroup(doc, title)
    group.Start()
    try:
        result = route_devices(doc, cfg, elems, title)
    except ec.ToolCancelled:
        drop_run(group)             # cancelled from a progress bar: undo the whole run
        return
    finally:
        keep_run(group)
    if result is not None and result["problem"]:
        ec.alert(result["problem"], title=title)


def route_devices(doc, cfg, elems, title, fixed=(), default_type=None, allow_partial=True, created=None):
    """Plans and creates conduit through the devices in order. Wall devices (Auto Circuit Config mounting) are
    entered from the top and approached from the front or back. Each run uses the conduit type set for the device it
    leaves (default_type, if given, where none is set; else asked), at that conduit type's elevation above the view's
    level (asked for when Auto Circuit Config has none). fixed: devices that can't be skipped (an insert's ends);
    allow_partial False: the route can't stop early. created: an optional list the new conduits are added to.
    Run inside the caller's transaction group. Returns {"seq": devices routed, in order, "made": links created,
    "total": links planned, "problem": message or None}, or None if cancelled before anything was created."""
    keys = dict((ec.eid(e), ec.family_key(doc, e)) for e in elems)
    walls = set(k for k, key in keys.items() if cc.setting(cfg, key, "mounting") == cc.WALL)
    close_distance = ec.parse_length(doc, cfg.get("close_wall_distance") or cc.CLOSE_WALL_DEFAULT)
    fixed_ids = set(ec.eid(e) for e in fixed if e is not None)
    checked = cr.wall_connectors(elems, walls, title, close_wall_links(elems, walls, close_distance), fixed_ids)
    if checked is None:
        return None
    seq, fallback = checked
    if len(seq) < 2:
        ec.alert("Fewer than two devices are left after skipping devices.", title=title)
        return None
    level = cr.chain_level(seq)
    if level is None:
        ec.alert("Could not find a level. Run this from a plan or section view that has one.", title=title)
        return None
    link_types = conduit_types(doc, cfg, seq, keys, title, default_type)
    if link_types is None:
        return None
    offsets = elevations(doc, cfg, link_types, level, title)
    if offsets is None or not bends_ok(link_types, title):
        return None
    z_links = [level.Elevation + offsets[mounting_rules.conduit_type_label(t)] for t in link_types]
    close = close_wall_links(seq, walls, close_distance)     # again: skipped devices change the pairs
    made, total, problem = cr.route_chain(seq, walls, fallback, z_links, link_types, level, title, close,
                                          created, allow_partial)
    return {"seq": seq, "made": made, "total": total, "problem": problem}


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


def conduit_types(doc, cfg, seq, keys, title, default=None):
    """The ConduitType of each run: the one Auto Circuit Config sets for the device the run leaves, else default
    (the type of the conduit an insert replaces), else one chosen for the runs without (asked once). None if
    cancelled."""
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
        ec.alert("These conduit types from %s are not in this project:\n\n%s\n\nRuns that use them will use %s."
                 % (CONFIG_NAME, "\n".join(missing),
                    "the conduit type you choose next" if default is None
                    else "'%s', the type of the conduit being replaced" % mounting_rules.conduit_type_label(default)),
                 title=title)
    if any(t is None for t in out):
        if default is None:
            unset = []
            for el in seq[:-1]:
                key = keys[ec.eid(el)]
                if not cc.setting(cfg, key, "conduit_type") and key not in unset:
                    unset.append(key)
            default = choose_conduit_type(doc, cfg, unset, title)
        if default is None:
            return None
        out = [t if t is not None else default for t in out]
    return out


def choose_conduit_type(doc, cfg, unset, title):
    """The conduit type for runs leaving devices with none set, asked once (a project with one type: that one).
    Remember Choice saves it on each of those types (not their families) in Auto Circuit Config. None if
    cancelled."""
    types = list(FilteredElementCollector(doc).OfClass(ConduitType))
    if not types:
        ec.alert("No conduit types in this project.", title=title)
        return None
    if len(types) == 1:
        return types[0]
    names = dict((mounting_rules.conduit_type_label(t), t) for t in types)
    message = "No conduit type is set in %s for:\n%s\n\nWhich conduit type should their runs use?" % (
        CONFIG_NAME, "\n".join(unset[:8]) + ("\n... and %d more" % (len(unset) - 8) if len(unset) > 8 else ""))
    switches = [REMEMBER] if unset else []
    picked = ec.choose(sorted(names), switches=switches, message=message, tool=title)
    label, chosen = picked if isinstance(picked, tuple) else (picked, {})
    if not label:
        return None
    if (chosen or {}).get(REMEMBER):
        failed = []
        for key in unset:
            error = cc.remember(cfg, key, conduit_type=label)
            if error:
                failed.append("%s: %s" % (key, error))
        if failed:
            ec.alert("Remember Choice could not save to %s:\n\n%s" % (CONFIG_NAME, "\n".join(failed)), title=title)
        else:
            forms.toast("Saved '%s' as the conduit type of %d type(s) in %s." % (label, len(unset), CONFIG_NAME),
                        title=title)
    return names[label]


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
            text = ec.ask_string(default=default, title=title, tool=title,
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
    session = None
    try:
        bind_session(kind, title)
        if kind == "SLC":
            session = SlcReaddress(cfg, automatic, title)
        else:
            session = NacReaddress(kind, cfg, automatic, title)
        session.run()
    except ec.ToolCancelled:
        drop_run(group)             # cancelled from a progress bar: undo the whole run
        return
    finally:
        keep_run(group)
    offer_tags(kind, cfg, session)


def offer_tags(kind, cfg, session):
    """Ask whether to tag the devices this run addressed (lib/device_tags.py), with the tag set for this tool in
    Auto Circuit Config's Device Tags; a tag picked here is saved there."""
    if session is None or not getattr(session, "addressed", None):
        return
    import device_tags as dt
    doc = revit.doc
    elements = [doc.GetElement(ec.element_id(i)) for i in session.addressed]
    label = (cfg.get("tags") or {}).get(kind)
    try:
        dt.offer(doc, revit.uidoc, elements, {dt.FIRE_ALARM: label}, TITLES[kind], CONFIG_NAME,
                 save_label=lambda cat, picked: cc.save_tag(kind, picked),
                 group_of=lambda el: circuit_of(kind, el))      # one batch per circuit / loop
    except Exception as ex:
        ec.alert("Tagging stopped by an unexpected error: %s" % ex, title=TITLES[kind])


ADDRESS_PARAMS = {"SLC": "SLC Address", "N": "NAC Address", "V": "Voice Address"}


def circuit_of(kind, el):
    """The circuit / loop a device's address puts it on, for batching: N1-2 (from N1-2.3), N1L2 (from N1L2M003)."""
    text = (ec.named_value(el, ADDRESS_PARAMS[kind]) or "").strip()
    if not text:
        return "not addressed"
    if kind == "SLC":
        m = re.match(r"^(.*?L\d+)", text, re.IGNORECASE)
        return m.group(1).upper() if m else text
    return text.split(".")[0]


def bind_session(kind, title):
    """The addressing session modules work on the open model, with the tool's name on their messages."""
    if kind == "SLC":
        slc_session.doc, slc_session.uidoc, slc_session.output = revit.doc, revit.uidoc, script.get_output()
        slc_session.TITLE = title
    else:
        nva.doc, nva.uidoc, nva.output = revit.doc, revit.uidoc, script.get_output()
        nva.TITLE = title


def keep_run(group):
    """Merge what the run changed into one Undo. Always kept, never rolled back: a run that stops early keeps
    what it already saved, as each save did before (a run that changed nothing leaves no Undo)."""
    try:
        if group.HasStarted() and not group.HasEnded():
            group.Assimilate()
    except Exception:
        pass


def drop_run(group):
    """Undo everything the run changed (an insert that couldn't be joined back puts the removed conduit back)."""
    try:
        if group.HasStarted() and not group.HasEnded():
            group.RollBack()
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
    for c in ct.conduits_leaving(anchor):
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

    REMEMBER_TEXT = REMEMBER

    def remember_count(self, key, count, kind):
        """Remember Choice: the type (not its family) gets this Device Type and an Address Group of that count."""
        device_type = cc.DETECTOR if kind == slc.DETECTOR else cc.MODULE
        error = cc.remember(self.cfg, key, device_type=device_type, count=count)
        self.table.forget(key)
        if error:
            self.problems.append("%s: Remember Choice could not save to %s: %s" % (key, CONFIG_NAME, error))
        else:
            self.runs.append("Remembered in %s: %s = %s, %d address(es)" % (CONFIG_NAME, key, device_type, count))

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

    REMEMBER_TEXT = REMEMBER

    def remember_label(self, key, label):
        """Remember Choice: the type (not its family) gets this Device Type."""
        error = cc.remember(self.cfg, key, device_type=label)
        if self.table is not None:
            self.table.forget(key)
        if error:
            self.problems.append("%s: Remember Choice could not save to %s: %s" % (key, CONFIG_NAME, error))
        else:
            self.runs.append("Remembered in %s: %s = %s" % (CONFIG_NAME, key, label))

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


# ---------- Addressing for the routing options ----------
def start_session(kind, cfg, title):
    """A Readdress session started the way Readdress starts (continue a loop / circuit, continue from a selected
    device, or start a new one). None if cancelled."""
    bind_session(kind, title)
    if kind == "SLC":
        s = SlcReaddress(cfg, False, title)
        return s if s.load_table() and s.choose_loop() else None
    s = NacReaddress(kind, cfg, False, title)
    return s if s.choose_circuit() else None


def session_on(kind, cfg, title, place, first, anchor, how):
    """A Readdress session on a known circuit (place), numbering from first {kind: number}. None if cancelled."""
    bind_session(kind, title)
    if kind == "SLC":
        s = SlcReaddress(cfg, False, title)
        if not s.load_table():
            return None
        s.prefix = place.prefix
        s.next, s.start = dict(first), dict(first)
        s.resumed = "New devices added after %s" % how
    else:
        s = NacReaddress(kind, cfg, False, title)
        s.table = s.load_table()
        s.state[kind] = {"source": place.source, "circuit": place.circuit, "next": first[kind], "resumed": True,
                         "start": first[kind], "from": how}
    s.anchor = anchor
    return s


def session_place(kind, session):
    """The circuit (circuit_insert.SlcPlace / NacPlace) a session is numbering."""
    if kind == "SLC":
        m = re.match(r"N(\d+)L(\d+)$", session.prefix or "")
        return ci.SlcPlace(slc_session.doc, session.reader, int(m.group(1)), int(m.group(2))) if m else None
    st = session.state[kind]
    return ci.NacPlace(nva.doc, kind, st["source"], st["circuit"])


def next_text(kind, session):
    """The next address(es) the session will give, e.g. 'N1L2M005 / N1L2D010' or 'N1-2.4'."""
    if kind == "SLC":
        return " / ".join(session.address(k, session.next[k]) for k in slc.KINDS)
    return session.address(kind, session.state[kind]["next"])


def keeps_address(kind, session, place, el):
    """True for a picked device already on the session's circuit before the new numbers (the device continued
    from, or one numbered lower than where this run starts): it is routed through, not readdressed."""
    if session.anchor is not None and ec.pick_key(el) == ec.pick_key(session.anchor):
        return True
    if place is None:
        return False
    pos = place.positions(el)
    if kind == "SLC":
        return any(hi < session.start[k] for k, (_lo, hi) in pos.items())
    return any(hi < session.state[kind]["start"] for _k, (_lo, hi) in pos.items())


def conduit_circuit(kind, session, conduits):
    """[(conduit parameter, text)]: the session's circuit on the new conduit (NAC / Voice: Notification Circuit,
    keeping the other kind's circuit on a conduit that carries both)."""
    name = nva.nv.CONDUIT_PARAM_NAMES.get(kind)
    if kind == "SLC" or not name:
        return []
    st = session.state[kind]
    text = nva.nv.fmt_conduit(kind, st["source"], st["circuit"])
    out = []
    for c in conduits:
        p = nva.nv.get_param(c, name)
        if p is not None and not p.IsReadOnly:
            out.append((p, nva.nv.merge_conduit_value(p.AsString(), kind, text)))
    return out


def address_in_order(kind, session, devices, conduits=()):
    """Addresses the devices in this order with the session's rules (Auto Circuit Config): SLC one device at a
    time (a device whose count is asked about is shown first); NAC / Voice all in one save, with the circuit on
    the new conduit. Devices of the other system and Head End devices are skipped, as in Readdress."""
    if kind == "SLC":
        session.following = True    # the tool found the device: a question about it shows which one it is

        def one(el):
            session.current = el
            return bool(session.address_device(el))
        try:
            # one device per transaction (a device can stop to ask for its count), under a progress bar
            if ec.with_progress(devices, one, session_title(kind), "addressing device") == "cancelled":
                raise ec.ToolCancelled()
        finally:
            session.following = False
        return
    nv = nva.nv
    items = []
    for el in devices:
        i, key = ec.eid_int(el.Id), nv.family_key(nva.doc, el)
        label = session.device_label(el, key, show=True)
        if label is None:
            config_type = rules.device_type(session.cfg, key)
            if config_type in cc.SLC_TYPES:
                session.not_this_run.append((i, key, config_type))
            elif not nv.kinds_on_element(el):
                session.problems.append("%s (element %d): no writable NAC Address or Voice Address parameter. "
                                        "Skipped." % (key, i))
            continue
        if label == nv.HEAD_END:
            session.head_end[i] = key
            continue
        if kind not in nv.TYPE_KINDS[label]:
            session.not_this_run.append((i, key, label))
            continue
        targets, missing = session.targets_for(el, [kind])
        if missing:
            session.problems.append("%s (element %d): defined as %s but has no writable %s. Skipped."
                                    % (key, i, label, " / ".join(missing)))
            continue
        items.append((el, key, targets))
    if not items:
        return
    error = session.write(items, "%s devices" % nva.TITLE, conduit_circuit(kind, session, conduits))
    if error:
        session.problems.append("Nothing was addressed: %s" % error)


def session_title(kind):
    return TITLES[kind]


def finish_session(kind, session):
    """NAC / Voice: the EOL and the circuit totals of every circuit the run changed."""
    if kind == "SLC":
        return
    try:
        session.set_eol()
    except Exception as ex:
        session.problems.append("EOL parameters were not set: %s" % ex)


# ---------- Reroute and Readdress - New Conduit Route ----------
def reroute_new(kind, cfg):
    """Starts like Readdress (which loop / circuit), then the devices are picked in order, conduit is routed
    through them as Route Conduit does, and the connected devices are addressed in the order they were picked.
    Continuing from a selected device starts the route at that device. A picked device already on the circuit
    before the new numbers keeps its address. One run is one Undo."""
    title = TITLES[kind]
    doc, uidoc = revit.doc, revit.uidoc
    cr.bind(doc, uidoc, title)
    session = start_session(kind, cfg, title)
    if session is None:
        return
    elems = cr.pick_chain(title)
    if not elems:
        return
    anchor = session.anchor
    if anchor is not None and ec.pick_key(elems[0]) != ec.pick_key(anchor):
        elems = [anchor] + elems        # the route starts at the device continued from
    group = TransactionGroup(doc, "%s - %s" % (title, REROUTE))
    group.Start()
    result = None
    try:
        created = []
        result = route_devices(doc, cfg, elems, title, fixed=[anchor], created=created)
        if result is not None and result["made"]:
            connected = result["seq"][:result["made"] + 1]
            place = session_place(kind, session)
            kept = [el for el in connected if keeps_address(kind, session, place, el)]
            kept_keys = set(ec.pick_key(el) for el in kept)
            session.runs.append("Conduit routed in order of selection: %d of %d link(s), %d conduit segment(s)"
                                % (result["made"], result["total"], len(created)))
            if kept:
                session.runs.append("Routed through, keeping their addresses: element(s) %s"
                                    % ", ".join(str(ec.eid_int(el.Id)) for el in kept))
            address_in_order(kind, session, [el for el in connected if ec.pick_key(el) not in kept_keys], created)
            finish_session(kind, session)
    except ec.ToolCancelled:
        drop_run(group)             # cancelled from a progress bar: undo the whole run
        return
    except Exception as ex:
        session.problems.append("Stopped by an unexpected error: %s" % ex)
    finally:
        keep_run(group)
    if result is not None and result["problem"]:
        ec.alert(result["problem"], title=title)
    if result is not None:
        session.report()
        offer_tags(kind, cfg, session)


# ---------- Add to Existing Circuit (Route Conduit, and Reroute and Readdress) ----------
def add_to_circuit(kind, cfg, numbering=None):
    """Pick the new devices in order, then where they go: after a device on the circuit (or its tag), or into a
    run of conduit. The conduit between that device and the next one is removed and new conduit runs through the
    new devices back to the next one; at the end of a run, it runs on from the device. numbering None (Route
    Conduit): no address changes. AFTER_HIGHEST: the new devices are addressed after the highest address on the
    circuit. READDRESS_FULL: the new devices are numbered right after the device they follow, then every device
    after them on the conduit is renumbered. One run is one Undo; if the new devices can't be joined back to the
    next device, nothing is changed."""
    title = TITLES[kind]
    doc, uidoc = revit.doc, revit.uidoc
    cr.bind(doc, uidoc, title)
    new = cr.pick_chain(title, min_picks=1, noun="new device")
    if not new:
        return
    insert = ci.pick_where(doc, uidoc, kind, new, title)
    if insert is None:
        return
    session, members = None, []
    if numbering:
        started = numbering_session(kind, cfg, title, insert, numbering)
        if started is None:
            return
        session, members = started
    if not ec.alert(confirm_text(kind, insert, new, numbering, session, members), title=title, yes=True, no=True):
        return

    what = REROUTE if numbering else ROUTE
    group = TransactionGroup(doc, "%s - %s - %s" % (title, what, ADD_TO_CIRCUIT))
    group.Start()
    result = None
    try:
        result = build_insert(doc, cfg, title, kind, insert, new, session, members)
    except ec.ToolCancelled:
        result = None               # cancelled from a progress bar: the finally undoes the whole run
        return
    except Exception as ex:
        ec.alert("Stopped by an unexpected error, so nothing was changed:\n\n%s" % ex, title=title)
        result = None
    finally:
        if result is not None:
            keep_run(group)
        else:
            drop_run(group)
    if result is not None:
        insert_report(kind, title, what, insert, result, session)
        offer_tags(kind, cfg, session)


def numbering_session(kind, cfg, title, insert, numbering):
    """(session, devices after the new ones to renumber) for Reroute and Readdress, or None if cancelled. On a
    known circuit the numbers come from it; where no device around the insert has an address of this kind, the
    loop / circuit is asked for as Readdress asks."""
    place = insert.place
    if place is None:
        session = start_session(kind, cfg, title)
        return (session, []) if session is not None else None
    highest = place.highest()
    members = []
    if numbering == READDRESS_FULL:
        members = insert.members()
        first = ci.start_after(place.positions(insert.anchor), [place.positions(m) for m in members], highest,
                               place.kinds)
        how = "element %d (Add to Existing Circuit: readdressed from there)" % ec.eid_int(insert.anchor.Id)
    else:
        first = ci.after_highest(highest, place.kinds)
        how = "element %d (Add to Existing Circuit: after the highest address)" % ec.eid_int(insert.anchor.Id)
    session = session_on(kind, cfg, title, place, first, insert.anchor, how)
    return (session, members) if session is not None else None


def not_reached(insert, members):
    """Devices on the circuit numbered after the anchor that are not on the conduit after it: Readdress full
    circuit can't renumber them (they keep their addresses and may then repeat a number)."""
    place = insert.place
    pa = place.positions(insert.anchor) if place is not None else {}
    if not pa:
        return []
    seen = set(ec.eid_int(e.Id) for e in members) | set([ec.eid_int(insert.anchor.Id)])
    return [el for el in place.members()
            if ec.eid_int(el.Id) not in seen and ci.compare(pa, place.positions(el)) == 1]


def confirm_text(kind, insert, new, numbering, session, members):
    lines = ["Add %d new device(s) after %s" % (len(new), ci.label(insert.anchor))]
    if insert.next is not None:
        lines[0] += " and before %s." % ci.label(insert.next)
        lines.append("The conduit between them (%d conduit / fitting element(s)) is removed and new conduit runs "
                     "through the new devices in the order you picked them. If the route can't reach %s, nothing "
                     "is changed." % (len(insert.path), ci.label(insert.next)))
    else:
        lines[0] += ", at the end of the run: new conduit runs from it through the new devices."
    if not numbering:
        lines.append("No addresses change.")
    elif numbering == AFTER_HIGHEST or not members:
        lines.append("The new devices are addressed from %s; no other device changes." % next_text(kind, session))
    else:
        lines.append("The new devices are addressed from %s, then the %d device(s) after them on the conduit are "
                     "renumbered." % (next_text(kind, session), len(members)))
        missed = not_reached(insert, members)
        if missed:
            lines.append("%d device(s) numbered after %s are not on this conduit run, so they keep their addresses "
                         "(numbers may then repeat): element(s) %s." % (
                             len(missed), ci.label(insert.anchor),
                             ", ".join(str(ec.eid_int(e.Id)) for e in missed[:10])))
    return "\n\n".join(lines) + "\n\nContinue?"


def notification_value(path):
    """The Notification Circuit written on the conduit an insert removes (kept on the new conduit), or ''."""
    for el in path:
        if isinstance(el, Conduit):
            p = nva.nv.get_param(el, "Notification Circuit")
            if p is not None and p.AsString():
                return p.AsString()
    return ""


def build_insert(doc, cfg, title, kind, insert, new, session, members):
    """Removes the conduit between the anchor and the next device, routes through the new devices and addresses
    them (and the devices after them). Returns what happened, or None to undo the whole run."""
    anchor, nxt = insert.anchor, insert.next
    default_type = doc.GetElement(insert.conduit.GetTypeId()) if insert.conduit is not None else None
    circuit_value = notification_value(insert.path)
    if insert.path:
        ids = List[ElementId]([e.Id for e in insert.path])
        error = ec.commit(Transaction(doc, "%s: remove the conduit for the new devices" % title),
                          lambda: doc.Delete(ids))
        if error:
            ec.alert("The conduit between %s and %s could not be removed: %s\n\nNothing was changed."
                     % (ci.label(anchor), ci.label(nxt), error), title=title)
            return None
    chain = [anchor] + list(new) + ([nxt] if nxt is not None else [])
    created = []
    result = route_devices(doc, cfg, chain, title, fixed=[anchor, nxt], default_type=default_type,
                           allow_partial=nxt is None, created=created)
    if result is None:
        return None
    if nxt is not None and result["made"] < result["total"]:
        ec.alert("%s\n\nThe new devices have to be joined back to %s, so nothing was changed (the removed conduit "
                 "is back)." % (result["problem"] or "The route could not be completed.", ci.label(nxt)), title=title)
        return None
    if not result["made"]:
        ec.alert("%s\n\nNothing was changed." % (result["problem"] or "No conduit was created."), title=title)
        return None
    ends = set(ec.pick_key(e) for e in (anchor, nxt) if e is not None)
    connected = [e for e in result["seq"][:result["made"] + 1] if ec.pick_key(e) not in ends]
    skipped = [e for e in new if ec.pick_key(e) not in set(ec.pick_key(c) for c in connected)]
    kept = 0
    if circuit_value and created:
        def one(c):
            p = nva.nv.get_param(c, "Notification Circuit")
            if p is not None and not p.IsReadOnly:
                p.Set(circuit_value)
        done = ec.change_in_groups(doc, [(circuit_value, created)], one, title, "conduit circuit",
                                   name="%s: Notification Circuit on the new conduit" % title)
        if done.cancelled:
            raise ec.ToolCancelled()
        if done.ok:
            kept = len(created)
    if session is not None:
        session.runs.append("Conduit: %d link(s), %d conduit segment(s) through the new device(s)%s"
                            % (result["made"], len(created),
                               ", replacing %d conduit / fitting element(s)" % len(insert.path) if insert.path else ""))
        connected_keys = set(ec.pick_key(e) for e in connected)
        todo = connected + [m for m in members if ec.pick_key(m) not in connected_keys]
        address_in_order(kind, session, todo, created)
        finish_session(kind, session)
    return {"made": result["made"], "total": result["total"], "created": len(created), "connected": connected,
            "skipped": skipped, "removed": len(insert.path), "circuit_value": circuit_value if kept else "",
            "problem": result["problem"]}


def insert_report(kind, title, what, insert, result, session):
    output = script.get_output()
    output.print_md("### %s - %s - %s" % (title, what, ADD_TO_CIRCUIT))
    where = ("between %s and %s" % (ci.label(insert.anchor), ci.label(insert.next)) if insert.next is not None
             else "after %s, at the end of the run" % ci.label(insert.anchor))
    output.print_md("- Added %s" % where)
    if result["removed"]:
        output.print_md("- Removed %d conduit / fitting element(s) between them" % result["removed"])
    output.print_md("- Conduit: %d of %d link(s), %d conduit segment(s)"
                    % (result["made"], result["total"], result["created"]))
    output.print_md("- New devices connected: **%d**" % len(result["connected"]))
    for el in result["connected"]:
        output.print_md("    - %s" % ci.label(el))
    if result["skipped"]:
        output.print_md("- New devices not connected (skipped):")
        for el in result["skipped"]:
            output.print_md("    - %s" % ci.label(el))
    if result["circuit_value"]:
        output.print_md("- Notification Circuit on the new conduit: %s (as on the conduit it replaced)"
                        % result["circuit_value"])
    if result["problem"]:
        output.print_md("- %s" % result["problem"])
    if session is not None:
        session.report()
