# -*- coding: utf-8 -*-
# grid_bubbles module - version v3
# Change log (last change first):
#   v3 - Grid Bubbles v4: levels seen in the view are done the same way as grids; the distance outside the crop can
#        differ per side (grow takes one distance or one per side); adjust lists every datum's ends, and fit_title /
#        title_layout fit the view title to them (line as wide as the ends, a set distance below the view).
#   v2 - Grid Bubbles v2: grid ends go OUTSIDE the crop region by the distance, or to the annotation crop (less a
#        gap for the bubble); every grid seen in the view is done (v1 shrank the crop by the distance, so grids near
#        the edge were wrongly called outside it); edges come from the crop shapes in the view's own directions
#        rather than the crop box.
#   v1 - Grid Bubbles v1: new - grid bubbles on chosen sides of a view, with the grid ends an offset inside the crop.
"""Grid and level bubble sides and ends for Grid Bubbles (Sheet Tools panel). Levels (sections, elevations) are
handled exactly like grids - both are datums; below, "grid" means either.

Works in the view's own 2D coordinates (x along the view's right, y along its up), so rotated crops and angled grids
work the same way. Each straight grid is clipped to a rectangle - the crop region grown by the distance, or the
annotation crop shrunk by it: where it leaves through an edge decides that end's side (Left / Right / Top / Bottom),
and the bubble shows on that end only when its side was chosen. Curved grids are left alone.

clip_line       where an endless line crosses a rectangle: (t_in, side_in, t_out, side_out) or None
plan_grid       the new ends and the side of each end for one grid, in view coordinates
grow            a rectangle grown (or, with a negative distance, shrunk): one distance, or {side: distance}
title_layout    the view title's offset and line length for the grid ends and a distance below the view
fit_title       applies it to a viewport (inside a transaction)
parse_offset    a sheet distance typed by the user (1/2", 3/8, 6mm ...), in feet
adjust          applies it to the grids of a view (inside a transaction); returns a report
"""
LEFT, RIGHT, TOP, BOTTOM = "Left", "Right", "Top", "Bottom"
SIDES = [TOP, BOTTOM, LEFT, RIGHT]

OUTSIDE_CROP = "outside crop"           # ends the distance outside the crop region
ANNOTATION_CROP = "annotation crop"     # ends the distance inside the annotation crop
BUBBLES_ONLY = "bubbles only"           # ends not moved
NOT_SHOWN = "not shown in the view"     # a datum the view collects but doesn't draw (e.g. levels in a plan): ignored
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
    """rect grown by distance on every side (shrunk when negative) - one number, or {LEFT / RIGHT / TOP / BOTTOM:
    number} with missing sides 0 - or None if nothing is left."""
    if isinstance(distance, dict):
        d = dict((side, float(distance.get(side) or 0.0)) for side in SIDES)
    else:
        d = dict((side, float(distance or 0.0)) for side in SIDES)
    minx, miny, maxx, maxy = rect
    r = (minx - d[LEFT], miny - d[BOTTOM], maxx + d[RIGHT], maxy + d[TOP])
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
    """The grid's (or level's) single straight curve in view, or (None, reason)."""
    from Autodesk.Revit.DB import DatumExtentType
    if getattr(grid, "IsCurved", False):
        return None, "curved"
    curves = list(grid.GetCurvesInView(DatumExtentType.ViewSpecific, view))
    if not curves:
        return None, NOT_SHOWN
    if len(curves) != 1:
        return None, "not a single straight segment"
    return curves[0], None


def scale_distances(distance, scale):
    """Sheet distance(s) - one number or {side: number} - times the view scale, as {side: model feet}."""
    if isinstance(distance, dict):
        return dict((side, float(distance.get(side) or 0.0) * scale) for side in SIDES)
    return dict((side, float(distance or 0.0) * scale) for side in SIDES)


def adjust(doc, view, sides, mode, distance):
    """Shows bubbles on the chosen sides (hidden on the others) for every straight grid and level seen in view, and
    moves their ends: mode OUTSIDE_CROP = distance (sheet feet; one number or {side: number}) outside the crop
    region, ANNOTATION_CROP = at the annotation crop, BUBBLES_ONLY = not moved. Inside a transaction.
    Returns {"grids": n, "levels": n, "skipped": [(name, reason)], "ends": [model XYZ of every datum end done]}."""
    from Autodesk.Revit.DB import FilteredElementCollector, Grid, Level, DatumEnds, DatumExtentType, Line
    report = {"grids": 0, "levels": 0, "skipped": [], "ends": []}
    frame = ViewFrame(view)
    grids = []
    for cls in (Grid, Level):
        for grid in FilteredElementCollector(doc, view.Id).OfClass(cls):
            try:
                curve, reason = _straight_curve(grid, view)
            except Exception as ex:
                curve, reason = None, str(ex)
            if curve is None:
                if reason != NOT_SHOWN:
                    report["skipped"].append((grid.Name, reason))
            else:
                grids.append((grid, curve, frame.to2d(curve.GetEndPoint(0)), frame.to2d(curve.GetEndPoint(1))))
    if not grids:
        return report

    scaled = scale_distances(distance, view.Scale)
    if mode == ANNOTATION_CROP:
        rect = annotation_bounds(view, frame)
    else:
        rect = crop_bounds(view, frame)
        if rect is not None and mode == OUTSIDE_CROP:
            rect = grow(rect, scaled)
    if rect is None and mode == BUBBLES_ONLY:
        # crop region off: the sides are judged against the rectangle around the grid ends themselves
        rect = grow(bounds([(a[0], a[1]) for _g, _c, a, _b in grids] + [(b[0], b[1]) for _g, _c, _a, b in grids]), 1.0)
    if rect is None:
        report["skipped"].append(("(view)", "its crop region is off" if not view.CropBoxActive
                                  else "the crop region couldn't be read"))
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
                if mode == BUBBLES_ONLY:
                    report["ends"].extend([curve.GetEndPoint(0), curve.GetEndPoint(1)])
                else:
                    for end in ends:
                        grid.SetDatumExtentType(end, view, DatumExtentType.ViewSpecific)
                    new = Line.CreateBound(frame.to3d(p0[0], p0[1], a[2]), frame.to3d(p1[0], p1[1], b[2]))
                    if not grid.IsCurveValidInView(DatumExtentType.ViewSpecific, view, new):
                        raise ValueError("Revit won't take the new grid ends")
                    grid.SetCurveInView(DatumExtentType.ViewSpecific, view, new)
                    report["ends"].extend([new.GetEndPoint(0), new.GetEndPoint(1)])
                for end, side in zip(ends, (s0, s1)):
                    if side in sides:
                        grid.ShowBubbleInView(end, view)
                    else:
                        grid.HideBubbleInView(end, view)
            finally:
                if pinned:
                    grid.Pinned = True
            report["levels" if isinstance(grid, Level) else "grids"] += 1
        except Exception as ex:
            report["skipped"].append((name, str(ex)))
    return report


# ---------- View title ----------
def title_layout(box_min, xs, offset, length, match_width, gap):
    """The view title's (offset x, offset y, line length) on the sheet. box_min: (x, y) of the viewport box's bottom
    left; xs: sheet x of the grid / level ends; offset, length: the title's current LabelOffset (x, y) and line
    length. match_width: the line runs from the leftmost end to the rightmost; gap: the title sits that far below
    the bottom of the viewport box (None = keep its height)."""
    ox, oy = offset
    if match_width and xs:
        ox, length = min(xs) - box_min[0], max(xs) - min(xs)
    if gap is not None:
        oy = -gap
    return ox, oy, length


def fit_title(doc, vp, view, ends, match_width, gap):
    """Fits vp's title (inside a transaction, after a regenerate): None if done, otherwise the reason it couldn't."""
    from Autodesk.Revit.DB import XYZ
    import sheet_positions as sp
    try:
        box = vp.GetBoxOutline()
        offset = vp.LabelOffset                                 # Revit 2022+
        xs = [sp.model_to_sheet(vp, view, p).X for p in ends] if match_width else []
        if match_width and not xs:
            return "no grid or level ends to match"
        ox, oy, length = title_layout((box.MinimumPoint.X, box.MinimumPoint.Y), xs, (offset.X, offset.Y),
                                      vp.LabelLineLength, match_width, gap)
        vp.LabelOffset = XYZ(ox, oy, offset.Z)
        if match_width:
            vp.LabelLineLength = length
    except Exception as ex:
        return str(ex)
    return None
