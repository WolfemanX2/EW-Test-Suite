# -*- coding: utf-8 -*-
# Family Export script - version v1
# v1 - pick a category (like Family Placer / Family Audit) and save its loaded family names to a CSV file,
#      one family name per row
__title__ = "Family\nExport v1"
__doc__ = ("Saves the names of the loaded families in a chosen category to a CSV file, one family per row.")

import codecs
from pyrevit import revit, forms
from family_qaqc import natural, loaded_by_category     # lib/family_qaqc.py

TITLE = "Family Export"

doc = revit.doc


def csv_cell(v):
    v = u"%s" % v
    return u'"%s"' % v.replace(u'"', u'""') if any(c in v for c in u',"\n') else v


def main():
    cats = loaded_by_category(doc, include_tags=True)
    if not cats:
        forms.alert("No loaded families in this model.", title=TITLE)
        return
    cat = forms.SelectFromList.show(sorted(cats, key=natural), title=TITLE + " - Category",
                                    button_name="Next", multiselect=False)
    if not cat:
        return

    names = sorted(cats[cat], key=natural)
    path = forms.save_file(file_ext="csv", default_name="%s Families - %s" % (cat, doc.Title),
                           title="Save " + cat + " families")
    if not path:
        return
    with codecs.open(path, "w", "utf-8-sig") as f:
        f.write(u"Family\r\n")
        for n in names:
            f.write(csv_cell(n) + u"\r\n")
    forms.alert("Saved %d %s famil%s to:\n%s" % (len(names), cat, "y" if len(names) == 1 else "ies", path),
                title=TITLE)


main()
