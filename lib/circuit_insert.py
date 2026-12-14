# -*- coding: utf-8 -*-
# circuit_insert module - version v3
# Change log (last change first):
#   v3 - Auto Circuit - SLC v14 / NAC v13 / Voice v13: cancel check: "Cancel <tool>?" (Yes, Cancel / No, Continue),
#        only where cancelling ends the tool; checks name the tool
#   v2 - Auto Circuit - SLC / NAC / Voice: cancel check: closing or Esc on a popup that ends the tool asks 'Cancel
#        <tool>?' (Cancel the Tool / Go Back) first, via ew_common's choose / select_from_list / ask_string /
#        pick_or_cancel / until_answered.
#   v1 - Auto Circuit - SLC v10 / NAC v9 / Voice v9: Add to Existing Circuit - where new devices go on a circuit
#        (after a device, or into a run of conduit), which way the circuit runs, and the numbers to carry on from.
"""Add to Existing Circuit (Auto Circuit - SLC / NAC / Voice): where the new devices go on a circuit that is already
in the project.

The user picks the device the new devices go after (or its tag), or a conduit on the run to add them into. The
circuit's addresses tell which way it runs (the device after the anchor has the higher number); where they can't,
the user is asked. The insert is described by an Insert: the anchor, the device after it (None at the end of a
run), the conduit and fittings between them (removed and rerouted through the new devices) and the devices after
the anchor along the conduit, in order.

Place (SlcPlace / NacPlace) reads where a device sits on one circuit (SLC loop N#L#, or NAC / Voice circuit N#-# /
V#-#) and the numbers to carry on from; the comparisons and numbers are plain functions, tested outside Revit."""
from pyrevit import forms
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException
from Autodesk.Revit.DB import ElementId
from Autodesk.Revit.DB.Electrical import Conduit
from System.Collections.Generic import List

import ew_common as ec        # shared helpers (lib/ew_common.py)
import conduit_trace as ct    # following conduit (lib/conduit_trace.py)
import slc_addressing as slc
import nac_voice_types as nv


# ---------- Plain comparisons (no Revit) ----------
def compare(pa, pe):
    """Which way two devices sit on a circuit, from their positions {kind: (lowest, highest)}: 1 if the second
    comes after the first, -1 if before, 0 if it can't be told (no kind in common, or the same numbers)."""
    for kind in sorted(pa):
        if kind in pe:
            if pe[kind][0] > pa[kind][1]:
                return 1
            if pe[kind][1] < pa[kind][0]:
                return -1
    return 0


def start_after(anchor_pos, member_positions, highest, kinds):
    """{kind: first number} to number the new devices from, right after the anchor, when everything after it is
    renumbered (Readdress full circuit). A kind the anchor has carries on after the anchor's highest number; a kind
    it hasn't carries on from the first device after it that has one (it and everything after it is renumbered),
    else after the circuit's highest (highest: {kind: number or None})."""
    out = {}
    for kind in kinds:
        if kind in anchor_pos:
            out[kind] = anchor_pos[kind][1] + 1
            continue
        lows = [pos[kind][0] for pos in member_positions if kind in pos]
        out[kind] = min(lows) if lows else (highest.get(kind) or 0) + 1
    return out


def after_highest(highest, kinds):
    """{kind: first number} after the circuit's highest numbers (Address after the highest address)."""
    return dict((kind, (highest.get(kind) or 0) + 1) for kind in kinds)


def downstream_sides(signs_per_side):
    """Which runs leaving the anchor go downstream, from each side's comparisons with the anchor (a list per side
    of 1 / -1 / 0 for the circuit's devices on it). A side with a device numbered before the anchor is upstream.
    Returns the indexes of the downstream sides: one where only one has a device after the anchor."""
    sides = [k for k, signs in enumerate(signs_per_side) if signs and -1 not in signs]
    after = [k for k in sides if 1 in signs_per_side[k]]
    if len(sides) > 1 and len(after) == 1:
        return after
    return sides


# ---------- Where a device sits on one circuit ----------
class SlcPlace(object):
    """One SLC loop (N#L#)."""
    kinds = slc.KINDS

    def __init__(self, doc, reader, n, l):
        self.doc, self.reader, self.n, self.l = doc, reader, n, l
        self.prefix = "N%dL%d" % (n, l)

    @classmethod
    def of(cls, doc, reader, el):
        """The loop a device's first address is on, or None."""
        found = slc.device_addresses(reader, el)
        return cls(doc, reader, found[0], found[1]) if found else None

    def label(self):
        return self.prefix

    def positions(self, el):
        out = {}
        for _pos, p in self.reader.get(el):
            parsed = slc.parse_address(p.AsString())
            if not parsed or (parsed[0], parsed[1]) != (self.n, self.l):
                continue
            kind, number = parsed[2], parsed[3]
            lo, hi = out.get(kind, (number, number))
            out[kind] = (min(lo, number), max(hi, number))
        return out

    def highest(self):
        for loop in slc.scan_loops(self.doc, self.reader):
            if (loop["n"], loop["l"]) == (self.n, self.l):
                return dict(loop["last"])
        return {}

    def address_text(self, kind, number):
        return slc.fmt_address(self.prefix, kind, number)

    def describe(self, el):
        pos = self.positions(el)
        return ", ".join("%s to %s" % (self.address_text(k, pos[k][0]), self.address_text(k, pos[k][1]))
                         if pos[k][0] != pos[k][1] else self.address_text(k, pos[k][0])
                         for k in self.kinds if k in pos)

    def members(self):
        return [el for el in slc.device_instances(self.doc) if self.positions(el)]


class NacPlace(object):
    """One NAC (kind "N") or Voice (kind "V") circuit."""
    def __init__(self, doc, kind, source, circuit):
        self.doc, self.kind, self.source, self.circuit = doc, kind, source, circuit
        self.kinds = [kind]

    @classmethod
    def of(cls, doc, kind, el):
        parsed = nv.address_on(el, kind)
        return cls(doc, kind, parsed[0], parsed[1]) if parsed else None

    def label(self):
        return nv.fmt_circuit(self.kind, self.source, self.circuit)

    def positions(self, el):
        parsed = nv.address_on(el, self.kind)
        if parsed and (parsed[0], parsed[1]) == (self.source, self.circuit):
            return {self.kind: (parsed[2], parsed[2])}
        return {}

    def highest(self):
        found = nv.scan_existing(self.doc, [self.kind])[self.kind]
        return {self.kind: found.get((self.source, self.circuit))}

    def address_text(self, kind, number):
        return nv.fmt_address(kind, self.source, self.circuit, number)

    def describe(self, el):
        pos = self.positions(el)
        return self.address_text(self.kind, pos[self.kind][0]) if pos else ""

    def members(self):
        return [el for el in nv.all_devices(self.doc) if self.positions(el)]


def place_of(doc, kind, el, reader=None):
    """The circuit of the tool's kind a device is on (SlcPlace / NacPlace), or None."""
    if el is None:
        return None
    if kind == "SLC":
        return SlcPlace.of(doc, reader or slc.AddressParamReader(), el)
    return NacPlace.of(doc, kind, el)


# ---------- The insert ----------
class Insert(object):
    """Where new devices go: after `anchor`; before `next` (None: at the end of the run, nothing removed), with
    `path` the conduit and fittings between them (removed) and `after` the devices after the anchor along the
    conduit, in order (next first). `place`: the circuit (SlcPlace / NacPlace) or None if none is known."""
    def __init__(self, anchor, nxt=None, path=(), after=(), place=None, conduit=None):
        self.anchor, self.next, self.path, self.after, self.place = anchor, nxt, list(path), list(after), place
        self.conduit = conduit      # a conduit on the run that is replaced (its type is the default for the new runs)

    def members(self):
        """The devices after the anchor that are on the circuit, in order (renumbered by Readdress full circuit)."""
        if self.place is None:
            return []
        return [el for el in self.after if self.place.positions(el)]


def label(el):
    try:
        return "%s (element %d)" % (ec.family_key(el.Document, el), ec.eid_int(el.Id))
    except Exception:
        return "element %d" % ec.eid_int(el.Id)


def _short(place, el):
    text = place.describe(el) if place is not None else ""
    return "element %d (%s)" % (ec.eid_int(el.Id), text or ec.family_key(el.Document, el))


def _show(doc, uidoc, els):
    """Select the elements with all of their tags, so the pick shows in the view."""
    try:
        ids = ec.with_tags(doc, [e for e in els if e is not None], doc.ActiveView)
        if ids:
            uidoc.Selection.SetElementIds(List[ElementId](ids))
            uidoc.RefreshActiveView()
    except Exception:
        pass


PICK_PROMPT = ("Select the device the new device(s) go after (or its tag), or a conduit on the run to add them "
               "into - Esc to cancel")
AT_END = "After %s, at the end of the run (no conduit is removed)"
BETWEEN = "Between %s and %s (the conduit between them is rerouted)"


def pick_where(doc, uidoc, kind, new, title):
    """Asks where the new devices go. Returns an Insert, or None if cancelled."""
    new_keys = set(ec.pick_key(e) for e in new)
    reader = slc.AddressParamReader() if kind == "SLC" else None
    while True:
        ref = ec.pick_or_cancel(lambda: uidoc.Selection.PickObject(ObjectType.Element, ec.DeviceOrTagFilter(conduit=True),
                                                                   PICK_PROMPT), title)
        if ref is None:
            return None
        picked = doc.GetElement(ref.ElementId)
        if isinstance(picked, Conduit):
            insert, why = _into_run(doc, uidoc, kind, picked, reader, title)
        else:
            anchor = ec.resolve_device(picked)
            if anchor is None:
                forms.toast("Selection is not a Fire Alarm Device, a tag hosted to one, or a conduit.", title=title)
                continue
            _show(doc, uidoc, [anchor])
            try:
                insert, why = _after_device(doc, kind, anchor, reader, title)
            except _NoInsert as ex:
                insert, why = None, str(ex)
        if why:
            ec.alert(why, title=title)
            continue
        if insert is None:
            continue    # a question was cancelled: pick again
        ends = [insert.anchor] + ([insert.next] if insert.next is not None else []) + insert.after
        if any(ec.pick_key(e) in new_keys for e in ends):
            ec.alert("One of the new devices is already on this run (%s or after it). Pick devices that aren't on "
                     "the circuit yet, or a different place to add them." % label(insert.anchor), title=title)
            continue
        _show(doc, uidoc, [insert.anchor] + ([insert.next] if insert.next is not None else []))
        return insert


def _after_device(doc, kind, anchor, reader, title):
    """(Insert, None), (None, reason), or (None, None) if the user cancelled a question."""
    sides = []
    for c in ct.conduits_leaving(anchor):
        order, problem = ct.follow(doc, anchor, c, ec.is_device)
        if problem or not order:
            continue
        if any(ec.eid_int(order[0].Id) == ec.eid_int(sd["order"][0].Id) for sd in sides):
            continue    # the same run, reached through another conduit
        sides.append({"conduit": c, "order": order})
    place = place_of(doc, kind, anchor, reader)
    if place is None:
        for sd in sides:
            for el in sd["order"]:
                place = place_of(doc, kind, el, reader)
                if place is not None:
                    break
            if place is not None:
                break

    pa = place.positions(anchor) if place is not None else {}
    if pa:
        signs = [[compare(pa, place.positions(el)) for el in sd["order"] if place.positions(el)] for sd in sides]
        downstream = [sides[k] for k in downstream_sides(signs)]
        options = downstream
        if len(downstream) <= 1:
            # The anchor's circuit says which way it runs: after the anchor, or at the end of the run.
            return _make_insert(anchor, downstream[0] if downstream else None, place), None
    else:
        options = sides
        if not sides:
            return Insert(anchor, place=place), None
    labels, chosen = [], {}
    for sd in options:
        text = BETWEEN % (_short(place, anchor), _short(place, sd["order"][0]))
        labels.append(text)
        chosen[text] = sd
    end_text = AT_END % _short(place, anchor)
    labels.append(end_text)
    choice = ec.choose(labels, message="%s: where do the new devices go?" % title, tool=title)
    if not choice:
        return None, None
    return _make_insert(anchor, chosen.get(choice), place), None


def _make_insert(anchor, side, place):
    if side is None:
        return Insert(anchor, place=place)
    nxt = side["order"][0]
    path, why = ct.run_between(anchor, nxt, side["conduit"])
    if why:
        raise _NoInsert("The new devices can't go between %s and %s: %s.\n\nPick a device on a straight run of "
                        "conduit, or the conduit itself." % (label(anchor), label(nxt), why))
    return Insert(anchor, nxt, path, side["order"], place, side["conduit"])


class _NoInsert(Exception):
    pass


def _into_run(doc, uidoc, kind, conduit, reader, title):
    """A conduit picked: the new devices go into its run, between the two devices it joins."""
    run, ends, why = ct.run_ends(conduit)
    if why:
        return None, "The new devices can't go into that conduit: %s." % why
    devices = [e for e in ends if ec.is_device(e)]
    if len(devices) != 2:
        return None, ("That run of conduit doesn't join two Fire Alarm Devices (it ends at %s), so there is nowhere "
                      "to add the new devices on it. Pick the device they go after instead."
                      % " and ".join(label(e) for e in ends))
    a, b = devices
    _show(doc, uidoc, [a, b])
    place = place_of(doc, kind, a, reader) or place_of(doc, kind, b, reader)
    sign = compare(place.positions(a), place.positions(b)) if place is not None else 0
    if sign == -1:
        a, b = b, a
    elif sign == 0:
        one, two = "From %s to %s" % (_short(place, a), _short(place, b)), \
                   "From %s to %s" % (_short(place, b), _short(place, a))
        choice = ec.choose(
            [one, two], message="%s: which way does the circuit run? The new devices go in that order." % title,
            tool=title)
        if not choice:
            return None, None
        if choice == two:
            a, b = b, a
    order, problem = ct.follow(doc, a, conduit, ec.is_device)
    if problem or not order:
        order = [b]
    return Insert(a, b, run, order, place, conduit), None

