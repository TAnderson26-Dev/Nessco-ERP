"""Tests for office-scripts/PO-Tracker-Import.ts (run offline through Node).

Synthetic grids always run. Real Kaskida snapshot tests run only when the
gitignored samples are present locally.
"""
import glob
import json
import os
import re
import shutil
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "office-scripts", "PO-Tracker-Import.ts")
HARNESS = os.path.join(ROOT, "tests", "harness", "po_tracker_harness.mjs")
EXPORTER = os.path.join(ROOT, "tests", "harness", "xlsx_to_grid.py")
TRACKER_DIR = os.path.join(ROOT, "samples", "procurement", "Procurement", "PO Tracker")
CURRENT = os.path.join(TRACKER_DIR, "PO Tracker 9-2-26.xlsx")

HEADER = ["Status", "Raised By", "PO Number", "PO Date", "Purchase Currency", "Supplier",
          "System", "Part Number", "Qty", "REC", "BO", "UoM", "Item Description",
          "Unit Price\n(Pur Curr.)", "Total Price\n(Pur Curr.)", "PO Value", "Due Date",
          "Comments", "Received Date", "GR No."]
COL = {name.split("\n")[0].rstrip("."): i for i, name in enumerate(HEADER)}


def row(**cells):
    out = [""] * len(HEADER)
    for key, value in cells.items():
        out[COL[key.replace("_", " ")]] = value
    return out


def footer(total, next_title=""):
    out = [""] * len(HEADER)
    out[COL["Status"]] = next_title
    out[COL["PO Value"]] = total
    return out


def run_grid(values, project="625003", source="test.xlsx"):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump({"sheetName": "Sheet1", "rowOffset": 0, "values": values}, handle)
        path = handle.name
    try:
        out = subprocess.run(["node", HARNESS, path, project, source],
                             capture_output=True, text=True, check=True)
        return json.loads(out.stdout)
    finally:
        os.unlink(path)


def run_xlsx(path):
    grid = subprocess.run(["python3", EXPORTER, path], capture_output=True, text=True,
                          check=True).stdout
    return run_grid(json.loads(grid)["values"], source=os.path.basename(path))


def run_workbook(worksheets, project="625003", source="test.xlsx"):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
        json.dump({"worksheets": worksheets}, handle)
        path = handle.name
    try:
        out = subprocess.run(["node", HARNESS, path, project, source],
                             capture_output=True, text=True, check=True)
        return json.loads(out.stdout)
    finally:
        os.unlink(path)


def codes(result, source_row=None):
    return [e["code"] for e in result["exceptions"]
            if source_row is None or e["sourceRow"] == source_row]


@unittest.skipUnless(shutil.which("node"), "node is required")
class SyntheticGridTests(unittest.TestCase):
    def test_header_fields_carry_down_and_footer_reconciles(self):
        result = run_grid([
            ["Block A"],
            HEADER,
            row(Status="open", Raised_By="DW", PO_Number=405000001, PO_Date=46211,
                Purchase_Currency="uSD", Supplier="Graybar", Part_Number="A-1", Qty=2,
                Unit_Price=5, Total_Price=10, Due_Date=46300),
            row(Part_Number="A-2", Qty=1, Unit_Price=3, Total_Price=3, Due_Date=46300),
            footer(13, "Block B"),
            HEADER,
            row(Status="Received", PO_Number=405000002, Purchase_Currency="USD",
                Supplier="EDMO", Part_Number="B-1", Qty=4, REC=4, Unit_Price=1,
                Total_Price=4, Received_Date="2/10/2026\n2/13/2026"),
            footer(4),
        ])
        lines = result["lines"]
        self.assertEqual(len(lines), 3)
        self.assertEqual(lines[1]["poNumber"], "405000001")
        self.assertEqual(lines[1]["supplier"], "Graybar")
        self.assertEqual(lines[1]["currency"], "USD")
        self.assertEqual(lines[0]["poDate"], "2026-07-08")
        self.assertEqual(lines[0]["blockTitle"], "Block A")
        self.assertEqual(lines[2]["blockTitle"], "Block B")
        self.assertEqual(lines[2]["lineStatus"], "RECEIVED")
        self.assertEqual(lines[2]["receivedDate"], "2026-02-13")
        self.assertIn("MULTIPLE_RECEIPT_DATES", lines[2]["exceptionCodes"])
        summary = result["summary"]
        self.assertEqual((summary["blocksWithTotal"], summary["blocksTotalMatched"]), (2, 2))
        self.assertEqual(summary["committedTotal"], 17)
        self.assertEqual(summary["errorCount"], 0)

    def test_line_status_rules(self):
        result = run_grid([
            HEADER,
            row(Status="open", PO_Number=405000001, Purchase_Currency="USD", Part_Number="P",
                Qty=10, REC=4, BO=6, Total_Price=1, Due_Date=46300),
            row(Part_Number="Q", Qty=10, REC=4, Total_Price=1, Due_Date=46300),
            row(Part_Number="R", Qty=1, GR_No="GR1", Total_Price=1),
            row(Part_Number="S", Qty=1, REC="Cancelled", Total_Price=1),
            row(Item_Description="Shipping", Total_Price=25),
            row(Part_Number="T", Qty=1, Total_Price=1),
        ])
        statuses = [line["lineStatus"] for line in result["lines"]]
        self.assertEqual(statuses, ["BACKORDERED", "PARTIALLY_RECEIVED", "RECEIVED",
                                    "CANCELLED", "CHARGE", "OPEN"])
        self.assertIn("RECEIVED_QTY_NOT_RECORDED", result["lines"][2]["exceptionCodes"])
        self.assertIn("DUE_DATE_MISSING", result["lines"][5]["exceptionCodes"])

    def test_po_number_extraction_and_errors(self):
        result = run_grid([
            HEADER,
            row(Status="open", PO_Number="ONLINE order 405002183", Purchase_Currency="USD",
                Part_Number="A", Qty=1, Total_Price=1, Due_Date=46300),
            row(Status="open", PO_Number="40500", Purchase_Currency="USD", Part_Number="B",
                Qty=1, Total_Price=1),
            row(Part_Number="C", Qty=1, Total_Price=1),
        ])
        lines = result["lines"]
        self.assertEqual(lines[0]["poNumber"], "405002183")
        self.assertIn("PO_NUMBER_EXTRACTED", lines[0]["exceptionCodes"])
        self.assertFalse(lines[1]["importable"])
        self.assertFalse(lines[2]["importable"], "carried unreadable PO must stay an error")
        self.assertEqual(result["summary"]["errorCount"], 2)

    def test_lines_without_po_are_demand_not_errors(self):
        result = run_grid([
            HEADER,
            row(Raised_By="DW", Supplier="Graybar", Part_Number="PDG1", Qty=3, Total_Price=9),
            row(Part_Number="PDG2", Qty=1, Total_Price=2),
        ])
        for line in result["lines"]:
            self.assertTrue(line["importable"])
            self.assertEqual(line["lineStatus"], "NOT_ORDERED")
            self.assertTrue(line["lineKey"].startswith("625003|NO-PO|"))
            self.assertIn("PO_NOT_YET_RAISED", line["exceptionCodes"])

    def test_keys_unique_with_occurrence_and_duplicates_flagged(self):
        result = run_grid([
            HEADER,
            row(Status="open", PO_Number=405000001, Purchase_Currency="USD", Part_Number="x 1",
                Qty=1, Unit_Price=2, Total_Price=2, Due_Date=46300),
            row(Part_Number="X  1", Qty=1, Unit_Price=2, Total_Price=2, Due_Date=46300),
        ])
        keys = [line["lineKey"] for line in result["lines"]]
        self.assertEqual(keys, ["625003|405000001|X 1|1", "625003|405000001|X 1|2"])
        self.assertIn("POSSIBLE_DUPLICATE_LINE", result["lines"][1]["exceptionCodes"])

    def test_footer_problems_reported(self):
        result = run_grid([
            HEADER,
            row(Status="open", PO_Number=405000001, Purchase_Currency="USD", Part_Number="A",
                Qty=1, Unit_Price=10, Total_Price=10, Due_Date=46300),
            footer(12),
            footer(100),
            HEADER,
            footer(500, "Empty block"),
        ])
        self.assertIn("BLOCK_TOTAL_MISMATCH", codes(result, 3))
        self.assertIn("FOOTER_TOTAL_WITHOUT_LINES", codes(result, 4))
        self.assertIn("FOOTER_TOTAL_WITHOUT_LINES", codes(result, 6))
        self.assertEqual(result["summary"]["unmatchedFooterTotal"], 600)

    def test_bad_dates_and_numbers_are_flagged_not_guessed(self):
        result = run_grid([
            HEADER,
            row(Status="open", PO_Number=405000001, Purchase_Currency="USD", Part_Number="A",
                Qty=1, Total_Price=1, Due_Date=34.857, Received_Date="7/13 (3)"),
            row(Part_Number="B", Qty=1, REC="EA-Each", Total_Price=1,
                Due_Date="DELIVERED TO SPECTRUM 2/10/2026", Received_Date="GR405002098"),
        ])
        first, second = result["lines"]
        self.assertEqual(first["dueDate"], "")
        self.assertIn("DUE_DATE_UNPARSED", first["exceptionCodes"])
        self.assertIn("RECEIVED_DATE_UNPARSED", first["exceptionCodes"])
        self.assertIn("NUMBER_UNPARSED", second["exceptionCodes"])
        self.assertEqual(second["dueDate"], "2026-02-10")
        self.assertIn("DUE_DATE_HAS_TEXT", second["exceptionCodes"])
        self.assertEqual(second["grNumber"], "405002098")
        self.assertNotIn("RECEIVED_DATE_UNPARSED", second["exceptionCodes"])

    def test_missing_header_and_project_are_errors(self):
        self.assertIn("HEADER_NOT_FOUND", codes(run_grid([["just text"]])))
        result = run_grid([
            HEADER,
            row(Status="open", PO_Number=405000001, Purchase_Currency="USD", Part_Number="A",
                Qty=1, Total_Price=1, Due_Date=46300),
        ], project="")
        self.assertIn("PROJECT_NUMBER_MISSING", codes(result))
        self.assertFalse(result["lines"][0]["importable"])

    def test_main_finds_tracker_sheet_and_reports_what_it_scanned(self):
        tracker = [["Block"], HEADER,
                   row(Status="open", PO_Number=405000001, Purchase_Currency="USD",
                       Part_Number="A", Qty=1, Total_Price=1, Due_Date=46300)]
        result = run_workbook([{"name": "Empty", "values": []},
                               {"name": "Notes", "values": [["hello", "world"]]},
                               {"name": "Sheet1", "values": tracker}])
        self.assertEqual(result["sheetName"], "Sheet1")
        self.assertEqual(result["summary"]["lineCount"], 1)
        self.assertIn("Empty (empty)", result["sheetsScanned"])
        self.assertIn("first row: hello | world", result["sheetsScanned"])
        self.assertIn("(tracker)", result["sheetsScanned"])

        missing = run_workbook([{"name": "Other", "values": [["Some", "Report"]]}])
        self.assertEqual(missing["sheetName"], "")
        self.assertIn("HEADER_NOT_FOUND", codes(missing))
        self.assertIn("Other", missing["sheetsScanned"])

    def test_row_hash_and_exception_keys_support_upserts(self):
        grid = [
            HEADER,
            row(Status="open", PO_Number=405000001, Purchase_Currency="USD", Part_Number="A",
                Qty=1, REC="x", BO="y", Total_Price=1, Due_Date=46300),
            row(Part_Number="B", Qty=2, Total_Price=2, Due_Date=46300),
        ]
        first, again = run_grid(grid), run_grid(grid)
        self.assertEqual(first["schemaVersion"], "PO-TRACKER-IMPORT-2")
        hashes = [line["rowHash"] for line in first["lines"]]
        self.assertEqual(hashes, [line["rowHash"] for line in again["lines"]])
        self.assertTrue(all(re.fullmatch(r"[0-9a-f]{16}", h) for h in hashes))
        grid[2] = row(Part_Number="B", Qty=2, REC=2, Total_Price=2, Due_Date=46300)
        changed = run_grid(grid)
        self.assertEqual(changed["lines"][0]["rowHash"], hashes[0])
        self.assertNotEqual(changed["lines"][1]["rowHash"], hashes[1])
        self.assertNotEqual(run_grid(grid, source="other.xlsx")["lines"][0]["rowHash"], hashes[0])
        keys = [e["exceptionKey"] for e in first["exceptions"]]
        self.assertEqual(len(keys), len(set(keys)))
        self.assertIn("625003|NUMBER_UNPARSED|625003|405000001|A|1|2", keys)

    def test_header_variants_mapped_by_name(self):
        variant = list(HEADER)
        variant[variant.index("Part Number")] = "Item"
        variant[variant.index("REC")] = "Rec"
        variant.insert(7, "")
        values = [variant, [""] * len(variant)]
        values[1][0] = "open"
        values[1][2] = 405000001
        values[1][4] = "USD"
        values[1][8] = "ITM-1"
        values[1][9] = 5
        values[1][10] = 5
        values[1][15] = 50
        result = run_grid(values)
        line = result["lines"][0]
        self.assertEqual((line["partNumber"], line["qtyOrdered"], line["qtyReceived"]),
                         ("ITM-1", 5, 5))
        self.assertEqual(line["lineTotal"], 50)


class ReadOnlyGuardTests(unittest.TestCase):
    def test_script_never_calls_workbook_mutation_apis(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            source = handle.read()
        mutators = re.findall(
            r"\.(set[A-Z]\w*|add\w*|delete\w*|insert\w*|clear\w*|merge\w*|unmerge\w*|"
            r"copyFrom|moveTo|calculate|protect\w*|refresh\w*)\s*\(", source)
        allowed = {"set"}  # Map.set on local maps
        self.assertEqual([m for m in mutators if m not in allowed], [])
        self.assertIn("function main(", source)
        self.assertNotRegex(source, r"(:\s*any\b|\bas\s+any\b|<any>|any\[\])")
        # The Office Scripts editor rejects redeclaring its built-in types;
        # offline type stubs belong in tests/harness/excelscript-stub.d.ts.
        self.assertNotRegex(source, r"\bdeclare\b|namespace\s+ExcelScript")
        self.assertNotRegex(source, r"^\s*(import|export)\b")


@unittest.skipUnless(shutil.which("node") and os.path.exists(CURRENT),
                     "Kaskida PO Tracker samples not present")
class KaskidaSnapshotTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        def snapshot_date(path):
            month, day, year = re.search(r"(\d{1,2})-(\d{1,2})-(\d{2,4})",
                                         os.path.basename(path)).groups()
            year = int(year)
            return (year + 2000 if year < 100 else year, int(month), int(day))
        files = glob.glob(os.path.join(TRACKER_DIR, "**", "*.xlsx"), recursive=True)
        cls.files = sorted(files, key=snapshot_date)
        cls.results = {path: run_xlsx(path) for path in cls.files}

    def test_current_snapshot_reconciles(self):
        summary = self.results[CURRENT]["summary"]
        self.assertEqual(summary["lineCount"], 654)
        self.assertEqual(summary["importableLineCount"], 654)
        self.assertEqual(summary["errorCount"], 0)
        self.assertEqual(summary["poCount"], 109)
        self.assertEqual((summary["blocksWithTotal"], summary["blocksTotalMatched"]), (106, 106))
        self.assertAlmostEqual(summary["committedTotal"], 2650546.27, places=2)
        self.assertAlmostEqual(summary["unmatchedFooterTotal"], 15159.59, places=2)

    def test_every_snapshot_parses_with_unique_keys_and_few_errors(self):
        self.assertGreaterEqual(len(self.files), 20)
        for path, result in self.results.items():
            with self.subTest(snapshot=os.path.basename(path)):
                keys = [line["lineKey"] for line in result["lines"]]
                self.assertEqual(len(keys), len(set(keys)))
                exception_keys = [e["exceptionKey"] for e in result["exceptions"]]
                self.assertEqual(len(exception_keys), len(set(exception_keys)))
                self.assertTrue(all(len(k) <= 255 for k in keys + exception_keys))
                summary = result["summary"]
                self.assertGreater(summary["lineCount"], 300)
                self.assertLessEqual(summary["errorCount"], 6)
                self.assertGreaterEqual(summary["blocksTotalMatched"],
                                        summary["blocksWithTotal"] * 0.9)

    def test_keys_mostly_stable_between_consecutive_snapshots(self):
        for older, newer in zip(self.files, self.files[1:]):
            before = {l["lineKey"] for l in self.results[older]["lines"] if l["poNumber"]}
            after = {l["lineKey"] for l in self.results[newer]["lines"]}
            with self.subTest(snapshot=os.path.basename(newer)):
                self.assertLessEqual(len(before - after), max(5, len(before) * 0.08))


if __name__ == "__main__":
    unittest.main()
