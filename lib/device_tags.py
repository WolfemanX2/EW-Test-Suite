# -*- coding: utf-8 -*-
# device_tags module - version v4
# Change log (last change first):
#   v4 - Batches by group - Auto Circuit SLC v16 / NAC v15 / Voice v15, VESDA Sampling Address v28: offer() tags one
#         batch per group_of(el) - a circuit, a detector (over 300 in parts, after a warning).
#   v3 - Project rule (progress bar, max 10 at a time) - Auto Circuit SLC v15 / NAC / Voice, VESDA Sampling Address:
#        offer() tags 10 devices per transaction under a progress bar (ew_common.change_in_batches, one Undo);
#        the view's existing tags are read once (existing_tags) instead of once per device; tag_one tags one.
#   v2 - Auto Circuit - SLC / NAC / Voice: cancel check: closing or Esc on a popup that ends the tool asks 'Cancel
#        <tool>?' (Cancel the Tool / Go Back) first, via ew_common's choose / select_from_list / ask_string /
#        pick_or_cancel / until_answered.
#   v1 - Auto Circuit - SLC v11 / NAC v10 / Voice v10, VESDA Sampling Address v4: new - after addressing, ask
#        whether to tag the addressed devices with the tag set in the tool's config; elements that already have
#        that tag in the view are skipped.
"""Tagging the devices an addressing tool has just addressed. Shared by every addressing tool.

After addressing, offer() asks whether to tag the addressed devices in the active view (pyRevit's option bar, no
warning sound). The tag type comes from the tool's config, saved as its 'Family : Type' label so it works in every
project where a tag of that name is loaded. If none is set (or it isn't loaded here) the user picks one, and it is
saved back to the config. An element that already has a tag of that type hosted to it in the view is left alone.
Tags are placed on the element's insertion point (or the middle of its box), horizontal, without a leader. One Undo.

Tag categories     TAG_CATEGORIES {element category: its tag category}; multi-category tags fit everything
tag_labels         'Family : Type' labels of the tag types loaded for some element categories
find_tag_type      the loaded tag type with a label, or None
has_tag            True if the element already has a tag of that type in the view
place_tags         tag elements in a view (call inside a transaction): {"placed", "already", "failed"}
tag_one / existing_tags   tag one element / the view's tags read once (offer tags one batch per group_of)
offer              the whole question -> tag -> report flow"""
from Autodesk.Revit.DB import (BuiltInCategory, FamilySymbol, FilteredElementCollector, IndependentTag, Reference,
                               TagOrientation, LocationPoint)

import ew_common as ec        # shared helpers (lib/ew_common.py)

FIRE_ALARM = int(BuiltInCategory.OST_FireAlarmDevices)
PIPE_FITTING = int(BuiltInCategory.OST_PipeFitting)
PIPE_ACCESSORY = int(BuiltInCategory.OST_PipeAccessory)
TAG_CATEGORIES = {
    FIRE_ALARM: BuiltInCategory.OST_FireAlarmDeviceTags,
    PIPE_FITTING: BuiltInCategory.OST_PipeFittingTags,
    PIPE_ACCESSORY: BuiltInCategory.OST_PipeAccessoryTags,
}
CATEGORY_NAMES = {FIRE_ALARM: "Fire Alarm Device", PIPE_FITTING: "Pipe Fitting", PIPE_ACCESSORY: "Pipe Accessory"}
NONE_LABEL = "(none - ask when tagging)"
TAG_YES = "Tag them"
TAG_NO = "Don't tag"
# Views a tag can't go in
NO_TAG_VIEWS = set(str(v) for v in ("DrawingSheet", "Schedule", "Legend", "DraftingView", "Report",
                                    "ProjectBrowser", "SystemBrowser", "Internal", "Undefined", "Rendering",
                                    "Walkthrough", "ColumnSchedule", "PanelSchedule", "CostReport",
                                    "LoadsReport", "PresureLossReport"))


def category_of(el):
    try:
        return ec.eid_int(el.Category.Id)
    except Exception:
        return None


def label_of(symbol):
    """'Family : Type' of a tag type."""
    try:
        return u"%s : %s" % (symbol.Family.Name, ec.type_name(symbol))
    except Exception:
        return ec.type_name(symbol)


def _tag_symbols(doc, element_categories):
    cats = set([int(BuiltInCategory.OST_MultiCategoryTags)])
    for c in element_categories:
        if c in TAG_CATEGORIES:
            cats.add(int(TAG_CATEGORIES[c]))
    out = []
    for s in FilteredElementCollector(doc).OfClass(FamilySymbol):
        try:
            if ec.eid_int(s.Category.Id) in cats:
                out.append(s)
        except Exception:
            pass
    return out


def tag_labels(doc, element_categories):
    """Sorted labels of the tag types loaded that can tag the element categories (their own tags and multi-
    category tags)."""
    return sorted(set(label_of(s) for s in _tag_symbols(doc, element_categories)), key=lambda t: t.lower())


def find_tag_type(doc, label, element_categories):
    if not label:
        return None
    wanted = label.strip().lower()
    for s in _tag_symbols(doc, element_categories):
        if label_of(s).lower() == wanted:
            return s
    return None


def has_tag(doc, view, el, tag_type_id):
    """True if el (or the family it is nested in) already has a tag of that type in the view."""
    own = set([ec.eid_int(el.Id), ec.eid_int(ec.root_element(el).Id)])
    want = ec.eid_int(tag_type_id)
    for tag in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag):
        try:
            if ec.eid_int(tag.GetTypeId()) != want:
                continue
        except Exception:
            continue
        if any(ec.eid_int(h.Id) in own for h in ec.tagged_hosts(tag)):
            return True
    return False


def _point(el, view):
    try:
        loc = el.Location
        if isinstance(loc, LocationPoint):
            return loc.Point
    except Exception:
        pass
    box = el.get_BoundingBox(view) or el.get_BoundingBox(None)
    if box is None:
        return None
    return (box.Min + box.Max) / 2.0


def can_tag_in(view):
    try:
        if view.IsTemplate:
            return False
        return str(view.ViewType) not in NO_TAG_VIEWS
    except Exception:
        return False


def existing_tags(doc, view):
    """{tag type id (int): set of tagged element ids (int, with the families they are nested in)} in the view."""
    out = {}
    for tag in FilteredElementCollector(doc, view.Id).OfClass(IndependentTag):
        try:
            want = ec.eid_int(tag.GetTypeId())
        except Exception:
            continue
        for h in ec.tagged_hosts(tag):
            out.setdefault(want, set()).update([ec.eid_int(h.Id), ec.eid_int(ec.root_element(h).Id)])
    return out


def tag_one(doc, view, el, tag_type, tagged=None):
    """Tag el with tag_type in the view (call inside a transaction): 'placed', 'already', or the reason it couldn't.
    tagged: existing_tags(doc, view), read once for many elements (else the view is searched for this one)."""
    if tag_type is None:
        return "no tag set for its category"
    if tagged is not None:
        own = set([ec.eid_int(el.Id), ec.eid_int(ec.root_element(el).Id)])
        if own & tagged.get(ec.eid_int(tag_type.Id), set()):
            return "already"
    elif has_tag(doc, view, el, tag_type.Id):
        return "already"
    point = _point(el, view)
    if point is None:
        return "no location"
    try:
        if not tag_type.IsActive:
            tag_type.Activate()
        IndependentTag.Create(doc, tag_type.Id, view.Id, Reference(el), False, TagOrientation.Horizontal, point)
        return "placed"
    except Exception as ex:
        return "%s" % ex


def _unique(elements):
    out, seen = [], set()
    for el in elements:
        if el is not None and ec.eid_int(el.Id) not in seen:
            seen.add(ec.eid_int(el.Id))
            out.append(el)
    return out


def _sort_results(pairs):
    out = {"placed": [], "already": [], "failed": []}
    for el, what in pairs:
        if what in ("placed", "already"):
            out[what].append(el)
        else:
            out["failed"].append((el, what))
    return out


def place_tags(doc, view, elements, tag_type_for):
    """Tag each element with tag_type_for(el) (a tag type, or None to skip it) in the view. Call inside a
    transaction. {"placed": [el], "already": [el], "failed": [(el, reason)]}."""
    tagged = existing_tags(doc, view)
    return _sort_results([(el, tag_one(doc, view, el, tag_type_for(el), tagged)) for el in _unique(elements)])


def _choose(doc, cat, title):
    labels = tag_labels(doc, [cat])
    if not labels:
        ec.alert("No %s tags (or multi-category tags) are loaded in this project, so nothing was tagged."
                 % CATEGORY_NAMES.get(cat, "matching"), title=title)
        return None
    return ec.select_from_list(labels, title="%s: tag for %s devices" % (title, CATEGORY_NAMES.get(cat, "")),
                               multiselect=False, button_name="Use this tag", tool=title)


def offer(doc, uidoc, elements, labels, title, config_name, save_label=None, group_of=None):
    """Ask whether to tag the elements (addressed this run) in the active view, then tag them.

    group_of(el): the batch an element is tagged in (a circuit, a detector); all in one batch without it.
    labels {element category id: saved tag label or None}; save_label(category id, label) saves a tag picked here
    back to the config (it is asked for when none is set or it isn't loaded). Returns the result of place_tags,
    or None if nothing was tagged."""
    elements = [e for e in elements if e is not None]
    if not elements:
        return None
    view = doc.ActiveView
    cats = []
    for el in elements:
        c = category_of(el)
        if c not in cats:
            cats.append(c)
    named = [labels.get(c) for c in cats if labels.get(c)]
    which = (" with " + ", ".join(named)) if named else " (choose the tag next; set it in %s)" % config_name
    answer = ec.choose(
        [TAG_YES, TAG_NO], tool=title, message="Tag the %d addressed device%s in this view%s?"
                                   % (len(elements), "" if len(elements) == 1 else "s", which))
    if answer != TAG_YES:
        return None
    if not can_tag_in(view):
        ec.alert("Tags can't be placed in this view (%s). Open a plan, ceiling plan or section and run the tool again."
                 % view.ViewType, title=title)
        return None

    types = {}
    for c in cats:
        t = find_tag_type(doc, labels.get(c), [c])
        if t is None:
            if labels.get(c):
                ec.alert("The tag set in %s, %s, isn't loaded in this project. Choose another."
                         % (config_name, labels.get(c)), title=title)
            picked = _choose(doc, c, title)
            if not picked:
                return None
            t = find_tag_type(doc, picked, [c])
            if save_label is not None and t is not None:
                try:
                    save_label(c, picked)
                except Exception:
                    pass
        types[c] = t

    tagged = existing_tags(doc, view)
    todo = _unique(elements)
    groups = ec.group_by(todo, group_of) if group_of else [("devices", todo)]
    done = ec.change_in_groups(doc, groups, lambda el: (el, tag_one(doc, view, el, types.get(category_of(el)),
                                                                    tagged)),
                               title, "tagging devices", name="%s - Tag Devices" % title)
    if done.cancelled:
        return None
    if not done.ok:
        ec.alert("No tags were placed: %s" % done.error, title=title)
        return None
    holder = {"result": _sort_results(done.results)}
    result = holder["result"]
    lines = ["Tagged %d device%s." % (len(result["placed"]), "" if len(result["placed"]) == 1 else "s")]
    if result["already"]:
        lines.append("%d already had that tag in this view and were left as they are." % len(result["already"]))
    if result["failed"]:
        lines.append("%d couldn't be tagged:" % len(result["failed"]))
        lines += ["  element %d: %s" % (ec.eid_int(el.Id), why) for el, why in result["failed"][:15]]
    ec.alert("\n".join(lines), title=title)
    return result
