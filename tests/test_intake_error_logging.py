"""Validate the Update-only intake error-logging package revision."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import build_intake_error_logging as builder


def package_fixture(path, source_root="518000 Projects"):
    flow_id = "11111111-2222-4333-8444-555555555555"
    embedded_flow_id = "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee"
    definition_path = f"Microsoft.Flow/flows/{flow_id}/definition.json"
    flow = {
        "name": embedded_flow_id,
        "id": f"/providers/Microsoft.Flow/flows/{embedded_flow_id}",
        "properties": {
            "displayName": f"ERP Intake - {source_root} v1.2.0",
            "definition": {
                "contentVersion": "1.2.0.0",
                "actions": {
                    "Read_Actor_Fields": {"type": "OpenApiConnection"},
                    "Valid_Actor_Fields": {
                        "type": "Query",
                        "runAfter": {"Read_Actor_Fields": ["Succeeded"]},
                        "inputs": {"from": "@body('Read_Actor_Fields')?['value']",
                                   "where": "@equals(item()?['TypeAsString'],'Text')"},
                    },
                    "Validate_Actor_Fields": {
                        "type": "If",
                        "runAfter": {"Valid_Actor_Fields": ["Succeeded"]},
                        "expression": builder.ACTOR_GUARD,
                        "actions": {},
                        "else": {"actions": {
                            "Stop_ACTOR_SCHEMA_MISSING_OR_PAGED": {
                                "type": "Compose",
                                "inputs": "@int('PAIRED INTAKE: ACTOR_SCHEMA_MISSING_OR_PAGED')",
                            },
                        }},
                    },
                    "CATCH_Intake_Error": {"type": "Scope", "actions": {
                        "Persist_Intake_Error_When_Available": {"type": "If", "actions": {
                            "Update_ERP_Intake_Event_Error": {"type": "Scope", "actions": {
                                "Build_Update_ERP_Intake_Event_Error_Body": {
                                    "type": "Compose",
                                    "inputs": {"formValues": [
                                        {"FieldName": "Title", "FieldValue": "key"},
                                        {"FieldName": "LastSeen", "FieldValue": "@utcNow()"},
                                    ]},
                                },
                            }},
                        }},
                    }},
                },
            },
        },
    }
    manifest = {
        "resources": {flow_id: {
            "type": "Microsoft.Flow/flows",
            "suggestedCreationType": "Update",
            "details": {"displayName": f"ERP Intake - {source_root} v1.2.0"},
        }},
    }
    flow_manifest = {"flowAssets": {"assetPaths": [flow_id]}}
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest))
        archive.writestr("Microsoft.Flow/flows/manifest.json", json.dumps(flow_manifest))
        archive.writestr(definition_path, json.dumps(flow))
        archive.writestr(f"Microsoft.Flow/flows/{flow_id}/apisMap.json", "{}")
        archive.writestr(f"Microsoft.Flow/flows/{flow_id}/connectionsMap.json", "{}")


class IntakeErrorLoggingTests(unittest.TestCase):
    def test_revision_preserves_update_identity_and_adds_confirmed_error_field(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source.zip"
            output = Path(temporary) / "output.zip"
            package_fixture(source)
            builder.revise_package(source, output, "518000 Projects")
            with zipfile.ZipFile(output) as archive:
                manifest = json.loads(archive.read("manifest.json"))
                flow_path = next(name for name in archive.namelist()
                                 if name.endswith("/definition.json"))
                flow = json.loads(archive.read(flow_path))
            resource = next(iter(manifest["resources"].values()))
            actions = flow["properties"]["definition"]["actions"]
            self.assertEqual(resource["suggestedCreationType"], "Update")
            self.assertEqual(flow["name"], "aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")
            self.assertEqual(flow["id"],
                             "/providers/Microsoft.Flow/flows/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee")
            self.assertEqual(flow["properties"]["displayName"],
                             "ERP Intake - 518000 Projects v1.2.1")
            self.assertEqual(resource["details"]["displayName"],
                             "ERP Intake - 518000 Projects v1.2.1")
            self.assertEqual(flow["properties"]["definition"]["contentVersion"], "1.2.1.0")
            self.assertEqual(actions["Valid_Source_Error_Field"]["inputs"]["where"],
                             builder.SOURCE_ERROR_QUERY["inputs"]["where"])
            self.assertEqual(actions["Validate_Actor_Fields"]["expression"], builder.SCHEMA_GUARD)
            self.assertEqual(actions["Validate_Actor_Fields"]["runAfter"], {
                "Valid_Actor_Fields": ["Succeeded"],
                "Valid_Source_Error_Field": ["Succeeded"],
            })
            stop_actions = actions["Validate_Actor_Fields"]["else"]["actions"]
            self.assertEqual(list(stop_actions), [builder.SCHEMA_STOP_NAME])
            self.assertEqual(stop_actions[builder.SCHEMA_STOP_NAME]["inputs"],
                             builder.SCHEMA_STOP_EXPRESSION)
            form_values = actions["CATCH_Intake_Error"]["actions"][
                "Persist_Intake_Error_When_Available"]["actions"][
                "Update_ERP_Intake_Event_Error"]["actions"][
                "Build_Update_ERP_Intake_Event_Error_Body"]["inputs"]["formValues"]
            error_fields = [item for item in form_values if item["FieldName"] == "SourceError"]
            self.assertEqual(len(error_fields), 1)
            self.assertEqual(error_fields[0]["FieldValue"], builder.SOURCE_ERROR_EXPRESSION)
            self.assertNotIn("LastError", [item["FieldName"] for item in form_values])

    def test_refuses_unverified_or_non_update_package(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source.zip"
            output = Path(temporary) / "output.zip"
            package_fixture(source)
            with zipfile.ZipFile(source) as archive:
                members = {name: archive.read(name) for name in archive.namelist()}
            manifest = json.loads(members["manifest.json"])
            next(iter(manifest["resources"].values()))["suggestedCreationType"] = "Create"
            members["manifest.json"] = json.dumps(manifest).encode()
            with zipfile.ZipFile(source, "w", zipfile.ZIP_DEFLATED) as archive:
                for name, content in members.items():
                    archive.writestr(name, content)
            with self.assertRaisesRegex(ValueError, "not Update-only"):
                builder.revise_package(source, output, "518000 Projects")

    def test_refuses_existing_release_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary) / "source.zip"
            output = Path(temporary) / "output.zip"
            package_fixture(source)
            output.write_bytes(b"existing")
            with self.assertRaises(FileExistsError):
                builder.revise_package(source, output, "518000 Projects")


if __name__ == "__main__":
    unittest.main()
