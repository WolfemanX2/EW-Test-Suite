# -*- coding: utf-8 -*-
# Align Annotations script - version v2
# v2 - spacing distances are model distances in the active view, in the project's units (as a dimension in the view
#      reads, e.g. 2'-0"), not sheet distances; the text box width is still a size on the sheet
# v1 - new: align text notes, tags and generic annotations to each other (left / center / right / top / middle /
#      bottom) and space them center to center in a column, a row or a grid; asks each run which one stays put;
#      optionally gives every text note the same box width (widest, first picked, or typed)
__title__ = "Align\nAnnotations v2"
__doc__ = ("Lines up text notes, tags and generic annotations with each other and sets the spacing between them.\n\n"
           "Select them first, or pick them when asked (then Finish). Choose an alignment (Left, Center, Right, "
           "Top, Middle, Bottom, or none), then the spacing: a vertical stack, a horizontal row, a grid (both), "
           "or none. Spacing is center to center, as a distance in the active view in the project's units (what a "
           "dimension in the view would read, e.g. 2'-0\") - except along an edge you aligned to, where the edges are that distance apart.\n\n"
           "Text notes can also all get the same box width: the widest, the first picked, or a width you type "
           "(on the sheet). Revit sets a text note's height from its text, so only the width can be matched; tags "
           "and generic annotations keep their size.\n\n"
           "Each run asks which one stays put: the first picked (the rest follow in pick order) or the top-most / "
           "left-most (the rest follow in the order they sit now).\n\n"
           "Leaders are left out when measuring; tag leaders stay attached and text note arrows stay where they "
           "are. One Undo.")

from pyrevit import revit, script
from Autodesk.Revit.DB import Transaction, TransactionGroup, TextNote, ViewSchedule
from Autodesk.Revit.UI.Selection import ObjectType

import ew_common as ec              # shared helpers (lib/ew_common.py)
import annotation_align as aa       # the layout (lib/annotation_align.py)
import grid_bubbles as gb           # parse_offset: a size typed on the sheet - text width (lib/grid_bubbles.py)

TITLE = "Align Annotations"
NO_ALIGN = "No Alignment (spacing only)"
ALIGNS = [("Align Left", aa.LEFT), ("Align Center", aa.CENTER), ("Align Right", aa.RIGHT),
          ("Align Top", aa.TOP), ("Align Middle", aa.MIDDLE), ("Align Bottom", aa.BOTTOM), (NO_ALIGN, None)]
SPACINGS = [("Stack Vertically", aa.VERTICAL), ("Row Horizontally", aa.HORIZONTAL),
            ("Grid (Horizontal and Vertical)", aa.GRID), ("No Spacing (alignment only)", aa.NO_SPACING)]
WIDTHS = [("Keep Text Widths", aa.KEEP_WIDTH), ("Match Widest Text Note", aa.WIDEST),
          ("Match First Picked Text Note", aa.FIRST_WIDTH), ("Type a Width", aa.TYPED_WIDTH)]
ANCHORS = [("First Picked Stays Put", aa.FIRST_PICKED), ("Top-Most / Left-Most Stays Put", aa.TOP_LEFT)]

doc = revit.doc
uidoc = revit.uidoc
cfg = script.get_config("AlignAnnotations")


def in_view(el, view):
    try:
        return el.OwnerViewId == view.Id
    except Exception:
        return False


def get_annotations(view):
    """The annotations to work on, in pick order; None when the tool is cancelled."""
    pre = [doc.GetElement(i) for i in uidoc.Selection.GetElementIds()]
    pre = [e for e in pre if e is not None and aa.is_annotation(e) and in_view(e, view)]
    if len(pre) >= 2:
        return pre
    refs = ec.pick_or_cancel(lambda: uidoc.Selection.PickObjects(
        ObjectType.Element, ec.PickFilter(lambda e: aa.is_annotation(e) and in_view(e, view)),
        "Pick the text notes / tags / annotations in order, then Finish"), TITLE)
    if refs is None:
        return None
    out, seen = [], set()
    for r in refs:
        el = doc.GetElement(r)
        if el is not None and ec.eid_int(el.Id) not in seen:
            seen.add(ec.eid_int(el.Id))
            out.append(el)
    return out


def ask_model_distance(prompt, key, default):
    """A distance in the active view typed in the project's units (e.g. 2'-0"), in feet; None when cancelled."""
    while True:
        text = ec.ask_string(default=cfg.get_option(key, default), title=TITLE, prompt=prompt, tool=TITLE)
        if text is None:
            return None
        value = ec.parse_length(doc, text.strip())
        if value is not None and value >= 0:
            setattr(cfg, key, text.strip())
            return value
        ec.alert("Couldn't read '%s' as a distance." % text, title=TITLE)


def ask_sheet_distance(prompt, key, default):
    """A size on the sheet typed by the user (1/2", 3/8, 6mm; a plain number is inches), in sheet feet; None when
    cancelled. Used for the text box width, which Revit keeps as a size on the sheet."""
    while True:
        text = ec.ask_string(default=cfg.get_option(key, default), title=TITLE, prompt=prompt, tool=TITLE)
        if text is None:
            return None
        value = gb.parse_offset(doc, text.strip())
        if value is not None and value >= 0:
            setattr(cfg, key, text.strip())
            return value
        ec.alert("Couldn't read '%s' as a distance." % text, title=TITLE)


def ask_columns():
    while True:
        text = ec.ask_string(default=cfg.get_option("columns", "2"), title=TITLE,
                             prompt="Number of columns in the grid:", tool=TITLE)
        if text is None:
            return None
        try:
            n = int(text.strip())
            if n >= 1:
                cfg.columns = str(n)
                return n
        except ValueError:
            pass
        ec.alert("Type a whole number of columns (1 or more).", title=TITLE)


def inches(feet):
    """A sheet distance as inches, e.g. 2.25\"."""
    return '%g"' % round(feet * 12.0, 3)


def ordered(choices, last):
    """Labels with the one used last first."""
    return [label for label, value in sorted(choices, key=lambda c: c[1] != last)]


def main():
    view = doc.ActiveView
    if view is None or isinstance(view, ViewSchedule) or view.IsTemplate:
        ec.alert("Open the view or sheet holding the annotations, then run %s again." % TITLE, title=TITLE)
        return

    els = get_annotations(view)
    if els is None:
        return
    if len(els) < 2:
        ec.alert("Select at least two text notes, tags or annotations in this view.", title=TITLE)
        return

    align_label = ec.choose([label for label, _v in ALIGNS], message="%s: line them up by" % TITLE, tool=TITLE)
    if not align_label:
        return
    align = dict(ALIGNS)[align_label]

    # suggest the spacing that goes with the alignment: a column for left / center / right, a row for top / ...
    suggested = aa.VERTICAL if align in aa.HORIZONTAL_ALIGN else (aa.HORIZONTAL if align in aa.VERTICAL_ALIGN
                                                                    else cfg.get_option("spacing", aa.VERTICAL))
    spacing_label = ec.choose(ordered(SPACINGS, suggested), message="Spacing (center to center):", tool=TITLE)
    if not spacing_label:
        return
    spacing = dict(SPACINGS)[spacing_label]

    notes = [e for e in els if isinstance(e, TextNote)]
    width_mode, typed_width = aa.KEEP_WIDTH, None
    if notes:
        width_label = ec.choose(ordered(WIDTHS, cfg.get_option("width_mode", aa.KEEP_WIDTH)),
                                message="Text box width (height follows the text):", tool=TITLE)
        if not width_label:
            return
        width_mode = dict(WIDTHS)[width_label]
        if width_mode == aa.TYPED_WIDTH:
            typed_width = ask_sheet_distance("Text box width on the sheet (e.g. 2\"; a plain number is inches):", "width",
                                             '2"')
            if typed_width is None:
                return
        cfg.width_mode = width_mode

    if align is None and spacing == aa.NO_SPACING and width_mode == aa.KEEP_WIDTH:
        ec.alert("Nothing to do: choose an alignment, a spacing or a text width.", title=TITLE)
        return

    h = v = 0.0
    columns = 1
    if spacing in (aa.VERTICAL, aa.GRID):
        v = ask_model_distance("Vertical spacing in the view, center to center (e.g. 2'-0\"):", "v_model", "2'-0\"")
        if v is None:
            return
    if spacing in (aa.HORIZONTAL, aa.GRID):
        h = ask_model_distance("Horizontal spacing in the view, center to center (e.g. 8'-0\"):", "h_model", "8'-0\"")
        if h is None:
            return
    if spacing == aa.GRID:
        columns = ask_columns()
        if columns is None:
            return

    anchor = aa.FIRST_PICKED
    if align is not None or spacing != aa.NO_SPACING:        # nothing moves when only the widths change
        anchor_label = ec.choose(ordered(ANCHORS, cfg.get_option("anchor", aa.FIRST_PICKED)),
                                 message="Which one stays put?", tool=TITLE)
        if not anchor_label:
            return
        anchor = dict(ANCHORS)[anchor_label]
        cfg.anchor = anchor
    cfg.spacing = spacing
    script.save_config()

    group = TransactionGroup(doc, TITLE)
    group.Start()
    try:
        summary = run(view, els, notes, width_mode, typed_width, align, spacing, h, v, columns, anchor)
    finally:
        if group.HasStarted() and not group.HasEnded():
            group.Assimilate()          # one Undo for the widths and the moves
    if summary:
        ec.alert(summary[0], title=TITLE, sub_msg=summary[1] or None)


def run(view, els, notes, width_mode, typed_width, align, spacing, h, v, columns, anchor):
    """Sets the widths, then measures and moves. (message, details) for the summary."""
    sized = 0
    width = aa.target_width([n.Width for n in notes], width_mode, typed_width)
    if width is not None:
        def set_widths():
            for n in notes:
                aa.set_width(n, width)
        error = ec.commit(Transaction(doc, "%s - text widths" % TITLE), set_widths)
        if error:
            return ("Nothing was changed:\n%s" % error, None)
        sized = len(notes)
    if align is None and spacing == aa.NO_SPACING:
        return ("Set the width of %d text note(s) to %s." % (sized, inches(width)), None)

    rects = ec.annotation_rects(doc, view, els, "%s - measure" % TITLE)
    work_on = [e for e in els if rects.get(ec.eid_int(e.Id)) is not None]
    skipped = len(els) - len(work_on)
    if len(work_on) < 2:
        return ("Couldn't measure enough of the selected annotations in this view.", None)
    moves = aa.layout([rects[ec.eid_int(e.Id)] for e in work_on], align, spacing, h, v, columns, anchor)

    right, up = view.RightDirection, view.UpDirection
    moved, failed = [], []

    def work():
        for el, (dx, dy) in zip(work_on, moves):
            if abs(dx) < 1e-9 and abs(dy) < 1e-9:
                continue
            try:
                aa.move(doc, el, right.Multiply(dx) + up.Multiply(dy))
                moved.append(el)
            except Exception as ex:
                failed.append("%s [%d]: %s" % (el.Name, ec.eid_int(el.Id), ex))

    error = ec.commit(Transaction(doc, TITLE), work)
    if error:
        return ("Nothing was moved:\n%s" % error, None)
    msg = "Moved %d of %d annotation(s)." % (len(moved), len(work_on))
    if sized:
        msg += "\nSet the width of %d text note(s) to %s." % (sized, inches(width))
    details = []
    if skipped:
        details.append("%d couldn't be measured in this view and were left alone." % skipped)
    if failed:
        details.append("Couldn't move:\n" + "\n".join(failed[:10]))
    return (msg, "\n\n".join(details))

main()
