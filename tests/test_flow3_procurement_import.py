"""Structural checks for the generated Flow 3 (ERP Procurement Import) package."""
import importlib.util
import json
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STARTER = sorted((ROOT / "packages/exports").glob("ERPPOTracker_*.zip"))
spec = importlib.util.spec_from_file_location(
    "flow3_builder", ROOT / "tools" / "build_procurement_import_flow.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

# Workflow Definition Language functions used by Flow 3 (verified names; note the
# trailing "s" in greaterOrEquals/lessOrEquals). Add new ones only after checking
# https://learn.microsoft.com/azure/logic-apps/workflow-definition-language-functions-reference
WDL_FUNCTIONS = {
    "and", "body", "coalesce", "concat", "contains", "createArray", "div", "empty",
    "endsWith", "equals", "first", "greater", "greaterOrEquals", "if", "int", "item",
    "isInt", "items", "join", "json", "last", "length", "lessOrEquals", "max", "not", "outputs",
    "or", "parameters", "result", "setProperty", "sort", "startsWith", "string", "substring",
    "take", "toLower", "utcNow", "variables", "workflow",
}
SHAREPOINT_REST_SEGMENTS = {"GetFolderByServerRelativeUrl", "getbytitle", "startswith"}

REFERENCE = re.compile(r"\b(?:body|outputs|actions|result|items)\('([^']+)'\)")


def scopes(actions, parent="root"):
    yield parent, actions
    for name, action in actions.items():
        if action.get("actions"):
            yield from scopes(action["actions"], name)
        if (action.get("else") or {}).get("actions"):
            yield from scopes(action["else"]["actions"], name + ".else")


def all_actions(actions):
    for _, level in scopes(actions):
        yield from level.items()


@unittest.skipUnless(STARTER, "starter package ERPPOTracker_*.zip not present")
class Flow3PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.zip_path = Path(cls.tmp.name) / "flow3.zip"
        cls.flow = builder.build_package(str(STARTER[-1]), str(cls.zip_path))
        cls.definition = cls.flow["properties"]["definition"]
        cls.actions = dict(all_actions(cls.definition["actions"]))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_package_keeps_starter_layout(self):
        with zipfile.ZipFile(STARTER[-1]) as starter, zipfile.ZipFile(self.zip_path) as built:
            self.assertEqual(starter.namelist(), built.namelist())
            name = next(n for n in built.namelist() if n.endswith("/definition.json"))
            self.assertEqual(json.loads(built.read(name))["name"],
                             json.loads(starter.read(name))["name"])

    def test_references_point_at_existing_actions(self):
        text = json.dumps(self.definition["actions"])
        for name in set(REFERENCE.findall(text)):
            self.assertIn(name, self.actions, f"unknown action reference {name}")

    def test_run_after_targets_are_siblings(self):
        for scope, level in scopes(self.definition["actions"]):
            for name, action in level.items():
                for target in action.get("runAfter", {}):
                    self.assertIn(target, level, f"{scope}/{name} runs after missing {target}")

    def test_scheduled_with_embedded_connections(self):
        trigger = self.definition["triggers"]["Recurrence"]
        self.assertEqual(trigger["recurrence"]["frequency"], "Day")
        self.assertEqual(trigger["runtimeConfiguration"]["concurrency"]["runs"], 1)
        for ref in self.flow["properties"]["connectionReferences"].values():
            self.assertEqual(ref["source"], "Embedded")
        for name, action in self.actions.items():
            if action["type"] == "OpenApiConnection":
                self.assertEqual(action["inputs"]["authentication"],
                                 "@parameters('$authentication')", name)

    def test_project_loop_is_sequential(self):
        for name in ("Discover_Project_Trackers", "Index_Direct_PO_Documents",
                     "Import_Projects"):
            loop = self.definition["actions"][name]
            self.assertEqual(loop["runtimeConfiguration"]["concurrency"]["repetitions"], 1)

    def test_discovers_every_six_digit_project_and_logs_tracker_skips(self):
        actions = self.definition["actions"]
        root_list = actions["List_Project_Folders"]["inputs"]["parameters"]["parameters/uri"]
        self.assertIn("/600000 Projects", root_list)
        self.assertIn("$top=5000", root_list)
        self.assertIn("isInt(take(item()?['Name'],6))",
                      actions["Filter_Project_Folders"]["inputs"]["where"])
        self.assertIn("5000", json.dumps(actions["Check_Project_Folder_Page_Size"]))
        self.assertEqual(actions["Initialize_Project_Config"]["inputs"]["variables"][0]["value"],
                         [])
        self.assertEqual(actions["Import_Projects"]["foreach"], "@variables('Project_Config')")
        self.assertEqual(
            actions["Log_Missing_Tracker_Projects"]["foreach"],
            "@variables('MissingTrackerProjects')")
        self.assertIn(
            "SKIPPED_NO_TRACKER",
            json.dumps(actions["Log_Missing_Tracker_Projects"]))
        self.assertNotIn("625003", json.dumps(actions["Filter_Project_Folders"]))

    def test_indexes_direct_po_file_metadata_without_extracting_content(self):
        actions = self.definition["actions"]
        self.assertEqual(actions["Index_Direct_PO_Documents"]["foreach"],
                         "@variables('AllProjects')")
        self.assertEqual(
            actions["Initialize_All_Projects"]["inputs"]["variables"][0]["name"],
            "AllProjects")
        recursive_query = self.actions["List_Project_Procurement_Files"]["inputs"][
            "parameters"]["parameters/uri"]
        self.assertIn("startswith(FileDirRef", recursive_query)
        self.assertIn("FileLeafRef,FileRef,FileDirRef,UniqueId,Modified,FSObjType",
                      recursive_query)
        candidates = self.actions["Filter_Procurement_Documents"]["inputs"]["where"]
        for token in ("'po'", "'invoice'", "'inv'", "'inventory'", "'rfq'",
                      "'request for quotation'", "'.pdf'", "'.xls'", "'.xlsx'", "'.xlsm'"):
            self.assertIn(token, candidates)
        self.assertIn("Filter_Missing_Document_UniqueIds", self.actions)
        self.assertIn("one or more PO/invoice/RFQ candidates has no SharePoint UniqueId",
                      json.dumps(self.actions["Check_Document_UniqueIds"]))
        self.assertIn("UniqueId", json.dumps(
            self.actions["Build_PO_Document_Payloads"]["inputs"]["select"]))
        self.assertNotIn("Run_PO_Document_Script", self.actions)
        payload = self.actions["Build_PO_Document_Payloads"]["inputs"]["select"]
        self.assertIn("DocumentType", payload)
        self.assertIn("ClassificationStatus", payload)
        self.assertIn("REVIEW_REQUIRED", json.dumps(payload))
        self.assertEqual(
            self.actions["Build_PO_Document_Run_Log"]["inputs"]["Importer"],
            "Procurement Document Inventory")
        self.assertNotIn("LineCount", self.actions["Build_PO_Document_Run_Log"]["inputs"])
        self.assertIn(
            "document content was not extracted",
            self.actions["Build_PO_Document_Run_Log"]["inputs"]["Details"])
        self.assertIn(
            "Filter_Review_Required_PO_Documents",
            self.actions["Build_PO_Document_Run_Log"]["runAfter"])
        docs_schema = next(item for item in builder.LIST_SCHEMA
                           if item["title"] == builder.DOCUMENTS_LIST)
        self.assertTrue({"ProjectNumber", "DocumentType", "ClassificationStatus",
                         "SourceUniqueId", "SourceName", "SourcePath", "FileType",
                         "SourceModified", "IsActive"} <=
                        set(builder.list_fields(docs_schema["title"])))

    def test_readme_matches_recursive_metadata_only_scope(self):
        readme = (ROOT / "README.md").read_text()
        section = readme.split("### ERP Procurement Import flow", 1)[1]
        section = section.split("\n## ", 1)[0]
        for required in ("600000 Projects", "recursively", "Invoice", "RFQ",
                         "ERP Procurement Documents", "metadata-only", "PDF OCR",
                         "representative PDF and", "Project parts and ordered-item register",
                         "ordered/received/backordered quantity", "unit price", "line total",
                         "PROJECT_PO_INGESTION_FAILED"):
            self.assertIn(required, section)
        self.assertNotIn("ends Failed with `PROJECT_IMPORT_FAILED`", section)

    def test_excel_script_runs_on_staging_copy(self):
        params = self.actions["Run_PO_Tracker_Script"]["inputs"]["parameters"]
        self.assertIn(builder.ERP_SITE_ID, params["source"])
        self.assertIn("Get_Staging_Copy_Metadata", params["file"])
        staging = self.actions["Get_Staging_Copy_Metadata"]["inputs"]["parameters"]
        self.assertEqual(staging["dataset"], builder.ERP_SITE)

    def test_payloads_match_list_schema(self):
        for action, list_title in (("Build_Line_Payloads", builder.LINES_LIST),
                                   ("Build_PO_Document_Payloads", builder.DOCUMENTS_LIST),
                                   ("Build_Exception_Payloads", builder.EXCEPTIONS_LIST),
                                   ("Build_Run_Log", builder.RUNS_LIST),
                                   ("Build_Failure_Log", builder.RUNS_LIST)):
            inputs = self.actions[action]["inputs"]
            payload = inputs.get("select", inputs)
            allowed = set(builder.list_fields(list_title)) | {"Title"}
            self.assertLessEqual(set(payload), allowed, action)

    def test_line_payload_uses_importer_fields(self):
        source = (ROOT / "office-scripts" / "PO-Tracker-Import.ts").read_text()
        body = source[source.index("interface PoLine {"):]
        po_fields = set(re.findall(r"^  (\w+)\??:", body[:body.index("}")], re.M))
        text = json.dumps(self.actions["Build_Line_Payloads"]["inputs"]["select"])
        for used in re.findall(r"item\(\)\?\['(\w+)'\]", text):
            self.assertIn(used, po_fields)

    def test_never_deletes(self):
        text = json.dumps(self.definition)
        self.assertNotIn('"DELETE"', text.upper())
        self.assertNotIn("DeleteItem", text)

    def test_expressions_use_known_functions(self):
        strings = []

        def walk(node):
            if isinstance(node, dict):
                for value in node.values():
                    walk(value)
            elif isinstance(node, list):
                for value in node:
                    walk(value)
            elif isinstance(node, str) and "@" in node:
                strings.append(node)

        walk(self.definition)
        used = set()
        for text in strings:
            without_literals = re.sub(r"'(?:[^']|'')*'", "''", text)
            used |= set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", without_literals))
        unknown = used - WDL_FUNCTIONS - SHAREPOINT_REST_SEGMENTS
        self.assertEqual(unknown, set(), "unknown expression functions")

    def test_variables_are_declared_at_top_level(self):
        declared = {v["name"] for a in self.definition["actions"].values()
                    if a["type"] == "InitializeVariable" for v in a["inputs"]["variables"]}
        text = json.dumps(self.definition)
        for name in re.findall(r"variables\('([^']+)'\)", text):
            self.assertIn(name, declared)
        for name, action in self.actions.items():
            if action["type"] in ("SetVariable", "AppendToArrayVariable"):
                self.assertIn(action["inputs"]["name"], declared, name)

    def test_every_stop_records_its_reason(self):
        for name, action in self.actions.items():
            if name.startswith("Stop_"):
                self.assertEqual(action["inputs"], "@int(variables('StopReason'))", name)
                self.assertIn(f"Set_{name}_Reason", action["runAfter"])
        details = self.actions["Build_Failure_Log"]["inputs"]["Details"]
        self.assertIn("variables('StopReason')", details)

    def test_rebuild_from_export_of_built_flow(self):
        again = Path(self.tmp.name) / "flow3_again.zip"
        flow = builder.build_package(str(self.zip_path), str(again))
        self.assertEqual(flow["properties"]["definition"], self.definition)

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh not installed")
    def test_powershell_rebuilds_from_export_of_built_flow(self):
        out = Path(self.tmp.name) / "flow3_ps_again.zip"
        subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "powershell" / builder.POWERSHELL_BUILDER),
                        str(self.zip_path), out.name], check=True, capture_output=True,
                       timeout=180, cwd=self.tmp.name)
        with zipfile.ZipFile(out) as ps:
            name = next(n for n in ps.namelist() if n.endswith("/definition.json"))
            flow = json.loads(ps.read(name).decode("utf-8-sig"))
        self.assertEqual(flow["properties"]["definition"], self.definition)

    def test_committed_powershell_builder_is_current(self):
        path = ROOT / "powershell" / builder.POWERSHELL_BUILDER
        self.assertTrue(path.exists(), "run tools/build_procurement_import_flow.py")
        committed = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(committed, builder.powershell_builder().replace("\r\n", "\n"))
        committed.encode("ascii")

    @unittest.skipUnless(shutil.which("pwsh"), "pwsh not installed")
    def test_powershell_builder_matches_python_package(self):
        out = Path(self.tmp.name) / "flow3_ps.zip"
        subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "powershell" / builder.POWERSHELL_BUILDER),
                        str(STARTER[-1]), str(out)], check=True, capture_output=True,
                       timeout=180)
        with zipfile.ZipFile(out) as ps, zipfile.ZipFile(self.zip_path) as py:
            self.assertEqual(sorted(ps.namelist()), sorted(py.namelist()))
            for name in py.namelist():
                left, right = ps.read(name), py.read(name)
                if name.endswith(".json"):
                    left = json.loads(left.decode("utf-8-sig"))
                    right = json.loads(right.decode("utf-8-sig"))
                self.assertEqual(left, right, name)


if __name__ == "__main__":
    unittest.main()
