"""Connected offline checks for the manual ERP inventory contract."""

import copy
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/harness"))
import build_site_inventory_flow as builder
from po_automation_simulator import PdfSimulator
from flow4_simulator import ActionFailed


def walk(actions):
    for name, action in actions.items():
        yield name, action
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


class InventorySimulator(PdfSimulator):
    def __init__(self, contract=None, external=False, denied=False, endless=False,
                 mode=None, lists=None, catalog=None):
        super().__init__(contract or builder.definition(), {
            "lists": {}, "now": "2026-10-20T13:00:00Z"})
        self.saved = {}
        self.reads = []
        self.folder_created = False
        self.external, self.denied, self.endless = external, denied, endless
        self.trigger = {k: v for k, v in (("text", mode), ("text_1", lists)) if v is not None}
        self.catalog = catalog or [
            {"Id": "list-a", "Title": "List A", "Hidden": False, "BaseTemplate": 100, "BaseType": 0,
             "ItemCount": 2},
            {"Id": "pages", "Title": "Site Pages", "Hidden": False, "BaseTemplate": 119, "BaseType": 1,
             "ItemCount": 2},
            {"Id": "users", "Title": "User Information List", "Hidden": True, "BaseTemplate": 112,
             "ItemCount": 5},
        ]

    def call(self, name, values):
        extra = {"triggerBody": lambda: self.trigger, "trim": lambda text: text.strip(),
                 "toUpper": lambda text: text.upper()}
        return extra[name](*values) if name in extra else super().call(name, values)

    def connector(self, name, inputs):
        params = self.evaluate(inputs["parameters"])
        if params["dataset"] != builder.ERP_SITE:
            raise AssertionError("Cross-site request")
        method, url = params["parameters/method"], params["parameters/uri"]
        if method == "POST":
            if url == "_api/web/folders":
                self.assert_folder = params["parameters/body"]["ServerRelativeUrl"]
                if not self.assert_folder.startswith(builder.BASE + "/ERP-Inventory-"):
                    raise AssertionError("Unexpected folder write")
                self.folder_created = True
                return {}
            match = re.search(r"Files/add\(url='([^']+)',overwrite=false\)", url)
            if not match:
                raise AssertionError("Unexpected write: " + url)
            if match[1] in self.saved:
                raise ActionFailed("409 duplicate output")
            self.saved[match[1]] = json.loads(params["parameters/body"])
            return {}
        self.reads.append(url)
        if not url.startswith("_api/web"):
            raise AssertionError("External GET")
        if self.denied and url.startswith("_api/web/ThemeInfo"):
            raise ActionFailed("403 forbidden")
        if url.startswith("_api/web/lists?"):
            return {"value": copy.deepcopy(self.catalog)}
        if "/views?" in url:
            return {"value": [{"Id": "view-a", "Title": "All Items", "ViewQuery": ""}]}
        if "/ViewFields" in url:
            return {"Items": ["ID", "Title"]}
        if "/items?" in url:
            if "page=2" in url:
                return {"value": [{"Id": 2, "Title": "Second", "HasUniqueRoleAssignments": True}]}
            result = {"value": [{"Id": 1, "Title": "Business record", "HasUniqueRoleAssignments": False}]}
            if self.endless:
                result["odata.nextLink"] = builder.ERP_SITE + "/" + url
            elif self.external:
                result["odata.nextLink"] = "https://example.invalid/_api/web/items"
            else:
                result["@odata.nextLink"] = builder.ERP_SITE + "/" + url + "&page=2"
            return result
        if "/fields?" in url or "/ContentTypes?" in url or "/Navigation/" in url:
            return {"value": []}
        return {"Title": "Houston ERP", "HasUniqueRoleAssignments": False}

    def item_files(self):
        return sorted(n for n in self.saved if "-items-" in n)

    def schema_files(self):
        return sorted(n for n in self.saved if "-fields-" in n or "-views-" in n or "-content-types-" in n)


def stop_text(sim):
    return " ".join(sim.failed)


class SiteInventoryTests(unittest.TestCase):
    def assert_complete(self, sim, mode):
        self.assertFalse(sim.failed, sim.failed)
        done = sim.saved["COMPLETE.json"]
        self.assertEqual((done["status"], done["mode"]), ("COMPLETE", mode))
        # Every read is paired with one save; folder, START and COMPLETE make up the initial 4.
        self.assertEqual(done["connectorRequestsWithoutRetries"], 4 + 2 * len(sim.reads))
        return done

    def test_default_schema_mode_reads_every_list_schema_and_no_records(self):
        sim = InventorySimulator().run()
        done = self.assert_complete(sim, "SCHEMA")
        self.assertTrue(done["schemaExported"])
        self.assertEqual(sim.item_files(), [])
        self.assertFalse(any("/items?" in url for url in sim.reads))
        self.assertIn("users-fields-1.json", sim.saved)
        self.assertIn("list-a-view-view-a-fields.json", sim.saved)
        self.assertEqual(sim.saved["START.json"]["mode"], "SCHEMA")

    def test_blank_or_lowercase_mode_means_schema(self):
        for mode, expected in (("", "SCHEMA"), ("  schema ", "SCHEMA"), ("pages", "PAGES")):
            self.assert_complete(InventorySimulator(mode=mode).run(), expected)

    def test_pages_mode_adds_site_pages_records_only(self):
        sim = InventorySimulator(mode="PAGES").run()
        self.assert_complete(sim, "PAGES")
        self.assertEqual(sim.item_files(), ["pages-items-1.json", "pages-items-2.json"])
        self.assertIn("list-a-fields-1.json", sim.saved)
        self.assertTrue(any("File/Length" in url and "guid'pages'" in url for url in sim.reads))

    def test_records_mode_all_visible_lists_without_schema(self):
        sim = InventorySimulator(mode="RECORDS").run()
        done = self.assert_complete(sim, "RECORDS")
        self.assertFalse(done["schemaExported"])
        self.assertEqual(sim.saved["list-a-items-2.json"]["value"][0]["Id"], 2)
        self.assertIn("pages-items-2.json", sim.saved)
        self.assertNotIn("users-items-1.json", sim.saved)
        self.assertEqual(sim.schema_files(), [])
        self.assertEqual(done["recordListCount"], 2)
        self.assertTrue(all("/roleassignments" not in url.lower() for url in sim.reads))

    def test_records_mode_list_filter_is_trimmed_and_case_insensitive(self):
        sim = InventorySimulator(mode="RECORDS", lists=" list a , ").run()
        done = self.assert_complete(sim, "RECORDS")
        self.assertEqual(sim.item_files(), ["list-a-items-1.json", "list-a-items-2.json"])
        self.assertEqual(done["requestedLists"], ["list a"])

    def test_unknown_or_hidden_list_stops_before_any_record_read(self):
        for name in ("Not A List", "User Information List"):
            sim = InventorySimulator(mode="RECORDS", lists="List A," + name).run()
            self.assertIn("Not found, hidden or not exportable: " + name.lower(), stop_text(sim))
            self.assertIn("START.json", sim.saved)
            self.assertNotIn("COMPLETE.json", sim.saved)
            self.assertFalse(any("/items?" in url for url in sim.reads))

    def test_bad_inputs_stop_before_any_read_or_write(self):
        for mode, lists, text in (("FULL", None, "is not SCHEMA, PAGES or RECORDS"),
                                  ("SCHEMA", "List A", "applies only to RECORDS mode"),
                                  (None, "List A", "applies only to RECORDS mode")):
            sim = InventorySimulator(mode=mode, lists=lists).run()
            self.assertIn(text, stop_text(sim))
            self.assertEqual((sim.reads, sim.saved, sim.folder_created), ([], {}, False))

    def test_record_estimate_over_budget_stops_before_reading_records(self):
        catalog = [{"Id": "big", "Title": "Big", "Hidden": False, "BaseTemplate": 100, "BaseType": 0,
                    "ItemCount": 19000}] * 1 + [
                   {"Id": f"l{i}", "Title": f"L{i}", "Hidden": False, "BaseTemplate": 100, "BaseType": 0,
                    "ItemCount": 19000} for i in range(5)]
        sim = InventorySimulator(mode="RECORDS", catalog=catalog).run()
        self.assertIn("Records need about 1140 requests", stop_text(sim))
        self.assertIn("No records were read", stop_text(sim))
        self.assertFalse(any("/items?" in url for url in sim.reads))
        self.assertNotIn("COMPLETE.json", sim.saved)

    def test_list_beyond_page_limit_is_refused_up_front(self):
        catalog = [{"Id": "huge", "Title": "Huge", "Hidden": False, "BaseTemplate": 100, "BaseType": 0,
                    "ItemCount": 20001}]
        sim = InventorySimulator(mode="RECORDS", catalog=catalog).run()
        self.assertIn("100-page limit): Huge", stop_text(sim))
        self.assertFalse(any("/items?" in url for url in sim.reads))

    def test_estimate_matches_page_cost(self):
        catalog = [{"Id": "a", "Title": "A", "Hidden": False, "BaseTemplate": 100, "BaseType": 0, "ItemCount": n}
                   for n in (0, 200, 201)]
        sim = InventorySimulator(mode="RECORDS", catalog=[dict(c, Id=f"x{i}") for i, c in enumerate(catalog)]).run()
        self.assertEqual(sim.saved["COMPLETE.json"]["recordRequestEstimate"], 2 * (1 + 1 + 2))

    def test_external_next_link_fails_without_complete(self):
        sim = InventorySimulator(external=True, mode="RECORDS").run()
        self.assertTrue(sim.failed)
        self.assertNotIn("COMPLETE.json", sim.saved)
        self.assertFalse(any(url.startswith("https:") for url in sim.reads))

    def test_permissions_failure_is_not_silently_accepted(self):
        sim = InventorySimulator(denied=True).run()
        self.assertTrue(sim.failed)
        self.assertIn("START.json", sim.saved)
        self.assertNotIn("COMPLETE.json", sim.saved)

    def test_page_limit_fails_instead_of_claiming_complete(self):
        sim = InventorySimulator(endless=True, mode="RECORDS", lists="List A").run()
        self.assertTrue(sim.failed)
        self.assertNotIn("COMPLETE.json", sim.saved)
        self.assertIn("list-a-items-100.json", sim.saved)

    def test_budget_limit_fails_visibly(self):
        contract = builder.definition()
        contract["actions"]["Initialize_RequestCount"]["inputs"]["variables"][0]["value"] = 997
        sim = InventorySimulator(contract).run()
        self.assertTrue(sim.failed)
        self.assertEqual(sim.reads, [])
        self.assertNotIn("COMPLETE.json", sim.saved)

    def test_platform_limits(self):
        contract = builder.definition()
        text = json.dumps(contract)
        names = [name for name, _ in walk(contract["actions"])]
        self.assertEqual(len({n.lower() for n in names}), len(names))
        self.assertLess(max(len(x) for x in re.findall(r'"(@[^"]*)"', text)), 8192)
        self.assertNotIn('"pattern"', text)
        self.assertFalse(any(a["type"] == "ParseJson" for _, a in walk(contract["actions"])))

    def test_references_dependencies_and_write_boundaries(self):
        contract = builder.definition()
        pairs = list(walk(contract["actions"]))
        names = [name for name, _ in pairs]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(contract["triggers"]["manual"]["kind"], "Button")
        for ref in re.findall(r"\b(?:body|outputs|items)\('([^']+)'\)", json.dumps(contract)):
            self.assertIn(ref, names)
        for _, action in pairs:
            if action["type"] == "Foreach":
                self.assertEqual(action["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
            if action["type"] == "OpenApiConnection":
                params = action["inputs"]["parameters"]
                self.assertEqual(params["dataset"], builder.ERP_SITE)
                if params["parameters/method"] != "GET":
                    if params["parameters/uri"] == "_api/web/folders":
                        self.assertEqual(params["parameters/body"],
                                         {"ServerRelativeUrl": "@outputs('Export_Folder')"})
                    else:
                        self.assertTrue(params["parameters/uri"].startswith(
                            "_api/web/GetFolderByServerRelativeUrl("
                            "'@{outputs('Export_Folder')}')/Files/add(url='"))
                        self.assertTrue(params["parameters/uri"].endswith("',overwrite=false)"))
        self.assertEqual((ROOT / "powershell" / "ERP Site Inventory.ps1").read_text(encoding="utf-8-sig"),
                         builder.installer())

    def test_package_new_identity_sharepoint_only_and_template_unchanged(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
        before = starter.read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "inventory.zip"
            builder.build_package(starter, output, builder.definition())
            with zipfile.ZipFile(output) as archive:
                name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                flow = json.loads(archive.read(name))
                self.assertEqual(flow["properties"]["displayName"], builder.NAME)
                self.assertEqual(flow["properties"]["definition"], builder.definition())
                self.assertEqual(set(flow["properties"]["connectionReferences"]), {builder.SP})
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest["resources"][flow["name"]]["suggestedCreationType"], "New")
                self.assertEqual(len(manifest["resources"]), 3)
        self.assertEqual(starter.read_bytes(), before)

    def test_package_can_label_a_separate_manual_collector(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "check.zip"
            builder.build_package(starter, output, builder.definition(),
                                  name="ERP Intake Contract Check", description="Read-only source metadata")
            with zipfile.ZipFile(output) as archive:
                path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                flow = json.loads(archive.read(path))
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(flow["properties"]["displayName"], "ERP Intake Contract Check")
                self.assertEqual(manifest["details"]["displayName"], "ERP Intake Contract Check")
                self.assertEqual(manifest["details"]["description"], "Read-only source metadata")

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell unavailable")
    def test_self_contained_windows_builder(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
        with tempfile.TemporaryDirectory() as tmp:
            run = subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "powershell" / "ERP Site Inventory.ps1"),
                "-StarterPackage", str(starter), "-OutputDirectory", tmp, "-PythonPath", sys.executable],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            with zipfile.ZipFile(next(Path(tmp).glob("ERP_Site_Inventory_v*.zip"))) as archive:
                name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                self.assertEqual(json.loads(archive.read(name))["properties"]["definition"],
                                 builder.definition())


if __name__ == "__main__":
    unittest.main()
