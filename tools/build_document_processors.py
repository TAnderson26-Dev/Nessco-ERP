"""Build durable handoffs, sampled content processors and PO evidence routing."""

import argparse
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile

import build_paired_intake as paired
import build_po_automation as pdf
from build_procurement_import_flow import (
    ERP_SITE, compose, condition, field, foreach, query, select, sp_http,
)

ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.2.0"
# Dispatch-only revision; the intake/setup/results packages stay at VERSION.
DISPATCHER_VERSION = "1.2.2"
TRACKER_VERSION = "1.2.1"
WORKER_VERSION = "1.2.1"
RECONCILIATION_VERSION = "1.2.2"
RECON_CONTROL = "ERP Reconciliation Control"
AUTO_LIBRARY = "AUTO"
# Families with a business content route are selected before metadata-only rows.
BUSINESS_FAMILIES = ("PURCHASE_ORDER", "PURCHASE_REQUISITION", "INVOICE")
PRIORITY_BATCH = 3
GENERAL_BATCH = 4
QUEUE = "ERP Processing Queue"
REGISTER = "ERP Document Register"
CONTENT_PROTOCOL = "ERP-DOCUMENT-CONTENT-1"
DEMAND = "ERP Material Demand Lines"
REQUISITIONS = "ERP Requisitions"
INVOICES = "ERP Invoices"
PREFIX = "_api/web/lists/getbytitle"
FIELDS = [
    ("Status", "text"), ("DocumentFamily", "text"), ("SourceRecordKey", "text"),
    ("ProjectNumber", "text"), ("SourceLibraryId", "text"), ("SourceLibraryRoot", "text"),
    ("SourceItemId", "text"), ("SourceUniqueId", "text"), ("SourceModified", "text"),
    ("SourceVersion", "text"), ("SourceName", "text"), ("SourcePath", "note"),
    ("SourceDocumentURL", "note"), ("RunOwner", "text"), ("LastError", "note"),
    ("LegacyJobKey", "text"), ("ProcessorVersion", "text"),
    ("LastCheckedAt", "datetime"),
    ("StagedSourcePath", "note"),
]


def uri(title, suffix=""):
    return f"{PREFIX}('{title}')/items{suffix}"


def get(title, suffix="", after=()):
    return sp_http(ERP_SITE, "GET", uri(title, suffix), after=after)


def guard(expression, code, after=()):
    return paired.guard(expression, code, after)


def merge(title, identity, body, etag, after=()):
    action = sp_http(ERP_SITE, "POST", uri(title, f"({identity})"), body=body, after=after,
                     headers={"Accept": "application/json;odata=nometadata",
                              "Content-Type": "application/json;odata=nometadata",
                              "X-HTTP-Method": "MERGE", "IF-MATCH": etag})
    action["inputs"]["retryPolicy"] = {"type": "none"}
    return action


def find_unique(title, key, select="Id,Title", after=()):
    return get(title, "?$select=" + select + "&$filter=Title eq '@{" +
               key + "}'&$top=2", after)


def create_claim(title, key, payload, prefix):
    find, count, create, read, resolved, identity = [
        prefix + suffix for suffix in ("_Find", "_Count", "_Create", "_Read", "_Resolved", "_Identity")]
    post = sp_http(ERP_SITE, "POST", uri(title), body=payload)
    post["inputs"]["retryPolicy"] = {"type": "none"}
    bindings = (
        ("Title", "SourceRecordKey", "ProjectNumber", "DocumentFamily", "SourceLibraryId",
         "SourceLibraryRoot", "SourceItemId", "SourceUniqueId", "SourceModified",
         "SourceVersion", "SourceName", "SourcePath", "SourceDocumentURL")
        if title == QUEUE else
        ("Title", "ExternalKey", "SourceDocumentKey", "ProjectNumber", "DocumentFamily",
         "SourceUniqueId", "SourceVersion", "SourceRowKey", "SourcePath", "SourceModified")
        if title == REGISTER else tuple(name for name, value in payload.items()
                                       if not isinstance(value, dict) and name != "LastSourceSync")
    )
    select = "Id," + ",".join(bindings)
    actions = {
        find: find_unique(title, key, select),
        count: guard("@lessOrEquals(length(body('" + find + "')?['value']),1)",
                     prefix + "_DUPLICATE", (find,)),
        create: condition("@empty(body('" + find + "')?['value'])", {
            prefix + "_Post": post,
        }, after=(count,)),
        read: find_unique(title, key, select, (create,)),
        resolved: guard("@equals(length(body('" + read + "')?['value']),1)",
                        prefix + "_NOT_RESOLVED", (read,)),
    }
    actions[read]["runAfter"] = {create: ["Succeeded", "Failed", "TimedOut"]}
    checks = []
    for binding in bindings:
        value = payload[binding]
        expected = (value[1:] if value.startswith("@") else "'" + value.replace("'", "''") + "'"
                    ) if isinstance(value, str) else json.dumps(value)
        actual = "first(body('" + read + "')?['value'])?['" + binding + "']"
        if title == REGISTER and binding == "SourceModified":
            actual, expected = "ticks(" + actual + ")", "ticks(" + expected + ")"
        elif title == DEMAND and isinstance(value, str) and binding not in ("ProjectId", "RequisitionId", "QtyRequested"):
            actual, expected = "coalesce(" + actual + ",'')", "coalesce(" + expected + ",'')"
        checks.append("equals(" + actual + "," + expected + ")")
    actions[identity] = guard(
        "@and(" + ",".join(checks) + ")",
        prefix + "_COLLISION", (resolved,))
    return actions


def enqueue(values):
    payload = {name: "@" + expression for name, expression in values.items()}
    payload.update(Status="PENDING", ProcessorVersion=VERSION, RunOwner="",
                   LastCheckedAt="1900-01-01T00:00:00Z",
                   LastError="Awaiting processor; intake receipt is not business processing completion.")
    return create_claim(QUEUE, values["Title"], payload, "Processing_Request")


def make_existing_project_read_only(definition):
    actions = dict(paired.walk(definition["actions"]))
    upsert = actions.get("Project_Maintenance_Upsert")
    if not isinstance(upsert, dict):
        raise ValueError("Saved intake is missing Project_Maintenance_Upsert")

    branches = (
        (upsert.get("else", {}).get("actions", {}), "Update_ERP_Project_Index",
         "Set_ERP_Project_ID_Existing"),
        (upsert.get("actions", {}).get("Validate_ERP_Project_After_Create", {})
         .get("actions", {}), "Update_ERP_Project_After_Create_Claim",
         "Set_ERP_Project_ID_After_Create_Claim"),
    )
    for branch, update_name, identity_name in branches:
        update = branch.pop(update_name, None)
        identity = branch.get(identity_name)
        if not isinstance(identity, dict):
            raise ValueError("Saved intake is missing " + identity_name)
        if update is not None and update.get("inputs", {}).get("host", {}).get("operationId") != "PatchItem":
            raise ValueError("Expected " + update_name + " to be a SharePoint PatchItem action")
        identity["runAfter"] = {}


def patch_handoff(definition, live):
    definition = copy.deepcopy(definition)
    definition["contentVersion"] = VERSION + ".0"
    if live:
        container = definition["actions"]["TRY_Intake_Orchestration"]["actions"]
        make_existing_project_read_only(definition)
        values = {
            "Title": "outputs('Source_Event_Key')", "SourceRecordKey": "outputs('Source_Record_Key')",
            "ProjectNumber": "variables('Project Number Candidate')",
            "DocumentFamily": "variables('Document Family')",
            "SourceItemId": "outputs('Source_Item_ID')", "SourceUniqueId": "outputs('Source_File_GUID')",
            "SourceModified": "outputs('Source_Modified')", "SourceVersion": "outputs('Source_Version')",
            "SourceName": "outputs('Source_File_Name')", "SourcePath": "outputs('Source_Path')",
            "SourceDocumentURL": "outputs('Source_Link')",
        }
        after = "Ensure_Invoice_Register"
        next_action = "PROCESS_Eligible_Source"
        expression = ("@and(not(empty(outputs('Source_Record_Key'))),"
                      "not(empty(variables('Project Number Candidate'))),"
                      "not(empty(outputs('Source_File_GUID'))),"
                      "not(empty(variables('Document Family'))))")
    else:
        actions = dict(paired.walk(definition["actions"]))
        container = actions["For_each_Repair_Pilot_Record"]["actions"]
        values = {name: "items('For_each_Repair_Pilot_Record')?['" + key + "']"
                  for name, key in {
                      "Title": "sourceEventKey", "SourceRecordKey": "sourceRecordKey",
                      "ProjectNumber": "projectNumber", "DocumentFamily": "documentFamily",
                      "SourceItemId": "sourceItemId", "SourceModified": "sourceModified",
                      "SourceVersion": "sourceVersion", "SourceName": "fileName", "SourcePath": "sourcePath",
                  }.items()}
        values.update(SourceUniqueId="outputs('Pilot_Source_File_GUID')",
                      SourceDocumentURL="outputs('Pilot_Source_Document_URL')")
        after, next_action, expression = "Ensure_Invoice_Register", "Count_Pilot_Record_Processed", "@equals(1,1)"
    values.update(SourceLibraryId="outputs('Source_Contract')?['id']",
                  SourceLibraryRoot="outputs('Source_Contract')?['root']")
    if "Enqueue_Document_Processing" in container:
        if (container["Enqueue_Document_Processing"].get("runAfter") != {after: ["Succeeded"]} or
                container[next_action].get("runAfter") != {"Enqueue_Document_Processing": ["Succeeded"]}):
            raise ValueError("Existing handoff wiring differs; inspect the saved export before rebuilding")
    container["Enqueue_Document_Processing"] = condition(expression, enqueue(values), after=(after,))
    container[next_action]["runAfter"] = {"Enqueue_Document_Processing": ["Succeeded"]}
    return definition


def setup_definition():
    fields = []
    for name, kind in FIELDS:
        spec = field(name, name, kind, indexed=name in ("Status", "LastCheckedAt"))
        spec["expectedType"] = {"note": "Note", "text": "Text", "datetime": "DateTime"}[kind]
        fields.append(spec)
    queue_base = f"{PREFIX}('{QUEUE}')"
    doc_base = f"{PREFIX}('{REGISTER}')"
    actions = {
        "Find_Processing_List": sp_http(ERP_SITE, "GET",
            "_api/web/lists?$select=Title&$filter=Title eq '" + QUEUE + "'"),
        "Create_Processing_List": condition("@empty(body('Find_Processing_List')?['value'])", {
            "Create_Processing_List_Request": sp_http(ERP_SITE, "POST", "_api/web/lists", body={
                "Title": QUEUE, "BaseTemplate": 100,
                "Description": "Durable processor requests; intake success is not processor completion.",
            }),
        }, after=("Find_Processing_List",)),
        "Read_Queue_Title": sp_http(ERP_SITE, "GET", queue_base + "/fields/getbyinternalnameortitle('Title')",
                                   after=("Create_Processing_List",)),
        "Ensure_Queue_Title": condition(
            "@not(and(equals(body('Read_Queue_Title')?['EnforceUniqueValues'],true),"
            "equals(body('Read_Queue_Title')?['Indexed'],true),"
            "equals(body('Read_Queue_Title')?['Required'],true)))", {
                "Configure_Queue_Title": sp_http(ERP_SITE, "POST",
                    queue_base + "/fields/getbyinternalnameortitle('Title')",
                    body={"Indexed": True, "EnforceUniqueValues": True, "Required": True},
                    headers=pdf.MERGE_HEADERS),
            }, after=("Read_Queue_Title",)),
        "Verify_Queue_Title": sp_http(ERP_SITE, "GET", queue_base + "/fields/getbyinternalnameortitle('Title')",
                                     after=("Ensure_Queue_Title",)),
        "Validate_Queue_Title": guard(
            "@and(equals(body('Verify_Queue_Title')?['TypeAsString'],'Text'),"
            "equals(body('Verify_Queue_Title')?['Required'],true),"
            "equals(body('Verify_Queue_Title')?['ReadOnlyField'],false),"
            "equals(body('Verify_Queue_Title')?['Indexed'],true),"
            "equals(body('Verify_Queue_Title')?['EnforceUniqueValues'],true))",
            "QUEUE_TITLE_SCHEMA_MISMATCH", ("Verify_Queue_Title",)),
        "Ensure_Processing_Fields": foreach(fields, {
            "Find_Processing_Field": sp_http(ERP_SITE, "GET", queue_base +
                "/fields?$select=InternalName&$filter=InternalName eq "
                "'@{items('Ensure_Processing_Fields')?['name']}'&$top=2"),
            "Create_Missing_Processing_Field": condition("@empty(body('Find_Processing_Field')?['value'])", {
                "Create_Processing_Field": sp_http(ERP_SITE, "POST", queue_base + "/fields/CreateFieldAsXml",
                    body="@string(items('Ensure_Processing_Fields')?['body'])"),
            }, after=("Find_Processing_Field",)),
            "Read_Processing_Field": sp_http(ERP_SITE, "GET", queue_base +
                "/fields/getbyinternalnameortitle('@{items('Ensure_Processing_Fields')?['name']}')",
                after=("Create_Missing_Processing_Field",)),
            "Validate_Processing_Field": guard(
                "@and(equals(body('Read_Processing_Field')?['InternalName'],"
                "items('Ensure_Processing_Fields')?['name']),"
                "equals(body('Read_Processing_Field')?['TypeAsString'],"
                "items('Ensure_Processing_Fields')?['expectedType']),"
                "equals(body('Read_Processing_Field')?['Required'],false),"
                "equals(body('Read_Processing_Field')?['ReadOnlyField'],false),"
                "or(not(contains(createArray('Status','LastCheckedAt'),"
                "items('Ensure_Processing_Fields')?['name'])),"
                "equals(body('Read_Processing_Field')?['Indexed'],true)))",
                "PROCESSOR_FIELD_SCHEMA_MISMATCH", ("Read_Processing_Field",)),
        }, after=("Validate_Queue_Title",)),
        "Read_Document_Title": sp_http(ERP_SITE, "GET", doc_base + "/fields/getbyinternalnameortitle('Title')",
                                      after=("Ensure_Processing_Fields",)),
        "Validate_Document_Title": guard(
            "@and(equals(body('Read_Document_Title')?['TypeAsString'],'Text'),"
            "equals(body('Read_Document_Title')?['Required'],true),"
            "equals(body('Read_Document_Title')?['ReadOnlyField'],false),"
            "equals(body('Read_Document_Title')?['EnforceUniqueValues'],true),"
            "equals(body('Read_Document_Title')?['Indexed'],true))",
            "DOCUMENT_REGISTER_TITLE_NOT_UNIQUE", ("Read_Document_Title",)),
        "Find_Document_Link": sp_http(ERP_SITE, "GET", doc_base +
            "/fields?$select=InternalName&$filter=InternalName eq 'SourceDocumentURL'&$top=2",
            after=("Validate_Document_Title",)),
        "Ensure_Document_Link": condition("@empty(body('Find_Document_Link')?['value'])", {
            "Create_Document_Link": sp_http(ERP_SITE, "POST", doc_base + "/fields/CreateFieldAsXml", body={
                "parameters": {"SchemaXml": '<Field Type="URL" Name="SourceDocumentURL" '
                               'StaticName="SourceDocumentURL" DisplayName="Source document" Format="Hyperlink" />',
                               "Options": 24},
            }),
        }, after=("Find_Document_Link",)),
        "Read_Document_Link": sp_http(ERP_SITE, "GET",
            doc_base + "/fields/getbyinternalnameortitle('SourceDocumentURL')", after=("Ensure_Document_Link",)),
        "Validate_Document_Link": guard(
            "@and(equals(body('Read_Document_Link')?['TypeAsString'],'URL'),"
            "equals(body('Read_Document_Link')?['Required'],false),"
            "equals(body('Read_Document_Link')?['ReadOnlyField'],false))",
            "DOCUMENT_LINK_SCHEMA_MISMATCH", ("Read_Document_Link",)),
        "Processor_Setup_Complete": compose({
            "version": VERSION, "queue": QUEUE,
            "message": "ERP schema ready for sampled PR/invoice processing, queued tracker imports and PO evidence. "
                       "No source changes or financial approvals.",
        }, after=("Ensure_Jobs_Folder",)),
    }
    register_contract = next(spec for spec in json.loads(
        (ROOT / "schema/ERP_Portal_Schema.json").read_text())["lists"] if spec["title"] == REGISTER)
    written = {"ExternalKey", "SourceDocumentKey", "ProjectNumber", "DocumentFamily",
               "SourceSystem", "SourceUniqueId", "SourceVersion", "SourceRowKey", "SourcePath",
               "SourceModified", "LastIngestedAt", "LastWrittenRun", "IsActive",
               "RecordStatus", "ValidationState"}
    actions["Validate_Register_Fields"] = foreach(
        [{"name": spec["name"], "type": spec["expectedType"]} for spec in register_contract["fields"]
         if spec["name"] in written], {
            "Read_Register_Field": sp_http(ERP_SITE, "GET", doc_base +
                "/fields/getbyinternalnameortitle('@{items('Validate_Register_Fields')?['name']}')"),
            "Check_Register_Field": guard(
                "@and(equals(body('Read_Register_Field')?['InternalName'],"
                "items('Validate_Register_Fields')?['name']),"
                "equals(body('Read_Register_Field')?['TypeAsString'],"
                "items('Validate_Register_Fields')?['type']),"
                "equals(body('Read_Register_Field')?['Required'],false),"
                "equals(body('Read_Register_Field')?['ReadOnlyField'],false))",
                "REGISTER_FIELD_SCHEMA_MISMATCH", ("Read_Register_Field",)),
        }, after=("Validate_Document_Link",))
    business = {
        DEMAND: {"Title": "Text", "SourceItemnumber": "Text", "QtyRequested": "Number", "OUM": "Text",
                 "System": "Text", "Manufacturer": "Text", "Model": "Text", "VendorPartNumber": "Text",
                 "ItemDescription": "Note", "Notes": "Note", "SourceSystem": "Text",
                 "SourceDocumentURL": "URL", "LastSourceSync": "DateTime",
                 "Project": "Lookup", "Requisition": "Lookup"},
        REQUISITIONS: {"Title": "Text", "Project": "Lookup", "RequisitionDescription": "Text",
                      "SupplierNo_x002e_1": "Text", "SupplierNo_x002e_2": "Text", "Requester": "Text",
                      "Approver": "Text", "Sourcesystem": "Text", "SourceDocumentURL": "URL"},
        INVOICES: {"Title": "Text", "ExternalKey": "Text", "SourceUniqueId": "Text",
                   "InvoiceNumber": "Text", "InvoiceDate": "DateTime", "DueDate": "DateTime",
                   "Currency": "Text", "NetAmount": "Number", "TaxAmount": "Number",
                   "GrossAmount": "Number", "InvoiceDirection": "Text", "PartyReference": "Text",
                   "PoNumber": "Text", "RecordStatus": "Text", "ValidationState": "Text",
                   "ApprovalState": "Text", "PaymentState": "Text", "LastIngestedAt": "DateTime",
                   "LastWrittenRun": "Text"},
    }
    contract = []
    for title, specs in business.items():
        for name, kind in specs.items():
            contract.append({"title": title, "name": name, "type": kind, "lookup": (
                "6f191c2a-5eef-43cd-af0f-c099bfae468f" if name == "Project" else
                "40736b0b-e410-4578-af1e-a17c9606b196" if name == "Requisition" else "")})
    actions["Validate_Business_Fields"] = foreach(contract, {
        "Read_Business_Field": sp_http(ERP_SITE, "GET",
            PREFIX + "('@{items('Validate_Business_Fields')?['title']}')/fields/"
            "getbyinternalnameortitle('@{items('Validate_Business_Fields')?['name']}')"),
        "Check_Business_Field": guard(
            "@and(equals(body('Read_Business_Field')?['TypeAsString'],"
            "items('Validate_Business_Fields')?['type']),"
            "equals(body('Read_Business_Field')?['ReadOnlyField'],false),"
            "or(not(equals(items('Validate_Business_Fields')?['name'],'Title')),"
            "equals(items('Validate_Business_Fields')?['title'],'" + DEMAND + "'),"
            "and(equals(body('Read_Business_Field')?['Indexed'],true),"
            "equals(body('Read_Business_Field')?['EnforceUniqueValues'],true))),"
            "or(not(equals(items('Validate_Business_Fields')?['type'],'Lookup')),"
            "equals(toLower(replace(replace(coalesce(body('Read_Business_Field')?['LookupList'],''),"
            "'{',''),'}','')),items('Validate_Business_Fields')?['lookup'])))",
            "BUSINESS_DESTINATION_SCHEMA_MISMATCH", ("Read_Business_Field",)),
    }, after=("Validate_Register_Fields",))
    actions["Ensure_Demand_Unique_Key"] = sp_http(ERP_SITE, "POST",
        PREFIX + "('" + DEMAND + "')/fields/getbyinternalnameortitle('Title')",
        body={"Indexed": True, "EnforceUniqueValues": True, "Required": True}, headers=pdf.MERGE_HEADERS,
        after=("Validate_Business_Fields",))
    actions["Read_Demand_Unique_Key"] = sp_http(ERP_SITE, "GET",
        PREFIX + "('" + DEMAND + "')/fields/getbyinternalnameortitle('Title')",
        after=("Ensure_Demand_Unique_Key",))
    actions["Verify_Demand_Unique_Key"] = guard(
        "@and(equals(body('Read_Demand_Unique_Key')?['Required'],true),"
        "equals(body('Read_Demand_Unique_Key')?['Indexed'],true),"
        "equals(body('Read_Demand_Unique_Key')?['EnforceUniqueValues'],true))",
        "DEMAND_KEY_NOT_UNIQUE", ("Read_Demand_Unique_Key",))
    actions["Ensure_Lists"] = foreach(pdf.schema(), pdf.provisioning(),
                                     after=("Verify_Demand_Unique_Key",))
    actions["Ensure_Automation_Folder"] = pdf.ensure_folder(
        "Automation", pdf.SERVER, "/sites/HoustonOperationsERP/ERP Staging", after=("Ensure_Lists",))
    actions["Ensure_Jobs_Folder"] = pdf.ensure_folder(
        "Jobs", pdf.SERVER + "/Jobs", pdf.SERVER, after=("Ensure_Automation_Folder",))
    definition = paired.manual(actions)
    definition["contentVersion"] = VERSION + ".0"
    return definition


def replace_values(value, replacements):
    if isinstance(value, dict):
        return {key: replace_values(child, replacements) for key, child in value.items()}
    if isinstance(value, list):
        return [replace_values(child, replacements) for child in value]
    if isinstance(value, str):
        for old, new in replacements.items():
            value = value.replace(old, new)
    return value


def po_bridge():
    q = "body('Read_Processing_Claim')?['d']"
    row = "outputs('Processor_Source_Row')"
    job = "outputs('Job_Id')"
    actions = {
        "Job_Id": compose("@toLower(concat(" + row + "?['UniqueId'],'-',string(ticks(" + row + "?['Modified']))))"),
        "Project_Number": compose("@" + q + "?['ProjectNumber']", after=("Job_Id",)),
        "Find_PDF_Job": find_unique(pdf.QUEUE, job,
            "Id,Title,JobState,SourceUniqueId,SourceModified,SourcePath,ProjectNumber", ("Project_Number",)),
        "Validate_PDF_Job_Count": guard("@lessOrEquals(length(body('Find_PDF_Job')?['value']),1)",
                                       "PDF_JOB_DUPLICATE", ("Find_PDF_Job",)),
        "Create_PDF_Job_If_Missing": condition("@empty(body('Find_PDF_Job')?['value'])", {
            "Create_PDF_Job": sp_http(ERP_SITE, "POST", uri(pdf.QUEUE), body={
                "Title": "@" + job, "JobState": "Staging", "ProjectNumber": "@" + q + "?['ProjectNumber']",
                "SourceName": "@" + row + "?['FileLeafRef']", "SourcePath": "@" + row + "?['FileRef']",
                "SourceModified": "@" + row + "?['Modified']", "SourceBytes": "@" + row + "?['File']?['Length']",
                "SourceUniqueId": "@" + row + "?['UniqueId']", "SourceItemId": "@" + row + "?['Id']",
                "SourceLibraryId": "@" + q + "?['SourceLibraryId']",
                "JobFolder": "@concat('" + pdf.SERVER + "/Jobs/'," + job + ")",
                "ResultMessage": "Requested by ERP Processing Queue; financial publication not implemented.",
            }),
        }, after=("Validate_PDF_Job_Count",)),
        "Read_PDF_Job": find_unique(pdf.QUEUE, job,
            "Id,Title,JobState,SourceUniqueId,SourceModified,SourcePath,ProjectNumber", ("Create_PDF_Job_If_Missing",)),
        "Validate_PDF_Job_Resolved": guard("@equals(length(body('Read_PDF_Job')?['value']),1)",
                                         "PDF_JOB_UNRESOLVED", ("Read_PDF_Job",)),
        "Validate_PDF_Job_Identity": guard(
            "@and(equals(first(body('Read_PDF_Job')?['value'])?['SourceUniqueId']," + row + "?['UniqueId']),"
            "equals(first(body('Read_PDF_Job')?['value'])?['SourceModified']," + row + "?['Modified']),"
            "equals(first(body('Read_PDF_Job')?['value'])?['ProjectNumber']," + q + "?['ProjectNumber']),"
            "equals(first(body('Read_PDF_Job')?['value'])?['SourcePath']," + row + "?['FileRef']))",
            "PDF_JOB_IDENTITY_COLLISION", ("Validate_PDF_Job_Resolved",)),
    }
    actions["Create_PDF_Job_If_Missing"]["actions"]["Create_PDF_Job"]["inputs"]["retryPolicy"] = {"type": "none"}
    actions["Read_PDF_Job"]["runAfter"] = {
        "Create_PDF_Job_If_Missing": ["Succeeded", "Failed", "TimedOut"],
    }
    actions["Validate_PDF_Job_State"] = guard(
        "@contains(createArray('Staging','Queued','Imported','WorkerFailed','Rejected'),"
        "first(body('Read_PDF_Job')?['value'])?['JobState'])",
        "PDF_JOB_STATE_UNSUPPORTED", ("Validate_PDF_Job_Identity",))
    staging = pdf.stage_actions()
    staging.pop("Count_Staged")
    staging = replace_values(staging, {
        "items('Scan_Files')": row,
        "items('Scan_Libraries')?['Id']": q + "?['SourceLibraryId']",
        "items('Scan_Libraries')?['RootFolder']?['ServerRelativeUrl']":
            "concat('/sites/SystemsIntegrationProjects/'," + q + "?['SourceLibraryRoot'])",
    })
    actions["Stage_PDF_If_Unfinished"] = condition(
        "@equals(first(body('Read_PDF_Job')?['value'])?['JobState'],'Staging')",
        staging, after=("Validate_PDF_Job_State",))
    actions["Set_Processor_Waiting"] = pdf.variable("ProcessorStatus", "WAITING_WORKER",
                                                  after=("Stage_PDF_If_Unfinished",))
    actions["Set_Processor_Job"] = pdf.variable("ProcessorJob", "@" + job, after=("Set_Processor_Waiting",))
    actions["Set_Processor_PO_Message"] = pdf.variable(
        "ProcessorMessage", "PO evidence queued. Worker + PDF Results import required; no PO Lines publication.",
        after=("Set_Processor_Job",))
    return actions


def content_bridge():
    q = "body('Read_Processing_Claim')?['d']"
    row = "outputs('Processor_Source_Row')"
    actions = {
        "Content_Job_Id": compose(
            "@toLower(concat(" + row + "?['UniqueId'],'-',string(ticks(" + row + "?['Modified']))))"),
        "Content_Project": compose("@" + q + "?['ProjectNumber']", after=("Content_Job_Id",)),
    }
    staging = pdf.stage_actions()
    for name in ("Count_Staged", "Find_Staged_Queue_Row", "Mark_Queued"):
        staging.pop(name)
    staging = replace_values(staging, {
        "items('Scan_Files')": row,
        "items('Scan_Libraries')?['Id']": q + "?['SourceLibraryId']",
        "items('Scan_Libraries')?['RootFolder']?['ServerRelativeUrl']":
            "concat('/sites/SystemsIntegrationProjects/'," + q + "?['SourceLibraryRoot'])",
        "outputs('Job_Id')": "outputs('Content_Job_Id')",
        "outputs('Project_Number')": "outputs('Content_Project')",
        "input.pdf": "input.bin",
    })
    staging["Manifest"]["inputs"].update(
        schemaVersion=CONTENT_PROTOCOL, documentFamily="@" + q + "?['DocumentFamily']")
    names = {name for name, _ in paired.walk(staging)}
    replacements = {fn + "('" + name + "')": fn + "('Content_" + name + "')"
                    for name in names for fn in ("body", "outputs", "actions", "result", "items")}

    def prefix(group):
        result = {}
        for name, action in group.items():
            action = replace_values(action, replacements)
            action["runAfter"] = {"Content_" + n: states for n, states in action.get("runAfter", {}).items()}
            if "actions" in action:
                action["actions"] = prefix(action["actions"])
            if "else" in action:
                action["else"]["actions"] = prefix(action["else"].get("actions", {}))
            result["Content_" + name] = action
        return result

    staging = prefix(staging)
    staging["Content_Read_Source_Before"]["runAfter"] = {"Content_Project": ["Succeeded"]}
    actions.update(staging)
    actions["Set_Content_Waiting"] = pdf.variable("ProcessorStatus", "WAITING_CONTENT",
                                                 after=("Content_Write_Manifest_Last",))
    actions["Set_Content_Job"] = pdf.variable("ProcessorJob", "@outputs('Content_Job_Id')",
                                             after=("Set_Content_Waiting",))
    actions["Set_Content_Message"] = pdf.variable(
        "ProcessorMessage", "Source snapshot staged; awaiting sample-grounded local content extraction.",
        after=("Set_Content_Job",))
    actions["Save_Content_Path"] = pdf.variable("ProcessorPath", "@" + row + "?['FileRef']",
                                               after=("Set_Content_Message",))
    return actions


def process_request():
    q = "body('Read_Processing_Claim')?['d']"
    source_uri = ("_api/web/lists(guid'@{" + q + "?['SourceLibraryId']}')/items"
        "?$select=Id,UniqueId,Modified,FSObjType,FileRef,FileLeafRef,File/Length,File/TimeLastModified"
        "&$expand=File&$filter=Id eq @{" + q + "?['SourceItemId']}&$top=2")
    row = "outputs('Processor_Source_Row')"
    doc = {
        "Title": "@" + q + "?['Title']", "ExternalKey": "@" + q + "?['Title']",
        "SourceDocumentKey": "@" + q + "?['SourceRecordKey']",
        "ProjectNumber": "@" + q + "?['ProjectNumber']", "DocumentFamily": "@" + q + "?['DocumentFamily']",
        "SourceSystem": "Systems Integration Projects", "SourceUniqueId": "@" + row + "?['UniqueId']",
        "SourceVersion": "@" + q + "?['SourceVersion']", "SourceRowKey": "@" + q + "?['Title']",
        "SourcePath": "@" + row + "?['FileRef']", "SourceModified": "@" + row + "?['Modified']",
        "LastIngestedAt": "@utcNow()", "LastWrittenRun": "@workflow()?['run']?['name']",
        "IsActive": True, "RecordStatus": "DOCUMENT_ONLY", "ValidationState": "UNVERIFIED",
        "SourceDocumentURL": {"Url": "@concat('" + paired.SOURCE +
            "/_layouts/15/Doc.aspx?sourcedoc=%7B',replace(replace(" + row +
            "?['UniqueId'],'{',''),'}',''),'%7D&action=default')", "Description": "Source document"},
    }
    supported = {
        "Register_Document_Version": {"type": "Scope", "runAfter": {}, "actions":
            create_claim(REGISTER, q + "?['Title']", doc, "Document_Version")},
        "Route_Content_Processor": condition(
            "@and(equals(" + q + "?['DocumentFamily'],'PURCHASE_ORDER'),"
            "endsWith(toLower(" + row + "?['FileLeafRef']),'.pdf'),"
            "startsWith(toUpper(" + row + "?['FileLeafRef']),'PO'),"
            "greaterOrEquals(length(" + row + "?['FileLeafRef']),7),"
            "contains('0123456789 _-',substring(concat(" + row + "?['FileLeafRef'],'___'),2,1)),"
            "greater(int(" + row + "?['File']?['Length']),0),"
            "lessOrEquals(int(" + row + "?['File']?['Length']),10485760))",
            po_bridge(), {
                "Route_Sampled_Content": condition(
                    "@and(or(and(equals(" + q + "?['DocumentFamily'],'PURCHASE_REQUISITION'),"
                    "endsWith(toLower(" + row + "?['FileLeafRef']),'.xlsx')),"
                    "and(equals(" + q + "?['DocumentFamily'],'INVOICE'),"
                    "endsWith(toLower(" + row + "?['FileLeafRef']),'.pdf'))),"
                    "greater(int(" + row + "?['File']?['Length']),0),"
                    "lessOrEquals(int(" + row + "?['File']?['Length']),10485760))",
                    content_bridge(), {
                "Unsupported_Business_Layout": condition(
                    "@contains(createArray('PURCHASE_REQUISITION','INVOICE','PURCHASE_ORDER'),"
                    + q + "?['DocumentFamily'])", {
                        "Set_Unsupported": pdf.variable("ProcessorStatus", "UNSUPPORTED"),
                        "Set_Unsupported_Reason": pdf.variable("ProcessorMessage",
                            "Document registered. File type is outside the supported PR XLSX/invoice PDF/PO PDF routes. "
                            "No business lines or amounts written.", after=("Set_Unsupported",)),
                    }, {
                        "Set_Registered": pdf.variable("ProcessorStatus", "REGISTERED"),
                        "Set_Registered_Reason": pdf.variable("ProcessorMessage",
                            "Metadata-only document registration. No business content processor is claimed.",
                            after=("Set_Registered",)),
                    }),
                    }),
            }, after=("Register_Document_Version",)),
    }
    fallback = supported["Route_Content_Processor"]["else"]["actions"][
        "Route_Sampled_Content"]["else"]["actions"]
    tracker = ("and(contains(toLower(" + row + "?['FileLeafRef']),'po tracker'),"
               "endsWith(toLower(" + row + "?['FileLeafRef']),'.xlsx'))")
    fallback.clear()
    fallback.update({
        "Set_Metadata_Or_Tracker_Status": pdf.variable("ProcessorStatus",
            "@if(" + tracker + ",'WAITING_TRACKER',if(contains("
            "createArray('PURCHASE_REQUISITION','INVOICE','PURCHASE_ORDER'),"
            + q + "?['DocumentFamily']),'UNSUPPORTED','REGISTERED'))"),
        "Set_Metadata_Or_Tracker_Message": pdf.variable("ProcessorMessage",
            "@if(" + tracker + ",'Awaiting queued Excel tracker consumer; no PO import claimed.',"
            "'Metadata registered only. No supported content route for this document.')",
            after=("Set_Metadata_Or_Tracker_Status",)),
    })
    return {
        "Validate_Request_Library": query(paired.specs(),
            "@and(equals(item()?['id']," + q + "?['SourceLibraryId']),"
            "equals(item()?['root']," + q + "?['SourceLibraryRoot']))"),
        "Check_Request_Identity": guard(
            "@and(equals(length(body('Validate_Request_Library')),1),"
            "isInt(" + q + "?['SourceItemId']),"
            "equals(" + q + "?['SourceRecordKey'],concat("
            "first(body('Validate_Request_Library'))?['scope']," + q + "?['SourceItemId'])),"
            "equals(" + q + "?['Title'],concat(" + q + "?['SourceRecordKey'],'|v=',"
            + q + "?['SourceVersion'],'|m='," + q + "?['SourceModified'])),"
            "startsWith(" + q + "?['SourceDocumentURL'],'" + paired.SOURCE + "/_layouts/15/Doc.aspx?'))",
            "PROCESSOR_SOURCE_IDENTITY_INVALID", ("Validate_Request_Library",)),
        "Read_Processor_Source": sp_http(paired.SOURCE, "GET", source_uri, after=("Check_Request_Identity",)),
        "Check_Processor_Source_Count": guard(
            "@equals(length(body('Read_Processor_Source')?['value']),1)", "PROCESSOR_SOURCE_MISSING",
            ("Read_Processor_Source",)),
        "Processor_Source_Row": compose("@first(body('Read_Processor_Source')?['value'])",
                                         after=("Check_Processor_Source_Count",)),
        "Check_Source_Project": guard(
            "@and(equals(" + row + "?['FSObjType'],0),"
            "equals(toLower(replace(replace(replace(" + row + "?['UniqueId'],'-',''),'{',''),'}','')),"
            "toLower(replace(replace(replace(" + q + "?['SourceUniqueId'],'-',''),'{',''),'}',''))),"
            "startsWith(" + row + "?['FileRef'],concat('/sites/SystemsIntegrationProjects/',"
            + q + "?['SourceLibraryRoot'],'/')),"
            "equals(toUpper(first(split(first(split(last(split(" + row + "?['FileRef'],concat("
            "'/sites/SystemsIntegrationProjects/'," + q + "?['SourceLibraryRoot'],'/'))),'/')),' '))),"
            + q + "?['ProjectNumber']))", "PROCESSOR_PROJECT_OR_GUID_MISMATCH", ("Processor_Source_Row",)),
        "Process_Matching_Source_Version": condition(
            "@equals(ticks(" + row + "?['Modified']),ticks(" + q + "?['SourceModified']))",
            supported, {
                "Set_Superseded": pdf.variable("ProcessorStatus", "SUPERSEDED"),
                "Set_Superseded_Reason": pdf.variable("ProcessorMessage",
                    "Source changed after enqueue. No old-version extraction attempted. Await latest event request.",
                    after=("Set_Superseded",)),
            }, after=("Check_Source_Project",)),
    }


def content_result_schema():
    line_schema = {
        "type": "array", "minItems": 1, "maxItems": 200, "items": {
            "type": "object",
            "required": ["itemNumber", "sourceRow", "qty", "uom", "system", "manufacturer",
                         "model", "vendorPartNumber", "description", "notes"],
            "properties": {
                **{n: {"type": "string", "maxLength": 255} for n in
                   ("itemNumber", "uom", "system", "manufacturer", "model", "vendorPartNumber")},
                "itemNumber": {"type": "string", "minLength": 1, "maxLength": 255},
                "uom": {"type": "string", "minLength": 1, "maxLength": 255},
                "sourceRow": {"type": "integer", "minimum": 1, "maximum": 10000},
                "qty": {"type": "number", "minimum": 0, "exclusiveMinimum": True},
                "description": {"type": "string", "minLength": 1, "maxLength": 50000},
                "notes": {"type": "string", "maxLength": 50000},
            },
        },
    }
    pr_fields = ("requisitionNumber", "description", "supplier1", "supplier2", "requester", "approver")
    invoice_fields = ("invoiceNumber", "invoiceDate", "dueDate", "currency", "netAmount",
                      "taxAmount", "grossAmount", "invoiceDirection", "partyReference", "poNumber")
    ready_fields = ["projectNumber", "sourcePath", "sourceModified", "documentFamily", "sha256", "header", "lines"]
    return {
        "$schema": "http://json-schema.org/draft-04/schema#",
        "type": "object", "required": ["schemaVersion", "jobId", "outcome", "message"],
        "oneOf": [
            {"properties": {"outcome": {"enum": ["WORKER_FAILED"]}}},
            {"required": ready_fields, "properties": {
                "schemaVersion": {"enum": [CONTENT_PROTOCOL]},
                "outcome": {"enum": ["NEEDS_REVIEW", "UNSUPPORTED"]}}},
            {"required": ready_fields, "properties": {
                "schemaVersion": {"enum": [CONTENT_PROTOCOL]},
                "outcome": {"enum": ["READY"]},
                "documentFamily": {"enum": ["PURCHASE_REQUISITION"]},
                "header": {"type": "object", "required": list(pr_fields), "properties": {
                    name: {"type": "string", "maxLength": 255} for name in pr_fields}},
                "lines": line_schema}},
            {"required": ready_fields, "properties": {
                "schemaVersion": {"enum": [CONTENT_PROTOCOL]},
                "outcome": {"enum": ["READY"]}, "documentFamily": {"enum": ["INVOICE"]},
                "header": {"type": "object", "required": list(invoice_fields), "properties": {
                    **{name: {"type": "string", "maxLength": 255} for name in invoice_fields
                       if name not in ("netAmount", "taxAmount", "grossAmount", "dueDate")},
                    "dueDate": {"type": ["string", "null"]},
                    "invoiceDirection": {"enum": ["CUSTOMER", "SUPPLIER"]},
                    **{name: {"type": "number", "minimum": 0} for name in
                       ("netAmount", "taxAmount", "grossAmount")},
                }}, "lines": {"type": "array", "maxItems": 0}}},
        ],
        "properties": {
            "schemaVersion": {"type": "string", "enum": [CONTENT_PROTOCOL, pdf.PROTOCOL]},
            "jobId": {"type": "string"},
            "outcome": {"type": "string", "enum": ["READY", "NEEDS_REVIEW", "UNSUPPORTED", "WORKER_FAILED"]},
            "message": {"type": "string", "maxLength": 4000},
            "projectNumber": {"type": "string"}, "sourcePath": {"type": "string"},
            "sourceModified": {"type": "string"}, "documentFamily": {"type": "string"},
            "sha256": {"type": "string", "minLength": 64, "maxLength": 64},
            "header": {"type": "object"},
            "lines": {"type": "array", "maxItems": 200, "items": {"type": "object"}},
        },
    }


def import_pr():
    q = "body('Read_Processing_Claim')?['d']"
    h = "body('Parse_Content_Result')?['header']"
    line = "items('Import_Demand_Lines')"
    header = {
        "Title": "@" + h + "?['requisitionNumber']",
        "RequisitionDescription": "@" + h + "?['description']",
        "SupplierNo_x002e_1": "@" + h + "?['supplier1']",
        "SupplierNo_x002e_2": "@" + h + "?['supplier2']",
        "Requester": "@" + h + "?['requester']", "Approver": "@" + h + "?['approver']",
        "ProjectId": "@first(body('Read_Content_Project')?['value'])?['Id']",
        "Sourcesystem": "Systems Integration Projects",
        "SourceDocumentURL": {"Url": "@" + q + "?['SourceDocumentURL']", "Description": "Source PR"},
    }
    rows = {
        "Title": "@concat('SI_PR|'," + h + "?['requisitionNumber'],'|item='," + line + "?['itemNumber'])",
        "ProjectId": "@first(body('Read_Content_Project')?['value'])?['Id']",
        "RequisitionId": "@first(body('Read_Content_Requisition')?['value'])?['Id']",
        "SourceItemnumber": "@" + line + "?['itemNumber']", "QtyRequested": "@" + line + "?['qty']",
        "OUM": "@" + line + "?['uom']", "System": "@" + line + "?['system']",
        "Manufacturer": "@" + line + "?['manufacturer']", "Model": "@" + line + "?['model']",
        "VendorPartNumber": "@" + line + "?['vendorPartNumber']",
        "ItemDescription": "@" + line + "?['description']", "Notes": "@" + line + "?['notes']",
        "SourceSystem": "Systems Integration Projects",
        "SourceDocumentURL": {"Url": "@" + q + "?['SourceDocumentURL']", "Description": "Source PR"},
        "LastSourceSync": "@utcNow()",
    }
    line_actions = create_claim(DEMAND, rows["Title"][1:], rows, "Demand_Line")
    digits = line + "?['itemNumber']"
    for digit in "0123456789":
        digits = "replace(" + digits + ",'" + digit + "','')"
    line_actions["Validate_Demand_Item_Number"] = guard(
        "@and(equals(" + digits + ",''),"
        "contains('123456789',take(" + line + "?['itemNumber'],1)))",
        "PR_ITEM_NUMBER_NOT_CANONICAL")
    line_actions["Find_Legacy_Demand_Identity"] = get(DEMAND,
        "?$select=Id,Title&$filter=RequisitionId eq "
        "@{first(body('Read_Content_Requisition')?['value'])?['Id']} and SourceItemnumber eq "
        "'@{" + line + "?['itemNumber']}'&$top=2", ("Validate_Demand_Item_Number",))
    line_actions["Check_Legacy_Demand_Identity"] = guard(
        "@and(lessOrEquals(length(body('Find_Legacy_Demand_Identity')?['value']),1),"
        "or(empty(body('Find_Legacy_Demand_Identity')?['value']),"
        "equals(first(body('Find_Legacy_Demand_Identity')?['value'])?['Title']," + rows["Title"][1:] + ")))",
        "DEMAND_LEGACY_IDENTITY_REQUIRES_REVIEW", ("Find_Legacy_Demand_Identity",))
    line_actions["Demand_Line_Find"]["runAfter"] = {"Check_Legacy_Demand_Identity": ["Succeeded"]}
    actions = {
        "Validate_PR_Header": guard(
            "@and(not(empty(" + h + "?['requisitionNumber'])),"
            "startsWith(" + h + "?['requisitionNumber'],concat('PR '," + q + "?['ProjectNumber'],'-')),"
            "greater(length(body('Parse_Content_Result')?['lines']),0))",
            "PR_HEADER_IDENTITY_INVALID"),
        "Read_Content_Project": get("ERP Projects",
            "?$select=Id,ProjectNumber&$filter=ProjectNumber eq '@{" + q + "?['ProjectNumber']}'&$top=2",
            ("Validate_PR_Header",)),
        "Validate_Content_Project": guard(
            "@equals(length(body('Read_Content_Project')?['value']),1)", "PR_PROJECT_MISSING_OR_DUPLICATE",
            ("Read_Content_Project",)),
        "Find_Content_Requisition": find_unique(REQUISITIONS, h + "?['requisitionNumber']",
            "Id,Title,ProjectId", ("Validate_Content_Project",)),
        "Validate_Requisition_Count": guard(
            "@lessOrEquals(length(body('Find_Content_Requisition')?['value']),1)",
            "PR_HEADER_DUPLICATE", ("Find_Content_Requisition",)),
        "Create_Content_Requisition_If_Missing": condition(
            "@empty(body('Find_Content_Requisition')?['value'])", {
                "Create_Content_Requisition": sp_http(ERP_SITE, "POST", uri(REQUISITIONS), body=header),
            }, after=("Validate_Requisition_Count",)),
        "Read_Content_Requisition": find_unique(REQUISITIONS, h + "?['requisitionNumber']",
            "Id,Title,ProjectId", ("Create_Content_Requisition_If_Missing",)),
        "Check_Content_Requisition": guard(
            "@and(equals(length(body('Read_Content_Requisition')?['value']),1),"
            "equals(first(body('Read_Content_Requisition')?['value'])?['ProjectId'],"
            "first(body('Read_Content_Project')?['value'])?['Id']))",
            "PR_HEADER_PROJECT_CONFLICT", ("Read_Content_Requisition",)),
        "Read_Existing_PR_Demand": get(DEMAND,
            "?$select=Id,Title&$filter=RequisitionId eq "
            "@{first(body('Read_Content_Requisition')?['value'])?['Id']}&$top=201",
            ("Check_Content_Requisition",)),
        "Current_PR_Demand_Keys": pdf.select("@body('Parse_Content_Result')?['lines']",
            "@concat('SI_PR|'," + h + "?['requisitionNumber'],'|item=',item()?['itemNumber'])",
            after=("Read_Existing_PR_Demand",)),
        "Find_Removed_PR_Demand": query("@body('Read_Existing_PR_Demand')?['value']",
            "@not(contains(body('Current_PR_Demand_Keys'),item()?['Title']))",
            after=("Current_PR_Demand_Keys",)),
        "Check_PR_Demand_Set": guard(
            "@and(lessOrEquals(length(body('Read_Existing_PR_Demand')?['value']),200),"
            "equals(length(body('Current_PR_Demand_Keys')),length(union("
            "body('Current_PR_Demand_Keys'),body('Current_PR_Demand_Keys')))),"
            "empty(body('Read_Existing_PR_Demand')?['odata.nextLink']),"
            "empty(body('Read_Existing_PR_Demand')?['@odata.nextLink']),"
            "empty(body('Find_Removed_PR_Demand')))",
            "PR_REMOVED_OR_LEGACY_LINES_REQUIRE_REVIEW", ("Find_Removed_PR_Demand",)),
        "Read_PR_Header_For_Enrichment": sp_http(ERP_SITE, "GET", uri(REQUISITIONS,
            "(@{first(body('Read_Content_Requisition')?['value'])?['Id']})"),
            headers={"Accept": "application/json;odata=verbose"}, after=("Check_PR_Demand_Set",)),
        "Fill_Missing_PR_Header_Fields": merge(REQUISITIONS,
            "@{first(body('Read_Content_Requisition')?['value'])?['Id']}", {
                name: "@if(empty(body('Read_PR_Header_For_Enrichment')?['d']?['" + name + "']),"
                + value[1:] + ",body('Read_PR_Header_For_Enrichment')?['d']?['" + name + "'])"
                for name, value in header.items() if name in
                ("RequisitionDescription", "SupplierNo_x002e_1", "SupplierNo_x002e_2", "Requester", "Approver")
            }, "@body('Read_PR_Header_For_Enrichment')?['d']?['__metadata']?['etag']",
            ("Read_PR_Header_For_Enrichment",)),
        "Import_Demand_Lines": foreach("@body('Parse_Content_Result')?['lines']",
            line_actions,
            after=("Fill_Missing_PR_Header_Fields",)),
        "Set_PR_Completed": pdf.variable("ProcessorStatus", "COMPLETED", after=("Import_Demand_Lines",)),
        "Set_PR_Message": pdf.variable("ProcessorMessage",
            "Verified PR demand lines imported. Existing header and operational statuses preserved. "
            "Changed existing line content requires explicit review; no deletion or source write.",
            after=("Set_PR_Completed",)),
    }
    actions["Create_Content_Requisition_If_Missing"]["actions"]["Create_Content_Requisition"]["inputs"][
        "retryPolicy"] = {"type": "none"}
    actions["Read_Content_Requisition"]["runAfter"] = {
        "Create_Content_Requisition_If_Missing": ["Succeeded", "Failed", "TimedOut"]}
    enrichment = actions["Fill_Missing_PR_Header_Fields"]
    enrichment["runAfter"] = {}
    fill_conditions = [
        "and(empty(body('Read_PR_Header_For_Enrichment')?['d']?['" + name + "']),not(empty(" + value[1:] + ")))"
        for name, value in header.items() if name in
        ("RequisitionDescription", "SupplierNo_x002e_1", "SupplierNo_x002e_2", "Requester", "Approver")
    ]
    actions["Fill_Missing_PR_Header_Fields"] = condition(
        "@or(" + ",".join(fill_conditions) + ")", {"Enrich_PR_Header": enrichment},
        after=("Read_PR_Header_For_Enrichment",))
    return actions


def import_invoice():
    q = "body('Read_Processing_Claim')?['d']"
    h = "body('Parse_Content_Result')?['header']"
    fields = {
        "InvoiceNumber": "invoiceNumber", "InvoiceDate": "invoiceDate", "DueDate": "dueDate",
        "Currency": "currency", "NetAmount": "netAmount", "TaxAmount": "taxAmount",
        "GrossAmount": "grossAmount", "InvoiceDirection": "invoiceDirection",
        "PartyReference": "partyReference", "PoNumber": "poNumber",
    }
    payload = {name: "@" + h + "?['" + key + "']" for name, key in fields.items()}
    payload.update(ValidationState="EXTRACTED_CHECKED", RecordStatus="EXTRACTED",
                   LastIngestedAt="@utcNow()", LastWrittenRun="@workflow()?['run']?['name']")
    actions = {
        "Validate_Invoice_Amounts": guard(
            "@and(not(empty(" + h + "?['invoiceNumber'])),not(empty(" + h + "?['invoiceDate'])),"
            "not(empty(" + h + "?['currency'])),"
            "contains(createArray('CUSTOMER','SUPPLIER')," + h + "?['invoiceDirection']),"
            "greater(float(" + h + "?['grossAmount']),0),"
            "greaterOrEquals(float(" + h + "?['netAmount']),0),"
            "greaterOrEquals(float(" + h + "?['taxAmount']),0),"
            "lessOrEquals(sub(add(float(" + h + "?['netAmount']),float(" + h + "?['taxAmount'])),"
            "float(" + h + "?['grossAmount'])),0.02),"
            "greaterOrEquals(sub(add(float(" + h + "?['netAmount']),float(" + h + "?['taxAmount'])),"
            "float(" + h + "?['grossAmount'])),-0.02))", "INVOICE_RESULT_AMOUNTS_INVALID"),
        "Find_Content_Invoice": find_unique(INVOICES, q + "?['SourceRecordKey']",
            "Id,Title,ExternalKey,SourceUniqueId", ("Validate_Invoice_Amounts",)),
        "Check_Content_Invoice_Count": guard(
            "@and(equals(length(body('Find_Content_Invoice')?['value']),1),"
            "equals(first(body('Find_Content_Invoice')?['value'])?['ExternalKey']," + q + "?['SourceRecordKey']),"
            "equals(toLower(first(body('Find_Content_Invoice')?['value'])?['SourceUniqueId']),"
            "toLower(" + q + "?['SourceUniqueId'])))", "INVOICE_REGISTRATION_MISSING_OR_CONFLICT",
            ("Find_Content_Invoice",)),
        "Find_Invoice_Business_Identity": get(INVOICES,
            "?$select=Id,Title&$filter=InvoiceNumber eq '@{" + h + "?['invoiceNumber']}'"
            " and InvoiceDirection eq '@{" + h + "?['invoiceDirection']}'&$top=2",
            ("Check_Content_Invoice_Count",)),
        "Check_Invoice_Business_Identity": guard(
            "@and(lessOrEquals(length(body('Find_Invoice_Business_Identity')?['value']),1),"
            "or(empty(body('Find_Invoice_Business_Identity')?['value']),"
            "equals(first(body('Find_Invoice_Business_Identity')?['value'])?['Id'],"
            "first(body('Find_Content_Invoice')?['value'])?['Id'])))",
            "DUPLICATE_INVOICE_NUMBER_REQUIRES_REVIEW", ("Find_Invoice_Business_Identity",)),
        "Read_Content_Invoice": sp_http(ERP_SITE, "GET", uri(INVOICES,
            "(@{first(body('Find_Content_Invoice')?['value'])?['Id']})"),
            headers={"Accept": "application/json;odata=verbose"}, after=("Check_Invoice_Business_Identity",)),
        "Check_Invoice_Is_Unverified": guard(
            "@and(equals(body('Read_Content_Invoice')?['d']?['RecordStatus'],'DOCUMENT_ONLY'),"
            "equals(body('Read_Content_Invoice')?['d']?['ValidationState'],'UNVERIFIED'),"
            "equals(body('Read_Content_Invoice')?['d']?['GrossAmount'],null),"
            "equals(body('Read_Content_Invoice')?['d']?['NetAmount'],null),"
            "equals(body('Read_Content_Invoice')?['d']?['TaxAmount'],null),"
            "empty(body('Read_Content_Invoice')?['d']?['InvoiceNumber']),"
            "empty(body('Read_Content_Invoice')?['d']?['ApprovalState']),"
            "empty(body('Read_Content_Invoice')?['d']?['PaymentState']))",
            "INVOICE_EXISTING_BUSINESS_VALUES_REQUIRE_REVIEW", ("Read_Content_Invoice",)),
        "Write_Extracted_Invoice": merge(INVOICES,
            "@{first(body('Find_Content_Invoice')?['value'])?['Id']}", payload,
            "@body('Read_Content_Invoice')?['d']?['__metadata']?['etag']",
            ("Check_Invoice_Is_Unverified",)),
        "Set_Invoice_Completed": pdf.variable("ProcessorStatus", "COMPLETED",
                                             after=("Write_Extracted_Invoice",)),
        "Set_Invoice_Message": pdf.variable("ProcessorMessage",
            "Issued invoice fields extracted and arithmetic checked. No approval, payment or accounting posting.",
            after=("Set_Invoice_Completed",)),
    }
    write_actions = {name: actions.pop(name) for name in
                     ("Check_Invoice_Is_Unverified", "Write_Extracted_Invoice")}
    write_actions["Check_Invoice_Is_Unverified"]["runAfter"] = {}
    unchanged = [
        "equals(body('Read_Content_Invoice')?['d']?['RecordStatus'],'EXTRACTED')",
        "equals(body('Read_Content_Invoice')?['d']?['ValidationState'],'EXTRACTED_CHECKED')",
    ]
    for name, key in fields.items():
        actual = "body('Read_Content_Invoice')?['d']?['" + name + "']"
        expected = h + "?['" + key + "']"
        if name in ("InvoiceDate", "DueDate"):
            # SharePoint date-only fields return a timestamp; null stays null.
            unchanged.append("equals(take(coalesce(" + actual + ",''),10),coalesce(" + expected + ",''))")
        elif name not in ("NetAmount", "TaxAmount", "GrossAmount"):
            unchanged.append("equals(coalesce(" + actual + ",''),coalesce(" + expected + ",''))")
        else:
            unchanged.append("equals(" + actual + "," + expected + ")")
    actions["Write_Invoice_Only_If_New"] = condition("@not(and(" + ",".join(unchanged) + "))",
        write_actions, after=("Read_Content_Invoice",))
    actions["Set_Invoice_Completed"]["runAfter"] = {"Write_Invoice_Only_If_New": ["Succeeded"]}
    return actions


def receive_content():
    q = "body('Read_Processing_Claim')?['d']"
    result = "body('Parse_Content_Result')"
    folder = "concat('" + pdf.SERVER + "/Jobs/'," + q + "?['LegacyJobKey'])"
    current = "first(body('Read_Content_Current_Source')?['value'])"
    same_version = ("and(equals(ticks(" + current + "?['Modified']),"
                    "ticks(" + q + "?['SourceModified'])),equals(" + current +
                    "?['FileRef']," + q + "?['StagedSourcePath']),equals(" + current + "?['FSObjType'],0))")
    hash_remainder = "coalesce(" + result + "?['sha256'],'')"
    for digit in "0123456789abcdef":
        hash_remainder = "replace(" + hash_remainder + ",'" + digit + "','')"
    return {
        "Validate_Content_Job_Key": guard(
            "@equals(" + q + "?['LegacyJobKey'],toLower(concat(" + q +
            "?['SourceUniqueId'],'-',string(ticks(" + q + "?['SourceModified'])))))",
            "CONTENT_REQUEST_JOB_KEY_INVALID"),
        "Keep_Content_Job": pdf.variable("ProcessorJob", "@" + q + "?['LegacyJobKey']",
                                         after=("Validate_Content_Job_Key",)),
        "Read_Content_Current_Source": sp_http(paired.SOURCE, "GET",
            "_api/web/lists(guid'@{" + q + "?['SourceLibraryId']}')/items"
            "?$select=Id,UniqueId,Modified,FSObjType,FileRef,FileLeafRef,File/Length,File/TimeLastModified"
            "&$expand=File&$filter=Id eq @{" + q + "?['SourceItemId']}&$top=2",
            after=("Keep_Content_Job",)),
        "Check_Content_Current_Source": guard(
            "@and(equals(length(body('Read_Content_Current_Source')?['value']),1),"
            "equals(toLower(first(body('Read_Content_Current_Source')?['value'])?['UniqueId']),"
            "toLower(" + q + "?['SourceUniqueId'])))", "CONTENT_CURRENT_SOURCE_MISSING_OR_CHANGED",
            ("Read_Content_Current_Source",)),
        "Find_Content_Result": sp_http(ERP_SITE, "GET",
            "_api/web/GetFolderByServerRelativeUrl('@{" + folder + "}')/Files"
            "?$select=Name,Length&$filter=Name eq 'result.json'", after=("Check_Content_Current_Source",)),
        "Content_Result_Available": condition("@not(empty(body('Find_Content_Result')?['value']))", {
            "Validate_Content_Result_Size": guard(
                "@lessOrEquals(int(first(body('Find_Content_Result')?['value'])?['Length']),1048576)",
                "CONTENT_RESULT_TOO_LARGE"),
            "Read_Content_Result": pdf.sp_operation("GetFileContentByPath", {
                "dataset": ERP_SITE, "path": "@replace(concat(" + folder + ",'/result.json'),"
                "'/sites/HoustonOperationsERP','')", "inferContentType": False,
            }, after=("Validate_Content_Result_Size",)),
            "Parse_Content_Result": {"type": "ParseJson", "runAfter": {"Read_Content_Result": ["Succeeded"]},
                "inputs": {"content": "@json(base64ToString(body('Read_Content_Result')?['$content']))",
                           "schema": content_result_schema()}},
            "Check_Content_Result_Job": guard(
                "@equals(" + result + "?['jobId']," + q + "?['LegacyJobKey'])",
                "CONTENT_RESULT_JOB_MISMATCH", ("Parse_Content_Result",)),
                "Validate_Content_Provenance": guard(
                    "@or(equals(" + result + "?['outcome'],'WORKER_FAILED'),"
                    "and(equals(" + result + "?['schemaVersion'],'" + CONTENT_PROTOCOL + "'),"
                    "equals(" + result + "?['projectNumber']," + q + "?['ProjectNumber']),"
                    "equals(" + result + "?['documentFamily']," + q + "?['DocumentFamily']),"
                    "equals(length(coalesce(" + result + "?['sha256'],'')),64),"
                    "equals(" + hash_remainder + ",''),"
                    "equals(ticks(" + result + "?['sourceModified']),ticks(" + q + "?['SourceModified'])),"
                    "equals(" + result + "?['sourcePath']," + q + "?['StagedSourcePath'])))",
                    "CONTENT_RESULT_PROVENANCE_MISMATCH", ("Check_Content_Result_Job",)),
                "Set_Content_Review": pdf.variable("ProcessorStatus",
                        "@if(not(" + same_version + "),'SUPERSEDED',if(equals(" +
                        result + "?['outcome'],'WORKER_FAILED'),'FAILED',"
                        + result + "?['outcome']))", after=("Validate_Content_Provenance",)),
                "Set_Content_Review_Message": pdf.variable("ProcessorMessage",
                    "@if(equals(variables('ProcessorStatus'),'SUPERSEDED'),"
                    "'Source changed since snapshot; no historical business overwrite.',"
                    + result + "?['message'])", after=("Set_Content_Review",)),
                "Route_Content_Writes": condition(
                    "@and(equals(variables('ProcessorStatus'),'READY'),"
                    "equals(" + q + "?['DocumentFamily'],'PURCHASE_REQUISITION'))",
                    import_pr(), after=("Set_Content_Review_Message",)),
                "Route_Invoice_Writes": condition(
                    "@and(equals(variables('ProcessorStatus'),'READY'),"
                    "equals(" + q + "?['DocumentFamily'],'INVOICE'))", import_invoice(),
                    after=("Route_Content_Writes",)),
        }, {
            "Set_Still_Waiting": pdf.variable("ProcessorStatus",
                "@if(" + same_version + ",'WAITING_CONTENT','SUPERSEDED')"),
            "Set_Still_Waiting_Message": pdf.variable("ProcessorMessage",
                "@if(equals(variables('ProcessorStatus'),'SUPERSEDED'),"
                "'Source changed since snapshot; await a new request.',"
                "'No committed content result yet; inspect workstation worker if delayed.')",
                after=("Set_Still_Waiting",)),
        }, after=("Find_Content_Result",)),
    }


SELECTED = "union(body('Read_Priority_Requests')?['value'],body('Read_Pending_Requests')?['value'])"


def prioritize_and_supersede(actions):
    """Select business-route rows first and retire stale queued versions cheaply.

    Both reads lead with the indexed Status column. Business families come
    first so PO/PR/invoice work is not held behind the metadata-only backlog.
    An older PENDING row whose file already has a newer PENDING version is set
    to SUPERSEDED with one exact-ETag write before the claim loop; the source
    is not read and nothing is registered for it, the same result the
    source-version check reaches. The claim loop skips retired rows.
    """
    business = " or ".join("DocumentFamily eq '" + f + "'" for f in BUSINESS_FAMILIES)
    other = " and ".join("DocumentFamily ne '" + f + "'" for f in BUSINESS_FAMILIES)
    actions["Read_Priority_Requests"] = get(QUEUE,
        "?$filter=(Status eq 'PENDING' or Status eq 'WAITING_CONTENT') and (" + business + ")"
        "&$orderby=LastCheckedAt asc,Id asc&$top=" + str(PRIORITY_BATCH))
    actions["Read_Priority_Requests"]["runAfter"] = {
        "Sync_Waiting_Requests": ["Succeeded", "Failed", "TimedOut"],
    }
    actions["Read_Pending_Requests"] = get(QUEUE,
        "?$filter=Status eq 'PENDING' and " + other +
        "&$orderby=LastCheckedAt asc,Id asc&$top=" + str(GENERAL_BATCH),
        after=("Read_Priority_Requests",))
    actions["Initialize_RetiredRequestIds"] = pdf.init(
        "RetiredRequestIds", [], "array", after=("Read_Pending_Requests",))
    row = "items('Retire_Stale_Requests')"
    newer = "body('Find_Newer_Queued_Version')?['value']"
    stale = "body('Read_Stale_Request')?['d']"
    actions["Retire_Stale_Requests"] = foreach("@" + SELECTED, {
        "Find_Newer_Queued_Version": get(QUEUE,
            "?$select=Id,Title,SourceModified&$filter=Status eq 'PENDING' and SourceRecordKey eq '@{replace("
            + row + "?['SourceRecordKey'],'''','''''')}' and Id gt @{" + row + "?['Id']}"
            "&$orderby=Id desc&$top=1"),
        "Check_Newer_Version": condition(
            "@and(equals(" + row + "?['Status'],'PENDING'),equals(length(" + newer + "),1),"
            "greater(ticks(coalesce(first(" + newer + ")?['SourceModified'],'1900-01-01T00:00:00Z')),"
            "ticks(" + row + "?['SourceModified'])))", {
                "Read_Stale_Request": sp_http(ERP_SITE, "GET", uri(QUEUE, "(@{" + row + "?['Id']})"),
                                              headers={"Accept": "application/json;odata=verbose"}),
                "Check_Stale_Request_Unclaimed": condition(
                    "@and(equals(" + stale + "?['Status'],'PENDING'),empty(" + stale + "?['RunOwner']),"
                    "equals(" + stale + "?['SourceRecordKey']," + row + "?['SourceRecordKey']))", {
                        "Supersede_Stale_Request": merge(QUEUE, "@{" + row + "?['Id']}", {
                            "Status": "SUPERSEDED", "RunOwner": "", "ProcessorVersion": DISPATCHER_VERSION,
                            "LastCheckedAt": "@utcNow()",
                            "LastError": "@concat('Superseded by newer queued version ',first(" + newer +
                                         ")?['Title'],'. Older version not read or registered.')",
                        }, "@" + stale + "?['__metadata']?['etag']"),
                        "Record_Retired_Request": {
                            "runAfter": {"Supersede_Stale_Request": ["Succeeded"]},
                            "type": "AppendToArrayVariable",
                            "inputs": {"name": "RetiredRequestIds", "value": "@" + row + "?['Id']"},
                        },
                    }, after=("Read_Stale_Request",)),
            }, after=("Find_Newer_Queued_Version",)),
    }, after=("Initialize_RetiredRequestIds",))
    actions["Select_Unretired_Requests"] = query("@" + SELECTED,
        "@not(contains(variables('RetiredRequestIds'),item()?['Id']))", after=("Retire_Stale_Requests",))
    actions["Process_Requests"]["foreach"] = "@body('Select_Unretired_Requests')"
    actions["Process_Requests"]["runAfter"] = {"Select_Unretired_Requests": ["Succeeded"]}


def dispatcher_definition():
    q = "items('Process_Requests')"
    read = "body('Read_Processing_Claim')?['d']"
    work = {"Resume_Or_Stage": condition(
        "@equals(body('Read_Processing_Claim')?['d']?['Status'],'WAITING_CONTENT')",
        receive_content(), process_request())}
    actions = {
        "Initialize_ProcessorStatus": pdf.init("ProcessorStatus", "@string('')", "string"),
        "Initialize_ProcessorMessage": pdf.init("ProcessorMessage", "@string('')", "string",
                                               after=("Initialize_ProcessorStatus",)),
        "Initialize_ProcessorJob": pdf.init("ProcessorJob", "@string('')", "string",
                                           after=("Initialize_ProcessorMessage",)),
        "Initialize_ProcessorPath": pdf.init("ProcessorPath", "@string('')", "string",
                                            after=("Initialize_ProcessorJob",)),
        "Read_Pending_Requests": get(QUEUE,
            "?$filter=(Status eq 'PENDING' or Status eq 'WAITING_CONTENT')"
            "&$orderby=LastCheckedAt asc,Id asc&$top=3",
                                    after=("Sync_Waiting_Requests",)),
        "Process_Requests": foreach("@body('Read_Pending_Requests')?['value']", {
            "Read_Processing_Claim": get(QUEUE, "(@{items('Process_Requests')?['Id']})") | {
                "inputs": get(QUEUE, "(@{items('Process_Requests')?['Id']})")["inputs"] | {
                    "parameters": get(QUEUE, "(@{items('Process_Requests')?['Id']})")["inputs"]["parameters"] | {
                        "parameters/headers": {"Accept": "application/json;odata=verbose"}}}},
            "Validate_Processing_Claim": guard(
                "@and(contains(createArray('PENDING','WAITING_CONTENT')," + read +
                "?['Status']),empty(" + read + "?['RunOwner']),"
                "not(empty(" + read + "?['__metadata']?['etag'])))", "PROCESSING_ALREADY_CLAIMED",
                ("Read_Processing_Claim",)),
            "Claim_Processing_Request": merge(QUEUE, "@{" + q + "?['Id']}", {
                "Status": "PROCESSING", "RunOwner": "@workflow()?['run']?['name']",
            }, "@" + read + "?['__metadata']?['etag']", ("Validate_Processing_Claim",)),
            "Reset_Processor_Status": pdf.variable("ProcessorStatus", "FAILED", after=("Claim_Processing_Request",)),
            "Reset_Processor_Message": pdf.variable("ProcessorMessage",
                "Processing failed; inspect Process_Document scope.", after=("Reset_Processor_Status",)),
            "Reset_Processor_Job": pdf.variable("ProcessorJob", "@string('')", after=("Reset_Processor_Message",)),
            "Reset_Processor_Path": pdf.variable("ProcessorPath",
                "@coalesce(body('Read_Processing_Claim')?['d']?['StagedSourcePath'],'')",
                after=("Reset_Processor_Job",)),
            "Process_Document": {"type": "Scope", "runAfter": {"Reset_Processor_Path": ["Succeeded"]},
                                 "actions": work},
            "Read_Processing_Release": sp_http(ERP_SITE, "GET", uri(QUEUE, "(@{" + q + "?['Id']})"),
                headers={"Accept": "application/json;odata=verbose"}) | {
                    "runAfter": {"Process_Document": ["Succeeded", "Failed", "TimedOut"]}},
            "Validate_Processing_Release": guard(
                "@and(equals(body('Read_Processing_Release')?['d']?['RunOwner'],workflow()?['run']?['name']),"
                "equals(body('Read_Processing_Release')?['d']?['Status'],'PROCESSING'))",
                "PROCESSING_OWNER_CHANGED", ("Read_Processing_Release",)),
            "Finish_Processing_Request": merge(QUEUE, "@{" + q + "?['Id']}", {
                "Status": "@if(equals(actions('Process_Document')?['status'],'Succeeded'),"
                          "variables('ProcessorStatus'),'FAILED')",
                "RunOwner": "", "LegacyJobKey": "@variables('ProcessorJob')", "ProcessorVersion": DISPATCHER_VERSION,
                "LastCheckedAt": "@utcNow()",
                "StagedSourcePath": "@variables('ProcessorPath')",
                "LastError": "@if(equals(actions('Process_Document')?['status'],'Succeeded'),"
                             "variables('ProcessorMessage'),take(string(result('Process_Document')),50000))",
            }, "@body('Read_Processing_Release')?['d']?['__metadata']?['etag']",
                ("Validate_Processing_Release",)),
            "Surface_Processing_Failure": guard(
                "@equals(actions('Process_Document')?['status'],'Succeeded')",
                "DOCUMENT_PROCESSING_FAILED_SEE_QUEUE", ("Finish_Processing_Request",)),
        }, after=("Read_Pending_Requests",)),
        "Dispatch_Summary": compose({
            "version": DISPATCHER_VERSION, "selected": "@length(" + SELECTED + ")",
            "priority": "@length(body('Read_Priority_Requests')?['value'])",
            "superseded": "@length(variables('RetiredRequestIds'))",
            "note": "REGISTERED is metadata only. WAITING_WORKER is not business-line completion.",
        }, after=("Process_Requests",)),
    }
    actions["Read_Waiting_Requests"] = get(
        QUEUE, "?$filter=Status eq 'WAITING_WORKER'&$orderby=LastCheckedAt asc,Id asc&$top=3",
        after=("Initialize_ProcessorPath",))
    waiting = "items('Sync_Waiting_Requests')"
    actions["Sync_Waiting_Requests"] = foreach("@body('Read_Waiting_Requests')?['value']", {
        "Read_Waiting_Owner": sp_http(ERP_SITE, "GET", uri(QUEUE, "(@{" + waiting + "?['Id']})"),
                                     headers={"Accept": "application/json;odata=verbose"}),
        "Validate_Waiting_Owner": guard(
            "@and(equals(body('Read_Waiting_Owner')?['d']?['Status'],'WAITING_WORKER'),"
            "empty(body('Read_Waiting_Owner')?['d']?['RunOwner']))",
            "WAITING_REQUEST_CHANGED", ("Read_Waiting_Owner",)),
        "Rotate_Before_Outcome_Read": merge(QUEUE, "@{" + waiting + "?['Id']}",
            {"LastCheckedAt": "@utcNow()"},
            "@body('Read_Waiting_Owner')?['d']?['__metadata']?['etag']",
            ("Validate_Waiting_Owner",)),
        "Read_Rotated_Waiting_Owner": sp_http(ERP_SITE, "GET", uri(QUEUE, "(@{" + waiting + "?['Id']})"),
            headers={"Accept": "application/json;odata=verbose"}, after=("Rotate_Before_Outcome_Read",)),
        "Validate_Rotated_Waiting_Owner": guard(
            "@and(equals(body('Read_Rotated_Waiting_Owner')?['d']?['Status'],'WAITING_WORKER'),"
            "empty(body('Read_Rotated_Waiting_Owner')?['d']?['RunOwner']))",
            "WAITING_REQUEST_CHANGED_DURING_POLL", ("Read_Rotated_Waiting_Owner",)),
        "Read_Worker_Outcome": find_unique(pdf.QUEUE, waiting + "?['LegacyJobKey']",
            "Id,Title,JobState,ResultMessage,SourceUniqueId,ProjectNumber",
            ("Validate_Rotated_Waiting_Owner",)),
        "Validate_Worker_Outcome_Count": guard(
            "@equals(length(body('Read_Worker_Outcome')?['value']),1)",
            "LINKED_PDF_JOB_MISSING_OR_DUPLICATE", ("Read_Worker_Outcome",)),
        "Validate_Worker_Outcome_Identity": guard(
            "@and(equals(toLower(replace(first(body('Read_Worker_Outcome')?['value'])?['SourceUniqueId'],'-','')),"
            "toLower(replace(" + waiting + "?['SourceUniqueId'],'-',''))),"
            "equals(first(body('Read_Worker_Outcome')?['value'])?['ProjectNumber'],"
            + waiting + "?['ProjectNumber']))", "LINKED_PDF_JOB_IDENTITY_MISMATCH",
            ("Validate_Worker_Outcome_Count",)),
        "Sync_Terminal_Worker_Outcome": condition(
            "@contains(createArray('Imported','WorkerFailed','Rejected'),"
            "first(body('Read_Worker_Outcome')?['value'])?['JobState'])", {
                "Save_Worker_Outcome": merge(QUEUE, "@{" + waiting + "?['Id']}", {
                    "Status": "@if(equals(first(body('Read_Worker_Outcome')?['value'])?['JobState'],"
                              "'Imported'),'NEEDS_REVIEW','FAILED')",
                    "LastCheckedAt": "@utcNow()",
                    "LastError": "@concat('PO evidence only; no PO Lines publication. ',"
                                 "coalesce(first(body('Read_Worker_Outcome')?['value'])?['ResultMessage'],''))",
                }, "@body('Read_Rotated_Waiting_Owner')?['d']?['__metadata']?['etag']"),
            }, after=("Validate_Worker_Outcome_Identity",)),
    }, after=("Read_Waiting_Requests",))
    current_waiting = "body('Read_Rotated_Waiting_Owner')?['d']"
    actions["Sync_Waiting_Requests"]["actions"]["Read_Worker_Outcome"] = find_unique(
        pdf.QUEUE, current_waiting + "?['LegacyJobKey']",
        "Id,Title,JobState,ResultMessage,SourceUniqueId,SourceModified,ProjectNumber",
        ("Validate_Rotated_Waiting_Owner",))
    outcome_check = actions["Sync_Waiting_Requests"]["actions"]["Validate_Worker_Outcome_Identity"]
    outcome_check["expression"] = replace_values(outcome_check["expression"], {waiting: current_waiting})
    outcome_check["expression"] = "@and(" + outcome_check["expression"][1:] + (
        ",equals(ticks(first(body('Read_Worker_Outcome')?['value'])?['SourceModified']),"
        "ticks(" + current_waiting + "?['SourceModified'])))")
    actions["Read_Pending_Requests"]["runAfter"] = {
        "Sync_Waiting_Requests": ["Succeeded", "Failed", "TimedOut"],
    }
    actions["Check_Waiting_Sync_Succeeded"] = guard(
        "@equals(actions('Sync_Waiting_Requests')?['status'],'Succeeded')",
        "WORKER_STATUS_SYNC_FAILED_SEE_RUN_HISTORY", ("Process_Requests",))
    actions["Dispatch_Summary"]["runAfter"] = {"Check_Waiting_Sync_Succeeded": ["Succeeded"]}
    prioritize_and_supersede(actions)
    definition = paired.manual(actions)
    definition["triggers"] = {"Recurrence": {
        "type": "Recurrence", "runtimeConfiguration": {"concurrency": {"runs": 1}},
        "recurrence": {"frequency": "Hour", "interval": 1},
    }}
    definition["contentVersion"] = DISPATCHER_VERSION + ".0"
    return definition


def read_package(path):
    with zipfile.ZipFile(path) as z:
        definitions = [n for n in z.namelist() if n.endswith("/definition.json")]
        if len(definitions) != 1:
            raise ValueError("Expected exactly one flow in saved export: " + str(path))
        return json.loads(z.read(definitions[0]).decode("utf-8-sig"))["properties"]["definition"]


def worker_update():
    return r'''$ErrorActionPreference = "Stop"
if ($env:OS -ne "Windows_NT") { throw "Run this worker-only update on the existing Windows worker PC." }
$root = Join-Path $env:LOCALAPPDATA "NesscoERP\po-automation"
$worker = Join-Path $root "po_automation_worker.py"
$python = Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $worker -PathType Leaf) -or
    -not (Test-Path -LiteralPath $python -PathType Leaf)) {
    throw "Existing ERP PDF worker/environment not found. This is an update, not an installer."
}
$source = @'
__WORKER__
'@
$content = @'
__CONTENT__
'@
$encoding = New-Object System.Text.UTF8Encoding($false)
$source = $source.TrimEnd() + "`n"
if ([IO.File]::ReadAllText($worker).Replace("`r`n", "`n") -eq $source -and
    (Test-Path -LiteralPath (Join-Path $root "document_content.py")) -and
    [IO.File]::ReadAllText((Join-Path $root "document_content.py")).Replace("`r`n", "`n") -eq ($content.TrimEnd() + "`n")) {
    Write-Host "Worker already current; no task, state or configuration changes."
    return
}
$taskName = "Nessco ERP PDF Worker"
$task = Get-ScheduledTask -TaskName $taskName -ErrorAction Stop
if ($task.Description -ne "Managed by Nessco ERP PDF Automation installer") {
    throw "Task identity differs; refusing to alter another worker."
}
$wasDisabled = $task.State -eq "Disabled"
$temporary = $worker + ".processors.new"
if (Test-Path -LiteralPath $temporary) { throw "Pending worker update file exists: $temporary" }
try {
    if (-not $wasDisabled) { $null = Disable-ScheduledTask -TaskName $taskName }
    if ((Get-ScheduledTask -TaskName $taskName).State -eq "Running") {
        throw "Worker is running. Let it finish, then retry; no running process will be stopped."
    }
    $scheduler = New-Object -ComObject "Schedule.Service"
    $scheduler.Connect()
    if ($scheduler.GetFolder("\").GetTask($taskName).GetInstances(0).Count -gt 0) {
        throw "A worker task instance is still active; wait for it to finish."
    }
    [IO.File]::WriteAllText($temporary, $source, $encoding)
    & $python -c "import ast,pathlib,sys; import pymupdf; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))" $temporary
    if ($LASTEXITCODE -ne 0) { throw "New worker validation failed; installed worker unchanged." }
    $hash = (Get-FileHash -LiteralPath $worker -Algorithm SHA256).Hash
    $backup = $worker + ".before-processors-" + $hash.Substring(0, 12) + ".bak"
    if (-not (Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $worker -Destination $backup }
    if ((Get-FileHash -LiteralPath $backup -Algorithm SHA256).Hash -ne $hash) {
        throw "Worker backup verification failed."
    }
    $contentPath = Join-Path $root "document_content.py"
    $contentTemporary = $contentPath + ".processors.new"
    if (Test-Path -LiteralPath $contentTemporary) { throw "Pending content module update exists." }
    try {
        [IO.File]::WriteAllText($contentTemporary, ($content.TrimEnd() + "`n"), $encoding)
        & $python -c "import ast,pathlib,sys; ast.parse(pathlib.Path(sys.argv[1]).read_text(encoding='utf-8'))" $contentTemporary
        if ($LASTEXITCODE -ne 0) { throw "Content parser syntax validation failed." }
        if (Test-Path -LiteralPath $contentPath) {
            $contentHash = (Get-FileHash -LiteralPath $contentPath -Algorithm SHA256).Hash
            $contentBackup = $contentPath + ".before-processors-" + $contentHash.Substring(0,12) + ".bak"
            if (-not (Test-Path -LiteralPath $contentBackup)) {
                Copy-Item -LiteralPath $contentPath -Destination $contentBackup
            }
            if ((Get-FileHash -LiteralPath $contentBackup -Algorithm SHA256).Hash -ne $contentHash) {
                throw "Content module backup verification failed."
            }
            [IO.File]::Replace($contentTemporary, $contentPath, $null)
        }
        else { [IO.File]::Move($contentTemporary, $contentPath) }
    }
    finally {
        if (Test-Path -LiteralPath $contentTemporary) { Remove-Item -LiteralPath $contentTemporary }
    }
    [IO.File]::Replace($temporary, $worker, $null)
    Write-Host "Worker updated for document processing and bounded sync wait. Existing schedule, runner, state and sync path preserved."
}
finally {
    if (Test-Path -LiteralPath $temporary) { Remove-Item -LiteralPath $temporary }
    if (-not $wasDisabled) { $null = Enable-ScheduledTask -TaskName $taskName }
}
'''.replace("__WORKER__", (ROOT / "po_automation_worker.py").read_text().rstrip()).replace(
        "__CONTENT__", (ROOT / "document_content.py").read_text().rstrip())


def tracker_consumer(original, version=VERSION):
    """Preserve the verified Excel connection/importer, bind one queued file."""
    definition = copy.deepcopy(original)
    root = definition["actions"]
    if set(root) != {"Initialize_Failed_Projects", "Initialize_Stop_Reason", "Project_Config",
                     "List_Schema", "Ensure_Lists", "Import_Projects", "Check_Failures"}:
        raise ValueError("Tracker export differs from the verified contract; inspect before adapting.")
    q = "body('Read_Tracker_Claim')?['d']"
    source_uri = ("_api/web/lists(guid'@{" + q + "?['SourceLibraryId']}')/items"
        "?$select=Id,UniqueId,Modified,FSObjType,FileRef,FileLeafRef,File/Length,File/TimeLastModified"
        "&$expand=File&$filter=Id eq @{" + q + "?['SourceItemId']}&$top=2")
    root["Read_Tracker_Requests"] = get(QUEUE,
        "?$filter=Status eq 'WAITING_TRACKER'&$orderby=LastCheckedAt asc,Id asc&$top=1",
        ("Initialize_Stop_Reason",))
    root["Has_Tracker_Request"] = condition("@empty(body('Read_Tracker_Requests')?['value'])", {
        "No_Tracker_Work": {"type": "Terminate", "runAfter": {}, "inputs": {"runStatus": "Succeeded"}},
    }, after=("Read_Tracker_Requests",))
    root["Read_Tracker_Claim"] = sp_http(ERP_SITE, "GET", uri(QUEUE,
        "(@{first(body('Read_Tracker_Requests')?['value'])?['Id']})"),
        headers={"Accept": "application/json;odata=verbose"}, after=("Has_Tracker_Request",))
    root["Check_Tracker_Claim"] = guard(
        "@and(equals(" + q + "?['Status'],'WAITING_TRACKER'),empty(" + q + "?['RunOwner']),"
        "isInt(" + q + "?['SourceItemId']))", "TRACKER_ALREADY_OWNED", ("Read_Tracker_Claim",))
    root["Read_Tracker_Initial_Claim"] = root.pop("Read_Tracker_Claim")
    root["Check_Tracker_Claim"] = replace_values(
        root["Check_Tracker_Claim"], {"Read_Tracker_Claim": "Read_Tracker_Initial_Claim"})
    root["Check_Tracker_Claim"]["runAfter"] = {"Read_Tracker_Initial_Claim": ["Succeeded"]}
    initial = "body('Read_Tracker_Initial_Claim')?['d']"
    root["Rotate_Tracker_Request"] = merge(QUEUE, "@{" + initial + "?['Id']}",
        {"LastCheckedAt": "@utcNow()"}, "@" + initial + "?['__metadata']?['etag']",
        ("Check_Tracker_Claim",))
    root["Read_Tracker_Claim"] = sp_http(ERP_SITE, "GET", uri(QUEUE, "(@{" + initial + "?['Id']})"),
        headers={"Accept": "application/json;odata=verbose"}, after=("Rotate_Tracker_Request",))
    root["Check_Tracker_Current_Owner"] = guard(
        "@and(equals(" + q + "?['Status'],'WAITING_TRACKER'),empty(" + q + "?['RunOwner']))",
        "TRACKER_OWNER_CHANGED_DURING_POLL", ("Read_Tracker_Claim",))
    root["Validate_Tracker_Library"] = query(paired.specs(),
        "@and(equals(item()?['id']," + q + "?['SourceLibraryId']),"
        "equals(item()?['root']," + q + "?['SourceLibraryRoot']))", after=("Check_Tracker_Current_Owner",))
    root["Check_Tracker_Library"] = guard(
        "@and(equals(length(body('Validate_Tracker_Library')),1),"
        "equals(" + q + "?['SourceRecordKey'],concat("
        "first(body('Validate_Tracker_Library'))?['scope']," + q + "?['SourceItemId'])))",
        "TRACKER_LIBRARY_OR_KEY_MISMATCH", ("Validate_Tracker_Library",))
    root["Read_Queued_Tracker_Source"] = sp_http(paired.SOURCE, "GET", source_uri,
                                               after=("Check_Tracker_Library",))
    root["Check_Queued_Tracker_Source"] = guard(
        "@and(equals(length(body('Read_Queued_Tracker_Source')?['value']),1),"
        "equals(toLower(first(body('Read_Queued_Tracker_Source')?['value'])?['UniqueId']),"
        "toLower(" + q + "?['SourceUniqueId'])),"
        "contains(toLower(first(body('Read_Queued_Tracker_Source')?['value'])?['FileLeafRef']),'po tracker'),"
        "endsWith(toLower(first(body('Read_Queued_Tracker_Source')?['value'])?['FileLeafRef']),'.xlsx'),"
        "startsWith(first(body('Read_Queued_Tracker_Source')?['value'])?['FileRef'],"
        "concat('/sites/SystemsIntegrationProjects/'," + q + "?['SourceLibraryRoot'],'/',"
        + q + "?['ProjectNumber'],' ')))",
        "TRACKER_SOURCE_IDENTITY_MISMATCH", ("Read_Queued_Tracker_Source",))
    root["Tracker_Source_Superseded"] = condition(
        "@not(equals(ticks(first(body('Read_Queued_Tracker_Source')?['value'])?['Modified']),"
        "ticks(" + q + "?['SourceModified'])))", {
            "Record_Tracker_Superseded": merge(QUEUE, "@{" + q + "?['Id']}",
                {"Status": "SUPERSEDED", "LastError": "Tracker changed; awaiting a newer intake event."},
                "@" + q + "?['__metadata']?['etag']"),
            "End_Superseded_Tracker": {"type": "Terminate",
                "runAfter": {"Record_Tracker_Superseded": ["Succeeded"]},
                "inputs": {"runStatus": "Succeeded"}},
        }, after=("Check_Queued_Tracker_Source",))
    root["Claim_Tracker_Request"] = merge(QUEUE, "@{" + q + "?['Id']}", {
        "Status": "PROCESSING", "RunOwner": "@workflow()?['run']?['name']"},
        "@" + q + "?['__metadata']?['etag']", ("Tracker_Source_Superseded",))
    root["Project_Config"] = compose([{
        "projectNumber": "@" + q + "?['ProjectNumber']",
        "trackerFolder": "@join(take(split(first(body('Read_Queued_Tracker_Source')?['value'])?['FileRef'],'/'),"
        "sub(length(split(first(body('Read_Queued_Tracker_Source')?['value'])?['FileRef'],'/')),1)),'/')",
    }], after=("Tracker_Source_Superseded",))
    root["Claim_Tracker_Request"]["runAfter"] = {"Ensure_Lists": ["Succeeded"]}
    root["Import_Projects"]["runAfter"] = {"Claim_Tracker_Request": ["Succeeded"]}
    reset_reason = root["Import_Projects"]["actions"].get("Reset_Stop_Reason")
    if (not reset_reason or reset_reason.get("type") != "SetVariable" or
            reset_reason.get("inputs", {}).get("name") != "StopReason"):
        raise ValueError("Tracker import reset action differs from the verified contract.")
    reset_reason["inputs"]["value"] = "@string('')"
    imp = root["Import_Projects"]["actions"]["Import_Project"]["actions"]
    for name in ("List_Tracker_Files", "Filter_Tracker_Files", "Check_Tracker_Found"):
        imp.pop(name)
    imp["Newest_Tracker"] = compose({
        "Name": "@first(body('Read_Queued_Tracker_Source')?['value'])?['FileLeafRef']",
        "ServerRelativeUrl": "@first(body('Read_Queued_Tracker_Source')?['value'])?['FileRef']",
    })
    imp["Read_Tracker_Before_Copy"] = sp_http(paired.SOURCE, "GET", source_uri,
                                             after=("Get_Source_Tracker_Metadata",))
    version_matches = (
        "@and(equals(length(body('{action}')?['value']),1),"
        "equals(first(body('{action}')?['value'])?['UniqueId']," + q + "?['SourceUniqueId']),"
        "equals(ticks(first(body('{action}')?['value'])?['Modified']),ticks(" + q + "?['SourceModified'])),"
        "equals(ticks(first(body('{action}')?['value'])?['File']?['TimeLastModified']),"
        "ticks(first(body('Read_Queued_Tracker_Source')?['value'])?['File']?['TimeLastModified'])),"
        "equals(int(first(body('{action}')?['value'])?['File']?['Length']),"
        "int(first(body('Read_Queued_Tracker_Source')?['value'])?['File']?['Length'])),"
        "equals(first(body('{action}')?['value'])?['FileRef'],"
        "first(body('Read_Queued_Tracker_Source')?['value'])?['FileRef']))")
    imp["Check_Tracker_Before_Copy"] = guard(
        version_matches.replace("{action}", "Read_Tracker_Before_Copy"),
        "TRACKER_CHANGED_BEFORE_COPY", ("Read_Tracker_Before_Copy",))
    imp["Copy_Tracker_To_Staging"]["runAfter"] = {"Check_Tracker_Before_Copy": ["Succeeded"]}
    imp["Read_Tracker_After_Copy"] = sp_http(paired.SOURCE, "GET", source_uri,
                                            after=("Get_Staging_Copy_Metadata",))
    imp["Check_Tracker_After_Copy"] = guard(
        "@and(" + version_matches.replace("{action}", "Read_Tracker_After_Copy")[1:] +
        ",equals(int(body('Get_Staging_Copy_Metadata')?['Size']),"
        "int(first(body('Read_Queued_Tracker_Source')?['value'])?['File']?['Length'])))",
        "TRACKER_CHANGED_DURING_COPY", ("Read_Tracker_After_Copy",))
    imp["Run_PO_Tracker_Script"]["runAfter"] = {"Check_Tracker_After_Copy": ["Succeeded"]}
    root["Read_Tracker_Release"] = sp_http(ERP_SITE, "GET", uri(QUEUE, "(@{" + q + "?['Id']})"),
        headers={"Accept": "application/json;odata=verbose"})
    root["Read_Tracker_Release"]["runAfter"] = {"Import_Projects": ["Succeeded", "Failed", "TimedOut"]}
    root["Check_Tracker_Release"] = guard(
        "@and(equals(body('Read_Tracker_Release')?['d']?['RunOwner'],workflow()?['run']?['name']),"
        "equals(body('Read_Tracker_Release')?['d']?['Status'],'PROCESSING'))",
        "TRACKER_RELEASE_OWNER_CHANGED", ("Read_Tracker_Release",))
    root["Finish_Tracker_Request"] = merge(QUEUE, "@{" + q + "?['Id']}", {
        "Status": "@if(and(equals(actions('Import_Projects')?['status'],'Succeeded'),"
        "empty(variables('FailedProjects'))),'COMPLETED','FAILED')",
        "RunOwner": "", "LastCheckedAt": "@utcNow()",
        "LastError": "@if(and(equals(actions('Import_Projects')?['status'],'Succeeded'),"
        "empty(variables('FailedProjects'))),'Tracker importer completed; see ERP Import Runs.',"
        "take(string(result('Import_Projects')),50000))",
    }, "@body('Read_Tracker_Release')?['d']?['__metadata']?['etag']", ("Check_Tracker_Release",))
    root["Check_Failures"]["runAfter"] = {"Finish_Tracker_Request": ["Succeeded"]}
    root["Surface_Tracker_Failure"] = guard(
        "@and(equals(actions('Import_Projects')?['status'],'Succeeded'),empty(variables('FailedProjects')))",
        "TRACKER_IMPORT_FAILED_SEE_QUEUE", ("Check_Failures",))
    definition["triggers"] = pdf.definition({}, 60)["triggers"]
    definition["contentVersion"] = version + ".0"
    return definition


def build_tracker_update(procurement_export, directory):
    """Build only the tracker consumer Update package; never rebuild handoffs."""
    if directory.resolve() in (ROOT.resolve(), (ROOT / "packages/releases").resolve(),
                               (ROOT / "packages/exports").resolve()):
        raise ValueError("Build into a separate staging directory to preserve saved export identities.")
    donor = ROOT / "packages/archive" / f"ERP_Procurement_Tracker_Only_v{VERSION}.zip"
    if read_package(donor)["contentVersion"] != VERSION + ".0":
        raise ValueError("Tracker donor is not the imported v" + VERSION + " package; nothing built.")
    output = directory / f"ERP_Procurement_Tracker_Only_v{TRACKER_VERSION}.zip"
    definition = tracker_consumer(read_package(procurement_export), version=TRACKER_VERSION)
    paired.package(donor, output, definition,
                   f"ERP Procurement Import - queued tracker consumer v{TRACKER_VERSION}", update=True)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Corrupt staged Tracker package: " + output.name)
    if read_package(output) != definition:
        raise ValueError("Staged Tracker definition differs from the builder; nothing replaced.")
    return output


def build_worker_update(directory):
    """Build the worker-only Update without recreating the handoffs bundle."""
    if directory.resolve() in (ROOT.resolve(), (ROOT / "packages/releases").resolve(),
                               (ROOT / "packages/exports").resolve()):
        raise ValueError("Build into a separate staging directory to preserve release artifacts.")
    output = directory / f"ERP_Processor_Worker_Update_v{WORKER_VERSION}.zip"
    worker_name = f"ERP_Processor_Worker_Update_v{WORKER_VERSION}.ps1"
    worker_bytes = worker_update().encode("utf-8-sig")
    source_paths = (
        "tools/build_document_processors.py", "po_automation_worker.py",
        "document_content.py", "review_po_pdfs.py",
    )
    index = {
        "version": WORKER_VERSION,
        "tenantAccepted": False,
        "scope": "Worker-PC update only; no tenant or flow changes.",
        "workerUpdate": {worker_name: hashlib.sha256(worker_bytes).hexdigest()},
        "sources": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                    for name in source_paths},
    }
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(worker_name, worker_bytes)
        archive.writestr("PACKAGE_INDEX.json", json.dumps(index, indent=2))
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Corrupt staged worker package: " + output.name)
        stored_index = json.loads(archive.read("PACKAGE_INDEX.json"))
        if any(hashlib.sha256(archive.read(name)).hexdigest() != digest
               for name, digest in stored_index["workerUpdate"].items()):
            raise ValueError("Worker package checksum validation failed; nothing replaced.")
    return output


def build_dispatch_update(directory):
    """Update-only Dispatch package that keeps the imported v1.2.0 flow identity."""
    donor = ROOT / "packages/archive" / f"ERP_Processors_Dispatch_v{VERSION}.zip"
    if read_package(donor)["contentVersion"] != VERSION + ".0":
        raise ValueError("Dispatch donor is not the imported v" + VERSION + " package; nothing built.")
    output = directory / f"ERP_Processors_Dispatch_v{DISPATCHER_VERSION}.zip"
    definition = dispatcher_definition()
    paired.package(donor, output, definition,
                   f"ERP Processors Dispatch v{DISPATCHER_VERSION}", update=True)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Corrupt staged package: " + output.name)
    if read_package(output) != definition:
        raise ValueError("Staged Dispatch definition differs from the builder; nothing replaced.")
    return output


def reconciliation_rotation(definition, version=RECONCILIATION_VERSION):
    """Default AUTO runs take the least recently attempted unlocked library (ERR-0047).

    Claim and release both write the control row, so its Modified time moves on
    every attempted run, including one that does not advance the cursor.
    """
    definition = copy.deepcopy(definition)
    root = definition["actions"]
    roots = [entry["root"] for entry in paired.specs()]
    library = definition["triggers"]["manual"]["inputs"]["schema"]["properties"]["library"]
    single = "@equals(item()?['root'],coalesce(triggerBody()?['library'],'600000 Projects'))"
    if (library.get("enum") != roots or root["Source_Libraries"]["inputs"] != paired.specs() or
            root["Select_Source_Contract"]["inputs"]["where"] != single or
            "outputs('Source_Contract')?['token']" not in json.dumps(root["Find_Backfill_Checkpoint"])):
        raise ValueError("Reconciliation donor is not the v1.2.0 single-library contract; nothing built.")
    library["enum"] = [AUTO_LIBRARY] + roots
    library["default"] = AUTO_LIBRARY
    mode = "coalesce(triggerBody()?['library'],'" + AUTO_LIBRARY + "')"
    auto = "equals(" + mode + ",'" + AUTO_LIBRARY + "')"
    candidates = "body('Filter_Rotation_Candidates')"
    root["Select_Library_Tokens"] = select("@outputs('Source_Libraries')", "@item()?['token']",
                                           after=("Source_Libraries",))
    root["Read_Rotation_Controls"] = get(
        RECON_CONTROL, "?$select=Id,Title,RunOwner,LastItemID,Modified"
        "&$orderby=Modified asc,Id asc&$top=100", after=("Source_Libraries",))
    root["Select_Control_Titles"] = select("@body('Read_Rotation_Controls')?['value']",
                                           "@coalesce(item()?['Title'],'')",
                                           after=("Read_Rotation_Controls",))
    titles = "concat('|',join(body('Select_Control_Titles'),'|'),'|')"
    title = "concat('|',coalesce(item()?['Title'],''),'|')"
    # Mirror the pre-claim checks (lock, integer cursor >= 0, exactly one row per
    # token) so a row they would stop on is passed over. Those stops write
    # nothing, so the row would keep the oldest Modified and be picked forever.
    # indexOf/lastIndexOf ignore case, like the Title eq lookup.
    root["Filter_Rotation_Candidates"] = query(
        "@body('Read_Rotation_Controls')?['value']",
        "@and(contains(body('Select_Library_Tokens'),item()?['Title']),"
        "empty(coalesce(item()?['RunOwner'],'')),"
        "isInt(string(item()?['LastItemID'])),"
        "greaterOrEquals(coalesce(item()?['LastItemID'],-1),0),"
        "equals(indexOf(" + titles + "," + title + "),lastIndexOf(" + titles + "," + title + ")))",
        after=("Select_Control_Titles", "Select_Library_Tokens"))
    root["Validate_Rotation_Candidate"] = guard(
        "@or(not(" + auto + "),not(empty(" + candidates + ")))",
        "NO_ELIGIBLE_RECONCILIATION_LIBRARY", after=("Filter_Rotation_Candidates",))
    root["Select_Source_Contract"]["runAfter"] = {"Validate_Rotation_Candidate": ["Succeeded"]}
    root["Select_Source_Contract"]["inputs"]["where"] = (
        "@if(" + auto + ",equals(item()?['token'],first(" + candidates + ")?['Title']),"
        "equals(item()?['root'],triggerBody()?['library']))")
    summary = root["Backfill_Summary"]["inputs"]
    summary["selectionMode"] = "@" + mode
    summary["rotationEligible"] = "@length(" + candidates + ")"
    definition["contentVersion"] = version + ".0"
    return definition


def build_reconciliation_update(directory, donor=None):
    """Update-only Reconciliation package that keeps the imported v1.2.0 flow identity."""
    if directory.resolve() in (ROOT.resolve(), (ROOT / "packages/releases").resolve(),
                               (ROOT / "packages/exports").resolve()):
        raise ValueError("Build into a separate staging directory to preserve release artifacts.")
    donor = donor or ROOT / "packages/archive" / f"ERP_Reconciliation_v{VERSION}.zip"
    previous = read_package(donor)
    if previous["contentVersion"] != VERSION + ".0":
        raise ValueError("Reconciliation donor is not the v" + VERSION + " package; nothing built.")
    output = directory / f"ERP_Reconciliation_v{RECONCILIATION_VERSION}.zip"
    definition = reconciliation_rotation(previous)
    paired.package(donor, output, definition,
                   f"ERP Reconciliation - queued manual pilot v{RECONCILIATION_VERSION}", update=True)
    with zipfile.ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise ValueError("Corrupt staged Reconciliation package: " + output.name)
    if read_package(output) != definition:
        raise ValueError("Staged Reconciliation definition differs from the builder; nothing replaced.")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--procurement-export", type=Path,
                        help="Saved live tracker-only export; check live config has not changed")
    parser.add_argument("--dispatch-only", action="store_true",
                        help=f"Build only the Update-only Dispatch v{DISPATCHER_VERSION} package")
    parser.add_argument("--tracker-only", action="store_true",
                        help=f"Build only the Update-only Tracker package v{TRACKER_VERSION}")
    parser.add_argument("--worker-only", action="store_true",
                        help=f"Build only the worker-PC update package v{WORKER_VERSION}")
    parser.add_argument("--reconciliation-only", action="store_true",
                        help=f"Build only the Update-only Reconciliation v{RECONCILIATION_VERSION} package")
    args = parser.parse_args()
    releases = ROOT / "packages/releases"
    releases.mkdir(parents=True, exist_ok=True)
    selected_modes = sum((args.dispatch_only, args.tracker_only, args.worker_only,
                          args.reconciliation_only))
    if selected_modes > 1:
        parser.error("Use only one of --dispatch-only, --tracker-only, --worker-only "
                     "or --reconciliation-only")
    if args.reconciliation_only:
        # Supersede whichever Reconciliation release is current; the imported
        # v1.2.0 package stays the Update donor.
        target = releases / f"ERP_Reconciliation_v{RECONCILIATION_VERSION}.zip"
        current = sorted(releases.glob("ERP_Reconciliation_v*.zip"))
        if target.exists() or len(current) != 1:
            raise FileExistsError(f"Expected exactly one older Reconciliation release and no "
                                  f"{target.name}; found {[p.name for p in current]}.")
        old = current[0]
        archive = ROOT / "packages/archive" / old.name
        if archive.exists():
            raise FileExistsError("The archive already holds " + old.name + "; nothing moved.")
        donor = old if old.name == f"ERP_Reconciliation_v{VERSION}.zip" else None
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".nessco-reconciliation-", dir=ROOT / "packages") as temporary:
            staged = build_reconciliation_update(Path(temporary), donor)
            old.replace(archive)
            staged.replace(target)
        print(f"Archived {old.name}; built {target.name} (Update of the existing flow). No tenant changes.")
        return
    if args.dispatch_only:
        with tempfile.TemporaryDirectory(prefix=".nessco-dispatch-", dir=ROOT) as temporary:
            staged = build_dispatch_update(Path(temporary))
            staged.replace(releases / staged.name)
        print(f"Built {staged.name} (Update of the existing Dispatch flow). No tenant changes.")
        return
    if args.worker_only:
        old = releases / f"ERP_Processor_Handoffs_v{VERSION}.zip"
        target = releases / f"ERP_Processor_Worker_Update_v{WORKER_VERSION}.zip"
        archive = ROOT / "packages/archive" / old.name
        if not old.is_file():
            raise FileNotFoundError("Current handoffs bundle is missing: " + str(old))
        if target.exists() or archive.exists():
            raise FileExistsError("Worker v1.2.1 or its archived handoffs bundle already exists.")
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".nessco-worker-", dir=ROOT / "packages") as temporary:
            staged = build_worker_update(Path(temporary))
            old.replace(archive)
            staged.replace(target)
        print(f"Archived {old.name}; built {target.name}. No tenant changes.")
        return
    if args.tracker_only:
        if args.procurement_export is None:
            parser.error("--procurement-export is required with --tracker-only")
        old = releases / f"ERP_Procurement_Tracker_Only_v{VERSION}.zip"
        target = releases / f"ERP_Procurement_Tracker_Only_v{TRACKER_VERSION}.zip"
        archive = ROOT / "packages/archive" / old.name
        if target.exists() or archive.exists():
            raise FileExistsError("Tracker v1.2.1 or its archived predecessor already exists.")
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".nessco-tracker-", dir=ROOT / "packages") as temporary:
            staged = build_tracker_update(args.procurement_export, Path(temporary))
            old.replace(archive)
            staged.replace(target)
        print(f"Archived {old.name}; built {target.name} (Update of the existing Tracker flow). No tenant changes.")
        return
    if args.procurement_export is None:
        parser.error("--procurement-export is required unless --dispatch-only is used")
    with tempfile.TemporaryDirectory(prefix=".nessco-processors-", dir=ROOT) as temporary:
        staged = build_release(args.procurement_export, Path(temporary))
        for source in staged:
            source.replace(releases / source.name)
    print(f"Built ERP_Processor_Handoffs_v{VERSION}.zip. No tenant changes. Read deployment gates before import.")


def build_release(procurement_export, directory):
    """Build everything before replacing any previous release artifact."""
    if directory.resolve() in (ROOT.resolve(), (ROOT / "packages/releases").resolve(),
                               (ROOT / "packages/exports").resolve()):
        raise ValueError("Build into a separate staging directory to preserve saved export identities.")
    section = "#### Processor handoffs v1.2.0"
    readme = (ROOT / "README.md").read_text()
    if section not in readme:
        raise ValueError("README processor deployment section is missing; no packages replaced.")
    deployment = readme.split(section, 1)[1].split("\n#### ", 1)[0].strip()
    tracker = read_package(procurement_export)
    queued_tracker = tracker_consumer(tracker)
    outputs = []
    for spec in paired.specs():
        old = ROOT / "packages/archive" / f"ERP_Intake_{spec['root'][:6]}_v{VERSION}.zip"
        output = directory / f"ERP_Intake_{spec['root'][:6]}_v{VERSION}.zip"
        definition = read_package(old)
        triggers = list(definition["triggers"].values())
        if (definition["actions"].get("Source_Contract", {}).get("inputs") != spec or
                len(triggers) != 1 or
                triggers[0]["inputs"]["parameters"].get("dataset") != paired.SOURCE or
                triggers[0]["inputs"]["parameters"].get("table") != spec["id"]):
            raise ValueError("Saved intake export has a mismatched source binding: " + old.name)
        paired.package(old, output, patch_handoff(definition, True),
                       f"ERP Intake - {spec['root']} v{VERSION}", update=True)
        outputs.append(output)
    old = ROOT / "packages/archive" / f"ERP_Reconciliation_v{VERSION}.zip"
    output = directory / f"ERP_Reconciliation_v{VERSION}.zip"
    paired.package(old, output, patch_handoff(read_package(old), False),
                   f"ERP Reconciliation - queued manual pilot v{VERSION}", update=True)
    outputs.append(output)
    donor = ROOT / "packages/archive" / f"ERP_Intake_600000_v{VERSION}.zip"
    for name, definition in (("Setup", setup_definition()), ("Dispatch", dispatcher_definition())):
        version = DISPATCHER_VERSION if name == "Dispatch" else VERSION
        output = directory / f"ERP_Processors_{name}_v{version}.zip"
        paired.package(donor, output, definition, f"ERP Processors {name} v{version}")
        outputs.append(output)
    tracker_output = directory / f"ERP_Procurement_Tracker_Only_v{VERSION}.zip"
    paired.package(procurement_export, tracker_output, queued_tracker,
                   "ERP Procurement Import - queued tracker consumer", update=True)
    outputs.append(tracker_output)
    results = directory / f"ERP_PDF_Results_v{VERSION}.zip"
    results_definition = pdf.results_definition()
    results_definition["contentVersion"] = VERSION + ".0"
    paired.package(ROOT / "packages/releases" / f"ERP_PDF_Results_v{VERSION}.zip", results,
                   results_definition, f"ERP PDF Results v{VERSION}", update=True)
    outputs.append(results)
    output = directory / f"ERP_Processor_Handoffs_v{VERSION}.zip"
    worker_name = f"ERP_Processor_Worker_Update_v{VERSION}.ps1"
    worker_bytes = worker_update().encode("utf-8-sig")
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as z:
        for p in outputs:
            z.write(p, p.name)
        z.writestr(worker_name, worker_bytes)
        z.writestr("DEPLOYMENT.txt", deployment)
        z.writestr("PACKAGE_INDEX.json", json.dumps({
            "version": VERSION, "tenantAccepted": False,
            "scope": "Queue, document register, sample-grounded PR demand and invoice extraction, "
                     "queued tracker import, PO evidence bridge. No PDF-to-PO Lines writer.",
            "packages": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in outputs},
            "workerUpdate": {worker_name: hashlib.sha256(worker_bytes).hexdigest()},
            "deploymentSha256": hashlib.sha256(deployment.encode()).hexdigest(),
            "sources": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in
                        ("tools/build_document_processors.py", "tools/build_po_automation.py",
                         "tools/build_paired_intake.py", "tools/build_intake_preflight.py",
                         "tools/build_procurement_import_flow.py", "tools/build_site_inventory_flow.py",
                         "po_automation_worker.py", "document_content.py", "review_po_pdfs.py",
                         "schema/ERP_Portal_Schema.json")},
        }, indent=2))
    for package in outputs:
        with zipfile.ZipFile(package) as archive:
            if archive.testzip() is not None:
                raise ValueError("Corrupt staged package: " + package.name)
    with zipfile.ZipFile(output) as archive:
        index = json.loads(archive.read("PACKAGE_INDEX.json"))
        if any(hashlib.sha256(archive.read(name)).hexdigest() != digest
               for name, digest in index["packages"].items()):
            raise ValueError("Bundle checksum validation failed; no release replaced.")
    return outputs + [output]


if __name__ == "__main__":
    main()
