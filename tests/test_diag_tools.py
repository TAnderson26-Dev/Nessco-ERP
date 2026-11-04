"""Unit tests for tools/diag (Release 0 offline tooling). Synthetic inputs only; no tenant data."""

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from tools.diag import DIAGNOSTIC_SCHEMA_VERSION
from tools.diag.analyze import analyze, field_lineage
from tools.diag.errcodes import ENGINE_CODES, load_registry, lookup, merge_registry
from tools.diag.flowdiff import diff_packages
from tools.diag.flowpkg import extract_stops, load_package
from tools.diag.manifest import build_manifest, load_components
from tools.diag.sanitize import find_unsanitized, sanitize
from tools.diag.schema import InventoryError, audit, build_baseline, check_manifest, compare_schema, read_inventory

ERP = "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"
SOURCE = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
LIST_ID = "11111111-2222-3333-4444-555555555555"
ROOT = Path(__file__).resolve().parents[1]


def sp(op, **params):
    return {"type": "OpenApiConnection", "inputs": {"host": {"operationId": op, "connectionName": "shared_sharepointonline"},
                                                    "parameters": params}}


def http(method, uri, body=None):
    params = {"dataset": ERP, "parameters/method": method, "parameters/uri": uri}
    if body is not None:
        params["parameters/body"] = body
    return sp("HttpRequest", **params)


def write_package(path: Path, actions: dict, name="Test Flow", flow_id="abc"):
    definition = {"properties": {"displayName": name, "definition": {"triggers": {}, "actions": actions}}}
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("manifest.json", json.dumps({"details": {"displayName": name}}))
        zf.writestr(f"Microsoft.Flow/flows/{flow_id}/definition.json", json.dumps(definition))
    return path


class FlowPackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_walks_nested_branches_and_extracts_three_stop_idioms(self):
        actions = {
            "Cond": {"type": "If", "actions": {"Yes": {"type": "Compose", "inputs": "@int('OLD_STOP_CODE')"}},
                     "else": {"actions": {"No_Details": {"type": "Compose", "inputs": "PORTAL STOP: readable"},
                                          "No": {"type": "Compose", "inputs": "@json(outputs('No_Details'))"}}}},
            "Sw": {"type": "Switch", "cases": {"A": {"actions": {"InCase": {"type": "Compose", "inputs": 1}}}},
                   "default": {"actions": {"InDefault": {"type": "Compose", "inputs": 2}}}},
            "Fail": {"type": "Terminate", "inputs": {"runStatus": "Failed",
                                                     "runError": {"code": "X_FAILED", "message": "@outputs('m')"}}},
        }
        pkg = load_package(write_package(self.dir / "p.zip", actions))
        paths = {a.path for a in pkg.flows[0].actions}
        self.assertTrue({"Cond/Yes", "Cond/else/No", "Sw/case:A/InCase", "Sw/default/InDefault"} <= paths)
        stops = {(s["kind"], s["code"]) for s in extract_stops(pkg.flows[0])}
        self.assertEqual(stops, {("INT_LITERAL", "OLD_STOP_CODE"), ("READABLE_STOP", "No"), ("TERMINATE", "X_FAILED")})
        terminate = next(s for s in extract_stops(pkg.flows[0]) if s["kind"] == "TERMINATE")
        self.assertIsNone(terminate["message"])  # expressions are not presented as literal messages

    def test_readable_stop_with_per_item_message_is_extracted(self):
        # ERR-0057: Migrated_Canvas_Mismatch names the page in its message and fired unregistered.
        actions = {
            "Loop": {"type": "Foreach", "foreach": "@variables('pages')", "actions": {
                "Page_Mismatch_Details": {"type": "Compose", "inputs":
                    "@concat('PORTAL STOP: ',items('Loop')?['name'],' - SharePoint did not retain the page.')"},
                "Page_Mismatch": {"type": "Compose", "inputs": "@json(outputs('Page_Mismatch_Details'))"},
                "Body_Text": {"type": "Compose", "inputs": "@concat('{\"name\":\"',items('Loop')?['name'],'\"}')"},
                "Parse_Body": {"type": "Compose", "inputs": "@json(outputs('Body_Text'))"},
                "Other_Details": {"type": "Compose", "inputs": "@concat('Status: ',items('Loop')?['name'])"},
                "Other": {"type": "Compose", "inputs": "@json(outputs('Other_Details'))"}}},
        }
        stops = extract_stops(load_package(write_package(self.dir / "dyn.zip", actions)).flows[0])
        self.assertEqual([(s["kind"], s["code"], s["message"]) for s in stops],
                         [("READABLE_STOP", "Page_Mismatch", None)])

    def test_nested_bundle_zip(self):
        inner = write_package(self.dir / "inner.zip", {"A": {"type": "Compose", "inputs": 1}}, flow_id="in1")
        bundle = self.dir / "bundle.zip"
        with zipfile.ZipFile(bundle, "w") as zf:
            zf.write(inner, "inner.zip")
        pkg = load_package(bundle)
        self.assertEqual(len(pkg.flows), 1)
        self.assertTrue(pkg.flows[0].flow_id.startswith("inner.zip:"))

    def test_non_flow_zip_rejected(self):
        bad = self.dir / "bad.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("readme.txt", "x")
        with self.assertRaises(ValueError):
            load_package(bad)


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, actions):
        return build_manifest(load_package(write_package(self.dir / "ERP_Site_Facelift_v9.9.9.zip", actions)))

    def test_copy_writes_destination_not_source(self):
        m = self.manifest({"Copy": sp("CopyFileAsync", dataset=SOURCE, **{"parameters/destinationDataset": ERP})})
        access = m["flows"][0]["dataAccess"][0]
        self.assertEqual(access["dataset"], ERP)
        self.assertEqual(access["readsDataset"], SOURCE)
        self.assertEqual(m["flows"][0]["nonErpSiteWrites"], [])

    def test_source_site_write_warns(self):
        m = self.manifest({"Bad": sp("PatchItem", dataset=SOURCE, table=LIST_ID, **{"item/Title": "x"})})
        self.assertEqual(m["flows"][0]["nonErpSiteWrites"], ["Bad"])
        self.assertTrue(any(w.startswith("NON_ERP_SITE_WRITE") for w in m["warnings"]))

    def test_written_fields_from_formvalues_and_items(self):
        m = self.manifest({
            "Validate": http("POST", f"_api/web/lists(guid'{LIST_ID}')/items(5)/ValidateUpdateListItem",
                             {"formValues": [{"FieldName": "Status", "FieldValue": "x"}], "bNewDocumentUpdate": False}),
            "Patch": sp("PatchItem", dataset=ERP, table=LIST_ID, **{"item/Project/Id": 1, "item/Title": "t"}),
            "MakeField": http("POST", f"_api/web/lists(guid'{LIST_ID}')/fields", {"Title": "NewField"}),
        })
        access = {a["path"]: a for a in m["flows"][0]["dataAccess"]}
        self.assertEqual(access["Validate"]["writtenFields"], ["Status"])
        self.assertEqual(access["Patch"]["writtenFields"], ["Project/Id", "Title"])
        self.assertNotIn("writtenFields", access["MakeField"])
        self.assertEqual(m["componentId"], "FACELIFT")
        self.assertEqual(m["packageVersion"], "9.9.9")


def inventory_dir(root: Path, fields: list[dict], complete=True, mode=None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "START.json").write_text(json.dumps({"runId": "R1", "schemaVersion": "ERP-SITE-INVENTORY-1"}))
    if complete:
        done = {"status": "COMPLETE"}
        if mode:
            done.update(mode=mode, schemaExported=mode != "RECORDS")
        (root / "COMPLETE.json").write_text(json.dumps(done))
    (root / "lists-1.json").write_text(json.dumps({"value": [{"Id": LIST_ID, "Title": "Site Pages"}]}))
    (root / f"{LIST_ID}-fields-1.json").write_text(json.dumps({"value": fields}))
    (root / f"{LIST_ID}-items-1.json").write_text("NOT JSON: item files must never be opened")
    return root


class SchemaTests(unittest.TestCase):
    FIELDS = [{"InternalName": "Title", "TypeAsString": "Text"},
              {"InternalName": "Description", "TypeAsString": "Note", "ReadOnlyField": True},
              {"InternalName": "Project", "TypeAsString": "Lookup", "SchemaXml": f'<Field List="{{{LIST_ID}}}"/>'},
              {"InternalName": "Status", "TypeAsString": "Choice",
               "SchemaXml": "<CHOICES><CHOICE>Open</CHOICE><CHOICE>Closed</CHOICE></CHOICES>"}]

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_reads_schema_without_opening_item_files(self):
        inv = read_inventory(inventory_dir(self.dir / "inv", self.FIELDS))
        fields = inv["lists"][LIST_ID]["fields"]
        self.assertTrue(inv["complete"])
        self.assertEqual(fields["Status"]["choices"], ["Open", "Closed"])
        self.assertEqual(fields["Project"]["lookupList"], LIST_ID)

    def test_compare_detects_type_change_and_missing_field(self):
        base = read_inventory(inventory_dir(self.dir / "a", self.FIELDS))
        changed = [dict(f) for f in self.FIELDS if f["InternalName"] != "Status"]
        changed[0]["TypeAsString"] = "Note"
        cur = read_inventory(inventory_dir(self.dir / "b", changed))
        codes = {(f["code"], f.get("field"), f["severity"]) for f in compare_schema(base, cur)}
        self.assertIn(("SHAREPOINT_FIELD_MISSING", "Status", "FAIL"), codes)
        self.assertIn(("SHAREPOINT_FIELD_CHANGED", "Title", "FAIL"), codes)

    def test_records_mode_export_cannot_become_a_baseline(self):
        source = inventory_dir(self.dir / "rec", [], mode="RECORDS")
        with self.assertRaisesRegex(InventoryError, "NO_SCHEMA"):
            build_baseline(source)
        baseline = self.dir / "base.json"
        baseline.write_text(json.dumps(build_baseline(inventory_dir(self.dir / "s", self.FIELDS, mode="SCHEMA"))))
        self.assertIn("NO_SCHEMA", {f["code"] for f in audit(source, baseline)["findings"]})

    def test_v1_0_and_schema_mode_exports_are_baselines(self):
        for mode in (None, "SCHEMA", "PAGES"):
            base = build_baseline(inventory_dir(self.dir / str(mode), self.FIELDS, mode=mode))
            self.assertIn("Status", base["lists"][LIST_ID]["fields"])
            self.assertNotIn("schemaExported", base)

    def test_check_manifest_read_only_lookup_id_and_unknown_field(self):
        inv = read_inventory(inventory_dir(self.dir / "inv", self.FIELDS))
        manifest = {"package": {"file": "x.zip"}, "flows": [{"displayName": "F", "dataAccess": [
            {"path": "W", "targetsErpSite": True, "table": LIST_ID,
             "writtenFields": ["Description", "ProjectId", "Project/Id", "Nope"]},
            {"path": "Hidden", "targetsErpSite": True, "table": "Some Hidden List", "writtenFields": ["X"]}]}]}
        found = {(f["code"], f.get("field")) for f in check_manifest(manifest, inv)}
        self.assertEqual(found, {("SHAREPOINT_FIELD_READ_ONLY", "Description"),
                                 ("SHAREPOINT_SCHEMA_MISMATCH", "Nope"),
                                 ("SHAREPOINT_LIST_NOT_IN_INVENTORY", None)})

    def test_committed_baseline_records_site_pages_description_read_only(self):
        baseline = json.loads((ROOT / "tools/diag/registry/schema_baseline_20261020.json").read_text())
        site_pages = [v for v in baseline["lists"].values() if v["meta"].get("Title") == "Site Pages"]
        self.assertEqual(len(site_pages), 1)
        self.assertTrue(site_pages[0]["fields"]["Description"].get("ReadOnlyField"))


class FlowDiffTests(unittest.TestCase):
    def test_export_noise_ignored_and_real_change_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            built = write_package(d / "b.zip", {"A": {"type": "Compose", "inputs": 1},
                                                "B": {"type": "Compose", "inputs": 2, "runAfter": {"A": ["Succeeded"]}}})
            same = write_package(d / "s.zip", {"A": {"type": "Compose", "inputs": 1, "runAfter": {},
                                                     "metadata": {"operationMetadataId": "x"}},
                                               "B": {"type": "Compose", "inputs": 2, "runAfter": {"A": ["Succeeded"]}}})
            changed = write_package(d / "c.zip", {"A": {"type": "Compose", "inputs": 1},
                                                  "B": {"type": "Compose", "inputs": 3, "runAfter": {"A": ["Succeeded"]}}})
            self.assertEqual(diff_packages(built, same)["code"], "DEPLOYED_MATCHES_BUILT")
            result = diff_packages(built, changed)
            self.assertEqual(result["code"], "DEPLOYED_DEFINITION_DRIFT")
            self.assertEqual([c["path"] for c in result["flows"][0]["changed"]], ["B"])


class RegistryTests(unittest.TestCase):
    ROOT_CAUSE_CLASSES = {
        "TRIGGER_FAILURE", "BUTTON_TRIGGER_FAILURE", "AUTHENTICATION_FAILURE", "AUTHORIZATION_FAILURE",
        "CONNECTION_FAILURE", "CONFIGURATION_FAILURE", "DEPLOYMENT_DRIFT", "VERSION_MISMATCH",
        "INPUT_SCHEMA_MISMATCH", "OUTPUT_SCHEMA_MISMATCH", "SHAREPOINT_SCHEMA_MISMATCH",
        "DATA_TRANSFORMATION_FAILURE", "METADATA_LOSS", "ROUTING_LOGIC_FAILURE", "DESTINATION_CALCULATION_FAILURE",
        "WRITE_FAILURE", "READBACK_MISMATCH", "UNINTENDED_MUTATION", "IDEMPOTENCY_FAILURE", "CONCURRENCY_COLLISION",
        "OUT_OF_ORDER_EVENT", "STALE_DATA", "THROTTLING", "TIMEOUT", "RESOURCE_MISSING", "DEPENDENCY_FAILURE",
        "CODE_LOGIC_FAILURE", "UNKNOWN"}

    def test_merge_preserves_hand_written_fields(self):
        existing = {"codes": {"MY_CODE": {"meaning": "kept", "operatorAction": "do x", "safeStop": True}}}
        merged = merge_registry(existing, {"MY_CODE": {"a.ps1"}}, {})["codes"]
        self.assertEqual((merged["MY_CODE"]["meaning"], merged["MY_CODE"]["safeStop"]), ("kept", True))
        self.assertEqual(merged["MY_CODE"]["sources"], ["a.ps1"])
        self.assertTrue(set(ENGINE_CODES) <= set(merged))

    def test_lookup_by_prefix(self):
        reg = {"PORTAL STOP: Lock held by another run.": {"meaning": "m"}}
        self.assertEqual(lookup("PORTAL STOP: Lock held by another run. Details...", reg)["meaning"], "m")
        self.assertIsNone(lookup("SHORT", reg))

    def test_committed_registry_uses_requirement_root_cause_classes(self):
        for code, entry in load_registry().items():
            if entry.get("rootCauseClass"):
                self.assertIn(entry["rootCauseClass"], self.ROOT_CAUSE_CLASSES, code)

    def test_component_paths_exist(self):
        for comp in load_components():
            for rel in comp.get("builders", []) + comp.get("tests", []):
                self.assertTrue((ROOT / rel).exists(), f"{comp['componentId']}: {rel}")


class SanitizeTests(unittest.TestCase):
    def test_redacts_secrets_and_hashes_people(self):
        raw = {"Authorization": "Bearer abc.def", "SourceEditorEmail": "a.person@nessco.com",
               "url": "https://x.blob.core.windows.net/f?sv=1&sig=SECRET", "note": "mail a.person@nessco.com",
               "displayName": "ERP Site Facelift", "ProjectNumber": "524001"}
        clean = sanitize(raw)
        self.assertNotIn("SECRET", json.dumps(clean))
        self.assertNotIn("a.person@nessco.com", json.dumps(clean))
        self.assertEqual(clean["displayName"], "ERP Site Facelift")
        self.assertEqual(clean["ProjectNumber"], "524001")
        self.assertEqual(find_unsanitized(clean), [])
        self.assertTrue(find_unsanitized(raw))


class AnalyzerTests(unittest.TestCase):
    def run_evidence(self, checkpoints, **run):
        evidence = {"diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION, "packageId": "T",
                    "runs": [{"runId": "r", "componentId": "FACELIFT", "checkpoints": checkpoints, **run}]}
        return analyze(evidence, {"status": "COMPLETE"}, repo_versions={})

    def test_gap_before_failure_reported_after_failure_not(self):
        result = self.run_evidence(
            [{"cp": "CP-010", "seq": 1, "rt": "SUCCEEDED", "bv": "PASS"},
             {"cp": "CP-030", "seq": 2, "rt": "FAILED", "bv": "FAIL", "err": {"code": "X", "message": "boom"}}],
            expectedCheckpoints=["CP-010", "CP-020", "CP-030", "CP-040"])
        self.assertEqual([g["checkpoint"] for g in result["runs"][0]["gaps"]], ["CP-020"])

    def test_lineage_kinds(self):
        cps = [{"cp": "A", "obs": {"Lost": "x", "Enc": "a b", "Case": "Abc", "Exp": "1"}},
               {"cp": "B", "obs": {"Lost": "", "Enc": "a%20b", "Case": "abc", "Exp": "2"}}]
        kinds = {l["field"]: (l["mutation"] or {}).get("type") for l in field_lineage(cps, {"Exp": ["A->B"]})}
        self.assertEqual(kinds, {"Lost": "VALUE_LOST", "Enc": "ENCODING_DIFFERENCE", "Case": "CASE_MISMATCH",
                                 "Exp": None})

    def test_base64_pdf_signature(self):
        result = self.run_evidence([{"cp": "CP-045.PDF_STAGED", "seq": 1, "rt": "SUCCEEDED",
                                     "obs": {"Signature": "JVBERi0xLjc", "ByteLength": 10, "SourceByteLength": 7}}])
        codes = [f["code"] for f in result["runs"][0]["contentFindings"]]
        self.assertEqual(codes, ["CONTENT_SIGNATURE_INVALID", "CONTENT_LENGTH_MISMATCH"])
        self.assertIn("base64", result["summary"]["evidence"][-1]["fact"] + result["summary"]["evidence"][-2]["fact"])

    def test_readable_stop_after_writes_is_partial_apply(self):
        result = self.run_evidence(
            [{"cp": "CP-090", "seq": 1, "rt": "SUCCEEDED", "bv": "PASS", "mut": True},
             {"cp": "CP-110", "seq": 2, "rt": "FAILED", "bv": "FAIL",
              "err": {"code": "Some_Stop", "message": "PORTAL STOP: readback differs"}}])
        self.assertEqual(result["summary"]["outcome"], "PARTIAL_APPLY")
        self.assertEqual(result["summary"]["rootCauseClassification"], "READBACK_MISMATCH")

    def test_unknown_schema_major_refused(self):
        result = analyze({"diagnosticSchemaVersion": "2.0", "runs": []}, None, repo_versions={})
        self.assertEqual(result["summary"]["failureCode"], "SCHEMA_VERSION_MISMATCH")
        self.assertEqual(result["runs"], [])

    def test_incomplete_package_and_drift(self):
        evidence = {"diagnosticSchemaVersion": "1.0", "deployed": [{"componentId": "FACELIFT", "version": "v1.1.6"}],
                    "runs": []}
        summary = analyze(evidence, None, repo_versions={"FACELIFT": "v1.1.7"})["summary"]
        self.assertEqual(summary["drift"][0]["result"], "SOURCE_RUNTIME_MISMATCH")
        self.assertTrue(any(e.get("fact", "").startswith("COMPLETE.json") for e in summary["evidence"]))


try:
    import jsonschema
    from referencing import Registry, Resource
except ImportError:  # optional dev dependency
    jsonschema = None


@unittest.skipUnless(jsonschema, "jsonschema not installed")
class SchemaConformanceTests(unittest.TestCase):
    SCHEMAS = ROOT / "tools/diag/schemas"

    def validator(self, name):
        resources = [(p.name, Resource.from_contents(json.loads(p.read_text()))) for p in self.SCHEMAS.glob("*.json")]
        registry = Registry().with_resources(resources)
        schema = json.loads((self.SCHEMAS / f"{name}.schema.json").read_text())
        jsonschema.Draft202012Validator.check_schema(schema)
        return jsonschema.Draft202012Validator(schema, registry=registry)

    def test_fixtures_and_their_summaries_conform(self):
        evidence_v, summary_v = self.validator("evidence-package"), self.validator("summary")
        for path in sorted((ROOT / "tests/fixtures/diagnostics").glob("*/evidence.json")):
            with self.subTest(fixture=path.parent.name):
                evidence = json.loads(path.read_text())
                evidence_v.validate(evidence)
                summary_v.validate(analyze(evidence, {"status": "COMPLETE"}, repo_versions={})["summary"])

    def test_registry_and_manifest_conform(self):
        self.validator("error-code").validate(json.loads((ROOT / "tools/diag/registry/error_codes.json").read_text()))
        with tempfile.TemporaryDirectory() as tmp:
            pkg = write_package(Path(tmp) / "ERP_Site_Facelift_v1.0.0.zip",
                                {"S": {"type": "Terminate", "inputs": {"runError": {"code": "C"}}}})
            self.validator("manifest").validate(build_manifest(load_package(pkg)))


if __name__ == "__main__":
    unittest.main()
