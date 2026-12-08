# -*- coding: utf-8 -*-
# aspire_export module - version v7
# Change log (last change first):
#   v7 - Auto-Aspire v7: Address Types from VESDA Tools - Config - In Pipe -> Hole, End Cap -> End Cap, Test Port ->
#        Test Point, Barb / Capillary -> Capillary (at the point on the run, the drop's direction, 15' tube, one
#        per run point); Coupling fittings -> Socket Union.
#   v6 - Auto-Aspire v6: several detectors in one project file - one <detectorinstallation> each (project_xml takes
#        a list of Detector).
#   v5 - Auto-Aspire v5: ASPIRE's full list of NFPA-UL268 7th Edition limits (from its General tab); VEWFD and EWFD
#        first (UL268_MAIN), the rest under Other (UL268_OTHER); the High Airflow guess removed.
#   v4 - Auto-Aspire v4: VEWFD and EWFD written as ASPIRE stores them (UL7_NFPA 76 - VEWFD / EWFD).
#   v3 - Auto-Aspire v3: VEWFD and EWFD added to the NFPA-UL268 7th Edition limits.
"""Writes a VESDA detector's pipe runs as an ASPIRE project (.aspire, an XML file), modelled on a project made by
hand in ASPIRE from VESDA Pipe Lengths' CSV.

One <pipe> per run (PORT #, from the pipe type's number as VESDA Pipe Swap reads it), its main run (S0) as Section0:
    Elbow           -> Bend  (Bend 90, VP-ELB-90; a VP-ELB-45 family whose Angle isn't 90 degrees: Bend 45,
                       VP-ELB-45; the direction relative to the detector as F / B / L / R / U / D)
    Coupling        -> Union (Socket Union, VP-UNION)
    and by Address Type (VESDA Tools - Config); hole size from the end of the type name (INSERT 5/64" -> 5/64"):
    In Pipe         -> Hole
    End Cap         -> Endcap
    Test Port       -> Testpoint (VSP-TP-KIT-US)
    Barb, Capillary -> Capillary (E700-CAP-KIT) at the point on the run the drop leaves from, in the drop's
                       direction, 15' of 0.375" tube; a Barb and the Capillary dropping from it are one item
each with rel (the pipe since the item before it) and distance (from the detector). Other fittings (couplings,
caps ...) are passed over, their pipe counted in the next item's rel. A pipe's length is to its last sample hole.

Project = the Revit file name, Installer = Nexus, Date = today. General: Detector Name = the detector's Panel #; Detector Type = VEU / VEP / VEP-1 / VES found in its family or type
name (asked if none); End Cap Usage = Create a Balanced Design; NFPA-UL268 7th Edition limit = asked; Aspirator
Speed = 80% of the type's maximum. Sampling Point Sensitivity: Alert, Action, Fire 1 and Fire 2 shown, safety
factor 0% for all. ASPIRE's own results (flows, pressures, transport times ...) are written as 0 with the
calculation marked not valid, so ASPIRE recalculates them.

Not exported yet (listed after export): branches off the main run (S1, S2 ...).

Pure (no Revit, tested):  aspire_length, match_detector_type, match_hole_size, direction_letter, run_items,
                          project_xml
Revit:                    runs_for_device(doc, device, allowed) -> ([AspireRun], warnings)"""
import re

# ---------------- Settings ----------------
DETECTOR_TYPES = ["VEP-1", "VEU", "VEP", "VES"]          # checked in this order (VEP-1 before VEP)
ASPIRATOR_SPEED = {"VEU": 8, "VEP": 4, "VEP-1": 4, "VES": 8}   # 80% of each type's maximum (10 / 5 / 5 / 10)
ENDCAP_USAGE = "Create a Balanced Design"
# NFPA-UL268 7th Edition limits, as ASPIRE lists and stores them. Auto-Aspire offers VEWFD, EWFD and Other first
# (UL268_MAIN: what the user picks -> what ASPIRE stores); Other opens UL268_OTHER.
UL268_MAIN = [("VEWFD", "UL7_NFPA 76 - VEWFD"), ("EWFD", "UL7_NFPA 76 - EWFD")]
UL268_OTHER_LABEL = "Other"
UL268_OTHER = ["UL7_SA High Sens (Below 300fpm)", "UL7_SA High Sens (Above 300fpm)",
               "UL7_SA Low Sens (Below 300fpm)", "UL7_SA Low Sens (Above 300fpm)",
               "UL7_OA Open Area (Below 300fpm)", "UL7_OA Open Area (Above 300fpm)",
               "UL7_DUCT", "Custom-Limits not enforced"]
HOLE_SIZES = ['5/64"', '1/8"', '9/64"', '5/32"', '11/64"', '3/16"', '13/64"', '1/4"']
DEFAULT_HOLE = '1/8"'
INSTALLER = "Nexus"
BEND_45_FAMILY = "VP-ELB-45"
DIAMETER = "0.874"                          # inside diameter (in) of the pipe, as in the reference project
DIRECTION_LETTERS = {"Front": "F", "Back": "B", "Left": "L", "Right": "R", "Up": "U", "Down": "D"}
DIRECTION_VECTORS = {"F": "X0Y0Z1", "B": "X0Y0Z-1", "L": "X1Y0Z0", "R": "X-1Y0Z0", "U": "X0Y1Z0", "D": "X0Y-1Z0"}
IDENTITY = "1.0,0.0,0.0,0.0,0.0,1.0,0.0,0.0,0.0,0.0,1.0,0.0,0.0,0.0,0.0,1.0"
TESTPOINT_NOTES = ("A Test Point is not a Sample hole, and does not form part of the detection system.\n"
                   "Test Points are used only during commissioning to measure transport time and then only one at a "
                   "time.\nThe Test Point must be blocked during normal operation.")

BEND, HOLE, TESTPOINT, ENDCAP, CAPILLARY_ITEM, UNION = "Bend", "Hole", "Testpoint", "Endcap", "Capillary", "Union"
IN_PIPE, END_CAP, TEST_PORT, BARB, CAPILLARY = u"In Pipe", u"End Cap", u"Test Port", u"Barb", u"Capillary"
ELBOW, COUPLING = u"Elbow", u"Coupling"
ITEM_FOR = {IN_PIPE: HOLE, END_CAP: ENDCAP, TEST_PORT: TESTPOINT, BARB: CAPILLARY_ITEM, CAPILLARY: CAPILLARY_ITEM}
SAMPLE_ITEMS = (HOLE, ENDCAP, CAPILLARY_ITEM)      # counted as sample points (a test point isn't)
CAPILLARY_TUBE = 180.0                             # inches: every capillary is 15' of tube
CAPILLARY_TUBE_DIAMETER = "0.375"


# ---------------- Text ----------------
def aspire_length(inches):
    """ASPIRE's length text: 15' 8", 6", 15', 16' 1/2", 0' (inches already rounded to 1/2")."""
    halves = int(round(inches * 2))
    ft, rem = divmod(halves, 24)
    whole, half = divmod(rem, 2)
    if not rem:
        return u"%d'" % ft
    inch = (u"%d 1/2" % whole if whole else u"1/2") if half else u"%d" % whole
    return (u"%d' %s\"" % (ft, inch)) if ft else (u"%s\"" % inch)


def _attr(value):
    text = u"%s" % value
    return text.replace(u"&", u"&amp;").replace(u"\"", u"&quot;").replace(u"<", u"&lt;").replace(u">", u"&gt;")


def _element(tag, attrs, close=True):
    body = u" ".join(u"%s=\"%s\"" % (k, _attr(v)) for k, v in attrs)
    return u"<%s %s%s>" % (tag, body, u"/" if close else u"")


TYPE_PATTERNS = [("VEP-1", r"(?<![A-Z0-9])VEP[-\s]?1(?!\d)"), ("VEU", r"(?<![A-Z0-9])VEU(?![A-Z])"),
                 ("VEP", r"(?<![A-Z0-9])VEP(?![A-Z])"), ("VES", r"(?<![A-Z0-9])VES(?![A-Z])")]


def match_detector_type(*names):
    """VEU / VEP / VEP-1 / VES found in any of the names (family, type ...), or None."""
    for name in names:
        text = (name or u"").upper().replace(u"_", u" ")
        for t, pattern in TYPE_PATTERNS:
            if re.search(pattern, text):
                return t
    return None


def match_hole_size(name, default=DEFAULT_HOLE):
    """The hole size at the end of the type name ('Family : INSERT 5/64"' -> 5/64"), else default."""
    type_name = (name or u"").split(u" : ")[-1]
    found = re.search(r"(\d+)\s*/\s*(\d+)\s*(\"|''|in\.?|inch)?\s*$", type_name, re.I)
    return (u"%s/%s\"" % found.group(1, 2)) if found else default


def is_bend_45(family_name, angle_degrees):
    """True for a VP-ELB-45 elbow whose Angle isn't 90 degrees."""
    if BEND_45_FAMILY not in (family_name or u"").upper():
        return False
    return angle_degrees is None or abs(angle_degrees - 90.0) > 0.5


def direction_letter(direction):
    """F / B / L / R / U / D from a Direction (the larger part of Front-Left etc.), or None."""
    first = (direction or u"").split(u"-")[0].split(u" ")[0].strip()
    return DIRECTION_LETTERS.get(first)


# ---------------- One run ----------------
class Entry(object):
    """One fitting on a run, as runs_for_device reads it from the model."""
    def __init__(self, kind, name, direction, cum, section, address=u"", element_id=None, angle=90, key=None):
        self.kind, self.name, self.direction, self.cum = kind, name, direction, cum
        self.section, self.address, self.element_id, self.angle = section, address, element_id, angle
        self.key = key          # Barb / Capillary: the point on the run they stand for (one item each)


def run_items(entries, port):
    """(items, pipe length inches, holes, notes) for one run: items are dicts in order with type, rel and distance
    (inches) and their type's details. Only section S0; a sample point with the same address as one already
    exported (the end of a flex drop), or a Barb / Capillary on a run point already exported, is left out."""
    items, notes = [], []
    last, seen, keys, holes, sp = 0.0, set(), set(), 0, 0
    pipe_length = 0.0
    for e in entries:
        if e.section != 0:
            continue
        item = None
        if e.kind == ELBOW:
            letter = direction_letter(e.direction)
            if letter is None:
                notes.append(u"PORT %s: elbow %s has no direction, so it was left out." % (port, e.element_id))
                continue
            item = {"type": BEND, "direction": letter, "angle": 45 if e.angle == 45 else 90}
        elif e.kind == COUPLING:
            item = {"type": UNION}
        elif e.kind in ITEM_FOR:
            if e.address and e.address in seen:
                continue
            if e.key is not None and e.key in keys:
                continue
            if e.address:
                seen.add(e.address)
            if e.key is not None:
                keys.add(e.key)
            sp += 1
            item = {"type": ITEM_FOR[e.kind], "hole": match_hole_size(e.name), "spname": u"%s:Section0-%d" % (port, sp)}
            if item["type"] == CAPILLARY_ITEM:
                item["direction"] = direction_letter(e.direction) or "D"
            if item["type"] in SAMPLE_ITEMS:
                holes += 1
        if item is None:
            continue
        item["rel"] = e.cum - last
        item["distance"] = e.cum
        last = e.cum
        if item["type"] in SAMPLE_ITEMS:
            pipe_length = e.cum
        items.append(item)
    if any(e.section != 0 for e in entries):
        notes.append(u"PORT %s: branches off the main run aren't exported yet (only S0)." % port)
    return items, pipe_length, holes, notes


def _item_xml(item):
    rel, dist = aspire_length(item["rel"]), aspire_length(item["distance"])
    if item["type"] == BEND:
        d, angle = item["direction"], item.get("angle", 90)
        return _element("item", [
            ("type", BEND), ("bompartid", "VP-ELB-%d" % angle), ("directionvector", DIRECTION_VECTORS[d]),
            ("typedesc", "Bend %d" % angle), ("direction", d), ("localtransform", IDENTITY), ("rel", rel),
            ("bendradius", '0"'), ("coupling", "0"), ("id", "BEND"), ("diameter", DIAMETER), ("distance", dist),
            ("notes", ""), ("primaryangle", angle)])
    if item["type"] == UNION:
        return _element("item", [
            ("type", UNION), ("bompartid", "VP-UNION"), ("rel", rel), ("coupling", "0"), ("id", "UNION"),
            ("typedesc", "Socket Union"), ("diameter", DIAMETER), ("distance", dist), ("notes", "")])
    if item["type"] == CAPILLARY_ITEM:
        return _element("item", [
            ("type", CAPILLARY_ITEM), ("holediameter", item["hole"]), ("sensitivitypc", "0"), ("typedesc", "Capillary"),
            ("direction", item["direction"]), ("transporttime", "0"), ("thresholdname", ""), ("flowpc", "0.0"),
            ("coupling", "0"), ("diameter", DIAMETER), ("distance", dist), ("notes", ""), ("bompartid", "E700-CAP-KIT"),
            ("spname", item["spname"]), ("pressure", "0"), ("flow", "0.0"), ("tubediameter", CAPILLARY_TUBE_DIAMETER),
            ("tubelength", aspire_length(CAPILLARY_TUBE)), ("dilution", "0"), ("groupname", "[Default Group]"),
            ("rel", rel), ("capillaryintersectionpressure", "0"), ("id", "CAP_KIT")])
    if item["type"] == ENDCAP:
        return _element("item", [
            ("type", ENDCAP), ("holediameter", item["hole"]), ("bompartid", ""), ("sensitivitypc", "0"),
            ("spname", item["spname"]), ("typedesc", "Endcap"), ("pressure", "0"), ("transporttime", "0"),
            ("thresholdname", ""), ("flow", "0.0"), ("dilution", "0"), ("groupname", "[Default Group]"),
            ("flowpc", "0.0"), ("rel", rel), ("coupling", "0"), ("id", "ENDCAP"), ("diameter", DIAMETER),
            ("distance", dist), ("notes", "")])
    test = item["type"] == TESTPOINT
    return _element("item", [
        ("type", item["type"]), ("holediameter", item["hole"]), ("bompartid", "VSP-TP-KIT-US" if test else "HOLE"),
        ("sensitivitypc", "0"), ("spname", item["spname"]), ("typedesc", item["type"]), ("pressure", "0"),
        ("transporttime", "0"), ("thresholdname", ""), ("flow", "0.0"), ("dilution", "0"),
        ("groupname", "[Default Group]"), ("flowpc", "0.0"), ("rel", rel), ("coupling", "0"),
        ("id", "TEST_PNT" if test else "HOLE"), ("diameter", DIAMETER), ("distance", dist),
        ("notes", TESTPOINT_NOTES if test else "")])


def _pipe_xml(port, items, length, holes):
    head = _element("pipe", [
        ("pipenamename", "Pipe:"), ("name", u"PORT %s" % port), ("sensitivity.minimumholesensitivity_action", "0.0625"),
        ("corrugated", "0"), ("action", "0.0625"), ("ambientpressure", "0"), ("sensitivity.safetyfactor_fire2", "0"),
        ("pipelength", aspire_length(length)), ("sensitivity.safetyfactor_fire1", "0"),
        ("sensitivity.minimumholesensitivity_fire1", "0.0625"), ("sensitivity.minimumholesensitivity_fire2", "0.0625"),
        ("sectorfactor", "1.0"), ("sensitivity.minimumholesensitivity_alert", "0.0625"), ("sectorpressure", "240"),
        ("xclenable", "0"), ("pipeflowrate", "0.0"), ("sensitivity.safetyfactor_alert", "0"), ("fire1", "0.0625"),
        ("fire2", "0.0625"), ("numberofsamplepoints", holes), ("alert", "0.0625"),
        ("sensitivity.safetyfactor_action", "0"), ("diameter", DIAMETER), ("notes", "")], close=False)
    lines = [head, _element("pipesection", [("name", "Section0"), ("diameter", DIAMETER), ("notes", "")], close=False)]
    for item in items:
        lines += [_item_xml(item), u""]
    if lines[-1] == u"":
        lines.pop()
    lines += [u"</pipesection>", u"</pipe>"]
    return u"\n".join(lines)


# ---------------- The project ----------------
def _threshold(name, number, transport, minimum, setting, target=""):
    return _element("threshold", [
        ("name", name), ("type", number), ("maximumtransporttime", transport),
        ("sensitivity.minimumholesensitivity", minimum), ("sensitivity.thresholdsettingneeded", setting),
        ("sensitivity.displaythreshold", "1"), ("sensitivity.safetyfactor", "0%"),
        ("sensitivity.appliedthreshold", setting), ("sensitivity.detectorthresholdsetting", setting),
        ("sensitivity.holeaggregation", "1"), ("displayen54target", target), ("sensitivity.targetachieved", "")])


class Detector(object):
    """One detector installation: name (Panel #), type (VEU ...), ul268 limit, runs [(port, items, pipe length
    inches, holes)]."""
    def __init__(self, name, detector_type, ul268, runs):
        self.name, self.type, self.ul268, self.runs = name, detector_type, ul268, runs


def project_xml(project_name, date, detectors):
    """The whole .aspire text: one <detectorinstallation> per Detector."""
    out = [u'<?xml version="1.0" encoding="iso-8859-1"?>', u""]
    out.append(_element("project", [
        ("scanning", "0"), ("address", ""), ("installer", INSTALLER), ("calcversion", "03.01.00-4697"),
        ("holesizes", u";".join(HOLE_SIZES)), ("calculatedby", ""), ("date", date), ("units", "Imperial"),
        ("contact", ""), ("name", project_name), ("softwareversion", "03.16.00-4975"), ("oem", "vesda"),
        ("region", "America"), ("enforcedlimit", "3"), ("interface", "1"), ("notes", ""), ("altitude", "0'")],
        close=False))
    for d in detectors:
        out += _detector_xml(d.name, d.type, d.ul268, d.runs)
    out += [u"</project>", u""]
    return u"\n".join(out)


def _detector_xml(detector_name, detector_type, ul268, runs):
    total = sum(r[2] for r in runs)
    holes = sum(r[3] for r in runs)
    out = []
    out.append(_element("detectorinstallation", [
        ("temperature", "68.0"), ("sensitivity.constraint", ul268), ("endcapusage", ENDCAP_USAGE),
        ("aspiratorspeed", ASPIRATOR_SPEED.get(detector_type, 8)), ("exhaustlength", "0'"),
        ("iscalculationvalid", "0"), ("totalpipelength", aspire_length(total)), ("notes", ""),
        ("firethreshold", "0.0117"), ("maximumtransporttime", "85"), ("detectormodels", ""), ("invertdetector", "No"),
        ("exhaustdiameter", DIAMETER), ("relaltitude", "0'"), ("type", detector_type), ("exhaustpressuredrop", "0"),
        ("maximumttvalue", "60"), ("numberofsamplepoints", holes), ("minimumholeflowrate", "2.0"), ("id", ""),
        ("absolutepressure", "1013"), ("systemflowrate", "0.0"), ("application", "default"),
        ("displayen54target", "SAHighSensLowQ"), ("name", detector_name)], close=False))
    out.append(_element("groups", [("usedefbal", "1"), ("minimumflowbalance", "70"), ("balance", "0")], close=False))
    out.append(_element("group", [
        ("name", "[Default Group]"), ("maximumsensitivity", "0.0430"), ("maximumtransporttime", "60"),
        ("maximumeffectivesensitivity", "0.0430"), ("groupoptimization", "0"), ("minimumeffectivesensitivity", "0.0016"),
        ("minimumflowbalance", "70"), ("minimumsensitivity", "0.0016"), ("flowshare", "100"), ("holecount", holes),
        ("aggregate", "0"), ("minimumsuctionpressure", "25"), ("totalflow", "0.0"), ("minimumcalcpressure", "0"),
        ("sensitivity", "0.0117"), ("grouptype", ""), ("id", "1"), ("balance", "0"), ("contributionratio", "100"),
        ("notes", "")]))
    out += [u"</groups>", u""]
    out.append(_element("thresholds", [("actionratio", "40.00"), ("alertratio", "20.00"), ("fire2ratio", "200.00")],
                        close=False))
    out += [_threshold("Alert", "1", "60", "0.0937", "0.0023"), u"",
            _threshold("Action", "2", "60", "0.1875", "0.0047"), u"",
            _threshold("Fire 1", "3", "85", "0.4688", "0.0117", "SAHighSensLowQ"), u"",
            _threshold("Fire 2", "4", "60", "0.9375", "0.0235"), u"</thresholds>", u""]
    for port, items, length, n in runs:
        out += [_pipe_xml(port, items, length, n), u""]
    out.append(u"</detectorinstallation>")
    return out


def write(path, text):
    """Save as ISO-8859-1, as ASPIRE writes its files (characters it can't hold become ?)."""
    import codecs
    with codecs.open(path, "w", "iso-8859-1", errors="replace") as f:
        f.write(text)


# ---------------- Revit ----------------
def angle_degrees(el):
    """The fitting's Angle parameter in degrees, or None."""
    import math
    p = el.LookupParameter("Angle")
    try:
        if p is not None and p.HasValue:
            return math.degrees(p.AsDouble())
    except Exception:
        pass
    return None


class AspireRun(object):
    def __init__(self, port, entries):
        self.port, self.entries = port, entries


def runs_for_device(doc, device, allowed_type_ids):
    """([AspireRun], elements traced) - each run's fittings in order with their kind, direction and distance from
    the detector (lib/vesda_pipe_lengths)."""
    import ew_common as ec
    import vesda_pipe_swap as vps
    import vesda_pipe_lengths as vpl
    traced = vpl.trace_runs(doc, device, allowed_type_ids)
    axes = vpl.detector_axes(device)
    types_lower = vpl.address_types_lower()
    out, elements = [], []
    for run in traced:
        els, kind = run.elements, run.kind
        elements += [els[i] for i, _, _ in run.order]

        def is_pipe(i):
            return kind(i) in (vpl.PIPE, vpl.FLEX)
        inches = dict((i, vpl.round_half_inch(vpl.pipe_length(els[i]))) for i, _, _ in run.order if is_pipe(i))
        cum = vpl.distances_from_start(run.order, run.links, is_pipe, inches.get)
        port = None
        for i, _, _ in run.order:
            if kind(i) == vpl.PIPE:
                try:
                    port = vps.port_number(doc.GetElement(els[i].GetTypeId()))
                except Exception:
                    port = None
                if port is not None:
                    break
        parent = vpl.parents(run.links)

        def drop_from(i, label):
            """(run point id, inches from the detector, direction of the drop) for a Barb / Capillary: a Capillary
            stands for the point its flex leaves the run; a Barb is that point."""
            point, child = i, None
            if label == CAPILLARY:
                child, point = i, parent.get(i)
                while point is not None and kind(point) == vpl.FLEX:
                    child, point = point, parent.get(point)
                if point is None:
                    return i, cum.get(i, 0.0), u""
            else:
                branches = run.links.get(i, (None, []))[1]
                child = branches[0] if branches else None
            v = vpl.leaving_direction(els[point], child) if child is not None else None
            return point, cum.get(point, 0.0), (vpl.direction_name(v, *axes) if v is not None else u"")

        def in_drop(i):
            """True when the element is beyond a flex pipe (on a drop, not on the run)."""
            cur = parent.get(i)
            while cur is not None:
                if kind(cur) == vpl.FLEX:
                    return True
                cur = parent.get(cur)
            return False

        entries = []
        for i, section, _ in run.order:
            if is_pipe(i):
                continue
            el = els[i]
            label = vpl.kind_label(el, kind(i), types_lower)
            if label not in ITEM_FOR and in_drop(i):
                continue            # a plain fitting on a flex drop isn't on the ASPIRE pipe
            main, _branches = vpl.bend_direction(run, i, el, axes)
            key, at = None, cum.get(i, 0.0)
            if label in (BARB, CAPILLARY):
                key, at, main = drop_from(i, label)
            angle = 90
            if label == ELBOW:
                try:
                    family = el.Symbol.Family.Name
                except Exception:
                    family = u""
                angle = 45 if is_bend_45(family, angle_degrees(el)) else 90
            entries.append(Entry(label, vpl.element_name(doc, el), main, at, section,
                                 ec.named_value(el, vpl.ADDRESS_PARAM), ec.eid_int(el.Id), angle, key))
        out.append(AspireRun(port if port is not None else run.number, entries))
    return out, elements
