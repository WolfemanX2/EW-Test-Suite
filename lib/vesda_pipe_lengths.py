# -*- coding: utf-8 -*-
# vesda_pipe_lengths module - version v33
# Change log (last change first):
#   v33 - Project rule (batch size by load) - Auto-Aspire v29 / VESDA Sampling Address v27: detectors are traced one
#         at a time (DETECTOR_BATCH = 1) under the progress bar - tracing a detector's runs is heavy.
#   v32 - Optimization check (Auto-Aspire v28 / VESDA Sampling Address v26): trace_runs remembers each element's
#         neighbours (ordered_run's split checks ask for them again and again); unused forms imports removed.
#   v31 - Auto-Aspire v27: choose_pipe_types and ask_undefined read the detectors 5 at a time under a progress bar
#         (ew_common.run_in_batches), so a large selection doesn't white-screen Revit; cancelling asks first.
#   v30 - Auto-Aspire v25: leaving_direction reads the ports of shared families nested in the fitting too
#         (conduit_trace.piping_connectors), so an elbow joined through a nested part keeps its direction.
#   v29 - Auto-Aspire v22: the exhaust - a pipe connector on the bottom of the detector (pointing down the
#         family's up axis) - is not a run (run_starts leaves it out, so trace_runs too: no PORT # or sampling
#         addresses); exhaust_connectors, exhaust_length (feet of pipe off it).
"""Lists the pipes of a VESDA detector's runs in order of connection, with the fittings between them.

Starts at a Fire Alarm Device (the detector) and follows each pipe joined to it. Only pipes (and flex pipes) of the
chosen types are followed; fittings and pipe accessories (elbows, tees, sampling points, caps) are passed through
and listed by name; anything else (equipment, another device, a pipe of a type not chosen) ends the run.

Order: each run starts at the detector. Where it splits (a tee) the main run carries on along the side with the most
pipe beyond the split (riser_layout.tee_order, the same rule as the risers), to its end; each side teed off it is a
new section listed after it (S0 = the main run, then S1, S2 ... in the order they were reached), and branches off a
branch are listed after that. A side with no rigid pipe on it (a flex drop to a sampling point, or a sampling point
straight on the tee) is not a new section: it is listed in place, in the section it tees off. Lengths are rounded up to the next 1/2".

Pure order     ordered_run(start, came_from, neighbors, kind, length, sort_key, links)  (no Revit: tested in tests/)
Direction      direction_name(vector, front, right, up) -> 'Front', 'Front-Left' ...; direction_text (a tee's branches)
Addresses      sampling_addresses(order, is_sampling, port_of) -> {id: "P#:S#:H#"}  (no Revit),
               address_plan(doc, device, allowed, sampling_lower) -> [(run, element, address)]
Lengths        round_half_inch(feet) -> inches (rounded up), feet_inches(inches) -> 12'3 1/2", feet_text
Revit          run_starts, connected_pipe_types, trace_runs(doc, device, allowed), rows_for_device(...)
Picking        pick_detectors(doc, uidoc, title, several) / pick_detector: Select from List or Select in Model;
               vesda_detectors(doc) the list; choose_pipe_types(doc, devices, title); select_with_tags"""
import math
import re

from riser_layout import tee_order     # the tee rule, shared with the risers and the conduit tracing

PIPE = "Pipe"
FLEX = "Flex Pipe"
FITTING = "Fitting"
ACCESSORY = "Accessory"
HEADER = [u"Run", u"Section", u"Order", u"Kind", u"Name", u"Direction", u"Distance from Previous",
          u"Distance from Previous (ft)", u"ADDRESS", u"Element ID"]
OPEN_END = u"Open End"
ADDRESS_PARAM = "ADDRESS"


DETECTOR_BATCH = 1     # detectors traced per batch (heavy: every run of pipe and fitting)


# ---------------- Lengths ----------------
def round_half_inch(feet):
    """A length in feet as inches, rounded up to the next 1/2" (5/8" -> 1"). A length already on a 1/2" stays as
    it is (a hair over, from Revit's floating point, isn't rounded up)."""
    return math.ceil(feet * 24.0 - 1e-6) / 2.0


def feet_inches(inches):
    """12'3 1/2" from 147.5 (inches already rounded to 1/2"); 2'0" from 24."""
    halves = int(math.floor(inches * 2 + 0.5))
    ft, rem = divmod(halves, 24)
    whole, half = divmod(rem, 2)
    text = u"%d" % whole
    if half:
        text = u"%d 1/2" % whole if whole else u"1/2"
    return u"%d'%s\"" % (ft, text)


def feet_text(inches):
    """Decimal feet of a length in inches, to 4 places without trailing zeros: 147.5 -> '12.2917', 144 -> '12'."""
    text = u"%.4f" % (inches / 12.0)
    return text.rstrip(u"0").rstrip(u".")


# ---------------- Order of connection (no Revit) ----------------
def _reach(side, blocked, neighbors, kind, length):
    """(total pipe length, number of rigid pipes) reachable from side without passing through blocked (ids)."""
    seen, todo, total, rigid = set([side]), [side], 0.0, 0
    while todo:
        cur = todo.pop()
        k = kind(cur)
        if k in (PIPE, FLEX):
            total += length(cur) or 0.0
        if k == PIPE:
            rigid += 1
        for n in neighbors(cur):
            if n in seen or n in blocked or not kind(n):
                continue
            seen.add(n)
            todo.append(n)
    return total, rigid


def ordered_run(start, came_from, neighbors, kind, length, sort_key=None, links=None):
    """[(id, section, branch_from id or None)] from start (joined to came_from, the detector), in order.

    neighbors(id) -> ids joined to it; kind(id) -> PIPE / FLEX / FITTING / ACCESSORY, or None for an element the
    run doesn't enter (it ends there); length(id) -> feet (pipes only). The main run of each section carries on
    along the side with the most pipe beyond a split; the other sides with rigid pipe become new sections, listed
    after it. Sides with no rigid pipe (flex drops, a sampling point on the tee) are listed in place first.
    links (a dict, optional) is filled with {id: (main next id or None, [branch / drop ids])}."""
    links = {} if links is None else links
    sort_key = sort_key or (lambda i: i)
    visited = set([came_from])
    out = []
    queue = [(start, came_from, None)]
    section = 0

    def onward(cur, prev):
        found = []
        for n in neighbors(cur):
            if n != prev and n not in visited and n not in found and kind(n):
                found.append(n)
        return found

    def in_place(first, prev):
        """A drop: everything on it, depth first, in the current section."""
        stack = [(first, prev)]
        while stack:
            n, p = stack.pop()
            if n in visited:
                continue
            visited.add(n)
            out.append((n, section, None))
            nxt = sorted(onward(n, p), key=sort_key)
            links[n] = (nxt[0] if nxt else None, nxt[1:])
            for m in reversed(nxt):
                stack.append((m, n))

    while queue:
        cur, prev, branch_from = queue.pop(0)
        if cur in visited or not kind(cur):
            continue
        first = True
        while cur is not None and cur not in visited:
            visited.add(cur)
            out.append((cur, section, branch_from if first else None))
            first = False
            nxt = onward(cur, prev)
            if not nxt:
                break
            if len(nxt) == 1:
                links[cur] = (nxt[0], [])
                prev, cur = cur, nxt[0]
                continue
            blocked = visited | set([cur])
            reach = dict((s, _reach(s, blocked, neighbors, kind, length)) for s in nxt)
            runs = [s for s in nxt if reach[s][1] > 0]
            for d in sorted((s for s in nxt if reach[s][1] == 0), key=sort_key):
                in_place(d, cur)
            drops = sorted((s for s in nxt if reach[s][1] == 0), key=sort_key)
            if not runs:
                links[cur] = (None, drops)
                break
            order = tee_order(runs, lambda s: reach[s][0], sort_key)
            links[cur] = (order[-1], order[:-1] + drops)
            for b in order[:-1]:
                queue.append((b, cur, cur))
            prev, cur = cur, order[-1]
        section += 1
    return out


# ---------------- Direction (no Revit) ----------------
DIRECTION_NAMES = (("Front", "Back"), ("Right", "Left"), ("Up", "Down"))
DIRECTION_MIN = 0.38        # a part of the direction counts from about 22.5 degrees (sin 22.5 = 0.383)


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def direction_name(vector, front, right, up):
    """'Front', 'Back', 'Left', 'Right', 'Up', 'Down', or two of them ('Front-Left', 'Up-Right' - the larger part
    first) for a direction at an angle. Vectors are (x, y, z); front / right / up are the detector's."""
    length = _dot(vector, vector) ** 0.5
    if length < 1e-9:
        return u""
    parts = []
    for axis, (plus, minus) in zip((front, right, up), DIRECTION_NAMES):
        c = _dot(vector, axis) / length
        if abs(c) >= DIRECTION_MIN:
            parts.append((abs(c), plus if c > 0 else minus))
    parts.sort(key=lambda p: -p[0])
    return u"-".join(name for _, name in parts[:2])


def direction_text(main, branches):
    """A fitting's Direction cell: the main direction, then its branches: 'Front (branch Left, Down)'."""
    branches = [b for b in branches if b]
    if not branches:
        return main or u""
    tail = u"branch " + u", ".join(branches)
    return u"%s (%s)" % (main, tail) if main else tail


def parents(links):
    """{id: the element before it on the run} from ordered_run's links."""
    parent = {}
    for i, (main, branches) in links.items():
        for c in ([main] if main is not None else []) + list(branches):
            parent.setdefault(c, i)
    return parent


def distances_from_start(order, links, is_pipe, inches):
    """{id: inches of pipe from the detector to it} along the run (a pipe's own length counts at its far end; a
    fitting is where the pipe before it ends). inches(id) -> a pipe's rounded length."""
    parent = parents(links)
    out = {}
    for i, _, _ in order:
        before = out.get(parent.get(i), 0.0)
        out[i] = before + ((inches(i) or 0.0) if is_pipe(i) else 0.0)
    return out


def fitting_steps(order, links, is_pipe, inches):
    """[(id, section, inches of pipe before it, open end?)] - the non-pipe elements of a run in order, each with the
    pipe between it and the element before it (the previous fitting, or the detector), plus a row for each pipe the
    run ends on (nothing after it). inches(id) -> a pipe's rounded length."""
    parent = parents(links)

    def back(i):
        total, cur = 0.0, parent.get(i)
        while cur is not None and is_pipe(cur):
            total += inches(cur) or 0.0
            cur = parent.get(cur)
        return total

    out = []
    for i, section, _ in order:
        if not is_pipe(i):
            out.append((i, section, back(i), False))
            continue
        main, branches = links.get(i, (None, []))
        if main is None and not branches:
            out.append((i, section, back(i) + (inches(i) or 0.0), True))
    return out


def sampling_addresses(order, is_sampling, port_of, copy_of=None, is_test_port=None, size_of=None):
    """{id: "P#:S#:H#"} for the sampling points in order (ordered_run's list). H# counts the sampling points of
    each section in order, from 1; port_of(id, index in order) -> the pipe number (P#) or None (then "P#" is
    left out: the address isn't written). copy_of(id) -> another sampling point's id, or None: the sampling point
    takes that one's address and isn't counted as a hole (one at the end of a flex pipe off a sampling tee).
    is_test_port(id) -> True: addressed "P#:S#:TP" and not counted as a hole. size_of(id) -> a hole size to add
    ("P#:S#:H#:1/8\"") or None."""
    size_of = size_of or (lambda i: None)
    copy_of = copy_of or (lambda i: None)
    is_test_port = is_test_port or (lambda i: False)
    holes = {}
    out = {}
    copies = {}
    for n, (i, section, _) in enumerate(order):
        if not is_sampling(i):
            continue
        source = copy_of(i)
        if source is not None and source != i:
            copies[i] = source
            continue
        if is_test_port(i):
            port = port_of(i, n)
            if port is not None:
                out[i] = u"P%d:S%d:TP" % (port, section)
            continue
        holes[section] = holes.get(section, 0) + 1
        port = port_of(i, n)
        if port is not None:
            out[i] = u"P%d:S%d:H%d" % (port, section, holes[section])
            size = size_of(i)
            if size:
                out[i] += u":" + size
    for i, source in copies.items():
        if source in out:
            out[i] = out[source]
    return out


# ---------------- Revit ----------------
def _cat_is(el, bic):
    try:
        from ew_common import eid_int
        return eid_int(el.Category.Id) == int(bic)
    except Exception:
        return False


def element_kind(el, allowed_type_ids):
    """PIPE / FLEX for a pipe or flex pipe of an allowed type, FITTING / ACCESSORY, else None (ends the run)."""
    from Autodesk.Revit.DB import BuiltInCategory
    from Autodesk.Revit.DB.Plumbing import Pipe, FlexPipe
    from ew_common import eid_int
    if isinstance(el, (Pipe, FlexPipe)):
        if eid_int(el.GetTypeId()) not in allowed_type_ids:
            return None
        return FLEX if isinstance(el, FlexPipe) else PIPE
    if _cat_is(el, BuiltInCategory.OST_PipeFitting):
        return FITTING
    if _cat_is(el, BuiltInCategory.OST_PipeAccessory):
        return ACCESSORY
    return None


def pipe_length(el):
    from Autodesk.Revit.DB import BuiltInParameter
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


def element_name(doc, el):
    """Pipe type name for a pipe; 'Family : Type' for a fitting or accessory."""
    import ew_common as ec
    try:
        t = doc.GetElement(el.GetTypeId())
    except Exception:
        t = None
    try:
        return u"%s : %s" % (el.Symbol.Family.Name, ec.type_name(t))
    except Exception:
        return ec.type_name(t) if t is not None else u""


def _xyz(v):
    return (v.X, v.Y, v.Z)


def detector_axes(device):
    """(front, right, up) of the detector as (x, y, z), from the family's own definition carried through its
    placement (rotation, mirroring and flips): Front is the family's front - opposite its FacingOrientation, the
    rule the Auto Circuit tools use (conduit_routing.WALL_FRONT_SIGN); Right is the right as seen standing in front
    of the detector, looking at it (opposite its HandOrientation); Up is the family's up."""
    from conduit_routing import WALL_FRONT_SIGN
    f = device.FacingOrientation
    front = (f.X * WALL_FRONT_SIGN, f.Y * WALL_FRONT_SIGN, f.Z * WALL_FRONT_SIGN)
    h = device.HandOrientation
    right = (-h.X, -h.Y, -h.Z)
    try:
        up = _xyz(device.GetTransform().BasisZ)
    except Exception:
        up = (0.0, 0.0, 1.0)
    return front, right, up


def is_bend(el):
    """True for an elbow or a tee (the family's Part Type, as VESDA Tools - Config shows it)."""
    import vesda_pipe_swap as vps
    try:
        return vps.fitting_kind_name(el.Symbol.Family) in ("Elbow", "Tee")
    except Exception:
        return False


def leaving_direction(fitting, other_id):
    """(x, y, z) pointing out of the fitting through the connector joined to other_id, or None."""
    import ew_common as ec
    import conduit_trace as ct
    open_ends = []
    for part, c in ct.piping_connectors(fitting):      # its own ports, then its nested parts' ports
        try:
            for ref in c.AllRefs:
                if ref.Owner is not None and ec.eid_int(ec.root_element(ref.Owner).Id) == other_id:
                    return _xyz(c.CoordinateSystem.BasisZ)      # (a nested part stands for its family)
            if not c.IsConnected:
                open_ends.append((part, c))
        except Exception:
            pass
    # not joined: the open end that almost meets other_id (within conduit_trace.PIPE_GAP)
    for part, c in open_ends:
        if any(ec.eid_int(ec.root_element(e).Id) == other_id
               for e in ct.open_ends_near(part, c, ct.PIPE_GAP, ct.PIPING)):
            return _xyz(c.CoordinateSystem.BasisZ)
    return None


def bend_direction(run, i, el, axes):
    """(main direction, [branch directions]) out of an elbow or tee, relative to the detector (axes from
    detector_axes); ("", []) for any other fitting."""
    if not is_bend(el):
        return u"", []
    main, branches = run.links.get(i, (None, []))

    def name(j):
        v = leaving_direction(el, j) if j is not None else None
        return direction_name(v, *axes) if v is not None else u""
    return name(main), [name(b) for b in branches]


def exhaust_connectors(device):
    """{index} of the device's pipe connectors on its bottom (pointing down the family's up axis): the exhaust."""
    import conduit_trace as ct
    up = detector_axes(device)[2]
    out = set()
    for i, c in enumerate(ct.conduit_connectors(device, ct.PIPING)):
        try:
            z = _xyz(c.CoordinateSystem.BasisZ)
            if sum(a * b for a, b in zip(z, up)) < -0.7:
                out.add(i)
        except Exception:
            pass
    return out


def run_starts(device, exhaust=False):
    """The elements joined to each pipe connector of the device: [(connector index, element)]. The exhaust
    connector (bottom of the detector) is left out - it isn't a sampling run; exhaust=True gives only it."""
    import conduit_trace as ct
    bottom = exhaust_connectors(device)
    out = []
    for i, group in enumerate(ct.connected_elements(device, ct.PIPING, ct.PIPE_GAP)):
        if (i in bottom) != bool(exhaust):
            continue
        for el in group:
            out.append((i, el))
    return out


def exhaust_length(device):
    """Feet of pipe and flex pipe off the detector's exhaust connector (any pipe type), or None with no exhaust
    pipe."""
    import conduit_trace as ct
    from Autodesk.Revit.DB import BuiltInCategory
    from Autodesk.Revit.DB.Plumbing import Pipe, FlexPipe

    def enter(n):
        return isinstance(n, (Pipe, FlexPipe)) or _cat_is(n, BuiltInCategory.OST_PipeFitting) \
            or _cat_is(n, BuiltInCategory.OST_PipeAccessory)

    total, found, seen = 0.0, False, set()
    for _, start in run_starts(device, exhaust=True):
        if not enter(start):
            continue
        _, elements, _ = ct.walk(start, enter, domain=ct.PIPING, gap=ct.PIPE_GAP)
        for i, el in elements.items():
            if i in seen or not isinstance(el, (Pipe, FlexPipe)):
                continue
            seen.add(i)
            found = True
            total += pipe_length(el)
    return total if found else None


def connected_pipe_types(doc, device):
    """{type id number: (type, is_flex)} of every pipe / flex pipe reachable from the device through pipes,
    fittings and accessories (to pre-tick the types its runs use)."""
    import conduit_trace as ct
    import ew_common as ec
    from Autodesk.Revit.DB import BuiltInCategory
    from Autodesk.Revit.DB.Plumbing import Pipe, FlexPipe

    def enter(n):
        return isinstance(n, (Pipe, FlexPipe)) or _cat_is(n, BuiltInCategory.OST_PipeFitting) \
            or _cat_is(n, BuiltInCategory.OST_PipeAccessory)

    out = {}
    for _, start in run_starts(device):
        if not enter(start):
            continue
        parent, elements, order = ct.walk(start, enter, domain=ct.PIPING, gap=ct.PIPE_GAP)
        for el in elements.values():
            if isinstance(el, (Pipe, FlexPipe)):
                out[ec.eid_int(el.GetTypeId())] = (doc.GetElement(el.GetTypeId()), isinstance(el, FlexPipe))
    return out


def _neighbors(el_by_id):
    """neighbors(id) -> ids joined to it; each element asked once (the split checks in ordered_run ask again and
    again)."""
    import conduit_trace as ct
    import ew_common as ec
    known = {}

    def neighbors(i):
        if i not in known:
            out = []
            for group in ct.connected_elements(el_by_id[i], ct.PIPING, ct.PIPE_GAP):
                for n in group:
                    j = ec.eid_int(n.Id)
                    el_by_id.setdefault(j, n)
                    out.append(j)
            known[i] = out
        return known[i]
    return neighbors


class TracedRun(object):
    """One run off the detector: order (ordered_run's list), elements {id: element}, kind(id)."""
    def __init__(self, number, order, elements, kind):
        self.number, self.order, self.elements, self.kind = number, order, elements, kind


def trace_runs(doc, device, allowed_type_ids):
    """[TracedRun] - one per pipe joined to the device (in its connector order), following only allowed types."""
    import ew_common as ec
    dev_id = ec.eid_int(device.Id)
    el_by_id = {dev_id: device}
    neighbors = _neighbors(el_by_id)
    kinds = {}

    def kind(i):
        if i == dev_id:
            return None
        if i not in kinds:
            kinds[i] = element_kind(el_by_id[i], allowed_type_ids)
        return kinds[i]

    def length(i):
        return pipe_length(el_by_id[i])

    runs, done = [], set()
    for _, start in run_starts(device):
        sid = ec.eid_int(start.Id)
        el_by_id.setdefault(sid, start)
        if sid in done or not kind(sid):
            continue
        links = {}
        order = ordered_run(sid, dev_id, neighbors, kind, length, links=links)
        if not order:
            continue
        done.update(i for i, _, _ in order)
        run = TracedRun(len(runs) + 1, order, el_by_id, kind)
        run.links = links
        runs.append(run)
    return runs


TOTAL = u"TOTAL"


def kind_label(el, kind, types_lower=None):
    """The Kind cell: Pipe / Flex Pipe; the Aspire Fitting Type in VESDA Tools - Config (Sampling Hole, Capillary,
    Barb, End Cap, Test Point, Socket Union, Elbow, Branch / Tee, N/A); else a fitting's Part Type (Elbow, Tee, Cap, Coupling ...); Accessory for other pipe
    accessories."""
    import vesda_pipe_swap as vps
    if kind in (PIPE, FLEX):
        return kind
    try:
        if hasattr(types_lower, "of"):
            typed = types_lower.of(el)
        else:
            typed = (types_lower or {}).get(vps.family_name(el).lower())
    except Exception:
        typed = None
    if typed:
        return typed
    if kind == ACCESSORY:
        return ACCESSORY
    try:
        name = vps.fitting_kind_name(el.Symbol.Family)
    except Exception:
        name = None
    return name if name and name != "Pipe Fitting" else FITTING


def rows_for_device(doc, device, allowed_type_ids):
    """(rows, runs, total inches, traced elements): rows for the CSV (HEADER order) - the fittings of each run in
    order with the pipe before each one (fitting_steps), an Open End row where a run ends in a bare pipe, and a
    total row after each run. Runs are numbered by the device's pipe connector order."""
    import ew_common as ec
    import vesda_pipe_swap as vps
    traced = trace_runs(doc, device, allowed_type_ids)
    axes = detector_axes(device)
    types_lower = vps.address_types_resolver()

    def direction(run, i, el):
        main, branches = bend_direction(run, i, el, axes)
        return direction_text(main, branches)

    rows, grand, elements = [], 0.0, []
    for run in traced:
        el_by_id, kind = run.elements, run.kind
        elements += [el_by_id[i] for i, _, _ in run.order]
        inches = dict((i, round_half_inch(pipe_length(el_by_id[i]))) for i, _, _ in run.order
                      if kind(i) in (PIPE, FLEX))
        total = sum(inches.values())
        steps = fitting_steps(run.order, run.links, lambda i: kind(i) in (PIPE, FLEX), inches.get)
        for n, (i, section, distance, open_end) in enumerate(steps, 1):
            el = el_by_id[i]
            cells = [run.number, u"S%d" % section, n]
            if open_end:
                cells += [OPEN_END, element_name(doc, el), u""]
            else:
                cells += [kind_label(el, kind(i), types_lower), element_name(doc, el),
                          direction(run, i, el)]
            rows.append(cells + [feet_inches(distance), feet_text(distance),
                                 u"" if open_end else ec.named_value(el, ADDRESS_PARAM), ec.eid_int(el.Id)])
        rows.append([run.number, u"", u"", TOTAL, u"Run %d pipe length" % run.number, u"", feet_inches(total),
                     feet_text(total), u"", u""])
        grand += total
    return rows, len(traced), grand, elements


# ---------------- Picking (shared by the VESDA tools that start at a detector) ----------------
def select_with_tags(doc, uidoc, elements):
    """Select the elements with their nested families and every tag hosted to them in the active view."""
    import ew_common as ec
    from Autodesk.Revit.DB import ElementId
    from System.Collections.Generic import List
    try:
        uidoc.Selection.SetElementIds(List[ElementId](ec.with_tags(doc, elements, doc.ActiveView)))
    except Exception:
        pass


FROM_LIST = "Select from List"
IN_MODEL = "Select in Model"
PANEL_NUMBER = "Panel #"
VESDA_NAME = re.compile(r"(?<![A-Z0-9])VE[PSU](?![A-Z])")      # VEP, VEP-1, VES, VEU, VEU-A10 ...


def is_vesda_name(*names):
    """True when any name has VEP / VES / VEU in it (VEP-1, VEU-A10, 'VESDA VEP' ...; not VESDA alone)."""
    return any(VESDA_NAME.search((n or u"").upper().replace(u"_", u" ")) for n in names)


def _has_parameter(doc, el, name):
    holders = [el]
    try:
        holders.append(doc.GetElement(el.GetTypeId()))
    except Exception:
        pass
    for h in holders:
        try:
            if h is not None and h.LookupParameter(name) is not None:
                return True
        except Exception:
            pass
    return False


def _level_name(doc, el):
    try:
        level = doc.GetElement(el.LevelId)
        if level is not None:
            return level.Name
    except Exception:
        pass
    return u""


def vesda_detectors(doc):
    """The Fire Alarm Devices in the model with a Panel # parameter and VEP / VES / VEU in the family or type
    name: the Select from List choices."""
    import ew_common as ec
    from Autodesk.Revit.DB import FilteredElementCollector, BuiltInCategory, FamilyInstance
    out = []
    for el in (FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_FireAlarmDevices)
               .WhereElementIsNotElementType().OfClass(FamilyInstance).ToElements()):
        try:
            family, type_name = el.Symbol.Family.Name, ec.type_name(el.Symbol)
        except Exception:
            continue
        if _has_parameter(doc, el, PANEL_NUMBER) and is_vesda_name(family, type_name):
            out.append(el)
    return out


def _from_list(doc, title, several):
    """Detectors chosen from the list; [] if cancelled, None to select in the model instead."""
    import ew_common as ec
    found = vesda_detectors(doc)
    if not found:
        go_on = ec.alert("No detectors in this model have a Panel # parameter and VEP, VES or VEU in their family "
                         "or type name.", sub_msg="Select in the model instead?", title=title, yes=True, no=True)
        return None if go_on else []
    by_label = {}
    for el in found:
        level = _level_name(doc, el)
        label = u"%s  -  %s%s" % (ec.named_value(el, PANEL_NUMBER) or u"(no Panel #)", ec.family_key(doc, el),
                                  (u"  (%s)" % level) if level else u"")
        if label in by_label:
            label += u"  [id %d]" % ec.eid_int(el.Id)
        by_label[label] = el
    picked = ec.select_from_list(sorted(by_label, key=lambda t: t.upper()),
                                       title="%s - VESDA detector%s" % (title, "s" if several else ""),
                                       button_name="Use Detector%s" % ("s" if several else ""), multiselect=several,
                                       tool=title)
    if not picked:
        return []
    if not several:
        picked = [picked]
    return [by_label[p] for p in picked]


def pick_detectors(doc, uidoc, title, several=False):
    """The VESDA detector(s) to work on: the detector(s) selected already (directly or through a tag), else
    chosen by Select from List or Select in Model. several=None: with none selected, asks Select Single Instance /
    Select Multiple Instances first (ew_common.ask_single_or_multiple). Selected with their tags. [] if cancelled."""
    import ew_common as ec
    from Autodesk.Revit.UI.Selection import ObjectType
    devices, seen = [], set()
    for i in uidoc.Selection.GetElementIds():
        device = ec.resolve_device(doc.GetElement(i))
        if device is not None and ec.eid_int(device.Id) not in seen:
            seen.add(ec.eid_int(device.Id))
            devices.append(device)
    if several is None:
        if devices:
            several = True                  # selected already: all of them
        else:
            several = ec.ask_single_or_multiple("%s: select one VESDA detector or several?" % title)
            if several is None:
                return []
    if devices and not several:
        devices = devices[:1]
    if not devices:
        how = ec.choose([FROM_LIST, IN_MODEL], message="%s: choose the VESDA detector%s"
                                                                            % (title, "s" if several else ""), tool=title)
        if not how:
            return []
        if how == FROM_LIST:
            devices = _from_list(doc, title, several)
            if devices is None:
                how = IN_MODEL
        if how == IN_MODEL:
            prompt = "Pick the VESDA detector%s (or %s tag%s)%s" % (
                "s" if several else "", "their" if several else "its", "s" if several else "",
                ", then Finish" if several else "")
            if several:
                refs = ec.pick_or_cancel(
                    lambda: uidoc.Selection.PickObjects(ObjectType.Element, ec.DeviceOrTagFilter(), prompt), title)
            else:
                ref = ec.pick_or_cancel(
                    lambda: uidoc.Selection.PickObject(ObjectType.Element, ec.DeviceOrTagFilter(), prompt), title)
                refs = None if ref is None else [ref]
            if refs is None:
                return []
            devices = []
            for ref in refs:
                device = ec.resolve_device(doc.GetElement(ref))
                if device is not None and ec.eid_int(device.Id) not in seen:
                    seen.add(ec.eid_int(device.Id))
                    devices.append(device)
    if devices:
        select_with_tags(doc, uidoc, devices)
    return devices


def pick_detector(doc, uidoc, title="VESDA"):
    """One detector (pick_detectors), or None if cancelled."""
    found = pick_detectors(doc, uidoc, title)
    return found[0] if found else None


class _TypeChoice(object):
    def __init__(self, tid, t, flex):
        import ew_common as ec
        self.tid = tid
        self.name = ec.type_name(t) + ("  (flex)" if flex else "")


def choose_pipe_types(doc, devices, title):
    """The pipe / flex pipe type id numbers to follow, from a checklist with the types on the detector(s)' runs
    ticked and listed first; None if cancelled. devices: one detector or a list."""
    import ew_common as ec
    from pyrevit import forms
    from Autodesk.Revit.DB import FilteredElementCollector
    from Autodesk.Revit.DB.Plumbing import PipeType, FlexPipeType
    import conduit_trace as ct
    found = ec.run_in_batches(devices if isinstance(devices, (list, tuple)) else [devices],
                              lambda device: connected_pipe_types(doc, device), title, "reading pipe types",
                              size=DETECTOR_BATCH, cache=ct.link_cache)
    if found is None:
        return None
    connected = {}
    for types in found:
        connected.update(types)
    choices = []
    for cls, flex in ((PipeType, False), (FlexPipeType, True)):
        for t in FilteredElementCollector(doc).OfClass(cls).ToElements():
            choices.append(_TypeChoice(ec.eid_int(t.Id), t, flex))
    choices.sort(key=lambda c: (c.tid not in connected, c.name.lower()))
    items = [forms.TemplateListItem(c, checked=c.tid in connected, name_attr="name") for c in choices]
    picked = ec.select_from_list(items, title="%s: pipe types to follow" % title, multiselect=True,
                                 button_name="Next", tool=title)
    return set(c.tid for c in picked) if picked else None


# ---------------- Sampling point ADDRESS (VESDA Sampling Address) ----------------
def pipe_addresses(doc, device, allowed_type_ids):
    """[(pipe, "<Panel #>: PORT <n>" or None)] for each rigid pipe on the detector's runs of the allowed types. n is
    the pipe type's number, read as VESDA Pipe Swap reads it (the last number in the type name); None when it has
    none. No Panel #: ASD-## (as VESDA Pipe Swap)."""
    import conduit_trace as ct
    import vesda_pipe_swap as vps
    out, seen = [], set()
    with ct.link_cache():
        for run in trace_runs(doc, device, allowed_type_ids):
            for i, _, _ in run.order:
                if i in seen or run.kind(i) != PIPE:
                    continue
                seen.add(i)
                el = run.elements[i]
                try:
                    port = vps.port_number(doc.GetElement(el.GetTypeId()))
                except Exception:
                    port = None
                out.append((el, vps.pipe_address(device, port) if port is not None else None))
    return out


REMEMBER = "Remember Choice"


def zoom_to(doc, uidoc, el):
    """Select one element (and its tags) and zoom the active view to it."""
    from Autodesk.Revit.DB import ElementId
    from System.Collections.Generic import List
    select_with_tags(doc, uidoc, [el])
    try:
        uidoc.ShowElements(List[ElementId]([el.Id]))
    except Exception:
        pass
    try:
        uidoc.RefreshActiveView()
    except Exception:
        pass


def ask_undefined(doc, uidoc, devices, allowed_type_ids, title):
    """The Aspire Fitting Types (vps.AddressTypes) for the detectors' runs: each fitting / accessory type with none set
    in VESDA Tools - Config is shown (the view zoomed to one of them) and asked for, once per type. Remember Choice
    saves the answer on the type; otherwise it's used for this run only. (types, [remembered lines], [errors]), or
    (None, ...) when the question is closed (the tool stops)."""
    import ew_common as ec
    import vesda_pipe_swap as vps
    import conduit_trace as ct
    types = vps.address_types_resolver()
    first, seen = {}, set()                      # 'Family : Type' -> one element of it

    def scan(device):
        for run in trace_runs(doc, device, allowed_type_ids):
            for i, _, _ in run.order:
                el = run.elements[i]
                if run.kind(i) not in (FITTING, ACCESSORY) or not types.undefined(el):
                    continue
                key = vps.element_type_key(el)
                if key and key.lower() not in seen:
                    seen.add(key.lower())
                    first[key] = el
    if ec.run_in_batches(devices, scan, title, "checking fitting types", size=DETECTOR_BATCH,
                         cache=ct.link_cache) is None:
        return None, [], []
    remembered, errors = [], []
    keys = sorted(first, key=lambda k: k.lower())
    for n, key in enumerate(keys, 1):
        el = first[key]
        zoom_to(doc, uidoc, el)
        message = (u"%s (element %d, selected in the view) has no Aspire Fitting Type in VESDA Tools - Config.%s\n\n"
                   u"What is it? Remember Choice (on) saves it for this type; untick it to use it for this run only. N/A leaves it out of the ASPIRE export."
                   % (key, ec.eid_int(el.Id), (u"  (%d of %d)" % (n, len(keys))) if len(keys) > 1 else u""))
        picked = ec.choose(list(vps.ADDRESS_TYPES), switches={REMEMBER: True}, message=message,   # Remember: on
                           tool=title)
        value, switches = picked if isinstance(picked, tuple) else (picked, {})
        if not value:
            return None, remembered, errors
        types.set(key, value)
        if (switches or {}).get(REMEMBER):
            error = vps.remember_type(key, value)
            if error:
                errors.append(u"%s: Remember Choice could not save to VESDA Tools - Config: %s" % (key, error))
            else:
                remembered.append(u"%s = %s" % (key, value))
    return types, remembered, errors


def address_plan(doc, device, allowed_type_ids, types=None):
    """[(run number, element, "P#:S#:H#" / "P#:S#:TP" or None)] for every fitting with an Address Type (VESDA Tools -
    Config, by type else by family; Test Port -> P#:S#:TP) on the detector's runs, in order. P# is the pipe type's number, as VESDA Pipe Swap reads it (the last number in the
    type name): of a rigid pipe joined to the sampling point, else the last rigid pipe before it in its section,
    else the run's first rigid pipe. None when no pipe type number is found."""
    import conduit_trace as ct
    with ct.link_cache():
        return _address_plan(doc, device, allowed_type_ids, types)


def _address_plan(doc, device, allowed_type_ids, types=None):
    import vesda_pipe_swap as vps
    import ew_common as ec
    import aspire_export as ax                # match_hole_size: the size at the end of a type name
    types = types or vps.address_types_resolver()
    standard = vps.standard_hole_size()
    plan = []
    for run in trace_runs(doc, device, allowed_type_ids):
        els, kind = run.elements, run.kind

        def number(i):
            try:
                return vps.port_number(doc.GetElement(els[i].GetTypeId()))
            except Exception:
                return None

        first = None
        last_in_section = {}
        before = []                       # last rigid pipe number before each position, per section
        for i, section, _ in run.order:
            before.append(last_in_section.get(section))
            if kind(i) == PIPE:
                n = number(i)
                if n is not None:
                    last_in_section[section] = n
                    if first is None:
                        first = n

        def is_sampling(i):
            return kind(i) in (FITTING, ACCESSORY) and types.addressed(els[i]) is not None

        def is_test_port(i):
            return types.addressed(els[i]) == vps.TEST_POINT

        def port_of(i, n):
            import conduit_trace as ct
            for group in ct.connected_elements(els[i], ct.PIPING, ct.PIPE_GAP):
                for o in group:
                    j = ec.eid_int(o.Id)
                    if j in els and kind(j) == PIPE and number(j) is not None:
                        return number(j)
            return before[n] if before[n] is not None else first

        def on_run(i):
            """True for an element joined to a rigid pipe of the run."""
            import conduit_trace as ct
            for group in ct.connected_elements(els[i], ct.PIPING, ct.PIPE_GAP):
                for o in group:
                    if ec.eid_int(o.Id) in els and kind(ec.eid_int(o.Id)) == PIPE:
                        return True
            return False

        def flex_source(i):
            """The sampling point on the run that i is joined to by flex pipe (through flex pipes and plain fittings
            only), or None."""
            import conduit_trace as ct
            if on_run(i):
                return None
            seen, todo = set([i]), [(i, False)]
            while todo:
                cur, flexed = todo.pop()
                for group in ct.connected_elements(els[cur], ct.PIPING, ct.PIPE_GAP):
                    for o in group:
                        j = ec.eid_int(o.Id)
                        if j in seen or j not in els:
                            continue
                        seen.add(j)
                        k = kind(j)
                        if k == FLEX:
                            todo.append((j, True))
                        elif k in (FITTING, ACCESSORY):
                            if is_sampling(j):
                                if flexed and on_run(j):
                                    return j
                            else:
                                todo.append((j, flexed))
            return None

        def own_size(i):
            try:
                return ax.match_hole_size(ec.type_name(els[i].Symbol), default=None)
            except Exception:
                return None

        capillary_size = {}               # point on the run -> the size of the Capillary off it by flex
        for j, _, _ in run.order:
            if is_sampling(j) and types.addressed(els[j]) == vps.CAPILLARY and own_size(j):
                source = flex_source(j)
                if source is not None and source not in capillary_size:
                    capillary_size[source] = own_size(j)

        def size_of(i):
            """The hole's size when it isn't the Standard Hole Size, else None: a Capillary's off this point by
            flex (a Barb and its Capillary are one hole), else the end of its own type name."""
            if not standard:
                return None
            size = capillary_size.get(i) or own_size(i)
            return size if size and size != standard else None

        addresses = sampling_addresses(run.order, is_sampling, port_of, flex_source, is_test_port, size_of)
        for i, section, _ in run.order:
            if is_sampling(i):
                plan.append((run.number, els[i], addresses.get(i)))
    return plan
