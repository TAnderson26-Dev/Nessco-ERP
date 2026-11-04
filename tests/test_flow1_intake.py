"""Generated Flow 1 behavior; synthetic donor tests are not live connector tests."""
import csv
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile

from tests.classification_cases import CLASSIFICATION_CASES, REQUISITION_CASES
from tests.test_flow2_backfill import Expression, flatten


ROOT = Path(__file__).resolve().parents[1]
SITE = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
ERP = "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"
GUID = "480c21a4-d039-4936-8b28-51e08af5a7bc"


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell is required to generate Flow 1")
class LiveIntakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="flow1-tests-")
        cls.addClassCleanup(cls.temp.cleanup)
        directory = Path(cls.temp.name)
        # No production flow/export is fabricated or published. This donor only
        # exercises the package transformation and is deleted after the tests.
        donor = directory / "ERP_Intake_SI_Projects_v1.0.6_RevA.zip"
        cls.trigger = {
            "type": "OpenApiConnection",
            "inputs": {
                "host": {"apiId": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline",
                         "connectionName": "shared_sharepointonline",
                         "operationId": "GetOnUpdatedFileItems"},
                "parameters": {"dataset": SITE, "table": "600000 Projects"},
            },
            "splitOn": "@triggerOutputs()?['body/value']",
            "recurrence": {"frequency": "Minute", "interval": 1},
        }
        flow = {
            "properties": {
                "displayName": "Synthetic test fixture",
                "definition": {
                    "contentVersion": "1.0.0.0",
                    "parameters": {"$authentication": {"type": "SecureObject", "defaultValue": {}}},
                    "triggers": {"When_a_file_changes": cls.trigger},
                    "actions": {},
                },
                "connectionReferences": {},
            },
        }
        with zipfile.ZipFile(donor, "w") as z:
            z.writestr("Microsoft.Flow/flows/test/definition.json", json.dumps(flow))
            z.writestr("manifest.json", json.dumps({
                "details": {"displayName": "Synthetic test fixture", "description": ""},
                "resources": {},
            }))
        cls.command = [
            "pwsh", "-NoLogo", "-NoProfile", "-File", str(ROOT / "flows/LIve intake flow"),
            "-StarterPackagePath", str(donor),
            "-SourceDocumentsListId", "11111111-1111-1111-1111-111111111111",
            "-IntakeLogListId", "22222222-2222-2222-2222-222222222222",
            "-ProjectsSourceUrlField", "SourceProjectURL", "-SchemaContractVerified",
            "-OutputDirectory", str(directory),
        ]
        result = subprocess.run(cls.command, capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        cls.build_output = result.stdout
        with zipfile.ZipFile(directory / "ERP_Intake_SI_Projects_v1.0.8.zip") as z:
            name = next(n for n in z.namelist() if n.endswith("/definition.json"))
            cls.flow = json.loads(z.read(name).decode("utf-8-sig"))
        cls.definition = cls.flow["properties"]["definition"]
        cls.actions = {n: a for n, _, a in flatten(cls.definition["actions"])}

    def setUp(self):
        self.context = {
            "outputs": {}, "body": {}, "variables": {},
            "triggerOutputs": {
                "body/ID": 50873, "body/{IsFolder}": False,
                "body/{FilenameWithExtension}": "a.pdf",
                "body/{UniqueId}": GUID, "body/{Link}": SITE + "/a.pdf",
            },
        }

    def evaluate(self, name, field="inputs"):
        value = Expression(self.actions[name][field]).evaluate(self.context)
        self.context["outputs"][name] = value
        return value

    def condition(self, value):
        if isinstance(value, dict):
            op, args = next(iter(value.items()))
            values = [self.condition(arg) for arg in args]
            if op == "and":
                return all(values)
            if op == "or":
                return any(values)
            if op == "equals":
                return values[0] == values[1]
            raise ValueError(f"Unsupported condition: {op}")
        if isinstance(value, str) and value.startswith("@"):
            return Expression(value).evaluate(self.context)
        return value

    def resolve_link(self, unique=GUID, raw=None, metadata=None):
        self.context["triggerOutputs"].update({
            "body/{UniqueId}": unique, "body/{Link}": raw or SITE + "/a.pdf",
        })
        for name in ("Source_File_Name", "Source_File_Name_Lower",
                     "Source_Item_ID", "Source_Unique_ID", "Source_Raw_Link",
                     "Source_Link_GUID_From_Raw_Link", "Source_Link_GUID_Candidate"):
            self.evaluate(name)
        needs_lookup = self.evaluate("Resolve_Source_File_Identity", "expression")
        if needs_lookup:
            self.context["body"]["Read_Source_File_Identity"] = {"UniqueId": metadata}
        self.evaluate("Source_File_GUID")
        return needs_lookup, self.evaluate("Source_Link")

    def classify(self, name, folder):
        self.context["outputs"].update({
            "Source_File_Name_Lower": name.lower(), "Source_Path_Lower": folder.lower(),
            "File_Type": "IMAGE" if name.lower().endswith((".jpg", ".png")) else "OTHER",
        })
        self.evaluate("Source_File_Name_Tokens")
        candidates = self.actions["GLOBAL_Classification_Candidates"]["inputs"]
        matches = []
        for rule in candidates:
            matched = rule["matched"]
            if isinstance(matched, str):
                matched = Expression(matched).evaluate(self.context)
            self.context["item"] = {**rule, "matched": matched}
            if Expression(self.actions["GLOBAL_Classification_Matches"]["inputs"]["where"]).evaluate(self.context):
                matches.append(self.context["item"])
        self.context["body"]["GLOBAL_Classification_Matches"] = matches
        family = Expression(self.actions["GLOBAL_Set_Document_Family"]["inputs"]["value"]).evaluate(self.context)
        reason = Expression(self.actions["GLOBAL_Set_Classification_Reason"]["inputs"]["value"]).evaluate(self.context)
        self.assertTrue(reason)
        return family

    def test_trigger_preserved_and_serialized(self):
        trigger = self.definition["triggers"]["When_a_file_changes"]
        for key, value in self.trigger.items():
            self.assertEqual(trigger[key], value)
        self.assertEqual(trigger["runtimeConfiguration"]["concurrency"]["runs"], 1)
        self.assertEqual(self.definition["contentVersion"], "1.0.8.0")

    def test_guid_links_for_all_file_types_and_long_paths(self):
        for extension in ("pdf", "xlsx", "docx", "txt", "dwg"):
            with self.subTest(extension=extension):
                lookup, link = self.resolve_link(raw=SITE + "/" + "long path/" * 40 + "a." + extension)
                self.assertFalse(lookup)
                self.assertEqual(link, SITE + "/_layouts/15/Doc.aspx?sourcedoc=%7B" + GUID + "%7D&action=default")
                self.assertLessEqual(len(link), 255)
                self.assertNotIn("DispForm", link)

    def test_missing_guid_resolves_file_not_properties(self):
        for raw in (SITE + "/600000%20Projects/Forms/DispForm.aspx?ID=50873",
                    SITE + "/" + "x" * 300 + ".pdf", SITE + "/short.pdf"):
            with self.subTest(raw=raw):
                lookup, link = self.resolve_link(unique="", raw=raw, metadata="{" + GUID.upper() + "}")
                self.assertTrue(lookup)
                self.assertIn(GUID, link)
        action = self.actions["Read_Source_File_Identity"]["inputs"]["parameters"]
        self.assertEqual(action["parameters/method"], "GET")
        self.assertEqual(action["dataset"], SITE)
        self.assertIn("/File?$select=UniqueId", action["parameters/uri"])

    def test_invalid_guid_fails_instead_of_publishing_properties(self):
        for guid in ("", "z" * 32, "not-a-guid", "00000000-0000-0000-0000-000000000000"):
            with self.subTest(guid=guid), self.assertRaises(ValueError):
                self.resolve_link(unique="", metadata=guid)

    def test_short_sharing_guid_validated_and_foreign_link_not_trusted(self):
        lookup, link = self.resolve_link(unique="", raw=SITE + "/file.docx?d=w" + GUID.replace("-", ""))
        self.assertFalse(lookup)
        self.assertIn(GUID, link)
        lookup, link = self.resolve_link(unique="", raw="https://other.invalid/file?d=w" + "a" * 32,
                                         metadata=GUID)
        self.assertTrue(lookup)
        self.assertIn(GUID, link)

    def test_folder_and_invalid_identity_never_read_source_file(self):
        self.context["triggerOutputs"]["body/{IsFolder}"] = True
        lookup, link = self.resolve_link(unique="")
        self.assertFalse(lookup)
        self.assertEqual(link, "")
        self.context["triggerOutputs"]["body/{IsFolder}"] = False
        self.context["triggerOutputs"]["body/ID"] = None
        lookup, link = self.resolve_link(unique="")
        self.assertFalse(lookup)
        self.assertEqual(link, "")

    def test_noise_does_not_lookup_identity_or_publish_link(self):
        for name in ("~$PR 625003-001.xlsx", "._notes.pdf", "notes.tmp", "notes.temp",
                     "Thumbs.db", "desktop.ini", ".DS_Store"):
            with self.subTest(name=name):
                self.context["triggerOutputs"]["body/{FilenameWithExtension}"] = name
                lookup, link = self.resolve_link(unique="")
                self.assertFalse(lookup)
                self.assertEqual(link, "")
                self.assertTrue(self.evaluate("Safety_Gate_Source_Noise", "expression"))

    def test_requisition_identity_is_conservative_and_project_specific(self):
        cases = REQUISITION_CASES
        self.context["variables"]["Project Number Candidate"] = "625003"
        for name, folder_pr, expected in cases:
            with self.subTest(name=name):
                self.context["outputs"].update({
                    "Source_File_Name_Lower": name.lower(),
                    "Transaction_PR_Candidate": folder_pr,
                })
                self.evaluate("Requisition_Number_Raw_From_File")
                self.evaluate("Requisition_Number_Unverified")
                self.assertEqual(self.evaluate("Requisition_Number_Candidate"), expected)

    def test_classification_examples_and_ambiguous_negative_cases(self):
        cases = CLASSIFICATION_CASES
        for filename, path, family in cases:
            with self.subTest(filename=filename):
                self.assertEqual(self.classify(filename, path), family)

    def test_classifier_cost_is_constant_and_fallback_is_last(self):
        actions = self.actions["Global_Document_Classifier"]["actions"]
        self.assertEqual(len(actions), 4)
        self.assertFalse(any(a["type"] in ("If", "Foreach") for a in actions.values()))
        fallback = self.actions["GLOBAL_Classification_Candidates"]["inputs"][-1]
        self.assertEqual((fallback["family"], fallback["matched"]), ("OTHER", True))
        self.assertEqual(self.classify("unknown.bin", "/other/"), "OTHER")

    def test_only_source_reads_and_approved_erp_writes(self):
        for name, action in self.actions.items():
            if action["type"] != "OpenApiConnection":
                continue
            inputs = action["inputs"]
            p = inputs["parameters"]
            if p.get("dataset") == SITE:
                self.assertEqual(inputs["host"]["operationId"], "HttpRequest", name)
                self.assertEqual(p["parameters/method"], "GET", name)
            else:
                self.assertEqual(p.get("dataset"), ERP, name)
            self.assertNotIn(inputs["host"]["operationId"], ("DeleteItem", "DeleteFile"), name)
        text = json.dumps(self.definition)
        self.assertNotIn("DispForm.aspx", text)
        self.assertNotIn("RunScriptProd", text)
        self.assertNotIn("Find_Existing_Demand_Lines", text)

    def test_graph_and_limits(self):
        actions = list(flatten(self.definition["actions"]))
        names = [n for n, _, _ in actions]
        self.assertEqual(len(names), len(set(names)))
        self.assertLessEqual(len(names), 450)
        self.assertTrue(all(len(n) <= 80 for n in names))
        references = re.findall(r"(?:body|outputs|actions)\('([^']+)'\)", json.dumps(self.definition))
        self.assertFalse(set(references) - set(names))
        self.assertIn("Power Automate control nesting depth: PASS", self.build_output)
        self.assertIn("Power Automate max expression length: PASS", self.build_output)
        def check_map(level):
            for name, action in level.items():
                self.assertFalse(set(action.get("runAfter", {})) - set(level), name)
                check_map(action.get("actions", {}))
                check_map(action.get("else", {}).get("actions", {}))
        check_map(self.definition["actions"])

    def test_generated_expression_syntax(self):
        count = 0
        def check(value):
            nonlocal count
            if isinstance(value, dict):
                for child in value.values():
                    check(child)
            elif isinstance(value, list):
                for child in value:
                    check(child)
            elif isinstance(value, str) and value.startswith("@") and not value.startswith("@{"):
                self.assertLessEqual(len(value), 8192)
                Expression(value)
                count += 1
        check(self.definition["actions"])
        self.assertGreater(count, 200)

    def test_replay_and_review_protections_remain(self):
        same = self.actions["Update_ERP_Source_Document_Same_Event_Clear"]
        self.assertNotIn("SourceDocumentURL", json.dumps(same))
        self.assertNotIn("DocumentFamily", json.dumps(same))
        for action in ("Source_Document_Superseded_No_Write", "Source_Document_Same_Event_No_Write",
                       "Validate_Claim_Row_Identity", "Validate_Claim_Collision_Evidence",
                       "Persist_ERP_Intake_Event_Retry_Exhausted"):
            self.assertIn(action, self.actions)
        self.assertEqual(self.actions["PR_Maintenance_Router"]["expression"]["and"][0],
                         {"equals": ["@variables('Document Family')", "PURCHASE_REQUISITION"]})

    def test_replay_retry_states_and_collision_refetch_agree(self):
        self.context["now"] = "2026-10-19T13:00:00Z"
        cases = [
            ("SUCCESS", "NONE", "2026-10-19T12:59:00Z", 0, False),
            ("PROCESSING", "NONE", "2026-10-19T12:59:00Z", 0, False),
            ("PROCESSING", "NONE", "2026-10-19T11:59:00Z", 0, True),
            ("ERROR", "RETRY_REQUIRED", "2026-10-19T12:59:00Z", 2, True),
            ("ERROR", "RETRY_EXHAUSTED", "2026-10-19T12:59:00Z", 3, False),
        ]
        for suffix, source in (("", "Find_ERP_Intake_Event"),
                               ("_Collision", "Find_ERP_Intake_Event_After_Claim")):
            for status, retry, seen, count, expected in cases:
                with self.subTest(suffix=suffix, status=status, retry=retry):
                    self.context["body"][source] = {"value": [{
                        "ProcessStatus": status, "RetryStatus": retry,
                        "LastSeen": seen, "RetryCount": count,
                    }]}
                    action = self.actions["Existing_Event_Retryable_Decision" + suffix]
                    self.assertEqual(self.condition(action["expression"]), expected)
            self.context["body"][source]["value"][0]["RetryCount"] = 2
            self.assertTrue(self.condition(self.actions["Retry_Limit_Decision" + suffix]["expression"]))
            self.context["body"][source]["value"][0]["RetryCount"] = 3
            self.assertFalse(self.condition(self.actions["Retry_Limit_Decision" + suffix]["expression"]))

    def test_lookup_failure_blocks_normal_processing_and_reaches_error_handler(self):
        for action, dependency in (("Source_File_GUID", "Resolve_Source_File_Identity"),
                                   ("Source_Link", "Source_File_GUID"),
                                   ("Source_Created", "Source_Link")):
            self.assertEqual(self.actions[action]["runAfter"], {dependency: ["Succeeded"]})
        self.assertEqual(self.actions["CATCH_Intake_Error"]["runAfter"],
                         {"TRY_Intake_Orchestration": ["Failed", "TimedOut"]})
        self.assertEqual(self.actions["Terminate_Failed"]["inputs"]["runStatus"], "Failed")
        self.assertEqual(self.actions["Read_Source_File_Identity"]["inputs"]["retryPolicy"]["count"], 2)

    def test_standalone_builder_matches_canonical_source(self):
        standalone = ROOT / "powershell" / "ERP Live Intake.ps1"
        self.assertTrue(standalone.read_bytes().startswith(b"\xef\xbb\xbf"),
                        "Windows PowerShell 5.1 needs a BOM for the inherited Unicode text")
        self.assertEqual(standalone.read_text(encoding="utf-8-sig"),
                         (ROOT / "flows/LIve intake flow").read_text(encoding="utf-8-sig"))

    def test_windows_powershell_json_escaping_keeps_same_workflow(self):
        # Exercise PS 5.1-style HTML escaping without pretending pwsh 7 is 5.1.
        directory = Path(self.temp.name) / "Windows escaping"
        directory.mkdir()
        script = directory / "ERP Live Intake.ps1"
        script.write_text((ROOT / "powershell" / "ERP Live Intake.ps1").read_text().replace(
            "ConvertTo-Json", "ConvertTo-Json -EscapeHandling EscapeHtml"))
        command = list(self.command)
        command[command.index("-File") + 1] = str(script)
        command[command.index("-OutputDirectory") + 1] = str(directory)
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        with zipfile.ZipFile(directory / "ERP_Intake_SI_Projects_v1.0.8.zip") as z:
            name = next(n for n in z.namelist() if n.endswith("/definition.json"))
            flow = json.loads(z.read(name).decode("utf-8-sig"))
        self.assertEqual(flow["properties"]["definition"], self.definition)

    @unittest.skipUnless((ROOT / "samples/erp-exports/ERP Source Documents (2).csv").exists(),
                         "Local ERP sample export not present")
    def test_existing_export_rows_have_explicit_classification_or_other(self):
        directory = ROOT / "samples/erp-exports"
        with (directory / "ERP Intake Log (1).csv").open(encoding="utf-8-sig") as f:
            filenames = {r["SourceRecordKey"]: r["FileName"] for r in csv.DictReader(f)}
        with (directory / "ERP Source Documents (2).csv").open(encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        before = after = 0
        for row in rows:
            family = self.classify(filenames[row["SourceRecordKey"]], row["SourcePath"])
            before += row["DocumentFamily"] == "OTHER"
            after += family == "OTHER"
        self.assertEqual(len(rows), 616)
        self.assertEqual(before, 370)
        self.assertLessEqual(after, 40)


if __name__ == "__main__":
    unittest.main()
