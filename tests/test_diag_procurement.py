"""Procurement checks on a Health Check export: lookups, vendors, repeat imports, tracker content."""

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

import openpyxl

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from test_diag_health import LIB, PIPELINE, write_export
from tools.diag import health, procurement

PROJECTS, LINES, REQS, RUNS = ("eeeeeeee-0000-4000-8000-00000000000%d" % i for i in range(1, 5))
FOLDER = "/sites/SystemsIntegrationProjects/600000 Projects/625003 Kaskida/Procurement"
OLD, NEW, BROKEN = ("ffffffff-0000-4000-8000-00000000000%d" % i for i in range(1, 4))
HEADER = ["Status", "PO Number", "Supplier", "Part Number", "Item Description", "Qty", "Due Date", "ETA"]


def workbook(rows, extra_sheet=False):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Tracker"
    ws.append(["Kaskida PO Tracker"])
    for row in rows:
        ws.append(row)
    if extra_sheet:
        wb.create_sheet("Spares").append(HEADER)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def add_procurement(root: Path, tracker_rows, erp_due=0, extra_sheet=False):
    def put(name, value):
        (root / name).write_text(json.dumps(value), encoding="utf-8")

    catalog = json.loads((root / "lists-1.json").read_text())
    catalog["value"] += [
        {"Id": PROJECTS, "Title": "ERP Projects", "BaseTemplate": 100, "BaseType": 0, "Hidden": False},
        {"Id": LINES, "Title": "ERP PO Lines", "BaseTemplate": 100, "BaseType": 0, "Hidden": False},
        {"Id": REQS, "Title": "ERP Requisitions 2", "BaseTemplate": 100, "BaseType": 0, "Hidden": False},
        {"Id": RUNS, "Title": "ERP Procurement Import Runs", "BaseTemplate": 100, "BaseType": 0, "Hidden": False},
    ]
    put("lists-1.json", catalog)
    put(f"{PROJECTS}-fields-1.json", {"value": [{"InternalName": "ProjectNumber", "TypeAsString": "Text"}]})
    put(f"{PROJECTS}-items-1.json", {"value": [{"Id": 1, "Title": "Kaskida", "ProjectNumber": "625003"},
                                                {"Id": 2, "Title": "Tiber", "ProjectNumber": "526008"}]})
    put(f"{REQS}-fields-1.json", {"value": [{"InternalName": "Project", "Title": "Project",
                                             "TypeAsString": "Lookup", "LookupList": "{" + PROJECTS.upper() + "}"}]})
    put(f"{REQS}-items-1.json", {"value": [{"Id": 1, "Title": "PR 625003-100", "ProjectId": 3},
                                            {"Id": 2, "Title": "PR 625003-102", "ProjectId": 1},
                                            {"Id": 3, "Title": "PR none", "ProjectId": None}]})
    suppliers = ["Graybar", "Spectrum Camera", "Spectrum camera", "GDT", "GDT/Aruba", "Adv Graphics",
                 "Advanced Graphics", "Shipped", "(Leviton)", "GR", "Graybar"]
    lines = [{"Id": i, "Title": f"L{i}", "ProjectNumber": "625003", "PoNumber": f"40500{i:04d}", "Supplier": s,
              "LineTotal": 100.0 * i, "PoStatus": "RECEIVED", "IsActive": True,
              "DueDateText": "2/4/2026" if i <= erp_due else None} for i, s in enumerate(suppliers, 1)]
    lines.append({"Id": 99, "Title": "old", "ProjectNumber": "625003", "Supplier": "Ralphs", "IsActive": False})
    put(f"{LINES}-fields-1.json", {"value": [{"InternalName": "Supplier", "TypeAsString": "Text"}]})
    put(f"{LINES}-items-1.json", {"value": lines})
    put(f"{RUNS}-fields-1.json", {"value": [{"InternalName": "SourceFile", "TypeAsString": "Text"}]})
    put(f"{RUNS}-items-1.json", {"value": [
        {"Id": i, "Title": f"run{i}", "ProjectNumber": "625003", "RunStatus": "SUCCEEDED",
         "SourceFile": "PO Tracker 9-2-26.xlsx", "Created": f"2026-10-2{i}T11:00:00Z",
         "LinesCreated": 11 if i == 1 else 0, "LinesUpdated": 0} for i in range(1, 5)]})
    put("trackers.json", [
        {"UniqueId": NEW, "FSObjType": 0, "FileRef": FOLDER + "/PO Tracker 26-10-26.xlsx",
         "FileLeafRef": "PO Tracker 26-10-26.xlsx", "Modified": "2026-10-26T07:00:00Z"},
        {"UniqueId": OLD, "FSObjType": 0, "FileRef": FOLDER + "/PO Tracker 9-2-26.xlsx",
         "FileLeafRef": "PO Tracker 9-2-26.xlsx", "Modified": "2026-09-02T07:00:00Z"},
        {"UniqueId": BROKEN, "FSObjType": 0, "FileRef": FOLDER + "/Old/PO Tracker broken.xlsx",
         "FileLeafRef": "PO Tracker broken.xlsx", "Modified": "2026-01-01T07:00:00Z"},
    ])
    (root / f"tracker-{NEW}.xlsx").write_bytes(workbook(tracker_rows, extra_sheet))
    (root / f"tracker-{OLD}.xlsx").write_bytes(workbook(tracker_rows))
    (root / f"tracker-{BROKEN}.xlsx").write_bytes(b"{\"$content\": \"not binary\"}")


def eta_rows(n=11):
    return [HEADER] + [["Open", f"40500{i:04d}", "Graybar", f"P{i}", "Cable", 1, None, "2/4/2026"]
                       for i in range(1, n + 1)] + [[None, None, None, None, None, None, None, None]]


def due_rows(n=11):
    return [HEADER] + [["Open", f"40500{i:04d}", "Graybar", f"P{i}", "Cable", 1, "2/4/2026", None]
                       for i in range(1, n + 1)]


class ProcurementChecksTests(unittest.TestCase):
    def analyze(self, rows, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_export(Path(tmp))
            add_procurement(root, rows, **kw)
            return health.analyze_export(tmp, pipeline=PIPELINE, library_roots={LIB: "600000 Projects"})

    def by_code(self, result, code):
        return [f for f in result["findings"] if f["code"] == code]

    def test_lookup_vendor_and_import_findings(self):
        r = self.analyze(eta_rows())
        dangling = self.by_code(r, "LOOKUP_TARGET_MISSING")
        self.assertEqual(len(dangling), 1)
        self.assertEqual(dangling[0]["examples"], [{"id": 1, "title": "PR 625003-100", "ProjectId": 3}])
        lk = r["procurement"]["lookups"]["ERP Requisitions 2.Project"]
        self.assertEqual((lk["target"], lk["empty"], lk["dangling"]), ("ERP Projects", 1, 1))
        groups = sorted(sorted(f["suppliers"]) for f in self.by_code(r, "VENDOR_NAME_VARIANT"))
        self.assertEqual(groups, [["Adv Graphics", "Advanced Graphics"], ["GDT", "GDT/Aruba"],
                                  ["Spectrum Camera", "Spectrum camera"]])
        self.assertNotIn("Ralphs", r["procurement"]["vendors"]["bySupplier"], "inactive lines are excluded")
        self.assertEqual({f["supplier"] for f in self.by_code(r, "SUPPLIER_NOT_A_VENDOR")},
                         {"Shipped", "(Leviton)", "GR"})
        self.assertFalse(any("Graybar" in f.get("suppliers", []) for f in self.by_code(r, "VENDOR_NAME_VARIANT")),
                         "'GR' must not merge with 'Graybar'")
        reread = self.by_code(r, "IMPORT_REREADS_SAME_FILE")[0]
        self.assertEqual((reread["noChangeRuns"], reread["succeeded"]), (3, 4))
        newest = self.by_code(r, "IMPORTED_FILE_NOT_NEWEST_TRACKER")[0]
        self.assertTrue(newest["newestTracker"].endswith("PO Tracker 26-10-26.xlsx"))
        self.assertIn("## Suppliers (active PO lines)", health.render_markdown(r))

    def test_unimported_date_column_is_distinguished_from_blank_source(self):
        r = self.analyze(eta_rows(), extra_sheet=True)
        moved = self.by_code(r, "TRACKER_DATE_COLUMN_NOT_IMPORTED")
        self.assertEqual({f["column"] for f in moved}, {"eta"})
        self.assertEqual(moved[0]["dueFilled"], 0)
        self.assertEqual(moved[0]["lineRows"], 11, "blank rows are not line rows")
        self.assertEqual(len(self.by_code(r, "TRACKER_SHEET_NOT_IMPORTED")), 1)
        self.assertEqual(len(self.by_code(r, "TRACKER_CONTENT_UNREADABLE")), 1)
        self.assertFalse(self.by_code(r, "TRACKER_DUE_DATES_BLANK_IN_SOURCE"))
        content = r["procurement"]["trackerContent"]
        new = next(b for ref, b in content.items() if ref.endswith("26-10-26.xlsx"))
        self.assertTrue(new["importerReads"])
        self.assertEqual(new["columns"]["eta"]["filled"], 11)
        self.assertIn("## Tracker content", health.render_markdown(r))

    def test_source_dates_dropped_by_import_is_a_defect(self):
        r = self.analyze(due_rows(), erp_due=2)
        dropped = self.by_code(r, "DUE_DATE_DROPPED_BY_IMPORT")
        self.assertEqual(len(dropped), 1)
        self.assertEqual((dropped[0]["dueFilled"], dropped[0]["erpFilled"]), (11, 2))
        self.assertFalse(self.by_code(r, "TRACKER_DATE_COLUMN_NOT_IMPORTED"))
        self.assertFalse(self.by_code(r, "TRACKER_LINES_DIFFER_FROM_ERP"))

    def test_blank_source_is_reported_as_data_entry_gap(self):
        rows = [r[:7] for r in eta_rows()]
        rows[0] = HEADER[:7]
        r = self.analyze(rows)
        blank = self.by_code(r, "TRACKER_DUE_DATES_BLANK_IN_SOURCE")
        self.assertEqual(len(blank), 2, "both readable trackers")
        self.assertFalse(self.by_code(r, "DUE_DATE_DROPPED_BY_IMPORT"))

    def test_same_vendor_rules(self):
        self.assertEqual(procurement._same_vendor("Ralphs", "Ralph's"), "same letters")
        self.assertEqual(procurement._same_vendor("LRC", "LRC Wireless"), "prefix")
        self.assertEqual(procurement._same_vendor("Adv Graphics", "Advanced Graphics"), "abbreviation")
        self.assertIsNone(procurement._same_vendor("GR", "Graybar"))
        self.assertIsNone(procurement._same_vendor("dB Spectra", "Spectrum Camera"))


if __name__ == "__main__":
    unittest.main()
