"""Structural checks for the generated Flow 3 (ERP Procurement Import) package."""
import importlib.util
import json
import re
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STARTER = sorted(ROOT.glob("ERPPOTracker_*.zip"))
spec = importlib.util.spec_from_file_location(
    "flow3_builder", ROOT / "tools" / "build_procurement_import_flow.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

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
        for ref in self.flow["properties"]["connectionReferences"].values():
            self.assertEqual(ref["source"], "Embedded")
        for name, action in self.actions.items():
            if action["type"] == "OpenApiConnection":
                self.assertEqual(action["inputs"]["authentication"],
                                 "@parameters('$authentication')", name)

    def test_project_loop_is_sequential(self):
        loop = self.definition["actions"]["Import_Projects"]
        self.assertEqual(loop["runtimeConfiguration"]["concurrency"]["repetitions"], 1)

    def test_excel_script_runs_on_staging_copy(self):
        params = self.actions["Run_PO_Tracker_Script"]["inputs"]["parameters"]
        self.assertIn(builder.ERP_SITE_ID, params["source"])
        self.assertIn("Get_Staging_Copy_Metadata", params["file"])
        staging = self.actions["Get_Staging_Copy_Metadata"]["inputs"]["parameters"]
        self.assertEqual(staging["dataset"], builder.ERP_SITE)

    def test_payloads_match_list_schema(self):
        for action, list_title in (("Build_Line_Payloads", builder.LINES_LIST),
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


if __name__ == "__main__":
    unittest.main()
