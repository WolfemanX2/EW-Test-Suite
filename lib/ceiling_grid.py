# -*- coding: utf-8 -*-
# ceiling_grid module - version v3
# Change log (last change first):
#   v3 - Ceiling Grid Center v3: automatic mode measures around each device - GridReader dimensions the grid lines
#        on both sides of the device along each direction and centers between the two that bound a tile
#        (center_between; in a band it uses the tile beside it); measured lines build up per ceiling and, once
#        they fit the pattern one way only, the rest of that ceiling's devices use the pattern without measuring.
#        Hatch references are tried in two forms (host link reference + '/n', and the link's own + '/n'); pairs
#        that measured something are tried first next time. read_grid / _hatch_lines replaced.
#   v2 - Ceiling Grid Center v2: grouped / irregular grids - each line direction of the pattern is read as a repeating
#        line profile (every grid of that direction, its origin and spacing), so tiles grouped with narrow bands
#        between them (e.g. four 2'x2' tiles in a 4'-0" square, 2" band around it, repeating every 4'-2") center on
#        their own tile, not on the gaps; bands are gaps under a third of the widest gap. Hatch lines are measured
#        and matched to the profile; picked corners are now the corners of one tile group (a tile on plain grids).
#        Painted ceiling faces use the paint material. A ceiling whose pattern can't be used says why (problem).
#   v1 - Ceiling Grid Center v1: new - finds the linked ceiling above / below a device, reads its grid pattern (tile
#        size and angle), locates the grid lines (hatch-line dimensions, or two picked tile corners) and works out
#        the move that puts the device in the center of its tile.
"""Linked ceiling grids: where the tile centers are, and how far a device is from the center of its tile.

A ceiling pattern is read as two crossing line directions. Along each direction's normal the lines form a Profile:
the repeat length and the line positions in one repeat. Gaps between neighbouring lines are tiles, except narrow
ones (bands) - a run of tiles between bands is a group. Plain grids: one line per repeat, every tile its own group.

The pure math (pattern_profiles, Profile, TileGrid, grid_from_corners, solve_phase) needs no Revit and is covered by
tests/test_ceiling_grid.py. The Revit side:

CeilingIndex         every ceiling in the loaded links, read lazily (bottom face, grid pattern); find(point) is the
                     linked ceiling a host point sits under / on (inside its outline, nearest in height)
GridReader           measures the grid lines around each device with dimensions between hatch lines in the view (in a
                     transaction the caller rolls back) and returns the center of the device's tile
"""
import math

TOL = 1.0 / 64.0 / 12.0          # 1/64" in feet: pattern lines / repeats closer than this are the same
MATCH = 1.0 / 32.0 / 12.0        # 1/32": a measured hatch line must sit this close to a pattern line
CENTERED = 1.0 / 256.0 / 12.0    # a device closer than 1/256" to the center counts as already centered
BAND_RATIO = 1.0 / 3.0           # a gap under a third of the widest gap is a band between tile groups, not a tile
AUTO, PICKED = "auto", "picked"


def _norm_angle(a):
    """a in (-pi, pi]."""
    while a <= -math.pi:
        a += 2 * math.pi
    while a > math.pi:
        a -= 2 * math.pi
    return a


def _wrap(x, period):
    """x in [0, period)."""
    x = x % period
    return 0.0 if period - x < TOL else x


def _mod_dist(x, period):
    """How far x is from the nearest multiple of period."""
    x = x % period
    return min(x, period - x)


# ---------- Pure math: pattern profiles ----------
class Profile(object):
    """The lines of one pattern direction, measured across them: period (repeat length) and the line positions in
    one repeat (0 <= x < period). tiles: [(center, width)] of the gaps that are tiles; groups: [(center, width)] of
    the runs of tiles between bands (each tile is a group when there are no bands)."""
    def __init__(self, period, lines):
        self.period = period
        pts = sorted(_wrap(x, period) for x in lines)
        self.lines = []
        for x in pts:
            if not self.lines or x - self.lines[-1] > TOL:
                self.lines.append(x)
        if len(self.lines) > 1 and period - self.lines[-1] + self.lines[0] <= TOL:
            self.lines.pop()
        n = len(self.lines)
        gaps = [(self.lines[i], (self.lines[(i + 1) % n] + (period if i == n - 1 else 0.0)) - self.lines[i])
                for i in range(n)]
        widest = max(w for _s, w in gaps)
        bands = [w < widest * BAND_RATIO for _s, w in gaps]
        self.tiles = [(_wrap(s + w / 2.0, period), w) for (s, w), band in zip(gaps, bands) if not band]
        self.groups = []
        if not any(bands):
            self.groups = list(self.tiles)
        else:
            first = bands.index(True)
            start, width = None, 0.0
            for k in range(1, n + 1):                    # walk once round, starting after a band
                idx = (first + k) % n
                s, w = gaps[idx]
                if bands[idx]:
                    if start is not None:
                        self.groups.append((_wrap(start + width / 2.0, period), width))
                    start, width = None, 0.0
                else:
                    if start is None:
                        start = s
                    width += w

    def mirrored(self):
        return Profile(self.period, [-x for x in self.lines])

    @property
    def tile_width(self):
        return max(w for _c, w in self.tiles)

    @property
    def group_width(self):
        return max(w for _c, w in self.groups)

    @property
    def grouped(self):
        return len(self.groups) != len(self.tiles)

    def nearest(self, phase, a, centers=None):
        """The tile center (model coordinate) nearest a, with the profile placed at phase."""
        best = None
        for c, _w in (centers or self.tiles):
            k = math.floor((a - phase - c) / self.period + 0.5)
            t = phase + c + k * self.period
            if best is None or abs(t - a) < abs(best - a):
                best = t
        return best

    def same_as(self, other):
        return abs(self.period - other.period) < TOL and len(self.lines) == len(other.lines) and \
            all(abs(a - b) < TOL for a, b in zip(self.lines, other.lines))


def common_period(spacings, most=12):
    """The shortest length every spacing repeats into (up to most x the largest), or None."""
    base = max(spacings)
    for m in range(1, most + 1):
        p = base * m
        if all(_mod_dist(p, s) < TOL * m for s in spacings):
            return p
    return None


def pattern_profiles(grids):
    """grids: [(angle, origin_u, origin_v, offset, segment_count)] of a model fill pattern (radians, feet).
    Returns ((angle0, across0, across1), None): angle0 is the direction of one family of lines, across0 the Profile
    of those lines measured across them, across1 the Profile of the crossing lines (at angle0 + 90 deg). Or
    (None, reason) when the pattern isn't a ceiling grid."""
    dirs = []                                   # [(angle, [grid])] grouped by direction (angle mod 180)
    for g in grids:
        if abs(g[3]) <= TOL:
            continue
        for d in dirs:
            if abs(math.sin(g[0] - d[0])) < 1e-6:
                d[1].append(g)
                break
        else:
            dirs.append((g[0], [g]))
    if not dirs:
        return None, "it has no lines"
    for i, (a0, g0) in enumerate(dirs):
        for a1, g1 in dirs[i + 1:]:
            if abs(abs(math.sin(a1 - a0)) - 1.0) < 1e-6:
                p0, why0 = _profile(a0, g0)
                p1, why1 = _profile(a0 + math.pi / 2, g1)
                if p0 is None or p1 is None:
                    return None, why0 or why1
                return (a0, p0, p1), None
    return None, "its lines don't cross at 90 degrees (%s)" % ", ".join(
        "%g deg" % round(math.degrees(a) % 180, 2) for a, _g in dirs)


def _profile(angle, grids):
    """The Profile of grids that run at angle, measured along their normal; (profile, None) or (None, reason)."""
    nx, ny = -math.sin(angle), math.cos(angle)
    spacings = [abs(g[3]) for g in grids]
    period = common_period(spacings)
    if period is None:
        return None, "its %g deg lines don't repeat evenly" % round(math.degrees(angle) % 180, 2)
    lines = []
    for g in grids:
        # a grid's lines run along its own angle (this direction or reversed - the same lines either way)
        d = g[1] * nx + g[2] * ny
        s = abs(g[3])
        x = _wrap(d, s)
        while x < period - TOL:
            lines.append(x)
            x += s
    return Profile(period, lines), None


def center_between(a, lines, profile):
    """The tile center for coordinate a from measured line positions alone: the middle of the two lines either side of
    a when they are a tile apart; when a is in a band (lines closer than a tile), the middle of the tile on the
    nearer side, if its far line was measured too. None when the measured lines don't bound a tile."""
    xs = []
    for x in sorted(lines):
        if not xs or x - xs[-1] > MATCH:
            xs.append(x)
    widths = [w for _c, w in profile.tiles]

    def is_tile(gap):
        return any(abs(gap - w) < 2 * MATCH for w in widths)

    left = [x for x in xs if x <= a + TOL]
    right = [x for x in xs if x > a + TOL]
    if not left or not right:
        return None
    lo, hi = left[-1], right[0]
    if is_tile(hi - lo):
        return (lo + hi) / 2.0
    if hi - lo >= min(widths) - 2 * MATCH:
        return None                         # a gap that's neither a tile nor a band: lines missing in between
    options = []
    if len(left) > 1 and is_tile(lo - left[-2]):
        options.append((lo + left[-2]) / 2.0)
    if len(right) > 1 and is_tile(right[1] - hi):
        options.append((hi + right[1]) / 2.0)
    if not options:
        return None
    return min(options, key=lambda c: abs(c - a))


def solve_phase(profile, measured):
    """The phase (model coordinate of the profile's 0) that puts every measured line position on a pattern line,
    or None when the measurements fit no phase or more than one."""
    p = profile.period
    cands = []
    for x in measured:
        for l in profile.lines:
            s = _wrap(x - l, p)
            if not any(_mod_dist(s - c, p) < MATCH for c in cands):
                cands.append(s)
    good = [s for s in cands
            if all(any(_mod_dist(x - s - l, p) < MATCH for l in profile.lines) for x in measured)]
    return good[0] if len(good) == 1 else None


class TileGrid(object):
    """A ceiling grid in the host's plan: u runs along the first line family, v across it. pu / pv are the Profiles
    along u / v; su / sv their phases (where the profile's 0 sits), None until located."""
    def __init__(self, angle, pu, pv, su=None, sv=None, source=AUTO):
        self.angle = angle
        self.u = (math.cos(angle), math.sin(angle))
        self.v = (-math.sin(angle), math.cos(angle))
        self.pu, self.pv = pu, pv
        self.su, self.sv = su, sv
        self.source = source

    @property
    def located(self):
        return self.su is not None and self.sv is not None

    def coords(self, x, y):
        return (x * self.u[0] + y * self.u[1], x * self.v[0] + y * self.v[1])

    def point(self, a, b):
        return (a * self.u[0] + b * self.v[0], a * self.u[1] + b * self.v[1])

    def center_of_tile(self, x, y):
        """The center of the tile (x, y) is in (the nearest tile center; bands between groups aren't tiles)."""
        a, b = self.coords(x, y)
        return self.point(self.pu.nearest(self.su, a), self.pv.nearest(self.sv, b))

    def move(self, x, y):
        """(dx, dy) that puts (x, y) in the center of its tile."""
        cx, cy = self.center_of_tile(x, y)
        return (cx - x, cy - y)

    @property
    def grouped(self):
        return self.pu.grouped or self.pv.grouped

    def describe(self, fmt):
        """e.g. '2'-0" x 2'-0" tiles' or '2'-0" x 2'-0" tiles in 4'-0" x 4'-0" groups'."""
        text = "%s x %s tiles" % (fmt(self.pu.tile_width), fmt(self.pv.tile_width))
        if self.grouped:
            text += " in %s x %s groups" % (fmt(self.pu.group_width), fmt(self.pv.group_width))
        return text


def grid_from_corners(p1, p2, angle, pu, pv):
    """A located TileGrid from two opposite corners (x, y) of one tile group (one tile on a plain grid). The turn is
    worked out from the diagonal and the group size; of the turns that fit, the one closest to the pattern's own
    angle is used. Returns (grid, error): error is how far (feet) the picked diagonal is from the group's diagonal."""
    wu, wv = pu.group_width, pv.group_width
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    error = abs(math.hypot(dx, dy) - math.hypot(wu, wv))
    phi = math.atan2(dy, dx)
    period = math.pi / 2 if abs(wu - wv) < TOL else math.pi        # a square group looks the same turned 90 deg
    best = None
    for sx in (1, -1):
        for sy in (1, -1):
            off = _norm_angle(phi - math.atan2(sy * wv, sx * wu) - angle)
            off = off - round(off / period) * period
            if best is None or abs(off) < abs(best):
                best = off
    grid = TileGrid(angle + best, pu, pv, source=PICKED)
    a, b = grid.coords((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
    gu = [c for c, w in pu.groups if abs(w - wu) < TOL][0]
    gv = [c for c, w in pv.groups if abs(w - wv) < TOL][0]
    grid.su, grid.sv = a - gu, b - gv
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
        self.axes = None            # (angle in host, profile along u, profile along v); None when not usable
        self.problem = ""           # why axes is None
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
            self.problem = "no downward-facing flat face found on the ceiling"
            return
        pattern, why = _grid_pattern(self.ldoc, self.ceiling, self.face)
        if pattern is None:
            self.problem = why
            return
        self.pattern_name, grids = pattern
        self.grid_count = len(grids)
        found, why = pattern_profiles(grids)
        if found is None:
            self.problem = "pattern '%s': %s" % (self.pattern_name, why)
            return
        a0, across0, across1 = found
        bx, by = self.tf.BasisX, self.tf.BasisY
        # u runs along the first line family: the crossing lines are spaced along u, the first family along v
        self.axes = (host_angle(a0, (bx.X, bx.Y), (by.X, by.Y)), across1, across0)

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
    from Autodesk.Revit.DB import Options, Solid, PlanarFace
    opts = Options()
    opts.ComputeReferences = True
    best, area = None, 0.0
    try:
        geo = ceiling.get_Geometry(opts)
    except Exception:
        return None
    if geo is None:
        return None
    for g in geo:
        if not isinstance(g, Solid):
            continue                    # references inside instances can't be dimensioned through the link
        for f in g.Faces:
            try:
                if isinstance(f, PlanarFace) and f.FaceNormal.Z < -0.99 and f.Reference is not None \
                        and f.Area > area:
                    best, area = f, f.Area
            except Exception:
                pass
    return best


def _grid_pattern(ldoc, ceiling, face):
    """((pattern name, [(angle, origin_u, origin_v, offset, segment count)]), None) for the model surface pattern on
    the face's material (painted material first; foreground, then background), or (None, reason)."""
    from Autodesk.Revit.DB import FillPatternTarget, ElementId
    mat_id = face.MaterialElementId
    try:
        if ldoc.IsPainted(ceiling.Id, face):
            mat_id = ldoc.GetPaintedMaterial(ceiling.Id, face)
    except Exception:
        pass
    mat = ldoc.GetElement(mat_id) if mat_id is not None and mat_id != ElementId.InvalidElementId else None
    if mat is None:
        return None, "its bottom face has no material"
    ids = []
    for attr in ("SurfaceForegroundPatternId", "SurfaceBackgroundPatternId", "SurfacePatternId"):
        try:
            pid = getattr(mat, attr)
            if pid is not None and pid != ElementId.InvalidElementId and pid not in ids:
                ids.append(pid)
        except Exception:
            pass
    notes = []
    for pid in ids:
        fpe = ldoc.GetElement(pid)
        if fpe is None:
            continue
        try:
            fp = fpe.GetFillPattern()
            if fp.IsSolidFill:
                notes.append("'%s' is a solid fill" % fpe.Name)
                continue
            if fp.Target != FillPatternTarget.Model:
                notes.append("'%s' is a drafting pattern (needs a model pattern)" % fpe.Name)
                continue
            grids = [(g.Angle, g.Origin.U, g.Origin.V, g.Offset, len(list(g.GetSegments())))
                     for g in fp.GetFillGrids()]
        except Exception as ex:
            notes.append("'%s' couldn't be read (%s)" % (fpe.Name, ex))
            continue
        if grids:
            return (fpe.Name, grids), None
    if notes:
        return None, "material '%s': %s" % (mat.Name, "; ".join(notes))
    return None, "material '%s' has no surface pattern" % mat.Name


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
MAX_PAIRS = 150


def _hatch_ref_sets(doc, lc, n):
    """Candidate hatch-line references of the ceiling's bottom face, in each form worth trying: [{index: Reference}].
    A hatch line's reference is the face's stable reference + '/n'."""
    from Autodesk.Revit.DB import Reference
    sets = []
    try:
        base = lc.face.Reference.CreateLinkReference(lc.link).ConvertToStableRepresentation(doc)
        refs = {}
        for i in range(n):
            try:
                refs[i] = Reference.ParseFromStableRepresentation(doc, "%s/%d" % (base, i))
            except Exception:
                pass
        if refs:
            sets.append(refs)
    except Exception:
        pass
    try:
        base = lc.face.Reference.ConvertToStableRepresentation(lc.ldoc)
        refs = {}
        for i in range(n):
            try:
                r = Reference.ParseFromStableRepresentation(lc.ldoc, "%s/%d" % (base, i))
                refs[i] = r.CreateLinkReference(lc.link)
            except Exception:
                pass
        if refs:
            sets.append(refs)
    except Exception:
        pass
    return sets


def _locate(profile, measured):
    """(phase, profile) - the profile or its mirror image, whichever the measured lines fit; (None, profile)."""
    if len(measured) < 2:
        return None, profile
    options = [profile]
    mirror = profile.mirrored()
    if not mirror.same_as(profile):
        options.append(mirror)
    fits = [(solve_phase(p, measured), p) for p in options]
    fits = [(s, p) for s, p in fits if s is not None]
    return fits[0] if len(fits) == 1 else (None, profile)


class GridReader(object):
    """Finds the tile center for devices in one linked ceiling by measuring its grid lines with dimensions made in
    the view. Use inside a transaction that is rolled back afterwards (the dimensions are only made to be read).

    For each direction it first measures around the device and centers between the two lines that bound its tile.
    The measured lines are kept; once they fit the ceiling's pattern one way only, the pattern places the lines for
    every other device in the ceiling (lc.grid is set) and no more measuring is needed."""
    def __init__(self, doc, view, lc):
        self.doc, self.view, self.lc = doc, view, lc
        lc.read()
        angle, pu, pv = lc.axes
        self.frame = TileGrid(angle, pu, pv, source=AUTO)
        n = 2 * lc.grid_count + 4
        self.pairs = [(i, j) for i in range(n) for j in range(i + 1, n)][:MAX_PAIRS]
        self.ref_sets = _hatch_ref_sets(doc, lc, n)
        self.good = []                      # (set index, pair) that measured something - tried first
        self.lines = {"u": [], "v": []}     # measured line positions (frame coordinates) per direction
        self.dims_made = 0
        try:
            self.z = view.Origin.Z
        except Exception:
            self.z = 0.0

    def target(self, x, y):
        """The center (x, y) of the tile the point is in, or None when the lines around it couldn't be measured."""
        a, b = self.frame.coords(x, y)
        ta = self._axis("u", a, x, y)
        if ta is None:
            return None
        tb = self._axis("v", b, x, y)
        if tb is None:
            return None
        if self.frame.located and self.lc.grid is None:
            self.lc.grid = self.frame
        return self.frame.point(ta, tb)

    def _axis(self, axis, coord, x, y):
        f = self.frame
        prof = f.pu if axis == "u" else f.pv
        phase = f.su if axis == "u" else f.sv
        if phase is not None:
            return prof.nearest(phase, coord)
        direction = f.u if axis == "u" else f.v
        for shift in (0.0, -prof.tile_width, prof.tile_width):
            near = (x + direction[0] * shift, y + direction[1] * shift)
            self.lines[axis].extend(self._measure(direction, near, prof.period))
            phase, prof2 = _locate(prof, self.lines[axis])
            if phase is not None:
                if axis == "u":
                    f.pu, f.su = prof2, phase
                else:
                    f.pv, f.sv = prof2, phase
                return prof2.nearest(phase, coord)
            t = center_between(coord, self.lines[axis], prof)
            if t is not None:
                return t
        return None

    def _measure(self, direction, near, period):
        """Positions (along direction) of hatch lines measured by dimensions on a line through near."""
        from Autodesk.Revit.DB import ReferenceArray, Line, XYZ
        reach = max(period * 1.5, 1.0)
        line = Line.CreateBound(
            XYZ(near[0] - direction[0] * reach, near[1] - direction[1] * reach, self.z),
            XYZ(near[0] + direction[0] * reach, near[1] + direction[1] * reach, self.z))
        tries = list(self.good) + [(k, p) for k in range(len(self.ref_sets)) for p in self.pairs
                                   if (k, p) not in self.good]
        if self.good:                       # a form that works is known: don't try the others
            ks = set(k for k, _p in self.good)
            tries = [t for t in tries if t[0] in ks]
        found = []
        for k, (i, j) in tries:
            refs = self.ref_sets[k]
            if i not in refs or j not in refs:
                continue
            try:
                arr = ReferenceArray()
                arr.Append(refs[i])
                arr.Append(refs[j])
                dim = self.doc.Create.NewDimension(self.view, line, arr)
                if dim is None:
                    continue
                self.doc.Regenerate()
                value = dim.Value
                if value is None or value <= TOL:
                    continue
                o = dim.Origin
                m = o.X * direction[0] + o.Y * direction[1]
                found.extend([m - value / 2.0, m + value / 2.0])
                self.dims_made += 1
                if (k, (i, j)) not in self.good:
                    self.good.append((k, (i, j)))
            except Exception:
                continue
        return found
