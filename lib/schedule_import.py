# -*- coding: utf-8 -*-
# schedule_import module - version v1
# Change log (last change first):
#   v1 - Schedule Import v1: read a schedule exported from Revit (CSV or tab-delimited TXT, edited in Excel or a text
#        editor), find its heading row, match rows to types by Family + Type and work out the type parameter changes.
"""Reading an edited schedule export back into Revit (used by Schedule Import, Family QAQC panel).

File side (no Revit needed, tested in tests/test_schedule_import.py):
read_text            the file's text, whatever encoding Revit / Excel saved it in (UTF-8, UTF-16, Windows-1252)
parse_rows           rows of cells from comma- or tab-delimited text, quotes handled
find_heading_row     index of the row holding the schedule's column headings
map_columns          {column index: field index} from the heading row and the schedule's visible headings
split_family_type    (family, type) from a 'Family and Type' cell ("Family: Type")
parse_yes_no         1 / 0 from Yes / No (also True / False, 1 / 0, X / blank), None if unreadable
norm                 text compared loosely: case and repeated spaces ignored

Revit side:
schedule_fields      the schedule's visible fields (what an export holds), in column order
key_columns          which fields hold Family, Type, or Family and Type
plan_changes         the type parameter changes the file asks for (Change objects) and notes on what was skipped
apply_changes        write the ticked changes (inside a transaction)"""
import codecs

# ---------------------------------------------------------------- file side
VARIES = u"<varies>"


def norm(text):
    """Text compared loosely: case and repeated / outer spaces ignored."""
    return u" ".join((text or u"").split()).lower()


def read_text(path):
    """The text of an exported / edited schedule file. Revit writes UTF-16 or ANSI depending on version and options;
    Excel writes ANSI (CSV) or UTF-8 with a BOM (CSV UTF-8)."""
    with open(path, "rb") as f:
        raw = f.read()
    return decode_bytes(raw)


def decode_bytes(raw):
    if raw.startswith(codecs.BOM_UTF8):
        return raw[len(codecs.BOM_UTF8):].decode("utf-8")
    if raw.startswith(codecs.BOM_UTF16_LE) or raw.startswith(codecs.BOM_UTF16_BE):
        return raw.decode("utf-16")
    if b"\x00" in raw[:200]:                        # UTF-16 without a BOM
        return raw.decode("utf-16-le" if raw[1:2] == b"\x00" else "utf-16-be")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("cp1252", "replace")


def _delimiter(text):
    """Tab when the first lines have more tabs than commas (Revit's own export), otherwise comma."""
    head = text[:4000]
    return u"\t" if head.count(u"\t") >= max(1, head.count(u",")) else u","


def parse_rows(text, delimiter=None):
    """Rows of cells. Handles quoted cells, doubled quotes and line breaks inside quotes."""
    delim = delimiter or _delimiter(text)
    rows, row, cell, quoted, i, n = [], [], [], False, 0, len(text)
    while i < n:
        ch = text[i]
        if quoted:
            if ch == u'"':
                if i + 1 < n and text[i + 1] == u'"':
                    cell.append(u'"')
                    i += 1
                    # Revit doesn't double a quote that ends a value (6' - 8" is written "6' - 8""): a doubled
                    # quote right before a delimiter or line end also closes the cell
                    if i + 1 >= n or text[i + 1] in (delim, u"\r", u"\n"):
                        quoted = False
                else:
                    quoted = False
            else:
                cell.append(ch)
        elif ch == u'"' and not u"".join(cell).strip():
            quoted, cell = True, []
        elif ch == delim:
            row.append(u"".join(cell))
            cell = []
        elif ch in u"\r\n":
            if ch == u"\r" and i + 1 < n and text[i + 1] == u"\n":
                i += 1
            row.append(u"".join(cell))
            rows.append(row)
            row, cell = [], []
        else:
            cell.append(ch)
        i += 1
    if cell or row:
        row.append(u"".join(cell))
        rows.append(row)
    return rows


def find_heading_row(rows, headings, look=40):
    """Index of the row (within the first `look`) whose cells match the most schedule headings, or None when no row
    matches at least two (one if the schedule has a single column)."""
    wanted = set(norm(h) for h in headings if norm(h))
    best, best_score = None, 0
    for i, row in enumerate(rows[:look]):
        score = sum(1 for c in row if norm(c) in wanted)
        if score > best_score:
            best, best_score = i, score
    return best if best_score >= min(2, len(wanted)) else None


def map_columns(heading_row, headings):
    """{column index: field index}. The columns are matched in order when the row holds exactly the schedule's
    headings (repeated headings stay apart); otherwise by heading, a repeated heading taking the next field with it."""
    cells = list(heading_row)
    while cells and not cells[-1].strip():
        cells.pop()
    if [norm(c) for c in cells] == [norm(h) for h in headings]:
        return dict((i, i) for i in range(len(cells)))
    free = {}
    for k, h in enumerate(headings):
        free.setdefault(norm(h), []).append(k)
    out = {}
    for i, c in enumerate(cells):
        left = free.get(norm(c))
        if left:
            out[i] = left.pop(0)
    return out


def split_family_type(text):
    """(family, type) from a 'Family and Type' cell, which Revit shows as 'Family: Type'."""
    text = (text or u"").strip()
    if u":" not in text:
        return text, u""
    fam, typ = text.split(u":", 1)
    return fam.strip(), typ.strip()


def parse_yes_no(text):
    t = norm(text)
    if t in (u"yes", u"y", u"true", u"1", u"x", u"\u2713", u"\u2714"):
        return 1
    if t in (u"no", u"n", u"false", u"0", u""):
        return 0
    return None


def cell(row, i):
    return row[i] if i is not None and i < len(row) else u""


# ---------------------------------------------------------------- Revit side
class Field(object):
    """A visible schedule field: its column heading, kind and parameter id."""
    def __init__(self, index, heading, kind, param_id, field):
        self.index, self.heading, self.kind, self.param_id, self.field = index, heading, kind, param_id, field


FAMILY, TYPE, FAMILY_AND_TYPE, TYPE_PARAM, INSTANCE_PARAM, CALCULATED = (
    "family", "type", "family_and_type", "type_param", "instance_param", "calculated")


def _bip_ids(names):
    from Autodesk.Revit.DB import BuiltInParameter
    out = set()
    for n in names:
        try:
            out.add(int(getattr(BuiltInParameter, n)))
        except Exception:
            pass
    return out


def schedule_fields(schedule):
    """The schedule's visible fields in column order (hidden fields aren't in an export)."""
    from Autodesk.Revit.DB import ScheduleFieldType
    from ew_common import eid_int
    family_ids = _bip_ids(["ELEM_FAMILY_PARAM", "SYMBOL_FAMILY_NAME_PARAM", "ALL_MODEL_FAMILY_NAME"])
    type_ids = _bip_ids(["ELEM_TYPE_PARAM", "SYMBOL_NAME_PARAM", "ALL_MODEL_TYPE_NAME"])
    both_ids = _bip_ids(["ELEM_FAMILY_AND_TYPE_PARAM"])
    defn = schedule.Definition
    out = []
    for i in range(defn.GetFieldCount()):
        f = defn.GetField(i)
        try:
            if f.IsHidden:
                continue
        except Exception:
            pass
        heading = f.ColumnHeading or f.GetName()
        pid = eid_int(f.ParameterId)
        if pid in both_ids:
            kind = FAMILY_AND_TYPE
        elif pid in family_ids:
            kind = FAMILY
        elif pid in type_ids:
            kind = TYPE
        elif f.FieldType == ScheduleFieldType.ElementType:
            kind = TYPE_PARAM
        elif f.FieldType == ScheduleFieldType.Instance:
            kind = INSTANCE_PARAM
        else:
            kind = CALCULATED
        out.append(Field(len(out), heading, kind, pid, f))
    return out


def key_columns(fields):
    """(family field, type field, family-and-type field) - each the first of its kind or None."""
    first = lambda kind: next((f for f in fields if f.kind == kind), None)
    return first(FAMILY), first(TYPE), first(FAMILY_AND_TYPE)


def has_key_columns(schedule):
    try:
        fam, typ, both = key_columns(schedule_fields(schedule))
        return bool((fam and typ) or both)
    except Exception:
        return False


def schedule_types(doc, schedule):
    """{(family name, type name): element type} for the schedule's category (every category if multi-category)."""
    from Autodesk.Revit.DB import FilteredElementCollector
    from ew_common import eid_int, type_name
    cat_id = eid_int(schedule.Definition.CategoryId)
    out = {}
    for t in FilteredElementCollector(doc).WhereElementIsElementType():
        try:
            cat = t.Category
            if cat is None or (cat_id != -1 and eid_int(cat.Id) != cat_id):
                continue
            out[(t.FamilyName, type_name(t))] = t
        except Exception:
            continue
    return out


class Change(object):
    """One type parameter value to write (a line of the review list)."""
    def __init__(self, etype, key, heading, param, old, new, value, rows, changed_rows):
        self.etype, self.key, self.heading, self.param = etype, key, heading, param
        self.old, self.new, self.value = old, new, value
        some = u"  (%d of %d rows)" % (changed_rows, rows) if changed_rows < rows else u""
        self.text = u"%s   |   %s:  %s  ->  %s%s" % (key, heading, old or u"(blank)", new or u"(blank)", some)


def _units_for(doc, field, spec):
    """The project's units with the schedule field's own format (when it doesn't use the project's)."""
    units = doc.GetUnits()
    try:
        fo = field.field.GetFormatOptions()
        if not fo.UseDefault:
            units.SetFormatOptions(spec, fo)
    except Exception:
        pass
    return units


def _spec(param):
    try:
        return param.Definition.GetDataType()
    except Exception:
        return None


def _is_yes_no(spec):
    try:
        from Autodesk.Revit.DB import SpecTypeId
        return spec is not None and spec.TypeId == SpecTypeId.Boolean.YesNo.TypeId
    except Exception:
        return False


def _shown(param):
    """A parameter's value as Revit shows it."""
    from Autodesk.Revit.DB import StorageType
    if not param.HasValue:
        return u""
    if param.StorageType == StorageType.String:
        return param.AsString() or u""
    return param.AsValueString() or u""


def _read_value(doc, field, param, text):
    """(changed, value to set, shown old text, problem). changed False when the text is what the type already has."""
    from Autodesk.Revit.DB import StorageType, UnitFormatUtils
    old = _shown(param)
    st = param.StorageType
    if st == StorageType.String:
        same = (param.AsString() or u"").strip() == text
        return (not same), text, old, None
    if st == StorageType.Integer:
        spec = _spec(param)
        if _is_yes_no(spec) or norm(old) in (u"yes", u"no"):
            v = parse_yes_no(text)
            if v is None:
                return False, None, old, u"'%s' isn't Yes or No" % text
            return v != param.AsInteger(), v, old, None
        if norm(text) == norm(old):
            return False, None, old, None
        try:
            v = int(float(text))
        except Exception:
            return False, None, old, u"'%s' isn't a whole number" % text
        return v != param.AsInteger(), v, old, None
    if st == StorageType.Double:
        if not text:
            return False, None, old, u"a number can't be left blank"
        spec = _spec(param)
        current = param.AsDouble()
        candidates = []
        if spec is not None:
            units = _units_for(doc, field, spec)
            try:
                shown = UnitFormatUtils.Format(units, spec, current, False)
                if norm(shown) == norm(text):
                    return False, None, old, None
            except Exception:
                pass
            candidates = [units, doc.GetUnits()]
        if norm(old) == norm(text):
            return False, None, old, None
        for units in candidates:
            try:
                ok, v = UnitFormatUtils.TryParse(units, spec, text)
                if ok:
                    return abs(v - current) > 1e-9, v, old, None
            except Exception:
                continue
        return False, None, old, u"'%s' couldn't be read as a value" % text
    return False, None, old, u"refers to another element (material, type ...) - not changed from a file"


def plan_changes(doc, schedule, rows, tool_title=u"Schedule Import"):
    """Works out what the file changes. Returns (changes, notes, error):
    changes  Change objects, one per type and parameter whose value the file changes
    notes    lines about what was skipped (unmatched rows, conflicting rows, read-only or unreadable values ...)
    error    why nothing could be read (no heading row, no Family / Type columns), else None"""
    from ew_common import eid_int, type_key
    fields = schedule_fields(schedule)
    headings = [f.heading for f in fields]
    h = find_heading_row(rows, headings)
    if h is None:
        return [], [], (u"No row of the file matches the column headings of '%s'.\n\nExport the schedule with its "
                        u"column headers, and pick the schedule the file came from." % schedule.Name)
    cols = map_columns(rows[h], headings)
    by_field = dict((fi, ci) for ci, fi in cols.items())
    fam_f, typ_f, both_f = key_columns(fields)
    fam_c = by_field.get(fam_f.index) if fam_f else None
    typ_c = by_field.get(typ_f.index) if typ_f else None
    both_c = by_field.get(both_f.index) if both_f else None
    if not ((fam_c is not None and typ_c is not None) or both_c is not None):
        return [], [], (u"The file needs the schedule's Family and Type columns (or Family and Type) to know which "
                        u"type each row is.")

    notes = []
    missing = [fields[i].heading for i in range(len(fields)) if i not in by_field]
    if missing:
        notes.append(u"Columns not found in the file (left as they are): " + u", ".join(missing))
    skipped = sorted(set(f.heading for f in fields if f.index in by_field and f.kind in (INSTANCE_PARAM, CALCULATED)))
    if skipped:
        notes.append(u"Not written - instance or calculated columns (only type parameters are changed): "
                     + u", ".join(skipped))

    types = schedule_types(doc, schedule)
    writable = [f for f in fields if f.kind == TYPE_PARAM and f.index in by_field]
    # (type id, field index) -> {norm text: (text, rows)} for rows that change it, plus the row count
    wanted, row_counts, unmatched = {}, {}, []
    for r in rows[h + 1:]:
        if fam_c is not None and typ_c is not None:
            fam, typ = cell(r, fam_c).strip(), cell(r, typ_c).strip()
        else:
            fam, typ = split_family_type(cell(r, both_c))
        if not fam or not typ:
            continue                    # blank line, group header / footer, grand total
        etype = types.get((fam, typ))
        if etype is None:
            unmatched.append(u"%s : %s" % (fam, typ))
            continue
        tid = eid_int(etype.Id)
        for f in writable:
            text = cell(r, by_field[f.index]).strip()
            if text == VARIES:
                continue
            slot = wanted.setdefault((tid, f.index), {})
            slot.setdefault(norm(text), [text, 0])[1] += 1
            row_counts[(tid, f.index)] = row_counts.get((tid, f.index), 0) + 1
    if unmatched:
        u = sorted(set(unmatched))
        notes.append(u"Rows whose Family : Type isn't in the model (skipped): " + u", ".join(u[:15])
                     + (u" ..." if len(u) > 15 else u""))

    by_id = dict((eid_int(t.Id), t) for t in types.values())
    changes, problems = [], []
    params_cache = {}
    for (tid, fi), texts in sorted(wanted.items(), key=lambda kv: (type_key(by_id[kv[0][0]]), kv[0][1])):
        etype, f = by_id[tid], fields[fi]
        key = type_key(etype)
        if tid not in params_cache:
            params_cache[tid] = dict((eid_int(p.Id), p) for p in etype.Parameters)
        param = params_cache[tid].get(f.param_id)
        if param is None:
            if any(t for t, _n in texts.values()):
                problems.append(u"%s has no %s parameter" % (key, f.heading))
            continue
        differing = []
        for text, count in texts.values():
            changed, value, old, problem = _read_value(doc, f, param, text)
            if problem:
                problems.append(u"%s | %s: %s" % (key, f.heading, problem))
            elif changed:
                differing.append((text, value, old, count))
        if not differing:
            continue
        if len(differing) > 1:
            problems.append(u"%s | %s: rows disagree (%s) - skipped" % (
                key, f.heading, u" / ".join(u"'%s'" % d[0] for d in differing)))
            continue
        text, value, old, count = differing[0]
        if param.IsReadOnly:
            problems.append(u"%s | %s is read-only (set by a formula or by Revit) - skipped" % (key, f.heading))
            continue
        changes.append(Change(etype, key, f.heading, param, old, text, value, row_counts[(tid, fi)], count))
    if problems:
        notes.append(u"Skipped values:\n  " + u"\n  ".join(problems[:25])
                     + (u"\n  ... and %d more" % (len(problems) - 25) if len(problems) > 25 else u""))
    return changes, notes, None


def apply_changes(changes):
    """Writes the changes (call inside a started transaction). Returns ['Family : Type | Param: reason'] for those
    Revit refused."""
    failed = []
    for c in changes:
        try:
            if not c.param.Set(c.value):
                failed.append(u"%s | %s: Revit didn't accept '%s'" % (c.key, c.heading, c.new))
        except Exception as ex:
            failed.append(u"%s | %s: %s" % (c.key, c.heading, ex))
    return failed
