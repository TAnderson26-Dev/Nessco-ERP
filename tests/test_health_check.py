"""Offline execution of the ERP Health Check contract against a simulated tenant."""

import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/harness"))
import build_health_check_flow as builder
from po_automation_simulator import PdfSimulator
from flow4_simulator import ActionFailed

STAGING = {"Id": "staging", "Title": "ERP Staging", "Hidden": False, "BaseTemplate": 101, "BaseType": 1,
           "RootFolder": {"ServerRelativeUrl": builder.BASE}}
CATALOG = [
    {"Id": "intake", "Title": "ERP Intake Log", "Hidden": False, "BaseTemplate": 100, "BaseType": 0,
     "RootFolder": {"ServerRelativeUrl": "/sites/HoustonOperationsERP/Lists/ERP Intake Log"}},
    {"Id": "locked", "Title": "ERP Locked", "Hidden": False, "BaseTemplate": 100, "BaseType": 0,
     "RootFolder": {"ServerRelativeUrl": "/sites/HoustonOperationsERP/Lists/ERP Locked"}},
    {"Id": "docs", "Title": "ERP Source Documents", "Hidden": False, "BaseTemplate": 101, "BaseType": 1,
     "RootFolder": {"ServerRelativeUrl": "/sites/HoustonOperationsERP/ERP Source Documents"}},
    STAGING,
    {"Id": "users", "Title": "User Information List", "Hidden": True, "BaseTemplate": 112, "BaseType": 0,
     "RootFolder": {"ServerRelativeUrl": "/sites/HoustonOperationsERP/_catalogs/users"}},
]


def walk(actions):
    for name, action in actions.items():
        yield name, action
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


class HealthSimulator(PdfSimulator):
    def __init__(self, contract=None, fail_reads=(), denied_lists=(), budget_start=None):
        contract = copy.deepcopy(contract or builder.definition())
        if budget_start is not None:
            contract["actions"]["Initialize_RequestCount"]["inputs"]["variables"][0]["value"] = budget_start
        super().__init__(contract, {"lists": {}, "now": "2026-10-26T15:00:00Z"})
        self.saved, self.calls, self.probe_items = {}, [], {}
        self.fail_reads, self.denied_lists = fail_reads, denied_lists
        self.next_id = 100

    def call(self, name, values):
        if name == "actions":
            return self.results.get(values[0], {"status": "Skipped"})
        return super().call(name, values)

    def connector(self, name, inputs):
        params = self.evaluate(inputs["parameters"])
        site, method, url = params["dataset"], params["parameters/method"], params["parameters/uri"]
        self.calls.append((site, method, url))
        if site == builder.SOURCE:
            if method != "GET":
                raise AssertionError("Source site write: " + url)
            if any(f in url for f in self.fail_reads):
                raise ActionFailed("403 source denied")
            lib = re.search(r"lists\(guid'([^']+)'\)", url)[1]
            if "/items?" not in url:
                return {"Id": lib, "Title": "lib", "ItemCount": 2}
            return {"value": [{"Id": 1, "UniqueId": "aaaaaaaa-0000-0000-0000-000000000001",
                               "FileRef": "/sites/SystemsIntegrationProjects/x/a.pdf", "FSObjType": 0}]}
        if site != builder.ERP_SITE:
            raise AssertionError("Unexpected site " + site)
        if method == "POST":
            if url == "_api/web/folders":
                if not params["parameters/body"]["ServerRelativeUrl"].startswith(builder.BASE + "/ERP-Health-"):
                    raise AssertionError("Unexpected folder")
                return {}
            saved = re.search(r"Files/add\(url='([^']+)',overwrite=false\)", url)
            if saved:
                if saved[1] in self.saved:
                    raise ActionFailed("409 duplicate output")
                self.saved[saved[1]] = json.loads(params["parameters/body"])
                return {}
            lst = re.search(r"lists\(guid'([^']+)'\)/items(?:\((\d+)\))?(/recycle\(\))?$", url)
            if not lst:
                raise AssertionError("Unexpected ERP write: " + url)
            if lst[1] in self.denied_lists:
                raise ActionFailed("403 Access denied. You do not have permission")
            if lst[3]:
                self.probe_items.pop((lst[1], lst[2]))
                return {"value": "recycle-guid"}
            if lst[2]:
                self.probe_items[(lst[1], lst[2])].update(params["parameters/body"])
                return {}
            self.next_id += 1
            self.probe_items[(lst[1], str(self.next_id))] = dict(params["parameters/body"])
            return {"Id": self.next_id, "Title": params["parameters/body"]["Title"]}
        if any(f in url for f in self.fail_reads):
            raise ActionFailed("500 server error")
        item = re.search(r"lists\(guid'([^']+)'\)/items\((\d+)\)", url)
        if item:
            return dict(self.probe_items[(item[1], item[2])], Id=int(item[2]))
        if url.startswith("_api/web/lists?"):
            return {"value": copy.deepcopy(CATALOG)}
        if "/fields?" in url:
            return {"value": [{"InternalName": "Title", "TypeAsString": "Text"}]}
        if "/items?" in url:
            if "p_ID=1" in url:
                return {"value": [{"Id": 2, "Title": "second"}]}
            return {"value": [{"Id": 1, "Title": "first"}],
                    "odata.nextLink": builder.ERP_SITE + "/" + url + "&$skiptoken=Paged%3dTRUE%26p_ID=1"}
        return {"Title": "Houston ERP"}


class HealthCheckTests(unittest.TestCase):
    def test_complete_export_pages_probes_and_source_reads(self):
        sim = HealthSimulator().run()
        done = sim.saved["COMPLETE.json"]
        self.assertEqual(done["status"], "COMPLETE", sim.saved.get("errors.json"))
        self.assertEqual(sim.saved["errors.json"], [])
        self.assertEqual(sim.saved["START.json"]["schemaVersion"], builder.SCHEMA)
        self.assertEqual(sim.saved["lists-1.json"]["value"][0]["Id"], "intake")
        self.assertEqual(sim.saved["intake-items-2.json"]["value"][0]["Id"], 2)
        self.assertIn("docs-items-1.json", sim.saved)
        self.assertNotIn("staging-items-1.json", sim.saved)
        self.assertNotIn("users-items-1.json", sim.saved)
        self.assertIn("users-fields-1.json", sim.saved)
        for name in ("site-web-1.json", "site-currentuser-1.json", "site-permissions-1.json",
                     "site-timezone-1.json"):
            self.assertIn(name, sim.saved)
        probes = {p["list"]: p for p in sim.saved["probe-results.json"]}
        self.assertEqual(set(probes), {"ERP Intake Log", "ERP Locked"})
        steps = {s["step"]: s for s in probes["ERP Intake Log"]["steps"]}
        self.assertEqual([s["status"] for s in steps.values()], ["Succeeded"] * 4)
        self.assertTrue(steps["read"]["title"].startswith("DIAG-PROBE-ERP-Health-"))
        self.assertEqual(sim.probe_items, {}, "probe items must be recycled")
        libs = builder.libraries()
        self.assertEqual(done["sourceLibraries"], len(libs))
        for lib in libs:
            self.assertIn(f"source-{lib['id']}-list.json", sim.saved)
            self.assertIn(f"source-{lib['id']}-items-1.json", sim.saved)
        self.assertLessEqual(done["connectorRequestsWithoutRetries"], builder.BUDGET)

    def test_denied_probe_and_failed_reads_are_recorded_and_run_continues(self):
        lib = builder.libraries()[0]["id"]
        sim = HealthSimulator(fail_reads=("guid'docs')/fields", f"guid'{lib}')/items"),
                              denied_lists=("locked",)).run()
        done = sim.saved["COMPLETE.json"]
        self.assertEqual(done["status"], "COMPLETE_WITH_ERRORS")
        errors = sim.saved["errors.json"]
        self.assertEqual({(e["resource"], e["code"]) for e in errors},
                         {("docs-fields", "READ_FAILED"), (f"source-{lib}-items", "READ_FAILED")})
        self.assertTrue(all(e["detail"] for e in errors))
        self.assertIn("docs-items-1.json", sim.saved, "a failed field read must not stop record export")
        locked = next(p for p in sim.saved["probe-results.json"] if p["list"] == "ERP Locked")
        self.assertEqual([(s["step"], s["status"]) for s in locked["steps"]], [("create", "Failed")])
        self.assertIn("Access denied", locked["steps"][0]["detail"])
        self.assertIn(f"source-{builder.libraries()[1]['id']}-items-1.json", sim.saved)

    def test_budget_stops_reads_and_lists_what_was_not_read(self):
        sim = HealthSimulator(budget_start=builder.BUDGET - 1).run()
        self.assertEqual([c for c in sim.calls if "Files/add" not in c[2] and c[2] != "_api/web/folders"], [])
        errors = sim.saved["errors.json"]
        self.assertTrue(errors)
        self.assertTrue(all(e["code"] == "NOT_READ" for e in errors))
        self.assertIn("REQUEST_BUDGET_REACHED", {e["reason"] for e in errors})
        self.assertEqual(sim.saved["COMPLETE.json"]["status"], "COMPLETE_WITH_ERRORS")

    def test_contract_boundaries(self):
        contract = builder.definition()
        pairs = list(walk(contract["actions"]))
        names = [name for name, _ in pairs]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(contract["triggers"]["manual"]["kind"], "Button")
        for ref in re.findall(r"\b(?:body|outputs|items|actions)\('([^']+)'\)", json.dumps(contract)):
            self.assertIn(ref, names)
        for _, action in pairs:
            if action["type"] == "Foreach":
                self.assertEqual(action["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
            if action["type"] == "OpenApiConnection":
                params = action["inputs"]["parameters"]
                self.assertIn(params["dataset"], (builder.ERP_SITE, builder.SOURCE))
                if params["dataset"] == builder.SOURCE:
                    self.assertEqual(params["parameters/method"], "GET")
            if action["type"] == "SetVariable":
                self.assertNotIn(f"variables('{action['inputs']['name']}')", json.dumps(action["inputs"]["value"]),
                                 "Power Automate rejects self-referencing SetVariable")
        self.assertEqual((ROOT / "powershell" / "ERP Health Check.ps1").read_text(encoding="utf-8-sig"),
                         builder.installer())

    def test_package_sharepoint_only_new_identity(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "health.zip"
            builder.build_package(starter, output, builder.definition(), name=builder.NAME)
            with zipfile.ZipFile(output) as archive:
                path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                flow = json.loads(archive.read(path))
        self.assertEqual(flow["properties"]["displayName"], builder.NAME)
        self.assertEqual(set(flow["properties"]["connectionReferences"]), {builder.SP})
        self.assertEqual(flow["properties"]["definition"], builder.definition())


if __name__ == "__main__":
    unittest.main()
