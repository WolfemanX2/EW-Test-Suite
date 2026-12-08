# -*- coding: utf-8 -*-
# vesda_pipe_lengths module - version v1
# Change log (last change first):
#   v1 - VESDA Pipe Lengths v1: new - pipe lengths of a detector's runs in order of connection, with the fittings
#        between the pipes, for a CSV file.
"""Lists the pipes of a VESDA detector's runs in order of connection, with the fittings between them.

Starts at a Fire Alarm Device (the detector) and follows each pipe joined to it. Only pipes (and flex pipes) of the
chosen types are followed; fittings and pipe accessories (elbows, tees, sampling points, caps) are passed through
and listed by name; anything else (equipment, another device, a pipe of a type not chosen) ends the run.

Order: each run starts at the detector. Where it splits (a tee) the main run carries on along the side with the most
pipe beyond the split (riser_layout.tee_order, the same rule as the risers), to its end; each side teed off it is a
new section listed after it (S0 = the main run, then S1, S2 ... in the order they were reached), and branches off a
branch are listed after that. Lengths are rounded to the nearest 1/2".

Pure order     ordered_run(start, came_from, neighbors, kind, length, sort_key)  (no Revit: tested in tests/)
Lengths        round_half_inch(feet) -> inches, feet_inches(inches) -> 12' - 3 1/2"
Revit          run_starts(device, allowed_type_ids), RevitRun, rows_for_device(doc, device, allowed_type_ids)"""
import math

from riser_layout import tee_order     # the tee rule, shared with the risers and the conduit tracing

PIPE = "Pipe"
FLEX = "Flex Pipe"
FITTING = "Fitting"
ACCESSORY = "Accessory"
HEADER = [u"Run", u"Section", u"Order", u"Branch From", u"Kind", u"Name", u"Size", u"Length", u"Length (in)",
          u"ADDRESS", u"Element ID"]
ADDRESS_PARAM = "ADDRESS"


# ---------------- Lengths ----------------
def round_half_inch(feet):
    """A length in feet as inches, rounded to the nearest 1/2" (halves round up)."""
    return math.floor(feet * 24.0 + 0.5) / 2.0


def feet_inches(inches):
    """12' - 3 1/2" from 147.5 (inches already rounded to 1/2")."""
    halves = int(math.floor(inches * 2 + 0.5))
    ft, rem = divmod(halves, 24)
    whole, half = divmod(rem, 2)
    text = u"%d" % whole
    if half:
        text = u"%d 1/2" % whole if whole else u"1/2"
    return u"%d' - %s\"" % (ft, text)


def inches_text(inches):
    """147.5 -> '147.5', 148.0 -> '148'."""
    return (u"%d" % inches) if inches == int(inches) else (u"%.1f" % inches)


# ---------------- Order of connection (no Revit) ----------------
def _reach(side, blocked, neighbors, kind, length):
    """Total pipe length reachable from side without passing through blocked (ids)."""
    seen, todo, total = set([side]), [side], 0.0
    while todo:
        cur = todo.pop()
        if kind(cur) in (PIPE, FLEX):
            total += length(cur) or 0.0
        for n in neighbors(cur):
            if n in seen or n in blocked or not kind(n):
                continue
            seen.add(n)
            todo.append(n)
    return total


def ordered_run(start, came_from, neighbors, kind, length, sort_key=None):
    """[(id, section, branch_from id or None)] from start (joined to came_from, the detector), in order.

    neighbors(id) -> ids joined to it; kind(id) -> PIPE / FLEX / FITTING / ACCESSORY, or None for an element the
    run doesn't enter (it ends there); length(id) -> feet (pipes only). The main run of each section carries on
    along the side with the most pipe beyond a split; the other sides become new sections, listed after it."""
    sort_key = sort_key or (lambda i: i)
    visited = set([came_from])
    out = []
    queue = [(start, came_from, None)]
    section = 0
    while queue:
        cur, prev, branch_from = queue.pop(0)
        if cur in visited or not kind(cur):
            continue
        first = True
        while cur is not None and cur not in visited:
            visited.add(cur)
            out.append((cur, section, branch_from if first else None))
            first = False
            nxt = []
            for n in neighbors(cur):
                if n != prev and n not in visited and n not in nxt and kind(n):
                    nxt.append(n)
            if not nxt:
                break
            main = nxt[0]
            if len(nxt) > 1:
                blocked = visited | set([cur])
                size = dict((s, _reach(s, blocked, neighbors, kind, length)) for s in nxt)
                order = tee_order(nxt, size.get, sort_key)
                main = order[-1]
                for b in order[:-1]:
                    queue.append((b, cur, cur))
            prev, cur = cur, main
        section += 1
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


def _size(el):
    from Autodesk.Revit.DB import BuiltInParameter
    for name in ("RBS_PIPE_DIAMETER_PARAM", "RBS_FLEX_PIPE_DIAMETER_PARAM", "RBS_CALCULATED_SIZE"):
        try:
            p = el.get_Parameter(getattr(BuiltInParameter, name))
            if p is not None and p.HasValue:
                text = p.AsValueString() or p.AsString()
                if text:
                    return text
        except Exception:
            pass
    return u""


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


def run_starts(device):
    """The elements joined to each pipe connector of the device: [(connector index, element)]."""
    import conduit_trace as ct
    out = []
    for i, group in enumerate(ct.connected_elements(device, ct.PIPING)):
        for el in group:
            out.append((i, el))
    return out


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
        parent, elements, order = ct.walk(start, enter, domain=ct.PIPING)
        for el in elements.values():
            if isinstance(el, (Pipe, FlexPipe)):
                out[ec.eid_int(el.GetTypeId())] = (doc.GetElement(el.GetTypeId()), isinstance(el, FlexPipe))
    return out


def _neighbors(el_by_id):
    import conduit_trace as ct
    import ew_common as ec

    def neighbors(i):
        out = []
        for group in ct.connected_elements(el_by_id[i], ct.PIPING):
            for n in group:
                j = ec.eid_int(n.Id)
                el_by_id.setdefault(j, n)
                out.append(j)
        return out
    return neighbors


def rows_for_device(doc, device, allowed_type_ids):
    """(rows, runs, total inches): rows for the CSV (HEADER order), one block per run with a total row after it.
    Runs are numbered by the device's pipe connector order."""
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

    rows, runs, grand = [], 0, 0.0
    done = set()
    for _, start in run_starts(device):
        sid = ec.eid_int(start.Id)
        el_by_id.setdefault(sid, start)
        if sid in done or not kind(sid):
            continue
        order = ordered_run(sid, dev_id, neighbors, kind, length)
        if not order:
            continue
        done.update(i for i, _, _ in order)
        runs += 1
        position = {}
        total = 0.0
        for n, (i, section, branch_from) in enumerate(order, 1):
            position[i] = n
            el = el_by_id[i]
            k = kind(i)
            inches = round_half_inch(length(i)) if k in (PIPE, FLEX) else None
            if inches is not None:
                total += inches
            src = u""
            if branch_from is not None:
                src = u"%d - %s" % (position.get(branch_from, 0), element_name(doc, el_by_id[branch_from]))
            rows.append([runs, u"S%d" % section, n, src, k, element_name(doc, el), _size(el),
                         feet_inches(inches) if inches is not None else u"",
                         inches_text(inches) if inches is not None else u"",
                         ec.named_value(el, ADDRESS_PARAM), ec.eid_int(el.Id)])
        rows.append([runs, u"", u"", u"", u"TOTAL", u"Run %d pipe length" % runs, u"", feet_inches(total),
                     inches_text(total), u"", u""])
        grand += total
    return rows, runs, grand
