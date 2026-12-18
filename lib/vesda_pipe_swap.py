# -*- coding: utf-8 -*-
# vesda_pipe_swap module - version v26
# Change log (last change first):
#   v26 - Batches by group - VESDA Pipe Swap v24: Plan works out which pipe run each element is on (_find_runs, not
#         joined through the detector) and run_label names it, so each step is done one batch per run.
#   v25 - Code audit (VESDA Pipe Swap v23): Plan.apply remembers pick_part's answer per fitting kind, size and
#         current type - a run's Routing Preferences were read again for every fitting.
#   v24 - Project rule (progress bar, max 10 at a time) - VESDA Pipe Swap v22: Plan.apply takes run(items, fn,
#         label) and works through each step (pipe types, sizes, fittings, sampling points, ADDRESS, rejoining)
#         with it - the tool runs it 10 elements per transaction under a progress bar, inside one group.
#   v23 - VESDA Tools - Config v16: the Branch and Tee Aspire Fitting Types removed (Branch / Tee covers both: picked
#         per fitting from the model); a saved Branch or Tee reads as Branch / Tee.
#   v22 - VESDA Tools - Config v15 / code audit: Aspire Fitting Type "Branch / Tee" (Auto-Aspire picks per fitting
#         from the model); unused AddressTypes.get / any and the IN_PIPE / TEST_PORT names removed; one family
#         listing for loaded_families and shared_families (_fitting_families); config_rows matches types by key once.
"""Swaps the pipe type of a VESDA pipe run without Revit's Change Type rebuilding the run.

Revit's own Change Type re-applies the new type's Routing Preferences to every fitting in the selection, which
replaces the sampling point tees and can break the run. This instead:
  - changes each pipe's type and keeps its size,
  - swaps each ordinary fitting (elbow, tee, cross, transition, union, cap) for a type of its own family: the
    new type's Routing Preferences part when it's in that family, else the family's type named for the new pipe
    ("90° - Pipe 4" -> "90° - Pipe 1"); Revit won't change an MEP fitting to another family,
  - never touches a fitting or accessory set to Exclude from Swapping in VESDA Tools - Config (by type or family),
    nor flex pipes (sampling points on flex pipes off a tee) or fittings joined only to flex pipes,
  - checks every connection afterwards, rejoins any that came apart, and reports what it couldn't,
  - renumbers the ADDRESS parameter to the new type's number (port_number: the last number in the type name):
    pipes are written "<Panel #>: PORT 1" from the detector (Fire Alarm Device) the run connects to, or
    "ASD-##: PORT 1" when it has no Panel #; sampling points on a swapped pipe - on it, on a fitting of it, or at
    the end of a flex pipe off one of its tees - "P4:S0:H3" -> "P1:S0:H3".

Config        excluded_selection() / address_types_resolver() (Aspire Fitting Type: Sampling Hole, Capillary, Barb,
              End Cap, Test Point are sampling points; Socket Union, Elbow, Branch / Tee, N/A) read an
              element's type first, then its family; address_types() by family; config_rows(doc);
              save_settings(families excluded, family types, type excluded, type types)
              sampling_tags() / save_tags(tags) / save_tag(category id, label): tags offered after addressing
Run           is_run_part, is_sampling, collect_run(starts, follow_run)
Swap          candidates / pick_part, Plan(...), Plan.apply(doc, target_type)  (call inside a transaction)"""
from Autodesk.Revit.DB import (BuiltInCategory, BuiltInParameter, ConnectorType, FamilyInstance,
                               PartType, RoutingPreferenceRuleGroupType, PrimarySizeCriterion)
from Autodesk.Revit.DB.Plumbing import Pipe, FlexPipe

import re
import System
from Autodesk.Revit.DB import FilteredElementCollector, Family

import ew_common as ec          # shared helpers (lib/ew_common.py)
import conduit_trace as ct      # connector walk (lib/conduit_trace.py), used here with the piping domain
import config_store as cs       # settings files (lib/config_store.py)

CONFIG_FILE = "vesda_pipe_swap.json"
RUN_CATEGORIES = (BuiltInCategory.OST_PipeCurves, BuiltInCategory.OST_PipeFitting,
                  BuiltInCategory.OST_PipeAccessory, BuiltInCategory.OST_FlexPipeCurves)
SAMPLING_CATEGORIES = (BuiltInCategory.OST_PipeFitting, BuiltInCategory.OST_PipeAccessory)
REJOIN_TOLERANCE = 0.05         # feet (about 5/8"): how far apart two open connectors may be and still be rejoined
SIZE_TOLERANCE = 0.0005         # feet
ADDRESS_PARAM = "ADDRESS"
PANEL_PARAM = "Panel #"
NO_PANEL = "ASD-##"             # pipe address prefix when the detector has no Panel # (or no detector is found)
SAMPLING_PIPE = re.compile(r"^(\s*P)(\d+)(?=\s*:)", re.IGNORECASE)    # "P4:S0:H3"

# Fitting kind -> the Routing Preferences group its replacement comes from
GROUPS = {
    int(PartType.Elbow): RoutingPreferenceRuleGroupType.Elbows,
    int(PartType.Tee): RoutingPreferenceRuleGroupType.Junctions,
    int(PartType.Cross): RoutingPreferenceRuleGroupType.Crosses,
    int(PartType.Transition): RoutingPreferenceRuleGroupType.Transitions,
    int(PartType.Union): RoutingPreferenceRuleGroupType.Unions,
    int(PartType.Cap): RoutingPreferenceRuleGroupType.Caps,
}
KIND_NAMES = {int(PartType.Elbow): "elbow", int(PartType.Tee): "tee", int(PartType.Cross): "cross",
              int(PartType.Transition): "transition", int(PartType.Union): "union", int(PartType.Cap): "cap"}


# ---------------- Config: which families are sampling points ----------------
DEFAULT_CONFIG = cs.default_file("vesda_pipe_swap.default.json")     # office default, when it is in the repository


def config_path():
    """The user's file; a new user starts from a copy of the office default."""
    path = cs.user_file(CONFIG_FILE)
    cs.start_from(path, [DEFAULT_CONFIG])
    return path


# The Aspire Fitting Type column: what Auto-Aspire exports a fitting as. The first five are sampling points, addressed
# by VESDA Sampling Address. Elbow: 45 or 90 from its Angle parameter. N/A: left out of the export. Blank = not set
# yet: Auto-Aspire and VESDA Sampling Address ask (Remember Choice saves the answer on the type).
SAMPLING_HOLE, CAPILLARY, BARB, END_CAP, TEST_POINT = "Sampling Hole", "Capillary", "Barb", "End Cap", "Test Point"
SOCKET_UNION, ELBOW, NA = "Socket Union", "Elbow", "N/A"
BRANCH_OR_TEE = "Branch / Tee"      # Auto-Aspire picks per fitting: Branch when the run goes straight through, else Tee
ADDRESS_TYPES = [SAMPLING_HOLE, CAPILLARY, BARB, END_CAP, TEST_POINT, SOCKET_UNION, ELBOW, BRANCH_OR_TEE, NA]
ADDRESSED = (SAMPLING_HOLE, CAPILLARY, BARB, END_CAP, TEST_POINT)
TAGGED = (SAMPLING_HOLE, CAPILLARY, END_CAP, TEST_POINT)          # tagged after addressing (a Barb isn't)
OLD_NAMES = {u"In Pipe": SAMPLING_HOLE, u"Test Port": TEST_POINT, u"Elbow 90": ELBOW, u"Elbow 45": ELBOW,
             u"Branch": BRANCH_OR_TEE, u"Tee": BRANCH_OR_TEE}


def aspire_type(value):
    """A saved Aspire Fitting Type (old names read as the new ones), or None."""
    value = OLD_NAMES.get(value, value)
    return value if value in ADDRESS_TYPES else None


def address_types():
    """{family name lower: (family name as saved, Aspire Fitting Type)}. Old names carry over (In Pipe -> Sampling
    Hole, Test Port -> Test Point), and so do older files: Sampling Point = Yes -> Sampling Hole, Test Port -> Test
    Point (and a file older than that: the Exclude from Swapping list -> Sampling Hole)."""
    data = cs.read_json(config_path(), {}) or {}
    out = {}
    saved = data.get("address_types")
    if isinstance(saved, dict):
        for name, kind in saved.items():
            if name and aspire_type(kind):
                out[name.lower()] = (name, aspire_type(kind))
        return out
    points = data.get("sampling_point_families")
    if points is None:
        points = data.get("sampling_families", [])
    for name in points:
        if name:
            out[name.lower()] = (name, SAMPLING_HOLE)
    for name in data.get("test_port_families", []):
        if name:
            out[name.lower()] = (name, TEST_POINT)
    return out


def type_key(family, type_name):
    """'Family : Type' - how a type's settings are saved."""
    return u"%s : %s" % (family, type_name)


def element_type_key(el):
    """'Family : Type' of a placed fitting / accessory, or ''."""
    try:
        return type_key(el.Symbol.Family.Name, ec.type_name(el.Symbol))
    except Exception:
        return u""


def _settings():
    return cs.read_json(config_path(), {}) or {}


class Selection(object):
    """Excluded from Swapping, read for an element: its type's setting if it has one, else its family's. Also
    answers 'family name in selection' for older callers."""
    def __init__(self, families, types):
        self.families = set(f.lower() for f in families if f)
        self.types = dict((k.lower(), bool(v)) for k, v in types.items() if k)

    def __contains__(self, family_lower):
        return family_lower in self.families

    def __len__(self):
        return len(self.families) + sum(1 for v in self.types.values() if v)

    def matches(self, el):
        key = element_type_key(el).lower()
        if key in self.types:
            return self.types[key]
        return family_name(el).lower() in self.families


def excluded_selection():
    """Selection of the fittings Excluded from Swapping (by type, else by family)."""
    data = _settings()
    return Selection(data.get("sampling_families", []), data.get("excluded_types") or {})


class AddressTypes(object):
    """Aspire Fitting Type, read for an element: its type's setting, else its family's (None = not set yet).
    of(el) any type; addressed(el) only a sampling point's (Sampling Hole, Capillary, Barb, End Cap, Test Point);
    set(key, value) an answer for this run only."""
    def __init__(self, families, types):
        self.families = dict((low, kind) for low, (_, kind) in families.items())
        self.types = dict((k.lower(), aspire_type(v)) for k, v in types.items() if k and aspire_type(v))

    def of(self, el):
        key = element_type_key(el).lower()
        if self.types.get(key):
            return self.types[key]
        return self.families.get(family_name(el).lower())

    def undefined(self, el):
        return self.of(el) is None

    def set(self, key, value):
        self.types[key.lower()] = aspire_type(value)

    def addressed(self, el):
        kind = self.of(el)
        return kind if kind in ADDRESSED else None


def address_types_resolver():
    """AddressTypes from VESDA Tools - Config."""
    return AddressTypes(address_types(), _settings().get("type_address_types") or {})


TAG_KEYS = {int(BuiltInCategory.OST_PipeFitting): "Pipe Fitting", int(BuiltInCategory.OST_PipeAccessory): "Pipe Accessory"}


def sampling_tags():
    """{category id (Pipe Fitting / Pipe Accessory): tag type label 'Family : Type'} - the tags VESDA Sampling
    Address offers to place on the sampling points it addressed."""
    data = cs.read_json(config_path(), {}) or {}
    saved = data.get("tags") or {}
    return dict((cat, saved.get(name)) for cat, name in TAG_KEYS.items() if saved.get(name))


def save_tags(tags):
    """Save {category id: label} (blank or missing = none)."""
    data = cs.read_json(config_path(), {}) or {}
    data["tags"] = dict((TAG_KEYS[cat], label) for cat, label in tags.items() if cat in TAG_KEYS and label)
    cs.write_json(config_path(), data)


def standard_hole_size():
    """The Standard Hole Size ('5/64"' ...) from VESDA Tools - Config, or None: VESDA Sampling Address adds the size
    to the address of a hole of any other size (P#:S#:H#:1/8")."""
    return _settings().get("standard_hole_size") or None


def save_standard_hole_size(size):
    data = _settings()
    if size:
        data["standard_hole_size"] = size
    else:
        data.pop("standard_hole_size", None)
    cs.write_json(config_path(), data)


def save_tag(cat, label):
    """Save one category's tag (picked while tagging), keeping the other."""
    tags = sampling_tags()
    tags[cat] = label
    save_tags(tags)


def fitting_kind_name(family):
    """What kind of fitting a family is, for the config table: its Part Type ('Elbow', 'Tee', 'Multi Port' ...)
    for a pipe fitting, 'Pipe Accessory' for an accessory."""
    try:
        if ec.eid_int(family.FamilyCategory.Id) == int(BuiltInCategory.OST_PipeAccessory):
            return "Pipe Accessory"
    except Exception:
        pass
    try:
        value = family.get_Parameter(BuiltInParameter.FAMILY_CONTENT_PART_TYPE).AsInteger()
        name = System.Enum.ToObject(PartType, value).ToString()
    except Exception:
        return "Pipe Fitting"
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)       # MultiPort -> Multi Port


def _fitting_families(doc):
    """The Pipe Fitting and Pipe Accessory families loaded in the project."""
    cat_ids = set(int(c) for c in SAMPLING_CATEGORIES)
    for fam in FilteredElementCollector(doc).OfClass(Family):
        try:
            if fam.FamilyCategory is not None and ec.eid_int(fam.FamilyCategory.Id) in cat_ids:
                yield fam
        except Exception:
            pass


def loaded_families(doc):
    """[(family name, fitting kind, [type names])] of every Pipe Fitting and Pipe Accessory family loaded in the
    project."""
    out = []
    for fam in _fitting_families(doc):
        names = []
        try:
            for sid in fam.GetFamilySymbolIds():
                names.append(ec.type_name(fam.Document.GetElement(sid)))
        except Exception:
            pass
        out.append((fam.Name, fitting_kind_name(fam), sorted(n for n in names if n)))
    return out


def config_rows(doc):
    """[dict] for the table, one per family: family, kind (None if not loaded here), excluded, address ("" = none),
    types [dict: name, loaded, excluded, address] - each type's own setting, or its family's when it has none. Every
    Pipe Fitting and Pipe Accessory family loaded in the project, plus families and types with saved settings that
    aren't loaded here."""
    data = _settings()
    fam_excluded = set(n.lower() for n in data.get("sampling_families", []) if n)
    fam_types = address_types()
    type_excluded = dict((k, bool(v)) for k, v in (data.get("excluded_types") or {}).items() if k)
    type_types = dict((k, aspire_type(v) or u"") for k, v in (data.get("type_address_types") or {}).items() if k)
    names = dict((n.lower(), n) for n in data.get("sampling_families", []) if n)
    for low, (name, _) in fam_types.items():
        names.setdefault(low, name)
    saved_types = {}
    for key in list(type_excluded) + list(type_types):
        family, _, tname = key.partition(u" : ")
        if tname:
            names.setdefault(family.lower(), family)
            saved_types.setdefault(family.lower(), set()).add(tname)
    loaded = dict((n.lower(), (n, kind, types)) for n, kind, types in loaded_families(doc))
    excluded_by_key = dict((k.lower(), v) for k, v in type_excluded.items())
    aspire_by_key = dict((k.lower(), v) for k, v in type_types.items())
    rows = []
    for low in set(names) | set(loaded):
        name, kind, here = loaded.get(low, (names.get(low), None, []))
        f_excl = low in fam_excluded
        f_addr = fam_types[low][1] if low in fam_types else u""
        types = []
        for tname in sorted(set(here) | saved_types.get(low, set()), key=lambda t: t.lower()):
            k = type_key(name, tname).lower()
            types.append({"name": tname, "loaded": tname in here,
                          "excluded": excluded_by_key.get(k, f_excl), "address": aspire_by_key.get(k) or f_addr})
        rows.append({"family": name, "kind": kind, "excluded": f_excl, "address": f_addr, "types": types})
    return sorted(rows, key=lambda r: r["family"].lower())


def shared_families(doc):
    """{family name lower} of the Pipe Fitting and Pipe Accessory families loaded in the project that are Shared."""
    out = set()
    for fam in _fitting_families(doc):
        try:
            p = fam.get_Parameter(BuiltInParameter.FAMILY_SHARED)
            if p is not None and p.AsInteger() == 1:
                out.add(fam.Name.lower())
        except Exception:
            pass
    return out


def remember_type(key, value):
    """Remember Choice: the type 'Family : Type' gets this Aspire Fitting Type in VESDA Tools - Config (its family's
    setting is kept). None when saved, else the error."""
    try:
        data = _settings()
        saved = data.get("type_address_types") or {}
        for k in [k for k in saved if k.lower() == key.lower()]:
            del saved[k]
        saved[key] = aspire_type(value) or u""
        data["type_address_types"] = saved
        cs.write_json(config_path(), data)
        return None
    except Exception as err:
        return u"%s" % err


def save_settings(families_excluded, family_types, types_excluded, types_address):
    """Save Exclude from Swapping and Aspire Fitting Types by family ([names], {name: type}) and by type ({'Family : Type':
    True / False}, {'Family : Type': type or ''}) - a type's entry wins over its family's."""
    data = _settings()
    data["sampling_families"] = sorted(set(n for n in families_excluded if n), key=lambda n: n.lower())
    data["address_types"] = dict((n, aspire_type(k)) for n, k in family_types.items() if n and aspire_type(k))
    data["excluded_types"] = dict((k, bool(v)) for k, v in types_excluded.items() if k)
    data["type_address_types"] = dict((k, aspire_type(v) or u"") for k, v in types_address.items() if k)
    for old in ("sampling_point_families", "test_port_families"):
        data.pop(old, None)
    cs.write_json(config_path(), data)


# ---------------- What's in a run ----------------
def _cat(el):
    try:
        return ec.eid_int(el.Category.Id)
    except Exception:
        return None


def is_run_part(el):
    """A pipe, flex pipe, pipe fitting or pipe accessory."""
    c = _cat(el)
    return c is not None and any(c == int(x) for x in RUN_CATEGORIES)


def is_pipe(el):
    return isinstance(el, Pipe)


def family_name(el):
    try:
        return el.Symbol.Family.Name
    except Exception:
        return ""


def is_sampling(el, names_lower):
    """True for a fitting / accessory listed as a sampling point: names_lower is a Selection (by type, else by
    family) or a set of family names."""
    if not isinstance(el, FamilyInstance):
        return False
    if hasattr(names_lower, "matches"):
        return names_lower.matches(el)
    return family_name(el).lower() in names_lower


def is_flex(el):
    return isinstance(el, FlexPipe)


def quiet_warning(text):
    """The Revit message VESDA Pipe Swap dismisses: "Changing the family for a MEP fitting might cause unexpected
    results." (shown when a fitting is swapped to another family). The tool checks every connection itself after the
    swap (rejoins, or lists and selects what broke)."""
    t = text.lower()
    return "fitting" in t and ("unexpected" in t or "swap" in t)


def sampling_reached(pipes, sampling_lower):
    """{id: sampling point} on these pipes: joined to one, or reached from one through fittings, accessories and
    flex pipes (a sampling point at the end of a flex pipe off a tee) - never through another rigid pipe."""
    out = {}
    def enter(n):
        return is_run_part(n) and not is_pipe(n)
    for p in pipes:
        parent, elements, order = ct.walk(p, enter, domain=ct.PIPING, gap=ct.PIPE_GAP)
        for i, el in elements.items():
            if i != ec.eid(p) and is_sampling(el, sampling_lower):
                out[i] = el
    return out


def is_fitting(el):
    return isinstance(el, FamilyInstance) and _cat(el) == int(BuiltInCategory.OST_PipeFitting)


def part_type(el):
    try:
        return int(el.MEPModel.PartType)
    except Exception:
        return None


def collect_run(starts, follow_run):
    """The elements to work on: the starts themselves, or everything joined to them through pipe connectors
    (pipes, fittings and accessories; equipment such as the detector ends the run)."""
    found = {}
    for s in starts:
        if s is None:
            continue
        if not follow_run:
            found[ec.eid(s)] = s
            continue
        if ec.eid(s) in found:
            continue
        parent, elements, order = ct.walk(s, is_run_part, domain=ct.PIPING, gap=ct.PIPE_GAP)
        found.update(elements)
    return list(found.values())


# ---------------- Connections ----------------
def _connectors(el):
    return ct.conduit_connectors(el, ct.PIPING)


def _links(el):
    """Pairs (id, id) of el and each element physically joined to it."""
    own = ec.eid(el)
    out = set()
    for c in _connectors(el):
        try:
            if not c.IsConnected:
                continue
            for r in c.AllRefs:
                if r.ConnectorType == ConnectorType.Logical:
                    continue
                o = r.Owner
                if o is not None and ec.eid(o) != own:
                    out.add((min(own, ec.eid(o)), max(own, ec.eid(o))))
        except Exception:
            pass
    return out


def _alive(el):
    try:
        return el is not None and el.IsValidObject
    except Exception:
        return False


def _rejoin(a, b):
    """Join the closest open connectors of two elements, if they are within REJOIN_TOLERANCE. True if joined."""
    if not (_alive(a) and _alive(b)):
        return False
    best = None
    for ca in _connectors(a):
        if ca.IsConnected:
            continue
        for cb in _connectors(b):
            if cb.IsConnected:
                continue
            try:
                d = ca.Origin.DistanceTo(cb.Origin)
            except Exception:
                continue
            if d <= REJOIN_TOLERANCE and (best is None or d < best[0]):
                best = (d, ca, cb)
    if best is None:
        return False
    try:
        best[1].ConnectTo(best[2])
        return True
    except Exception:
        return False


# ---------------- Sizes and Routing Preferences ----------------
def _fitting_size(el):
    """Largest connector diameter of a fitting (feet), or None."""
    sizes = []
    for c in _connectors(el):
        try:
            sizes.append(c.Radius * 2.0)
        except Exception:
            pass
    return max(sizes) if sizes else None


def _family_part_type(symbol):
    try:
        return symbol.Family.get_Parameter(BuiltInParameter.FAMILY_CONTENT_PART_TYPE).AsInteger()
    except Exception:
        return None


def _size_ok(rule, size):
    if size is None:
        return True
    try:
        for i in range(rule.NumberOfCriteria):
            crit = rule.GetCriterion(i)
            if isinstance(crit, PrimarySizeCriterion):
                if size < crit.MinimumSize - SIZE_TOLERANCE or size > crit.MaximumSize + SIZE_TOLERANCE:
                    return False
    except Exception:
        pass
    return True


def candidates(doc, pipe_type, kind, size, sampling_lower):
    """The fitting types the pipe type's Routing Preferences give for this kind of fitting at this size, in rule
    order: rules whose size range fits, families of that kind first (a tee only ever gets a tee - the Junctions
    group also holds taps). Sampling point families are never included."""
    group = GROUPS.get(kind)
    if group is None:
        return []
    rpm = pipe_type.RoutingPreferenceManager
    same_kind, any_kind = [], []
    for i in range(rpm.GetNumberOfRules(group)):
        try:
            rule = rpm.GetRule(group, i)
            sym = doc.GetElement(rule.MEPPartId)
        except Exception:
            continue
        if sym is None or not _size_ok(rule, size):
            continue
        try:
            if sym.Family.Name.lower() in sampling_lower:
                continue
        except Exception:
            pass
        (same_kind if _family_part_type(sym) == kind else any_kind).append(sym)
    if kind == int(PartType.Tee):
        return same_kind
    return same_kind + any_kind


def _number_swapped(name, number):
    """name with its last whole number changed to number ("90° - Pipe 4", 1 -> "90° - Pipe 1"), or None."""
    found = list(re.finditer(r"\d+", name or ""))
    if not found:
        return None
    m = found[-1]
    return name[:m.start()] + str(number) + name[m.end():]


def same_family_type(doc, fitting, number):
    """The type of the fitting's own family named like its current type with the last number changed to the new
    pipe type's number ("90° - Pipe 4" -> "90° - Pipe 1"), or None."""
    if number is None:
        return None
    try:
        current = fitting.Symbol
        wanted = _number_swapped(ec.type_name(current), number)
        if not wanted or wanted == ec.type_name(current):
            return None
        for sid in current.Family.GetFamilySymbolIds():
            sym = doc.GetElement(sid)
            if sym is not None and ec.type_name(sym).strip().lower() == wanted.strip().lower():
                return sym
    except Exception:
        pass
    return None


def pick_part(doc, fitting, target_type, kind, size, number, sampling_lower):
    """(the type to change the fitting to, or None; the other families Routing Preferences named, if that's why
    None). Only a type of the fitting's own family is ever returned: Revit refuses to change an MEP fitting to
    another family ("Changing the family for a MEP fitting might cause unexpected results" is an error)."""
    found = candidates(doc, target_type, kind, size, sampling_lower)
    try:
        family_id = fitting.Symbol.Family.Id
    except Exception:
        return None, []
    for sym in found:
        if sym.Family.Id == family_id:
            return sym, []
    sym = same_family_type(doc, fitting, number)
    if sym is not None:
        return sym, []
    return None, sorted(set(c.Family.Name for c in found))


# ---------------- ADDRESS ----------------
def port_number(pipe_type):
    """The pipe type's number: the last whole number in its name ("VESDA Pipe 1" -> 1), or None."""
    found = re.findall(r"\d+", ec.type_name(pipe_type) or "")
    return int(found[-1]) if found else None


def readdress(el, pattern, number):
    """Put number in el's ADDRESS where pattern's 2nd group is. Returns "changed", "same", or "skipped" (no
    ADDRESS, read-only, or not in the expected format)."""
    p = el.LookupParameter(ADDRESS_PARAM)
    if p is None or p.IsReadOnly:
        return "skipped"
    text = p.AsString() or ""
    if not pattern.search(text):
        return "skipped"
    new = pattern.sub(lambda m: m.group(1) + str(number) + "", text, 1)
    if new == text:
        return "same"
    p.Set(new)
    return "changed"


def detectors(pipes):
    """{pipe id: the Fire Alarm Device (detector) its run connects to, or None}. Each run is walked once."""
    out = {}
    for p in pipes:
        if ec.eid(p) in out:
            continue
        parent, elements, order = ct.walk(p, is_run_part, domain=ct.PIPING, gap=ct.PIPE_GAP)
        found = None
        for el in elements.values():
            for group in ct.connected_elements(el, ct.PIPING, ct.PIPE_GAP):
                for n in group:
                    if found is None and ec.is_device(n):
                        found = n
            if found is not None:
                break
        for i in elements:
            out[i] = found
    return out


def pipe_address(detector, port):
    """'<Panel #>: PORT <port>', or 'ASD-##: PORT <port>' when there's no detector or it has no Panel #."""
    panel = ec.named_value(detector, PANEL_PARAM) if detector is not None else ""
    return u"%s: PORT %d" % (panel or NO_PANEL, port)


def set_address(el, text):
    """Set el's ADDRESS. Returns "changed", "same" or "skipped" (no ADDRESS parameter, or read-only)."""
    p = el.LookupParameter(ADDRESS_PARAM)
    if p is None or p.IsReadOnly:
        return "skipped"
    if (p.AsString() or "") == text:
        return "same"
    p.Set(text)
    return "changed"


# ---------------- The swap ----------------
class Plan(object):
    """What a swap will change. Built from the collected elements and the current pipe types to swap."""
    def __init__(self, elements, swap_type_ids, sampling_lower, picked_fittings_only):
        self.sampling_lower = sampling_lower
        self.pipes = [e for e in elements if is_pipe(e) and ec.eid_int(e.GetTypeId()) in swap_type_ids]
        self.sampling = [e for e in elements if is_sampling(e, sampling_lower)]
        pipe_ids = set(ec.eid(p) for p in self.pipes)
        # Sampling points to renumber: those on a swapped pipe (picked or not), including ones at the end of a flex
        # pipe off one of its tees.
        joined = sampling_reached(self.pipes, sampling_lower)
        self.sampling_on_pipes = list(joined.values())
        known = set(ec.eid(e) for e in self.sampling)
        self.sampling += [e for i, e in joined.items() if i not in known]     # protect them too
        self.fittings, self.kept_by_other_pipe, self.kept_on_flex = [], [], []
        for e in elements:
            if not is_fitting(e) or is_sampling(e, sampling_lower):
                continue
            if picked_fittings_only:
                self.fittings.append(e)
                continue
            # A fitting is swapped when it joins a pipe being swapped and no pipe that is staying as it is. A fitting
            # joined only to other fittings (an elbow on a tee) is part of the run and is swapped; one joined to flex
            # pipe but no rigid pipe (out on a sampling branch) is left as it is. Flex pipes are never changed.
            joined_pipes, on_flex = [], False
            for group in ct.connected_elements(e, ct.PIPING, ct.PIPE_GAP):
                joined_pipes.extend(n for n in group if is_pipe(n))
                on_flex = on_flex or any(is_flex(n) for n in group)
            if any(ec.eid(n) not in pipe_ids for n in joined_pipes):
                self.kept_by_other_pipe.append(e)
            elif on_flex and not joined_pipes:
                self.kept_on_flex.append(e)
            else:
                self.fittings.append(e)
        # Results
        self.pipes_changed = 0
        self.fittings_changed = 0
        self.size_problems = []         # pipes whose size the new type couldn't keep
        self.no_rule = {}               # "kind at size" -> count, fittings left as they were
        self.other_family = {}          # "kind (family): Routing Preferences families" -> count, left as they were
        self.other_kind = 0             # fittings of a kind with no Routing Preferences group (left as they were)
        self.broken = []                # (id, id) connections that came apart and couldn't be rejoined
        self.sampling_changed = []      # sampling points Revit changed or removed (the swap is undone)
        self.port = None                # the number put in ADDRESS (None: the type name has no number)
        self.addr_changed = {"pipe": 0, "sampling": 0}
        self.addr_skipped = {"pipe": 0, "sampling": 0}
        self.no_panel = 0               # pipes given ASD-## (no detector found, or it has no Panel #)

    def _watch(self):
        """{id: element} whose connections are checked afterwards: everything changed, the sampling points, and
        their neighbours."""
        out = {}
        for e in self.pipes + self.fittings + self.sampling:
            out[ec.eid(e)] = e
            for group in ct.connected_elements(e, ct.PIPING, ct.PIPE_GAP):
                for n in group:
                    out[ec.eid(n)] = n
        return out

    def _find_runs(self, watch, links):
        """Which pipe run each watched element is on (connected through pipes and fittings - not through the
        detector, so each of its runs is its own): run_of {id: run number}, numbered in the order runs are met."""
        parent = {}

        def root(i):
            while parent.setdefault(i, i) != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        devices = set(i for i, e in watch.items() if ec.is_device(e))
        for a, b in links:
            if a in devices or b in devices or a not in watch or b not in watch:
                continue
            parent[root(a)] = root(b)
        numbers = {}
        self.run_of = {}
        for e in self.pipes + self.fittings + self.sampling:
            r = root(ec.eid(e))
            numbers.setdefault(r, len(numbers) + 1)
            self.run_of[ec.eid(e)] = numbers[r]
        for i in watch:
            r = root(i)
            if r in numbers:
                self.run_of.setdefault(i, numbers[r])

    def run_label(self, item):
        """'Run 2' for a step's item (an element, or a tuple holding one / an element id)."""
        found = None
        parts = item if isinstance(item, tuple) else (item,)
        for x in parts:
            if hasattr(x, "Id"):
                found = ec.eid(x)
                break
        if found is None:
            for x in parts:
                if isinstance(x, int):
                    found = x
                    break
        n = getattr(self, "run_of", {}).get(found)
        return "Run %d" % n if n else "Run"

    def _all_links(self, watch):
        links = set()
        for el in watch.values():
            if _alive(el):
                links |= _links(el)
        return links

    def apply(self, doc, target_type, run=None):
        """Swap the run to target_type. run(items, fn, label): how a step's elements are worked through - each call
        a batch at a time in its own transaction (VESDA Pipe Swap: one batch per pipe run - run_label - under a
        progress bar). Default: all at once, inside the caller's transaction."""
        batched = run is not None       # each run() call commits (and so regenerates) on its own
        if run is None:
            def run(items, fn, label):
                for item in items:
                    fn(item)
                doc.Regenerate()
        watch = self._watch()
        self._watched = watch
        before = self._all_links(watch)
        self._find_runs(watch, before)
        sampling_types = [(s, ec.eid(s), s.GetTypeId()) for s in self.sampling]

        # 1. Pipes: new type, same size. Every size is read before anything changes, the pipes take the new type,
        #    and after a regenerate the sizes Revit changed are put back.
        sizes = []
        for p in self.pipes:
            dp = p.get_Parameter(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
            sizes.append(dp.AsDouble() if dp is not None else None)

        def retype(p):
            if p.GetTypeId() != target_type.Id:
                p.ChangeTypeId(target_type.Id)
                self.pipes_changed += 1
        run(self.pipes, retype, "changing pipe type")

        def resize(job):
            p, size = job
            dp = p.get_Parameter(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
            if size is not None and dp is not None and abs(dp.AsDouble() - size) > SIZE_TOLERANCE:
                try:
                    dp.Set(size)
                except Exception:
                    pass
                if abs(dp.AsDouble() - size) > SIZE_TOLERANCE:
                    self.size_problems.append(p)
        resize_jobs = []
        for p, size in zip(self.pipes, sizes):
            dp = p.get_Parameter(BuiltInParameter.RBS_PIPE_DIAMETER_PARAM)
            if size is not None and dp is not None and abs(dp.AsDouble() - size) > SIZE_TOLERANCE:
                resize_jobs.append((p, size))
        if resize_jobs:
            run(resize_jobs, resize, "keeping pipe sizes")   # before the fittings, which read the pipes' sizes

        # 2. Fittings: the new type's part for the same kind and size, from the fitting's own family (Revit won't
        #    change an MEP fitting to another family).
        number = port_number(target_type)
        parts = {}      # (kind, size, current type) -> pick_part's answer: Routing Preferences read once per kind

        def refit(f):
            kind = part_type(f)
            if kind not in GROUPS:
                self.other_kind += 1
                return
            size = _fitting_size(f)
            try:
                key = (kind, None if size is None else round(size, 6), ec.eid(f.Symbol))
            except Exception:
                key = None
            if key is not None and key in parts:
                sym, others = parts[key]
            else:
                sym, others = pick_part(doc, f, target_type, kind, size, number, self.sampling_lower)
                if key is not None:
                    parts[key] = (sym, others)
            if sym is None:
                if others:
                    label = "%s (%s): Routing Preferences use %s" % (KIND_NAMES.get(kind, "fitting"), family_name(f),
                                                                    ", ".join(others))
                    self.other_family[label] = self.other_family.get(label, 0) + 1
                else:
                    label = "%s at %s" % (KIND_NAMES.get(kind, "fitting"), _size_text(size))
                    self.no_rule[label] = self.no_rule.get(label, 0) + 1
                return
            if f.GetTypeId() == sym.Id:
                return
            if not sym.IsActive:
                sym.Activate()
                doc.Regenerate()
            f.ChangeTypeId(sym.Id)
            self.fittings_changed += 1
        run(self.fittings, refit, "changing fittings")

        # 3. Sampling points must be exactly as they were.
        def keep_sampling(job):
            el, sid, tid = job
            if not _alive(el):
                self.sampling_changed.append(sid)
            elif el.GetTypeId() != tid:
                try:
                    el.ChangeTypeId(tid)
                except Exception:
                    self.sampling_changed.append(sid)
        changed_sampling = [j for j in sampling_types if not _alive(j[0]) or j[0].GetTypeId() != j[2]]
        for el, sid, tid in changed_sampling:
            if not _alive(el):
                self.sampling_changed.append(sid)
        changed_sampling = [j for j in changed_sampling if _alive(j[0])]
        if changed_sampling:
            run(changed_sampling, keep_sampling, "restoring sampling points")

        # 4. ADDRESS: port / P# number of the new type.
        self.port = port_number(target_type)
        if self.port is not None:
            found = detectors(self.pipes)

            def address(job):
                what, el = job
                if not _alive(el):
                    return
                if what == "pipe":
                    text = pipe_address(found.get(ec.eid(el)), self.port)
                    if text.startswith(NO_PANEL + ":"):
                        self.no_panel += 1
                    self._count("pipe", set_address(el, text))
                else:
                    self._count("sampling", readdress(el, SAMPLING_PIPE, self.port))
            jobs = [("pipe", el) for el in self.pipes] + [("sampling", el) for el in self.sampling_on_pipes]
            run(jobs, address, "writing ADDRESS")

        # 5. Connections: rejoin anything that came apart.
        if not batched:
            doc.Regenerate()
        after = self._all_links(watch)

        def rejoin(pair):
            a, b = pair
            if not _rejoin(watch.get(a), watch.get(b)):
                self.broken.append((a, b))
        apart = sorted(before - after)
        if apart:
            run(apart, rejoin, "rejoining pipes")

    def _count(self, kind, result):
        if result == "changed":
            self.addr_changed[kind] += 1
        elif result == "skipped":
            self.addr_skipped[kind] += 1

    def summary(self, target_name):
        lines = ["Swapped to %s:" % target_name,
                 "  %d pipe(s) changed" % self.pipes_changed,
                 "  %d fitting(s) changed" % self.fittings_changed,
                 "  %d sampling point(s) left as they were" % len(self.sampling)]
        if self.port is None:
            lines.append("  ADDRESS not renumbered: '%s' has no number in its name" % target_name)
        else:
            lines.append("  ADDRESS set to PORT %d on %d pipe(s) and P%d on %d sampling point(s)"
                         % (self.port, self.addr_changed["pipe"], self.port, self.addr_changed["sampling"]))
            if self.no_panel:
                lines.append("  %d pipe(s) addressed %s: PORT %d - no detector with a Panel # found on the run"
                             % (self.no_panel, NO_PANEL, self.port))
            if self.addr_skipped["pipe"]:
                lines.append("  %d pipe(s) have no editable ADDRESS parameter" % self.addr_skipped["pipe"])
            if self.addr_skipped["sampling"]:
                lines.append("  %d sampling point ADDRESS value(s) left as they were: blank or not 'P#:S#:H#'"
                             % self.addr_skipped["sampling"])
        if self.kept_by_other_pipe:
            lines.append("  %d fitting(s) left as they were: they also join a pipe that isn't being swapped"
                         % len(self.kept_by_other_pipe))
        if self.kept_on_flex:
            lines.append("  %d fitting(s) on flex pipe left as they were" % len(self.kept_on_flex))
        if self.other_kind:
            lines.append("  %d fitting(s) of another kind left as they were" % self.other_kind)
        if self.no_rule:
            lines.append("")
            lines.append("No Routing Preferences part in %s for (left as they were):" % target_name)
            for label in sorted(self.no_rule):
                lines.append("  %d x %s" % (self.no_rule[label], label))
        if self.other_family:
            lines.append("")
            lines.append("Left as they were - no type for %s in their own family, and Revit can't change a fitting "
                         "to another family:" % target_name)
            for label in sorted(self.other_family):
                lines.append("  %d x %s" % (self.other_family[label], label))
        if self.size_problems:
            lines.append("")
            lines.append("%d pipe(s) couldn't keep their size in %s (check its pipe segment sizes)."
                         % (len(self.size_problems), target_name))
        if self.broken:
            lines.append("")
            lines.append("%d connection(s) came apart and couldn't be rejoined; those elements are selected."
                         % len(self.broken))
        return "\n".join(lines)

    def problem_elements(self):
        """The elements to leave selected: pipes that lost their size and both ends of each break."""
        out = dict((ec.eid(p), p) for p in self.size_problems)
        watched = getattr(self, "_watched", {})
        for pair in self.broken:
            for i in pair:
                el = watched.get(i)
                if _alive(el):
                    out[i] = el
        return list(out.values())

    def changed_elements(self):
        return [e for e in self.pipes + self.fittings if _alive(e)]


def _size_text(size):
    if size is None:
        return "unknown size"
    inches = size * 12.0
    return ('%g"' % round(inches, 3))
