"""Package the native site facelift for the existing SharePoint connector."""

import html
import json
from pathlib import Path
import re
import sys
import zipfile

import build_erp_portal as portal
import build_erp_site_facelift as facelift
from build_procurement_import_flow import (
    MERGE_HEADERS, compose, condition, foreach, query, run_after, sp_http,
)

ROOT = Path(__file__).resolve().parent.parent
VERSION = "1.1.3"
NAME = "ERP Site Facelift"
BACKUP_ROOT = portal.SITE_PATH + "/SiteAssets"
LOGO_DEFAULT = portal.SITE_PATH + "/SiteAssets/Nessco-Logo.jpg"
SITE_ORIGIN = portal.ERP_SITE.removesuffix(portal.SITE_PATH)
PAGE_FIELDS = ("Title", "Description", "CanvasContent1", "LayoutWebpartsContent", "PageLayoutType")
WEB_FIELDS = ("SiteLogoUrl", "HeaderLayout", "HeaderEmphasis", "HorizontalQuickLaunch", "QuickLaunchEnabled")


def page_specs():
    legacy = {f"ERP-{p['slug']}.aspx": p for p in portal.pages()}
    return [dict(p, canvas=canvas(p), legacyTitle=legacy[p["name"]]["title"],
                 legacyCanvas="<div>" + legacy[p["name"]]["intro"] +
                 legacy[p["name"]]["webpart"] + legacy[p["name"]]["footer"] + "</div>")
            for p in facelift.contract()["pages"]]


def normalized_canvas(value):
    # SharePoint encodes punctuation inside attributes on publish. Compare
    # complete canvases, allowing only these equivalent entity spellings.
    for encoded, decoded in (("&#58;", ":"), ("&#123;", "{"), ("&#125;", "}"),
                             ("&#34;", "&quot;"), ("&#39;", "&#x27;"),
                             ("&#160;", "&nbsp;"),
                             ('style="color:#f26d32;"', 'style="color:#f26d32"'),
                             ('style="color:#10335e;"', 'style="color:#10335e"')):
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


def etag(action):
    return ("coalesce(outputs('" + action + "')?['headers']?['ETag'],"
            "outputs('" + action + "')?['headers']?['Etag'],"
            "outputs('" + action + "')?['headers']?['etag'],"
            "body('" + action + "')?['odata.etag'],"
            "body('" + action + "')?['@odata.etag'])")


def same_url(actual, expected):
    return f"or(equals({actual},{expected}),equals({actual},concat('{SITE_ORIGIN}',{expected})))"


def field_equal(actual, expected, key, normalized=False):
    if normalized and key in ("CanvasContent1", "LayoutWebpartsContent"):
        actual, expected = normalized_canvas(f"coalesce({actual},'')"), normalized_canvas(f"coalesce({expected},'')")
    return f"equals({actual},{expected})"


def snapshot_equal(action, saved, normalized=False):
    return ",".join(field_equal(f"body('{action}')?['{key}']", f"{saved}?['{key}']", key, normalized)
                    for key in PAGE_FIELDS)


def fields_equal(actual, expected, fields):
    return ",".join(f"equals({actual}?['{key}'],{expected}?['{key}'])" for key in fields)


def resolved_canvas(saved, directory):
    return ("replace(replace(replace(replace(" + saved + "?['spec']?['canvas'],"
            "'__PORTAL_LIST_ID__'," + saved + "?['list']?['Id']),"
            "'__PORTAL_VIEW_ID__'," + saved + "?['view']?['Id']),"
            "'__PORTAL_LIST_ROOT__'," + saved + "?['list']?['RootFolder']?['ServerRelativeUrl']),"
            "'__FACELIFT_LIBRARIES__'," + directory + ")")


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


def journal(actions, name, filename, content, after=()):
    actions[name + "_Content"] = compose(content, after=after)
    actions[name] = backup(filename, "@string(outputs('" + name + "_Content'))",
                          after=(name + "_Content",))


def canvas(spec):
    def section(text, index, zone, column=1, factor=12, emphasis=0):
        markup = portal.rich(text, index, section=zone)
        match = re.search(r'data-sp-controldata="([^"]+)"', markup)
        data = json.loads(html.unescape(match[1]))
        data["position"].update(sectionIndex=column, sectionFactor=factor)
        data["emphasis"] = {"zoneEmphasis": emphasis}
        return markup[:match.start(1)] + html.escape(json.dumps(data), quote=True) + markup[match.end(1):]

    settings = facelift.contract()
    title = html.escape(spec["title"])
    result = section(
        "<p>NESSCO | HOUSTON OPERATIONS</p><h1>" + title +
        "</h1><p>Operational clarity | Connected evidence | Controlled growth</p>",
        1, 1, emphasis=3)
    links = settings["navigation"][1:4] if spec["overview"] else settings["navigation"][:3]
    for column, link in enumerate(links, 1):
        result += section(
            f'<h2><a href="{portal.SITE_PATH}/SitePages/{link["page"]}">' +
            html.escape(link["title"]) + "</a></h2><p>Open workspace</p>",
            1, 2, column=column, factor=4, emphasis=1)
    result += section("<p>" + html.escape(spec["description"]) + "</p>", 1, 3)
    part = portal.list_control(spec["list"], spec["view"], 2)
    part = part.replace(html.escape('"zoneIndex": 1', quote=True),
                        html.escape('"zoneIndex": 3', quote=True))
    result += part
    if spec["overview"]:
        result += section("<h2>Workspace readiness</h2><p>Review connection status before relying on prepared modules.</p>"
                          f'<p><a href="{portal.SITE_PATH}/SitePages/ERP-Readiness.aspx">Open integration readiness</a></p>',
                          1, 4, emphasis=1)
    directory = settings["directory"]
    if spec["overview"] or spec["name"] == "ERP-Documents.aspx":
        directory += "<h2>Document libraries</h2><ul>__FACELIFT_LIBRARIES__</ul>"
    result += section(directory, 1, 5, emphasis=1)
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
        "Initialize_Library_Directory": portal.init("LibraryDirectory", "string", "",
                                                     after=("Initialize_View_Backups",)),
        "Read_Site_Presentation": http("GET", "_api/web?$select=Url,Title,SiteLogoUrl,HeaderLayout,"
            "HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled", after=("Validate_Logo_Path",)),
        "Read_Previous_Home": http("GET", "_api/web/RootFolder?$select=WelcomePage",
                                  after=("Read_Site_Presentation",)),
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
            "runAfter": {"Require_Verified_Workspace_Ownership": ["Succeeded"]},
            "inputs": {"name": "PageBackups", "value": {
                "spec": "@items('Preflight_Workspaces')",
                "page": "@body('Read_Workspace_Snapshot')",
                "etag": "@" + etag("Read_Workspace_Snapshot"),
                "list": "@body('Read_Workspace_List')",
                "view": "@first(body('Read_Workspace_View')?['value'])",
                "ownership": "@if(startsWith(coalesce(body('Read_Workspace_Snapshot')?['Description'],''),'"
                             + portal.OWNER_MARKER + "'),'description-marker','exact-legacy-canvas')",
            }}},
    }, after=("Find_Document_Libraries", "Find_Operational_Lists"))
    preflight = a["Preflight_Workspaces"]["actions"]
    preflight["Expected_Legacy_Canvas"] = compose(
        "@replace(replace(replace(items('Preflight_Workspaces')?['legacyCanvas'],"
        "'__PORTAL_LIST_ID__',body('Read_Workspace_List')?['Id']),"
        "'__PORTAL_VIEW_ID__',first(body('Read_Workspace_View')?['value'])?['Id']),"
        "'__PORTAL_LIST_ROOT__',body('Read_Workspace_List')?['RootFolder']?['ServerRelativeUrl'])",
        after=("Require_One_Workspace_View",))
    preflight["Require_Verified_Workspace_Ownership"] = portal.check(
        "@or(startsWith(coalesce(body('Read_Workspace_Snapshot')?['Description'],''),'"
        + portal.OWNER_MARKER + "'),"
        + legacy_matches("body('Read_Workspace_Snapshot')", "items('Preflight_Workspaces')",
                         "outputs('Expected_Legacy_Canvas')") + ")",
        "Workspace_Ownership_Unverified",
        "No ownership marker and no exact original ERP canvas/title/layout match. See Workspace_Ownership_Details.",
        after=("Expected_Legacy_Canvas",))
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
        "_api/web?$select=Url,Title,SiteLogoUrl,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled",
        after=("Verify_View_Snapshots_Under_Lock",))
    a["Read_Locked_Home"] = http("GET", "_api/web/RootFolder?$select=WelcomePage",
                               after=("Read_Locked_Web",))
    a["Read_Locked_Navigation"] = http("GET", "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url",
                                     after=("Read_Locked_Home",))
    a["Require_Unchanged_Site_Presentation"] = portal.check(
        "@and(" + fields_equal("body('Read_Locked_Web')", "body('Read_Site_Presentation')",
                               WEB_FIELDS + ("Url", "Title")) + ","
        "equals(body('Read_Locked_Home')?['WelcomePage'],body('Read_Previous_Home')?['WelcomePage']),"
        "equals(body('Read_Locked_Navigation'),body('Read_Navigation_Before')))",
        "Site_Presentation_Changed", "Site settings changed during preflight. No presentation writes applied.",
        after=("Read_Locked_Navigation",))
    a["Apply_Site_Header"] = http("POST", "_api/web", body={
        "SiteLogoUrl": "@outputs('Facelift_Settings')?['LogoPath']", "HeaderLayout": 2, "HeaderEmphasis": 3,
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
            "@replace(replace(replace(items('Migrate_Workspaces')?['spec']?['canvas'],"
            "'__PORTAL_LIST_ID__',items('Migrate_Workspaces')?['list']?['Id']),"
            "'__PORTAL_VIEW_ID__',items('Migrate_Workspaces')?['view']?['Id']),"
            "'__PORTAL_LIST_ROOT__',items('Migrate_Workspaces')?['list']?['RootFolder']?['ServerRelativeUrl'])",
            after=("Require_Unchanged_Workspace",)),
        "Workspace_With_Libraries": compose(
            "@replace(outputs('New_Workspace_Canvas'),"
            "'__FACELIFT_LIBRARIES__',variables('LibraryDirectory'))",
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
            "equals(body('Read_Migrated_Canvas')?['Description'],items('Migrate_Workspaces')?['page']?['Description']),"
            "equals(body('Read_Migrated_Canvas')?['PageLayoutType'],'Home'),"
            "equals(body('Read_Migrated_Canvas')?['File']?['Level'],1),"
            "equals(body('Read_Migrated_Canvas')?['File']?['CheckOutType'],2))",
            "Migrated_Canvas_Mismatch", "SharePoint did not retain expected page content; inspect before proceeding.",
            after=("Read_Migrated_Canvas",)),
    }, after=("Apply_Site_Header",))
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
            "@and(equals(item()?['Title'],items('Verify_Each_Workspace_Link')?['title']),"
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
    }, after=("Verify_Site_Header",))
    a["Verify_Site_Header"] = portal.check(
        "@and(" + same_url("body('Read_Final_Site_Header')?['SiteLogoUrl']",
                          "outputs('Facelift_Settings')?['LogoPath']") + ","
        "equals(body('Read_Final_Site_Header')?['HeaderLayout'],2),"
        "equals(body('Read_Final_Site_Header')?['HeaderEmphasis'],3),"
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
                  "'. Existing non-portal page bodies preserved. Verify rendering; run Portal Refresh.')",
    }, after=("Save_Activation_Observed",))
    journal(a, "Save_Activation_Observed", "activation-observed.json", {
        "run": "@workflow()?['run']?['name']", "state": "HOMEPAGE_VERIFIED",
        "actualHomepage": "@body('Read_Activated_Homepage')?['WelcomePage']",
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
        "instruction": "Inspect the first failure. Do not retry or remove a lock blindly. "
                       "The backup folder may not exist if acquisition/backup creation failed. "
                       "Use the separate restore flow when presentation-before.json exists.",
    }, after=("Failure_Live_Homepage",))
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
    portal.package(starter, output, name, contract)
    with zipfile.ZipFile(output) as archive:
        files = {n: json.loads(archive.read(n)) for n in archive.namelist()}
    files["manifest.json"]["details"]["description"] = f"{name} {VERSION} - presentation only"
    with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
        for path, data in files.items():
            archive.writestr(path, json.dumps(data, indent=2))


def main():
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted(ROOT.glob("ERPProcurement_*.zip"))[-1]
    package(starter, ROOT / f"ERP_Site_Facelift_v{VERSION}.zip", NAME, definition())


if __name__ == "__main__":
    main()
