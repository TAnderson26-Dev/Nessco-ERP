"""Connected PDF automation: generated flows -> local worker -> results importer."""

import contextlib
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid
import zipfile

import pymupdf

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/harness"))
import po_automation_worker as worker
import build_po_automation as builder
from po_automation_simulator import PdfSimulator


def ticks(stamp):
    delta = datetime.fromisoformat(stamp.replace("Z", "+00:00")) - datetime(1, 1, 1, tzinfo=timezone.utc)
    return str((delta.days * 86400 + delta.seconds) * 10_000_000 + delta.microseconds * 10)


def store():
    return {"lists": {}, "fields": {}, "files": {},
            "folders": {"/sites/HoustonOperationsERP/ERP Staging"},
            "now": "2026-10-19T18:30:00Z", "calls": [], "libraries": [], "sources": {}}


def add_source(data, library="525000 Projects", project="525004A", index=1, content=None):
    existing = next((row for row in data["libraries"] if
                     row["RootFolder"]["ServerRelativeUrl"].endswith("/" + library)), None)
    if existing is None:
        identity = str(uuid.uuid4())
        existing = {"Id": identity, "Title": library, "RootFolder": {
            "ServerRelativeUrl": "/sites/SystemsIntegrationProjects/" + library}}
        data["libraries"].append(existing)
        data["sources"][identity] = []
    name = f"PO{405002317 + index} example.pdf"
    path = existing["RootFolder"]["ServerRelativeUrl"] + f"/{project} - Example/Procurement/{name}"
    row = {"Id": index, "UniqueId": str(uuid.uuid4()), "FSObjType": 0,
           "Modified": "2026-10-19T17:00:00Z", "FileLeafRef": name, "FileRef": path}
    if content is None:
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((50, 60), "PURCHASE ORDER 405002318 USD " + "Example text " * 8)
            page.insert_text((50, 100), "PROJECT NO: " + project)
            content = document.tobytes()
    row["File"] = {"Length": str(len(content))}
    data["sources"][existing["Id"]].append(row)
    data["files"][path] = content
    return row


def execute(definition, data):
    sim = PdfSimulator(definition, data).run()
    if sim.failed or sim.terminated:
        raise AssertionError(f"Flow failed: {sim.failed}; {sim.terminated}")
    return sim


def tracker_definition(actions=None):
    original = builder.definition(actions or {"Tracker_Ran": builder.compose("preserved tracker branch")}, 60)
    original["triggers"]["Recurrence"]["recurrence"] = {
        "frequency": "Day", "interval": 1, "timeZone": "Central Standard Time",
        "schedule": {"hours": ["6"], "minutes": [0]}}
    return original


def run_worker(data, root, state):
    for path, content in list(data["files"].items()):
        if path.startswith(builder.SERVER + "/Jobs/"):
            local = root / path.split("/ERP Staging/", 1)[1]
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(content)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        result = worker.run(root, state)
    for path in (root / "PO Automation/Jobs").glob("*/*.json"):
        data["files"]["/sites/HoustonOperationsERP/ERP Staging/" +
                      path.relative_to(root).as_posix()] = path.read_bytes()
    return result


def levels(actions):
    yield actions
    for action in actions.values():
        if "actions" in action:
            yield from levels(action["actions"])
        if "else" in action:
            yield from levels(action["else"]["actions"])


class PdfAutomationTests(unittest.TestCase):
    def test_corrupt_committed_result_does_not_starve_other_worker_jobs(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "Houston Operations ERP - ERP Staging"
            corrupt = staging / "PO Automation/Jobs" / (
                "00000000-0000-0000-0000-000000000000-" + ticks("2026-10-19T17:00:00Z"))
            corrupt.mkdir(parents=True)
            result = corrupt / "result.json"
            result.write_bytes(b"{")
            self.assertEqual(run_worker(data, staging, Path(tmp) / "state"), 1)
            self.assertEqual(result.read_bytes(), b"{")
            job = data["lists"][builder.QUEUE][0]
            self.assertIn(job["JobFolder"] + "/result.json", data["files"])

    def test_invalid_job_state_is_reported_without_blocking_later_jobs(self):
        data = store()
        add_source(data, index=1)
        add_source(data, index=2)
        execute(builder.intake_definition(), data)
        jobs = sorted(data["lists"][builder.QUEUE], key=lambda row: row["Title"])
        self.assertEqual(len(jobs), 2)
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "Houston Operations ERP - ERP Staging"
            staging.mkdir()
            state = Path(tmp) / "state"
            state.mkdir()
            bad_state = state / (jobs[0]["Title"] + ".json")
            bad_state.write_text('{"attempts":"invalid"}')
            self.assertEqual(run_worker(data, staging, state), 1)
            self.assertEqual(bad_state.read_text(), '{"attempts":"invalid"}')
            self.assertNotIn(jobs[0]["JobFolder"] + "/result.json", data["files"])
            self.assertIn(jobs[1]["JobFolder"] + "/result.json", data["files"])

    def test_results_cursor_passes_stalled_jobs_and_revisits_them(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        job = data["lists"][builder.QUEUE][0]
        for i in range(2, 5):
            data["lists"][builder.QUEUE].append({**job, "Id": i, "Title": job["Title"] + str(i)})
        first = execute(builder.results_definition(), data)
        second = execute(builder.results_definition(), data)
        third = execute(builder.results_definition(), data)
        self.assertEqual([r["Id"] for r in first.results["List_Queued_Jobs"]["body"]["value"]], [1, 2, 3])
        self.assertEqual([r["Id"] for r in second.results["List_Queued_Jobs"]["body"]["value"]], [4])
        self.assertEqual([r["Id"] for r in third.results["List_Queued_Jobs"]["body"]["value"]], [1, 2, 3])

    def test_all_project_libraries_suffixes_and_rotation(self):
        data = store()
        projects = ["525004A", "525004B", "524000X", "526008", "625003", "NES-AMS0001"]
        for index, project in enumerate(projects):
            add_source(data, f"{518000 + index * 1000} Projects", project)
        add_source(data, "Administration", "999999")
        seen = set()
        for _ in range(len(projects)):
            execute(builder.merge_definition(tracker_definition(), builder.intake_definition()), data)
            seen.update(row["ProjectNumber"] for row in data["lists"][builder.QUEUE])
        self.assertEqual(seen, set(projects))
        self.assertNotIn("999999", seen)
        self.assertEqual(len(data["lists"][builder.QUEUE]), len(projects))
        # Default page ranges and fair library rotation need only a few requests per library.
        for site, method, _ in data["calls"]:
            if site == builder.SOURCE_SITE:
                self.assertEqual(method, "GET")

    def test_connected_real_tiber_extraction_import_and_replay(self):
        data = store()
        expected = [("405002318", 29, "66562.37"), ("405002326", 14, "100709.15")]
        for index, (po, _, _) in enumerate(expected, 1):
            paths = list((ROOT / "samples").glob(f"PO{po}*.pdf"))
            if not paths:
                self.skipTest("Private Tiber PDFs not present.")
            row = add_source(data, "526000 Projects", "526008", index, paths[0].read_bytes())
            old_path = row["FileRef"]
            row["FileLeafRef"] = paths[0].name
            row["FileRef"] = old_path.rsplit("/", 1)[0] + "/" + paths[0].name
            data["files"][row["FileRef"]] = data["files"].pop(old_path)
        before = {p: hashlib.sha256(v).hexdigest() for p, v in data["files"].items()}
        execute(builder.merge_definition(tracker_definition(), builder.intake_definition()), data)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Houston Operations ERP - ERP Staging"
            root.mkdir()
            self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 0)
            with patch.object(worker.reader, "review_pdf", wraps=worker.reader.review_pdf) as read:
                self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 0)
                read.assert_not_called()
            execute(builder.results_definition(), data)
            self.assertEqual(len(data["lists"][builder.REVIEWS]), 2)
            self.assertEqual(len(data["lists"][builder.LINES]), 43)
            for review in data["lists"][builder.REVIEWS]:
                metadata = json.loads(review["EvidenceJson"])
                count, total = next((count, total) for po, count, total in expected
                                    if metadata["poCandidates"] == [po])
                self.assertEqual(metadata["lineSum"], total)
                self.assertEqual(metadata["lineCount"], count)
                self.assertFalse(metadata["publishable"])
                self.assertEqual(review[builder.HASH_FIELD], metadata["sha256"])
            # Retry after a partial import: keep human review decisions and never duplicate.
            data["lists"][builder.REVIEWS][0]["ReviewState"] = "HUMAN_REVIEWED"
            data["lists"][builder.LINES][0]["ReviewState"] = "HUMAN_REVIEWED"
            data["lists"][builder.LINES].pop()
            for queued in data["lists"][builder.QUEUE]:
                queued["JobState"] = "Queued"
            execute(builder.results_definition(), data)
            execute(builder.intake_definition(), data)
            self.assertEqual(len(data["lists"][builder.LINES]), 43)
            self.assertEqual(len(data["lists"][builder.QUEUE]), 2)
            self.assertEqual(data["lists"][builder.REVIEWS][0]["ReviewState"], "HUMAN_REVIEWED")
            self.assertEqual(data["lists"][builder.LINES][0]["ReviewState"], "HUMAN_REVIEWED")
        for path, digest in before.items():
            self.assertEqual(hashlib.sha256(data["files"][path]).hexdigest(), digest)
        self.assertNotIn("ERP PO Lines", data["lists"])

    def test_changed_source_stops_before_manifest_and_cursor_commit(self):
        data = store()
        add_source(data)
        data["change_during_read"] = True
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertFalse(any(path.endswith("/manifest.json") for path in data["files"]))
        self.assertEqual(data["lists"][builder.QUEUE][0]["JobState"], "Staging")
        self.assertFalse(any(row["Title"] in {library["Id"] for library in data["libraries"]}
                             for row in data["lists"][builder.CONTROL]))
        data["change_during_read"] = False
        execute(builder.intake_definition(), data)
        self.assertEqual(len(data["lists"][builder.QUEUE]), 1)
        self.assertEqual(data["lists"][builder.QUEUE][0]["JobState"], "Queued")

    def test_expanded_file_length_controls_limits_queue_and_manifest(self):
        for size, expected_state in ((0, "Rejected"), (1, "Queued"),
                                     (10485760, "Queued"), (10485761, "Rejected")):
            with self.subTest(size=size):
                data = store()
                source = add_source(data)
                source["File"]["Length"] = str(size)
                data["files"][source["FileRef"]] = b"x" * size
                execute(builder.intake_definition(), data)
                row = data["lists"][builder.QUEUE][0]
                self.assertEqual(row["SourceBytes"], size)
                self.assertEqual(row["JobState"], expected_state)
                path = row["JobFolder"] + "/manifest.json"
                if expected_state == "Queued":
                    self.assertEqual(json.loads(data["files"][path])["sourceBytes"], size)
                else:
                    self.assertNotIn(path, data["files"])
                self.assertNotIn("File_x0020_Size", json.dumps(builder.intake_definition()))

    def test_live_distinct_file_and_item_timestamps_stage_successfully(self):
        data = store()
        source = add_source(data)
        source["Modified"] = "2025-04-18T12:35:56Z"
        source["File"].update(Length="104959", TimeLastModified="2025-06-17T11:15:08Z")
        data["files"][source["FileRef"]] = b"x" * 104959
        execute(builder.intake_definition(), data)
        row = data["lists"][builder.QUEUE][0]
        self.assertEqual(row["JobState"], "Queued")
        manifest = json.loads(data["files"][row["JobFolder"] + "/manifest.json"])
        self.assertEqual(manifest["sourceModified"], source["Modified"])
        self.assertEqual(manifest["sourceBytes"], 104959)

    def test_source_version_guards_compare_matching_properties(self):
        for phase, overrides in (
            ("before", {"Modified": "2026-10-19T17:01:00Z"}),
            ("before", {"File": {"Length": "999", "TimeLastModified": "2026-10-19T17:00:00Z"}}),
            ("after", {"Modified": "2026-10-19T17:01:00Z"}),
            ("after", {"File": {"Length": "999", "TimeLastModified": "2026-10-19T17:01:00Z"}}),
            ("after", {"File": {"Length": "999", "TimeLastModified": "2026-10-19T17:00:00Z"}}),
            ("after", {"UniqueId": str(uuid.uuid4())}),
        ):
            with self.subTest(phase=phase, overrides=overrides):
                data = store()
                add_source(data)
                data[f"source_{phase}_overrides"] = overrides
                sim = PdfSimulator(builder.intake_definition(), data).run()
                self.assertTrue(sim.failed)
                self.assertFalse(any(path.endswith("/manifest.json") for path in data["files"]))
                self.assertEqual(data["lists"][builder.QUEUE][0]["JobState"], "Staging")
                self.assertFalse(any(row["Title"] == data["libraries"][0]["Id"]
                                     for row in data["lists"][builder.CONTROL]))

    def test_live_expanded_item_timestamp_offset_uses_same_collection_endpoint(self):
        data = store()
        source = add_source(data)
        source["Modified"] = "2023-05-15T13:38:45Z"
        source["expandedModified"] = "2023-05-15T16:38:45Z"
        source["File"].update(Length="2736857", TimeLastModified="2023-05-15T13:38:45Z")
        data["files"][source["FileRef"]] = b"x" * 2736857
        execute(builder.intake_definition(), data)
        row = data["lists"][builder.QUEUE][0]
        self.assertEqual(row["JobState"], "Queued")
        manifest = json.loads(data["files"][row["JobFolder"] + "/manifest.json"])
        self.assertEqual(manifest["sourceModified"], source["Modified"])
        reads = [url for site, _, url in data["calls"]
                 if site == builder.SOURCE_SITE and "Id eq " in url]
        self.assertEqual(len(reads), 2)
        self.assertEqual(reads[0], reads[1])
        self.assertIn("File/TimeLastModified", reads[0])
        self.assertNotIn("GetFileById", json.dumps(builder.intake_definition()))

    def test_binary_upload_preserves_every_byte_and_retry_updates_existing_file(self):
        data = store()
        content = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n" + bytes(range(256)) * 4
        add_source(data, content=content)
        execute(builder.intake_definition(), data)
        queued = data["lists"][builder.QUEUE][0]
        path = queued["JobFolder"] + "/input.pdf"
        self.assertEqual(data["files"][path], content)
        data["files"][path] = b"damaged earlier copy"
        queued["JobState"] = "Staging"
        execute(builder.intake_definition(), data)
        self.assertEqual(data["files"][path], content)
        self.assertEqual(queued["JobState"], "Queued")
        self.assertEqual(len(data["lists"][builder.QUEUE]), 1)

    def test_bad_upload_stops_before_manifest_queue_and_cursor_commit(self):
        data = store()
        add_source(data)
        data["corrupt_upload"] = True
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertFalse(any(path.endswith("/manifest.json") for path in data["files"]))
        self.assertEqual(data["lists"][builder.QUEUE][0]["JobState"], "Staging")
        self.assertFalse(any(row["Title"] == data["libraries"][0]["Id"]
                             for row in data["lists"][builder.CONTROL]))
        data["corrupt_upload"] = False
        execute(builder.intake_definition(), data)
        self.assertEqual(data["lists"][builder.QUEUE][0]["JobState"], "Queued")

    def test_http_string_upload_reproduces_live_utf8_corruption(self):
        data = store()
        content = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n" + bytes(range(256))
        add_source(data, content=content)
        flow = builder.intake_definition()
        for actions in levels(flow["actions"]):
            if "Write_Input" in actions:
                actions["Write_Input"] = builder.sp_http(builder.ERP_SITE, "POST",
                    "_api/web/GetFolderByServerRelativeUrl("
                    f"'@{{concat('{builder.SERVER}/Jobs/',outputs('Job_Id'))}}')/"
                    "Files/add(url='input.pdf',overwrite=true)",
                    body="@body('Read_Source_Content')", after=("Find_Input",))
        sim = PdfSimulator(flow, data).run()
        self.assertTrue(sim.failed)
        path = data["lists"][builder.QUEUE][0]["JobFolder"] + "/input.pdf"
        self.assertEqual(data["files"][path],
                         content.decode("utf-8", errors="replace").encode("utf-8"))
        self.assertIn(b"\xef\xbf\xbd", data["files"][path])
        self.assertFalse(any(path.endswith("/manifest.json") for path in data["files"]))

    def test_missing_file_length_fails_without_queue_or_manifest(self):
        data = store()
        source = add_source(data)
        source["File"] = {}
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE], [])
        self.assertFalse(any(path.endswith("/manifest.json") for path in data["files"]))

    def test_new_revision_is_a_separate_job(self):
        data = store()
        source = add_source(data)
        execute(builder.intake_definition(), data)
        source["Modified"] = "2026-10-19T17:01:00Z"
        execute(builder.intake_definition(), data)
        rows = data["lists"][builder.QUEUE]
        self.assertEqual(len(rows), 2)
        self.assertNotEqual(rows[0]["Title"], rows[1]["Title"])

    def test_worker_waits_for_late_sync_before_processing(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        row = data["lists"][builder.QUEUE][0]
        source_key = row["JobFolder"] + "/input.pdf"
        complete = data["files"][source_key]
        data["files"][source_key] = complete[:32]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Houston Operations ERP - ERP Staging"
            root.mkdir()
            local = root / row["JobFolder"].split("/ERP Staging/", 1)[1] / "input.pdf"
            with patch.object(worker.time, "sleep", side_effect=lambda _: local.write_bytes(complete)):
                self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 0)
            result = json.loads(data["files"][row["JobFolder"] + "/result.json"])
            self.assertEqual(result["outcome"], "NEEDS_REVIEW")

    def test_worker_sync_timeout_fails_visibly_and_does_not_block_other_jobs(self):
        data = store()
        for index in range(1, 4):
            add_source(data, index=index)
        execute(builder.intake_definition(), data)
        row = data["lists"][builder.QUEUE][0]
        data["files"][row["JobFolder"] + "/input.pdf"] = b"not fully synced"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Houston Operations ERP - ERP Staging"
            root.mkdir()
            with patch.object(worker, "SYNC_WAIT_SECONDS", 0.01), \
                    patch.object(worker, "SYNC_POLL_INTERVAL", 0.002):
                for _ in range(3):
                    self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 1)
            failed = json.loads(data["files"][row["JobFolder"] + "/result.json"])
            self.assertEqual(failed["outcome"], "WORKER_FAILED")
            self.assertIn("byte count", failed["message"])
            result = PdfSimulator(builder.results_definition(), data).run()
            self.assertEqual(result.terminated["runStatus"], "Failed")
            self.assertEqual(row["JobState"], "WorkerFailed")
            self.assertTrue(any(q["JobState"] == "Imported" for q in data["lists"][builder.QUEUE]))

    def test_malformed_result_is_rejected_before_review_writes(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        row = data["lists"][builder.QUEUE][0]
        data["files"][row["JobFolder"] + "/result.json"] = json.dumps({
            "schemaVersion": worker.PROTOCOL, "jobId": row["Title"],
            "outcome": "NEEDS_REVIEW", "message": "Missing required evidence fields",
        }).encode()
        sim = PdfSimulator(builder.results_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.REVIEWS], [])
        self.assertEqual(row["JobState"], "Queued")

    def test_parse_json_schema_avoids_cloud_unsupported_pattern_keywords(self):
        def check(node):
            if isinstance(node, dict):
                self.assertFalse({"pattern", "patternProperties"} & node.keys())
                for value in node.values():
                    check(value)
            elif isinstance(node, list):
                for value in node:
                    check(value)
        check(builder.result_schema())

    def test_hash_format_is_enforced_without_parse_json_pattern(self):
        for digest in ("a" * 64, "0123456789abcdef" * 4, "g" * 64,
                       "A" * 64, "a" * 63, "a" * 65, "a" * 63 + "\n"):
            with self.subTest(digest=repr(digest)):
                data = store()
                add_source(data)
                execute(builder.intake_definition(), data)
                with tempfile.TemporaryDirectory() as tmp:
                    root = Path(tmp) / "Houston Operations ERP - ERP Staging"
                    root.mkdir()
                    self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 0)
                row = data["lists"][builder.QUEUE][0]
                path = row["JobFolder"] + "/result.json"
                payload = json.loads(data["files"][path])
                payload["sha256"] = digest
                data["files"][path] = json.dumps(payload).encode()
                sim = PdfSimulator(builder.results_definition(), data).run()
                valid = len(digest) == 64 and all(c in "0123456789abcdef" for c in digest)
                if valid:
                    self.assertFalse(sim.failed)
                    self.assertEqual(row["JobState"], "Imported")
                    self.assertEqual(data["lists"][builder.REVIEWS][0][builder.HASH_FIELD], digest)
                else:
                    self.assertTrue(sim.failed)
                    self.assertEqual(data["lists"][builder.REVIEWS], [])
                    self.assertEqual(data["lists"][builder.LINES], [])
                    self.assertEqual(row["JobState"], "Queued")

    def test_schema_mismatch_fails_without_source_or_po_writes(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        next(f for f in data["fields"][builder.LINES] if f["InternalName"] == "LineTotal")["TypeAsString"] = "Number"
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertEqual(sim.terminated["runError"]["code"], "PDF_SCHEMA_MISMATCH")
        self.assertIn(builder.LINES, sim.terminated["runError"]["message"])
        self.assertIn("LineTotal|Text|0|0|0|0", sim.terminated["runError"]["message"])
        self.assertEqual(sim.variables["StagedCount"] if "StagedCount" in sim.variables else 0, 0)

    def test_schema_errors_report_all_lists_without_bypassing_checks(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        for title in (builder.REVIEWS, builder.LINES):
            next(f for f in data["fields"][title] if f["InternalName"] == "ProjectNumber")["Required"] = True
        previous_calls = len(data["calls"])
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertEqual(sim.terminated["runError"]["code"], "PDF_SCHEMA_MISMATCH")
        errors = sim.variables["SchemaErrors"]
        self.assertEqual([error["list"] for error in errors], [builder.REVIEWS, builder.LINES])
        for error in errors:
            self.assertIn("ProjectNumber|Text|0|0|0|0", error["missingSignatures"])
            self.assertEqual(error["unexpectedRequiredFields"][0]["InternalName"], "ProjectNumber")
        self.assertFalse(any(site == builder.SOURCE_SITE for site, _, _ in data["calls"][previous_calls:]))

    def test_live_encoded_hash_field_is_reused_and_still_type_checked(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        fields = data["fields"][builder.REVIEWS]
        self.assertEqual(sum(f["InternalName"] == "_x0053_ha256" for f in fields), 1)
        self.assertFalse(any(f["InternalName"] == "Sha256" for f in fields))
        execute(builder.intake_definition(), data)
        self.assertEqual(sum(f["InternalName"] == "_x0053_ha256" for f in fields), 1)
        next(f for f in fields if f["InternalName"] == "_x0053_ha256")["ReadOnlyField"] = True
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertEqual(sim.terminated["runError"]["code"], "PDF_SCHEMA_MISMATCH")
        self.assertIn("_x0053_ha256|Text|0|0|0|0", sim.terminated["runError"]["message"])

    def test_installer_and_flow_snapshots_match_sources(self):
        self.assertEqual((ROOT / "powershell" / "ERP PDF Automation.ps1").read_text(encoding="utf-8-sig"),
                         builder.installer())
        self.assertEqual(json.loads((ROOT / "flows/Flow_PDF_Results.definition.json").read_text()),
                         builder.results_definition())
        for build in (builder.intake_definition, builder.results_definition):
            all_names = [name for level in levels(build()["actions"]) for name in level]
            self.assertEqual(len(all_names), len(set(all_names)), "Action names must be globally unique")
            for level in levels(build()["actions"]):
                for action in level.values():
                    self.assertTrue(set(action.get("runAfter", {})) <= set(level))
            for reference in re.findall(r"\b(?:body|outputs|items|actions)\('([^']+)'\)", json.dumps(build())):
                self.assertIn(reference, all_names)

    def test_packages_create_new_flows_and_need_only_sharepoint(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPPOTracker_*.zip"))
        if not starter:
            self.skipTest("Exported starter not available")
        with tempfile.TemporaryDirectory() as tmp:
            for kind in builder.FLOW_NAMES:
                path = Path(tmp) / (kind + ".zip")
                builder.build_package(starter[-1], path, kind)
                with zipfile.ZipFile(path) as archive:
                    manifest = json.loads(archive.read("manifest.json"))
                    root = next(r for r in manifest["resources"].values() if r["hierarchy"] == "Root")
                    self.assertEqual(root["suggestedCreationType"], "New")
                    self.assertNotIn("shared_excelonlinebusiness", archive.read("manifest.json").decode())
                    name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                    flow = json.loads(archive.read(name))
                    self.assertEqual(set(flow["properties"]["connectionReferences"]), {builder.SP})

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell required for installer package round trip")
    def test_powershell_builds_equivalent_new_flow_packages(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))
        if not starter:
            self.skipTest("Exported starter not available")
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "powershell" / "ERP PDF Automation.ps1"),
                "-BuildOnly", "-StarterPackage", str(starter[-1]), "-OutputDirectory", tmp],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            for kind, build in (("Results", builder.results_definition),):
                with zipfile.ZipFile(next(Path(tmp).glob(f"*_{kind}_*.zip"))) as archive:
                    name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                    self.assertEqual(json.loads(archive.read(name))["properties"]["definition"], build())
                    manifest = json.loads(archive.read("manifest.json"))
                    resource = next(r for r in manifest["resources"].values() if r["hierarchy"] == "Root")
                    self.assertEqual(resource["suggestedCreationType"], "New")
                    self.assertEqual(len(manifest["resources"]), 3)
            with zipfile.ZipFile(starter[-1]) as original:
                name = next(n for n in original.namelist() if n.endswith("/definition.json"))
                original_flow = json.loads(original.read(name))
            with zipfile.ZipFile(next(Path(tmp).glob("ERP_Procurement_PDF_*.zip"))) as merged:
                flow = json.loads(merged.read(name))
                self.assertEqual(flow["properties"]["definition"], builder.merge_definition(
                    original_flow["properties"]["definition"], builder.intake_definition()))
                self.assertEqual(flow["name"], original_flow["name"])
                self.assertEqual(set(flow["properties"]["connectionReferences"]),
                                 set(original_flow["properties"]["connectionReferences"]))
                manifest = json.loads(merged.read("manifest.json"))
                resource = next(r for r in manifest["resources"].values() if r["hierarchy"] == "Root")
                self.assertEqual(resource["suggestedCreationType"], "Update")

    def test_merged_flow_preserves_live_tracker_actions_and_can_be_rebuilt(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))
        if not starter:
            self.skipTest("Live procurement export unavailable")
        with zipfile.ZipFile(starter[-1]) as archive:
            name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
            original = json.loads(archive.read(name))["properties"]["definition"]
        merged = builder.merge_definition(original, builder.intake_definition())
        tracker = merged["actions"]["PDF_Tracker_Due"]["actions"]["PDF_Tracker_Import"]["actions"]
        for name, action in original["actions"].items():
            if action["type"] == "InitializeVariable":
                self.assertEqual(merged["actions"][name], action)
            else:
                expected = dict(action)
                if "runAfter" in expected:
                    expected["runAfter"] = {key: statuses for key, statuses in expected["runAfter"].items()
                                            if original["actions"][key]["type"] != "InitializeVariable"}
                self.assertEqual(tracker[name], expected)
        self.assertEqual(builder.merge_definition(merged, builder.intake_definition()), merged)
        customized = json.loads(json.dumps(merged))
        customized["triggers"]["Recurrence"]["recurrence"]["interval"] = 2
        with self.assertRaisesRegex(ValueError, "customized"):
            builder.merge_definition(customized, builder.intake_definition())
        self.assertEqual(merged["triggers"]["Recurrence"]["runtimeConfiguration"]["concurrency"]["runs"], 1)
        self.assertEqual(merged["triggers"]["Recurrence"]["recurrence"]["frequency"], "Hour")
        for level in levels(merged["actions"]):
            for action in level.values():
                self.assertTrue(set(action.get("runAfter", {})) <= set(level))
        names = [name for level in levels(merged["actions"]) for name in level]
        self.assertEqual(len(names), len(set(names)))

    def test_merged_tracker_runs_once_daily_after_original_hour(self):
        original = tracker_definition({"Tracker_Ran": builder.post("Tracker Test", {"Title": "@utcNow()"})})
        merged = builder.merge_definition(original, builder.intake_definition())
        data = store()
        add_source(data)
        data["lists"]["Tracker Test"] = []
        data["now"] = "2026-10-19T10:00:00Z"  # 05:00 Central
        execute(merged, data)
        self.assertEqual(data["lists"]["Tracker Test"], [])
        data["now"] = "2026-10-19T11:00:00Z"  # 06:00 Central
        execute(merged, data)
        self.assertEqual(len(data["lists"]["Tracker Test"]), 1)
        data["now"] = "2026-10-19T12:00:00Z"
        execute(merged, data)
        self.assertEqual(len(data["lists"]["Tracker Test"]), 1)
        data["now"] = "2026-10-20T11:00:00Z"
        execute(merged, data)
        self.assertEqual(len(data["lists"]["Tracker Test"]), 2)

    def test_backlog_cursor_does_not_skip_unstaged_pdfs(self):
        data = store()
        for index in range(1, 6):
            add_source(data, index=index)
        for expected in (2, 4, 5):
            execute(builder.intake_definition(), data)
            self.assertEqual(len(data["lists"][builder.QUEUE]), expected)
        self.assertEqual(len({row["Title"] for row in data["lists"][builder.QUEUE]}), 5)

    def test_idle_scan_cost_is_bounded_not_per_source_file(self):
        data = store()
        for index in range(20):
            original = add_source(data, f"{518000 + 1000 * index} Projects")
            original["FileLeafRef"] = "not-a-po.docx"
            library_id = data["libraries"][-1]["Id"]
            for item_id in range(2, 501):
                row = dict(original, Id=item_id, UniqueId=str(uuid.uuid4()),
                           FileLeafRef=f"Invoice {item_id}.pdf")
                data["sources"][library_id].append(row)
        execute(builder.intake_definition(), data)  # Provision once.
        sim = execute(builder.intake_definition(), data)
        self.assertLess(sim.action_count, 150)
        library_reads = [url for site, _, url in data["calls"]
                         if site == builder.SOURCE_SITE and "/items?" in url]
        self.assertEqual(len(library_reads), 6)  # Three source pages per check, not twenty.
        self.assertEqual(data["lists"][builder.QUEUE], [])

    def test_flow_nesting_fits_power_automate_limit(self):
        def depth(actions):
            return max((1 + max(depth(action.get("actions", {})),
                                depth(action.get("else", {}).get("actions", {})))
                        for action in actions.values()), default=0)
        definitions = [builder.merge_definition(tracker_definition(), builder.intake_definition()),
                       builder.results_definition()]
        snapshot = ROOT / "flows/Flow_PDF_Procurement.definition.json"
        if snapshot.exists():
            definitions.append(json.loads(snapshot.read_text())["properties"]["definition"])
        for definition in definitions:
            self.assertLessEqual(depth(definition["actions"]), 8)

    def test_worker_rejects_pending_symlinks_and_overlapping_runs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.json"
            outside.write_text("do not touch")
            target = root / "result.json"
            target.with_suffix(".json.pending").symlink_to(outside)
            with self.assertRaisesRegex(ValueError, "Linked"):
                worker.atomic_json(target, {"example": "evidence"})
            self.assertEqual(outside.read_text(), "do not touch")
            with worker.exclusive_lock(root / "worker.lock"):
                with self.assertRaises(OSError), worker.exclusive_lock(root / "worker.lock"):
                    self.fail("Concurrent worker unexpectedly acquired the same OS lock")

    def test_duplicate_result_line_keys_are_rejected_before_import(self):
        data = store()
        add_source(data)
        execute(builder.intake_definition(), data)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Houston Operations ERP - ERP Staging"
            root.mkdir()
            self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 0)
        queue = data["lists"][builder.QUEUE][0]
        path = queue["JobFolder"] + "/result.json"
        output = json.loads(data["files"][path])
        line = {"key": queue["Title"] + "|p=1|t=1|r=2", "evidenceJson": "{}",
                "itemNumber": "1", "description": "Example", "partNumber": "Example",
                "qty": "1", "unitPrice": "10", "lineTotal": "10", "uom": "EA"}
        output["lines"] = [line, line]
        data["files"][path] = json.dumps(output).encode()
        sim = PdfSimulator(builder.results_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.REVIEWS], [])
        self.assertEqual(data["lists"][builder.LINES], [])

    def test_renamed_library_titles_and_legacy_po_names_are_supported(self):
        data = store()
        for index, (library, name) in enumerate([
                ("900000 Projects", "PO40502305 legacy typo.pdf"),
                ("800000", "PO 405002318 spaced.pdf"),
                ("700000 Projects", "PO-405002318 hyphen.pdf")], 1):
            source = add_source(data, library, "525004B", index)
            original_path = source["FileRef"]
            source["FileLeafRef"] = name
            source["FileRef"] = original_path.rsplit("/", 1)[0] + "/" + name
            data["files"][source["FileRef"]] = data["files"].pop(original_path)
            data["libraries"][-1]["Title"] = "Renamed display " + str(index)
        for _ in range(3):
            execute(builder.intake_definition(), data)
        self.assertEqual(len(data["lists"][builder.QUEUE]), 3)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Houston Operations ERP - ERP Staging"
            root.mkdir()
            self.assertEqual(run_worker(data, root, Path(tmp) / "state"), 0)
        execute(builder.results_definition(), data)
        self.assertEqual(len(data["lists"][builder.REVIEWS]), 3)

    def test_worker_preserves_seventh_fractional_tick_identity(self):
        with tempfile.TemporaryDirectory() as tmp:
            modified = "2026-10-19T17:00:00.1234567Z"
            identity = str(uuid.uuid4()) + "-" + str(int(ticks(modified)) + 7)
            job = Path(tmp) / identity
            job.mkdir()
            manifest = {"schemaVersion": worker.PROTOCOL, "jobId": identity,
                "projectNumber": "525004B", "sourceName": "PO405002318.pdf",
                "sourceLibraryRoot": "/sites/SystemsIntegrationProjects/900000 Projects",
                "sourcePath": "/sites/SystemsIntegrationProjects/900000 Projects/"
                              "525004B - Example/PO405002318.pdf",
                "sourceModified": modified, "sourceBytes": 10}
            (job / "manifest.json").write_text(json.dumps(manifest))
            self.assertEqual(worker.read_manifest(job), manifest)

    def test_missing_source_identity_never_creates_an_unstable_job(self):
        data = store()
        add_source(data)["UniqueId"] = None
        sim = PdfSimulator(builder.intake_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE], [])

    def test_failed_tracker_is_not_checkpointed_as_a_successful_day(self):
        data = store()
        add_source(data)
        original = tracker_definition({"Fail_Tracker": builder.compose("@int('TRACKER_FAILURE')")})
        sim = PdfSimulator(builder.merge_definition(original, builder.intake_definition()), data).run()
        self.assertTrue(sim.failed)
        self.assertFalse(any(row["Title"] == "_TrackerSchedule" for row in data["lists"][builder.CONTROL]))
        self.assertEqual(data["lists"][builder.QUEUE], [])


if __name__ == "__main__":
    unittest.main()
