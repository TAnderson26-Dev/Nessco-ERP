"""Bounded metadata collection must never mutate project sources."""

from pathlib import Path
import json
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_intake_preflight as preflight
from tests.test_flow2_backfill import Expression, flatten
from tests.test_site_inventory import ActionFailed, InventorySimulator


class ContractSimulator(InventorySimulator):
    def __init__(self, denied=False, external=False):
        super().__init__(contract=preflight.definition(), denied=denied, external=external)

    def connector(self, name, inputs):
        params = self.evaluate(inputs["parameters"])
        site, method, uri = params["dataset"], params["parameters/method"], params["parameters/uri"]
        if method == "POST":
            if site != preflight.ERP_SITE:
                raise AssertionError("Source write")
            if uri == "_api/web/folders":
                return {}
            match = re.search(r"Files/add\(url='([^']+)',overwrite=false\)", uri)
            if not match:
                raise AssertionError("Unexpected write")
            self.saved[match[1]] = json.loads(params["parameters/body"])
            return {}
        self.reads.append((site, uri))
        if not uri.startswith("_api/web/"):
            raise AssertionError("Unexpected continuation")
        if self.denied and site == preflight.SOURCE:
            raise ActionFailed("403 source denied")
        if "/fields?" in uri:
            result = {"value": [{"InternalName": "Title", "TypeAsString": "Text"}]}
            if "page=2" not in uri:
                result["@odata.nextLink"] = (
                    "https://other.example/_api/web/fields?x" if self.external else
                    site + "/" + uri + "&page=2")
            return result
        if "/items?" in uri:
            return {"value": [{"Id": 1, "FSObjType": 1, "Editor": {
                "Title": "Observed editor", "EMail": "editor@example.invalid"}}]}
        if site == preflight.SOURCE:
            identity = re.search(r"guid'([^']+)'", uri)[1]
            entry = next(e for e in preflight.libraries() if e["id"] == identity)
            return {"Id": identity, "Title": entry["root"], "BaseTemplate": 101,
                    "Hidden": False, "RootFolder": {
                        "ServerRelativeUrl": "/sites/SystemsIntegrationProjects/" + entry["root"]}}
        return {"Id": "target-list", "Title": "ERP destination", "BaseTemplate": 100}


class IntakeContractCheckTests(unittest.TestCase):
    def setUp(self):
        self.definition = preflight.definition()
        self.actions = dict((name, action) for name, _, action in flatten(
            self.definition["actions"]))

    def test_all_supplied_libraries_and_dubai(self):
        libraries = preflight.libraries()
        self.assertEqual(len(libraries), 13)
        self.assertIn({
            "root": "900000 Projects Dubai", "id": "1e65178c-dc66-4234-8e96-8eeacc9096c5",
        }, libraries)
        self.assertIn({
            "root": "600000 Projects", "id": "494e1496-2d79-4408-b7f7-b61c009de82d",
        }, libraries)

    def test_complete_simulated_collection_preserves_editor_and_all_pages(self):
        sim = ContractSimulator().run()
        self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(sim.saved["COMPLETE.json"]["librariesChecked"], 13)
        identity = preflight.libraries()[0]["id"]
        self.assertIn("Source-" + identity + "-fields-2.json", sim.saved)
        self.assertEqual(sim.saved["Source-" + identity + "-editor-sample.json"][
            "value"][0]["Editor"]["Title"], "Observed editor")
        self.assertIn("Target-ERP-Invoices-fields-2.json", sim.saved)

    def test_failed_source_read_leaves_partial_export_without_completion(self):
        sim = ContractSimulator(denied=True).run()
        self.assertTrue(sim.failed)
        self.assertIn("START.json", sim.saved)
        self.assertNotIn("COMPLETE.json", sim.saved)

    def test_external_continuation_stops_before_external_read(self):
        sim = ContractSimulator(external=True).run()
        self.assertTrue(sim.failed)
        self.assertNotIn("COMPLETE.json", sim.saved)
        self.assertTrue(all(uri.startswith("_api/web/") for _, uri in sim.reads))

    def test_all_writes_are_new_erp_export_files(self):
        sources = []
        for name, action in self.actions.items():
            if action.get("type") != "OpenApiConnection":
                continue
            parameters = action["inputs"]["parameters"]
            self.assertEqual(action["inputs"]["host"]["operationId"], "HttpRequest")
            method = parameters["parameters/method"]
            if parameters["dataset"] == preflight.SOURCE:
                self.assertEqual(method, "GET", name)
                sources.append(name)
            elif method != "GET":
                self.assertEqual(parameters["dataset"], preflight.ERP_SITE)
                self.assertEqual(method, "POST")
                uri = parameters["parameters/uri"]
                self.assertTrue(uri == "_api/web/folders" or
                                ("Files/add" in uri and "overwrite=false" in uri), name)
        self.assertEqual(set(sources), {
            "Source_Metadata", "Source_Read_Fields", "Source_Editor_Sample",
        })

    def test_editor_sample_is_bounded_and_has_no_threshold_filter(self):
        uri = self.actions["Source_Editor_Sample"]["inputs"]["parameters"]["parameters/uri"]
        for required in ("Editor/Title", "Editor/EMail", "Modified", "$top=1", "FSObjType"):
            self.assertIn(required, uri)
        self.assertNotIn("$filter", uri)
        self.assertIn("$orderby=Id asc", uri)
        contract = self.actions["Contract"]["inputs"]
        self.assertIn("not proof of historical trigger actor", contract["actorMeaning"])

    def test_missing_or_mismatched_library_stops_before_samples(self):
        entry = {**preflight.libraries()[0], "key": preflight.libraries()[0]["id"]}
        expression = self.actions["Source_Validate"]["expression"]
        context = {"item": entry, "body": {"Source_Metadata": {
            "Id": entry["id"], "BaseTemplate": 101, "Hidden": False,
            "RootFolder": {"ServerRelativeUrl": "/sites/SystemsIntegrationProjects/" + entry["root"]},
        }}}
        self.assertTrue(Expression(expression).evaluate(context))
        context["body"]["Source_Metadata"]["RootFolder"]["ServerRelativeUrl"] += "-wrong"
        self.assertFalse(Expression(expression).evaluate(context))
        self.assertEqual(self.actions["Source_Save_Metadata"]["runAfter"],
                         {"Source_Validate": ["Succeeded"]})

    def test_paging_and_completion_fail_closed(self):
        for prefix in ("Source", "Target"):
            loop = self.actions[prefix + "_Field_Pages"]
            self.assertEqual(loop["limit"]["count"], 5)
            self.assertEqual(self.actions[prefix + "_Read_Fields"]["inputs"][
                "parameters"]["parameters/uri"], "@variables('NextUri')")
            next_value = self.actions[prefix + "_Next"]["inputs"]["value"]
            for key in ("odata.nextLink", "@odata.nextLink"):
                context = {"body": {prefix + "_Read_Fields": {
                    key: preflight.SOURCE + "/_api/web/example",
                }}}
                result = Expression(next_value).evaluate(context)
                if prefix == "Source":
                    self.assertEqual(result, "_api/web/example")
            self.assertEqual(self.actions[prefix + "_Fields_Complete"]["runAfter"],
                             {prefix + "_Field_Pages": ["Succeeded"]})
        self.assertEqual(self.actions["Inspect_Target"]["runAfter"],
                         {"Inspect_Source": ["Succeeded"]})
        self.assertEqual(self.actions["Completion_Report"]["runAfter"],
                         {"Inspect_Target": ["Succeeded"]})
        self.assertEqual(self.actions["Write_Complete"]["inputs"]["parameters"]["parameters/body"],
                         "@string(outputs('Completion_Report'))")
        check = self.actions["Source_Check_Next"]["expression"]
        entry = {**preflight.libraries()[0], "key": preflight.libraries()[0]["id"]}
        base = "_api/web/lists(guid'" + entry["id"] + "')"
        for uri, accepted in (
            ("", True), (base + "/fields?$skiptoken=next", True),
            ("https://other.example/_api/web/fields?x", False),
            ("_api/web/lists(guid'other')/fields?$skiptoken=next", False),
        ):
            context = {"item": entry, "variables": {"NextUri": uri}}
            self.assertEqual(Expression(check).evaluate(context), accepted)

    def test_manual_sequential_execution_and_expression_syntax(self):
        self.assertEqual(self.definition["triggers"]["manual"]["kind"], "Button")
        for name in ("Inspect_Source", "Inspect_Target"):
            self.assertEqual(self.actions[name]["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
        def check(value):
            if isinstance(value, str) and value.startswith("@") and not value.startswith("@{"):
                Expression(value)
            elif isinstance(value, dict):
                for child in value.values():
                    check(child)
            elif isinstance(value, list):
                for child in value:
                    check(child)
        check(self.definition)


if __name__ == "__main__":
    unittest.main()
