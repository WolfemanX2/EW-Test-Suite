# -*- coding: utf-8 -*-
# line_styles module - version v1
# Change log (last change first):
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


class LineStyle(object):
    """One line style. rgb is (r, g, b); weight an int (1-16); pattern the pattern's name ('Solid' for solid).
    cat_id / gs_id are the ElementId numbers of the subcategory and its projection graphics style (the id a
    detail line's LineStyle takes)."""
    def __init__(self, name, rgb=(0, 0, 0), weight=1, pattern=SOLID, builtin=False, cat_id=None, gs_id=None):
        self.name = name
        self.rgb = tuple(int(c) for c in rgb)
        self.weight = int(weight)
        self.pattern = pattern or SOLID
        self.builtin = bool(builtin)
        self.cat_id = cat_id
        self.gs_id = gs_id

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


def read_styles(doc):
    """Every line style in the project (the subcategories of Lines) as LineStyle objects, unsorted."""
    from Autodesk.Revit.DB import BuiltInCategory
    from ew_common import eid_int
    lines = doc.Settings.Categories.get_Item(BuiltInCategory.OST_Lines)
    out = []
    for cat in lines.SubCategories:
        try:
            gs = cat.GetGraphicsStyle(_projection())
        except Exception:
            gs = None
        out.append(LineStyle(cat.Name, _rgb(cat), _weight(cat), _pattern(doc, cat), is_builtin(cat),
                             eid_int(cat.Id), eid_int(gs.Id) if gs is not None else None))
    return out
