"""Shared release gate (ERR-0029, prevention rule 23).

Every flow in packages/releases/ must be free of the constructs Power Automate has
already rejected: Parse JSON pattern keywords, expressions of 8,192+ characters,
case-duplicate action names, blank Set variable values, zero-argument createArray(),
unknown function names, raw '<' in formatter JSON and action nesting over 8 levels.
Release ZIPs are git-ignored, so the folder checks skip when none are present.
A pass is static evidence only, not import or tenant acceptance.
"""

import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.diag.__main__ import main as diag_main
from tools.diag.release_gate import (EXPRESSION_LIMIT, WDL_FUNCTIONS, check_definition,
                                     check_folder, check_package, expression_code)

ROOT = Path(__file__).resolve().parents[1]
RELEASES = ROOT / "packages" / "releases"
ARCHIVE = ROOT / "packages" / "archive"


def codes(findings):
    return sorted(f.code for f in findings)


def compose(value):
    return {"type": "Compose", "inputs": value, "runAfter": {}}


def nested(depth):
    """A chain of Scopes `depth` actions deep."""
    inner = {"Leaf": compose("@true")}
    for level in range(depth - 1, 0, -1):
        inner = {f"Scope_{level}": {"type": "Scope", "actions": inner, "runAfter": {}}}
    return inner


class ExpressionParsingTests(unittest.TestCase):
    def test_whole_and_interpolated_expressions(self):
        self.assertEqual(expression_code("@concat('a', 'b')"), ["concat('', '')"])
        self.assertEqual(expression_code("x @{first(body('A'))} y @{int('}')}"),
                         ["first(body(''))", "int('')"])
        self.assertEqual(expression_code("@@createArray()"), [])
        self.assertEqual(expression_code("plain text"), [])

    def test_function_list_has_known_names_only(self):
        self.assertIn("greaterorequals", WDL_FUNCTIONS)
        self.assertIn("lessorequals", WDL_FUNCTIONS)
        self.assertNotIn("greaterorequal", WDL_FUNCTIONS)  # ERR-0022 wrong name
        self.assertNotIn("lessorequal", WDL_FUNCTIONS)


class RuleTests(unittest.TestCase):
    def test_clean_definition_passes(self):
        definition = {
            "triggers": {"manual": {"type": "Request", "inputs": {"schema": {}}}},
            "actions": {
                "Parse": {"type": "ParseJson", "runAfter": {}, "inputs": {
                    "content": "@body('X')",
                    "schema": {"type": "object", "properties": {
                        "pattern": {"type": "string"},  # a field named pattern is allowed
                        "Rows": {"type": "array", "items": {"type": "object"}}}}}},
                "Init": {"type": "InitializeVariable", "runAfter": {}, "inputs": {
                    "variables": [{"name": "Rows", "type": "array", "value": []}]}},
                "Set": {"type": "SetVariable", "runAfter": {}, "inputs": {"name": "R", "value": "@string('')"}},
                "Fallback": compose("@coalesce(body('A'), createArray('x'))"),
                "Message": compose("@concat('never write createArray() or a<b', 'ok')"),
                "Escaped": compose("@@createArray()"),
                "Long": compose("@" + "a" * (EXPRESSION_LIMIT - 2)),
                "Format": compose({"elmType": "div", "txtContent": "=if(0 > [$V], 'x', 'y')"}),
                **nested(8),
            },
        }
        self.assertEqual(check_definition(definition), [])

    def test_each_known_rejection_is_reported(self):
        definition = {
            "triggers": {"manual": {"type": "Request", "inputs": {"schema": {"default": "@createArray()"}}}},
            "actions": {
                "Parse": {"type": "ParseJson", "runAfter": {}, "inputs": {"content": "@body('X')", "schema": {
                    "type": "object", "patternProperties": {"^a": {}},
                    "properties": {"Id": {"type": "string", "pattern": "^[0-9]+$"}}}}},
                "Get_Item": compose("@true"),
                "Scope": {"type": "Scope", "runAfter": {}, "actions": {"get_item": compose("@true")}},
                "Blank": {"type": "SetVariable", "runAfter": {}, "inputs": {"name": "R", "value": ""}},
                "Missing": {"type": "SetVariable", "runAfter": {}, "inputs": {"name": "R"}},
                "Empty_Array": {"type": "InitializeVariable", "runAfter": {}, "inputs": {
                    "variables": [{"name": "A", "type": "array", "value": "@createArray()"}]}},
                "Interpolated": compose("rows: @{coalesce(body('A'), createArray( ))}"),
                "Wrong_Name": compose("@greaterOrEqual(1, 2)"),
                "Too_Long": compose("@" + "a" * (EXPRESSION_LIMIT - 1)),
                "Formatter": compose('{"elmType": "div", "txtContent": "=if([$V] < 0, 1, 2)"}'),
                "Deep": {"type": "Scope", "runAfter": {}, "actions": nested(8)},
            },
        }
        found = check_definition(definition, "pkg.zip", "Flow")
        self.assertEqual(codes(found), sorted([
            "PARSE_JSON_PATTERN", "PARSE_JSON_PATTERN",
            "DUPLICATE_ACTION_NAME", "DUPLICATE_ACTION_NAME",
            "BLANK_SET_VARIABLE", "BLANK_SET_VARIABLE",
            "ZERO_ARGUMENT_CREATEARRAY", "ZERO_ARGUMENT_CREATEARRAY", "ZERO_ARGUMENT_CREATEARRAY",
            "UNKNOWN_FUNCTION", "EXPRESSION_TOO_LONG", "FORMATTER_RAW_LT",
            "ACTION_DEPTH_OVER_LIMIT"]))
        by_code = {f.code: f for f in found}
        self.assertEqual(by_code["UNKNOWN_FUNCTION"].detail, "greaterOrEqual")
        self.assertEqual(by_code["ACTION_DEPTH_OVER_LIMIT"].action.count("/"), 8)
        self.assertIn("trigger:manual", {f.action for f in found})
        self.assertTrue(str(by_code["BLANK_SET_VARIABLE"]).startswith("BLANK_SET_VARIABLE: pkg.zip / Flow / "))


class PackageReadTests(unittest.TestCase):
    def test_non_flow_bundle_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "worker.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("worker.ps1", "Write-Host 'Offline worker installer'")
            self.assertEqual(check_folder(Path(tmp)), ([], []))
            self.assertEqual(diag_main(["release-gate", str(path)]), 0)

    def test_malformed_json_is_not_silently_skipped(self):
        for member in ("manifest.json", "Microsoft.Flow/flows/test/definition.json"):
            with self.subTest(member=member), tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "broken.zip"
                with zipfile.ZipFile(path, "w") as archive:
                    archive.writestr(member, "{invalid JSON")
                with self.assertRaises(json.JSONDecodeError):
                    check_folder(Path(tmp))
                with self.assertRaises(json.JSONDecodeError):
                    diag_main(["release-gate", str(path)])

    def test_malformed_nested_flow_is_not_silently_skipped(self):
        inner = io.BytesIO()
        with zipfile.ZipFile(inner, "w") as archive:
            archive.writestr("Microsoft.Flow/flows/test/definition.json", "{invalid JSON")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bundle.zip"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("flow.zip", inner.getvalue())
            with self.assertRaises(json.JSONDecodeError):
                check_folder(Path(tmp))
            with self.assertRaises(json.JSONDecodeError):
                diag_main(["release-gate", str(path)])


@unittest.skipUnless(list(RELEASES.glob("*.zip")), "local release files not present (git-ignored)")
class CurrentReleaseTests(unittest.TestCase):
    def test_every_current_release_passes_the_gate(self):
        checked, findings = check_folder(RELEASES)
        self.assertTrue(checked, "no flow ZIPs found in packages/releases/")
        self.assertEqual([str(f) for f in findings], [],
                         "fix the builder, rebuild under a new version, and archive the old ZIP")

    def test_cli_reports_a_clean_release(self):
        zip_path = sorted(RELEASES.glob("ERP_Processors_Dispatch_v*.zip"))
        if not zip_path:
            self.skipTest("Dispatch release not present")
        self.assertEqual(diag_main(["release-gate", str(zip_path[-1])]), 0)


class ArchivedFailureTests(unittest.TestCase):
    """The gate must catch the failures that reached the tenant or a release folder."""

    KNOWN = [
        # (archived ZIP, code, action path, expected count)
        ("ERP_Processors_Dispatch_v1.2.1.zip", "ZERO_ARGUMENT_CREATEARRAY",
         "Initialize_RetiredRequestIds", 1),  # ERR-0048, failed in the tenant
        ("ERP_Site_Facelift_Restore_v1.1.6.zip", "EXPRESSION_TOO_LONG",
         "Preflight_Restore_Pages/Require_Restore_Page_Unedited", 1),  # ERR-0016
        ("ERP_Health_Check_v1.1.0.zip", "BLANK_SET_VARIABLE", None, 17),  # ERR-0022
        ("ERP_Health_Check_v1.1.0.zip", "ZERO_ARGUMENT_CREATEARRAY", None, 2),  # rule 35
        ("ERP_Flow_Inventory_v1.0.0.zip", "ZERO_ARGUMENT_CREATEARRAY", None, 3),  # rule 35
        ("ERP_Procurement_Tracker_Only_v1.2.0.zip", "BLANK_SET_VARIABLE",
         "Import_Projects/Reset_Stop_Reason", 1),  # ERR-0022
    ]

    def test_known_failures_are_caught(self):
        cache = {}
        for name, code, action, count in self.KNOWN:
            with self.subTest(package=name, code=code):
                path = ARCHIVE / name
                if not path.exists():
                    self.skipTest(f"{name} not present (git-ignored)")
                if name not in cache:
                    cache[name] = check_package(path)
                hits = [f for f in cache[name] if f.code == code and (action is None or f.action == action)]
                self.assertEqual(len(hits), count, [str(f) for f in cache[name]])

    def test_cli_fails_a_known_bad_package(self):
        path = ARCHIVE / "ERP_Processors_Dispatch_v1.2.1.zip"
        if not path.exists():
            self.skipTest("archived Dispatch v1.2.1 not present (git-ignored)")
        self.assertEqual(diag_main(["release-gate", str(path)]), 2)


if __name__ == "__main__":
    unittest.main()
