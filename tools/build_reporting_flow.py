"""Build manual Flow 4 and its self-contained Windows PowerShell builder.

Only report artifacts are written. Existing ERP lists and source sites are read-only.
No mail, scheduled trigger, external rendering service, or Office Script is used.
"""
import copy
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.2.0"
SITE = "https://nesscogroup.sharepoint.com/sites/HoustonOperationsERP"
REPORT_FOLDER = "/ERP Reports"
SERVER_FOLDER = "/sites/HoustonOperationsERP/ERP Reports"
STAGING = "/ERP Report Staging"
BASELINE = "ERP-Reporting-Baseline-v1.json"
SYSTEM = "_System"
SNAPSHOT_FOLDER = "JSON"
# One titled report per ISO week folder; Financial/Engineering/Logistics reports can reuse this layout.
REPORT_TITLE = "Operations Report"
REPORT_KEY = "Operations"
SCHEMA = "ERP-REPORT-1"
PS_NAME = "ERP Reporting.ps1"
ZIP_NAME = f"ERP_Reporting_v{VERSION}.zip"
SP = "shared_sharepointonline"
OD = "shared_onedriveforbusiness"
AUTH = "@parameters('$authentication')"

# Fields are verified against the existing builders. Unverified business fields
# are deliberately not treated as financial, production, or requisition statuses.
SOURCES = [
    {"key": "projects", "title": "ERP Projects", "required": True,
     "fields": ["Id", "Title", "ProjectNumber"], "state": ["Title", "ProjectNumber"]},
    {"key": "po", "title": "ERP PO Lines", "required": False,
     "fields": ["Id", "Title", "ProjectNumber", "PoNumber", "IsActive", "Importable",
                "LineStatus", "PoStatus", "PurchaseCurrency", "Supplier", "LineTotal",
                "RowHash", "QtyOrdered", "QtyReceived", "LineType", "PartNumber",
                "ItemDescription", "UoM", "DueDate", "SourceFile", "LastWrittenAt"],
     "state": ["Title", "ProjectNumber", "IsActive", "Importable", "RowHash", "PoNumber",
               "LineStatus", "PoStatus", "PurchaseCurrency", "Supplier", "LineTotal",
               "QtyOrdered", "QtyReceived", "LineType", "PartNumber", "ItemDescription",
               "UoM", "DueDate"]},
    {"key": "requisitions", "title": "ERP Requisitions", "required": False,
     "fields": ["Id", "Title", "Project"], "state": ["Title", "ProjectId"]},
    {"key": "demand", "title": "ERP Material Demand Lines", "required": False,
     "fields": ["Id", "Title", "Modified"], "state": ["Title", "Modified"]},
    {"key": "exceptions", "title": "ERP Import Exceptions", "required": False,
     "fields": ["Id", "Title", "ProjectNumber", "Severity", "ExceptionCode", "Message", "IsOpen"],
     "state": ["Title", "ProjectNumber", "Severity", "ExceptionCode", "Message", "IsOpen"]},
    {"key": "runs", "title": "ERP Import Runs", "required": False,
     "fields": ["Id", "ProjectNumber", "Importer", "RunStatus", "Created"], "state": None},
]
COMMITMENT = (
    "@and(equals(item()?['IsActive'],true),equals(item()?['Importable'],true),"
    "not(empty(item()?['PoNumber'])),not(equals(item()?['LineStatus'],'CANCELLED')),"
    "not(equals(item()?['PoStatus'],'CANCELLED')),not(equals(item()?['LineTotal'],null)))"
)
OUTSTANDING = (
    "@and(equals(item()?['IsActive'],true),equals(item()?['Importable'],true),"
    "not(empty(item()?['PoNumber'])),equals(item()?['LineType'],'MATERIAL'),"
    "not(equals(item()?['PoStatus'],'CANCELLED')),"
    "contains(createArray('OPEN','PARTIALLY_RECEIVED','BACKORDERED'),item()?['LineStatus']))"
)


TZ = "Central Standard Time"
NO_DUE = "2999-12-31T12:00:00Z"
DAY_TICKS = 864000000000
PRIORITY_LINES = 12
APPENDIX_LINES = 500
TOP_VENDORS = 12
COMPANY_TOP_VENDORS = 10
TODAY = "outputs('Report_Date')"
VENDOR = "if(empty(item()?['Supplier']),'(Vendor not recorded)',item()?['Supplier'])"
CURRENCY = "if(empty(item()?['PurchaseCurrency']),'(Currency not recorded)',item()?['PurchaseCurrency'])"
STATUS_LABELS = {
    "OPEN": "Open", "PARTIALLY_RECEIVED": "Partially received", "BACKORDERED": "Backordered",
    "RECEIVED": "Received", "NOT_ORDERED": "Not ordered", "CANCELLED": "Cancelled",
    "CLOSED": "Closed", "INVOICED": "Invoiced", "CHARGE": "Charge",
}


def due_day(r="item()"):
    # Flow 3 writes calendar dates as noon UTC; SharePoint may also return Houston midnight.
    # Converting to Houston time yields the intended calendar date for both. Blank dates sort last.
    return f"convertFromUtc(if(empty({r}?['DueDate']),'{NO_DUE}',{r}?['DueDate']),'{TZ}','yyyy-MM-dd')"


OVERDUE = f"@and(not(empty(item()?['DueDate'])),less(ticks({due_day()}),ticks({TODAY})))"
UNDATED = "@empty(item()?['DueDate'])"
HEADER = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
@page{size:letter;margin:0.55in 0.5in}
*{-webkit-print-color-adjust:exact;print-color-adjust:exact}
body{font-family:'Segoe UI',Arial,'Liberation Sans',sans-serif;font-size:9.5pt;line-height:1.35;color:#22303f;margin:0}
h1{font-size:24pt;color:#10335e;margin:2pt 0 4pt}
h2{font-size:15pt;color:#10335e;border-bottom:1pt solid #10335e;padding-bottom:3pt;margin:14pt 0 8pt;page-break-after:avoid;break-after:avoid;break-inside:avoid}
h3{font-size:10.5pt;color:#10335e;margin:13pt 0 5pt;page-break-after:avoid;break-after:avoid;break-inside:avoid}
p{margin:4pt 0 6pt}ul{margin:4pt 0;padding-left:14pt}li{margin:2pt 0;font-size:8.5pt}
.masthead{border-bottom:3pt solid #f26d32;padding-bottom:7pt;margin-bottom:6pt}
.eyebrow{display:block;margin-bottom:5pt}
.brand,.eyebrow{font-size:8pt;font-weight:bold;letter-spacing:1.2pt;text-transform:uppercase;color:#f26d32}
.meta{font-size:8.5pt;color:#5b6b7d}
.page{page-break-before:always}.keep{page-break-inside:auto}
table{border-collapse:collapse;width:100%;margin:2pt 0 8pt}
thead{display:table-header-group}tr{page-break-inside:avoid}
th{font-size:7.5pt;font-weight:bold;text-transform:uppercase;letter-spacing:.3pt;color:#10335e;text-align:left;border-bottom:1.25pt solid #10335e;padding:4pt 5pt;background:#eef2f7}
td{font-size:8.5pt;padding:3.5pt 5pt;border-bottom:.5pt solid #d5dde8;vertical-align:top}
.dense td{font-size:7.5pt;padding:2.5pt 4pt}.dense th{font-size:6.8pt;padding:3pt 4pt}
.n{text-align:right;white-space:nowrap}.nowrap{white-space:nowrap}.part{width:14%}.vendor{width:11%}.desc{width:27%}
.empty{text-align:center;font-style:italic;color:#5b6b7d}
.kpi{table-layout:fixed;border-collapse:separate;border-spacing:5pt 0;margin:4pt -5pt 10pt;width:auto}
.kpi td{width:16.6%;border:.75pt solid #d5dde8;border-top:3pt solid #f26d32;text-align:center;padding:7pt 3pt 6pt;vertical-align:middle}
.kpi .v{display:block;font-size:18pt;font-weight:bold;color:#10335e;line-height:1.1}
.kpi .v.alert{color:#b42318}.kpi .v.warn{color:#b54708}
.kpi .l{display:block;font-size:6.8pt;font-weight:bold;text-transform:uppercase;letter-spacing:.3pt;color:#5b6b7d;margin-top:2pt}
.chart .barcell,.barcell{width:30%;vertical-align:middle}
.bar{height:0;border-top:7pt solid #f26d32}
tr.other td{color:#5b6b7d;font-style:italic}tr.total td{font-weight:bold;border-top:1pt solid #10335e;border-bottom:0}
.callout{border-left:3pt solid #f26d32;background:#fff4ec;padding:5pt 8pt;margin:6pt 0;font-size:8.5pt}
.callout.info{border-left-color:#10335e;background:#eef2f7}
.note{font-size:7.5pt;color:#5b6b7d}.muted{color:#5b6b7d}
.ok{color:#067647;font-weight:bold}.warn-text{color:#b54708;font-weight:bold}
.over{color:#b42318;font-weight:bold}.soon{color:#b54708;font-weight:bold}
td.over{color:#b42318;font-weight:bold}
.sev-error{color:#b42318;font-weight:bold}.sev-warning{color:#b54708;font-weight:bold}.sev-info{color:#475467}
.lvl-high{border-left:3pt solid #b42318;font-weight:bold}.lvl-medium{border-left:3pt solid #f59e0b}.lvl-info{border-left:3pt solid #98a2b3}
.defs td.term{width:24%;font-weight:bold;color:#10335e}
</style></head><body>
"""




def after(*names, statuses=("Succeeded",)):
    return {n: list(statuses) for n in names}


def compose(value, *deps):
    return {"type": "Compose", "inputs": value, "runAfter": after(*deps)}


def query(source, predicate, *deps):
    return {"type": "Query", "inputs": {"from": source, "where": predicate},
            "runAfter": after(*deps)}


def select(source, mapping, *deps):
    return {"type": "Select", "inputs": {"from": source, "select": mapping},
            "runAfter": after(*deps)}


def loop(source, actions, *deps):
    return {"type": "Foreach", "foreach": source, "actions": actions,
            "runAfter": after(*deps),
            "runtimeConfiguration": {"concurrency": {"repetitions": 1}}}


def condition(expr, yes, no=None, deps=()):
    return {"type": "If", "expression": expr, "actions": yes,
            "else": {"actions": no or {}}, "runAfter": after(*deps)}


def setvar(name, value, *deps):
    return {"type": "SetVariable", "inputs": {"name": name, "value": value},
            "runAfter": after(*deps)}


def append(name, value, *deps, array=False):
    return {"type": "AppendToArrayVariable" if array else "AppendToStringVariable",
            "inputs": {"name": name, "value": value}, "runAfter": after(*deps)}


def api(conn, operation, parameters, *deps):
    return {"type": "OpenApiConnection", "runAfter": after(*deps),
            "inputs": {"host": {"apiId": f"/providers/Microsoft.PowerApps/apis/{conn}",
                                "connectionName": conn, "operationId": operation},
                       "parameters": parameters, "authentication": AUTH}}


def get(uri, *deps):
    return api(SP, "HttpRequest", {
        "dataset": SITE, "parameters/method": "GET", "parameters/uri": uri,
        "parameters/headers": {"Accept": "application/json;odata=nometadata"}}, *deps)


def post(uri, *deps):
    return api(SP, "HttpRequest", {
        "dataset": SITE, "parameters/method": "POST", "parameters/uri": uri,
        "parameters/headers": {"Accept": "application/json;odata=nometadata"}}, *deps)


def ensure_folders(*deps):
    """Create <week>, <week>/JSON and _System only when missing; no connector auto-create is assumed."""
    uris = "outputs('Report_Uris')"
    return {"type": "Scope", "runAfter": after(*deps), "actions": {
        "Find_Week_Folder": get(f"@{uris}?['findWeek']"),
        "Ensure_Week_Folder": condition("@empty(body('Find_Week_Folder')?['value'])", {
            "Create_Week_Folder": post(f"@{uris}?['createWeek']")}, deps=("Find_Week_Folder",)),
        "Find_Snapshot_Folder": get(f"@{uris}?['findSnapshot']", "Ensure_Week_Folder"),
        "Ensure_Snapshot_Folder": condition("@empty(body('Find_Snapshot_Folder')?['value'])", {
            "Create_Snapshot_Folder": post(f"@{uris}?['createSnapshot']")}, deps=("Find_Snapshot_Folder",)),
        "Ensure_System_Folder": condition("@empty(body('Find_System_Folder')?['value'])", {
            "Create_System_Folder": post(f"_api/web/folders/add('{SERVER_FOLDER}/{SYSTEM}')")},
            deps=("Ensure_Snapshot_Folder",)),
    }}


def stop(message, name):
    return {"type": "Scope", "runAfter": {}, "actions": {
        name + "_Reason": setvar("ReportStopReason", "@" + message),
        name + "_Fail": compose("@int(variables('ReportStopReason'))", name + "_Reason"),
    }}


def escape(expr):
    return f"replace(replace(replace(string(coalesce({expr},'')),'&','&amp;'),'<','&lt;'),'>','&gt;')"


def lit(text):
    return "'" + text.replace("'", "''") + "'"


def cat(*parts):
    """WDL concat with adjacent literals merged for compact, readable definitions."""
    merged = []
    for part in parts:
        if merged and part.startswith("'") and merged[-1].startswith("'") \
                and part.endswith("'") and merged[-1].endswith("'"):
            merged[-1] = merged[-1][:-1] + part[1:]
        else:
            merged.append(part)
    return merged[0] if len(merged) == 1 else "concat(" + ",".join(merged) + ")"


def clip(expr, size):
    """Escape and shorten long text without substring() range failures."""
    text = f"string(coalesce({expr},''))"
    return (f"if(greater(length({text}),{size}),concat({escape(f'take({text},{size - 1})')},"
            f"'&#8230;'),{escape(expr)})")


def num(expr, fmt="N0"):
    return f"formatNumber({expr},'{fmt}','en-US')"


def qty(expr):
    return (f"if(equals({expr},null),'Not recorded',"
            f"formatNumber(coalesce({expr},0),'#,##0.###','en-US'))")


def bar_width(value, scale):
    """Whole-percent bar width; positive values always show at least 1%."""
    # 100.0 forces float division (WDL div truncates integers); formatNumber rounds without int().
    return (f"if(and(greater({value},0),greater({scale},0)),formatNumber(max(1,min(100,div(mul({value},"
            f"100.0),if(greater({scale},0),{scale},1)))),'0','en-US'),'0')")


def bar(value, scale):
    # Borders render reliably in the OneDrive converter; backgrounds may be dropped.
    return (f"if(and(greater({value},0),greater({scale},0)),concat('<div class=\"bar\" style=\"width:',"
            f"string({bar_width(value, scale)}),'%\"></div>'),'')")


def share(value, scale):
    return (f"if(greater({scale},0),concat(formatNumber(div(mul({value},100.0),"
            f"if(greater({scale},0),{scale},1)),'0.0','en-US'),'%'),'&#8212;')")


def td(expr, cls=None, raw=False):
    opening = f'<td class="{cls}">' if cls else "<td>"
    return [lit(opening), expr if raw else escape(expr), lit("</td>")]


def row(*cells, cls=None):
    parts = [lit(f'<tr class="{cls}">' if cls else "<tr>")]
    for c in cells:
        parts.extend(c)
    parts.append(lit("</tr>"))
    return cat(*parts)


def grid(headers, rows, empty_text, cls="grid"):
    """Complete table expression; rows is an array of <tr> strings."""
    head = "".join(f'<th class="n">{h[1:]}</th>' if h.startswith("#") else f"<th>{h}</th>"
                   for h in headers)
    empty = f'<tr><td class="empty" colspan="{len(headers)}">{empty_text}</td></tr>'
    return cat(lit(f'<table class="{cls}"><thead><tr>{head}</tr></thead><tbody>'),
               f"if(empty({rows}),{lit(empty)},join({rows},''))", lit("</tbody></table>"))


def dataset(key):
    return f"variables('Data')?['{key}']"


def read_sources():
    """Sequential ID-keyset pages; never interpret a partial read as a full dataset."""
    read = {}
    read["Reset_Rows"] = setvar("Rows", [])
    read["Reset_Cursor"] = setvar("Cursor", 0, "Reset_Rows")
    read["Reset_Page_Count"] = setvar("PageCount", 1000, "Reset_Cursor")
    read["Reset_More_Pages"] = setvar("MorePages", True, "Reset_Page_Count")
    read["Get_Source_Fields"] = get(
        "_api/web/lists/getbytitle('@{items('Read_Sources')?['title']}')/fields"
        "?$select=InternalName&$top=5000", "Reset_More_Pages")
    read["Check_Field_Page"] = condition(
        "@or(greaterOrEquals(length(body('Get_Source_Fields')?['value']),5000),"
        "not(empty(body('Get_Source_Fields')?['odata.nextLink'])),"
        "not(empty(body('Get_Source_Fields')?['@odata.nextLink'])))",
        {"Stop_Field_Page": stop("'REPORT_FIELDS_INCOMPLETE'", "Field_Page")},
        deps=("Get_Source_Fields",))
    read["Source_Field_Names"] = select(
        "@body('Get_Source_Fields')?['value']", "@item()?['InternalName']", "Check_Field_Page")
    read["Missing_Fields"] = query(
        "@items('Read_Sources')?['fields']",
        "@not(contains(body('Source_Field_Names'),if(equals(item(),'Id'),'ID',item())))",
        "Source_Field_Names")
    read["Check_Fields"] = condition(
        "@not(empty(body('Missing_Fields')))",
        {"Stop_Field_Mismatch": stop(
            "concat('REPORT_SCHEMA_MISMATCH: ',items('Read_Sources')?['title'],' fields: ',"
            "join(body('Missing_Fields'),', '))", "Field_Mismatch")}, deps=("Missing_Fields",))
    pages = {
        "Read_Page": get(
            "_api/web/lists/getbytitle('@{items('Read_Sources')?['title']}')/items"
            "?$orderby=Id asc&$top=1000&$filter=Id gt @{variables('Cursor')}"),
        "Merged_Page": compose("@union(variables('Rows'),body('Read_Page')?['value'])", "Read_Page"),
        "Store_Page": setvar("Rows", "@outputs('Merged_Page')", "Merged_Page"),
        "Set_Page_Count": setvar("PageCount", "@length(body('Read_Page')?['value'])", "Store_Page"),
        "Set_More_Pages": setvar("MorePages",
            "@or(greaterOrEquals(variables('PageCount'),1000),"
            "not(empty(body('Read_Page')?['odata.nextLink'])),"
            "not(empty(body('Read_Page')?['@odata.nextLink'])))", "Set_Page_Count"),
        "Advance_Cursor": condition(
            "@greater(variables('PageCount'),0)",
            {"Set_Cursor": setvar("Cursor", "@int(last(body('Read_Page')?['value'])?['Id'])")},
            deps=("Set_More_Pages",)),
    }
    read["Page_Source"] = {"type": "Until", "runAfter": after("Check_Fields"),
                          "expression": "@not(variables('MorePages'))",
                          "limit": {"count": 60, "timeout": "PT1H"}, "actions": pages}
    read["Check_Complete_Read"] = condition(
        "@variables('MorePages')",
        {"Stop_Incomplete_Read": stop(
            "concat('REPORT_READ_LIMIT: ',items('Read_Sources')?['title'])", "Incomplete_Read")},
        deps=("Page_Source",))
    read["Merged_Data"] = compose(
        "@setProperty(variables('Data'),items('Read_Sources')?['key'],variables('Rows'))",
        "Check_Complete_Read")
    read["Store_Data"] = setvar("Data", "@outputs('Merged_Data')", "Merged_Data")
    read["Mark_Connected"] = append("Connected", "@items('Read_Sources')?['key']",
                                    "Store_Data", array=True)
    read["Coverage_Record"] = append("Coverage", {
        "Source": "@items('Read_Sources')?['title']", "Availability": "CONNECTED",
        "Records": "@length(variables('Rows'))"}, "Mark_Connected", array=True)
    # Snapshot only declared business fields, not OData metadata or sync timestamps.
    state_actions = {}
    for src in SOURCES:
        if src["state"] is None:
            continue
        state_actions["State_" + src["key"]] = condition(
            f"@equals(items('Read_Sources')?['key'],'{src['key']}')", {})
        actions = state_actions["State_" + src["key"]]["actions"]
        fields = {k: f"@item()?['{k}']" for k in src["state"]}
        fields.update({"ReportId": "@item()?['Id']",
                       "ReportProject": "@coalesce(item()?['ProjectNumber'],string(item()?['ProjectId']),'')"})
        actions["Snapshot_Fields_" + src["key"]] = select("@variables('Rows')", fields)
        actions["Normalize_" + src["key"]] = select(
            f"@body('Snapshot_Fields_{src['key']}')", {
                "key": f"@concat('{src['key']}:',string(item()?['ReportId']))",
                "source": src["key"], "project": "@item()?['ReportProject']",
                "state": "@string(item())"}, "Snapshot_Fields_" + src["key"])
        actions["Merge_State_" + src["key"]] = compose(
            f"@union(variables('SnapshotRows'),body('Normalize_{src['key']}'))",
            "Normalize_" + src["key"])
        actions["Store_State_" + src["key"]] = setvar(
            "SnapshotRows", f"@outputs('Merge_State_{src['key']}')", "Merge_State_" + src["key"])
    read["Snapshot_Source"] = {"type": "Scope", "runAfter": after("Coverage_Record"),
                               "actions": state_actions}
    return {
        "Find_Source": query("@body('List_Catalog')?['value']",
                             "@equals(item()?['Title'],items('Read_Sources')?['title'])"),
        "Source_Available": condition("@not(empty(body('Find_Source')))", read, {
            "Check_Required_Source": condition("@equals(items('Read_Sources')?['required'],true)",
                {"Stop_Missing_Source": stop("concat('REPORT_SOURCE_MISSING: ',"
                                              "items('Read_Sources')?['title'])", "Missing_Source")}),
            "Missing_Coverage": append("Coverage", {
                "Source": "@items('Read_Sources')?['title']", "Availability": "NOT CONNECTED",
                "Records": "N/A"}, array=True),
        }, deps=("Find_Source",)),
    }


CONNECTED = "variables('Connected')"


def counted(source, expr):
    return f"if(contains({CONNECTED},'{source}'),{num(f'length({expr})')},'&#8212;')"


def kpis(tiles):
    """KPI tiles: (label, value expression, alert predicate or None)."""
    parts = [lit('<table class="kpi"><tr>')]
    for label, value, alert in tiles:
        level = "warn" if label in ("No due date",) else "alert"
        parts += [lit('<td><span class="'), f"if({alert},'v {level}','v')" if alert else lit("v"),
                  lit('">'), value, lit(f'</span><span class="l">{label}</span></td>')]
    parts.append(lit("</tr></table>"))
    return parts


def label(expr):
    return (f"if(empty({expr}),'Not recorded',"
            f"coalesce(outputs('Status_Labels')?[string(coalesce({expr},''))],{expr}))")


def commitment_actions(p, eligible, target, top, dep, heading, company=False):
    """Vendor/currency totals; currencies are summarized and charted independently."""
    a = {}
    sv, sc = p + "Summarize_Vendors", p + "Summarize_Currencies"
    a[p + "Vendor_Currency_Keys"] = select(eligible, {"vendor": "@" + VENDOR, "currency": "@" + CURRENCY}, dep)
    a[p + "Reset_Vendor_Rows"] = setvar("VendorRows", [], p + "Vendor_Currency_Keys")
    a[p + "Reset_Currency_HTML"] = setvar("CurrencyHtml", "", p + "Reset_Vendor_Rows")
    a[p + "Reset_Chart_HTML"] = setvar("ChartHtml", "", p + "Reset_Currency_HTML")
    if not company:
        a["Reset_Register_Rows"] = setvar("RegisterRows", "", p + "Reset_Chart_HTML")
    lines = f"body('{p}Vendor_Lines')"
    a[sv] = loop(f"@union(body('{p}Vendor_Currency_Keys'),body('{p}Vendor_Currency_Keys'))", {
        p + "Vendor_Lines": query(eligible, f"@and(equals({VENDOR},items('{sv}')?['vendor']),"
                                            f"equals({CURRENCY},items('{sv}')?['currency']))"),
        p + "Vendor_Amounts": select(f"@{lines}", {
            "amount": "@formatNumber(item()?['LineTotal'],'0.############################','en-US')"},
            p + "Vendor_Lines"),
        p + "Vendor_PO_Numbers": select(f"@{lines}", "@item()?['PoNumber']", p + "Vendor_Lines"),
        p + "Vendor_XML": compose({"root": {"row": f"@body('{p}Vendor_Amounts')"}}, p + "Vendor_Amounts"),
        p + "Vendor_Total": compose(
            f"@float(string(xpath(xml(outputs('{p}Vendor_XML')),'sum(/root/row/amount)')))", p + "Vendor_XML"),
        p + "Append_Vendor": append("VendorRows", {
            "Vendor": f"@items('{sv}')?['vendor']", "Currency": f"@items('{sv}')?['currency']",
            "Lines": f"@length({lines})",
            "POs": f"@length(union(body('{p}Vendor_PO_Numbers'),body('{p}Vendor_PO_Numbers')))",
            "Total": f"@outputs('{p}Vendor_Total')",
        }, p + "Vendor_Total", p + "Vendor_PO_Numbers", array=True),
    }, p + "Reset_Chart_HTML" if company else "Reset_Register_Rows")
    a[p + "Currency_Keys"] = select("@variables('VendorRows')", "@item()?['Currency']", sv)
    cur = f"items('{sc}')"
    total = f"outputs('{p}Currency_Total')"
    ranked = f"outputs('{p}Ranked_Vendors')"
    cur_lines = f"body('{p}Currency_Lines')"
    pos = f"length(union(body('{p}Currency_PO_Numbers'),body('{p}Currency_PO_Numbers')))"
    other_amount = f"sub({total},outputs('{p}Top_Total'))"
    other_lines = f"sub(float(string(length({cur_lines}))),outputs('{p}Top_Lines'))"
    other_row = cat(
        lit('<tr class="other"><td>Other vendors ('), f"string(sub(length({ranked}),{top}))",
        lit(')</td><td class="n">&#8212;</td><td class="n">'), num(other_lines),
        lit('</td><td class="n">'), num(other_amount, "N2"), lit('</td><td class="barcell">'),
        bar(other_amount, total), lit('</td><td class="n">'), share(other_amount, total), lit("</td></tr>"))
    total_row = cat(
        lit('<tr class="total"><td>Total</td><td class="n">'), num(pos), lit('</td><td class="n">'),
        num(f"length({cur_lines})"), lit('</td><td class="n">'), num(total, "N2"),
        lit('</td><td></td><td class="n">100.0%</td></tr>'))
    currency_cells = [td(cur)]
    if company:
        projects = f"body('{p}Currency_Projects')"
        currency_cells.append(td(num(f"length(union({projects},{projects}))"), "n", raw=True))
    currency_cells += [td(num(pos), "n", raw=True), td(num(f"length({cur_lines})"), "n", raw=True),
                       td(num(f"length(body('{p}Currency_Vendors'))"), "n", raw=True),
                       td(num(total, "N2"), "n", raw=True)]
    a[sc] = loop(f"@union(body('{p}Currency_Keys'),body('{p}Currency_Keys'))", {
        p + "Currency_Lines": query(eligible, f"@equals({CURRENCY},{cur})"),
        p + "Currency_PO_Numbers": select(f"@{cur_lines}", "@item()?['PoNumber']", p + "Currency_Lines"),
        p + "Currency_Projects": select(f"@{cur_lines}", "@item()?['ProjectNumber']", p + "Currency_PO_Numbers"),
        p + "Currency_Vendors": query("@variables('VendorRows')", f"@equals(item()?['Currency'],{cur})",
                                      p + "Currency_Projects"),
        p + "Currency_Amounts": select(f"@body('{p}Currency_Vendors')", {
            "amount": "@formatNumber(item()?['Total'],'0.############################','en-US')"},
            p + "Currency_Vendors"),
        p + "Currency_XML": compose({"root": {"row": f"@body('{p}Currency_Amounts')"}}, p + "Currency_Amounts"),
        p + "Currency_Total": compose(
            f"@float(string(xpath(xml(outputs('{p}Currency_XML')),'sum(/root/row/amount)')))", p + "Currency_XML"),
        p + "Ranked_Vendors": compose(f"@reverse(sort(body('{p}Currency_Vendors'),'Total'))", p + "Currency_Total"),
        p + "Top_Vendor_Amounts": select(f"@take({ranked},{top})", {
            "amount": "@formatNumber(item()?['Total'],'0.############################','en-US')",
            "lines": "@string(item()?['Lines'])"}, p + "Ranked_Vendors"),
        p + "Top_XML": compose({"root": {"row": f"@body('{p}Top_Vendor_Amounts')"}}, p + "Top_Vendor_Amounts"),
        p + "Top_Total": compose(
            f"@float(string(xpath(xml(outputs('{p}Top_XML')),'sum(/root/row/amount)')))", p + "Top_XML"),
        p + "Top_Lines": compose(
            f"@float(string(xpath(xml(outputs('{p}Top_XML')),'sum(/root/row/lines)')))", p + "Top_Total"),
        p + "Vendor_Bars": select(f"@take({ranked},{top})", "@" + row(
            td(clip("item()?['Vendor']", 44), raw=True), td(num("item()?['POs']"), "n", raw=True),
            td(num("item()?['Lines']"), "n", raw=True), td(num("item()?['Total']", "N2"), "n", raw=True),
            td(bar("item()?['Total']", total), "barcell", raw=True),
            td(share("item()?['Total']", total), "n", raw=True)), p + "Top_Lines"),
        p + "Append_Currency_Row": append("CurrencyHtml", "@" + row(*currency_cells), p + "Vendor_Bars"),
        **({} if company else {
            "Register_Rows": select(f"@{ranked}", "@" + row(
                td(clip("item()?['Vendor']", 60), raw=True), td("item()?['Currency']"),
                td(num("item()?['POs']"), "n", raw=True), td(num("item()?['Lines']"), "n", raw=True),
                td(num("item()?['Total']", "N2"), "n", raw=True)), p + "Append_Currency_Row"),
            "Append_Register_Rows": append("RegisterRows", "@join(body('Register_Rows'),'')", "Register_Rows"),
        }),
        p + "Append_Vendor_Chart": append("ChartHtml", "@" + cat(
            lit("<h3>Vendors &#8212; "), escape(cur), lit(" ("),
            f"if(greater(length({ranked}),{top}),concat('top {top} of ',string(length({ranked})),' by commitment'),"
            "'by commitment')",
            lit(f"{', all projects' if company else ''})</h3>"
                '<table class="grid chart"><thead><tr><th>Vendor</th><th class="n">POs</th>'
                '<th class="n">Lines</th><th class="n">Commitment</th><th>Share of currency total</th>'
                '<th class="n">Share</th></tr></thead><tbody>'),
            f"join(body('{p}Vendor_Bars'),'')", f"if(greater(length({ranked}),{top}),{other_row},'')",
            total_row, lit("</tbody></table>")), p + "Append_Currency_Row"),
    }, p + "Currency_Keys")
    head = "<th>Currency</th>" + ('<th class="n">Projects</th>' if company else "") + (
        '<th class="n">POs</th><th class="n">Lines</th><th class="n">Vendors</th>'
        '<th class="n">Commitment</th>')
    span = 6 if company else 5
    a[p + "Commitment_HTML"] = append(target, "@" + cat(
        lit(f'<h3>{heading}</h3><table class="grid"><thead><tr>{head}</tr></thead><tbody>'),
        f"if(empty(variables('CurrencyHtml')),"
        f"{lit(f'<tr><td class=\"empty\" colspan=\"{span}\">No eligible commitment lines recorded. '
               'This does not establish zero obligations.</td></tr>')},variables('CurrencyHtml'))",
        lit("</tbody></table>"), "variables('ChartHtml')",
        lit('<p class="note">Commitment = active, importable, non-cancelled PO lines with a recorded '
            "line total. Currencies are never combined. Bars show each vendor's share of its currency "
            "total; credits appear numerically without a bar. Not actual expenditure or invoiced value.</p>")),
        sc)
    return a, p + "Commitment_HTML"


def outstanding_view():
    day = due_day()
    days = f"div(sub(ticks({TODAY}),ticks({day})),{DAY_TICKS})"
    ordered, received = "item()?['QtyOrdered']", "item()?['QtyReceived']"
    return {
        # Ticks share one width for in-range dates, so the string sorts by due day, then PO, then record.
        "Rank": f"@concat(string(ticks({day})),'|',coalesce(item()?['PoNumber'],''),'|',"
                "formatNumber(coalesce(item()?['Id'],0),'0000000000','en-US'))",
        "Due": f"@if(empty(item()?['DueDate']),'<span class=\"muted\">Not recorded</span>',"
               f"concat(formatDateTime({day},'dd MMM yyyy'),'<br>',if(greater({days},0),"
               f"concat('<span class=\"over\">',string({days}),' d overdue</span>'),"
               f"if(equals({days},0),'<span class=\"soon\">Due today</span>',"
               f"concat('<span class=\"muted\">in ',string(sub(0,{days})),' d</span>')))))",
        "PO": "@" + escape("item()?['PoNumber']"),
        "Vendor": "@" + clip("item()?['Supplier']", 30),
        "Part": "@" + clip("item()?['PartNumber']", 22),
        "Brief": "@" + clip("item()?['ItemDescription']", 60),
        "Description": "@" + clip("item()?['ItemDescription']", 75),
        "Status": "@" + escape(label("item()?['LineStatus']")),
        "Ordered": "@" + qty(ordered),
        "Received": "@" + qty(received),
        "Remaining": f"@if(or(equals({ordered},null),equals({received},null)),'Unknown',"
                     f"formatNumber(max(0,sub(coalesce({ordered},0),coalesce({received},0))),'#,##0.###','en-US'))",
        "Unit": "@if(empty(item()?['UoM']),'&#8212;'," + escape("item()?['UoM']") + ")",
    }


def project_actions():
    a = {}
    p = "items('Report_Projects')?['ProjectNumber']"
    title = "items('Report_Projects')?['Title']"
    a["Project_PO"] = query(f"@{dataset('po')}",
                            f"@and(equals(item()?['ProjectNumber'],{p}),equals(item()?['IsActive'],true))")
    a["Project_Exceptions"] = query(f"@{dataset('exceptions')}",
        f"@and(equals(item()?['ProjectNumber'],{p}),equals(item()?['IsOpen'],true))", "Project_PO")
    a["Project_Requisitions"] = query(f"@{dataset('requisitions')}",
        "@equals(item()?['ProjectId'],items('Report_Projects')?['Id'])", "Project_Exceptions")
    a["Project_Runs"] = query(f"@{dataset('runs')}",
        f"@and(equals(item()?['ProjectNumber'],{p}),equals(item()?['Importer'],'PO Tracker'))",
        "Project_Requisitions")
    a["Latest_Run"] = compose(
        "@if(empty(body('Project_Runs')),json('{}'),last(sort(body('Project_Runs'),'Id')))", "Project_Runs")
    created = f"coalesce(outputs('Latest_Run')?['Created'],'{NO_DUE}')"
    a["Import_State"] = compose(
        "@if(not(contains(variables('Connected'),'runs')),'Import history not connected',"
        "if(empty(body('Project_Runs')),'No PO Tracker import',"
        "if(not(equals(outputs('Latest_Run')?['RunStatus'],'SUCCEEDED')),"
        "concat('Last import ',toLower(string(coalesce(outputs('Latest_Run')?['RunStatus'],'unknown')))),"
        f"if(less(ticks({created}),ticks(addHours(outputs('Report_Started'),-36))),"
        "'Import older than 36 hours','Current'))))", "Latest_Run")
    a["Import_Time"] = compose(
        f"@if(empty(body('Project_Runs')),'&#8212;',concat(formatDateTime({created},'dd MMM yyyy HH:mm'),' UTC'))",
        "Import_State")
    a["Eligible_Commitments"] = query("@body('Project_PO')", COMMITMENT, "Import_Time")
    a["Outstanding_Lines"] = query("@body('Project_PO')", OUTSTANDING, "Eligible_Commitments")
    a["Overdue_Lines"] = query("@body('Outstanding_Lines')", OVERDUE, "Outstanding_Lines")
    a["Undated_Lines"] = query("@body('Outstanding_Lines')", UNDATED, "Overdue_Lines")
    a["Placed_PO_Lines"] = query("@body('Project_PO')", "@not(empty(item()?['PoNumber']))", "Undated_Lines")
    a["Project_PO_Numbers"] = select("@body('Placed_PO_Lines')", "@item()?['PoNumber']", "Placed_PO_Lines")
    a["Project_Errors"] = query("@body('Project_Exceptions')", "@equals(item()?['Severity'],'ERROR')",
                                "Project_PO_Numbers")
    a["Project_Warnings"] = query("@body('Project_Exceptions')", "@equals(item()?['Severity'],'WARNING')",
                                  "Project_Errors")
    # Requisition-only projects are listed in coverage and Appendix C, not as empty detail pages.
    has_section = "or(greater(length(body('Project_PO')),0),greater(length(body('Project_Exceptions')),0))"
    a["Requisition_Rows"] = select("@body('Project_Requisitions')", "@" + row(
        td(p, "nowrap"), td(clip("item()?['Title']", 80), raw=True), td("string(item()?['Id'])", "n")),
        "Project_Warnings")
    a["Append_Requisitions"] = append("RequisitionRows", "@join(body('Requisition_Rows'),'')",
                                      "Requisition_Rows")
    s = {}
    current = "equals(outputs('Import_State'),'Current')"
    s["Project_Heading"] = append("ProjectHtml", "@" + cat(
        lit('<section class="page"><h2><span class="eyebrow">Project detail</span>'), escape(p),
        lit(" &#8212; "), escape(title), lit('</h2><p class="meta">Latest PO Tracker import: <span class="'),
        f"if({current},'ok','warn-text')", lit('">'), escape("outputs('Import_State')"),
        lit("</span> &#183; "), "outputs('Import_Time')", lit("</p>"),
        f"if({current},'',{lit('<div class=\"callout\">Import requires review. ERP values for this project '
                               'may be incomplete or stale; an empty dataset does not establish zero '
                               'commitments.</div>')})",
        *kpis([
            ("Active PO lines", counted("po", "body('Project_PO')"), None),
            ("Purchase orders", counted("po", "union(body('Project_PO_Numbers'),body('Project_PO_Numbers'))"), None),
            ("Outstanding material", counted("po", "body('Outstanding_Lines')"), None),
            ("Overdue", counted("po", "body('Overdue_Lines')"), "greater(length(body('Overdue_Lines')),0)"),
            ("No due date", counted("po", "body('Undated_Lines')"), "greater(length(body('Undated_Lines')),0)"),
            ("Open findings", counted("exceptions", "body('Project_Exceptions')"),
             "greater(length(body('Project_Errors')),0)"),
        ])))
    commit, dep = commitment_actions("", "@body('Eligible_Commitments')", "ProjectHtml", TOP_VENDORS,
                                     "Project_Heading", "Commitments by currency")
    s.update(commit)
    s["Vendor_Register_HTML"] = append("VendorAppendix", "@if(empty(variables('RegisterRows')),''," + cat(
        lit("<h3>"), escape(p), lit(" &#8212; "), escape(title), lit("</h3>"
            '<table class="grid"><thead><tr><th>Vendor</th><th>Currency</th><th class="n">POs</th>'
            '<th class="n">Lines</th><th class="n">Commitment</th></tr></thead><tbody>'),
        "variables('RegisterRows')", lit("</tbody></table>")) + ")", dep)
    s["Status_Keys"] = select("@body('Project_PO')", "@item()?['LineStatus']", "Vendor_Register_HTML")
    s["Reset_Status_Rows"] = setvar("StatusRows", [], "Status_Keys")
    s["Summarize_Statuses"] = loop("@union(body('Status_Keys'),body('Status_Keys'))", {
        "Status_Lines": query("@body('Project_PO')", "@equals(item()?['LineStatus'],items('Summarize_Statuses'))"),
        "Append_Status": append("StatusRows", {
            "Status": "@items('Summarize_Statuses')", "Count": "@length(body('Status_Lines'))"},
            "Status_Lines", array=True),
    }, "Reset_Status_Rows")
    active = "float(string(length(body('Project_PO'))))"
    count = "float(string(item()?['Count']))"
    s["Status_Bars"] = select("@reverse(sort(variables('StatusRows'),'Count'))", "@" + row(
        td(label("item()?['Status']")), td(num("item()?['Count']"), "n", raw=True),
        td(bar(count, active), "barcell", raw=True), td(share(count, active), "n", raw=True)),
        "Summarize_Statuses")
    s["Status_Chart"] = append("ProjectHtml", "@" + cat(
        lit("<h3>PO line status</h3>"),
        grid(["Status", "#Lines", "Share of active lines", "#Share"], "body('Status_Bars')",
             "No active PO lines recorded."),
        lit('<p class="note">Line counts by procurement status; not a measure of project completion.</p>')),
        "Status_Bars")
    s["Outstanding_View"] = select("@body('Outstanding_Lines')", outstanding_view(), "Status_Chart")
    s["Outstanding_Priority"] = compose("@sort(body('Outstanding_View'),'Rank')", "Outstanding_View")
    s["Priority_Rows"] = select(f"@take(outputs('Outstanding_Priority'),{PRIORITY_LINES})", "@" + row(
        td("item()?['Due']", "nowrap", raw=True), td("item()?['PO']", "nowrap", raw=True),
        td("item()?['Vendor']", raw=True), td("item()?['Brief']", raw=True),
        td("item()?['Status']", raw=True), td("item()?['Remaining']", "n", raw=True),
        td("item()?['Unit']", "nowrap", raw=True)), "Outstanding_Priority")
    outstanding = "length(body('Outstanding_Lines'))"
    s["Priority_Table"] = append("ProjectHtml", "@" + cat(
        lit("<h3>Priority outstanding material lines</h3><p>"),
        f"if(empty(body('Outstanding_Lines')),'No outstanding material lines.',concat('Showing ',"
        f"string(min({outstanding},{PRIORITY_LINES})),' of ',{num(outstanding)},"
        "'. Ordered by due date: overdue first, then upcoming; lines without a due date follow. "
        "Full list in Appendix A.'))",
        lit("</p>"),
        "if(empty(body('Outstanding_Lines')),'',"
        + grid(["Due", "PO", "Vendor", "Description", "Status", "#Remaining", "Unit"],
               "body('Priority_Rows')", "") + ")"), "Priority_Rows")
    s["Appendix_Rows"] = select(f"@take(outputs('Outstanding_Priority'),{APPENDIX_LINES})", "@" + row(
        td("item()?['PO']", "nowrap", raw=True), td("item()?['Vendor']", "vendor", raw=True),
        td("item()?['Part']", "part", raw=True),
        td("item()?['Description']", "desc", raw=True), td("item()?['Status']", raw=True),
        td("item()?['Ordered']", "n", raw=True), td("item()?['Received']", "n", raw=True),
        td("item()?['Remaining']", "n", raw=True), td("item()?['Unit']", "nowrap", raw=True),
        td("item()?['Due']", "nowrap", raw=True)), "Priority_Table")
    s["Outstanding_Appendix_HTML"] = append("OutstandingAppendix", "@if(empty(body('Outstanding_Lines')),'',"
        + cat(lit("<h3>"), escape(p), lit(" &#8212; "), escape(title), lit("</h3>"),
              grid(["PO", "Vendor", "Part", "Description", "Status", "#Ordered", "#Received",
                    "#Remaining", "Unit", "Due"], "body('Appendix_Rows')", "", "grid dense"),
              f"if(greater({outstanding},{APPENDIX_LINES}),concat('<p class=\"note\">Showing the first "
              f"{APPENDIX_LINES} of ',{num(outstanding)},' lines by priority; the remainder are in ERP PO "
              "Lines.</p>'),'')") + ")", "Appendix_Rows")
    s["Finding_Keys"] = select("@body('Project_Exceptions')", {
        "Severity": "@coalesce(item()?['Severity'],'(UNSPECIFIED)')",
        "ExceptionCode": "@coalesce(item()?['ExceptionCode'],'(UNSPECIFIED)')",
    }, "Outstanding_Appendix_HTML")
    s["Reset_Finding_Rows"] = setvar("FindingRows", [], "Finding_Keys")
    s["Summarize_Findings"] = loop("@union(body('Finding_Keys'),body('Finding_Keys'))", {
        "Matching_Findings": query("@body('Project_Exceptions')",
            "@and(equals(coalesce(item()?['Severity'],'(UNSPECIFIED)'),items('Summarize_Findings')?['Severity']),"
            "equals(coalesce(item()?['ExceptionCode'],'(UNSPECIFIED)'),"
            "items('Summarize_Findings')?['ExceptionCode']))"),
        "Finding_Messages": select("@body('Matching_Findings')", "@coalesce(item()?['Message'],'')",
                                   "Matching_Findings"),
        "Append_Finding_Group": append("FindingRows", {
            "Severity": "@items('Summarize_Findings')?['Severity']",
            "ExceptionCode": "@items('Summarize_Findings')?['ExceptionCode']",
            "Message": "@first(body('Finding_Messages'))",
            "Variants": "@length(union(body('Finding_Messages'),body('Finding_Messages')))",
            "Count": "@length(body('Matching_Findings'))",
            # Severity first (ERROR, WARNING, INFO, other), then most records first.
            "Priority": "@add(mul(if(equals(items('Summarize_Findings')?['Severity'],'ERROR'),0,"
                        "if(equals(items('Summarize_Findings')?['Severity'],'WARNING'),1,"
                        "if(equals(items('Summarize_Findings')?['Severity'],'INFO'),2,3))),1000000),"
                        "sub(999999,min(999999,length(body('Matching_Findings')))))",
        }, "Finding_Messages", array=True),
    }, "Reset_Finding_Rows")
    severity = ("concat('<td class=\"sev-',if(equals(item()?['Severity'],'ERROR'),'error',"
                "if(equals(item()?['Severity'],'WARNING'),'warning','info')),'\">',"
                + escape("item()?['Severity']") + ",'</td>')")
    s["Finding_Rows"] = select("@sort(variables('FindingRows'),'Priority')", "@" + cat(
        lit("<tr>"), severity, *td(clip("item()?['ExceptionCode']", 40), raw=True),
        *td(cat(clip("item()?['Message']", 140), "if(greater(item()?['Variants'],1),concat("
                "'<br><span class=\"muted\">Example shown; ',string(item()?['Variants']),"
                "' distinct messages in this group</span>'),'')"), raw=True),
        *td(num("item()?['Count']"), "n", raw=True),
        lit("</tr>")), "Summarize_Findings")
    s["Exception_Table"] = append("ProjectHtml", "@" + cat(
        lit("<h3>Open data-quality findings</h3>"),
        grid(["Severity", "Code", "Finding", "#Records"], "body('Finding_Rows')", "No open findings."),
        lit('<p class="note">Counts are finding records, not unique PO lines; findings are grouped by severity '
            "and code, most records first; where messages differ, the first is shown as an example. INFO findings are advisory. Individual records remain in ERP "
            "Import Exceptions and the report JSON snapshot.</p>")), "Finding_Rows")
    s["End_Project"] = append("ProjectHtml", "</section>", "Exception_Table")
    a["Project_Section"] = condition(f"@{has_section}", s, deps=("Append_Requisitions",))
    a["Record_Project"] = append("ProjectSummary", {
        "Project": f"@{p}", "Name": f"@{title}",
        "Lines": "@length(body('Project_PO'))", "Eligible": "@length(body('Eligible_Commitments'))",
        "Outstanding": "@length(body('Outstanding_Lines'))", "Overdue": "@length(body('Overdue_Lines'))",
        "Undated": "@length(body('Undated_Lines'))", "Findings": "@length(body('Project_Exceptions'))",
        "Requisitions": "@length(body('Project_Requisitions'))",
        "ImportState": "@outputs('Import_State')", "ImportTime": "@outputs('Import_Time')",
        "Section": f"@{has_section}",
    }, "Project_Section", array=True)
    return a


def diff_actions():
    a = {}
    a["Previous_Keys"] = select("@variables('Previous')?['rows']", "@item()?['key']")
    a["Previous_States"] = select("@variables('Previous')?['rows']",
        "@concat(item()?['key'],'#',item()?['state'])", "Previous_Keys")
    a["Current_Keys"] = select("@variables('SnapshotRows')", "@item()?['key']", "Previous_States")
    a["Added_Records"] = query("@variables('SnapshotRows')",
        "@and(contains(variables('Previous')?['connected'],item()?['source']),"
        "not(contains(body('Previous_Keys'),item()?['key'])))", "Current_Keys")
    a["Changed_Records"] = query("@variables('SnapshotRows')",
        "@and(contains(body('Previous_Keys'),item()?['key']),"
        "not(contains(body('Previous_States'),concat(item()?['key'],'#',item()?['state']))))", "Added_Records")
    a["Removed_Records"] = query("@variables('Previous')?['rows']",
        "@and(contains(variables('Connected'),item()?['source']),"
        "not(contains(body('Current_Keys'),item()?['key'])))", "Changed_Records")
    a["Change_Sources"] = loop("@outputs('Source_Config')", {
        "Source_Added": query("@body('Added_Records')",
                              "@equals(item()?['source'],items('Change_Sources')?['key'])"),
        "Source_Changed": query("@body('Changed_Records')",
                                "@equals(item()?['source'],items('Change_Sources')?['key'])", "Source_Added"),
        "Source_Removed": query("@body('Removed_Records')",
                                "@equals(item()?['source'],items('Change_Sources')?['key'])", "Source_Changed"),
        "Append_Change_Row": append("ChangeRows", {
            "Source": "@items('Change_Sources')?['title']",
            "Added": "@length(body('Source_Added'))", "Changed": "@length(body('Source_Changed'))",
            "Removed": "@length(body('Source_Removed'))"}, "Source_Removed", array=True),
    }, "Removed_Records")
    a["Change_Rows"] = select(
        "@variables('ChangeRows')", "@" + row(td("item()?['Source']"), *[
            td(num(f"item()?['{k}']"), "n", raw=True) for k in ("Added", "Changed", "Removed")]),
        "Change_Sources")
    previous = cat(escape("variables('Previous')?['reportId']"), lit(" (captured "),
                   "formatDateTime(variables('Previous')?['capturedAt'],'dd MMM yyyy HH:mm')", lit(" UTC)"))
    counts = cat(num("length(body('Added_Records'))"), lit(" added, "),
                 num("length(body('Changed_Records'))"), lit(" changed, "),
                 num("length(body('Removed_Records'))"), lit(" removed"))
    a["Set_Change_Summary"] = setvar("ChangeSummary", "@" + cat(
        lit("Compared with "), previous, lit(": "), counts,
        lit(" record(s). Detail by source follows the project sections.")), "Change_Rows")
    a["Set_Change_HTML"] = setvar("ChangeHtml", "@" + cat(
        lit('<section class="keep"><h2>Changes since previous report</h2><p>Compared with '), previous,
        lit(": "), counts, lit(" record(s).</p>"),
        grid(["ERP source", "#Added", "#Changed", "#Removed"], "body('Change_Rows')", "No comparable sources."),
        lit('<p class="note">Changes are record-level differences in declared ERP fields, not financial '
            "variances. Only sources connected in both reports are compared. Record detail is in Appendix D.</p>"
            "</section>")), "Set_Change_Summary")
    detail = {}
    for name in ("Added", "Changed", "Removed"):
        detail[name] = f"body('{name}_Detail')"
        a[name + "_Detail"] = select(f"@take(body('{name}_Records'),100)", "@" + row(
            td("coalesce(outputs('Source_Titles')?[item()?['source']],item()?['source'])"),
            td("last(split(item()?['key'],':'))", "n"), td("item()?['project']")),
            "Set_Change_HTML" if name == "Added" else ("Added_Detail" if name == "Changed" else "Changed_Detail"))
    parts = []
    for name in ("Added", "Changed", "Removed"):
        parts += [lit(f"<h3>{name} records ("), num(f"length(body('{name}_Records'))"),
                  lit("; first 100 shown)</h3>"),
                  grid(["ERP source", "#Record ID", "Project"], detail[name], f"No {name.lower()} records.")]
    a["Set_Change_Appendix"] = setvar("ChangeAppendix", "@" + cat(*parts), "Removed_Detail")
    return a


def build_definition():
    initial_data = {s["key"]: [] for s in SOURCES}
    vars_ = [
        ("Data", "object", initial_data), ("Rows", "array", []),
        ("Cursor", "integer", 0), ("PageCount", "integer", 1000),
        ("MorePages", "boolean", True),
        ("Connected", "array", []), ("Coverage", "array", []),
        ("SnapshotRows", "array", []),
        ("Previous", "object", {"schemaVersion": SCHEMA, "rows": [], "connected": [], "capturedAt": ""}),
        ("Html", "string", HEADER), ("ProjectHtml", "string", ""),
        ("VendorRows", "array", []), ("CurrencyHtml", "string", ""), ("ChartHtml", "string", ""), ("RegisterRows", "string", ""),
        ("StatusRows", "array", []), ("FindingRows", "array", []), ("ProjectSummary", "array", []),
        ("OutstandingAppendix", "string", ""), ("VendorAppendix", "string", ""),
        ("RequisitionRows", "string", ""), ("ChangeRows", "array", []),
        ("ChangeSummary", "string", ""), ("ChangeHtml", "string", ""), ("ChangeAppendix", "string", ""),
        ("ReportStopReason", "string", ""), ("BaselinePath", "string", ""),
    ]
    actions = {}
    previous_init = None
    for name, type_, value in vars_:
        action_name = "Initialize_" + name
        actions[action_name] = {
            "type": "InitializeVariable",
            "runAfter": after(previous_init) if previous_init else {},
            "inputs": {"variables": [{"name": name, "type": type_, "value": value}]}}
        previous_init = action_name
    a = {}
    a["Report_Started"] = compose("@utcNow()")
    a["Report_Date"] = compose(f"@convertFromUtc(outputs('Report_Started'),'{TZ}','yyyy-MM-dd')",
                               "Report_Started")
    a["Report_Name"] = compose(
        "@concat('ERP-Report-',formatDateTime(outputs('Report_Started'),'yyyyMMdd-HHmmss'),"
        "'-',workflow()?['run']?['name'])", "Report_Date")
    # ISO 8601 week (Monday-Sunday) of the Houston report date; the week's Thursday fixes its year.
    a["Week_Start"] = compose("@addDays(outputs('Report_Date'),"
                              "sub(0,mod(add(dayOfWeek(outputs('Report_Date')),6),7)),'yyyy-MM-dd')",
                              "Report_Name")
    thursday = "addDays(outputs('Week_Start'),3,'yyyy-MM-dd')"
    sunday = "addDays(outputs('Week_Start'),6,'yyyy-MM-dd')"
    a["Week_Key"] = compose(f"@concat(formatDateTime({thursday},'yyyy'),'-W',"
                            f"formatNumber(add(div(sub(dayOfYear({thursday}),1),7),1),'00'))", "Week_Start")
    a["Week_Folder"] = compose("@concat(outputs('Week_Key'),' (',formatDateTime(outputs('Week_Start'),"
                               f"'dd MMM'),' - ',formatDateTime({sunday},'dd MMM'),')')", "Week_Key")
    a["Week_Label"] = compose("@concat(outputs('Week_Key'),' &#183; ',formatDateTime(outputs('Week_Start'),"
                              f"'dd MMM'),' &#8211; ',formatDateTime({sunday},'dd MMM yyyy'))", "Week_Folder")
    stamp = "formatDateTime(outputs('Report_Started'),'yyyyMMdd-HHmmss')"
    a["Report_Files"] = compose({
        "folder": f"@concat('{REPORT_FOLDER}/',outputs('Week_Folder'))",
        "snapshotFolder": f"@concat('{REPORT_FOLDER}/',outputs('Week_Folder'),'/{SNAPSHOT_FOLDER}')",
        "weekPath": f"@concat('{SERVER_FOLDER}/',outputs('Week_Folder'))",
        "pdf": f"@concat('{REPORT_TITLE} - ',outputs('Week_Key'),'.pdf')",
        "pending": f"@concat('{REPORT_TITLE} - ',outputs('Week_Key'),' - run ',{stamp},'.pdf')",
        "snapshot": f"@concat('{REPORT_KEY}-Snapshot-',{stamp},'.json')",
    }, "Week_Label")
    files = "outputs('Report_Files')"
    week = f"{files}?['weekPath']"
    a["Report_Uris"] = compose({
        "findWeek": f"@concat('_api/web/GetFolderByServerRelativeUrl(''{SERVER_FOLDER}'')/Folders"
                    "?$select=Name&$filter=Name eq ''',outputs('Week_Folder'),'''')",
        "createWeek": f"@concat('_api/web/folders/add(''',{week},''')')",
        "findSnapshot": f"@concat('_api/web/GetFolderByServerRelativeUrl(''',{week},''')/Folders"
                        f"?$select=Name&$filter=Name eq ''{SNAPSHOT_FOLDER}''')",
        "createSnapshot": f"@concat('_api/web/folders/add(''',{week},'/{SNAPSHOT_FOLDER}'')')",
        "findPdf": f"@concat('_api/web/GetFolderByServerRelativeUrl(''',{week},''')/Files"
                   f"?$select=Name&$filter=Name eq ''',{files}?['pdf'],'''')",
        "recyclePdf": f"@concat('_api/web/GetFileByServerRelativeUrl(''',{week},'/',{files}?['pdf'],"
                      "''')/recycle()')",
        "publishPdf": f"@concat('_api/web/GetFileByServerRelativeUrl(''',{week},'/',{files}?['pending'],"
                      f"''')/moveto(newurl=''',{week},'/',{files}?['pdf'],''',flags=1)')",
    }, "Report_Files")
    a["Status_Labels"] = compose(STATUS_LABELS, "Report_Uris")
    a["Source_Titles"] = compose({s["key"]: s["title"] for s in SOURCES}, "Status_Labels")
    a["List_Catalog"] = get("_api/web/lists?$select=Title&$top=5000", "Source_Titles")
    a["Check_Catalog"] = condition(
        "@or(greaterOrEquals(length(body('List_Catalog')?['value']),5000),"
        "not(empty(body('List_Catalog')?['odata.nextLink'])),"
        "not(empty(body('List_Catalog')?['@odata.nextLink'])))",
        {"Stop_Catalog_Limit": stop("'REPORT_CATALOG_INCOMPLETE'", "Catalog_Limit")},
        deps=("List_Catalog",))
    a["Source_Config"] = compose(SOURCES, "Check_Catalog")
    a["Read_Sources"] = loop("@outputs('Source_Config')", read_sources(), "Source_Config")
    a["Report_Capture_End"] = compose("@utcNow()", "Read_Sources")
    a["Project_Keys"] = select(f"@{dataset('projects')}", "@item()?['ProjectNumber']",
                                "Report_Capture_End")
    a["Missing_Project_Keys"] = query(f"@{dataset('projects')}",
                                      "@empty(item()?['ProjectNumber'])", "Project_Keys")
    a["Check_Project_Keys"] = condition(
        "@or(not(empty(body('Missing_Project_Keys'))),"
        "not(equals(length(body('Project_Keys')),length(union(body('Project_Keys'),body('Project_Keys'))))))",
        {"Stop_Project_Keys": stop("'REPORT_PROJECT_KEYS_MISSING_OR_DUPLICATE'", "Project_Keys")},
        deps=("Missing_Project_Keys",))
    a["Orphan_PO_Lines"] = query(f"@{dataset('po')}",
        "@and(equals(item()?['IsActive'],true),not(contains(body('Project_Keys'),item()?['ProjectNumber'])))",
        "Check_Project_Keys")
    # The baseline lives in _System; a v1.1 baseline in the library root is the one-time fallback.
    a["Find_System_Folder"] = get(
        f"_api/web/GetFolderByServerRelativeUrl('{SERVER_FOLDER}')/Folders"
        f"?$select=Name&$filter=Name eq '{SYSTEM}'", "Orphan_PO_Lines")
    a["Find_Legacy_Baseline"] = get(
        f"_api/web/GetFolderByServerRelativeUrl('{SERVER_FOLDER}')/Files"
        f"?$select=Name&$filter=Name eq '{BASELINE}'", "Find_System_Folder")
    a["Locate_Baseline"] = condition("@not(empty(body('Find_System_Folder')?['value']))", {
        "Find_Baseline": get(
            f"_api/web/GetFolderByServerRelativeUrl('{SERVER_FOLDER}/{SYSTEM}')/Files"
            f"?$select=Name&$filter=Name eq '{BASELINE}'"),
        "Use_System_Baseline": condition("@not(empty(body('Find_Baseline')?['value']))", {
            "Set_System_Baseline": setvar("BaselinePath", f"{REPORT_FOLDER}/{SYSTEM}/{BASELINE}"),
        }, deps=("Find_Baseline",)),
    }, deps=("Find_Legacy_Baseline",))
    a["Use_Legacy_Baseline"] = condition(
        "@and(empty(variables('BaselinePath')),not(empty(body('Find_Legacy_Baseline')?['value'])))",
        {"Set_Legacy_Baseline": setvar("BaselinePath", f"{REPORT_FOLDER}/{BASELINE}")},
        deps=("Locate_Baseline",))
    a["Load_Baseline"] = condition("@not(empty(variables('BaselinePath')))", {
        "Read_Baseline": api(SP, "GetFileContentByPath", {
            "dataset": SITE, "path": "@variables('BaselinePath')", "inferContentType": False}),
        "Decode_Baseline": compose(
            "@json(base64ToString(body('Read_Baseline')?['$content']))", "Read_Baseline"),
        "Validate_Baseline": condition(
            f"@not(equals(outputs('Decode_Baseline')?['schemaVersion'],'{SCHEMA}'))",
            {"Stop_Baseline_Schema": stop("'REPORT_BASELINE_SCHEMA_MISMATCH'", "Baseline_Schema")},
            deps=("Decode_Baseline",)),
        "Validate_Baseline_Structure": {
            "type": "ParseJson", "runAfter": after("Validate_Baseline"),
            "inputs": {"content": "@outputs('Decode_Baseline')", "schema": {
                "type": "object",
                "required": ["schemaVersion", "reportId", "capturedAt", "connected", "rows"],
                "properties": {
                    "schemaVersion": {"type": "string", "enum": [SCHEMA]},
                    "reportId": {"type": "string", "minLength": 1},
                    "capturedAt": {"type": "string", "minLength": 1},
                    "connected": {"type": "array", "uniqueItems": True,
                                  "items": {"type": "string",
                                            "enum": [s["key"] for s in SOURCES]}},
                    "rows": {"type": "array", "items": {
                        "type": "object", "required": ["key", "source", "project", "state"],
                        "properties": {k: {"type": "string"} for k in
                                       ("key", "source", "project", "state")}}},
                }}}},
        "Store_Previous": setvar("Previous", "@body('Validate_Baseline_Structure')",
                                 "Validate_Baseline_Structure"),
    }, deps=("Use_Legacy_Baseline",))
    a["Changes"] = condition("@not(empty(variables('Previous')?['capturedAt']))", diff_actions(), {
        "First_Report_Notice": setvar("ChangeHtml",
            '<section class="keep"><h2>Changes since previous report</h2><div class="callout info">This is '
            "the first completed report. It establishes the comparison baseline; no period changes are "
            "claimed.</div></section>"),
        "Set_Baseline_Summary": setvar("ChangeSummary",
            "This report establishes the comparison baseline. Changes are reported from the next "
            "completed run.", "First_Report_Notice"),
    }, deps=("Load_Baseline",))
    a["Report_Projects"] = loop(f"@{dataset('projects')}", project_actions(), "Changes")
    a.update(summary_actions())
    a["Report_HTML"] = compose("@" + document(), "Coverage_HTML")
    a["Check_HTML_Size"] = condition("@greater(length(outputs('Report_HTML')),1500000)",
        {"Stop_Report_Size": stop("'REPORT_HTML_LIMIT: Reduce per-project detail limits.'", "Report_Size")},
        deps=("Report_HTML",))
    a["Create_Report_HTML"] = api(OD, "CreateFile", {
        "folderPath": STAGING, "name": "@concat(outputs('Report_Name'),'.html')",
        "body": "@outputs('Report_HTML')"}, "Check_HTML_Size")
    a["Conversion_Delay"] = {"type": "Wait", "runAfter": after("Create_Report_HTML"),
                             "inputs": {"interval": {"count": 20, "unit": "Second"}}}
    a["Convert_Report_PDF"] = api(OD, "ConvertFile", {
        "id": "@body('Create_Report_HTML')?['Id']", "type": "PDF"}, "Conversion_Delay")
    a["Convert_Report_PDF"]["inputs"]["retryPolicy"] = {
        "type": "exponential", "count": 4, "interval": "PT20S"}
    a["Check_PDF_Content"] = condition(
        "@not(startsWith(coalesce(body('Convert_Report_PDF')?['$content'],''),'JVBERi0'))",
        {"Stop_Invalid_PDF": stop("'REPORT_CONVERSION_INVALID: Expected binary PDF signature.'", "Invalid_PDF")},
        deps=("Convert_Report_PDF",))
    a["Ensure_Report_Folders"] = ensure_folders("Check_PDF_Content")
    a["Save_Report_PDF"] = api(SP, "CreateFile", {
        "dataset": SITE, "folderPath": f"@{files}?['folder']",
        "name": f"@{files}?['pending']", "body": "@body('Convert_Report_PDF')"},
        "Ensure_Report_Folders")
    # The latest run is the week's report: the earlier PDF is recycled (recoverable), then the new one renamed.
    a["Find_Weekly_PDF"] = get("@outputs('Report_Uris')?['findPdf']", "Save_Report_PDF")
    a["Replace_Weekly_PDF"] = condition("@not(empty(body('Find_Weekly_PDF')?['value']))", {
        "Recycle_Previous_PDF": post("@outputs('Report_Uris')?['recyclePdf']"),
    }, deps=("Find_Weekly_PDF",))
    a["Publish_Report_PDF"] = post("@outputs('Report_Uris')?['publishPdf']", "Replace_Weekly_PDF")
    a["Build_Snapshot"] = compose({
        "schemaVersion": SCHEMA, "reportId": "@outputs('Report_Name')",
        "reportType": REPORT_KEY, "reportTitle": REPORT_TITLE, "week": "@outputs('Week_Key')",
        "pdf": f"@concat(outputs('Week_Folder'),'/',{files}?['pdf'])",
        "capturedAt": "@outputs('Report_Capture_End')", "captureStarted": "@outputs('Report_Started')",
        "connected": "@variables('Connected')", "coverage": "@variables('Coverage')",
        "rows": "@variables('SnapshotRows')"}, "Publish_Report_PDF")
    a["Archive_Snapshot"] = api(SP, "CreateFile", {
        "dataset": SITE, "folderPath": f"@{files}?['snapshotFolder']",
        "name": f"@{files}?['snapshot']",
        "body": "@string(outputs('Build_Snapshot'))"}, "Build_Snapshot")
    # Deterministic overwrite is explicit; do not assume connector CreateFile overwrites.
    a["Publish_Baseline"] = api(SP, "HttpRequest", {
        "dataset": SITE, "parameters/method": "POST",
        "parameters/uri": f"_api/web/GetFolderByServerRelativeUrl('{SERVER_FOLDER}/{SYSTEM}')/"
                          f"Files/add(url='{BASELINE}',overwrite=true)",
        "parameters/headers": {"Accept": "application/json;odata=nometadata",
                               "Content-Type": "application/json"},
        "parameters/body": "@string(outputs('Build_Snapshot'))"}, "Archive_Snapshot")
    actions["Build_Report"] = {"type": "Scope", "runAfter": after(previous_init), "actions": a}
    actions["Report_Failed"] = {"type": "Terminate",
        "runAfter": after("Build_Report", statuses=("Failed", "TimedOut")),
        "inputs": {"runStatus": "Failed", "runError": {
            "code": "ERP_REPORT_FAILED",
            "message": "@concat('Report generation failed. ',variables('ReportStopReason'),"
                       "' Inspect the first failed action. Any saved PDF is a candidate until "
                       "Publish Baseline succeeds; do not use a failed run as a completed report. "
                       "No ingestion/source records were changed.')"}}}
    definition = {
        "$schema": "https://schema.management.azure.com/providers/Microsoft.Logic/schemas/"
                   "2016-06-01/workflowdefinition.json#",
        "contentVersion": "1.0.0.0",
        "parameters": {"$authentication": {"type": "SecureObject", "defaultValue": {}},
                       "$connections": {"type": "Object", "defaultValue": {}}},
        "triggers": {"manual": {"type": "Request", "kind": "Button",
            "inputs": {"schema": {"type": "object", "properties": {}, "required": []}},
            "runtimeConfiguration": {"concurrency": {"runs": 1}}}},
        "actions": actions,
    }
    validate_unique_names(definition)
    return definition


def summary_actions():
    a = {}
    a["Company_PO"] = query(f"@{dataset('po')}",
        "@and(equals(item()?['IsActive'],true),contains(body('Project_Keys'),item()?['ProjectNumber']))",
        "Report_Projects")
    a["Company_Eligible"] = query("@body('Company_PO')", COMMITMENT, "Company_PO")
    a["Company_Outstanding"] = query("@body('Company_PO')", OUTSTANDING, "Company_Eligible")
    a["Company_Overdue"] = query("@body('Company_Outstanding')", OVERDUE, "Company_Outstanding")
    a["Company_Undated"] = query("@body('Company_Outstanding')", UNDATED, "Company_Overdue")
    a["Open_Findings"] = query(f"@{dataset('exceptions')}", "@equals(item()?['IsOpen'],true)",
                               "Company_Undated")
    a["Open_Errors"] = query("@body('Open_Findings')", "@equals(item()?['Severity'],'ERROR')", "Open_Findings")
    a["Open_Warnings"] = query("@body('Open_Findings')", "@equals(item()?['Severity'],'WARNING')",
                               "Open_Errors")
    a["Projects_With_PO"] = query("@variables('ProjectSummary')", "@greater(item()?['Lines'],0)",
                                  "Open_Warnings")
    a["Projects_Import_Review"] = query("@variables('ProjectSummary')",
        "@not(contains(createArray('Current','No PO Tracker import','Import history not connected'),"
        "item()?['ImportState']))", "Projects_With_PO")
    a["Projects_Without_Import"] = query("@variables('ProjectSummary')",
        "@equals(item()?['ImportState'],'No PO Tracker import')", "Projects_Import_Review")
    a["Sources_Not_Connected"] = query("@variables('Coverage')",
        "@equals(item()?['Availability'],'NOT CONNECTED')", "Projects_Without_Import")
    a["Summary_Header"] = append("Html", "@" + cat(
        lit('<div class="masthead"><div class="brand">Houston Operations ERP</div>'
            f'<h1>{REPORT_TITLE}</h1><div class="meta">Week '), "outputs('Week_Label')",
        lit(' &#183; Generated '),
        f"convertFromUtc(outputs('Report_Started'),'{TZ}','dd MMM yyyy HH:mm')",
        lit(" Houston time ("), "formatDateTime(outputs('Report_Started'),'HH:mm')",
        lit(" UTC) &#183; Manual run"),
        lit('</div></div><h2>Operations summary</h2>'),
        *kpis([
            ("Projects indexed", num(f"length({dataset('projects')})"), None),
            ("Projects with PO data", counted("po", "body('Projects_With_PO')"), None),
            ("Active PO lines", counted("po", "body('Company_PO')"), None),
            ("Outstanding material", counted("po", "body('Company_Outstanding')"), None),
            ("Overdue lines", counted("po", "body('Company_Overdue')"),
             "greater(length(body('Company_Overdue')),0)"),
            ("Open findings", counted("exceptions", "body('Open_Findings')"),
             "greater(length(body('Open_Errors')),0)"),
        ])), "Sources_Not_Connected")
    items = [
        ("high", "Overdue outstanding material lines", "Company_Overdue",
         "Expedite with vendors and confirm revised delivery dates."),
        ("high", "Open ERROR findings", "Open_Errors",
         "Correct source data before relying on affected values."),
        ("high", "Projects whose latest import needs review", "Projects_Import_Review",
         "Investigate or re-run the latest PO Tracker import."),
        ("medium", "Outstanding lines without a due date", "Company_Undated",
         "Record due dates in the PO Tracker so delivery risk can be measured."),
        ("medium", "Open WARNING findings", "Open_Warnings", "Review in ERP Import Exceptions."),
        ("medium", "Active PO lines not matched to an indexed project", "Orphan_PO_Lines",
         "Add the project to ERP Projects or correct the project number."),
        ("info", "Indexed projects without PO Tracker data", "Projects_Without_Import",
         "Connect the project PO Tracker to extend coverage."),
        ("info", "ERP sources not connected", "Sources_Not_Connected",
         "Values from these sources are not represented in this report."),
    ]
    a["Attention_Items"] = compose([
        {"Level": level, "Item": text, "Count": f"@length(body('{source}'))", "Action": action}
        for level, text, source, action in items], "Summary_Header")
    a["Attention_Open"] = query("@outputs('Attention_Items')", "@greater(item()?['Count'],0)",
                                "Attention_Items")
    a["Attention_Rows"] = select("@body('Attention_Open')", "@" + cat(
        lit('<tr><td class="lvl-'), "item()?['Level']", lit('">'), "item()?['Item']", lit("</td>"),
        *td(num("item()?['Count']"), "n", raw=True), *td("item()?['Action']", raw=True), lit("</tr>")),
        "Attention_Open")
    a["Summary_Attention"] = append("Html", "@" + cat(
        lit("<h3>Requires attention</h3>"),
        grid(["Item", "#Count", "Recommended action"], "body('Attention_Rows')",
             "No items require attention.")), "Attention_Rows")
    commit, dep = commitment_actions("Company_", "@body('Company_Eligible')", "Html", COMPANY_TOP_VENDORS,
                                     "Summary_Attention", "Committed spend by currency (all projects)",
                                     company=True)
    a.update(commit)
    a["Summary_Changes"] = append("Html", "@" + cat(
        lit("<h3>Changes since previous report</h3><p>"), "variables('ChangeSummary')", lit("</p>")), dep)
    a["Coverage_Source_Rows"] = select("@variables('Coverage')", "@" + row(
        td("item()?['Source']"),
        td("if(equals(item()?['Availability'],'CONNECTED'),'<span class=\"ok\">Connected</span>',"
           "'<span class=\"muted\">NOT CONNECTED</span>')", raw=True),
        td("item()?['Records']", "n")), "Summary_Changes")
    def po_count(key, source="po"):
        return f"if(contains({CONNECTED},'{source}'),{num(f'item()?[{lit(key)}]')},'&#8212;')"

    state = "item()?['ImportState']"
    a["Coverage_Project_Rows"] = select("@variables('ProjectSummary')", "@" + cat(
        lit("<tr>"), *td("item()?['Project']", "nowrap"), *td(clip("item()?['Name']", 34), raw=True),
        *td(po_count("Lines"), "n", raw=True), *td(po_count("Eligible"), "n", raw=True),
        *td(po_count("Outstanding"), "n", raw=True),
        lit('<td class="n'), "if(greater(item()?['Overdue'],0),' over','')", lit('">'),
        po_count("Overdue"), lit("</td>"),
        *td(po_count("Findings", "exceptions"), "n", raw=True),
        *td(po_count("Requisitions", "requisitions"), "n", raw=True),
        *td("item()?['ImportTime']", "nowrap", raw=True),
        lit('<td class="'), f"if(equals({state},'Current'),'ok',if(equals({state},'No PO Tracker import'),"
                            "'muted','warn-text'))", lit('">'), escape(state), lit("</td></tr>")),
        "Coverage_Source_Rows")
    a["Coverage_HTML"] = append("Html", "@" + cat(
        lit('<section class="page"><h2>Data coverage</h2><p>What this report can and cannot see. '
            "Missing or unconnected data is never presented as zero.</p><h3>ERP sources</h3>"),
        grid(["ERP source", "Status", "#Records read"], "body('Coverage_Source_Rows')", "No sources configured."),
        lit("<h3>Project coverage</h3>"),
        grid(["Project", "Name", "#PO lines", "#Eligible", "#Outstanding", "#Overdue", "#Findings",
              "#Reqs", "Latest import", "Import status"], "body('Coverage_Project_Rows')",
             "No projects indexed.", "grid dense"),
        lit('<p class="note">Projects with PO lines or open findings have a detailed '
            "section. Eligible = commitment lines (see Definitions). &#8212; = source not connected.</p>"
            '<h3>Business domains not yet connected</h3><div class="callout info">Production, milestones, '
            "invoicing, actual expenditure and assigned personnel: NOT CONNECTED. Document filenames are "
            "not evidence of completion, invoiced value or paid cost.</div><p>Active PO lines not matched "
            "to an indexed project: "),
        counted("po", "body('Orphan_PO_Lines')"),
        lit(" (excluded from project totals). Material demand register: "),
        counted("demand", dataset("demand")),
        lit(" record(s); register count only, as quantities, attribution and fulfilment are not yet "
            "verified.</p></section>")), "Coverage_Project_Rows")
    return a


def document():
    def appendix(letter, title, body, page=True):
        return [lit(f'<section class="{"page" if page else "keep"}"><h2><span class="eyebrow">'
                    f'Appendix {letter}</span>{title}</h2>'), body, lit("</section>")]

    definitions = [
        ("Commitment", "Active, importable PO line with a PO number, not cancelled at line or PO level, "
         "with a recorded line total. Grouped by vendor and purchase currency; currencies are never "
         "combined. Not actual expenditure, invoiced or paid value."),
        ("Outstanding material line", "Active, importable MATERIAL line on a non-cancelled PO with status "
         "Open, Partially received or Backordered."),
        ("Overdue", "Outstanding line whose recorded due date is before the Houston report date. Lines "
         "without a due date are never treated as overdue."),
        ("Remaining quantity", "Ordered minus received, floored at zero. Unknown when either quantity is "
         "not recorded. Quantities are never summed across units."),
        ("Open finding", "Open record in ERP Import Exceptions. ERROR: value unreliable. WARNING: data "
         "incomplete. INFO: advisory."),
        ("Import status", "Current: the latest PO Tracker import succeeded within 36 hours of this report."),
        ("Change", "Record added, changed or removed in declared ERP fields since the comparison baseline."),
    ]
    limitations = [
        "Capture is a sequential read of each ERP list, not a transactional snapshot.",
        "Reconciliation run health is NOT VERIFIED: recent reconciliation failures require investigation; "
        "successful live intake is not evidence of a complete backfill.",
        "Missing or unconnected sources never establish zero activity.",
        "Material demand is reported as a register count; its business schema is not yet verified.",
        "Requisitions cover identity and project assignment, not approval or fulfilment.",
        "Change tracking covers declared ERP fields, not a full source-document audit.",
        "Due dates are interpreted as calendar dates in the ERP site time zone.",
    ]
    stamp = "'dd MMM yyyy HH:mm:ss'"
    audit = [
        lit('<section class="page"><h2><span class="eyebrow">Reference</span>Definitions and audit</h2>'
            '<table class="grid defs"><tbody>'
            + "".join(f'<tr><td class="term">{t}</td><td>{d}</td></tr>' for t, d in definitions)
            + '</tbody></table><h3>Report audit</h3><table class="grid defs"><tbody>'
            '<tr><td class="term">Report ID</td><td>'), escape("outputs('Report_Name')"),
        lit('</td></tr><tr><td class="term">Capture window (UTC)</td><td>'),
        f"formatDateTime(outputs('Report_Started'),{stamp})", lit(" to "),
        f"formatDateTime(outputs('Report_Capture_End'),{stamp})",
        lit('</td></tr><tr><td class="term">Houston report date</td><td>'),
        f"formatDateTime({TODAY},'dd MMM yyyy')",
        lit('</td></tr><tr><td class="term">Reporting week</td><td>'), "outputs('Week_Label')",
        lit(" (ISO week, Monday to Sunday; the latest run in the week is the published report)"),
        lit('</td></tr><tr><td class="term">Comparison baseline</td><td>'),
        "if(empty(variables('Previous')?['capturedAt']),'None; this report establishes the baseline.',"
        + cat(escape("variables('Previous')?['reportId']"), lit(" captured "),
              f"formatDateTime(if(empty(variables('Previous')?['capturedAt']),'2000-01-01T00:00:00Z',"
              f"variables('Previous')?['capturedAt']),{stamp})", lit(" UTC")) + ")",
        lit(f'</td></tr><tr><td class="term">Report builder</td><td>ERP Reporting (Flow 4) v{VERSION}</td></tr>'
            '<tr><td class="term">Distribution</td><td>Manual run. Saved to ERP Reports in the week '
            "folder; the run snapshot is in its JSON subfolder and the comparison baseline in _System. "
            "No email. ERP source lists are read only.</td></tr></tbody></table>"
            "<h3>Limitations</h3><ul>" + "".join(f"<li>{t}</li>" for t in limitations)
            + "</ul></section></body></html>"),
    ]
    requisitions = cat(
        lit('<table class="grid"><thead><tr><th>Project</th><th>Requisition</th>'
            '<th class="n">ERP record ID</th></tr></thead><tbody>'),
        "if(empty(variables('RequisitionRows')),"
        f"{lit('<tr><td class=\"empty\" colspan=\"3\">No requisitions recorded for indexed projects.</td></tr>')},"
        "variables('RequisitionRows'))",
        lit('</tbody></table><p class="note">Register only; approval and fulfilment status are not '
            "inferred.</p>"))
    return cat(
        "variables('Html')", "variables('ProjectHtml')", "variables('ChangeHtml')",
        *appendix("A", "Outstanding material lines", cat(
            lit("<p>All outstanding material lines by project, in priority order: overdue first, then by "
                f"due date, then lines without a due date (up to {APPENDIX_LINES} per project).</p>"),
            "if(empty(variables('OutstandingAppendix')),"
            "'<p class=\"muted\">No outstanding material lines.</p>',variables('OutstandingAppendix'))")),
        *appendix("B", "Vendor commitment register", cat(
            lit("<p>Every vendor with eligible commitments, by project and currency, largest first. "
                "Currencies are never combined.</p>"),
            "if(empty(variables('VendorAppendix')),"
            "'<p class=\"muted\">No eligible commitments recorded.</p>',variables('VendorAppendix'))")),
        *appendix("C", "Requisition register", requisitions, page=False),
        *appendix("D", "Change detail", "if(empty(variables('ChangeAppendix')),"
                  "'<p class=\"muted\">No change detail: this report establishes the comparison baseline."
                  "</p>',variables('ChangeAppendix'))", page=False),
        *audit)


def validate_unique_names(definition):
    """Logic Apps shares a case-insensitive name space across all scopes."""
    seen = {}

    def visit(group):
        for name, action in group.items():
            key = name.casefold()
            if key in seen:
                raise ValueError(f"Duplicate trigger/action names: {seen[key]}, {name}")
            seen[key] = name
            visit(action.get("actions", {}))
            visit(action.get("else", {}).get("actions", {}))
            visit(action.get("default", {}).get("actions", {}))
            for case in action.get("cases", {}).values():
                visit(case.get("actions", {}))

    visit(definition.get("triggers", {}))
    visit(definition.get("actions", {}))


def package_entries(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def flow_path(entries):
    found = [n for n in entries if n.endswith("/definition.json")]
    if len(found) != 1:
        raise ValueError("Expected one direct flow definition.json (legacy package).")
    return found[0]


def parse(data):
    return json.loads(data.decode("utf-8-sig"))


def donor_settings(path):
    entries = package_entries(path)
    name = flow_path(entries)
    flow = parse(entries[name])
    refs = flow["properties"]["connectionReferences"]
    prefix = name.rsplit("/", 1)[0]
    apis = parse(entries[prefix + "/apisMap.json"])
    connections = parse(entries[prefix + "/connectionsMap.json"])
    resources = parse(entries["manifest.json"])["resources"]
    ids = [apis[SP], connections[SP]]
    return {"reference": refs[SP], "api": ids[0], "connection": ids[1],
            "resources": {i: resources[i] for i in ids}}


def build_package(starter, output, donor):
    entries = package_entries(starter)
    name = flow_path(entries)
    flow = parse(entries[name])
    props = flow["properties"]
    if props.get("displayName") != "ERP Reporting":
        raise ValueError("Select the ERP Reporting export, not another ERP flow.")
    if OD not in props["connectionReferences"]:
        raise ValueError("Starter needs a OneDrive for Business connection.")
    props["connectionReferences"].setdefault(SP, copy.deepcopy(donor["reference"]))
    for key in (OD, SP):
        props["connectionReferences"][key]["source"] = "Embedded"
    metadata = props["definition"].get("metadata", {})
    props["definition"] = build_definition()
    props["definition"]["metadata"] = metadata
    props["displayName"] = "ERP Reporting"
    props["description"] = f"Flow 4 v{VERSION}: manual ERP PDF report; no email; ERP-owned snapshots."
    prefix = name.rsplit("/", 1)[0]
    manifest = parse(entries["manifest.json"])
    apis = parse(entries[prefix + "/apisMap.json"])
    connections = parse(entries[prefix + "/connectionsMap.json"])
    if SP not in apis:
        apis[SP] = donor["api"]
        connections[SP] = donor["connection"]
        manifest["resources"].update(copy.deepcopy(donor["resources"]))
    resource_id = prefix.rsplit("/", 1)[1]
    resource = manifest["resources"][resource_id]
    resource["suggestedCreationType"] = "Update"
    for dep in (apis[SP], connections[SP]):
        if dep not in resource["dependsOn"]:
            resource["dependsOn"].append(dep)
    manifest["details"]["displayName"] = "ERP Reporting"
    for key, value in {name: flow, prefix + "/apisMap.json": apis,
                       prefix + "/connectionsMap.json": connections, "manifest.json": manifest}.items():
        entries[key] = json.dumps(value, indent=2).encode()
    if Path(starter).resolve() == Path(output).resolve():
        raise ValueError("Output must differ from starter.")
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for key, value in entries.items():
            archive.writestr(key, value)
    return flow


PS_TEMPLATE = r'''param(
    [string]$StarterPackage,
    [string]$OutputPath
)
$ErrorActionPreference = "Stop"
# ERP Reporting - Flow 4 __VERSION__. Manual only. No mail.
# Reads ERP lists; writes only ERP Reports and OneDrive ERP Report Staging.
# No changes to Flow 1/2/3, source files, or ingestion records.
# Generated by tools/build_reporting_flow.py. Requires Windows PowerShell 5.1+.

$payload = @'
__PAYLOAD__
'@ | ConvertFrom-Json

function Read-ZipJson {
    param($Archive, [string]$Name)
    $entry = $Archive.GetEntry($Name)
    if (-not $entry) { throw "Package entry missing: $Name" }
    $reader = New-Object System.IO.StreamReader($entry.Open())
    try { return ($reader.ReadToEnd() | ConvertFrom-Json) }
    finally { $reader.Dispose() }
}
function Put-Property {
    param($Object, [string]$Name, $Value)
    $Object | Add-Member -NotePropertyName $Name -NotePropertyValue $Value -Force
}
function Write-ZipJson {
    param($Archive, [string]$Name, $Value)
    $text = ConvertTo-Json -InputObject $Value -Depth 100
    $old = $Archive.GetEntry($Name)
    if ($old) { $old.Delete() }
    $entry = $Archive.CreateEntry($Name)
    $writer = New-Object System.IO.StreamWriter($entry.Open(), (New-Object System.Text.UTF8Encoding($false)))
    try { $writer.Write($text) } finally { $writer.Dispose() }
}

if ([string]::IsNullOrWhiteSpace($StarterPackage)) {
    $StarterPackage = $env:FLOW4_STARTER_PACKAGE
}
if ([string]::IsNullOrWhiteSpace($StarterPackage)) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    $dialog.Title = "Select the ERP Reporting export (.zip)"
    $dialog.Filter = "ZIP files (*.zip)|*.zip"
    try {
        if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
            throw "No starter selected."
        }
        $StarterPackage = $dialog.FileName
    }
    finally { $dialog.Dispose() }
}
$StarterPackage = (Resolve-Path -LiteralPath $StarterPackage).Path
if ([string]::IsNullOrWhiteSpace($OutputPath)) {
    $OutputPath = Join-Path (Split-Path -Parent $StarterPackage) "__ZIP_NAME__"
}
$OutputPath = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputPath)
if ($OutputPath -eq $StarterPackage) { throw "Output must differ from starter." }
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem

$zip = [System.IO.Compression.ZipFile]::OpenRead($StarterPackage)
try {
    $defs = @($zip.Entries | Where-Object { $_.FullName.EndsWith("/definition.json") })
    if ($defs.Count -ne 1) { throw "Expected one direct flow definition.json." }
    $definitionName = $defs[0].FullName
    $prefix = $definitionName.Substring(0, $definitionName.LastIndexOf("/"))
    $resourceId = $prefix.Substring($prefix.LastIndexOf("/") + 1)
    $flow = Read-ZipJson $zip $definitionName
    $manifest = Read-ZipJson $zip "manifest.json"
    $apis = Read-ZipJson $zip ($prefix + "/apisMap.json")
    $connections = Read-ZipJson $zip ($prefix + "/connectionsMap.json")
}
finally { $zip.Dispose() }

$refs = $flow.properties.connectionReferences
if ($flow.properties.displayName -ne "ERP Reporting") {
    throw "Select the ERP Reporting export, not another ERP flow."
}
if (-not $refs.shared_onedriveforbusiness) {
    throw "Starter needs a OneDrive for Business connection."
}
if (-not $refs.shared_sharepointonline) {
    Put-Property $refs "shared_sharepointonline" $payload.donor.reference
}
foreach ($key in @("shared_onedriveforbusiness", "shared_sharepointonline")) {
    Put-Property $refs.$key "source" "Embedded"
}
if ($flow.properties.definition.metadata) {
    Put-Property $payload.definition "metadata" $flow.properties.definition.metadata
}
Put-Property $flow.properties "definition" $payload.definition
Put-Property $flow.properties "displayName" "ERP Reporting"
Put-Property $flow.properties "description" "Flow 4 v__VERSION__: manual ERP PDF report; no email; ERP-owned snapshots."
if (-not $apis.shared_sharepointonline) {
    Put-Property $apis "shared_sharepointonline" $payload.donor.api
    Put-Property $connections "shared_sharepointonline" $payload.donor.connection
    foreach ($property in $payload.donor.resources.PSObject.Properties) {
        Put-Property $manifest.resources $property.Name $property.Value
    }
}
$resource = $manifest.resources.$resourceId
Put-Property $resource "suggestedCreationType" "Update"
$dependencies = @($resource.dependsOn)
foreach ($id in @($apis.shared_sharepointonline, $connections.shared_sharepointonline)) {
    if ($dependencies -notcontains $id) { $dependencies += $id }
}
Put-Property $resource "dependsOn" $dependencies
Put-Property $manifest.details "displayName" "ERP Reporting"

# Assemble in a temporary file; an unsuccessful build cannot replace a good package.
$temp = Join-Path (Split-Path -Parent $OutputPath) ("flow4_" + [guid]::NewGuid().ToString("N") + ".zip")
try {
    Copy-Item -LiteralPath $StarterPackage -Destination $temp
    (Get-Item -LiteralPath $temp).IsReadOnly = $false
    $zip = [System.IO.Compression.ZipFile]::Open($temp, [System.IO.Compression.ZipArchiveMode]::Update)
    try {
        Write-ZipJson $zip $definitionName $flow
        Write-ZipJson $zip ($prefix + "/apisMap.json") $apis
        Write-ZipJson $zip ($prefix + "/connectionsMap.json") $connections
        Write-ZipJson $zip "manifest.json" $manifest
    }
    finally { $zip.Dispose() }
    Move-Item -LiteralPath $temp -Destination $OutputPath -Force
}
finally {
    if (Test-Path -LiteralPath $temp) { Remove-Item -LiteralPath $temp -Force }
}
Write-Host "FLOW 4 PACKAGE BUILD COMPLETE - v__VERSION__" -ForegroundColor Green
Write-Host $OutputPath
Write-Host "Import as Update on ERP Reporting. Select OneDrive for Business and SharePoint connections."
Write-Host "Manual run only; no emails. Review the first PDF after each update."
Write-Host "Keep ERP Reports and ERP Report Staging restricted to authorized readers."
'''


def powershell_builder(donor):
    payload = json.dumps({"definition": build_definition(), "donor": donor}, indent=2, ensure_ascii=True)
    if "\n'@" in payload:
        raise ValueError("Unsafe PowerShell here-string delimiter.")
    return PS_TEMPLATE.replace("__VERSION__", VERSION).replace("__ZIP_NAME__", ZIP_NAME).replace(
        "__PAYLOAD__", payload)


def main():
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "packages/exports/ERPReporting_20261016160410.zip"
    donor_path = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "packages/exports/ERPPOTracker_20261015163615.zip"
    donor = donor_settings(donor_path)
    flow = build_package(starter, ROOT / "packages/releases" / ZIP_NAME, donor)
    (ROOT / "powershell" / PS_NAME).write_text(powershell_builder(donor), encoding="ascii")
    (ROOT / "flows/Flow4_Reporting.definition.json").write_text(json.dumps(flow, indent=2), encoding="utf-8")
    print(f"Built {PS_NAME} and {ZIP_NAME}. Manual only; no email.")


if __name__ == "__main__":
    main()
