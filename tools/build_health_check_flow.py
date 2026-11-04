"""Build "ERP Health Check": one manual run that exports everything needed to judge site health.

Output folder: ERP Staging/ERP-Health-<UTC>-<run>/ (START.json first, COMPLETE.json last).

  site-*.json                 web, current user, effective permissions, time zone
  lists-1.json                every ERP list/library with ItemCount and LastItemModifiedDate
  <listId>-fields-N.json      every list's fields (same layout as ERP Site Inventory)
  <listId>-items-N.json       every record of every visible ERP list (ERP Staging excluded)
  probe-results.json          create/read/update/recycle probe on each visible generic ERP list
  source-<libId>-list.json    source library metadata (READ ONLY)
  source-<libId>-items-N.json source file metadata: id, unique id, path, modified, editor, size
  trackers.json               every "PO Tracker*.xlsx" found in the source libraries, newest first
  tracker-<uniqueId>.xlsx     content copy of the newest trackers (source GET only; copy lives in ERP Staging)
  errors.json                 every read/save that failed or was not attempted, with the reason
  COMPLETE.json               status COMPLETE, or COMPLETE_WITH_ERRORS when errors.json is not empty

Rules: source site GET only (HTTP GET, GetFileContentByPath); writes only to the ERP site (export files, folder, probe items that
are recycled immediately); one failed read is recorded and the run continues; a 996-request
budget stops further reads and records what was not read. Source reads keep 2 requests per PO Tracker
found (up to the copy limit) so the trackers already found can still be copied.

Inputs: Part ALL (default), ERP (site, lists, records, probes) or SOURCE (source libraries and trackers),
and for ALL/SOURCE an optional comma-separated list of 6-digit library numbers. Bad inputs stop the run
before anything is read or written. COMPLETE.json lists the libraries left unread (resumeLibraries) as
the input for a Part SOURCE run. Analyze offline with
`python -m tools.diag health <downloaded folder or ZIP> [<Part SOURCE export> ...]`.
"""

import inspect
import json
from pathlib import Path
import sys

from build_intake_preflight import libraries
from build_procurement_import_flow import (
    ERP_SITE, JSON_HEADERS, MERGE_HEADERS, compose, condition, foreach, query, run_after, select, sp_http,
    sp_operation,
)
from build_site_inventory_flow import SP, build_package, save, variable

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.1.2"
NAME = "ERP Health Check"
SOURCE = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
BASE = "/sites/HoustonOperationsERP/ERP Staging"
SCHEMA = "ERP-HEALTH-CHECK-1"
BUDGET = 996
ANY = ("Succeeded", "Failed", "TimedOut", "Skipped")
FAILED = ("Failed", "TimedOut")
ERP_ITEM_PAGE = 500
SOURCE_ITEM_PAGE = 2000
PAGE_LIMIT = 100
TRACKER_LIMIT = 30
SOURCE_PATH = "/sites/SystemsIntegrationProjects"
RECYCLE_HEADERS = dict(JSON_HEADERS, **{"IF-MATCH": "*"})
EMPTY_TEXT = "@string('')"
EMPTY_ARRAY = "variables('EmptyArray')"
PARTS = ("ALL", "ERP", "SOURCE")
# Both if() branches are null-safe; do not rely on short-circuit evaluation.
PART = ("@if(empty(trim(coalesce(triggerBody()?['text'],''))),'ALL',"
        "toUpper(trim(coalesce(triggerBody()?['text'],''))))")
# Requests kept back during source reads so every PO Tracker found so far, plus one found on the page
# about to be read, can still be copied (2 requests each, newest TRACKER_LIMIT only).
TRACKER_RESERVE = f"mul(2,min(add(length(variables('TrackerFiles')),1),{TRACKER_LIMIT}))"
SOURCES_RUN = "@if(equals(outputs('Part'),'ERP')," + EMPTY_ARRAY + ",body('Selected_Sources'))"


def detail(action):
    return f"@take(string(coalesce(body('{action}'),actions('{action}')?['error'],'')),1500)"


def error_entry(resource, code, action=None, reason=""):
    return {"resource": resource, "code": code, "utc": "@utcNow()", "reason": reason,
            "statusCode": f"@outputs('{action}')?['statusCode']" if action else None,
            "detail": detail(action) if action else ""}


def within_budget(reserve=None):
    used = f"add(variables('RequestCount'),{reserve})" if reserve else "variables('RequestCount')"
    return f"lessOrEquals({used},{BUDGET - 2})"


def paging(prefix, site, key, uri, after=(), on_page=None, reserve=None):
    """Read every page of one resource into <key>-N.json; failures are recorded, never fatal."""
    read, save_page = prefix + "_Read", prefix + "_Save"
    budget_ok = within_budget(reserve)
    resource = "@" + key
    name = "@{concat(" + key + ",'-',string(variables('PageNumber')),'.json')}"
    saved = {
        prefix + "_Page": variable("PageNumber", 1, "IncrementVariable"),
        save_page: save(name, f"@string(body('{read}'))", after=(prefix + "_Page",)),
        prefix + "_Save_Error": {"type": "AppendToArrayVariable",
            "runAfter": run_after(save_page, statuses=FAILED),
            "inputs": {"name": "Errors", "value": error_entry(resource, "SAVE_FAILED", save_page)}},
        prefix + "_End_After_Save_Error": variable("NextUri", EMPTY_TEXT, after=(prefix + "_Save_Error",)),
    }
    last = save_page
    for action_name, action in (on_page or {}).items():
        saved[action_name] = action | {"runAfter": run_after(last)}
        last = action_name
    saved[prefix + "_Next"] = variable("NextUri",
        f"@replace(coalesce(body('{read}')?['odata.nextLink'],"
        f"body('{read}')?['@odata.nextLink'],''),'{site}/','')", after=(last,))
    guarded = {
        read: sp_http(site, "GET", "@variables('NextUri')"),
        prefix + "_Count": variable("RequestCount", 2, "IncrementVariable") | {
            "runAfter": run_after(read, statuses=("Succeeded",) + FAILED)},
        prefix + "_Outcome": condition(f"@equals(actions('{read}')?['status'],'Succeeded')", saved, {
            prefix + "_Record_Read_Error": {"type": "AppendToArrayVariable", "runAfter": {},
                "inputs": {"name": "Errors", "value": error_entry(resource, "READ_FAILED", read)}},
            prefix + "_End_After_Read_Error": variable("NextUri", EMPTY_TEXT,
                                                        after=(prefix + "_Record_Read_Error",)),
        }, after=(prefix + "_Count",)),
    }
    loop = {
        prefix + "_Guard": condition(
            f"@and({budget_ok},"
            "startsWith(variables('NextUri'),'_api/web'))", guarded, {
                prefix + "_Record_Not_Read": {"type": "AppendToArrayVariable", "runAfter": {},
                    "inputs": {"name": "Errors", "value": error_entry(resource, "NOT_READ", reason=
                        f"@if({budget_ok},"
                        "'UNSAFE_CONTINUATION_URL','REQUEST_BUDGET_REACHED')")}},
                prefix + "_End_Not_Read": variable("NextUri", EMPTY_TEXT, after=(prefix + "_Record_Not_Read",)),
            }),
    }
    return {
        prefix + "_Start": variable("NextUri", uri, after=after),
        prefix + "_Reset_Page": variable("PageNumber", 0, after=(prefix + "_Start",)),
        prefix + "_Pages": {
            "type": "Until", "runAfter": run_after(prefix + "_Reset_Page"),
            "expression": "@empty(variables('NextUri'))",
            "limit": {"count": PAGE_LIMIT, "timeout": "PT1H"}, "actions": loop,
        },
        prefix + "_Complete": condition("@empty(variables('NextUri'))", {}, {
            prefix + "_Record_Truncated": {"type": "AppendToArrayVariable", "runAfter": {},
                "inputs": {"name": "Errors", "value": error_entry(
                    resource, "PAGE_LIMIT", reason=f"{PAGE_LIMIT}-page limit reached; later pages not read")}},
            prefix + "_End_Truncated": variable("NextUri", EMPTY_TEXT, after=(prefix + "_Record_Truncated",)),
        }) | {"runAfter": run_after(prefix + "_Pages", statuses=ANY)},
    }


def site_resources():
    return [
        {"key": "site-web", "uri": "_api/web?$select=Id,Title,Url,ServerRelativeUrl,"
         "HasUniqueRoleAssignments,LastItemModifiedDate,LastItemUserModifiedDate,Created"},
        {"key": "site-currentuser", "uri": "_api/web/currentuser?$select=Id,Title,Email,IsSiteAdmin"},
        {"key": "site-permissions", "uri": "_api/web/effectiveBasePermissions"},
        {"key": "site-timezone", "uri": "_api/web/RegionalSettings/TimeZone"},
        {"key": "lists", "uri": "_api/web/lists?$select=*,HasUniqueRoleAssignments,"
         "RootFolder/ServerRelativeUrl&$expand=RootFolder&$top=200"},
    ]


def step_log(step, extra=None):
    """Logged right after the step runs, so no expression ever reads a skipped action."""
    value = {"step": step.split("_", 1)[1].lower(), "status": f"@actions('{step}')?['status']",
             "statusCode": f"@outputs('{step}')?['statusCode']",
             "detail": f"@if(equals(actions('{step}')?['status'],'Succeeded'),'',"
                       f"take(string(coalesce(body('{step}'),actions('{step}')?['error'],'')),1500))"}
    value.update(extra or {})
    return {"type": "AppendToArrayVariable", "runAfter": run_after(step, statuses=("Succeeded",) + FAILED),
            "inputs": {"name": "ProbeSteps", "value": value}}


def probe_actions():
    """ERP-only write proof: create, read back, update, recycle. Every outcome is recorded."""
    base = "concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')/items"
    item = base + "(',variables('ProbeId'),')"
    return {
        "Probe_Reset": variable("ProbeId", EMPTY_TEXT),
        "Probe_Reset_Steps": variable("ProbeSteps", [], after=("Probe_Reset",)),
        "Probe_Create": sp_http(ERP_SITE, "POST", "@" + base + "')",
                                body={"Title": "@concat('DIAG-PROBE-',outputs('Run_Id'))"},
                                after=("Probe_Reset_Steps",)),
        "Probe_Create_Log": step_log("Probe_Create", {
            "itemId": "@if(equals(actions('Probe_Create')?['status'],'Succeeded'),"
                      "body('Probe_Create')?['Id'],null)"}),
        "Probe_Count": variable("RequestCount", 1, "IncrementVariable", after=("Probe_Create_Log",)),
        "Probe_Created": condition("@equals(actions('Probe_Create')?['status'],'Succeeded')", {
            "Probe_Keep_Id": variable("ProbeId", "@string(body('Probe_Create')?['Id'])"),
            "Probe_Read": sp_http(ERP_SITE, "GET", "@" + item + "?$select=Id,Title')",
                                  after=("Probe_Keep_Id",)),
            "Probe_Read_Log": step_log("Probe_Read", {
                "title": "@if(equals(actions('Probe_Read')?['status'],'Succeeded'),"
                         "body('Probe_Read')?['Title'],'')"}),
            "Probe_Update": sp_http(ERP_SITE, "POST", "@" + item + "')",
                body={"Title": "@concat('DIAG-PROBE-UPDATED-',outputs('Run_Id'))"},
                headers=MERGE_HEADERS, after=("Probe_Read_Log",)),
            "Probe_Update_Log": step_log("Probe_Update"),
            "Probe_Recycle": sp_http(ERP_SITE, "POST", "@" + item + "/recycle()')",
                                     headers=RECYCLE_HEADERS, after=("Probe_Update_Log",)),
            "Probe_Recycle_Log": step_log("Probe_Recycle"),
            "Probe_Count_Rest": variable("RequestCount", 3, "IncrementVariable",
                                         after=("Probe_Recycle_Log",)),
        }, after=("Probe_Count",)),
        "Probe_Record": {"type": "AppendToArrayVariable",
            "runAfter": run_after("Probe_Created", statuses=ANY),
            "inputs": {"name": "ProbeResults", "value": {
                "listId": "@items('Inspect_Lists')?['Id']", "list": "@items('Inspect_Lists')?['Title']",
                "utc": "@utcNow()", "steps": "@variables('ProbeSteps')"}}},
    }


def tracker_scan():
    """Per source page: remember every PO Tracker workbook so its content can be copied later."""
    name = "toLower(coalesce(item()?['FileLeafRef'],''))"
    return {
        "Source_Trackers": query("@coalesce(body('Source_Read')?['value']," + EMPTY_ARRAY + ")",
                                 f"@and(equals(string(item()?['FSObjType']),'0'),startsWith({name},'po tracker'),"
                                 f"endsWith({name},'.xlsx'))"),
        "Source_Tracker_Rows": foreach("@body('Source_Trackers')", {
            "Source_Tracker_Append": variable("TrackerFiles", "@items('Source_Tracker_Rows')",
                                              "AppendToArrayVariable")}),
    }


def tracker_actions():
    """Copies the newest PO Trackers into the export: GetFileContentByPath on the source (read only)."""
    newest = f"take(reverse(sort(variables('TrackerFiles'),'Modified')),{TRACKER_LIMIT})"
    file_name = "concat('tracker-',toLower(items('Inspect_Trackers')?['UniqueId']),'.xlsx')"
    resource = "@concat('tracker-',toLower(items('Inspect_Trackers')?['UniqueId']))"
    copy_file = {
        "Tracker_Guard": condition(f"@lessOrEquals(variables('RequestCount'),{BUDGET - 2})", {
            "Tracker_Read": sp_operation("GetFileContentByPath", {
                "dataset": SOURCE, "inferContentType": False,
                "path": f"@replace(items('Inspect_Trackers')?['FileRef'],'{SOURCE_PATH}','')"}),
            "Tracker_Count": variable("RequestCount", 2, "IncrementVariable") | {
                "runAfter": run_after("Tracker_Read", statuses=("Succeeded",) + FAILED)},
            "Tracker_Outcome": condition("@equals(actions('Tracker_Read')?['status'],'Succeeded')", {
                # HttpRequest bodies are strings; CreateFile is the binary-safe write (as in PO automation).
                "Tracker_Save": sp_operation("CreateFile", {
                    "dataset": ERP_SITE,
                    "folderPath": "@replace(outputs('Export_Folder'),'/sites/HoustonOperationsERP','')",
                    "name": "@" + file_name,
                    "body": "@base64ToBinary(body('Tracker_Read')?['$content'])"}),
                "Tracker_Save_Error": {"type": "AppendToArrayVariable",
                    "runAfter": run_after("Tracker_Save", statuses=FAILED),
                    "inputs": {"name": "Errors", "value": error_entry(resource, "SAVE_FAILED", "Tracker_Save")}},
            }, {
                "Tracker_Read_Error": {"type": "AppendToArrayVariable", "runAfter": {},
                    "inputs": {"name": "Errors", "value": error_entry(resource, "READ_FAILED", "Tracker_Read",
                                                                       "@items('Inspect_Trackers')?['FileRef']")}},
            }, after=("Tracker_Count",)),
        }, {
            "Tracker_Not_Read": {"type": "AppendToArrayVariable", "runAfter": {},
                "inputs": {"name": "Errors", "value": error_entry(resource, "NOT_READ",
                                                                   reason="REQUEST_BUDGET_REACHED")}},
        }),
    }
    return {
        "Write_Trackers": save("trackers.json", f"@string(reverse(sort(variables('TrackerFiles'),'Modified')))") | {
            "runAfter": run_after("Inspect_Sources", statuses=ANY)},
        "Inspect_Trackers": foreach("@" + newest, copy_file) | {
            "runAfter": run_after("Write_Trackers", statuses=ANY)},
        "Trackers_Over_Limit": condition(f"@greater(length(variables('TrackerFiles')),{TRACKER_LIMIT})", {
            "Trackers_Record_Limit": {"type": "AppendToArrayVariable", "runAfter": {},
                "inputs": {"name": "Errors", "value": error_entry("trackers", "NOT_READ", reason=
                    f"@concat(string(sub(length(variables('TrackerFiles')),{TRACKER_LIMIT})),"
                    f"' older PO Tracker file(s) beyond the {TRACKER_LIMIT}-file limit; metadata is in trackers.json')")}},
        }) | {"runAfter": run_after("Inspect_Trackers", statuses=ANY)},
    }


def stop(expression):
    """Fails the run with a readable HEALTH STOP message before anything is read or written."""
    return compose("@int(concat('HEALTH STOP: '," + expression + "))")


def source_catalog():
    return [dict(lib, token=lib["root"][:6]) for lib in libraries()]


def input_checks():
    """Part and library choice, checked before the export folder exists."""
    tokens = [lib["token"] for lib in source_catalog()]
    return {
        "Part": compose(PART, after=("Export_Folder",)),
        "Requested_Input": select("@split(coalesce(triggerBody()?['text_1'],''),',')", "@trim(item())",
                                  after=("Part",)),
        "Requested_Libraries": query("@body('Requested_Input')", "@not(empty(item()))",
                                     after=("Requested_Input",)),
        "Source_Catalog": compose(source_catalog(), after=("Requested_Libraries",)),
        "Unknown_Libraries": query("@body('Requested_Libraries')",
                                   "@not(contains(createArray('" + "','".join(tokens) + "'),item()))",
                                   after=("Source_Catalog",)),
        "Selected_Sources": query("@outputs('Source_Catalog')",
                                  "@or(empty(body('Requested_Libraries')),"
                                  "contains(body('Requested_Libraries'),item()?['token']))",
                                  after=("Unknown_Libraries",)),
        "Check_Part": condition("@contains(createArray('" + "','".join(PARTS) + "'),outputs('Part'))", {}, {
            "Part_Error": stop("'Part ',outputs('Part'),' is not ALL, ERP or SOURCE. "
                               "Nothing was read or written.'")}, after=("Selected_Sources",)),
        "Check_Library_Filter": condition(
            "@or(not(equals(outputs('Part'),'ERP')),empty(body('Requested_Libraries')))", {}, {
                "Library_Filter_Error": stop("'A library list applies only to Part ALL or SOURCE. "
                                             "Nothing was read or written.'")}, after=("Check_Part",)),
        "Check_Libraries": condition("@empty(body('Unknown_Libraries'))", {}, {
            "Library_Error": stop("'Unknown source library ',join(body('Unknown_Libraries'),', '),"
                                  "'. Use the 6-digit numbers, for example 600000. "
                                  "Nothing was read or written.'")}, after=("Check_Library_Filter",)),
    }


def definition():
    lists_uri = "concat('_api/web/lists(guid''',items('Inspect_Lists')?['Id'],''')"
    staging = "toLower(coalesce(items('Inspect_Lists')?['RootFolder']?['ServerRelativeUrl'],''))"
    actions = {
        "Run_Id": compose("@concat('ERP-Health-',formatDateTime(utcNow(),'yyyyMMddTHHmmssZ'),"
                          "'-',workflow()?['run']?['name'])"),
        "Export_Folder": compose("@concat('" + BASE + "/',outputs('Run_Id'))", after=("Run_Id",)),
        **input_checks(),
    }
    previous = "Check_Libraries"
    for name, kind, value in (("RequestCount", "integer", 3), ("PageNumber", "integer", 0),
                              ("NextUri", "string", ""), ("ListCatalog", "array", []),
                              ("EmptyArray", "array", []), ("Errors", "array", []),
                              ("ProbeResults", "array", []),
                              ("ProbeId", "string", ""), ("ProbeSteps", "array", []),
                              ("TrackerFiles", "array", [])):
        actions["Initialize_" + name] = {
            "type": "InitializeVariable", "runAfter": run_after(previous),
            "inputs": {"variables": [{"name": name, "type": kind, "value": value}]}}
        previous = "Initialize_" + name
    actions["Create_Export_Folder"] = sp_http(ERP_SITE, "POST", "_api/web/folders",
        body={"ServerRelativeUrl": "@outputs('Export_Folder')"}, after=(previous,))
    actions["Health_Contract"] = compose({
        "schemaVersion": SCHEMA, "version": VERSION, "site": ERP_SITE, "sourceSite": SOURCE,
        "runId": "@outputs('Run_Id')", "startedUtc": "@utcNow()",
        "part": "@outputs('Part')", "requestedLibraries": "@body('Requested_Libraries')",
        "sourceLibraries": SOURCES_RUN,
        "parts": "ALL = ERP part then source part. ERP = site, lists, fields, records and probes. "
                 "SOURCE = source library metadata and PO Tracker copies only; analyze it together with the "
                 "ALL or ERP export it resumes.",
        "inventoryCompatible": "lists-1.json and <listId>-fields-N.json match ERP Site Inventory.",
        "records": "Every record of every visible ERP list and library (ERP Staging excluded).",
        "probe": "Visible generic ERP lists: create DIAG-PROBE item, read back, update, recycle.",
        "source": "Read-only file metadata of the approved source libraries; content only of the "
                  f"newest {TRACKER_LIMIT} 'PO Tracker*.xlsx' files (GET), copied into this export folder.",
        "budget": f"{BUDGET} connector requests. Source reads keep 2 requests per PO Tracker found (up to "
                  f"{TRACKER_LIMIT}) for the tracker copies. Unread resources are listed in errors.json; "
                  "COMPLETE.json resumeLibraries is the library list for a Part SOURCE run.",
        "consistency": "Sequential read, not a transactionally consistent snapshot.",
        "completion": "COMPLETE.json status COMPLETE only when errors.json is empty.",
        "privacy": "ERP data is alpha test data (owner decision 2026-10-26); folder inherits ERP Staging access.",
    }, after=("Create_Export_Folder",))
    actions["Write_Start"] = save("START.json", "@string(outputs('Health_Contract'))",
                                  after=("Health_Contract",))
    actions["Site_Resource_List"] = compose(site_resources(), after=("Write_Start",))
    site = paging("Site", ERP_SITE, "items('Site_Resources')?['key']",
                  "@items('Site_Resources')?['uri']", on_page={
        # Appended per page so a multi-page list catalog is not lost.
        "Site_Catalog_Page": condition("@equals(items('Site_Resources')?['key'],'lists')", {
            "Site_Catalog_Rows": foreach("@coalesce(body('Site_Read')?['value']," + EMPTY_ARRAY + ")", {
                "Site_Append": variable("ListCatalog", "@items('Site_Catalog_Rows')",
                                        "AppendToArrayVariable")}),
        })})
    actions["Site_Resources"] = foreach(
        "@if(equals(outputs('Part'),'SOURCE')," + EMPTY_ARRAY + ",outputs('Site_Resource_List'))",
        site, after=("Site_Resource_List",))

    inspect_list = {
        **paging("Fields", ERP_SITE, "concat(items('Inspect_Lists')?['Id'],'-fields')",
                 "@" + lists_uri + "/fields?$select=*,SchemaXml&$top=200')"),
        "Records": condition(
            "@and(equals(items('Inspect_Lists')?['Hidden'],false),"
            "not(equals(items('Inspect_Lists')?['BaseTemplate'],112)),"
            f"not(equals({staging},'{BASE.lower()}')))",
            paging("Items", ERP_SITE, "concat(items('Inspect_Lists')?['Id'],'-items')",
                   "@if(equals(items('Inspect_Lists')?['BaseType'],1)," + lists_uri +
                   "/items?$select=*,File/Length,File/UniqueId,File/ServerRelativeUrl,"
                   "File/TimeLastModified,Folder/ServerRelativeUrl&$expand=File,Folder"
                   f"&$orderby=Id asc&$top={ERP_ITEM_PAGE}')," + lists_uri +
                   f"/items?$select=*&$orderby=Id asc&$top={ERP_ITEM_PAGE}'))"),
        ) | {"runAfter": run_after("Fields_Complete", statuses=ANY)},
        "Probe": condition(
            "@and(equals(items('Inspect_Lists')?['Hidden'],false),"
            "equals(items('Inspect_Lists')?['BaseTemplate'],100),"
            f"lessOrEquals(variables('RequestCount'),{BUDGET - 5}))",
            probe_actions(),
        ) | {"runAfter": run_after("Records", statuses=ANY)},
    }
    actions["Inspect_Lists"] = foreach("@variables('ListCatalog')", inspect_list) | {
        "runAfter": run_after("Site_Resources", statuses=ANY)}

    src = "concat('_api/web/lists(guid''',items('Inspect_Sources')?['id'],''')"
    source = {
        "Source_Meta_Guard": condition("@" + within_budget(TRACKER_RESERVE), {
            "Source_Meta_Read": sp_http(SOURCE, "GET", "@" + src + "?$select=Id,Title,BaseTemplate,"
                "Hidden,ItemCount,LastItemModifiedDate,RootFolder/ServerRelativeUrl&$expand=RootFolder')"),
            "Source_Meta_Count": variable("RequestCount", 2, "IncrementVariable") | {
                "runAfter": run_after("Source_Meta_Read", statuses=("Succeeded",) + FAILED)},
            "Source_Meta_Outcome": condition("@equals(actions('Source_Meta_Read')?['status'],'Succeeded')", {
                "Source_Meta_Save": save(
                    "@{concat('source-',items('Inspect_Sources')?['id'],'-list.json')}",
                    "@string(body('Source_Meta_Read'))"),
            }, {
                "Source_Meta_Error": {"type": "AppendToArrayVariable", "runAfter": {},
                    "inputs": {"name": "Errors", "value": error_entry(
                        "@concat('source-',items('Inspect_Sources')?['id'],'-list')", "READ_FAILED",
                        "Source_Meta_Read", "@items('Inspect_Sources')?['root']")}},
            }, after=("Source_Meta_Count",)),
        }, {
            "Source_Meta_Not_Read": {"type": "AppendToArrayVariable", "runAfter": {},
                "inputs": {"name": "Errors", "value": error_entry(
                    "@concat('source-',items('Inspect_Sources')?['id'],'-list')", "NOT_READ",
                    reason="REQUEST_BUDGET_REACHED")}},
        }),
        **paging("Source", SOURCE, "concat('source-',items('Inspect_Sources')?['id'],'-items')",
                 "@" + src + "/items?$select=Id,UniqueId,FileRef,FileLeafRef,FSObjType,Modified,"
                 "Created,Editor/Title,File/Length&$expand=Editor,File"
                 f"&$orderby=Id asc&$top={SOURCE_ITEM_PAGE}')", after=("Source_Meta_Guard",),
                 on_page=tracker_scan(), reserve=TRACKER_RESERVE),
    }
    source["Source_Start"]["runAfter"] = run_after("Source_Meta_Guard", statuses=ANY)
    actions["Inspect_Sources"] = foreach(SOURCES_RUN, source) | {
        "runAfter": run_after("Inspect_Lists", statuses=ANY)}

    actions.update(tracker_actions())
    actions["Write_Probes"] = save("probe-results.json", "@string(variables('ProbeResults'))") | {
        "runAfter": run_after("Trackers_Over_Limit", statuses=ANY)}
    actions["Write_Errors"] = save("errors.json", "@string(variables('Errors'))") | {
        "runAfter": run_after("Write_Probes", statuses=ANY)}
    actions["Unread_Sources"] = query(SOURCES_RUN,
                                      "@contains(string(variables('Errors')),concat('source-',item()?['id'],'-'))") | {
        "runAfter": run_after("Write_Errors", statuses=ANY)}
    actions["Unread_Source_Tokens"] = select("@body('Unread_Sources')", "@item()?['token']",
                                             after=("Unread_Sources",))
    actions["Completion"] = compose({
        "schemaVersion": SCHEMA, "runId": "@outputs('Run_Id')", "completedUtc": "@utcNow()",
        "status": "@if(empty(variables('Errors')),'COMPLETE','COMPLETE_WITH_ERRORS')",
        "errorCount": "@length(variables('Errors'))",
        "part": "@outputs('Part')",
        "requestedLibraries": "@body('Requested_Libraries')",
        "catalogListCount": "@length(variables('ListCatalog'))",
        "probeCount": "@length(variables('ProbeResults'))",
        "sourceLibraries": "@length(" + SOURCES_RUN[1:] + ")",
        "resumeLibraries": "@join(body('Unread_Source_Tokens'),',')",
        "trackersFound": "@length(variables('TrackerFiles'))",
        "connectorRequestsWithoutRetries": "@variables('RequestCount')",
        "folder": "@outputs('Export_Folder')",
    }) | {"runAfter": run_after("Unread_Source_Tokens", statuses=ANY)}
    actions["Write_Complete"] = save("COMPLETE.json", "@string(outputs('Completion'))",
                                     after=("Completion",))
    return {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {"$authentication": {"defaultValue": {}, "type": "SecureObject"},
                       "$connections": {"defaultValue": {}, "type": "Object"}},
        "triggers": {"manual": {"type": "Request", "kind": "Button",
            "inputs": {"schema": {"type": "object", "properties": {
                "text": {"type": "string", "default": "ALL", "title": "Part: ALL, ERP or SOURCE"},
                "text_1": {"type": "string", "default": "",
                           "title": "ALL/SOURCE: source library numbers, comma-separated (blank = all)"},
            }, "required": []}},
            "runtimeConfiguration": {"concurrency": {"runs": 1}}}},
        "actions": actions,
    }


def installer():
    embedded = "\n".join([
        "import copy, json, sys, uuid, zipfile", "from pathlib import Path",
        f"SP={SP!r}", f"NAME={NAME!r}", inspect.getsource(build_package),
        "build_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig')),"
        " name=NAME, description='Manual ERP health check: full ERP export, ERP-only write probe, "
        "read-only source metadata and PO Tracker content.')",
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
    $output = Join-Path $OutputDirectory "ERP_Health_Check_v__VERSION__.zip"
    & $PythonPath (Join-Path $work "build.py") $StarterPackage $output (Join-Path $work "contract.json")
    if ($LASTEXITCODE -ne 0) { throw "Health check ZIP build failed." }
    Write-Host "Built: $output" -ForegroundColor Green
    Write-Host "Import as CREATE AS NEW: ERP Health Check. Select your existing SharePoint connection."
    Write-Host "Run manually. Output: ERP Staging / ERP-Health-<timestamp>-<run>."
    Write-Host "Download that folder and analyze: python -m tools.diag health <folder or ZIP>"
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
    build_package(starter, ROOT / "packages/releases" / f"ERP_Health_Check_v{VERSION}.zip", definition(),
                  name=NAME, description="Manual ERP health check (Part ALL, ERP or SOURCE): full ERP export, "
                                         "ERP-only write probe, read-only source metadata and PO Tracker content; "
                                         "Part SOURCE resumes unread source libraries.")
    (ROOT / "powershell" / "ERP Health Check.ps1").write_text(installer(), encoding="utf-8-sig")
    print(f"Built {NAME} v{VERSION}. No site changes or live reads performed.")
