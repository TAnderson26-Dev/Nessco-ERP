"""Offline execution of the ERP Health Check contract against a simulated tenant."""

import base64
import copy
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock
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
    def __init__(self, contract=None, fail_reads=(), denied_lists=(), budget_start=None, trackers=1,
                 part=None, libs=None):
        contract = copy.deepcopy(contract or builder.definition())
        if budget_start is not None:
            contract["actions"]["Initialize_RequestCount"]["inputs"]["variables"][0]["value"] = budget_start
        super().__init__(contract, {"lists": {}, "now": "2026-10-26T15:00:00Z"})
        self.saved, self.calls, self.probe_items = {}, [], {}
        self.fail_reads, self.denied_lists = fail_reads, denied_lists
        self.next_id = 100
        self.trackers, self.files = trackers, {}
        self.trigger = {k: v for k, v in (("text", part), ("text_1", libs)) if v is not None}

    def call(self, name, values):
        if name == "actions":
            return self.results.get(values[0], {"status": "Skipped"})
        if name == "base64ToBinary":
            return base64.b64decode(values[0])
        extra = {"triggerBody": lambda: self.trigger, "trim": lambda text: text.strip(),
                 "toUpper": lambda text: text.upper()}
        if name in extra:
            return extra[name](*values)
        return super().call(name, values)

    def connector(self, name, inputs):
        params = self.evaluate(inputs["parameters"])
        operation = inputs["host"]["operationId"]
        if operation == "GetFileContentByPath":
            self.calls.append((params["dataset"], "GET", params["path"]))
            if params["dataset"] != builder.SOURCE:
                raise AssertionError("Tracker read outside the source site")
            if any(f in params["path"] for f in self.fail_reads):
                raise ActionFailed("404 file not found")
            return {"$content-type": "application/octet-stream",
                    "$content": base64.b64encode(b"PK-" + params["path"].encode()).decode()}
        if operation == "CreateFile":
            self.calls.append((params["dataset"], "POST", "CreateFile " + params["name"]))
            if params["dataset"] != builder.ERP_SITE or not params["folderPath"].startswith(
                    builder.BASE.replace("/sites/HoustonOperationsERP", "") + "/ERP-Health-"):
                raise AssertionError("Tracker copy outside the export folder")
            self.files[params["name"]] = params["body"]
            return {}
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
            rows = [{"Id": 1, "UniqueId": "aaaaaaaa-0000-0000-0000-000000000001",
                     "FileRef": "/sites/SystemsIntegrationProjects/x/a.pdf", "FileLeafRef": "a.pdf", "FSObjType": 0}]
            for n in range(self.trackers):
                rows.append({"Id": 10 + n, "UniqueId": f"{lib[:8]}-0000-0000-0000-{n:012d}", "FSObjType": 0,
                             "FileRef": f"/sites/SystemsIntegrationProjects/{lib}/P/PO Tracker {n}.xlsx",
                             "FileLeafRef": f"PO Tracker {n}.xlsx", "Modified": f"2026-10-{10 + n:02d}T00:00:00Z"})
            return {"value": rows}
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

    def test_newest_trackers_copied_and_limit_recorded(self):
        libs = builder.libraries()
        per_lib = builder.TRACKER_LIMIT // len(libs) + 2
        sim = HealthSimulator(trackers=per_lib).run()
        found = len(libs) * per_lib
        listed = sim.saved["trackers.json"]
        self.assertEqual(len(listed), found)
        self.assertEqual([t["Modified"] for t in listed], sorted((t["Modified"] for t in listed), reverse=True))
        self.assertEqual(len(sim.files), builder.TRACKER_LIMIT)
        newest = {f"tracker-{t['UniqueId'].lower()}.xlsx" for t in listed[:builder.TRACKER_LIMIT]}
        self.assertEqual(set(sim.files), newest)
        name, content = next(iter(sim.files.items()))
        self.assertTrue(content.startswith(b"PK-/"), "binary content is written, not a JSON string")
        self.assertNotIn("/sites/SystemsIntegrationProjects", content.decode()[3:],
                         "GetFileContentByPath takes a site-relative path")
        errors = sim.saved["errors.json"]
        self.assertEqual([(e["resource"], e["code"]) for e in errors], [("trackers", "NOT_READ")])
        self.assertTrue(errors[0]["reason"].startswith(f"{found - builder.TRACKER_LIMIT} older"))
        self.assertEqual(sim.saved["COMPLETE.json"]["trackersFound"], found)
        self.assertTrue(all(c[1] == "GET" for c in sim.calls if c[0] == builder.SOURCE))

    def test_failed_tracker_read_is_recorded(self):
        sim = HealthSimulator(fail_reads=("PO Tracker 0.xlsx",)).run()
        errors = sim.saved["errors.json"]
        self.assertTrue(errors)
        self.assertTrue(all(e["code"] == "READ_FAILED" and e["resource"].startswith("tracker-") for e in errors))
        self.assertEqual(len(sim.files), 0)

    def test_budget_stops_reads_and_lists_what_was_not_read(self):
        sim = HealthSimulator(budget_start=builder.BUDGET - 1).run()
        self.assertEqual([c for c in sim.calls if "Files/add" not in c[2] and c[2] != "_api/web/folders"], [])
        errors = sim.saved["errors.json"]
        self.assertTrue(errors)
        self.assertTrue(all(e["code"] == "NOT_READ" for e in errors))
        self.assertIn("REQUEST_BUDGET_REACHED", {e["reason"] for e in errors})
        self.assertEqual(sim.saved["COMPLETE.json"]["status"], "COMPLETE_WITH_ERRORS")

    def test_default_run_is_part_all_with_nothing_to_resume(self):
        sim = HealthSimulator(part=" ", libs="").run()
        done = sim.saved["COMPLETE.json"]
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual((done["part"], done["requestedLibraries"], done["resumeLibraries"]), ("ALL", [], ""))
        self.assertEqual(sim.saved["START.json"]["part"], "ALL")
        self.assertEqual(len(sim.saved["START.json"]["sourceLibraries"]), len(builder.libraries()))

    def test_erp_part_reads_no_source_library(self):
        sim = HealthSimulator(part="erp").run()
        done = sim.saved["COMPLETE.json"]
        self.assertEqual(done["status"], "COMPLETE", sim.saved["errors.json"])
        self.assertEqual((done["part"], done["sourceLibraries"], done["trackersFound"]), ("ERP", 0, 0))
        self.assertEqual([c for c in sim.calls if c[0] == builder.SOURCE], [])
        self.assertEqual(sim.files, {})
        self.assertIn("lists-1.json", sim.saved)
        self.assertEqual(len(sim.saved["probe-results.json"]), 2)

    def test_source_part_reads_only_the_named_libraries(self):
        libs = {lib["root"][:6]: lib["id"] for lib in builder.libraries()}
        sim = HealthSimulator(part="Source", libs=" 600000, 700000 ,").run()
        done = sim.saved["COMPLETE.json"]
        self.assertEqual(done["status"], "COMPLETE", sim.saved["errors.json"])
        self.assertEqual((done["part"], done["requestedLibraries"], done["sourceLibraries"]),
                         ("SOURCE", ["600000", "700000"], 2))
        read = {re.search(r"lists\(guid'([^']+)'\)", c[2])[1] for c in sim.calls
                if c[0] == builder.SOURCE and c[1] == "GET" and "lists(guid" in c[2]}
        self.assertEqual(read, {libs["600000"], libs["700000"]})
        self.assertEqual(len(sim.files), 2, "trackers of the named libraries are copied")
        erp_reads = [c for c in sim.calls if c[0] == builder.ERP_SITE and c[1] == "GET"]
        self.assertEqual(erp_reads, [], "Part SOURCE reads no ERP list, field, record or probe")
        self.assertNotIn("lists-1.json", sim.saved)
        self.assertEqual((sim.saved["probe-results.json"], sim.probe_items), ([], {}))

    def test_bad_inputs_stop_before_any_read_or_write(self):
        for part, libs, text in (("FULL", None, "is not ALL, ERP or SOURCE"),
                                 ("ERP", "600000", "applies only to Part ALL or SOURCE"),
                                 ("SOURCE", "600000,123456", "Unknown source library 123456"),
                                 (None, "60000", "Unknown source library 60000")):
            sim = HealthSimulator(part=part, libs=libs).run()
            self.assertIn("HEALTH STOP: ", " ".join(sim.failed))
            self.assertIn(text, " ".join(sim.failed))
            self.assertIn("Nothing was read or written", " ".join(sim.failed))
            self.assertEqual((sim.calls, sim.saved, sim.files), ([], {}, {}), (part, libs))

    def reserve_run(self):
        return HealthSimulator(part="SOURCE", budget_start=builder.BUDGET - 20).run()

    def lost_copies(self, trackers=1):
        lost = []
        for start in range(builder.BUDGET - 30, builder.BUDGET + 1):
            sim = HealthSimulator(part="SOURCE", budget_start=start, trackers=trackers).run()
            self.assertLessEqual(sim.saved["COMPLETE.json"]["connectorRequestsWithoutRetries"], builder.BUDGET)
            n = sum(e["resource"].startswith("tracker-") for e in sim.saved["errors.json"])
            if n:
                lost.append((start, n))
        return lost

    def test_tracker_reserve_keeps_every_found_tracker_copyable(self):
        sim = self.reserve_run()
        done, errors = sim.saved["COMPLETE.json"], sim.saved["errors.json"]
        found = sim.saved["trackers.json"]
        self.assertGreater(len(found), 1)
        self.assertEqual(len(sim.files), len(found), errors)
        self.assertFalse([e for e in errors if e["resource"].startswith("tracker")], errors)
        self.assertIn("REQUEST_BUDGET_REACHED", {e.get("reason") for e in errors})
        unread = sorted({lib["root"][:6] for lib in builder.libraries()
                         if any(e["resource"].startswith(f"source-{lib['id']}-") for e in errors)})
        self.assertTrue(unread)
        self.assertEqual(done["resumeLibraries"], ",".join(unread))
        self.assertEqual(self.lost_copies(), [], "one new tracker per page must always fit")
        self.assertTrue(all(n == 1 for _, n in self.lost_copies(trackers=2)),
                        "known limit: only the second new tracker on the final page read can miss its copy")

    def test_without_the_reserve_the_same_runs_lose_tracker_copies(self):
        no_slot = f"mul(2,min(length(variables('TrackerFiles')),{builder.TRACKER_LIMIT}))"
        for reserve in ("0", no_slot):
            with mock.patch.object(builder, "TRACKER_RESERVE", reserve):
                self.assertTrue(self.lost_copies(), "the reserve tests must fail without " + reserve)

    def test_resume_run_reads_exactly_the_unread_libraries(self):
        first = self.reserve_run().saved["COMPLETE.json"]["resumeLibraries"]
        sim = HealthSimulator(part="SOURCE", libs=first).run()
        done = sim.saved["COMPLETE.json"]
        self.assertEqual(done["status"], "COMPLETE", sim.saved["errors.json"])
        self.assertEqual(done["requestedLibraries"], first.split(","))
        self.assertEqual(done["resumeLibraries"], "")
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
                    operation = action["inputs"]["host"]["operationId"]
                    self.assertIn(operation, ("HttpRequest", "GetFileContentByPath"))
                    if operation == "HttpRequest":
                        self.assertEqual(params["parameters/method"], "GET")
            if action["type"] == "SetVariable":
                self.assertNotIn(f"variables('{action['inputs']['name']}')", json.dumps(action["inputs"]["value"]),
                                 "Power Automate rejects self-referencing SetVariable")
                self.assertNotEqual(action["inputs"]["value"], "")
        self.assertIn("variables('EmptyArray')", json.dumps(contract))
        self.assertNotRegex(json.dumps(contract), r"createArray\(\s*\)")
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
