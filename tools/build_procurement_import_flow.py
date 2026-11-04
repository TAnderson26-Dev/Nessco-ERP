"""Build Flow 3, "ERP Procurement Import", from an exported starter package.

Flow 3 is separate from Flow 1 (live intake) and Flow 2 (reconciliation).

For each configured project it:
  1. lists the project's PO Tracker folder (read-only REST GET on the project site),
  2. copies the newest tracker into the ERP Staging library (the project file is only read),
  3. runs the read-only Office Script "ERP PO Tracker Import" on the staging copy,
  4. upserts ERP PO Lines and ERP Import Exceptions by stable keys, marks vanished
     rows inactive/resolved (never deletes), and writes an ERP Import Runs record.

All writes target the Houston Operations ERP site. Missing ERP lists/columns are
created on first run.

Usage:
    python3 tools/build_procurement_import_flow.py [starter.zip] [output.zip]
"""
import copy
import glob
import io
import json
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VERSION = "1.3.0"
OUTPUT_NAME = f"ERP_Procurement_Import_v{VERSION}.zip"
DEFINITION_SNAPSHOT = "flows/Flow3_ProcurementImport.definition.json"
POWERSHELL_BUILDER = "ERP Procurement.ps1"
EXCEL_PLACEHOLDERS = {"source": "__EXCEL_SOURCE__", "drive": "__EXCEL_DRIVE__",
                      "scriptId": "__EXCEL_SCRIPT_ID__"}

ERP_SITE = "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"
SOURCE_SITE = "https://nesscogroup.sharepoint.com/sites/SystemsIntegrationProjects"
SOURCE_SITE_PATH = "/sites/SystemsIntegrationProjects"
PROJECTS_ROOT = SOURCE_SITE_PATH + "/600000 Projects"
STAGING_FOLDER = "/ERP Staging"
ERP_SITE_ID = "d1f286d1-90a5-4906-9760-756acc4eb537"
SCRIPT_SCHEMA = "PO-TRACKER-IMPORT-2"

LINES_LIST = "ERP PO Lines"
DOCUMENTS_LIST = "ERP Procurement Documents"
EXCEPTIONS_LIST = "ERP Import Exceptions"
RUNS_LIST = "ERP Import Runs"
WRITE_CONCURRENCY = 10

SP_API = "/providers/Microsoft.PowerApps/apis/shared_sharepointonline"
EXCEL_API = "/providers/Microsoft.PowerApps/apis/shared_excelonlinebusiness"
AUTH = "@parameters('$authentication')"
JSON_HEADERS = {
    "Accept": "application/json;odata=nometadata",
    "Content-Type": "application/json;odata=nometadata",
}
MERGE_HEADERS = dict(JSON_HEADERS, **{"IF-MATCH": "*", "X-HTTP-Method": "MERGE"})


# ---------------------------------------------------------------- list schema

def _xml_attr(value):
    return value.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def field(name, display, kind, indexed=False):
    attrs = {
        "text": 'Type="Text" MaxLength="255"',
        "note": 'Type="Note" NumLines="4" RichText="FALSE" UnlimitedLengthInDocumentLibrary="FALSE"',
        "number": 'Type="Number" Decimals="2"',
        "number4": 'Type="Number" Decimals="4"',
        "date": 'Type="DateTime" Format="DateOnly"',
        "datetime": 'Type="DateTime" Format="DateTime"',
        "bool": 'Type="Boolean"',
    }[kind]
    xml = (f'<Field {attrs} Name="{name}" StaticName="{name}" '
           f'DisplayName="{_xml_attr(display)}"{" Indexed=\"TRUE\"" if indexed else ""} />')
    # Options 24 = AddFieldInternalNameHint (8) + AddFieldToDefaultView (16).
    return {"name": name, "kind": kind,
            "body": {"parameters": {"SchemaXml": xml, "Options": 24}}}


LIST_SCHEMA = [
    {
        "title": LINES_LIST,
        "description": "PO lines imported from project PO Trackers by ERP Procurement Import. "
                       "Title = line key. Rows are never deleted; vanished lines are Active = No.",
        "fields": [
            field("ProjectNumber", "Project Number", "text", indexed=True),
            field("PoNumber", "PO Number", "text"),
            field("PoDate", "PO Date", "date"),
            field("PoStatus", "PO Status", "text"),
            field("LineStatus", "Line Status", "text"),
            field("LineType", "Line Type", "text"),
            field("Supplier", "Supplier", "text"),
            field("RaisedBy", "Raised By", "text"),
            field("PurchaseCurrency", "Currency", "text"),
            field("SystemName", "System", "text"),
            field("PartNumber", "Part Number", "text"),
            field("ItemDescription", "Item Description", "note"),
            field("UoM", "UoM", "text"),
            field("QtyOrdered", "Qty Ordered", "number"),
            field("QtyReceived", "Qty Received", "number"),
            field("QtyBackordered", "Qty Backordered", "number"),
            field("UnitPrice", "Unit Price", "number4"),
            field("LineTotal", "Line Total", "number"),
            field("DueDate", "Due Date", "date"),
            field("DueDateText", "Due Date (as written)", "note"),
            field("ReceivedDate", "Received Date", "date"),
            field("ReceivedDateText", "Received Date (as written)", "note"),
            field("GrNumber", "GR No.", "text"),
            field("LineComments", "Comments", "note"),
            field("StoresShelf", "Stores Shelf", "text"),
            field("HsCode", "HS", "text"),
            field("Eccn", "ECCN", "text"),
            field("CountryOfOrigin", "COO", "text"),
            field("BlockTitle", "Tracker Section", "note"),
            field("SourceFile", "Source File", "text"),
            field("SourceRow", "Source Row", "number"),
            field("ExceptionCodes", "Exception Codes", "note"),
            field("Importable", "Importable", "bool"),
            field("IsActive", "Active", "bool"),
            field("RowHash", "Row Hash", "text"),
            field("LastWrittenRun", "Last Written Run", "text"),
            field("LastWrittenAt", "Last Written At", "datetime"),
        ],
    },
    {
        "title": DOCUMENTS_LIST,
        "description": "Metadata-only index of PO, invoice, and RFQ PDF/Excel files found "
                       "recursively under project folders. Title = project number plus "
                       "SharePoint file UniqueId. Source files are read-only; document "
                       "contents are not extracted.",
        "fields": [
            field("ProjectNumber", "Project Number", "text", indexed=True),
            field("DocumentType", "Document Type", "text"),
            field("ClassificationStatus", "Classification Status", "text"),
            field("SourceUniqueId", "Source Unique ID", "text"),
            field("SourceName", "Source File", "text"),
            field("SourcePath", "Source Path", "note"),
            field("FileType", "File Type", "text"),
            field("SourceModified", "Source Modified", "datetime"),
            field("IsActive", "Active", "bool"),
            field("LastWrittenRun", "Last Written Run", "text"),
            field("LastWrittenAt", "Last Written At", "datetime"),
        ],
    },
    {
        "title": EXCEPTIONS_LIST,
        "description": "Data-quality findings from ERP importers. Title = exception key. "
                       "Findings no longer present are closed (Open = No), never deleted.",
        "fields": [
            field("ProjectNumber", "Project Number", "text", indexed=True),
            field("Severity", "Severity", "text"),
            field("ExceptionCode", "Code", "text"),
            field("Message", "Message", "note"),
            field("LineKey", "Line Key", "text"),
            field("SourceFile", "Source File", "text"),
            field("SourceRow", "Source Row", "number"),
            field("IsOpen", "Open", "bool"),
            field("ImportState", "Import State", "text"),
            field("LastWrittenRun", "Last Written Run", "text"),
            field("LastWrittenAt", "Last Written At", "datetime"),
        ],
    },
    {
        "title": RUNS_LIST,
        "description": "One row per project per ERP importer run.",
        "fields": [
            field("ProjectNumber", "Project Number", "text", indexed=True),
            field("Importer", "Importer", "text"),
            field("RunStatus", "Status", "text"),
            field("SourceFile", "Source File", "text"),
            field("LineCount", "Lines", "number"),
            field("ImportableLineCount", "Importable Lines", "number"),
            field("PoCount", "POs", "number"),
            field("CommittedTotal", "Committed Total", "number"),
            field("ErrorCount", "Errors", "number"),
            field("WarningCount", "Warnings", "number"),
            field("LinesCreated", "Lines Created", "number"),
            field("LinesUpdated", "Lines Updated", "number"),
            field("LinesDeactivated", "Lines Deactivated", "number"),
            field("ExceptionsCreated", "Exceptions Created", "number"),
            field("ExceptionsUpdated", "Exceptions Updated", "number"),
            field("ExceptionsClosed", "Exceptions Closed", "number"),
            field("Details", "Details", "note"),
        ],
    },
]


def list_fields(title):
    for entry in LIST_SCHEMA:
        if entry["title"] == title:
            return {f["name"]: f["kind"] for f in entry["fields"]}
    raise KeyError(title)


# ---------------------------------------------------------------- action helpers

def run_after(*names, statuses=("Succeeded",)):
    return {name: list(statuses) for name in names}


def sp_http(site, method, uri, after=(), body=None, headers=None):
    parameters = {
        "dataset": site,
        "parameters/method": method,
        "parameters/uri": uri,
        "parameters/headers": headers or JSON_HEADERS,
    }
    if body is not None:
        parameters["parameters/body"] = body
    return {
        "runAfter": run_after(*after),
        "type": "OpenApiConnection",
        "inputs": {
            "host": {"apiId": SP_API, "connectionName": "shared_sharepointonline",
                     "operationId": "HttpRequest"},
            "parameters": parameters,
            "authentication": AUTH,
        },
    }


def sp_operation(operation, parameters, after=(), retry=None):
    action = {
        "runAfter": run_after(*after),
        "type": "OpenApiConnection",
        "inputs": {
            "host": {"apiId": SP_API, "connectionName": "shared_sharepointonline",
                     "operationId": operation},
            "parameters": parameters,
            "authentication": AUTH,
        },
    }
    if retry:
        action["inputs"]["retryPolicy"] = retry
    return action


def compose(value, after=()):
    return {"runAfter": run_after(*after), "type": "Compose", "inputs": value}


def query(source, where, after=()):
    return {"runAfter": run_after(*after), "type": "Query",
            "inputs": {"from": source, "where": where}}


def select(source, mapping, after=()):
    return {"runAfter": run_after(*after), "type": "Select",
            "inputs": {"from": source, "select": mapping}}


def condition(expression, actions, else_actions=None, after=()):
    action = {"runAfter": run_after(*after), "type": "If", "expression": expression,
              "actions": actions}
    action["else"] = {"actions": else_actions or {}}
    return action


def foreach(source, actions, after=(), concurrency=1):
    return {"runAfter": run_after(*after), "type": "Foreach", "foreach": source,
            "actions": actions,
            "runtimeConfiguration": {"concurrency": {"repetitions": concurrency}}}


def fail(name, message_expression):
    """Records why the project stopped, then fails the enclosing scope (int() of text throws).

    The reason is kept in the StopReason variable because a failed Condition only reports
    a generic "An action failed" to result(); the failure log needs the real message.
    """
    reason = f"Set_{name}_Reason"
    return {
        reason: {"runAfter": {}, "type": "SetVariable",
                 "inputs": {"name": "StopReason",
                            "value": f"@{{concat('FLOW3_STOP: ', {message_expression})}}"}},
        name: compose("@int(variables('StopReason'))", after=(reason,)),
    }


def items_uri(list_title, suffix=""):
    return f"_api/web/lists/getbytitle('{list_title}')/items{suffix}"


def text(expr):
    """Text column value: string, max 255 characters."""
    return f"@take(coalesce(string({expr}),''),255)"


def date_only(expr):
    return f"@if(empty({expr}),null,concat({expr},'T12:00:00Z'))"


# ---------------------------------------------------------------- definition

def ensure_lists_actions():
    title = "@{items('Ensure_Lists')?['title']}"
    return {
        "Find_List": sp_http(ERP_SITE, "GET",
                             f"_api/web/lists?$select=Title&$filter=Title eq '{title}'"),
        "Create_List_If_Missing": condition(
            "@empty(body('Find_List')?['value'])",
            {"Create_List": sp_http(
                ERP_SITE, "POST", "_api/web/lists",
                body="@{string(setProperty(setProperty(json('{\"BaseTemplate\":100}'), "
                     "'Title', items('Ensure_Lists')?['title']), "
                     "'Description', items('Ensure_Lists')?['description']))}")},
            after=("Find_List",)),
        "Get_List_Fields": sp_http(
            ERP_SITE, "GET",
            f"_api/web/lists/getbytitle('{title}')/fields?$select=InternalName",
            after=("Create_List_If_Missing",)),
        "Select_Existing_Field_Names": select(
            "@body('Get_List_Fields')?['value']", "@item()?['InternalName']",
            after=("Get_List_Fields",)),
        "Filter_Missing_Fields": query(
            "@items('Ensure_Lists')?['fields']",
            "@not(contains(body('Select_Existing_Field_Names'), item()?['name']))",
            after=("Select_Existing_Field_Names",)),
        "Create_Missing_Fields": foreach(
            "@body('Filter_Missing_Fields')",
            {"Create_Field": sp_http(
                ERP_SITE, "POST",
                f"_api/web/lists/getbytitle('{title}')/fields/CreateFieldAsXml",
                body="@{string(items('Create_Missing_Fields')?['body'])}")},
            after=("Filter_Missing_Fields",)),
    }


def line_mapping():
    i = "item()"
    mapping = {
        "Title": f"@{i}?['lineKey']",
        "ProjectNumber": text(f"{i}?['projectNumber']"),
        "PoNumber": text(f"{i}?['poNumber']"),
        "PoDate": date_only(f"{i}?['poDate']"),
        "PoStatus": text(f"{i}?['poStatus']"),
        "LineStatus": text(f"{i}?['lineStatus']"),
        "LineType": text(f"{i}?['lineType']"),
        "Supplier": text(f"{i}?['supplier']"),
        "RaisedBy": text(f"{i}?['raisedBy']"),
        "PurchaseCurrency": text(f"{i}?['currency']"),
        "SystemName": text(f"{i}?['system']"),
        "PartNumber": text(f"{i}?['partNumber']"),
        "ItemDescription": f"@{i}?['description']",
        "UoM": text(f"{i}?['uom']"),
        "QtyOrdered": f"@{i}?['qtyOrdered']",
        "QtyReceived": f"@{i}?['qtyReceived']",
        "QtyBackordered": f"@{i}?['qtyBackordered']",
        "UnitPrice": f"@{i}?['unitPrice']",
        "LineTotal": f"@{i}?['lineTotal']",
        "DueDate": date_only(f"{i}?['dueDate']"),
        "DueDateText": f"@{i}?['dueDateRaw']",
        "ReceivedDate": date_only(f"{i}?['receivedDate']"),
        "ReceivedDateText": f"@{i}?['receivedDateRaw']",
        "GrNumber": text(f"{i}?['grNumber']"),
        "LineComments": f"@{i}?['comments']",
        "StoresShelf": text(f"{i}?['storesShelf']"),
        "HsCode": text(f"{i}?['hsCode']"),
        "Eccn": text(f"{i}?['eccn']"),
        "CountryOfOrigin": text(f"{i}?['countryOfOrigin']"),
        "BlockTitle": f"@{i}?['blockTitle']",
        "SourceFile": text("outputs('Import_Result')?['sourceName']"),
        "SourceRow": f"@{i}?['sourceRow']",
        "ExceptionCodes": f"@{i}?['exceptionCodes']",
        "Importable": f"@{i}?['importable']",
        "IsActive": True,
        "RowHash": f"@{i}?['rowHash']",
        "LastWrittenRun": "@workflow()?['run']?['name']",
        "LastWrittenAt": "@utcNow()",
    }
    return mapping


EXCEPTION_STATE = ("take(concat(string(item()?['sourceRow']),'|',"
                   "string(outputs('Import_Result')?['sourceName']),'|',"
                   "string(item()?['severity']),'|',string(item()?['message'])),255)")


def exception_mapping():
    return {
        "Title": "@item()?['exceptionKey']",
        "ProjectNumber": text("outputs('Import_Result')?['projectNumber']"),
        "Severity": text("item()?['severity']"),
        "ExceptionCode": text("item()?['code']"),
        "Message": "@item()?['message']",
        "LineKey": text("item()?['lineKey']"),
        "SourceFile": text("outputs('Import_Result')?['sourceName']"),
        "SourceRow": "@item()?['sourceRow']",
        "IsOpen": True,
        "ImportState": f"@{EXCEPTION_STATE}",
        "LastWrittenRun": "@workflow()?['run']?['name']",
        "LastWrittenAt": "@utcNow()",
    }


def upsert_actions(prefix, list_title, key_field, state_field, open_field, existing_action,
                   payload_action, current_keys_action, after):
    """Create new rows, update changed rows, and close vanished rows for one list."""
    keys = f"Select_Existing_{prefix}_Keys"
    states = f"Select_Existing_{prefix}_States"
    new = f"Filter_New_{prefix}"
    changed = f"Filter_Changed_{prefix}"
    vanished = f"Filter_Vanished_{prefix}"
    create_loop = f"Create_New_{prefix}"
    update_loop = f"Update_Changed_{prefix}"
    find = f"Find_{prefix}_Item_Id"
    existing = f"@body('{existing_action}')?['value']"
    return {
        keys: select(existing, "@item()?['Title']", after=after),
        states: select(existing,
                       f"@concat(item()?['Title'],'#',string(item()?['{state_field}']),'#',"
                       f"if(equals(item()?['{open_field}'],true),'1','0'))",
                       after=(keys,)),
        new: query(f"@body('{payload_action}')",
                   f"@not(contains(body('{keys}'), item()?['Title']))", after=(states,)),
        changed: query(f"@body('{payload_action}')",
                       f"@and(contains(body('{keys}'), item()?['Title']), "
                       f"not(contains(body('{states}'), concat(item()?['Title'],'#',"
                       f"string(item()?['{state_field}']),'#1'))))",
                       after=(new,)),
        vanished: query(existing,
                        f"@and(equals(item()?['{open_field}'],true), "
                        f"not(contains(body('{current_keys_action}'), item()?['Title'])))",
                        after=(changed,)),
        create_loop: foreach(
            f"@body('{new}')",
            {f"Create_{prefix}_Item": sp_http(ERP_SITE, "POST", items_uri(list_title),
                                              body=f"@{{string(items('{create_loop}'))}}")},
            after=(vanished,), concurrency=WRITE_CONCURRENCY),
        update_loop: foreach(
            f"@body('{changed}')",
            {
                find: query(existing,
                            f"@equals(item()?['Title'], items('{update_loop}')?['Title'])"),
                f"Update_{prefix}_Item": sp_http(
                    ERP_SITE, "POST",
                    items_uri(list_title, f"(@{{first(body('{find}'))?['Id']}})"),
                    after=(find,), headers=MERGE_HEADERS,
                    body=f"@{{string(items('{update_loop}'))}}"),
            },
            after=(create_loop,), concurrency=WRITE_CONCURRENCY),
    }


def closed_payload(flag):
    return ("@{string(setProperty(setProperty(json('{\"" + flag + "\":false}'), "
            "'LastWrittenRun', workflow()?['run']?['name']), 'LastWrittenAt', utcNow()))}")


def close_loop(name, source, list_title, payload, after):
    return foreach(
        source,
        {f"{name}_Item": sp_http(
            ERP_SITE, "POST", items_uri(list_title, f"(@{{items('{name}')?['Id']}})"),
            headers=MERGE_HEADERS, body=payload)},
        after=after, concurrency=WRITE_CONCURRENCY)


def import_project_actions(excel):
    project = "items('Import_Projects')?['projectNumber']"
    folder = "items('Import_Projects')?['trackerFolder']"
    a = {}
    a["List_Tracker_Files"] = sp_http(
        SOURCE_SITE, "GET",
        "_api/web/GetFolderByServerRelativeUrl('@{replace(" + folder + ",'''','''''')}')/Files"
        "?$select=Name,ServerRelativeUrl,TimeLastModified")
    a["Filter_Tracker_Files"] = query(
        "@body('List_Tracker_Files')?['value']",
        "@and(startsWith(toLower(item()?['Name']),'po tracker'), "
        "endsWith(toLower(item()?['Name']),'.xlsx'))",
        after=("List_Tracker_Files",))
    a["Check_Tracker_Found"] = condition(
        "@empty(body('Filter_Tracker_Files'))",
        fail("Stop_No_Tracker", f"'No PO Tracker*.xlsx in ', {folder}"),
        after=("Filter_Tracker_Files",))
    a["Newest_Tracker"] = compose(
        "@last(sort(body('Filter_Tracker_Files'), 'TimeLastModified'))",
        after=("Check_Tracker_Found",))
    a["Get_Source_Tracker_Metadata"] = sp_operation(
        "GetFileMetadataByPath",
        {"dataset": SOURCE_SITE,
         "path": f"@substring(outputs('Newest_Tracker')?['ServerRelativeUrl'], "
                 f"{len(SOURCE_SITE_PATH)})"},
        after=("Newest_Tracker",))
    a["Copy_Tracker_To_Staging"] = sp_operation(
        "CopyFileAsync",
        {"dataset": SOURCE_SITE,
         "parameters/sourceFileId": "@body('Get_Source_Tracker_Metadata')?['Id']",
         "parameters/destinationDataset": ERP_SITE,
         "parameters/destinationFolderPath": STAGING_FOLDER,
         "parameters/nameConflictBehavior": 1},
        after=("Get_Source_Tracker_Metadata",),
        retry={"type": "exponential", "count": 4, "interval": "PT20S"})
    a["Get_Staging_Copy_Metadata"] = sp_operation(
        "GetFileMetadataByPath",
        {"dataset": ERP_SITE,
         "path": f"@concat('{STAGING_FOLDER}/', outputs('Newest_Tracker')?['Name'])"},
        after=("Copy_Tracker_To_Staging",),
        retry={"type": "exponential", "count": 4, "interval": "PT15S"})
    a["Run_PO_Tracker_Script"] = {
        "runAfter": run_after("Get_Staging_Copy_Metadata"),
        "type": "OpenApiConnection",
        "inputs": {
            "host": {"apiId": EXCEL_API, "connectionName": "shared_excelonlinebusiness",
                     "operationId": "RunScriptProd"},
            "parameters": {
                "source": excel["source"],
                "drive": excel["drive"],
                "file": "@body('Get_Staging_Copy_Metadata')?['Id']",
                "scriptId": excel["scriptId"],
                "ScriptParameters/projectNumber": f"@{project}",
                "ScriptParameters/sourceName": "@outputs('Newest_Tracker')?['Name']",
            },
            "authentication": AUTH,
            "retryPolicy": {"type": "exponential", "count": 4, "interval": "PT30S"},
        },
    }
    a["Import_Result"] = compose("@body('Run_PO_Tracker_Script')?['result']",
                                 after=("Run_PO_Tracker_Script",))
    a["Validate_Import"] = condition(
        f"@and(equals(outputs('Import_Result')?['schemaVersion'],'{SCRIPT_SCHEMA}'), "
        f"greater(coalesce(outputs('Import_Result')?['summary']?['lineCount'],0),0), "
        f"equals(outputs('Import_Result')?['projectNumber'], {project}))",
        {},
        fail(
            "Stop_Import_Rejected",
            f"'Import rejected (expected schema {SCRIPT_SCHEMA}; update the Office Script if "
            "older). schema=', string(outputs('Import_Result')?['schemaVersion']), "
            "' lines=', string(outputs('Import_Result')?['summary']?['lineCount']), "
            "' sheets=', string(outputs('Import_Result')?['sheetsScanned']), "
            "' errors=', string(outputs('Import_Result')?['exceptions'])"),
        after=("Import_Result",))

    # ---- PO lines
    a["Get_Existing_Lines"] = sp_http(
        ERP_SITE, "GET",
        items_uri(LINES_LIST, "?$select=Id,Title,RowHash,IsActive"
                              f"&$filter=ProjectNumber eq '@{{{project}}}'&$top=5000"),
        after=("Validate_Import",))
    a["Check_Line_Page_Size"] = condition(
        "@greaterOrEquals(length(body('Get_Existing_Lines')?['value']), 5000)",
        fail("Stop_Too_Many_Lines", "'ERP PO Lines has 5000+ rows for this project; "
                                    "paging must be added before importing.'"),
        after=("Get_Existing_Lines",))
    a["Build_Line_Payloads"] = select("@outputs('Import_Result')?['lines']", line_mapping(),
                                      after=("Check_Line_Page_Size",))
    a["Select_Current_Line_Keys"] = select("@outputs('Import_Result')?['lines']",
                                           "@item()?['lineKey']", after=("Build_Line_Payloads",))
    a.update(upsert_actions("Lines", LINES_LIST, "Title", "RowHash", "IsActive",
                            "Get_Existing_Lines", "Build_Line_Payloads",
                            "Select_Current_Line_Keys", after=("Select_Current_Line_Keys",)))
    a["Deactivation_Allowed"] = compose(
        "@lessOrEquals(length(body('Filter_Vanished_Lines')), "
        "max(25, div(length(body('Get_Existing_Lines')?['value']), 4)))",
        after=("Update_Changed_Lines",))
    a["Deactivate_If_Safe"] = condition(
        "@equals(outputs('Deactivation_Allowed'), true)",
        {"Deactivate_Vanished_Lines": close_loop(
            "Deactivate_Vanished_Lines", "@body('Filter_Vanished_Lines')", LINES_LIST,
            closed_payload("IsActive"),
            after=())},
        after=("Deactivation_Allowed",))

    # ---- exceptions
    a["Get_Existing_Exceptions"] = sp_http(
        ERP_SITE, "GET",
        items_uri(EXCEPTIONS_LIST, "?$select=Id,Title,ImportState,IsOpen"
                                   f"&$filter=ProjectNumber eq '@{{{project}}}'&$top=5000"),
        after=("Deactivate_If_Safe",))
    a["Check_Exception_Page_Size"] = condition(
        "@greaterOrEquals(length(body('Get_Existing_Exceptions')?['value']), 5000)",
        fail("Stop_Too_Many_Exceptions", "'ERP Import Exceptions has 5000+ rows for this "
                                         "project; paging must be added before importing.'"),
        after=("Get_Existing_Exceptions",))
    a["Build_Exception_Payloads"] = select("@outputs('Import_Result')?['exceptions']",
                                           exception_mapping(),
                                           after=("Check_Exception_Page_Size",))
    a["Select_Current_Exception_Keys"] = select("@outputs('Import_Result')?['exceptions']",
                                                "@item()?['exceptionKey']",
                                                after=("Build_Exception_Payloads",))
    a.update(upsert_actions("Exceptions", EXCEPTIONS_LIST, "Title", "ImportState", "IsOpen",
                            "Get_Existing_Exceptions", "Build_Exception_Payloads",
                            "Select_Current_Exception_Keys",
                            after=("Select_Current_Exception_Keys",)))
    a["Close_Resolved_Exceptions"] = close_loop(
        "Close_Resolved_Exceptions", "@body('Filter_Vanished_Exceptions')", EXCEPTIONS_LIST,
        closed_payload("IsOpen"),
        after=("Update_Changed_Exceptions",))

    # ---- run log
    summary = "outputs('Import_Result')?['summary']"
    a["Build_Run_Log"] = compose({
        "Title": f"@concat({project}, ' PO Tracker ', workflow()?['run']?['name'])",
        "ProjectNumber": f"@{project}",
        "Importer": "PO Tracker",
        "RunStatus": "@if(equals(outputs('Deactivation_Allowed'), true), 'SUCCEEDED', "
                     "'SUCCEEDED_DEACTIVATION_SKIPPED')",
        "SourceFile": text("outputs('Import_Result')?['sourceName']"),
        "LineCount": f"@{summary}?['lineCount']",
        "ImportableLineCount": f"@{summary}?['importableLineCount']",
        "PoCount": f"@{summary}?['poCount']",
        "CommittedTotal": f"@{summary}?['committedTotal']",
        "ErrorCount": f"@{summary}?['errorCount']",
        "WarningCount": f"@{summary}?['warningCount']",
        "LinesCreated": "@length(body('Filter_New_Lines'))",
        "LinesUpdated": "@length(body('Filter_Changed_Lines'))",
        "LinesDeactivated": "@if(equals(outputs('Deactivation_Allowed'), true), "
                            "length(body('Filter_Vanished_Lines')), 0)",
        "ExceptionsCreated": "@length(body('Filter_New_Exceptions'))",
        "ExceptionsUpdated": "@length(body('Filter_Changed_Exceptions'))",
        "ExceptionsClosed": "@length(body('Filter_Vanished_Exceptions'))",
        "Details": "@concat('blocks ', string(" + summary + "?['blocksTotalMatched']), '/', "
                   "string(" + summary + "?['blocksWithTotal']), ' reconciled; unmatched footer "
                   "total ', string(" + summary + "?['unmatchedFooterTotal']), '; statuses ', "
                   "string(" + summary + "?['linesByStatus']), '; sheets ', "
                   "string(outputs('Import_Result')?['sheetsScanned']), '; vanished lines ', "
                   "string(length(body('Filter_Vanished_Lines'))))",
    }, after=("Close_Resolved_Exceptions",))
    a["Write_Run_Log"] = sp_http(ERP_SITE, "POST", items_uri(RUNS_LIST),
                                 body="@{string(outputs('Build_Run_Log'))}",
                                 after=("Build_Run_Log",))
    return a


def discover_project_actions():
    project_folder = "items('Discover_Project_Trackers')?['ServerRelativeUrl']"
    procurement_folder = "first(body('Filter_Procurement_Folders'))?['ServerRelativeUrl']"
    tracker_folder = "first(body('Filter_PO_Tracker_Folders'))?['ServerRelativeUrl']"
    project_number = "@substring(items('Discover_Project_Trackers')?['Name'],0,6)"
    missing_project = {
        "projectNumber": project_number,
        "projectFolder": f"@{project_folder}",
    }
    missing_tracker = {
        "projectNumber": project_number,
        "projectFolder": f"@{tracker_folder}",
    }

    def append_variable(name, value):
        return {
            "runAfter": {},
            "type": "AppendToArrayVariable",
            "inputs": {"name": name, "value": value},
        }

    return {
            "Record_Discovered_Project_Folder": append_variable(
                "AllProjects", {
                    "projectNumber": project_number,
                    "projectFolder": f"@{project_folder}",
                }),
            "List_Project_Subfolders": sp_http(
                SOURCE_SITE, "GET",
                "_api/web/GetFolderByServerRelativeUrl('@{replace(" + project_folder
                + ",'''','''''')}')/Folders?$select=Name,ServerRelativeUrl&$top=5000",
                after=("Record_Discovered_Project_Folder",)),
        "Check_Project_Subfolder_Page_Size": condition(
            "@greaterOrEquals(length(body('List_Project_Subfolders')?['value']), 5000)",
            fail("Stop_Project_Subfolder_Page_Size",
                 "'project folder has 5000+ immediate subfolders; paging is required.'"),
            after=("List_Project_Subfolders",)),
        "Filter_Procurement_Folders": query(
            "@body('List_Project_Subfolders')?['value']",
            "@equals(toLower(item()?['Name']), 'procurement')",
            after=("Check_Project_Subfolder_Page_Size",)),
        "Check_Procurement_Folder": condition(
            "@empty(body('Filter_Procurement_Folders'))",
            {"Record_Missing_Procurement_Tracker": append_variable(
                "MissingTrackerProjects", missing_project)},
            {
                "List_Procurement_Subfolders": sp_http(
                    SOURCE_SITE, "GET",
                    "_api/web/GetFolderByServerRelativeUrl('@{replace(" + procurement_folder
                    + ",'''','''''')}')/Folders?$select=Name,ServerRelativeUrl&$top=5000"),
                "Check_Procurement_Subfolder_Page_Size": condition(
                    "@greaterOrEquals(length(body('List_Procurement_Subfolders')?['value']), "
                    "5000)",
                    fail("Stop_Procurement_Subfolder_Page_Size",
                         "'Procurement folder has 5000+ immediate subfolders; paging is "
                         "required.'"),
                    after=("List_Procurement_Subfolders",)),
                "Filter_PO_Tracker_Folders": query(
                    "@body('List_Procurement_Subfolders')?['value']",
                    "@equals(toLower(item()?['Name']), 'po tracker')",
                    after=("Check_Procurement_Subfolder_Page_Size",)),
                "Check_PO_Tracker_Folder": condition(
                    "@empty(body('Filter_PO_Tracker_Folders'))",
                    {"Record_Missing_PO_Tracker_Folder": append_variable(
                        "MissingTrackerProjects", missing_project)},
                    {
                        "List_Discovered_Tracker_Files": sp_http(
                            SOURCE_SITE, "GET",
                            "_api/web/GetFolderByServerRelativeUrl('@{replace("
                            + tracker_folder
                            + ",'''','''''')}')/Files?$select=Name,ServerRelativeUrl,"
                              "TimeLastModified&$top=5000"),
                        "Filter_Discovered_Tracker_Files": query(
                            "@body('List_Discovered_Tracker_Files')?['value']",
                            "@and(startsWith(toLower(item()?['Name']),'po tracker'), "
                            "endsWith(toLower(item()?['Name']),'.xlsx'))",
                            after=("List_Discovered_Tracker_Files",)),
                        "Check_Discovered_Tracker_Files_Page_Size": condition(
                            "@greaterOrEquals(length(body('List_Discovered_Tracker_Files')?"
                            "['value']), 5000)",
                            fail("Stop_Discovered_Tracker_Files_Page_Size",
                                 "'PO Tracker folder has 5000+ files; paging is required.'"),
                            after=("List_Discovered_Tracker_Files",)),
                        "Check_Discovered_Tracker_Files": condition(
                            "@empty(body('Filter_Discovered_Tracker_Files'))",
                            {"Record_Missing_PO_Tracker_File": append_variable(
                                "MissingTrackerProjects", missing_tracker)},
                            {"Record_Discovered_Project": append_variable(
                                "Project_Config", {
                                    "projectNumber": project_number,
                                    "trackerFolder": f"@{tracker_folder}",
                                })},
                            after=("Check_Discovered_Tracker_Files_Page_Size",)),
                    },
                    after=("Filter_PO_Tracker_Folders",)),
            },
            after=("Filter_Procurement_Folders",)),
    }


def index_project_documents_actions():
    project = "items('Index_Direct_PO_Documents')?['projectNumber']"
    folder = "items('Index_Direct_PO_Documents')?['projectFolder']"
    name = "toLower(item()?['FileLeafRef'])"
    directory = "toLower(item()?['FileDirRef'])"
    po_match = (
        f"or(startsWith({name},'po'),contains({directory},'/po/'),"
        f"contains({directory},'/purchase order/'),"
        f"contains({directory},'/purchase orders/'))")
    invoice_match = (
        f"or(startsWith({name},'invoice'),"
        f"and(startsWith({name},'inv'),not(startsWith({name},'inventory'))),"
        f"contains({directory},'/invoice'),contains({directory},'/inv/'),"
        f"contains({directory},'/inv '),contains({directory},'/inv-'),"
        f"contains({directory},'/inv_'))")
    rfq_match = (
        f"or(startsWith({name},'rfq'),startsWith({name},'request for quotation'),"
        f"contains({directory},'/rfq'),contains({directory},'/request for quotation'))")
    file_extension = (
        f"or(endsWith({name},'.pdf'),endsWith({name},'.xls'),"
        f"endsWith({name},'.xlsx'),endsWith({name},'.xlsm'))")
    classification_rules = (
        f"and({po_match},not({invoice_match}),not({rfq_match}))",
        f"and({invoice_match},not({po_match}),not({rfq_match}))",
        f"and({rfq_match},not({po_match}),not({invoice_match}))",
    )
    document_type = (
        f"@if({classification_rules[0]},'PO',if({classification_rules[1]},'INVOICE',"
        f"if({classification_rules[2]},'RFQ','REVIEW_REQUIRED')))")
    classification_status = (
        f"@if(or({','.join(classification_rules)}),"
        "'CLASSIFIED_BY_FILENAME_OR_FOLDER','REVIEW_REQUIRED')"
    )
    a = {}
    a["List_Project_Procurement_Files"] = sp_http(
        SOURCE_SITE, "GET",
        "_api/web/lists/getbytitle('600000 Projects')/items"
        "?$select=FileLeafRef,FileRef,FileDirRef,UniqueId,Modified,FSObjType"
        "&$filter=FSObjType eq 0 and startswith(FileDirRef,'@{replace("
        + folder + ",'''','''''')}')&$top=5000")
    a["Filter_Procurement_Documents"] = query(
        "@body('List_Project_Procurement_Files')?['value']",
        f"@and({file_extension},or({po_match},{invoice_match},{rfq_match}))",
        after=("List_Project_Procurement_Files",))
    a["Check_Project_File_Page_Size"] = condition(
        "@greaterOrEquals(length(body('List_Project_Procurement_Files')?['value']), 5000)",
        fail("Stop_Project_File_Page_Size",
             "'project folder tree has 5000+ files; paging is required before indexing "
             "procurement documents.'"),
        after=("Filter_Procurement_Documents",))
    a["Filter_Missing_Document_UniqueIds"] = query(
        "@body('Filter_Procurement_Documents')",
        "@empty(item()?['UniqueId'])",
        after=("Check_Project_File_Page_Size",))
    a["Check_Document_UniqueIds"] = condition(
        "@greater(length(body('Filter_Missing_Document_UniqueIds')),0)",
        fail("Stop_Missing_Document_UniqueIds",
             "'one or more PO/invoice/RFQ candidates has no SharePoint UniqueId; "
             "nothing was indexed for this project to avoid unstable keys.'"),
        after=("Filter_Missing_Document_UniqueIds",))
    a["Get_Existing_PO_Documents"] = sp_http(
        ERP_SITE, "GET",
        items_uri(DOCUMENTS_LIST, "?$select=Id,Title,SourceModified,IsActive"
                  f"&$filter=ProjectNumber eq '@{{{project}}}'&$top=5000"),
        after=("Check_Document_UniqueIds",))
    a["Check_PO_Document_Page_Size"] = condition(
        "@greaterOrEquals(length(body('Get_Existing_PO_Documents')?['value']), 5000)",
        fail("Stop_PO_Document_Page_Size",
             "'ERP PO Documents has 5000+ rows for this project; paging is required.'"),
        after=("Get_Existing_PO_Documents",))
    a["Build_PO_Document_Payloads"] = select(
        "@body('Filter_Procurement_Documents')",
        {
            "Title": f"@concat({project}, '|', string(item()?['UniqueId']))",
            "ProjectNumber": text(project),
            "DocumentType": document_type,
            "ClassificationStatus": classification_status,
            "SourceUniqueId": text("item()?['UniqueId']"),
            "SourceName": text("item()?['FileLeafRef']"),
            "SourcePath": "@item()?['FileRef']",
            "FileType": "@if(endsWith(toLower(item()?['FileLeafRef']),'.pdf'),'PDF',"
                        "if(endsWith(toLower(item()?['FileLeafRef']),'.xlsm'),'XLSM',"
                        "if(endsWith(toLower(item()?['FileLeafRef']),'.xls'),'XLS','XLSX')))",
            "SourceModified": "@item()?['Modified']",
            "IsActive": True,
            "LastWrittenRun": "@workflow()?['run']?['name']",
            "LastWrittenAt": "@utcNow()",
        },
        after=("Check_PO_Document_Page_Size",))
    a["Select_Current_PO_Document_Keys"] = select(
        "@body('Build_PO_Document_Payloads')", "@item()?['Title']",
        after=("Build_PO_Document_Payloads",))
    a["Filter_Review_Required_PO_Documents"] = query(
        "@body('Build_PO_Document_Payloads')",
        "@equals(item()?['ClassificationStatus'],'REVIEW_REQUIRED')",
        after=("Build_PO_Document_Payloads",))
    a.update(upsert_actions(
        "PO_Documents", DOCUMENTS_LIST, "Title", "SourceModified", "IsActive",
        "Get_Existing_PO_Documents", "Build_PO_Document_Payloads",
        "Select_Existing_PO_Documents_Keys", after=("Select_Current_PO_Document_Keys",)))
    a["Build_PO_Document_Run_Log"] = compose({
        "Title": f"@concat({project}, ' Procurement Documents ', "
                 "workflow()?['run']?['name'])",
        "ProjectNumber": f"@{project}",
        "Importer": "Procurement Document Inventory",
        "RunStatus": "SUCCEEDED",
        "Details": "@concat('Indexed recursive PO/invoice/RFQ PDF/XLSX metadata only; document "
                   "content was not extracted. Files found: ', "
                   "string(length(body('Filter_Procurement_Documents'))), '; created: ', "
                   "string(length(body('Filter_New_PO_Documents'))), '; updated: ', "
                   "string(length(body('Filter_Changed_PO_Documents'))), "
                   "'; classification review required: ', "
                   "string(length(body('Filter_Review_Required_PO_Documents'))), '.')",
    }, after=("Update_Changed_PO_Documents", "Filter_Review_Required_PO_Documents"))
    a["Write_PO_Document_Run_Log"] = sp_http(
        ERP_SITE, "POST", items_uri(RUNS_LIST),
        body="@{string(outputs('Build_PO_Document_Run_Log'))}",
        after=("Build_PO_Document_Run_Log",))
    return a


def build_definition(excel, recurrence_hours=(6,)):
    project = "items('Import_Projects')?['projectNumber']"
    document_project = "items('Index_Direct_PO_Documents')?['projectNumber']"
    import_loop = {
        "Reset_Stop_Reason": {"runAfter": {}, "type": "SetVariable",
                              "inputs": {"name": "StopReason", "value": "@string('')"}},
        "Import_Project": {"runAfter": run_after("Reset_Stop_Reason"), "type": "Scope",
                           "actions": import_project_actions(excel)},
        "Filter_Failed_Steps": query(
            "@result('Import_Project')",
            "@contains(createArray('Failed','TimedOut'), item()?['status'])") | {
                "runAfter": {"Import_Project": ["Failed", "TimedOut"]}},
        "Select_Failed_Steps": select(
            "@body('Filter_Failed_Steps')",
            {"step": "@item()?['name']", "status": "@item()?['status']",
             "error": "@coalesce(item()?['error']?['message'], item()?['code'], '')"},
            after=("Filter_Failed_Steps",)),
        "Build_Failure_Log": compose({
            "Title": f"@concat({project}, ' PO Tracker ', workflow()?['run']?['name'])",
            "ProjectNumber": f"@{project}",
            "Importer": "PO Tracker",
            "RunStatus": "FAILED",
            "Details": "@concat(if(empty(variables('StopReason')), '', "
                       "concat(variables('StopReason'), ' | ')), 'failed steps: ', "
                       "string(body('Select_Failed_Steps')))",
        }, after=("Select_Failed_Steps",)),
        "Write_Failure_Log": sp_http(ERP_SITE, "POST", items_uri(RUNS_LIST),
                                     body="@{string(outputs('Build_Failure_Log'))}",
                                     after=("Build_Failure_Log",)),
        "Record_Failed_Project": {
            "runAfter": {"Write_Failure_Log": ["Succeeded", "Failed", "TimedOut"]},
            "type": "AppendToArrayVariable",
            "inputs": {"name": "FailedProjects", "value": f"@{project}"},
        },
    }
    document_index_loop = {
        "Reset_Stop_Reason_For_Documents": {
            "runAfter": {}, "type": "SetVariable",
            "inputs": {"name": "StopReason", "value": "@string('')"},
        },
        "Index_Project_PO_Documents": {
            "runAfter": run_after("Reset_Stop_Reason_For_Documents"),
            "type": "Scope",
            "actions": index_project_documents_actions(),
        },
        "Filter_Failed_Document_Steps": query(
            "@result('Index_Project_PO_Documents')",
            "@contains(createArray('Failed','TimedOut'), item()?['status'])") | {
                "runAfter": {"Index_Project_PO_Documents": ["Failed", "TimedOut"]}},
        "Select_Failed_Document_Steps": select(
            "@body('Filter_Failed_Document_Steps')",
            {"step": "@item()?['name']", "status": "@item()?['status']",
             "error": "@coalesce(item()?['error']?['message'], item()?['code'], '')"},
            after=("Filter_Failed_Document_Steps",)),
        "Build_Document_Failure_Log": compose({
            "Title": f"@concat({document_project}, ' Procurement Documents ', "
                     "workflow()?['run']?['name'])",
            "ProjectNumber": f"@{document_project}",
            "Importer": "Procurement Document Inventory",
            "RunStatus": "FAILED",
            "Details": "@concat(if(empty(variables('StopReason')), '', "
                       "concat(variables('StopReason'), ' | ')), 'failed steps: ', "
                       "string(body('Select_Failed_Document_Steps')))",
        }, after=("Select_Failed_Document_Steps",)),
        "Write_Document_Failure_Log": sp_http(
            ERP_SITE, "POST", items_uri(RUNS_LIST),
            body="@{string(outputs('Build_Document_Failure_Log'))}",
            after=("Build_Document_Failure_Log",)),
        "Record_Failed_Document_Project": {
            "runAfter": {"Write_Document_Failure_Log": ["Succeeded", "Failed", "TimedOut"]},
            "type": "AppendToArrayVariable",
            "inputs": {"name": "FailedDocumentProjects", "value": f"@{document_project}"},
        },
    }
    actions = {
        "Initialize_Failed_Projects": {
            "runAfter": {}, "type": "InitializeVariable",
            "inputs": {"variables": [{"name": "FailedProjects", "type": "array", "value": []}]},
        },
        "Initialize_Stop_Reason": {
            "runAfter": run_after("Initialize_Failed_Projects"), "type": "InitializeVariable",
            "inputs": {"variables": [{"name": "StopReason", "type": "string", "value": ""}]},
        },
        "Initialize_Project_Config": {
            "runAfter": run_after("Initialize_Stop_Reason"), "type": "InitializeVariable",
            "inputs": {"variables": [{"name": "Project_Config", "type": "array", "value": []}]},
        },
        "Initialize_Missing_Tracker_Projects": {
            "runAfter": run_after("Initialize_Project_Config"), "type": "InitializeVariable",
            "inputs": {"variables": [
                {"name": "MissingTrackerProjects", "type": "array", "value": []}]},
        },
        "Initialize_All_Projects": {
            "runAfter": run_after("Initialize_Missing_Tracker_Projects"),
            "type": "InitializeVariable",
            "inputs": {"variables": [{"name": "AllProjects", "type": "array", "value": []}]},
        },
        "Initialize_Failed_Document_Projects": {
            "runAfter": run_after("Initialize_All_Projects"),
            "type": "InitializeVariable",
            "inputs": {"variables": [
                {"name": "FailedDocumentProjects", "type": "array", "value": []}]},
        },
        "List_Project_Folders": sp_http(
            SOURCE_SITE, "GET",
            f"_api/web/GetFolderByServerRelativeUrl('{PROJECTS_ROOT}')/Folders"
            "?$select=Name,ServerRelativeUrl&$top=5000",
            after=("Initialize_Failed_Document_Projects",)),
        "Filter_Project_Folders": query(
            "@body('List_Project_Folders')?['value']",
            "@and(greaterOrEquals(length(item()?['Name']),6), "
            "isInt(take(item()?['Name'],6)))",
            after=("List_Project_Folders",)),
        "Check_Project_Folder_Page_Size": condition(
            "@greaterOrEquals(length(body('List_Project_Folders')?['value']), 5000)",
            fail("Stop_Project_Folder_Page_Size",
                 "'600000 Projects has 5000+ immediate folders; paging is required.'"),
            after=("Filter_Project_Folders",)),
        "Check_Project_Folders_Found": condition(
            "@empty(body('Filter_Project_Folders'))",
            fail("Stop_No_Project_Folders",
                 "'no six-digit project folders were discovered in 600000 Projects.'"),
            {},
            after=("Check_Project_Folder_Page_Size",)),
        "Discover_Project_Trackers": foreach(
            "@body('Filter_Project_Folders')", discover_project_actions(),
            after=("Check_Project_Folders_Found",)),
        "List_Schema": compose([{k: v for k, v in entry.items()} for entry in LIST_SCHEMA],
                               after=("Discover_Project_Trackers",)),
        "Ensure_Lists": foreach("@outputs('List_Schema')", ensure_lists_actions(),
                                after=("List_Schema",)),
        "Log_Missing_Tracker_Projects": foreach(
            "@variables('MissingTrackerProjects')",
            {
                "Build_Skipped_Tracker_Run_Log": compose({
                    "Title": "@concat(items('Log_Missing_Tracker_Projects')?['projectNumber'], "
                             "' PO Tracker ', workflow()?['run']?['name'])",
                    "ProjectNumber": "@items('Log_Missing_Tracker_Projects')?['projectNumber']",
                    "Importer": "PO Tracker",
                    "RunStatus": "SKIPPED_NO_TRACKER",
                    "Details": "@concat('No PO Tracker*.xlsx found for project folder ', "
                               "items('Log_Missing_Tracker_Projects')?['projectFolder'], "
                               "'. Skipped; no PO data was imported.')",
                }),
                "Write_Skipped_Tracker_Run_Log": sp_http(
                    ERP_SITE, "POST", items_uri(RUNS_LIST),
                    body="@{string(outputs('Build_Skipped_Tracker_Run_Log'))}",
                    after=("Build_Skipped_Tracker_Run_Log",)),
            },
            after=("Index_Direct_PO_Documents",)),
        "Index_Direct_PO_Documents": foreach(
            "@variables('AllProjects')", document_index_loop,
            after=("Ensure_Lists",)),
        "Import_Projects": foreach("@variables('Project_Config')", import_loop,
                                   after=("Log_Missing_Tracker_Projects",)),
        "Check_Failures": condition(
            "@or(greater(length(variables('FailedProjects')), 0), "
            "greater(length(variables('FailedDocumentProjects')), 0))",
            {"Fail_Run": {
                "runAfter": {}, "type": "Terminate",
                "inputs": {"runStatus": "Failed", "runError": {
                    "code": "PROJECT_PO_INGESTION_FAILED",
                    "message": "@{concat('Failed PO Tracker imports: ', "
                               "join(variables('FailedProjects'), ', '), "
                               "'; failed PO document index projects: ', "
                               "join(variables('FailedDocumentProjects'), ', '), "
                               "'. See the ERP Import Runs list for details.')}" }},
            }},
            after=("Import_Projects", "Index_Direct_PO_Documents")) | {
                "runAfter": {
                    "Import_Projects": ["Succeeded", "Failed", "TimedOut"],
                    "Index_Direct_PO_Documents": ["Succeeded", "Failed", "TimedOut"],
                }},
    }
    return {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {
            "$authentication": {"defaultValue": {}, "type": "SecureObject"},
            "$connections": {"defaultValue": {}, "type": "Object"},
        },
        "triggers": {
            "Recurrence": {
                "type": "Recurrence",
                "runtimeConfiguration": {"concurrency": {"runs": 1}},
                "recurrence": {
                    "frequency": "Day", "interval": 1,
                    "timeZone": "Central Standard Time",
                    "schedule": {"hours": [str(h) for h in recurrence_hours], "minutes": [0]},
                },
            },
        },
        "actions": actions,
    }


# ---------------------------------------------------------------- packaging

def find_flow_files(names):
    definition = [n for n in names if n.endswith("/definition.json")]
    if len(definition) != 1:
        raise SystemExit(f"Expected one flow definition.json in the starter, found {definition}")
    return definition[0]


def iter_actions(actions):
    for action in (actions or {}).values():
        yield action
        yield from iter_actions(action.get("actions"))
        yield from iter_actions((action.get("else") or {}).get("actions"))


def excel_settings(starter_definition):
    actions = starter_definition["properties"]["definition"]["actions"]
    for action in iter_actions(actions):
        inputs = action.get("inputs")
        host = inputs.get("host") if isinstance(inputs, dict) else None
        if isinstance(host, dict) and host.get("operationId") == "RunScriptProd":
            params = action["inputs"]["parameters"]
            settings = {k: params[k] for k in ("source", "drive", "scriptId")}
            if ERP_SITE_ID not in settings["source"]:
                raise SystemExit("Starter Run script must point at the Houston Operations ERP "
                                 "site (ERP Staging library).")
            return settings
    raise SystemExit("Starter package has no Excel 'Run script' action.")


def build_package(starter_path, output_path):
    with zipfile.ZipFile(starter_path) as zin:
        names = zin.namelist()
        definition_name = find_flow_files(names)
        starter = json.loads(zin.read(definition_name).decode("utf-8-sig"))
        excel = excel_settings(starter)
        flow = copy.deepcopy(starter)
        props = flow["properties"]
        for key in ("shared_sharepointonline", "shared_excelonlinebusiness"):
            if key not in props["connectionReferences"]:
                raise SystemExit(f"Starter is missing the {key} connection.")
            props["connectionReferences"][key]["source"] = "Embedded"
        metadata = props["definition"].get("metadata", {})
        props["definition"] = build_definition(excel)
        props["definition"]["metadata"] = metadata
        props["displayName"] = "ERP Procurement Import"
        props["description"] = (
            f"Flow 3 v{VERSION}: imports project PO Trackers and indexes direct PO document "
            "metadata into the Houston Operations ERP lists. Read-only on project sites.")
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zout:
            for name in names:
                data = zin.read(name)
                if name == definition_name:
                    data = json.dumps(flow, indent=2).encode("utf-8")
                zout.writestr(zin.getinfo(name), data)
    with open(output_path, "wb") as handle:
        handle.write(buffer.getvalue())
    return flow


PS_TEMPLATE = r'''$ErrorActionPreference = "Stop"

# ============================================================
# ERP PROCUREMENT IMPORT - FLOW 3  (__VERSION__)
# ============================================================
# GENERATED FILE - do not edit by hand.
# Source: tools/build_procurement_import_flow.py (run it to regenerate).
#
# SEPARATION RULE: Flow 3 is separate from Flow 1 (live intake) and
# Flow 2 (reconciliation). This script never touches their packages.
#
# What the flow does, per discovered project (daily 06:00 Central):
#   1. indexes direct PO*.pdf and PO*.xlsx file metadata (GET only; no content extraction),
#   2. reads the project's PO Tracker folder and copies the newest tracker into ERP Staging,
#   3. runs the read-only "ERP PO Tracker Import" Office Script on the staging copy,
#   4. upserts ERP PO Documents / ERP PO Lines / ERP Import Exceptions and logs ERP Import Runs.
#   Nothing is ever deleted. Project-site files are never changed.
#
#   The direct PO PDFs and Excel files are inventoried only. Their content is not parsed;
#   ERP PO Lines continue to come from the structured tracker workbook.
#
# How to use:
#   1. Export the "ERP Procurement Import" flow (Export > Package (.zip)).
#   2. Run this script and pick that zip (or set FLOW3_STARTER_PACKAGE).
#   3. Import the generated zip with "Update" on the existing flow.
# ============================================================

$releaseId = "__VERSION__"
$outputName = "__OUTPUT_NAME__"
$erpSiteId = "__ERP_SITE_ID__"

$definitionTemplate = @'
__DEFINITION__
'@

function Resolve-Flow3StarterPackage {
    param([string]$ConfiguredPath)

    $candidate = $ConfiguredPath
    if ([string]::IsNullOrWhiteSpace($candidate)) {
        $candidate = $env:FLOW3_STARTER_PACKAGE
    }
    if (-not [string]::IsNullOrWhiteSpace($candidate)) {
        if (-not (Test-Path -LiteralPath $candidate -PathType Leaf)) {
            throw "Starter package not found: $candidate"
        }
        return (Resolve-Path -LiteralPath $candidate).Path
    }

    try {
        Add-Type -AssemblyName System.Windows.Forms -ErrorAction Stop
    }
    catch {
        throw "Set FLOW3_STARTER_PACKAGE to the exported ERP Procurement Import zip."
    }

    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select the exported ERP Procurement Import package (.zip)"
    $dialog.Filter = "ZIP files (*.zip)|*.zip"
    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        throw "No starter package selected."
    }
    return $dialog.FileName
}

function ConvertTo-JsonStringLiteral {
    param([string]$Value)
    return (ConvertTo-Json -InputObject $Value -Compress)
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

Write-Host ""
Write-Host ("ERP Procurement Import builder " + $releaseId) -ForegroundColor Cyan

$starterPath = Resolve-Flow3StarterPackage $args[0]
Write-Host ("Starter package: " + $starterPath)

$outputDir = Split-Path -Parent $starterPath
if ($args.Count -gt 1 -and -not [string]::IsNullOrWhiteSpace($args[1])) {
    $outputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($args[1])
}
else {
    $outputPath = Join-Path $outputDir $outputName
}
if ($outputPath -eq $starterPath) {
    throw "Output path must differ from the starter package."
}

# ---- read the starter flow
$archive = [System.IO.Compression.ZipFile]::OpenRead($starterPath)
try {
    $entries = @($archive.Entries | Where-Object { $_.FullName -like "*definition.json" -and $_.FullName -notlike "*/apisMap.json" })
    if ($entries.Count -ne 1) {
        throw ("Expected exactly one definition.json in the starter, found " + $entries.Count + ".")
    }
    $definitionEntryName = $entries[0].FullName
    $reader = New-Object System.IO.StreamReader($entries[0].Open())
    try { $starterJson = $reader.ReadToEnd() } finally { $reader.Dispose() }
}
finally {
    $archive.Dispose()
}

$starter = $starterJson | ConvertFrom-Json
if (-not $starter.properties -or -not $starter.properties.definition) {
    throw "Starter definition.json has no properties.definition."
}

# ---- harvest the Excel Run script settings (must point at the ERP site)
# Searches nested scopes too, so an export of an already-built Flow 3 works as a starter.
function Find-RunScriptAction {
    param($Actions)
    if (-not $Actions) { return $null }
    foreach ($property in $Actions.PSObject.Properties) {
        $action = $property.Value
        $inputs = $action.inputs
        if ($inputs -is [System.Management.Automation.PSCustomObject] -and $inputs.host -and $inputs.host.operationId -eq "RunScriptProd") {
            return $action
        }
        $found = Find-RunScriptAction $action.actions
        if ($found) { return $found }
        if ($action.else) {
            $found = Find-RunScriptAction $action.else.actions
            if ($found) { return $found }
        }
    }
    return $null
}
$runScript = Find-RunScriptAction $starter.properties.definition.actions
if (-not $runScript) {
    throw "Starter has no Excel 'Run script' action. Export the ERP Procurement Import flow."
}
$excelSource = [string]$runScript.inputs.parameters.source
$excelDrive = [string]$runScript.inputs.parameters.drive
$excelScriptId = [string]$runScript.inputs.parameters.scriptId
if ($excelSource -notlike ("*" + $erpSiteId + "*")) {
    throw "Starter Run script must use the Houston Operations ERP site (ERP Staging library)."
}
if ([string]::IsNullOrWhiteSpace($excelDrive) -or [string]::IsNullOrWhiteSpace($excelScriptId)) {
    throw "Starter Run script is missing its drive or script."
}
Write-Host ("Excel source: " + $excelSource)
Write-Host ("Script id:    " + $excelScriptId)

foreach ($key in @("shared_sharepointonline", "shared_excelonlinebusiness")) {
    $reference = $starter.properties.connectionReferences.$key
    if (-not $reference) {
        throw "Starter is missing the $key connection."
    }
    $reference.source = "Embedded"
}

# ---- build the new definition
$definitionJson = $definitionTemplate.Replace('"__EXCEL_SOURCE__"', (ConvertTo-JsonStringLiteral $excelSource))
$definitionJson = $definitionJson.Replace('"__EXCEL_DRIVE__"', (ConvertTo-JsonStringLiteral $excelDrive))
$definitionJson = $definitionJson.Replace('"__EXCEL_SCRIPT_ID__"', (ConvertTo-JsonStringLiteral $excelScriptId))
if ($definitionJson.Contains("__EXCEL_")) {
    throw "Internal error: Excel placeholders were not replaced."
}
$definition = $definitionJson | ConvertFrom-Json

if ($starter.properties.definition.metadata) {
    $definition | Add-Member -NotePropertyName metadata -NotePropertyValue $starter.properties.definition.metadata -Force
}
$starter.properties.definition = $definition
$starter.properties.displayName = "ERP Procurement Import"
$description = "Flow 3 " + $releaseId + ": imports project PO Trackers and indexes direct PO document metadata into the Houston Operations ERP lists. Read-only on project sites."
if ($starter.properties.PSObject.Properties.Name -contains "description") {
    $starter.properties.description = $description
}
else {
    $starter.properties | Add-Member -NotePropertyName description -NotePropertyValue $description
}

$flowJson = $starter | ConvertTo-Json -Depth 100

# ---- write the package: copy the starter and swap only definition.json
Copy-Item -LiteralPath $starterPath -Destination $outputPath -Force
(Get-Item -LiteralPath $outputPath).IsReadOnly = $false
$package = [System.IO.Compression.ZipFile]::Open($outputPath, [System.IO.Compression.ZipArchiveMode]::Update)
try {
    $package.GetEntry($definitionEntryName).Delete()
    $entry = $package.CreateEntry($definitionEntryName)
    $writer = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding($false)))
    try { $writer.Write($flowJson) } finally { $writer.Dispose() }
}
finally {
    $package.Dispose()
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host (" FLOW 3 PACKAGE BUILD COMPLETE  " + $releaseId) -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "Import package:" -ForegroundColor Green
Write-Host ("  " + $outputPath)
Write-Host ""
Write-Host "  Projects   = __PROJECTS__" -ForegroundColor Yellow
Write-Host "  Schedule   = daily 06:00 Central" -ForegroundColor Yellow
Write-Host "  Script     = __SCRIPT_SCHEMA__ (re-paste office-scripts/PO-Tracker-Import.ts if older)" -ForegroundColor Yellow
Write-Host "  Writes     = Houston Operations ERP only (ERP Staging + 3 ERP lists)" -ForegroundColor Yellow
Write-Host "  Deletes    = 0" -ForegroundColor Green
Write-Host ""
Write-Host "Import using: Power Automate > Import > Import Package (Legacy)" -ForegroundColor Yellow
Write-Host "  Choose 'Update' on ERP Procurement Import and select the existing connections." -ForegroundColor Yellow
Write-Host "Flow 1 live intake and Flow 2 reconciliation are unaffected by this script." -ForegroundColor Yellow
'''


def powershell_builder():
    definition = json.dumps(build_definition(EXCEL_PLACEHOLDERS), indent=2)
    if "\n'@" in definition or definition.startswith("'@"):
        raise SystemExit("Definition would terminate the PowerShell here-string.")
    values = {
        "__VERSION__": f"v{VERSION}",
        "__OUTPUT_NAME__": OUTPUT_NAME,
        "__ERP_SITE_ID__": ERP_SITE_ID,
        "__PROJECTS__": "auto-discovered 600000 Projects folders",
        "__SCRIPT_SCHEMA__": SCRIPT_SCHEMA,
    }
    text = PS_TEMPLATE
    for token, value in values.items():
        text = text.replace(token, value)
    return text.replace("__DEFINITION__", definition)


def default_starter():
    candidates = sorted(glob.glob(os.path.join(ROOT, "packages", "exports", "ERPPOTracker_*.zip")))
    if not candidates:
        raise SystemExit("Starter package ERPPOTracker_*.zip not found in packages/exports.")
    return candidates[-1]


def main(argv):
    starter = argv[1] if len(argv) > 1 else default_starter()
    output = argv[2] if len(argv) > 2 else os.path.join(ROOT, "packages", "releases", OUTPUT_NAME)
    flow = build_package(starter, output)
    os.makedirs(os.path.join(ROOT, "powershell"), exist_ok=True)
    with open(os.path.join(ROOT, "powershell", POWERSHELL_BUILDER), "w", encoding="utf-8", newline="\r\n") as handle:
        handle.write(powershell_builder())
    with open(os.path.join(ROOT, DEFINITION_SNAPSHOT), "w", encoding="utf-8") as handle:
        json.dump(flow, handle, indent=2)
    actions = 0
    stack = [flow["properties"]["definition"]["actions"]]
    while stack:
        level = stack.pop()
        for action in level.values():
            actions += 1
            stack.extend(x for x in (action.get("actions"),
                                     (action.get("else") or {}).get("actions")) if x)
    print(f"Built {output}")
    print(f"  PowerShell builder: {POWERSHELL_BUILDER}")
    print(f"  starter: {os.path.basename(starter)}")
    print(f"  actions: {actions}; projects: auto-discovered from 600000 Projects")
    print(f"  schedule: daily 06:00 Central; script schema {SCRIPT_SCHEMA}")


if __name__ == "__main__":
    main(sys.argv)
