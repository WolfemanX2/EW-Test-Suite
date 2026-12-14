# -*- coding: utf-8 -*-
# line_styles module - version v2
# Change log (last change first):
#   v2 - Line Audit v2: merging - default_name / check_name (the merged style's name), curves_by_style (the lines
#        on each style, also counted into LineStyle.lines by read_styles) and merge (moves the lines onto one style,
#        deletes the rest, renames it - by making a new style where Revit can't rename one in place).
#   v1 - Line Audit v1: new - reads the project's line styles (color, weight, pattern, built-in or not), the two
#        placement orders (alphabetical, grouped by similarity: color > weight > pattern) and the layout of an
#        audit list (one line per style, a header and a blank row between color groups).
"""Line styles (the subcategories of Lines) for the Template Cleanup tools. Check here before a cleanup tool reads
line styles itself.

LineStyle            one line style: name, built-in or not, color (r, g, b), weight, pattern name, ids
read_styles(doc)     every line style in the project, as LineStyle objects
color_name(rgb)      a readable color name: Black, Red ... or 'RGB 12-34-56'
color_sort_key(rgb)  colors in a sensible order: black, grays, white, then by hue (red, orange ... magenta)
alpha_order          sort key: your styles A-Z, then Revit's built-in styles A-Z
similarity_order     sort key: color, then weight (thin first), then pattern (Solid first), then name
layout(styles, grouped, spacing)
                     where each line (and each color group's header) goes: [(kind, payload, offset down)]
                     kind 'line' (payload = LineStyle) or 'header' (payload = header text)

Merging:
default_name(style)  '<Color> - <Weight> - <Pattern>', e.g. 'Red - 3 - Solid'
check_name(name, styles, merging)
                     why a merged style can't take this name, or None if it can
curves_by_style(doc) {graphics style id number: [CurveElement]} - every line in the project by its style
merge(doc, keeper, others, new_name)
                     moves the others' lines onto keeper, deletes the others and renames keeper (in a transaction)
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
    """Where each line goes, top to bottom, as (kind, payload, offset) - offset is the distance down from the
    first row, in the same units as spacing.
    grouped=False: one line per style, alphabetical, spacing apart.
    grouped=True:  sorted by color, then weight, then pattern; each color starts with a header row, and a blank
                   row separates one color from the next."""
    out = []
    if not grouped:
        for i, s in enumerate(sorted(styles, key=alpha_order)):
            out.append(("line", s, i * spacing))
        return out
    row, last = 0, None
    for s in sorted(styles, key=similarity_order):
        if s.rgb != last:
            if last is not None:
                row += 1                            # blank row between colors
            out.append(("header", group_header(s.rgb), row * spacing))
            row += 1
            last = s.rgb
        out.append(("line", s, row * spacing))
        row += 1
    return out


# ---------- Merge names ----------
def default_name(style):
    """'<Color> - <Weight> - <Pattern>', e.g. 'Red - 3 - Solid' or 'RGB 12-34-56 - 1 - Dash'."""
    return u"%s - %d - %s" % (color_name(style.rgb), style.weight, clean_name(style.pattern) or SOLID)


def clean_name(text):
    return u"".join(c for c in (text or u"") if c not in BAD_CHARS).strip()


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


# ---------- Merging (Revit) ----------
def _move_lines(curves, src_gs, dst_gs_el, result):
    """Moves every line on src_gs (id number) onto dst_gs_el. True when none were left behind."""
    from ew_common import eid_int
    stuck, first_error = [], ""
    for ce in curves.pop(src_gs, []):
        try:
            ce.LineStyle = dst_gs_el
            curves.setdefault(eid_int(dst_gs_el.Id), []).append(ce)
            result["moved"] += 1
        except Exception as ex:
            stuck.append(ce)
            first_error = first_error or str(ex)
    if stuck:
        curves[src_gs] = stuck
        result["problems"].append(u"%d line(s) couldn't be moved off one style, so it was kept: %s" %
                                  (len(stuck), first_error))
    return not stuck


def _try_rename(cat, name):
    try:
        cat.Name = name
    except Exception:
        return False
    return cat.Name == name


def merge(doc, keeper, others, new_name):
    """Merges the line styles others (LineStyles) into keeper: their lines move onto keeper, then they are
    deleted, and keeper is renamed new_name (None or its own name: not renamed). Built-in styles can be the keeper
    but are never deleted or renamed. Run inside a transaction.
    Returns {'moved': lines moved, 'deleted': [names], 'renamed': True/False, 'problems': [text]}."""
    from Autodesk.Revit.DB import ElementId
    from ew_common import eid_int, element_id
    proj = _projection()
    result = {"moved": 0, "deleted": [], "renamed": False, "problems": []}
    keep_cat = _subcategory(doc, keeper.cat_id)
    if keep_cat is None:
        result["problems"].append(u"'%s' is no longer in the project." % keeper.name)
        return result
    keep_gs = keep_cat.GetGraphicsStyle(proj)
    curves = curves_by_style(doc)

    for o in others:
        if o.builtin:
            result["problems"].append(u"'%s' is a Revit built-in style and can't be deleted." % o.name)
            continue
        if o.gs_id is not None and not _move_lines(curves, o.gs_id, keep_gs, result):
            result["problems"][-1] = u"'%s': %s" % (o.name, result["problems"][-1])
            continue
        try:
            doc.Delete(element_id(o.cat_id))
            result["deleted"].append(o.name)
        except Exception as ex:
            result["problems"].append(u"'%s' couldn't be deleted: %s" % (o.name, ex))

    new_name = (new_name or u"").strip()
    if keeper.builtin or not new_name or new_name == keep_cat.Name:
        return result
    if _try_rename(keep_cat, new_name):
        result["renamed"] = True
        return result
    # This Revit can't rename a line style in place: a new style with the new name and the same look takes over
    # the lines, then the old one is deleted.
    try:
        new_cat = doc.Settings.Categories.NewSubcategory(_lines_category(doc), new_name)
        new_cat.LineColor = keep_cat.LineColor
        new_cat.SetLineWeight(keep_cat.GetLineWeight(proj), proj)
        pid = keep_cat.GetLinePatternId(proj)
        if pid is not None and pid != ElementId.InvalidElementId:
            new_cat.SetLinePatternId(pid, proj)
        doc.Regenerate()
        if _move_lines(curves, eid_int(keep_gs.Id), new_cat.GetGraphicsStyle(proj), result):
            doc.Delete(keep_cat.Id)
        else:
            result["problems"][-1] = u"'%s': %s" % (keeper.name, result["problems"][-1])
        result["renamed"] = True
    except Exception as ex:
        result["problems"].append(u"Couldn't rename '%s' to '%s': %s" % (keeper.name, new_name, ex))
    return result
