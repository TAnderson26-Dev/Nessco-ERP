"""Provision native SharePoint workspaces and snapshot dashboards without source writes."""

import copy
import html
import inspect
import json
from pathlib import Path
import re
import sys
import uuid
import zipfile

from build_procurement_import_flow import (
    AUTH, ERP_SITE, JSON_HEADERS, MERGE_HEADERS, SP_API, compose, condition, field,
    foreach, query, run_after, select, sp_http,
)
from build_site_inventory_flow import build_package as inventory_package

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.0.2"
SP = "shared_sharepointonline"
SITE_PATH = "/sites/HoustonOperationsERP"
LOGO_PATH = SITE_PATH + "/SiteAssets/Nessco/nessco-logo.png"
OWNER_MARKER = "NESSCO-ERP-PORTAL-1"
CONTROL = "ERP Portal Control"
METRICS = "ERP Portal Metrics"
MODULES = "ERP Portal Modules"
MAINTENANCE = "ERP Portal Maintenance"
AUDIT = "ERP Portal Audit"
TEMPLATE = SITE_PATH + "/SitePages/CollabHome.aspx"
LIST_WEBPART = "f92bf067-bc19-489e-a556-7fe95f508720"
NAVY, ORANGE = "#10335e", "#f26d32"
NAMESPACE = uuid.UUID("a405f8cc-df19-4733-b109-a81f858b3e6a")


def gid(value):
    return str(uuid.uuid5(NAMESPACE, value))


def lit(value):
    return "'" + value.replace("'", "''") + "'"


def uri(title, suffix=""):
    return f"_api/web/lists/getbytitle('{title}'){suffix}"


def get(title, suffix="", after=()):
    return sp_http(ERP_SITE, "GET", uri(title, suffix), after=after)


def post(title, suffix, body=None, after=(), headers=None):
    return sp_http(ERP_SITE, "POST", uri(title, suffix), body=body,
                   after=after, headers=headers)


def var(name, value, kind="SetVariable", after=()):
    return {"type": kind, "inputs": {"name": name, "value": value}, "runAfter": run_after(*after)}


def init(name, kind, value, after=()):
    return {"type": "InitializeVariable", "inputs": {
        "variables": [{"name": name, "type": kind, "value": value}]}, "runAfter": run_after(*after)}


def stop(message):
    return compose("@int('PORTAL STOP: " + message + "')")


def check(expr, name, message, after=()):
    return condition(expr, {}, {name: stop(message)}, after=after)


def manual(actions):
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


COMMON = [
    ("ProjectNumber", "text"), ("ExternalKey", "text"), ("SourceSystem", "text"),
    ("SourceUniqueId", "text"), ("SourceVersion", "text"), ("SourceRowKey", "text"),
    ("SourcePath", "note"), ("SourceModified", "datetime"), ("LastIngestedAt", "datetime"),
    ("RowHash", "text"), ("LastWrittenRun", "text"), ("IsActive", "bool"),
    ("ValidationState", "text"), ("RecordStatus", "text"), ("OwnerReference", "text"),
]

# These are destination contracts, not assumptions about upstream formats or authority.
DESTINATIONS = {
    "ERP Bids": [("BidNumber", "text"), ("CustomerReference", "text"), ("BidType", "text"),
        ("DueAt", "datetime"), ("Amount", "number4"), ("Currency", "text")],
    "ERP Invoices": [("InvoiceNumber", "text"), ("PoNumber", "text"), ("PartyReference", "text"),
        ("InvoiceDirection", "text"), ("InvoiceDate", "date"), ("DueDate", "date"),
        ("NetAmount", "number4"), ("TaxAmount", "number4"), ("GrossAmount", "number4"),
        ("Currency", "text"), ("ApprovalState", "text"), ("PaymentState", "text")],
    "ERP Work Orders": [("WorkOrderNumber", "text"), ("EquipmentReference", "text"),
        ("AssignedTeam", "text"), ("PlannedStart", "datetime"), ("PlannedEnd", "datetime"),
        ("ActualStart", "datetime"), ("ActualEnd", "datetime"), ("ExitEvidence", "note")],
    "ERP Shipments": [("ShipmentNumber", "text"), ("PoNumber", "text"), ("Carrier", "text"),
        ("TrackingNumber", "text"), ("OriginReference", "text"), ("DestinationReference", "text"),
        ("ExpectedAt", "datetime"), ("DispatchedAt", "datetime"), ("DeliveredAt", "datetime")],
    "ERP Receipts": [("ReceiptNumber", "text"), ("PoNumber", "text"), ("PoLineKey", "text"),
        ("ShipmentKey", "text"), ("PartNumber", "text"), ("Quantity", "number4"),
        ("UoM", "text"), ("ExpectedAt", "datetime"), ("ReceivedAt", "datetime"),
        ("ConditionNotes", "note")],
    "ERP Engineering": [("DocumentNumber", "text"), ("Revision", "text"),
        ("Discipline", "text"), ("DocumentType", "text"), ("ReviewDueAt", "datetime"),
        ("ApprovalState", "text")],
    "ERP Commercial": [("ReferenceNumber", "text"), ("RecordType", "text"),
        ("CounterpartyReference", "text"), ("EffectiveDate", "date"),
        ("Amount", "number4"), ("Currency", "text")],
    "ERP Document Register": [("DocumentNumber", "text"), ("Revision", "text"),
        ("DocumentFamily", "text"), ("FunctionArea", "text"), ("SourceDocumentKey", "text"),
        ("ReviewDueAt", "datetime"), ("ApprovalState", "text")],
    "ERP Project Tasks": [("TaskNumber", "text"), ("Stage", "text"),
        ("PredecessorKey", "text"), ("PlannedStart", "datetime"), ("PlannedEnd", "datetime"),
        ("ActualStart", "datetime"), ("ActualEnd", "datetime"), ("PercentComplete", "number4"),
        ("ExitCriteria", "note"), ("ExitEvidence", "note")],
    "ERP Project Risks": [("RiskNumber", "text"), ("Category", "text"),
        ("Likelihood", "text"), ("Impact", "text"), ("Mitigation", "note"), ("ReviewAt", "datetime")],
    "ERP Calendar": [("EventType", "text"), ("StartsAt", "datetime"), ("EndsAt", "datetime"),
        ("TimeZoneId", "text"), ("LocationReference", "text"), ("RelatedRecordKey", "text"),
        ("DateConfidence", "text")],
    "ERP Financial Transactions": [("TransactionNumber", "text"), ("TransactionType", "text"),
        ("AccountingDate", "date"), ("AccountCode", "text"), ("Amount", "number4"),
        ("Currency", "text"), ("ApprovalState", "text"), ("AuthorityReference", "text")],
    "ERP Employee Directory": [("EmployeeReference", "text"), ("DisplayName", "text"),
        ("RoleTitle", "text"), ("Department", "text"), ("ManagerReference", "text")],
    "ERP Employee Expenses": [("ExpenseNumber", "text"), ("EmployeeReference", "text"),
        ("ExpenseDate", "date"), ("Category", "text"), ("Amount", "number4"),
        ("Currency", "text"), ("ApprovalState", "text")],
    "ERP Time Off": [("EmployeeReference", "text"), ("StartsAt", "datetime"),
        ("EndsAt", "datetime"), ("ApprovalState", "text")],
    "ERP Service Tickets": [("TicketNumber", "text"), ("Region", "text"),
        ("Priority", "text"), ("AssignedTeam", "text"), ("OpenedAt", "datetime"),
        ("DueAt", "datetime"), ("ClosedAt", "datetime"), ("Resolution", "note")],
}
PRIVATE = {"ERP Employee Directory", "ERP Employee Expenses", "ERP Time Off",
           "ERP Financial Transactions"}
EXISTING = {
    "ERP Projects": ("6f191c2a-5eef-43cd-af0f-c099bfae468f", "ERP Projects"),
    "ERP PO Lines": ("ee7b211a-dfc8-425f-8279-37a442d7625d", "ERP PO Lines"),
    "ERP Requisitions": ("40736b0b-e410-4578-af1e-a17c9606b196", "ERP Requisitions"),
    "ERP Material Demand Lines": ("eb4a57d3-28d2-488c-afe1-e7e56396577b", "ERP Material Demands Lines"),
    "ERP Source Documents": ("bdaa726f-bbe9-4f38-afba-3adfbc8968de", "ERP Source Documents"),
    "ERP Import Exceptions": ("753c52cb-00bd-43f6-9a41-4020d9349278", "ERP Import Exceptions"),
    "ERP Import Runs": ("8e6f9e52-9953-4090-9170-9187308139f7", "ERP Import Runs"),
    "ERP PDF Queue": ("1329447c-e4a5-4404-9b36-49b846b953a0", "ERP PDF Queue"),
    "ERP PDF Reviews": ("f4307127-bb96-4bd4-ab8d-267745c27f82", "ERP PDF Reviews"),
    "ERP PDF Review Lines": ("361cc9e7-4881-4000-bfe3-1d4aaadef414", "ERP PDF Review Lines"),
}
EXISTING_TYPES = {
    "ProjectNumber": "Text", "ProjectStatus": "MultiChoice", "LastSourceSync": "DateTime",
    "PoNumber": "Text", "Supplier": "Text", "LineStatus": "Text", "PurchaseCurrency": "Text",
    "LineTotal": "Number", "QtyOrdered": "Number", "QtyReceived": "Number", "DueDate": "DateTime",
    "Project": "Lookup", "Requester": "Text", "QtyRequested": "Number", "MaterialStatus": "Choice",
    "DocumentFamily": "Text", "FunctionArea": "Text", "ReviewState": "Text", "SourceDocumentURL": "URL",
    "Severity": "Text", "ExceptionCode": "Text", "Message": "Note", "SourceName": "Text",
    "JobState": "Text", "ResultMessage": "Note", "Route": "Text", "RunStatus": "Text",
    "Created": "DateTime", "IsActive": "Boolean", "Importable": "Boolean", "PoStatus": "Text",
    "LineType": "Text", "LastWrittenAt": "DateTime", "IsOpen": "Boolean",
}
SYSTEM_FIELDS = {
    CONTROL: [("SnapshotKey", "text"), ("PreviousSnapshot", "text"), ("AsOf", "datetime"),
              ("PortalVersion", "text"), ("WelcomePageBefore", "text"),
              ("RunOwner", "text"), ("StartedAt", "datetime")],
    METRICS: [("SnapshotKey", "text"), ("MetricGroup", "text"), ("MetricLabel", "text"),
        ("MetricValue", "number4"), ("DisplayValue", "text"), ("Denominator", "number4"),
        ("Coverage", "note"), ("Status", "text"), ("AsOf", "datetime")],
    MODULES: [("ModuleKey", "text"), ("Workspace", "text"), ("ConnectionState", "text"),
        ("Destination", "text"), ("DestinationUrl", "text"),
        ("ContractVersion", "text"), ("ReadinessGate", "note")],
    MAINTENANCE: [("SnapshotKey", "text"), ("ProposedAction", "text"), ("Reason", "note"),
        ("Decision", "text"), ("ExecutionState", "text"), ("RequestedAt", "datetime")],
    AUDIT: [("Operation", "text"), ("RunKey", "text"), ("Outcome", "text"),
        ("Detail", "note"), ("OccurredAt", "datetime")],
}


def schema():
    result = []
    for title, fields in {**SYSTEM_FIELDS, **{
            title: COMMON + extra for title, extra in DESTINATIONS.items()}}.items():
        specs = []
        for name, kind in fields:
            spec = field(name, name, kind, indexed=name in {
                "SnapshotKey", "ProjectNumber", "ExternalKey", "ValidationState"})
            spec["expectedType"] = {
                "text": "Text", "note": "Note", "number4": "Number",
                "datetime": "DateTime", "date": "DateTime", "bool": "Boolean"}[kind]
            specs.append(spec)
        result.append({"title": title, "fields": specs,
                       "private": title in PRIVATE, "schemaVersion": VERSION})
    return result


def metric_format():
    return {"$schema": "https://developer.microsoft.com/json-schemas/sp/v2/tile-formatting.schema.json",
        "hideSelection": True, "height": "340", "width": "360", "fillHorizontally": True,
        "formatter": {"elmType": "div", "style": {
            "display": "flex", "flex-direction": "column", "padding": "16px",
            "margin": "6px 0", "border-left": "4px solid " + ORANGE,
            "background-color": "#f4f6fa", "color": NAVY, "width": "94%"},
            "children": [
                {"elmType": "div", "txtContent": "[$MetricGroup]",
                 "style": {"font-size": "12px", "font-weight": "600"}},
                {"elmType": "div", "txtContent": "[$MetricLabel]",
                 "style": {"font-size": "16px", "font-weight": "600"}},
                {"elmType": "div", "txtContent": "[$DisplayValue]",
                 "style": {"font-size": "28px", "font-weight": "700"}},
                {"elmType": "div", "style": {"height": "8px", "background-color": "#dce3ee"},
                 "children": [{"elmType": "div", "style": {
                     "height": "8px", "background-color": ORANGE,
                     "width": "=if([$Denominator] > 0, if([$MetricValue] >= [$Denominator], "
                              "'100%', if(0 > [$MetricValue], '0%', toString("
                              "100 * [$MetricValue] / if([$Denominator] > 0, [$Denominator], 1))"
                              " + '%')), '0%')"}}]},
                {"elmType": "div", "txtContent": "[$Status]",
                 "style": {"font-weight": "600", "margin-top": "8px"}},
                {"elmType": "div", "txtContent": "[$Coverage]",
                 "style": {"font-size": "12px", "white-space": "normal"}},
                {"elmType": "div", "txtContent": "='As of ' + toLocaleString([$AsOf])",
                 "style": {"font-size": "11px", "margin-top": "6px"}},
            ]}}


def module_format():
    return {"$schema": "https://developer.microsoft.com/json-schemas/sp/v2/tile-formatting.schema.json",
        "hideSelection": True, "height": "360", "width": "360", "fillHorizontally": True,
        "formatter": {"elmType": "div", "style": {
            "padding": "18px", "margin": "6px 0", "background-color": "#f4f6fa",
            "border-left": "4px solid " + NAVY, "width": "94%"},
            "children": [
                {"elmType": "div", "txtContent": "[$Title]", "style": {
                    "font-size": "20px", "font-weight": "600", "color": NAVY}},
                {"elmType": "div", "txtContent": "[$ConnectionState]", "style": {
                    "color": "=if([$ConnectionState] == 'BLOCKED', '#b42318', '#795300')",
                    "font-weight": "600", "margin-top": "8px"}},
                {"elmType": "p", "txtContent": "[$ReadinessGate]",
                 "style": {"white-space": "normal"}},
                {"elmType": "a", "txtContent": "Open workspace", "attributes": {
                    "href": "[$DestinationUrl]", "target": "_self"}, "style": {"color": NAVY}},
            ]}}


def register_rows():
    live = [
        ("Projects", "Overview", "ERP Projects", "INDEXED",
         "Registered projects are not proof of complete operational coverage."),
        ("Procurement", "Procurement", "ERP PO Lines", "TRACKER CONNECTED",
         "Currently 625003; PDF-to-PO Lines reconciliation is not implemented."),
        ("Requisitions", "Requisitions", "ERP Requisitions", "HEADERS ONLY",
         "PR workbook line ingestion is not implemented; existing demand rows are not ingestion proof."),
        ("Document index", "Document Control", "ERP Source Documents", "INDEXED",
         "Historical links/classification and source coverage still require repair."),
        ("PDF reviews", "Administration", "ERP PDF Reviews", "BLOCKED",
         "Corrupt legacy jobs require recovery; validate worker-to-Results import."),
    ]
    rows = [{"Title": key, "ModuleKey": gid(key), "Workspace": area,
             "Destination": dest, "ConnectionState": state, "ReadinessGate": gate,
             "ContractVersion": VERSION} for key, area, dest, state, gate in live]
    for title in DESTINATIONS:
        private = title in PRIVATE
        rows.append({"Title": title.removeprefix("ERP "), "ModuleKey": gid(title),
            "Workspace": title.removeprefix("ERP "), "Destination": title,
            "ConnectionState": "ACCESS REVIEW REQUIRED" if private else "NOT CONNECTED",
            "ContractVersion": VERSION,
            "ReadinessGate": ("Owners-only holding area. Approve privacy, access and authority before data entry. "
                              if private else "") +
                "Destination prepared; confirm source mapping, business keys, lifecycle, validation and owner. "
                "No automatic importer or financial authority is established."})
    return rows


def view_contracts():
    views = []
    def add(title, label, fields, predicate="", formatting=""):
        views.append({"list": title, "title": "ERP Portal - " + label,
            "id": gid(title + ":" + label), "fields": ["Title"] + fields,
            "query": predicate + "<OrderBy><FieldRef Name='ID' Ascending='FALSE'/></OrderBy>",
            "format": formatting})
    add(METRICS, "Dashboard", [n for n, _ in SYSTEM_FIELDS[METRICS]],
        "<Where><Eq><FieldRef Name='SnapshotKey'/><Value Type='Text'>UNPUBLISHED</Value></Eq></Where>",
        json.dumps(metric_format(), separators=(",", ":")))
    add(MODULES, "Readiness", ["Workspace", "ConnectionState", "Destination", "DestinationUrl", "ReadinessGate"],
        formatting=json.dumps(module_format(), separators=(",", ":")))
    add(MAINTENANCE, "Housekeeping", ["SnapshotKey", "ProposedAction", "Decision", "ExecutionState", "Reason"])
    add(AUDIT, "Audit", ["Operation", "Outcome", "OccurredAt", "Detail"])
    for title in DESTINATIONS:
        extra = [n for n, _ in DESTINATIONS[title]][:5]
        add(title, "Workspace", ["ProjectNumber", "RecordStatus", "ValidationState"] + extra)
    for title, fields, label, predicate in [
        ("ERP Projects", ["ProjectNumber", "ProjectStatus", "LastSourceSync"], "Projects", ""),
        ("ERP PO Lines", ["ProjectNumber", "PoNumber", "Supplier", "LineStatus", "PurchaseCurrency",
                          "LineTotal", "QtyOrdered", "QtyReceived", "DueDate", "LastWrittenAt"], "Procurement", ""),
        ("ERP PO Lines", ["ProjectNumber", "PoNumber", "PartNumber", "QtyOrdered", "QtyReceived",
                          "LineStatus", "DueDate"], "Receiving",
         "<Where><And><Eq><FieldRef Name='IsActive'/><Value Type='Boolean'>1</Value></Eq>"
         "<And><Eq><FieldRef Name='Importable'/><Value Type='Boolean'>1</Value></Eq>"
         "<And><Neq><FieldRef Name='PoStatus'/><Value Type='Text'>CANCELLED</Value></Neq>"
         "<And><IsNotNull><FieldRef Name='PoNumber'/></IsNotNull>"
         "<And><Eq><FieldRef Name='LineType'/><Value Type='Text'>MATERIAL</Value></Eq>"
         "<In><FieldRef Name='LineStatus'/><Values><Value Type='Text'>OPEN</Value>"
         "<Value Type='Text'>PARTIALLY_RECEIVED</Value><Value Type='Text'>BACKORDERED</Value>"
         "</Values></In></And></And></And></And></And></Where>"),
        ("ERP Requisitions", ["Project", "Requester", "LastSourceSync"], "Requisitions", ""),
        ("ERP Material Demand Lines", ["Project", "QtyRequested", "MaterialStatus"], "Demand", ""),
        ("ERP Source Documents", ["ProjectNumber", "DocumentFamily", "FunctionArea",
                                  "ReviewState", "SourceDocumentURL"], "Documents", ""),
        ("ERP Import Exceptions", ["ProjectNumber", "Severity", "ExceptionCode", "Message"], "Exceptions",
         "<Where><Eq><FieldRef Name='IsOpen'/><Value Type='Boolean'>1</Value></Eq></Where>"),
        ("ERP PDF Queue", ["ProjectNumber", "SourceName", "JobState", "ResultMessage"], "PDF Jobs", ""),
        ("ERP PDF Reviews", ["ProjectNumber", "SourceName", "ReviewState", "Route"], "PDF Reviews", ""),
        ("ERP Import Runs", ["ProjectNumber", "RunStatus", "Created"], "Imports", ""),
    ]:
        add(title, label, fields, predicate)
    return views


def rich(text, index, section=1):
    ident = gid("text:" + str(section) + ":" + str(index) + ":" + text)
    data = {"controlType": 4, "id": ident, "position": {
        "layoutIndex": 1, "zoneIndex": section, "sectionIndex": 1,
        "sectionFactor": 12, "controlIndex": index}}
    return ('<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" '
            'data-sp-controldata="' + html.escape(json.dumps(data), quote=True) +
            '"><div data-sp-rte="">' + text + "</div></div>")


def list_control(title, view, index):
    # Native List web-part structure verified against the October 20 page inventory.
    identity = "__PORTAL_LIST_ID__"
    root = "__PORTAL_LIST_ROOT__"
    instance = gid(title + ":" + view + ":" + str(index))
    control = {"controlType": 3, "id": instance, "webPartId": LIST_WEBPART,
        "position": {"layoutIndex": 1, "zoneIndex": 1, "sectionIndex": 1,
                     "sectionFactor": 12, "controlIndex": index}, "reservedWidth": 1188}
    part = {"id": LIST_WEBPART, "instanceId": instance, "title": "List",
        "description": "Houston ERP workspace", "dataVersion": "1.0",
        "serverProcessedContent": {"htmlStrings": {}, "imageSources": {},
            "links": {}, "searchablePlainTexts": {"listTitle": title}},
        "properties": {"isDocumentLibrary": False, "selectedListId": identity,
            "selectedListUrl": root, "selectedViewId": "__PORTAL_VIEW_ID__",
            "webpartHeightKey": 4}}
    return ('<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" data-sp-controldata="' +
        html.escape(json.dumps(control), quote=True) +
        '"><div data-sp-webpart="" data-sp-webpartdataversion="1.0" data-sp-webpartdata="' +
        html.escape(json.dumps(part), quote=True) + '"><div data-sp-componentid="' +
        LIST_WEBPART + '"></div><div data-sp-htmlproperties=""><div '
        'data-sp-prop-name="listTitle" data-sp-searchableplaintext="true">' +
        html.escape(title) + "</div></div></div></div>")


def header(label):
    logo = ('<img src="' + html.escape(LOGO_PATH) + '" alt="Nessco logo" '
            'style="max-height:52px;max-width:240px;display:block;margin-bottom:8px;" />')
    return (logo + '<h3><span style="color:' + ORANGE + '">NESSCO | HOUSTON OPERATIONS ERP</span></h3>'
            '<h1><span style="color:' + NAVY + '">' + html.escape(label) + "</span></h1>")


def pages():
    definitions = [
        ("Overview", METRICS, "Dashboard", "Houston ERP | Operations Overview",
         "Verified operational snapshots, not financial accounts. Bars describe record counts, "
         "not production completion. Run ERP Portal Refresh to update; snapshot times remain visible."),
        ("Projects", "ERP Projects", "Projects", "Projects",
         "Registered projects and integration coverage. Registration does not imply complete source ingestion."),
        ("Procurement", "ERP PO Lines", "Procurement", "Procurement",
         "Tracker procurement detail; commitments are currency-separated, not paid cost or P&L. "
         "PDF-to-PO Lines reconciliation remains pending."),
        ("Receiving", "ERP PO Lines", "Receiving", "Receiving & Logistics",
         "Outstanding tracker material lines. Receipt and shipment workspaces are prepared separately; "
         "a due date is not proof of physical receipt."),
        ("Requisitions", "ERP Requisitions", "Requisitions", "Requisitions & Material Demand",
         "Existing requisition headers. PR workbook line ingestion is not yet connected."),
        ("Engineering", "ERP Engineering", "Workspace", "Engineering",
         "Prepared destination. No engineering importer or approval authority is connected."),
        ("Commercial", "ERP Commercial", "Workspace", "Commercial",
         "Commercial register. Bids and invoices have separate destinations; no finance posting is enabled."),
        ("Documents", "ERP Source Documents", "Documents", "Document Control",
         "Source document index. OTHER and historical links require review. Upstream files remain read-only."),
        ("Logistics", "ERP Shipments", "Workspace", "Logistics",
         "Prepared shipping workspace. Connect verified carrier and receiving evidence before relying on status."),
        ("Delivery", "ERP Project Tasks", "Workspace", "Project Delivery",
         "Planned stages: Parts Received > Rack Assembly > Parts Integration > Commission & Test > FAT > SAT > Ship. "
         "No automatic percentages, dates or completion assumptions. Define exit criteria and evidence first."),
        ("Calendar", "ERP Calendar", "Workspace", "Operations Calendar",
         "Project meetings, training and receiving events. Store UTC times and source time-zone ID. "
         "Expected receiving dates are not confirmed receipts; private time off stays in an owners-only area."),
        ("Service", "ERP Service Tickets", "Workspace", "Service & Support",
         "Houston, Dubai and UK/Aberdeen routing destinations. Mailbox access, routing and SLAs are not connected."),
        ("Readiness", MODULES, "Readiness", "Integration Readiness",
         "Live, blocked and future modules are distinct. A prepared destination does not mean source ingestion exists."),
        ("Health", "ERP PDF Queue", "PDF Jobs", "Automation Health",
         "Inspect queued and failed PDF jobs. Successful cloud runs alone do not prove usable files or imported evidence."),
        ("Exceptions", "ERP Import Exceptions", "Exceptions", "Data Quality",
         "Open information and warning records are not all failed imports. Retain source evidence and review decisions."),
        ("Housekeeping", MAINTENANCE, "Housekeeping", "Housekeeping Control",
         "Maintenance can recycle only retired portal metric snapshots older than 90 days, after approval. "
         "Source documents, job folders, reports, baselines, list schemas and operational records are protected."),
    ]
    represented = {row[1] for row in definitions}
    for title in DESTINATIONS:
        if title in represented:
            continue
        label = title.removeprefix("ERP ")
        definitions.append((label.replace(" ", "-"), title, "Workspace", label,
            ("Restricted holding area; only the deploying account initially has access. "
             "Approve privacy, access and data authority before use. " if title in PRIVATE else "") +
            "Destination schema prepared; no importer is connected. "
            "Agree business identity, source mapping, lifecycle and validation before ingestion."))
    result = []
    primary = {"Overview", "Projects", "Procurement", "Receiving", "Documents", "Readiness", "Health", "Housekeeping"}
    nav = " | ".join('<a href="' + SITE_PATH + "/SitePages/ERP-" + slug + '.aspx">' +
                     html.escape(label) + "</a>" for slug, _, _, label, _ in definitions if slug in primary)
    directory = "<h2>Workspace directory</h2><ul>" + "".join(
        '<li><a href="' + SITE_PATH + "/SitePages/ERP-" + slug + '.aspx">' +
        html.escape(label) + "</a></li>" for slug, _, _, label, _ in definitions) + "</ul>"
    for slug, title, view, label, explanation in definitions:
        intro = (header(label) +
                 "<p>" + html.escape(explanation) + "</p><p>" + nav + "</p>")
        result.append({"slug": slug, "title": label, "list": title,
            "view": "ERP Portal - " + view, "intro": rich(intro, 1),
            "webpart": list_control(title, view, 2),
            "footer": rich(directory, 3) if slug in {"Overview", "Readiness"} else ""})
    return result


def provisioning():
    base = "_api/web/lists/getbytitle('@{items('Provision_Lists')?['title']}')"
    return {
        "Find_List": sp_http(ERP_SITE, "GET", "_api/web/lists?$select=Id,Description&$filter="
                            "Title eq '@{items('Provision_Lists')?['title']}'"),
        "Create_Missing_List": condition("@empty(body('Find_List')?['value'])", {
            "Create_List": sp_http(ERP_SITE, "POST", "_api/web/lists", body={
                "Title": "@items('Provision_Lists')?['title']", "BaseTemplate": 100,
                "Description": OWNER_MARKER + " | Destination schema " + VERSION +
                ". Not connected until integration gate is approved. No authoritative business status implied."}),
        }, {"Check_List_Ownership": check(
            "@startsWith(first(body('Find_List')?['value'])?['Description'],'" + OWNER_MARKER + "')",
            "List_Name_Conflict", "Existing list is not owned by this portal; no schema changes applied.")},
            after=("Find_List",)),
        "Read_Fields": sp_http(ERP_SITE, "GET", base +
            "/fields?$select=InternalName,TypeAsString,Indexed,EnforceUniqueValues,Required,Hidden,"
            "ReadOnlyField&$top=500", after=("Create_Missing_List",)),
        "Check_Fields_Page": check("@and(empty(body('Read_Fields')?['odata.nextLink']),"
            "empty(body('Read_Fields')?['@odata.nextLink']))", "Fields_Truncated",
            "Field metadata is paged; no partial schema acceptance.", after=("Read_Fields",)),
        "Ensure_Fields": foreach("@items('Provision_Lists')?['fields']", {
            "Find_Field": query("@body('Read_Fields')?['value']",
                "@equals(item()?['InternalName'],items('Ensure_Fields')?['name'])"),
            "Add_Missing_Field": condition("@empty(body('Find_Field'))", {
                "Create_Field": sp_http(ERP_SITE, "POST", base + "/fields/CreateFieldAsXml",
                                        body="@items('Ensure_Fields')?['body']"),
            }, {"Check_Field_Type": check(
                "@and(equals(first(body('Find_Field'))?['TypeAsString'],"
                "items('Ensure_Fields')?['expectedType']),"
                "equals(first(body('Find_Field'))?['ReadOnlyField'],false))",
                "Field_Contract_Error", "Portal field type/writability mismatch; migration required.")},
                after=("Find_Field",)),
        }, after=("Check_Fields_Page",)),
        "Read_Final_Fields": sp_http(ERP_SITE, "GET", base +
            "/fields?$select=InternalName,TypeAsString,Indexed,EnforceUniqueValues,Required,Hidden,"
            "ReadOnlyField&$top=500", after=("Ensure_Fields",)),
        "Verify_Field_Contracts": foreach("@items('Provision_Lists')?['fields']", {
            "Verified_Field": query("@body('Read_Final_Fields')?['value']",
                "@and(equals(item()?['InternalName'],items('Verify_Field_Contracts')?['name']),"
                "equals(item()?['TypeAsString'],items('Verify_Field_Contracts')?['expectedType']),"
                "equals(item()?['ReadOnlyField'],false),equals(item()?['Required'],false))"),
            "Check_Created_Field": check("@equals(length(body('Verified_Field')),1)",
                "Created_Field_Error", "Provisioned internal field name/type differs; schema not accepted.",
                after=("Verified_Field",)),
        }, after=("Read_Final_Fields",)),
        "Set_Key_And_Versioning": sp_http(ERP_SITE, "POST", base, body={"EnableVersioning": True},
            headers=MERGE_HEADERS, after=("Verify_Field_Contracts",)),
        "Ensure_Unique_Key": sp_http(ERP_SITE, "POST", base + "/fields/getbyinternalnameortitle('Title')",
            body={"Indexed": True, "EnforceUniqueValues": True, "Required": True},
            headers=MERGE_HEADERS, after=("Set_Key_And_Versioning",)),
        "Owners_Only_Areas": condition("@equals(items('Provision_Lists')?['private'],true)", {
            "Read_Private_Inheritance": sp_http(ERP_SITE, "GET", base + "?$select=HasUniqueRoleAssignments"),
            "Restrict_New_Private_List": condition(
                "@equals(body('Read_Private_Inheritance')?['HasUniqueRoleAssignments'],false)", {
                    # With copyRoleAssignments=false, SharePoint gives the caller full control.
                    "Break_Private_Inheritance": sp_http(ERP_SITE, "POST", base +
                        "/breakroleinheritance(copyRoleAssignments=false,clearSubscopes=false)"),
                }, after=("Read_Private_Inheritance",)),
        }, after=("Ensure_Unique_Key",)),
    }


def bootstrap_actions():
    source = provisioning()
    names = {"Provision_Lists": "Bootstrap_Control"}
    def collect(actions):
        for name, action in actions.items():
            names[name] = "Bootstrap_" + name
            collect(action.get("actions", {}))
            collect(action.get("else", {}).get("actions", {}))
    collect(source)
    def rewrite(value):
        if isinstance(value, str):
            return re.sub(r"\b(body|outputs|items)\('([^']+)'\)",
                lambda m: m[1] + "('" + names.get(m[2], m[2]) + "')", value)
        if isinstance(value, list):
            return [rewrite(child) for child in value]
        if isinstance(value, dict):
            result = {}
            for key, child in value.items():
                if key == "actions":
                    result[key] = {names[name]: rewrite(action) for name, action in child.items()}
                elif key == "runAfter":
                    result[key] = {names.get(name, name): states for name, states in child.items()}
                else:
                    result[key] = rewrite(child)
            return result
        return value
    return rewrite({"actions": source})["actions"]


def deploy_definition():
    a = {
        "Contract": compose(schema()),
        "Read_Welcome": sp_http(ERP_SITE, "GET", "_api/web/RootFolder?$select=WelcomePage",
                                after=("Contract",)),
    }
    contracts = []
    for title, (identity, _) in EXISTING.items():
        fields = set()
        for view in view_contracts():
            if view["list"] == title:
                fields.update(view["fields"])
        for _, source, source_fields in SOURCES:
            if source == title:
                fields.update(source_fields)
        contracts.append({"title": title, "id": identity, "fields": [
            {"name": name, "type": EXISTING_TYPES.get(name, "Text")}
            for name in sorted(fields - {"Id", "Title"})]})
    a["Verify_Existing_Dependencies"] = foreach(contracts, {
        "Read_Dependency": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('@{items('Verify_Existing_Dependencies')?['title']}')?$select=Id"),
        "Check_Dependency_Identity": check(
            "@equals(body('Read_Dependency')?['Id'],items('Verify_Existing_Dependencies')?['id'])",
            "Dependency_Identity_Changed", "Existing list identity differs from verified inventory; review migration.",
            after=("Read_Dependency",)),
        "Read_Dependency_Fields": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('@{items('Verify_Existing_Dependencies')?['title']}')/"
            "fields?$select=InternalName,TypeAsString&$top=500", after=("Check_Dependency_Identity",)),
        "Check_Dependency_Page": check(
            "@and(empty(body('Read_Dependency_Fields')?['odata.nextLink']),"
            "empty(body('Read_Dependency_Fields')?['@odata.nextLink']))", "Dependency_Fields_Paged",
            "Existing field inventory is paged; no partial contract acceptance.",
            after=("Read_Dependency_Fields",)),
        "Verify_Dependency_Fields": foreach("@items('Verify_Existing_Dependencies')?['fields']", {
            "Matching_Dependency_Field": query("@body('Read_Dependency_Fields')?['value']",
                "@and(equals(item()?['InternalName'],items('Verify_Dependency_Fields')?['name']),"
                "equals(item()?['TypeAsString'],items('Verify_Dependency_Fields')?['type']))"),
            "Require_Dependency_Field": check("@equals(length(body('Matching_Dependency_Field')),1)",
                "Dependency_Type_Changed", "Existing field name/type changed; original schema is not modified.",
                after=("Matching_Dependency_Field",)),
        }, after=("Check_Dependency_Page",)),
    }, after=("Read_Welcome",))
    a["Find_Control_Bootstrap"] = sp_http(ERP_SITE, "GET",
        "_api/web/lists?$select=Id,Description&$filter=Title eq '" + CONTROL + "'",
        after=("Verify_Existing_Dependencies",))
    a["Ensure_Lock_Store"] = condition("@empty(body('Find_Control_Bootstrap')?['value'])", {
        "Bootstrap_Control": foreach([next(s for s in schema() if s["title"] == CONTROL)],
                                     bootstrap_actions()),
    }, {
        "Check_Control_Owner": check(
            "@startsWith(first(body('Find_Control_Bootstrap')?['value'])?['Description'],'" +
            OWNER_MARKER + "')", "Control_Name_Conflict", "Portal Control name belongs to another list."),
        "Read_Control_Key": get(CONTROL,
            "/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
            after=("Check_Control_Owner",)),
        "Require_Atomic_Key": check("@and(equals(body('Read_Control_Key')?['Indexed'],true),"
            "equals(body('Read_Control_Key')?['EnforceUniqueValues'],true),"
            "equals(body('Read_Control_Key')?['Required'],true))", "Lock_Key_Invalid",
            "Unique indexed required Title is required before acquiring the portal lock.",
            after=("Read_Control_Key",)),
    }, after=("Find_Control_Bootstrap",))
    a["Provision_Lists"] = foreach("@outputs('Contract')", provisioning(),
                                   after=("Ensure_Lock_Store",))
    a["Seed_Modules"] = foreach(register_rows(), {
        "Find_Module": get(MODULES, "/items?$select=Id&$filter=Title eq '@{items('Seed_Modules')?['Title']}'&$top=2"),
        "Seed_Missing_Module": condition("@empty(body('Find_Module')?['value'])", {
            "Read_Module_Destination": sp_http(ERP_SITE, "GET",
                "_api/web/lists/getbytitle('@{items('Seed_Modules')?['Destination']}')/"
                "RootFolder?$select=ServerRelativeUrl"),
            "Create_Module": post(MODULES, "/items",
                "@setProperty(items('Seed_Modules'),'DestinationUrl',concat("
                "body('Read_Module_Destination')?['ServerRelativeUrl'],'/AllItems.aspx'))",
                after=("Read_Module_Destination",)),
        }, after=("Find_Module",)),
    }, after=("Provision_Lists",))
    add_lock(a, "Ensure_Lock_Store", "Provision_Lists", "Log_Deploy")
    a["Provision_Views"] = foreach(view_contracts(), {
        "Read_View_Fields": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/"
            "fields?$select=InternalName&$top=500"),
        "View_Field_Names": select("@body('Read_View_Fields')?['value']", "@item()?['InternalName']",
                                   after=("Read_View_Fields",)),
        "Missing_View_Fields": query("@items('Provision_Views')?['fields']",
            "@not(contains(body('View_Field_Names'),item()))", after=("View_Field_Names",)),
        "Check_View_Schema": check("@and(empty(body('Missing_View_Fields')),"
            "empty(body('Read_View_Fields')?['odata.nextLink']),"
            "empty(body('Read_View_Fields')?['@odata.nextLink']))",
            "View_Schema_Error", "Missing view fields; existing destination schema is not modified.",
            after=("Missing_View_Fields",)),
        "Find_View": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views?"
            "$select=Id,Title&$filter=Title eq '@{items('Provision_Views')?['title']}'",
            after=("Check_View_Schema",)),
        "Create_Missing_View": condition("@empty(body('Find_View')?['value'])", {
            "Add_View": sp_http(ERP_SITE, "POST",
                "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views/add",
                body={"parameters": {"Title": "@items('Provision_Views')?['title']",
                    "ViewFields": "@items('Provision_Views')?['fields']", "ViewTypeKind": 1,
                    "RowLimit": 100, "PersonalView": False, "SetAsDefaultView": False,
                    "Query": "@items('Provision_Views')?['query']"}}),
        }, after=("Find_View",)),
        "Read_Ensured_View": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/views?"
            "$select=Id&$filter=Title eq '@{items('Provision_Views')?['title']}'",
            after=("Create_Missing_View",)),
        "Format_Dashboard": condition("@not(empty(items('Provision_Views')?['format']))", {
            "Apply_Dashboard_Formatting": sp_http(ERP_SITE, "POST",
                "_api/web/lists/getbytitle('@{items('Provision_Views')?['list']}')/"
                "views(guid'@{first(body('Read_Ensured_View')?['value'])?['Id']}')",
                body={"CustomFormatter": "@items('Provision_Views')?['format']", "ViewType2": "TILES"},
                headers=MERGE_HEADERS),
        }, after=("Read_Ensured_View",)),
    }, after=("Seed_Modules",))
    a["Provision_Pages"] = foreach(pages(), {
        "Find_Page_List": sp_http(ERP_SITE, "GET", "_api/web/lists?$select=Id,"
            "RootFolder/ServerRelativeUrl&$expand=RootFolder&$filter="
            "Title eq '@{items('Provision_Pages')?['list']}'"),
        "Find_Page_View": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('@{items('Provision_Pages')?['list']}')/views?"
            "$select=Id&$filter=Title eq '@{items('Provision_Pages')?['view']}'",
            after=("Find_Page_List",)),
        "Check_Page_Resources": check(
            "@and(equals(length(body('Find_Page_List')?['value']),1),"
            "equals(length(body('Find_Page_View')?['value']),1))", "Page_Resources_Missing",
            "Expected one list and one portal view.", after=("Find_Page_View",)),
        "Find_Portal_Page": sp_http(ERP_SITE, "GET",
            "_api/web/lists/getbytitle('Site Pages')/items?$select=Id,Title,Description&$filter="
            "FileLeafRef eq 'ERP-@{items('Provision_Pages')?['slug']}.aspx'&$top=2",
            after=("Check_Page_Resources",)),
        "Create_Missing_Page": condition("@empty(body('Find_Portal_Page')?['value'])", {
            "Copy_Modern_Template": sp_http(ERP_SITE, "POST",
                f"_api/web/GetFileByServerRelativeUrl('{TEMPLATE}')/copyto("
                "strnewurl='" + SITE_PATH + "/SitePages/ERP-@{items('Provision_Pages')?['slug']}.aspx',"
                "boverwrite=false)"),
            "Read_New_Page": sp_http(ERP_SITE, "GET",
                "_api/web/GetFileByServerRelativeUrl('" + SITE_PATH +
                "/SitePages/ERP-@{items('Provision_Pages')?['slug']}.aspx')/ListItemAllFields",
                after=("Copy_Modern_Template",)),
            "Write_Page": post("Site Pages", "/items(@{body('Read_New_Page')?['Id']})", {
                "Title": "@items('Provision_Pages')?['title']",
                "Description": OWNER_MARKER + " | " + VERSION,
                "CanvasContent1": "@concat('<div>',items('Provision_Pages')?['intro'],"
                    "replace(replace(replace(items('Provision_Pages')?['webpart'],"
                    "'__PORTAL_LIST_ID__',first(body('Find_Page_List')?['value'])?['Id']),"
                    "'__PORTAL_VIEW_ID__',first(body('Find_Page_View')?['value'])?['Id']),"
                    "'__PORTAL_LIST_ROOT__',first(body('Find_Page_List')?['value'])?['RootFolder']?"
                    "['ServerRelativeUrl']),items('Provision_Pages')?['footer'],'</div>')",
                "LayoutWebpartsContent": "<div></div>",
            }, headers=MERGE_HEADERS, after=("Read_New_Page",)),
            "Publish_Page": sp_http(ERP_SITE, "POST",
                "_api/web/GetFileByServerRelativeUrl('" + SITE_PATH +
                "/SitePages/ERP-@{items('Provision_Pages')?['slug']}.aspx')/Publish(comment='ERP Portal provisioned')",
                after=("Write_Page",)),
        }, {"Check_Page_Ownership": check(
            "@startsWith(coalesce(first(body('Find_Portal_Page')?['value'])?['Description'],''),"
            "'" + OWNER_MARKER + "')", "Page_Name_Conflict",
            "Page name is occupied by a non-portal page; not overwritten.")},
            after=("Find_Portal_Page",)),
    }, after=("Provision_Views",))
    a["Read_Navigation"] = sp_http(ERP_SITE, "GET",
        "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url", after=("Provision_Pages",))
    a["Check_Navigation_Page"] = check(
        "@and(empty(body('Read_Navigation')?['odata.nextLink']),"
        "empty(body('Read_Navigation')?['@odata.nextLink']))", "Navigation_Page_Error",
        "Navigation paging unexpected; no duplicate links added.", after=("Read_Navigation",))
    a["Portal_Link"] = query("@body('Read_Navigation')?['value']",
        "@equals(item()?['Url'],'" + SITE_PATH + "/SitePages/ERP-Overview.aspx')",
        after=("Check_Navigation_Page",))
    a["Add_Portal_Link"] = condition("@empty(body('Portal_Link'))", {
        "Create_Portal_Navigation": sp_http(ERP_SITE, "POST", "_api/web/Navigation/QuickLaunch",
            body={"Title": "Houston ERP Portal", "Url": SITE_PATH + "/SitePages/ERP-Overview.aspx",
                  "IsExternal": False}),
    }, after=("Portal_Link",))
    a["Remember_Original_Home"] = get(CONTROL,
        "/items?$select=Id&$filter=Title eq 'OriginalHomepage'&$top=2", after=("Add_Portal_Link",))
    a["Save_Original_Home"] = condition("@empty(body('Remember_Original_Home')?['value'])", {
        "Create_Home_Backup": post(CONTROL, "/items", {
            "Title": "OriginalHomepage", "WelcomePageBefore": "@body('Read_Welcome')?['WelcomePage']",
            "PortalVersion": VERSION, "AsOf": "@utcNow()"}),
    }, after=("Remember_Original_Home",))
    a["Log_Deploy"] = post(AUDIT, "/items", {
        "Title": "@concat('deploy|',workflow()?['run']?['name'])",
        "Operation": "DEPLOY", "RunKey": "@workflow()?['run']?['name']",
        "Outcome": "COMPLETE", "Detail": "Portal pages and schemas prepared; existing homepage retained. "
        "Run ERP Portal Refresh. Private destinations are caller-only until explicitly delegated.",
        "OccurredAt": "@utcNow()",
    }, after=("Save_Original_Home",))
    return manual(a)


def add_lock(actions, after, first, last):
    """No expired-lease takeover: failed runs require an explicit owner review."""
    actions["Read_Portal_Lock_Key"] = get(CONTROL,
        "/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
        after=(after,) if after else ())
    actions["Check_Portal_Lock_Key"] = check(
        "@and(equals(body('Read_Portal_Lock_Key')?['Indexed'],true),"
        "equals(body('Read_Portal_Lock_Key')?['EnforceUniqueValues'],true),"
        "equals(body('Read_Portal_Lock_Key')?['Required'],true))",
        "Portal_Lock_Key_Changed", "Unique indexed required Title is required for portal ownership.",
        after=("Read_Portal_Lock_Key",))
    actions["Acquire_Portal_Lock"] = post(CONTROL, "/items", {
        "Title": "PortalRunLock", "RunOwner": "@workflow()?['run']?['name']",
        "StartedAt": "@utcNow()", "PortalVersion": VERSION,
    }, after=("Check_Portal_Lock_Key",))
    actions[first]["runAfter"] = run_after("Acquire_Portal_Lock")
    actions["Release_Portal_Lock"] = post(CONTROL,
        "/items(@{body('Acquire_Portal_Lock')?['Id']})/recycle()", after=(last,))


SOURCES = [
    ("Projects", "ERP Projects", ["Id", "ProjectNumber", "LastSourceSync"]),
    ("PO", "ERP PO Lines", ["Id", "ProjectNumber", "PoNumber", "IsActive", "Importable",
        "LineStatus", "PoStatus", "LineType", "PurchaseCurrency", "LineTotal",
        "QtyOrdered", "QtyReceived", "DueDate", "LastWrittenAt"]),
    ("Documents", "ERP Source Documents", ["Id", "ProjectNumber", "DocumentFamily", "LastSourceSync"]),
    ("Exceptions", "ERP Import Exceptions", ["Id", "Severity", "IsOpen"]),
    ("Queue", "ERP PDF Queue", ["Id", "JobState"]),
    ("Reviews", "ERP PDF Reviews", ["Id"]),
    ("Requisitions", "ERP Requisitions", ["Id"]),
    ("Demand", "ERP Material Demand Lines", ["Id"]),
]


def refresh_definition():
    a = {
        "Snapshot": compose("@workflow()?['run']?['name']"),
        "As_Of": compose("@utcNow()", after=("Snapshot",)),
        "Initialize_Next": init("Next", "string", "", after=("As_Of",)),
        "Initialize_Data": init("Data", "array", [], after=("Initialize_Next",)),
        "Initialize_Metrics": init("Metrics", "array", [], after=("Initialize_Data",)),
    }
    previous = "Initialize_Metrics"
    for key, title, fields in SOURCES:
        a["Reset_" + key] = var("Data", [], after=(previous,))
        a["Start_" + key] = var("Next", uri(title, "/items?$select=" +
            ",".join(fields) + "&$orderby=Id asc&$top=500"), after=("Reset_" + key,))
        a["Read_" + key] = {"type": "Until", "runAfter": run_after("Start_" + key),
            "expression": "@empty(variables('Next'))", "limit": {"count": 40, "timeout": "PT30M"},
            "actions": {
                "Check_" + key + "_Uri": check("@startsWith(variables('Next'),'_api/web/lists/')",
                    key + "_Bad_Uri", "Unexpected continuation URL."),
                "Page_" + key: sp_http(ERP_SITE, "GET", "@variables('Next')",
                                       after=("Check_" + key + "_Uri",)),
                "Combine_" + key: compose("@union(variables('Data'),body('Page_" +
                    key + "')?['value'])", after=("Page_" + key,)),
                "Append_" + key: var("Data", "@outputs('Combine_" + key + "')",
                                      after=("Combine_" + key,)),
                "Next_" + key: var("Next",
                    "@replace(coalesce(body('Page_" + key + "')?['odata.nextLink'],"
                    "body('Page_" + key + "')?['@odata.nextLink'],''),'" + ERP_SITE + "/','')",
                    after=("Append_" + key,)),
            }}
        a["Complete_" + key] = check("@empty(variables('Next'))", key + "_Truncated",
            "Resource exceeds 20000 records; dashboard not published.", after=("Read_" + key,))
        a[key + "_Rows"] = compose("@variables('Data')", after=("Complete_" + key,))
        previous = key + "_Rows"
    a["Active_PO"] = query("@outputs('PO_Rows')",
        "@and(equals(item()?['IsActive'],true),equals(item()?['Importable'],true),"
        "not(empty(item()?['PoNumber'])),not(equals(item()?['PoStatus'],'CANCELLED')),"
        "not(equals(item()?['LineStatus'],'CANCELLED')))", after=(previous,))
    a["Outstanding"] = query("@body('Active_PO')",
        "@and(equals(item()?['LineType'],'MATERIAL'),"
        "contains(createArray('OPEN','PARTIALLY_RECEIVED','BACKORDERED'),item()?['LineStatus']))",
        after=("Active_PO",))
    a["Other_Documents"] = query("@outputs('Documents_Rows')",
        "@or(empty(item()?['DocumentFamily']),equals(item()?['DocumentFamily'],'OTHER'))",
        after=("Outstanding",))
    a["Identified_PO_Projects"] = query("@body('Active_PO')", "@not(empty(item()?['ProjectNumber']))",
                                       after=("Other_Documents",))
    a["PO_Projects"] = select("@body('Identified_PO_Projects')", "@item()?['ProjectNumber']",
                              after=("Identified_PO_Projects",))
    a["Currency_Keys"] = select("@body('Active_PO')",
        "@if(empty(item()?['PurchaseCurrency']),'UNKNOWN',toUpper(coalesce(item()?['PurchaseCurrency'],'')))",
        after=("PO_Projects",))
    a["Open_Exceptions"] = query("@outputs('Exceptions_Rows')", "@equals(item()?['IsOpen'],true)",
                               after=("Currency_Keys",))
    a["Queued_Jobs"] = query("@outputs('Queue_Rows')", "@equals(item()?['JobState'],'Queued')",
                             after=("Open_Exceptions",))
    a["Failed_Jobs"] = query("@outputs('Queue_Rows')", "@equals(item()?['JobState'],'WorkerFailed')",
                             after=("Queued_Jobs",))
    a["Overdue"] = query("@body('Outstanding')",
        "@and(not(empty(item()?['DueDate'])),less(ticks(convertFromUtc(if(empty(item()?['DueDate']),"
        "'2999-12-31T12:00:00Z',item()?['DueDate']),'Central Standard Time','yyyy-MM-dd')),"
        "ticks(convertFromUtc(outputs('As_Of'),'Central Standard Time','yyyy-MM-dd'))))",
        after=("Failed_Jobs",))
    a["Missing_PO_Amounts"] = query("@body('Active_PO')", "@equals(item()?['LineTotal'],null)",
                                    after=("Overdue",))
    a["Missing_PO_Project"] = query("@body('Active_PO')", "@empty(item()?['ProjectNumber'])",
                                    after=("Missing_PO_Amounts",))
    definitions = [
        ("projects", "Coverage", "Registered projects", "length(outputs('Projects_Rows'))",
         "0", "Registered records; not active-project or complete-ingestion claims.", "INDEX"),
        ("po-projects", "Coverage", "Projects represented in eligible PO lines",
         "length(union(body('PO_Projects'),body('PO_Projects')))",
         "length(outputs('Projects_Rows'))", "Numerator is distinct PO project keys; compare identities, not just counts.", "TRACKER COVERAGE"),
        ("po-lines", "Procurement", "Eligible PO lines", "length(body('Active_PO'))", "0",
         "Active/importable, identified PO, excluding cancelled PO and line statuses.", "TRACKER"),
        ("outstanding", "Receiving", "Outstanding material lines", "length(body('Outstanding'))",
         "length(body('Active_PO'))", "OPEN / PARTIALLY_RECEIVED / BACKORDERED material lines; not quantity percentage.", "ACTION"),
        ("overdue", "Receiving", "Past-due outstanding lines", "length(body('Overdue'))",
         "length(body('Outstanding'))", "Date-only due dates compared in Houston time; today is not overdue. Verify dates before escalation.", "REVIEW"),
        ("documents", "Documents", "Indexed source documents", "length(outputs('Documents_Rows'))", "0",
         "Indexed records only; not proof that all source libraries have been scanned.", "INDEX"),
        ("other", "Documents", "Unclassified document records", "length(body('Other_Documents'))",
         "length(outputs('Documents_Rows'))", "Blank or OTHER family; requires classification review.", "REVIEW"),
        ("exceptions", "Data quality", "Open import findings", "length(body('Open_Exceptions'))", "0",
         "Includes informational and warning records; not a count of failed imports.", "FINDINGS"),
        ("queued", "Automation", "PDF jobs awaiting result import", "length(body('Queued_Jobs'))",
         "length(outputs('Queue_Rows'))", "Queued does not prove a valid PDF or a functioning worker.", "QUEUED"),
        ("failed", "Automation", "PDF worker failures", "length(body('Failed_Jobs'))",
         "length(outputs('Queue_Rows'))", "Preserve job evidence; no automatic reset or deletion.", "REVIEW"),
        ("reviews", "Automation", "PDF review records", "length(outputs('Reviews_Rows'))", "0",
         "Review evidence only. PDF promotion to ERP PO Lines is not implemented.", "EVIDENCE"),
        ("requisitions", "Requisitions", "Requisition headers", "length(outputs('Requisitions_Rows'))", "0",
         "Header records do not establish PR workbook line ingestion.", "HEADERS"),
        ("demand", "Requisitions", "Material demand records", "length(outputs('Demand_Rows'))", "0",
         "Existing records; no automated PR line importer is connected.", "RECORDS"),
        ("missing-amounts", "Data quality", "Eligible PO lines without a line total",
         "length(body('Missing_PO_Amounts'))", "length(body('Active_PO'))",
         "Missing amounts are excluded from commitment sums, never silently assumed to be zero.", "REVIEW"),
        ("missing-project", "Data quality", "Eligible PO lines without a project key",
         "length(body('Missing_PO_Project'))", "length(body('Active_PO'))",
         "Blank project keys are excluded from distinct-project coverage.", "REVIEW"),
    ]
    a["Build_Count_Metrics"] = foreach([{
        "key": key, "group": group, "label": label, "value": "@" + value,
        "denominator": "@" + denom, "coverage": coverage, "status": status,
    } for key, group, label, value, denom, coverage, status in definitions], {
        "Append_Count_Metric": var("Metrics", {
            "Title": "@concat(outputs('Snapshot'),'|',items('Build_Count_Metrics')?['key'])",
            "SnapshotKey": "@outputs('Snapshot')", "AsOf": "@outputs('As_Of')",
            "MetricGroup": "@items('Build_Count_Metrics')?['group']",
            "MetricLabel": "@items('Build_Count_Metrics')?['label']",
            "MetricValue": "@items('Build_Count_Metrics')?['value']",
            "DisplayValue": "@string(items('Build_Count_Metrics')?['value'])",
            "Denominator": "@items('Build_Count_Metrics')?['denominator']",
            "Coverage": "@items('Build_Count_Metrics')?['coverage']",
            "Status": "@items('Build_Count_Metrics')?['status']",
        }, "AppendToArrayVariable"),
    }, after=("Missing_PO_Project",))
    a["Commitments_By_Currency"] = foreach("@union(body('Currency_Keys'),body('Currency_Keys'))", {
        "Currency_Lines": query("@body('Active_PO')",
            "@and(equals(if(empty(item()?['PurchaseCurrency']),'UNKNOWN',toUpper(coalesce(item()?['PurchaseCurrency'],''))),"
            "items('Commitments_By_Currency')),not(equals(item()?['LineTotal'],null)))"),
        "Currency_Amounts": select("@body('Currency_Lines')",
            {"amount": "@formatNumber(item()?['LineTotal'],'0.############################','en-US')"},
            after=("Currency_Lines",)),
        "Currency_XML": compose({"root": {"row": "@body('Currency_Amounts')"}},
                                 after=("Currency_Amounts",)),
        "Currency_Total": compose(
            "@float(string(xpath(xml(outputs('Currency_XML')),'sum(/root/row/amount)')))",
            after=("Currency_XML",)),
        "Append_Currency_Metric": var("Metrics", {
            "Title": "@concat(outputs('Snapshot'),'|currency|',items('Commitments_By_Currency'))",
            "SnapshotKey": "@outputs('Snapshot')", "AsOf": "@outputs('As_Of')",
            "MetricGroup": "Procurement commitments",
            "MetricLabel": "@concat('Commitment - ',items('Commitments_By_Currency'))",
            "MetricValue": "@outputs('Currency_Total')", "Denominator": 0,
            "DisplayValue": "@concat(items('Commitments_By_Currency'),' ',formatNumber(outputs('Currency_Total'),'N2','en-US'))",
            "Status": "@if(equals(items('Commitments_By_Currency'),'UNKNOWN'),'CURRENCY NOT RECORDED','TRACKER COMMITMENT')",
            "Coverage": "Tracker line totals only, excluding cancelled/nonimportable/inactive rows. "
                        "Not actual expenditure, payment or P&L. Unknown currency is never combined with known currency.",
        }, "AppendToArrayVariable", after=("Currency_Total",)),
    }, after=("Build_Count_Metrics",))
    previous_series = "Commitments_By_Currency"
    for key, source, column, group, description in [
        ("Family", "outputs('Documents_Rows')", "DocumentFamily", "Document classification",
         "Share of indexed document records, not source-library completeness."),
        ("LineState", "body('Active_PO')", "LineStatus", "Eligible PO line status",
         "Share of eligible line records, not units received, value received or production progress."),
    ]:
        a[key + "_Keys"] = select("@" + source,
            f"@if(empty(item()?['{column}']),'NOT RECORDED',item()?['{column}'])",
            after=(previous_series,))
        a[key + "_Series"] = foreach(f"@union(body('{key}_Keys'),body('{key}_Keys'))", {
            key + "_Members": query("@" + source,
                f"@equals(if(empty(item()?['{column}']),'NOT RECORDED',item()?['{column}']),"
                f"items('{key}_Series'))"),
            key + "_Metric": var("Metrics", {
                "Title": f"@concat(outputs('Snapshot'),'|{key}|',items('{key}_Series'))",
                "SnapshotKey": "@outputs('Snapshot')", "AsOf": "@outputs('As_Of')",
                "MetricGroup": group, "MetricLabel": f"@items('{key}_Series')",
                "MetricValue": f"@length(body('{key}_Members'))",
                "DisplayValue": f"@string(length(body('{key}_Members')))",
                "Denominator": "@length(" + source + ")", "Coverage": description,
                "Status": "RECORD DISTRIBUTION",
            }, "AppendToArrayVariable", after=(key + "_Members",)),
        }, after=(key + "_Keys",))
        previous_series = key + "_Series"
    a["Write_Metrics"] = foreach("@variables('Metrics')", {
        "Check_Metric_Fields": check(
            "@and(lessOrEquals(length(items('Write_Metrics')?['Title']),255),"
            "lessOrEquals(length(items('Write_Metrics')?['MetricLabel']),255),"
            "lessOrEquals(length(items('Write_Metrics')?['DisplayValue']),255))",
            "Metric_Field_Overflow", "Source label/value exceeds dashboard field length; snapshot not published."),
        "Create_Metric": post(METRICS, "/items", "@items('Write_Metrics')",
                              after=("Check_Metric_Fields",)),
    }, after=(previous_series,))
    a["Read_Active"] = get(CONTROL, "/items?$select=Id,SnapshotKey&$filter=Title eq 'ActiveDashboard'&$top=2",
                           after=("Write_Metrics",))
    a["Find_Dashboard_View"] = get(METRICS,
        "/views?$select=Id&$filter=Title eq 'ERP Portal - Dashboard'", after=("Read_Active",))
    a["Check_Active_View"] = check("@equals(length(body('Find_Dashboard_View')?['value']),1)",
        "Dashboard_View_Missing", "Deploy portal before refreshing.", after=("Find_Dashboard_View",))
    a["Publish_Snapshot"] = post(METRICS,
        "/views(guid'@{first(body('Find_Dashboard_View')?['value'])?['Id']}')", {
            "ViewQuery": "@concat('<Where><Eq><FieldRef Name=\"SnapshotKey\"/><Value Type=\"Text\">',"
            "outputs('Snapshot'),'</Value></Eq></Where><OrderBy><FieldRef Name=\"ID\"/></OrderBy>')",
        }, headers=MERGE_HEADERS, after=("Check_Active_View",))
    payload = {"SnapshotKey": "@outputs('Snapshot')", "AsOf": "@outputs('As_Of')",
               "PreviousSnapshot": "@coalesce(first(body('Read_Active')?['value'])?['SnapshotKey'],'')",
               "PortalVersion": VERSION}
    a["Save_Active_Pointer"] = condition("@empty(body('Read_Active')?['value'])", {
        "Create_Active": post(CONTROL, "/items", dict(payload, Title="ActiveDashboard")),
    }, {"Update_Active": post(CONTROL,
        "/items(@{first(body('Read_Active')?['value'])?['Id']})", payload, headers=MERGE_HEADERS)},
        after=("Publish_Snapshot",))
    a["Log_Refresh"] = post(AUDIT, "/items", {
        "Title": "@concat('refresh|',outputs('Snapshot'))", "Operation": "REFRESH",
        "RunKey": "@outputs('Snapshot')", "Outcome": "COMPLETE",
        "OccurredAt": "@utcNow()", "Detail": "Snapshot published after all source reads and metric writes. "
        "Sequential snapshot; missing sources fail explicitly. Existing business records unchanged.",
    }, after=("Save_Active_Pointer",))
    add_lock(a, "Initialize_Metrics", "Reset_Projects", "Log_Refresh")
    return manual(a)


def maintenance_definition():
    """Only portal metric rows are recyclable; operational data has no mutation path."""
    a = {
        "Read_Maintenance": get(MAINTENANCE,
            "/items?$filter=Decision eq 'APPROVED' and ExecutionState eq 'READY'&$top=10"),
        "Read_Active_Snapshot": get(CONTROL,
            "/items?$select=SnapshotKey,PreviousSnapshot&$filter=Title eq 'ActiveDashboard'&$top=2",
            after=("Read_Maintenance",)),
        "Read_Visible_Snapshot": get(METRICS,
            "/views?$select=ViewQuery&$filter=Title eq 'ERP Portal - Dashboard'",
            after=("Read_Active_Snapshot",)),
        "Require_Pointers": check(
            "@and(equals(length(body('Read_Active_Snapshot')?['value']),1),"
            "equals(length(body('Read_Visible_Snapshot')?['value']),1))",
            "Missing_Active_Pointer", "Deploy and refresh before housekeeping.",
            after=("Read_Visible_Snapshot",)),
    }
    a["Read_Retired_Metrics"] = get(METRICS,
        "/items?$select=SnapshotKey,Created&$filter=Created lt datetime'"
        "@{formatDateTime(addDays(utcNow(),-90),'yyyy-MM-ddTHH:mm:ssZ')}'&$top=5000",
        after=("Require_Pointers",))
    a["Check_Retired_Page"] = check(
        "@and(less(length(body('Read_Retired_Metrics')?['value']),5000),"
        "empty(body('Read_Retired_Metrics')?['odata.nextLink']),"
        "empty(body('Read_Retired_Metrics')?['@odata.nextLink']))", "Retired_Page_Overflow",
        "Retired metric inventory exceeds 5000 rows; use a bounded migration, not partial cleanup.",
        after=("Read_Retired_Metrics",))
    a["Retired_Keys"] = select("@body('Read_Retired_Metrics')?['value']",
        "@item()?['SnapshotKey']", after=("Check_Retired_Page",))
    a["Retired_Candidates"] = query("@union(body('Retired_Keys'),body('Retired_Keys'))",
        "@and(not(empty(item())),not(contains(item(),decodeUriComponent('%27'))),"
        "not(equals(item(),first(body('Read_Active_Snapshot')?['value'])?['SnapshotKey'])),"
        "not(equals(item(),first(body('Read_Active_Snapshot')?['value'])?['PreviousSnapshot'])),"
        "not(contains(first(body('Read_Visible_Snapshot')?['value'])?['ViewQuery'],item())))",
        after=("Retired_Keys",))
    a["Propose_Cleanup"] = foreach("@body('Retired_Candidates')", {
        "Find_Proposal": get(MAINTENANCE, "/items?$select=Id&$filter=Title eq "
            "'retired|@{items('Propose_Cleanup')}'&$top=2"),
        "Create_Missing_Proposal": condition("@empty(body('Find_Proposal')?['value'])", {
            "Create_Proposal": post(MAINTENANCE, "/items", {
                "Title": "@concat('retired|',items('Propose_Cleanup'))",
                "SnapshotKey": "@items('Propose_Cleanup')",
                "ProposedAction": "RECYCLE_RETIRED_METRICS", "Decision": "REVIEW",
                "ExecutionState": "PENDING", "RequestedAt": "@utcNow()",
                "Reason": "Portal-only metric generation has rows older than 90 days. "
                          "Set Decision=APPROVED and ExecutionState=READY to execute next run. "
                          "Full snapshot age and protection checks are repeated before recycling.",
            }),
        }, after=("Find_Proposal",)),
    }, after=("Retired_Candidates",))
    a["Approved_Cleanup"] = foreach("@body('Read_Maintenance')?['value']", {
        "Guard_Cleanup": check(
            "@and(equals(items('Approved_Cleanup')?['ProposedAction'],'RECYCLE_RETIRED_METRICS'),"
            "not(empty(items('Approved_Cleanup')?['SnapshotKey'])),"
            "not(contains(items('Approved_Cleanup')?['SnapshotKey'],decodeUriComponent('%27'))),"
            "not(equals(items('Approved_Cleanup')?['SnapshotKey'],"
            "first(body('Read_Active_Snapshot')?['value'])?['SnapshotKey'])),"
            "not(equals(items('Approved_Cleanup')?['SnapshotKey'],"
            "first(body('Read_Active_Snapshot')?['value'])?['PreviousSnapshot'])),"
            "not(contains(first(body('Read_Visible_Snapshot')?['value'])?['ViewQuery'],"
            "items('Approved_Cleanup')?['SnapshotKey'])))", "Protected_Snapshot",
            "Only retired metric snapshots may be recycled; active and previous snapshots are protected."),
        "Find_Retired_Metrics": get(METRICS, "/items?$select=Id,Created,SnapshotKey&$filter=SnapshotKey eq "
            "'@{items('Approved_Cleanup')?['SnapshotKey']}'&$top=200", after=("Guard_Cleanup",)),
        "Check_Cleanup_Page": check(
            "@and(empty(body('Find_Retired_Metrics')?['odata.nextLink']),"
            "empty(body('Find_Retired_Metrics')?['@odata.nextLink']))",
            "Cleanup_Page_Overflow", "Snapshot exceeds cleanup page; no partial cleanup.",
            after=("Find_Retired_Metrics",)),
        "Recent_Rows": query("@body('Find_Retired_Metrics')?['value']",
            "@greaterOrEquals(ticks(item()?['Created']),ticks(addDays(utcNow(),-90)))",
            after=("Check_Cleanup_Page",)),
        "Check_Retention": check("@empty(body('Recent_Rows'))", "Retention_Not_Met",
            "Metric snapshot must be at least 90 days old.", after=("Recent_Rows",)),
        "Log_Cleanup_Start": post(AUDIT, "/items", {
            "Title": "@concat('maintenance-start|',workflow()?['run']?['name'],'|',"
                     "string(items('Approved_Cleanup')?['Id']))",
            "Operation": "RECYCLE_RETIRED_METRICS", "Outcome": "STARTED",
            "RunKey": "@workflow()?['run']?['name']", "OccurredAt": "@utcNow()",
            "Detail": "@concat('Approved snapshot ',items('Approved_Cleanup')?['SnapshotKey'],"
                      "'; operational records and files are not touched.')",
        }, after=("Check_Retention",)),
        "Recycle_Metrics": foreach("@body('Find_Retired_Metrics')?['value']", {
            "Recycle_Metric": post(METRICS, "/items(@{items('Recycle_Metrics')?['Id']})/recycle()"),
        }, after=("Log_Cleanup_Start",)),
        "Mark_Cleanup_Complete": post(MAINTENANCE,
            "/items(@{items('Approved_Cleanup')?['Id']})", {"ExecutionState": "COMPLETE"},
            headers=MERGE_HEADERS, after=("Recycle_Metrics",)),
        "Log_Cleanup_Complete": post(AUDIT, "/items", {
            "Title": "@concat('maintenance-done|',workflow()?['run']?['name'],'|',"
                     "string(items('Approved_Cleanup')?['Id']))",
            "Operation": "RECYCLE_RETIRED_METRICS", "Outcome": "COMPLETE",
            "RunKey": "@workflow()?['run']?['name']", "OccurredAt": "@utcNow()",
            "Detail": "@items('Approved_Cleanup')?['SnapshotKey']",
        }, after=("Mark_Cleanup_Complete",)),
    }, after=("Propose_Cleanup",))
    add_lock(a, None, "Read_Maintenance", "Approved_Cleanup")
    return manual(a)


FLOWS = {"Deploy": deploy_definition, "Refresh": refresh_definition,
         "Maintenance": maintenance_definition}


def package(starter, output, name, contract):
    # Reuse the tested single-connection packaging implementation.
    inventory_package(starter, output, contract)
    with zipfile.ZipFile(output) as archive:
        files = {n: json.loads(archive.read(n)) for n in archive.namelist()}
    manifest = files["manifest.json"]
    manifest["details"].update(displayName=name, description="Houston ERP Portal " + VERSION)
    for resource in manifest["resources"].values():
        if resource.get("hierarchy") == "Root":
            resource["details"]["displayName"] = name
    definition_name = next(n for n in files if n.endswith("/definition.json"))
    files[definition_name]["properties"]["displayName"] = name
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr(path, json.dumps(data, indent=2))


def preview():
    cards = [
        ("11", "Registered projects", "Registration does not establish full ingestion", 0),
        ("1", "Project with PO data", "625003 only in the October 20 inventory", 9),
        ("654", "Tracker PO lines", "Not all projects; not PDF-promoted lines", 0),
        ("260", "Outstanding material lines", "Eligible tracker material lines in the inventory baseline", 40),
        ("753 / 1,189", "Unclassified documents", "OTHER requires review", 63),
        ("52 / 54", "Queued PDF jobs", "2 WorkerFailed; no review records", 96),
    ]
    return """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Nessco Houston ERP | Design Preview</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#eef2f7;color:#22303f;font-family:Segoe UI,Arial,sans-serif}
header{padding:28px 5%;background:#10335e;color:white;border-bottom:5px solid #f26d32}
header .logo{max-height:52px;max-width:240px;display:block;margin-bottom:10px}
header small{color:#ffb68f;letter-spacing:2px}h1{margin:10px 0}nav{background:white;padding:18px 5%;line-height:2}
nav a{color:#10335e;margin-right:20px}main{max-width:1280px;margin:auto;padding:28px}
.notice{padding:18px;background:#fff2e7;border-left:4px solid #f26d32;margin-bottom:22px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(270px,1fr));gap:18px}
.card{background:white;padding:22px;border-top:4px solid #f26d32;border-radius:5px}
.value{font-size:34px;font-weight:700;color:#10335e}.bar{height:8px;background:#dce3ee;margin:15px 0}
.bar span{display:block;height:8px;background:#f26d32}.muted{font-size:13px;color:#596b7f}
table{width:100%;border-collapse:collapse;background:white}.table-wrap{overflow-x:auto}
th,td{text-align:left;padding:14px;border-bottom:1px solid #dce3ee}
th{background:#10335e;color:white}h2{color:#10335e;margin-top:32px}footer{padding:24px;font-size:12px}
@media(max-width:600px){main{padding:16px}.grid{grid-template-columns:1fr}.value{font-size:28px}
.table-wrap table{min-width:760px}}
</style><header><img class="logo" src="''' + html.escape(LOGO_PATH) + '''" alt="Nessco logo"><small>NESSCO | HOUSTON OPERATIONS</small><h1>ERP Command Center</h1>
<div>Operational clarity | Connected evidence | Controlled growth</div></header>
<nav>""" + "".join('<a href="#modules">' + html.escape(p["title"]) + "</a>" for p in pages()
                   if p["slug"] in {"Overview", "Projects", "Procurement", "Receiving",
                                    "Documents", "Readiness", "Health", "Housekeeping"}) + """
</nav><main><div class="notice"><strong>DESIGN PREVIEW - NOT A LIVE DASHBOARD.</strong>
October 20 inventory baseline; installed SharePoint uses native List web parts and JSON-formatted cards.
SharePoint controls the final responsive layout. No Power BI or custom script dependency.</div>
<div class="grid">""" + "".join(
        '<section class="card"><div class="muted">' + html.escape(label) +
        '</div><div class="value">' + value + '</div><div class="bar"><span style="width:' +
        str(percent) + '%"></span></div><div class="muted">' + html.escape(note) + "</div></section>"
        for value, label, note, percent in cards) + """
</div><h2 id="modules">Workspace & integration readiness</h2><div class="table-wrap"><table><tr><th>Workspace</th>
<th>Connection state</th><th>Readiness gate</th></tr>""" + "".join(
        "<tr><td>" + html.escape(row["Title"]) + "</td><td>" + html.escape(row["ConnectionState"]) +
        "</td><td>" + html.escape(row["ReadinessGate"]) + "</td></tr>" for row in register_rows()) + """
</table></div><h2>Housekeeping with accountability</h2><section class="card">Active jobs, source links,
report baselines, operational records and all existing schemas are protected.
Only approved, retired portal metric snapshots older than 90 days are recyclable.
The active and previous snapshots remain protected. All work is audited.</section>
</main><footer>Snapshot data is not P&amp;L. Missing currency and unconnected modules are explicit.
Private financial and people destinations require access approval before use.</footer></html>"""


def installer():
    # Packaging helpers and contracts embedded; no dependency on repository files on Windows.
    source = "\n".join(["import copy, json, sys, uuid, zipfile", "from pathlib import Path",
        "SP='shared_sharepointonline'", "NAME='ERP Site Inventory'", f"VERSION={VERSION!r}",
        inspect.getsource(inventory_package), "inventory_package = build_package",
        inspect.getsource(package),
        "contracts=json.loads(Path(sys.argv[3]).read_text(encoding='utf-8-sig'))",
        "for kind, contract in contracts.items():",
        "    package(sys.argv[1], Path(sys.argv[2])/('ERP_Portal_'+kind+'_v'+VERSION+'.zip'), "
        "'ERP Portal '+kind, contract)"])
    return r'''param([string]$StarterPackage,[string]$OutputDirectory=$PSScriptRoot,[string]$PythonPath)
$ErrorActionPreference="Stop"
if (-not $StarterPackage) {
 Add-Type -AssemblyName System.Windows.Forms
 $picker=New-Object System.Windows.Forms.OpenFileDialog
 $picker.Filter="Power Automate ZIP (*.zip)|*.zip"
 $picker.Title="Select an existing ERP flow export as read-only packaging template"
 if ($picker.ShowDialog() -ne "OK") { throw "No starter selected." }
 $StarterPackage=$picker.FileName
}
if (-not $PythonPath) {
 $PythonPath=Join-Path $env:LOCALAPPDATA "NesscoERP\pdf-reader\Scripts\python.exe"
 if (-not (Test-Path -LiteralPath $PythonPath)) { $PythonPath=(Get-Command python -ErrorAction Stop).Source }
}
$null=New-Item -ItemType Directory -Path $OutputDirectory -Force
$work=Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
$null=New-Item -ItemType Directory -Path $work
try {
 $code=@'
__CODE__
'@
 $contracts=@'
__CONTRACTS__
'@
 $utf8=New-Object System.Text.UTF8Encoding($false)
 [IO.File]::WriteAllText((Join-Path $work "build.py"),$code,$utf8)
 [IO.File]::WriteAllText((Join-Path $work "contracts.json"),$contracts,$utf8)
 & $PythonPath (Join-Path $work "build.py") $StarterPackage $OutputDirectory (Join-Path $work "contracts.json")
 if ($LASTEXITCODE -ne 0) { throw "Portal ZIP build failed." }
 Write-Host "Import Deploy, Refresh and Maintenance as NEW flows with your ERP SharePoint connection."
 Write-Host "Run Deploy, then Refresh. Keep Maintenance manual. Do not overlap the three flows."
 Write-Host "Open SitePages/ERP-Overview.aspx. Current homepage and all working source flows are preserved."
}
finally {
 foreach ($name in @("build.py","contracts.json")) {
  Remove-Item -LiteralPath (Join-Path $work $name) -Force -ErrorAction SilentlyContinue
 }
 Remove-Item -LiteralPath $work -ErrorAction SilentlyContinue
}
'''.replace("__CODE__", source).replace("__CONTRACTS__", json.dumps(
        {key: build() for key, build in FLOWS.items()}, indent=2))


def main():
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
    for kind, build in FLOWS.items():
        package(starter, ROOT / "packages/releases" / f"ERP_Portal_{kind}_v{VERSION}.zip", "ERP Portal " + kind, build())
    (ROOT / "powershell" / "ERP Portal.ps1").write_text(installer(), encoding="utf-8-sig")
    (ROOT / "mockups/ERP_Portal_Preview.html").write_text(preview())
    (ROOT / "schema/ERP_Portal_Schema.json").write_text(json.dumps({
        "schemaVersion": OWNER_MARKER, "version": VERSION, "site": ERP_SITE,
        "identity": "Title is a required unique key. SourceSystem|ExternalKey must be namespaced; "
                    "agree revision/collision rules before enabling an importer.",
        "governance": "Candidate destination contracts, not authoritative external mappings. "
                      "ValidationState and RecordStatus require approved source-specific vocabularies.",
        "privateLists": sorted(PRIVATE), "lists": schema(),
        "protectedExistingLists": EXISTING,
    }, indent=2) + "\n")
    print("Built portal deployment, refresh, maintenance, Windows builder, schema contract and preview.")


if __name__ == "__main__":
    main()
