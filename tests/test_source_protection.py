"""Guards that generated flow definitions never write to project (source) sites."""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ERP_SITE = "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"
READ_OPERATIONS = {"GetItems", "GetItem", "GetFileItems", "GetFileItem", "GetFileContent",
                   "GetFileContentByPath", "GetFileMetadata", "GetFileMetadataByPath",
                   "ListFolder", "ListRootFolder", "GetTables", "GetTable"}
DEFINITIONS = ["Flow2_RepairPilot.definition.json", "Flow2_Discovery.definition.json"]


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
                is_read = operation in READ_OPERATIONS or (
                    operation == "HttpRequest"
                    and str(parameters.get("parameters/method", "")).upper() == "GET")
                checked += 1
                if not is_read:
                    with self.subTest(definition=file_name, action=name):
                        self.assertEqual(site.rstrip("/"), ERP_SITE,
                                         f"{operation} writes outside Houston Operations ERP")
                self.assertNotIn(operation, {"DeleteFile", "MoveFile", "MoveFileAsync",
                                             "CopyFile", "CopyFileAsync", "UpdateFile",
                                             "PatchFileItem", "CreateFile", "DeleteItem"},
                                 f"{file_name}:{name} uses a file-mutating operation")
        self.assertGreater(checked, 0, "no SharePoint actions were checked")


if __name__ == "__main__":
    unittest.main()
