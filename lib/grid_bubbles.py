# -*- coding: utf-8 -*-
# grid_bubbles module - version v1
# Change log (last change first):
#   v1 - Grid Bubbles v1: new - grid bubbles on chosen sides of a view, with the grid ends an offset inside the crop.
"""Grid bubble sides and grid ends inside a view's crop region, for Grid Bubbles (Sheet Tools panel).

Works in the crop region's own 2D coordinates (x to the right of the view, y up), so rotated crops and angled
grids work the same way. Each straight grid is clipped to the crop rectangle, pulled in by the offset: where it
leaves through an edge decides that end's side (Left / Right / Top / Bottom), and the bubble shows on that end
only when its side was chosen. Curved grids are left alone.

clip_line       where an endless line crosses a rectangle: (t_in, side_in, t_out, side_out) or None
plan_grid       the new ends and the side of each end for one grid, in crop coordinates
parse_offset    a sheet distance typed by the user (1/2", 3/8, 6mm ...), in feet
adjust          applies it to the grids of a view (inside a transaction); returns a report
"""
LEFT, RIGHT, TOP, BOTTOM = "Left", "Right", "Top", "Bottom"
SIDES = [TOP, BOTTOM, LEFT, RIGHT]
EPS = 1e-9


def clip_line(p, d, rect):
    """Where the endless line p + t*d crosses rect (minx, miny, maxx, maxy): (t_in, side_in, t_out, side_out),
    t_in < t_out, sides as LEFT / RIGHT / TOP / BOTTOM; None if it misses the rectangle."""
    minx, miny, maxx, maxy = rect
    t_in, side_in, t_out, side_out = float("-inf"), None, float("inf"), None
    for pc, dc, lo, hi, lo_side, hi_side in ((p[0], d[0], minx, maxx, LEFT, RIGHT),
                                              (p[1], d[1], miny, maxy, BOTTOM, TOP)):
        if abs(dc) < EPS:
            if pc < lo - EPS or pc > hi + EPS:
                return None
            continue
        ta, tb = (lo - pc) / dc, (hi - pc) / dc
        a_side, b_side = lo_side, hi_side
        if ta > tb:
            ta, tb, a_side, b_side = tb, ta, b_side, a_side
        if ta > t_in:
            t_in, side_in = ta, a_side
        if tb < t_out:
            t_out, side_out = tb, b_side
    if side_in is None or side_out is None or t_in >= t_out - EPS:
        return None
    return t_in, side_in, t_out, side_out


def plan_grid(e0, e1, rect):
    """For a straight grid from e0 to e1 (crop coordinates (x, y)): ((new end 0), side 0, (new end 1), side 1)
    clipped to rect, keeping the grid's direction; None if it doesn't cross rect."""
    d = (e1[0] - e0[0], e1[1] - e0[1])
    if abs(d[0]) < EPS and abs(d[1]) < EPS:
        return None
    hit = clip_line(e0, d, rect)
    if hit is None:
        return None
    t0, s0, t1, s1 = hit
    return ((e0[0] + t0 * d[0], e0[1] + t0 * d[1]), s0, (e0[0] + t1 * d[0], e0[1] + t1 * d[1]), s1)


def inset(rect, offset):
    """rect pulled in by offset on every side, or None if nothing is left."""
    minx, miny, maxx, maxy = rect
    r = (minx + offset, miny + offset, maxx - offset, maxy - offset)
    if r[0] >= r[2] or r[1] >= r[3]:
        return None
    return r


def parse_offset(doc, text):
    """A distance on the sheet in feet: 1/2", 0'-0 1/2", 6mm ..., or a plain number / fraction read as inches.
    0.0 for blank (meaning: don't move the grid ends - the caller checks for blank first); None if unreadable."""
    text = (text or "").strip()
    if not text:
        return 0.0
    plain = text.replace(" ", "")
    try:
        if "/" in plain and plain.replace("/", "").replace(".", "").isdigit():
            num, den = plain.split("/")
            return float(num) / float(den) / 12.0
        return float(plain) / 12.0
    except Exception:
        pass
    import ew_common as ec
    return ec.parse_length(doc, text)


# ---------- Revit ----------
def crop_rect(view):
    """(transform, (minx, miny, maxx, maxy)) of the view's crop box in its own coordinates; None if the crop
    region is off."""
    if not view.CropBoxActive:
        return None
    box = view.CropBox
    return box.Transform, (box.Min.X, box.Min.Y, box.Max.X, box.Max.Y)


def adjust(doc, view, sides, offset):
    """Shows grid bubbles on the chosen sides (hidden on the others) for every straight grid in view, and when
    offset (sheet feet) is not None moves the grid ends to that distance inside the crop region.
    Inside a transaction. Returns {"done": n, "skipped": [(grid name, reason)]}."""
    from Autodesk.Revit.DB import FilteredElementCollector, Grid, DatumEnds, DatumExtentType, Line, XYZ
    report = {"done": 0, "skipped": []}
    crop = crop_rect(view)
    if crop is None:
        report["skipped"].append(("(view)", "its crop region is off"))
        return report
    tf, rect = crop
    if offset is not None:
        rect = inset(rect, offset * view.Scale)
        if rect is None:
            report["skipped"].append(("(view)", "the offset is larger than half the view"))
            return report
    inv = tf.Inverse
    ends = (DatumEnds.End0, DatumEnds.End1)

    for grid in FilteredElementCollector(doc, view.Id).OfClass(Grid):
        name = grid.Name
        try:
            if grid.IsCurved:
                report["skipped"].append((name, "curved"))
                continue
            curves = list(grid.GetCurvesInView(DatumExtentType.ViewSpecific, view))
            if len(curves) != 1:
                report["skipped"].append((name, "not a single straight segment"))
                continue
            a = inv.OfPoint(curves[0].GetEndPoint(0))
            b = inv.OfPoint(curves[0].GetEndPoint(1))
            plan = plan_grid((a.X, a.Y), (b.X, b.Y), rect)
            if plan is None:
                report["skipped"].append((name, "outside the crop region"))
                continue
            p0, s0, p1, s1 = plan
            pinned = grid.Pinned
            if pinned:
                grid.Pinned = False
            try:
                if offset is not None:
                    for end in ends:
                        grid.SetDatumExtentType(end, view, DatumExtentType.ViewSpecific)
                    new = Line.CreateBound(tf.OfPoint(XYZ(p0[0], p0[1], a.Z)), tf.OfPoint(XYZ(p1[0], p1[1], b.Z)))
                    if not grid.IsCurveValidInView(DatumExtentType.ViewSpecific, view, new):
                        raise ValueError("Revit won't take the new grid ends")
                    grid.SetCurveInView(DatumExtentType.ViewSpecific, view, new)
                for end, side in zip(ends, (s0, s1)):
                    if side in sides:
                        grid.ShowBubbleInView(end, view)
                    else:
                        grid.HideBubbleInView(end, view)
            finally:
                if pinned:
                    grid.Pinned = True
            report["done"] += 1
        except Exception as ex:
            report["skipped"].append((name, str(ex)))
    return report
