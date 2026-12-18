# -*- coding: utf-8 -*-
# ew_common module - version v27
# Change log (last change first):
#   v27 - Batches by group (Auto Circuit, VESDA tools, Sheet Tools, QC Tools, Family QAQC, Template Cleanup):
#         group_by, run_in_groups / change_in_groups (one batch per circuit / sheet / family ...; over GROUP_LIMIT
#         300 in parts, after warn_large's "may take longer than usual"); in_one_change: one batch per run() call.
#   v26 - Ceiling Grid Center v8 (project rule changed: batch sizes are chosen per tool): the 10-element cap on
#         run_in_batches / change_in_batches / in_one_change is gone; MAX_BATCH (10) is only the default for changes.
#   v25 - Fix (Ceiling Grid Center v6 and every tool with a progress bar): Cancel on a progress bar was only noticed
#         between elements - a long element held the click. check_cancel (called inside long work) pumps the bar
#         and asks "Cancel <tool>?"; change_in_batches moves the bar per element; commit rolls back on ToolCancelled.
#   v24 - Code audit (Line Audit v16 / Text Style Audit v3 / VESDA Pipe Swap v23): in_one_change (steps that batch
#         several lists through change_in_batches, all one Undo) and roll_back - each tool had its own copy.
#   v23 - Project rule (progress bar, no more than 10 elements at a time) - Ceiling Grid Center v4 and the other
#         tools: change_in_batches (a change made a batch at a time, each batch its own transaction inside one
#         transaction group = one Undo, under a cancellable progress bar); MAX_BATCH = 10 caps every batch size;
#         with_progress (one at a time, for jobs that may ask questions); ToolCancelled (cancel ends the tool).
"""Small helpers shared by the EW Test Suite tools. Check here before writing a new one.

eid_int / eid        the number of an ElementId in any Revit version (.Value on 2024+, .IntegerValue before)
element_id           an ElementId from a number in any Revit version (Int64 on 2024+, the int constructor before)
confirm_cancel       "Cancel <tool>?" (Yes, Cancel / No, Continue) when cancelling a popup would end the tool
choose / select_from_list / ask_string / pick_or_cancel   pyRevit's popups (and picks) that ask that first
parse_length         a length typed in the project's units (e.g. 15'-0"), or plain feet, in feet; None if unreadable
format_length        a length in feet as text in the project's units (what parse_length reads back)
DEVICE_CATEGORIES    the categories that count as devices (Fire Alarm Devices)
is_device            True for an element in one of those categories
type_name / type_key the name of a type, and its 'Family : Type' key
family_key           the 'Family : Type' key of a placed element: the key used in the config tables

Picking (every tool that asks for an element also accepts a tag hosted to it):
tagged_hosts         the elements a tag is hosted to
resolve_pick         what a pick stands for: the element itself, or the element its tag is hosted to
root_element         the top-level family instance a nested (shared) family belongs to
pick_key             one key for an element, its nested families and its tags (a device then its tag = one pick)
with_tags            an element with its nested families and every tag hosted to them - to highlight a pick
PickFilter           selection filter for elements that pass a rule, or tags hosted to one (optionally conduit)
resolve_device / DeviceOrTagFilter / ConduitFilter   the same for Fire Alarm Devices, and conduit only
shift_down           True while Shift is held (Shift+click to take a pick back)
make_highlight / highlight                           colour picked elements in the active view

pick_color           Revit's color picker (Windows' on older versions): the (r, g, b) chosen, or None

Changing the model:
run_in_batches       work through many items a few at a time (5 unless the tool says; no cap) under a cancellable
                     progress bar - for reading / checking elements
with_progress        step(item) one at a time under a progress bar, for jobs that save per element and may ask questions
ToolCancelled        raised when the user cancels the whole tool from a progress bar mid-job; the tool undoes its run
check_cancel         call inside long work under those progress bars: a Cancel click is handled now, not only between
                     elements ("Cancel <tool>?" - Yes raises ToolCancelled)
in_one_change        steps(run) in one transaction group: each run(items, fn, label) list is one batch (one Undo)
group_by             [(name, [items])] grouped by a key, in the order first seen
run_in_groups / change_in_groups   one batch per group (a circuit, a sheet, a family ...); a group over GROUP_LIMIT
                     (300) is done in parts of 300 after a "may take longer than usual" warning (warn_large)
roll_back            roll back a transaction or group that is still open
change_in_batches    the same for changing the model: each batch its own transaction, all in one transaction group
                     (one Undo); cancel or an error rolls the whole change back
commit               run a change in a transaction; None if Revit kept it, otherwise the reason it didn't
                     (quiet=: dismiss the Revit warnings / answer OK to the dialogs a rule picks, e.g. one
                     the tool checks for itself)
bend_fitting         the bend (elbow) fitting a conduit type uses, or None: without one Revit can't make a bend
copy_matching_params fill an element's own parameters from the same-named ones of another element and its type
named_value          text of the parameter with a given name (case ignored) on an element or its type, or ''

Windows:
like_text            text made safe inside a DataView LIKE filter (a table's search box)

Files:
csv_cell / write_csv a CSV cell quoted when needed / rows written to a CSV file Excel opens with symbols intact

Annotation extents (x along the view's right, y along its up):
rect_of_points       (minx, miny, maxx, maxy) of 3D points measured along two directions
rect_in_view         a BoundingBoxXYZ as that rect in a view
annotation_rects     {id: rect} of tags / text notes / annotation symbols in a view, leaders left out

Messages:
alert                pyRevit's message box (forms.alert, same arguments) without the warning icon and sound"""
from Autodesk.Revit.DB import (BuiltInCategory, BuiltInParameter, IndependentTag, Transaction, TransactionStatus,
                               OverrideGraphicSettings, Color, FillPatternElement, FilteredElementCollector,
                               StorageType, InternalDefinition, IFailuresPreprocessor, FailureSeverity,
                               FailureProcessingResult)
from Autodesk.Revit.DB.Electrical import Conduit
from Autodesk.Revit.UI.Selection import ISelectionFilter
import clr
try:
    clr.AddReference("PresentationCore")        # WPF's input classes: not loaded yet in every tool
    from System.Windows.Input import Keyboard, ModifierKeys
except Exception:
    Keyboard = ModifierKeys = None              # shift_down() then reads as False

DEVICE_CATEGORIES = [BuiltInCategory.OST_FireAlarmDevices]


# ---------- ElementId numbers ----------
def eid_int(eid):
    """Integer value of an ElementId in any Revit version."""
    try:
        return eid.Value            # Revit 2024+
    except Exception:
        return eid.IntegerValue     # older Revit


def eid(x):
    """Integer value of an element's Id, or of an ElementId (works across Revit versions)."""
    i = x.Id if hasattr(x, "Id") else x
    try:
        return i.Value
    except Exception:
        return i.IntegerValue


def element_id(n):
    """ElementId from a number in any Revit version: Int64 on Revit 2024+ (the int constructor is gone in 2026),
    the int constructor on older versions."""
    from Autodesk.Revit.DB import ElementId
    try:
        from System import Int64
        return ElementId(Int64(n))
    except Exception:
        return ElementId(int(n))


# ---------- Lengths ----------
def parse_length(doc, text):
    """A length typed in the project's units (e.g. 15'-0"), in feet; plain numbers are read as feet when the
    project's units can't read them. None when blank or unreadable."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        from Autodesk.Revit.DB import UnitFormatUtils, SpecTypeId
        ok, val = UnitFormatUtils.TryParse(doc.GetUnits(), SpecTypeId.Length, text)
        if ok:
            return val
    except Exception:
        pass
    try:
        return float(text)
    except Exception:
        return None


def format_length(doc, feet):
    """A length in feet as text in the project's units (e.g. 1' - 4 1/2"); plain feet if Revit can't format it."""
    try:
        from Autodesk.Revit.DB import UnitFormatUtils, SpecTypeId
        return UnitFormatUtils.Format(doc.GetUnits(), SpecTypeId.Length, feet, False)
    except Exception:
        return "%g" % round(feet, 6)


# ---------- Devices ----------
def is_device(elem):
    """True for a Fire Alarm Device (an element in DEVICE_CATEGORIES)."""
    try:
        cat = elem.Category
        if cat is None:
            return False
        cid = eid_int(cat.Id)
        return any(cid == int(c) for c in DEVICE_CATEGORIES)
    except Exception:
        return False


# ---------- Family : Type keys ----------
def type_name(etype):
    """Name of a type. Falls back to the type name parameter where Revit won't give the name directly."""
    try:
        return etype.Name
    except Exception:
        p = etype.get_Parameter(BuiltInParameter.SYMBOL_NAME_PARAM)
        return p.AsString() if p is not None else ""


def type_key(etype):
    """'Family : Type' of an element type."""
    return etype.FamilyName + " : " + type_name(etype)


def family_key(doc, el):
    """'Family : Type' of an element, the key used in the config tables (the type's id if it has no family)."""
    try:
        return type_key(doc.GetElement(el.GetTypeId()))
    except Exception:
        return str(eid_int(el.GetTypeId()))


# ---------- Picking: an element, or a tag hosted to it ----------
def tagged_hosts(tag):
    """Elements in this model that a tag is hosted to (any Revit version)."""
    ids = []
    try:
        ids = list(tag.GetTaggedLocalElementIds())      # Revit 2022+
    except Exception:
        try:
            ids = [tag.TaggedLocalElementId]            # older Revit
        except Exception:
            ids = []
    hosts = []
    for i in ids:
        try:
            el = tag.Document.GetElement(i)
        except Exception:
            el = None
        if el is not None:
            hosts.append(el)
    return hosts


def resolve_pick(elem, ok, prefer=None):
    """What a pick stands for: elem itself if ok(elem); for a tag, an element it is hosted to that is ok (the
    first one, or the first that also passes prefer); otherwise None."""
    if elem is None:
        return None
    try:
        if ok(elem):
            return elem
    except Exception:
        pass
    if isinstance(elem, IndependentTag):
        hosts = []
        for host in tagged_hosts(elem):
            try:
                if ok(host):
                    hosts.append(host)
            except Exception:
                pass
        if prefer is not None:
            for host in hosts:
                try:
                    if prefer(host):
                        return host
                except Exception:
                    pass
        return hosts[0] if hosts else None
    return None


class PickFilter(ISelectionFilter):
    """Allows elements that pass ok, or tags hosted to one. With conduit=True also conduit (for tools that
    follow a picked conduit)."""
    def __init__(self, ok, conduit=False):
        self.ok = ok
        self.conduit = conduit

    def AllowElement(self, elem):
        try:
            if self.conduit and isinstance(elem, Conduit):
                return True
            return resolve_pick(elem, self.ok) is not None
        except Exception:
            return False

    def AllowReference(self, ref, pt):
        return False


def root_element(elem):
    """The top-level family instance a nested (shared) family instance belongs to, or elem itself."""
    for _ in range(20):
        try:
            parent = elem.SuperComponent
        except Exception:
            parent = None
        if parent is None:
            break
        elem = parent
    return elem


def pick_key(elem):
    """The number that stands for a picked element: the same for an element, the families nested in it and the
    tags hosted to any of them - so picking a device and then its tag counts as one element."""
    if isinstance(elem, IndependentTag):
        hosts = tagged_hosts(elem)
        if hosts:
            elem = hosts[0]
    return eid_int(root_element(elem).Id)


def _family_of(elem):
    """The element, the top-level instance it is nested in and every family nested in that one."""
    root = root_element(elem)
    out, todo, seen = [], [root, elem], set()
    while todo:
        el = todo.pop()
        if el is None or eid_int(el.Id) in seen:
            continue
        seen.add(eid_int(el.Id))
        out.append(el)
        try:
            todo.extend(el.Document.GetElement(i) for i in el.GetSubComponentIds())
        except Exception:
            pass
    return out


def with_tags(doc, elements, view=None):
    """[ElementId] of the elements (one, or a list), the families they are nested in or hold, and every tag hosted
    to any of them - in view (all tags when None). Each id once; used to highlight a pick with its tags."""
    if not isinstance(elements, (list, tuple, set)):
        elements = [elements]
    ids, seen = [], set()

    def add(i):
        if eid_int(i) not in seen:
            seen.add(eid_int(i))
            ids.append(i)

    family = []
    for el in elements:
        if el is not None:
            family.extend(_family_of(el))
    for el in family:
        add(el.Id)
    try:
        collector = FilteredElementCollector(doc, view.Id) if view is not None else FilteredElementCollector(doc)
        for tag in collector.OfClass(IndependentTag):
            if any(eid_int(h.Id) in seen for h in tagged_hosts(tag)):
                add(tag.Id)
    except Exception:
        pass
    return ids


def resolve_device(elem):
    """The Fire Alarm Device a pick stands for (the device, or a tag hosted to one), or None."""
    return resolve_pick(elem, is_device)


class DeviceOrTagFilter(PickFilter):
    """Allows Fire Alarm Devices, or tags hosted to one; with conduit=True also conduit."""
    def __init__(self, conduit=False):
        PickFilter.__init__(self, is_device, conduit)


class ConduitFilter(ISelectionFilter):
    """Allows conduit only."""
    def AllowElement(self, elem):
        return isinstance(elem, Conduit)

    def AllowReference(self, ref, pt):
        return False


def shift_down():
    """True while a Shift key is held."""
    try:
        return (Keyboard.Modifiers & ModifierKeys.Shift) == ModifierKeys.Shift
    except Exception:
        return False


# ---------- Highlighting picked elements ----------
def make_highlight(doc, color=(255, 0, 160), weight=6):
    """Graphic override used to mark picked elements, or None if it can't be built.
    color: (R, G, B); weight: line weight 1-16."""
    try:
        col = Color(*color)
        ogs = OverrideGraphicSettings()
        ogs.SetProjectionLineColor(col)
        ogs.SetProjectionLineWeight(weight)
    except Exception:
        return None
    try:   # solid colour fill as well, where the Revit version supports it
        for fp in FilteredElementCollector(doc).OfClass(FillPatternElement):
            if fp.GetFillPattern().IsSolidFill:
                ogs.SetSurfaceForegroundPatternId(fp.Id)
                ogs.SetSurfaceForegroundPatternColor(col)
                break
    except Exception:
        pass
    return ogs


def highlight(doc, uidoc, ogs, ids, tool_name):
    """Apply an override (a highlight, or a blank one to clear it) to elements in the active view.
    The transaction is named '<tool_name> highlight'. Returns False if Revit refused."""
    t = Transaction(doc, "{} highlight".format(tool_name))
    try:
        t.Start()
        view = doc.ActiveView
        for i in ids:
            view.SetElementOverrides(i, ogs)
        t.Commit()
        uidoc.RefreshActiveView()
        return True
    except Exception:
        try:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
        except Exception:
            pass
        return False


# ---------- Changing the model ----------
class _QuietWarnings(IFailuresPreprocessor):
    """Dismisses the warnings (never errors) whose text the rule accepts, before Revit shows them."""
    def __init__(self, rule):
        self.rule = rule

    def PreprocessFailures(self, accessor):
        for f in list(accessor.GetFailureMessages()):
            try:
                if f.GetSeverity() == FailureSeverity.Warning and self.rule(f.GetDescriptionText() or ""):
                    accessor.DeleteWarning(f)
            except Exception:
                pass
        return FailureProcessingResult.Continue


def _quiet_options(t, preprocessor):
    """The transaction's failure options with the preprocessor set (call after t.Start(): Start resets them)."""
    opts = t.GetFailureHandlingOptions()
    opts.SetFailuresPreprocessor(preprocessor)
    t.SetFailureHandlingOptions(opts)
    return opts


def _dialog_answerer(rule):
    """A DialogBoxShowing handler that answers OK to a Revit message / task dialog whose text the rule accepts."""
    def handler(sender, args):
        try:
            text = getattr(args, "Message", None)
            if text and rule(text):
                args.OverrideResult(1)      # IDOK / TaskDialogResult.Ok
        except Exception:
            pass
    return handler


def commit(t, work, quiet=None):
    """Runs work() inside the transaction t (not started yet) and commits it.
    Returns None if Revit kept the change, otherwise the reason it didn't: the error, or "the change was rolled
    back" (a warning the user cancels rolls the transaction back without an exception).
    quiet: optional rule(text) -> True for Revit warnings to dismiss without showing them (and Revit dialog boxes
    to answer OK) - only for messages the tool checks for itself."""
    uiapp, answerer, preprocessor = None, None, None
    if quiet is not None:
        preprocessor = _QuietWarnings(quiet)
        try:
            from pyrevit import HOST_APP
            uiapp = HOST_APP.uiapp
            answerer = _dialog_answerer(quiet)
            uiapp.DialogBoxShowing += answerer
        except Exception:
            uiapp, answerer = None, None
    try:
        t.Start()
        opts = _quiet_options(t, preprocessor) if preprocessor is not None else None
        work()
        status = t.Commit(opts) if opts is not None else t.Commit()
        if status != TransactionStatus.Committed:
            return "the change was rolled back"
        return None
    except Exception as ex:
        try:
            if t.GetStatus() == TransactionStatus.Started:
                t.RollBack()
        except Exception:
            pass
        return str(ex)
    except BaseException:
        # ToolCancelled (the user cancelled from a progress bar mid-change): never leave the transaction open
        try:
            if t.GetStatus() == TransactionStatus.Started:
                t.RollBack()
        except Exception:
            pass
        raise
    finally:
        if answerer is not None:
            try:
                uiapp.DialogBoxShowing -= answerer
            except Exception:
                pass


# ---------- Conduit fittings ----------
def bend_fitting(conduit_type):
    """The bend (elbow) fitting a conduit type uses: its type properties' Bend (MEPCurveType.Elbow), or the first
    Elbow rule of its routing preferences where the type has them. None when it has neither, which is when
    Revit's NewElbowFitting can't make a bend for it."""
    try:
        sym = conduit_type.Elbow
        if sym is not None:
            return sym
    except Exception:
        pass
    try:
        from Autodesk.Revit.DB import RoutingPreferenceRuleGroupType
        rpm = conduit_type.RoutingPreferenceManager
        group = RoutingPreferenceRuleGroupType.Elbows
        if rpm is not None and rpm.GetNumberOfRules(group) > 0:
            return conduit_type.Document.GetElement(rpm.GetRule(group, 0).MEPPartId)
    except Exception:
        pass
    return None


# ---------- Copying parameter values ----------
def _has_value(p):
    """True when the parameter holds something worth copying (text that isn't blank, or any number)."""
    if not p.HasValue:
        return False
    if p.StorageType == StorageType.String:
        return bool((p.AsString() or "").strip())
    return True


def _source_params(src):
    """{lower-case parameter name: Parameter} of src and its type. src's own parameter wins over its type's, unless
    src's is blank (then the type's value is used)."""
    found = {}
    elements = [src]
    try:
        etype = src.Document.GetElement(src.GetTypeId())
        if etype is not None:
            elements.insert(0, etype)
    except Exception:
        pass
    for el in elements:
        for p in el.Parameters:
            try:
                if _has_value(p):
                    found[p.Definition.Name.strip().lower()] = p
            except Exception:
                pass
    return found


def _copy_value(src, dst):
    """Set dst from src when their storage types allow it (text takes the value as Revit shows it). True if set."""
    kind = dst.StorageType
    if kind == StorageType.String:
        text = src.AsString() if src.StorageType == StorageType.String else src.AsValueString()
        return text is not None and dst.Set(text)
    if kind == StorageType.Integer and src.StorageType == StorageType.Integer:
        return dst.Set(src.AsInteger())
    if kind == StorageType.Double and src.StorageType == StorageType.Double:
        return dst.Set(src.AsDouble())
    if kind == StorageType.Integer and src.StorageType == StorageType.String:
        try:
            return dst.Set(int((src.AsString() or "").strip()))
        except Exception:
            return False
    return False


def copy_matching_params(src, dst):
    """Fill each of dst's own parameters (not Revit's built-in ones, not read-only) from src's parameter with the
    same name (case ignored) - src's own, or its type's when src's is blank - e.g. a riser callout's SLC Address ...
    SLC Address 24 and Panel # from the device. Parameters src has no value for are left as they are. Returns how
    many were set."""
    values = _source_params(src)
    count = 0
    for p in dst.Parameters:
        try:
            if p.IsReadOnly:
                continue
            definition = p.Definition
            if isinstance(definition, InternalDefinition) and \
                    definition.BuiltInParameter != BuiltInParameter.INVALID:
                continue
            source = values.get(definition.Name.strip().lower())
            if source is None:
                continue
            if _copy_value(source, p):
                count += 1
        except Exception:
            continue
    return count


# ---------- Reading a parameter by name ----------
def named_value(el, name):
    """Text of the parameter with that name (case ignored) on the element or its type, or ''."""
    wanted = name.strip().lower()
    holders = [el]
    try:
        holders.append(el.Document.GetElement(el.GetTypeId()))
    except Exception:
        pass
    for holder in holders:
        if holder is None:
            continue
        for p in holder.Parameters:
            try:
                if p.Definition.Name.strip().lower() != wanted or not p.HasValue:
                    continue
                text = p.AsString() if p.StorageType == StorageType.String else p.AsValueString()
            except Exception:
                continue
            text = (text or "").strip()
            if text:
                return text
    return ""


# ---------- Windows ----------
def like_text(text):
    """Text made safe inside a DataView LIKE pattern (a table's search box)."""
    out = []
    for ch in text.replace("'", "''"):
        out.append("[%s]" % ch if ch in "[]*%" else ch)
    return "".join(out)


# ---------- Files ----------
def csv_cell(v):
    """A value as a CSV cell, quoted when it holds a comma, quote or line break."""
    v = u"" if v is None else u"%s" % v
    return u'"%s"' % v.replace(u'"', u'""') if any(c in v for c in u',"\r\n') else v


def write_csv(path, rows):
    """Write rows (lists of values) to path as UTF-8 with a BOM, so Excel shows symbols such as the degree sign."""
    import codecs
    with codecs.open(path, "w", "utf-8-sig") as f:
        for cells in rows:
            f.write(u",".join(csv_cell(c) for c in cells) + u"\r\n")


# ---------- Table sorting ----------
def header_sort(grid, args):
    """A DataGrid's Sorting handler for tables that sort themselves (family / type rows): takes over the click,
    shows the arrow on the clicked column (ascending, then descending on the next click) and returns
    (column's SortMemberPath, descending)."""
    from System.ComponentModel import ListSortDirection
    args.Handled = True
    column = args.Column
    descending = column.SortDirection == ListSortDirection.Ascending
    for c in grid.Columns:
        if c is not column:
            c.SortDirection = None
    column.SortDirection = ListSortDirection.Descending if descending else ListSortDirection.Ascending
    return column.SortMemberPath, descending


def _sort_text(value):
    """Sort text for a cell: numbers padded so 10 sorts after 9; case ignored."""
    text = (u"%s" % value).strip() if value is not None else u""
    try:
        return u"%020.6f" % float(text)
    except (ValueError, TypeError):
        return text.lower()


def sort_grouped(family_rows, type_rows, value, descending=False, key_column="SortKey"):
    """Writes key_column so sorting the view by it ASC puts families in order of value(row) (blank last; then by
    family name) and each family's types right under it, in the same order. family_rows {family: row}, type_rows
    {family: [rows]}, value(row) -> the cell to sort by."""
    def order(rows_named):
        filled = sorted([(n, r) for n, r in rows_named if _sort_text(value(r))],
                        key=lambda nr: (_sort_text(value(nr[1])), nr[0].lower()), reverse=descending)
        blank = sorted([(n, r) for n, r in rows_named if not _sort_text(value(r))], key=lambda nr: nr[0].lower())
        return filled + blank
    for rank, (family, frow) in enumerate(order(list(family_rows.items()))):
        frow[key_column] = u"%06d|0" % rank
        types = [(u"%s" % r["Name"], r) for r in type_rows.get(family, [])]
        for sub, (_, trow) in enumerate(order(types)):
            trow[key_column] = u"%06d|1|%06d" % (rank, sub)


# ---------- Annotation extents in a view ----------
def rect_of_points(points, origin, right, up):
    """(minx, miny, maxx, maxy) of 3D points (x, y, z) measured from origin along right and up."""
    xs, ys = [], []
    for p in points:
        d = (p[0] - origin[0], p[1] - origin[1], p[2] - origin[2])
        xs.append(d[0] * right[0] + d[1] * right[1] + d[2] * right[2])
        ys.append(d[0] * up[0] + d[1] * up[1] + d[2] * up[2])
    return (min(xs), min(ys), max(xs), max(ys))


def _xyz(p):
    return (p.X, p.Y, p.Z)


def rect_in_view(box, view):
    """A BoundingBoxXYZ as (minx, miny, maxx, maxy) along the view's right and up directions; None if no box."""
    if box is None:
        return None
    from Autodesk.Revit.DB import XYZ
    mn, mx, tf = box.Min, box.Max, box.Transform
    corners = [_xyz(tf.OfPoint(XYZ(x, y, z))) for x in (mn.X, mx.X) for y in (mn.Y, mx.Y) for z in (mn.Z, mx.Z)]
    return rect_of_points(corners, _xyz(view.Origin), _xyz(view.RightDirection), _xyz(view.UpDirection))


def _rects(elements, view):
    out = {}
    for el in elements:
        try:
            out[eid_int(el.Id)] = rect_in_view(el.get_BoundingBox(view), view)
        except Exception:
            out[eid_int(el.Id)] = None
    return out


def annotation_rects(doc, view, elements, name="Measure annotations"):
    """{element id (int): rect in the view} of tags, text notes and annotation symbols, leaders left out: tag
    leaders are switched off and text note leaders removed in a transaction that is rolled back, so only the tag
    heads / text are measured. If Revit won't allow that, the boxes include the leaders."""
    leaders = []
    for el in elements:
        try:
            if getattr(el, "HasLeader", False) or getattr(el, "LeaderCount", 0):
                leaders.append(el)
        except Exception:
            pass
    if not leaders:
        return _rects(elements, view)
    t = Transaction(doc, name)
    try:
        t.Start()
        for el in leaders:
            try:
                if hasattr(el, "RemoveLeaders"):
                    el.RemoveLeaders()          # text note
                else:
                    el.HasLeader = False        # tag
            except Exception:
                pass
        doc.Regenerate()
        rects = _rects(elements, view)
        t.RollBack()
        return rects
    except Exception:
        try:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
        except Exception:
            pass
        return _rects(elements, view)


# ---------- Messages ----------
SELECT_SINGLE, SELECT_MULTIPLE = "Select Single Instance", "Select Multiple Instances"


def ask_single_or_multiple(message, tool=None):
    """The question every tool that picks model elements asks first: True for Select Multiple Instances, False for
    Select Single Instance, None when the user closes it and confirms cancelling the tool."""
    picked = choose([SELECT_SINGLE, SELECT_MULTIPLE], message=message, tool=tool)
    if not picked:
        return None
    return picked == SELECT_MULTIPLE


# ---------- Long jobs ----------
BATCH_SIZE = 5
MAX_BATCH = 10          # the default batch for changes; each tool picks its own size by its load (no cap)


def _batch_size(size):
    return max(1, int(size or BATCH_SIZE))


class ToolCancelled(BaseException):
    """Raised when the user cancels the whole tool from a progress bar (and confirmed "Cancel <tool>?") in the middle
    of a long job: the tool's top level catches it and undoes the run. A BaseException so the tools' own
    'except Exception' clauses don't swallow it."""


# The progress bar open now (run_in_batches / with_progress / change_in_batches), for check_cancel.
_ACTIVE = {"bar": None, "tool": None, "last": 0.0}
PUMP_SECONDS = 0.25     # how often check_cancel lets the bar handle a click (cheap; a click waits at most this long)


class _Active(object):
    """with _Active(bar, tool): check_cancel answers for this bar (the one opened before it comes back after)."""
    def __init__(self, bar, tool):
        self.bar, self.tool = bar, tool

    def __enter__(self):
        self.outer = (_ACTIVE["bar"], _ACTIVE["tool"])
        _ACTIVE["bar"], _ACTIVE["tool"] = self.bar, self.tool
        return self

    def __exit__(self, *args):
        _ACTIVE["bar"], _ACTIVE["tool"] = self.outer
        return False


def _pump(bar):
    """Let the progress bar's window handle what is waiting (a click on Cancel): pyRevit's bar only does that when
    it is updated, so a long element otherwise holds the click until it finishes."""
    try:
        bar.update_progress(getattr(bar, "new_value", 0), getattr(bar, "max_value", 1) or 1)
    except Exception:
        pass


def _ask_cancel(bar, tool):
    """Cancel was clicked: "Cancel <tool>?" - raises ToolCancelled on Yes; No, Continue clears the click."""
    if confirm_cancel(tool):
        raise ToolCancelled()
    try:
        bar.cancelled = False
        bar.cancel_b.Content = "Cancel"
    except Exception:
        pass


def check_cancel(force=False):
    """Call from inside long work under one of these progress bars (a heavy element, a long loop): a click on Cancel
    is handled now - not only between elements - and asks "Cancel <tool>?": Yes raises ToolCancelled, No, Continue
    carries on. Does nothing (cheaply) when no bar is open; the bar is pumped at most every PUMP_SECONDS."""
    bar = _ACTIVE["bar"]
    if bar is None:
        return
    import time
    now = time.time()
    if force or now - _ACTIVE["last"] >= PUMP_SECONDS:
        _ACTIVE["last"] = now
        _pump(bar)
    if getattr(bar, "cancelled", False):
        _ask_cancel(bar, _ACTIVE["tool"])


GROUP_LIMIT = 300       # a group bigger than this is done in parts of this size (after a warning)
CONTINUE = "Continue"


def group_by(items, key, label=None):
    """[(group label, [items])] - items grouped by key(item), groups in the order first seen. label(key) names a
    group on the progress bar (default: the key as text)."""
    groups, order = {}, []
    for item in items:
        k = key(item)
        if k not in groups:
            groups[k] = []
            order.append(k)
        groups[k].append(item)
    return [((label(k) if label else u"%s" % k), groups[k]) for k in order]


def _split(groups, limit):
    """[(title, items)] batches: one per group; a group over limit in parts of limit ('<name> (part 2 of 3)')."""
    out = []
    for name, items in groups:
        items = list(items)
        if not items:
            continue
        if len(items) <= limit:
            out.append((name, items))
            continue
        parts = (len(items) + limit - 1) // limit
        for n in range(parts):
            out.append((u"%s (part %d of %d)" % (name, n + 1, parts), items[n * limit:(n + 1) * limit]))
    return out


def warn_large(groups, tool, limit=GROUP_LIMIT):
    """Groups bigger than limit: tell the user they're done in parts of limit and may take longer than usual.
    True to go on; False when the user cancels the tool (Cancel asks "Cancel <tool>?" first)."""
    big = [(name, len(items)) for name, items in groups if len(items) > limit]
    if not big:
        return True
    lines = [u"%s: %d" % (name, n) for name, n in big[:10]]
    if len(big) > 10:
        lines.append(u"... and %d more" % (len(big) - 10))
    while True:
        answer = alert(u"%d group%s over %d elements - processing may take longer than usual." % (
                           len(big), "" if len(big) == 1 else "s", limit),
                       sub_msg=u"%s\n\nEach is done in parts of %d." % (u"\n".join(lines), limit),
                       title=tool, options=[CONTINUE, CANCEL_TOOL])
        if answer == CONTINUE:
            return True
        if confirm_cancel(tool):
            return False


def _bar_title(tool, label, batch, done, total):
    return u"%s: %s - %s  (%d of %d)" % (tool, label, batch, done, total) if batch else \
        u"%s: %s %d of %d" % (tool, label, done, total)


def _read(batches, work, tool, label, cache):
    """work(item) for each item of each batch, under one progress bar; None when the user cancels the tool."""
    from pyrevit import forms
    import System
    total = sum(len(items) for _t, items in batches)
    results = []
    try:
        with forms.ProgressBar(title="%s: %s" % (tool, label), cancellable=True) as bar:
            with _Active(bar, tool):
                for title, items in batches:
                    with (cache() if cache else _NoCache()):
                        for item in items:
                            check_cancel(force=True)
                            bar.title = _bar_title(tool, label, title, len(results) + 1, total)
                            results.append(work(item))
                            bar.update_progress(len(results), total)
                    try:
                        System.GC.Collect()         # let the batch's Revit objects go before the next
                    except Exception:
                        pass
    except ToolCancelled:
        return None
    return results


def run_in_batches(items, work, tool, label, size=BATCH_SIZE, cache=None):
    """[work(item) for each item], done size at a time under a pyRevit progress bar ("<label> 3 of 12") so Revit
    keeps redrawing instead of going white. cache: a context manager factory (e.g. conduit_trace.link_cache) opened
    for each batch, so what a batch remembers is let go before the next. Cancel on the progress bar asks "Cancel
    <tool>?" - between elements, and inside long work that calls check_cancel; None when the user cancels the tool,
    else the results in order."""
    items = list(items)
    size = _batch_size(size)
    return _read([(None, items[i:i + size]) for i in range(0, len(items), size)], work, tool, label, cache)


def run_in_groups(groups, work, tool, label, cache=None, limit=GROUP_LIMIT, warn=True):
    """run_in_batches with one batch per group ([(name, [items])], e.g. from group_by): a family, a detector ...
    A group over limit is done in parts of limit, after warning that it may take longer (warn). Results in order;
    None when the user cancels the tool."""
    groups = [(n, list(i)) for n, i in groups]
    if warn and not warn_large(groups, tool, limit):
        return None
    return _read(_split(groups, limit), work, tool, label, cache)


def with_progress(items, step, tool, label):
    """step(item) for each item in order, one at a time, under a cancellable progress bar ("<label> 3 of 12") - for
    jobs that already save one element at a time and may stop to ask a question. step returns False to stop early.
    Returns "done", "stopped" (step returned False) or "cancelled" (the user cancelled the tool from the bar)."""
    from pyrevit import forms
    items = list(items)
    total = len(items)
    try:
        with forms.ProgressBar(title="%s: %s" % (tool, label), cancellable=True) as bar:
            with _Active(bar, tool):
                for k, item in enumerate(items):
                    check_cancel(force=True)
                    bar.title = "%s: %s %d of %d" % (tool, label, k + 1, total)
                    if step(item) is False:
                        return "stopped"
                    bar.update_progress(k + 1, total)
    except ToolCancelled:
        return "cancelled"
    return "done"


def roll_back(t):
    """Roll back a transaction or transaction group if it is still open (never raises)."""
    try:
        if t is not None and t.HasStarted() and not t.HasEnded():
            t.RollBack()
    except Exception:
        pass


def in_one_change(doc, name, steps, tool, limit=GROUP_LIMIT):
    """steps(run) inside one transaction group named name (one Undo): each run(items, fn, label) call is one batch
    (one transaction - e.g. one style's lines), split into parts of limit when bigger (warned about once) - and
    returns fn's results, so one change can work through several lists. None when done; "cancelled" (the user
    cancelled from a bar) or the error text - either way everything steps did is rolled back."""
    from Autodesk.Revit.DB import TransactionGroup
    group = TransactionGroup(doc, name)
    warned = [False]

    def run(items, fn, label):
        items = list(items)
        done = change_in_groups(doc, [(label, items)], fn, tool, label, limit=limit,
                                warn=not warned[0] and len(items) > limit)
        if len(items) > limit:
            warned[0] = True
        if done.cancelled:
            raise ToolCancelled()
        if not done.ok:
            raise Exception(done.error)
        return done.results
    try:
        group.Start()
        steps(run)
        group.Assimilate()
        return None
    except ToolCancelled:
        roll_back(group)
        return "cancelled"
    except Exception as ex:
        roll_back(group)
        return str(ex)


class BatchResult(object):
    """What change_in_batches / change_in_groups return: results (in item order) when done; cancelled when the user
    cancelled the tool; error when a batch failed. Nothing was changed unless ok."""
    def __init__(self, results=None, cancelled=False, error=None):
        self.results, self.cancelled, self.error = results, cancelled, error

    @property
    def ok(self):
        return self.results is not None


def _change(doc, batches, work, tool, label, quiet, name, cache):
    """Each batch ([(title, items)]) in its own transaction, all in one transaction group (one Undo), under one
    progress bar that moves per element. Cancel / an error roll everything back. A BatchResult."""
    from pyrevit import forms
    from Autodesk.Revit.DB import TransactionGroup
    import System
    total = sum(len(items) for _t, items in batches)
    results = []
    group = TransactionGroup(doc, name or tool)
    try:
        group.Start()
        with forms.ProgressBar(title="%s: %s" % (tool, label), cancellable=True) as bar:
            with _Active(bar, tool):
                for title, batch in batches:
                    check_cancel(force=True)
                    start = len(results)
                    out = []
                    bar.title = _bar_title(tool, label, title, start + 1, total) if title else \
                        "%s: %s %d-%d of %d" % (tool, label, start + 1, start + len(batch), total)

                    def do(batch=batch, out=out, start=start):
                        with (cache() if cache else _NoCache()):
                            for item in batch:
                                out.append(work(item))
                                bar.update_progress(start + len(out), total)
                                check_cancel()

                    t_name = "%s - %s" % (name or tool, title) if title else \
                        "%s %d-%d" % (name or tool, start + 1, start + len(batch))
                    error = commit(Transaction(doc, t_name), do, quiet)
                    if error:
                        roll_back(group)
                        return BatchResult(error=error)
                    results.extend(out)
                    try:
                        System.GC.Collect()
                    except Exception:
                        pass
        group.Assimilate()
        return BatchResult(results=results)
    except ToolCancelled:
        roll_back(group)
        return BatchResult(cancelled=True)
    except Exception as ex:
        roll_back(group)
        return BatchResult(error=str(ex))


def change_in_batches(doc, items, work, tool, label, size=MAX_BATCH, quiet=None, name=None, cache=None):
    """Change the model for each item, size at a time (default MAX_BATCH): work(item) runs inside a transaction per
    batch, and every batch inside one transaction group, so the whole change is still one Undo (named name, default
    the tool). A cancellable progress bar shows "<label> 11-20 of 45" and moves on every element; Cancel (noticed
    between elements, and inside long work that calls check_cancel) asks "Cancel <tool>?" and Yes rolls back
    everything done so far. An error in a batch also rolls everything back.
    quiet: as for commit. cache: as for run_in_batches. Returns a BatchResult."""
    items = list(items)
    size = _batch_size(size)
    return _change(doc, [(None, items[i:i + size]) for i in range(0, len(items), size)], work, tool, label, quiet,
                   name, cache)


def change_in_groups(doc, groups, work, tool, label, quiet=None, name=None, cache=None, limit=GROUP_LIMIT,
                     warn=True):
    """change_in_batches with one batch (one transaction) per group - [(name, [items])], e.g. from group_by: a
    circuit, a sheet, a family, a style. A group over limit (300) is done in parts of limit, after warning that
    processing may take longer than usual (warn). Still one Undo; Cancel / an error roll it all back. A
    BatchResult; results in item order."""
    groups = [(n, list(i)) for n, i in groups]
    if warn and not warn_large(groups, tool, limit):
        return BatchResult(cancelled=True)
    return _change(doc, _split(groups, limit), work, tool, label, quiet, name, cache)


class _NoCache(object):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


# ---------- Cancelling a tool ----------
CANCEL_TOOL, GO_BACK = "Yes, Cancel", "No, Continue"


def confirm_cancel(tool=None):
    """Asked when the user cancels out of a list, option bar, prompt or table and that would end the tool (not for
    sub-menu popups, which just go back): "Cancel <tool>?" True to cancel the tool. No, Continue returns False (the
    caller shows its question again); closing this question also cancels."""
    answer = alert("Cancel %s?" % (tool or "the tool"), title=tool, options=[CANCEL_TOOL, GO_BACK])
    return answer != GO_BACK


def until_answered(show, tool=None):
    """show() again while it returns None (closed or cancelled) and the user chooses Go Back. None only when the
    user confirms cancelling the tool."""
    while True:
        answer = show()
        closed = answer is None or (isinstance(answer, tuple) and answer and answer[0] is None)  # with switches
        if not closed or confirm_cancel(tool):
            return answer


def choose(options, message=None, tool=None, **kwargs):
    """pyRevit's option bar (CommandSwitchWindow) that confirms before cancelling the tool."""
    from pyrevit import forms
    return until_answered(lambda: forms.CommandSwitchWindow.show(options, message=message, **kwargs), tool)


def select_from_list(items, tool=None, **kwargs):
    """pyRevit's SelectFromList that confirms before cancelling the tool."""
    from pyrevit import forms
    return until_answered(lambda: forms.SelectFromList.show(items, **kwargs), tool or kwargs.get("title"))


def ask_string(tool=None, **kwargs):
    """pyRevit's ask_for_string that confirms before cancelling the tool."""
    from pyrevit import forms
    return until_answered(lambda: forms.ask_for_string(**kwargs), tool or kwargs.get("title"))


# ---------- Config windows: Save / Save and Close / Close ----------
SAVE, SAVE_AND_CLOSE, CLOSE = "Save", "Save and Close", "Close"
SAVE_YES, SAVE_NO, SAVE_CANCEL = "Yes", "No", "Cancel"


def unsaved_changes(tool):
    """Asked when a config window with unsaved changes is closed: "Save Changes to <tool>?" - 'save' (Yes: save,
    then close), 'discard' (No: close without saving) or 'keep' (Cancel: back to the window; also when the question
    is closed)."""
    answer = alert("Save Changes to %s?" % tool, title=tool, options=[SAVE_YES, SAVE_NO, SAVE_CANCEL])
    return {SAVE_YES: "save", SAVE_NO: "discard"}.get(answer, "keep")


def closing_config(window, args, has_changes, save, tool):
    """A config window's Closing event: with unsaved changes, asks "Save Changes to <tool>?" (Yes / No / Cancel).
    save() returns True when saved. window.closing_ok (set by Save and Close) skips the question."""
    if getattr(window, "closing_ok", False) or not has_changes():
        return
    what = unsaved_changes(tool)
    if what == "keep" or (what == "save" and not save()):
        args.Cancel = True


def pick_or_cancel(pick, tool=None):
    """Run a Selection.PickObject(s) call; Esc asks to confirm cancelling the tool (No, Continue picks again).
    None when cancelled."""
    from Autodesk.Revit.Exceptions import OperationCanceledException
    while True:
        try:
            return pick()
        except OperationCanceledException:
            if confirm_cancel(tool):
                return None


def pick_color(rgb=(0, 0, 0)):
    """Revit's color picker (Windows' on older versions) starting at rgb (r, g, b); the new (r, g, b), or None if
    cancelled."""
    import clr
    try:
        from Autodesk.Revit.DB import Color
        from Autodesk.Revit.UI import ColorSelectionDialog, ItemSelectionDialogResult
        dlg = ColorSelectionDialog()
        dlg.OriginalColor = Color(rgb[0], rgb[1], rgb[2])
        if dlg.Show() != ItemSelectionDialogResult.Confirmed:
            return None
        c = dlg.SelectedColor
        return (int(c.Red), int(c.Green), int(c.Blue))
    except ImportError:
        pass
    clr.AddReference("System.Windows.Forms")
    clr.AddReference("System.Drawing")
    from System.Windows.Forms import ColorDialog, DialogResult
    from System.Drawing import Color as DrawingColor
    dlg = ColorDialog()
    dlg.FullOpen = True
    dlg.Color = DrawingColor.FromArgb(rgb[0], rgb[1], rgb[2])
    if dlg.ShowDialog() != DialogResult.OK:
        return None
    return (int(dlg.Color.R), int(dlg.Color.G), int(dlg.Color.B))


def alert(msg, title=None, **kwargs):
    """pyRevit's forms.alert (same arguments: sub_msg, yes / no, options ...) without the warning icon, so it doesn't
    play the warning sound. Returns what forms.alert returns."""
    from pyrevit import forms
    kwargs.setdefault("warn_icon", False)
    return forms.alert(msg, title=title, **kwargs)
