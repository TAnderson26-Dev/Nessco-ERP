"""Connected tests for queue -> register -> existing PDF worker -> outcome."""

import copy
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile

import jsonschema

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/harness"))
import build_document_processors as builder
import build_po_automation as pdf
from tests.test_paired_intake import PairedSimulator
from tests.test_flow2_backfill import Expression, flatten
from tests.test_po_automation import add_source, execute, run_worker, store
from po_automation_simulator import PdfSimulator
from flow4_simulator import ActionFailed


class ProcessorSimulator(PdfSimulator):
    def __init__(self, definition, data):
        super().__init__(definition, data)
        self.collision = data.get("collision", False)

    def call(self, name, values):
        extensions = {
            "utcNow": lambda: self.store["now"],
            "toUpper": lambda text: text.upper(),
            "indexOf": lambda text, marker: text.find(marker),
            "substring": PairedSimulator.substring,
            "result": lambda scope: [{"name": "processor", "error": self.failed}],
        }
        return extensions[name](*values) if name in extensions else super().call(name, values)

    def connector(self, name, inputs):
        p = self.evaluate(inputs["parameters"])
        uri, method = p.get("parameters/uri", ""), p.get("parameters/method", "")
        title = re.search(r"getbytitle\('([^']+)'\)", uri)
        field = re.search(r"/fields/getbyinternalnameortitle\('([^']+)'\)", uri)
        if title and field and method == "GET":
            return copy.deepcopy(next(f for f in self.store["fields"][title[1]]
                                      if f["InternalName"] == field[1]))
        if title and "/fields?" in uri and "InternalName eq" in uri:
            target = re.search(r"InternalName eq '([^']+)'", uri)[1]
            return {"value": [copy.deepcopy(f) for f in self.store["fields"][title[1]]
                              if f["InternalName"] == target]}
        if title and title[1] in (builder.QUEUE, builder.REGISTER, builder.DEMAND,
                                  builder.REQUISITIONS, builder.INVOICES, "ERP Projects") and "/items" in uri:
            self.store["calls"].append((p["dataset"], method, uri))
            rows = self.lists[title[1]]
            identity = re.search(r"/items\((\d+)\)", uri)
            if method == "POST":
                payload = self.evaluate(p["parameters/body"])
                if identity:
                    row = next(r for r in rows if r["Id"] == int(identity[1]))
                    if p["parameters/headers"]["IF-MATCH"] != '"' + str(row.get("_version", 1)) + '"':
                        raise ActionFailed("412 stale ETag")
                    row.update(payload)
                    row["_version"] = row.get("_version", 1) + 1
                else:
                    if self.store.get("deny_register") and title[1] == builder.REGISTER:
                        raise ActionFailed("403 register denied")
                    if any(r["Title"] == payload["Title"] for r in rows):
                        raise ActionFailed("409 unique title")
                    row = {**payload, "Id": max([r["Id"] for r in rows] or [0]) + 1, "_version": 1}
                    rows.append(row)
                    if self.collision:
                        self.collision = False
                        raise ActionFailed("409 concurrent winner")
                return copy.deepcopy(row)
            if identity:
                current = next(r for r in rows if r["Id"] == int(identity[1]))
                row = copy.deepcopy(current)
                if name == "Read_Processing_Claim" and self.store.pop("competing_owner", False):
                    current.update(_version=current.get("_version", 1) + 1, RunOwner="other-run")
                return {"d": {**row, "__metadata": {"etag": '"' + str(row.get("_version", 1)) + '"'}}}
            result = list(rows)
            if "(Status eq 'PENDING' or Status eq 'WAITING_CONTENT')" in uri:
                result = [r for r in result if r["Status"] in ("PENDING", "WAITING_CONTENT")]
                uri = uri.replace("(Status eq 'PENDING' or Status eq 'WAITING_CONTENT')", "")
            requisition = re.search(r"RequisitionId eq (\d+)", uri)
            if requisition:
                result = [r for r in result if r.get("RequisitionId") == int(requisition[1])]
            for key, val in re.findall(
                    r"(Title|Status|ProjectNumber|SourceItemnumber|InvoiceNumber|InvoiceDirection) eq '([^']+)'", uri):
                result = [r for r in result if r.get(key) == val]
            if "LastCheckedAt asc" in uri:
                result.sort(key=lambda r: (r.get("LastCheckedAt", ""), r["Id"]))
            else:
                result.sort(key=lambda r: r["Id"])
            top = re.search(r"\$top=(\d+)", uri)
            return {"value": copy.deepcopy(result[:int(top[1])] if top else result)}
        return super().connector(name, inputs)


def fixture(family="PURCHASE_ORDER", name=None, project="925001A"):
    data = store()
    row = add_source(data, "900000 Projects Dubai", project)
    spec = next(s for s in builder.paired.specs() if s["root"] == "900000 Projects Dubai")
    old_id = data["libraries"][0]["Id"]
    data["libraries"][0]["Id"] = spec["id"]
    data["sources"][spec["id"]] = data["sources"].pop(old_id)
    if name:
        old = row["FileRef"]
        row["FileLeafRef"] = name
        row["FileRef"] = old.rsplit("/", 1)[0] + "/" + name
        data["files"][row["FileRef"]] = data["files"].pop(old)
    row["File"]["TimeLastModified"] = row["Modified"]
    key = spec["scope"] + str(row["Id"])
    data["lists"].update({builder.QUEUE: [], builder.REGISTER: []})
    data["fields"][builder.REGISTER] = [{
        "InternalName": "Title", "TypeAsString": "Text", "Required": True,
        "ReadOnlyField": False, "EnforceUniqueValues": True, "Indexed": True,
    }]
    values = {
        "Title": "'" + key + "|v=1.0|m=" + row["Modified"] + "'",
        "SourceRecordKey": "'" + key + "'", "ProjectNumber": "'" + project + "'",
        "SourceLibraryId": "'" + spec["id"] + "'", "SourceLibraryRoot": "'" + spec["root"] + "'",
        "SourceItemId": "'1'", "SourceUniqueId": "'" + row["UniqueId"] + "'",
        "SourceModified": "'" + row["Modified"] + "'", "SourceVersion": "'1.0'",
        "SourceName": "'" + row["FileLeafRef"] + "'", "SourcePath": "'" + row["FileRef"] + "'",
        "SourceDocumentURL": "'" + builder.paired.SOURCE + "/_layouts/15/Doc.aspx?sourcedoc=%7B" +
                             row["UniqueId"] + "%7D&action=default'",
        "DocumentFamily": "'" + family + "'",
    }
    provision = pdf.intake_definition()
    names = list(provision["actions"])
    provision["actions"] = {n: provision["actions"][n]
                            for n in names[:names.index("Initialize_Count") + 1]}
    execute(provision, data)
    # Legacy discovery deliberately excludes Dubai. Dispatch must bridge it.
    sim = ProcessorSimulator(builder.paired.manual(builder.enqueue(values)), data).run()
    if sim.failed:
        raise AssertionError(sim.failed)
    return data, row, values


class DocumentProcessorTests(unittest.TestCase):
    def test_dispatcher_empty_variable_values_are_explicit_expressions(self):
        definition = builder.dispatcher_definition()
        for name, action in builder.paired.walk(definition["actions"]):
            if action["type"] == "SetVariable":
                self.assertNotEqual(action["inputs"]["value"], "", name)
            elif action["type"] == "InitializeVariable":
                for variable in action["inputs"]["variables"]:
                    self.assertNotEqual(variable["value"], "", name)
        reset = dict(builder.paired.walk(definition["actions"]))["Reset_Processor_Job"]
        self.assertEqual(reset["inputs"]["value"], "@string('')")
        self.assertEqual(Expression(reset["inputs"]["value"]).evaluate({}), "")

    def test_connector_trigger_schemas_do_not_use_unsupported_patterns(self):
        for definition in (builder.dispatcher_definition(), builder.pdf.results_definition(),
                           builder.setup_definition()):
            for name, action in builder.paired.walk(definition["actions"]):
                if action["type"] == "ParseJson":
                    def check(value):
                        if isinstance(value, dict):
                            self.assertFalse({"pattern", "patternProperties"} & value.keys(), name)
                            for child in value.values():
                                check(child)
                        elif isinstance(value, list):
                            for child in value:
                                check(child)
                    check(action["inputs"]["schema"])

    def test_content_hash_format_is_enforced_without_schema_pattern(self):
        for digest in ("g" * 64, "A" * 64, "a" * 63 + "\n"):
            with self.subTest(digest=repr(digest)):
                data, _ = self.content_fixture("INVOICE")
                path = next(p for p in data["files"] if p.endswith("/result.json"))
                result = json.loads(data["files"][path])
                result["sha256"] = digest
                data["files"][path] = json.dumps(result).encode()
                sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
                self.assertTrue(sim.failed)
                self.assertNotIn("InvoiceNumber", data["lists"][builder.INVOICES][0])

    def test_pr_item_format_is_enforced_without_schema_pattern(self):
        for item in ("01", "+1", "1x", " 1", "0"):
            with self.subTest(item=item):
                data, _ = self.content_fixture("PURCHASE_REQUISITION")
                path = next(p for p in data["files"] if p.endswith("/result.json"))
                result = json.loads(data["files"][path])
                result["lines"][0]["itemNumber"] = item
                data["files"][path] = json.dumps(result).encode()
                sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
                self.assertTrue(sim.failed)
                self.assertEqual(data["lists"][builder.DEMAND], [])

    def test_cloud_draft4_schema_rejects_incomplete_ready_results(self):
        schema = builder.content_result_schema()
        jsonschema.Draft4Validator.check_schema(schema)
        result = {"schemaVersion": builder.CONTENT_PROTOCOL, "jobId": "example",
                  "outcome": "READY", "message": "Not actually complete"}
        self.assertTrue(list(jsonschema.Draft4Validator(schema).iter_errors(result)))

    def test_ready_pr_schema_rejects_zero_quantity(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        result = json.loads(next(v for p, v in data["files"].items() if p.endswith("/result.json")))
        result["lines"][0]["qty"] = 0
        self.assertTrue(list(jsonschema.Draft4Validator(
            builder.content_result_schema()).iter_errors(result)))

    def test_incomplete_ready_result_cannot_reach_business_writes(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        path = next(p for p in data["files"] if p.endswith("/result.json"))
        result = json.loads(data["files"][path])
        result["header"].pop("requester")
        data["files"][path] = json.dumps(result).encode()
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "FAILED")
        self.assertEqual(data["lists"][builder.DEMAND], [])

    def test_sharepoint_null_optional_invoice_text_is_noop_on_replay(self):
        data, _ = self.content_fixture("INVOICE")
        path = next(p for p in data["files"] if p.endswith("/result.json"))
        result = json.loads(data["files"][path])
        result["header"]["poNumber"] = ""
        data["files"][path] = json.dumps(result).encode()
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        invoice = data["lists"][builder.INVOICES][0]
        invoice["PoNumber"] = None
        invoice["ApprovalState"] = "HUMAN_REVIEWED"
        version = invoice["_version"]
        data["lists"][builder.QUEUE][0]["Status"] = "WAITING_CONTENT"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(invoice["_version"], version)
        self.assertEqual(invoice["ApprovalState"], "HUMAN_REVIEWED")

    def test_moved_source_while_waiting_does_not_publish_old_invoice(self):
        data, source = self.content_fixture("INVOICE")
        source["FileRef"] = source["FileRef"].replace("625003", "625004")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "SUPERSEDED")
        self.assertNotIn("InvoiceNumber", data["lists"][builder.INVOICES][0])

    def test_sharepoint_null_empty_text_demand_replay_is_idempotent(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        demand = data["lists"][builder.DEMAND][0]
        empty_fields = [name for name, value in demand.items() if value == ""]
        self.assertTrue(empty_fields)
        for name in empty_fields:
            demand[name] = None
        demand["MaterialStatus"] = "Approved"
        data["lists"][builder.QUEUE][0]["Status"] = "WAITING_CONTENT"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(len(data["lists"][builder.DEMAND]), 1)
        self.assertEqual(demand["MaterialStatus"], "Approved")

    def test_removed_pr_rows_require_review_instead_of_false_completion(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        old_line = data["lists"][builder.DEMAND][0]
        data["lists"][builder.DEMAND].append({
            **old_line, "Id": 2, "Title": old_line["Title"].rsplit("=", 1)[0] + "=999",
            "SourceItemnumber": "999", "MaterialStatus": "Approved",
        })
        data["lists"][builder.QUEUE][0]["Status"] = "WAITING_CONTENT"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "FAILED")
        self.assertEqual(len(data["lists"][builder.DEMAND]), 2)
        self.assertEqual(data["lists"][builder.DEMAND][1]["MaterialStatus"], "Approved")

    def test_duplicate_result_pr_item_identity_is_rejected_before_lines(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        path = next(p for p in data["files"] if p.endswith("/result.json"))
        result = json.loads(data["files"][path])
        result["lines"].append(copy.deepcopy(result["lines"][0]))
        data["files"][path] = json.dumps(result).encode()
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.DEMAND], [])

    def test_handoff_rebuild_is_idempotent_and_rejects_unknown_wiring(self):
        definition = builder.read_package(ROOT / "packages/releases/ERP_Intake_600000_v1.2.0.zip")
        once = builder.patch_handoff(definition, True)
        self.assertEqual(builder.patch_handoff(once, True), once)
        actions = once["actions"]["TRY_Intake_Orchestration"]["actions"]
        actions["Enqueue_Document_Processing"]["runAfter"] = {}
        with self.assertRaisesRegex(ValueError, "wiring differs"):
            builder.patch_handoff(once, True)

    def test_live_handoff_makes_existing_projects_create_only(self):
        patch = {"type": "OpenApiConnection", "inputs": {
            "host": {"operationId": "PatchItem"}}}
        definition = {"actions": {"TRY_Intake_Orchestration": {"actions": {
            "PROCESS_Eligible_Source": {"runAfter": {}},
            "Project_Maintenance_Upsert": {
                "actions": {"Validate_ERP_Project_After_Create": {"actions": {
                    "Update_ERP_Project_After_Create_Claim": copy.deepcopy(patch),
                    "Set_ERP_Project_ID_After_Create_Claim": {"runAfter": {
                        "Update_ERP_Project_After_Create_Claim": ["Succeeded"]}},
                }}},
                "else": {"actions": {
                    "Update_ERP_Project_Index": copy.deepcopy(patch),
                    "Set_ERP_Project_ID_Existing": {"runAfter": {
                        "Update_ERP_Project_Index": ["Succeeded"]}},
                }},
            },
        }}}}

        patched = builder.patch_handoff(definition, True)
        project = dict(builder.paired.walk(patched["actions"]))["Project_Maintenance_Upsert"]
        existing = project["else"]["actions"]
        after_create = project["actions"]["Validate_ERP_Project_After_Create"]["actions"]
        self.assertNotIn("Update_ERP_Project_Index", existing)
        self.assertNotIn("Update_ERP_Project_After_Create_Claim", after_create)
        self.assertEqual(existing["Set_ERP_Project_ID_Existing"]["runAfter"], {})
        self.assertEqual(after_create["Set_ERP_Project_ID_After_Create_Claim"]["runAfter"], {})

    def test_all_rebuilt_live_intake_packages_reuse_existing_projects(self):
        for spec in builder.paired.specs():
            with self.subTest(library=spec["root"]):
                package = ROOT / "packages/releases" / f"ERP_Intake_{spec['root'][:6]}_v{builder.VERSION}.zip"
                definition = builder.read_package(package)
                project = dict(builder.paired.walk(definition["actions"]))[
                    "Project_Maintenance_Upsert"]
                existing = project["else"]["actions"]
                after_create = project["actions"]["Validate_ERP_Project_After_Create"]["actions"]
                self.assertNotIn("Update_ERP_Project_Index", existing)
                self.assertNotIn("Update_ERP_Project_After_Create_Claim", after_create)

    def content_fixture(self, family):
        archive = ROOT / "samples/requisitions/kaskida" / (
            "Commercial.zip" if family == "INVOICE" else "Procurement (1).zip")
        if not archive.exists():
            self.skipTest("Private sample archive unavailable")
        suffix = "Invoice 402001362.pdf" if family == "INVOICE" else (
            "PR 625003-17 Purchase Requisition Form GDT WAN VERSA.xlsx")
        with zipfile.ZipFile(archive) as z:
            name = next(n for n in z.namelist() if n.endswith("/" + suffix))
            content = z.read(name)
        data, row, _ = fixture(family, suffix, "625003")
        data["files"][row["FileRef"]] = content
        row["File"]["Length"] = str(len(content))
        data["lists"].update({
            "ERP Projects": [{"Id": 7, "Title": "625003", "ProjectNumber": "625003"}],
            builder.REQUISITIONS: [], builder.DEMAND: [], builder.INVOICES: [],
        })
        if family == "INVOICE":
            request = data["lists"][builder.QUEUE][0]
            data["lists"][builder.INVOICES].append({
                "Id": 1, "Title": request["SourceRecordKey"], "ExternalKey": request["SourceRecordKey"],
                "SourceUniqueId": request["SourceUniqueId"], "RecordStatus": "DOCUMENT_ONLY",
                "ValidationState": "UNVERIFIED",
            })
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "WAITING_CONTENT")
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "Houston Operations ERP - ERP Staging"
            staging.mkdir()
            self.assertEqual(run_worker(data, staging, Path(tmp) / "state"), 0)
        return data, row

    def test_real_pr_worker_populates_demand_and_header_without_source_writes(self):
        data, source = self.content_fixture("PURCHASE_REQUISITION")
        before = data["files"][source["FileRef"]]
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "COMPLETED")
        self.assertEqual(len(data["lists"][builder.DEMAND]), 1)
        demand = data["lists"][builder.DEMAND][0]
        self.assertEqual(demand["ProjectId"], 7)
        self.assertGreater(demand["QtyRequested"], 0)
        self.assertTrue(demand["ItemDescription"])
        self.assertTrue(data["lists"][builder.REQUISITIONS][0]["Title"].startswith("PR 625003-"))
        demand["MaterialStatus"] = "Approved"
        data["lists"][builder.QUEUE][0]["Status"] = "WAITING_CONTENT"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(len(data["lists"][builder.DEMAND]), 1)
        self.assertEqual(demand["MaterialStatus"], "Approved")
        self.assertEqual(data["files"][source["FileRef"]], before)

    def test_real_invoice_worker_populates_checked_amounts_and_replay_preserves_approval(self):
        data, _ = self.content_fixture("INVOICE")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "COMPLETED")
        invoice = data["lists"][builder.INVOICES][0]
        self.assertEqual(invoice["RecordStatus"], "EXTRACTED")
        self.assertAlmostEqual(invoice["NetAmount"] + invoice["TaxAmount"], invoice["GrossAmount"], places=2)
        self.assertNotIn("ApprovalState", invoice)
        self.assertNotIn("PaymentState", invoice)
        invoice["ApprovalState"] = "HUMAN_REVIEWED"
        data["lists"][builder.QUEUE][0]["Status"] = "WAITING_CONTENT"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(invoice["ApprovalState"], "HUMAN_REVIEWED")

    def test_manual_invoice_values_are_held_not_overwritten(self):
        data, _ = self.content_fixture("INVOICE")
        data["lists"][builder.INVOICES][0]["GrossAmount"] = 123
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.INVOICES][0]["GrossAmount"], 123)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "FAILED")

    def test_wrong_content_provenance_blocks_business_writes(self):
        data, _ = self.content_fixture("INVOICE")
        path = next(p for p in data["files"] if p.endswith("/result.json"))
        result = json.loads(data["files"][path])
        result["sourcePath"] = result["sourcePath"].replace("625003", "625004")
        data["files"][path] = json.dumps(result).encode()
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertNotIn("InvoiceNumber", data["lists"][builder.INVOICES][0])

    def test_source_changed_while_waiting_cannot_publish_old_invoice(self):
        data, source = self.content_fixture("INVOICE")
        source["Modified"] = "2026-10-19T18:00:00Z"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "SUPERSEDED")
        self.assertNotIn("InvoiceNumber", data["lists"][builder.INVOICES][0])

    def test_duplicate_invoice_number_from_another_source_is_held(self):
        data, _ = self.content_fixture("INVOICE")
        result = json.loads(next(v for p, v in data["files"].items() if p.endswith("/result.json")))
        data["lists"][builder.INVOICES].append({
            "Id": 2, "Title": "other-source", "InvoiceNumber": result["header"]["invoiceNumber"],
            "InvoiceDirection": result["header"]["invoiceDirection"],
        })
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertNotIn("InvoiceNumber", data["lists"][builder.INVOICES][0])

    def test_changed_existing_demand_is_not_overwritten(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        data["lists"][builder.DEMAND][0]["QtyRequested"] = 999
        data["lists"][builder.QUEUE][0]["Status"] = "WAITING_CONTENT"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.DEMAND][0]["QtyRequested"], 999)
        self.assertEqual(len(data["lists"][builder.DEMAND]), 1)

    def test_pr_copy_from_another_source_does_not_duplicate_business_demand(self):
        data, _ = self.content_fixture("PURCHASE_REQUISITION")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        request = {**data["lists"][builder.QUEUE][0], "SourceRecordKey": "OTHER|COPY|2",
                   "SourceDocumentURL": builder.paired.SOURCE + "/copy"}
        content = json.loads(next(v for p, v in data["files"].items() if p.endswith("/result.json")))
        definition = builder.paired.manual({
            "Init_Status": pdf.init("ProcessorStatus", "", "string"),
            "Init_Message": pdf.init("ProcessorMessage", "", "string", after=("Init_Status",)),
            "Import_PR_Copy": {"type": "Scope", "runAfter": {"Init_Message": ["Succeeded"]},
                               "actions": builder.import_pr()},
        })
        sim = ProcessorSimulator(definition, data)
        sim.results["Read_Processing_Claim"] = {"body": {"d": request}}
        sim.results["Parse_Content_Result"] = {"body": content}
        sim.run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(len(data["lists"][builder.DEMAND]), 1)

    def test_release_contains_current_definitions_and_verified_checksums(self):
        with tempfile.TemporaryDirectory() as tmp:
            outputs = builder.build_release(ROOT / "packages/exports/ERPProcurementexport_20261019191246.zip", Path(tmp))
            by_name = {p.name: p for p in outputs}
            for spec in builder.paired.specs():
                name = f"ERP_Intake_{spec['root'][:6]}_v1.2.0.zip"
                expected = builder.patch_handoff(builder.read_package(
                    ROOT / "packages/releases" / name), True)
                self.assertEqual(builder.read_package(by_name[name]), expected)
            self.assertEqual(builder.read_package(by_name["ERP_Processors_Dispatch_v1.2.0.zip"]),
                             builder.dispatcher_definition())
            self.assertEqual(builder.read_package(by_name["ERP_Processors_Setup_v1.2.0.zip"]),
                             builder.setup_definition())
            results = pdf.results_definition()
            results["contentVersion"] = builder.VERSION + ".0"
            self.assertEqual(builder.read_package(by_name["ERP_PDF_Results_v1.2.0.zip"]), results)
            with zipfile.ZipFile(by_name["ERP_Processor_Handoffs_v1.2.0.zip"]) as bundle:
                index = json.loads(bundle.read("PACKAGE_INDEX.json"))
                self.assertFalse(index["tenantAccepted"])
                for name, digest in index["packages"].items():
                    self.assertEqual(hashlib.sha256(bundle.read(name)).hexdigest(), digest)
                for name, digest in index["workerUpdate"].items():
                    self.assertEqual(hashlib.sha256(bundle.read(name)).hexdigest(), digest)
                self.assertIn(b"document_content.py", bundle.read(
                    "ERP_Processor_Worker_Update_v1.2.0.ps1"))
                self.assertIn("sample-grounded", index["scope"])

    def test_competing_claim_etag_prevents_processing_and_owner_release(self):
        data, _, _ = fixture("DRAWING", "drawing.pdf")
        data["competing_owner"] = True
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["RunOwner"], "other-run")
        self.assertEqual(data["lists"][builder.REGISTER], [])

    def test_tracker_is_handed_to_separate_verified_excel_consumer(self):
        data, _, _ = fixture("PURCHASE_ORDER", "PO Tracker Example.xlsx")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "WAITING_TRACKER")
        consumer = builder.tracker_consumer(builder.read_package(
            ROOT / "packages/exports/ERPProcurementexport_20261019191246.zip"))
        all_actions = {n: a for n, _, a in flatten(consumer["actions"])}
        self.assertNotIn("List_Tracker_Files", all_actions)
        self.assertEqual(all_actions["Run_PO_Tracker_Script"]["runAfter"],
                         {"Check_Tracker_After_Copy": ["Succeeded"]})
        self.assertEqual(all_actions["Copy_Tracker_To_Staging"]["inputs"]["parameters"][
            "parameters/destinationDataset"], builder.ERP_SITE)
        self.assertIn("Read_Queued_Tracker_Source", str(all_actions["Newest_Tracker"]))
        self.assertIn("RunOwner", str(all_actions["Check_Tracker_Release"]))

    def test_tracker_wrapper_claims_and_releases_after_importer_outcome(self):
        for failed in (False, True):
            with self.subTest(failed=failed):
                data, _, _ = fixture("PURCHASE_ORDER", "PO Tracker Example.xlsx")
                ProcessorSimulator(builder.dispatcher_definition(), data).run()
                consumer = builder.tracker_consumer(builder.read_package(
                    ROOT / "packages/exports/ERPProcurementexport_20261019191246.zip"))
                # The saved Excel importer is structurally checked separately;
                # exercise its wrapper with a deterministic importer outcome.
                consumer["actions"]["Ensure_Lists"] = builder.compose("Schema checked",
                    after=("List_Schema",))
                consumer["actions"]["Import_Projects"] = builder.compose(
                    "@int('simulated tracker failure')" if failed else "Imported",
                    after=("Claim_Tracker_Request",))
                sim = ProcessorSimulator(consumer, data).run()
                self.assertEqual(bool(sim.failed), failed, sim.failed)
                request = data["lists"][builder.QUEUE][0]
                self.assertEqual(request["Status"], "FAILED" if failed else "COMPLETED")
                self.assertEqual(request["RunOwner"], "")
                if failed:
                    self.assertIn("simulated tracker failure", request["LastError"])

    def test_enqueue_is_durable_and_does_not_reset_terminal_state(self):
        data, _, values = fixture("INVOICE", "Invoice.pdf")
        request = data["lists"][builder.QUEUE][0]
        request["Status"] = "UNSUPPORTED"
        before = copy.deepcopy(request)
        sim = ProcessorSimulator(builder.paired.manual(builder.enqueue(values)), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE], [before])

    def test_conflicting_request_identity_fails(self):
        data, _, values = fixture("INVOICE", "Invoice.pdf")
        data["lists"][builder.QUEUE][0]["SourceRecordKey"] = "other"
        sim = ProcessorSimulator(builder.paired.manual(builder.enqueue(values)), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(len(data["lists"][builder.QUEUE]), 1)

    def test_pr_and_invoice_stage_content_without_fake_completed(self):
        for family, name in (("PURCHASE_REQUISITION", "PR 925001A-001.xlsx"), ("INVOICE", "Invoice.pdf")):
            with self.subTest(family=family):
                data, _, _ = fixture(family, name)
                sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
                self.assertFalse(sim.failed, sim.failed)
                row = data["lists"][builder.QUEUE][0]
                self.assertEqual(row["Status"], "WAITING_CONTENT")
                self.assertEqual(row["RunOwner"], "")
                self.assertEqual(len(data["lists"][builder.REGISTER]), 1)
                self.assertEqual(data["lists"][builder.REGISTER][0]["ValidationState"], "UNVERIFIED")
                for absent in ("ERP Material Demand Lines", "ERP Invoices", "ERP PO Lines"):
                    self.assertNotIn(absent, data["lists"])

    def test_content_worker_preserves_multi_letter_project_suffix(self):
        data, _, _ = fixture("PURCHASE_REQUISITION", "PR 925001AB-1.xlsx", "925001AB")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "Houston Operations ERP - ERP Staging"
            staging.mkdir()
            self.assertEqual(run_worker(data, staging, Path(tmp) / "state"), 0)
        result = json.loads(next(v for p, v in data["files"].items() if p.endswith("/result.json")))
        self.assertEqual(result["projectNumber"], "925001AB")
        self.assertEqual(result["outcome"], "NEEDS_REVIEW")

    def test_document_register_is_versioned_idempotent_metadata(self):
        data, _, _ = fixture("DRAWING", "drawing.pdf")
        for _ in range(2):
            sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
            self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "REGISTERED")
        self.assertEqual(len(data["lists"][builder.REGISTER]), 1)
        self.assertEqual(data["lists"][builder.REGISTER][0]["RecordStatus"], "DOCUMENT_ONLY")

    def test_changed_source_is_superseded_without_wrong_version_registration(self):
        data, row, _ = fixture("DRAWING", "drawing.pdf")
        row["Modified"] = "2026-10-19T17:30:00Z"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "SUPERSEDED")
        self.assertEqual(data["lists"][builder.REGISTER], [])

    def test_failed_register_releases_owner_and_preserves_request_for_retry(self):
        data, _, _ = fixture("DRAWING", "drawing.pdf")
        data["deny_register"] = True
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "FAILED")
        self.assertEqual(data["lists"][builder.QUEUE][0]["RunOwner"], "")
        self.assertIn("403", data["lists"][builder.QUEUE][0]["LastError"])
        data["deny_register"] = False
        data["lists"][builder.QUEUE][0]["Status"] = "PENDING"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "REGISTERED")

    def test_existing_owner_never_stolen(self):
        data, _, _ = fixture("DRAWING", "drawing.pdf")
        data["lists"][builder.QUEUE][0]["RunOwner"] = "still-active-old-run"
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["RunOwner"], "still-active-old-run")
        self.assertEqual(data["lists"][builder.REGISTER], [])

    def test_dubai_queue_to_binary_staging_to_real_worker_to_results_feedback(self):
        data, source, _ = fixture()
        digest = hashlib.sha256(data["files"][source["FileRef"]]).hexdigest()
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        request = data["lists"][builder.QUEUE][0]
        self.assertEqual(request["Status"], "WAITING_WORKER")
        self.assertEqual(len(data["lists"][pdf.QUEUE]), 1)
        job = data["lists"][pdf.QUEUE][0]
        input_path = job["JobFolder"] + "/input.pdf"
        self.assertEqual(data["files"][input_path], data["files"][source["FileRef"]])
        manifest = json.loads(data["files"][job["JobFolder"] + "/manifest.json"])
        self.assertEqual(manifest["sourceLibraryRoot"], "/sites/SystemsIntegrationProjects/900000 Projects Dubai")
        with tempfile.TemporaryDirectory() as tmp:
            staging = Path(tmp) / "Houston Operations ERP - ERP Staging"
            staging.mkdir()
            self.assertEqual(run_worker(data, staging, Path(tmp) / "state"), 0)
        execute(pdf.results_definition(), data)
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(request["Status"], "NEEDS_REVIEW")
        self.assertEqual(len(data["lists"][pdf.REVIEWS]), 1)
        self.assertNotIn("ERP PO Lines", data["lists"])
        self.assertEqual(hashlib.sha256(data["files"][source["FileRef"]]).hexdigest(), digest)
        self.assertTrue(all(method == "GET" for site, method, _ in data["calls"]
                            if site == builder.paired.SOURCE))

    def test_worker_failure_updates_request_not_completed(self):
        data, _, _ = fixture()
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        data["lists"][pdf.QUEUE][0].update(JobState="WorkerFailed", ResultMessage="Input corrupt")
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(data["lists"][builder.QUEUE][0]["Status"], "FAILED")

    def test_waiting_rotation_does_not_starve_later_results(self):
        data, _, _ = fixture()
        ProcessorSimulator(builder.dispatcher_definition(), data).run()
        request = data["lists"][builder.QUEUE][0]
        for i in range(2, 5):
            data["lists"][builder.QUEUE].append({**request, "Id": i, "Title": request["Title"] + str(i),
                                                "LastCheckedAt": "1900-01-01T00:00:00Z"})
        sim = ProcessorSimulator(builder.dispatcher_definition(), data).run()
        self.assertFalse(sim.failed, sim.failed)
        checked = [r["Id"] for r in data["lists"][builder.QUEUE]
                   if r["LastCheckedAt"] == data["now"]]
        self.assertIn(4, checked)

    def test_setup_rerun_and_types(self):
        data, _, _ = fixture("DRAWING", "drawing.pdf")
        # Setup sees the already-created queue from the fixture; provision fields.
        data["fields"][builder.QUEUE] = [{
            "InternalName": "Title", "TypeAsString": "Text", "Required": True,
            "ReadOnlyField": False, "EnforceUniqueValues": True, "Indexed": True,
        }]
        contract = next(s for s in json.loads((ROOT / "ERP_Portal_Schema.json").read_text())["lists"]
                        if s["title"] == builder.REGISTER)
        data["fields"][builder.REGISTER].extend({
            "InternalName": s["name"], "TypeAsString": s["expectedType"],
            "Required": False, "ReadOnlyField": False, "Indexed": False,
        } for s in contract["fields"])
        for spec in builder.setup_definition()["actions"]["Validate_Business_Fields"]["foreach"]:
            title = spec["title"]
            data["lists"].setdefault(title, [])
            data["fields"].setdefault(title, []).append({
                "InternalName": spec["name"], "TypeAsString": spec["type"],
                "Required": spec["name"] == "Title", "ReadOnlyField": False,
                "EnforceUniqueValues": spec["name"] == "Title", "Indexed": spec["name"] == "Title",
                "LookupList": spec["lookup"],
            })
        for _ in range(2):
            sim = ProcessorSimulator(builder.setup_definition(), data).run()
            self.assertFalse(sim.failed, sim.failed)
            self.assertIn("Processor_Setup_Complete", sim.results)
        names = [f["InternalName"] for f in data["fields"][builder.QUEUE]]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(data["lists"][builder.QUEUE]), 1)

    def test_handoffs_precede_replay_skip_and_preserve_triggers(self):
        for name, live in (("ERP_Intake_600000_v1.2.0.zip", True),
                           ("ERP_Reconciliation_v1.2.0.zip", False)):
            old = builder.read_package(ROOT / "packages/releases" / name)
            patched = builder.patch_handoff(old, live)
            self.assertEqual(old["triggers"], patched["triggers"])
            actions = dict((n, a) for n, _, a in flatten(patched["actions"]))
            next_action = "PROCESS_Eligible_Source" if live else "Count_Pilot_Record_Processed"
            self.assertEqual(actions[next_action]["runAfter"], {"Enqueue_Document_Processing": ["Succeeded"]})
            self.assertEqual(actions["Enqueue_Document_Processing"]["runAfter"],
                             {"Ensure_Invoice_Register": ["Succeeded"]})
            self.assertNotIn("Continue Processing", str(actions["Enqueue_Document_Processing"]["expression"]))

    def test_graph_expression_syntax_and_source_boundaries(self):
        for definition in (builder.setup_definition(), builder.dispatcher_definition(),
                           builder.tracker_consumer(builder.read_package(
                               ROOT / "packages/exports/ERPProcurementexport_20261019191246.zip")),
                           builder.patch_handoff(builder.read_package(ROOT / "packages/releases/ERP_Intake_600000_v1.2.0.zip"), True),
                           builder.patch_handoff(builder.read_package(ROOT / "packages/releases/ERP_Reconciliation_v1.2.0.zip"), False)):
            pairs = list(flatten(definition["actions"]))
            names = [n for n, _, _ in pairs]
            self.assertEqual(len(names), len(set(names)))
            self.assertLessEqual(len(names), 450)
            refs = re.findall(r"(?:body|outputs|items|actions|result)\('([^']+)'\)", json.dumps(definition))
            self.assertFalse(set(refs) - set(names), set(refs) - set(names))

            def check(actions, depth=0):
                self.assertLessEqual(depth, 8)
                completed, pending = set(), dict(actions)
                while pending:
                    ready = [n for n, a in pending.items() if set(a.get("runAfter", {})) <= completed]
                    self.assertTrue(ready, pending.keys())
                    for n in ready:
                        a = pending.pop(n)
                        completed.add(n)
                        check(a.get("actions", {}), depth + 1)
                        check(a.get("else", {}).get("actions", {}), depth + 1)
            check(definition["actions"])

            def syntax(v):
                if isinstance(v, dict):
                    for c in v.values():
                        syntax(c)
                elif isinstance(v, list):
                    for c in v:
                        syntax(c)
                elif isinstance(v, str) and v.startswith("@") and not v.startswith("@{"):
                    self.assertLessEqual(len(v), 8192)
                    Expression(v)
            syntax(definition)
            for name, _, action in pairs:
                if action["type"] == "OpenApiConnection":
                    p = action["inputs"]["parameters"]
                    if p.get("dataset") == builder.paired.SOURCE:
                        operation = action["inputs"]["host"]["operationId"]
                        if operation == "CopyFileAsync":
                            self.assertEqual(p["parameters/destinationDataset"], builder.ERP_SITE)
                            self.assertEqual(p["parameters/destinationFolderPath"], "/ERP Staging")
                        else:
                            self.assertTrue(operation == "HttpRequest" or operation.startswith("Get"))
                        self.assertEqual(p.get("parameters/method", "GET"), "GET", name)
                    elif p.get("dataset"):
                        self.assertEqual(p["dataset"], builder.ERP_SITE)
                    else:
                        self.assertIn("d1f286d1-90a5-4906-9760-756acc4eb537", p["source"])


if __name__ == "__main__":
    unittest.main()
