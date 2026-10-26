"""Build a manual, ERP-only SharePoint inventory and self-contained ZIP builder."""

import copy
import inspect
import json
from pathlib import Path
import sys
import uuid
import zipfile

from build_procurement_import_flow import (
    AUTH, ERP_SITE, JSON_HEADERS, SP_API, compose, condition, foreach,
    run_after, sp_http,
)

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.0.0"
NAME = "ERP Site Inventory"
SP = "shared_sharepointonline"
BASE = "/sites/HoustonOperationsERP/ERP Staging"


def variable(name, value, kind="SetVariable", after=()):
    return {"type": kind, "runAfter": run_after(*after),
            "inputs": {"name": name, "value": value}}


def fail(message):
    return compose("@int('INVENTORY STOP: " + message + "')")


def save(name, content, after=()):
    return sp_http(ERP_SITE, "POST",
        "_api/web/GetFolderByServerRelativeUrl('@{outputs('Export_Folder')}')/"
        f"Files/add(url='{name}',overwrite=false)",
        body=content, after=after)


def paging(prefix, catalog=None):
    """Each response is saved before advancing its continuation cursor."""
    page = prefix + "_Read"
    resource = f"items('{prefix}_Resources')"
    actions = {
        prefix + "_Start": variable("NextUri", "@" + resource + "?['uri']"),
        prefix + "_Reset_Page": variable("PageNumber", 0, after=(prefix + "_Start",)),
    }
    loop = {
        prefix + "_Check_Budget": condition("@lessOrEquals(variables('RequestCount'),996)", {},
            {prefix + "_Budget_Error": fail("1000-connector-request safety limit reached; partial export retained.")}),
        prefix + "_Check_Uri": condition("@startsWith(variables('NextUri'),'_api/web')", {},
            {prefix + "_Uri_Error": fail("Unexpected continuation URL; partial export retained.")},
            after=(prefix + "_Check_Budget",)),
        page: sp_http(ERP_SITE, "GET", "@variables('NextUri')", after=(prefix + "_Check_Uri",)),
        prefix + "_Count": variable("RequestCount", 2, "IncrementVariable", after=(page,)),
        prefix + "_Page": variable("PageNumber", 1, "IncrementVariable", after=(prefix + "_Count",)),
        prefix + "_Save": save(
            "@{concat(" + resource + "?['key'],'-',string(variables('PageNumber')),'.json')}",
            "@string(body('" + page + "'))", after=(prefix + "_Page",)),
    }
    last = prefix + "_Save"
    if catalog:
        target, key = catalog
        loop[prefix + "_Catalog"] = condition(
            f"@equals({resource}?['key'],'{key}')", {
                prefix + "_Catalog_Rows": foreach(f"@body('{page}')?['value']", {
                    prefix + "_Append": variable(target,
                        f"@items('{prefix}_Catalog_Rows')", "AppendToArrayVariable"),
                }),
            }, after=(last,))
        last = prefix + "_Catalog"
    loop[prefix + "_Next"] = variable("NextUri",
        f"@replace(coalesce(body('{page}')?['odata.nextLink'],"
        f"body('{page}')?['@odata.nextLink'],''),'{ERP_SITE}/','')", after=(last,))
    actions[prefix + "_Pages"] = {
        "type": "Until", "runAfter": run_after(prefix + "_Reset_Page"),
        "expression": "@equals(variables('NextUri'),'')",
        "limit": {"count": 100, "timeout": "PT1H"}, "actions": loop,
    }
    actions[prefix + "_Complete"] = condition("@empty(variables('NextUri'))", {},
        {prefix + "_Truncated": fail("100-page resource limit reached; export is incomplete.")},
        after=(prefix + "_Pages",))
    return actions


def definition():
    resources = [
        {"key": "site", "uri": "_api/web?$select=Id,Title,Description,Url,"
         "ServerRelativeUrl,HasUniqueRoleAssignments"},
        {"key": "root-folder", "uri": "_api/web/RootFolder?$select=ServerRelativeUrl,WelcomePage"},
        {"key": "theme", "uri": "_api/web/ThemeInfo"},
        {"key": "quick-launch", "uri": "_api/web/Navigation/QuickLaunch?$expand=Children/Children"},
        {"key": "top-navigation", "uri": "_api/web/Navigation/TopNavigationBar?$expand=Children/Children"},
        {"key": "lists", "uri": "_api/web/lists?$select=*,HasUniqueRoleAssignments,"
         "RootFolder/ServerRelativeUrl&$expand=RootFolder&$top=200"},
    ]
    actions = {
        "Run_Id": compose("@concat('ERP-Inventory-',formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),"
                          "'-',workflow()?['run']?['name'])"),
        "Export_Folder": compose(
            "@concat('" + BASE + "/',outputs('Run_Id'))", after=("Run_Id",)),
    }
    for name, kind, value, previous in (
        ("RequestCount", "integer", 4, "Export_Folder"),
        ("PageNumber", "integer", 0, "Initialize_RequestCount"),
        ("NextUri", "string", "", "Initialize_PageNumber"),
        ("ListCatalog", "array", [], "Initialize_NextUri"),
        ("ViewCatalog", "array", [], "Initialize_ListCatalog"),
    ):
        actions["Initialize_" + name] = {
            "type": "InitializeVariable", "runAfter": run_after(previous),
            "inputs": {"variables": [{"name": name, "type": kind, "value": value}]},
        }
    actions["Create_Export_Folder"] = sp_http(ERP_SITE, "POST", "_api/web/folders",
        body={"ServerRelativeUrl": "@outputs('Export_Folder')"}, after=("Initialize_ViewCatalog",))
    actions["Write_Start"] = save("START.json", "@string(outputs('Inventory_Contract'))",
                                after=("Inventory_Contract",))
    actions["Inventory_Contract"] = compose({
        "schemaVersion": "ERP-SITE-INVENTORY-1", "version": VERSION,
        "site": ERP_SITE, "runId": "@outputs('Run_Id')", "startedUtc": "@utcNow()",
        "records": "Visible non-user-information lists and libraries, including Site Pages.",
        "permissions": "Inheritance flags only. No ACLs, role assignments or membership.",
        "excluded": ["Document/attachment bytes", "Version history", "Hidden/system list records",
                     "External sites", "Power Automate definitions", "Tenant administration"],
        "navigation": "Top-level nodes and two child levels; deeper navigation is not traversed.",
        "consistency": "Sequential read, not a transactionally consistent snapshot.",
        "completion": "Only COMPLETE.json indicates all requested reads succeeded.",
        "privacy": "Business records may be sensitive; folder inherits ERP Staging access.",
    }, after=("Create_Export_Folder",))
    actions["Site_Resources"] = foreach(resources, paging("Site", ("ListCatalog", "lists")),
                                        after=("Write_Start",))
    list_uri = "concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')"
    list_actions = {
        "Reset_Views": variable("ViewCatalog", []),
        "List_Resources": foreach([
            {"key": "fields",
             "uri": "@" + list_uri + "/fields?$select=*,SchemaXml&$top=200')"},
            {"key": "views", "uri": "@" + list_uri + "/views?$top=200')"},
            {"key": "content-types",
             "uri": "@" + list_uri + "/ContentTypes?$top=200')"},
        ], paging("List", ("ViewCatalog", "views")), after=("Reset_Views",)),
        "View_Fields": foreach("@variables('ViewCatalog')", {
            "Check_View_Budget": condition("@lessOrEquals(variables('RequestCount'),996)", {},
                {"View_Budget_Error": fail("1000-connector-request safety limit reached; partial export retained.")}),
            "Read_View_Fields": sp_http(ERP_SITE, "GET",
                "@concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],"
                "''')/views(guid''',items('View_Fields')?['Id'],''')/ViewFields')",
                after=("Check_View_Budget",)),
            "Count_View_Requests": variable("RequestCount", 2, "IncrementVariable",
                                             after=("Read_View_Fields",)),
            "Save_View_Fields": save(
                "@{concat(items('Inspect_Lists')?['Id'],'-view-',items('View_Fields')?['Id'],"
                "'-fields.json')}", "@string(body('Read_View_Fields'))", after=("Count_View_Requests",)),
        }, after=("List_Resources",)),
        "Business_Records": condition(
            "@and(equals(items('Inspect_Lists')?['Hidden'],false),"
            "not(equals(items('Inspect_Lists')?['BaseTemplate'],112)))", {
                "Record_Resources": foreach([{
                    "key": "@concat(items('Inspect_Lists')?['Id'],'-items')",
                    "uri": "@if(equals(items('Inspect_Lists')?['BaseType'],1)," +
                           list_uri + "/items?$select=*,HasUniqueRoleAssignments,File/Length,"
                           "File/UniqueId,File/ServerRelativeUrl,Folder/ServerRelativeUrl"
                           "&$expand=File,Folder&$orderby=Id asc&$top=200')," +
                           list_uri + "/items?$select=*,HasUniqueRoleAssignments"
                           "&$orderby=Id asc&$top=200'))",
                }], paging("Record")),
            }, after=("View_Fields",)),
    }
    # View catalog is per list, so filenames must also carry that list's identity.
    list_actions["List_Resources"]["actions"]["List_Pages"]["actions"]["List_Save"] = save(
        "@{concat(items('Inspect_Lists')?['Id'],'-',items('List_Resources')?['key'],"
        "'-',string(variables('PageNumber')),'.json')}",
        "@string(body('List_Read'))", after=("List_Page",))
    actions["Inspect_Lists"] = foreach("@variables('ListCatalog')", list_actions,
                                      after=("Site_Resources",))
    actions["Write_Complete"] = save("COMPLETE.json", "@string(outputs('Completion'))",
                                    after=("Completion",))
    actions["Completion"] = compose({
        "schemaVersion": "ERP-SITE-INVENTORY-1", "runId": "@outputs('Run_Id')",
        "completedUtc": "@utcNow()", "catalogListCount": "@length(variables('ListCatalog'))",
        "connectorRequestsWithoutRetries": "@variables('RequestCount')",
        "folder": "@outputs('Export_Folder')",
        "status": "COMPLETE",
    }, after=("Inspect_Lists",))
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


def build_package(starter, output, contract, *, name=None, description=None):
    display_name = NAME if name is None else name
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the starter export.")
    with zipfile.ZipFile(starter) as archive:
        names = [n for n in archive.namelist() if n.endswith("/definition.json")]
        if len(names) != 1:
            raise ValueError("Starter must contain one flow.")
        name = names[0]
        original_id = name.split("/")[-2]
        old = json.loads(archive.read(name).decode("utf-8-sig"))
        api = json.loads(archive.read(name.replace("definition.json", "apisMap.json")))
        connections = json.loads(archive.read(name.replace("definition.json", "connectionsMap.json")))
        manifest = json.loads(archive.read("manifest.json"))
        identity = str(uuid.uuid4())
        dependencies = [api[SP], connections[SP]]
        resource = copy.deepcopy(manifest["resources"][original_id])
        resource.update(suggestedCreationType="New", dependsOn=dependencies)
        resource["details"]["displayName"] = display_name
        manifest["resources"] = {identity: resource, **{
            key: manifest["resources"][key] for key in dependencies}}
        manifest["details"].update(
            displayName=display_name, description=description if description is not None else
            "Manual ERP-only inventory; sensitive business record export.")
        old["name"] = identity
        old["id"] = f"/providers/Microsoft.Flow/flows/{identity}"
        old["properties"]["displayName"] = display_name
        old["properties"]["definition"] = contract
        old["properties"]["connectionReferences"] = {
            SP: copy.deepcopy(old["properties"]["connectionReferences"][SP])}
        old["properties"]["connectionReferences"][SP]["source"] = "Embedded"
        files = {
            "manifest.json": manifest,
            "Microsoft.Flow/flows/manifest.json": {
                "packageSchemaVersion": "1.0", "flowAssets": {"assetPaths": [identity]}},
            f"Microsoft.Flow/flows/{identity}/definition.json": old,
            f"Microsoft.Flow/flows/{identity}/apisMap.json": {SP: api[SP]},
            f"Microsoft.Flow/flows/{identity}/connectionsMap.json": {SP: connections[SP]},
        }
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as out:
            for path, value in files.items():
                out.writestr(path, json.dumps(value, indent=2))


def installer():
    embedded = "\n".join([
        "import copy, json, sys, uuid, zipfile", "from pathlib import Path",
        f"SP={SP!r}", f"NAME={NAME!r}", inspect.getsource(build_package),
        "build_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')))",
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
    $picker.Title = "Select an existing exported ERP flow ZIP (read-only template)"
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
    $output = Join-Path $OutputDirectory "ERP_Site_Inventory_v__VERSION__.zip"
    & $PythonPath (Join-Path $work "build.py") $StarterPackage $output (Join-Path $work "contract.json")
    if ($LASTEXITCODE -ne 0) { throw "Inventory ZIP build failed." }
    Write-Host "Built: $output" -ForegroundColor Green
    Write-Host "Import as CREATE AS NEW: ERP Site Inventory. Select your existing SharePoint connection."
    Write-Host "Run manually once. Output: ERP Staging / ERP-Inventory-<timestamp>-<run>."
    Write-Host "Accept only a folder containing COMPLETE.json. Business records may be sensitive."
}
finally {
    Remove-Item -LiteralPath (Join-Path $work "build.py") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath (Join-Path $work "contract.json") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
'''.replace("__CODE__", embedded).replace("__CONTRACT__", json.dumps(definition(), indent=2)).replace(
        "__VERSION__", VERSION)


if __name__ == "__main__":
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
    build_package(starter, ROOT / "packages/releases" / f"ERP_Site_Inventory_v{VERSION}.zip", definition())
    (ROOT / "powershell" / "ERP Site Inventory.ps1").write_text(installer(), encoding="utf-8-sig")
    print(f"Built {NAME} v{VERSION}. No site changes or live reads performed.")
