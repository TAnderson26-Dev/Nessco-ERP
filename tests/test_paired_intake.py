"""Offline behavioral tests; these do not certify a tenant import."""

import copy
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from urllib.parse import quote
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/harness"))

import build_paired_intake as builder
from tests import test_flow1_intake as flow1
from tests.test_flow2_backfill import Expression, flatten
from po_automation_simulator import PdfSimulator
from flow4_simulator import ActionFailed


class PairedSimulator(PdfSimulator):
    def __init__(self, definition, *, rows=None, conflict=False, denied=False):
        super().__init__(definition, {"lists": {}, "now": "2026-10-21T16:00:00Z"})
        self.rows = copy.deepcopy(rows or [])
        self.calls = []
        self.conflict, self.denied = conflict, denied
        self.trigger = {"library": "600000 Projects"}
        self.editor = {"Id": 17, "Title": "Observed editor", "EMail": "editor@example.invalid"}
        self.fields = {}
        self.cursors = [{"Id": 1, "Title": "SI_PROJECTS_600000", "LastItemID": 5000,
                         "RunOwner": "active-run|2026-10-01T00:00:00Z"}]
        self.results["Source_Contract"] = {
            "outputs": next(e for e in builder.specs() if e["root"] == "600000 Projects")}

    def call(self, name, values):
        extensions = {
            "toUpper": lambda text: text.upper(),
            "trim": lambda text: text.strip(),
            "indexOf": lambda text, marker: text.find(marker),
            "substring": self.substring,
            "uriComponent": lambda text: quote(text, safe=""),
            "triggerBody": lambda: self.trigger,
            "triggerOutputs": lambda: self.trigger,
            "actions": lambda action: self.results.get(action, {"status": "Skipped"}),
            "outputs": lambda action: self.results.get(action, {}).get("outputs"),
        }
        return extensions[name](*values) if name in extensions else super().call(name, values)

    @staticmethod
    def substring(text, start, *size):
        if start < 0 or start >= len(text):
            raise ActionFailed("substring start index must be less than string length")
        if size and (size[0] < 0 or start + size[0] > len(text)):
            raise ActionFailed("substring length out of range")
        return text[start:start + size[0]] if size else text[start:]

    def connector(self, name, inputs):
        p = self.evaluate(inputs["parameters"])
        site, method, uri = p["dataset"], p["parameters/method"], p["parameters/uri"]
        self.calls.append((name, site, method, uri))
        if site == builder.SOURCE:
            if method != "GET":
                raise AssertionError("Source mutation")
            return {"Id": 50873, "Modified": "2026-10-21T15:00:00Z", "Editor": self.editor}
        if site != builder.ERP_SITE:
            raise AssertionError("Unapproved destination")
        if builder.LOG_ID in uri or builder.INVOICE_ID in uri and "/fields" in uri:
            if method == "POST":
                body = self.evaluate(p["parameters/body"])
                if isinstance(body, str):
                    body = json.loads(body)
                xml = body["parameters"]["SchemaXml"]
                field_name = re.search(r' Name="([^"]+)"', xml)[1]
                if field_name in self.fields:
                    raise ActionFailed("409 field already exists")
                self.fields[field_name] = {
                    "InternalName": field_name, "TypeAsString": "URL" if 'Type="URL"' in xml else "Text",
                    "Required": False, "ReadOnlyField": False,
                }
                return {}
            match = re.search(r"getbyinternalnameortitle\('([^']+)'\)", uri)
            if match:
                return self.fields[match[1]]
            fields = list(self.fields.values())
            if "InternalName eq 'SourceDocumentURL'" in uri:
                fields = [f for f in fields if f["InternalName"] == "SourceDocumentURL"]
            return {"value": copy.deepcopy(fields)}
        if builder.CONTROL_ID in uri:
            if method == "POST":
                self.cursors.append({**self.evaluate(p["parameters/body"]), "Id": len(self.cursors) + 1})
                return {}
            token = re.search(r"Title eq '([^']+)'", uri)[1]
            return {"value": [r for r in self.cursors if r["Title"] == token]}
        if builder.INVOICE_ID in uri:
            if method == "POST":
                if self.denied:
                    raise ActionFailed("403 invoice write denied")
                row = {**self.evaluate(p["parameters/body"]), "Id": len(self.rows) + 1}
                self.rows.append(row)
                if self.conflict:
                    raise ActionFailed("409 concurrent winner")
                return row
            key = re.search(r"Title eq '([^']+)'", uri)[1]
            return {"value": [r for r in self.rows if r["Title"] == key]}
        raise AssertionError((name, uri))

    def run_if(self, name, action):
        if not isinstance(action["expression"], dict):
            return super().run_if(name, action)

        def evaluate(expression):
            if not isinstance(expression, dict):
                return self.evaluate(expression)
            operator, operands = next(iter(expression.items()))
            return self.call(operator, [evaluate(v) for v in operands])
        return self.run_group(action["actions"] if evaluate(action["expression"])
                              else action.get("else", {}).get("actions", {}))


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell required for canonical fixtures")
class PairedIntakeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture = type("PairedLiveFixture", (flow1.LiveIntakeTests,), {})
        fixture.setUpClass()
        cls.addClassCleanup(fixture.doClassCleanups)
        cls.original = copy.deepcopy(fixture.definition)
        trigger = next(iter(cls.original["triggers"].values()))
        trigger["recurrence"] = {"frequency": "Minute", "interval": 5}
        trigger["evaluatedRecurrence"] = copy.deepcopy(trigger["recurrence"])
        trigger["runtimeConfiguration"] = {"concurrency": {"runs": 3}}
        cls.recon_original = builder.reconciliation_baseline(
            ROOT / "packages/exports/ERPReconciliationStarter_20261013183727.zip")
        cls.live = builder.live_definition(cls.original, builder.specs()[0])
        cls.recon = builder.recon_definition(cls.recon_original)

    def test_graph_references_limits_and_expression_syntax(self):
        for definition in (self.live, self.recon, builder.setup_definition()):
            pairs = list(flatten(definition["actions"]))
            names = [n for n, _, _ in pairs]
            self.assertEqual(len(names), len(set(names)))
            self.assertLessEqual(len(names), 450)
            refs = re.findall(r"(?:outputs|body|actions|items)\('([^']+)'\)", json.dumps(definition))
            self.assertFalse(set(refs) - set(names), set(refs) - set(names))

            def check(actions, depth=0):
                self.assertLessEqual(depth, 8)
                pending, completed = dict(actions), set()
                while pending:
                    ready = [n for n, a in pending.items() if set(a.get("runAfter", {})) <= completed]
                    self.assertTrue(ready, pending.keys())
                    for name in ready:
                        action = pending.pop(name)
                        completed.add(name)
                        self.assertLessEqual(len(name), 80)
                        check(action.get("actions", {}), depth + 1)
                        check(action.get("else", {}).get("actions", {}), depth + 1)

            def syntax(value):
                if isinstance(value, dict):
                    for child in value.values():
                        syntax(child)
                elif isinstance(value, list):
                    for child in value:
                        syntax(child)
                elif isinstance(value, str) and value.startswith("@") and not value.startswith("@{"):
                    self.assertLessEqual(len(value), 8192)
                    Expression(value)
            check(definition["actions"])
            syntax(definition["actions"])

    def test_trigger_settings_preserved_and_cross_library_keys_distinct(self):
        before = copy.deepcopy(self.original)
        keys = []
        for entry in builder.specs():
            definition = builder.live_definition(self.original, entry)
            trigger = next(iter(definition["triggers"].values()))
            expected = copy.deepcopy(next(iter(self.original["triggers"].values())))
            expected["inputs"]["parameters"]["table"] = entry["id"]
            self.assertEqual(trigger, expected)
            actions = dict((n, a) for n, _, a in flatten(definition["actions"]))
            sim = PairedSimulator(builder.manual({}))
            sim.results["Source_Contract"]["outputs"] = entry
            sim.results["Source_Item_ID"] = {"outputs": "50873"}
            keys.append(sim.evaluate(actions["Source_Record_Key"]["inputs"]))
        self.assertEqual(len(set(keys)), 13)
        self.assertIn("SI_PROJECTS|600000_PROJECTS|50873", keys)
        self.assertEqual(self.original, before)

    def test_suffixes_urls_and_library_relative_paths(self):
        sim = PairedSimulator(builder.manual({}))
        for root, folder in (("525000 Projects", "525004A - Alpha"),
                             ("525000 Projects", "525004B - Beta"),
                             ("524000 Projects", "524000X - Custom"),
                             ("700000 Projects", "719001B - Project"),
                             ("900000 Projects Dubai", "925001A - Dubai")):
            sim.results["Source_Contract"]["outputs"] = next(e for e in builder.specs() if e["root"] == root)
            for path in (root + "/" + folder + "/Procurement/", folder + "/Procurement/",
                         "/sites/SystemsIntegrationProjects/" + root.upper() + "/" + folder + "/"):
                sim.variables["path"] = path
                actual = sim.evaluate("@" + builder.project_folder("variables('path')"))
                self.assertEqual(actual, folder)
                sim.variables["folder"] = actual
                self.assertEqual(sim.evaluate("@" + builder.project_token("variables('folder')")),
                                 folder.split(" ")[0])
                self.assertEqual(sim.evaluate("@" + builder.project_url("variables('folder')")),
                                 builder.SOURCE + "/" + quote(root, safe="") + "/" + quote(folder, safe=""))
        for invalid in ("", "a", "-12345", "12345", "5250041", "525004$", "Procurement"):
            sim.variables["folder"] = invalid
            self.assertEqual(sim.evaluate("@" + builder.project_token("variables('folder')")), "")
        sim.results["Source_Contract"]["outputs"] = next(
            e for e in builder.specs() if e["root"] == "600000 Projects")
        for path, expected in (("", ""), ("/", ""), ("600000 Projects/", ""),
                               ("/sites/SystemsIntegrationProjects/600000 Projects/", ""),
                               ("625003", "625003")):
            sim.variables["path"] = path
            self.assertEqual(sim.evaluate("@" + builder.project_folder("variables('path')")), expected)

    def test_live_and_recon_project_parser_parity(self):
        live = dict((n, a) for n, _, a in flatten(self.live["actions"]))
        recon = dict((n, a) for n, _, a in flatten(self.recon["actions"]))
        sim = PairedSimulator(builder.manual({}))
        for folder in ("525004A - Alpha", "525004B - Beta", "625003 - BP Kaskida", ""):
            sim.results["Project_Folder_Source_Name"] = {"outputs": folder}
            sim.item_stack.append({"projectFolderSourceName": folder})
            self.assertEqual(sim.evaluate(live["Project_Number_From_Folder"]["inputs"]),
                sim.evaluate(recon["Select_Discovery_Project_Identity"]["inputs"]["select"]["projectNumberFromFolder"]))
            sim.item_stack.pop()

    def test_reported_kaskida_folder_and_bare_six_digit_token(self):
        sim = PairedSimulator(builder.manual({}))
        sim.variables["folder"] = "625003 - Seatrium (SG) PTE Ltd -  BP Kaskida"
        self.assertEqual(sim.evaluate("@" + builder.project_token("variables('folder')")), "625003")
        for folder in ("625003", "525004A", "", "a"):
            sim.variables["folder"] = folder
            self.assertEqual(sim.evaluate("@" + builder.project_token("variables('folder')")),
                             folder if len(folder) >= 6 else "")

    def test_complete_discovery_and_pr_identity_for_every_library(self):
        actions = dict((n, a) for n, _, a in flatten(self.recon["actions"]))
        live = dict((n, a) for n, _, a in flatten(self.live["actions"]))
        selects = ("Select_Discovery_Base", "Select_Discovery_Project_Context",
                   "Select_Discovery_Project_Identity", "Select_Discovery_Derived_Context",
                   "Select_Discovery_Classification", "Select_Discovery_Records")
        for entry in builder.specs():
            for filename, expected in (("PR 525004A-001.xlsx", "PR 525004A-001"),
                                       ("PR 525004A-001 & 002.xlsx", ""),
                                       ("PR 525004B-001.xlsx", "")):
                sim = PairedSimulator(builder.manual({}))
                sim.results["Source_Contract"]["outputs"] = entry
                row = {
                    "sourceScope": entry["scope"], "sourceScopeToken": entry["token"],
                    "sourceItemId": "50873", "fileName": filename,
                    "sourcePath": entry["root"] + "/525004A - Alpha/Procurement/Open/",
                    "sourceModified": "2026-10-21T15:00:00Z", "sourceVersion": "1.0",
                    "sourceUniqueId": flow1.GUID, "sourceRawLink": builder.SOURCE + "/a.xlsx",
                }
                for name in selects:
                    sim.item_stack.append(row)
                    row = sim.evaluate(actions[name]["inputs"]["select"])
                    sim.item_stack.pop()
                self.assertEqual(row["projectNumber"], "525004A")
                self.assertEqual(row["sourceRecordKey"], entry["scope"] + "50873")
                self.assertEqual(row["requisitionNumberCandidate"], expected)
                self.assertEqual(row["sourceScope"], entry["token"])
                sim.variables["Project Number Candidate"] = "525004A"
                sim.results.update({
                    "Source_File_Name_Lower": {"outputs": filename.lower()},
                    "Transaction_PR_Candidate": {"outputs": ""},
                })
                for name in ("Requisition_Number_Raw_From_File", "Requisition_Number_Unverified",
                             "Requisition_Number_Candidate"):
                    sim.results[name] = {"outputs": sim.evaluate(live[name]["inputs"])}
                self.assertEqual(sim.results["Requisition_Number_Candidate"]["outputs"], expected)

    def test_editor_snapshot_is_not_a_claim_about_triggering_user(self):
        for mode in ("LIVE", "RECONCILIATION"):
            for editor, stamp, expected in (
                ({"Id": 17, "Title": "Observed editor", "EMail": "editor@example.invalid"},
                 "2026-10-21T15:00:00Z", mode + "_SOURCE_STATE_MATCH"),
                ({"Id": 18, "Title": "Automation service", "EMail": "service@example.invalid"},
                 "2026-10-21T14:00:00Z", mode + "_SOURCE_STATE_DIFFERS"),
                (None, "2026-10-21T15:00:00Z", "EDITOR_UNAVAILABLE"),
                ({"Id": 17, "Title": "Observed editor", "EMail": ""},
                 "2026-10-21T15:00:00.0000000Z", mode + "_SOURCE_STATE_MATCH"),
                ({"Id": 17, "Title": "Observed editor", "EMail": ""},
                 "", mode + "_SOURCE_TIME_UNAVAILABLE"),
            ):
                definition = builder.manual(builder.actor_actions("50873", "'" + stamp + "'", mode))
                sim = PairedSimulator(definition)
                sim.editor = editor
                sim.run()
                self.assertFalse(sim.failed)
                observed = sim.results["Source_Editor_Observation"]["outputs"]
                self.assertEqual(observed["SourceEditorBasis"], expected)
                self.assertEqual(observed["SourceEditorName"], editor["Title"] if editor else "")
                self.assertTrue(all(method == "GET" for _, _, method, _ in sim.calls))

    def test_old_lock_is_not_stolen_and_each_library_has_own_cursor(self):
        actions = dict((n, a) for n, _, a in flatten(self.recon["actions"]))
        context = {"body": {"Read_Backfill_Checkpoint": {"d": {
            "Title": "SI_PROJECTS_525000", "LastItemID": 5000, "__metadata": {"etag": '"7"'},
            "RunOwner": "still-throttled|2020-01-01T00:00:00Z",
        }}}, "outputs": {"Source_Contract": next(e for e in builder.specs() if e["root"] == "525000 Projects")}}
        expression = Expression(actions["Validate_Checkpoint_Format"]["expression"])
        self.assertFalse(expression.evaluate(context))
        context["body"]["Read_Backfill_Checkpoint"]["d"]["RunOwner"] = ""
        self.assertTrue(expression.evaluate(context))
        context["body"]["Read_Backfill_Checkpoint"]["d"]["Title"] = "SI_PROJECTS_600000"
        self.assertFalse(expression.evaluate(context))
        self.assertEqual(self.recon["triggers"]["manual"]["kind"], "Button")
        self.assertEqual(actions["Get_SI_Projects_Files"]["inputs"]["parameters"]["$top"], 50)
        self.assertNotIn("FSObjType", actions["Get_SI_Projects_Files"]["inputs"]["parameters"]["$filter"])

    def test_replay_does_not_skip_missing_invoice_registration(self):
        live = self.live["actions"]["TRY_Intake_Orchestration"]["actions"]
        self.assertEqual(live["Ensure_Invoice_Register"]["runAfter"], {"Replay_Protection_State": ["Succeeded"]})
        self.assertNotIn("Continue Processing", str(live["Ensure_Invoice_Register"]["expression"]))
        self.assertEqual(live["PROCESS_Eligible_Source"]["runAfter"], {"Ensure_Invoice_Register": ["Succeeded"]})
        recon = dict((n, a) for n, _, a in flatten(self.recon["actions"]))
        self.assertEqual(recon["Count_Pilot_Record_Processed"]["runAfter"], {"Ensure_Invoice_Register": ["Succeeded"]})
        self.assertEqual(recon["Find_Pilot_Intake_Event"]["runAfter"], {"Count_Pilot_Record_Processed": ["Succeeded"]})

    def test_connected_live_classification_registers_invoice_despite_success_replay(self):
        actions = self.live["actions"]["TRY_Intake_Orchestration"]["actions"]
        sim = PairedSimulator(builder.manual({}))
        sim.results["Source_Contract"]["outputs"] = self.live["actions"]["Source_Contract"]["inputs"]
        for name, action in self.live["actions"].items():
            if action["type"] == "InitializeVariable":
                self.assertEqual(sim.run_action(name, action), "Succeeded")
        values = {
            "Source_File_Name": "Invoice 123.pdf", "Source_File_Name_Lower": "invoice 123.pdf",
            "Source_File_Name_Tokens": ["invoice", "123", "pdf"], "File_Extension": "pdf",
            "Source_Path": "518000 Projects/525004A - Alpha/Commercial/Invoicing/",
            "Source_Path_Lower": "518000 projects/525004a - alpha/commercial/invoicing/",
            "Source_Record_Key": "SI_PROJECTS|518000_PROJECTS|50873",
            "Source_Event_Key": "SI_PROJECTS|518000_PROJECTS|50873|v=1.0|m=2026-10-21T15:00:00Z",
            "Source_File_GUID": flow1.GUID, "Source_Link": builder.SOURCE + "/a.pdf",
            "Source_Modified": "2026-10-21T15:00:00Z", "Source_Version": "1.0",
        }
        sim.results.update({name: {"outputs": value} for name, value in values.items()})
        self.assertEqual(sim.run_action("Resolve_Source_Context", actions["Resolve_Source_Context"]), "Succeeded")
        self.assertEqual(sim.variables["Document Family"], "INVOICE")
        self.assertEqual(sim.variables["Project Number Candidate"], "525004A")
        # The protected successful receipt stops maintenance, not the missing
        # invoice registration that is now sequenced before that branch.
        sim.variables["Continue Processing"] = False
        self.assertEqual(sim.run_action("Ensure_Invoice_Register", actions["Ensure_Invoice_Register"]), "Succeeded")
        self.assertEqual(sim.run_action("PROCESS_Eligible_Source", actions["PROCESS_Eligible_Source"]), "Succeeded")
        self.assertEqual(len(sim.rows), 1)
        self.assertEqual(sim.rows[0]["ProjectNumber"], "525004A")
        self.assertFalse(sim.failed, sim.failed)

    def test_setup_is_rerunnable_and_preserves_existing_cursor_and_owner(self):
        sim = PairedSimulator(builder.setup_definition()).run()
        self.assertFalse(sim.failed, sim.failed)
        before = copy.deepcopy(sim.cursors)
        self.assertEqual(len(sim.cursors), 13)
        self.assertEqual(sim.cursors[0]["LastItemID"], 5000)
        self.assertTrue(sim.cursors[0]["RunOwner"].startswith("active-run"))
        self.assertEqual(set(sim.fields), set(builder.ACTOR_FIELDS) | {"SourceDocumentURL"})
        sim.run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(sim.cursors, before)
        self.assertIn("Setup_Complete", sim.results)

    def test_schema_mismatch_blocks_before_business_processing(self):
        sim = PairedSimulator(builder.setup_definition())
        sim.fields["SourceEditorName"] = {
            "InternalName": "SourceEditorName", "TypeAsString": "User",
            "Required": False, "ReadOnlyField": False,
        }
        sim.run()
        self.assertTrue(sim.failed)
        self.assertNotIn("Setup_Complete", sim.results)

    def test_source_write_boundary_and_no_properties_page_links(self):
        for definition in (self.live, self.recon, builder.setup_definition()):
            self.assertNotIn("DispForm.aspx", json.dumps(definition))
            for name, _, action in flatten(definition["actions"]):
                if action["type"] != "OpenApiConnection":
                    continue
                p = action["inputs"]["parameters"]
                if p["dataset"] == builder.SOURCE:
                    self.assertIn(action["inputs"]["host"]["operationId"], ("HttpRequest", "GetFileItems"))
                    self.assertEqual(p.get("parameters/method", "GET"), "GET", name)
                else:
                    self.assertEqual(p["dataset"], builder.ERP_SITE, name)

    def test_update_package_preserves_identity_and_connection_mapping(self):
        starter = ROOT / "packages/releases/ERP_Reconciliation_SI_Projects_v0.3.1_REPAIR_PILOT.zip"
        before = starter.read_bytes()
        with zipfile.ZipFile(starter) as z:
            name = next(n for n in z.namelist() if n.endswith("/definition.json"))
            original = json.loads(z.read(name))
            mapping = json.loads(z.read(name.replace("definition.json", "connectionsMap.json")))
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "paired.zip"
            builder.package(starter, output, self.recon, "Paired test", update=True)
            with zipfile.ZipFile(output) as z:
                self.assertIsNone(z.testzip())
                actual = json.loads(z.read(name))
                manifest = json.loads(z.read("manifest.json"))
                self.assertEqual(actual["name"], original["name"])
                self.assertEqual(actual["id"], original["id"])
                self.assertEqual(actual["properties"]["definition"], self.recon)
                self.assertEqual(json.loads(z.read(name.replace("definition.json", "connectionsMap.json"))), mapping)
                self.assertEqual(manifest["resources"][name.split("/")[-2]]["suggestedCreationType"], "Update")
        self.assertEqual(starter.read_bytes(), before)


class InvoiceRegistrationTests(unittest.TestCase):
    def definition(self):
        return builder.manual(builder.invoice_actions({
            "key": "'SI_PROJECTS|525000_PROJECTS|50873'", "project": "'525004A'",
            "guid": "'480c21a4-d039-4936-8b28-51e08af5a7bc'", "version": "'1.0'",
            "path": "'525000 Projects/525004A - Alpha/Commercial/'",
            "modified": "'2026-10-21T15:00:00Z'",
            "url": "'" + builder.SOURCE + "/_layouts/15/Doc.aspx?sourcedoc=%7B"
                   "480c21a4-d039-4936-8b28-51e08af5a7bc%7D&action=default'",
        }))

    def test_connected_create_and_replay_never_invent_financial_data(self):
        sim = PairedSimulator(self.definition()).run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(len(sim.rows), 1)
        row = copy.deepcopy(sim.rows[0])
        self.assertEqual(row["ProjectNumber"], "525004A")
        self.assertEqual(row["RecordStatus"], "DOCUMENT_ONLY")
        self.assertEqual(row["ValidationState"], "UNVERIFIED")
        for absent in ("GrossAmount", "NetAmount", "TaxAmount", "ApprovalState", "PaymentState", "InvoiceNumber"):
            self.assertNotIn(absent, row)
        sim.run()
        self.assertEqual(sim.rows, [row])
        self.assertEqual(sum(method == "POST" for _, _, method, _ in sim.calls), 1)

    def test_financial_and_approval_values_on_existing_row_are_untouched(self):
        sim = PairedSimulator(self.definition()).run()
        sim.rows[0].update(GrossAmount=1250, ApprovalState="APPROVED", PaymentState="PAID")
        before = copy.deepcopy(sim.rows)
        sim.run()
        self.assertEqual(sim.rows, before)

    def test_denied_create_does_not_report_registered(self):
        sim = PairedSimulator(self.definition(), denied=True).run()
        self.assertTrue(sim.failed)
        self.assertEqual(sim.rows, [])
        self.assertNotIn("Invoice_Registration_Result", sim.results)

    def test_concurrent_winner_is_read_and_identity_verified(self):
        sim = PairedSimulator(self.definition(), conflict=True).run()
        self.assertEqual(len(sim.rows), 1)
        self.assertEqual(sim.results["Validate_Resolved_Invoice_Identity"]["status"], "Succeeded")
        # A rerun is still idempotent after the first request's uncertain outcome.
        sim.conflict = False
        sim.run()
        self.assertEqual(len(sim.rows), 1)

    def test_wrong_identity_collision_fails_instead_of_success_fallback(self):
        row = {"Title": "SI_PROJECTS|525000_PROJECTS|50873", "ExternalKey": "different",
               "SourceSystem": "Other source"}
        sim = PairedSimulator(self.definition(), rows=[row]).run()
        self.assertTrue(sim.failed)
        self.assertNotIn("Invoice_Registration_Result", sim.results)


if __name__ == "__main__":
    unittest.main()
