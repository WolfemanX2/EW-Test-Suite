# -*- coding: utf-8 -*-
# line_patterns module - version v2
# Change log (last change first):
#   v2 - Line Audit v12: pattern_uses (how many line / object style settings use each pattern); delete_patterns
#        takes replacement None for patterns nothing uses (no switching).
#   v1 - Line Audit v11: new - line pattern editing for the Line Patterns tab: segment rules and typed lengths,
#        create / edit / duplicate / delete / merge (anything using a deleted pattern - line styles and object
#        styles - switches to the pattern kept).
"""Line patterns for the Template Cleanup tools: checking and editing them. Reading them (LinePattern,
read_patterns), their text (segments_text, inches_text) and preview (dash_array) are in line_styles.py.

Segments are [(kind, length in feet)], kind 'Dash', 'Space' or 'Dot' (a dot has no length).

DASH, SPACE, DOT          the segment kinds
DEFAULT_SEGMENTS          Dash 1/4", Space 1/8" - a new pattern starts with this
parse_inches(text)        a length typed in inches ('1/8"', '1 1/4', '0.125', '3mm'), in feet; None if unreadable
check_segments(segs)      why Revit wouldn't take these segments, or None
check_pattern_name(name, patterns, exempt)   why a pattern can't be called name, or None

Changing the project (each inside a transaction; each returns {'changed', 'deleted', 'problems'}):
create_pattern(doc, name, segs)
edit_pattern(doc, pattern, name, segs)       name None = keep, segs None = keep
duplicate_pattern(doc, pattern, name)
pattern_uses(doc)                         {pattern id number: line / object style settings using it}
delete_patterns(doc, patterns, replacement)  uses switch to replacement (a LinePattern; Solid allowed) first;
                                             None when nothing uses them
merge_patterns(doc, keeper, others, new_name)
"""
import re

import line_styles as ls

DASH, SPACE, DOT = "Dash", "Space", "Dot"
DEFAULT_SEGMENTS = [(DASH, 0.25 / 12.0), (SPACE, 0.125 / 12.0)]
MIN_LENGTH = 1.0 / 256.0 / 12.0         # feet - shorter dashes / spaces aren't allowed


# ---------- Checks (no Revit) ----------
def parse_inches(text):
    """A length typed in inches on paper - 1/8", 1 1/4, 0.125, 1.5in, 3mm - in feet. None if unreadable."""
    t = (text or "").strip().lower().replace("inches", "").replace("inch", "").replace("in", "")
    t = t.replace('"', "").strip()
    try:
        if t.endswith("mm"):
            return float(t[:-2]) / 304.8
        m = re.match(r"^(\d+(?:\.\d+)?)?\s*(?:(\d+)\s*/\s*(\d+))?$", t)
        if not m or (m.group(1) is None and m.group(2) is None):
            return None
        inches = float(m.group(1) or 0)
        if m.group(2) is not None:
            if float(m.group(3)) == 0:
                return None
            inches += float(m.group(2)) / float(m.group(3))
        return inches / 12.0
    except ValueError:
        return None


def check_segments(segs):
    """Why Revit wouldn't take these segments (None if fine): a dash or dot first, then a space, alternating, so an
    even number; dashes and spaces at least 1/256"."""
    if not segs:
        return "A pattern needs at least one dash or dot and one space."
    if len(segs) % 2:
        return "A pattern needs a space after every dash or dot (an even number of segments)."
    for i, (kind, length) in enumerate(segs):
        want_space = i % 2 == 1
        if want_space and kind != SPACE:
            return "Segment %d must be a space (dashes / dots and spaces alternate)." % (i + 1)
        if not want_space and kind not in (DASH, DOT):
            return "Segment %d must be a dash or a dot (dashes / dots and spaces alternate)." % (i + 1)
        if kind != DOT and length < MIN_LENGTH - 1e-12:
            return "Segment %d (%s) is too short - at least 1/256\"." % (i + 1, kind)
    return None


def check_pattern_name(name, patterns, exempt):
    """Why a pattern can't be called name (None if it can). patterns: every LinePattern; exempt: those whose names
    are free to reuse (the one being renamed, the ones being merged)."""
    name = (name or u"").strip()
    if not name:
        return "The name can't be blank."
    bad = sorted(set(c for c in name if c in ls.BAD_CHARS))
    if bad:
        return "The name can't contain %s" % " ".join(bad)
    if name.lower() == ls.SOLID.lower():
        return "Solid is Revit's own pattern name."
    free = set(id(p) for p in exempt)
    for p in patterns:
        if id(p) not in free and p.name.lower() == name.lower():
            return "Another line pattern is already called '%s'." % p.name
    return None


# ---------- Changing the project (Revit) ----------
def _result():
    return {"changed": 0, "deleted": [], "problems": []}


def _revit_segments(segs):
    from Autodesk.Revit.DB import LinePatternSegment, LinePatternSegmentType
    from System.Collections.Generic import List
    out = List[LinePatternSegment]()
    for kind, length in segs:
        out.Add(LinePatternSegment(getattr(LinePatternSegmentType, kind), 0.0 if kind == DOT else float(length)))
    return out


def _element(doc, pattern):
    from ew_common import element_id
    return doc.GetElement(element_id(pattern.pattern_id)) if pattern.pattern_id is not None else None


def create_pattern(doc, name, segs):
    from Autodesk.Revit.DB import LinePattern as RevitPattern, LinePatternElement
    result = _result()
    lp = RevitPattern(name)
    lp.SetSegments(_revit_segments(segs))
    LinePatternElement.Create(doc, lp)
    result["changed"] += 1
    return result


def edit_pattern(doc, pattern, name=None, segs=None):
    result = _result()
    if pattern.builtin:
        result["problems"].append(u"'%s' is Revit's own pattern and can't be changed." % pattern.name)
        return result
    el = _element(doc, pattern)
    if el is None:
        result["problems"].append(u"'%s' is no longer in the project." % pattern.name)
        return result
    lp = el.GetLinePattern()
    if segs is not None:
        lp.SetSegments(_revit_segments(segs))
    if name and name != pattern.name:
        lp.Name = name
    el.SetLinePattern(lp)
    if name and name != pattern.name and el.Name != name:
        try:
            el.Name = name
        except Exception as ex:
            result["problems"].append(u"Couldn't rename '%s' to '%s': %s" % (pattern.name, name, ex))
    result["changed"] += 1
    return result


def duplicate_pattern(doc, pattern, name):
    """A copy of pattern called name (Solid has no segments: the copy starts from DEFAULT_SEGMENTS)."""
    return create_pattern(doc, name, pattern.segments or DEFAULT_SEGMENTS)


def _categories(doc):
    """Every category and subcategory in the project (object styles, line styles ...)."""
    for cat in doc.Settings.Categories:
        yield cat
        try:
            for sub in cat.SubCategories:
                yield sub
        except Exception:
            pass


def pattern_uses(doc):
    """{pattern ElementId number: how many category / subcategory settings (projection and cut) use it} - line styles
    and object styles. View and filter overrides aren't counted."""
    from Autodesk.Revit.DB import GraphicsStyleType
    from ew_common import eid_int
    out = {}
    for cat in _categories(doc):
        for gst in (GraphicsStyleType.Projection, GraphicsStyleType.Cut):
            try:
                n = eid_int(cat.GetLinePatternId(gst))
            except Exception:
                continue
            out[n] = out.get(n, 0) + 1
    return out


def switch_uses(doc, old_ids, new_id):
    """Every category / subcategory (projection and cut) using one of old_ids (ElementId numbers) switches to new_id
    (an ElementId). Returns how many were switched."""
    from Autodesk.Revit.DB import GraphicsStyleType
    from ew_common import eid_int
    n = 0
    for cat in _categories(doc):
        for gst in (GraphicsStyleType.Projection, GraphicsStyleType.Cut):
            try:
                if eid_int(cat.GetLinePatternId(gst)) in old_ids:
                    cat.SetLinePatternId(new_id, gst)
                    n += 1
            except Exception:
                pass
    return n


def _target_id(doc, pattern):
    from Autodesk.Revit.DB import LinePatternElement
    from ew_common import element_id
    if pattern.name == ls.SOLID or pattern.pattern_id is None:
        return LinePatternElement.GetSolidPatternId()
    return element_id(pattern.pattern_id)


def _switch_and_delete(doc, patterns, target_id, result):
    """target_id None: nothing is switched (for patterns nothing uses)."""
    from ew_common import element_id
    doomed = [p for p in patterns if not p.builtin and p.pattern_id is not None]
    for p in patterns:
        if p not in doomed:
            result["problems"].append(u"'%s' is Revit's own pattern and can't be deleted." % p.name)
    if target_id is not None:
        result["changed"] += switch_uses(doc, set(p.pattern_id for p in doomed), target_id)
    for p in doomed:
        try:
            doc.Delete(element_id(p.pattern_id))
            result["deleted"].append(p.name)
        except Exception as ex:
            result["problems"].append(u"'%s' couldn't be deleted: %s" % (p.name, ex))


def delete_patterns(doc, patterns, replacement):
    """Deletes the patterns; line styles and object styles using them switch to replacement first. (View and
    filter overrides that used them fall back to Solid - Revit's own behaviour.) replacement None: no switching."""
    result = _result()
    target = _target_id(doc, replacement) if replacement is not None else None
    _switch_and_delete(doc, patterns, target, result)
    return result


def merge_patterns(doc, keeper, others, new_name):
    """Everything using the others switches to keeper; the others are deleted; keeper is renamed new_name (None or
    its own name: not renamed)."""
    result = _result()
    _switch_and_delete(doc, others, _target_id(doc, keeper), result)
    if new_name and new_name != keeper.name and not keeper.builtin:
        renamed = edit_pattern(doc, keeper, new_name, None)
        result["problems"].extend(renamed["problems"])
    return result
