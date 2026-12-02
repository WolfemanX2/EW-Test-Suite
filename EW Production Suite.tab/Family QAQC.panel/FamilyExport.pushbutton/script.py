# -*- coding: utf-8 -*-
# Family Export script - version v3
# v3 - choose the list: family names only (one row per family, instance counts added up across its types) or
#      families and types (one row per type with its type parameter values, as in v2)
# v2 - one row per type: family, type, instances placed (legend components and instances in legend views
#      included), how many of those are in legends, then the value of every type parameter
# v1 - pick a category (like Family Placer / Family Audit) and save its loaded family names to a CSV file,
#      one family name per row
__title__ = "Family\nExport v3"
__doc__ = ("Saves the loaded families of a chosen category to a CSV file. Choose family names only (one row per "
           "family) or families and types (one row per type, with the value of every type parameter). Both "
           "include the number of instances placed (including legend components and anything placed in legend "
           "views) and how many of those are in legends.")

import codecs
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


def main():
    cats = loaded_by_category(doc, include_tags=True)
    if not cats:
        forms.alert("No loaded families in this model.", title=TITLE)
        return
    cat = forms.SelectFromList.show(sorted(cats, key=natural), title=TITLE + " - Category",
                                    button_name="Next", multiselect=False)
    if not cat:
        return

    mode = forms.CommandSwitchWindow.show([NAMES_ONLY, WITH_TYPES], message="Export " + cat + " as:")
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
        header, rows = [u"Family", u"Instances Placed", u"In Legends"], []
        for fam in names:
            placed = sum(counts.get(eid_int(s.Id), [0, 0])[0] for s in fams[fam])
            legend = sum(counts.get(eid_int(s.Id), [0, 0])[1] for s in fams[fam])
            total += placed
            in_legends += legend
            rows.append([fam, placed, legend])
        types = sum(len(fams[fam]) for fam in names)
    else:
        found, params = [], set()
        for fam in names:
            for symbol in fams[fam]:
                values = type_values(symbol)
                params.update(values)
                placed, legend = counts.get(eid_int(symbol.Id), [0, 0])
                total += placed
                in_legends += legend
                found.append((fam, type_name(symbol), placed, legend, values))
        params = sorted(params, key=natural)
        header = [u"Family", u"Type", u"Instances Placed", u"In Legends"] + params
        rows = [[fam, typ, placed, legend] + [values.get(p, u"") for p in params]
                for fam, typ, placed, legend, values in found]
        types = len(rows)

    with codecs.open(path, "w", "utf-8-sig") as f:
        for cells in [header] + rows:
            f.write(u",".join(csv_cell(c) for c in cells) + u"\r\n")

    forms.alert("Saved %d famil%s, %d type%s, %d instance%s placed (%d in legends) to:\n%s"
                % (len(names), "y" if len(names) == 1 else "ies", types, "" if types == 1 else "s",
                   total, "" if total == 1 else "s", in_legends, path), title=TITLE)


main()
