# -*- coding: utf-8 -*-
# grid_bubbles module - version v2
# Change log (last change first):
#   v2 - Grid Bubbles v2: grid ends go OUTSIDE the crop region by the distance, or to the annotation crop (less a
#        gap for the bubble); every grid seen in the view is done (v1 shrank the crop by the distance, so grids near
#        the edge were wrongly called outside it); edges come from the crop shapes in the view's own directions
#        rather than the crop box.
#   v1 - Grid Bubbles v1: new - grid bubbles on chosen sides of a view, with the grid ends an offset inside the crop.
"""Grid bubble sides and grid ends for Grid Bubbles (Sheet Tools panel).

Works in the view's own 2D coordinates (x along the view's right, y along its up), so rotated crops and angled grids
work the same way. Each straight grid is clipped to a rectangle - the crop region grown by the distance, or the
annotation crop shrunk by it: where it leaves through an edge decides that end's side (Left / Right / Top / Bottom),
and the bubble shows on that end only when its side was chosen. Curved grids are left alone.

clip_line       where an endless line crosses a rectangle: (t_in, side_in, t_out, side_out) or None
plan_grid       the new ends and the side of each end for one grid, in view coordinates
grow            a rectangle grown (or, with a negative distance, shrunk) on every side
parse_offset    a sheet distance typed by the user (1/2", 3/8, 6mm ...), in feet
adjust          applies it to the grids of a view (inside a transaction); returns a report
"""
LEFT, RIGHT, TOP, BOTTOM = "Left", "Right", "Top", "Bottom"
SIDES = [TOP, BOTTOM, LEFT, RIGHT]

OUTSIDE_CROP = "outside crop"           # ends the distance outside the crop region
ANNOTATION_CROP = "annotation crop"     # ends the distance inside the annotation crop
BUBBLES_ONLY = "bubbles only"           # ends not moved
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
    """For a straight grid from e0 to e1 (view coordinates (x, y)): ((new end 0), side 0, (new end 1), side 1)
    clipped to rect, keeping the grid's direction; None if it doesn't cross rect."""
    d = (e1[0] - e0[0], e1[1] - e0[1])
    if abs(d[0]) < EPS and abs(d[1]) < EPS:
        return None
    hit = clip_line(e0, d, rect)
    if hit is None:
        return None
    t0, s0, t1, s1 = hit
    return ((e0[0] + t0 * d[0], e0[1] + t0 * d[1]), s0, (e0[0] + t1 * d[0], e0[1] + t1 * d[1]), s1)


def grow(rect, distance):
    """rect grown by distance on every side (shrunk when negative), or None if nothing is left."""
    minx, miny, maxx, maxy = rect
    r = (minx - distance, miny - distance, maxx + distance, maxy + distance)
    if r[0] >= r[2] or r[1] >= r[3]:
        return None
    return r


def bounds(points):
    """(minx, miny, maxx, maxy) around [(x, y)], or None."""
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def parse_offset(doc, text):
    """A distance on the sheet in feet: 1/2", 0'-0 1/2", 6mm ..., or a plain number / fraction read as inches.
    0.0 for blank; None if unreadable."""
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
class ViewFrame(object):
    """The view's own 2D coordinates: x along RightDirection, y along UpDirection, depth along ViewDirection."""
    def __init__(self, view):
        self.o, self.r, self.u, self.n = view.Origin, view.RightDirection, view.UpDirection, view.ViewDirection

    def to2d(self, p):
        v = p - self.o
        return (v.DotProduct(self.r), v.DotProduct(self.u), v.DotProduct(self.n))

    def to3d(self, x, y, depth):
        return self.o + self.r.Multiply(x) + self.u.Multiply(y) + self.n.Multiply(depth)


def _loop_points(loops, frame):
    pts = []
    for loop in loops or []:
        for c in loop:
            for i in (0, 1):
                x, y, _ = frame.to2d(c.GetEndPoint(i))
                pts.append((x, y))
    return pts


def crop_bounds(view, frame):
    """The model crop region's rectangle in view coordinates, or None when the crop region is off."""
    if not view.CropBoxActive:
        return None
    try:
        r = bounds(_loop_points(view.GetCropRegionShapeManager().GetCropShape(), frame))
        if r:
            return r
    except Exception:
        pass
    box = view.CropBox                                        # fallback: the crop box's corners
    pts = []
    for x in (box.Min.X, box.Max.X):
        for y in (box.Min.Y, box.Max.Y):
            from Autodesk.Revit.DB import XYZ
            q = frame.to2d(box.Transform.OfPoint(XYZ(x, y, box.Min.Z)))
            pts.append((q[0], q[1]))
    return bounds(pts)


def annotation_bounds(view, frame):
    """The annotation crop's rectangle in view coordinates (its shape, or the crop grown by the annotation crop
    offsets); None when the crop region is off."""
    crop = crop_bounds(view, frame)
    if crop is None:
        return None
    mgr = view.GetCropRegionShapeManager()
    try:
        r = bounds(_loop_points([mgr.GetAnnotationCropShape()], frame))
        if r:
            return r
    except Exception:
        pass
    s = view.Scale                     # the offsets are paper distances
    return (crop[0] - mgr.LeftAnnotationCropOffset * s, crop[1] - mgr.BottomAnnotationCropOffset * s,
            crop[2] + mgr.RightAnnotationCropOffset * s, crop[3] + mgr.TopAnnotationCropOffset * s)


def _straight_curve(grid, view):
    """The grid's single straight curve in view, or (None, reason)."""
    from Autodesk.Revit.DB import DatumExtentType
    if grid.IsCurved:
        return None, "curved"
    curves = list(grid.GetCurvesInView(DatumExtentType.ViewSpecific, view))
    if len(curves) != 1:
        return None, "not a single straight segment"
    return curves[0], None


def adjust(doc, view, sides, mode, distance):
    """Shows grid bubbles on the chosen sides (hidden on the others) for every straight grid seen in view, and moves
    the grid ends: mode OUTSIDE_CROP = distance (sheet feet) outside the crop region, ANNOTATION_CROP = distance
    inside the annotation crop, BUBBLES_ONLY = not moved. Inside a transaction.
    Returns {"done": n, "skipped": [(grid name, reason)]}."""
    from Autodesk.Revit.DB import FilteredElementCollector, Grid, DatumEnds, DatumExtentType, Line
    report = {"done": 0, "skipped": []}
    frame = ViewFrame(view)
    grids = []
    for grid in FilteredElementCollector(doc, view.Id).OfClass(Grid):
        curve, reason = _straight_curve(grid, view)
        if curve is None:
            report["skipped"].append((grid.Name, reason))
        else:
            grids.append((grid, curve, frame.to2d(curve.GetEndPoint(0)), frame.to2d(curve.GetEndPoint(1))))
    if not grids:
        return report

    scaled = (distance or 0.0) * view.Scale
    if mode == ANNOTATION_CROP:
        rect = annotation_bounds(view, frame)
        rect = grow(rect, -scaled) if rect else None
    else:
        rect = crop_bounds(view, frame)
        if rect is not None and mode == OUTSIDE_CROP:
            rect = grow(rect, scaled)
    if rect is None and mode == BUBBLES_ONLY:
        # crop region off: the sides are judged against the rectangle around the grid ends themselves
        rect = grow(bounds([(a[0], a[1]) for _g, _c, a, _b in grids] + [(b[0], b[1]) for _g, _c, _a, b in grids]), 1.0)
    if rect is None:
        report["skipped"].append(("(view)", "its crop region is off" if not view.CropBoxActive
                                  else "the distance is larger than the annotation crop"))
        return report

    ends = (DatumEnds.End0, DatumEnds.End1)
    for grid, curve, a, b in grids:
        name = grid.Name
        try:
            plan = plan_grid((a[0], a[1]), (b[0], b[1]), rect)
            if plan is None:
                report["skipped"].append((name, "doesn't reach the area the ends go to"))
                continue
            p0, s0, p1, s1 = plan
            pinned = grid.Pinned
            if pinned:
                grid.Pinned = False
            try:
                if mode != BUBBLES_ONLY:
                    for end in ends:
                        grid.SetDatumExtentType(end, view, DatumExtentType.ViewSpecific)
                    new = Line.CreateBound(frame.to3d(p0[0], p0[1], a[2]), frame.to3d(p1[0], p1[1], b[2]))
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
