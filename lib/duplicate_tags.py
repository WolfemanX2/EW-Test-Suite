# -*- coding: utf-8 -*-
# duplicate_tags module - version v1
# Change log (last change first):
#   v1 - Duplicate Tags v1: new - finds elements tagged more than once with the same tag family in a view, groups
#        the tags whose heads overlap, and picks the one to keep (pinned first, then oldest or newest).
"""Duplicate / overlapping tags for Duplicate Tags (QC Tools panel).

A "duplicate" is two or more tags of the same tag FAMILY (any type of it) hosted to the same element (or the same
set of elements, for multi-element tags) in one view. Linked elements count too (tags on elements in a Revit link).
Of a duplicate set, the tags whose heads overlap on the view are grouped (A overlaps B and B overlaps C = one group
of three); in each group one tag is kept and the rest can be deleted. Duplicates that don't overlap are only listed.

Overlap is measured on the tag heads alone: leaders are hidden for a moment (a rolled-back transaction) while the
heads are measured, so two tags whose leaders cross but whose text doesn't are not called overlapping.

tags_in_view     every element tag, room tag, space tag and area tag in a view
host_keys        frozenset of (link instance id, element id) a tag is hosted to (-1 for this model)
family_of_tag    (family id, family name) of a tag's type
rect_in_view     a bounding box as (minx, miny, maxx, maxy) along the view's right / up directions
head_rects       {tag id: rect} of the tag heads in a view, leaders left out
overlaps         True when two rects overlap by more than tol in both directions
clusters         groups (2 or more) of ids whose rects overlap, directly or through each other
keeper           the tag to keep in a group: a pinned one first, then the oldest (lowest id) or newest
find             Groups to clean up and the duplicate sets that don't overlap, for a view
"""
import ew_common as ec              # ElementId numbers (eid_int, element_id)

KEEP_OLDEST = "oldest"
KEEP_NEWEST = "newest"
TOL = 1e-4          # feet in the view (model) - just over touching


# ---------- Pure logic (no Revit) ----------
def overlaps(a, b, tol=TOL):
    """True when rects a and b (minx, miny, maxx, maxy) overlap by more than tol in x and in y."""
    return (min(a[2], b[2]) - max(a[0], b[0]) > tol) and (min(a[3], b[3]) - max(a[1], b[1]) > tol)


def clusters(ids, rects, tol=TOL):
    """[[id, ...]] groups of 2 or more ids whose rects overlap, directly or through others (A-B, B-C = A, B, C).
    Ids without a rect are left out. Groups and the ids in them in the order given."""
    ids = [i for i in ids if rects.get(i) is not None]
    parent = dict((i, i) for i in ids)

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for n, a in enumerate(ids):
        for b in ids[n + 1:]:
            if overlaps(rects[a], rects[b], tol):
                ra, rb = root(a), root(b)
                if ra != rb:
                    parent[rb] = ra
    groups, order = {}, []
    for i in ids:
        r = root(i)
        if r not in groups:
            groups[r] = []
            order.append(r)
        groups[r].append(i)
    return [groups[r] for r in order if len(groups[r]) > 1]


def keeper(ids, keep=KEEP_OLDEST, pinned=()):
    """The id to keep of a group: a pinned one if any (the oldest / newest of those), else the oldest (lowest id)
    or newest (highest id)."""
    pool = [i for i in ids if i in set(pinned)] or list(ids)
    return max(pool) if keep == KEEP_NEWEST else min(pool)


def rect_of_points(points, origin, right, up):
    """(minx, miny, maxx, maxy) of 3D points (x, y, z) measured from origin along right and up."""
    xs, ys = [], []
    for p in points:
        d = (p[0] - origin[0], p[1] - origin[1], p[2] - origin[2])
        xs.append(d[0] * right[0] + d[1] * right[1] + d[2] * right[2])
        ys.append(d[0] * up[0] + d[1] * up[1] + d[2] * up[2])
    return (min(xs), min(ys), max(xs), max(ys))


class Group(object):
    """Overlapping tags of one tag family on one element: keep is kept, delete are the rest."""
    def __init__(self, host, family, keep, delete):
        self.host = host            # label of the tagged element(s)
        self.family = family        # tag family name
        self.keep = keep            # tag id (int) kept
        self.delete = delete        # [tag id (int)] to delete


# ---------- Revit ----------
def _xyz(p):
    return (p.X, p.Y, p.Z)


def tags_in_view(doc, view):
    """Every element tag (IndependentTag) plus room, space and area tags in the view."""
    from Autodesk.Revit.DB import (FilteredElementCollector, IndependentTag, SpatialElementTag, BuiltInCategory)
    tags = list(FilteredElementCollector(doc, view.Id).OfClass(IndependentTag).WhereElementIsNotElementType())
    for bic in (BuiltInCategory.OST_RoomTags, BuiltInCategory.OST_MEPSpaceTags, BuiltInCategory.OST_AreaTags):
        try:
            for t in FilteredElementCollector(doc, view.Id).OfCategory(bic).WhereElementIsNotElementType():
                if isinstance(t, SpatialElementTag):
                    tags.append(t)
        except Exception:
            pass
    return tags


def _link_key(link_id):
    """(link instance id, element id) of a LinkElementId; -1 for an element in this model."""
    from Autodesk.Revit.DB import ElementId
    inst = link_id.LinkInstanceId
    if inst is None or inst == ElementId.InvalidElementId:
        return (-1, ec.eid_int(link_id.HostElementId))
    return (ec.eid_int(inst), ec.eid_int(link_id.LinkedElementId))


def host_keys(tag):
    """frozenset of (link instance id, element id) the tag is hosted to; empty if it can't be read (orphaned)."""
    keys = set()
    links = None
    try:
        links = list(tag.GetTaggedElementIds())          # element tags, Revit 2022+
    except Exception:
        try:
            links = [tag.TaggedElementId]                # element tags, older Revit
        except Exception:
            links = None
    if links is None:
        try:
            links = [tag.TaggedRoomId]                   # room tags
        except Exception:
            links = []
    for link_id in links:
        try:
            key = _link_key(link_id)
            if key[1] > 0:
                keys.add(key)
        except Exception:
            pass
    if not keys:                                         # space and area tags
        for attr in ("Space", "Area"):
            try:
                el = getattr(tag, attr)
                if el is not None:
                    keys.add((-1, ec.eid_int(el.Id)))
                    break
            except Exception:
                pass
    return frozenset(keys)


def family_of_tag(doc, tag):
    """(family id, family name) of the tag's type; (None, '') if it can't be read."""
    try:
        sym = doc.GetElement(tag.GetTypeId())
        try:
            return (ec.eid_int(sym.Family.Id), sym.Family.Name)
        except Exception:
            return (sym.FamilyName, sym.FamilyName)
    except Exception:
        return (None, "")


def rect_in_view(box, view):
    """A BoundingBoxXYZ as (minx, miny, maxx, maxy) along the view's right and up directions; None if no box."""
    if box is None:
        return None
    mn, mx, tf = box.Min, box.Max, box.Transform
    corners = []
    for x in (mn.X, mx.X):
        for y in (mn.Y, mx.Y):
            for z in (mn.Z, mx.Z):
                corners.append(_xyz(tf.OfPoint(_make_xyz(x, y, z))))
    return rect_of_points(corners, _xyz(view.Origin), _xyz(view.RightDirection), _xyz(view.UpDirection))


def _make_xyz(x, y, z):
    from Autodesk.Revit.DB import XYZ
    return XYZ(x, y, z)


def _boxes(tags, view):
    out = {}
    for t in tags:
        try:
            out[ec.eid_int(t.Id)] = rect_in_view(t.get_BoundingBox(view), view)
        except Exception:
            out[ec.eid_int(t.Id)] = None
    return out


def head_rects(doc, view, tags):
    """{tag id: rect} of the tag heads in the view. Leaders are switched off in a transaction that is rolled back,
    so only the heads are measured; if Revit won't allow it, the boxes include the leaders."""
    from Autodesk.Revit.DB import Transaction
    with_leader = []
    for t in tags:
        try:
            if t.HasLeader:
                with_leader.append(t)
        except Exception:
            pass
    if not with_leader:
        return _boxes(tags, view)
    t = Transaction(doc, "Duplicate Tags - measure")
    try:
        t.Start()
        for tag in with_leader:
            try:
                tag.HasLeader = False
            except Exception:
                pass
        doc.Regenerate()
        rects = _boxes(tags, view)
        t.RollBack()
        return rects
    except Exception:
        try:
            if t.HasStarted() and not t.HasEnded():
                t.RollBack()
        except Exception:
            pass
        return _boxes(tags, view)


def host_label(doc, keys):
    """'Category: Family : Type [id]' of the tagged element(s); linked ones say which link."""
    names = []
    for link, el_id in sorted(keys):
        try:
            if link == -1:
                el = doc.GetElement(ec.element_id(el_id))
                prefix = ""
            else:
                inst = doc.GetElement(ec.element_id(link))
                el = inst.GetLinkDocument().GetElement(ec.element_id(el_id))
                prefix = "Link %s: " % inst.Name.split(":")[0].strip()
            cat = el.Category.Name if el.Category is not None else ""
            name = el.Name
            try:
                sym = el.Symbol
                name = "%s : %s" % (sym.FamilyName, sym.get_Parameter(_bip_type_name()).AsString() or el.Name)
            except Exception:
                pass
            names.append("%s%s: %s [%d]" % (prefix, cat, name, el_id))
        except Exception:
            names.append("Element [%d]" % el_id)
    return " + ".join(names)


def _bip_type_name():
    from Autodesk.Revit.DB import BuiltInParameter
    return BuiltInParameter.SYMBOL_NAME_PARAM


def find(doc, view, keep=KEEP_OLDEST, only_hosts=None, tol=TOL):
    """(groups, apart) for the view: groups = [Group] of overlapping tags to clean up; apart = [(host label, family
    name, [tag id])] duplicate sets where no tags overlap. only_hosts: set of element ids (int) in this model -
    only tags on those elements are looked at (None = every tag in the view)."""
    sets = {}
    for tag in tags_in_view(doc, view):
        keys = host_keys(tag)
        if not keys:
            continue
        if only_hosts is not None and not any(link == -1 and i in only_hosts for link, i in keys):
            continue
        fam_id, fam_name = family_of_tag(doc, tag)
        if fam_id is None:
            continue
        sets.setdefault((keys, fam_id), (fam_name, []))[1].append(tag)
    dupes = [(k, v) for k, v in sets.items() if len(v[1]) > 1]
    if not dupes:
        return [], []
    all_tags = [t for _k, (_n, tags) in dupes for t in tags]
    rects = head_rects(doc, view, all_tags)
    groups, apart = [], []
    for (keys, _fid), (fam_name, tags) in dupes:
        ids = sorted(ec.eid_int(t.Id) for t in tags)
        pinned = [ec.eid_int(t.Id) for t in tags if getattr(t, "Pinned", False)]
        label = host_label(doc, keys)
        found = clusters(ids, rects, tol)
        for c in found:
            k = keeper(c, keep, pinned)
            groups.append(Group(label, fam_name, k, [i for i in c if i != k]))
        if not found:
            apart.append((label, fam_name, ids))
    groups.sort(key=lambda g: (g.host.lower(), g.family.lower()))
    apart.sort(key=lambda a: (a[0].lower(), a[1].lower()))
    return groups, apart
