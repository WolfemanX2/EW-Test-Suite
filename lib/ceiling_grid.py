# -*- coding: utf-8 -*-
# ceiling_grid module - version v1
# Change log (last change first):
#   v1 - Ceiling Grid Center v1: new - finds the linked ceiling above / below a device, reads its grid pattern (tile
#        size and angle), locates the grid lines (hatch-line dimensions, or two picked tile corners) and works out
#        the move that puts the device in the center of its tile.
"""Linked ceiling grids: where the tile centers are, and how far a device is from the center of its tile.

The pure math (pattern_axes, TileGrid, grid_from_corners) needs no Revit and is covered by
tests/test_ceiling_grid.py. The Revit side:

linked_ceilings      every ceiling in the loaded links, read lazily (bottom face, grid pattern) - CeilingIndex
CeilingIndex.find    the linked ceiling a host point sits under / on (nearest in height, inside its outline)
read_grid            a ceiling's TileGrid from its hatch lines: dimensions are made to two neighbouring grid lines in
                     the view (in a transaction the caller rolls back) and the midpoint between them is a tile center
"""
import math

TOL = 1.0 / 64.0 / 12.0          # 1/64" in feet: hatch dimension must match the tile size this closely
CENTERED = 1.0 / 256.0 / 12.0    # a device closer than 1/256" to the center counts as already centered
AUTO, PICKED = "auto", "picked"


# ---------- Pure math ----------
def _norm_angle(a):
    """a in (-pi, pi]."""
    while a <= -math.pi:
        a += 2 * math.pi
    while a > math.pi:
        a -= 2 * math.pi
    return a


def pattern_axes(grids):
    """grids: [(angle, offset, segment_count)] of a model fill pattern (radians, feet). The tile it draws:
    (angle0, size_across0, size_across1) - grid 0's lines run at angle0 and are size_across0 apart; the crossing grid's
    lines (at angle0 + 90 deg) are size_across1 apart. Solid (unsegmented) grids are preferred. None when the
    pattern has no two crossing grids (a one-direction or diagonal pattern isn't a ceiling grid)."""
    plain = [g for g in grids if not g[2]] or list(grids)
    for i, (a0, o0, _s0) in enumerate(plain):
        if o0 <= TOL:
            continue
        for a1, o1, _s1 in plain[i + 1:]:
            if o1 <= TOL:
                continue
            if abs(abs(math.sin(a1 - a0)) - 1.0) < 1e-6:            # crossing at 90 deg
                return (a0, abs(o0), abs(o1))
    return None


class TileGrid(object):
    """A ceiling grid in the host's plan: u runs along grid 0's lines, v across them; (cu, cv) is the u / v
    coordinate (measured from the project origin) of one tile center; wu / wv are the tile's size along u / v."""
    def __init__(self, angle, wu, wv, cu=None, cv=None, source=AUTO):
        self.angle = angle
        self.u = (math.cos(angle), math.sin(angle))
        self.v = (-math.sin(angle), math.cos(angle))
        self.wu, self.wv = wu, wv
        self.cu, self.cv = cu, cv
        self.source = source

    @property
    def located(self):
        return self.cu is not None and self.cv is not None

    def coords(self, x, y):
        return (x * self.u[0] + y * self.u[1], x * self.v[0] + y * self.v[1])

    def point(self, a, b):
        return (a * self.u[0] + b * self.v[0], a * self.u[1] + b * self.v[1])

    def center_of_tile(self, x, y):
        """The center of the tile (x, y) is in."""
        a, b = self.coords(x, y)
        ta = self.cu + math.floor((a - self.cu) / self.wu + 0.5) * self.wu
        tb = self.cv + math.floor((b - self.cv) / self.wv + 0.5) * self.wv
        return self.point(ta, tb)

    def move(self, x, y):
        """(dx, dy) that puts (x, y) in the center of its tile."""
        cx, cy = self.center_of_tile(x, y)
        return (cx - x, cy - y)

    def size_text(self, fmt):
        return "%s x %s" % (fmt(min(self.wu, self.wv)), fmt(max(self.wu, self.wv)))


def grid_from_corners(p1, p2, angle, wu, wv):
    """A located TileGrid from two opposite corners (x, y) of one tile. The tile's turn is worked out from the
    diagonal and the tile size; of the turns that fit, the one closest to the pattern's own angle is used.
    Returns (grid, error): error is how far (feet) the picked diagonal is from the tile's real diagonal."""
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    length = math.hypot(dx, dy)
    error = abs(length - math.hypot(wu, wv))
    phi = math.atan2(dy, dx)
    period = math.pi / 2 if abs(wu - wv) < TOL else math.pi        # a square tile looks the same turned 90 deg
    best = None
    for sx in (1, -1):
        for sy in (1, -1):
            theta = phi - math.atan2(sy * wv, sx * wu)
            off = _norm_angle(theta - angle)
            off = off - round(off / period) * period                 # distance to the nearest equivalent turn
            if best is None or abs(off) < abs(best):
                best = off
    grid = TileGrid(angle + best, wu, wv, source=PICKED)
    grid.cu, grid.cv = grid.coords((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
    return grid, error


def host_angle(link_angle, basis_x, basis_y):
    """A link's in-plan angle in host coordinates, for a link transform with these BasisX / BasisY (x, y)."""
    turn = math.atan2(basis_x[1], basis_x[0])
    mirrored = basis_x[0] * basis_y[1] - basis_x[1] * basis_y[0] < 0
    return turn - link_angle if mirrored else turn + link_angle


# ---------- Revit: linked ceilings ----------
class LinkedCeiling(object):
    """One ceiling in a link: its bottom face (link coordinates) and grid pattern, read when first needed."""
    def __init__(self, link, ldoc, tf, ceiling):
        self.link, self.ldoc, self.tf, self.ceiling = link, ldoc, tf, ceiling
        self._read = False
        self.face = None
        self.axes = None            # (angle in host, wu, wv) or None when it has no grid pattern
        self.pattern_name = ""
        self.grid_count = 2         # fill grids in the pattern (how many hatch references to try)
        self.grid = None            # TileGrid once located (or tried: grid.located False)

    @property
    def key(self):
        from ew_common import eid_int
        return (eid_int(self.link.Id), eid_int(self.ceiling.Id))

    @property
    def name(self):
        try:
            ctype = self.ldoc.GetElement(self.ceiling.GetTypeId())
            from ew_common import type_name
            tname = type_name(ctype)
        except Exception:
            tname = "Ceiling"
        return "%s (%s)" % (tname, self.link.Name.split(" : ")[0])

    def read(self):
        if self._read:
            return
        self._read = True
        self.face = _bottom_face(self.ceiling)
        if self.face is None:
            return
        pattern = _grid_pattern(self.ldoc, self.face)
        if pattern is None:
            return
        self.pattern_name, grids = pattern
        self.grid_count = len(grids)
        axes = pattern_axes(grids)
        if axes is None:
            return
        bx, by = self.tf.BasisX, self.tf.BasisY
        self.axes = (host_angle(axes[0], (bx.X, bx.Y), (by.X, by.Y)), axes[2], axes[1])
        # grid 0's lines run along u and sit axes[1] apart across them (along v); grid 1's sit axes[2] apart along u

    def contains(self, host_pt):
        """Height difference (feet) when host_pt lies inside the ceiling's outline in plan, else None."""
        self.read()
        if self.face is None:
            return None
        p = self.tf.Inverse.OfPoint(host_pt)
        try:
            from Autodesk.Revit.DB import XYZ
            hit = self.face.Project(XYZ(p.X, p.Y, self.face.Origin.Z))
        except Exception:
            hit = None
        if hit is None:
            return None
        return abs(p.Z - self.face.Origin.Z)


def _bottom_face(ceiling):
    """The largest downward-facing planar face of the ceiling (with a reference), or None."""
    from Autodesk.Revit.DB import Options, Solid, GeometryInstance, PlanarFace
    opts = Options()
    opts.ComputeReferences = True
    best, area = None, 0.0
    try:
        geo = ceiling.get_Geometry(opts)
    except Exception:
        return None
    if geo is None:
        return None
    todo = list(geo)
    while todo:
        g = todo.pop()
        if isinstance(g, GeometryInstance):
            continue                    # references inside instances can't be dimensioned through the link
        if not isinstance(g, Solid):
            continue
        for f in g.Faces:
            try:
                if isinstance(f, PlanarFace) and f.FaceNormal.Z < -0.99 and f.Reference is not None \
                        and f.Area > area:
                    best, area = f, f.Area
            except Exception:
                pass
    return best


def _grid_pattern(ldoc, face):
    """(pattern name, [(angle, offset, segment count)]) of the model surface pattern on the face's material
    (foreground, then background), or None."""
    from Autodesk.Revit.DB import FillPatternTarget, ElementId
    try:
        mat = ldoc.GetElement(face.MaterialElementId)
    except Exception:
        mat = None
    if mat is None:
        return None
    ids = []
    for attr in ("SurfaceForegroundPatternId", "SurfaceBackgroundPatternId", "SurfacePatternId"):
        try:
            ids.append(getattr(mat, attr))
        except Exception:
            pass
    for pid in ids:
        if pid is None or pid == ElementId.InvalidElementId:
            continue
        fpe = ldoc.GetElement(pid)
        if fpe is None:
            continue
        try:
            fp = fpe.GetFillPattern()
            if fp.IsSolidFill or fp.Target != FillPatternTarget.Model:
                continue
            grids = [(g.Angle, g.Offset, len(list(g.GetSegments()))) for g in fp.GetFillGrids()]
        except Exception:
            continue
        if grids:
            return (fpe.Name, grids)
    return None


class CeilingIndex(object):
    """Every ceiling in the loaded links, found by host point."""
    def __init__(self, doc):
        from Autodesk.Revit.DB import FilteredElementCollector, RevitLinkInstance, BuiltInCategory
        self.ceilings, self.unloaded = [], []
        for li in FilteredElementCollector(doc).OfClass(RevitLinkInstance):
            try:
                ldoc = li.GetLinkDocument()
            except Exception:
                ldoc = None
            if ldoc is None:
                self.unloaded.append(li.Name)
                continue
            tf = li.GetTotalTransform()
            for c in FilteredElementCollector(ldoc).OfCategory(BuiltInCategory.OST_Ceilings) \
                    .WhereElementIsNotElementType():
                self.ceilings.append(LinkedCeiling(li, ldoc, tf, c))

    def find(self, host_pt):
        """The LinkedCeiling host_pt sits under or on (inside its outline in plan, nearest in height), or None."""
        best, best_dz = None, None
        for lc in self.ceilings:
            if not _box_holds(lc, host_pt):
                continue
            dz = lc.contains(host_pt)
            if dz is not None and (best_dz is None or dz < best_dz):
                best, best_dz = lc, dz
        return best


def _box_holds(lc, host_pt):
    """Quick plan check against the ceiling's bounding box (in link coordinates) before projecting on its face."""
    try:
        bb = lc.ceiling.get_BoundingBox(None)
        p = lc.tf.Inverse.OfPoint(host_pt)
        return bb.Min.X - TOL <= p.X <= bb.Max.X + TOL and bb.Min.Y - TOL <= p.Y <= bb.Max.Y + TOL
    except Exception:
        return True


# ---------- Revit: hatch-line dimensions ----------
def _hatch_center(doc, view, base_ref, direction, near, spacing, count):
    """The coordinate along direction (x, y) of a tile center line: a dimension is made in the view between two
    neighbouring hatch lines of the face (stable reference + '/n'), checked against the grid spacing, and its
    midpoint read. None when no pair of hatch references measures the spacing. Must run inside a transaction that
    is rolled back afterwards."""
    from Autodesk.Revit.DB import Reference, ReferenceArray, Line, XYZ
    pairs = []
    for i in range(2 * count + 2):
        pairs.append((i, i + 1))
    try:
        z = view.Origin.Z
    except Exception:
        z = 0.0
    reach = max(spacing * 3.0, 1.0)
    a = XYZ(near[0] - direction[0] * reach, near[1] - direction[1] * reach, z)
    b = XYZ(near[0] + direction[0] * reach, near[1] + direction[1] * reach, z)
    line = Line.CreateBound(a, b)
    for i, j in pairs:
        try:
            refs = ReferenceArray()
            refs.Append(Reference.ParseFromStableRepresentation(doc, "%s/%d" % (base_ref, i)))
            refs.Append(Reference.ParseFromStableRepresentation(doc, "%s/%d" % (base_ref, j)))
            dim = doc.Create.NewDimension(view, line, refs)
            if dim is None:
                continue
            doc.Regenerate()
            value = dim.Value
            if value is None or abs(value - spacing) > TOL:
                continue
            o = dim.Origin
            return o.X * direction[0] + o.Y * direction[1]
        except Exception:
            continue
    return None


def read_grid(doc, view, lc, near):
    """lc's TileGrid located from its hatch lines near the host point near (x, y); grid.located is False when the
    lines couldn't be measured (pick tile corners instead). None when the ceiling has no grid pattern.
    Call inside a transaction and roll it back: the dimensions are only made to be measured."""
    lc.read()
    if lc.axes is None:
        return None
    angle, wu, wv = lc.axes
    grid = TileGrid(angle, wu, wv, source=AUTO)
    try:
        base = lc.face.Reference.CreateLinkReference(lc.link).ConvertToStableRepresentation(doc)
    except Exception:
        return grid
    count = lc.grid_count
    grid.cv = _hatch_center(doc, view, base, grid.v, near, wv, count)     # across grid 0's lines
    if grid.cv is not None:
        grid.cu = _hatch_center(doc, view, base, grid.u, near, wu, count)  # across the crossing grid's lines
    return grid

