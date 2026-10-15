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
               "Flow3_ProcurementImport.definition.json"]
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
    def test_writes_only_target_houston_operations_erp(self):
        checked = 0
        for file_name in DEFINITIONS:
            path = ROOT / file_name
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
                self.assertNotIn(operation, MUTATING_FILE_OPERATIONS,
                                 f"{file_name}:{name} uses a file-mutating operation")
        self.assertGreater(checked, 0, "no SharePoint actions were checked")


if __name__ == "__main__":
    unittest.main()
