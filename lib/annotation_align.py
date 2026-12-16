# -*- coding: utf-8 -*-
# annotation_align module - version v1
# Change log (last change first):
#   v1 - Align Annotations v1: new - match text note widths (widest, first picked, or a typed width); - align text notes, tags and generic annotations to each other and space them
#        center to center (a column, a row or a grid), one of them staying put.
"""Aligning and spacing annotations for Align Annotations (QC Tools panel).

Works in the view's own 2D coordinates (x along the view's right, y along its up) on each annotation's extents
without its leader (ew_common.annotation_rects).

Each axis is worked out on its own, from a reference point per annotation: on an axis that is aligned, the aligned
edge (Left / Right, Top / Bottom) or the center; on an axis that isn't, the center. So spacing is center to center,
except where the notes are aligned to an edge on that axis - then the edges are the spacing apart (a grid of
left-aligned columns has its left edges the horizontal spacing apart).

One note stays put (the first picked, or the top-most - left-most for a row); the others line up with it, and
on an axis that is spaced follow it in order (down for vertical, right for horizontal, rows of a grid left to
right then down).

target_width the width to give every text note (widest, first picked, or typed)
set_width    sets a text note's width, kept within what Revit allows
layout       [(dx, dy)] moves for each rect
order_by_position   indexes sorted top to bottom, then left to right (rows of a grid read like text)
move         moves one annotation by a 3D vector, keeping leader ends where they are
"""
LEFT, CENTER, RIGHT = "Left", "Center", "Right"
TOP, MIDDLE, BOTTOM = "Top", "Middle", "Bottom"
HORIZONTAL_ALIGN = (LEFT, CENTER, RIGHT)
VERTICAL_ALIGN = (TOP, MIDDLE, BOTTOM)

NO_SPACING, VERTICAL, HORIZONTAL, GRID = "none", "vertical", "horizontal", "grid"
FIRST_PICKED, TOP_LEFT = "first picked", "top-left"
ROW_TOL = 1e-3      # feet: centers this close in y count as one row when ordering by position


KEEP_WIDTH, WIDEST, FIRST_WIDTH, TYPED_WIDTH = "keep", "widest", "first", "typed"


def target_width(widths, mode, typed=None):
    """The width every text note gets: the widest, the first one's (the first picked text note), or typed; None
    to keep them as they are (or when there are no text notes)."""
    if mode == KEEP_WIDTH or not widths:
        return None
    if mode == WIDEST:
        return max(widths)
    if mode == FIRST_WIDTH:
        return widths[0]
    return typed


def _ref_x(r, align):
    if align == LEFT:
        return r[0]
    if align == RIGHT:
        return r[2]
    return (r[0] + r[2]) / 2.0


def _ref_y(r, align):
    if align == TOP:
        return r[3]
    if align == BOTTOM:
        return r[1]
    return (r[1] + r[3]) / 2.0


def order_by_position(rects):
    """Indexes of rects from the top down, then left to right within a row (centers within ROW_TOL in y)."""
    centers = [((r[0] + r[2]) / 2.0, (r[1] + r[3]) / 2.0) for r in rects]
    return sorted(range(len(rects)), key=lambda i: (-round(centers[i][1] / ROW_TOL), centers[i][0]))


def _anchor_order(rects, align, spacing, anchor):
    """The order the notes are laid out in; its first one stays put. FIRST_PICKED: as given. TOP_LEFT: a row
    (horizontal spacing, or a top / middle / bottom alignment alone) from the left-most; otherwise from the
    top-most, then left to right."""
    n = len(rects)
    if anchor == FIRST_PICKED:
        return list(range(n))
    if spacing == HORIZONTAL or (spacing == NO_SPACING and align in VERTICAL_ALIGN):
        return sorted(range(n), key=lambda i: (rects[i][0], -rects[i][3]))      # by left edge
    return order_by_position(rects)


def layout(rects, align=None, spacing=NO_SPACING, h=0.0, v=0.0, columns=1, anchor=FIRST_PICKED):
    """[(dx, dy)] to move each rect (minx, miny, maxx, maxy), in the order given (the pick order).
    align: LEFT / CENTER / RIGHT / TOP / MIDDLE / BOTTOM or None; spacing: NO_SPACING / VERTICAL / HORIZONTAL /
    GRID; h, v: horizontal / vertical spacing (model feet); columns: for GRID; anchor: FIRST_PICKED (rects[0] stays,
    the rest follow in pick order) or TOP_LEFT (the top-most - left-most for a row - stays, the rest follow in the
    order they sit now). The note that stays doesn't move; the others line up with it."""
    n = len(rects)
    if n == 0:
        return []
    order = _anchor_order(rects, align, spacing, anchor)
    ax = align if align in HORIZONTAL_ALIGN else None
    ay = align if align in VERTICAL_ALIGN else None
    rx = [_ref_x(r, ax) for r in rects]
    ry = [_ref_y(r, ay) for r in rects]
    tx, ty = list(rx), list(ry)
    first = order[0]
    columns = max(1, int(columns or 1))

    # (column, row) of each place in the order
    if spacing == VERTICAL:
        place = [(0, k) for k in range(n)]
    elif spacing == HORIZONTAL:
        place = [(k, 0) for k in range(n)]
    else:
        place = [(k % columns, k // columns) for k in range(n)]

    if spacing in (HORIZONTAL, GRID):
        for k, i in enumerate(order):
            tx[i] = rx[first] + place[k][0] * h
    elif ax is not None:
        tx = [rx[first]] * n

    if spacing in (VERTICAL, GRID):
        for k, i in enumerate(order):
            ty[i] = ry[first] - place[k][1] * v
    elif ay is not None:
        ty = [ry[first]] * n

    return [(tx[i] - rx[i], ty[i] - ry[i]) for i in range(n)]


# ---------- Revit ----------
def is_annotation(el):
    """Text notes, tags (element, room, space, area, keynotes) and generic annotation symbols."""
    from Autodesk.Revit.DB import TextNote, IndependentTag, SpatialElementTag, FamilyInstance, BuiltInCategory
    import ew_common as ec
    if isinstance(el, (TextNote, IndependentTag, SpatialElementTag)):
        return True
    try:
        return isinstance(el, FamilyInstance) and el.Category is not None and \
            ec.eid_int(el.Category.Id) == int(BuiltInCategory.OST_GenericAnnotation)
    except Exception:
        return False


def set_width(note, width):
    """Sets a text note's width (paper feet), kept within Revit's allowed range. The width actually set."""
    lo, hi = 0.0, None
    try:
        lo, hi = note.GetMinimumAllowedWidth(), note.GetMaximumAllowedWidth()
    except Exception:
        pass
    w = max(width, lo)
    if hi is not None:
        w = min(w, hi)
    note.Width = w
    return w


def move(doc, el, vec):
    """Moves an annotation by vec (XYZ). Tags move their head only (leader ends stay on the element); text notes
    keep their leader arrows where they are. Pinned ones are unpinned, moved and pinned again."""
    from Autodesk.Revit.DB import ElementTransformUtils, IndependentTag, TextNote
    pinned = getattr(el, "Pinned", False)
    if pinned:
        el.Pinned = False
    try:
        if isinstance(el, IndependentTag):
            el.TagHeadPosition = el.TagHeadPosition + vec
            return
        ends = []
        if isinstance(el, TextNote):
            try:
                ends = [ld.End for ld in el.GetLeaders()]
            except Exception:
                ends = []
        ElementTransformUtils.MoveElement(doc, el.Id, vec)
        if ends:
            try:
                for ld, end in zip(list(el.GetLeaders()), ends):     # the leaders as they are after the move
                    ld.End = end
            except Exception:
                pass
    finally:
        if pinned:
            el.Pinned = True
