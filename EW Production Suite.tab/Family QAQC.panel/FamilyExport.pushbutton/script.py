# -*- coding: utf-8 -*-
# Family Export script - version v7
# v7 - batches by group instead of fixed counts; a group over 300 is done in parts of 300 after a warning that
#      processing may take longer than usual: types read one batch per family
# v6 - with types: each type's values are read 10 at a time under a progress bar (Cancel asks Cancel Family Export?)
# v4 - headers: Family Name, Has Types ("Yes (count)" when the family has more than one type, else "No") and
#      Instances in Project (legend and non-legend instances combined); the types export adds Type and the
#      type parameters after them
# v3 - choose the list: family names only (one row per family, instance counts added up across its types) or
#      families and types (one row per type with its type parameter values, as in v2)
# v2 - one row per type: family, type, instances placed (legend components and instances in legend views
#      included), how many of those are in legends, then the value of every type parameter
# v1 - pick a category (like Family Placer / Family Audit) and save its loaded family names to a CSV file,
#      one family name per row
__title__ = "Family\nExport v7"
__doc__ = ("Saves the loaded families of a chosen category to a CSV file. Choose family names only (one row per "
           "family) or families and types (one row per type, with the value of every type parameter). Both "
           "list the family name, whether it has types (and how many) and its instances in the project, "
           "legend components and anything placed in legend views included.")

import codecs
import ew_common as ec      # popups that confirm before cancelling (lib/ew_common.py)
from pyrevit import revit, forms
from Autodesk.Revit.DB import StorageType
from ew_common import type_name, eid_int                                # lib/ew_common.py
from family_qaqc import natural, loaded_by_category, instance_counts    # lib/family_qaqc.py

TITLE = "Family Export"
NAMES_ONLY = "Family names only"
WITH_TYPES = "Families and types"

doc = revit.doc


def csv_cell(v):
    v = u"%s" % v
    return u'"%s"' % v.replace(u'"', u'""') if any(c in v for c in u',"\n') else v


def type_values(symbol):
    """{parameter name: value as Revit shows it} for a type's parameters (first one wins on a repeated name)."""
    out = {}
    for p in symbol.Parameters:
        try:
            name = p.Definition.Name
            if name in out:
                continue
            if not p.HasValue:
                out[name] = u""
            elif p.StorageType == StorageType.String:
                out[name] = p.AsString() or u""
            else:
                text = p.AsValueString()
                if text is None:
                    text = p.AsInteger() if p.StorageType == StorageType.Integer else \
                        p.AsDouble() if p.StorageType == StorageType.Double else u""
                out[name] = text
        except Exception:
            continue
    return out


def has_types(symbols):
    """'Yes (count)' when a family has more than one type, otherwise 'No'."""
    return u"Yes (%d)" % len(symbols) if len(symbols) > 1 else u"No"


def main():
    cats = loaded_by_category(doc, include_tags=True)
    if not cats:
        forms.alert("No loaded families in this model.", title=TITLE)
        return
    cat = ec.select_from_list(sorted(cats, key=natural), title=TITLE + " - Category",
                                    button_name="Next", multiselect=False, tool=TITLE)
    if not cat:
        return

    mode = ec.choose([NAMES_ONLY, WITH_TYPES], message="Export " + cat + " as:", tool=TITLE)
    if not mode:
        return

    fams = cats[cat]
    names = sorted(fams, key=natural)
    path = forms.save_file(file_ext="csv", default_name="%s Families - %s" % (cat, doc.Title),
                           title="Save " + cat + " families")
    if not path:
        return

    category_id = fams[names[0]][0].Category.Id
    counts = instance_counts(doc, category_id)

    total = in_legends = 0
    if mode == NAMES_ONLY:
        header, rows = [u"Family Name", u"Has Types", u"Instances in Project"], []
        for fam in names:
            placed = sum(counts.get(eid_int(s.Id), [0, 0])[0] for s in fams[fam])
            legend = sum(counts.get(eid_int(s.Id), [0, 0])[1] for s in fams[fam])
            total += placed
            in_legends += legend
            rows.append([fam, has_types(fams[fam]), placed])
        types = sum(len(fams[fam]) for fam in names)
    else:
        # each type's parameter values read one batch per family under a progress bar
        jobs = [(fam, symbol) for fam in names for symbol in fams[fam]]
        read = ec.run_in_groups(ec.group_by(jobs, lambda job: job[0]), lambda job: type_values(job[1]), TITLE,
                                "reading types")
        if read is None:
            return
        found, params = [], set()
        for (fam, symbol), values in zip(jobs, read):
            params.update(values)
            placed, legend = counts.get(eid_int(symbol.Id), [0, 0])
            total += placed
            in_legends += legend
            found.append((fam, type_name(symbol), placed, legend, values))
        params = sorted(params, key=natural)
        header = [u"Family Name", u"Has Types", u"Instances in Project", u"Type"] + params
        rows = [[fam, has_types(fams[fam]), placed, typ] + [values.get(p, u"") for p in params]
                for fam, typ, placed, legend, values in found]
        types = len(rows)

    with codecs.open(path, "w", "utf-8-sig") as f:
        for cells in [header] + rows:
            f.write(u",".join(csv_cell(c) for c in cells) + u"\r\n")

    forms.alert("Saved %d famil%s, %d type%s, %d instance%s placed (%d in legends) to:\n%s"
                % (len(names), "y" if len(names) == 1 else "ies", types, "" if types == 1 else "s",
                   total, "" if total == 1 else "s", in_legends, path), title=TITLE)


main()
