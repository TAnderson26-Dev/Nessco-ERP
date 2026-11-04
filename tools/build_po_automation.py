"""Merge PDF processing into procurement and generate its results flow/installer."""

import copy
import inspect
import json
from pathlib import Path
import re
import sys
import uuid
import zipfile

from build_procurement_import_flow import (
    AUTH, ERP_SITE, JSON_HEADERS, MERGE_HEADERS, SOURCE_SITE, SP_API,
    compose, condition, field, foreach, query, select, sp_http, sp_operation,
)

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.0.6"
PROTOCOL = "ERP-PO-AUTOMATION-1"
SP = "shared_sharepointonline"
SERVER = "/sites/HoustonOperationsERP/ERP Staging/PO Automation"
CONTROL = "ERP PDF Control"
QUEUE = "ERP PDF Queue"
REVIEWS = "ERP PDF Reviews"
LINES = "ERP PDF Review Lines"
HASH_FIELD = "_x0053_ha256"
FLOW_NAMES = {"Results": "ERP PDF Results"}


def uri(title, suffix=""):
    return f"_api/web/lists/getbytitle('{title}')/items{suffix}"


def get(title, suffix="", after=()):
    return sp_http(ERP_SITE, "GET", uri(title, suffix), after=after)


def post(title, body, after=()):
    return sp_http(ERP_SITE, "POST", uri(title), body=body, after=after)


def merge(title, identity, body, after=()):
    return sp_http(ERP_SITE, "POST", uri(title, f"({identity})"),
                   body=body, headers=MERGE_HEADERS, after=after)


def stop(message):
    # Terminate is illegal inside foreach; conversion fails visibly in run history.
    return compose(f"@int('ERP PDF STOP: {message}')")


def variable(name, value, kind="SetVariable", after=(), value_type=None):
    inputs = {"name": name, "value": value}
    if kind == "InitializeVariable":
        inputs = {"variables": [dict(inputs, type=value_type)]}
    return {"type": kind, "inputs": inputs,
            "runAfter": {key: ["Succeeded"] for key in after}}


def init(name, value, kind, after=()):
    return variable(name, value, "InitializeVariable", after, kind)


def schema():
    definitions = {
        CONTROL: [("SourceModified", "text"), ("LastId", "number")],
        QUEUE: [("JobState", "text"), ("ProjectNumber", "text"), ("SourceName", "text"),
                ("SourcePath", "note"), ("SourceModified", "text"), ("SourceBytes", "number"),
                ("SourceUniqueId", "text"), ("SourceItemId", "number"),
                ("SourceLibraryId", "text"),
                ("JobFolder", "note"), ("ResultMessage", "note")],
        REVIEWS: [("JobKey", "text"), ("ProjectNumber", "text"), ("SourceName", "text"),
                  ("SourcePath", "note"), ("SourceModified", "text"), ("Sha256", "text"),
                  ("Route", "text"), ("ReviewState", "text"), ("EvidenceJson", "note")],
        LINES: [("JobKey", "text"), ("ProjectNumber", "text"), ("ReviewState", "text"),
                ("ItemNumber", "text"), ("ItemDescription", "note"), ("PartNumber", "text"),
                ("Qty", "text"), ("UnitPrice", "text"), ("LineTotal", "text"), ("UoM", "text"),
                ("EvidenceJson", "note")],
    }
    result = []
    for title, fields in definitions.items():
        specs = []
        for name, kind in fields:
            indexed = name in ("JobState", "JobKey", "SourceItemId")
            spec = field(name, name, kind, indexed=indexed)
            if title == REVIEWS and name == "Sha256":
                # Verified live CreateFieldAsXml internal name; XML/display name stays Sha256.
                spec["name"] = HASH_FIELD
            spec["indexed"] = indexed
            spec["expectedType"] = {"text": "Text", "note": "Note", "number": "Number"}[kind]
            specs.append(spec)
        result.append({"title": title, "fields": specs,
                       "signatures": ["Title|Text|1|0|1|1"] + [
                           f"{spec['name']}|{spec['expectedType']}|0|0|0|{int(spec['indexed'])}"
                           for spec in specs]})
    return result


def provisioning():
    title = "@{items('Ensure_Lists')?['title']}"
    base = f"_api/web/lists/getbytitle('{title}')"
    return {
        "Find_List": sp_http(ERP_SITE, "GET",
                             f"_api/web/lists?$select=Title&$filter=Title eq '{title}'"),
        "Create_List_If_Missing": condition("@empty(body('Find_List')?['value'])", {
            "Create_List": sp_http(ERP_SITE, "POST", "_api/web/lists", body={
                "BaseTemplate": 100, "Title": "@items('Ensure_Lists')?['title']",
                "Description": "PDF automation review/control only. Not approved procurement totals.",
            }),
        }, after=("Find_List",)),
        "Get_Fields": sp_http(ERP_SITE, "GET", base + "/fields?$select=InternalName,TypeAsString,"
                              "Required,ReadOnlyField,Hidden,EnforceUniqueValues,Indexed",
                              after=("Create_List_If_Missing",)),
        "Select_Names": select("@body('Get_Fields')?['value']", "@item()?['InternalName']",
                               after=("Get_Fields",)),
        "Ensure_Fields": foreach("@items('Ensure_Lists')?['fields']", {
            "Filter_Field": query("@body('Get_Fields')?['value']",
                                  "@equals(item()?['InternalName'],items('Ensure_Fields')?['name'])"),
            "Field_Missing": condition("@empty(body('Filter_Field'))", {
                "Create_Field": sp_http(ERP_SITE, "POST", base + "/fields/CreateFieldAsXml",
                                        body="@string(items('Ensure_Fields')?['body'])"),
            }, {
                "Validate_Field": condition(
                    "@and(equals(first(body('Filter_Field'))?['TypeAsString'],"
                    "items('Ensure_Fields')?['expectedType']),"
                    "equals(first(body('Filter_Field'))?['Required'],false),"
                    "equals(first(body('Filter_Field'))?['ReadOnlyField'],false),"
                    "or(equals(items('Ensure_Fields')?['indexed'],false),"
                    "equals(first(body('Filter_Field'))?['Indexed'],true)))",
                    {}, {"Schema_Mismatch": stop("Incompatible review-list field; no data imported.")}),
            }, after=("Filter_Field",)),
        }, after=("Select_Names",)),
        "Find_Title": query("@body('Get_Fields')?['value']",
                             "@equals(item()?['InternalName'],'Title')", after=("Ensure_Fields",)),
        "Check_Title_Type": condition(
            "@and(equals(length(body('Find_Title')),1),"
            "equals(first(body('Find_Title'))?['TypeAsString'],'Text'),"
            "equals(first(body('Find_Title'))?['ReadOnlyField'],false))",
            {}, {"Title_Type_Error": stop("Title must be a writable Text field.")},
            after=("Find_Title",)),
        "Ensure_Unique_Title": condition(
            "@not(and(equals(first(body('Find_Title'))?['EnforceUniqueValues'],true),"
            "equals(first(body('Find_Title'))?['Indexed'],true),"
            "equals(first(body('Find_Title'))?['Required'],true)))", {
                "Set_Unique_Title": sp_http(ERP_SITE, "POST",
                    base + "/fields/getbyinternalnameortitle('Title')",
                    headers=MERGE_HEADERS,
                    body={"Indexed": True, "EnforceUniqueValues": True, "Required": True}),
            }, after=("Check_Title_Type",)),
        "Extra_Required_Fields": query("@body('Get_Fields')?['value']",
            "@and(equals(item()?['Required'],true),equals(item()?['Hidden'],false),"
            "equals(item()?['ReadOnlyField'],false),not(equals(item()?['InternalName'],'Title')))",
            after=("Ensure_Unique_Title",)),
        "Check_Required_Fields": condition("@empty(body('Extra_Required_Fields'))", {},
            {"Required_Field_Error": stop("Unexpected required fields in a PDF automation list.")},
            after=("Extra_Required_Fields",)),
    }


def ensure_folder(name, path, parent, after=(), leaf=None):
    leaf = leaf if leaf is not None else path.rsplit("/", 1)[-1]
    return {
        "runAfter": {key: ["Succeeded"] for key in after}, "type": "Scope",
        "actions": {
            "Find_" + name: sp_http(ERP_SITE, "GET",
                f"_api/web/GetFolderByServerRelativeUrl('{parent}')/Folders"
                f"?$select=Name&$filter=Name eq '{leaf}'"),
            "Ensure_" + name: condition(f"@empty(body('Find_{name}')?['value'])", {
                "Create_" + name: sp_http(ERP_SITE, "POST", "_api/web/folders",
                                          body={"ServerRelativeUrl": path}),
            }, after=("Find_" + name,)),
        },
    }


def stage_actions():
    job = "outputs('Job_Id')"
    folder = f"concat('{SERVER}/Jobs/',{job})"
    metadata_uri = (
        "_api/web/lists(guid'@{items('Scan_Libraries')?['Id']}')/items"
        "?$select=Id,UniqueId,Modified,File/Length,File/TimeLastModified&$expand=File"
        "&$filter=Id eq @{items('Scan_Files')?['Id']}&$top=2"
    )
    before = "first(body('Read_Source_Before')?['value'])"
    after = "first(body('Read_Source_After')?['value'])"
    return {
        "Read_Source_Before": sp_http(SOURCE_SITE, "GET", metadata_uri),
        "Check_Source_Before": condition(
            "@and(equals(length(body('Read_Source_Before')?['value']),1),"
            f"equals({before}?['UniqueId'],items('Scan_Files')?['UniqueId']),"
            f"equals(ticks({before}?['Modified']),"
            "ticks(items('Scan_Files')?['Modified'])),"
            f"equals(int({before}?['File']?['Length']),int(items('Scan_Files')?['File']?['Length'])))",
            {}, {"Source_Changed_Before": stop("Source version changed before reading; retry next run.")},
            after=("Read_Source_Before",)),
        "Read_Source_Content": sp_operation("GetFileContentByPath", {
            "dataset": SOURCE_SITE, "path": "@replace(items('Scan_Files')?['FileRef'],"
            "'/sites/SystemsIntegrationProjects','')", "inferContentType": False,
        }, after=("Check_Source_Before",)),
        "Read_Source_After": sp_http(SOURCE_SITE, "GET", metadata_uri, after=("Read_Source_Content",)),
        "Check_Source_After": condition(
            "@and(equals(length(body('Read_Source_After')?['value']),1),"
            f"equals({before}?['UniqueId'],{after}?['UniqueId']),"
            f"equals(ticks({before}?['File']?['TimeLastModified']),"
            f"ticks({after}?['File']?['TimeLastModified'])),"
            f"equals(ticks({before}?['Modified']),ticks({after}?['Modified'])),"
            f"equals(int({before}?['File']?['Length']),int({after}?['File']?['Length'])))",
            {}, {"Source_Changed_After": stop("Source changed during reading; staging not published.")},
            after=("Read_Source_After",)),
        "Find_Job_Folder": sp_http(ERP_SITE, "GET",
            f"_api/web/GetFolderByServerRelativeUrl('{SERVER}/Jobs')/Folders"
            "?$select=Name&$filter=Name eq '@{outputs('Job_Id')}'", after=("Check_Source_After",)),
        "Ensure_Job_Folder": condition("@empty(body('Find_Job_Folder')?['value'])", {
            "Create_Job_Folder": sp_http(ERP_SITE, "POST", "_api/web/folders",
                                        body={"ServerRelativeUrl": "@{" + folder + "}"}),
        }, after=("Find_Job_Folder",)),
        "Find_Input": sp_http(ERP_SITE, "GET",
            f"_api/web/GetFolderByServerRelativeUrl('@{{{folder}}}')/"
            "Files?$select=Name,Length&$filter=Name eq 'input.pdf'",
            after=("Ensure_Job_Folder",)),
        # HttpRequest's body is a string parameter, not a binary upload surface.
        "Write_Input": condition("@empty(body('Find_Input')?['value'])", {
            "Create_Input": sp_operation("CreateFile", {
                "dataset": ERP_SITE,
                "folderPath": "@replace(" + folder + ",'/sites/HoustonOperationsERP','')",
                "name": "input.pdf",
                "body": "@base64ToBinary(body('Read_Source_Content')?['$content'])",
            }),
        }, {
            "Read_Input_Metadata": sp_operation("GetFileMetadataByPath", {
                "dataset": ERP_SITE,
                "path": "@replace(concat(" + folder + ",'/input.pdf'),"
                        "'/sites/HoustonOperationsERP','')",
            }),
            "Update_Input": sp_operation("UpdateFile", {
                "dataset": ERP_SITE, "id": "@body('Read_Input_Metadata')?['Id']",
                "body": "@base64ToBinary(body('Read_Source_Content')?['$content'])",
            }, after=("Read_Input_Metadata",)),
        }, after=("Find_Input",)),
        "Read_Stored_Input": sp_http(ERP_SITE, "GET",
            f"_api/web/GetFolderByServerRelativeUrl('@{{{folder}}}')/"
            "Files?$select=Name,Length&$filter=Name eq 'input.pdf'", after=("Write_Input",)),
        "Verify_Stored_Input": condition(
            "@and(equals(length(body('Read_Stored_Input')?['value']),1),"
            "equals(int(first(body('Read_Stored_Input')?['value'])?['Length']),"
            "int(items('Scan_Files')?['File']?['Length'])))", {},
            {"Stored_Input_Size_Error": stop(
                "Staged PDF byte count differs from the source; manifest not published.")},
            after=("Read_Stored_Input",)),
        "Manifest": compose({
            "schemaVersion": PROTOCOL, "jobId": "@" + job,
            "projectNumber": "@outputs('Project_Number')",
            "sourceName": "@items('Scan_Files')?['FileLeafRef']",
            "sourcePath": "@items('Scan_Files')?['FileRef']",
            "sourceModified": "@items('Scan_Files')?['Modified']",
            "sourceLibraryRoot": "@items('Scan_Libraries')?['RootFolder']?['ServerRelativeUrl']",
            "sourceBytes": "@int(items('Scan_Files')?['File']?['Length'])",
        }, after=("Verify_Stored_Input",)),
        "Write_Manifest_Last": sp_http(ERP_SITE, "POST",
            f"_api/web/GetFolderByServerRelativeUrl('@{{{folder}}}')/"
            "Files/add(url='manifest.json',overwrite=true)", body="@string(outputs('Manifest'))",
            after=("Manifest",)),
        "Find_Staged_Queue_Row": get(QUEUE,
            "?$select=Id&$filter=Title eq '@{outputs('Job_Id')}'&$top=2",
            after=("Write_Manifest_Last",)),
        "Mark_Queued": merge(QUEUE, "@{first(body('Find_Staged_Queue_Row')?['value'])?['Id']}",
            {"JobState": "Queued", "ResultMessage": "Manifest published. Awaiting workstation."},
            after=("Find_Staged_Queue_Row",)),
        "Count_Staged": variable("StagedCount", 1, "IncrementVariable", after=("Mark_Queued",)),
    }


def queue_file_actions():
    row = "items('Scan_Files')"
    payload = {
        "Title": "@outputs('Job_Id')", "JobState": "Staging",
        "ProjectNumber": "@outputs('Project_Number')", "SourceName": f"@{row}?['FileLeafRef']",
        "SourcePath": f"@{row}?['FileRef']", "SourceModified": f"@{row}?['Modified']",
        "SourceBytes": f"@int({row}?['File']?['Length'])", "SourceUniqueId": f"@{row}?['UniqueId']",
        "SourceItemId": f"@{row}?['Id']",
        "SourceLibraryId": "@items('Scan_Libraries')?['Id']",
        "JobFolder": f"@concat('{SERVER}/Jobs/',outputs('Job_Id'))",
        "ResultMessage": "Staging ERP-owned copy. Source is read-only.",
    }
    project_valid = (
        "@and(or(and(or(equals(length(outputs('Project_Number')),6),"
        "and(equals(length(outputs('Project_Number')),7),"
        "contains('ABCDEFGHIJKLMNOPQRSTUVWXYZ',last(outputs('Project_Number'))))),"
        "isInt(take(outputs('Project_Number'),6)),"
        "not(contains(outputs('Project_Number'),'-')),not(contains(outputs('Project_Number'),'+'))),"
        "and(startsWith(outputs('Project_Number'),'NES-AMS'),equals(length(outputs('Project_Number')),11),"
        "isInt(substring(concat(outputs('Project_Number'),'00000000000'),7,4)))),"
        "greater(int(items('Scan_Files')?['File']?['Length']),0),"
        "lessOrEquals(int(items('Scan_Files')?['File']?['Length']),10485760))"
    )
    unfinished = ("or(empty(body('Find_Queue_Row')),"
                  "equals(first(body('Find_Queue_Row'))?['JobState'],'Staging'))")
    return {
        "Check_Source_Identity": condition(
            "@equals(length(coalesce(items('Scan_Files')?['UniqueId'],'')),36)", {},
            {"Source_Identity_Error": stop("Source file UniqueId is missing or malformed; no job created.")}),
        "Job_Id": compose("@toLower(concat(items('Scan_Files')?['UniqueId'],'-',"
                           "string(ticks(items('Scan_Files')?['Modified']))))",
                          after=("Check_Source_Identity",)),
        "Project_Number": compose(
            "@first(split(first(split(last(split(items('Scan_Files')?['FileRef'],"
            "concat(items('Scan_Libraries')?['RootFolder']?['ServerRelativeUrl'],'/'))),'/')),' '))",
            after=("Job_Id",)),
        "Find_Queue_Row": query("@body('Read_Page_Queue')?['value']",
            "@equals(item()?['Title'],outputs('Job_Id'))", after=("Project_Number",)),
        "Queue_Missing": condition("@empty(body('Find_Queue_Row'))", {
            "Create_Queue_Row": post(QUEUE, payload),
        }, after=("Find_Queue_Row",)),
        "Reject_Invalid_Input": condition(f"@and({unfinished},not({project_valid[1:]}))", {
            "Find_Rejected_Queue": get(QUEUE,
                "?$select=Id&$filter=Title eq '@{outputs('Job_Id')}'&$top=2"),
            "Reject_Queue": merge(QUEUE, "@{first(body('Find_Rejected_Queue')?['value'])?['Id']}",
                {"JobState": "Rejected",
                 "ResultMessage": "Invalid project folder identifier or PDF outside 1 byte-10 MB limit."},
                after=("Find_Rejected_Queue",)),
            "Count_Rejected": variable("StagedCount", 1, "IncrementVariable", after=("Reject_Queue",)),
        }, after=("Queue_Missing",)),
        "Stage_Only_Unfinished": condition(f"@and({unfinished},{project_valid[1:]})",
                                          stage_actions(), after=("Reject_Invalid_Input",)),
    }


def intake_libraries():
    cursor = "first(body('Read_Cursor')?['value'])"
    return {
        "Read_Cursor": get(CONTROL, "?$filter=Title eq '@{items('Scan_Libraries')?['Id']}'&$top=2"),
        "Set_Cursor_Id": variable("CursorId",
            f"@int(coalesce({cursor}?['LastId'],0))",
            after=("Read_Cursor",)),
        "List_Source_Page": sp_http(SOURCE_SITE, "GET",
            "_api/web/lists(guid'@{items('Scan_Libraries')?['Id']}')/items"
            "?$select=Id,UniqueId,FileRef,FileLeafRef,FSObjType,File/Length,Modified&$expand=File"
            "&$filter=Id gt @{variables('CursorId')}"
            "&$orderby=Id asc&$top=500", after=("Set_Cursor_Id",)),
        "Read_Page_Queue": get(QUEUE, "?$select=Id,Title,JobState&$filter=SourceItemId gt "
            "@{variables('CursorId')} and SourceItemId le "
            "@{if(empty(body('List_Source_Page')?['value']),variables('CursorId'),"
            "last(body('List_Source_Page')?['value'])?['Id'])} and SourceLibraryId eq "
            "'@{items('Scan_Libraries')?['Id']}'&$top=5000", after=("List_Source_Page",)),
        "Check_Queue_Page": condition(
            "@and(less(length(body('Read_Page_Queue')?['value']),5000),"
            "empty(body('Read_Page_Queue')?['odata.nextLink']),"
            "empty(body('Read_Page_Queue')?['@odata.nextLink']))", {},
            {"Queue_Page_Error": stop("Queue version range exceeds one page; cursor not advanced.")},
            after=("Read_Page_Queue",)),
        "Finalized_Queue_Rows": query("@body('Read_Page_Queue')?['value']",
            "@not(equals(item()?['JobState'],'Staging'))", after=("Check_Queue_Page",)),
        "Finalized_Queue_Keys": select("@body('Finalized_Queue_Rows')", "@item()?['Title']",
                                       after=("Finalized_Queue_Rows",)),
        "Unprocessed_PDFs": query("@body('List_Source_Page')?['value']",
            "@and(equals(item()?['FSObjType'],0),"
            "startsWith(toLower(item()?['FileLeafRef']),'po'),"
            "endsWith(toLower(item()?['FileLeafRef']),'.pdf'),"
            "greaterOrEquals(length(item()?['FileLeafRef']),7),"
            "less(ticks(item()?['Modified']),ticks(outputs('Scan_Cutoff'))),"
            "contains('0123456789 -_',substring(concat(item()?['FileLeafRef'],'___'),2,1)),"
            "not(contains(body('Finalized_Queue_Keys'),"
            "toLower(concat(item()?['UniqueId'],'-',string(ticks(item()?['Modified'])))))))",
            after=("Finalized_Queue_Keys",)),
        "Selected_PDFs": compose("@take(body('Unprocessed_PDFs'),min(sub(3,variables('StagedCount')),2))",
                                 after=("Unprocessed_PDFs",)),
        "Scan_Files": foreach("@outputs('Selected_PDFs')", queue_file_actions(), after=("Selected_PDFs",)),
        "Advance_Cursor_Id": variable("CursorId",
            "@int(coalesce(if(greater(length(body('Unprocessed_PDFs')),length(outputs('Selected_PDFs'))),"
            "last(outputs('Selected_PDFs'))?['Id'],last(body('List_Source_Page')?['value'])?['Id']),0))",
            after=("Scan_Files",)),
        "Reset_At_End_Of_Sweep": condition(
            "@or(empty(body('List_Source_Page')?['value']),"
            "and(less(length(body('List_Source_Page')?['value']),500),"
            "equals(variables('CursorId'),if(empty(body('List_Source_Page')?['value']),0,"
            "last(body('List_Source_Page')?['value'])?['Id']))))", {
            "Reset_Cursor": variable("CursorId", 0),
        }, after=("Advance_Cursor_Id",)),
        "Cursor_Missing": condition("@empty(body('Read_Cursor')?['value'])", {
            "Create_Cursor": post(CONTROL, {
                "Title": "@items('Scan_Libraries')?['Id']", "SourceModified": "@utcNow()",
                "LastId": "@variables('CursorId')"}),
        }, {
            "Update_Cursor": merge(CONTROL, f"@{{{cursor}?['Id']}}", {
                "SourceModified": "@utcNow()", "LastId": "@variables('CursorId')"}),
        }, after=("Reset_At_End_Of_Sweep",)),
    }


def definition(actions, minutes):
    return {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {"$authentication": {"defaultValue": {}, "type": "SecureObject"},
                       "$connections": {"defaultValue": {}, "type": "Object"}},
        "triggers": {"Recurrence": {
            "type": "Recurrence", "runtimeConfiguration": {"concurrency": {"runs": 1}},
            "recurrence": {"frequency": "Minute", "interval": minutes},
        }},
        "actions": actions,
    }


def intake_definition():
    return definition({
        "Schema": compose(schema()),
        "Find_Control_List": sp_http(ERP_SITE, "GET",
            f"_api/web/lists?$select=Title&$filter=Title eq '{CONTROL}'", after=("Schema",)),
        "Initialize_Schema_Date": init("SchemaDate", "", "string", after=("Find_Control_List",)),
        "Initialize_Schema_Errors": init("SchemaErrors", [], "array", after=("Initialize_Schema_Date",)),
        "Read_Schema_Stamp_If_Present": condition(
            "@not(empty(body('Find_Control_List')?['value']))", {
                "Read_Schema_Stamp": get(CONTROL, f"?$filter=Title eq '_Schema_{VERSION}'&$top=2"),
                "Set_Schema_Date": variable("SchemaDate",
                    "@coalesce(first(body('Read_Schema_Stamp')?['value'])?['SourceModified'],'')",
                    after=("Read_Schema_Stamp",)),
            }, after=("Initialize_Schema_Errors",)),
        "Ensure_Schema": condition(
            "@not(equals(variables('SchemaDate'),formatDateTime(utcNow(),'yyyy-MM-dd')))", {
                "Ensure_Lists": foreach("@outputs('Schema')", provisioning()),
                "Find_Schema_Stamp": get(CONTROL, f"?$filter=Title eq '_Schema_{VERSION}'&$top=2",
                                        after=("Ensure_Lists",)),
                "Stamp_Schema": condition("@empty(body('Find_Schema_Stamp')?['value'])", {
                    "Create_Schema_Stamp": post(CONTROL, {"Title": f"_Schema_{VERSION}",
                        "SourceModified": "@formatDateTime(utcNow(),'yyyy-MM-dd')"}),
                }, {
                    "Update_Schema_Stamp": merge(CONTROL,
                        "@{first(body('Find_Schema_Stamp')?['value'])?['Id']}",
                        {"SourceModified": "@formatDateTime(utcNow(),'yyyy-MM-dd')"}),
                }, after=("Find_Schema_Stamp",)),
            }, after=("Read_Schema_Stamp_If_Present",)),
        "Verify_Schema": foreach("@outputs('Schema')", {
            "Read_Verification_Fields": sp_http(ERP_SITE, "GET",
                "_api/web/lists/getbytitle('@{items('Verify_Schema')?['title']}')/fields"
                "?$select=InternalName,TypeAsString,Required,ReadOnlyField,Hidden,EnforceUniqueValues,Indexed"),
            "Actual_Field_Signatures": select("@body('Read_Verification_Fields')?['value']",
                "@concat(item()?['InternalName'],'|',item()?['TypeAsString'],'|',"
                "if(equals(item()?['Required'],true),'1','0'),'|',"
                "if(equals(item()?['ReadOnlyField'],true),'1','0'),'|',"
                "if(equals(item()?['EnforceUniqueValues'],true),'1','0'),'|',"
                "if(and(contains(createArray('Title','JobState','JobKey','SourceItemId'),item()?['InternalName']),"
                "equals(item()?['Indexed'],true)),'1','0'))", after=("Read_Verification_Fields",)),
            "Missing_Field_Signatures": query("@items('Verify_Schema')?['signatures']",
                "@not(contains(body('Actual_Field_Signatures'),item()))", after=("Actual_Field_Signatures",)),
            "Unexpected_Required_Fields": query("@body('Read_Verification_Fields')?['value']",
                "@and(equals(item()?['Required'],true),equals(item()?['ReadOnlyField'],false),"
                "equals(item()?['Hidden'],false),not(equals(item()?['InternalName'],'Title')))",
                after=("Missing_Field_Signatures",)),
            "Field_Contract_Diagnostics": compose({
                "list": "@items('Verify_Schema')?['title']",
                "missingSignatures": "@body('Missing_Field_Signatures')",
                "unexpectedRequiredFields": "@body('Unexpected_Required_Fields')",
                "actualSignatures": "@body('Actual_Field_Signatures')",
                "signatureFormat": "InternalName|Type|Required|ReadOnly|Unique|Indexed",
            }, after=("Unexpected_Required_Fields",)),
            "Verify_Field_Contracts": condition(
                "@and(empty(outputs('Field_Contract_Diagnostics')?['missingSignatures']),"
                "empty(outputs('Field_Contract_Diagnostics')?['unexpectedRequiredFields']))", {},
                {"Record_Field_Contract_Error": variable("SchemaErrors",
                    "@outputs('Field_Contract_Diagnostics')", "AppendToArrayVariable")},
                after=("Field_Contract_Diagnostics",)),
        }, after=("Ensure_Schema",)),
        "Check_Schema_Errors": condition("@not(empty(variables('SchemaErrors')))", {
            "Fail_Schema_Validation": {"type": "Terminate", "runAfter": {},
                "inputs": {"runStatus": "Failed", "runError": {
                    "code": "PDF_SCHEMA_MISMATCH",
                    "message": "@concat('PDF schema validation failed: ',string(variables('SchemaErrors')))",
                }}},
        }, after=("Verify_Schema",)),
        "Ensure_Automation_Folder": ensure_folder("Automation", SERVER,
            "/sites/HoustonOperationsERP/ERP Staging", after=("Check_Schema_Errors",)),
        "Ensure_Jobs_Folder": ensure_folder("Jobs", SERVER + "/Jobs", SERVER,
                                           after=("Ensure_Automation_Folder",)),
        "Initialize_Count": init("StagedCount", 0, "integer", after=("Ensure_Jobs_Folder",)),
        "Initialize_Cursor_Id": init("CursorId", 0, "integer", after=("Initialize_Count",)),
        "Scan_Cutoff": compose("@addMinutes(utcNow(),-2)", after=("Initialize_Cursor_Id",)),
        "Discover_Libraries": sp_http(SOURCE_SITE, "GET",
            "_api/web/lists?$select=Id,Title,RootFolder/ServerRelativeUrl&$expand=RootFolder"
            "&$filter=BaseTemplate eq 101 and Hidden eq false&$orderby=Title asc&$top=5000",
            after=("Scan_Cutoff",)),
        "Check_Library_Page": condition(
            "@and(less(length(body('Discover_Libraries')?['value']),5000),"
            "empty(body('Discover_Libraries')?['odata.nextLink']),"
            "empty(body('Discover_Libraries')?['@odata.nextLink']))", {},
            {"Library_Page_Error": stop("Library discovery was truncated; no scan performed.")},
            after=("Discover_Libraries",)),
        "Project_Libraries": query("@body('Discover_Libraries')?['value']",
            "@and(startsWith(item()?['RootFolder']?['ServerRelativeUrl'],"
            "'/sites/SystemsIntegrationProjects/'),"
            "isInt(take(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')),6)),"
            "not(contains(take(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')),6),'-')),"
            "not(contains(take(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')),6),'+')),"
            "or(equals(length(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/'))),6),"
            "and(equals(length(last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/'))),15),"
            "endsWith(toLower(item()?['RootFolder']?['ServerRelativeUrl']),' projects'))))",
            after=("Check_Library_Page",)),
        "Check_Project_Libraries": condition("@not(empty(body('Project_Libraries')))", {},
            {"No_Project_Libraries": stop("No numbered project libraries discovered. Verify source access.")},
            after=("Project_Libraries",)),
        "Read_Rotation": get(CONTROL, "?$filter=Title eq '_LibraryRotation'&$top=2",
                             after=("Check_Project_Libraries",)),
        "Library_Offset": compose(
            "@mod(int(coalesce(first(body('Read_Rotation')?['value'])?['LastId'],0)),"
            "length(body('Project_Libraries')))",
            after=("Read_Rotation",)),
        "Rotated_Libraries": compose(
            "@union(skip(body('Project_Libraries'),outputs('Library_Offset')),"
            "take(body('Project_Libraries'),outputs('Library_Offset')))", after=("Library_Offset",)),
        "Scan_Libraries": foreach("@take(outputs('Rotated_Libraries'),3)", {
            "Scan_If_Budget": condition("@less(variables('StagedCount'),3)", intake_libraries()),
        }, after=("Rotated_Libraries",)),
        "Save_Rotation": condition("@empty(body('Read_Rotation')?['value'])", {
            "Create_Rotation": post(CONTROL, {"Title": "_LibraryRotation",
                "LastId": "@mod(add(outputs('Library_Offset'),1),length(body('Project_Libraries')))"}),
        }, {
            "Update_Rotation": merge(CONTROL, "@{first(body('Read_Rotation')?['value'])?['Id']}", {
                "LastId": "@mod(add(outputs('Library_Offset'),1),length(body('Project_Libraries')))"}),
        }, after=("Scan_Libraries",)) | {
            "runAfter": {"Scan_Libraries": ["Succeeded", "Failed", "TimedOut"]}},
        "Surface_Scan_Failures": condition(
            "@contains(createArray('Failed','TimedOut'),actions('Scan_Libraries')?['status'])", {
                "Fail_PDF_Discovery": {"type": "Terminate", "runAfter": {},
                    "inputs": {"runStatus": "Failed", "runError": {
                        "code": "PDF_DISCOVERY_FAILED",
                        "message": "PDF library scan failed; rotation advanced but failed library cursor was retained. See run history.",
                    }}},
            }, after=("Save_Rotation",)),
    }, 60)


def result_schema():
    strings = {key: {"type": "string", "maxLength": 50000 if key == "metadataJson" else
                    4000 if key in ("message", "sourcePath") else 255} for key in (
        "schemaVersion", "jobId", "outcome", "message", "projectNumber", "sourcePath",
        "sourceModified", "sha256", "route", "metadataJson")}
    strings.update({
        "schemaVersion": {"type": "string", "enum": [PROTOCOL]},
        "outcome": {"type": "string", "enum": ["NEEDS_REVIEW", "WORKER_FAILED"]},
        "publishable": {"type": "boolean", "enum": [False]},
        "sha256": {"type": "string", "minLength": 64, "maxLength": 64},
        "lines": {"type": "array", "maxItems": 200, "items": {
            "type": "object", "required": ["key", "evidenceJson", "description", "itemNumber",
                "partNumber", "qty", "unitPrice", "lineTotal", "uom"],
            "properties": {key: {"type": ["string", "null"] if key in
                ("qty", "unitPrice", "lineTotal") else "string",
                "maxLength": 50000 if key in ("evidenceJson", "description") else 255}
                for key in ("key", "evidenceJson", "description", "itemNumber",
                            "partNumber", "qty", "unitPrice", "lineTotal", "uom")},
        }},
    })
    return {"type": "object", "required": ["schemaVersion", "jobId", "outcome", "message"],
            "properties": strings, "oneOf": [
                {"properties": {"outcome": {"enum": ["WORKER_FAILED"]}}},
                {"properties": {"outcome": {"enum": ["NEEDS_REVIEW"]}},
                 "required": ["publishable", "projectNumber", "sourcePath", "sourceModified",
                              "sha256", "metadataJson", "route", "lines"]},
            ]}


def import_evidence():
    result = "body('Parse_Result')"
    job = "items('Import_Jobs')"
    hash_remainder = f"{result}?['sha256']"
    for digit in "0123456789abcdef":
        hash_remainder = f"replace({hash_remainder},'{digit}','')"
    return {
        "Check_Result_Binding": condition(
            f"@and(equals({result}?['publishable'],false),"
            f"equals({result}?['projectNumber'],{job}?['ProjectNumber']),"
            f"equals({result}?['sourcePath'],{job}?['SourcePath']),"
            f"equals({result}?['sourceModified'],{job}?['SourceModified']),"
            f"equals(length({result}?['sha256']),64),"
            f"equals({hash_remainder},''),"
            f"lessOrEquals(length({result}?['metadataJson']),50000),"
            f"lessOrEquals(length({result}?['lines']),200))", {},
            {"Result_Binding_Error": stop("Result does not match the queued source version.")}),
        "Select_Result_Line_Keys": select(f"@{result}?['lines']", "@item()?['key']",
                                        after=("Check_Result_Binding",)),
        "Check_Unique_Line_Keys": condition(
            "@equals(length(body('Select_Result_Line_Keys')),length(union("
            "body('Select_Result_Line_Keys'),body('Select_Result_Line_Keys'))))", {},
            {"Duplicate_Line_Key": stop("Result contains duplicate line identities.")},
            after=("Select_Result_Line_Keys",)),
        "Find_Review": get(REVIEWS, "?$select=Id,Title&$filter=Title eq "
            "'@{items('Import_Jobs')?['Title']}'&$top=2", after=("Check_Unique_Line_Keys",)),
        "Create_Review_If_Missing": condition("@empty(body('Find_Review')?['value'])", {
            "Create_Review": post(REVIEWS, {
                "Title": f"@{job}?['Title']", "JobKey": f"@{job}?['Title']",
                "ProjectNumber": f"@{job}?['ProjectNumber']", "SourceName": f"@{job}?['SourceName']",
                "SourcePath": f"@{job}?['SourcePath']", "SourceModified": f"@{job}?['SourceModified']",
                HASH_FIELD: f"@{result}?['sha256']", "Route": f"@{result}?['route']",
                "ReviewState": "NEEDS_REVIEW", "EvidenceJson": f"@{result}?['metadataJson']",
            }),
        }, after=("Find_Review",)),
        "Read_Existing_Lines": get(LINES, "?$select=Title&$filter=JobKey eq "
            "'@{items('Import_Jobs')?['Title']}'&$top=201", after=("Create_Review_If_Missing",)),
        "Check_Line_Page": condition(
            "@and(lessOrEquals(length(body('Read_Existing_Lines')?['value']),200),"
            "empty(body('Read_Existing_Lines')?['odata.nextLink']),"
            "empty(body('Read_Existing_Lines')?['@odata.nextLink']))", {},
            {"Line_Page_Error": stop("Unexpected review-line pagination; refusing incomplete comparison.")},
            after=("Read_Existing_Lines",)),
        "Existing_Line_Keys": select("@body('Read_Existing_Lines')?['value']",
                                     "@item()?['Title']", after=("Check_Line_Page",)),
        "Import_Lines": foreach(f"@{result}?['lines']", {
            "Check_Line_Key": condition(
                "@startsWith(items('Import_Lines')?['key'],concat(items('Import_Jobs')?['Title'],'|p='))",
                {}, {"Line_Identity_Error": stop("Line identity does not match the queued PDF.")}),
            "Line_Missing": condition(
                "@not(contains(body('Existing_Line_Keys'),items('Import_Lines')?['key']))", {
                    "Create_Review_Line": post(LINES, {
                        "Title": "@items('Import_Lines')?['key']", "JobKey": f"@{job}?['Title']",
                        "ProjectNumber": f"@{job}?['ProjectNumber']", "ReviewState": "NEEDS_REVIEW",
                        "ItemNumber": "@items('Import_Lines')?['itemNumber']",
                        "ItemDescription": "@items('Import_Lines')?['description']",
                        "PartNumber": "@items('Import_Lines')?['partNumber']",
                        "Qty": "@items('Import_Lines')?['qty']",
                        "UnitPrice": "@items('Import_Lines')?['unitPrice']",
                        "LineTotal": "@items('Import_Lines')?['lineTotal']",
                        "UoM": "@items('Import_Lines')?['uom']",
                        "EvidenceJson": "@items('Import_Lines')?['evidenceJson']",
                    }),
                }, after=("Check_Line_Key",)),
        }, after=("Existing_Line_Keys",)),
        "Mark_Imported": merge(QUEUE, f"@{{{job}?['Id']}}", {
            "JobState": "Imported", "ResultMessage": "Review evidence imported. Not financial approval.",
        }, after=("Import_Lines",)),
    }


def results_definition():
    folder_uri = ("_api/web/GetFolderByServerRelativeUrl("
                  "'@{items('Import_Jobs')?['JobFolder']}')/Files")
    import_actions = {
        "Find_Result_File": sp_http(ERP_SITE, "GET", folder_uri +
            "?$select=Name,Length&$filter=Name eq 'result.json'"),
        "Result_Available": condition("@not(empty(body('Find_Result_File')?['value']))", {
            "Check_Result_Size": condition(
                "@lessOrEquals(int(first(body('Find_Result_File')?['value'])?['Length']),1048576)",
                {}, {"Result_Too_Large": stop("Result exceeds 1 MB limit.")}),
            "Read_Result": sp_operation("GetFileContentByPath", {
                "dataset": ERP_SITE,
                "path": "@replace(concat(items('Import_Jobs')?['JobFolder'],'/result.json'),"
                        "'/sites/HoustonOperationsERP','')",
                "inferContentType": False,
            }, after=("Check_Result_Size",)),
            "Parse_Result": {"type": "ParseJson", "runAfter": {"Read_Result": ["Succeeded"]},
                "inputs": {"content": "@json(base64ToString(body('Read_Result')?['$content']))",
                           "schema": result_schema()}},
            "Check_Job_Identity": condition(
                "@equals(body('Parse_Result')?['jobId'],items('Import_Jobs')?['Title'])", {},
                {"Job_Identity_Error": stop("Result job identity mismatch.")}, after=("Parse_Result",)),
            "Worker_Failed": condition("@equals(body('Parse_Result')?['outcome'],'WORKER_FAILED')", {
                "Record_Worker_Failure": merge(QUEUE, "@{items('Import_Jobs')?['Id']}", {
                    "JobState": "WorkerFailed", "ResultMessage": "@body('Parse_Result')?['message']"}),
                "Append_Worker_Failure": variable("WorkerFailures", "@items('Import_Jobs')?['Title']",
                    "AppendToArrayVariable", after=("Record_Worker_Failure",)),
            }, import_evidence(), after=("Check_Job_Identity",)),
        }, {
            "Check_Worker_Heartbeat": condition(
                "@less(ticks(items('Import_Jobs')?['Modified']),ticks(addHours(utcNow(),-24)))", {
                    "Worker_Overdue": stop("Queued PDF has no result after 24 hours. Check workstation/OneDrive."),
                }),
        }, after=("Find_Result_File",)),
    }
    return definition({
        "Initialize_Worker_Failures": init("WorkerFailures", [], "array"),
        "Read_Result_Cursor": get(CONTROL, "?$filter=Title eq '_ResultsCursor'&$top=2",
                                  after=("Initialize_Worker_Failures",)),
        "Check_Result_Cursor": condition("@lessOrEquals(length(body('Read_Result_Cursor')?['value']),1)",
            {}, {"Duplicate_Result_Cursor": stop("Duplicate Results cursor; repair control identity.")},
            after=("Read_Result_Cursor",)),
        "List_Queued_Jobs": get(QUEUE,
            "?$filter=JobState eq 'Queued' and Id gt "
            "@{int(coalesce(first(body('Read_Result_Cursor')?['value'])?['LastId'],0))}"
            "&$orderby=Id asc&$top=3", after=("Check_Result_Cursor",)),
        "Next_Result_Cursor": compose(
            "@if(less(length(body('List_Queued_Jobs')?['value']),3),0,"
            "int(coalesce(last(body('List_Queued_Jobs')?['value'])?['Id'],0)))",
            after=("List_Queued_Jobs",)),
        "Advance_Result_Cursor": condition("@empty(body('Read_Result_Cursor')?['value'])", {
            "Create_Result_Cursor": post(CONTROL, {
                "Title": "_ResultsCursor", "LastId": "@outputs('Next_Result_Cursor')"}),
        }, {
            "Update_Result_Cursor": merge(CONTROL,
                "@{first(body('Read_Result_Cursor')?['value'])?['Id']}",
                {"LastId": "@outputs('Next_Result_Cursor')"}),
        }, after=("Next_Result_Cursor",)),
        "Import_Jobs": foreach("@body('List_Queued_Jobs')?['value']", import_actions,
                               after=("Advance_Result_Cursor",)),
        "Surface_Worker_Failures": condition("@not(empty(variables('WorkerFailures')))", {
            "Fail_Worker_Run": {"type": "Terminate", "runAfter": {},
                "inputs": {"runStatus": "Failed", "runError": {
                    "code": "WORKER_FAILED",
                    "message": "@concat('See ERP PDF Queue WorkerFailed jobs: ',join(variables('WorkerFailures'),', '))",
                }}},
        }, after=("Import_Jobs",)),
    }, 60)


def build_package(starter, output, kind):
    if kind != "Results":
        raise ValueError("Only the results flow is new; PDF intake must be merged into procurement.")
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the source export.")
    with zipfile.ZipFile(starter) as archive:
        names = archive.namelist()
        definitions = [n for n in names if n.endswith("/definition.json")]
        if len(definitions) != 1:
            raise ValueError("Starter must contain exactly one exported flow.")
        definition_name = definitions[0]
        original_id = definition_name.split("/")[-2]
        old = json.loads(archive.read(definition_name).decode("utf-8-sig"))
        if SP not in old["properties"]["connectionReferences"]:
            raise ValueError("Starter needs a SharePoint connection.")
        api_map = json.loads(archive.read(definition_name.replace("definition.json", "apisMap.json")))
        connection_map = json.loads(archive.read(definition_name.replace("definition.json", "connectionsMap.json")))
        manifest = json.loads(archive.read("manifest.json"))
        flow_id = str(uuid.uuid4())
        flow_resource = copy.deepcopy(manifest["resources"][original_id])
        flow_resource["suggestedCreationType"] = "New"
        flow_resource["details"]["displayName"] = FLOW_NAMES[kind]
        dependencies = [api_map[SP], connection_map[SP]]
        flow_resource["dependsOn"] = dependencies
        manifest["resources"] = {flow_id: flow_resource, **{
            key: manifest["resources"][key] for key in dependencies}}
        manifest["details"]["displayName"] = FLOW_NAMES[kind]
        manifest["details"]["description"] = f"PDF automation {VERSION}. ERP review evidence only."
        flow = copy.deepcopy(old)
        flow["name"] = flow_id
        flow["id"] = f"/providers/Microsoft.Flow/flows/{flow_id}"
        flow["properties"]["displayName"] = FLOW_NAMES[kind]
        flow["properties"]["definition"] = results_definition()
        flow["properties"]["connectionReferences"] = {SP: copy.deepcopy(
            old["properties"]["connectionReferences"][SP])}
        flow["properties"]["connectionReferences"][SP]["source"] = "Embedded"
        flow["properties"]["flowFailureAlertSubscribed"] = True
        content = {
            "manifest.json": manifest,
            "Microsoft.Flow/flows/manifest.json": {
                "packageSchemaVersion": "1.0", "flowAssets": {"assetPaths": [flow_id]}},
            f"Microsoft.Flow/flows/{flow_id}/definition.json": flow,
            f"Microsoft.Flow/flows/{flow_id}/apisMap.json": {SP: api_map[SP]},
            f"Microsoft.Flow/flows/{flow_id}/connectionsMap.json": {SP: connection_map[SP]},
        }
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as out:
            for name, value in content.items():
                out.writestr(name, json.dumps(value, indent=2))


def prefix_module(definition):
    definition = copy.deepcopy(definition)
    names = set()
    variables = set()

    def collect(actions):
        for name, action in actions.items():
            names.add(name)
            if action["type"] == "InitializeVariable":
                variables.update(v["name"] for v in action["inputs"]["variables"])
            collect(action.get("actions", {}))
            collect(action.get("else", {}).get("actions", {}))

    collect(definition["actions"])

    def rewrite(value):
        if isinstance(value, str):
            def replace(match):
                fn, name = match.groups()
                known = variables if fn == "variables" else names
                return f"{fn}('PDF_{name}')" if name in known else match[0]
            return re.sub(r"\b(body|outputs|items|actions|result|variables)\('([^']+)'\)", replace, value)
        if isinstance(value, list):
            return [rewrite(v) for v in value]
        if isinstance(value, dict):
            out = {key: rewrite(v) for key, v in value.items()}
            if value.get("type") in (
                    "InitializeVariable", "SetVariable", "IncrementVariable", "AppendToArrayVariable"):
                specs = out["inputs"].get("variables", [out["inputs"]])
                for spec in specs:
                    spec["name"] = "PDF_" + spec["name"]
            if "runAfter" in value:
                out["runAfter"] = {"PDF_" + key: statuses for key, statuses in value["runAfter"].items()}
            for key in ("actions",):
                if key in value:
                    out[key] = {"PDF_" + name: rewrite(action) for name, action in value[key].items()}
            if "else" in value:
                out["else"]["actions"] = {
                    "PDF_" + name: rewrite(action) for name, action in value["else"]["actions"].items()}
            return out
        return value

    return rewrite(definition)


def merge_definition(original, module):
    definition = copy.deepcopy(original)
    root = definition["actions"]
    if "PDF_Merge_Contract" in root:
        contract = root["PDF_Merge_Contract"]["inputs"]
        if contract.get("version") != 1:
            raise ValueError("Unrecognized existing PDF merge contract.")
        current_triggers = list(definition["triggers"].values())
        if (len(current_triggers) != 1 or
                current_triggers[0].get("recurrence") != {"frequency": "Hour", "interval": 1} or
                current_triggers[0].get("runtimeConfiguration", {}).get("concurrency", {}).get("runs") != 1):
            raise ValueError("Merged trigger was customized; review that change before rebuilding.")
        initializers = {name: action for name, action in root.items()
                        if name in contract["originalInitializers"]}
        original_actions = root["PDF_Tracker_Due"]["actions"]["PDF_Tracker_Import"]["actions"]
        expected_root = set(prefix_module(module)["actions"]) | set(initializers) | {
            "PDF_Merge_Contract", "PDF_Read_Tracker_Day", "PDF_Tracker_Business_Date", "PDF_Tracker_Due",
        }
        if set(root) != expected_root:
            raise ValueError("Merged export has additional root actions; review them before rebuilding.")
        definition["actions"] = {**initializers, **copy.deepcopy(original_actions)}
        for name, dependencies in contract["originalRunAfter"].items():
            if name not in definition["actions"]:
                raise ValueError("Original procurement action is missing from the merged export.")
            if dependencies is None:
                definition["actions"][name].pop("runAfter", None)
            else:
                definition["actions"][name]["runAfter"] = dependencies
        definition["triggers"] = contract["originalTriggers"]
        root = definition["actions"]
    if any(name.startswith("PDF_") for name in root):
        raise ValueError("Existing procurement flow uses reserved PDF_ action names.")
    triggers = definition["triggers"]
    if len(triggers) != 1:
        raise ValueError("Procurement must have exactly one daily Recurrence trigger.")
    trigger = next(iter(triggers.values()))
    recurrence = trigger.get("recurrence", {})
    hours = recurrence.get("schedule", {}).get("hours", [])
    minutes = recurrence.get("schedule", {}).get("minutes", [])
    if (trigger.get("type") != "Recurrence" or recurrence.get("frequency") != "Day" or
            recurrence.get("interval") != 1 or len(hours) != 1 or minutes != [0] or
            recurrence.get("timeZone") != "Central Standard Time"):
        raise ValueError("Expected the verified daily, whole-hour Central procurement schedule; "
                         "a different schedule requires an explicit merge.")
    hour = int(hours[0])
    if not 0 <= hour < 24:
        raise ValueError("Invalid procurement schedule hour.")
    initializers = {name: copy.deepcopy(action) for name, action in root.items()
                    if action["type"] == "InitializeVariable"}
    tracker = {name: copy.deepcopy(action) for name, action in root.items() if name not in initializers}
    for action in tracker.values():
        if "runAfter" in action:
            action["runAfter"] = {key: statuses for key, statuses in action["runAfter"].items()
                                  if key not in initializers}
    module_actions = prefix_module(module)["actions"]
    original_vars = {v["name"] for action in initializers.values() for v in action["inputs"]["variables"]}
    if any(name.startswith("PDF_") for name in original_vars):
        raise ValueError("Existing procurement flow uses reserved PDF_ variable names.")
    contract = {
        "version": 1, "originalTriggers": copy.deepcopy(triggers),
        "originalInitializers": list(initializers),
        "originalRunAfter": {name: action.get("runAfter") for name, action in root.items()},
    }
    today = "outputs('PDF_Tracker_Business_Date')"
    completed = {
        "runAfter": {name: ["Succeeded", "Skipped"] for name in tracker},
        "type": "If",
        "expression": "@empty(body('PDF_Read_Tracker_Day')?['value'])",
        "actions": {"PDF_Create_Tracker_Day": post(CONTROL, {
            "Title": "_TrackerSchedule", "SourceModified": "@" + today})},
        "else": {"actions": {"PDF_Update_Tracker_Day": merge(CONTROL,
            "@{first(body('PDF_Read_Tracker_Day')?['value'])?['Id']}",
            {"SourceModified": "@" + today})}},
    }
    definition["actions"] = {
        **initializers, **module_actions,
        "PDF_Merge_Contract": compose(contract),
        "PDF_Read_Tracker_Day": get(CONTROL, "?$filter=Title eq '_TrackerSchedule'&$top=2",
                                  after=("PDF_Check_Schema_Errors",)),
        "PDF_Tracker_Business_Date": compose(
            "@formatDateTime(convertFromUtc(utcNow(),'Central Standard Time'),'yyyy-MM-dd')",
            after=("PDF_Read_Tracker_Day",)),
        "PDF_Tracker_Due": condition(
            f"@and(greaterOrEquals(int(formatDateTime(convertFromUtc(utcNow(),"
            f"'Central Standard Time'),'HH')),{hour}),"
            f"not(equals(first(body('PDF_Read_Tracker_Day')?['value'])?['SourceModified'],{today})))",
            {
                "PDF_Tracker_Import": {"type": "Scope", "runAfter": {}, "actions": tracker},
                "PDF_Stamp_Tracker_Day": dict(completed, runAfter={"PDF_Tracker_Import": ["Succeeded"]}),
            }, after=("PDF_Tracker_Business_Date", *initializers)),
    }
    definition["actions"]["PDF_Scan_Cutoff"]["runAfter"]["PDF_Tracker_Due"] = ["Succeeded"]
    definition["triggers"] = {
        next(iter(triggers)): {
            "type": "Recurrence", "recurrence": {"frequency": "Hour", "interval": 1},
            "runtimeConfiguration": {"concurrency": {"runs": 1}},
        },
    }
    return definition


def build_merged_package(starter, output, module):
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must not replace the source export.")
    with zipfile.ZipFile(starter) as archive:
        definitions = [name for name in archive.namelist() if name.endswith("/definition.json")]
        if len(definitions) != 1:
            raise ValueError("Export must contain exactly one procurement flow.")
        name = definitions[0]
        flow = json.loads(archive.read(name).decode("utf-8-sig"))
        props = flow["properties"]
        if props.get("displayName") != "ERP Procurement Import":
            raise ValueError("Select the current exported ERP Procurement Import, not another ERP flow.")
        if not {"shared_sharepointonline", "shared_excelonlinebusiness"} <= set(props["connectionReferences"]):
            raise ValueError("Procurement export must retain its SharePoint and Excel connections.")
        props["definition"] = merge_definition(props["definition"], module)
        for reference in props["connectionReferences"].values():
            reference["source"] = "Embedded"
        props["flowFailureAlertSubscribed"] = True
        manifest = json.loads(archive.read("manifest.json"))
        identity = name.split("/")[-2]
        manifest["resources"][identity]["suggestedCreationType"] = "Update"
        manifest["details"]["displayName"] = "ERP Procurement Import - PDF automation"
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as target:
            for entry in archive.infolist():
                content = archive.read(entry.filename)
                if entry.filename == name:
                    content = json.dumps(flow, indent=2).encode()
                elif entry.filename == "manifest.json":
                    content = json.dumps(manifest, indent=2).encode()
                target.writestr(entry, content)
    return flow


def main():
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
    flow = build_merged_package(starter, ROOT / "packages/releases" / f"ERP_Procurement_PDF_v{VERSION}.zip", intake_definition())
    (ROOT / "flows/Flow_PDF_Procurement.definition.json").write_text(json.dumps(flow, indent=2) + "\n")
    (ROOT / "flows/Flow_PDF_Results.definition.json").write_text(json.dumps(results_definition(), indent=2) + "\n")
    build_package(starter, ROOT / "packages/releases" / f"ERP_PDF_Results_v{VERSION}.zip", "Results")
    (ROOT / "powershell" / "ERP PDF Automation.ps1").write_text(installer(), encoding="utf-8-sig")
    print(f"Generated PDF automation v{VERSION}: procurement UPDATE, results NEW, Windows installer.")


def installer():
    values = {
        "__INTAKE__": json.dumps(intake_definition(), indent=2),
        "__RESULTS__": json.dumps(results_definition(), indent=2),
        "__READER__": (ROOT / "review_po_pdfs.py").read_text().rstrip(),
        "__WORKER__": (ROOT / "po_automation_worker.py").read_text().rstrip(),
        "__CONTENT__": (ROOT / "document_content.py").read_text().rstrip(),
        "__MERGER__": "\n".join([
            "import copy, json, re, sys, zipfile",
            inspect.getsource(prefix_module), inspect.getsource(merge_definition),
            inspect.getsource(build_merged_package),
            inspect.getsource(uri), inspect.getsource(get), inspect.getsource(post), inspect.getsource(merge),
            inspect.getsource(compose), inspect.getsource(condition),
            inspect.getsource(sp_http),
            "def run_after(*names): return {name: ['Succeeded'] for name in names}",
            f"ERP_SITE={ERP_SITE!r}\nCONTROL={CONTROL!r}\nSP_API={SP_API!r}\nAUTH={AUTH!r}",
            f"JSON_HEADERS={JSON_HEADERS!r}\nMERGE_HEADERS={MERGE_HEADERS!r}",
            "from pathlib import Path",
            "build_merged_package(sys.argv[1], sys.argv[2], json.loads(Path(sys.argv[3]).read_text()))",
        ]),
        "__VERSION__": VERSION,
    }
    result = PS_TEMPLATE
    for key, value in values.items():
        if any(line.startswith("'@") for line in value.splitlines()):
            raise ValueError(f"{key} would terminate a PowerShell here-string.")
        result = result.replace(key, value)
    return result


PS_TEMPLATE = r'''param(
    [string]$StarterPackage,
    [string]$OutputDirectory = $PSScriptRoot,
    [string]$StagingPath = "C:\Users\TreyAnderson\Nessco Group\Houston Operations ERP - ERP Staging",
    [string]$PythonPath,
    [switch]$BuildOnly
)
$ErrorActionPreference = "Stop"
$version = "__VERSION__"
$intakeJson = @'
__INTAKE__
'@
$resultsJson = @'
__RESULTS__
'@
$readerSource = @'
__READER__
'@
$workerSource = @'
__WORKER__
'@
$contentSource = @'
__CONTENT__
'@
$mergerSource = @'
__MERGER__
'@

if ([string]::IsNullOrWhiteSpace($StarterPackage)) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select the latest exported ERP Procurement Import ZIP"
    $dialog.Filter = "Power Automate package (*.zip)|*.zip"
    if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
        throw "No starter package selected. Installation cancelled."
    }
    $StarterPackage = $dialog.FileName
}
$StarterPackage = (Resolve-Path -LiteralPath $StarterPackage).Path
if (-not (Test-Path -LiteralPath $OutputDirectory -PathType Container)) {
    throw "Output directory must already exist: $OutputDirectory"
}
$OutputDirectory = (Resolve-Path -LiteralPath $OutputDirectory).Path
$taskName = "Nessco ERP PDF Worker"
$taskDescription = "Managed by Nessco ERP PDF Automation installer"

if (-not $BuildOnly) {
    if ($env:OS -ne "Windows_NT") { throw "Task installation requires Windows. Use -BuildOnly elsewhere." }
    $installRoot = Join-Path $env:LOCALAPPDATA "NesscoERP\po-automation"
    if ([string]::IsNullOrWhiteSpace($PythonPath)) {
        $PythonPath = Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
    }
    if (-not (Test-Path -LiteralPath $StagingPath -PathType Container)) {
        throw "The confirmed ERP Staging sync folder was not found."
    }
    $StagingPath = (Resolve-Path -LiteralPath $StagingPath).Path
    if ((Split-Path -Leaf $StagingPath) -ne "Houston Operations ERP - ERP Staging") {
        throw "StagingPath must be the confirmed ERP Staging library root."
    }
    if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) {
        throw "The installed ERP Python environment was not found: $PythonPath"
    }
    & $PythonPath -c "import pymupdf; print('PyMuPDF ready')"
    if ($LASTEXITCODE -ne 0) { throw "The ERP Python environment cannot import PyMuPDF." }
    $tesseract = Join-Path $env:LOCALAPPDATA "Programs\Tesseract-OCR\tesseract.exe"
    if (-not (Test-Path -LiteralPath $tesseract -PathType Leaf)) {
        throw "The verified local Tesseract installation was not found."
    }
    $languages = & $tesseract --list-langs 2>&1
    if ($LASTEXITCODE -ne 0 -or -not ($languages -contains "eng")) {
        throw "Tesseract English language data is unavailable."
    }
    $oldTask = Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
    if ($oldTask -and $oldTask.Description -ne $taskDescription) {
        throw "A different scheduled task already uses $taskName; it will not be replaced."
    }
    if ($oldTask -and $oldTask.State -eq "Running") {
        throw "The existing PDF worker is running. Wait for it to finish before upgrading."
    }
}
elseif ([string]::IsNullOrWhiteSpace($PythonPath)) {
    $PythonPath = (Get-Command python3 -ErrorAction Stop).Source
}

Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [System.IO.Compression.ZipFile]::OpenRead($StarterPackage)
try {
    $entries = @($archive.Entries | Where-Object { $_.FullName.EndsWith("/definition.json") })
    if ($entries.Count -ne 1) { throw "Starter must contain exactly one flow definition." }
    $definitionName = $entries[0].FullName
    $originalId = $definitionName.Split("/")[-2]
    function Read-ZipJson([string]$Name) {
        $entry = $archive.GetEntry($Name)
        if (-not $entry) { throw "Starter is missing $Name" }
        $stream = New-Object System.IO.StreamReader($entry.Open())
        try { return ($stream.ReadToEnd() | ConvertFrom-Json) } finally { $stream.Dispose() }
    }
    $starter = Read-ZipJson $definitionName
    $manifest = Read-ZipJson "manifest.json"
    $apiMap = Read-ZipJson ($definitionName.Replace("definition.json", "apisMap.json"))
    $connectionMap = Read-ZipJson ($definitionName.Replace("definition.json", "connectionsMap.json"))
    $sp = "shared_sharepointonline"
    if (-not $starter.properties.connectionReferences.$sp -or -not $apiMap.$sp -or -not $connectionMap.$sp) {
        throw "Starter must contain a SharePoint connection."
    }
    $manifestTemplate = $manifest | ConvertTo-Json -Depth 100
    $starterTemplate = $starter | ConvertTo-Json -Depth 100
    $mergeOutput = Join-Path $OutputDirectory ("ERP_Procurement_PDF_v" + $version + ".zip")
    if ($mergeOutput -eq $StarterPackage) { throw "Output must not replace the original export." }
    $mergeTemp = Join-Path ([System.IO.Path]::GetTempPath()) ("Nessco-PO-Merge-" + [guid]::NewGuid().ToString("N"))
    $null = New-Item -ItemType Directory -Path $mergeTemp
    $mergerPath = Join-Path $mergeTemp "merge_export.py"
    $modulePath = Join-Path $mergeTemp "pdf_module.json"
    $pendingMerge = $mergeOutput + ".pending"
    try {
        $utf8 = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($mergerPath, $mergerSource, $utf8)
        [System.IO.File]::WriteAllText($modulePath, $intakeJson, $utf8)
        & $PythonPath $mergerPath $StarterPackage $pendingMerge $modulePath
        if ($LASTEXITCODE -ne 0) { throw "Procurement merge rejected; existing flow was not changed." }
        Move-Item -LiteralPath $pendingMerge -Destination $mergeOutput -Force
        Write-Host ("Built procurement UPDATE: " + $mergeOutput) -ForegroundColor Green
    }
    finally {
        foreach ($temporary in @($mergerPath, $modulePath, $pendingMerge)) {
            if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary -ErrorAction Stop }
        }
        Remove-Item -LiteralPath $mergeTemp -ErrorAction Stop
    }
    foreach ($kind in @("Results")) {
        $flowId = [guid]::NewGuid().ToString()
        $displayName = "ERP PDF " + $kind
        $manifest = $manifestTemplate | ConvertFrom-Json
        $flow = $starterTemplate | ConvertFrom-Json
        $resource = $manifest.resources.PSObject.Properties[$originalId].Value
        if (-not $resource) { throw "Starter flow resource is missing from its manifest." }
        $resource.suggestedCreationType = "New"
        $resource.details.displayName = $displayName
        $resource.dependsOn = @($apiMap.$sp, $connectionMap.$sp)
        $resources = [ordered]@{}
        $resources[$flowId] = $resource
        foreach ($dependency in @($apiMap.$sp, $connectionMap.$sp)) {
            $resources[$dependency] = $manifest.resources.PSObject.Properties[$dependency].Value
            if (-not $resources[$dependency]) { throw "Starter SharePoint resource is missing." }
        }
        $manifest.resources = [pscustomobject]$resources
        $manifest.details.displayName = $displayName
        $manifest.details.description = "PDF automation $version. ERP review evidence only."
        $flow.name = $flowId
        $flow.id = "/providers/Microsoft.Flow/flows/" + $flowId
        $flow.properties.displayName = $displayName
        if ($kind -eq "Intake") { $flow.properties.definition = $intakeJson | ConvertFrom-Json }
        else { $flow.properties.definition = $resultsJson | ConvertFrom-Json }
        $reference = $flow.properties.connectionReferences.$sp
        $reference.source = "Embedded"
        $flow.properties.connectionReferences = [pscustomobject]@{ shared_sharepointonline = $reference }
        $flow.properties.flowFailureAlertSubscribed = $true
        $base = "Microsoft.Flow/flows/" + $flowId + "/"
        $files = [ordered]@{
            "manifest.json" = $manifest
            "Microsoft.Flow/flows/manifest.json" = @{
                packageSchemaVersion = "1.0"; flowAssets = @{ assetPaths = @($flowId) }
            }
        }
        $files[$base + "definition.json"] = $flow
        $files[$base + "apisMap.json"] = @{ shared_sharepointonline = $apiMap.$sp }
        $files[$base + "connectionsMap.json"] = @{ shared_sharepointonline = $connectionMap.$sp }
        $outputPath = Join-Path $OutputDirectory ("ERP_PDF_" + $kind + "_v" + $version + ".zip")
        if ($outputPath -eq $StarterPackage) { throw "Output must not replace the starter." }
        $pendingPath = $outputPath + ".pending"
        $stream = [System.IO.File]::Open($pendingPath, [System.IO.FileMode]::Create)
        $zip = New-Object System.IO.Compression.ZipArchive($stream, [System.IO.Compression.ZipArchiveMode]::Create)
        try {
            foreach ($file in $files.GetEnumerator()) {
                $entry = $zip.CreateEntry($file.Key)
                $writer = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding($false)))
                try { $writer.Write(($file.Value | ConvertTo-Json -Depth 100)) } finally { $writer.Dispose() }
            }
        }
        finally { $zip.Dispose(); $stream.Dispose() }
        Move-Item -LiteralPath $pendingPath -Destination $outputPath -Force
        Write-Host ("Built: " + $outputPath) -ForegroundColor Green
    }
}
finally { $archive.Dispose() }

if (-not $BuildOnly) {
    $null = New-Item -ItemType Directory -Path $installRoot -Force
    $utf8 = New-Object System.Text.UTF8Encoding($false)
    [System.IO.File]::WriteAllText((Join-Path $installRoot "review_po_pdfs.py"), $readerSource, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $installRoot "po_automation_worker.py"), $workerSource, $utf8)
    [System.IO.File]::WriteAllText((Join-Path $installRoot "document_content.py"), $contentSource, $utf8)
    function Ps-Literal([string]$Value) { return "'" + $Value.Replace("'", "''") + "'" }
    $workerPath = Join-Path $installRoot "po_automation_worker.py"
    $statePath = Join-Path $installRoot "state"
    $logPath = Join-Path $installRoot "worker.log"
    $runner = @(
        '$ErrorActionPreference = "Continue"'
        ('$log = ' + (Ps-Literal $logPath))
        'if ((Test-Path -LiteralPath $log) -and (Get-Item -LiteralPath $log).Length -gt 5MB) { Move-Item -LiteralPath $log -Destination ($log + ".previous") -Force -ErrorAction Stop }'
        ('& ' + (Ps-Literal $PythonPath) + ' ' + (Ps-Literal $workerPath) + ' --staging ' + (Ps-Literal $StagingPath) + ' --state ' + (Ps-Literal $statePath) + ' *>> $log')
        'exit $LASTEXITCODE'
    ) -join "`r`n"
    $runnerPath = Join-Path $installRoot "run-worker.ps1"
    [System.IO.File]::WriteAllText($runnerPath, $runner, (New-Object System.Text.UTF8Encoding($true)))
    $action = New-ScheduledTaskAction -Execute (Join-Path $env:SystemRoot "System32\WindowsPowerShell\v1.0\powershell.exe") -Argument (
        '-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $runnerPath + '"')
    $trigger = New-ScheduledTaskTrigger -Once -At ((Get-Date).AddMinutes(2)) -RepetitionInterval (New-TimeSpan -Minutes 15)
    $principal = New-ScheduledTaskPrincipal -UserId ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
    $null = Register-ScheduledTask -TaskName $taskName -Description $taskDescription -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force
    $registered = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
    if ($registered.State -eq "Disabled") { throw "Registered task is disabled." }
    Write-Host "Scheduled workstation worker installed: every 15 minutes, while this user is logged in." -ForegroundColor Green
    Write-Host ("Local diagnostics: " + $logPath)
}
Write-Host ""
Write-Host "Import ERP_Procurement_PDF as UPDATE on your existing ERP Procurement Import."
Write-Host "Keep its existing SharePoint and Excel connections. Retain your original export as backup."
Write-Host "Import ERP_PDF_Results as CREATE AS NEW only for the first installation."
Write-Host "If ERP PDF Results already exists, choose UPDATE on that flow; do not create a duplicate."
Write-Host "Keep its existing SharePoint connection. Already imported this version? No reimport is needed."
Write-Host "Run the updated procurement flow first: it provisions four review/control lists and job folders."
Write-Host "The procurement flow checks PDFs hourly; its tracker branch runs once daily after its original scheduled hour."
Write-Host "Enable ERP PDF Results (hourly). The workstation worker runs every 15 minutes."
Write-Host "Keep this workstation awake, signed in, and OneDrive running."
Write-Host "Check live flow run history and ERP PDF Queue/Reviews before considering deployment accepted."
'''


if __name__ == "__main__":
    main()
