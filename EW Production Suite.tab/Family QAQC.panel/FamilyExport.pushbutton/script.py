# -*- coding: utf-8 -*-
# Family Export script - version v2
# v2 - one row per type: family, type, instances placed (legend components and instances in legend views
#      included), how many of those are in legends, then the value of every type parameter
# v1 - pick a category (like Family Placer / Family Audit) and save its loaded family names to a CSV file,
#      one family name per row
__title__ = "Family\nExport v2"
__doc__ = ("Saves the loaded families of a chosen category to a CSV file, one row per type: family, type, the "
           "number of instances placed (including legend components and anything placed in legend views), how "
           "many of those are in legends, and the value of every type parameter.")

import codecs
from pyrevit import revit, forms
from Autodesk.Revit.DB import StorageType
from ew_common import type_name, eid_int                                # lib/ew_common.py
from family_qaqc import natural, loaded_by_category, instance_counts    # lib/family_qaqc.py

TITLE = "Family Export"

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

    fams = cats[cat]
    names = sorted(fams, key=natural)
    path = forms.save_file(file_ext="csv", default_name="%s Families - %s" % (cat, doc.Title),
                           title="Save " + cat + " families")
    if not path:
        return

    category_id = fams[names[0]][0].Category.Id
    counts = instance_counts(doc, category_id)

    rows, params = [], set()
    total = in_legends = 0
    for fam in names:
        for symbol in fams[fam]:
            values = type_values(symbol)
            params.update(values)
            placed, legend = counts.get(eid_int(symbol.Id), [0, 0])
            total += placed
            in_legends += legend
            rows.append([fam, type_name(symbol), placed, legend, values])
    params = sorted(params, key=natural)

    with codecs.open(path, "w", "utf-8-sig") as f:
        f.write(u",".join(csv_cell(c) for c in [u"Family", u"Type", u"Instances Placed", u"In Legends"] + params)
                + u"\r\n")
        for fam, typ, placed, legend, values in rows:
            cells = [fam, typ, placed, legend] + [values.get(p, u"") for p in params]
            f.write(u",".join(csv_cell(c) for c in cells) + u"\r\n")

    forms.alert("Saved %d famil%s, %d type%s, %d instance%s placed (%d in legends) to:\n%s"
                % (len(names), "y" if len(names) == 1 else "ies", len(rows), "" if len(rows) == 1 else "s",
                   total, "" if total == 1 else "s", in_legends, path), title=TITLE)


main()
