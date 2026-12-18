# -*- coding: utf-8 -*-
# Duplicate Tags script - version v3
# v3 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per tag family
# v2 - duplicate tags are deleted 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v1 - new: finds elements tagged more than once with the same tag family in the active view, and deletes all but
#      one of the tags whose heads overlap (pinned first, then the oldest or newest is kept)
__title__ = "Duplicate\nTags v3"
__doc__ = ("Finds and deletes duplicate, overlapping tags in the active view.\n\n"
           "An element tagged more than once with the same tag family (any type of it) whose tag heads overlap "
           "keeps one tag and the others are deleted. Leaders are ignored when checking overlap.\n\n"
           "Check the entire current view, or Select Single Instance / Select Multiple Instances (an element or "
           "its tag). Choose which tag to keep (a pinned tag is always kept first), review the list, then "
           "Delete. Duplicates that don't overlap are only listed, and can be selected to look at.\n\n"
           "Element, room, space and area tags; tags on linked elements are included when checking the whole view.")

from pyrevit import revit, forms, script
from Autodesk.Revit.DB import ElementId, CategoryType, ViewSheet, ViewSchedule
from Autodesk.Revit.UI.Selection import ObjectType
from System.Collections.Generic import List

import ew_common as ec              # shared helpers (lib/ew_common.py)
import duplicate_tags as dt         # the duplicate / overlap search (lib/duplicate_tags.py)

TITLE = "Duplicate Tags"
WHOLE_VIEW = "Entire Current View"
KEEP_CHOICES = [("Keep Oldest Tag", dt.KEEP_OLDEST), ("Keep Newest Tag", dt.KEEP_NEWEST)]
SELECT_APART, CLOSE = "Select Them", "Close"

doc = revit.doc
uidoc = revit.uidoc
cfg = script.get_config("DuplicateTags")


def is_model_element(el):
    """Something a tag can be hosted to (a model element, not an annotation)."""
    try:
        return el.Category is not None and el.Category.CategoryType == CategoryType.Model
    except Exception:
        return False


def select(ids):
    uidoc.Selection.SetElementIds(List[ElementId]([i if isinstance(i, ElementId) else ec.element_id(i)
                                                   for i in ids]))


def pick_hosts():
    """None for the entire view; otherwise the set of element ids (int) picked, with their nested families -
    picked elements and their tags are highlighted. False when the user cancels the tool."""
    scope = ec.choose([WHOLE_VIEW, ec.SELECT_SINGLE, ec.SELECT_MULTIPLE],
                      message="%s: where to look for duplicate tags?" % TITLE, tool=TITLE)
    if not scope:
        return False
    if scope == WHOLE_VIEW:
        return None
    flt = ec.PickFilter(is_model_element)
    if scope == ec.SELECT_SINGLE:
        ref = ec.pick_or_cancel(lambda: uidoc.Selection.PickObject(
            ObjectType.Element, flt, "Pick an element (or one of its tags)"), TITLE)
        refs = [ref] if ref is not None else None
    else:
        refs = ec.pick_or_cancel(lambda: uidoc.Selection.PickObjects(
            ObjectType.Element, flt, "Pick elements (or their tags), then Finish"), TITLE)
    if not refs:
        return False
    picked = [ec.resolve_pick(doc.GetElement(r), is_model_element) for r in refs]
    picked = [p for p in picked if p is not None]
    if not picked:
        return False
    ids = ec.with_tags(doc, picked, doc.ActiveView)     # the elements, nested families and their tags
    select(ids)                                         # highlight the pick with its tags
    return set(ec.eid_int(i) for i in ids)


def main():
    view = doc.ActiveView
    if view is None or isinstance(view, (ViewSheet, ViewSchedule)) or view.IsTemplate:
        ec.alert("Open the view whose tags to check (a plan, section, elevation, 3D or drafting view), then run "
                 "%s again." % TITLE, title=TITLE)
        return

    hosts = pick_hosts()
    if hosts is False:
        return

    last = cfg.get_option("keep", dt.KEEP_OLDEST)
    labels = [label for label, value in sorted(KEEP_CHOICES, key=lambda c: c[1] != last)]
    keep_label = ec.choose(labels, message="Which tag to keep in each overlapping set? (a pinned tag is kept first)",
                           tool=TITLE)
    if not keep_label:
        return
    keep = dict(KEEP_CHOICES)[keep_label]
    cfg.keep = keep
    script.save_config()

    groups, apart = dt.find(doc, view, keep, hosts)

    if not groups:
        msg = "No overlapping duplicate tags found in %s." % ("the picked elements" if hosts else "this view")
        report_apart(msg, apart)
        return

    for g in groups:
        g.name = "%s  -  %s: %d overlapping, delete %d" % (g.host, g.family, len(g.delete) + 1, len(g.delete))
    items = [forms.TemplateListItem(g, checked=True, name_attr="name") for g in groups]
    picked = ec.select_from_list(items, title="%s: tag sets to clean up (one tag of each is kept)" % TITLE,
                                 multiselect=True, button_name="Delete", tool=TITLE, width=900)
    if not picked:
        return

    doomed = [i for g in picked for i in g.delete]

    # one batch per tag family under a progress bar (over 300 tags in parts, after a warning) - one Undo;
    # cancelling undoes it all
    by_family = ec.group_by([(g.family, i) for g in picked for i in g.delete], lambda job: job[0])
    done = ec.change_in_groups(doc, by_family, lambda job: doc.Delete(ec.element_id(job[1])), TITLE, "deleting tags")
    if done.cancelled:
        return
    if not done.ok:
        ec.alert("Nothing was deleted:\n%s" % done.error, title=TITLE)
        return
    select([g.keep for g in picked])                    # the tags that stay
    msg = "Deleted %d duplicate tag(s) on %d element(s); the remaining tag of each is selected." \
          % (len(doomed), len(picked))
    report_apart(msg, apart)


def report_apart(msg, apart):
    """The summary, plus the duplicates that don't overlap (left alone) with the option to select them."""
    if not apart:
        ec.alert(msg, title=TITLE)
        return
    lines = ["%s  -  %s x %d" % (host, fam, len(ids)) for host, fam, ids in apart[:15]]
    if len(apart) > 15:
        lines.append("... and %d more" % (len(apart) - 15))
    answer = ec.alert(msg, title=TITLE, options=[SELECT_APART, CLOSE],
                      sub_msg="%d element(s) have the same tag family more than once without overlapping (left "
                              "alone):\n%s" % (len(apart), "\n".join(lines)))
    if answer == SELECT_APART:
        select([i for _h, _f, ids in apart for i in ids])


main()
