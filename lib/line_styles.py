# -*- coding: utf-8 -*-
# line_styles module - version v7
# Change log (last change first):
#   v7 - Project rule (progress bar, max 10 at a time) - Line Audit v15: merge, delete_styles, _move_and_delete and
#        _move_lines take run(items, fn, label) - Line Audit moves the lines and deletes the styles 10 per
#        transaction under a progress bar; without it everything runs at once in the caller's transaction as before.
#   v6 - Line Audit v10: line patterns - LinePattern, read_patterns, segments_text (e.g. 'Dash 1/8", Space 1/16"'),
#        dash_array (a WPF StrokeDashArray to preview a pattern) and inches_text.
#   v5 - Line Audit v9: duplicating - copy_name ('<name> Copy', numbered if taken) and duplicate_style.
#   v4 - Line Audit v8: layout keeps the order it is given (the table's sort); grouped adds a header and a gap where
#        the color changes.
#   v3 - Line Audit v5: editing - line_patterns, create_style, set_look, rename_style and delete_styles (lines
#        moved to a replacement style first); merge now uses rename_style / the shared delete.
"""Line styles (the subcategories of Lines) for the Template Cleanup tools. Check here before a cleanup tool reads
line styles itself.

LineStyle            one line style: name, built-in or not, color (r, g, b), weight, pattern name, ids
read_styles(doc)     every line style in the project, as LineStyle objects
color_name(rgb)      a readable color name: Black, Red ... or 'RGB 12-34-56'
color_sort_key(rgb)  colors in a sensible order: black, grays, white, then by hue (red, orange ... magenta)
alpha_order          sort key: your styles A-Z, then Revit's built-in styles A-Z
similarity_order     sort key: color, then weight (thin first), then pattern (Solid first), then name
layout(styles, grouped, spacing)
                     where each line (and each color's header) goes, in the order given: [(kind, payload, offset)]
                     kind 'line' (payload = LineStyle) or 'header' (payload = header text)

Merging:
default_name(style)  '<Color> - <Weight> - <Pattern>', e.g. 'Red - 3 - Solid'
copy_name(name, taken) '<name> Copy', or '<name> Copy 2' ... - not in taken (built-in names lose their < >)
check_name(name, styles, merging)
                     why a merged style can't take this name, or None if it can
curves_by_style(doc) {graphics style id number: [CurveElement]} - every line in the project by its style
merge(doc, keeper, others, new_name)
                     moves the others' lines onto keeper, deletes the others and renames keeper (in a transaction)

Line patterns:
LinePattern          one line pattern: name, segments [(kind 'Dash' / 'Space' / 'Dot', length in feet)], built-in
read_patterns(doc)   Solid plus every line pattern in the project, as LinePattern objects
segments_text(segs)  'Dash 1/8", Space 1/16", Dot' ('Solid' for none)
dash_array(segs)     the pattern as a WPF StrokeDashArray string, to draw a preview line
inches_text(feet)    a length in inches as a fraction, e.g. 1 1/4"

Editing (each inside a transaction; each returns {'moved', 'deleted', 'renamed', 'problems'} like merge):
line_patterns(doc)   [(pattern name, ElementId)] - Solid first, then the project's line patterns A-Z
create_style(doc, name, rgb, weight, pattern_id)
duplicate_style(doc, style, name)   a new style with style's color, weight and pattern
set_look(doc, style, rgb=None, weight=None, pattern_id=None)    None = leave that part as it is
rename_style(doc, style, new_name)
delete_styles(doc, styles, replacement)   lines on them move to replacement first (None: only empty ones go)
"""
import colorsys

COLOR_NAMES = {
    (0, 0, 0): "Black", (255, 255, 255): "White", (255, 0, 0): "Red",
    (0, 255, 0): "Green", (0, 0, 255): "Blue", (255, 255, 0): "Yellow",
    (0, 255, 255): "Cyan", (255, 0, 255): "Magenta", (128, 128, 128): "Gray",
    (192, 192, 192): "Light Gray", (255, 165, 0): "Orange", (0, 128, 0): "Dark Green",
    (128, 0, 0): "Maroon", (0, 0, 128): "Navy", (128, 0, 128): "Purple",
}
SOLID = "Solid"
GRAY_TOLERANCE = 8          # channels this close together count as a gray (no hue)
BAD_CHARS = '\\:{}[]|;<>?`~'   # not allowed in a Revit name


class LineStyle(object):
    """One line style. rgb is (r, g, b); weight an int (1-16); pattern the pattern's name ('Solid' for solid).
    cat_id / gs_id are the ElementId numbers of the subcategory and its projection graphics style (the id a
    detail line's LineStyle takes); lines is how many lines in the project use it."""
    def __init__(self, name, rgb=(0, 0, 0), weight=1, pattern=SOLID, builtin=False, cat_id=None, gs_id=None,
                 lines=0):
        self.name = name
        self.rgb = tuple(int(c) for c in rgb)
        self.weight = int(weight)
        self.pattern = pattern or SOLID
        self.builtin = bool(builtin)
        self.cat_id = cat_id
        self.gs_id = gs_id
        self.lines = int(lines)

    def look(self):
        return (self.rgb, self.weight, self.pattern.lower())

    def __repr__(self):
        return "LineStyle(%r, %r, %r, %r)" % (self.name, self.rgb, self.weight, self.pattern)


# ---------- Names and order ----------
def color_name(rgb):
    rgb = tuple(int(c) for c in rgb)
    return COLOR_NAMES.get(rgb, "RGB %d-%d-%d" % rgb)


def color_sort_key(rgb):
    """Black first, then grays (dark to light) and white, then colors by hue (red, orange, yellow, green, cyan,
    blue, magenta), darker before lighter within a hue."""
    r, g, b = [int(c) for c in rgb]
    if max(r, g, b) - min(r, g, b) <= GRAY_TOLERANCE:
        return (0, 0, r + g + b, (r, g, b))
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return (1, int(round(h * 360)) % 360, int(round(l * 1000)), (r, g, b))


def pattern_sort_key(pattern):
    p = (pattern or SOLID)
    return (0, "") if p.lower() == SOLID.lower() else (1, p.lower())


def _name_key(name):
    return (name or "").strip("<>").lower()


def alpha_order(style):
    """Your styles A-Z, then Revit's built-in ones (<Thin Lines> ...) A-Z."""
    return (1 if style.builtin else 0, _name_key(style.name))


def similarity_order(style):
    """Color, then weight (thin first), then pattern (Solid first), then name."""
    return (color_sort_key(style.rgb), style.weight, pattern_sort_key(style.pattern), _name_key(style.name))


def group_header(rgb):
    return color_name(rgb)


# ---------- Layout ----------
def layout(styles, grouped, spacing):
    """Where each line goes, top to bottom, in the order given, as (kind, payload, offset) - offset is the distance
    down from the first row, in the same units as spacing.
    grouped=False: one line per style, spacing apart.
    grouped=True:  each run of one color starts with a header row, and a blank row separates one color from the
                   next (sort by similarity_order first so each color is one run)."""
    out = []
    row, last = 0, None
    for s in styles:
        if grouped and s.rgb != last:
            if last is not None:
                row += 1                            # blank row between colors
            out.append(("header", group_header(s.rgb), row * spacing))
            row += 1
            last = s.rgb
        out.append(("line", s, row * spacing))
        row += 1
    return out


# ---------- Line patterns ----------
class LinePattern(object):
    def __init__(self, name, segments=(), builtin=False, pattern_id=None):
        self.name = name
        self.segments = list(segments)
        self.builtin = bool(builtin)
        self.pattern_id = pattern_id


def inches_text(feet):
    """A length in inches as a fraction to the nearest 1/256 (e.g. 1 1/4"); 3 decimals when it isn't one."""
    inches = abs(feet) * 12.0
    whole = int(inches)
    rest = inches - whole
    for d in (1, 2, 4, 8, 16, 32, 64, 128, 256):
        n = rest * d
        if abs(n - round(n)) < 1e-6:
            n = int(round(n))
            if n == d:
                whole, n = whole + 1, 0
            if n == 0:
                return u'%d"' % whole
            return (u'%d %d/%d"' % (whole, n, d)) if whole else (u'%d/%d"' % (n, d))
    return u'%.3f"' % inches


def segments_text(segments):
    if not segments:
        return SOLID
    out = []
    for kind, length in segments:
        out.append(kind if kind == "Dot" else u"%s %s" % (kind, inches_text(length)))
    return u", ".join(out)


def dash_array(segments, scale=24.0):
    """A WPF StrokeDashArray (in stroke widths, scale per inch) for the pattern: dashes and dots draw, spaces
    don't. Solid is '1 0'."""
    if not segments:
        return "1 0"
    values = []
    for kind, length in segments:
        size = 0.6 if kind == "Dot" else max(0.6, length * 12.0 * scale)
        draws = kind != "Space"
        if (len(values) % 2 == 0) != draws:         # keep dash / gap alternating
            values.append(0.0)
        values.append(size)
    if len(values) % 2:
        values.append(0.0)
    return " ".join("%g" % round(v, 3) for v in values)


# ---------- Merge names ----------
def default_name(style):
    """'<Color> - <Weight> - <Pattern>', e.g. 'Red - 3 - Solid' or 'RGB 12-34-56 - 1 - Dash'."""
    return u"%s - %d - %s" % (color_name(style.rgb), style.weight, clean_name(style.pattern) or SOLID)


def clean_name(text):
    return u"".join(c for c in (text or u"") if c not in BAD_CHARS).strip()


def copy_name(name, taken):
    """'<name> Copy', then '<name> Copy 2', '<name> Copy 3' ... whichever isn't in taken (case ignored)."""
    base = clean_name(name) or u"Line Style"
    used = set(t.lower() for t in taken)
    cand, i = u"%s Copy" % base, 2
    while cand.lower() in used:
        cand = u"%s Copy %d" % (base, i)
        i += 1
    return cand


def check_name(name, styles, merging):
    """Why a merged style can't be called name (None if it can). styles: every line style in the project;
    merging: the ones being merged (their names are free to reuse, since they go away or are the merged one)."""
    name = (name or u"").strip()
    if not name:
        return "The name can't be blank."
    bad = sorted(set(c for c in name if c in BAD_CHARS))
    if bad:
        return "The name can't contain %s" % " ".join(bad)
    merging_ids = set(id(s) for s in merging)
    for s in styles:
        if id(s) not in merging_ids and s.name.lower() == name.lower():
            return "Another line style is already called '%s'." % s.name
    return None


# ---------- Reading the project (Revit) ----------
def _projection():
    from Autodesk.Revit.DB import GraphicsStyleType
    return GraphicsStyleType.Projection


def _rgb(cat):
    c = cat.LineColor
    try:
        if c is None or not c.IsValid:
            return (0, 0, 0)            # an unset color shows as black
    except Exception:
        return (0, 0, 0)
    return (int(c.Red), int(c.Green), int(c.Blue))


def _weight(cat):
    try:
        w = cat.GetLineWeight(_projection())
        return int(w) if w is not None else 1
    except Exception:
        return 1


def _pattern(doc, cat):
    from Autodesk.Revit.DB import ElementId, LinePatternElement
    try:
        pid = cat.GetLinePatternId(_projection())
    except Exception:
        return SOLID
    if pid is None or pid == ElementId.InvalidElementId:
        return SOLID
    try:
        if pid == LinePatternElement.GetSolidPatternId():
            return SOLID
    except Exception:
        pass
    el = doc.GetElement(pid)
    return (el.Name or SOLID) if el is not None else SOLID


def is_builtin(cat):
    """Revit's own styles: negative ids or names in <angle brackets> (<Thin Lines>, <Hidden> ...)."""
    from ew_common import eid_int
    return eid_int(cat.Id) < 0 or (cat.Name or "").startswith("<")


def _lines_category(doc):
    from Autodesk.Revit.DB import BuiltInCategory
    return doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines)


def _subcategory(doc, cat_id):
    from ew_common import eid_int
    for cat in _lines_category(doc).SubCategories:
        if eid_int(cat.Id) == cat_id:
            return cat
    return None


def read_patterns(doc):
    """Solid (Revit's built-in pattern) plus every line pattern in the project, as LinePattern objects."""
    from ew_common import eid_int
    out = []
    for name, pid in line_patterns(doc):
        segs, builtin = [], (name == SOLID)
        if name != SOLID:
            el = doc.GetElement(pid)
            builtin = eid_int(pid) < 0
            try:
                for seg in el.GetLinePattern().GetSegments():
                    segs.append((str(seg.Type), float(seg.Length)))
            except Exception:
                pass
        out.append(LinePattern(name, segs, builtin, eid_int(pid) if pid is not None else None))
    return out


def curves_by_style(doc):
    """{graphics style id number: [CurveElement]} - every line in the project (model, detail, sketch lines)."""
    from Autodesk.Revit.DB import FilteredElementCollector, CurveElement
    from ew_common import eid_int
    out = {}
    for ce in FilteredElementCollector(doc).OfClass(CurveElement):
        try:
            st = ce.LineStyle
        except Exception:
            continue
        if st is not None:
            out.setdefault(eid_int(st.Id), []).append(ce)
    return out


def read_styles(doc, curves=None):
    """Every line style in the project (the subcategories of Lines) as LineStyle objects, unsorted, each with the
    number of lines using it (curves: a curves_by_style result to count from; read here when not given)."""
    from ew_common import eid_int
    if curves is None:
        curves = curves_by_style(doc)
    out = []
    for cat in _lines_category(doc).SubCategories:
        try:
            gs = cat.GetGraphicsStyle(_projection())
        except Exception:
            gs = None
        gs_id = eid_int(gs.Id) if gs is not None else None
        out.append(LineStyle(cat.Name, _rgb(cat), _weight(cat), _pattern(doc, cat), is_builtin(cat),
                             eid_int(cat.Id), gs_id, len(curves.get(gs_id, ()))))
    return out


# ---------- Editing (Revit) ----------
def _result():
    return {"moved": 0, "deleted": [], "renamed": False, "problems": []}


def _direct(items, fn, label):
    """The default run(items, fn, label): every item at once, inside the caller's transaction."""
    return [fn(item) for item in items]


def _move_lines(curves, src_gs, dst_gs_el, result, owner, run=None):
    """Moves every line on src_gs (id number) onto dst_gs_el. True when none were left behind.
    run(items, fn, label): how the lines are worked through (default: all at once in the caller's transaction;
    Line Audit: 10 per transaction under a progress bar)."""
    from ew_common import eid_int
    lines = curves.pop(src_gs, [])

    def move(ce):
        try:
            ce.LineStyle = dst_gs_el
            return None
        except Exception as ex:
            return str(ex)
    errors = (run or _direct)(lines, move, "moving lines")
    stuck, first_error = [], ""
    for ce, err in zip(lines, errors):
        if err is None:
            curves.setdefault(eid_int(dst_gs_el.Id), []).append(ce)
            result["moved"] += 1
        else:
            stuck.append(ce)
            first_error = first_error or err
    if stuck:
        curves[src_gs] = stuck
        result["problems"].append(u"'%s': %d line(s) couldn't be moved, so the style was kept. %s" %
                                  (owner, len(stuck), first_error))
    return not stuck


def _try_rename(cat, name):
    try:
        cat.Name = name
    except Exception:
        return False
    return cat.Name == name


def line_patterns(doc):
    """[(name, ElementId)]: Solid first, then the project's line patterns A-Z."""
    from Autodesk.Revit.DB import FilteredElementCollector, LinePatternElement, ElementId
    try:
        solid = LinePatternElement.GetSolidPatternId()
    except Exception:
        solid = ElementId.InvalidElementId
    out = [(SOLID, solid)]
    others = [(lp.Name, lp.Id) for lp in FilteredElementCollector(doc).OfClass(LinePatternElement)
              if lp.Name and lp.Name.lower() != SOLID.lower()]
    return out + sorted(others, key=lambda p: p[0].lower())


def _apply(doc, cat, rgb=None, weight=None, pattern_id=None):
    from Autodesk.Revit.DB import Color
    proj = _projection()
    if rgb is not None:
        cat.LineColor = Color(int(rgb[0]), int(rgb[1]), int(rgb[2]))
    if weight is not None:
        cat.SetLineWeight(int(weight), proj)
    if pattern_id is not None:
        cat.SetLinePatternId(pattern_id, proj)


def create_style(doc, name, rgb, weight, pattern_id):
    """A new line style with this look."""
    result = _result()
    cat = doc.Settings.Categories.NewSubcategory(_lines_category(doc), name)
    _apply(doc, cat, rgb, weight, pattern_id)
    return result


def duplicate_style(doc, style, name):
    """A new style called name with style's color, weight and pattern (read from the project, not the table)."""
    from Autodesk.Revit.DB import ElementId
    result = _result()
    src = _subcategory(doc, style.cat_id)
    if src is None:
        result["problems"].append(u"'%s' is no longer in the project." % style.name)
        return result
    proj = _projection()
    try:
        cat = doc.Settings.Categories.NewSubcategory(_lines_category(doc), name)
        cat.LineColor = src.LineColor
        cat.SetLineWeight(src.GetLineWeight(proj), proj)
        pid = src.GetLinePatternId(proj)
        if pid is not None and pid != ElementId.InvalidElementId:
            cat.SetLinePatternId(pid, proj)
    except Exception as ex:
        result["problems"].append(u"Couldn't copy '%s' as '%s': %s" % (style.name, name, ex))
    return result


def set_look(doc, style, rgb=None, weight=None, pattern_id=None):
    """Changes a style's color / weight / pattern (None = leave as it is)."""
    result = _result()
    cat = _subcategory(doc, style.cat_id)
    if cat is None:
        result["problems"].append(u"'%s' is no longer in the project." % style.name)
        return result
    try:
        _apply(doc, cat, rgb, weight, pattern_id)
    except Exception as ex:
        result["problems"].append(u"'%s': %s" % (style.name, ex))
    return result


def rename_style(doc, style, new_name, curves=None, result=None):
    """Renames a style. Where this Revit can't rename one in place, a new style with the new name and the same look
    takes over its lines and the old one is deleted (its id changes)."""
    from Autodesk.Revit.DB import ElementId
    from ew_common import eid_int
    result = result if result is not None else _result()
    cat = _subcategory(doc, style.cat_id)
    if cat is None:
        result["problems"].append(u"'%s' is no longer in the project." % style.name)
        return result
    if style.builtin:
        result["problems"].append(u"'%s' is a Revit built-in style and can't be renamed." % style.name)
        return result
    new_name = (new_name or u"").strip()
    if not new_name or new_name == cat.Name:
        return result
    if _try_rename(cat, new_name):
        result["renamed"] = True
        return result
    proj = _projection()
    try:
        if curves is None:
            curves = curves_by_style(doc)
        new_cat = doc.Settings.Categories.NewSubcategory(_lines_category(doc), new_name)
        new_cat.LineColor = cat.LineColor
        new_cat.SetLineWeight(cat.GetLineWeight(proj), proj)
        pid = cat.GetLinePatternId(proj)
        if pid is not None and pid != ElementId.InvalidElementId:
            new_cat.SetLinePatternId(pid, proj)
        doc.Regenerate()
        old_gs = cat.GetGraphicsStyle(proj)
        if _move_lines(curves, eid_int(old_gs.Id), new_cat.GetGraphicsStyle(proj), result, style.name):
            doc.Delete(cat.Id)
        result["renamed"] = True
    except Exception as ex:
        result["problems"].append(u"Couldn't rename '%s' to '%s': %s" % (style.name, new_name, ex))
    return result


def _move_and_delete(doc, styles, target_gs, curves, result, run=None):
    """Moves each style's lines onto target_gs (None: don't move any), then deletes the styles left empty.
    run: as for _move_lines (the deletes go through it too)."""
    from ew_common import element_id
    run = run or _direct
    empty = []
    for o in styles:
        if o.builtin:
            result["problems"].append(u"'%s' is a Revit built-in style and can't be deleted." % o.name)
            continue
        if o.gs_id is not None and curves.get(o.gs_id):
            if target_gs is None:
                result["problems"].append(u"'%s' still has lines on it, so it was kept." % o.name)
                continue
            if not _move_lines(curves, o.gs_id, target_gs, result, o.name, run):
                continue
        empty.append(o)

    def delete(o):
        try:
            doc.Delete(element_id(o.cat_id))
            result["deleted"].append(o.name)
        except Exception as ex:
            result["problems"].append(u"'%s' couldn't be deleted: %s" % (o.name, ex))
    if empty:
        run(empty, delete, "deleting styles")


def delete_styles(doc, styles, replacement, run=None):
    """Deletes the styles. Their lines move to replacement (a LineStyle) first; with replacement None only styles
    with no lines are deleted. run: as for _move_lines (given, call it outside a transaction)."""
    result = _result()
    target = None
    if replacement is not None:
        cat = _subcategory(doc, replacement.cat_id)
        if cat is None:
            result["problems"].append(u"'%s' is no longer in the project." % replacement.name)
            return result
        target = cat.GetGraphicsStyle(_projection())
    _move_and_delete(doc, styles, target, curves_by_style(doc), result, run)
    return result


def merge(doc, keeper, others, new_name, run=None):
    """Merges the line styles others (LineStyles) into keeper: their lines move onto keeper, then they are
    deleted, and keeper is renamed new_name (None or its own name: not renamed). Built-in styles can be the keeper
    but are never deleted or renamed. run: as for _move_lines (given, call it outside a transaction)."""
    result = _result()
    keep_cat = _subcategory(doc, keeper.cat_id)
    if keep_cat is None:
        result["problems"].append(u"'%s' is no longer in the project." % keeper.name)
        return result
    curves = curves_by_style(doc)
    _move_and_delete(doc, others, keep_cat.GetGraphicsStyle(_projection()), curves, result, run)
    if not keeper.builtin and new_name:
        (run or _direct)([keeper], lambda k: rename_style(doc, k, new_name, curves, result), "renaming style")
    return result
