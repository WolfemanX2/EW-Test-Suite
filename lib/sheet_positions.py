# -*- coding: utf-8 -*-
# sheet_positions module - version v8
# Change log (last change first):
#   v8 - Reset View Title v4: reset_title also moves the title vertically - its top just under the bottom of the
#        view's extents (the viewport box), measured with GetLabelOutline; reset_layout takes the title's top.
#   v7 - Batches by group - Apply / Save / Sync Position, Reset View Title: sheet_of (the sheet a viewport is on), so
#         the views are moved one batch per sheet.
#   v6 - Save Position v3 / Apply Position v4 / Sync Positions v3: the Center / Bottom Center / corner anchors use the
#        view's model crop region on the sheet (crop_on_sheet), not the viewport outline - the annotation crop and
#        annotations past the crop no longer shift the view; the outline is used only when the crop region is off.
#   v5 - Reset View Title v1: reset_title / reset_layout - the title back at the view's left edge with its line as
#        wide as the view on the sheet, as Revit does when a view is first placed.
#   v4 - Save Position v2 / Apply Position v3 / Sync Positions v2 / Sheet Positions - Config v3: Bottom Center anchor;
#        a position can also hold the view title's spot on the sheet (title_point / title saved, moved by move_to).
"""Saved view positions on sheets, for the Sheet Tools panel (works in Revit 2022+).

A saved position is a name, an anchor and a point on the sheet. The point is measured from the sheet's title block
(its insertion point) when the sheet has exactly one, otherwise from the sheet origin - so a title block that was
nudged off 0,0 doesn't throw the views out.

Anchors:
  Model Origin   where the model's internal origin (0,0,0) lands on the sheet - plans of different levels with
                 different crops still line up exactly
  Center / Bottom Center / Top Left / Top Right / Bottom Left / Bottom Right   of the view's model crop region
                 as drawn on the sheet - the annotation crop, and grids or tags past the crop, are ignored; a view
                 with its crop region off uses the viewport box (view title not included)

A position can also hold the view title's spot on the sheet ("title": {"x", "y"}, measured from the same reference
point as the view, to the title's insertion point): moving a view onto the position then puts its title there too.

Positions and which viewports use them are kept in the project (one Extensible Storage entry), so they travel
with the model. Revit 2026's views-move-together is replaced by Sync: re-saving a position (after nudging one of
its views) offers to move the others, and Sync Positions moves every assigned view back onto its position.

load / save          the stored data: {"positions": {name: {"anchor", "x", "y"[, "title"]}}, "assigned": {viewport UniqueId: name}}
model_to_sheet       where a model point lands on the sheet through a viewport (Revit 2022+)
title_point          where a viewport's title sits on its sheet, measured from the sheet's reference point
crop_on_sheet        the view's model crop region on the sheet (min x, min y, max x, max y), or None
anchor_point         the anchor of a viewport, in sheet coordinates measured from the sheet's reference point
apply_edits          the Sheet Positions - Config table's changes applied to the data (renames, offsets, deletions)
reset_title          the title at the view's left edge and just under it, its line as wide as the view (like a
                     newly placed view)
move_to              moves a viewport so its anchor sits on a saved position; None if it moved, else the reason
viewports_from_selection   viewports from the selection: viewports, sheets (all their views) or views on sheets
"""
import json

import clr
import System
from Autodesk.Revit.DB import (FilteredElementCollector, BuiltInCategory, Viewport, ViewSheet, View, XYZ)
from Autodesk.Revit.DB.ExtensibleStorage import Schema, SchemaBuilder, AccessLevel, Entity, DataStorage

import ew_common as ec

SCHEMA_GUID = "6f3c2a9e-4b1d-4e7a-9c55-2d8e1f0a7b31"
SCHEMA_NAME = "EWSheetPositions"

MODEL_ORIGIN = "Model Origin"
CENTER = "Center"
TOP_LEFT = "Top Left"
TOP_RIGHT = "Top Right"
BOTTOM_LEFT = "Bottom Left"
BOTTOM_RIGHT = "Bottom Right"
BOTTOM_CENTER = "Bottom Center"
ANCHORS = [MODEL_ORIGIN, CENTER, BOTTOM_CENTER, TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT]

TOLERANCE = 1e-6        # feet: a viewport closer than this to its position isn't moved


# ---------- Stored data ----------
def _schema():
    guid = System.Guid(SCHEMA_GUID)
    schema = Schema.Lookup(guid)
    if schema is None:
        builder = SchemaBuilder(guid)
        builder.SetReadAccessLevel(AccessLevel.Public)
        builder.SetWriteAccessLevel(AccessLevel.Public)
        builder.SetSchemaName(SCHEMA_NAME)
        builder.AddSimpleField("Data", clr.GetClrType(System.String))
        schema = builder.Finish()
    return schema


def _storage(doc):
    """The DataStorage element holding the positions, or None."""
    schema = Schema.Lookup(System.Guid(SCHEMA_GUID))
    if schema is None:
        return None
    for ds in FilteredElementCollector(doc).OfClass(DataStorage):
        try:
            entity = ds.GetEntity(schema)
            if entity is not None and entity.IsValid():
                return ds
        except Exception:
            pass
    return None


def empty():
    return {"positions": {}, "assigned": {}}


def clean(data):
    """data with the expected keys (anything unreadable dropped)."""
    out = empty()
    if not isinstance(data, dict):
        return out
    for name, pos in (data.get("positions") or {}).items():
        try:
            anchor = pos.get("anchor")
            if anchor in ANCHORS:
                out["positions"][name] = {"anchor": anchor, "x": float(pos["x"]), "y": float(pos["y"])}
                title = pos.get("title")
                if title:
                    out["positions"][name]["title"] = {"x": float(title["x"]), "y": float(title["y"])}
        except Exception:
            pass
    for uid, name in (data.get("assigned") or {}).items():
        if name in out["positions"]:
            out["assigned"][uid] = name
    return out


def load(doc):
    """The saved positions and assignments of this project."""
    ds = _storage(doc)
    if ds is None:
        return empty()
    try:
        entity = ds.GetEntity(_schema())
        return clean(json.loads(entity.Get[System.String]("Data")))
    except Exception:
        return empty()


def save(doc, data):
    """Stores data in the project (inside a transaction)."""
    data = clean(data)
    ds = _storage(doc) or DataStorage.Create(doc)
    entity = Entity(_schema())
    entity.Set[System.String]("Data", json.dumps(data, sort_keys=True))
    ds.SetEntity(entity)


def assigned_viewports(doc, data, names=None):
    """[(viewport, position name)] for every assigned viewport still in the project (optionally only those names)."""
    out = []
    for uid, name in data["assigned"].items():
        if names is not None and name not in names:
            continue
        try:
            vp = doc.GetElement(uid)
        except Exception:
            vp = None
        if isinstance(vp, Viewport):
            out.append((vp, name))
    return out


def assigned_count(doc, data):
    """{position name: number of viewports using it}."""
    counts = dict((n, 0) for n in data["positions"])
    for _vp, name in assigned_viewports(doc, data):
        counts[name] = counts.get(name, 0) + 1
    return counts


def _differs(a, b):
    return abs(float(a) - float(b)) > TOLERANCE


def apply_edits(data, rows, unassign=()):
    """data after the table's edits. rows: [(original name, new name, x, y, title)] for the positions kept - title
    is (x, y) or None for no saved title spot; a position missing from rows is deleted, with its assignments;
    unassign: viewport UniqueIds to drop.
    Returns (new data, [names whose view or title spot changed]). Raises ValueError for a blank or repeated name."""
    out = empty()
    renamed, moved, seen = {}, [], set()
    for original, name, x, y, title in rows:
        name = (name or "").strip()
        if not name:
            raise ValueError("A position needs a name.")
        if name.lower() in seen:
            raise ValueError("There are two positions named '%s'." % name)
        seen.add(name.lower())
        old = data["positions"][original]
        out["positions"][name] = {"anchor": old["anchor"], "x": float(x), "y": float(y)}
        if title is not None:
            out["positions"][name]["title"] = {"x": float(title[0]), "y": float(title[1])}
        renamed[original] = name
        old_title = old.get("title")
        title_changed = (title is not None and (old_title is None or _differs(title[0], old_title["x"])
                                                or _differs(title[1], old_title["y"])))
        if _differs(x, old["x"]) or _differs(y, old["y"]) or title_changed:
            moved.append(name)
    drop = set(unassign)
    for uid, original in data["assigned"].items():
        if uid not in drop and original in renamed:
            out["assigned"][uid] = renamed[original]
    return out, moved


# ---------- Geometry ----------
def box_anchor(anchor, minx, miny, maxx, maxy):
    """(x, y) of a box anchor (any anchor but Model Origin)."""
    if anchor == CENTER:
        return ((minx + maxx) / 2.0, (miny + maxy) / 2.0)
    if anchor == BOTTOM_CENTER:
        return ((minx + maxx) / 2.0, miny)
    if anchor == TOP_LEFT:
        return (minx, maxy)
    if anchor == TOP_RIGHT:
        return (maxx, maxy)
    if anchor == BOTTOM_LEFT:
        return (minx, miny)
    if anchor == BOTTOM_RIGHT:
        return (maxx, miny)
    raise ValueError("unknown anchor '%s'" % anchor)


def sheet_reference(doc, sheet):
    """(x, y, how) the sheet's positions are measured from: its title block's insertion point when it has exactly
    one, otherwise the sheet origin."""
    blocks = list(FilteredElementCollector(doc, sheet.Id).OfCategory(BuiltInCategory.OST_TitleBlocks)
                  .WhereElementIsNotElementType().ToElements())
    if len(blocks) == 1:
        try:
            p = blocks[0].Location.Point
            return (p.X, p.Y, "title block")
        except Exception:
            pass
    return (0.0, 0.0, "sheet origin" if not blocks else "sheet origin (%d title blocks)" % len(blocks))


def model_to_sheet(vp, view, point):
    """Where a model point lands on the sheet through the viewport (Revit 2022+)."""
    to_sheet = vp.GetProjectionToSheetTransform()
    p = point
    try:
        transforms = list(view.GetModelToProjectionTransforms())
        if transforms:
            p = transforms[0].GetModelToProjectionTransform().OfPoint(p)
    except Exception:
        pass
    return to_sheet.OfPoint(p)


def _model_origin_on_sheet(vp, view):
    """Where the model's internal origin lands on the sheet (Revit 2022+)."""
    return model_to_sheet(vp, view, XYZ.Zero)


def sheet_bounds(points):
    """(min x, min y, max x, max y) around sheet points [(x, y)], or None."""
    if not points:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys))


def crop_on_sheet(vp, view):
    """The view's model crop region as drawn on the sheet, (min x, min y, max x, max y) in sheet coordinates -
    the annotation crop is ignored. None when the crop region is off or can't be read (Revit 2022+)."""
    try:
        if not view.CropBoxActive:
            return None
    except Exception:
        return None
    model_pts = []
    try:
        for loop in view.GetCropRegionShapeManager().GetCropShape():
            for curve in loop:
                model_pts.extend([curve.GetEndPoint(0), curve.GetEndPoint(1)])
    except Exception:
        model_pts = []
    if not model_pts:
        try:                                              # fallback: the crop box's corners
            box = view.CropBox
            for x in (box.Min.X, box.Max.X):
                for y in (box.Min.Y, box.Max.Y):
                    model_pts.append(box.Transform.OfPoint(XYZ(x, y, box.Max.Z)))
        except Exception:
            return None
    try:
        return sheet_bounds([(q.X, q.Y) for q in (model_to_sheet(vp, view, p) for p in model_pts)])
    except Exception:
        return None


def anchor_point(doc, vp, anchor):
    """(x, y) of the viewport's anchor on its sheet, measured from the sheet's reference point. Box anchors use the
    model crop region on the sheet (the viewport box when the crop region is off)."""
    sheet = doc.GetElement(vp.SheetId)
    rx, ry, _how = sheet_reference(doc, sheet)
    view = doc.GetElement(vp.ViewId)
    if anchor == MODEL_ORIGIN:
        p = _model_origin_on_sheet(vp, view)
        return (p.X - rx, p.Y - ry)
    rect = crop_on_sheet(vp, view)
    if rect is None:
        box = vp.GetBoxOutline()
        rect = (box.MinimumPoint.X, box.MinimumPoint.Y, box.MaximumPoint.X, box.MaximumPoint.Y)
    x, y = box_anchor(anchor, *rect)
    return (x - rx, y - ry)


def offset_to(current, target):
    """(dx, dy) that moves current onto target."""
    return (target[0] - current[0], target[1] - current[1])


def title_point(doc, vp):
    """(x, y) of the viewport's title on its sheet (the viewport box's bottom left plus the title's LabelOffset),
    measured from the sheet's reference point (Revit 2022+)."""
    rx, ry, _how = sheet_reference(doc, doc.GetElement(vp.SheetId))
    box, off = vp.GetBoxOutline(), vp.LabelOffset
    return (box.MinimumPoint.X + off.X - rx, box.MinimumPoint.Y + off.Y - ry)


def title_offset(box_min, ref, title):
    """The LabelOffset (x, y) that puts the title on title (x, y from the sheet's reference point ref), for a
    viewport box whose bottom left is box_min."""
    return (title[0] + ref[0] - box_min[0], title[1] + ref[1] - box_min[1])


TITLE_GAP = 0.0         # sheet feet between the bottom of the view's extents and the top of a reset title


def reset_layout(box_min_x, box_max_x, box_min_y, offset_y, label_top=None, gap=TITLE_GAP):
    """(LabelOffset x, LabelOffset y, line length) of a newly placed view's title: at the left edge of the viewport
    box, its line as wide as the box, and its top gap below the bottom of the box. label_top: the title's current
    top on the sheet (from GetLabelOutline); without it the height is kept."""
    if label_top is not None:
        offset_y += (box_min_y - gap) - label_top
    return 0.0, offset_y, max(box_max_x - box_min_x, 0.0)


def reset_title(vp):
    """Puts vp's title back as Revit does for a newly placed view (inside a transaction): at the left edge of the
    viewport box with its top just under the box, its line as wide as the view on the sheet. None if done, else
    the reason."""
    try:
        box, off = vp.GetBoxOutline(), vp.LabelOffset
        try:
            label_top = vp.GetLabelOutline().MaximumPoint.Y      # Revit 2022+
        except Exception:
            label_top = None
        ox, oy, length = reset_layout(box.MinimumPoint.X, box.MaximumPoint.X, box.MinimumPoint.Y, off.Y, label_top)
        vp.LabelOffset = XYZ(ox, oy, off.Z)
        vp.LabelLineLength = length
    except Exception as ex:
        return str(ex)
    return None


def move_to(doc, vp, position):
    """Moves vp (inside a transaction) so its anchor sits on position, and its title on the position's title spot
    when it has one. None if done (or already there), otherwise the reason it couldn't."""
    try:
        dx, dy = offset_to(anchor_point(doc, vp, position["anchor"]), (position["x"], position["y"]))
    except Exception as ex:
        return "its %s could not be found (%s)" % (position["anchor"], ex)
    title = position.get("title")
    pinned = False
    try:
        pinned = vp.Pinned
        if pinned:
            vp.Pinned = False
        box_min = vp.GetBoxOutline().MinimumPoint
        if abs(dx) >= TOLERANCE or abs(dy) >= TOLERANCE:
            c = vp.GetBoxCenter()
            vp.SetBoxCenter(XYZ(c.X + dx, c.Y + dy, c.Z))
        if title:
            rx, ry, _how = sheet_reference(doc, doc.GetElement(vp.SheetId))
            ox, oy = title_offset((box_min.X + dx, box_min.Y + dy), (rx, ry), (title["x"], title["y"]))
            old = vp.LabelOffset
            if abs(ox - old.X) >= TOLERANCE or abs(oy - old.Y) >= TOLERANCE:
                vp.LabelOffset = XYZ(ox, oy, old.Z)
    except Exception as ex:
        return str(ex)
    finally:
        if pinned:
            try:
                vp.Pinned = True
            except Exception:
                pass
    return None

# ---------- Selection ----------
def viewports_on(doc, sheet):
    return [doc.GetElement(i) for i in sheet.GetAllViewports()]


def viewport_of_view(doc, view):
    """The viewport showing view on a sheet, or None."""
    for vp in FilteredElementCollector(doc).OfClass(Viewport):
        if vp.ViewId == view.Id:
            return vp
    return None


def viewports_from_selection(doc, uidoc):
    """(viewports, from_sheets): viewports picked directly or as views in the Project Browser, and those on
    sheets picked in the Project Browser (from_sheets True if any came from a sheet)."""
    out, seen, from_sheets = [], set(), False

    def add(vp):
        if vp is not None and ec.eid_int(vp.Id) not in seen:
            seen.add(ec.eid_int(vp.Id))
            out.append(vp)

    for i in uidoc.Selection.GetElementIds():
        el = doc.GetElement(i)
        if isinstance(el, Viewport):
            add(el)
        elif isinstance(el, ViewSheet):
            vps = viewports_on(doc, el)
            if vps:
                from_sheets = True
            for vp in vps:
                add(vp)
        elif isinstance(el, View):
            add(viewport_of_view(doc, el))
    return out, from_sheets


def box_area(vp):
    try:
        b = vp.GetBoxOutline()
        return (b.MaximumPoint.X - b.MinimumPoint.X) * (b.MaximumPoint.Y - b.MinimumPoint.Y)
    except Exception:
        return 0.0


def sheet_of(doc, vp):
    """'Sheet A101 - First Floor Plan' - the sheet a viewport is on, to batch views by sheet."""
    try:
        sheet = doc.GetElement(vp.SheetId)
        return "Sheet %s - %s" % (sheet.SheetNumber, sheet.Name)
    except Exception:
        return "Sheet"


def label(doc, vp):
    """'A101 - Level 1 Plan' for lists and messages."""
    try:
        sheet = doc.GetElement(vp.SheetId)
        return "%s - %s" % (sheet.SheetNumber, doc.GetElement(vp.ViewId).Name)
    except Exception:
        return "Viewport %s" % ec.eid_int(vp.Id)


def describe(name, position, count=None):
    """'Main Plan  [Model Origin + title]  (4 views)' for lists."""
    text = "%s  [%s%s]" % (name, position["anchor"], " + title" if position.get("title") else "")
    if count is not None:
        text += "  (%d view%s)" % (count, "" if count == 1 else "s")
    return text
