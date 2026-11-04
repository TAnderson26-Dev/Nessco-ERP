"""ERP Flow Inventory: read-only builder contract, package connections, and the offline analyzer."""

import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_flow_inventory_flow as builder
from tools.diag import flows as F

STARTER = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]


def walk(actions):
    for name, action in actions.items():
        yield name, action
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


class FlowInventoryBuilderTests(unittest.TestCase):
    def test_contract_is_read_only_and_references_resolve(self):
        contract = builder.definition()
        pairs = list(walk(contract["actions"]))
        names = [n for n, _ in pairs]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(contract["triggers"]["manual"]["kind"], "Button")
        text = json.dumps(contract)
        for ref in re.findall(r"\b(?:body|outputs|items|actions)\('([^']+)'\)", text):
            self.assertIn(ref, names)
        operations = set()
        for _, action in pairs:
            for after in action.get("runAfter", {}):
                self.assertIn(after, names)
            if action["type"] == "Foreach":
                self.assertEqual(action["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
            if action["type"] == "OpenApiConnection":
                host = action["inputs"]["host"]
                if host["connectionName"] == builder.FM:
                    operations.add(host["operationId"])
                else:
                    self.assertEqual(action["inputs"]["parameters"]["dataset"], builder.ERP_SITE,
                                     "SharePoint writes go to the ERP sandbox only")
            if action["type"] == "SetVariable":
                self.assertNotIn(f"variables('{action['inputs']['name']}')", json.dumps(action["inputs"]["value"]))
        self.assertTrue(operations <= set(builder.READ_OPERATIONS), operations)
        self.assertNotIn("SystemsIntegrationProjects", text)
        self.assertIn("variables('EmptyArray')", text)
        self.assertNotRegex(text, r"createArray\(\s*\)")
        with self.assertRaises(ValueError):
            builder.fm("StopFlow")

    def test_package_has_both_connections_and_installer_matches(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "inv.zip"
            builder.build_package(STARTER, output, builder.definition(), name=builder.NAME,
                                  description=builder.DESCRIPTION)
            with zipfile.ZipFile(output) as archive:
                path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                flow = json.loads(archive.read(path))
                apis = json.loads(archive.read(path.replace("definition.json", "apisMap.json")))
                conns = json.loads(archive.read(path.replace("definition.json", "connectionsMap.json")))
                manifest = json.loads(archive.read("manifest.json"))
            self.assertEqual(set(flow["properties"]["connectionReferences"]), {builder.SP, builder.FM})
            self.assertEqual(flow["properties"]["connectionReferences"][builder.FM]["id"], builder.FM_API)
            self.assertEqual(set(apis), {builder.SP, builder.FM})
            self.assertEqual(set(conns), {builder.SP, builder.FM})
            for ref in list(apis.values()) + list(conns.values()):
                self.assertIn(ref, manifest["resources"])
            self.assertEqual(manifest["resources"][apis[builder.FM]]["id"], builder.FM_API)
            self.assertEqual(flow["properties"]["definition"], builder.definition())

            script = builder.installer()
            self.assertEqual((ROOT / "powershell" / "ERP Flow Inventory.ps1").read_text(encoding="utf-8-sig"), script)
            code = script.split("$code = @'\n", 1)[1].split("\n'@", 1)[0]
            contract = script.split("$contract = @'\n", 1)[1].split("\n'@", 1)[0]
            (Path(tmp) / "build.py").write_text(code)
            (Path(tmp) / "contract.json").write_text(contract)
            embedded = Path(tmp) / "embedded.zip"
            run = subprocess.run([sys.executable, str(Path(tmp) / "build.py"), str(STARTER), str(embedded),
                                  str(Path(tmp) / "contract.json")], capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stderr)
            with zipfile.ZipFile(embedded) as archive:
                path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                self.assertEqual(json.loads(archive.read(path))["properties"]["definition"], builder.definition())


def _raw(fid, name, state, suspension=None):
    return {"name": fid, "properties": {
        "displayName": name, "state": state, "createdTime": "2026-01-01T00:00:00Z",
        "lastModifiedTime": "2026-10-01T00:00:00Z",
        "connectionReferences": {"shared_sharepointonline": {"id": "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"}},
        "definitionSummary": {"triggers": [{"type": "OpenApiConnection"}], "actions": []},
        "estimatedSuspensionData": suspension}}


def write_flow_export(folder: Path, intake, drifted=True, complete=True):
    root = folder / "ERP-Flows-20261026T160000Z-run"
    root.mkdir(parents=True)

    def put(name, value):
        (root / name).write_text(json.dumps(value))

    name = intake["displayName"]
    put("START.json", {"schemaVersion": F.SCHEMA, "runId": root.name})
    put("environments.json", {"value": [{"name": "Default-1", "properties": {"displayName": "Nessco (default)"}}]})
    put("flows-Default-1.json", {"value": [
        _raw("f-a", name, "Started"), _raw("f-b", name, "Started"),
        _raw("f-c", "Old Thing", "Suspended", {"reason": "NoTrigger", "time": "2026-11-01T00:00:00Z"}),
        _raw("f-d", "My personal flow", "Started")]})
    put("admin-flows-Default-1.json", {"value": [
        {"name": "f-a", "properties": {"displayName": name, "state": "Started"}},
        {"name": "f-z", "properties": {"displayName": "Colleague flow", "state": "Stopped",
                                       "creator": {"userId": "u2"}}}]})
    put("definition-f-a.json", {"name": "f-a", "properties": {"displayName": name,
                                                             "definition": intake["flow"].definition}})
    changed = copy.deepcopy(intake["flow"].definition)
    if drifted:
        changed["actions"].pop(sorted(changed["actions"])[-1])
    put("definition-f-b.json", {"name": "f-b", "properties": {"displayName": name, "definition": changed}})
    put("errors.json", [])
    if complete:
        put("COMPLETE.json", {"schemaVersion": F.SCHEMA, "status": "COMPLETE"})
    return root


class FlowAnalyzerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = F.repo_flows()
        cls.intake = next(r for r in cls.repo if r["componentId"] == "INTAKE-600000" and not r["bundle"])

    def analyze(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            write_flow_export(Path(tmp), self.intake, **kw)
            return F.analyze_flows(tmp)

    def test_bundled_copies_map_to_their_own_component(self):
        archived = F.repo_flows(releases=ROOT / "packages/archive", exports=None)
        bundled = [r for r in archived if r["bundle"] and
                   r["displayName"].startswith("ERP Intake - 600000 ")]
        self.assertTrue(bundled)
        self.assertEqual({r["componentId"] for r in bundled}, {"INTAKE-600000"})

    def test_identity_drift_duplicates_and_suspension(self):
        r = self.analyze()
        codes = {f["code"]: f for f in r["findings"]}
        by_id = {f["flowId"]: f for f in r["flows"]}
        self.assertTrue(by_id["f-a"]["identity"]["identical"])
        self.assertEqual(by_id["f-a"]["identity"]["versionTag"], "DERIVED")
        self.assertFalse(by_id["f-b"]["identity"]["identical"])
        self.assertEqual(codes["DEPLOYED_DEFINITION_DRIFT"]["flow"], self.intake["displayName"])
        self.assertEqual(codes["DUPLICATE_ACTIVE_FLOWS"]["componentId"], "INTAKE-600000")
        self.assertIn("SAME_SOURCE_TRIGGER", codes)
        self.assertEqual(codes["FLOW_SUSPENDED"]["severity"], "DEFECT")
        self.assertEqual(codes["UNMAPPED_FLOW"]["flow"], "My personal flow")
        self.assertNotIn("HEALTH", codes["COMPONENT_NOT_DEPLOYED"]["components"], "manual tools are not gaps")
        self.assertEqual(r["export"]["otherUsersFlows"], 1)
        self.assertEqual(len(r["deployedAccess"]), 2)
        self.assertIn("ERP Intake Log", r["deployedAccess"][f"{self.intake['displayName']} [f-a]"]["writes"])
        self.assertEqual(r["findings"][0]["severity"], "DEFECT")
        self.assertIn("| My personal flow | Started |", F.render_markdown(r))

    def test_summary_only_identity_is_inferred(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_flow_export(Path(tmp), self.intake, complete=False)
            for f in root.glob("definition-*.json"):
                f.unlink()
            r = F.analyze_flows(tmp)
        codes = {f["code"] for f in r["findings"]}
        self.assertIn("EXPORT_NOT_COMPLETE", codes)
        ident = next(f for f in r["flows"] if f["flowId"] == "f-a")["identity"]
        self.assertEqual((ident["componentId"], ident["versionTag"]), ("INTAKE-600000", "INFERRED"))
        self.assertNotIn("DEPLOYED_DEFINITION_DRIFT", codes)

    def test_link_chain_reports_stalled_files_whose_mover_is_not_running(self):
        health = {"findings": [{"code": "STALLED_BEFORE_TARGET_LISTS", "library": "600000 Projects", "count": 4,
                                "extension": "pdf", "examples": [{"lists": ["ERP PDF Queue"]}]}]}
        pipeline = {"lists": {
            "a": {"title": "ERP PDF Queue", "readers": {"PDF-RESULTS": ["x"], "INTAKE-700000": ["x"]},
                  "triggers": [], "writers": {}},
            "b": {"title": "ERP Requisitions", "writers": {"PDF-RESULTS": ["y"], "INTAKE-700000": ["y"]},
                  "readers": {}, "triggers": []}}}
        out = F.link_chain(health, {"startedComponents": {"INTAKE-600000": ["x"]}}, pipeline)
        self.assertEqual([(f["code"], f["movers"]) for f in out], [("CHAIN_CONSUMER_NOT_RUNNING", ["PDF-RESULTS"])])
        out = F.link_chain(health, {"startedComponents": {"PDF-RESULTS": ["x"]}}, pipeline)
        self.assertEqual(out[0]["code"], "CHAIN_CONSUMER_RUNNING")

    def test_cli_reads_health_and_flow_exports_from_one_download(self):
        sys.path.insert(0, str(ROOT / "tests"))
        from test_diag_health import write_export
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "ERP Staging"
            write_export(staging)
            write_flow_export(staging, self.intake)
            archive = Path(tmp) / "staging.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for f in staging.rglob("*.json"):
                    zf.write(f, str(f.relative_to(staging.parent)))
            out = Path(tmp) / "out"
            run = subprocess.run([sys.executable, "-m", "tools.diag", "health", str(archive), "--out", str(out),
                                  "--pipeline", "none"], capture_output=True, text=True, cwd=ROOT, timeout=180)
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertIn("Flows ERP-Flows-", run.stdout)
            self.assertIn("FLOW_SUSPENDED", run.stdout)
            summary = json.loads((out / "summary.json").read_text())
            self.assertEqual(summary["runId"], "ERP-Health-20261026T150000Z-run")
            self.assertEqual(summary["flowInventory"]["export"]["flows"], 4)
            report = (out / "health-report.md").read_text()
            self.assertIn("# ERP Flow Inventory", report)

            flows_only = Path(tmp) / "flows-only"
            run = subprocess.run([sys.executable, "-m", "tools.diag", "health",
                                  str(staging / "ERP-Flows-20261026T160000Z-run"), "--out", str(flows_only),
                                  "--pipeline", "none"], capture_output=True, text=True, cwd=ROOT, timeout=180)
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertEqual(json.loads((flows_only / "summary.json").read_text())["schemaVersion"],
                             "ERP-FLOW-REPORT-1")

    def test_rejects_health_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "START.json").write_text(json.dumps({"schemaVersion": "ERP-HEALTH-CHECK-1"}))
            with self.assertRaises(ValueError):
                F.load_flow_export(tmp)


if __name__ == "__main__":
    unittest.main()
