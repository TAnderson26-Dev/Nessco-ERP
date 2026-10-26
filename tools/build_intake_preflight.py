"""Collect bounded source/destination contracts without modifying project sources."""

import argparse
from pathlib import Path
import re
import uuid

from build_procurement_import_flow import ERP_SITE, compose, condition, foreach, sp_http
from build_site_inventory_flow import build_package, save, variable


ROOT = Path(__file__).resolve().parent.parent
SOURCE = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
NAME = "ERP Intake Contract Check"
VERSION = "1.0.0"
DESTINATIONS = (
    "ERP Projects", "ERP Requisitions", "ERP Material Demand Lines",
    "ERP Source Documents", "ERP Intake Log", "ERP Reconciliation Control",
    "ERP Invoices", "ERP PO Lines",
)


def libraries():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    rows = re.findall(r"\| `(\d{6} Projects(?: Dubai)?)` \| `([A-F0-9-]{36})` \|", text)
    if len(rows) != 13 or len({row[0] for row in rows}) != 13:
        raise ValueError("Expected exactly 13 approved source roots in README")
    if len({row[1] for row in rows}) != 13:
        raise ValueError("Source GUIDs must be unique")
    for _, identity in rows:
        uuid.UUID(identity)
    return [{"root": root, "id": identity.lower()} for root, identity in rows]


def guard(expression, message, after=()):
    return condition(expression, {}, {
        "Stop_" + message: compose("@int('INTAKE CONTRACT CHECK: " + message + "')")
    }, after=after)


def field_pages(prefix, site, base):
    read = prefix + "_Read_Fields"
    pages = {
        read: sp_http(site, "GET", "@variables('NextUri')"),
        prefix + "_Increment": variable("FieldPage", 1, "IncrementVariable", after=(read,)),
        prefix + "_Save_Fields": save(
            "@{concat('" + prefix + "-',items('Inspect_" + prefix + "')?['key'],"
            "'-fields-',string(variables('FieldPage')),'.json')}",
            "@string(body('" + read + "'))", after=(prefix + "_Increment",)),
        prefix + "_Next": variable(
            "NextUri", "@replace(coalesce(body('" + read + "')?['odata.nextLink'],"
            "body('" + read + "')?['@odata.nextLink'],''),'" + site + "/','')",
            after=(prefix + "_Save_Fields",)),
        prefix + "_Check_Next": guard(
            "@or(empty(variables('NextUri')),and("
            "startsWith(variables('NextUri')," + base + "),"
            "contains(variables('NextUri'),'/fields?')))",
            prefix + "_INVALID_CONTINUATION", after=(prefix + "_Next",)),
    }
    return {
        prefix + "_Reset_Page": variable("FieldPage", 0),
        prefix + "_Set_Uri": variable(
            "NextUri", "@concat(" + base + ",'/fields?$select=*,SchemaXml&$top=200')",
            after=(prefix + "_Reset_Page",)),
        prefix + "_Field_Pages": {
            "type": "Until", "runAfter": {prefix + "_Set_Uri": ["Succeeded"]},
            "expression": "@empty(variables('NextUri'))",
            "limit": {"count": 5, "timeout": "PT10M"}, "actions": pages,
        },
        prefix + "_Fields_Complete": guard(
            "@empty(variables('NextUri'))", prefix + "_FIELDS_INCOMPLETE",
            after=(prefix + "_Field_Pages",)),
    }


def definition():
    actions = {
        "Run_Id": compose("@concat('ERP-Intake-Contracts-',"
                          "formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),'-',workflow()?['run']?['name'])"),
        "Export_Folder": compose(
            "@concat('/sites/HoustonOperationsERP/ERP Staging/',outputs('Run_Id'))",
            after=("Run_Id",)),
        "Initialize_FieldPage": {
            "type": "InitializeVariable", "runAfter": {"Export_Folder": ["Succeeded"]},
            "inputs": {"variables": [{"name": "FieldPage", "type": "integer", "value": 0}]},
        },
        "Initialize_NextUri": {
            "type": "InitializeVariable", "runAfter": {"Initialize_FieldPage": ["Succeeded"]},
            "inputs": {"variables": [{"name": "NextUri", "type": "string", "value": ""}]},
        },
        "Create_Export_Folder": sp_http(ERP_SITE, "POST", "_api/web/folders", body={
            "ServerRelativeUrl": "@outputs('Export_Folder')"}, after=("Initialize_NextUri",)),
        "Contract": compose({
            "schemaVersion": "ERP-INTAKE-CONTRACT-CHECK-1", "version": VERSION,
            "sourceSite": SOURCE, "destinationSite": ERP_SITE, "libraries": libraries(),
            "destinations": list(DESTINATIONS),
            "privacy": "Restricted operational metadata: editor identity and one item path per library.",
            "actorMeaning": "Observed source Editor, not proof of historical trigger actor or audit history.",
            "scope": "No file bytes, full scans, source writes, schema changes or existing-record updates.",
            "limits": "Five 200-field pages per library/list; at most one item sample per source.",
        }, after=("Create_Export_Folder",)),
        "Write_Start": save("START.json", "@string(outputs('Contract'))", after=("Contract",)),
    }
    base = "concat('_api/web/lists(guid''',items('Inspect_Source')?['id'],''')')"
    source = {
        "Source_Metadata": sp_http(SOURCE, "GET", "@concat(" + base +
            ",'?$select=Id,Title,BaseTemplate,Hidden,RootFolder/ServerRelativeUrl&$expand=RootFolder')"),
        "Source_Validate": guard(
            "@and(equals(toLower(body('Source_Metadata')?['Id']),items('Inspect_Source')?['id']),"
            "equals(body('Source_Metadata')?['BaseTemplate'],101),"
            "equals(body('Source_Metadata')?['Hidden'],false),"
            "equals(body('Source_Metadata')?['RootFolder']?['ServerRelativeUrl'],"
            "concat('/sites/SystemsIntegrationProjects/',items('Inspect_Source')?['root'])))",
            "SOURCE_ROOT_MISMATCH", after=("Source_Metadata",)),
        "Source_Save_Metadata": save(
            "@{concat('Source-',items('Inspect_Source')?['key'],'-metadata.json')}",
            "@string(body('Source_Metadata'))", after=("Source_Validate",)),
        **field_pages("Source", SOURCE, base),
        "Source_Editor_Sample": sp_http(SOURCE, "GET", "@concat(" + base +
            ",'/items?$select=Id,FileRef,FSObjType,Modified,Editor/Id,Editor/Title,Editor/EMail,"
            "Author/Id,Author/Title,Author/EMail&$expand=Editor,Author"
            "&$orderby=Id asc&$top=1')",
            after=("Source_Fields_Complete",)),
        "Source_Save_Sample": save(
            "@{concat('Source-',items('Inspect_Source')?['key'],'-editor-sample.json')}",
            "@string(body('Source_Editor_Sample'))", after=("Source_Editor_Sample",)),
    }
    source["Source_Reset_Page"]["runAfter"] = {"Source_Save_Metadata": ["Succeeded"]}
    actions["Inspect_Source"] = foreach(
        [{**entry, "key": entry["id"]} for entry in libraries()], source, after=("Write_Start",))
    base = "concat('_api/web/lists/getbytitle(''',items('Inspect_Target')?['title'],''')')"
    target = {
        "Target_Metadata": sp_http(ERP_SITE, "GET", "@concat(" + base +
            ",'?$select=Id,Title,BaseTemplate,RootFolder/ServerRelativeUrl&$expand=RootFolder')"),
        "Target_Save_Metadata": save(
            "@{concat('Target-',items('Inspect_Target')?['key'],'-metadata.json')}",
            "@string(body('Target_Metadata'))", after=("Target_Metadata",)),
        **field_pages("Target", ERP_SITE, base),
    }
    target["Target_Reset_Page"]["runAfter"] = {"Target_Save_Metadata": ["Succeeded"]}
    actions["Inspect_Target"] = foreach(
        [{"title": title, "key": title.replace(" ", "-")} for title in DESTINATIONS],
        target, after=("Inspect_Source",))
    actions["Completion_Report"] = compose({
        "schemaVersion": "ERP-INTAKE-CONTRACT-CHECK-1", "outcome": "COMPLETE",
        "librariesChecked": 13, "destinationsChecked": len(DESTINATIONS),
        "completedUtc": "@utcNow()", "exportFolder": "@outputs('Export_Folder')",
        "note": "Read access and observed metadata only; no write-permission or runtime acceptance proof.",
    }, after=("Inspect_Target",))
    actions["Write_Complete"] = save(
        "COMPLETE.json", "@string(outputs('Completion_Report'))", after=("Completion_Report",))
    return {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {"$authentication": {"defaultValue": {}, "type": "SecureObject"},
                       "$connections": {"defaultValue": {}, "type": "Object"}},
        "triggers": {"manual": {"type": "Request", "kind": "Button",
            "inputs": {"schema": {"type": "object", "properties": {}}},
            "runtimeConfiguration": {"concurrency": {"runs": 1}}}},
        "actions": actions,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("starter", type=Path, help="Existing ERP flow export; read-only template")
    args = parser.parse_args()
    output = ROOT / "packages/releases" / f"ERP_Intake_Contract_Check_v{VERSION}.zip"
    build_package(args.starter, output, definition(), name=NAME, description=(
        "Manual read-only project/ERP contract check; exports field metadata and "
        "one observed editor sample per source into ERP Staging. No intake updates."))
    print(output)


if __name__ == "__main__":
    main()
