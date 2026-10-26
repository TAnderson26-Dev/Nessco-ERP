"""ERP Health Check offline analyzer: synthetic tenant export and flow-simulator round trip."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
from tools.diag import health

INTAKE, QUEUE, REQS, RUNS = ("aaaaaaaa-0000-4000-8000-00000000000%d" % i for i in range(1, 5))
LIB = "bbbbbbbb-0000-4000-8000-000000000001"
SRC = "/sites/SystemsIntegrationProjects/600000 Projects/625003 X"
FILES = {n: "cccccccc-0000-4000-8000-00000000000%d" % i for i, n in enumerate(("f1", "f2", "f3", "f4"), 1)}


def hexid(name):
    return FILES[name].replace("-", "")


def fields(*names):
    return {"value": [{"InternalName": n, "Title": n, "TypeAsString": "Text"} for n in names]}


def write_export(folder: Path, complete=True):
    root = folder / "ERP-Health-20261026T150000Z-run"
    root.mkdir(parents=True)

    def put(name, value):
        (root / name).write_text(json.dumps(value), encoding="utf-8")

    put("START.json", {"schemaVersion": health.SCHEMA, "runId": "ERP-Health-20261026T150000Z-run",
                       "version": "1.0.0", "startedUtc": "2026-10-26T15:00:00Z"})
    put("lists-1.json", {"value": [
        {"Id": INTAKE, "Title": "ERP Intake Log", "BaseTemplate": 100, "BaseType": 0, "Hidden": False,
         "ItemCount": 3, "LastItemUserModifiedDate": "2026-10-26T10:00:00Z"},
        {"Id": QUEUE, "Title": "ERP Processing Queue", "BaseTemplate": 100, "BaseType": 0, "Hidden": False,
         "ItemCount": 2},
        {"Id": REQS, "Title": "ERP Requisitions", "BaseTemplate": 100, "BaseType": 0, "Hidden": False,
         "ItemCount": 1},
        {"Id": RUNS, "Title": "ERP Import Runs", "BaseTemplate": 100, "BaseType": 0, "Hidden": False,
         "ItemCount": 1},
    ]})
    put(f"{INTAKE}-fields-1.json", fields("Title", "SourceUniqueId"))
    put(f"{QUEUE}-fields-1.json", fields("Title", "Status", "LastError", "SourceUniqueId"))
    put(f"{REQS}-fields-1.json", fields("Title", "ProjectNumber", "SourceDocumentURL"))
    put(f"{RUNS}-fields-1.json", fields("Title", "RunStatus"))
    put(f"{INTAKE}-items-1.json", {"value": [
        {"Id": i, "Title": n, "SourceUniqueId": hexid(n), "Created": f"2026-10-2{i}T08:00:00Z"}
        for i, n in enumerate(("f1", "f2", "f3"), 1)]})
    put(f"{QUEUE}-items-1.json", {"value": [
        {"Id": 1, "Title": "q2", "Status": "FAILED", "LastError": "Column 'ProjectNumer' does not exist",
         "SourceUniqueId": hexid("f2"), "Modified": "2026-10-26T09:00:00Z"},
        {"Id": 2, "Title": "q3", "Status": "PENDING", "SourceUniqueId": hexid("f3"),
         "Modified": "2026-10-22T09:00:00Z"}]})
    put(f"{REQS}-items-1.json", {"value": [
        {"Id": 1, "Title": "R1", "ProjectNumber": "",
         "SourceDocumentURL": {"Url": "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/"
                                      "600000%20Projects/625003%20X/f1.pdf", "Description": "f1"}}]})
    put(f"{RUNS}-items-1.json", {"value": [
        {"Id": 1, "Title": "run", "RunStatus": "SUCCEEDED", "Created": "2026-10-25T11:00:00Z"}]})
    put(f"source-{LIB}-list.json", {"Id": LIB, "Title": "600000 Projects", "ItemCount": 6})
    put(f"source-{LIB}-items-1.json", {"value": [
        {"Id": 1, "FSObjType": 1, "FileRef": SRC},
        {"Id": 2, "FSObjType": 0, "UniqueId": FILES["f1"], "FileRef": SRC + "/f1.pdf", "Modified": "2026-10-20T00:00:00Z"},
        {"Id": 3, "FSObjType": 0, "UniqueId": FILES["f2"], "FileRef": SRC + "/f2.pdf", "Modified": "2026-10-20T00:00:00Z"},
        {"Id": 4, "FSObjType": 0, "UniqueId": FILES["f3"], "FileRef": SRC + "/f3.pdf", "Modified": "2026-10-20T00:00:00Z"},
        {"Id": 5, "FSObjType": 0, "UniqueId": FILES["f4"], "FileRef": SRC + "/f4.pdf",
         "Modified": "2026-10-25T00:00:00Z", "Editor": {"Title": "Alex"}},
        {"Id": 6, "FSObjType": 0, "UniqueId": "dddddddd-0000-4000-8000-000000000001",
         "FileRef": SRC + "/Procurement/PO Tracker/PO Tracker 26-10-26.xlsx", "FileLeafRef": "PO Tracker 26-10-26.xlsx",
         "Modified": "2026-10-26T07:00:00Z", "Editor": {"Title": "Buyer"}},
    ]})
    put("probe-results.json", [
        {"list": "ERP Intake Log", "steps": [
            {"step": s, "status": "Succeeded", **({"title": "DIAG-PROBE-x"} if s == "read" else {})}
            for s in ("create", "read", "update", "recycle")]},
        {"list": "ERP Requisitions", "steps": [
            {"step": "create", "status": "Failed", "statusCode": 400, "detail": "List validation failed"}]},
    ])
    put("errors.json", [])
    put("site-currentuser-1.json", {"Title": "Owner", "IsSiteAdmin": True})
    if complete:
        put("COMPLETE.json", {"schemaVersion": health.SCHEMA, "status": "COMPLETE", "errorCount": 0,
                              "completedUtc": "2026-10-26T15:10:00Z", "connectorRequestsWithoutRetries": 120})
    return root


PIPELINE = {"lists": {
    "HoustonOperationsERP:ERP Requisitions": {
        "site": "HoustonOperationsERP", "title": "ERP Requisitions", "id": None,
        "fieldsWritten": {"ProjectNumber": ["INTAKE-600000"], "ProjectNumer": ["INTAKE-600000"]},
        "writers": {"INTAKE-600000": ["x"]}, "readers": {}},
    "HoustonOperationsERP:ERP Invoices": {
        "site": "HoustonOperationsERP", "title": "ERP Invoices", "id": None,
        "fieldsWritten": {"InvoiceNumber": ["INTAKE-518000"]}, "writers": {"INTAKE-518000": ["y"]}, "readers": {}},
    "HoustonOperationsERP:<dynamic>": {"site": "HoustonOperationsERP", "title": "<dynamic X>", "fieldsWritten": {}},
}}


class HealthAnalyzerTests(unittest.TestCase):
    def analyze(self, **kw):
        with tempfile.TemporaryDirectory() as tmp:
            write_export(Path(tmp), **kw)
            return health.analyze_export(tmp, pipeline=PIPELINE, library_roots={LIB: "600000 Projects"})

    def codes(self, result):
        return {f["code"]: f for f in result["findings"]}

    def test_chain_status_fill_schema_probe_and_tracker_findings(self):
        r = self.analyze()
        codes = self.codes(r)
        self.assertEqual(r["export"]["status"], "COMPLETE")
        stalled = codes["STALLED_BEFORE_TARGET_LISTS"]
        self.assertEqual(stalled["count"], 2)
        self.assertEqual(stalled["library"], "600000 Projects")
        queue_states = [ex.get("ERP Processing Queue") for ex in stalled["examples"]]
        self.assertIn({"Status": "FAILED", "LastError": "Column 'ProjectNumer' does not exist"}, queue_states)
        lib = r["chain"]["libraries"]["600000 Projects"]
        self.assertEqual((lib["files"], lib["referenced"], lib["reachedTargetList"]), (5, 3, 1))
        self.assertEqual(lib["notIntakenSinceFirstIntake"], 2, "f4 and the newer PO tracker")
        self.assertEqual(r["chain"]["filesReachingList"]["ERP Requisitions"], 1)
        self.assertIn("SOURCE_NOT_INTAKEN", codes)
        failed = codes["STATUS_FAILED_VALUE"]
        self.assertEqual(failed["topErrors"][0][0], "Column 'ProjectNumer' does not exist")
        self.assertEqual(codes["STATUS_STUCK"]["count"], 1)
        self.assertEqual(codes["FIELD_NEVER_FILLED"]["field"], "ProjectNumber")
        self.assertEqual(codes["FIELD_WRITTEN_NOT_IN_LIVE_SCHEMA"]["field"], "ProjectNumer")
        self.assertEqual(codes["FLOW_LIST_MISSING_LIVE"]["list"], "ERP Invoices")
        self.assertEqual(codes["PROBE_CREATE_FAILED"]["detail"], "List validation failed")
        self.assertIn("TRACKER_NEWER_THAN_IMPORT", codes)
        self.assertEqual(r["fillRates"]["ERP Requisitions"]["ProjectNumber"], 0)
        self.assertEqual(r["statuses"]["ERP Processing Queue"]["Status"], {"FAILED": 1, "PENDING": 1})
        self.assertEqual(r["findings"][0]["severity"], "DEFECT")

    def test_fidelity_against_project_roots(self):
        projects, docs = "aaaaaaaa-0000-4000-8000-000000000005", "aaaaaaaa-0000-4000-8000-000000000006"
        url = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects/600000%20Projects/625003%20X/"
        with tempfile.TemporaryDirectory() as tmp:
            root = write_export(Path(tmp))

            def edit(name, change):
                doc = json.loads((root / name).read_text())
                change(doc)
                (root / name).write_text(json.dumps(doc))

            edit("lists-1.json", lambda d: d["value"].extend([
                {"Id": projects, "Title": "ERP Projects", "BaseTemplate": 100, "BaseType": 0, "Hidden": False},
                {"Id": docs, "Title": "ERP Source Documents", "BaseTemplate": 100, "BaseType": 0, "Hidden": False}]))
            edit(f"source-{LIB}-items-1.json", lambda d: d["value"].append(
                {"Id": 7, "FSObjType": 1, "FileRef": "/sites/SystemsIntegrationProjects/600000 Projects/625004 Y"}))
            (root / f"{projects}-items-1.json").write_text(json.dumps({"value": [
                {"Id": 1, "Title": "X", "ProjectNumber": "625003"},
                {"Id": 2, "Title": "Old", "ProjectNumber": "699999"}]}))
            (root / f"{docs}-items-1.json").write_text(json.dumps({"value": [
                {"Id": 1, "ProjectNumber": "625003", "SourceDocumentURL": {"Url": url + "f1.pdf"},
                 "SourceModified": "2026-10-20T00:00:00Z"},
                {"Id": 2, "ProjectNumber": "625099", "SourceUniqueId": hexid("f2"),
                 "SourceModified": "2026-10-19T00:00:00Z"},
                {"Id": 3, "ProjectId": 1, "SourceUniqueId": hexid("f3"), "FileName": "renamed.pdf"},
                {"Id": 4, "ProjectNumber": "625003", "SourceName": "gone.pdf",
                 "SourcePath": "/sites/SystemsIntegrationProjects/600000 Projects/625003 X"}]}))
            r = health.analyze_export(tmp, pipeline=PIPELINE, library_roots={LIB: "600000 Projects"})
            report = health.render_markdown(r)
        codes = self.codes(r)
        self.assertEqual(codes["PROJECT_MISMATCH"]["severity"], "DEFECT")
        self.assertEqual(codes["PROJECT_MISMATCH"]["examples"][0]["erp"], "625099")
        self.assertEqual(codes["STALE_RECORD"]["count"], 1)
        self.assertEqual(codes["FILE_NAME_MISMATCH"]["examples"][0]["erp"], "renamed.pdf")
        self.assertEqual(codes["ORPHAN_RECORD"]["count"], 1)
        self.assertIn("625004", codes["PROJECT_FOLDER_NOT_IN_ERP"]["fact"])
        self.assertIn("699999", codes["ERP_PROJECT_NOT_IN_ROOTS"]["fact"])
        stats = r["fidelity"]["lists"]["ERP Source Documents"]
        self.assertEqual((stats["projectChecked"], stats["projectMatch"], stats["projectMismatch"]), (3, 2, 1))
        self.assertIn("Accuracy against the project roots", report)

    def test_missing_complete_is_a_defect(self):
        codes = self.codes(self.analyze(complete=False))
        self.assertEqual(codes["EXPORT_NOT_COMPLETE"]["severity"], "DEFECT")

    def test_rejects_other_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "START.json").write_text(json.dumps({"schemaVersion": "ERP-SITE-INVENTORY-1"}))
            with self.assertRaises(ValueError):
                health.load_export(tmp)

    def test_cli_on_downloaded_zip_writes_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_export(Path(tmp) / "src")
            archive = Path(tmp) / "download.zip"
            with zipfile.ZipFile(archive, "w") as zf:
                for f in root.iterdir():
                    zf.write(f, f"{root.name}/{f.name}")
            out = Path(tmp) / "out"
            run = subprocess.run([sys.executable, "-m", "tools.diag", "health", str(archive), "--out", str(out),
                                  "--pipeline", "none"], capture_output=True, text=True, cwd=ROOT, timeout=120)
            self.assertEqual(run.returncode, 2, run.stdout + run.stderr)
            self.assertIn("PROBE_CREATE_FAILED", run.stdout)
            report = (out / "health-report.md").read_text()
            self.assertIn("| 600000 Projects | 5 | 3 | 1 | 2 | 2 |", report)
            self.assertEqual(json.loads((out / "summary.json").read_text())["runId"],
                             "ERP-Health-20261026T150000Z-run")

    def test_flow_simulator_output_is_readable(self):
        from test_health_check import HealthSimulator
        sim = HealthSimulator(denied_lists=("locked",)).run()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / sim.saved["START.json"]["runId"]
            root.mkdir()
            for name, value in sim.saved.items():
                (root / name).write_text(json.dumps(value))
            r = health.analyze_export(tmp)
        self.assertEqual(r["export"]["status"], "COMPLETE")
        self.assertEqual(r["export"]["listsWithRecords"], 3)
        self.assertEqual({p["list"]: p["create"] for p in r["probes"]},
                         {"ERP Intake Log": "Succeeded", "ERP Locked": "Failed"})
        self.assertIn("PROBE_CREATE_FAILED", self.codes(r))


if __name__ == "__main__":
    unittest.main()
