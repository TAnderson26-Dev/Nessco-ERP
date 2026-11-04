"""Build "ERP Flow Inventory": one manual run that records which flows exist in the tenant and how they are set.

Output folder: ERP Staging/ERP-Flows-<UTC>-<run>/ (START.json first, COMPLETE.json last).

  environments.json            Power Automate environments the account can see (ListUserEnvironments)
  flows-<env>.json             flows the account created: state, created/modified, connections, trigger
                               and action summary, suspension estimate (ListMyFlows)
  admin-flows-<env>.json       every flow in the environment incl. soft-deleted, when the account is an
                               environment admin (ListFlowsInEnvironment_V2); otherwise recorded in errors.json
  definition-<flowId>.json     full definition of each of the account's flows, when the account is an
                               environment admin (AdminGetFlow includeFlowDefinition); the first refusal stops
                               further attempts and is recorded once
  errors.json, COMPLETE.json   as in ERP Health Check

Rules: Power Automate Management is used READ ONLY (no Update/Start/Stop/Delete/Resubmit/Modify actions);
SharePoint writes only the export files into ERP Staging. Analyze offline with
`python -m tools.diag health <this export> [<ERP Health Check export>]`.
"""

import copy
import inspect
import json
from pathlib import Path
import sys
import uuid
import zipfile

from build_procurement_import_flow import AUTH, ERP_SITE, compose, condition, foreach, run_after, sp_http
from build_site_inventory_flow import SP, save, variable

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.0.1"
NAME = "ERP Flow Inventory"
BASE = "/sites/HoustonOperationsERP/ERP Staging"
SCHEMA = "ERP-FLOW-INVENTORY-1"
FM = "shared_flowmanagement"
FM_API = "/providers/Microsoft.PowerApps/apis/shared_flowmanagement"
READ_OPERATIONS = ("ListUserEnvironments", "ListMyFlows", "ListFlowsInEnvironment_V2", "AdminGetFlow")
ANY = ("Succeeded", "Failed", "TimedOut", "Skipped")
FAILED = ("Failed", "TimedOut")
EMPTY_ARRAY = "variables('EmptyArray')"


def fm(operation, parameters=None, after=()):
    if operation not in READ_OPERATIONS:
        raise ValueError(f"{operation} is not a read-only operation")
    return {"runAfter": run_after(*after), "type": "OpenApiConnection",
            "inputs": {"host": {"apiId": FM_API, "connectionName": FM, "operationId": operation},
                       "parameters": parameters or {}, "authentication": AUTH}}


def detail(action):
    return f"@take(string(coalesce(body('{action}'),actions('{action}')?['error'],'')),1500)"


def error_entry(resource, code, action):
    return {"resource": resource, "code": code, "utc": "@utcNow()",
            "statusCode": f"@outputs('{action}')?['statusCode']", "detail": detail(action)}


def read_and_save(action, call, file_name, resource, code="READ_FAILED", extra_ok=None, after=()):
    """Call, then save the body or record the failure; never stops the run."""
    ok = {action + "_Save": save(file_name, f"@string(body('{action}'))")}
    ok.update(extra_ok or {})
    return {
        action: call | {"runAfter": run_after(*after)},
        action + "_Outcome": condition(f"@equals(actions('{action}')?['status'],'Succeeded')", ok, {
            action + "_Error": {"type": "AppendToArrayVariable", "runAfter": {},
                                "inputs": {"name": "Errors", "value": error_entry(resource, code, action)}},
        }) | {"runAfter": run_after(action, statuses=("Succeeded",) + FAILED)},
    }


def definition():
    env = "items('Each_Environment')?['name']"
    flow = "items('Each_Flow')?['name']"
    actions = {
        "Run_Id": compose("@concat('ERP-Flows-',formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),"
                          "'-',workflow()?['run']?['name'])"),
        "Export_Folder": compose("@concat('" + BASE + "/',outputs('Run_Id'))", after=("Run_Id",)),
    }
    previous = "Export_Folder"
    for name, kind, value in (("Errors", "array", []), ("EmptyArray", "array", []),
                              ("AdminDenied", "boolean", False),
                              ("FlowCount", "integer", 0), ("DefinitionCount", "integer", 0)):
        actions["Initialize_" + name] = {
            "type": "InitializeVariable", "runAfter": run_after(previous),
            "inputs": {"variables": [{"name": name, "type": kind, "value": value}]}}
        previous = "Initialize_" + name
    actions["Create_Export_Folder"] = sp_http(ERP_SITE, "POST", "_api/web/folders",
        body={"ServerRelativeUrl": "@outputs('Export_Folder')"}, after=(previous,))
    actions["Inventory_Contract"] = compose({
        "schemaVersion": SCHEMA, "version": VERSION, "site": ERP_SITE, "runId": "@outputs('Run_Id')",
        "startedUtc": "@utcNow()", "environment": "@workflow()?['tags']?['environmentName']",
        "operations": list(READ_OPERATIONS),
        "scope": "Flows the run account created, in every environment it can see; tenant-wide flow list and "
                 "full definitions only when the account is an environment admin.",
        "readOnly": "Power Automate Management read operations only; no flow is changed, started or stopped.",
        "completion": "COMPLETE.json status COMPLETE only when errors.json is empty.",
    }, after=("Create_Export_Folder",))
    actions["Write_Start"] = save("START.json", "@string(outputs('Inventory_Contract'))",
                                  after=("Inventory_Contract",))
    actions.update(read_and_save("List_Environments", fm("ListUserEnvironments"), "environments.json",
                                 "environments", after=("Write_Start",)))
    actions["List_Environments"]["runAfter"] = run_after("Write_Start", statuses=ANY)

    per_flow = {
        "Definition_Guard": condition("@not(variables('AdminDenied'))", {
            "Get_Definition": fm("AdminGetFlow", {"environmentName": "@" + env, "flowName": "@" + flow,
                                                  "includeFlowDefinition": True}),
            "Get_Definition_Outcome": condition("@equals(actions('Get_Definition')?['status'],'Succeeded')", {
                "Get_Definition_Save": save("@{concat('definition-'," + flow + ",'.json')}",
                                            "@string(body('Get_Definition'))"),
                "Count_Definition": variable("DefinitionCount", 1, "IncrementVariable",
                                             after=("Get_Definition_Save",)),
            }, {
                "Admin_Refused": variable("AdminDenied", True),
                "Admin_Refused_Error": {"type": "AppendToArrayVariable", "runAfter": run_after("Admin_Refused"),
                    "inputs": {"name": "Errors", "value": error_entry(
                        "@concat('definition-'," + flow + ")", "DEFINITIONS_NOT_AVAILABLE", "Get_Definition")}},
            }) | {"runAfter": run_after("Get_Definition", statuses=("Succeeded",) + FAILED)},
        }),
        "Count_Flow": variable("FlowCount", 1, "IncrementVariable") | {
            "runAfter": run_after("Definition_Guard", statuses=ANY)},
    }
    per_env = {
        **read_and_save("List_My_Flows", fm("ListMyFlows", {"environmentName": "@" + env}),
                        "@{concat('flows-'," + env + ",'.json')}", "@concat('flows-'," + env + ")"),
        **read_and_save("List_Admin_Flows", fm("ListFlowsInEnvironment_V2", {
            "environmentName": "@" + env, "expandSuspensionInfo": True, "includeSoftDeletedFlows": True}),
            "@{concat('admin-flows-'," + env + ",'.json')}", "@concat('admin-flows-'," + env + ")",
            code="ADMIN_LIST_NOT_AVAILABLE"),
        "Each_Flow": foreach("@coalesce(body('List_My_Flows')?['value']," + EMPTY_ARRAY + ")", per_flow),
    }
    per_env["List_Admin_Flows"]["runAfter"] = run_after("List_My_Flows_Outcome", statuses=ANY)
    per_env["Each_Flow"]["runAfter"] = run_after("List_Admin_Flows_Outcome", statuses=ANY)
    actions["Each_Environment"] = foreach(
        "@coalesce(body('List_Environments')?['value']," + EMPTY_ARRAY + ")", per_env) | {
        "runAfter": run_after("List_Environments_Outcome", statuses=ANY)}
    actions["Write_Errors"] = save("errors.json", "@string(variables('Errors'))") | {
        "runAfter": run_after("Each_Environment", statuses=ANY)}
    actions["Completion"] = compose({
        "schemaVersion": SCHEMA, "runId": "@outputs('Run_Id')", "completedUtc": "@utcNow()",
        "status": "@if(empty(variables('Errors')),'COMPLETE','COMPLETE_WITH_ERRORS')",
        "errorCount": "@length(variables('Errors'))",
        "environments": "@length(coalesce(body('List_Environments')?['value']," + EMPTY_ARRAY + "))",
        "flows": "@variables('FlowCount')", "definitions": "@variables('DefinitionCount')",
        "adminDefinitions": "@not(variables('AdminDenied'))", "folder": "@outputs('Export_Folder')",
    }) | {"runAfter": run_after("Write_Errors", statuses=ANY)}
    actions["Write_Complete"] = save("COMPLETE.json", "@string(outputs('Completion'))", after=("Completion",))
    return {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {"$authentication": {"defaultValue": {}, "type": "SecureObject"},
                       "$connections": {"defaultValue": {}, "type": "Object"}},
        "triggers": {"manual": {"type": "Request", "kind": "Button",
            "inputs": {"schema": {"type": "object", "properties": {}, "required": []}},
            "runtimeConfiguration": {"concurrency": {"runs": 1}}}},
        "actions": actions,
    }


def build_package(starter, output, contract, *, name, description):
    """SharePoint connection comes from the starter export; the Power Automate Management connection
    reference is added in the same shape as the starter's, to be selected or created at import."""
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the starter export.")
    with zipfile.ZipFile(starter) as archive:
        names = [n for n in archive.namelist() if n.endswith("/definition.json")]
        if len(names) != 1:
            raise ValueError("Starter must contain one flow.")
        path = names[0]
        original_id = path.split("/")[-2]
        old = json.loads(archive.read(path).decode("utf-8-sig"))
        api = json.loads(archive.read(path.replace("definition.json", "apisMap.json")))
        connections = json.loads(archive.read(path.replace("definition.json", "connectionsMap.json")))
        manifest = json.loads(archive.read("manifest.json"))
    sp_api = manifest["resources"][api[SP]]
    sp_conn = manifest["resources"][connections[SP]]
    fm_api_id, fm_conn_id, identity = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    icon = sp_api["details"].get("iconUri", "").replace("sharepointonline", "flowmanagement")
    fm_api = copy.deepcopy(sp_api)
    fm_api.update(id=FM_API, name=FM, details={"displayName": "Power Automate Management", "iconUri": icon})
    fm_conn = copy.deepcopy(sp_conn)
    fm_conn.update(details={"displayName": "Power Automate Management", "iconUri": icon}, dependsOn=[fm_api_id])
    dependencies = [api[SP], connections[SP], fm_api_id, fm_conn_id]
    resource = copy.deepcopy(manifest["resources"][original_id])
    resource.update(suggestedCreationType="New", dependsOn=dependencies)
    resource["details"]["displayName"] = name
    manifest["resources"] = {identity: resource, api[SP]: sp_api, connections[SP]: sp_conn,
                             fm_api_id: fm_api, fm_conn_id: fm_conn}
    manifest["details"].update(displayName=name, description=description)
    sp_ref = copy.deepcopy(old["properties"]["connectionReferences"][SP])
    sp_ref["source"] = "Embedded"
    fm_ref = {"connectionName": "shared-flowmanagemen-" + str(uuid.uuid4()), "source": "Embedded",
              "id": FM_API, "tier": "NotSpecified", "apiName": "flowmanagement"}
    old["name"] = identity
    old["id"] = f"/providers/Microsoft.Flow/flows/{identity}"
    old["properties"].update(displayName=name, definition=contract,
                             connectionReferences={SP: sp_ref, FM: fm_ref})
    files = {
        "manifest.json": manifest,
        "Microsoft.Flow/flows/manifest.json": {"packageSchemaVersion": "1.0", "flowAssets": {"assetPaths": [identity]}},
        f"Microsoft.Flow/flows/{identity}/definition.json": old,
        f"Microsoft.Flow/flows/{identity}/apisMap.json": {SP: api[SP], FM: fm_api_id},
        f"Microsoft.Flow/flows/{identity}/connectionsMap.json": {SP: connections[SP], FM: fm_conn_id},
    }
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as out:
        for member, value in files.items():
            out.writestr(member, json.dumps(value, indent=2))


DESCRIPTION = "Manual, read-only Power Automate inventory: flows, state, connections, definitions (admin only)."


def installer():
    embedded = "\n".join([
        "import copy, json, sys, uuid, zipfile", "from pathlib import Path",
        f"SP={SP!r}", f"FM={FM!r}", f"FM_API={FM_API!r}", f"NAME={NAME!r}", f"DESCRIPTION={DESCRIPTION!r}",
        inspect.getsource(build_package),
        "build_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')),"
        " name=NAME, description=DESCRIPTION)",
    ])
    return r'''param(
    [string]$StarterPackage,
    [string]$OutputDirectory = $PSScriptRoot,
    [string]$PythonPath
)
$ErrorActionPreference = "Stop"
if (-not $StarterPackage) {
    Add-Type -AssemblyName System.Windows.Forms
    $picker = New-Object System.Windows.Forms.OpenFileDialog
    $picker.Title = "Select an existing exported ERP flow ZIP with a SharePoint connection (read-only template)"
    $picker.Filter = "Power Automate ZIP (*.zip)|*.zip"
    if ($picker.ShowDialog() -ne "OK") { throw "No starter selected." }
    $StarterPackage = $picker.FileName
}
if (-not $PythonPath) {
    $PythonPath = Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $PythonPath)) {
        $PythonPath = (Get-Command python -ErrorAction Stop).Source
    }
}
$null = New-Item -ItemType Directory -Path $OutputDirectory -Force
$work = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$null = New-Item -ItemType Directory -Path $work
try {
    $code = @'
__CODE__
'@
    $contract = @'
__CONTRACT__
'@
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $work "build.py"), $code, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $work "contract.json"), $contract, $utf8)
    $output = Join-Path $OutputDirectory "ERP_Flow_Inventory_v__VERSION__.zip"
    & $PythonPath (Join-Path $work "build.py") $StarterPackage $output (Join-Path $work "contract.json")
    if ($LASTEXITCODE -ne 0) { throw "Flow inventory ZIP build failed." }
    Write-Host "Built: $output" -ForegroundColor Green
    Write-Host "Import as CREATE AS NEW: ERP Flow Inventory. Select your SharePoint connection and select or"
    Write-Host "create a Power Automate Management connection (same account that owns the ERP flows)."
    Write-Host "Run manually. Output: ERP Staging / ERP-Flows-<timestamp>-<run>."
    Write-Host "Download that folder and analyze: python -m tools.diag health <flows ZIP> [<health ZIP>]"
}
finally {
    Remove-Item -LiteralPath (Join-Path $work "build.py") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $work "contract.json") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
'''.replace("__CODE__", embedded).replace("__CONTRACT__", json.dumps(definition(), indent=2)).replace(
        "__VERSION__", VERSION)


if __name__ == "__main__":
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted(
        (ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
    build_package(starter, ROOT / "packages/releases" / f"ERP_Flow_Inventory_v{VERSION}.zip", definition(),
                  name=NAME, description=DESCRIPTION)
    (ROOT / "powershell" / "ERP Flow Inventory.ps1").write_text(installer(), encoding="utf-8-sig")
    print(f"Built {NAME} v{VERSION}. No site changes or live reads performed.")
