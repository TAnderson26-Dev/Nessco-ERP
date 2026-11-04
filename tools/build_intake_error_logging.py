"""Build an Update-only intake revision that records orchestration errors."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import tempfile
import zipfile

from build_intake_preflight import libraries


ROOT = Path(__file__).resolve().parents[1]
SOURCE_VERSION = "1.2.0"
VERSION = "1.2.1"
SOURCE_ERROR_EXPRESSION = (
    "@take(string(if(empty(actions('TRY_Intake_Orchestration')?['error']?['message']),"
    "'ERP_INTAKE_ORCHESTRATION_FAILURE; inspect run history.',"
    "actions('TRY_Intake_Orchestration')?['error']?['message'])),1000)"
)
ACTOR_GUARD = (
    "@and(equals(length(body('Valid_Actor_Fields')),6),"
    "empty(body('Read_Actor_Fields')?['odata.nextLink']),"
    "empty(body('Read_Actor_Fields')?['@odata.nextLink']))"
)
SCHEMA_GUARD = (
    "@and(equals(length(body('Valid_Actor_Fields')),6),"
    "equals(length(body('Valid_Source_Error_Field')),1),"
    "empty(body('Read_Actor_Fields')?['odata.nextLink']),"
    "empty(body('Read_Actor_Fields')?['@odata.nextLink']))"
)
SCHEMA_STOP_NAME = "Stop_INTAKE_LOG_DIAGNOSTIC_SCHEMA_INCOMPATIBLE"
SCHEMA_STOP_EXPRESSION = "@int('PAIRED INTAKE: INTAKE_LOG_DIAGNOSTIC_SCHEMA_INCOMPATIBLE')"
SOURCE_ERROR_QUERY = {
    "type": "Query",
    "runAfter": {"Read_Actor_Fields": ["Succeeded"]},
    "inputs": {
        "from": "@body('Read_Actor_Fields')?['value']",
        "where": (
            "@and(equals(item()?['InternalName'],'SourceError'),"
            "equals(item()?['TypeAsString'],'Note'),"
            "equals(item()?['Required'],false),"
            "equals(item()?['ReadOnlyField'],false))"
        ),
    },
}


def _json_bytes(value):
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _one_flow(manifest, files):
    resources = manifest.get("resources", {})
    flow_resources = {
        key: resource for key, resource in resources.items()
        if resource.get("type") == "Microsoft.Flow/flows"
    }
    if len(flow_resources) != 1:
        raise ValueError("Expected exactly one flow resource in the package.")
    flow_id, resource = next(iter(flow_resources.items()))
    flow_paths = [
        path for path in files
        if path.endswith(f"/{flow_id}/definition.json")
    ]
    if len(flow_paths) != 1:
        raise ValueError("Package flow resource does not have one matching definition.")
    return flow_id, resource, flow_paths[0]


def revise_package(source_path, output_path, source_root):
    """Patch one verified v1.2.0 intake package without changing its flow identity."""
    source_path, output_path = Path(source_path), Path(output_path)
    if output_path.exists():
        raise FileExistsError(f"Refusing to overwrite an existing release: {output_path}")

    with zipfile.ZipFile(source_path) as source:
        files = {name: source.read(name) for name in source.namelist()}
    if "manifest.json" not in files:
        raise ValueError(f"{source_path.name}: missing package manifest.")

    manifest = json.loads(files["manifest.json"])
    decoded = {}
    for path in files:
        if path.endswith(".json"):
            decoded[path] = json.loads(files[path].decode("utf-8-sig"))
    flow_id, resource, definition_path = _one_flow(manifest, decoded)
    package_definition = decoded[definition_path]
    properties = package_definition.get("properties", {})
    definition = properties.get("definition", {})
    expected_display = f"ERP Intake - {source_root} v{SOURCE_VERSION}"
    if properties.get("displayName") != expected_display:
        raise ValueError(
            f"{source_path.name}: expected flow display name {expected_display!r}."
        )
    if definition.get("contentVersion") != SOURCE_VERSION + ".0":
        raise ValueError(f"{source_path.name}: unexpected flow contentVersion.")
    if resource.get("suggestedCreationType") != "Update":
        raise ValueError(f"{source_path.name}: flow package is not Update-only.")

    actions = definition.get("actions", {})
    read_fields = actions.get("Read_Actor_Fields")
    valid_actor_fields = actions.get("Valid_Actor_Fields")
    validate_fields = actions.get("Validate_Actor_Fields")
    if not all(isinstance(item, dict) for item in (read_fields, valid_actor_fields, validate_fields)):
        raise ValueError(f"{source_path.name}: intake schema preflight shape changed.")
    if "Valid_Source_Error_Field" in actions:
        raise ValueError(f"{source_path.name}: source-error schema check already exists.")
    if validate_fields.get("expression") != ACTOR_GUARD:
        raise ValueError(f"{source_path.name}: actor schema guard changed.")
    if validate_fields.get("runAfter") != {"Valid_Actor_Fields": ["Succeeded"]}:
        raise ValueError(f"{source_path.name}: actor schema validation ordering changed.")
    stop_actions = validate_fields.get("else", {}).get("actions", {})
    if list(stop_actions) != ["Stop_ACTOR_SCHEMA_MISSING_OR_PAGED"]:
        raise ValueError(f"{source_path.name}: actor schema stop action changed.")
    stop_action = stop_actions.pop("Stop_ACTOR_SCHEMA_MISSING_OR_PAGED")
    if stop_action.get("inputs") != "@int('PAIRED INTAKE: ACTOR_SCHEMA_MISSING_OR_PAGED')":
        raise ValueError(f"{source_path.name}: actor schema stop code changed.")
    stop_action["inputs"] = SCHEMA_STOP_EXPRESSION
    stop_actions[SCHEMA_STOP_NAME] = stop_action

    catch = actions.get("CATCH_Intake_Error", {}).get("actions", {})
    persist = catch.get("Persist_Intake_Error_When_Available", {}).get("actions", {})
    update = persist.get("Update_ERP_Intake_Event_Error", {}).get("actions", {})
    body_action = update.get("Build_Update_ERP_Intake_Event_Error_Body", {})
    form_values = body_action.get("inputs", {}).get("formValues")
    if not isinstance(form_values, list):
        raise ValueError(f"{source_path.name}: expected the validated error form payload.")
    field_names = [field.get("FieldName") for field in form_values if isinstance(field, dict)]
    if "SourceError" in field_names or "LastError" in field_names:
        raise ValueError(f"{source_path.name}: error payload already has an error field.")
    if len(field_names) != len(set(field_names)):
        raise ValueError(f"{source_path.name}: duplicate error payload field names.")

    actions["Valid_Source_Error_Field"] = SOURCE_ERROR_QUERY
    validate_fields["runAfter"] = {
        "Valid_Actor_Fields": ["Succeeded"],
        "Valid_Source_Error_Field": ["Succeeded"],
    }
    validate_fields["expression"] = SCHEMA_GUARD
    form_values.append({
        "FieldName": "SourceError",
        "FieldValue": SOURCE_ERROR_EXPRESSION,
    })

    new_display = f"ERP Intake - {source_root} v{VERSION}"
    properties["displayName"] = new_display
    definition["contentVersion"] = VERSION + ".0"
    resource.setdefault("details", {})["displayName"] = new_display

    files["manifest.json"] = _json_bytes(manifest)
    files[definition_path] = _json_bytes(package_definition)
    with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as output:
        for name, content in files.items():
            output.writestr(name, content)
    with zipfile.ZipFile(output_path) as output:
        corrupt_member = output.testzip()
        if corrupt_member is not None:
            output_path.unlink()
            raise ValueError(f"Corrupt output ZIP member: {corrupt_member}")
    return output_path


def build_release(source_dir, output_dir):
    source_dir, output_dir = Path(source_dir), Path(output_dir)
    specs = libraries()
    if len(specs) != 13:
        raise ValueError(f"Expected 13 source-library contracts; found {len(specs)}.")
    release_name = f"ERP_Intake_Error_Logging_v{VERSION}.zip"
    expected_outputs = [
        output_dir / f"ERP_Intake_{spec['root'][:6]}_v{VERSION}.zip"
        for spec in specs
    ]
    bundle_path = output_dir / release_name
    collisions = [path for path in [*expected_outputs, bundle_path] if path.exists()]
    if collisions:
        raise FileExistsError(
            "Refusing to overwrite existing release artifact(s): "
            + ", ".join(str(path) for path in collisions)
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="intake-error-logging-", dir=output_dir) as temporary:
        stage = Path(temporary)
        staged_packages = []
        input_hashes = {}
        for spec in specs:
            source = source_dir / f"ERP_Intake_{spec['root'][:6]}_v{SOURCE_VERSION}.zip"
            if not source.is_file():
                raise FileNotFoundError(f"Missing source intake package: {source}")
            output = stage / f"ERP_Intake_{spec['root'][:6]}_v{VERSION}.zip"
            revise_package(source, output, spec["root"])
            staged_packages.append(output)
            input_hashes[source.name] = hashlib.sha256(source.read_bytes()).hexdigest()

        deployment = (
            f"ERP Intake Error Logging v{VERSION}\n"
            "Local package build only; no tenant changes were made.\n\n"
            "Scope: Update-only revisions of the 13 existing v1.2.0 library "
            "watchers. The existing recurrence, connection, concurrency and "
            "flow identity are preserved. The catch path records the bounded "
            "Power Automate scope error message in the confirmed ERP Intake "
            "Log internal field SourceError (display name LastError). Startup "
            "preflight verifies SourceError is a writable, optional Note field.\n\n"
            "Deployment: Save current flow exports first. Import each matching "
            "inner ZIP as Update to its existing flow; never choose Create as "
            "new. Start with the 600000 Projects watcher and verify the import "
            "and its normal run/trigger settings. Do not induce a source-side "
            "failure for testing. If a natural orchestration failure occurs, "
            "verify the matching ERP Intake Log SourceError value against that "
            "run's history before updating the remaining 12 watchers.\n\n"
            "No retry policy, schedule, source-system write, ERP list schema, "
            "processor, reconciliation cursor or deployment connection is changed. "
            "If the startup schema check stops, review "
            "PAIRED INTAKE: INTAKE_LOG_DIAGNOSTIC_SCHEMA_INCOMPATIBLE."
        )
        deployment_path = stage / "DEPLOYMENT.txt"
        deployment_path.write_text(deployment, encoding="utf-8")
        package_hashes = {
            path.name: hashlib.sha256(path.read_bytes()).hexdigest()
            for path in staged_packages
        }
        source_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        index = {
            "version": VERSION,
            "tenantAccepted": False,
            "scope": "Intake failure observability only; no retry or trigger changes.",
            "sourcePackages": input_hashes,
            "packages": package_hashes,
            "deploymentSha256": hashlib.sha256(deployment.encode("utf-8")).hexdigest(),
            "builderSha256": source_hash,
        }
        index_path = stage / "PACKAGE_INDEX.json"
        index_path.write_bytes(_json_bytes(index))
        with zipfile.ZipFile(stage / release_name, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in staged_packages:
                bundle.write(path, path.name)
            bundle.write(deployment_path, deployment_path.name)
            bundle.write(index_path, index_path.name)
        with zipfile.ZipFile(stage / release_name) as bundle:
            for name, digest in package_hashes.items():
                if hashlib.sha256(bundle.read(name)).hexdigest() != digest:
                    raise ValueError(f"Bundle checksum mismatch for {name}.")
            if bundle.testzip() is not None:
                raise ValueError("Corrupt release bundle.")

        for staged, target in zip(staged_packages, expected_outputs, strict=True):
            staged.replace(target)
        (stage / release_name).replace(bundle_path)
    return [*expected_outputs, bundle_path]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-dir", type=Path, default=ROOT / "packages/archive")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "packages/releases")
    args = parser.parse_args()
    for path in build_release(args.source_dir, args.output_dir):
        print(path)
    print("Local only. No tenant changes.")


if __name__ == "__main__":
    main()
