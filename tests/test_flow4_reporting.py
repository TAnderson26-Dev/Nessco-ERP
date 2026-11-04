"""Flow 4 contracts, expression checks, financial cases, end-to-end runs, and package parity."""
import copy
import datetime as dt
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests/harness"))
from flow4_fixture import sample_lists  # noqa: E402
from flow4_simulator import Simulator  # noqa: E402

spec = importlib.util.spec_from_file_location("reporting", ROOT / "tools/build_reporting_flow.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)
STARTER = ROOT / "packages/exports/ERPReporting_20261016160410.zip"
DONOR = ROOT / "packages/exports/ERPPOTracker_20261015163615.zip"
FUNCTIONS = {
    "add", "addDays", "addHours", "and", "base64ToString", "body", "coalesce", "concat", "contains",
    "convertFromUtc", "createArray", "dayOfWeek", "dayOfYear", "div", "empty", "equals", "first", "float", "formatDateTime",
    "formatNumber", "greater", "greaterOrEquals", "if", "int", "item", "items", "join", "json",
    "last", "length", "less", "max", "min", "mod", "mul", "not", "or", "outputs", "parameters",
    "replace", "reverse", "setProperty", "sort", "split", "startsWith", "string", "sub", "take",
    "ticks", "toLower", "union", "utcNow", "variables", "workflow", "xml", "xpath",
}


def levels(actions, depth=0):
    yield depth, actions
    for action in actions.values():
        yield from levels(action.get("actions", {}), depth + 1)
        yield from levels(action.get("else", {}).get("actions", {}), depth + 1)


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


class Expression:
    """Small test parser for the WDL subset generated here, not a runtime."""

    def __init__(self, text):
        self.tokens = re.findall(r"'(?:[^']|'')*'|[A-Za-z_$][\w$]*|-?\d+(?:\.\d+)?|[^\s]", text)
        self.pos = 0

    def pop(self, expected=None):
        token = self.tokens[self.pos]
        self.pos += 1
        if expected is not None and token != expected:
            raise AssertionError(f"Expected {expected}, got {token}")
        return token

    def parse(self):
        token = self.pop()
        if token.startswith("'"):
            node = ("literal", token[1:-1].replace("''", "'"))
        elif token in ("true", "false", "null"):
            node = ("literal", {"true": True, "false": False, "null": None}[token])
        elif re.fullmatch(r"-?\d+(?:\.\d+)?", token):
            node = ("literal", Decimal(token))
        else:
            if token not in FUNCTIONS:
                raise AssertionError(f"Unknown WDL function: {token}")
            self.pop("(")
            args = []
            if self.tokens[self.pos] != ")":
                while True:
                    args.append(self.parse())
                    if self.tokens[self.pos] != ",":
                        break
                    self.pop(",")
            self.pop(")")
            node = ("call", token, args)
        while self.pos < len(self.tokens) and self.tokens[self.pos] in ("?", "["):
            if self.tokens[self.pos] == "?":
                self.pop("?")
            self.pop("[")
            key = self.parse()
            self.pop("]")
            node = ("property", node, key)
        return node

    def complete(self):
        node = self.parse()
        if self.pos != len(self.tokens):
            raise AssertionError(f"Trailing tokens: {self.tokens[self.pos:]}")
        return node


def plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def evaluate(expression, row, **context):
    """Evaluate one generated expression with the simulator's WDL functions."""
    sim = Simulator({"actions": {}}, {})
    sim.variables = plain(context.get("variables", {}))
    sim.items = plain(context.get("items", {}))
    for kind in ("body", "outputs"):
        for name, value in context.get(kind, {}).items():
            sim.results.setdefault(name, {"body": None, "outputs": None})[kind] = plain(value)
    text = expression if expression.startswith("@") else "@" + expression
    return sim.with_item(plain(row), lambda: sim.evaluate(text))


def run_report(lists, files=None, now="2026-10-16T16:28:20Z", folders=None):
    sim = Simulator(builder.build_definition(), lists, files, folders, now=now)
    sim.declared_fields = {s["title"]: set(s["fields"]) for s in builder.SOURCES}
    sim.run()
    return sim


class ReportingDefinitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.definition = builder.build_definition()
        cls.actions = {n: a for _, group in levels(cls.definition["actions"]) for n, a in group.items()}

    def test_manual_only_sequential_and_bounded(self):
        trigger, = self.definition["triggers"].values()
        self.assertEqual((trigger["type"], trigger["kind"]), ("Request", "Button"))
        self.assertEqual(trigger["runtimeConfiguration"]["concurrency"]["runs"], 1)
        self.assertLess(len(self.actions), 500)
        self.assertLessEqual(max(d for d, group in levels(self.definition["actions"]) if group), 8)
        for action in self.actions.values():
            if action["type"] == "Foreach":
                self.assertEqual(action["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
            if action["type"] == "InitializeVariable":
                self.assertEqual(len(action["inputs"]["variables"]), 1)
                self.assertIn(action, self.definition["actions"].values())
        text = json.dumps(self.definition)
        self.assertNotIn("SendEmail", text)
        self.assertNotIn("Recurrence", text)

    def test_references_scopes_and_expression_syntax(self):
        for depth, group in levels(self.definition["actions"]):
            for name, action in group.items():
                for dep in action["runAfter"]:
                    self.assertIn(dep, group, name)
                for text in strings(action.get("inputs", {})):
                    for ref in re.findall(r"(?:body|outputs|items)\('([^']+)'\)", text):
                        self.assertIn(ref, self.actions, name)
        checked = 0
        for text in strings(self.definition):
            expressions = ([text[1:]] if text.startswith("@") and not text.startswith("@{")
                           else re.findall(r"@\{(.*?)\}", text))
            for expression in expressions:
                with self.subTest(expression=expression):
                    Expression(expression).complete()
                checked += 1
        self.assertGreater(checked, 150)

    def test_trigger_and_action_names_are_globally_case_insensitive_unique(self):
        names = list(self.definition["triggers"])
        names.extend(n for _, group in levels(self.definition["actions"]) for n in group)
        self.assertEqual(len(names), len({n.casefold() for n in names}))
        builder.validate_unique_names(self.definition)
        for duplicate in ("Project_po", "Project_requisitions", "Project_exceptions", "MANUAL"):
            with self.subTest(duplicate=duplicate):
                invalid = builder.build_definition()
                invalid["actions"]["Collision_Test"] = {
                    "type": "Scope", "actions": {duplicate: {"type": "Compose", "inputs": 0}}}
                with self.assertRaisesRegex(ValueError, "Duplicate trigger/action names"):
                    builder.validate_unique_names(invalid)

    def test_complete_reads_and_field_contracts(self):
        self.assertEqual(self.actions["Page_Source"]["limit"], {"count": 60, "timeout": "PT1H"})
        self.assertIn("Id gt @{variables('Cursor')}",
                      self.actions["Read_Page"]["inputs"]["parameters"]["parameters/uri"])
        self.assertEqual(self.actions["Check_Complete_Read"]["expression"], "@variables('MorePages')")
        self.assertIn("greaterOrEquals", self.actions["Set_More_Pages"]["inputs"]["value"])
        self.assertIn("odata.nextLink", self.actions["Set_More_Pages"]["inputs"]["value"])
        self.assertIn("@odata.nextLink", self.actions["Set_More_Pages"]["inputs"]["value"])
        self.assertIn("REPORT_FIELDS_INCOMPLETE", self.actions["Field_Page_Reason"]["inputs"]["value"])
        self.assertIn("REPORT_READ_LIMIT", self.actions["Incomplete_Read_Reason"]["inputs"]["value"])
        missing = self.actions["Missing_Fields"]["inputs"]["where"]
        self.assertIn("'Id'),'ID'", missing)
        req = next(s for s in builder.SOURCES if s["key"] == "requisitions")
        self.assertIn("Project", req["fields"])  # REST's ProjectId is not an internal field name.
        self.assertNotIn("ProjectId", req["fields"])
        po = next(s for s in builder.SOURCES if s["key"] == "po")
        self.assertIn("LineType", po["fields"])
        self.assertIn("Importer'],'PO Tracker'", self.actions["Project_Runs"]["inputs"]["where"])
        self.assertIn("REPORT_PROJECT_KEYS", self.actions["Project_Keys_Reason"]["inputs"]["value"])
        self.assertIn("Report_Failed", self.definition["actions"])

    def test_commitment_amounts_and_currency_separation(self):
        valid = dict(IsActive=True, Importable=True, PoNumber="PO1", LineStatus="OPEN",
                     PoStatus="OPEN", LineTotal=Decimal("12.50"), PurchaseCurrency="USD", Supplier="A")
        cases = [
            ({}, True), ({"LineTotal": Decimal("0")}, True),
            ({"LineTotal": Decimal("-2.25")}, True), ({"LineTotal": None}, False),
            ({"PoNumber": ""}, False), ({"PoNumber": None}, False),
            ({"LineStatus": "CANCELLED"}, False), ({"PoStatus": "CANCELLED"}, False),
            ({"IsActive": False}, False), ({"Importable": False}, False),
        ]
        for patch, expected in cases:
            with self.subTest(patch=patch):
                self.assertEqual(evaluate(builder.COMMITMENT, valid | patch), expected)
        rows = [valid, valid | {"LineTotal": Decimal("-2.25")},
                valid | {"LineTotal": Decimal("0")},
                valid | {"PurchaseCurrency": "GBP", "LineTotal": Decimal("99")},
                valid | {"PurchaseCurrency": None, "Supplier": None, "LineTotal": Decimal("5")},
                valid | {"PoStatus": "CANCELLED", "LineTotal": Decimal("1000")}]
        keys = self.actions["Vendor_Currency_Keys"]["inputs"]["select"]
        totals = {}
        for row in rows:
            if evaluate(builder.COMMITMENT, row):
                key = tuple(evaluate(keys[k], row) for k in ("vendor", "currency"))
                totals[key] = totals.get(key, Decimal("0")) + row["LineTotal"]
        self.assertEqual(totals, {("A", "USD"): Decimal("10.25"), ("A", "GBP"): Decimal("99"),
                                 ("(Vendor not recorded)", "(Currency not recorded)"): Decimal("5")})
        self.assertEqual(self.actions["Vendor_XML"]["inputs"],
                         {"root": {"row": "@body('Vendor_Amounts')"}})
        self.assertIn("sum(/root/row/amount)", self.actions["Vendor_Total"]["inputs"])
        self.assertEqual(self.actions["Currency_Amounts"]["inputs"]["from"],
                         "@body('Currency_Vendors')")
        self.assertEqual(self.actions["Ranked_Vendors"]["inputs"],
                         "@reverse(sort(body('Currency_Vendors'),'Total'))")
        self.assertIn("take(outputs('Ranked_Vendors'),12)", self.actions["Vendor_Bars"]["inputs"]["from"])
        self.assertIn("take(outputs('Company_Ranked_Vendors'),10)",
                      self.actions["Company_Vendor_Bars"]["inputs"]["from"])

    def test_outstanding_excludes_cancelled_charges_and_unknown_receipts(self):
        row = dict(IsActive=True, Importable=True, PoNumber="PO1", PoStatus="OPEN",
                   LineType="MATERIAL", LineStatus="OPEN")
        for status in ("OPEN", "PARTIALLY_RECEIVED", "BACKORDERED"):
            self.assertTrue(evaluate(builder.OUTSTANDING, row | {"LineStatus": status}))
        for patch in ({"LineStatus": "RECEIVED"}, {"LineStatus": "NOT_ORDERED"},
                      {"PoStatus": "CANCELLED"}, {"LineType": "CHARGE"}, {"PoNumber": ""}):
            self.assertFalse(evaluate(builder.OUTSTANDING, row | patch))
        view = self.actions["Outstanding_View"]["inputs"]["select"]
        line = {"QtyOrdered": 10, "QtyReceived": None}
        self.assertEqual(evaluate(view["Received"], line), "Not recorded")
        self.assertEqual(evaluate(view["Remaining"], line), "Unknown")
        self.assertEqual(evaluate(view["Received"], line | {"QtyReceived": 0}), "0")
        self.assertEqual(evaluate(view["Remaining"], line | {"QtyReceived": 3.5}), "6.5")
        self.assertEqual(evaluate(view["Remaining"], line | {"QtyReceived": 12}), "0")

    def test_due_dates_overdue_and_undated_lines(self):
        view = self.actions["Outstanding_View"]["inputs"]["select"]
        today = {"outputs": {"Report_Date": "2026-10-17"}}
        # Flow 3 writes noon UTC; SharePoint can also return Houston midnight (CDT and CST).
        for stamp in ("2026-10-16T12:00:00Z", "2026-10-16T05:00:00Z", "2026-10-16T06:00:00Z"):
            due = {"DueDate": stamp}
            self.assertTrue(evaluate(builder.OVERDUE, due, **today), stamp)
            self.assertIn("16 Oct 2026<br><span class=\"over\">1 d overdue", evaluate(view["Due"], due, **today))
            self.assertFalse(evaluate(builder.OVERDUE, {"DueDate": stamp.replace("-16T", "-17T")}, **today))
            self.assertNotIn("overdue", evaluate(view["Due"], {"DueDate": stamp.replace("-16T", "-17T")}, **today))
        winter = {"DueDate": "2026-12-01T12:00:00Z"}
        self.assertIn("01 Dec 2026", evaluate(view["Due"], winter, outputs={"Report_Date": "2026-12-01"}))
        for missing in (None, ""):
            undated = {"DueDate": missing}
            self.assertFalse(evaluate(builder.OVERDUE, undated, **today))
            self.assertTrue(evaluate(builder.UNDATED, undated))
            self.assertIn("Not recorded", evaluate(view["Due"], undated, **today))
        ranks = [evaluate(view["Rank"], {"DueDate": d}) for d in
                 (None, "2026-12-01T06:00:00Z", "2026-09-01T05:00:00Z")]
        self.assertEqual(sorted(range(3), key=ranks.__getitem__), [2, 1, 0])
        undated = [evaluate(view["Rank"], {"DueDate": None, "PoNumber": po, "Id": i})
                   for po, i in (("405002211", 7), ("405002069", 90), ("405002069", 12))]
        self.assertEqual(sorted(range(3), key=undated.__getitem__), [2, 1, 0])
        self.assertEqual(self.actions["Outstanding_Priority"]["inputs"],
                         "@sort(body('Outstanding_View'),'Rank')")
        self.assertIn("Central Standard Time", self.actions["Report_Date"]["inputs"])

    def test_text_is_escaped_and_clipped(self):
        self.assertEqual(evaluate(builder.clip("item()?['t']", 10), {"t": "A&B <C>"}), "A&amp;B &lt;C&gt;")
        self.assertEqual(evaluate(builder.clip("item()?['t']", 10), {"t": "<" * 20}),
                         "&lt;" * 9 + "&#8230;")
        self.assertEqual(evaluate(builder.clip("item()?['t']", 10), {"t": None}), "")
        self.assertTrue(json.dumps(self.definition).isascii())

    def test_bars_are_border_based_and_proportional(self):
        expression = builder.bar("item()?['value']", "item()?['scale']")
        for value, scale, width in ((100, 100, 100), (50, 100, 50), (0.4, 100, 1), (19.6, 100, 20),
                                    (150, 100, 100), (0, 100, None), (-25, 100, None),
                                    (-25, -25, None), (0, 0, None)):
            with self.subTest(value=value, scale=scale):
                html = evaluate(expression, {"value": value, "scale": scale})
                self.assertEqual(html, "" if width is None else
                                 f'<div class="bar" style="width:{width}%"></div>')
        self.assertEqual(evaluate(builder.share("item()?['v']", "item()?['s']"), {"v": 1, "s": 3}), "33.3%")
        self.assertEqual(evaluate(builder.share("item()?['v']", "item()?['s']"), {"v": 1, "s": 0}), "&#8212;")
        self.assertIn(".bar{height:0;border-top:7pt solid", builder.HEADER)
        vendor = self.actions["Vendor_Bars"]["inputs"]["select"]
        html = evaluate(vendor, {"Vendor": "Vendor <A> & Co", "Total": 50.0, "POs": 2, "Lines": 1234},
                        outputs={"Currency_Total": 200.0})
        self.assertIn("<td>Vendor &lt;A&gt; &amp; Co</td>", html)
        self.assertIn('<td class="n">1,234</td><td class="n">50.00</td>', html)
        self.assertIn("width:25%", html)
        self.assertIn("25.0%", html)
        for obsolete in ("Vendor_Table", "Status_Table", "Vendor_Chart", "Outstanding_Table",
                         "Requisition_Table", "Coverage_Table"):
            self.assertNotIn(obsolete, self.actions)
        status = self.actions["Status_Bars"]["inputs"]["select"]
        html = evaluate(status, {"Status": "PARTIALLY_RECEIVED", "Count": 2},
                        body={"Project_PO": [1, 2, 3, 4]}, outputs={"Status_Labels": builder.STATUS_LABELS})
        self.assertIn("<td>Partially received</td>", html)
        self.assertIn("width:50%", html)
        html = evaluate(status, {"Status": "ODD<X>", "Count": 1},
                        body={"Project_PO": [1]}, outputs={"Status_Labels": builder.STATUS_LABELS})
        self.assertIn("<td>ODD&lt;X&gt;</td>", html)

    def test_project_section_only_for_projects_with_records(self):
        expression = self.actions["Project_Section"]["expression"]
        empty = {"Project_PO": [], "Project_Exceptions": [], "Project_Requisitions": []}
        self.assertFalse(evaluate(expression, {}, body=empty))
        self.assertFalse(evaluate(expression, {}, body=empty | {"Project_Requisitions": [1]}))
        for source in ("Project_PO", "Project_Exceptions"):
            self.assertTrue(evaluate(expression, {}, body=empty | {source: [1]}), source)
        # Requisitions are collected for Appendix C whether or not a detail section renders.
        self.assertIn("Append_Requisitions", self.actions["Project_Section"]["runAfter"])
        self.assertNotIn("Append_Requisitions", self.actions["Project_Section"]["actions"])
        self.assertEqual(self.actions["Record_Project"]["runAfter"], {"Project_Section": ["Succeeded"]})

    def test_findings_group_all_records_by_severity_and_code(self):
        raw = (
            [{"Severity": None, "ExceptionCode": None, "Message": None}]
            + [{"Severity": "INFO", "ExceptionCode": "RECEIVED_QTY_NOT_RECORDED",
              "Message": "Received quantity blank."}] * 300
            + [{"Severity": "WARNING", "ExceptionCode": "DUE_DATE_MISSING",
                "Message": "Open line missing date."}] * 58
            + [{"Severity": "WARNING", "ExceptionCode": "DUE_DATE_MISSING",
                "Message": "Different explanation."}]
            + [{"Severity": "ERROR", "ExceptionCode": "INVALID", "Message": "Invalid line."}]
        )
        source = self.actions["Finding_Keys"]["inputs"]
        self.assertEqual(source["from"], "@body('Project_Exceptions')")
        keys = [{k: evaluate(expr, row) for k, expr in source["select"].items()} for row in raw]
        unique = []
        for key in keys:
            if key not in unique:
                unique.append(key)
        groups = []
        for key in unique:
            predicate = self.actions["Matching_Findings"]["inputs"]["where"]
            matching = [row for row in raw if evaluate(
                predicate, row, items={"Summarize_Findings": key})]
            messages = [evaluate(self.actions["Finding_Messages"]["inputs"]["select"], row)
                        for row in matching]
            groups.append({k: evaluate(expr, {}, items={"Summarize_Findings": key},
                                      body={"Matching_Findings": matching, "Finding_Messages": messages})
                           for k, expr in self.actions["Append_Finding_Group"]["inputs"]["value"].items()})
        self.assertEqual(sum(g["Count"] for g in groups), 361)
        self.assertEqual(sorted(g["Count"] for g in groups), [1, 1, 59, 300])
        ordered = sorted(groups, key=lambda g: g["Priority"])
        self.assertEqual([g["Severity"] for g in ordered], ["ERROR", "WARNING", "INFO", "(UNSPECIFIED)"])
        due = ordered[1]
        self.assertEqual((due["Message"], due["Variants"]), ("Open line missing date.", 2))
        self.assertEqual(ordered[2]["Variants"], 1)
        small = [g for g in groups if g["Severity"] == "WARNING"][0]
        self.assertLess(evaluate(self.actions["Append_Finding_Group"]["inputs"]["value"]["Priority"], {},
                                 items={"Summarize_Findings": {"Severity": "WARNING"}},
                                 body={"Matching_Findings": [1] * 500}), small["Priority"])
        rows = self.actions["Finding_Rows"]["inputs"]["select"]
        self.assertIn("2 distinct messages", evaluate(rows, due))
        self.assertNotIn("distinct", evaluate(rows, ordered[2]))
        self.assertEqual(self.actions["Finding_Rows"]["inputs"]["from"],
                         "@sort(variables('FindingRows'),'Priority')")
        self.assertEqual(self.actions["Reset_Finding_Rows"]["inputs"]["value"], [])
        self.assertIn("not unique PO lines", self.actions["Exception_Table"]["inputs"]["value"])

    def test_snapshots_ignore_write_timestamps_and_compare_real_fields(self):
        fields = self.actions["Snapshot_Fields_po"]["inputs"]["select"]
        self.assertNotIn("LastWrittenAt", fields)
        self.assertNotIn("LastWrittenRun", fields)
        for field in ("RowHash", "LineTotal", "IsActive", "QtyReceived", "Supplier"):
            self.assertIn(field, fields)
        previous = [{"key": "po:1", "source": "po", "project": "625003", "state": "old"},
                    {"key": "exceptions:2", "source": "exceptions", "project": "625003", "state": "old"},
                    {"key": "po:3", "source": "po", "project": "625003", "state": "old"}]
        current = [previous[0] | {"state": "new"},
                   {"key": "po:4", "source": "po", "project": "625003", "state": "new"},
                   {"key": "demand:8", "source": "demand", "project": "", "state": "new"}]
        context = {"variables": {"Previous": {"connected": ["po", "exceptions"], "rows": previous},
                                 "Connected": ["po", "demand"]},
                   "body": {"Previous_Keys": [r["key"] for r in previous],
                            "Previous_States": [r["key"] + "#" + r["state"] for r in previous],
                            "Current_Keys": [r["key"] for r in current]}}
        for label, rows, expected in (("Added", current, ["po:4"]), ("Changed", current, ["po:1"]),
                                      ("Removed", previous, ["po:3"])):
            predicate = self.actions[label + "_Records"]["inputs"]["where"]
            self.assertEqual([r["key"] for r in rows if evaluate(predicate, r, **context)], expected)
        self.assertIn("First_Report_Notice", self.actions)
        schema = self.actions["Validate_Baseline_Structure"]["inputs"]["schema"]
        self.assertEqual(schema["properties"]["rows"]["type"], "array")
        self.assertIn("connected", schema["required"])

    def test_unchanged_record_after_reimport_does_not_change_snapshot(self):
        projection = self.actions["Snapshot_Fields_po"]["inputs"]["select"]
        original = {"Id": 1, "Title": "PO1 line 1", "ProjectNumber": "625003",
                    "LineTotal": 100, "IsActive": True, "QtyReceived": 0,
                    "RowHash": "business-hash", "LastWrittenAt": "2026-10-15",
                    "LastWrittenRun": "run-a"}

        def state(row):
            projected = {key: evaluate(expr, row) for key, expr in projection.items()}
            return evaluate(self.actions["Normalize_po"]["inputs"]["select"]["state"], projected)

        self.assertEqual(state(original), state(original | {"LastWrittenAt": "2026-10-16",
                                                            "LastWrittenRun": "run-b"}))
        for change in ({"LineTotal": 200}, {"QtyReceived": 1}, {"IsActive": False},
                       {"Supplier": "Another vendor"}, {"LineType": "CHARGE"}):
            self.assertNotEqual(state(original), state(original | change))

    def test_publication_only_follows_all_verified_outputs(self):
        chain = ("Create_Report_HTML", "Conversion_Delay", "Convert_Report_PDF", "Check_PDF_Content",
                 "Ensure_Report_Folders", "Save_Report_PDF", "Find_Weekly_PDF", "Replace_Weekly_PDF",
                 "Publish_Report_PDF", "Build_Snapshot", "Archive_Snapshot", "Publish_Baseline")
        for prev, current in zip(chain, chain[1:]):
            self.assertEqual(self.actions[current]["runAfter"], {prev: ["Succeeded"]})
        self.assertEqual(self.actions["Create_Report_HTML"]["runAfter"],
                         {"Check_HTML_Size": ["Succeeded"]})
        self.assertIn("1500000", self.actions["Check_HTML_Size"]["expression"])
        self.assertIn("JVBERi0", self.actions["Check_PDF_Content"]["expression"])
        self.assertEqual(self.actions["Convert_Report_PDF"]["inputs"]["parameters"]["type"], "PDF")
        self.assertEqual(self.actions["Report_Failed"]["type"], "Terminate")
        self.assertEqual(self.actions["Report_Failed"]["runAfter"],
                         {"Build_Report": ["Failed", "TimedOut"]})
        self.assertIn("ReportStopReason", self.actions["Report_Failed"]["inputs"]["runError"]["message"])
        self.assertIn("NOT VERIFIED", json.dumps(self.definition))
        self.assertIn("NOT CONNECTED", json.dumps(self.definition))


class ReportingWeekTests(unittest.TestCase):
    """ISO 8601 week naming from the Houston report date."""

    def week(self, report_date):
        sim = Simulator(builder.build_definition(), {})
        sim.results["Report_Date"] = {"outputs": report_date, "body": report_date}
        actions = builder.build_definition()["actions"]["Build_Report"]["actions"]
        out = {}
        for name in ("Week_Start", "Week_Key", "Week_Folder"):
            out[name] = sim.evaluate(actions[name]["inputs"])
            sim.results[name] = {"outputs": out[name], "body": out[name]}
        return out["Week_Key"], out["Week_Folder"]

    def test_iso_weeks_including_year_boundaries(self):
        cases = {
            "2026-10-16": ("2026-W42", "2026-W42 (12 Oct - 18 Oct)"),
            "2026-10-12": ("2026-W42", "2026-W42 (12 Oct - 18 Oct)"),
            "2026-10-18": ("2026-W42", "2026-W42 (12 Oct - 18 Oct)"),
            "2026-11-01": ("2026-W44", "2026-W44 (26 Oct - 01 Nov)"),
            "2026-12-31": ("2026-W53", "2026-W53 (28 Dec - 03 Jan)"),
            "2027-01-03": ("2026-W53", "2026-W53 (28 Dec - 03 Jan)"),
            "2027-01-04": ("2027-W01", "2027-W01 (04 Jan - 10 Jan)"),
            "2024-12-30": ("2025-W01", "2025-W01 (30 Dec - 05 Jan)"),
        }
        for day, expected in cases.items():
            with self.subTest(day=day):
                self.assertEqual(self.week(day), expected)
                iso = dt.date.fromisoformat(day).isocalendar()
                self.assertEqual(expected[0], f"{iso[0]}-W{iso[1]:02d}")

    def test_houston_evening_run_uses_houston_week(self):
        sim = run_report(sample_lists(), now="2026-10-19T03:30:00Z")
        self.assertIn("ERP Reports/2026-W42 (12 Oct - 18 Oct)/Operations Report - 2026-W42.pdf", sim.files)


class ReportingEndToEndTests(unittest.TestCase):
    """Runs the whole definition twice offline: first report, then a compared report."""

    @classmethod
    def setUpClass(cls):
        cls.lists = sample_lists()
        cls.first = run_report(cls.lists)
        changed = copy.deepcopy(cls.lists)
        changed["ERP PO Lines"][10]["LineTotal"] = 1.0
        changed["ERP PO Lines"].append(dict(changed["ERP PO Lines"][0], Id=9999, RowHash="new"))
        cls.second = run_report(changed, dict(cls.first.files), now="2026-10-17T15:00:00Z",
                                folders=cls.first.folders)
        cls.third = run_report(changed, dict(cls.second.files), now="2026-10-19T15:00:00Z",
                               folders=cls.second.folders)

    def test_runs_succeed_and_write_only_report_outputs(self):
        week = "ERP Reports/2026-W42 (12 Oct - 18 Oct)"
        pdf = f"{week}/Operations Report - 2026-W42.pdf"
        self.assertEqual(self.first.writes, [
            ("Create_Report_HTML", self.first.writes[0][1]),
            ("Create_Week_Folder", week + "/"),
            ("Create_Snapshot_Folder", week + "/JSON/"),
            ("Create_System_Folder", "ERP Reports/_System/"),
            ("Save_Report_PDF", f"{week}/Operations Report - 2026-W42 - run 20261016-162820.pdf"),
            ("Publish_Report_PDF", pdf),
            ("Archive_Snapshot", f"{week}/JSON/Operations-Snapshot-20261016-162820.json"),
            ("Publish_Baseline", "ERP Reports/_System/ERP-Reporting-Baseline-v1.json"),
        ])
        self.assertEqual([w[0] for w in self.second.writes],
                         ["Create_Report_HTML", "Save_Report_PDF", "Recycle_Previous_PDF",
                          "Publish_Report_PDF", "Archive_Snapshot", "Publish_Baseline"])
        self.assertEqual(self.second.recycled[0][0], pdf)
        for sim in (self.first, self.second, self.third):
            self.assertEqual(sim.failed, [])
            self.assertIsNone(sim.terminated)

    def test_weekly_folder_layout(self):
        self.assertEqual(sorted(self.third.files), [
            "ERP Reports/2026-W42 (12 Oct - 18 Oct)/JSON/Operations-Snapshot-20261016-162820.json",
            "ERP Reports/2026-W42 (12 Oct - 18 Oct)/JSON/Operations-Snapshot-20261017-150000.json",
            "ERP Reports/2026-W42 (12 Oct - 18 Oct)/Operations Report - 2026-W42.pdf",
            "ERP Reports/2026-W43 (19 Oct - 25 Oct)/JSON/Operations-Snapshot-20261019-150000.json",
            "ERP Reports/2026-W43 (19 Oct - 25 Oct)/Operations Report - 2026-W43.pdf",
            "ERP Reports/_System/ERP-Reporting-Baseline-v1.json",
        ])
        self.assertEqual(self.third.recycled, [])
        snapshot = json.loads(self.third.files[
            "ERP Reports/2026-W43 (19 Oct - 25 Oct)/JSON/Operations-Snapshot-20261019-150000.json"])
        self.assertEqual((snapshot["reportType"], snapshot["reportTitle"], snapshot["week"]),
                         ("Operations", "Operations Report", "2026-W43"))
        self.assertEqual(snapshot["pdf"], "2026-W43 (19 Oct - 25 Oct)/Operations Report - 2026-W43.pdf")
        self.assertIn("Week 2026-W43 &#183; 19 Oct &#8211; 25 Oct 2026", self.third.converted)

    def test_legacy_root_baseline_is_migrated_to_system(self):
        legacy = {"ERP Reports/ERP-Reporting-Baseline-v1.json":
                  self.first.files["ERP Reports/_System/ERP-Reporting-Baseline-v1.json"],
                  "ERP Reports/ERP-Report-20261016-171330-x.pdf": "JVBERi0"}
        sim = run_report(self.lists, legacy, now="2026-10-17T15:00:00Z")
        self.assertEqual(sim.failed, [])
        self.assertEqual(sim.variables["BaselinePath"], "/ERP Reports/ERP-Reporting-Baseline-v1.json")
        self.assertIn("0 added, 0 changed, 0 removed", sim.converted)
        self.assertIn("ERP Reports/_System/ERP-Reporting-Baseline-v1.json", sim.files)
        self.assertIn("ERP Reports/ERP-Reporting-Baseline-v1.json", sim.files)
        self.assertIn("ERP Reports/ERP-Report-20261016-171330-x.pdf", sim.files)
        self.assertEqual(self.second.variables["BaselinePath"],
                         "/ERP Reports/_System/ERP-Reporting-Baseline-v1.json")

    def test_document_structure_and_escaping(self):
        html = self.second.converted
        self.assertTrue(html.startswith("<!DOCTYPE html>") or html.startswith("<html"), html[:40])
        self.assertTrue(html.isascii())
        headings = [re.sub(r'<span class="eyebrow">[^<]*</span>', "", h)
                    for h in re.findall(r"<h2>(.*?)</h2>", html)]
        self.assertEqual(headings, ["Operations summary", "Data coverage", "625003 &#8212; Kaskida",
                                    "Changes since previous report", "Outstanding material lines",
                                    "Vendor commitment register", "Requisition register",
                                    "Change detail", "Definitions and audit"])
        order = ["Requires attention", "Committed spend by currency", "Priority outstanding material lines",
                 "Open data-quality findings"]
        positions = [html.find(h) for h in order]
        self.assertNotIn(-1, positions, dict(zip(order, positions)))
        self.assertEqual(positions, sorted(positions))
        self.assertIn("Smith &amp; Sons &lt;Houston&gt;", html)
        self.assertNotIn("Smith & Sons <Houston>", html)
        self.assertIn("(Currency not recorded)", html)
        self.assertNotIn("UNSPECIFIED", html)
        self.assertIn("1 added, 1 changed, 0 removed", html)
        for project in ("625003-100", "625003-097"):
            self.assertNotIn(project + " &#8212; Kaskida</h2>", html)
            self.assertIn(f'<td class="nowrap">{project}</td>', html)
        self.assertIn("Charge", html)
        self.assertNotIn("CHARGE</td>", html)
        self.assertIn("this report establishes the baseline", self.first.converted)
        self.assertEqual(html.count("<html"), 1)
        self.assertEqual(html.count("<section"), html.count("</section>"))
        self.assertEqual(html.count("<table"), html.count("</table>"))

    def test_baseline_and_snapshot_round_trip(self):
        baseline = json.loads(self.second.files["ERP Reports/_System/ERP-Reporting-Baseline-v1.json"])
        self.assertEqual(baseline["schemaVersion"], builder.SCHEMA)
        self.assertEqual(len([r for r in baseline["rows"] if r["source"] == "po"]),
                         len(self.lists["ERP PO Lines"]) + 1)


@unittest.skipUnless(STARTER.exists() and DONOR.exists(), "export fixtures not present")
class ReportingPackageTests(unittest.TestCase):
    def test_python_powershell_and_rebuild_match(self):
        donor = builder.donor_settings(DONOR)
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            out = tmp / "python.zip"
            flow = builder.build_package(STARTER, out, donor)
            with zipfile.ZipFile(STARTER) as old, zipfile.ZipFile(out) as new:
                definition = builder.flow_path({n: None for n in new.namelist()})
                self.assertEqual(set(old.namelist()), set(new.namelist()))
                self.assertEqual(flow["name"], json.loads(old.read(definition))["name"])
                prefix = definition.rsplit("/", 1)[0]
                manifest = json.loads(new.read("manifest.json"))
                resource = manifest["resources"][prefix.rsplit("/", 1)[1]]
                self.assertEqual(resource["suggestedCreationType"], "Update")
                for map_name in ("apisMap", "connectionsMap"):
                    mapping = json.loads(new.read(prefix + "/" + map_name + ".json"))
                    self.assertEqual(set(mapping), {builder.SP, builder.OD})
                    for resource_id in mapping.values():
                        self.assertIn(resource_id, manifest["resources"])
                        self.assertIn(resource_id, resource["dependsOn"])
            for ref in flow["properties"]["connectionReferences"].values():
                self.assertEqual(ref["source"], "Embedded")
            rebuilt = builder.build_package(out, tmp / "rebuilt.zip", donor)
            self.assertEqual(rebuilt, flow)
            script = builder.powershell_builder(donor)
            script.encode("ascii")
            self.assertEqual((ROOT / "powershell" / builder.PS_NAME).read_text(), script)
            self.assertEqual(json.loads((ROOT / "flows/Flow4_Reporting.definition.json").read_text()), flow)
            if not shutil.which("pwsh"):
                self.skipTest("PowerShell not installed")
            for starter, target in ((STARTER, tmp / "pwsh.zip"), (out, tmp / "pwsh-rebuild.zip")):
                result = subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "powershell" / builder.PS_NAME),
                                         "-StarterPackage", str(starter), "-OutputPath", str(target)],
                                        capture_output=True, text=True, timeout=120)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                with zipfile.ZipFile(out) as python_zip, zipfile.ZipFile(target) as ps_zip:
                    self.assertEqual(set(python_zip.namelist()), set(ps_zip.namelist()))
                    for name in python_zip.namelist():
                        if name.endswith(".json"):
                            self.assertEqual(json.loads(python_zip.read(name)),
                                             json.loads(ps_zip.read(name)), name)

    def test_wrong_flow_and_source_overwrite_are_rejected(self):
        donor = builder.donor_settings(DONOR)
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "ERP Reporting"):
                builder.build_package(DONOR, Path(directory) / "wrong.zip", donor)
        with self.assertRaisesRegex(ValueError, "differ"):
            builder.build_package(STARTER, STARTER, donor)


if __name__ == "__main__":
    unittest.main()
