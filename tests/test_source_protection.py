"""Guards that generated flow definitions never write to project (source) sites."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERP_SITE = "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"
READ_OPERATIONS = {"GetItems", "GetItem", "GetFileItems", "GetFileItem", "GetFileContent",
                   "GetFileContentByPath", "GetFileMetadata", "GetFileMetadataByPath",
                   "ListFolder", "ListRootFolder", "GetTables", "GetTable"}
ERP_SITE_ID = "d1f286d1-90a5-4906-9760-756acc4eb537"
DEFINITIONS = ["Flow2_RepairPilot.definition.json", "Flow2_Discovery.definition.json",
               "Flow3_ProcurementImport.definition.json",
               "Flow_PDF_Procurement.definition.json", "Flow_PDF_Results.definition.json"]
MUTATING_FILE_OPERATIONS = {"DeleteFile", "MoveFile", "MoveFileAsync", "CopyFile",
                            "UpdateFile", "PatchFileItem", "CreateFile", "DeleteItem"}


def iter_actions(actions):
    for name, action in (actions or {}).items():
        yield name, action
        yield from iter_actions(action.get("actions"))
        yield from iter_actions((action.get("else") or {}).get("actions"))
        yield from iter_actions((action.get("default") or {}).get("actions"))
        for case in (action.get("cases") or {}).values():
            yield from iter_actions(case.get("actions"))


def load_definition(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    return data.get("properties", {}).get("definition", data)


class SourceProtectionTests(unittest.TestCase):
    def test_reporting_writes_only_to_dedicated_report_locations(self):
        path = ROOT / "flows/Flow4_Reporting.definition.json"
        self.assertTrue(path.exists(), "generate Flow 4 before running protection checks")
        actions = dict(iter_actions(load_definition(path)["actions"]))
        library = "/sites/HoustonOperationsERP/ERP Reports"
        # Dynamic week paths are composed once; every one must stay inside the ERP Reports library.
        report_files = actions["Report_Files"]["inputs"]
        for key in ("folder", "snapshotFolder"):
            self.assertTrue(report_files[key].startswith("@concat('/ERP Reports/',outputs('Week_Folder')"), key)
        self.assertTrue(report_files["weekPath"].startswith(f"@concat('{library}/',outputs('Week_Folder')"))
        weekly = "outputs('Report_Files')?['weekPath']"
        for key, uri in actions["Report_Uris"]["inputs"].items():
            self.assertTrue(uri.startswith(f"@concat('_api/web/") and
                            (f"Url(''',{weekly}" in uri or f"Url(''{library}'')" in uri or
                             f"add(''',{weekly}" in uri), key)
            if "newurl" in uri:
                self.assertIn(f"newurl=''',{weekly},'/'", uri, key)
        allowed_posts = {
            "Create_Week_Folder": "@outputs('Report_Uris')?['createWeek']",
            "Create_Snapshot_Folder": "@outputs('Report_Uris')?['createSnapshot']",
            "Create_System_Folder": f"_api/web/folders/add('{library}/_System')",
            "Recycle_Previous_PDF": "@outputs('Report_Uris')?['recyclePdf']",
            "Publish_Report_PDF": "@outputs('Report_Uris')?['publishPdf']",
            "Publish_Baseline": f"_api/web/GetFolderByServerRelativeUrl('{library}/_System')/"
                                "Files/add(url='ERP-Reporting-Baseline-v1.json',overwrite=true)",
        }
        writes = set()
        for name, action in actions.items():
            if action.get("type") != "OpenApiConnection":
                continue
            inputs = action["inputs"]
            params = inputs["parameters"]
            operation = inputs["host"]["operationId"]
            api = inputs["host"]["apiId"]
            if api.endswith("shared_onedriveforbusiness"):
                self.assertIn(operation, {"CreateFile", "ConvertFile"}, name)
                if operation == "CreateFile":
                    self.assertEqual(params["folderPath"], "/ERP Report Staging")
                    writes.add(name)
                continue
            self.assertTrue(api.endswith("shared_sharepointonline"), name)
            self.assertEqual(params["dataset"], ERP_SITE, name)
            if operation in READ_OPERATIONS:
                continue
            if operation == "HttpRequest" and params["parameters/method"] == "GET":
                continue
            if operation == "CreateFile":
                self.assertIn(params["folderPath"], {"@outputs('Report_Files')?['folder']",
                                                     "@outputs('Report_Files')?['snapshotFolder']"}, name)
            else:
                self.assertEqual(operation, "HttpRequest", name)
                self.assertEqual(params["parameters/method"], "POST", name)
                self.assertEqual(params["parameters/uri"], allowed_posts.get(name), name)
            writes.add(name)
        self.assertEqual(writes, {"Create_Report_HTML", "Save_Report_PDF", "Archive_Snapshot"}
                         | set(allowed_posts))


    def test_writes_only_target_houston_operations_erp(self):
        checked = 0
        for file_name in DEFINITIONS:
            path = ROOT / "flows" / file_name
            if not path.exists():
                continue
            definition = load_definition(path)
            for name, action in iter_actions(definition.get("actions")):
                if action.get("type") not in ("OpenApiConnection", "ApiConnection"):
                    continue
                inputs = action.get("inputs", {})
                operation = inputs.get("host", {}).get("operationId", "")
                parameters = inputs.get("parameters", {})
                site = str(parameters.get("dataset", ""))
                api = inputs.get("host", {}).get("apiId", "")
                checked += 1
                if api.endswith("shared_excelonlinebusiness"):
                    with self.subTest(definition=file_name, action=name):
                        self.assertIn(ERP_SITE_ID, str(parameters.get("source", "")),
                                      "Excel actions may only open ERP-site files")
                    continue
                if operation == "CopyFileAsync":
                    # Copy only reads the source; the destination must be the ERP site.
                    with self.subTest(definition=file_name, action=name):
                        self.assertEqual(
                            str(parameters.get("parameters/destinationDataset", "")).rstrip("/"),
                            ERP_SITE, "copies may only land in Houston Operations ERP")
                    continue
                is_read = operation in READ_OPERATIONS or (
                    operation == "HttpRequest"
                    and str(parameters.get("parameters/method", "")).upper() == "GET")
                if not is_read:
                    with self.subTest(definition=file_name, action=name):
                        self.assertEqual(site.rstrip("/"), ERP_SITE,
                                         f"{operation} writes outside Houston Operations ERP")
                if file_name == "Flow_PDF_Procurement.definition.json" and operation in {
                        "CreateFile", "UpdateFile"}:
                    self.assertEqual(site.rstrip("/"), ERP_SITE)
                    self.assertEqual(parameters["body"],
                                     "@base64ToBinary(body('PDF_Read_Source_Content')?['$content'])")
                    if operation == "CreateFile":
                        self.assertEqual(name, "PDF_Create_Input")
                        self.assertEqual(parameters["name"], "input.pdf")
                        self.assertEqual(parameters["folderPath"],
                            "@replace(concat('/sites/HoustonOperationsERP/ERP Staging/"
                            "PO Automation/Jobs/',outputs('PDF_Job_Id')),"
                            "'/sites/HoustonOperationsERP','')")
                    else:
                        self.assertEqual(name, "PDF_Update_Input")
                        self.assertEqual(parameters["id"], "@body('PDF_Read_Input_Metadata')?['Id']")
                else:
                    self.assertNotIn(operation, MUTATING_FILE_OPERATIONS,
                                     f"{file_name}:{name} uses a file-mutating operation")
        self.assertGreater(checked, 0, "no SharePoint actions were checked")


if __name__ == "__main__":
    unittest.main()
