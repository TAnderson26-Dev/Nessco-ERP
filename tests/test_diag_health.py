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
        self.assertEqual(lib["notIntakenSinceLibraryIntake"], 2, "f4 and the newer PO tracker")
        self.assertEqual(lib["intakeStartBasis"], "LIBRARY_FIRST_INTAKE")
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
            self.assertIn("| 600000 Projects | 5 | 3 | 1 | 2 | 2026-10-21T08:00 (LIBRARY_FIRST_INTAKE) | 2 | 0 | 0 |",
                          report)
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


TRACKER = "dddddddd-0000-4000-8000-000000000001"


def split_export(tmp: Path):
    """An ALL export stopped before the source library, and the Part SOURCE run that resumes it."""
    base = write_export(tmp / "base")
    for name in (f"source-{LIB}-list.json", f"source-{LIB}-items-1.json"):
        (base / name).unlink()
    errors = [{"resource": f"source-{LIB}-list", "code": "NOT_READ", "reason": "REQUEST_BUDGET_REACHED"},
              {"resource": f"source-{LIB}-items", "code": "NOT_READ", "reason": "REQUEST_BUDGET_REACHED"},
              {"resource": f"tracker-{TRACKER}", "code": "NOT_READ", "reason": "REQUEST_BUDGET_REACHED"}]
    (base / "errors.json").write_text(json.dumps(errors))
    (base / "COMPLETE.json").write_text(json.dumps({
        "schemaVersion": health.SCHEMA, "status": "COMPLETE_WITH_ERRORS", "errorCount": 3,
        "completedUtc": "2026-10-26T15:10:00Z", "connectorRequestsWithoutRetries": 120,
        "resumeLibraries": "600000"}))
    resume = write_export(tmp / "resume")
    for f in resume.iterdir():
        if not f.name.startswith(("source-", "START", "COMPLETE", "errors")):
            f.unlink()
    (resume / "START.json").write_text(json.dumps({
        "schemaVersion": health.SCHEMA, "runId": "ERP-Health-20261026T160000Z-resume", "version": "1.1.2",
        "startedUtc": "2026-10-26T16:00:00Z", "part": "SOURCE", "requestedLibraries": ["600000"]}))
    (resume / "COMPLETE.json").write_text(json.dumps({
        "schemaVersion": health.SCHEMA, "status": "COMPLETE", "errorCount": 0, "part": "SOURCE",
        "completedUtc": "2026-10-26T16:05:00Z", "connectorRequestsWithoutRetries": 9, "resumeLibraries": ""}))
    (resume / f"tracker-{TRACKER}.xlsx").write_bytes(b"not a workbook")
    return base, resume


class HealthMergeTests(unittest.TestCase):
    roots = {LIB: "600000 Projects"}

    def codes(self, result):
        return {f["code"]: f for f in result["findings"]}

    def test_base_alone_names_the_libraries_to_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, _ = split_export(Path(tmp))
            r = health.analyze_export(base, pipeline=PIPELINE, library_roots=self.roots)
        codes = self.codes(r)
        self.assertEqual(codes["RESUME_SOURCE_LIBRARIES"]["libraries"], ["600000"])
        self.assertIn("Part SOURCE and libraries '600000'", codes["RESUME_SOURCE_LIBRARIES"]["fact"])
        self.assertNotIn("600000 Projects", r["chain"].get("libraries") or {})
        self.assertEqual(r["export"]["part"], "ALL", "exports before v1.1.2 have no part and count as ALL")

    def test_resume_export_completes_the_base_export(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, resume = split_export(Path(tmp))
            r = health.analyze_export([resume, base], pipeline=PIPELINE, library_roots=self.roots)
            whole = health.analyze_export(write_export(Path(tmp) / "whole"), pipeline=PIPELINE,
                                          library_roots=self.roots)
        codes = self.codes(r)
        self.assertEqual(r["runId"], "ERP-Health-20261026T150000Z-run", "the ALL/ERP export is the base")
        self.assertEqual((r["export"]["status"], r["export"]["errors"], r["export"]["requests"]),
                         ("COMPLETE", 0, 129))
        self.assertEqual([p["part"] for p in r["export"]["parts"]], ["ALL", "SOURCE"])
        self.assertIn("EXPORT_MERGED", codes)
        self.assertNotIn("RESUME_SOURCE_LIBRARIES", codes)
        self.assertFalse([c for c in codes if c.startswith("EXPORT_NOT")], "tracker copied by the resume run")
        self.assertEqual(r["chain"]["libraries"], whole["chain"]["libraries"])
        self.assertEqual(r["fidelity"], whole["fidelity"])
        self.assertIn("Parts: ALL ERP-Health-20261026T150000Z-run; SOURCE ERP-Health-20261026T160000Z-resume "
                      "(libraries 600000)", health.render_markdown(r))

    def test_erp_part_export_names_every_library_to_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, _ = split_export(Path(tmp))
            start = json.loads((base / "START.json").read_text())
            (base / "START.json").write_text(json.dumps(dict(start, part="ERP")))
            (base / "errors.json").write_text("[]")
            r = health.analyze_export(base, pipeline=PIPELINE, library_roots=self.roots)
        codes = self.codes(r)
        self.assertIn("SOURCE_PART_NOT_READ", codes)
        self.assertEqual(codes["RESUME_SOURCE_LIBRARIES"]["libraries"], ["600000"])

    def test_resume_that_also_failed_keeps_the_library_unread(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, resume = split_export(Path(tmp))
            for f in resume.glob("source-*"):
                f.unlink()
            (resume / "errors.json").write_text(json.dumps([
                {"resource": f"source-{LIB}-items", "code": "READ_FAILED", "statusCode": 503}]))
            r = health.analyze_export([base, resume], pipeline=PIPELINE, library_roots=self.roots)
        codes = self.codes(r)
        self.assertEqual((r["export"]["status"], r["export"]["errors"]), ("COMPLETE_WITH_ERRORS", 1))
        self.assertIn("EXPORT_READ_FAILED", codes, "the latest attempt's error is reported")
        self.assertEqual(codes["RESUME_SOURCE_LIBRARIES"]["libraries"], ["600000"])

    def test_later_failed_read_does_not_replace_a_full_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = write_export(Path(tmp) / "base")
            _, resume = split_export(Path(tmp) / "x")
            for f in resume.glob("source-*"):
                f.unlink()
            (resume / "errors.json").write_text(json.dumps([
                {"resource": f"source-{LIB}-items", "code": "READ_FAILED", "statusCode": 503}]))
            r = health.analyze_export([base, resume], pipeline=PIPELINE, library_roots=self.roots)
        self.assertEqual(r["chain"]["libraries"]["600000 Projects"]["files"], 5)
        self.assertEqual(r["export"]["errors"], 0)

    def test_rejects_exports_that_cannot_be_merged(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, resume = split_export(Path(tmp))
            other = write_export(Path(tmp) / "other")
            for sources in ([resume], [base, other]):
                with self.assertRaises(ValueError):
                    health.analyze_export(sources, library_roots=self.roots)
            out = Path(tmp) / "out"
            run = subprocess.run([sys.executable, "-m", "tools.diag", "health", str(resume), "--out", str(out),
                                  "--pipeline", "none"], capture_output=True, text=True, cwd=ROOT, timeout=120)
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertIn("pass the ALL or ERP export", run.stderr)

    def test_cli_merges_and_names_the_output_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, resume = split_export(Path(tmp))
            run = subprocess.run([sys.executable, "-m", "tools.diag", "health", str(base), str(resume),
                                  "--pipeline", "none", "--verbose"], capture_output=True, text=True, cwd=ROOT,
                                 timeout=120)
            out = ROOT / "diagnostics" / "health" / "ERP-Health-20261026T150000Z-run-merged-2"
            try:
                self.assertIn("EXPORT_MERGED", run.stdout, run.stdout + run.stderr)
                self.assertTrue((out / "health-report.md").exists())
            finally:
                if out.exists():
                    for f in out.iterdir():
                        f.unlink()
                    out.rmdir()

    def test_simulated_budget_stop_and_resume_merge_to_a_full_read(self):
        from test_health_check import HealthSimulator
        import build_health_check_flow as builder
        first = HealthSimulator(budget_start=builder.BUDGET - 80).run()
        resume = first.saved["COMPLETE.json"]["resumeLibraries"]
        self.assertTrue(resume)
        second = HealthSimulator(part="SOURCE", libs=resume).run()
        roots = {lib["id"]: lib["root"] for lib in builder.libraries()}
        with tempfile.TemporaryDirectory() as tmp:
            folders = []
            for n, sim in enumerate((first, second)):
                root = Path(tmp) / str(n) / sim.saved["START.json"]["runId"]
                root.mkdir(parents=True)
                for name, value in sim.saved.items():
                    (root / name).write_text(json.dumps(value))
                folders.append(root)
            alone = health.analyze_export(folders[0], library_roots=roots)
            r = health.analyze_export(folders, library_roots=roots)
        self.assertEqual(self.codes(alone)["RESUME_SOURCE_LIBRARIES"]["libraries"], resume.split(","))
        self.assertEqual(r["export"]["status"], "COMPLETE")
        self.assertEqual(r["export"]["sourceLibraries"], len(roots))
        self.assertNotIn("RESUME_SOURCE_LIBRARIES", self.codes(r))


LIB2, LIB3 = "bbbbbbbb-0000-4000-8000-000000000002", "bbbbbbbb-0000-4000-8000-000000000003"
SRC2 = "/sites/SystemsIntegrationProjects/525000 Projects/525004 Y"
WINDOW_ROOTS = {LIB: "600000 Projects", LIB2: "525000 Projects", LIB3: "519000 Projects"}


def source_file(n, ref, modified, editor="Ed"):
    return {"Id": n, "FSObjType": 0, "UniqueId": f"eeeeeeee-0000-4000-8000-{n:012d}", "FileRef": ref,
            "Modified": modified, "Editor": {"Title": editor}}


class HealthIntakeWindowTests(unittest.TestCase):
    """ERR-0008: each library is measured from its own first Intake Log record, up to the export start."""

    def analyze(self, intake_rows=(), sources=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = write_export(Path(tmp))
            items = json.loads((root / f"{INTAKE}-items-1.json").read_text())
            items["value"] += list(intake_rows)
            (root / f"{INTAKE}-items-1.json").write_text(json.dumps(items))
            for lib_id, files in (sources or {}).items():
                (root / f"source-{lib_id}-list.json").write_text(json.dumps(
                    {"Id": lib_id, "Title": WINDOW_ROOTS[lib_id], "ItemCount": len(files)}))
                (root / f"source-{lib_id}-items-1.json").write_text(json.dumps({"value": files}))
            return health.analyze_export(tmp, pipeline=PIPELINE, library_roots=WINDOW_ROOTS)

    def findings(self, result, code, library):
        return [f for f in result["findings"] if f["code"] == code and f.get("library") == library]

    def test_library_window_starts_at_its_own_first_intake_and_ends_at_export_start(self):
        r = self.analyze(
            intake_rows=[{"Id": 9, "Title": "x", "SourceRecordKey": "SI_PROJECTS|525000_PROJECTS|77",
                          "Created": "2026-10-24T12:00:00Z"}],
            sources={LIB2: [source_file(1, SRC2 + "/a.dwg", "2026-10-22T10:00:00Z"),
                            source_file(2, SRC2 + "/b.dwg", "2026-10-25T10:00:00Z"),
                            source_file(3, SRC2 + "/c.dwg", "2026-10-26T15:30:00Z"),
                            source_file(4, SRC2 + "/d.dwg", "2026-10-01T10:00:00Z")]})
        lib = r["chain"]["libraries"]["525000 Projects"]
        self.assertEqual(r["chain"]["firstIntakeUtc"], "2026-10-21T08:00:00+00:00")
        self.assertEqual((lib["intakeStartUtc"], lib["intakeStartBasis"]),
                         ("2026-10-24T12:00:00+00:00", "LIBRARY_FIRST_INTAKE"))
        self.assertEqual((lib["notIntakenSinceLibraryIntake"], lib["notIntakenBeforeLibraryIntake"],
                          lib["modifiedAfterExportStart"]), (1, 1, 1))
        [missed] = self.findings(r, "SOURCE_NOT_INTAKEN", "525000 Projects")
        self.assertEqual((missed["severity"], missed["count"]), ("WARN", 1))
        self.assertEqual(missed["examples"][0]["FileRef"], SRC2 + "/b.dwg")
        self.assertIn("this library's first Intake Log record (2026-10-24 12:00 UTC)", missed["fact"])
        [before] = self.findings(r, "SOURCE_CHANGED_BEFORE_LIBRARY_INTAKE", "525000 Projects")
        self.assertEqual((before["severity"], before["count"]), ("INFO", 1))
        self.assertEqual(r["chain"]["libraries"]["600000 Projects"]["intakeStartUtc"],
                         "2026-10-21T08:00:00+00:00")

    def test_library_with_no_intake_rows_uses_the_site_start_and_says_so(self):
        r = self.analyze(sources={LIB3: [source_file(1, "/sites/SystemsIntegrationProjects/519000 Projects/"
                                                       "519001 Z/e.pdf", "2026-10-25T10:00:00Z")]})
        lib = r["chain"]["libraries"]["519000 Projects"]
        self.assertEqual((lib["intakeStartBasis"], lib["notIntakenSinceLibraryIntake"]), ("SITE_FIRST_INTAKE", 1))
        [missed] = self.findings(r, "SOURCE_NOT_INTAKEN", "519000 Projects")
        self.assertIn("no Intake Log row belongs to this library", missed["fact"])
        self.assertNotIn("SOURCE_CHANGED_BEFORE_LIBRARY_INTAKE", {f["code"] for f in r["findings"]})

    def test_library_token_is_read_from_record_key_path_or_title(self):
        self.assertEqual(health._row_library({"SourceRecordKey": "SI_PROJECTS|900000_PROJECTS_DUBAI|5"}), "900000")
        self.assertEqual(health._row_library({"SourcePath": "525000 Projects/525004 Y"}), "525000")
        self.assertEqual(health._row_library({"Title": "SI_PROJECTS|600000_PROJECTS|50810|v=1.0"}), "600000")
        self.assertIsNone(health._row_library({"SourcePath": "625004 - Bechtel/Docs", "Title": "f1"}))

    def test_bulk_change_is_flagged_from_fifty_files_in_one_minute(self):
        def burst(n):
            return self.analyze(
                intake_rows=[{"Id": 9, "SourcePath": "525000 Projects/525004 Y", "Created": "2026-10-21T09:00:00Z"}],
                sources={LIB2: [source_file(i, f"{SRC2}/f{i}.dwg", f"2026-10-25T10:00:{i % 60:02d}Z", "Bulk Bot")
                                for i in range(1, n + 1)]})
        r = burst(50)
        [bulk] = self.findings(r, "SOURCE_BULK_CHANGE_SUSPECTED", "525000 Projects")
        self.assertEqual((bulk["tag"], bulk["count"], bulk["minute"]), ("INFERRED", 50, "2026-10-25T10:00"))
        self.assertEqual(bulk["editors"][0], ("Bulk Bot", 50))
        [missed] = self.findings(r, "SOURCE_NOT_INTAKEN", "525000 Projects")
        self.assertEqual(missed["profile"]["byDay"], {"2026-10-25": 50})
        self.assertEqual(missed["profile"]["topFolders"], [("525004 Y", 50)])
        self.assertEqual(self.findings(burst(49), "SOURCE_BULK_CHANGE_SUSPECTED", "525000 Projects"), [])

    def test_merged_export_cuts_off_at_the_base_export_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            base, resume = split_export(Path(tmp))
            items = json.loads((resume / f"source-{LIB}-items-1.json").read_text())
            items["value"].append(source_file(7, SRC + "/late.pdf", "2026-10-26T15:30:00Z"))
            (resume / f"source-{LIB}-items-1.json").write_text(json.dumps(items))
            r = health.analyze_export([base, resume], library_roots={LIB: "600000 Projects"})
        lib = r["chain"]["libraries"]["600000 Projects"]
        self.assertEqual((lib["notIntakenSinceLibraryIntake"], lib["modifiedAfterExportStart"]), (2, 1))


if __name__ == "__main__":
    unittest.main()
