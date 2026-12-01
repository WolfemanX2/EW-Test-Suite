# -*- coding: utf-8 -*-
# sheet_positions module - version v3
# Change log (last change first):
#   v3 - Grid Bubbles v4: model_to_sheet - where a model point lands on the sheet through a viewport (Model Origin now
#        uses it), for fitting a view title to the grid ends.
#   v2 - Apply Position v2 / Sheet Positions - Config v2: apply_edits (the table's renames, offsets and deletions,
#        checked) and unassign.
#   v1 - Save Position v1 / Apply Position v1 / Sync Positions v1 / Sheet Positions - Config v1: new - saved view
#        positions on sheets (like Revit 2026's Saved Positions) for Revit 2022-2025.
"""Saved view positions on sheets, for the Sheet Tools panel (works in Revit 2022+).

A saved position is a name, an anchor and a point on the sheet. The point is measured from the sheet's title block
(its insertion point) when the sheet has exactly one, otherwise from the sheet origin - so a title block that was
nudged off 0,0 doesn't throw the views out.

Anchors:
  Model Origin   where the model's internal origin (0,0,0) lands on the sheet - plans of different levels with
                 different crops still line up exactly
  Center / Top Left / Top Right / Bottom Left / Bottom Right   of the viewport box (view title not included)

Positions and which viewports use them are kept in the project (one Extensible Storage entry), so they travel
with the model. Revit 2026's views-move-together is replaced by Sync: re-saving a position (after nudging one of
its views) offers to move the others, and Sync Positions moves every assigned view back onto its position.

load / save          the stored data: {"positions": {name: {"anchor", "x", "y"}}, "assigned": {viewport UniqueId: name}}
model_to_sheet       where a model point lands on the sheet through a viewport (Revit 2022+)
anchor_point         the anchor of a viewport, in sheet coordinates measured from the sheet's reference point
apply_edits          the Sheet Positions - Config table's changes applied to the data (renames, offsets, deletions)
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
ANCHORS = [MODEL_ORIGIN, CENTER, TOP_LEFT, TOP_RIGHT, BOTTOM_LEFT, BOTTOM_RIGHT]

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


def apply_edits(data, rows, unassign=()):
    """data after the table's edits. rows: [(original name, new name, x, y)] for the positions kept - a position
    missing from rows is deleted, with its assignments; unassign: viewport UniqueIds to drop.
    Returns (new data, [names whose x / y changed]). Raises ValueError for a blank or repeated name."""
    out = empty()
    renamed, moved, seen = {}, [], set()
    for original, name, x, y in rows:
        name = (name or "").strip()
        if not name:
            raise ValueError("A position needs a name.")
        if name.lower() in seen:
            raise ValueError("There are two positions named '%s'." % name)
        seen.add(name.lower())
        old = data["positions"][original]
        out["positions"][name] = {"anchor": old["anchor"], "x": float(x), "y": float(y)}
        renamed[original] = name
        if abs(float(x) - old["x"]) > TOLERANCE or abs(float(y) - old["y"]) > TOLERANCE:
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


def anchor_point(doc, vp, anchor):
    """(x, y) of the viewport's anchor on its sheet, measured from the sheet's reference point."""
    sheet = doc.GetElement(vp.SheetId)
    rx, ry, _how = sheet_reference(doc, sheet)
    if anchor == MODEL_ORIGIN:
        p = _model_origin_on_sheet(vp, doc.GetElement(vp.ViewId))
        return (p.X - rx, p.Y - ry)
    box = vp.GetBoxOutline()
    x, y = box_anchor(anchor, box.MinimumPoint.X, box.MinimumPoint.Y, box.MaximumPoint.X, box.MaximumPoint.Y)
    return (x - rx, y - ry)


def offset_to(current, target):
    """(dx, dy) that moves current onto target."""
    return (target[0] - current[0], target[1] - current[1])


def move_to(doc, vp, position):
    """Moves vp (inside a transaction) so its anchor sits on position. None if it moved or was already there,
    otherwise the reason it couldn't."""
    try:
        dx, dy = offset_to(anchor_point(doc, vp, position["anchor"]), (position["x"], position["y"]))
    except Exception as ex:
        return "its %s could not be found (%s)" % (position["anchor"], ex)
    if abs(dx) < TOLERANCE and abs(dy) < TOLERANCE:
        return None
    pinned = False
    try:
        pinned = vp.Pinned
        if pinned:
            vp.Pinned = False
        c = vp.GetBoxCenter()
        vp.SetBoxCenter(XYZ(c.X + dx, c.Y + dy, c.Z))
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


def label(doc, vp):
    """'A101 - Level 1 Plan' for lists and messages."""
    try:
        sheet = doc.GetElement(vp.SheetId)
        return "%s - %s" % (sheet.SheetNumber, doc.GetElement(vp.ViewId).Name)
    except Exception:
        return "Viewport %s" % ec.eid_int(vp.Id)


def describe(name, position, count=None):
    """'Main Plan  [Model Origin]  (4 views)' for lists."""
    text = "%s  [%s]" % (name, position["anchor"])
    if count is not None:
        text += "  (%d view%s)" % (count, "" if count == 1 else "s")
    return text
