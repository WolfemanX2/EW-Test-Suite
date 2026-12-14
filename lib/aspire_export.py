# -*- coding: utf-8 -*-
# aspire_export module - version v21
# Change log (last change first):
#   v21 - Auto-Aspire v26: sampling points are merged by run point (key) only, not by ADDRESS - copied branches
#         whose points carry the same ADDRESS as an earlier branch were dropped (the branch ended at its elbow);
#         a repeated ADDRESS is now listed under Check in ASPIRE. Gap text 1/2".
#   v20 - Auto-Aspire v24: an elbow's angle is measured in the model - the bend between the pipe coming in and the
#         pipe going out (180 - the angle between the two ports' directions); the Angle parameter, then the family
#         name, only when it can't be measured. bend_from_directions.
#   v19 - Auto-Aspire v23: an elbow counts as Bend 90 / Bend 45 only when its Angle is within 5 degrees of 90 / 45
#         (93 -> 90); any other angle is left out and listed under Check in ASPIRE. bend_angle replaces is_bend_45.
#   v18 - Auto-Aspire v22: Detector(exhaust=inches) - written as the detector's exhaustlength (0' when none).
#   v17 - Auto-Aspire v19: a Barb and the Capillary dropping from it (one ASPIRE Capillary) take the hole size
#         from the Capillary's type name (the Barb's only when the Capillary's has none); before, the Barb's name
#         came first and a Barb without a size gave the default.
"""Writes VESDA detectors' pipe runs as an ASPIRE project (.aspire, an XML file), modelled on projects made by hand in
ASPIRE (the reference files from Thistle Landing, ASD-2B14 / ASD-2B16).

One <pipe> per run (PORT #, from the pipe type's number as VESDA Pipe Swap reads it), starting in Section0:
    Elbow           -> Bend 90 (VP-ELB-90) or Bend 45 (VP-ELB-45) when its bend, measured between its pipes in the
                       model (else its Angle parameter, else its family name), is within 5 degrees of it (else left out)
    Union fitting   -> Socket Union (VP-UNION)
    Tee, run straight through          -> Branch (VP-TEE, DROPPIPE): the side outlet's pipe in a new section, then
                                          the run carrying on in another
    Tee fed through its side outlet    -> Tee (Tbranch, VP-TEE): the side with the most pipe keeps the section's
                                          name, the other side a new section
    and by Aspire Fitting Type (VESDA Tools - Config; Socket Union and Elbow, Branch / Tee picked from the model as above; N/A is left out); hole size from the end of the type name (INSERT 5/64" -> 5/64"):
    Sampling Hole   -> Hole
    End Cap         -> Endcap
    Test Point      -> Testpoint (VSP-TP-KIT-US); a run or branch ending in a bare pipe ends in one too
    Barb, Capillary -> Capillary (E700-CAP-KIT) at the point on the run the drop leaves from, in the drop's
                       direction, 15' of 0.375" tube; a Barb and the Capillary dropping from it are one item
                       (hole size from the Capillary's type name, else the Barb's)
Directions are relative to the detector: F / B / L / R / U / D, or two of them for an angle (BL, FR ...). Each item
has rel (the pipe since the item before it in its section, or since the tee) and distance (from the detector). Other
fittings (couplings, caps without an Aspire Fitting Type ...) are passed over. A pipe's length is its pipe out to the last
sample point of each section; sample points are holes, end caps and capillaries (not test points).

Project = the Revit file name, Installer = Nexus, Date = today. General: Detector Name = Panel #; Detector Type =
VEU / VEP / VEP-1 / VES found in its family or type name; End Cap Usage = Create a Balanced Design; detection
criteria chosen (CRITERIA: sets the NFPA-UL268 limit, target, threshold sensitivities and transport time);
Aspirator Speed = 80% of the type's maximum; safety factor 0% for all. ASPIRE's own results (flows, pressures ...)
are written as 0 with the calculation marked not valid, so ASPIRE recalculates them.

Pure (no Revit, tested):  aspire_length, match_detector_type, match_hole_size, direction_letters, split_kind,
                          pipe_sections, project_xml
Revit:                    runs_for_device(doc, device, allowed) -> ([AspireRun], elements traced)"""
import re

# ---------------- Settings ----------------
DETECTOR_TYPES = ["VEP-1", "VEU", "VEP", "VES"]          # checked in this order (VEP-1 before VEP)
ASPIRATOR_SPEED = {"VEU": 8, "VEP": 4, "VEP-1": 4, "VES": 8}   # 80% of each type's maximum (10 / 5 / 5 / 10)
ENDCAP_USAGE = "Create a Balanced Design"


class Criteria(object):
    """A detection criterion as ASPIRE stores it (from the ASD-2B16 reference): limit, target, Fire 1 transport
    time, (Alert, Action, Fire 1, Fire 2) minimum hole sensitivities and threshold settings, group sensitivities."""
    def __init__(self, label, limit, target, fire1_time, minimum, setting, group_max, group_min):
        self.label, self.limit, self.target, self.fire1_time = label, limit, target, fire1_time
        self.minimum, self.setting, self.group_max, self.group_min = minimum, setting, group_max, group_min


CRITERIA = [
    Criteria("VEWFD", "UL7_NFPA 76 - VEWFD", "Nfpa76VEWFD", "60",
             ("0.2000", "0.4000", "1.0000", "2.0000"), ("0.0023", "0.0048", "0.0120", "0.0240"), "0.0433", "0.0016"),
    Criteria("EWFD", "UL7_NFPA 76 - EWFD", "Nfpa76EWFD", "63",
             ("0.3000", "0.6000", "1.5000", "3.0000"), ("0.0035", "0.0071", "0.0180", "0.0360"), "0.0492", "0.0016"),
    Criteria("High Sens (Below 300fpm)", "UL7_SA High Sens (Below 300fpm)", "SAHighSensLowQ", "85",
             ("0.0937", "0.1875", "0.4688", "0.9375"), ("0.0011", "0.0022", "0.0056", "0.0112"), "0.0368", "0.0016"),
    Criteria("High Sens (Above 300fpm)", "UL7_SA High Sens (Above 300fpm)", "SAHighSensHighQ", "79",
             ("0.0937", "0.1875", "0.4688", "0.9375"), ("0.0011", "0.0022", "0.0056", "0.0112"), "0.0368", "0.0016"),
    Criteria("Low Sens (Below 300fpm)", "UL7_SA Low Sens (Below 300fpm)", "SALowSensLowQ", "50",
             ("0.6250", "1.2500", "3.1250", "6.2500"), ("0.0074", "0.0149", "0.0375", "0.0751"), "0.0687", "0.0062"),
    Criteria("Low Sens (Above 300fpm)", "UL7_SA Low Sens (Above 300fpm)", "SALowSensHighQ", "50",
             ("0.6250", "1.2500", "3.1250", "6.2500"), ("0.0074", "0.0149", "0.0375", "0.0751"), "0.0687", "0.0062"),
]
CRITERIA_MAIN = ["VEWFD", "EWFD"]          # asked first; Other lists the rest
CRITERIA_OTHER_LABEL = "Other"


def criteria(label):
    for c in CRITERIA:
        if c.label == label:
            return c
    return None


HOLE_SIZES = ['5/64"', '1/8"', '9/64"', '5/32"', '11/64"', '3/16"', '13/64"', '1/4"']
DEFAULT_HOLE = '1/8"'
INSTALLER = "Nexus"
BEND_45_FAMILY = "VP-ELB-45"
DIAMETER = "0.874"                          # inside diameter (in) of the pipe, as in the reference projects
DIRECTION_LETTERS = {"Front": "F", "Back": "B", "Left": "L", "Right": "R", "Up": "U", "Down": "D"}
LETTER_ORDER = "FBLRUD"                     # ASPIRE writes front / back first (BL, FR ...)
LETTER_VECTOR = {"F": (0, 0, 1), "B": (0, 0, -1), "L": (1, 0, 0), "R": (-1, 0, 0), "U": (0, 1, 0), "D": (0, -1, 0)}
IDENTITY = "1.0,0.0,0.0,0.0,0.0,1.0,0.0,0.0,0.0,0.0,1.0,0.0,0.0,0.0,0.0,1.0"
TESTPOINT_NOTES = ("A Test Point is not a Sample hole, and does not form part of the detection system.\n"
                   "Test Points are used only during commissioning to measure transport time and then only one at a "
                   "time.\nThe Test Point must be blocked during normal operation.")

BEND, HOLE, TESTPOINT, ENDCAP, CAPILLARY_ITEM = "Bend", "Hole", "Testpoint", "Endcap", "Capillary"
UNION_ITEM, BRANCH, TBRANCH = "Union", "Branch", "Tbranch"
SAMPLING_HOLE, END_CAP, TEST_POINT, BARB, CAPILLARY = u"Sampling Hole", u"End Cap", u"Test Point", u"Barb", u"Capillary"
ELBOW, UNION = u"Elbow", u"Union"                  # a fitting's Part Type
SOCKET_UNION = u"Socket Union"                     # an Aspire Fitting Type (VESDA Tools - Config); N/A: left out
SPLIT = u"Split"                                   # an Entry standing for a tee that splits the run
ITEM_FOR = {SAMPLING_HOLE: HOLE, END_CAP: ENDCAP, TEST_POINT: TESTPOINT, BARB: CAPILLARY_ITEM,
            CAPILLARY: CAPILLARY_ITEM}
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


ANGLE_TOLERANCE = 5.0      # degrees either side of 90 / 45 that still count as that bend


def bend_from_directions(into, out_of):
    """Degrees the pipe turns at a fitting: 180 - the angle between the directions out of the fitting toward the
    pipe coming in and toward the pipe going out (opposite = straight = 0, square = 90). None if either is missing."""
    import math
    if into is None or out_of is None:
        return None
    la = sum(c * c for c in into) ** 0.5
    lb = sum(c * c for c in out_of) ** 0.5
    if la < 1e-9 or lb < 1e-9:
        return None
    cos = max(-1.0, min(1.0, sum(a * b for a, b in zip(into, out_of)) / (la * lb)))
    return 180.0 - math.degrees(math.acos(cos))


def bend_angle(family_name, angle_degrees):
    """90 or 45 when the elbow's Angle is within ANGLE_TOLERANCE of it (93 -> 90, 47 -> 45), else None (not a Bend 90
    or 45). Only an elbow with no Angle goes by its family name (VP-ELB-45, else 90)."""
    if angle_degrees is None:
        return 45 if BEND_45_FAMILY in (family_name or u"").upper() else 90
    for angle in (90, 45):
        if abs(angle_degrees - angle) <= ANGLE_TOLERANCE + 1e-9:
            return angle
    return None


def direction_letters(direction):
    """ASPIRE's direction from a Direction: 'Front' -> F, 'Left-Back' -> BL (front / back first), the main part
    of 'Front (branch Left)'; None if there is none."""
    main = (direction or u"").split(u"(")[0].strip()
    letters = [DIRECTION_LETTERS.get(p.strip()) for p in main.split(u"-") if p.strip()]
    if not letters or None in letters:
        return None
    return u"".join(sorted(set(letters), key=LETTER_ORDER.index))


def direction_vector(letters):
    """X0Y0Z1 for F, X1Y0Z-1 for BL ..."""
    x = y = z = 0
    for c in letters:
        dx, dy, dz = LETTER_VECTOR[c]
        x, y, z = x + dx, y + dy, z + dz
    return u"X%dY%dZ%d" % (x, y, z)


def split_kind(incoming, sides):
    """(BRANCH or TBRANCH, straight-through side or None): a tee is a Branch when one side carries straight on from
    the pipe coming in (opposite directions out of the tee), else a Tee fed through its side.
    incoming: (x, y, z) out of the tee toward the pipe coming in; sides: {side: (x, y, z) out of the tee}."""
    if incoming is not None:
        length = sum(c * c for c in incoming) ** 0.5 or 1.0
        for side, v in sides.items():
            if v is None:
                continue
            vl = sum(c * c for c in v) ** 0.5 or 1.0
            if sum(a * b for a, b in zip(incoming, v)) / (length * vl) < -0.9:
                return BRANCH, side
    return TBRANCH, None


# ---------------- One run (pure) ----------------
class Entry(object):
    """One fitting on a run, as runs_for_device reads it from the model. A SPLIT entry is a tee: split is BRANCH or
    TBRANCH, first / second the entries of its two sides (Branch: the side outlet, then the run carrying on;
    Tee: the side with the most pipe, then the other)."""
    def __init__(self, kind, name, direction, cum, section=0, address=u"", element_id=None, angle=90, key=None,
                 split=None, first=None, second=None):
        self.kind, self.name, self.direction, self.cum = kind, name, direction, cum
        self.section, self.address, self.element_id, self.angle = section, address, element_id, angle
        self.key = key          # Barb / Capillary: the point on the run they stand for (one item each)
        self.split, self.first, self.second = split, first or [], second or []


def pipe_sections(entries, port):
    """(items, pipe length inches, sample points, notes) for one run: items in order as dicts with type, rel and
    distance (inches) and their type's details; a Branch / Tbranch item has "sections": [(name, items), ...]."""
    ctx = {"counter": 0, "seen": {}, "keys": {}, "numbers": {}, "notes": [], "holes": 0, "repeated": set()}

    def merge_size(earlier, e):
        """A Barb and its Capillary are one item: the Capillary's hole size wins, the Barb's fills in."""
        if earlier is None or e.kind not in (BARB, CAPILLARY) or earlier["type"] != CAPILLARY_ITEM:
            return
        size = match_hole_size(e.name, default=None)
        if size and (e.kind == CAPILLARY or not earlier.get("sized")):
            earlier["hole"], earlier["sized"] = size, True

    def item_for(e, logical):
        if e.kind == ELBOW:
            letters = direction_letters(e.direction)
            if not letters:
                ctx["notes"].append(u"PORT %s: elbow %s has no direction, so it was left out." % (port, e.element_id))
                return None
            return {"type": BEND, "direction": letters, "angle": 45 if e.angle == 45 else 90}
        if e.kind == UNION:
            return {"type": UNION_ITEM}
        if e.kind in ITEM_FOR:
            if e.key is not None and e.key in ctx["keys"]:
                merge_size(ctx["keys"][e.key], e)
                return None
            n = ctx["numbers"].get(logical, 0) + 1
            ctx["numbers"][logical] = n
            size = match_hole_size(e.name, default=None)
            item = {"type": ITEM_FOR[e.kind], "hole": size or DEFAULT_HOLE, "sized": bool(size),
                    "spname": u"%s:%s-%d" % (port, logical, n)}
            if e.address:                   # a repeated ADDRESS (e.g. a copied branch): exported, but flagged
                if e.address in ctx["seen"] and e.address not in ctx["repeated"]:
                    ctx["repeated"].add(e.address)
                    ctx["notes"].append(u"PORT %s: ADDRESS %s is on more than one sampling point (a copied branch?) - "
                                        u"run VESDA Sampling Address to renumber them." % (port, e.address))
                ctx["seen"][e.address] = item
            if e.key is not None:
                ctx["keys"][e.key] = item
            if item["type"] == CAPILLARY_ITEM:
                item["direction"] = direction_letters(e.direction) or "D"
            if item["type"] in SAMPLE_ITEMS:
                ctx["holes"] += 1
            return item
        return None

    def section(entries, xml_name, logical, start):
        items, last = [], start
        for e in entries:
            if e.split:
                letters = direction_letters(e.direction) or "D"
                item = {"type": e.split, "direction": letters, "rel": e.cum - last, "distance": e.cum}
                if e.split == BRANCH:
                    ctx["counter"] += 1
                    side = u"Section%d" % ctx["counter"]
                    ctx["counter"] += 1
                    carry_on = u"Section%d" % ctx["counter"]
                    item["sections"] = [(side, section(e.first, side, side, e.cum)),
                                        (carry_on, section(e.second, carry_on, logical, e.cum))]
                else:
                    ctx["counter"] += 1
                    other = u"Section%d" % ctx["counter"]
                    item["sections"] = [(xml_name, section(e.first, xml_name, xml_name, e.cum)),
                                        (other, section(e.second, other, other, e.cum))]
                items.append(item)
                break                       # the sides carry the run on
            item = item_for(e, logical)
            if item is None:
                continue
            item["rel"] = e.cum - last
            item["distance"] = e.cum
            last = e.cum
            items.append(item)
        return items

    items = section(entries, u"Section0", u"Section0", 0.0)
    return items, needed_length(items, 0.0), ctx["holes"], ctx["notes"]


def needed_length(items, start):
    """Inches of pipe out to the last sample point of each section (ASPIRE's pipe length)."""
    reach, sub = 0.0, 0.0
    for item in items:
        if item["type"] in SAMPLE_ITEMS:
            reach = max(reach, item["distance"] - start)
        if "sections" in item:
            inside = sum(needed_length(s, item["distance"]) for _, s in item["sections"])
            if inside > 0:
                reach = max(reach, item["distance"] - start)
                sub += inside
    return reach + sub


# ---------------- XML ----------------
def _item_xml(item):
    rel, dist = aspire_length(item["rel"]), aspire_length(item["distance"])
    t = item["type"]
    if t == BEND:
        d, angle = item["direction"], item.get("angle", 90)
        return _element("item", [
            ("type", BEND), ("bompartid", "VP-ELB-%d" % angle), ("directionvector", direction_vector(d)),
            ("typedesc", "Bend %d" % angle), ("direction", d), ("localtransform", IDENTITY), ("rel", rel),
            ("bendradius", '0"'), ("coupling", "0"), ("id", "BEND_45" if angle == 45 else "BEND"),
            ("diameter", DIAMETER), ("distance", dist), ("notes", ""), ("primaryangle", angle)])
    if t == BRANCH:
        return _element("item", [
            ("type", BRANCH), ("bompartid", "VP-TEE "), ("directionvector", direction_vector(item["direction"])),
            ("rel", rel), ("coupling", "0"), ("id", "DROPPIPE"), ("typedesc", "Branch"),
            ("direction", item["direction"]), ("diameter", DIAMETER), ("distance", dist), ("notes", ""),
            ("primaryangle", "90"), ("localtransform", IDENTITY)])
    if t == TBRANCH:
        return _element("item", [
            ("type", TBRANCH), ("bompartid", "VP-TEE"), ("directionvector", direction_vector(item["direction"])),
            ("rel", rel), ("coupling", "0"), ("id", "TEE"), ("typedesc", "Tee"), ("direction", item["direction"]),
            ("diameter", DIAMETER), ("distance", dist), ("notes", ""), ("primaryangle", "90"),
            ("localtransform", IDENTITY)])
    if t == UNION_ITEM:
        return _element("item", [
            ("type", UNION_ITEM), ("bompartid", "VP-UNION"), ("rel", rel), ("coupling", "0"), ("id", "UNION"),
            ("typedesc", "Socket Union"), ("diameter", DIAMETER), ("distance", dist), ("notes", "")])
    if t == CAPILLARY_ITEM:
        return _element("item", [
            ("type", CAPILLARY_ITEM), ("holediameter", item["hole"]), ("sensitivitypc", "0"), ("typedesc", "Capillary"),
            ("direction", item["direction"]), ("transporttime", "0"), ("thresholdname", ""), ("flowpc", "0.0"),
            ("coupling", "0"), ("diameter", DIAMETER), ("distance", dist), ("notes", ""), ("bompartid", "E700-CAP-KIT"),
            ("spname", item["spname"]), ("pressure", "0"), ("flow", "0.0"), ("tubediameter", CAPILLARY_TUBE_DIAMETER),
            ("tubelength", aspire_length(CAPILLARY_TUBE)), ("dilution", "0"), ("groupname", "[Default Group]"),
            ("rel", rel), ("capillaryintersectionpressure", "0"), ("id", "CAP_KIT")])
    if t == ENDCAP:
        return _element("item", [
            ("type", ENDCAP), ("holediameter", item["hole"]), ("bompartid", ""), ("sensitivitypc", "0"),
            ("spname", item["spname"]), ("typedesc", "Endcap"), ("pressure", "0"), ("transporttime", "0"),
            ("thresholdname", ""), ("flow", "0.0"), ("dilution", "0"), ("groupname", "[Default Group]"),
            ("flowpc", "0.0"), ("rel", rel), ("coupling", "0"), ("id", "ENDCAP"), ("diameter", DIAMETER),
            ("distance", dist), ("notes", "")])
    test = t == TESTPOINT
    return _element("item", [
        ("type", t), ("holediameter", item["hole"]), ("bompartid", "VSP-TP-KIT-US" if test else "HOLE"),
        ("sensitivitypc", "0"), ("spname", item["spname"]), ("typedesc", t), ("pressure", "0"),
        ("transporttime", "0"), ("thresholdname", ""), ("flow", "0.0"), ("dilution", "0"),
        ("groupname", "[Default Group]"), ("flowpc", "0.0"), ("rel", rel), ("coupling", "0"),
        ("id", "TEST_PNT" if test else "HOLE"), ("diameter", DIAMETER), ("distance", dist),
        ("notes", TESTPOINT_NOTES if test else "")])


def _section_xml(name, items):
    lines = [_element("pipesection", [("name", name), ("diameter", DIAMETER), ("notes", "")], close=False)]
    for item in items:
        lines += [_item_xml(item), u""]
        for sub_name, sub_items in item.get("sections", []):
            lines += [_section_xml(sub_name, sub_items), u""]
    if lines[-1] == u"":
        lines.pop()
    lines.append(u"</pipesection>")
    return u"\n".join(lines)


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
    return u"\n".join([head, _section_xml(u"Section0", items), u"</pipe>"])


def _threshold(name, number, transport, minimum, setting, target=""):
    return _element("threshold", [
        ("name", name), ("type", number), ("maximumtransporttime", transport),
        ("sensitivity.minimumholesensitivity", minimum), ("sensitivity.thresholdsettingneeded", setting),
        ("sensitivity.displaythreshold", "1"), ("sensitivity.safetyfactor", "0%"),
        ("sensitivity.appliedthreshold", setting), ("sensitivity.detectorthresholdsetting", setting),
        ("sensitivity.holeaggregation", "1"), ("displayen54target", target), ("sensitivity.targetachieved", "")])


def aspire_pipe_numbers(ports):
    """[(model pipe number, ASPIRE pipe number)] where they differ: ASPIRE numbers a detector's pipes 1, 2, 3 ... in
    the order they're in the file, whatever the model's PORT # (each pipe keeps its PORT # name)."""
    return [(p, n) for n, p in enumerate(ports, 1) if u"%s" % p != u"%d" % n]


class Detector(object):
    """One detector installation: name (Panel #), type (VEU ...), criteria (a Criteria or its label), runs
    [(port, items, pipe length inches, sample points)], exhaust: the exhaust pipe's length in inches (0 = none)."""
    def __init__(self, name, detector_type, criteria_, runs, exhaust=0):
        self.name, self.type, self.runs = name, detector_type, runs
        self.exhaust = exhaust or 0
        self.criteria = criteria(criteria_) if not isinstance(criteria_, Criteria) else criteria_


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
        out += _detector_xml(d)
    out += [u"</project>", u""]
    return u"\n".join(out)


def _detector_xml(d):
    c = d.criteria or CRITERIA[0]
    total = sum(r[2] for r in d.runs)
    holes = sum(r[3] for r in d.runs)
    out = [_element("detectorinstallation", [
        ("temperature", "68.0"), ("sensitivity.constraint", c.limit), ("endcapusage", ENDCAP_USAGE),
        ("aspiratorspeed", ASPIRATOR_SPEED.get(d.type, 8)), ("exhaustlength", aspire_length(d.exhaust)),
        ("iscalculationvalid", "0"), ("totalpipelength", aspire_length(total)), ("notes", ""),
        ("firethreshold", c.setting[2]), ("maximumtransporttime", c.fire1_time), ("detectormodels", ""),
        ("invertdetector", "No"), ("exhaustdiameter", DIAMETER), ("relaltitude", "0'"), ("type", d.type),
        ("exhaustpressuredrop", "0"), ("maximumttvalue", "100"), ("numberofsamplepoints", holes),
        ("minimumholeflowrate", "2.0"), ("id", ""), ("absolutepressure", "1013"), ("systemflowrate", "0.0"),
        ("application", "default"), ("displayen54target", c.target), ("name", d.name)], close=False)]
    out.append(_element("groups", [("usedefbal", "1"), ("minimumflowbalance", "70"), ("balance", "0")], close=False))
    out.append(_element("group", [
        ("name", "[Default Group]"), ("maximumsensitivity", c.group_max), ("maximumtransporttime", "100"),
        ("maximumeffectivesensitivity", c.group_max), ("groupoptimization", "0"),
        ("minimumeffectivesensitivity", c.group_min), ("minimumflowbalance", "70"), ("minimumsensitivity", c.group_min),
        ("flowshare", "100"), ("holecount", holes), ("aggregate", "0"), ("minimumsuctionpressure", "25"),
        ("totalflow", "0.0"), ("minimumcalcpressure", "0"), ("sensitivity", c.setting[2]), ("grouptype", ""),
        ("id", "1"), ("balance", "0"), ("contributionratio", "100"), ("notes", "")]))
    out += [u"</groups>", u""]
    out.append(_element("thresholds", [("actionratio", "40.00"), ("alertratio", "20.00"), ("fire2ratio", "200.00")],
                        close=False))
    out += [_threshold("Alert", "1", "60", c.minimum[0], c.setting[0]), u"",
            _threshold("Action", "2", "60", c.minimum[1], c.setting[1]), u"",
            _threshold("Fire 1", "3", c.fire1_time, c.minimum[2], c.setting[2], c.target), u"",
            _threshold("Fire 2", "4", "60", c.minimum[3], c.setting[3]), u"</thresholds>", u""]
    for port, items, length, n in d.runs:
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
        self.notes = []
        self.open_branches = []     # branch fittings with a port joined to nothing (not even within 1/2")


def runs_for_device(doc, device, allowed_type_ids, types=None):
    """([AspireRun], elements traced) - each run as a tree of Entry (lib/vesda_pipe_lengths): fittings in order with
    their kind, direction and distance from the detector; tees that split the run as SPLIT entries."""
    import conduit_trace as ct
    with ct.link_cache():
        return _runs_for_device(doc, device, allowed_type_ids, types)


def _runs_for_device(doc, device, allowed_type_ids, types=None):
    import conduit_trace as ct
    import ew_common as ec
    import vesda_pipe_swap as vps
    import vesda_pipe_lengths as vpl
    traced = vpl.trace_runs(doc, device, allowed_type_ids)
    axes = vpl.detector_axes(device)
    dev_id = ec.eid_int(device.Id)            # the first fitting's pipe "coming in" is the detector
    types_lower = types or vps.address_types_resolver()   # with the answers to vpl.ask_undefined
    out, elements = [], []
    for run in traced:
        els, kind, links = run.elements, run.kind, run.links
        elements += [els[i] for i, _, _ in run.order]

        def is_pipe(i):
            return kind(i) in (vpl.PIPE, vpl.FLEX)
        inches = dict((i, vpl.round_half_inch(vpl.pipe_length(els[i]))) for i, _, _ in run.order if is_pipe(i))
        cum = vpl.distances_from_start(run.order, links, is_pipe, inches.get)
        parent = vpl.parents(links)
        port = None
        for i, _, _ in run.order:
            if kind(i) == vpl.PIPE:
                try:
                    port = vps.port_number(doc.GetElement(els[i].GetTypeId()))
                except Exception:
                    port = None
                if port is not None:
                    break

        def children(i):
            main, branches = links.get(i, (None, []))
            return ([main] if main is not None else []) + list(branches)

        rigid_cache = {}

        def has_rigid(i):
            """True when there is rigid pipe at or beyond i (not a flex drop)."""
            if i not in rigid_cache:
                todo, found = [i], False
                while todo and not found:
                    n = todo.pop()
                    found = kind(n) == vpl.PIPE
                    todo += children(n)
                rigid_cache[i] = found
            return rigid_cache[i]

        def direction_to(point, child):
            v = vpl.leaving_direction(els[point], child) if child is not None else None
            return vpl.direction_name(v, *axes) if v is not None else u""

        def label_of(i):
            label = vpl.kind_label(els[i], kind(i), types_lower)
            return UNION if label == SOCKET_UNION else label

        def entry(i, label, direction=None, at=None, key=None):
            el = els[i]
            angle = 90
            if label == ELBOW:                           # 45 or 90: the bend measured between its pipes
                try:
                    family = el.Symbol.Family.Name
                except Exception:
                    family = u""
                came_from = parent.get(i, dev_id)
                going_to = run.links.get(i, (None, []))[0]
                degrees = bend_from_directions(
                    vpl.leaving_direction(el, came_from) if came_from is not None else None,
                    vpl.leaving_direction(el, going_to) if going_to is not None else None)
                how = u"bends %.1f degrees between its pipes"
                if degrees is None:                      # can't measure: its Angle parameter, then its family name
                    degrees, how = angle_degrees(el), u"has an Angle of %.1f degrees"
                angle = bend_angle(family, degrees)
                if angle is None:                        # not within 5 degrees of 90 or 45: left out
                    notes.append(u"PORT %s: elbow %d %s (not within %d of 90 or 45), so it was left out."
                                 % (port, ec.eid_int(el.Id), how % degrees, int(ANGLE_TOLERANCE)))
                    label = u"Elbow (other angle)"
            if direction is None:
                direction, _ = vpl.bend_direction(run, i, el, axes)
            return Entry(label, vpl.element_name(doc, el), direction, cum.get(i, 0.0) if at is None else at, 0,
                         ec.named_value(el, vpl.ADDRESS_PARAM), ec.eid_int(el.Id), angle, key)

        def drop_entries(point, first):
            """Sampling points on a flex drop off point: Barb / Capillary as one item at the run point."""
            found, todo = [], [(first, point, first)]
            while todo:
                n, _, start = todo.pop(0)
                if not is_pipe(n):
                    label = label_of(n)
                    if label in ITEM_FOR:
                        if label in (BARB, CAPILLARY):
                            found.append(entry(n, label, direction_to(point, start), cum.get(point, 0.0), point))
                        else:                    # same point as the run's when it copies its ADDRESS
                            address = ec.named_value(els[n], vpl.ADDRESS_PARAM)
                            same = address and address == ec.named_value(els[point], vpl.ADDRESS_PARAM)
                            found.append(entry(n, label, key=point if same else None))
                todo += [(c, n, start) for c in children(n)]
            return found

        def sequence(start):
            entries, cur = [], start
            while cur is not None:
                main, branches = links.get(cur, (None, []))
                if is_pipe(cur):
                    if main is None and not branches:      # a bare end: ASPIRE Test Point
                        entries.append(Entry(TEST_POINT, u"", u"", cum.get(cur, 0.0), key=("end", cur)))
                    cur = main
                    continue
                label = label_of(cur)
                if label == BARB:
                    drop = [b for b in branches if not has_rigid(b)]
                    entries.append(entry(cur, label, direction_to(cur, drop[0]) if drop else u"", key=cur))
                elif label in ITEM_FOR or label in (ELBOW, UNION):          # N/A and others: left out
                    entries.append(entry(cur, label, key=cur if label in ITEM_FOR else None))
                sides = [c for c in children(cur) if has_rigid(c)]
                for d in [c for c in children(cur) if not has_rigid(c)]:
                    entries += drop_entries(cur, d)
                if len(sides) >= 2:
                    vectors = dict((s, vpl.leaving_direction(els[cur], s)) for s in sides)
                    p = parent.get(cur)
                    incoming = vpl.leaving_direction(els[cur], p) if p is not None else None
                    kind_, straight = split_kind(incoming, vectors)
                    if kind_ == BRANCH:
                        first = [s for s in sides if s != straight][0]       # the side outlet
                        second = straight                                    # the run carrying on
                        facing = first
                    else:
                        first = main if main in sides else sides[0]          # the side with the most pipe
                        second = [s for s in sides if s != first][0]
                        facing = first
                    if len(sides) > 2:
                        notes.append(u"PORT %s: a fitting with more than two pipes leaving it (element %d); only two "
                                     u"were exported." % (port, ec.eid_int(els[cur].Id)))
                    entries.append(Entry(SPLIT, vpl.element_name(doc, els[cur]), direction_to(cur, facing),
                                         cum.get(cur, 0.0), element_id=ec.eid_int(els[cur].Id), split=kind_,
                                         first=sequence(first), second=sequence(second)))
                    return entries
                cur = sides[0] if sides else None
            return entries

        notes = []
        open_branches = []
        for i, _, _ in run.order:
            if is_pipe(i) or label_of(i) in ITEM_FOR:
                continue
            groups = ct.connected_elements(els[i], ct.PIPING, ct.PIPE_GAP)
            if len(groups) >= 3 and any(not g for g in groups):
                open_branches.append(els[i])

        start = run.order[0][0] if run.order else None
        tree = sequence(start) if start is not None else []
        r = AspireRun(port if port is not None else run.number, tree)
        r.notes = notes
        r.open_branches = open_branches
        out.append(r)
    return out, elements
