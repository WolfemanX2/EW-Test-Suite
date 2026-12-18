# -*- coding: utf-8 -*-
# Schedule Import script - version v3
# v3 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: one batch per type
# v2 - values are written 10 per transaction under a progress bar (one Undo); cancelling undoes it all
# v1 - pick a schedule and the file exported from it (CSV or Revit's tab-delimited TXT, edited in Excel), match each
#      row to a type by its Family + Type columns, review the type parameter values that change (untick any) and
#      write them to the model in one Undo
__title__ = "Schedule\nImport v3"
__doc__ = ("Overwrites type parameter values from an edited schedule export. Export a schedule (with Family and "
           "Type columns) to CSV or TXT, change its values, then pick the schedule and the file: every type "
           "parameter value that differs is listed for review, then written to the model. Instance and "
           "calculated columns are left as they are.")

import ew_common as ec              # popups that confirm before cancelling (lib/ew_common.py)
import schedule_import as si        # reading the file and working out the changes (lib/schedule_import.py)
from pyrevit import revit, forms
from Autodesk.Revit.DB import FilteredElementCollector, ViewSchedule

TITLE = "Schedule Import"
ACTIVE = "  (active view)"

doc = revit.doc


def importable_schedules():
    """{name: schedule} for the project's schedules that have Family and Type columns (or Family and Type)."""
    out = {}
    for v in FilteredElementCollector(doc).OfClass(ViewSchedule):
        try:
            if v.IsTemplate or v.IsTitleblockRevisionSchedule or v.IsInternalKeynoteSchedule:
                continue
        except Exception:
            pass
        if si.has_key_columns(v):
            out[v.Name] = v
    return out


def pick_schedule():
    schedules = importable_schedules()
    if not schedules:
        ec.alert("No schedule in this model has Family and Type columns (or a Family and Type column), which the "
                 "tool needs to know which type each row is.", title=TITLE)
        return None
    active = doc.ActiveView
    names = sorted(schedules, key=lambda n: n.lower())
    if isinstance(active, ViewSchedule) and active.Name in schedules:
        names.remove(active.Name)
        names.insert(0, active.Name + ACTIVE)
    picked = ec.select_from_list(names, title=TITLE + " - Schedule the file was exported from",
                                 button_name="Next", multiselect=False, tool=TITLE)
    if not picked:
        return None
    return schedules[picked.replace(ACTIVE, "")] if picked.endswith(ACTIVE) else schedules[picked]


def pick_file(schedule):
    while True:
        path = forms.pick_file(files_filter="Schedule exports (*.csv;*.txt)|*.csv;*.txt|All files (*.*)|*.*",
                               title="Pick the edited export of '%s'" % schedule.Name)
        if path:
            return path
        if ec.confirm_cancel(TITLE):
            return None


def main():
    schedule = pick_schedule()
    if not schedule:
        return
    path = pick_file(schedule)
    if not path:
        return
    try:
        rows = si.parse_rows(si.read_text(path))
    except Exception as ex:
        ec.alert("Couldn't read the file:\n%s\n\n%s" % (path, ex), title=TITLE)
        return

    changes, notes, error = si.plan_changes(doc, schedule, rows)
    if error:
        ec.alert(error, title=TITLE)
        return
    if not changes:
        ec.alert("Nothing to change: every type parameter value in the file matches the model.",
                 title=TITLE, sub_msg="\n\n".join(notes) if notes else None)
        return

    types = len(set(c.key for c in changes))
    items = [forms.TemplateListItem(c, checked=True, name_attr="text") for c in changes]
    picked = ec.select_from_list(
        items, title="%s - %d change(s) to %d type(s). Untick any you don't want." % (TITLE, len(changes), types),
        button_name="Apply to Model", multiselect=True, width=950, height=640, tool=TITLE)
    if not picked:
        return

    failed = []

    # one batch per type (all its changed values) under a progress bar, one Undo; cancelling undoes it all
    result = ec.change_in_groups(doc, ec.group_by(picked, lambda c: c.key),
                                 lambda c: failed.extend(si.apply_changes([c])), TITLE, "writing values")
    if result.cancelled:
        return
    if not result.ok:
        ec.alert("Nothing was changed: %s" % result.error, title=TITLE)
        return
    done = len(picked) - len(failed)
    report = list(notes)
    if failed:
        report.insert(0, "Revit refused:\n  " + "\n  ".join(failed[:25]))
    changed_types = len(set(c.key for c in picked))
    ec.alert("Changed %d value%s on %d type%s from:\n%s" % (
        done, "" if done == 1 else "s", changed_types, "" if changed_types == 1 else "s", path),
        title=TITLE, sub_msg="\n\n".join(report) if report else None)


main()
