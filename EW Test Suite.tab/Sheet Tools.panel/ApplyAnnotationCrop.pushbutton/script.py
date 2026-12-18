# -*- coding: utf-8 -*-
# Apply Annotation Crop script - version v5
# v5 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per view
# v4 - views are changed 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v3 - cancel check reads "Cancel Apply Annotation Crop?" (Yes, Cancel / No, Continue)
# v1 - new: set the annotation crop of many views at once - one distance for every side, one per side, or copied
#      from another view
__title__ = "Apply\nAnnotation Crop v5"
__doc__ = ("Turns on the annotation crop of many views at once and sets how far it sits outside the crop region, as "
           "a distance on the sheet:\n"
           "- The same distance on every side\n"
           "- A different distance for each side (Top, Bottom, Left, Right)\n"
           "- Copied from another view\n\n"
           "Select viewports, views or sheets (a sheet stands for every view on it) first. With nothing selected, "
           "on a sheet you choose Select Single Instance / Select Multiple Instances and pick viewports; elsewhere "
           "you tick views in a list. Distances like 1/2\", 3/8 or 6mm (a plain number is inches); Revit's smallest "
           "is 1/8\". Views with their crop region off are skipped.")

from pyrevit import revit, forms, script
from Autodesk.Revit.DB import Viewport, ViewSheet
from Autodesk.Revit.UI.Selection import ObjectType
from Autodesk.Revit.Exceptions import OperationCanceledException

import ew_common as ec              # shared helpers (lib/ew_common.py)
import grid_bubbles as gb           # sides and distance reading (lib/grid_bubbles.py)
import annotation_crop as ac        # the annotation crop work (lib/annotation_crop.py)
import side_distances as sd         # the per-side distance window (lib/side_distances.py)

TITLE = "Apply Annotation Crop"
SAME = "The same distance on every side"
PER_SIDE = "A different distance for each side"
COPY = "Copy from another view"

doc = revit.doc
uidoc = revit.uidoc
cfg = script.get_config("ApplyAnnotationCrop")


def can_crop(view):
    try:
        return (not view.IsTemplate) and view.GetCropRegionShapeManager().CanHaveAnnotationCrop
    except Exception:
        return False


def pick_on_sheet(several, prompt):
    only_viewports = ec.PickFilter(lambda e: isinstance(e, Viewport))
    try:
        if several:
            refs = uidoc.Selection.PickObjects(ObjectType.Element, only_viewports, prompt + ", then Finish")
            return [doc.GetElement(doc.GetElement(r).ViewId) for r in refs]
        ref = uidoc.Selection.PickObject(ObjectType.Element, only_viewports, prompt)
        return [doc.GetElement(doc.GetElement(ref).ViewId)]
    except OperationCanceledException:
        return []


def pick_views():
    views = ac.views_from_selection(doc, uidoc)
    if views:
        return views
    if isinstance(doc.ActiveView, ViewSheet):
        several = ec.ask_single_or_multiple("Views whose annotation crop to set:")
        if several is None:
            return []
        return pick_on_sheet(several, "Pick the viewports whose annotation crop to set")
    return forms.select_views(title="%s: views to set" % TITLE, button_name="Next", multiple=True,
                              filterfunc=can_crop) or []


def pick_source():
    """The view to copy from, or None."""
    if isinstance(doc.ActiveView, ViewSheet):
        picked = pick_on_sheet(False, "Pick the viewport whose annotation crop to copy")
        return picked[0] if picked else None
    return forms.select_views(title="%s: copy from" % TITLE, button_name="Copy", multiple=False, filterfunc=can_crop)


def read_distance(text, side=None):
    value = gb.parse_offset(doc, text)
    if value is None or value < 0:
        ec.alert("Couldn't read '%s'%s as a distance." % (text, " (%s)" % side if side else ""), title=TITLE)
        return None
    return value


def ask_offsets():
    """({side: sheet feet}, [sides raised to the 1/8\" minimum]) or (None, None)."""
    modes = [SAME, PER_SIDE, COPY]
    last = cfg.get_option("mode", SAME)
    modes.sort(key=lambda m: m != last)
    mode = ec.choose(modes, message="Annotation crop distance outside the crop region:", tool=TITLE)
    if not mode:
        return None, None
    if mode == SAME:
        text = ec.ask_string(default=cfg.get_option("offset", '1/2"'), title=TITLE,
                                    prompt="Distance on the sheet from the crop region out to the annotation crop "
                                           "(e.g. 1/2\"; a plain number is inches):", tool=TITLE)
        if text is None:
            return None, None
        value = read_distance(text.strip())
        if value is None:
            return None, None
        cfg.offset = text.strip()
        offsets = dict((side, value) for side in gb.SIDES)
    elif mode == PER_SIDE:
        defaults = dict((side, cfg.get_option("offset_" + side.lower(), cfg.get_option("offset", '1/2"')))
                        for side in gb.SIDES)
        texts = sd.ask("%s: distance on each side" % TITLE,
                       "Distance on the sheet from the crop region out to the annotation crop, per side "
                       "(e.g. 1/2\"; a plain number is inches):", defaults, tool=TITLE)
        if texts is None:
            return None, None
        offsets = {}
        for side in gb.SIDES:
            value = read_distance(texts[side], side)
            if value is None:
                return None, None
            offsets[side] = value
            setattr(cfg, "offset_" + side.lower(), texts[side])
    else:
        source = pick_source()
        if source is None:
            return None, None
        try:
            offsets = ac.read_offsets(source)
        except Exception as ex:
            ec.alert("Couldn't read the annotation crop of %s:\n%s" % (source.Name, ex), title=TITLE)
            return None, None
    cfg.mode = mode
    script.save_config()
    raised = []
    for side in gb.SIDES:
        offsets[side], was_raised = ac.clamp(offsets[side])
        if was_raised:
            raised.append(side)
    return offsets, raised


def main():
    views = [v for v in pick_views() if v is not None]
    if not views:
        return
    offsets, raised = ask_offsets()
    if offsets is None:
        return
    failed = []

    def one(view):
        reason = ac.apply(view, offsets)
        if reason:
            failed.append("%s: %s" % (view.Name, reason))

    # one batch per view under a progress bar, one Undo; cancelling undoes it all
    done = ec.change_in_groups(doc, [(v.Name, [v]) for v in views], one, TITLE, "setting annotation crop")
    if done.cancelled:
        return
    if not done.ok:
        ec.alert("Nothing was changed:\n%s" % done.error, title=TITLE)
        return
    msg = "Annotation crop set on %d view(s): %s." % (
        len(views) - len(failed), ", ".join("%s %s" % (side, ec.format_length(doc, offsets[side])) for side in gb.SIDES))
    if raised:
        msg += "\n\n%s raised to Revit's smallest, 1/8\"." % ", ".join(raised)
    if failed:
        msg += "\n\nSkipped:\n" + "\n".join(failed)
    ec.alert(msg, title=TITLE)


main()
