# -*- coding: utf-8 -*-
# family_qaqc module - version v9
# Change log (last change first):
#   v9 - Parameter Manager v2: family_fingerprint (what a family's parameters look like from the project, without
#        opening it) and first_instances, so a tool can keep what it read from a family until the family changes.
#   v8 - Parameter Manager v1: param_groups / group_label, common_specs / spec_label, family_param_info,
#        set_family_value (one value on every type), set_element_value (a value typed as text on a model element),
#        set_param_group.
#   v7 - Family Export v2: instance_counts (placed instances of each type, legend components included, and how many
#        of them are in legend views).
#   v6 - Family Audit v7: fuzzy_match (closest parameter name, ignoring case, spaces and punctuation);
#        remap_to_shared also works when the shared parameter has a different name (formulas are updated).
#   v5 - Family Audit v6: nested_shared_families (shared families nested in a family, with instance counts).
"""Shared code for the Family QAQC tools (Family Placer, Family Audit, Family Export, Parameter Manager). Check here before writing a new one.

natural                  sort key that puts 'Type 2' before 'Type 10'
loaded_by_category       {category: {family: [FamilySymbol]}} for every loaded, loadable family
read_shared_param_file   {guid: (name, group)} from a shared parameter file, read as text (Revit's setting is
                         left alone)
SharedFileSwitch         get an ExternalDefinition from any shared parameter file; restores Revit's setting on close
plain_family_params      {name: FamilyParameter} of a family's own parameters that aren't shared or built in
fuzzy_match              closest name in a list, with a 0-1 score (case, spaces and punctuation ignored)
nested_shared_families   [(name, category, instances)] of the shared families nested in an open family
FamilyLoadOptions        reload a family into the project, keeping the parameter values already there
instance_counts          {type id: [placed, in legends]} for a category, legend components and tags included
param_groups             [(label, group)] of Revit's parameter groups (Text, Identity Data...), sorted; group_label
common_specs             [(label, spec)] of the data types offered for a new family parameter; spec_label
family_param_info        {name: info} of a family's own parameters (Instance / Type, shared, data type, group ...)
set_family_value         set a value typed as text on every type of a family (units, Yes/No, materials)
set_element_value        set a value typed as text on an element's parameter in the project
set_param_group          move a family parameter to another group
first_instances          {family id: one placed instance} for the given families (one pass over the model)
family_fingerprint       short text that changes when a family's parameters change (types, names, shared GUIDs,
                         Instance / Type, groups, data types) - read from the project, without opening the family
remap_to_shared          swap a family parameter (shared or not) for a shared parameter, keeping its name, values,
                         formulas, element associations and dimension labels
"""
import re
import codecs
import difflib
from Autodesk.Revit.DB import (FilteredElementCollector, FamilySymbol, CategoryType, BuiltInParameter,
                               IFamilyLoadOptions, FamilySource, SubTransaction, StorageType, Dimension,
                               LogicalOrFilter, ElementIsElementTypeFilter, Family, FamilyInstance,
                               BuiltInCategory, View, ViewType)
from ew_common import type_name, eid_int


def natural(text):
    """Sort key that puts 'Type 2' before 'Type 10'."""
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", text or "")]


def loaded_by_category(doc, include_tags=False):
    """{category name: {family name: [FamilySymbol, ...]}} for every loaded family (not in-place).
    Tag categories are left out unless include_tags (tags can't be placed on their own)."""
    out = {}
    for s in FilteredElementCollector(doc).OfClass(FamilySymbol).ToElements():
        try:
            fam = s.Family
            cat = s.Category
            if fam is None or cat is None or fam.IsInPlace:
                continue
            if not include_tags and cat.CategoryType == CategoryType.Annotation and "Tag" in cat.Name:
                continue
            out.setdefault(cat.Name, {}).setdefault(fam.Name, []).append(s)
        except Exception:
            continue
    for fams in out.values():
        for name in fams:
            fams[name].sort(key=lambda s: natural(type_name(s)))
    return out


def _decode(raw):
    """Text of a shared parameter file: Revit writes them as UTF-16, but hand-edited ones are often UTF-8/ANSI."""
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        return raw.decode("utf-16")
    if raw.startswith(codecs.BOM_UTF8):
        return raw[len(codecs.BOM_UTF8):].decode("utf-8")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def read_shared_param_file(path):
    """{guid (lower case): (parameter name, group name)} for every parameter in the file. Raises if it can't be
    read."""
    with open(path, "rb") as f:
        text = _decode(f.read())
    groups, params = {}, []
    for line in text.splitlines():
        cols = line.split("\t")
        if cols[0] == "GROUP" and len(cols) >= 3:
            groups[cols[1].strip()] = cols[2].strip()
        elif cols[0] == "PARAM" and len(cols) >= 6:
            params.append((cols[1].strip().lower(), cols[2].strip(), cols[5].strip()))
    return dict((g, (n, groups.get(grp, ""))) for g, n, grp in params)


class SharedFileSwitch(object):
    """Revit only reads the shared parameter file named in its settings. This points it at each file in turn and
    puts the user's setting back on close() (use in try/finally)."""

    def __init__(self, app):
        self.app = app
        self.original = app.SharedParametersFilename
        self.current = None
        self.file = None

    def definition(self, path, guid):
        """ExternalDefinition with that GUID in the file at path, or None."""
        if path != self.current:
            self.app.SharedParametersFilename = path
            self.file = self.app.OpenSharedParameterFile()
            self.current = path
        if self.file is None:
            return None
        for g in self.file.Groups:
            for d in g.Definitions:
                if str(d.GUID).lower() == guid:
                    return d
        return None

    def close(self):
        try:
            if self.app.SharedParametersFilename != self.original:
                self.app.SharedParametersFilename = self.original or ""
        except Exception:
            pass


def _group(param):
    try:
        return param.Definition.GetGroupTypeId()     # Revit 2022+
    except Exception:
        return param.Definition.ParameterGroup      # older


def _norm(name):
    """Lower case letters and digits only: 'Symbol_Visibility' and 'symbol visibility' compare equal."""
    return re.sub(r"[^0-9a-z]", "", (name or "").lower())


def fuzzy_match(name, names, cutoff=0.7):
    """(closest of names, score 0-1) for name, ignoring case, spaces and punctuation, or (None, 0) if none scores
    at least cutoff. One name starting with or containing the other (an abbreviation, an added word) scores at
    least 0.8. An exact match isn't a fuzzy one, so names equal to name are skipped."""
    n = _norm(name)
    best, score = None, 0.0
    for other in names:
        if other == name:
            continue
        o = _norm(other)
        if not o or not n:
            continue
        r = 1.0 if o == n else difflib.SequenceMatcher(None, n, o).ratio()
        short, long_ = (n, o) if len(n) <= len(o) else (o, n)
        if o != n and len(short) >= 4 and short in long_:
            r = max(r, 0.8 + r * 0.01)      # ties go to the closer spelling
        if r > score:
            best, score = other, r
    return (best, score) if score >= cutoff else (None, 0.0)


def _rename_in_formula(formula, old, new, others=()):
    """formula with the parameter name old replaced by new. Names may have spaces, so longer parameter names that
    contain old (others, e.g. 'Symbol Vis 2' for 'Symbol Vis') are set aside first and left alone."""
    if old == new or not formula:
        return formula
    keep = sorted((o for o in others if o != old and old in o), key=len, reverse=True)
    for i, o in enumerate(keep):
        formula = formula.replace(o, "\x00%d\x00" % i)
    formula = re.sub(r"(?<![\w])" + re.escape(old) + r"(?![\w])", lambda m: new, formula)
    for i, o in enumerate(keep):
        formula = formula.replace("\x00%d\x00" % i, o)
    return formula


def _spec(d):
    """Data type of a definition, comparable across Revit versions (None if it can't be read)."""
    for get in (lambda: d.GetDataType(), lambda: d.ParameterType):     # Revit 2022+ / older
        try:
            return get()
        except Exception:
            continue
    return None


def _spec_label(spec):
    try:
        from Autodesk.Revit.DB import LabelUtils
        return LabelUtils.GetLabelForSpec(spec)
    except Exception:
        return str(spec)


def _value(ftype, param):
    """A family type's value of param, read by its storage type (None if it has none)."""
    st = param.StorageType
    if not ftype.HasValue(param):
        return None
    if st == StorageType.Integer:
        return ftype.AsInteger(param)
    if st == StorageType.Double:
        return ftype.AsDouble(param)
    if st == StorageType.String:
        return ftype.AsString(param)
    if st == StorageType.ElementId:
        return ftype.AsElementId(param)
    return None


def _all_elements(fdoc):
    """Every element and element type in the family (where a parameter can be associated)."""
    return FilteredElementCollector(fdoc).WherePasses(
        LogicalOrFilter(ElementIsElementTypeFilter(False), ElementIsElementTypeFilter(True))).ToElements()


def _rebuild(fdoc, param, definition):
    """Removes param and adds the shared parameter in its place, putting back its values, its formula, formulas
    that use it, element parameters associated to it and dimensions labeled with it. Returns a summary."""
    fm = fdoc.FamilyManager
    name = param.Definition.Name
    new_name = definition.Name
    group = _group(param)
    instance = param.IsInstance
    own_formula = param.Formula if param.IsDeterminedByFormula else None
    values = []
    if own_formula is None:
        for ft in fm.Types:
            values.append((ft, _value(ft, param)))
    # other parameters' formulas that use it (blocked removal / broke the replacement): cleared, then put back
    formulas = [(q, q.Formula) for q in fm.Parameters
                if q.Id != param.Id and q.IsDeterminedByFormula and q.Formula and name in q.Formula]
    links, labels = [], []
    for el in _all_elements(fdoc):
        try:
            if isinstance(el, Dimension) and el.FamilyLabel is not None and el.FamilyLabel.Id == param.Id:
                labels.append(el)
        except Exception:
            pass
        try:
            for ep in el.Parameters:
                try:
                    a = fm.GetAssociatedFamilyParameter(ep)
                    if a is not None and a.Id == param.Id:
                        links.append((el, ep.Id))
                except Exception:
                    continue
        except Exception:
            continue

    for q, _f in formulas:
        fm.SetFormula(q, None)
    for d in labels:
        d.FamilyLabel = None
    fm.RemoveParameter(param)
    new = fm.AddParameter(definition, group, instance)

    current = fm.CurrentType
    for ft, v in values:
        if v is None:
            continue
        fm.CurrentType = ft
        fm.Set(new, v)
    if current is not None:
        fm.CurrentType = current
    if own_formula:
        fm.SetFormula(new, own_formula)
    others = [q.Definition.Name for q in fm.Parameters]
    for q, f in formulas:
        fm.SetFormula(q, _rename_in_formula(f, name, new_name, others))
    relinked = 0
    for el, pid in links:
        for ep in el.Parameters:
            if ep.Id == pid:
                fm.AssociateElementParameterToFamilyParameter(ep, new)
                relinked += 1
                break
    for d in labels:
        d.FamilyLabel = new
    bits = []
    if relinked:
        bits.append("%d association%s" % (relinked, "" if relinked == 1 else "s"))
    if formulas:
        bits.append("%d formula%s" % (len(formulas), "" if len(formulas) == 1 else "s"))
    if labels:
        bits.append("%d dimension label%s" % (len(labels), "" if len(labels) == 1 else "s"))
    return "rebuilt" + (", kept " + ", ".join(bits) if bits else "")


def remap_to_shared(fdoc, param, definition):
    """Swaps the family parameter param (shared or not) for the shared parameter definition, inside an open
    transaction of the family document fdoc. Keeps its Instance / Type, group, values, formulas, element
    associations and dimension labels, and takes the shared parameter's name (formulas that use it follow). Returns how it was done ("replaced" or "rebuilt, kept ..."); raises with
    the reason if it couldn't be done (and leaves the family as it was).
    Revit's ReplaceParameter is tried first (a shared parameter goes through a temporary plain one, as one shared
    parameter can't be swapped straight for another of the same name); when that fails the parameter is rebuilt."""
    a, b = _spec(param.Definition), _spec(definition)
    if a is not None and b is not None and a != b:
        raise Exception("data types differ: %s in the family, %s in the file" % (_spec_label(a), _spec_label(b)))
    fm = fdoc.FamilyManager
    group = _group(param)
    instance = param.IsInstance
    st = SubTransaction(fdoc)
    st.Start()
    try:
        p = param
        if p.IsShared:
            p = fm.ReplaceParameter(p, p.Definition.Name + "__remap_tmp", group, instance)
        fm.ReplaceParameter(p, definition, group, instance)
        st.Commit()
        return "replaced"
    except Exception as ex:
        first = str(ex)
        st.RollBack()
    st = SubTransaction(fdoc)
    st.Start()
    try:
        how = _rebuild(fdoc, param, definition)
        st.Commit()
        return how
    except Exception as ex:
        st.RollBack()
        raise Exception("%s (rebuilding it also failed: %s)" % (first, ex))


def plain_family_params(fdoc):
    """{name: FamilyParameter} of the family's own parameters that are neither shared nor built in."""
    out = {}
    for p in fdoc.FamilyManager.Parameters:
        try:
            if p.IsShared or p.Definition.BuiltInParameter != BuiltInParameter.INVALID:
                continue
            out[p.Definition.Name] = p
        except Exception:
            continue
    return out


class FamilyLoadOptions(IFamilyLoadOptions):
    """Overwrite the family; keep parameter values already in the project."""

    def OnFamilyFound(self, familyInUse, overwriteParameterValues):
        overwriteParameterValues.Value = False
        return True

    def OnSharedFamilyFound(self, sharedFamily, familyInUse, source, overwriteParameterValues):
        source.Value = FamilySource.Family
        overwriteParameterValues.Value = False
        return True


def nested_shared_families(fdoc):
    """[(family name, category name, number of instances placed)] of the shared families nested in the open
    family document fdoc, sorted by name."""
    counts = {}
    for inst in FilteredElementCollector(fdoc).OfClass(FamilyInstance).ToElements():
        try:
            fid = inst.Symbol.Family.Id
            counts[fid] = counts.get(fid, 0) + 1
        except Exception:
            continue
    own = fdoc.OwnerFamily.Id if fdoc.OwnerFamily is not None else None
    out = []
    for fam in FilteredElementCollector(fdoc).OfClass(Family).ToElements():
        try:
            if fam.Id == own:
                continue
            p = fam.get_Parameter(BuiltInParameter.FAMILY_SHARED)
            if p is None or p.AsInteger() != 1:
                continue
            cat = fam.FamilyCategory.Name if fam.FamilyCategory is not None else ""
            out.append((fam.Name, cat, counts.get(fam.Id, 0)))
        except Exception:
            continue
    return sorted(out, key=lambda x: natural(x[0]))


def instance_counts(doc, category_id):
    """{type id number: [placed, in legends]} for the types of one category. Counts family instances and tags of
    that category in any view or the model, plus legend components showing one of its types (a legend component is
    its own element pointing at the type). 'in legends' is how many of 'placed' sit in legend views."""
    legend_views = set(eid_int(v.Id) for v in FilteredElementCollector(doc).OfClass(View).ToElements()
                       if not v.IsTemplate and v.ViewType == ViewType.Legend)
    counts = {}

    def add(type_id, owner_id):
        row = counts.setdefault(eid_int(type_id), [0, 0])
        row[0] += 1
        if eid_int(owner_id) in legend_views:
            row[1] += 1

    for el in FilteredElementCollector(doc).OfCategoryId(category_id).WhereElementIsNotElementType():
        try:
            add(el.GetTypeId(), el.OwnerViewId)
        except Exception:
            continue
    for el in FilteredElementCollector(doc).OfCategory(BuiltInCategory.OST_LegendComponents) \
            .WhereElementIsNotElementType():
        try:
            p = el.get_Parameter(BuiltInParameter.LEGEND_COMPONENT)
            if p is not None:
                add(p.AsElementId(), el.OwnerViewId)
        except Exception:
            continue
    return counts


# ---------- Parameter Manager: groups, data types and values ----------
def _labels():
    from Autodesk.Revit.DB import LabelUtils
    return LabelUtils


def group_label(group):
    """Name shown in Revit for a parameter group (ForgeTypeId, or BuiltInParameterGroup on old Revit)."""
    L = _labels()
    for get in (lambda: L.GetLabelForGroup(group), lambda: L.GetLabelFor(group)):
        try:
            text = get()
            if text:
                return text
        except Exception:
            continue
    return "Other"


def param_groups():
    """[(label, group)] of Revit's built-in parameter groups, sorted by label (Revit 2022+: ForgeTypeId)."""
    out = {}
    try:
        from Autodesk.Revit.DB import ParameterUtils, ForgeTypeId
        for g in ParameterUtils.GetAllBuiltInGroups():
            out[group_label(g)] = g
        out.setdefault("Other", ForgeTypeId(""))
    except Exception:
        import System
        from Autodesk.Revit.DB import BuiltInParameterGroup
        for g in System.Enum.GetValues(BuiltInParameterGroup):
            out.setdefault(group_label(g), g)
    return sorted(out.items(), key=lambda x: natural(x[0]))


def spec_label(spec):
    try:
        return _labels().GetLabelForSpec(spec)
    except Exception:
        return str(spec)


_SPECS = [("Text", "String.Text"), ("Multiline Text", "String.MultilineText"), ("Integer", "Int.Integer"),
          ("Number", "Number"), ("Length", "Length"), ("Area", "Area"), ("Volume", "Volume"), ("Angle", "Angle"),
          ("Yes/No", "Boolean.YesNo"), ("URL", "String.Url"), ("Material", "Reference.Material"),
          ("Currency", "Currency"), ("Current", "Current"), ("Electrical Potential", "ElectricalPotential"),
          ("Wattage", "Wattage"), ("Apparent Power", "ApparentPower")]


def common_specs():
    """[(label, spec)] of the data types offered for a new family parameter, in a sensible order (Revit 2022+)."""
    from Autodesk.Revit.DB import SpecTypeId
    out = []
    for label, path in _SPECS:
        try:
            obj = SpecTypeId
            for part in path.split("."):
                obj = getattr(obj, part)
            out.append((label, obj))
        except Exception:
            continue
    return out


def family_param_info(fdoc):
    """{name: {"instance", "shared", "guid", "spec", "group", "formula"}} of the family's own parameters
    (built-in ones left out)."""
    out = {}
    for p in fdoc.FamilyManager.Parameters:
        try:
            if not p.IsShared and p.Definition.BuiltInParameter != BuiltInParameter.INVALID:
                continue
            out[p.Definition.Name] = {
                "instance": p.IsInstance, "shared": p.IsShared,
                "guid": str(p.GUID).lower() if p.IsShared else "",
                "spec": spec_label(_spec(p.Definition)), "group": group_label(_group(p)),
                "formula": bool(p.IsDeterminedByFormula)}
        except Exception:
            continue
    return out


_YES = ("yes", "y", "true", "1", "on", "checked")
_NO = ("no", "n", "false", "0", "off", "unchecked")


def _yes_no(text):
    t = (text or "").strip().lower()
    if t in _YES:
        return 1
    if t in _NO:
        return 0
    raise Exception("'%s' isn't Yes or No" % text)


def _is_yes_no(spec):
    try:
        from Autodesk.Revit.DB import SpecTypeId
        return spec == SpecTypeId.Boolean.YesNo
    except Exception:
        return False


def _material(doc, name):
    from Autodesk.Revit.DB import Material
    for m in FilteredElementCollector(doc).OfClass(Material):
        if m.Name.lower() == (name or "").strip().lower():
            return m.Id
    raise Exception("no material named '%s' in %s" % (name, "the family" if doc.IsFamilyDocument else "the project"))


def _parse(doc, spec, storage, text):
    """A value typed as text, read for a parameter of that data type / storage type in doc (units as the
    document shows them)."""
    if storage == StorageType.String:
        return text
    if storage == StorageType.Integer:
        if _is_yes_no(spec):
            return _yes_no(text)
        try:
            return int(text.strip())
        except ValueError:
            raise Exception("'%s' isn't a whole number" % text)
    if storage == StorageType.Double:
        import clr
        import System
        from Autodesk.Revit.DB import UnitFormatUtils
        value = clr.Reference[System.Double]()
        if UnitFormatUtils.TryParse(doc.GetUnits(), spec, text, value):
            return value.Value
        raise Exception("'%s' couldn't be read as a %s" % (text, spec_label(spec)))
    if storage == StorageType.ElementId:
        return _material(doc, text)
    raise Exception("this kind of parameter can't be set")


def set_family_value(fdoc, param, text):
    """Sets the value typed as text on every type of the family (inside an open transaction). Raises with the
    reason if it can't."""
    if param.IsDeterminedByFormula:
        raise Exception("it has a formula")
    fm = fdoc.FamilyManager
    value = _parse(fdoc, _spec(param.Definition), param.StorageType, text)
    types = list(fm.Types)
    current = fm.CurrentType
    if not types:
        if current is None:
            raise Exception("the family has no types")
        types = [current]
    for ft in types:
        fm.CurrentType = ft
        fm.Set(param, value)
    if current is not None:
        fm.CurrentType = current


def set_element_value(el, name, text):
    """Sets the value typed as text on the named parameter of a project element (inside an open transaction).
    Returns False if the element has no such parameter or it is read-only (e.g. set by a formula)."""
    p = el.LookupParameter(name)
    if p is None or p.IsReadOnly:
        return False
    st = p.StorageType
    if st == StorageType.String:
        return bool(p.Set(text))
    if st == StorageType.Double:
        return bool(p.SetValueString(text))
    if st == StorageType.Integer:
        return bool(p.Set(_parse(el.Document, _spec(p.Definition), st, text)))
    if st == StorageType.ElementId:
        return bool(p.Set(_material(el.Document, text)))
    return False


def set_param_group(param, group):
    """Moves a family parameter to another group (inside an open transaction of its family). Raises if Revit
    won't."""
    d = param.Definition
    try:
        d.SetGroupTypeId(group)              # Revit 2022+
        return
    except AttributeError:
        pass
    d.ParameterGroup = group                 # older Revit


# ---------- Knowing when a family has changed (without opening it) ----------
def first_instances(doc, family_ids):
    """{family id (int): one placed instance} for the families whose ids are given, from one pass over the model."""
    wanted, out = set(family_ids), {}
    for inst in FilteredElementCollector(doc).OfClass(FamilyInstance):
        try:
            fid = eid_int(inst.Symbol.Family.Id)
        except Exception:
            continue
        if fid in wanted and fid not in out:
            out[fid] = inst
            if len(out) == len(wanted):
                break
    return out


def family_fingerprint(doc, fam, instance=None):
    """Short text that changes when the family's parameters change: its types, and the name, shared GUID, group and
    data type of every parameter on its first type (type parameters) and on a placed instance (instance
    parameters, when one is given). Read from the project, so the family isn't opened. Formulas and the instance
    parameters of a family with no placed instance can't be seen this way."""
    import hashlib
    ids = list(fam.GetFamilySymbolIds())
    parts = ["types:%d" % len(ids)]
    for i in ids:
        parts.append("type:" + type_name(doc.GetElement(i)))
    for tag, el in (("T", doc.GetElement(ids[0]) if ids else None), ("I", instance)):
        if el is None:
            continue
        for p in el.Parameters:
            try:
                d = p.Definition
                guid = str(p.GUID) if p.IsShared else ""
                parts.append(u"%s|%s|%s|%s|%s" % (tag, d.Name, guid, group_label(_group(p)),
                                                   spec_label(_spec(d))))
            except Exception:
                continue
    text = u"\n".join(sorted(parts))
    return hashlib.md5(text.encode("utf-8")).hexdigest()
