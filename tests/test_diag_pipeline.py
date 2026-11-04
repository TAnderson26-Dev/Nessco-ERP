"""Whole-system map (tools/diag/pipeline.py) and whole-package intake (tools/diag/ingest.py).

Synthetic packages, baseline and rows only; the last class reads local release ZIPs when present."""

import json
import shutil
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.diag import DIAGNOSTIC_SCHEMA_VERSION
from tools.diag.analyze import analyze, run_analysis, write_outputs
from tools.diag.pipeline import RELEASES, build_pipeline, context_for, latest_packages
from tools.diag.health import check_schema

from tests.test_diag_tools import LIST_ID, http, inventory_dir, write_package

BASELINE = {"lists": {LIST_ID: {
    "meta": {"Title": "ERP Intake Log", "EntityTypeName": "ERP_x0020_Intake_x0020_Log"},
    "fields": {"Title": {"TypeAsString": "Text", "Title": "Title"},
               "SourceDocumentURL": {"TypeAsString": "Note", "Title": "Source Document URL"},
               "Description": {"TypeAsString": "Note", "ReadOnlyField": True},
               "DocumentFamily": {"TypeAsString": "Text", "Title": "Document Family"},
               "Project": {"TypeAsString": "Lookup"}}}}}

WRITER = {
    "Source_Link": {"type": "Compose", "inputs": "@triggerBody()?['link']"},
    "Build_Body": {"type": "Compose", "inputs": {"formValues": [
        {"FieldName": "SourceDocumentURL", "FieldValue": "@outputs('Source_Link')"},
        {"FieldName": "Description", "FieldValue": "x"},
        {"FieldName": "Bogus", "FieldValue": "y"}]}},
    # Exported flows double the quotes inside concat() string literals.
    "Post": http("POST", f"@concat('_api/web/lists(guid''{LIST_ID}'')/AddValidateUpdateItemUsingPath')",
                 "@string(outputs('Build_Body'))"),
    "Lookup": http("POST", f"_api/web/lists(guid'{LIST_ID}')/items", {"ProjectId": 3, "Title": "t"}),
}
READER = {
    "Read": http("GET", "_api/web/lists/getbytitle('ERP Intake Log')/items"
                        "?$select=Title,SourceDocumentURL,DocumentFamily&$filter=DocumentFamily eq 'PO'"),
    "Route_Content_Writes": {
        "type": "Switch", "expression": "@body('Read')?['d']?['DocumentFamily']",
        "cases": {"PO": {"case": "PO", "actions": {
            "W": http("POST", "_api/web/lists/getbytitle('ERP Processing Queue')/items", {"Status": "Q"})}}},
        "default": {"actions": {}}},
}


def evidence(records=None, runs=None):
    return {"diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION, "packageId": "T", "provenance": "CAPTURED",
            "runs": runs or [], "records": records or []}


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        d = Path(cls.tmp.name)
        (d / "base.json").write_text(json.dumps(BASELINE))
        cls.packages = [write_package(d / "ERP_Intake_518000_v9.9.9.zip", WRITER, flow_id="w"),
                        write_package(d / "ERP_Processors_Dispatch_v9.9.9.zip", READER, flow_id="r")]
        cls.baseline = d / "base.json"
        cls.p = build_pipeline(cls.packages, cls.baseline)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def flow(self, component):
        return next(f for f in self.p["flows"] if f["componentId"] == component)

    def test_concat_uri_and_compose_body_resolve_list_fields_and_value_source(self):
        post = next(a for a in self.flow("INTAKE-518000")["access"] if a["path"] == "Post")
        self.assertEqual([l["key"] for l in post["lists"]], ["HoustonOperationsERP:ERP Intake Log"])
        self.assertEqual(post["fieldValues"]["SourceDocumentURL"], "@outputs('Source_Link')")
        self.assertEqual(self.flow("INTAKE-518000")["valueSources"]["outputs('Source_Link')"][0]["path"],
                         "Source_Link")

    def test_getbytitle_read_handoff_and_named_route(self):
        self.assertIn({"from": "INTAKE-518000", "to": "PROC-DISPATCH", "via": "HoustonOperationsERP:ERP Intake Log",
                       "kind": "READ", "fields": ["SourceDocumentURL", "Title"]}, self.p["handoffs"])
        route = self.flow("PROC-DISPATCH")["routes"][0]
        self.assertTrue(route["isNamedRoute"])
        self.assertEqual(route["fieldsTested"], ["DocumentFamily"])

    def test_schema_findings_and_lookup_id_not_flagged(self):
        found = {(x["code"], x.get("field")) for x in self.p["findings"]}
        self.assertIn(("FIELD_NOT_IN_SCHEMA", "Bogus"), found)
        self.assertIn(("READONLY_FIELD_WRITE", "Description"), found)
        self.assertNotIn(("FIELD_NOT_IN_SCHEMA", "ProjectId"), found)
        self.assertIn("LIST_NOT_IN_BASELINE", {x["code"] for x in self.p["findings"]})

    def test_health_schema_check_accepts_lookup_and_user_id_writes(self):
        exp = {"lists": {"l1": {"meta": {"Title": "ERP Projects"}, "fields": [
            {"InternalName": "Project", "Title": "Project", "TypeAsString": "Lookup"},
            {"InternalName": "Editor", "Title": "Modified By", "TypeAsString": "User"},
            {"InternalName": "Title", "Title": "Title", "TypeAsString": "Text"},
        ]}}}
        pipeline = {"lists": {"projects": {
            "site": "HoustonOperationsERP", "id": "l1", "title": "ERP Projects",
            "fieldsWritten": {"ProjectId": ["INTAKE"], "EditorId": ["INTAKE"], "MissingId": ["INTAKE"]},
        }}}
        findings, _ = check_schema(exp, None, pipeline, None)
        self.assertEqual([(f["code"], f.get("field")) for f in findings],
                         [("FIELD_WRITTEN_NOT_IN_LIVE_SCHEMA", "MissingId")])

    def test_context_for_reader_names_upstream_writer(self):
        ctx = context_for(self.p, ["PROC-DISPATCH"], ["SourceDocumentURL"])
        self.assertEqual([e["from"] for e in ctx["upstream"]], ["INTAKE-518000"])
        self.assertEqual(ctx["fields"]["SourceDocumentURL"][0]["writtenBy"], ["INTAKE-518000"])
        self.assertEqual(ctx["routes"][0]["path"], "Route_Content_Writes")

    def test_record_loss_without_run_is_metadata_loss_naming_writer(self):
        records = [{"list": "Upstream Log", "itemId": 1, "fields": {"SourceDocumentURL": "https://a/b.pdf"}},
                   {"list": "ERP Intake Log", "itemId": 2, "fields": {"Source Document URL": "",
                                                                       "Status": "FAILED_NO_SOURCE"}}]
        s = analyze(evidence(records), {"status": "COMPLETE"}, repo_versions={}, pipeline=self.p)["summary"]
        self.assertEqual((s["outcome"], s["failureCode"], s["rootCauseClassification"]),
                         ("DEFECT", "RECORD_VALUE_LOST", "METADATA_LOSS"))
        self.assertEqual(s["failedAction"], "Post")
        self.assertEqual(s["failureBoundary"], "INTAKE")
        codes = {f["code"] for f in s["recordFindings"]}
        self.assertTrue({"RECORD_VALUE_LOST", "RECORD_STATUS"} <= codes)
        self.assertIn("Post", s["repositorySearchTargets"])
        self.assertTrue(any("Source_Link" in a or "Post" in a for a in s["recommendedNextActions"]))

    def test_without_pipeline_or_records_nothing_changes(self):
        s = analyze(evidence(), {"status": "COMPLETE"}, repo_versions={})["summary"]
        self.assertEqual((s["outcome"], s["pipelineContext"], s["recordFindings"]), ("UNKNOWN", None, []))

    def test_run_analysis_takes_in_csv_rows_exports_inventories_and_other_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "pkg"
            (src / "records").mkdir(parents=True)
            (src / "evidence.json").write_text(json.dumps(evidence()))
            (src / "COMPLETE.json").write_text(json.dumps({"status": "COMPLETE"}))
            (src / "records" / "1 Upstream Log.csv").write_text("ID,SourceDocumentURL\n1,https://a/b.pdf\n")
            (src / "records" / "2 ERP Intake Log.csv").write_text("ID,Source Document URL,Unknown Col\n2,,z\n")
            shutil.copy(self.packages[1], src / "ERP_Processors_Dispatch_v9.9.9.zip")
            inventory_dir(src / "inventory", [{"InternalName": "Title", "TypeAsString": "Text"}])
            (src / "screen.png").write_bytes(b"\x89PNG")
            result = run_analysis(src, Path(tmp) / "out", repo_versions={}, pipeline=self.p)
            s = result["summary"]
            kinds = {a["file"]: a["kind"] for a in s["attachments"]}
            self.assertEqual(kinds["records/2 ERP Intake Log.csv"], "records-csv")
            self.assertEqual(s["recordFindings"][-1].get("orderBasis"), "explicit order")
            self.assertEqual(kinds["inventory/START.json"], "site-inventory-member")
            self.assertTrue(kinds["screen.png"].startswith("screenshot"))
            self.assertEqual(s["failureCode"], "RECORD_VALUE_LOST", s["recordFindings"])
            self.assertIn(("RECORD_FIELD_NOT_IN_SCHEMA", "Unknown Col"),
                          {(f["code"], f.get("field")) for f in s["recordFindings"]})
            self.assertEqual(len(s["siteInventories"]), 1)
            self.assertEqual(len(s["deployedExports"]), 1)
            out = Path(tmp) / "out"
            self.assertTrue({"records.json", "pipeline-context.json", "supplied-artifacts.json"}
                            <= {p.name for p in out.iterdir()})
            self.assertIn("## List Records", (out / "ai-analysis.md").read_text())
            from tests.test_diag_tools import SchemaConformanceTests, jsonschema
            if jsonschema:
                SchemaConformanceTests.validator(SchemaConformanceTests(), "summary").validate(
                    json.loads(json.dumps(s, default=str)))

    def test_chain_order_from_evidence_and_pipeline_depth(self):
        from tools.diag.ingest import order_records
        recs = [{"list": "ERP Processing Queue"}, {"list": "ERP Intake Log"}]
        ordered, basis = order_records(recs, None, self.p)
        self.assertEqual(([r["list"] for r in ordered], basis),
                         (["ERP Intake Log", "ERP Processing Queue"], "pipeline hand-off depth"))
        ordered, basis = order_records(recs, ["ERP Processing Queue", "ERP Intake Log"], self.p)
        self.assertEqual(([r["list"] for r in ordered], basis), (["ERP Processing Queue", "ERP Intake Log"], "chain"))

    def test_zip_evidence_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            z = Path(tmp) / "ev.zip"
            with zipfile.ZipFile(z, "w") as zf:
                zf.writestr("evidence.json", json.dumps(evidence()))
                zf.writestr("COMPLETE.json", json.dumps({"status": "COMPLETE"}))
                zf.writestr("records/ERP Intake Log.json", json.dumps({"value": [{"ID": 5, "Title": "a"}]}))
            s = run_analysis(z, None, repo_versions={}, pipeline=None)["summary"]
            self.assertEqual([a["rows"] for a in s["attachments"]], [1])

    def test_stale_optional_outputs_removed(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "records.json").write_text("{}")
            write_outputs(analyze(evidence(), {"status": "COMPLETE"}, repo_versions={}), tmp)
            self.assertFalse((Path(tmp) / "records.json").exists())


@unittest.skipUnless(RELEASES.exists() and latest_packages(), "local release ZIPs not present (git-ignored)")
class RepositoryPipelineSmokeTests(unittest.TestCase):
    def test_real_packages_map_known_facts(self):
        p = build_pipeline()
        found = {(x["code"], x["list"].split(":", 1)[-1], x.get("field")) for x in p["findings"]}
        self.assertIn(("READONLY_FIELD_WRITE", "Site Pages", "Description"), found)
        self.assertFalse(any(x["code"] == "NON_ERP_SITE_WRITE" for x in p["findings"]))
        self.assertTrue(any(e["via"].endswith(":ERP PDF Queue") for e in p["handoffs"]))


if __name__ == "__main__":
    unittest.main()
