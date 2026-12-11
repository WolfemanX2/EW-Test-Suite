# -*- coding: utf-8 -*-
# annotation_crop module - version v1
# Change log (last change first):
#   v1 - Apply Annotation Crop v1: new - read / set the annotation crop offsets of views, and views from the selection.
"""Annotation crop offsets for Apply Annotation Crop (Sheet Tools panel).

Offsets are distances on the sheet (Revit's "view units": the API multiplies them by the view scale itself), from
the model crop region out to the annotation crop, one per side; Revit's smallest is 1/8".

clamp          an offset raised to Revit's minimum; (value, raised?)
read_offsets   {side: offset} of a view
apply          turns a view's annotation crop on and sets its offsets (inside a transaction): None or the reason
views_from_selection   views from the selection: viewports, sheets (their views) and views in the Project Browser
"""
from grid_bubbles import TOP, BOTTOM, LEFT, RIGHT, SIDES

MIN_OFFSET = 1.0 / 96.0            # 1/8" on the sheet, in feet: Revit's smallest annotation crop offset
_PROPS = {TOP: "TopAnnotationCropOffset", BOTTOM: "BottomAnnotationCropOffset",
          LEFT: "LeftAnnotationCropOffset", RIGHT: "RightAnnotationCropOffset"}


def clamp(value):
    """(value, raised): value raised to Revit's 1/8" minimum when smaller."""
    if value < MIN_OFFSET - 1e-9:
        return MIN_OFFSET, True
    return value, False


def read_offsets(view):
    """{side: offset in sheet feet} of the view's annotation crop."""
    mgr = view.GetCropRegionShapeManager()
    return dict((side, getattr(mgr, _PROPS[side])) for side in SIDES)


def apply(view, offsets):
    """Turns on view's annotation crop and sets its offsets (sheet feet, {side: value}; already clamped).
    Inside a transaction. None if done, otherwise the reason it couldn't."""
    from Autodesk.Revit.DB import BuiltInParameter
    try:
        mgr = view.GetCropRegionShapeManager()
        if not mgr.CanHaveAnnotationCrop:
            return "this kind of view has no annotation crop"
        if not view.CropBoxActive:
            return "its crop region is off"
        p = view.get_Parameter(BuiltInParameter.VIEWER_ANNOTATION_CROP_ACTIVE)
        if p is not None and not p.IsReadOnly and p.AsInteger() != 1:
            p.Set(1)
        for side in SIDES:
            setattr(mgr, _PROPS[side], offsets[side])
    except Exception as ex:
        return str(ex)
    return None


def views_from_selection(doc, uidoc):
    """The views behind the selection: a viewport's view, every view on a selected sheet, and views selected in the
    Project Browser - each once, in selection order."""
    from Autodesk.Revit.DB import Viewport, ViewSheet, View
    out, seen = [], set()

    def add(view):
        if view is not None and view.UniqueId not in seen:
            seen.add(view.UniqueId)
            out.append(view)

    for i in uidoc.Selection.GetElementIds():
        el = doc.GetElement(i)
        if isinstance(el, Viewport):
            add(doc.GetElement(el.ViewId))
        elif isinstance(el, ViewSheet):
            for vid in el.GetAllPlacedViews():
                add(doc.GetElement(vid))
        elif isinstance(el, View):
            add(el)
    return out
