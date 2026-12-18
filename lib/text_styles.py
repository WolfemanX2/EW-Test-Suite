# -*- coding: utf-8 -*-
# text_styles module - version v2
# Change log (last change first):
#   v2 - Project rule (progress bar, max 10 at a time) - Text Style Audit v2: merge, delete_styles, replace_font,
#        _move_and_delete and _move_uses take run(items, fn, label) - the tool moves notes / schedule settings and
#        deletes styles 10 per transaction under a progress bar; without it everything runs at once as before.
#   v1 - Text Style Audit v1: new - TextStyle, read_styles, names / order / plan for the audit, and editing
#        (create, duplicate, set_look, rename, delete with notes and schedules moved, merge, replace_font).
"""Text styles (text note types) for the Template Cleanup tools. Check here before a cleanup tool reads text styles
itself. Shares color names, copy names and inch text with lib/line_styles.py and lib/line_patterns.py.

TextStyle            one text style: name, font, size (feet on paper), bold / italic / underline, width factor,
                     color (r, g, b), background, border, notes and schedules using it, type id
read_styles(doc)     every text style in the project, as TextStyle objects
size_text(feet)      a text size in inches, e.g. 3/32"
style_text(style)    'Bold Italic Underline' parts that are on ('Regular' for none)
default_name(style)  '<size> <font> <Bold> <Italic> <Underline>' (+ width and color when not 1 / black),
                     e.g. 3/32" Arial Bold
check_name(name, styles, exempt)
                     why a text style can't take this name, or None if it can
alpha_order          sort key: name A-Z
font_order           sort key: font, then size, bold / italic / underline, width, then name
size_order           sort key: size, then font ..., then name
color_order          sort key: color (as line_styles.color_sort_key), then font order
plan(styles, group_by)
                     what is placed, top to bottom, in the order given: [('header', text) / ('note', TextStyle) /
                     ('gap', None)]; group_by 'font' or 'size' adds a header (and a gap between groups)
fonts_in_use(styles) [(font, styles using it, notes)] A-Z

Editing (each inside a transaction; each returns {'moved', 'deleted', 'renamed', 'problems'}):
create_style(doc, look, name)           look: {'font', 'size', 'bold', 'italic', 'underline', 'width', 'rgb',
                                         'background', 'border'} - a new style (a copy of the default type, then
                                         this look)
duplicate_style(doc, style, name, look=None)
                                        an exact copy (every setting, also those the audit doesn't show), then
                                         look's parts that aren't None set on it
set_look(doc, style, look)              look parts that are None stay as they are
rename_style(doc, style, name)
delete_styles(doc, styles, replacement) notes and schedules on them move to replacement first (None: only unused
                                         ones go)
merge(doc, keeper, others, new_name)    notes and schedules move onto keeper, the others are deleted, keeper
                                         renamed
replace_font(doc, styles, font)         the font of every style given
"""
from line_styles import color_name, color_sort_key, copy_name, clean_name, inches_text, BAD_CHARS  # noqa: F401

OPAQUE, TRANSPARENT = "Opaque", "Transparent"
SCHEDULE_TEXT_PROPS = ("BodyTextTypeId", "HeaderTextTypeId", "TitleTextTypeId")
DEFAULT_LOOK = {"font": "Arial", "size": 3.0 / 32.0 / 12.0, "bold": False, "italic": False, "underline": False,
                "width": 1.0, "rgb": (0, 0, 0), "background": OPAQUE, "border": False}
LOOK_KEYS = ("font", "size", "bold", "italic", "underline", "width", "rgb", "background", "border")


class TextStyle(object):
    """One text style (TextNoteType). size is the text height on paper in feet; width the width factor; rgb
    (r, g, b); background 'Opaque' / 'Transparent'; border True when Show Border is on. type_id is the type's
    ElementId number; notes / schedules count what uses it."""
    def __init__(self, name, font="Arial", size=DEFAULT_LOOK["size"], bold=False, italic=False, underline=False,
                 width=1.0, rgb=(0, 0, 0), background=OPAQUE, border=False, type_id=None, notes=0, schedules=0):
        self.name = name
        self.font = font or u""
        self.size = float(size)
        self.bold, self.italic, self.underline = bool(bold), bool(italic), bool(underline)
        self.width = float(width)
        self.rgb = tuple(int(c) for c in rgb)
        self.background = background or OPAQUE
        self.border = bool(border)
        self.type_id = type_id
        self.notes = int(notes)
        self.schedules = int(schedules)
        self.builtin = False                # text styles are never Revit built-ins (kept for shared table code)

    def used(self):
        return self.notes + self.schedules

    def look(self):
        return (self.font.lower(), round(self.size * 12.0, 5), self.bold, self.italic, self.underline,
                round(self.width, 4), self.rgb, self.background, self.border)

    def look_dict(self):
        return dict((k, getattr(self, k)) for k in LOOK_KEYS)

    def __repr__(self):
        return "TextStyle(%r, %r, %s)" % (self.name, self.font, size_text(self.size))


# ---------- Names and order ----------
def size_text(feet):
    return inches_text(feet)


def width_text(width):
    return ("%.3f" % width).rstrip("0").rstrip(".") if width else "0"


def style_text(style):
    parts = [p for p, on in (("Bold", style.bold), ("Italic", style.italic), ("Underline", style.underline)) if on]
    return u" ".join(parts) or u"Regular"


def default_name(style):
    """'<size> <font>' plus Bold / Italic / Underline when on, 'Width 0.8' when not 1 and the color when not
    black, e.g. 3/32" Arial Bold or 1/8" Arial Narrow Width 0.8 Red. Characters Revit doesn't allow are dropped."""
    parts = [size_text(style.size), style.font or u"Text"]
    parts += [p for p, on in (("Bold", style.bold), ("Italic", style.italic), ("Underline", style.underline)) if on]
    if abs(style.width - 1.0) > 1e-6:
        parts.append(u"Width %s" % width_text(style.width))
    if tuple(style.rgb) != (0, 0, 0):
        parts.append(color_name(style.rgb))
    return clean_name(u" ".join(parts))


def check_name(name, styles, exempt):
    """Why a text style can't be called name (None if it can). styles: every text style; exempt: styles whose
    names are free to reuse (the one being renamed, the ones being merged)."""
    name = (name or u"").strip()
    if not name:
        return "The name can't be blank."
    bad = sorted(set(c for c in name if c in BAD_CHARS))
    if bad:
        return "The name can't contain %s" % " ".join(bad)
    free = set(id(s) for s in exempt)
    for s in styles:
        if id(s) not in free and s.name.lower() == name.lower():
            return "Another text style is already called '%s'." % s.name
    return None


def _name_key(style):
    return (style.name or u"").lower()


def alpha_order(style):
    return _name_key(style)


def _look_key(style):
    return (style.bold, style.italic, style.underline, round(style.width, 4))


def font_order(style):
    return ((style.font or u"").lower(), round(style.size, 8), _look_key(style), _name_key(style))


def size_order(style):
    return (round(style.size, 8), (style.font or u"").lower(), _look_key(style), _name_key(style))


def color_order(style):
    return (color_sort_key(style.rgb), font_order(style))


def group_header(style, group_by):
    if group_by == "font":
        return style.font or u"(no font)"
    if group_by == "size":
        return size_text(style.size)
    return None


def plan(styles, group_by=None):
    """What is placed, top to bottom, keeping the order given: ('note', TextStyle) for each style; with group_by
    'font' or 'size' each run of one font (size) starts with ('header', text) and a ('gap', None) separates one
    run from the next (sort by font_order / size_order first so each is one run)."""
    out, last = [], object()
    for s in styles:
        if group_by in ("font", "size"):
            key = (s.font or u"").lower() if group_by == "font" else round(s.size, 8)
            if key != last:
                if out:
                    out.append(("gap", None))
                out.append(("header", group_header(s, group_by)))
                last = key
        out.append(("note", s))
    return out


def fonts_in_use(styles):
    """[(font, [styles using it], notes on those styles)] - fonts A-Z (case ignored)."""
    by_font = {}
    for s in styles:
        by_font.setdefault((s.font or u"").lower(), []).append(s)
    out = []
    for key in sorted(by_font):
        group = sorted(by_font[key], key=alpha_order)
        out.append((group[0].font, group, sum(s.notes for s in group)))
    return out


def rgb_to_int(rgb):
    """Revit's color parameter: red + green * 256 + blue * 65536."""
    r, g, b = [int(c) for c in rgb]
    return r + g * 256 + b * 65536


def int_to_rgb(value):
    value = int(value or 0)
    return (value % 256, (value // 256) % 256, (value // 65536) % 256)


# ---------- Reading the project (Revit) ----------
def _bip():
    from Autodesk.Revit.DB import BuiltInParameter
    return BuiltInParameter


def _get(el, bip, kind):
    p = el.get_Parameter(bip)
    if p is None:
        return None
    try:
        return {"s": p.AsString, "d": p.AsDouble, "i": p.AsInteger}[kind]()
    except Exception:
        return None


def type_name(t):
    try:
        from Autodesk.Revit.DB import Element
        return Element.Name.__get__(t)
    except Exception:
        return _get(t, _bip().SYMBOL_NAME_PARAM, "s") or u""


def notes_by_type(doc):
    """{type id number: [TextNote]} - every text note in the project by its text style."""
    from Autodesk.Revit.DB import FilteredElementCollector, TextNote
    from ew_common import eid_int
    out = {}
    for tn in FilteredElementCollector(doc).OfClass(TextNote):
        out.setdefault(eid_int(tn.GetTypeId()), []).append(tn)
    return out


def schedule_uses(doc):
    """{type id number: [(ViewSchedule, property)]} - schedules whose title, header or body text uses a style."""
    from Autodesk.Revit.DB import FilteredElementCollector, ViewSchedule
    from ew_common import eid_int
    out = {}
    for vs in FilteredElementCollector(doc).OfClass(ViewSchedule):
        for prop in SCHEDULE_TEXT_PROPS:
            try:
                tid = getattr(vs, prop)
            except Exception:
                continue
            if tid is not None:
                out.setdefault(eid_int(tid), []).append((vs, prop))
    return out


def _style(t, notes, schedules):
    from ew_common import eid_int
    B = _bip()
    background = _get(t, B.TEXT_BACKGROUND, "i")
    return TextStyle(type_name(t), _get(t, B.TEXT_FONT, "s") or u"", _get(t, B.TEXT_SIZE, "d") or 0.0,
                     _get(t, B.TEXT_STYLE_BOLD, "i") == 1, _get(t, B.TEXT_STYLE_ITALIC, "i") == 1,
                     _get(t, B.TEXT_STYLE_UNDERLINE, "i") == 1, _get(t, B.TEXT_WIDTH_SCALE, "d") or 1.0,
                     int_to_rgb(_get(t, B.LINE_COLOR, "i")), TRANSPARENT if background == 1 else OPAQUE,
                     _get(t, B.TEXT_BOX_VISIBILITY, "i") == 1, eid_int(t.Id),
                     len(notes.get(eid_int(t.Id), ())), len(schedules.get(eid_int(t.Id), ())))


def read_styles(doc):
    """Every text style in the project as TextStyle objects (unsorted), each with the notes and schedules
    using it."""
    from Autodesk.Revit.DB import FilteredElementCollector, TextNoteType
    notes, schedules = notes_by_type(doc), schedule_uses(doc)
    return [_style(t, notes, schedules) for t in FilteredElementCollector(doc).OfClass(TextNoteType)]


# ---------- Editing (Revit) ----------
def _result():
    return {"moved": 0, "deleted": [], "renamed": False, "problems": []}


def _type(doc, style):
    from ew_common import element_id
    return doc.GetElement(element_id(style.type_id)) if style.type_id is not None else None


def _apply(t, look):
    """Sets the look's parts that aren't None on the type t."""
    B = _bip()
    sets = (("font", B.TEXT_FONT, lambda v: v), ("size", B.TEXT_SIZE, float),
            ("bold", B.TEXT_STYLE_BOLD, lambda v: 1 if v else 0),
            ("italic", B.TEXT_STYLE_ITALIC, lambda v: 1 if v else 0),
            ("underline", B.TEXT_STYLE_UNDERLINE, lambda v: 1 if v else 0),
            ("width", B.TEXT_WIDTH_SCALE, float), ("rgb", B.LINE_COLOR, rgb_to_int),
            ("background", B.TEXT_BACKGROUND, lambda v: 1 if v == TRANSPARENT else 0),
            ("border", B.TEXT_BOX_VISIBILITY, lambda v: 1 if v else 0))
    problems = []
    for key, bip, conv in sets:
        value = look.get(key)
        if value is None:
            continue
        p = t.get_Parameter(bip)
        try:
            if p is None or p.IsReadOnly:
                raise Exception("not settable")
            p.Set(conv(value))
        except Exception as ex:
            problems.append(u"%s: %s" % (key, ex))
    return problems


def _rename(t, name):
    from Autodesk.Revit.DB import Element
    try:
        t.Name = name
    except Exception:
        Element.Name.__set__(t, name)
    return type_name(t) == name


def default_type(doc):
    """The project's default text type (or any text type)."""
    from Autodesk.Revit.DB import ElementTypeGroup, ElementId, FilteredElementCollector, TextNoteType
    tid = doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType)
    if tid is not None and tid != ElementId.InvalidElementId:
        return doc.GetElement(tid)
    return FilteredElementCollector(doc).OfClass(TextNoteType).FirstElement()


def create_style(doc, look, name):
    """A new text style called name with this look (a copy of the default type, then the look set on it)."""
    result = _result()
    base = default_type(doc)
    if base is None:
        result["problems"].append(u"This project has no text style to start from.")
        return result
    t = base.Duplicate(name)
    full = dict(DEFAULT_LOOK)
    full.update(dict((k, v) for k, v in look.items() if v is not None))
    for p in _apply(t, full):
        result["problems"].append(u"'%s' %s" % (name, p))
    return result


def duplicate_style(doc, style, name, look=None):
    result = _result()
    t = _type(doc, style)
    if t is None:
        result["problems"].append(u"'%s' is no longer in the project." % style.name)
        return result
    try:
        copy = t.Duplicate(name)
    except Exception as ex:
        result["problems"].append(u"Couldn't copy '%s' as '%s': %s" % (style.name, name, ex))
        return result
    for p in _apply(copy, look or {}):
        result["problems"].append(u"'%s' %s" % (name, p))
    return result


def set_look(doc, style, look):
    result = _result()
    t = _type(doc, style)
    if t is None:
        result["problems"].append(u"'%s' is no longer in the project." % style.name)
        return result
    for p in _apply(t, look):
        result["problems"].append(u"'%s' %s" % (style.name, p))
    return result


def rename_style(doc, style, new_name, result=None):
    result = result if result is not None else _result()
    t = _type(doc, style)
    new_name = (new_name or u"").strip()
    if t is None:
        result["problems"].append(u"'%s' is no longer in the project." % style.name)
    elif new_name and new_name != type_name(t):
        try:
            result["renamed"] = _rename(t, new_name)
            if not result["renamed"]:
                result["problems"].append(u"Couldn't rename '%s' to '%s'." % (style.name, new_name))
        except Exception as ex:
            result["problems"].append(u"Couldn't rename '%s' to '%s': %s" % (style.name, new_name, ex))
    return result


def _direct(items, fn, label):
    """The default run(items, fn, label): every item at once, inside the caller's transaction."""
    return [fn(item) for item in items]


def _move_uses(doc, style, target_id, notes, schedules, result, run=None):
    """Moves the style's text notes and schedule text onto target_id (ElementId). True when nothing was left on
    it. run(items, fn, label): how they are worked through (default: all at once in the caller's transaction;
    Text Style Audit: 10 per transaction under a progress bar)."""
    def move(job):
        kind, el, prop = job
        try:
            if kind == "note":
                el.ChangeTypeId(target_id)
            else:
                setattr(el, prop, target_id)
            return None
        except Exception as ex:
            return u"%s" % ex
    jobs = [("note", tn, None) for tn in notes.pop(style.type_id, [])]
    jobs += [("schedule", vs, prop) for vs, prop in schedules.pop(style.type_id, [])]
    errors = (run or _direct)(jobs, move, "moving text notes")
    stuck = [e for e in errors if e is not None]
    result["moved"] += sum(1 for (kind, _el, _p), e in zip(jobs, errors) if e is None and kind == "note")
    if stuck:
        result["problems"].append(u"'%s': %d text note(s) or schedule setting(s) couldn't be moved, so the style "
                                  u"was kept. %s" % (style.name, len(stuck), stuck[0]))
    return not stuck


def _delete(doc, style, note_ids, result):
    """Deletes the type; undone if Revit would take any text note with it."""
    from Autodesk.Revit.DB import SubTransaction
    from ew_common import element_id, eid_int
    st = SubTransaction(doc)
    st.Start()
    try:
        gone = doc.Delete(element_id(style.type_id))
        if any(eid_int(i) in note_ids for i in gone):
            st.RollBack()
            result["problems"].append(u"'%s' is still used by text notes, so it was kept." % style.name)
            return
        st.Commit()
        result["deleted"].append(style.name)
    except Exception as ex:
        if not st.HasEnded():
            st.RollBack()
        result["problems"].append(u"'%s' couldn't be deleted: %s" % (style.name, ex))


def _move_and_delete(doc, styles, target, result, run=None):
    """Moves each style's notes and schedule text onto target (a TextStyle; None: don't move any), makes target the
    default text style when a deleted one was, then deletes the styles left unused. run: as for _move_uses (the
    deletes go through it too)."""
    from Autodesk.Revit.DB import ElementTypeGroup
    from ew_common import element_id, eid_int
    run = run or _direct
    notes, schedules = notes_by_type(doc), schedule_uses(doc)
    note_ids = set(eid_int(n.Id) for group in notes.values() for n in group)
    target_id = element_id(target.type_id) if target is not None else None
    try:
        default_id = eid_int(doc.GetDefaultElementTypeId(ElementTypeGroup.TextNoteType))
    except Exception:
        default_id = None
    unused = []
    for s in styles:
        if notes.get(s.type_id) or schedules.get(s.type_id):
            if target_id is None:
                result["problems"].append(u"'%s' is still used, so it was kept." % s.name)
                continue
            if not _move_uses(doc, s, target_id, notes, schedules, result, run):
                continue
        unused.append(s)

    def delete(s):
        if s.type_id == default_id and target_id is not None:
            try:
                doc.SetDefaultElementTypeId(ElementTypeGroup.TextNoteType, target_id)
            except Exception:
                pass
        _delete(doc, s, note_ids, result)
    if unused:
        run(unused, delete, "deleting styles")


def delete_styles(doc, styles, replacement, run=None):
    """Deletes the styles. Their text notes and schedule text move to replacement (a TextStyle) first; with
    replacement None only unused styles are deleted. run: as for _move_uses (given, call it outside a
    transaction)."""
    result = _result()
    if replacement is not None and _type(doc, replacement) is None:
        result["problems"].append(u"'%s' is no longer in the project." % replacement.name)
        return result
    _move_and_delete(doc, styles, replacement, result, run)
    return result


def merge(doc, keeper, others, new_name, run=None):
    """Merges others (TextStyles) into keeper: their notes and schedule text move onto keeper, they are deleted,
    and keeper is renamed new_name (None or its own name: not renamed). run: as for _move_uses."""
    result = _result()
    if _type(doc, keeper) is None:
        result["problems"].append(u"'%s' is no longer in the project." % keeper.name)
        return result
    _move_and_delete(doc, others, keeper, result, run)
    if new_name:
        (run or _direct)([keeper], lambda k: rename_style(doc, k, new_name, result), "renaming style")
    return result


def replace_font(doc, styles, font, run=None):
    """Sets font on every style given. run: as for _move_uses."""
    result = _result()
    for r in (run or _direct)(styles, lambda s: set_look(doc, s, {"font": font}), "replacing font"):
        result["problems"].extend(r["problems"])
        if not r["problems"]:
            result["moved"] += 1
    return result
