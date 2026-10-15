"""Offline regression checks for the generated Flow 2 backfill contract."""

import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def flatten(actions, prefix=""):
    for name, action in actions.items():
        path = f"{prefix}/{name}" if prefix else name
        yield name, path, action
        yield from flatten(action.get("actions", {}), path)
        yield from flatten(action.get("else", {}).get("actions", {}), path + "/else")


class Expression:
    """Evaluate the small WDL subset used by the generated checkpoint guards."""

    def __init__(self, text):
        self.tokens = re.findall(
            r"'(?:[^']|'')*'|[A-Za-z_][A-Za-z_0-9]*|-?\d+|[^\s]", text[1:]
        )
        self.pos = 0
        self.node = self.read()
        if self.pos != len(self.tokens):
            raise ValueError(f"Unparsed expression: {text}")

    def pop(self, expected=None):
        token = self.tokens[self.pos]
        self.pos += 1
        if expected is not None and token != expected:
            raise ValueError((expected, token))
        return token

    def read(self):
        token = self.pop()
        if token.startswith("'"):
            node = ("literal", token[1:-1].replace("''", "'"))
        elif re.fullmatch(r"-?\d+", token):
            node = ("literal", int(token))
        elif token in ("true", "false", "null"):
            node = ("literal", {"true": True, "false": False, "null": None}[token])
        else:
            self.pop("(")
            args = []
            while self.tokens[self.pos] != ")":
                args.append(self.read())
                if self.tokens[self.pos] != ",":
                    break
                self.pop(",")
            self.pop(")")
            node = ("call", token, args)
        while self.pos < len(self.tokens) and self.tokens[self.pos] in ("?", "[", "."):
            if self.tokens[self.pos] == "?":
                self.pop("?")
            if self.tokens[self.pos] == "[":
                self.pop("[")
                key = self.read()
                self.pop("]")
            else:
                self.pop(".")
                key = ("literal", self.pop())
            node = ("access", node, key)
        return node

    def evaluate(self, context):
        def visit(node):
            kind, *parts = node
            if kind == "literal":
                return parts[0]
            if kind == "access":
                value, key = map(visit, parts)
                return value.get(key) if isinstance(value, dict) else None
            name, args = parts
            if name == "if":
                return visit(args[1] if visit(args[0]) else args[2])
            values = [visit(arg) for arg in args]
            if name in ("body", "outputs", "actions", "variables"):
                return context.get(name, {}).get(values[0])
            if name == "workflow":
                return {"run": {"name": "this-run"}}
            if name == "items":
                return context["item"]
            if name == "string":
                if isinstance(values[0], (dict, list)):
                    return json.dumps(values[0], separators=(",", ":"))
                return "" if values[0] is None else str(values[0])
            if name == "setProperty":
                return {**values[0], values[1]: values[2]}
            if name == "isInt":
                return bool(re.fullmatch(r"-?\d+", values[0]))
            if name == "int":
                return int(values[0])
            if name == "empty":
                return values[0] in (None, "", [], {})
            if name == "coalesce":
                return next((v for v in values if v is not None), None)
            if name == "and":
                return all(values)
            if name == "or":
                return any(values)
            if name == "not":
                return not values[0]
            if name == "equals":
                return values[0] == values[1]
            if name == "greaterOrEquals":
                return values[0] >= values[1]
            if name == "lessOrEquals":
                return values[0] <= values[1]
            if name == "length":
                return len(values[0])
            if name == "sort":
                return sorted(values[0])
            if name == "union":
                result = []
                for array in values:
                    for value in array:
                        if value not in result:
                            result.append(value)
                return result
            if name in ("first", "last"):
                return values[0][0 if name == "first" else -1]
            if name == "json":
                return json.loads(values[0])
            raise ValueError(f"Unsupported test function: {name}")

        return visit(self.node)


class BackfillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="flow2-regression-")
        cls.addClassCleanup(cls.temp.cleanup)
        cls.definitions = {}
        builder = (ROOT / "Reconciliation flow").read_text()
        for mode in (True, False):
            directory = Path(cls.temp.name) / str(mode)
            directory.mkdir()
            shutil.copy2(ROOT / "ERPReconciliationStarter_20261013183727.zip", directory)
            script = directory / "Reconciliation-Intake.ps1"
            text = re.sub(
                r"(?m)^\$backfillValidationOnly = \$(true|false)",
                "$backfillValidationOnly = $" + str(mode).lower(),
                builder,
                count=1,
            )
            if f"$backfillValidationOnly = ${str(mode).lower()}" not in text:
                raise AssertionError("Could not set backfill mode in builder copy")
            # Exercise PS 5.1's HTML escaping while running under pwsh 7.
            text = text.replace("ConvertTo-Json", "ConvertTo-Json -EscapeHandling EscapeHtml")
            script.write_text(text)
            result = subprocess.run(
                ["pwsh", "-NoLogo", "-NoProfile", "-File", str(script)],
                cwd=cls.temp.name, capture_output=True, text=True, timeout=120,
            )
            if result.returncode:
                raise AssertionError(result.stdout + result.stderr)
            definition = json.loads(
                (directory / "Flow2_RepairPilot.definition.json").read_text(encoding="utf-8-sig")
            )
            cls.definitions[mode] = definition
            with zipfile.ZipFile(directory / "ERP_Reconciliation_SI_Projects_v0.3.0_REPAIR_PILOT.zip") as package:
                name = next(n for n in package.namelist() if n.endswith("/definition.json"))
                packaged = json.loads(package.read(name).decode("utf-8-sig"))
                workflow = packaged.get("properties", {}).get("definition", packaged.get("definition", packaged))
                if workflow["actions"] != definition["actions"]:
                    raise AssertionError("Packaged actions differ from validated definition")
                trigger = next(iter(workflow["triggers"].values()))
                if trigger["recurrence"]["frequency"] != "Hour" or trigger["recurrence"]["interval"] != 1:
                    raise AssertionError("Backfill package must recur hourly")
                if "runtimeConfiguration" in trigger:
                    raise AssertionError("Trigger concurrency would block manual recurrence runs")

    def setUp(self):
        self.definition = self.definitions[False]
        self.actions = {name: action for name, _, action in flatten(self.definition["actions"])}
        self.context = {
            "body": {
                "Read_Backfill_Checkpoint": {"d": {
                    "LastItemID": 5000, "Title": "SI_PROJECTS_600000",
                    "RunOwner": "", "__metadata": {"etag": '"7"'},
                }},
                "Read_Backfill_Claim": {"d": {"RunOwner": "this-run", "LastItemID": 5000}},
                "Read_Backfill_Release": {"d": {"RunOwner": "this-run", "LastItemID": 5000}},
                "Get_SI_Projects_Files": {"value": [{"ID": 5002}, {"ID": 7009}]},
                "Backfill_Page_IDs": [5002, 7009],
                "Backfill_Out_Of_Range_IDs": [],
                "Backfill_Invalid_Raw_Items": [],
                "Backfill_Unresolved_Records": [],
            },
            "actions": {
                "Backfill_Work": {"status": "Succeeded"},
                "Backfill_Write_Mode": {"status": "Succeeded"},
                "For_each_Repair_Pilot_Record": {"status": "Succeeded"},
            },
            "variables": {"PilotEventsAlreadyRecordedNotSuccess": 0},
        }

    def evaluate(self, action, field="expression", mode=False):
        actions = {n: a for n, _, a in flatten(self.definitions[mode]["actions"])}
        return Expression(actions[action][field]).evaluate(self.context)

    def test_graph_and_platform_limits(self):
        for definition in self.definitions.values():
            entries = list(flatten(definition["actions"]))
            names = [name for name, _, _ in entries]
            self.assertEqual(len(names), len(set(names)))
            self.assertLessEqual(len(names), 500)
            def container_depth(actions, depth=0):
                maximum = depth
                for action in actions.values():
                    child_depth = depth + (action["type"] in ("Scope", "Foreach", "If", "Until", "Switch"))
                    maximum = max(
                        maximum, child_depth,
                        container_depth(action.get("actions", {}), child_depth),
                        container_depth(action.get("else", {}).get("actions", {}), child_depth),
                    )
                return maximum
            self.assertLessEqual(container_depth(definition["actions"]), 8)
            references = re.findall(
                r"(?:body|outputs|actions)\('([^']+)'\)", json.dumps(definition)
            )
            self.assertFalse(set(references) - set(names))

            def check_map(actions):
                def visit(name, active):
                    self.assertNotIn(name, active, "runAfter cycle")
                    for dependency in actions[name].get("runAfter", {}):
                        self.assertIn(dependency, actions, "runAfter must name a sibling")
                        visit(dependency, active | {name})
                for name, action in actions.items():
                    visit(name, set())
                    check_map(action.get("actions", {}))
                    check_map(action.get("else", {}).get("actions", {}))
            check_map(definition["actions"])

    def test_source_page_and_sequential_loop(self):
        reads = [
            a for a in self.actions.values()
            if a["type"] == "OpenApiConnection" and
            a["inputs"]["host"]["operationId"] == "GetFileItems"
        ]
        self.assertEqual(len(reads), 1)
        self.assertEqual(reads[0]["inputs"]["parameters"]["$orderby"], "ID asc")
        self.assertIn("ID gt @{int(", reads[0]["inputs"]["parameters"]["$filter"])
        self.assertEqual(reads[0]["inputs"]["parameters"]["$top"], 200)
        self.assertNotIn("runtimeConfiguration", reads[0])
        loop = self.actions["For_each_Repair_Pilot_Record"]
        self.assertEqual(loop["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
        self.assertEqual(self.actions["Take_Repair_Pilot_Records"]["inputs"], "@body('Filter_Repair_Pilot_Records')")
        self.assertEqual(self.actions["Normalize_Get_SI_Projects_Files"]["runAfter"], {"Validate_Backfill_Page_Order": ["Succeeded"]})

    def test_only_control_rows_can_be_updated(self):
        merges = []
        creates = []
        for name, path, action in flatten(self.definition["actions"]):
            inputs = action.get("inputs", {})
            if not isinstance(inputs, dict):
                continue
            parameters = inputs.get("parameters", {})
            operation = inputs.get("host", {}).get("operationId")
            if parameters.get("parameters/headers", {}).get("X-HTTP-Method") == "MERGE":
                merges.append(name)
                self.assertTrue(parameters["parameters/uri"].startswith(
                    "_api/web/lists/getbytitle('ERP Reconciliation Control')/items("
                ))
                self.assertIn("__metadata", parameters["parameters/headers"]["IF-MATCH"])
                self.assertNotEqual(parameters["parameters/headers"]["IF-MATCH"], "*")
                self.assertEqual(inputs["retryPolicy"], {"type": "none"})
            elif operation == "PostItem" or parameters.get("parameters/method") == "POST":
                creates.append(name)
                self.assertIn("/Gate_Pilot_Record_On_Intake_Event/", path)
                self.assertNotIn("/else/", path)
        self.assertEqual(set(merges), {"Claim_Backfill_Run", "Commit_Backfill_Checkpoint"})
        self.assertEqual(len(creates), 4)
        self.assertEqual(set(self.definition["actions"]["Backfill_Work"]["runAfter"]),
                         {"Validate_Backfill_Claim", "Initialize_PilotCollisionsResolved"})

    def test_control_bodies_send_evaluated_values(self):
        # SharePoint's HttpRequest body is a string; nested "@" values are sent literally.
        self.context["outputs"] = {"Backfill_Next_Cursor": 7009}
        expected = {
            "Claim_Backfill_Run": {"RunOwner": "this-run"},
            "Commit_Backfill_Checkpoint": {"LastItemID": 7009, "RunOwner": ""},
        }
        for name, body in expected.items():
            raw = self.actions[name]["inputs"]["parameters"]["parameters/body"]
            self.assertIsInstance(raw, str)
            self.assertTrue(raw.startswith("@string("))
            self.assertEqual(json.loads(Expression(raw).evaluate(self.context)), body)

    def test_validation_mode_cannot_write_or_advance(self):
        self.assertFalse(self.evaluate("Backfill_Write_Mode", mode=True))
        self.assertEqual(self.evaluate("Backfill_Next_Cursor", "inputs", mode=True), 5000)
        self.assertTrue(self.evaluate("Backfill_Write_Mode"))

    def test_success_moves_beyond_5000_to_last_raw_id(self):
        self.assertTrue(self.evaluate("Validate_Backfill_Page_Order"))
        self.assertEqual(self.evaluate("Backfill_Next_Cursor", "inputs"), 7009)

    def test_failures_never_advance(self):
        for status in ("Failed", "TimedOut", "Skipped"):
            self.context["actions"]["Backfill_Work"]["status"] = status
            self.assertEqual(self.evaluate("Backfill_Next_Cursor", "inputs"), 5000)

    def test_empty_page_succeeds_without_moving_cursor(self):
        self.context["body"]["Get_SI_Projects_Files"]["value"] = []
        self.context["body"]["Backfill_Page_IDs"] = []
        self.assertTrue(self.evaluate("Validate_Backfill_Page_Order"))
        self.assertEqual(self.evaluate("Backfill_Next_Cursor", "inputs"), 5000)

    def test_unsorted_duplicate_or_old_ids_rejected(self):
        for ids, invalid in (([7009, 5002], []), ([5002, 5002], []), ([4999], [4999])):
            self.context["body"]["Backfill_Page_IDs"] = ids
            self.context["body"]["Backfill_Out_Of_Range_IDs"] = invalid
            self.assertFalse(self.evaluate("Validate_Backfill_Page_Order"))

    def test_invalid_raw_page_and_unresolved_identity_rejected(self):
        self.context["body"]["Backfill_Invalid_Raw_Items"] = [{"ID": "not-a-number"}]
        self.assertFalse(self.evaluate("Validate_Backfill_Raw_Items"))
        self.context["body"]["Backfill_Unresolved_Records"] = [{"projectNumber": ""}]
        self.assertFalse(self.evaluate("Validate_Backfill_Record_Coverage"))

    def test_owner_and_etag_are_required(self):
        self.assertTrue(self.evaluate("Validate_Checkpoint_Format"))
        for field, value in (("RunOwner", "other-run"), ("LastItemID", None), ("__metadata", {})):
            original = copy.deepcopy(self.context["body"]["Read_Backfill_Checkpoint"]["d"])
            self.context["body"]["Read_Backfill_Checkpoint"]["d"][field] = value
            self.assertFalse(self.evaluate("Validate_Checkpoint_Format"))
            self.context["body"]["Read_Backfill_Checkpoint"]["d"] = original
        for action in ("Validate_Backfill_Claim", "Validate_Backfill_Release_Owner"):
            self.assertTrue(self.evaluate(action))
            key = "Read_Backfill_Claim" if action.endswith("Claim") else "Read_Backfill_Release"
            self.context["body"][key]["d"]["RunOwner"] = "other-run"
            self.assertFalse(self.evaluate(action))

    def test_competing_claim_uses_stale_etag_and_cannot_acquire(self):
        headers = self.actions["Claim_Backfill_Run"]["inputs"]["parameters"]["parameters/headers"]
        first_claim = Expression(headers["IF-MATCH"]).evaluate(self.context)
        competing_claim = Expression(headers["IF-MATCH"]).evaluate(self.context)
        stored_etag = '"7"'
        self.assertEqual(first_claim, stored_etag)
        stored_etag = '"8"'  # SharePoint increments the row version on the first MERGE.
        self.assertNotEqual(competing_claim, stored_etag)
        self.context["body"]["Read_Backfill_Release"]["d"]["LastItemID"] = 6000
        self.assertFalse(self.evaluate("Validate_Backfill_Release_Owner"))

    def test_existing_event_must_be_exact_success_with_matching_key(self):
        self.context["item"] = {"sourceRecordKey": "SI_PROJECTS|600000_PROJECTS|5002"}
        event = {"ProcessStatus": "SUCCESS", "SourceRecordKey": self.context["item"]["sourceRecordKey"]}
        self.context["body"]["Find_Pilot_Intake_Event"] = {"value": [event]}
        self.assertTrue(self.evaluate("Validate_Backfill_Existing_Event"))
        for status in ("ERROR", "PROCESSING", "NOT_SUCCESS", ""):
            event["ProcessStatus"] = status
            self.assertFalse(self.evaluate("Validate_Backfill_Existing_Event"))
        event["ProcessStatus"] = "SUCCESS"
        event["SourceRecordKey"] = "wrong-key"
        self.assertFalse(self.evaluate("Validate_Backfill_Existing_Event"))


if __name__ == "__main__":
    unittest.main()
