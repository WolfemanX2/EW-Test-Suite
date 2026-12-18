# -*- coding: utf-8 -*-
# audit_views module - version v1
# Change log (last change first):
#   v1 - Code audit (Line Audit v16 / Text Style Audit v3): new - the view helpers both Template Cleanup audits had
#        their own identical copies of (view_scale, unique_view_name, new_drafting_view, ensure_work_plane,
#        pick_start).
"""Where the Template Cleanup audits (Line Audit, Text Style Audit) place their samples: a new drafting view or the
active view, from a picked top-left point. Check here before an audit tool writes its own.

view_scale           the view's scale (1 for sheets)
unique_view_name     base, or 'base 2', 'base 3' ... - a view name not taken yet
new_drafting_view    a new drafting view with a free name (call inside a transaction)
ensure_work_plane    sections / elevations / detail views get a work plane on their own plane so a point can be
                     picked (its own transaction); None when done or not needed, else the reason
pick_start           the top-left start point picked in the view; None if cancelled"""
from Autodesk.Revit.DB import (FilteredElementCollector, View, ViewDrafting, ViewFamily, ViewFamilyType, ViewType,
                               SketchPlane, Plane, Transaction)
from Autodesk.Revit.UI.Selection import ObjectSnapTypes
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec

NEEDS_WORK_PLANE = (ViewType.Section, ViewType.Elevation, ViewType.Detail)


def view_scale(view):
    try:
        return max(1, int(view.Scale))
    except Exception:
        return 1        # sheets


def unique_view_name(doc, base):
    taken = set((v.Name or "").lower() for v in FilteredElementCollector(doc).OfClass(View))
    name, i = base, 2
    while name.lower() in taken:
        name = "%s %d" % (base, i)
        i += 1
    return name


def new_drafting_view(doc, name):
    """A new drafting view called name (numbered if taken). Call inside a transaction."""
    vft = None
    for t in FilteredElementCollector(doc).OfClass(ViewFamilyType):
        if t.ViewFamily == ViewFamily.Drafting:
            vft = t
            break
    if vft is None:
        raise Exception("this project has no drafting view type")
    view = ViewDrafting.Create(doc, vft.Id)
    view.Name = unique_view_name(doc, name)
    return view


def ensure_work_plane(doc, view, tool):
    """Sections and elevations need a work plane to pick a point; give the view one on its own plane (part of the
    tool's Undo). None when done or not needed, otherwise the reason it failed."""
    if view.ViewType not in NEEDS_WORK_PLANE or view.SketchPlane is not None:
        return None

    def work():
        view.SketchPlane = SketchPlane.Create(doc, Plane.CreateByNormalAndOrigin(view.ViewDirection, view.Origin))
    return ec.commit(Transaction(doc, "%s - work plane" % tool), work)


def pick_start(uidoc, prompt):
    """The top-left start point picked in the active view; None if cancelled. Raises if Revit can't pick there."""
    try:
        return uidoc.Selection.PickPoint(ObjectSnapTypes.Endpoints | ObjectSnapTypes.Intersections |
                                         ObjectSnapTypes.Nearest, prompt)
    except OperationCanceledException:
        return None
