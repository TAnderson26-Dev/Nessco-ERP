"""Package the native site facelift for the existing SharePoint connector."""

import html
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import zipfile

import build_erp_portal as portal
import build_erp_site_facelift as facelift
from build_procurement_import_flow import (
    MERGE_HEADERS, compose, condition, foreach, query, run_after, select, sp_http,
)

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.1.10"
NAME = "ERP Site Facelift"
BACKUP_ROOT = portal.SITE_PATH + "/SiteAssets"
LOGO_DEFAULT = portal.SITE_PATH + "/SiteAssets/Nessco-Logo.jpg"
HERO_IMAGE_URL = "https://nesscogroup.com/wp-content/uploads/2025/08/data-center-e1756476796243-1200x800.jpg"
QUICK_LINKS_ID = "c70391ea-0b10-4ee9-b2b4-006d3fcad0cd"
QUICK_LINKS_LAYOUT_ID = "706e33c8-af37-4e7b-9d22-6e5694d92a6f"
SITE_ORIGIN = portal.ERP_SITE.removesuffix(portal.SITE_PATH)
PAGE_FIELDS = ("Title", "Description", "CanvasContent1", "LayoutWebpartsContent", "PageLayoutType")
WEB_FIELDS = ("SiteLogoUrl", "HeaderLayout", "HeaderEmphasis", "HorizontalQuickLaunch", "QuickLaunchEnabled")
COMPANIONS = {
    "ERP-Requisitions.aspx": {"list": "ERP Material Demand Lines", "view": "ERP Portal - Demand"},
    "ERP-Receiving.aspx": {"list": "ERP Receipts", "view": "ERP Portal - Workspace"},
    "ERP-Documents.aspx": {"list": "ERP Document Register", "view": "ERP Portal - Workspace"},
    "ERP-Procurement.aspx": {"list": "ERP Import Exceptions", "view": "ERP Portal - Exceptions"},
}


def page_specs():
    legacy = {f"ERP-{p['slug']}.aspx": p for p in portal.pages()}
    return [dict(p, canvas=canvas(p), companion=COMPANIONS.get(p["name"], {}),
                 legacyTitle=legacy[p["name"]]["title"],
                 legacyCanvas="<div>" + legacy[p["name"]]["intro"] +
                 legacy[p["name"]]["webpart"] + legacy[p["name"]]["footer"] + "</div>")
            for p in facelift.contract()["pages"]]


def normalized_canvas(value):
    # SharePoint encodes punctuation inside attributes on publish, may
    # URL-encode spaces in stored links and ends every inline style value with
    # ";" (live 2026-11-02, ERR-0056). Compare complete canvases, allowing only
    # these equivalent spellings, each for its whole class. No live readback
    # has an apostrophe yet, so all four HTML spellings compare as "'".
    # Keep "%20" directly after the colour pair (the restore hardening finds
    # chains by it) and the ";" pair last, after every entity pair.
    for encoded, decoded in (("&#58;", ":"), ("&#123;", "{"), ("&#125;", "}"),
                             ("&#34;", "&quot;"),
                             ("&#39;", "'"), ("&#x27;", "'"), ("&apos;", "'"),
                             ("&#160;", "&nbsp;"),
                             ('style="color:#f26d32;"', 'style="color:#f26d32"'),
                             ('style="color:#10335e;"', 'style="color:#10335e"'),
                             ("%20", " "), (';"', '"')):
        value = f"replace({value},{portal.lit(encoded)},{portal.lit(decoded)})"
    return value


def legacy_canvas(saved):
    return ("replace(replace(replace(" + saved + "?['spec']?['legacyCanvas'],"
            "'__PORTAL_LIST_ID__'," + saved + "?['list']?['Id']),"
            "'__PORTAL_VIEW_ID__'," + saved + "?['view']?['Id']),"
            "'__PORTAL_LIST_ROOT__'," + saved + "?['list']?['RootFolder']?['ServerRelativeUrl'])")


def legacy_matches(page, spec, expected):
    current = normalized_canvas(f"coalesce({page}?['CanvasContent1'],'')")
    return (f"and(equals({page}?['Title'],{spec}?['legacyTitle']),"
            f"equals({page}?['LayoutWebpartsContent'],'<div></div>'),"
            f"equals({current},"
            f"{normalized_canvas(expected)}))")


LEGACY_SPLIT = 'data-sp-controldata="'
CANVAS_CONTROL = "'data-sp-canvascontrol=\"\"'"
# The empty pageSettingsSlice control the editor appends, after its JSON attribute is stripped.
SETTINGS_STUBS = ('<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" ></div>',
                  '<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" '
                  ' data-sp-meta-modifiedDescription=""></div>')


def legacy_prepared(value):
    """Normalized canvas with both editor-managed JSON attributes under one split marker.

    The SharePoint page editor re-serializes data-sp-controldata/webpartdata
    (key order, zoneId, contentVersion) and appends an empty pageSettingsSlice
    control when a page is saved, so an untouched Portal page no longer matches
    byte for byte. Everything outside those attributes must still match exactly.
    """
    return ("@replace(" + normalized_canvas(f"coalesce({value},'')") +
            ",'data-sp-webpartdata=\"','" + LEGACY_SPLIT + "')")


def legacy_attribute_tails(prepared_action, after):
    return select(f"@skip(split(outputs('{prepared_action}'),'{LEGACY_SPLIT}'),1)",
                  "@join(skip(split(item(),'\"'),1),'\"')", after=(after,))


def legacy_stripped(prepared_action, tails_action):
    return (f"concat(first(split(outputs('{prepared_action}'),'{LEGACY_SPLIT}')),"
            f"join(body('{tails_action}'),''))")


def resaved_legacy_matches(page, spec, expected, live, expected_parts, list_id, view_id):
    """The original Portal canvas after an editor save: identical outside the JSON attributes."""
    live_canvas = f"coalesce({page}?['CanvasContent1'],'')"
    actual, original = legacy_stripped(*live), legacy_stripped(*expected_parts)
    bound = ",".join(
        f"or(not(contains(toLower({expected}),toLower(coalesce({identity},'')))),"
        f"contains(toLower({live_canvas}),toLower(coalesce({identity},''))))"
        for identity in (list_id, view_id))
    return (f"and(equals({page}?['Title'],{spec}?['legacyTitle']),"
            f"equals({page}?['LayoutWebpartsContent'],'<div></div>'),"
            f"or(equals({actual},{original})," + ",".join(
                f"equals({actual},concat(substring({original},0,sub(length({original}),6)),'{stub}','</div>'))"
                for stub in SETTINGS_STUBS) + "),"
            f"{bound})")


def etag(action):
    return ("coalesce(outputs('" + action + "')?['headers']?['ETag'],"
            "outputs('" + action + "')?['headers']?['Etag'],"
            "outputs('" + action + "')?['headers']?['etag'],"
            "body('" + action + "')?['odata.etag'],"
            "body('" + action + "')?['@odata.etag'])")


def same_url(actual, expected):
    """SharePoint URLs are case-insensitive and readback may lowercase or %20-encode them."""
    actual = f"toLower(replace(coalesce({actual},''),'%20',' '))"
    expected = f"toLower(replace(coalesce({expected},''),'%20',' '))"
    return f"or(equals({actual},{expected}),equals({actual},concat('{SITE_ORIGIN.lower()}',{expected})))"


def nav_title(value):
    """Navigation title as planned, accepting SharePoint's HTML spelling of "&"."""
    return f"replace(coalesce({value},''),'&amp;','&')"


def field_equal(actual, expected, key, normalized=False):
    if normalized and key in ("CanvasContent1", "LayoutWebpartsContent"):
        actual, expected = normalized_canvas(f"coalesce({actual},'')"), normalized_canvas(f"coalesce({expected},'')")
    return f"equals({actual},{expected})"


def snapshot_equal(action, saved, normalized=False):
    return ",".join(field_equal(f"body('{action}')?['{key}']", f"{saved}?['{key}']", key, normalized)
                    for key in PAGE_FIELDS)


def fields_equal(actual, expected, fields):
    return ",".join(f"equals({actual}?['{key}'],{expected}?['{key}'])" for key in fields)


def bound_canvas(saved):
    value = ("replace(replace(replace(" + saved + "?['spec']?['canvas'],"
            "'__PORTAL_LIST_ID__'," + saved + "?['list']?['Id']),"
            "'__PORTAL_VIEW_ID__'," + saved + "?['view']?['Id']),"
            "'__PORTAL_LIST_ROOT__'," + saved + "?['list']?['RootFolder']?['ServerRelativeUrl'])")
    # Historical canvases and pages without companions contain none of these tokens.
    for token, path in (("LIST_ID", "['list']?['Id']"), ("VIEW_ID", "['view']?['Id']"),
                        ("LIST_ROOT", "['list']?['RootFolder']?['ServerRelativeUrl']")):
        value = ("replace(" + value + ",'__FACELIFT_COMPANION_" + token + "__',"
                 "coalesce(" + saved + "?['companion']?" + path + ",''))")
    return value


def resolved_canvas(saved, directory, site_id, web_id):
    return ("replace(replace(replace(" + bound_canvas(saved) + ","
            "'__FACELIFT_LIBRARIES__'," + directory + "),"
            "'__FACELIFT_SITE_ID__',coalesce(" + site_id + ",'')),"
            "'__FACELIFT_WEB_ID__',coalesce(" + web_id + ",''))")


def read_json_file(path, filename, after=()):
    return http("GET", "_api/web/GetFolderByServerRelativeUrl('@{" + path + "}')/"
                f"Files/getbyurl('{filename}')/$value", after=after)


def parse_file(action, after=()):
    # The connector may return JSON, text, or a binary content envelope.
    text = f"string(body('{action}'))"
    binary = f"contains({text},'\"$content-type\"')"
    content = f"json(if({binary},{text},'{{}}'))?['$content']"
    return compose(f"@json(if({binary},base64ToString(coalesce({content},'')),{text}))", after=after)


def finalize(actions):
    """Use the designer's boolean comparison shape without changing shared flows."""
    for action in walk_actions(actions):
        if action["type"] == "If" and isinstance(action["expression"], str):
            action["expression"] = {"and": [{"equals": [action["expression"], True]}]}
        if action["type"] == "OpenApiConnection":
            if action["inputs"]["parameters"]["parameters/method"] == "POST":
                action["inputs"]["retryPolicy"] = {"type": "none"}
    return readable_stops(actions)


STOP_PREFIXES = ("@int('PORTAL STOP: ", "@int(concat('PORTAL STOP: ",
                 "@json('PORTAL STOP: ", "@json(concat('PORTAL STOP: ")


def readable_stops(actions):
    """Expose stop details independently of the platform's expression-error wording."""
    for name, action in list(actions.items()):
        value = action.get("inputs")
        if action["type"] == "Compose" and isinstance(value, str) and value.startswith(STOP_PREFIXES):
            details = name + "_Details"
            if details in actions:
                raise ValueError(f"Duplicate stop details action: {details}")
            inner = value[value.index("(") + 1:-1]
            message = inner[1:-1].replace("''", "'") if inner.startswith("'") else "@" + inner
            actions[details] = compose(message)
            actions[details]["runAfter"] = action["runAfter"]
            action["runAfter"] = run_after(details)
            action["inputs"] = f"@json(outputs('{details}'))"
        if "actions" in action:
            readable_stops(action["actions"])
        if "else" in action:
            readable_stops(action["else"]["actions"])
    return actions


def http(method, url, body=None, after=(), headers=None):
    return sp_http(portal.ERP_SITE, method, url, body=body, after=after, headers=headers)


def no_paging(action, after=()):
    return portal.check(
        f"@and(empty(body('{action}')?['odata.nextLink']),"
        f"empty(body('{action}')?['@odata.nextLink']))", action + "_Truncated",
        "Presentation metadata is paged. No partial inventory accepted.", after=after)


def backup(filename, body, after=()):
    if not isinstance(body, str):
        raise TypeError("SharePoint Files/add requires serialized file content, not an object")
    return http("POST",
        "_api/web/GetFolderByServerRelativeUrl('@{outputs('Backup_Path')}')/"
        f"Files/add(url='{filename}',overwrite=false)", body=body, after=after)


def keep_description(actions, write, publish, saved_description):
    """Send an existing Description with the canvas; sync_description handles publish drift."""
    plain = actions.pop(write)
    with_description = json.loads(json.dumps(plain))
    with_description["runAfter"] = {}
    with_description["inputs"]["parameters"]["parameters/body"]["Description"] = "@" + saved_description
    after = plain["runAfter"]
    plain["runAfter"] = {}
    actions[write + "_Fields"] = {
        "runAfter": after, "type": "If",
        "expression": {"and": [{"equals": [f"@empty(coalesce({saved_description},''))", True]}]},
        "actions": {write: plain}, "else": {"actions": {write + "_With_Description": with_description}}}
    if actions[publish]["runAfter"] != {write: ["Succeeded"]}:
        raise ValueError(f"Unexpected {publish} dependency")
    actions[publish]["runAfter"] = {write + "_Fields": ["Succeeded"]}


def sync_description(actions, name, after, item_id, saved_description, page_name, verify_expression):
    """Attempt metadata repair, record warnings, then reverify the critical page fields."""
    def warning(message, **details):
        return {"type": "AppendToArrayVariable", "runAfter": {}, "inputs": {
            "name": "PresentationWarnings",
            "value": {"page": "@" + page_name, "stage": name, "message": message, **details}}}

    uri = "_api/web/lists/getbytitle('Site Pages')/items(@{" + item_id + "})"
    update = http("POST", uri + "/ValidateUpdateListItem",
                  body={"formValues": [{"FieldName": "Description", "FieldValue": "@" + saved_description}],
                        "bNewDocumentUpdate": True})
    update["inputs"]["retryPolicy"] = {"type": "none"}
    differs = (f"@not(equals(coalesce(body('{name}_Read')?['Description'],''),"
               f"coalesce({saved_description},'')))")
    values = (f"coalesce(body('{name}_Update')?['value'],"
              f"body('{name}_Update')?['d']?['ValidateUpdateListItem']?['results'],json('[]'))")
    response_ok = (f"@and(equals(length({values}),1),"
                   f"equals(first({values})?['FieldName'],'Description'),"
                   f"equals(first({values})?['HasException'],false),"
                   f"empty(first({values})?['ErrorMessage']))")
    check_response = condition(response_ok, {}, {
        name + "_Field_Warning": warning(
            "Description update returned a field error or an unrecognized response; see final readback.",
            response=f"@body('{name}_Update')")}, after=(name + "_Update",))
    attempt = {
        name + "_Read": http("GET", uri + "?$select=Description"),
        name + "_Differs": condition(differs, {
            name + "_Update": update, name + "_Check_Response": check_response,
        }, after=(name + "_Read",)),
    }
    caught = warning("Optional Description read/update failed or timed out; see the attempt actions. "
                     "Critical page state is checked next.")
    caught["runAfter"] = {name + "_Attempt": ["Failed", "TimedOut"]}
    readback = name + "_Readback"
    final_read = http("GET", uri + "?$select=Title,Description,CanvasContent1,LayoutWebpartsContent,"
                      "PageLayoutType,File/Level,File/CheckOutType&$expand=File")
    final_read["runAfter"] = {name + "_Transport_Warning": ["Succeeded", "Skipped"]}
    verify = portal.check(verify_expression, name + "_Page_State_Failed",
                          "Page content or published/checkout state changed after Description repair. "
                          "Inspect " + readback + "; no successful completion will be recorded.",
                          after=(readback,))
    verify["else"]["actions"][name + "_Page_State_Failed"]["inputs"] = (
        "@int(concat('PORTAL STOP: '," + page_name + ",' - Page content or published/checkout state "
        "changed after Description repair. Inspect " + readback + "; no completion recorded.'))")
    description_matches = (f"@equals(coalesce(body('{readback}')?['Description'],''),"
                           f"coalesce({saved_description},''))")
    actions[name] = {
        "runAfter": {after: ["Succeeded"]}, "type": "If",
        "expression": {"and": [{"equals": [f"@empty(coalesce({saved_description},''))", False]}]},
        "actions": {
            name + "_Attempt": {"type": "Scope", "runAfter": {}, "actions": attempt},
            name + "_Transport_Warning": caught,
            readback: final_read,
            name + "_Verify_Page": verify,
            name + "_Result": condition(description_matches, {}, {
                name + "_Mismatch_Warning": warning(
                    "Description did not retain its saved value. Page content and published state are verified; "
                    "Portal Deploy ownership may need repair before its next run.",
                    expected="@" + saved_description, actual=f"@body('{readback}')?['Description']"),
            }, after=(name + "_Verify_Page",)),
        },
        "else": {"actions": {}}}
    finalize(actions[name]["actions"])


def journal(actions, name, filename, content, after=()):
    actions[name + "_Content"] = compose(content, after=after)
    actions[name] = backup(filename, "@string(outputs('" + name + "_Content'))",
                          after=(name + "_Content",))


def positioned_control(markup, zone, column=1, factor=12, emphasis=None):
    match = re.search(r'data-sp-controldata="([^"]+)"', markup)
    if not match:
        raise ValueError("Native SharePoint canvas control metadata was not found")
    control = json.loads(html.unescape(match.group(1)))
    position = control.setdefault("position", {})
    position.update(zoneIndex=zone, sectionIndex=column, sectionFactor=factor)
    if emphasis is not None:
        control["emphasis"] = {"zoneEmphasis": emphasis}
    return markup[:match.start(1)] + html.escape(json.dumps(control), quote=True) + markup[match.end(1):]


QUICK_LINKS_LAYOUTS = {"Waffle", "List", "CompactCard"}


def quick_links_control(title, items, index, zone, column=1, factor=12, emphasis=0,
                        layout="Waffle", show_description=True):
    # The web-part title is the visible section heading, so no separate Text heading is needed.
    if layout not in QUICK_LINKS_LAYOUTS:
        raise ValueError("Unsupported Quick Links layout: " + layout)
    instance = portal.gid("facelift-quick-links:" + title + ":" + str(zone) + ":" + str(column))
    control = {"controlType": 3, "id": instance, "webPartId": QUICK_LINKS_ID,
        "position": {"layoutIndex": 1, "zoneIndex": zone, "sectionIndex": column,
                     "sectionFactor": factor, "controlIndex": index}, "reservedWidth": 1188,
        "emphasis": {"zoneEmphasis": emphasis}}
    links, labels, quick_items = {}, {"title": title}, []
    for item_index, (label, description, url, icon) in enumerate(items):
        quick_items.append({"sourceItem": {"itemType": 2, "fileExtension": "", "progId": ""},
            "thumbnailType": 2, "id": item_index + 1, "description": description,
            "fabricReactIcon": {"iconName": icon}, "altText": description})
        labels[f"items[{item_index}].title"] = label
        labels[f"items[{item_index}].description"] = description
        links[f"items[{item_index}].sourceItem.url"] = url
    part = {"id": QUICK_LINKS_ID, "instanceId": instance, "title": "Quick links",
        "description": title, "dataVersion": "2.2",
        "properties": {"items": quick_items, "isMigrated": True, "layoutId": layout,
            "shouldShowThumbnail": True,
            "buttonLayoutOptions": {"showDescription": True, "buttonTreatment": 2,
                "iconPositionType": 2, "textAlignmentVertical": 2,
                "textAlignmentHorizontal": 2, "linesOfText": 2},
            "listLayoutOptions": {"showDescription": show_description, "showIcon": True},
            "waffleLayoutOptions": {"iconSize": 1, "onlyShowThumbnail": False},
            "hideWebPartWhenEmpty": True, "dataProviderId": "QuickLinks",
            "webId": "__FACELIFT_WEB_ID__", "siteId": "__FACELIFT_SITE_ID__"},
        "serverProcessedContent": {"htmlStrings": {}, "searchablePlainTexts": labels,
            "imageSources": {}, "links": {"baseUrl": portal.SITE_PATH, **links},
            "componentDependencies": {"layoutComponentId": QUICK_LINKS_LAYOUT_ID}},
        "dynamicDataPaths": {}, "dynamicDataValues": {}}
    return ('<div data-sp-canvascontrol="" data-sp-canvasdataversion="1.0" data-sp-controldata="' +
        html.escape(json.dumps(control), quote=True) + '"><div data-sp-webpart="" data-sp-webpartdataversion="2.2" data-sp-webpartdata="' +
        html.escape(json.dumps(part), quote=True) + '"><div data-sp-componentid="' + QUICK_LINKS_ID +
        '"></div><div data-sp-htmlproperties=""><div data-sp-prop-name="title" '
        'data-sp-searchableplaintext="true">' + html.escape(title) + '</div></div></div></div>')


def canvas(spec):
    def section(text, index, zone, column=1, factor=12, emphasis=0):
        markup = portal.rich(text, index, section=zone)
        match = re.search(r'data-sp-controldata="([^"]+)"', markup)
        data = json.loads(html.unescape(match[1]))
        data["position"].update(sectionIndex=column, sectionFactor=factor)
        data["emphasis"] = {"zoneEmphasis": emphasis}
        return markup[:match.start(1)] + html.escape(json.dumps(data), quote=True) + markup[match.end(1):]

    settings = facelift.contract()
    icons = settings["icons"]
    title = html.escape(spec["title"])
    slug = spec["name"].removeprefix("ERP-").removesuffix(".aspx")
    page_url = lambda name: portal.SITE_PATH + "/SitePages/" + name
    workspace_link = lambda name, label, description: (label, description, page_url(name), icons[name])
    directory_links = [workspace_link(page["name"], page["title"], page["description"])
                       for page in settings["pages"] if not page["overview"]]
    libraries = ("<h2>Project document libraries</h2>"
                 "<p>Verified project libraries recorded during deployment.</p><ul>__FACELIFT_LIBRARIES__</ul>")
    result = ""
    if spec["overview"]:
        hero_text = ("<p><strong>NESSCO | HOUSTON OPERATIONS ERP</strong></p>"
            "<h1>Design globally. Build locally.</h1>"
            "<p>Telecommunications systems integration: data server racks, network infrastructure and offshore rig installations, "
            "from FEED and engineering through procurement, integration, site services and Day 2 support.</p>"
            "<p>Verified records and coverage evidence. Not financial authority or a project completion forecast.</p>")
        # The image is a standard SharePoint Text web part with an image in its rich-text body.
        hero_image = ("<p><img src=\"" + html.escape(HERO_IMAGE_URL, quote=True) +
            "\" alt=\"Data center rack rows - Nessco telecom systems integration\" "
            "style=\"display:block;width:100%;height:auto;max-height:420px\" /></p>")
        result += positioned_control(portal.rich(hero_text, 1, section=1), 1, 1, 6, 3)
        result += positioned_control(portal.rich(hero_image, 2, section=1), 1, 2, 6, 3)

        groups = [
            ("Management & oversight", [
                ("Portfolio coverage", "Projects and integration readiness", page_url("ERP-Readiness.aspx"), "BarChartVertical"),
                ("Project risks", "Prepared register; workflow approval not connected", page_url("ERP-Project-Risks.aspx"), "Warning"),
                ("Operations reports", "Open the reports library; request launcher not connected", portal.SITE_PATH + "/ERP Reports/Forms/AllItems.aspx", "ReportDocument"),
            ]),
            ("Engineering & project controls", [
                ("Projects", "Project register and source evidence", page_url("ERP-Projects.aspx"), icons["ERP-Projects.aspx"]),
                ("Requisitions & demand", "Existing headers and demand records", page_url("ERP-Requisitions.aspx"), icons["ERP-Requisitions.aspx"]),
                ("Engineering", "Prepared destination; no importer connected", page_url("ERP-Engineering.aspx"), icons["ERP-Engineering.aspx"]),
            ]),
            ("Delivery, logistics & quality", [
                ("Procurement", "Tracker evidence and exceptions", page_url("ERP-Procurement.aspx"), icons["ERP-Procurement.aspx"]),
                ("Receiving", "Recorded evidence; physical receipt must be confirmed", page_url("ERP-Receiving.aspx"), icons["ERP-Receiving.aspx"]),
                ("Delivery & FAT", "Rack build stages; lifecycle navigation, not progress", page_url("ERP-Delivery.aspx"), icons["ERP-Delivery.aspx"]),
            ]),
            ("People & support", [
                ("Time off", "Privacy-sensitive workspace; request workflow not connected", page_url("ERP-Time-Off.aspx"), icons["ERP-Time-Off.aspx"]),
                ("Project calendar", "ERP events only; Outlook sync not connected", page_url("ERP-Calendar.aspx"), icons["ERP-Calendar.aspx"]),
                ("Service & support", "Regional routing not connected", page_url("ERP-Service.aspx"), icons["ERP-Service.aspx"]),
            ]),
        ]
        control_index = 3
        for group_index, (group_title, items) in enumerate(groups):
            result += quick_links_control(group_title, items, control_index,
                                          2 + group_index // 2, 1 + group_index % 2, 6, emphasis=2)
            control_index += 1

        result += section("<h2>Portfolio monitor</h2><p>Verified snapshot metrics. Counts describe records and coverage, not completion.</p>", control_index, 4)
        result += positioned_control(portal.list_control(portal.METRICS, "Dashboard", control_index + 1), 4, 1, 12, 0)
        result += quick_links_control("Projects and source coverage", [
            ("Project register", "Verified ERP project records and source evidence", page_url("ERP-Projects.aspx"), icons["ERP-Projects.aspx"]),
            ("Document control", "Source-document register and files", page_url("ERP-Documents.aspx"), icons["ERP-Documents.aspx"]),
        ], control_index + 2, 5, 1, 8, layout="List")
        result += quick_links_control("Open findings", [
            ("Exception register", "Import warnings and review evidence; warnings are not all failed imports", page_url("ERP-Exceptions.aspx"), icons["ERP-Exceptions.aspx"]),
        ], control_index + 3, 5, 2, 4, layout="List")
        result += quick_links_control("Nessco resources & company updates", [
            ("Official Nessco website", "Public corporate website; no authenticated news feed is connected", "https://nesscogroup.com/", "Globe"),
        ], control_index + 4, 6, 1, 6, emphasis=1, layout="List")
        result += quick_links_control("Project calendar", [
            ("ERP Calendar", "Meetings, training and receiving events; Outlook sync and private leave are not connected", page_url("ERP-Calendar.aspx"), icons["ERP-Calendar.aspx"]),
        ], control_index + 5, 6, 2, 6, emphasis=1, layout="List")
        result += quick_links_control("All ERP workspaces", directory_links, control_index + 6, 7, layout="CompactCard")
        result += section(libraries, control_index + 7, 8, emphasis=1)
        return "<div>" + result + "</div>"

    title_text = ("<p><strong>NESSCO | HOUSTON OPERATIONS ERP</strong></p>"
        "<h1>" + title + "</h1><p>" + html.escape(spec["description"]) + "</p>")
    result += section(title_text, 1, 1, emphasis=3)
    related = [item for item in settings["navigation"] if item["page"] != spec["name"]][:6]
    result += quick_links_control("Related workspaces", [
        (item["title"], "Open " + item["title"], page_url(item["page"]), icons[item["page"]])
        for item in related], 3, 2, 2, 4, layout="List", show_description=False)

    restricted = spec["list"] in portal.PRIVATE
    if restricted:
        message = ("<h2>Privacy-sensitive workspace</h2><p>No records are displayed on this page. "
               "This page inherits access from the site; it does not enforce separate restrictions. "
               "Apply and verify approved page/list permissions before storing employee or financial data. "
               "A request form and owner mapping are also not connected.</p>")
        result += section(message, 4, 2, column=1, factor=8)
    else:
        result += positioned_control(portal.list_control(spec["list"], spec["view"], 4), 2, 1, 8, 0)

    companion = COMPANIONS.get(spec["name"])
    if companion and not restricted:
        list_title, view = companion["list"], companion["view"]
        result += section("<h2>" + html.escape(list_title.removeprefix("ERP ")) + "</h2>", 5, 3)
        markup = portal.list_control(list_title, view, 6)
        for token in ("LIST_ID", "VIEW_ID", "LIST_ROOT"):
            markup = markup.replace("__PORTAL_" + token + "__", "__FACELIFT_COMPANION_" + token + "__")
        result += positioned_control(markup, 3, 1, 12, 0)
    if slug in {"Documents", "Readiness"}:
        result += quick_links_control("All ERP workspaces", directory_links, 10, 10, layout="CompactCard")
        result += section(libraries, 11, 11, emphasis=1)
    return "<div>" + result + "</div>"

def definition():
    settings = facelift.contract()
    specs = page_specs()
    a = {
        "Facelift_Settings": compose({
            "LogoPath": "@coalesce(triggerBody()?['text'],'" + LOGO_DEFAULT + "')",
            "PreflightOnly": "@coalesce(triggerBody()?['boolean'],true)",
        }),
        "Validate_Logo_Path": portal.check(
            "@and(startsWith(outputs('Facelift_Settings')?['LogoPath'],'" + portal.SITE_PATH +
            "/SiteAssets/'),not(contains(outputs('Facelift_Settings')?['LogoPath'],'''')),"
            "not(contains(outputs('Facelift_Settings')?['LogoPath'],'..')),"
            "not(contains(outputs('Facelift_Settings')?['LogoPath'],'?')),"
            "not(contains(outputs('Facelift_Settings')?['LogoPath'],'#')))",
            "Invalid_Logo_Path", "Use a server-relative image path inside this site SiteAssets.",
            after=("Facelift_Settings",)),
        "Initialize_Page_Backups": portal.init("PageBackups", "array", []),
        "Initialize_View_Backups": portal.init("ViewBackups", "array", [],
                                                after=("Initialize_Page_Backups",)),
        "Initialize_Presentation_Warnings": portal.init("PresentationWarnings", "array", [],
                                                       after=("Initialize_View_Backups",)),
        "Initialize_Library_Directory": portal.init("LibraryDirectory", "string", "",
                                                     after=("Initialize_Presentation_Warnings",)),
        "Initialize_Companion_Binding": portal.init("CompanionBinding", "object", {},
                                                     after=("Initialize_Library_Directory",)),
        "Read_Site_Presentation": http("GET", "_api/web?$select=Id,Url,Title,SiteLogoUrl,HeaderLayout,"
            "HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled", after=("Validate_Logo_Path",)),
        "Read_Site_Identity": http("GET", "_api/site?$select=Id", after=("Read_Site_Presentation",)),
        "Read_Previous_Home": http("GET", "_api/web/RootFolder?$select=WelcomePage",
                                  after=("Read_Site_Identity",)),
        "Read_Facelift_Completion": portal.get(portal.AUDIT,
            f"/items?$select=Id&$filter=Title eq 'facelift-complete|{VERSION}'&$top=2",
            after=("Read_Previous_Home",)),
        "Require_First_Application": portal.check(
            "@empty(body('Read_Facelift_Completion')?['value'])", "Facelift_Already_Applied",
            "This facelift version already completed. Review backups before applying another migration.",
            after=("Read_Facelift_Completion",)),
        "Read_Logo_Asset": http("GET",
            "_api/web/GetFileByServerRelativeUrl('@{outputs('Facelift_Settings')?['LogoPath']}')?$select=Exists",
            after=("Require_First_Application",)),
        "Require_Logo_Asset": portal.check("@equals(body('Read_Logo_Asset')?['Exists'],true)",
            "Logo_Missing", "Configured logo file does not exist. Check the single Logo path input.",
            after=("Read_Logo_Asset",)),
        "Read_Page_Publishing": portal.get("Site Pages",
            "?$select=EnableModeration,ForceCheckout", after=("Require_Logo_Asset",)),
        "Require_Standard_Publishing": portal.check(
            "@and(equals(body('Read_Page_Publishing')?['EnableModeration'],false),"
            "equals(body('Read_Page_Publishing')?['ForceCheckout'],false))", "Publishing_Requires_Review",
            "Approval/mandatory checkout requires an agreed publishing procedure.",
            after=("Read_Page_Publishing",)),
        "Read_Navigation_Before": http("GET",
            "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url",
            after=("Require_Standard_Publishing",)),
        "Require_Complete_Navigation": no_paging("Read_Navigation_Before", after=("Read_Navigation_Before",)),
        "Find_Facelift_Menu": query("@body('Read_Navigation_Before')?['value']",
            "@equals(item()?['Title'],'ERP Workspaces')", after=("Require_Complete_Navigation",)),
        "Require_Unoccupied_Menu": portal.check("@empty(body('Find_Facelift_Menu'))",
            "Menu_Conflict", "ERP Workspaces already exists. Review the previous run before rerunning.",
            after=("Find_Facelift_Menu",)),
        "Read_Presentation_Lists": http("GET",
            "_api/web/lists?$select=Id,Title,Hidden,BaseTemplate,RootFolder/ServerRelativeUrl"
            "&$expand=RootFolder&$filter=Hidden eq false&$top=500", after=("Require_Unoccupied_Menu",)),
        "Require_Complete_Lists": no_paging("Read_Presentation_Lists", after=("Read_Presentation_Lists",)),
        "Find_Document_Libraries": query("@body('Read_Presentation_Lists')?['value']",
            "@and(equals(item()?['BaseTemplate'],101),"
            "not(contains(createArray('SiteAssets','SitePages','Style Library','Forms','ERP Staging'),"
            "last(split(item()?['RootFolder']?['ServerRelativeUrl'],'/')))))",
            after=("Require_Complete_Lists",)),
        "Find_Operational_Lists": query("@body('Read_Presentation_Lists')?['value']",
            "@and(equals(item()?['BaseTemplate'],100),contains("
            "createArray(" + ",".join(portal.lit(t) for t in sorted(set(portal.EXISTING) | set(portal.DESTINATIONS))) +
            "),item()?['Title']))",
            after=("Require_Complete_Lists",)),
    }
    workspace_marker = ("startsWith(coalesce(body('Read_Workspace_Snapshot')?['Description'],''),'"
                        + portal.OWNER_MARKER + "')")
    workspace_exact = legacy_matches("body('Read_Workspace_Snapshot')", "items('Preflight_Workspaces')",
                                     "outputs('Expected_Legacy_Canvas')")
    workspace_resaved = resaved_legacy_matches(
        "body('Read_Workspace_Snapshot')", "items('Preflight_Workspaces')", "outputs('Expected_Legacy_Canvas')",
        ("Prepared_Workspace_Canvas", "Workspace_Canvas_Tails"), ("Prepared_Legacy_Canvas", "Legacy_Canvas_Tails"),
        "body('Read_Workspace_List')?['Id']", "first(body('Read_Workspace_View')?['value'])?['Id']")
    a["Preflight_Workspaces"] = foreach(specs, {
        "Read_Workspace_Page": portal.get("Site Pages",
            "/items?$select=Id,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
            "File/Level,File/CheckOutType&$expand=File"
            "&$filter=FileLeafRef eq '@{items('Preflight_Workspaces')?['name']}'&$top=2"),
        "Require_Owned_Published_Page": portal.check(
            "@and(equals(length(body('Read_Workspace_Page')?['value']),1),"
            "equals(first(body('Read_Workspace_Page')?['value'])?['File']?['Level'],1),"
            "equals(first(body('Read_Workspace_Page')?['value'])?['File']?['CheckOutType'],2))",
            "Workspace_Not_Ready", "Expected exactly one published workspace with no checkout. See Workspace_State_Details.",
            after=("Read_Workspace_Page",)),
        "Read_Workspace_List": http("GET",
            "_api/web/lists/getbytitle('@{items('Preflight_Workspaces')?['list']}')?"
            "$select=Id,RootFolder/ServerRelativeUrl&$expand=RootFolder",
            after=("Require_Preflight_ETag",)),
        "Read_Workspace_Snapshot": portal.get("Site Pages",
            "/items(@{first(body('Read_Workspace_Page')?['value'])?['Id']})?"
            "$select=Id,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,FileLeafRef,"
            "File/Level,File/CheckOutType&$expand=File", after=("Require_Owned_Published_Page",)),
        "Require_Preflight_ETag": portal.check(
            "@and(not(empty(" + etag("Read_Workspace_Snapshot") + ")),"
            "equals(body('Read_Workspace_Snapshot')?['FileLeafRef'],items('Preflight_Workspaces')?['name']),"
            "equals(body('Read_Workspace_Snapshot')?['File']?['Level'],1),"
            "equals(body('Read_Workspace_Snapshot')?['File']?['CheckOutType'],2))",
            "Page_ETag_Missing", "A published page and concurrency ETag are required before acquiring a lock.",
            after=("Read_Workspace_Snapshot",)),
        "Read_Workspace_View": http("GET",
            "_api/web/lists/getbytitle('@{items('Preflight_Workspaces')?['list']}')/views?"
            "$select=Id,Title,CustomFormatter&$filter=Title eq '@{items('Preflight_Workspaces')?['view']}'",
            after=("Read_Workspace_List",)),
        "Require_One_Workspace_View": portal.check(
            "@and(equals(length(body('Read_Workspace_View')?['value']),1),"
            "empty(body('Read_Workspace_View')?['odata.nextLink']),"
            "empty(body('Read_Workspace_View')?['@odata.nextLink']))",
            "Workspace_View_Missing", "Expected a single deployed portal view.",
            after=("Read_Workspace_View",)),
        "Collect_Page_Backup": {"type": "AppendToArrayVariable",
            "runAfter": {"Preflight_Workspace_Companion": ["Succeeded"]},
            "inputs": {"name": "PageBackups", "value": {
                "spec": "@items('Preflight_Workspaces')",
                "page": "@body('Read_Workspace_Snapshot')",
                "etag": "@" + etag("Read_Workspace_Snapshot"),
                "list": "@body('Read_Workspace_List')",
                "view": "@first(body('Read_Workspace_View')?['value'])",
                "companion": "@variables('CompanionBinding')",
                "ownership": "@if(" + workspace_marker + ",'description-marker',if(" + workspace_exact
                             + ",'exact-legacy-canvas','editor-resaved-legacy-canvas'))",
            }}},
    }, after=("Find_Document_Libraries", "Find_Operational_Lists", "Initialize_Companion_Binding"))
    preflight = a["Preflight_Workspaces"]["actions"]
    preflight["Expected_Legacy_Canvas"] = compose(
        "@replace(replace(replace(items('Preflight_Workspaces')?['legacyCanvas'],"
        "'__PORTAL_LIST_ID__',body('Read_Workspace_List')?['Id']),"
        "'__PORTAL_VIEW_ID__',first(body('Read_Workspace_View')?['value'])?['Id']),"
        "'__PORTAL_LIST_ROOT__',body('Read_Workspace_List')?['RootFolder']?['ServerRelativeUrl'])",
        after=("Require_One_Workspace_View",))
    preflight["Prepared_Legacy_Canvas"] = compose(
        legacy_prepared("outputs('Expected_Legacy_Canvas')"), after=("Expected_Legacy_Canvas",))
    preflight["Legacy_Canvas_Tails"] = legacy_attribute_tails("Prepared_Legacy_Canvas", "Prepared_Legacy_Canvas")
    preflight["Prepared_Workspace_Canvas"] = compose(
        legacy_prepared("body('Read_Workspace_Snapshot')?['CanvasContent1']"), after=("Legacy_Canvas_Tails",))
    preflight["Workspace_Canvas_Tails"] = legacy_attribute_tails("Prepared_Workspace_Canvas",
                                                                 "Prepared_Workspace_Canvas")
    preflight["Require_Verified_Workspace_Ownership"] = portal.check(
        "@or(" + workspace_marker + "," + workspace_exact + "," + workspace_resaved + ")",
        "Workspace_Ownership_Unverified",
        "No ownership marker and no original ERP canvas/title/layout match. See Workspace_Ownership_Details.",
        after=("Workspace_Canvas_Tails",))
    preflight["Reset_Companion_Binding"] = {
        "type": "SetVariable", "runAfter": run_after("Require_Verified_Workspace_Ownership"),
        "inputs": {"name": "CompanionBinding", "value": {}}}
    preflight["Preflight_Workspace_Companion"] = condition(
        "@not(empty(items('Preflight_Workspaces')?['companion']))", {
            "Read_Companion_List": http("GET",
                "_api/web/lists/getbytitle('@{items('Preflight_Workspaces')?['companion']?['list']}')?"
                "$select=Id,Title,RootFolder/ServerRelativeUrl&$expand=RootFolder"),
            "Read_Companion_View": http("GET",
                "_api/web/lists/getbytitle('@{items('Preflight_Workspaces')?['companion']?['list']}')/views?"
                "$select=Id,Title&$filter=Title eq '@{items('Preflight_Workspaces')?['companion']?['view']}'",
                after=("Read_Companion_List",)),
            "Require_Companion_View": portal.check(
                "@and(equals(length(body('Read_Companion_View')?['value']),1),"
                "empty(body('Read_Companion_View')?['odata.nextLink']),"
                "empty(body('Read_Companion_View')?['@odata.nextLink']),"
                "equals(body('Read_Companion_List')?['Title'],items('Preflight_Workspaces')?['companion']?['list']),"
                "not(empty(body('Read_Companion_List')?['Id'])),"
                "not(equals(body('Read_Companion_List')?['Id'],body('Read_Workspace_List')?['Id'])),"
                "not(empty(first(body('Read_Companion_View')?['value'])?['Id'])),"
                "equals(first(body('Read_Companion_View')?['value'])?['Title'],"
                "items('Preflight_Workspaces')?['companion']?['view']),"
                "startsWith(coalesce(body('Read_Companion_List')?['RootFolder']?['ServerRelativeUrl'],''),"
                "'" + portal.SITE_PATH + "/'))",
                "Companion_View_Missing_Or_Invalid",
                "Expected the named companion list and exactly one existing view before any writes.",
                after=("Read_Companion_View",)),
            "Keep_Companion_Binding": {"type": "SetVariable",
                "runAfter": run_after("Require_Companion_View"),
                "inputs": {"name": "CompanionBinding", "value": {
                    "list": "@body('Read_Companion_List')",
                    "view": "@first(body('Read_Companion_View')?['value'])"}}},
        }, after=("Reset_Companion_Binding",))
    for guard, details, value in (
        ("Require_Owned_Published_Page", "Workspace_State_Details", {
            "page": "@items('Preflight_Workspaces')?['name']",
            "matches": "@length(body('Read_Workspace_Page')?['value'])",
            "file": "@first(body('Read_Workspace_Page')?['value'])?['File']",
        }),
        ("Require_Verified_Workspace_Ownership", "Workspace_Ownership_Details", {
            "page": "@items('Preflight_Workspaces')?['name']",
            "title": "@body('Read_Workspace_Snapshot')?['Title']",
            "description": "@body('Read_Workspace_Snapshot')?['Description']",
            "expectedTitle": "@items('Preflight_Workspaces')?['legacyTitle']",
            "layout": "@body('Read_Workspace_Snapshot')?['LayoutWebpartsContent']",
            "originalControls": "@length(body('Legacy_Canvas_Tails'))",
            "pageControls": "@length(body('Workspace_Canvas_Tails'))",
            "originalTextLength": "@length(" + legacy_stripped("Prepared_Legacy_Canvas", "Legacy_Canvas_Tails") + ")",
            "pageTextLength": "@length(" + legacy_stripped("Prepared_Workspace_Canvas", "Workspace_Canvas_Tails") + ")",
            "instruction": "No metadata repair attempted. Review this page rather than disabling the guard.",
        }),
    ):
        failure = preflight[guard]["else"]["actions"]
        stop = next(iter(failure.values()))
        failure[details] = compose(value)
        stop["runAfter"] = run_after(details)
    a["Preflight_Libraries"] = foreach("@body('Find_Document_Libraries')", {
        "Read_Library_Default": http("GET",
            "_api/web/lists(guid'@{items('Preflight_Libraries')?['Id']}')/DefaultView?"
            "$select=Id,Title,ViewQuery,RowLimit,Paged,Scope,DefaultView,CustomFormatter,ServerRelativeUrl"),
        "Collect_Library_Backup": {"type": "AppendToArrayVariable",
            "runAfter": {"Read_Library_Default": ["Succeeded"]},
            "inputs": {"name": "ViewBackups", "value": {
                "list": "@items('Preflight_Libraries')",
                "view": "@body('Read_Library_Default')",
            }}},
        "Add_Library_Directory_Link": {"type": "AppendToStringVariable",
            "runAfter": {"Collect_Library_Backup": ["Succeeded"]},
            "inputs": {"name": "LibraryDirectory", "value":
                "@concat('<li><a href=\"',"
                "replace(replace(replace(body('Read_Library_Default')?['ServerRelativeUrl'],' ','%20'),'&','&amp;'),'\"','&quot;'),"
                "'\">',replace(replace(replace(items('Preflight_Libraries')?['Title'],"
                "'&','&amp;'),'<','&lt;'),'>','&gt;'),'</a></li>')"}},
    }, after=("Preflight_Workspace_Views",))
    a["Preflight_Workspace_Views"] = foreach(settings["workspaceViews"], {
        "Read_Presentation_List": http("GET",
            "_api/web/lists/getbytitle('@{items('Preflight_Workspace_Views')?['list']}')?$select=Id,Title"),
        "Find_Presentation_View": http("GET",
            "_api/web/lists/getbytitle('@{items('Preflight_Workspace_Views')?['list']}')/views?"
            "$select=Id,Title,ViewQuery,RowLimit,Paged,Scope,DefaultView,CustomFormatter"
            "&$filter=Title eq '@{items('Preflight_Workspace_Views')?['title']}'",
            after=("Read_Presentation_List",)),
        "Require_Presentation_View": portal.check(
            "@and(equals(length(body('Find_Presentation_View')?['value']),1),"
            "empty(body('Find_Presentation_View')?['odata.nextLink']),"
            "empty(body('Find_Presentation_View')?['@odata.nextLink']))",
            "Presentation_View_Missing", "Expected one existing workspace view.",
            after=("Find_Presentation_View",)),
        "Collect_Workspace_View_Backup": {"type": "AppendToArrayVariable",
            "runAfter": {"Require_Presentation_View": ["Succeeded"]},
            "inputs": {"name": "ViewBackups", "value": {
                "list": "@body('Read_Presentation_List')",
                "view": "@first(body('Find_Presentation_View')?['value'])",
            }}},
    }, after=("Preflight_Workspaces",))
    a["Preflight_Operational_Defaults"] = foreach("@body('Find_Operational_Lists')", {
        "Read_Operational_Default": http("GET",
            "_api/web/lists(guid'@{items('Preflight_Operational_Defaults')?['Id']}')/DefaultView?"
            "$select=Id,Title,CustomFormatter,ViewQuery,RowLimit,Paged,Scope,DefaultView"),
        "Find_Collected_Default": query("@variables('ViewBackups')",
            "@and(equals(item()?['list']?['Id'],items('Preflight_Operational_Defaults')?['Id']),"
            "equals(item()?['view']?['Id'],body('Read_Operational_Default')?['Id']))",
            after=("Read_Operational_Default",)),
        "Collect_Extra_Default": condition("@empty(body('Find_Collected_Default'))", {
            "Collect_Operational_Default": {"type": "AppendToArrayVariable", "runAfter": {},
                "inputs": {"name": "ViewBackups", "value": {
                    "list": "@items('Preflight_Operational_Defaults')",
                    "view": "@body('Read_Operational_Default')",
                }}},
        }, after=("Find_Collected_Default",)),
    }, after=("Preflight_Libraries",))
    a["Backup_Path"] = compose(
        "@concat('" + BACKUP_ROOT + "/ERP-Facelift-',workflow()?['run']?['name'])",
        after=("Require_Lock_Free",))
    a["Read_Existing_Lock"] = portal.get(portal.CONTROL,
        "/items?$select=Id,RunOwner&$filter=Title eq 'PortalRunLock'&$top=2",
        after=("Preflight_Operational_Defaults",))
    a["Require_Lock_Free"] = portal.check("@empty(body('Read_Existing_Lock')?['value'])",
        "Another_Portal_Run_Owns_Lock", "Resolve the previous run lock before applying. Preflight made no writes.",
        after=("Read_Existing_Lock",))
    a["Create_Backup_Folder"] = http("POST",
        "_api/web/folders/add('@{outputs('Backup_Path')}')", after=("Backup_Path",))
    a["Restrict_Backup_Folder"] = http("POST",
        "_api/web/GetFolderByServerRelativeUrl('@{outputs('Backup_Path')}')/ListItemAllFields/"
        "breakroleinheritance(copyRoleAssignments=false,clearSubscopes=false)",
        after=("Create_Backup_Folder",))
    a["Read_Backup_Permissions"] = http("GET",
        "_api/web/GetFolderByServerRelativeUrl('@{outputs('Backup_Path')}')/ListItemAllFields?"
        "$select=HasUniqueRoleAssignments", after=("Restrict_Backup_Folder",))
    a["Require_Private_Backup"] = portal.check(
        "@equals(body('Read_Backup_Permissions')?['HasUniqueRoleAssignments'],true)",
        "Backup_Permissions_Failed", "Backup folder must have unique caller-only permissions.",
        after=("Read_Backup_Permissions",))
    a["Presentation_Backup"] = compose({
        "version": VERSION, "site": portal.ERP_SITE,
        "schema": "nessco-facelift-presentation-1",
        "run": "@workflow()?['run']?['name']",
        "siteId": "@body('Read_Site_Identity')?['Id']",
        "webId": "@body('Read_Site_Presentation')?['Id']",
        "logo": "@outputs('Facelift_Settings')?['LogoPath']",
        "directory": "@variables('LibraryDirectory')",
        "formatter": json.dumps(settings["rowFormat"], separators=(",", ":")),
        "web": "@body('Read_Site_Presentation')",
        "home": "@body('Read_Previous_Home')",
        "navigation": "@body('Read_Navigation_Before')",
        "pages": "@variables('PageBackups')",
        "libraries": "@variables('ViewBackups')",
        "restore": "Use the matching ERP Site Facelift Restore version after confirming all portal runs inactive. "
                   "Theme palette was not changed by this flow. Business records must not be restored.",
    }, after=("Require_Private_Backup",))
    a["Save_Presentation_Backup"] = backup("presentation-before.json",
        "@string(outputs('Presentation_Backup'))", after=("Presentation_Backup",))
    a["Read_Saved_Backup"] = http("GET",
        "_api/web/GetFolderByServerRelativeUrl('@{outputs('Backup_Path')}')/"
        "Files/getbyurl('presentation-before.json')/$value", after=("Save_Presentation_Backup",))
    a["Parsed_Saved_Backup"] = parse_file("Read_Saved_Backup", after=("Read_Saved_Backup",))
    a["Require_Exact_Backup"] = portal.check(
        "@equals(outputs('Parsed_Saved_Backup'),outputs('Presentation_Backup'))",
        "Backup_Readback_Failed", "Saved backup did not match captured presentation. No presentation writes applied.",
        after=("Parsed_Saved_Backup",))
    # Theme selection remains a browser operation: no undocumented palette
    # capture or incomplete automatic theme rollback.
    a["Theme_Browser_Step"] = compose(
        "Theme palette is unchanged by this flow. Use SharePoint Settings > Change the look for the navy theme. "
        "The restore flow restores everything this flow changes, not a separately selected browser theme.",
        after=("Require_Unchanged_Site_Presentation",))
    a["Verify_View_Snapshots_Under_Lock"] = foreach("@variables('ViewBackups')", {
        "Read_Locked_View_Format": http("GET",
            "_api/web/lists(guid'@{items('Verify_View_Snapshots_Under_Lock')?['list']?['Id']}')/"
            "views(guid'@{items('Verify_View_Snapshots_Under_Lock')?['view']?['Id']}')?$select=CustomFormatter"),
        "Require_Locked_View_Format": portal.check(
            "@equals(body('Read_Locked_View_Format')?['CustomFormatter'],"
            "items('Verify_View_Snapshots_Under_Lock')?['view']?['CustomFormatter'])",
            "View_Changed_After_Preflight", "View changed after preflight; no presentation changes applied.",
            after=("Read_Locked_View_Format",)),
    }, after=("Verify_Snapshots_Under_Lock",))
    a["Read_Locked_Web"] = http("GET",
        "_api/web?$select=Id,Url,Title,SiteLogoUrl,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled",
        after=("Verify_View_Snapshots_Under_Lock",))
    a["Read_Locked_Site_Identity"] = http("GET", "_api/site?$select=Id", after=("Read_Locked_Web",))
    a["Read_Locked_Home"] = http("GET", "_api/web/RootFolder?$select=WelcomePage",
                               after=("Read_Locked_Site_Identity",))
    a["Read_Locked_Navigation"] = http("GET", "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url",
                                     after=("Read_Locked_Home",))
    a["Require_Unchanged_Site_Presentation"] = portal.check(
        "@and(" + fields_equal("body('Read_Locked_Web')", "body('Read_Site_Presentation')",
                               WEB_FIELDS + ("Id", "Url", "Title")) + ","
        "equals(body('Read_Locked_Site_Identity')?['Id'],body('Read_Site_Identity')?['Id']),"
        "equals(body('Read_Locked_Home')?['WelcomePage'],body('Read_Previous_Home')?['WelcomePage']),"
        "equals(body('Read_Locked_Navigation'),body('Read_Navigation_Before')))",
        "Site_Presentation_Changed", "Site settings changed during preflight. No presentation writes applied.",
        after=("Read_Locked_Navigation",))
    a["Apply_Site_Header"] = http("POST", "_api/web", body={
        "SiteLogoUrl": "@outputs('Facelift_Settings')?['LogoPath']", "HeaderLayout": 2, "HeaderEmphasis": 1,
        "HorizontalQuickLaunch": True, "QuickLaunchEnabled": True,
    }, headers=MERGE_HEADERS, after=("Theme_Browser_Step",))
    a["Migrate_Workspaces"] = foreach("@variables('PageBackups')", {
        "Read_Current_Workspace": portal.get("Site Pages",
            "/items(@{items('Migrate_Workspaces')?['page']?['Id']})?"
            "$select=Id,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
            "File/Level,File/CheckOutType&$expand=File"),
        "Require_Unchanged_Workspace": portal.check(
            "@and(" + snapshot_equal("Read_Current_Workspace", "items('Migrate_Workspaces')?['page']") + ","
            "equals(body('Read_Current_Workspace')?['File']?['Level'],1),"
            "equals(body('Read_Current_Workspace')?['File']?['CheckOutType'],2),"
            "equals(" + etag("Read_Current_Workspace") + ",items('Migrate_Workspaces')?['etag']))",
            "Workspace_Changed_During_Migration", "Workspace changed after backup; no overwrite.",
            after=("Read_Current_Workspace",)),
        "New_Workspace_Canvas": compose(
            "@" + bound_canvas("items('Migrate_Workspaces')"),
            after=("Require_Unchanged_Workspace",)),
        "Workspace_With_Libraries": compose(
            "@replace(replace(replace(outputs('New_Workspace_Canvas'),"
            "'__FACELIFT_LIBRARIES__',variables('LibraryDirectory')),"
            "'__FACELIFT_SITE_ID__',body('Read_Site_Identity')?['Id']),"
            "'__FACELIFT_WEB_ID__',body('Read_Site_Presentation')?['Id'])",
            after=("New_Workspace_Canvas",)),
        "Write_Workspace_Canvas": portal.post("Site Pages",
            "/items(@{items('Migrate_Workspaces')?['page']?['Id']})", body={
                "Title": "@items('Migrate_Workspaces')?['spec']?['title']",
                "CanvasContent1": "@outputs('Workspace_With_Libraries')",
                "LayoutWebpartsContent": "<div></div>", "PageLayoutType": "Home",
            }, headers=dict(MERGE_HEADERS, **{
                "IF-MATCH": "@" + etag("Read_Current_Workspace")}),
            after=("Workspace_With_Libraries",)),
        "Publish_Facelift_Page": http("POST",
            "_api/web/GetFileByServerRelativeUrl('" + portal.SITE_PATH +
            "/SitePages/@{items('Migrate_Workspaces')?['spec']?['name']}')/"
            "Publish(comment='Native ERP site facelift')", after=("Write_Workspace_Canvas",)),
        "Read_Migrated_Canvas": portal.get("Site Pages",
            "/items(@{items('Migrate_Workspaces')?['page']?['Id']})?"
            "$select=Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
            "File/Level,File/CheckOutType&$expand=File",
            after=("Publish_Facelift_Page",)),
        "Verify_Migrated_Canvas": portal.check(
            "@and(" + field_equal("body('Read_Migrated_Canvas')?['CanvasContent1']",
                                  "outputs('Workspace_With_Libraries')", "CanvasContent1", True) + ","
            + field_equal("body('Read_Migrated_Canvas')?['LayoutWebpartsContent']",
                          "'<div></div>'", "LayoutWebpartsContent", True) + ","
            "equals(body('Read_Migrated_Canvas')?['Title'],items('Migrate_Workspaces')?['spec']?['title']),"
            "equals(body('Read_Migrated_Canvas')?['PageLayoutType'],'Home'),"
            "equals(body('Read_Migrated_Canvas')?['File']?['Level'],1),"
            "equals(body('Read_Migrated_Canvas')?['File']?['CheckOutType'],2))",
            "Migrated_Canvas_Mismatch", "SharePoint did not retain expected page content; inspect before proceeding.",
            after=("Read_Migrated_Canvas",)),
    }, after=("Apply_Site_Header",))
    migrated_check = a["Migrate_Workspaces"]["actions"]["Verify_Migrated_Canvas"]["expression"]
    sync_description(a["Migrate_Workspaces"]["actions"], "Keep_Workspace_Description", "Verify_Migrated_Canvas",
                     "items('Migrate_Workspaces')?['page']?['Id']",
                     "items('Migrate_Workspaces')?['page']?['Description']",
                     "items('Migrate_Workspaces')?['spec']?['name']",
                     migrated_check.replace("Read_Migrated_Canvas", "Keep_Workspace_Description_Readback"))
    mismatch = a["Migrate_Workspaces"]["actions"]["Verify_Migrated_Canvas"]["else"]["actions"]
    mismatch[next(iter(mismatch))]["inputs"] = (
        "@int(concat('PORTAL STOP: ',items('Migrate_Workspaces')?['spec']?['name'],"
        "' - SharePoint did not retain the expected title, canvas, layout or published state. "
        "Compare Read_Migrated_Canvas with the backup.'))")
    a["Style_Library_Views"] = foreach("@variables('ViewBackups')", {
        "Read_Current_Presentation_View": http("GET",
            "_api/web/lists(guid'@{items('Style_Library_Views')?['list']?['Id']}')/"
            "views(guid'@{items('Style_Library_Views')?['view']?['Id']}')?"
            "$select=Id,Title,CustomFormatter"),
        "Require_Unchanged_View_Format": portal.check(
            "@equals(body('Read_Current_Presentation_View')?['CustomFormatter'],"
            "items('Style_Library_Views')?['view']?['CustomFormatter'])",
            "View_Format_Changed", "View formatting changed after backup; no overwrite.",
            after=("Read_Current_Presentation_View",)),
        "Preserve_Custom_Library_Format": condition(
            "@empty(items('Style_Library_Views')?['view']?['CustomFormatter'])", {
                "Apply_Library_Row_Format": http("POST",
                    "_api/web/lists(guid'@{items('Style_Library_Views')?['list']?['Id']}')/"
                    "views(guid'@{items('Style_Library_Views')?['view']?['Id']}')",
                    body={"CustomFormatter": json.dumps(settings["rowFormat"], separators=(",", ":"))},
                    headers=MERGE_HEADERS),
            }, {"Report_Preserved_Library_Format": compose(
                "@concat('Preserved existing custom formatter: ',items('Style_Library_Views')?['list']?['Title'])")},
                after=("Require_Unchanged_View_Format",)),
        "Read_Styled_Presentation_View": http("GET",
            "_api/web/lists(guid'@{items('Style_Library_Views')?['list']?['Id']}')/"
            "views(guid'@{items('Style_Library_Views')?['view']?['Id']}')?$select=CustomFormatter",
            after=("Preserve_Custom_Library_Format",)),
        "Verify_Styled_Presentation_View": portal.check(
            "@equals(body('Read_Styled_Presentation_View')?['CustomFormatter'],"
            "if(empty(items('Style_Library_Views')?['view']?['CustomFormatter']),"
            + portal.lit(json.dumps(settings["rowFormat"], separators=(",", ":"))) +
            ",items('Style_Library_Views')?['view']?['CustomFormatter']))",
            "View_Format_Readback_Failed", "View formatting was not retained.",
            after=("Read_Styled_Presentation_View",)),
    }, after=("Migrate_Workspaces",))
    a["Read_Navigation_Before_Menu"] = http("GET",
        "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url", after=("Style_Library_Views",))
    a["Require_Navigation_Unchanged_Before_Menu"] = portal.check(
        "@equals(body('Read_Navigation_Before_Menu')?['value'],body('Read_Navigation_Before')?['value'])",
        "Navigation_Changed_During_Migration", "Navigation changed during migration; new menu not created.",
        after=("Read_Navigation_Before_Menu",))
    a["Create_Workspaces_Menu"] = http("POST", "_api/web/Navigation/QuickLaunch", body={
        "Title": "ERP Workspaces", "Url": portal.SITE_PATH + "/SitePages/ERP-Overview.aspx", "IsExternal": False,
    }, after=("Require_Navigation_Unchanged_Before_Menu",))
    a["Save_Menu_Identity"] = backup("created-menu.json",
        "@string(body('Create_Workspaces_Menu'))", after=("Create_Workspaces_Menu",))
    a["Create_Workspace_Links"] = foreach(settings["navigation"], {
        "Create_Workspace_Navigation": http("POST",
            "_api/web/Navigation/GetNodeById(@{body('Create_Workspaces_Menu')?['Id']})/Children", body={
                "Title": "@items('Create_Workspace_Links')?['title']",
                "Url": portal.SITE_PATH + "/SitePages/@{items('Create_Workspace_Links')?['page']}",
                "IsExternal": False,
            }),
    }, after=("Save_Menu_Identity",))
    a["Read_Final_Site_Header"] = http("GET",
        "_api/web?$select=SiteLogoUrl,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled",
        after=("Verify_Workspace_Links",))
    a["Read_Workspace_Links"] = http("GET",
        "_api/web/Navigation/GetNodeById(@{body('Create_Workspaces_Menu')?['Id']})/Children?$select=Id,Title,Url",
        after=("Create_Workspace_Links",))
    a["Verify_Workspace_Links"] = portal.check(
        f"@and(equals(length(body('Read_Workspace_Links')?['value']),{len(settings['navigation'])}),"
        "empty(body('Read_Workspace_Links')?['odata.nextLink']),"
        "empty(body('Read_Workspace_Links')?['@odata.nextLink']))",
        "Navigation_Readback_Failed", "Workspace navigation links did not match the planned count.",
        after=("Read_Workspace_Links",))
    a["Verify_Each_Workspace_Link"] = foreach(settings["navigation"], {
        "Find_Exact_Workspace_Link": query("@body('Read_Workspace_Links')?['value']",
            "@and(equals(" + nav_title("item()?['Title']") + ",items('Verify_Each_Workspace_Link')?['title']),"
            + same_url("item()?['Url']", "concat('" + portal.SITE_PATH +
                       "/SitePages/',items('Verify_Each_Workspace_Link')?['page'])") + ")"),
        "Require_Exact_Workspace_Link": portal.check(
            "@equals(length(body('Find_Exact_Workspace_Link')),1)",
            "Workspace_Link_Mismatch", "Workspace navigation title/URL readback mismatch.",
            after=("Find_Exact_Workspace_Link",)),
    }, after=("Verify_Workspace_Links",))
    a["Read_Final_Site_Header"]["runAfter"] = run_after("Verify_Each_Workspace_Link")
    journal(a, "Save_Activation_Ready", "activation-ready.json", {
        "run": "@workflow()?['run']?['name']", "state": "VERIFIED_BEFORE_HOMEPAGE_SWITCH",
        "homepage": settings["homepage"], "themeChanged": False,
    }, after=("Check_Site_Logo",))
    # Group-connected sites may report the logo as the group image URL; that is cosmetic,
    # so record it for visual review instead of stopping after the pages were migrated.
    a["Check_Site_Logo"] = condition(
        {"and": [{"equals": ["@" + same_url("body('Read_Final_Site_Header')?['SiteLogoUrl']",
                                            "outputs('Facelift_Settings')?['LogoPath']"), True]}]},
        {}, {"Site_Logo_Warning": {"type": "AppendToArrayVariable", "runAfter": {}, "inputs": {
            "name": "PresentationWarnings",
            "value": {"page": "site header", "stage": "Check_Site_Logo",
                      "message": "Site logo readback differs from the requested logo; verify the header visually.",
                      "requested": "@outputs('Facelift_Settings')?['LogoPath']",
                      "observed": "@body('Read_Final_Site_Header')?['SiteLogoUrl']"}}}},
        after=("Verify_Site_Header",))
    a["Verify_Site_Header"] = portal.check(
        "@and("
        "equals(body('Read_Final_Site_Header')?['HeaderLayout'],2),"
        "equals(body('Read_Final_Site_Header')?['HeaderEmphasis'],1),"
        "equals(body('Read_Final_Site_Header')?['HorizontalQuickLaunch'],true),"
        "equals(body('Read_Final_Site_Header')?['QuickLaunchEnabled'],true))",
        "Header_Readback_Failed", "Site header settings were not retained.",
        after=("Read_Final_Site_Header",))
    a["Activate_New_Homepage"] = http("POST", "_api/web/RootFolder",
        body={"WelcomePage": settings["homepage"]}, headers=MERGE_HEADERS,
        after=("Require_Home_Unchanged_Before_Activation",))
    a["Read_Home_Before_Activation"] = http("GET", "_api/web/RootFolder?$select=WelcomePage",
                                          after=("Save_Activation_Ready",))
    a["Require_Home_Unchanged_Before_Activation"] = portal.check(
        "@equals(body('Read_Home_Before_Activation')?['WelcomePage'],body('Read_Previous_Home')?['WelcomePage'])",
        "Homepage_Changed_During_Migration", "Homepage was changed by another editor; not overwritten.",
        after=("Read_Home_Before_Activation",))
    a["Read_Activated_Homepage"] = http("GET", "_api/web/RootFolder?$select=WelcomePage",
        after=("Activate_New_Homepage",))
    a["Verify_Activated_Homepage"] = portal.check(
        "@equals(body('Read_Activated_Homepage')?['WelcomePage'],'" + settings["homepage"] + "')",
        "Homepage_Readback_Failed", "Homepage switch did not persist.",
        after=("Read_Activated_Homepage",))
    a["Log_Facelift"] = portal.post(portal.AUDIT, "/items", body={
        "Title": f"facelift-complete|{VERSION}", "Operation": "SITE_FACELIFT",
        "RunKey": "@workflow()?['run']?['name']", "Outcome": "COMPLETE", "OccurredAt": "@utcNow()",
        "Detail": "@concat('Native facelift applied. Backup: ',outputs('Backup_Path'),"
                  "'. Metadata warnings: ',string(length(variables('PresentationWarnings'))),"
                  "'. See activation-observed.json. Existing non-portal page bodies preserved. "
                  "Verify rendering; run Portal Refresh.')",
    }, after=("Save_Activation_Observed",))
    journal(a, "Save_Activation_Observed", "activation-observed.json", {
        "run": "@workflow()?['run']?['name']",
        "state": "@if(empty(variables('PresentationWarnings')),"
                 "'HOMEPAGE_VERIFIED','HOMEPAGE_VERIFIED_WITH_WARNINGS')",
        "actualHomepage": "@body('Read_Activated_Homepage')?['WelcomePage']",
        "warnings": "@variables('PresentationWarnings')",
        "notice": "Audit/lock release still pending. Do not confuse a late failure with an unchanged site.",
    }, after=("Verify_Activated_Homepage",))
    a["Verify_Snapshots_Under_Lock"] = foreach("@variables('PageBackups')", {
        "Read_Locked_Page": portal.get("Site Pages",
            "/items(@{items('Verify_Snapshots_Under_Lock')?['page']?['Id']})?"
            "$select=Id,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
            "File/Level,File/CheckOutType&$expand=File"),
        "Require_Locked_Snapshot": portal.check(
            "@and(" + snapshot_equal("Read_Locked_Page", "items('Verify_Snapshots_Under_Lock')?['page']")
            + ",equals(" + etag("Read_Locked_Page") + ",items('Verify_Snapshots_Under_Lock')?['etag']),"
            "equals(body('Read_Locked_Page')?['File']?['Level'],1),"
            "equals(body('Read_Locked_Page')?['File']?['CheckOutType'],2))",
            "Preflight_Snapshot_Changed", "Page changed after preflight. No presentation changes applied.",
            after=("Read_Locked_Page",)),
    }, after=("Require_Exact_Backup",))
    a["Initialize_Page_Backups"]["runAfter"] = run_after("Validate_Logo_Path")
    a["Read_Site_Presentation"]["runAfter"] = run_after("Initialize_Library_Directory")
    portal.add_lock(a, "Backup_Path", "Create_Backup_Folder", "Log_Facelift")
    # Read-only checks, including the key contract, precede the apply/dry-run gate.
    a["Read_Portal_Lock_Key"]["runAfter"] = run_after("Backup_Path")
    mutation_start = list(a).index("Create_Backup_Folder")
    migration_names = list(a)[mutation_start:]
    migration = {name: a.pop(name) for name in migration_names
                 if name not in {"Read_Existing_Lock", "Require_Lock_Free",
                                 "Read_Portal_Lock_Key", "Check_Portal_Lock_Key"}}
    a["Apply_Or_Preflight"] = condition("@equals(outputs('Facelift_Settings')?['PreflightOnly'],false)",
        migration, {"Preflight_Report": compose(
            "@concat('READ-ONLY PREFLIGHT PASSED. Pages: ',string(length(variables('PageBackups'))),"
            "'; views: ',string(length(variables('ViewBackups'))),"
            "'. No lock or backup was created. Run again with Preflight only = No to apply.')")},
        after=("Check_Portal_Lock_Key",))
    # The acquire and create actions are now siblings inside the apply branch.
    migration["Acquire_Portal_Lock"]["runAfter"] = {}
    migration["Acquire_Portal_Lock"]["inputs"]["parameters"]["parameters/body"]["PortalVersion"] = VERSION
    migration["Read_Owned_Release_Lock"] = portal.get(portal.CONTROL,
        "/items?$select=Id,RunOwner&$filter=Title eq 'PortalRunLock'&$top=2", after=("Log_Facelift",))
    migration["Require_Owned_Release_Lock"] = portal.check(
        "@and(equals(length(body('Read_Owned_Release_Lock')?['value']),1),"
        "equals(first(body('Read_Owned_Release_Lock')?['value'])?['Id'],body('Acquire_Portal_Lock')?['Id']),"
        "equals(first(body('Read_Owned_Release_Lock')?['value'])?['RunOwner'],workflow()?['run']?['name']))",
        "Release_Lock_Owner_Changed", "Presentation applied, but the lock no longer belongs to this run.",
        after=("Read_Owned_Release_Lock",))
    migration["Release_Portal_Lock"]["runAfter"] = run_after("Require_Owned_Release_Lock")
    a["Failure_Live_Homepage"] = http("GET", "_api/web/RootFolder?$select=WelcomePage")
    a["Failure_Live_Homepage"]["runAfter"] = {"Apply_Or_Preflight": ["Failed", "TimedOut"]}
    a["Failure_Recovery_Details"] = compose({
        "status": "FAILED_OR_PARTIAL_NOT_ROLLED_BACK",
        "backupCandidate": "@outputs('Backup_Path')",
        "actualHomepage": "@body('Failure_Live_Homepage')?['WelcomePage']",
        "warnings": "@variables('PresentationWarnings')",
        "instruction": "Inspect the first failure. Do not retry or remove a lock blindly. "
                       "The backup folder may not exist if acquisition/backup creation failed. "
                       "Use the separate restore flow when presentation-before.json exists.",
    }, after=("Failure_Live_Homepage",))
    a["Failure_Recovery_Details"]["runAfter"] = {
        "Failure_Live_Homepage": ["Succeeded", "Failed", "TimedOut"]}
    a["Fail_Explicitly"] = {
        "type": "Terminate", "runAfter": run_after("Failure_Recovery_Details"),
        "inputs": {"runStatus": "Failed", "runError": {
            "code": "FACELIFT_PARTIAL_OR_FAILED",
            "message": "@string(outputs('Failure_Recovery_Details'))"}},
    }
    contract = portal.manual(finalize(a))
    contract["triggers"]["manual"]["inputs"]["schema"] = {
        "type": "object", "properties": {
            "text": {"type": "string", "title": "Logo server-relative path", "default": LOGO_DEFAULT},
            "boolean": {"type": "boolean", "title": "Preflight only (no changes)", "default": True},
        }, "required": ["boolean"],
    }
    return contract


def walk_actions(actions):
    for action in actions.values():
        yield action
        yield from walk_actions(action.get("actions", {}))
        yield from walk_actions(action.get("else", {}).get("actions", {}))


def package(starter, output, name, contract):
    output = Path(output)
    if output.exists() or (ROOT / "packages/archive" / output.name).exists():
        raise FileExistsError(f"Refusing to overwrite a released package: {output}")
    with tempfile.TemporaryDirectory(prefix=".facelift-build-", dir=output.parent) as temporary:
        staged = Path(temporary) / output.name
        portal.package(starter, staged, name, contract)
        with zipfile.ZipFile(staged) as archive:
            files = {n: json.loads(archive.read(n)) for n in archive.namelist()}
        files["manifest.json"]["details"]["description"] = f"{name} {VERSION} - presentation only"
        with zipfile.ZipFile(staged, "w", zipfile.ZIP_DEFLATED) as archive:
            for path, data in files.items():
                archive.writestr(path, json.dumps(data, indent=2))
        os.link(staged, output)


def main():
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
    package(starter, ROOT / "packages/releases" / f"ERP_Site_Facelift_v{VERSION}.zip", NAME, definition())


if __name__ == "__main__":
    main()
