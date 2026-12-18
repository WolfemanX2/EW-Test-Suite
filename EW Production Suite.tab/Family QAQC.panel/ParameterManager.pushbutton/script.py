# -*- coding: utf-8 -*-
# Parameter Manager script - version v4
# v4 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: values in the project one batch per family
# v3 - families are read and changed one at a time (was 5) under the progress bar; values in the project are set 10
#      per transaction under a progress bar (one Undo)
# v2 - cache: what was read from each family is kept (per project) and reused until the family changes;
#      Shift+click reads every family again
__title__ = "Parameter\nManager v4"
__doc__ = ("Changes parameters in many families at once. Pick the families by selecting instances in the model "
           "(Select Single Instance / Select Multiple Instances; a tag stands for the element it is hosted to) or "
           "from a table by category. Then line up changes: Add Parameter (from a shared parameter file, or a new "
           "family parameter with its data type and group), Modify Parameter (Set Value, Set Formula, Rename, "
           "Change Group) and Type / Instance. Apply Changes opens each family, makes the changes, reloads it "
           "into the project (keeping the project's values) and lists what was done. A value set on a type "
           "parameter is also set on the project's types; for an instance parameter you choose whether placed "
           "instances get it too. What is read from each family is kept and reused the next time, until the family "
           "changes (types or parameters added, removed, renamed, regrouped or switched Type / Instance); "
           "Shift+click the button to read every family again.")

import os
import copy
from collections import OrderedDict
from pyrevit import revit, forms, script
from Autodesk.Revit.DB import FilteredElementCollector, FamilyInstance, Transaction, SubTransaction
from Autodesk.Revit.UI.Selection import ObjectType
from System.Collections.Generic import List
from Autodesk.Revit.DB import ElementId
import ew_common as ec                                                  # lib/ew_common.py
import config_store                                                     # lib/config_store.py
import family_table                                                     # lib/family_table.py
from family_qaqc import (natural, loaded_by_category, instance_counts, read_shared_param_file,   # lib/family_qaqc.py
                         SharedFileSwitch, FamilyLoadOptions, param_groups, common_specs, family_param_info,
                         set_family_value, set_element_value, set_param_group, family_fingerprint,
                         first_instances)

TITLE = "Parameter Manager"
PICK_FROM_LIST = "Pick Families From List"
FILES_SETTING = config_store.user_file("family_audit_files.json")   # other shared parameter files (Family Audit)
CACHE_FILE = config_store.user_file("parameter_manager_cache.json")  # what was read from each family, per project

try:
    SHIFT_CLICKED = bool(__shiftclick__)    # noqa: F821 (set by pyRevit): read every family again
except NameError:
    SHIFT_CLICKED = False

ADD, MODIFY, TYPE_INSTANCE = "Add Parameter", "Modify Parameter", "Type / Instance"
FROM_FILE, NEW_FAMILY_PARAM = "From Shared Parameter File", "New Family Parameter"
SET_VALUE, SET_FORMULA, RENAME, CHANGE_GROUP = "Set Value", "Set Formula", "Rename", "Change Group"
TO_INSTANCE, TO_TYPE = "Change to Instance", "Change to Type"
INSTANCE, TYPE = "Instance", "Type"
ON_SELECTED, ON_ALL, DEFAULT_ONLY = "Set on Selected Instances", "Set on All Placed Instances", "Family Default Only"
ANOTHER, APPLY, UNDO_LAST = "Add Another Change", "Apply Changes", "Undo Last Change"

doc = revit.doc
uidoc = revit.uidoc
app = doc.Application


FAMILY_BATCH = 1       # families opened per batch (each is opened as its own family document: heavy)


# ---------- Picking families ----------
def editable_instance(el):
    """True for a placed instance of a loadable family that can be opened for editing."""
    try:
        fam = el.Symbol.Family
        return isinstance(el, FamilyInstance) and fam.IsEditable and not fam.IsInPlace
    except Exception:
        return False


def pick_in_model(several):
    """{family name: (Family, [instance ids])} from instances (or their tags) picked in the model; the picks are
    highlighted with their tags. None when the tool is cancelled."""
    flt = ec.PickFilter(editable_instance)
    if several:
        prompt = "Pick instances (or their tags) of the families to change, then click Finish"
        refs = ec.pick_or_cancel(lambda: uidoc.Selection.PickObjects(ObjectType.Element, flt, prompt), TITLE)
        if refs is None:
            return None
    else:
        prompt = "Pick an instance (or its tag) of the family to change"
        ref = ec.pick_or_cancel(lambda: uidoc.Selection.PickObject(ObjectType.Element, flt, prompt), TITLE)
        if ref is None:
            return None
        refs = [ref]
    picked = []
    for r in refs:
        el = ec.resolve_pick(doc.GetElement(r), editable_instance)
        if el is not None:
            picked.append(el)
    if not picked:
        ec.alert("None of the picked elements belong to a family that can be edited.", title=TITLE)
        return None
    try:        # show the picks with every tag hosted to them (and, for a picked tag, its element's other tags)
        uidoc.Selection.SetElementIds(List[ElementId](ec.with_tags(doc, picked, doc.ActiveView)))
    except Exception:
        pass
    out = OrderedDict()
    for el in sorted(picked, key=lambda e: natural(e.Symbol.Family.Name)):
        fam = el.Symbol.Family
        out.setdefault(fam.Name, (fam, []))[1].append(el.Id)
    return out


def pick_from_list():
    """{family name: (Family, [])} picked from a category's family table. None when the tool is cancelled."""
    cats = loaded_by_category(doc, include_tags=True)
    cats = dict((c, f) for c, f in cats.items() if any(s[0].Family.IsEditable for s in f.values()))
    if not cats:
        ec.alert("No editable loaded families in this model.", title=TITLE)
        return None
    cat = ec.select_from_list(sorted(cats, key=natural), title=TITLE + " - Category", button_name="Next",
                              multiselect=False, tool=TITLE)
    if not cat:
        return None
    fams = dict((n, s) for n, s in cats[cat].items() if s[0].Family.IsEditable)
    counts = instance_counts(doc, list(fams.values())[0][0].Category.Id)
    rows = [(n, sum(counts.get(ec.eid_int(s.Id), [0, 0])[0] for s in fams[n])) for n in sorted(fams, key=natural)]
    names = family_table.pick_families(
        TITLE + " - Families in " + cat, rows,
        "Tick the families to change. Click a column header to sort.", TITLE)
    if not names:
        return None
    return OrderedDict((n, (fams[n][0].Family, [])) for n in names)


def pick_families():
    how = ec.choose([ec.SELECT_SINGLE, ec.SELECT_MULTIPLE, PICK_FROM_LIST], message="Families to change:",
                    tool=TITLE)
    if not how:
        return None
    if how == PICK_FROM_LIST:
        return pick_from_list()
    return pick_in_model(how == ec.SELECT_MULTIPLE)


# ---------- Reading the families (with a cache) ----------
class FamilyCache(object):
    """What was read from each family of this project, kept in a file between runs. An entry is used only while
    the family's fingerprint (its types and parameters as seen from the project) is unchanged."""

    def __init__(self, fams):
        self.key = doc.PathName or doc.Title
        try:
            self.all = config_store.read_json(CACHE_FILE, empty={}) or {}
        except Exception:
            self.all = {}
        self.entries = self.all.setdefault(self.key, {})
        self.fams = fams
        self.instances = first_instances(doc, [ec.eid_int(f.Id) for f, _i in fams.values()])

    def fingerprint(self, name):
        fam = doc.GetElement(self.fams[name][0].Id)
        return family_fingerprint(doc, fam, self.instances.get(ec.eid_int(fam.Id)))

    def get(self, name):
        entry = self.entries.get(self.fams[name][0].UniqueId)
        if entry and entry.get("fingerprint") == self.fingerprint(name):
            return entry.get("params")
        return None

    def put(self, name, params):
        self.entries[self.fams[name][0].UniqueId] = {"family": name, "fingerprint": self.fingerprint(name),
                                                     "params": params}

    def save(self):
        try:
            config_store.write_json(CACHE_FILE, self.all)
        except Exception:
            pass


def read_family(fam):
    """(parameter info, None), or (None, why) if the family can't be opened."""
    try:
        fdoc = doc.EditFamily(fam)
    except Exception as ex:
        return None, str(ex)
    try:
        return family_param_info(fdoc), None
    finally:
        fdoc.Close(False)


def read_families(fams, cache):
    """{family name: {parameter name: info}}: from the cache where a family hasn't changed, otherwise read from
    the family. Families that can't be opened are left out (and listed). None when the tool is cancelled."""
    infos, failed, todo = OrderedDict(), [], []
    for name in fams:
        cached = None if SHIFT_CLICKED else cache.get(name)
        if cached is not None:
            infos[name] = copy.deepcopy(cached)     # lining up changes edits these; the cache stays as read
        else:
            todo.append(name)

    def work(name):
        info, err = read_family(fams[name][0])
        if info is not None:
            cache.put(name, info)
        return name, info, err
    if todo:
        results = ec.run_in_batches(todo, work, TITLE, "Reading families", size=FAMILY_BATCH)
        cache.save()
        if results is None:
            return None
        for name, info, err in results:
            if info is None:
                failed.append("%s: %s" % (name, err))
            else:
                infos[name] = copy.deepcopy(info)
    if failed:
        ec.alert("%d famil%s couldn't be opened and will be left out." % (
            len(failed), "y" if len(failed) == 1 else "ies"), sub_msg="\n".join(failed[:20]), title=TITLE)
    return OrderedDict((n, infos[n]) for n in fams if n in infos)     # in the picked order


# ---------- Lining up changes ----------
class Item(forms.TemplateListItem):
    def __init__(self, value, label):
        super(Item, self).__init__(value)
        self.label = label

    @property
    def name(self):
        return self.label


def pick_one(items, title, button="Next"):
    """One value from [(value, label)] in pyRevit's list (a sub-menu: closing it just goes back). None if closed."""
    picked = forms.SelectFromList.show([Item("#%d" % k, l) for k, (_v, l) in enumerate(items)],
                                       title=TITLE + " - " + title, button_name=button, multiselect=False)
    if not picked:                      # keys are text, so a value of 0 / False still comes back
        return None
    return items[int(picked[1:])][0]


def ask(prompt, default=""):
    """Text typed by the user (a sub-menu prompt: closing it goes back). None if closed."""
    return forms.ask_for_string(default=default, prompt=prompt, title=TITLE)


def parameter_choices(infos, only=None):
    """[(name, label)] of the parameters in the families, each with where it is and what it is."""
    total = len(infos)
    seen = OrderedDict()
    for fam, params in infos.items():
        for name, info in params.items():
            if only is not None and not only(info):
                continue
            seen.setdefault(name, []).append(info)
    out = []
    for name in sorted(seen, key=natural):
        found = seen[name]
        kinds = sorted(set(INSTANCE if i["instance"] else TYPE for i in found))
        specs = sorted(set(i["spec"] for i in found))
        bits = ["/".join(kinds), ", ".join(specs)]
        if any(i["shared"] for i in found):
            bits.append("shared")
        out.append((name, "%s  [%s]  in %d of %d famil%s" % (name, ", ".join(bits), len(found), total,
                                                               "y" if total == 1 else "ies")))
    return out


def shared_file_choices():
    """[((path, guid, name), label)] of every parameter in the current shared parameter file and the other files
    added in Family Audit."""
    files = []
    try:
        cur = app.SharedParametersFilename
        if cur and os.path.isfile(cur):
            files.append(cur)
    except Exception:
        pass
    try:
        files += [p for p in (config_store.read_json(FILES_SETTING, empty=[]) or [])
                  if os.path.isfile(p) and p not in files]
    except Exception:
        pass
    out = []
    for path in files:
        try:
            params = read_shared_param_file(path)
        except Exception:
            continue
        for guid, (name, group) in params.items():
            out.append(((path, guid, name), "%s  [%s]  (%s)" % (name, group, os.path.basename(path))))
    return sorted(out, key=lambda x: natural(x[1])), files


def ask_kind():
    """True for Instance, False for Type, None if closed."""
    kind = pick_one([(INSTANCE, INSTANCE), (TYPE, TYPE)], "Instance or Type")
    return None if not kind else kind == INSTANCE


def ask_group():
    """(group, label), or None if closed."""
    groups = param_groups()
    i = pick_one([(i, label) for i, (label, _g) in enumerate(groups)], "Group")
    return None if i is None else (groups[i][1], groups[i][0])


def plan_add(infos):
    """An Add Parameter change, or None if the user backs out."""
    source = forms.CommandSwitchWindow.show([FROM_FILE, NEW_FAMILY_PARAM], message="Add a parameter:")
    if not source:
        return None
    if source == FROM_FILE:
        choices, files = shared_file_choices()
        if not choices:
            ec.alert("No shared parameter file is set in Revit (Manage > Shared Parameters), and no other files "
                     "were added in Family Audit.", title=TITLE)
            return None
        picked = pick_one(choices, "Shared parameter")
        if not picked:
            return None
        path, guid, name = picked
        spec = None
    else:
        name = ask("Name of the new family parameter:")
        if not name or not name.strip():
            return None
        name = name.strip()
        specs = common_specs()
        i = pick_one([(i, label) for i, (label, _s) in enumerate(specs)], "Data type")
        if i is None:
            return None
        spec = specs[i][1]
        path = guid = None
    instance = ask_kind()
    if instance is None:
        return None
    group = ask_group()
    if group is None:
        return None
    return {"op": ADD, "name": name, "path": path, "guid": guid, "spec": spec, "instance": instance,
            "group": group[0], "text": "Add %s parameter '%s' to %s (%s)" % (
                INSTANCE if instance else TYPE, name, group[1],
                os.path.basename(path) if path else "family parameter")}


def plan_modify(infos, picked_any):
    """A Modify Parameter change, or None if the user backs out."""
    name = pick_one(parameter_choices(infos), "Parameter to modify")
    if not name:
        return None
    what = forms.CommandSwitchWindow.show([SET_VALUE, SET_FORMULA, RENAME, CHANGE_GROUP],
                                          message="Change to '%s':" % name)
    if not what:
        return None
    change = {"op": MODIFY, "what": what, "name": name}
    if what == SET_VALUE:
        value = ask("Value for '%s' (lengths in project units, Yes/No as Yes or No, materials by name):" % name)
        if value is None:
            return None
        change["value"] = value
        kinds = set(i["instance"] for f in infos.values() for n, i in f.items() if n == name)
        change["scope"] = None
        if True in kinds:       # instance parameter: also on placed instances?
            options = ([ON_SELECTED] if picked_any else []) + [ON_ALL, DEFAULT_ONLY]
            scope = forms.CommandSwitchWindow.show(options, message="Instance parameter '%s': set the value on "
                                                                    "placed instances too?" % name)
            if not scope:
                return None
            change["scope"] = scope
        change["text"] = "Set '%s' to '%s'%s" % (name, value, "" if not change["scope"] else
                                                   " (%s)" % change["scope"])
    elif what == SET_FORMULA:
        formula = ask("Formula for '%s' (leave empty to remove the formula):" % name)
        if formula is None:
            return None
        change["formula"] = formula.strip()
        change["text"] = ("Set formula of '%s' to: %s" % (name, change["formula"]) if change["formula"]
                          else "Remove the formula of '%s'" % name)
    elif what == RENAME:
        new = ask("New name for '%s' (shared parameters can't be renamed and are skipped):" % name, name)
        if not new or not new.strip() or new.strip() == name:
            return None
        change["new"] = new.strip()
        change["text"] = "Rename '%s' to '%s'" % (name, change["new"])
    else:
        group = ask_group()
        if group is None:
            return None
        change["group"] = group[0]
        change["text"] = "Move '%s' to group %s" % (name, group[1])
    return change


def plan_type_instance(infos):
    """A Type / Instance change, or None if the user backs out."""
    name = pick_one(parameter_choices(infos), "Parameter to change")
    if not name:
        return None
    to = forms.CommandSwitchWindow.show([TO_INSTANCE, TO_TYPE], message="'%s':" % name)
    if not to:
        return None
    return {"op": TYPE_INSTANCE, "name": name, "instance": to == TO_INSTANCE,
            "text": "Make '%s' %s" % (name, "an Instance" if to == TO_INSTANCE else "a Type") + " parameter"}


def simulate(infos, change):
    """Updates the parameter lists as if the change were made, so later changes can use it."""
    for fam, params in infos.items():
        if change["op"] == ADD and change["name"] not in params:
            params[change["name"]] = {"instance": change["instance"], "shared": bool(change["path"]),
                                      "guid": change["guid"] or "", "spec": "new", "group": "", "formula": False}
        elif change["name"] in params:
            info = params[change["name"]]
            if change["op"] == TYPE_INSTANCE:
                info["instance"] = change["instance"]
            elif change["op"] == MODIFY and change["what"] == RENAME and not info["shared"]:
                params[change["new"]] = params.pop(change["name"])


def plan_changes(infos, picked_any):
    """The changes the user lines up, in order. None when the tool is cancelled."""
    changes, states = [], []
    while True:
        listing = "\n".join("%d. %s" % (i + 1, c["text"]) for i, c in enumerate(changes))
        msg = "%d famil%s picked.%s\n\nChange to add:" % (len(infos), "y" if len(infos) == 1 else "ies",
                                                           ("\n\nLined up:\n" + listing) if listing else "")
        what = ec.choose([ADD, MODIFY, TYPE_INSTANCE], message=msg, tool=TITLE)
        if not what:
            return None
        if what == ADD:
            change = plan_add(infos)
        elif what == MODIFY:
            change = plan_modify(infos, picked_any)
        else:
            change = plan_type_instance(infos)
        if change is not None:
            states.append(copy.deepcopy(infos))
            simulate(infos, change)
            changes.append(change)
        if not changes:
            continue
        while True:
            listing = "\n".join("%d. %s" % (i + 1, c["text"]) for i, c in enumerate(changes))
            nxt = ec.choose([ANOTHER, APPLY, UNDO_LAST], message="Lined up:\n" + listing, tool=TITLE)
            if not nxt:
                return None
            if nxt == UNDO_LAST:
                changes.pop()
                infos.clear()
                infos.update(states.pop())
                if not changes:
                    break
                continue
            break
        if changes and nxt == APPLY:
            return changes


# ---------- Making the changes ----------
def find_param(fdoc, name):
    for p in fdoc.FamilyManager.Parameters:
        try:
            if p.Definition.Name == name:
                return p
        except Exception:
            continue
    return None


def do_change(fdoc, change, files):
    """Makes one change in an open family (inside a transaction). Returns what was done; raises with the reason
    if it couldn't, or returns None when it doesn't apply to this family (skipped)."""
    fm = fdoc.FamilyManager
    name = change["name"]
    if change["op"] == ADD:
        if find_param(fdoc, name) is not None:
            return None
        if change["path"]:
            d = files.definition(change["path"], change["guid"])
            if d is None:
                raise Exception("not found in %s" % os.path.basename(change["path"]))
            fm.AddParameter(d, change["group"], change["instance"])
        else:
            fm.AddParameter(name, change["group"], change["spec"], change["instance"])
        return "Added"
    p = find_param(fdoc, name)
    if p is None:
        return None
    if change["op"] == TYPE_INSTANCE:
        if p.IsInstance == change["instance"]:
            return None
        if change["instance"]:
            fm.MakeInstance(p)
        else:
            fm.MakeType(p)
        return "Now %s" % (INSTANCE if change["instance"] else TYPE)
    what = change["what"]
    if what == SET_VALUE:
        set_family_value(fdoc, p, change["value"])
        return "Value set"
    if what == SET_FORMULA:
        fm.SetFormula(p, change["formula"] or None)
        return "Formula set" if change["formula"] else "Formula removed"
    if what == RENAME:
        if p.IsShared:
            raise Exception("shared parameters can't be renamed")
        if find_param(fdoc, change["new"]) is not None:
            raise Exception("the family already has a parameter named '%s'" % change["new"])
        fm.RenameParameter(p, change["new"])
        return "Renamed"
    set_param_group(p, change["group"])
    return "Group changed"


def change_family(name, fam, changes, files, after):
    """Makes the changes in one family and reloads it. Returns report rows [family, change, result]; after[name]
    gets the family's parameters as reloaded (for the cache)."""
    rows = []
    try:
        fdoc = doc.EditFamily(fam)
    except Exception as ex:
        return [[name, "", "Couldn't open: %s" % ex]]
    try:
        t = Transaction(fdoc, TITLE)
        t.Start()
        done = 0
        for c in changes:
            st = SubTransaction(fdoc)
            st.Start()
            try:
                result = do_change(fdoc, c, files)
                st.Commit()
                if result is None:
                    rows.append([name, c["text"], "Skipped (doesn't apply to this family)"])
                else:
                    done += 1
                    rows.append([name, c["text"], result])
            except Exception as ex:
                st.RollBack()
                rows.append([name, c["text"], "Not done: %s" % ex])
        if not done:
            t.RollBack()
            rows.append([name, "", "Nothing changed, not reloaded"])
            return rows
        t.Commit()
        try:
            after[name] = family_param_info(fdoc)
        except Exception:
            pass
        try:
            fdoc.LoadFamily(doc, FamilyLoadOptions())
            rows.append([name, "", "Reloaded into the project"])
        except Exception as ex:
            rows.append([name, "", "Not reloaded: %s" % ex])
    except Exception as ex:
        rows.append([name, "", "Failed: %s" % ex])
    finally:
        fdoc.Close(False)
    return rows


def set_in_project(fams, changes, done_families):
    """Values from Set Value changes on the project's types and, as chosen, placed instances. Report rows."""
    rows = []
    sets = [c for c in changes if c["op"] == MODIFY and c["what"] == SET_VALUE]
    if not sets:
        return rows

    # every type and instance to set, then set one batch per family under a progress bar (one Undo; a family with
    # over 300 in parts, after a warning)
    jobs, order = [], []
    for k, c in enumerate(sets):
        for name in done_families:
            fam, picked_ids = fams[name]
            fam = doc.GetElement(fam.Id)
            if fam is None:
                continue
            order.append((k, name))
            types = [doc.GetElement(i) for i in fam.GetFamilySymbolIds()]
            jobs += [(k, name, 0, s) for s in types if s is not None]
            if c["scope"] in (ON_ALL, ON_SELECTED):
                if c["scope"] == ON_SELECTED:
                    insts = [doc.GetElement(i) for i in picked_ids]
                else:
                    type_ids = set(ec.eid_int(s.Id) for s in types if s is not None)
                    insts = [e for e in FilteredElementCollector(doc).OfClass(FamilyInstance)
                             if ec.eid_int(e.GetTypeId()) in type_ids]
                jobs += [(k, name, 1, e) for e in insts if e is not None]
    counts = {}

    def one(job):
        k, name, is_inst, el = job
        if set_element_value(el, sets[k]["name"], sets[k]["value"]):
            counts.setdefault((k, name), [0, 0])[is_inst] += 1

    done = ec.change_in_groups(doc, ec.group_by(jobs, lambda job: job[1]), one, TITLE,
                               "setting values in the project", name=TITLE + " - values")
    if not done.ok:
        rows.append(["", "Values in the project", "Not set: %s" % ("cancelled" if done.cancelled else done.error)])
        return rows
    for k, name in order:
        n_types, n_inst = counts.get((k, name), [0, 0])
        if n_types or n_inst:
            rows.append([name, sets[k]["text"], "In the project: %d type%s, %d instance%s" % (
                n_types, "" if n_types == 1 else "s", n_inst, "" if n_inst == 1 else "s")])
    return rows


def main():
    fams = pick_families()
    if not fams:
        return
    cache = FamilyCache(fams)
    infos = read_families(fams, cache)
    if not infos:
        return
    picked_any = any(ids for _f, ids in fams.values())
    changes = plan_changes(infos, picked_any)
    if not changes:
        return

    report, done_families, after = [], [], {}
    files = SharedFileSwitch(app)
    try:
        def work(name):
            rows = change_family(name, fams[name][0], changes, files, after)
            report.extend(rows)
            if any(r[2] == "Reloaded into the project" for r in rows):
                done_families.append(name)
        cancelled = ec.run_in_batches(list(infos), work, TITLE, "Changing families", size=FAMILY_BATCH) is None
    finally:
        files.close()
    report += set_in_project(fams, changes, done_families)
    for name in done_families:          # the cache follows the changes, so next time they aren't read again
        if name in after:
            try:
                cache.put(name, after[name])
            except Exception:
                pass
    cache.save()

    out = script.get_output()
    out.set_title(TITLE)
    out.print_md("## Parameter Manager - %s" % doc.Title)
    out.print_md("**Changes:**\n\n" + "\n".join("%d. %s" % (i + 1, c["text"]) for i, c in enumerate(changes)))
    out.print_md("%d of %d famil%s changed and reloaded.%s" % (
        len(done_families), len(infos), "y" if len(infos) == 1 else "ies",
        " **Cancelled** part way: the families after that were left as they were." if cancelled else ""))
    out.print_table(report, columns=["Family", "Change", "Result"])


if __name__ == "__main__":
    main()
