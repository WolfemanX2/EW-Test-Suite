# -*- coding: utf-8 -*-
# conduit_trace module - version v17
# Change log (last change first):
#   v17 - Fix (Cancel on progress bars - Auto Circuit, VESDA tools, risers): connected_elements calls
#         ec.check_cancel, so a Cancel click is handled during a long trace, not only after it.
#   v16 - Optimization check (Auto-Aspire v28 / VESDA Sampling Address v26 / VESDA Pipe Swap v21): the 1/2" check
#         only looks at pipe-type elements (pipes, flex, fittings, accessories, devices, equipment, generic
#         models) instead of everything in the box; piping_connectors remembered inside a link_cache.
#   v15 - Auto-Aspire v26 / VESDA Sampling Address / VESDA Pipe Swap: PIPE_GAP 1/2" (was 1").
#   v14 - Auto-Aspire v25 / VESDA Sampling Address / VESDA Pipe Swap: piping_connectors - a family's own pipe
#         connectors plus those of the shared families nested in it; connected_elements (piping) reads them all and
#         merges ports at the same spot, so a pipe joined to a nested part is found from the family too (the run
#         no longer stops there).
#   v13 - VESDA Pipe Swap v17 / VESDA Sampling Address v19 / Auto-Aspire v17: with the piping domain, a shared
#         family nested in another family is never part of a run - an element joined to it (or found by the 1"
#         check) counts as joined to the family it's nested in, and a family's own nested parts are left out.
"""Follows conduit from one device to the devices downstream of it, in order of connection.

The one copy of the conduit tracing: used by Address NAC / Voice, Address SLC (through slc_addressing),
Auto-Circuit and SLC Riser (through slc_riser). Only conduit of the chosen type(s) is followed (by default the
type of the picked conduit); fittings, boxes and devices are passed through. Where the conduit splits, the tee
rule shared with SLC Riser decides the order (riser_layout.tee_order)."""
from Autodesk.Revit.DB import BuiltInCategory, BuiltInParameter, Domain, ConnectorType, ElementId
from Autodesk.Revit.DB.Electrical import Conduit

from riser_layout import tee_order     # the tee rule, shared with SLC Riser
import ew_common as ec        # shared helpers (lib/ew_common.py)


eid_int = ec.eid_int            # from ew_common


CONDUIT = Domain.DomainCableTrayConduit
PIPING = Domain.DomainPiping
PIPE_GAP = 0.5 / 12.0           # feet (1/2"): VESDA pipe ends this close count as joined (gap=PIPE_GAP)


def conduit_connectors(el, domain=CONDUIT):
    """Conduit connectors of a conduit, fitting or family instance (or, with domain=PIPING, its pipe connectors)."""
    cm = None
    try:
        cm = el.ConnectorManager                # conduit
    except Exception:
        pass
    if cm is None:
        try:
            cm = el.MEPModel.ConnectorManager   # devices, fittings, boxes, panels
        except Exception:
            cm = None
    if cm is None:
        return []
    out = []
    for c in cm.Connectors:
        try:
            if c.Domain == domain:
                out.append(c)
        except Exception:
            pass
    try:
        out.sort(key=lambda c: c.Id)
    except Exception:
        pass
    return out


_PIPING_FILTER = []      # built once: the categories a pipe can be joined to


def _near_filter(domain):
    """For piping, a quick category filter (pipes, flex, fittings, accessories, devices, equipment, generic models),
    so the gap check skips walls, ceilings, rooms ... in its box. None for other domains."""
    if domain != PIPING:
        return None
    if not _PIPING_FILTER:
        from Autodesk.Revit.DB import BuiltInCategory, ElementMulticategoryFilter
        from System.Collections.Generic import List
        cats = List[BuiltInCategory]()
        for name in ("OST_PipeCurves", "OST_FlexPipeCurves", "OST_PipeFitting", "OST_PipeAccessory",
                     "OST_FireAlarmDevices", "OST_MechanicalEquipment", "OST_SpecialityEquipment",
                     "OST_PlumbingFixtures", "OST_GenericModel"):
            try:
                cats.Add(getattr(BuiltInCategory, name))
            except Exception:
                pass
        _PIPING_FILTER.append(ElementMulticategoryFilter(cats))
    return _PIPING_FILTER[0]


def _in_box(doc, box, domain):
    """Element instances whose bounding box meets box (only pipe-type categories for piping)."""
    from Autodesk.Revit.DB import FilteredElementCollector, BoundingBoxIntersectsFilter
    collector = FilteredElementCollector(doc)
    cats = _near_filter(domain)
    if cats is not None:
        collector = collector.WherePasses(cats)
    return collector.WherePasses(BoundingBoxIntersectsFilter(box)).WhereElementIsNotElementType()


def open_ends_near(el, connector, gap, domain=CONDUIT):
    """Elements (not el) with a connector of the domain that isn't connected, within gap (feet) of connector: the
    pipe or fitting an open end almost meets."""
    from Autodesk.Revit.DB import Outline, XYZ
    try:
        o = connector.Origin
        box = Outline(o - XYZ(gap, gap, gap), o + XYZ(gap, gap, gap))
        found = _in_box(el.Document, box, domain)
    except Exception:
        return []
    own, out = eid_int(el.Id), []
    for e in found:
        if eid_int(e.Id) == own:
            continue
        for c in conduit_connectors(e, domain):
            try:
                if not c.IsConnected and c.Origin.DistanceTo(o) <= gap + 1e-9:
                    out.append(e)
                    break
            except Exception:
                pass
    return out


def segment_distance(p, a, b):
    """(distance from point p to the segment a-b, position along it 0..1); points have X, Y, Z."""
    d = (b.X - a.X, b.Y - a.Y, b.Z - a.Z)
    v = (p.X - a.X, p.Y - a.Y, p.Z - a.Z)
    length2 = d[0] * d[0] + d[1] * d[1] + d[2] * d[2]
    t = 0.0 if length2 <= 1e-12 else max(0.0, min(1.0, (v[0] * d[0] + v[1] * d[1] + v[2] * d[2]) / length2))
    q = (v[0] - t * d[0], v[1] - t * d[1], v[2] - t * d[2])
    return (q[0] * q[0] + q[1] * q[1] + q[2] * q[2]) ** 0.5, t


def in_line(direction, a, b, tolerance=0.9):
    """True when direction (X, Y, Z, unit) runs along the segment a-b (|cos| of the angle at least tolerance)."""
    d = (b.X - a.X, b.Y - a.Y, b.Z - a.Z)
    length = (d[0] * d[0] + d[1] * d[1] + d[2] * d[2]) ** 0.5
    if length <= 1e-9:
        return False
    return abs(direction.X * d[0] + direction.Y * d[1] + direction.Z * d[2]) / length >= tolerance


def _line_ends(el):
    """End points of a straight pipe or conduit (its location line), or None for fittings, devices and flex."""
    try:
        curve = el.Location.Curve
        curve.Direction                         # only a Line has one
        return curve.GetEndPoint(0), curve.GetEndPoint(1)
    except Exception:
        return None


def _nearest(el, point, domain):
    """el's connector of the domain nearest point, or None."""
    best = None
    for c in conduit_connectors(el, domain):
        try:
            d = c.Origin.DistanceTo(point)
            if best is None or d < best[0]:
                best = (d, c)
        except Exception:
            pass
    return best[1] if best else None


def overlaps_near(el, connector, gap, domain=CONDUIT):
    """A fitting's open port and a straight pipe whose centre line passes within gap of it, in line with the port,
    whose nearer end is open (the pipe runs into, or stops short inside, the fitting): from the fitting's port the
    pipe, from the pipe's open end the fitting."""
    from Autodesk.Revit.DB import Outline, XYZ
    own, out = eid_int(el.Id), []
    try:
        o = connector.Origin
        g = XYZ(gap, gap, gap)
        ends = _line_ends(el)
        if ends is None:
            box = Outline(o - g, o + g)
        else:
            bb = el.get_BoundingBox(None)
            box = Outline(bb.Min - g, bb.Max + g)
        found = _in_box(el.Document, box, domain)
    except Exception:
        return []
    for e in found:
        try:
            if eid_int(e.Id) == own:
                continue
            other = _line_ends(e)
            if ends is None and other is not None:          # fitting port -> pipe through it
                a, b = other
                if segment_distance(o, a, b)[0] <= gap + 1e-9 and in_line(connector.CoordinateSystem.BasisZ, a, b) \
                        and not getattr(_nearest(e, o, domain), "IsConnected", True):
                    out.append(e)
            elif ends is not None and other is None:        # pipe end -> fitting port on its line
                a, b = ends
                for c in conduit_connectors(e, domain):
                    if c.IsConnected:
                        continue
                    p = c.Origin
                    if segment_distance(p, a, b)[0] <= gap + 1e-9 and in_line(c.CoordinateSystem.BasisZ, a, b) \
                            and connector.Origin.DistanceTo(p) <= _nearest(el, p, domain).Origin.DistanceTo(p) + 1e-9:
                        out.append(e)
                        break
        except Exception:
            pass
    return out


_links = None       # {(element id, domain, gap): groups} while a link_cache is open


class link_cache(object):
    """with link_cache(): connected_elements answers a repeat question from memory instead of asking Revit again.
    Only around read-only work: the model must not change inside it. Nested ones share the outer cache."""
    def __enter__(self):
        global _links
        self.outer = _links is not None
        if not self.outer:
            _links = {}
        return self

    def __exit__(self, *args):
        global _links
        if not self.outer:
            _links = None
        return False


def piping_connectors(el):
    """[(owner, connector)]: el's own pipe connectors, then those of the shared families nested in it (any depth) -
    a pipe can be joined to a nested part's port instead of the family's own. Remembered inside a link_cache."""
    key = ("ports", eid_int(el.Id))
    if _links is not None and key in _links:
        return list(_links[key])
    out = [(el, c) for c in conduit_connectors(el, PIPING)]
    try:
        todo = list(el.GetSubComponentIds())
    except Exception:
        todo = []
    seen = set()
    while todo:
        sid = todo.pop(0)
        if eid_int(sid) in seen:
            continue
        seen.add(eid_int(sid))
        try:
            sub = el.Document.GetElement(sid)
            out += [(sub, c) for c in conduit_connectors(sub, PIPING)]
            todo += list(sub.GetSubComponentIds())
        except Exception:
            pass
    if _links is not None:
        _links[key] = list(out)
    return out


SAME_SPOT = 0.02      # feet (about 1/4"): a family's port and a nested part's port this close are one port


def _merge_same_spot(ports):
    """[(part id, origin, group)] -> [group]: a nested part's port at the same spot as a port of another part (the
    family's own, say) is one port with it, so the family's open port over a nested part's joined port isn't an
    extra open side. Ports of the same part are never merged (a coupling's two ports can share a point)."""
    merged = []                       # [[part ids, origin, group]]
    for part, origin, group in ports:
        for m in merged:
            try:
                same = part not in m[0] and origin is not None and m[1] is not None \
                    and origin.DistanceTo(m[1]) <= SAME_SPOT
            except Exception:
                same = False
            if same:
                m[0].add(part)
                m[2] += [e for e in group if e not in m[2]]
                break
        else:
            merged.append([set([part]), origin, list(group)])
    return [g for _, _, g in merged]


def connected_elements(el, domain=CONDUIT, gap=None):
    """One list per conduit connector (or connector of the given domain) of el: the elements physically joined
    to that connector. With gap (feet), a connector that isn't connected gets the elements with an open end within
    gap of it (open_ends_near) or, failing that, a fitting / straight pipe overlap within gap (overlaps_near).
    Piping (the VESDA tools): a shared family nested in another family stands for the family it's nested in, so
    nested parts are never run members; the family's ports include its nested parts' ports (piping_connectors), and
    ports at the same spot are one."""
    own = eid_int(el.Id)
    key = (own, str(domain), gap)
    if _links is not None and key in _links:
        return [list(g) for g in _links[key]]
    ec.check_cancel()       # every trace passes here: a Cancel click on the tool's progress bar is handled mid-trace
    groups, origins, parts = [], [], []
    ports = piping_connectors(el) if domain == PIPING else [(el, c) for c in conduit_connectors(el, domain)]
    for part, c in ports:
        group = []
        try:
            if gap and not c.IsConnected:
                group = open_ends_near(part, c, gap, domain) or overlaps_near(part, c, gap, domain)
            elif c.IsConnected:
                for r in c.AllRefs:
                    try:
                        if r.ConnectorType == ConnectorType.Logical:
                            continue
                        owner = r.Owner
                        if owner is not None and eid_int(owner.Id) != own:
                            group.append(owner)
                    except Exception:
                        pass
        except Exception:
            pass
        groups.append(group)
        parts.append(eid_int(part.Id))
        try:
            origins.append(c.Origin)
        except Exception:
            origins.append(None)
    if domain == PIPING:
        groups = [_unnested(g, own) for g in groups]
        groups = _merge_same_spot(list(zip(parts, origins, groups)))
    if _links is not None:
        _links[key] = [list(g) for g in groups]
    return groups


def _unnested(group, own):
    """The group with each shared family nested in another family replaced by the top-level family it's nested in
    (VESDA runs: nested parts aren't run members); el itself and repeats left out."""
    out, seen = [], set([own])
    for e in group:
        top = ec.root_element(e)
        i = eid_int(top.Id)
        if i not in seen:
            seen.add(i)
            out.append(top)
    return out


def element_type_name(doc, el):
    """Name of an element's type (e.g. the conduit type of a conduit), or ''."""
    try:
        etype = doc.GetElement(el.GetTypeId())
    except Exception:
        return ""
    if etype is None:
        return ""
    try:
        p = etype.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        if p is not None and p.AsString():
            return p.AsString()
    except Exception:
        pass
    try:
        return etype.Name
    except Exception:
        return ""


def trace_downstream(conduit, anchor, ports, allowed, is_device, sort_key=None, prefer=None):
    """Devices reached by following conduit away from the anchor device, in order of connection.

    conduit     id of the conduit that was picked: it gives the direction (and, through `allowed`, the type)
    anchor      id of the device the run starts from; the trace never passes back through it
    ports(i)    -> one list of neighbour ids per conduit connector of element i
    allowed(i)  -> False for an element that must not be followed (a conduit of another type)
    is_device(i)-> True for a device
    sort_key(i) -> optional: orders the tee'd branches by their first device (e.g. its SLC address);
                   None = connector order

    The side of the picked conduit that leads back to the anchor is upstream; everything on the other side
    is downstream. Where the conduit splits, SLC Riser's tee rule decides the order (riser_layout.tee_order):
    the side with the most devices beyond the split is the main run and comes last; the other sides (the tee'd
    branches) come first, each in full, in connector order (or sort_key order). On a tie for the most devices
    the side that comes later is the main run.
    prefer      -> optional ids of devices the user chose (the next device, the last device): at a split, the
                   side holding one of them comes first, ahead of the tee rule, so a run up to them stays on
                   their side of the split.
    Returns (ordered device ids, None), or (None, reason) when the conduit does not lead back to the anchor."""
    def step(i, blocked):
        return [n for group in ports(i) for n in group if n not in blocked and allowed(n)]

    # Which end of the picked conduit leads back to the anchor? (fewest elements in between, if both do)
    ends = [[n for n in group if allowed(n)] for group in ports(conduit)]
    ends = [e for e in ends if e]
    best = None     # (distance, index of the upstream end)
    for index, end in enumerate(ends):
        seen, frontier, distance = set([conduit]), list(end), 0
        seen.update(end)
        while frontier:
            if anchor in frontier:
                if best is None or distance < best[0]:
                    best = (distance, index)
                break
            following = []
            for i in frontier:
                for n in step(i, seen):
                    seen.add(n)
                    following.append(n)
            frontier, distance = following, distance + 1
    if best is None:
        return None, "not connected"
    downstream = [n for index, end in enumerate(ends) if index != best[1] for n in end]

    visited = set([conduit, anchor])
    visited.update(ends[best[1]])
    wanted = set(prefer or ())

    def side_key(sides):
        """Sort value of each side at a split: its connector order, or sort_key of its first device."""
        if sort_key is None:
            return lambda k: k
        return lambda k: (0, sort_key(sides[k][0])) if sides[k] else (1, k)

    def run_from(node):
        """Walk the straight run from node. Returns (devices on it, the ids onward from the split it ends at, or
        None when it just ends)."""
        order = []
        while True:
            visited.add(node)
            if is_device(node):
                order.append(node)
            onward = []
            for n in step(node, visited):
                if n not in onward:
                    onward.append(n)
            if not onward:
                return order, None
            if len(onward) != 1:
                return order, onward
            node = onward[0]

    def merge(order, sides):
        """The sides of a split added to the run before it. The tee rule shared with SLC Riser: the tee'd
        branches first, the main run (most devices) last."""
        ks = tee_order(range(len(sides)), lambda k: len(sides[k]), side_key(sides))
        if wanted:
            # A side holding a device the user chose goes first (the rest keep the tee rule's order).
            ks = [k for k in ks if wanted.intersection(sides[k])] + \
                 [k for k in ks if not wanted.intersection(sides[k])]
        for k in ks:
            order.extend(sides[k])
        return order

    def collect(start):
        """Devices from start onward. Each side of a split is followed in turn, in connector order, and kept on a
        list of open splits rather than by the function calling itself: a run with any number of tees in a row
        can't overflow Revit's stack. Each side is still taken in full before the next is started."""
        order, onward = run_from(start)
        if onward is None:
            return order
        splits = [(order, onward, [])]      # (devices before the split, sides still to follow, sides done)
        while True:
            before, pending, done = splits[-1]
            while pending and pending[0] in visited:
                pending.pop(0)               # reached through an earlier side
            if pending:
                order, onward = run_from(pending.pop(0))
                if onward is not None:
                    splits.append((order, onward, []))
                    continue
                done.append(order)
                continue
            finished = merge(before, done)
            splits.pop()
            if not splits:
                return finished
            splits[-1][2].append(finished)

    order = []
    for n in downstream:
        if n not in visited:
            order.extend(collect(n))
    return order, None


def _type_number(t):
    """A type id as a plain number, from an ElementId or a number, so ids compare the same in any Revit version."""
    return int(eid_int(t)) if isinstance(t, ElementId) else int(t)


class _Graph(object):
    """Elements joined by conduit, read on demand. Only conduit of the chosen types is followed.
    conduit_types: conduit type ids (ElementIds or ints) to follow; None = the type of the picked conduit."""
    def __init__(self, conduit, conduit_types=None):
        if conduit_types:
            self.type_ids = set(_type_number(t) for t in conduit_types)
        else:
            self.type_ids = set([_type_number(conduit.GetTypeId())])
        self.elements, self.port_cache = {}, {}

    def remember(self, el):
        i = eid_int(el.Id)
        self.elements.setdefault(i, el)
        return i

    def ports(self, i):
        if i not in self.port_cache:
            self.port_cache[i] = [[self.remember(e) for e in group]
                                  for group in connected_elements(self.elements[i])]
        return self.port_cache[i]

    def allowed(self, i):
        el = self.elements[i]
        return not isinstance(el, Conduit) or _type_number(el.GetTypeId()) in self.type_ids


def follow(doc, anchor, conduit, is_device, conduit_types=None, sort_key=None, prefer=None):
    """Devices downstream of the anchor device, in order, along conduit of the chosen types (None = the picked
    conduit's type). sort_key(element) optionally orders tee'd branches by their first device. prefer: element
    ids of devices the user chose - at a split their side comes first (see trace_downstream).
    Returns ([elements], None), or (None, reason)."""
    g = _Graph(conduit, conduit_types)
    key = None if sort_key is None else (lambda i: sort_key(g.elements[i]))
    order, problem = trace_downstream(g.remember(conduit), g.remember(anchor), g.ports, g.allowed,
                                      lambda i: is_device(g.elements[i]), key, prefer)
    if problem:
        return None, problem
    return [g.elements[i] for i in order], None


def end_on_its_side(doc, items, item_id, anchor, conduit, is_device, prefer, end_id):
    """items (devices of a run, in any order; item_id(item) -> element id) up to and including the end device,
    in order of connection with the end device's side of every split first (and the prefer devices' side), so the
    run stays on the way to the end device instead of taking a branch the tee rule puts first."""
    order, problem = follow(doc, anchor, conduit, is_device, prefer=set(prefer or ()) | set([end_id]))
    if not problem:
        place = dict((eid_int(el.Id), n) for n, el in enumerate(order))
        items = sorted(items, key=lambda it: place.get(item_id(it), len(place)))
    for n, it in enumerate(items):
        if item_id(it) == end_id:
            return items[:n + 1]
    return items


# ---------- One run of conduit between two devices (Auto Circuit's Add to Existing Circuit) ----------
def _open_ports(ports, i):
    """How many of element i's connectors are joined to something (3 or more = a tee or cross)."""
    return len([g for g in ports(i) if g])


def segment_between(anchor, target, ports, passable):
    """The conduit and fittings joining the anchor device to the target device, in order from the anchor.

    ports(i)    -> one list of neighbour ids per connector of element i
    passable(i) -> True for conduit (of the followed type) and conduit fittings; the way never passes through
                   anything else (a device, a junction box family, conduit of another type)
    Returns ([ids], None), or (None, reason) when they aren't joined by conduit and fittings only, are joined
    directly, or the run splits between them (removing it would cut off the other branch)."""
    parent, frontier, found = {anchor: None}, [anchor], False
    while frontier and not found:
        following = []
        for i in frontier:
            for group in ports(i):
                for n in group:
                    if n in parent:
                        continue
                    if n == target:
                        parent[n] = i
                        found = True
                        continue
                    if not passable(n):
                        continue
                    parent[n] = i
                    following.append(n)
        frontier = following
    if not found:
        return None, ("they are not joined by conduit and fittings only (there may be a junction box or another "
                      "device between them, or conduit of another type)")
    path, i = [], parent[target]
    while i != anchor:
        path.append(i)
        i = parent[i]
    path.reverse()
    if not path:
        return None, "they are joined directly, with no conduit between them"
    if any(_open_ports(ports, i) > 2 for i in path):
        return None, "the conduit splits (a tee or cross fitting) between them"
    return path, None


def segment_ends(start, ports, passable):
    """The run of conduit and fittings that holds start (a conduit): (its ids, the ids at its two ends - what it
    is joined to that isn't conduit or a fitting), or (None, None, reason) when the run splits or doesn't end
    at two elements."""
    seen, order, frontier, ends = set([start]), [start], [start], []
    while frontier:
        following = []
        for i in frontier:
            if _open_ports(ports, i) > 2:
                return None, None, "the conduit splits (a tee or cross fitting) on that run"
            for group in ports(i):
                for n in group:
                    if n in seen or n in ends:
                        continue
                    if passable(n):
                        seen.add(n)
                        order.append(n)
                        following.append(n)
                    else:
                        ends.append(n)
        frontier = following
    if len(ends) != 2:
        return None, None, "that run of conduit doesn't join two elements (an end is open, or it joins more than two)"
    return order, ends, None


def is_conduit_fitting(el):
    """True for a conduit fitting (elbow, coupling, tee...)."""
    try:
        return eid_int(el.Category.Id) == int(BuiltInCategory.OST_ConduitFitting)
    except Exception:
        return False


def _passable(g):
    return lambda i: (g.allowed(i) if isinstance(g.elements[i], Conduit) else is_conduit_fitting(g.elements[i]))


def run_between(anchor, target, conduit):
    """The conduit and fitting elements joining the anchor device to the target device, along conduit of the
    type of `conduit` (one on that run). Returns ([elements], None) or (None, reason)."""
    g = _Graph(conduit)
    path, why = segment_between(g.remember(anchor), g.remember(target), g.ports, _passable(g))
    if why:
        return None, why
    return [g.elements[i] for i in path], None


def run_ends(conduit):
    """The run of conduit (of this conduit's type) and fittings holding the conduit, and the two elements it
    joins: ([run elements], [end elements], None) or (None, None, reason)."""
    g = _Graph(conduit)
    run, ends, why = segment_ends(g.remember(conduit), g.ports, _passable(g))
    if why:
        return None, None, why
    return [g.elements[i] for i in run], [g.elements[i] for i in ends], None


def conduits_leaving(el):
    """The conduits leaving an element: joined to one of its connectors directly, or through a fitting / box on
    the connector. Each once, in connector order."""
    out, seen = [], set()
    own = eid_int(el.Id)
    for group in connected_elements(el):
        for n in group:
            if isinstance(n, Conduit):
                near = [n]
            else:
                near = [m for g in connected_elements(n) for m in g
                        if isinstance(m, Conduit) and eid_int(m.Id) != own]
            for c in near:
                i = eid_int(c.Id)
                if i not in seen:
                    seen.add(i)
                    out.append(c)
    return out


def conduits_between(anchor, conduit, devices, conduit_types=None):
    """Conduits of the chosen types (None = the picked conduit's type) on the way from the anchor device to each
    of the devices. The anchor's other side (towards the panel) is not included."""
    g = _Graph(conduit, conduit_types)
    start, picked = g.remember(anchor), g.remember(conduit)
    wanted = set(g.remember(d) for d in devices)
    # Way from the anchor to every element (conduit runs are trees, so there is one way to each device).
    parent, frontier = {start: None}, [start]
    while frontier and not wanted.issubset(parent):
        following = []
        for i in frontier:
            for group in g.ports(i):
                for n in group:
                    if n in parent or not g.allowed(n):
                        continue
                    parent[n] = i
                    following.append(n)
        frontier = following
    found = []
    seen = set()
    for d in wanted:
        i = d
        while i is not None and i not in seen:
            seen.add(i)
            if isinstance(g.elements[i], Conduit):
                found.append(g.elements[i])
            i = parent.get(i)
    if picked not in seen and picked in parent:
        found.append(g.elements[picked])
    return found


def conduit_length(el):
    """Length of a conduit in feet (0 if it can't be read)."""
    try:
        p = el.get_Parameter(BuiltInParameter.CURVE_ELEM_LENGTH)
        if p is not None and p.HasValue:
            return p.AsDouble()
    except Exception:
        pass
    try:
        return el.Location.Curve.Length
    except Exception:
        return 0.0


def walk(start, can_enter, limit=5000, domain=CONDUIT, gap=None):
    """Breadth-first walk over physically joined elements from start (joined through connectors of the domain;
    with gap, open ends within gap of each other count as joined).
    can_enter(element) -> False keeps the walk out of an element (it is not passed through).
    Returns (parent {id: parent id}, elements {id: element}, ids in the order reached)."""
    root = eid_int(start.Id)
    parent, elements, order = {root: None}, {root: start}, [root]
    frontier = [start]
    while frontier and len(order) < limit:
        following = []
        for el in frontier:
            i = eid_int(el.Id)
            for group in connected_elements(el, domain, gap):
                for n in group:
                    j = eid_int(n.Id)
                    if j in parent:
                        continue
                    try:
                        ok = can_enter(n)
                    except Exception:
                        ok = False
                    if not ok:
                        continue
                    parent[j], elements[j] = i, n
                    order.append(j)
                    following.append(n)
        frontier = following
    return parent, elements, order
