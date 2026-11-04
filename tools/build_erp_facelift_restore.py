"""Build the owner-confirmed, presentation-only companion restore flow."""

import json
from pathlib import Path
import sys
from zipfile import ZipFile

import build_erp_facelift_flow as flow
import build_erp_portal as portal
import facelift_restore_hardening as hardening
from build_procurement_import_flow import MERGE_HEADERS, compose, condition, foreach, query, run_after

ROOT = Path(__file__).resolve().parent.parent
NAME = "ERP Site Facelift Restore"
VERSION = flow.VERSION


def safe_guid(value):
    remainder = f"toLower({value})"
    for character in "0123456789abcdef-":
        remainder = f"replace({remainder},'{character}','')"
    return f"and(equals(length({value}),36),empty({remainder}))"


STRONG_HEADER_VERSIONS = ("1.1.3", "1.1.4", "1.1.5", "1.1.6")
HISTORICAL_VERSIONS = (*STRONG_HEADER_VERSIONS, "1.1.7", "1.1.8", "1.1.9")
# Releases whose backups carry the independent companion list/view contract (ERR-0052).
COMPANION_VERSIONS = ("1.1.8", "1.1.9", VERSION)
COMPANION_BACKUP = ("contains(createArray(" + ",".join(portal.lit(v) for v in COMPANION_VERSIONS) +
                    "),body('Restore_Backup')?['version'])")
STABLE_PAGE_FIELDS = tuple(key for key in flow.page_specs()[0] if key not in {"canvas", "companion"})


def packaged_page_specs():
    specs_by_version = {}
    current_specs = {spec["name"]: spec for spec in flow.page_specs()}
    for version in HISTORICAL_VERSIONS:
        candidates = [ROOT / "packages" / folder / f"ERP_Site_Facelift_v{version}.zip"
                      for folder in ("archive", "releases")]
        paths = [path for path in candidates if path.is_file()]
        if not paths:
            raise FileNotFoundError(f"Required historical recovery package is missing: {candidates[0]}")
        if len(paths) != 1:
            raise ValueError(f"Historical recovery package v{version} exists in both release folders")
        path = paths[0]
        with ZipFile(path) as archive:
            definition_path = next(name for name in archive.namelist()
                                   if name.endswith("/definition.json"))
            definition = json.loads(archive.read(definition_path))["properties"]["definition"]
        specs = definition["actions"]["Preflight_Workspaces"]["foreach"]
        by_name = {spec["name"]: spec for spec in specs}
        if len(by_name) != len(current_specs) or set(by_name) != set(current_specs):
            raise ValueError(f"Historical v{version} package has an unexpected workspace page set")
        for name, spec in by_name.items():
            if any(spec.get(key) != current_specs[name].get(key) for key in STABLE_PAGE_FIELDS):
                raise ValueError(f"Historical v{version} package changed stable metadata for {name}")
        specs_by_version[version] = by_name
    return specs_by_version


def definition():
    saved = "items('Preflight_Restore_Pages')"
    original = saved + "?['page']"
    # Build-time guard only: historical releases must keep the page set and stable metadata.
    # Their canvases are not inlined; each backup already records the canvas its release wrote,
    # and Power Automate rejects expressions over 8,192 characters.
    packaged_page_specs()
    target = flow.resolved_canvas(saved, "variables('CanonicalDirectory')",
        "body('Restore_Backup')?['siteId']", "body('Restore_Backup')?['webId']")
    expected = {
        "Title": saved + "?['spec']?['title']",
        "CanvasContent1": "outputs('Expected_Restore_Canvas')",
        "LayoutWebpartsContent": "'<div></div>'",
        "PageLayoutType": "'Home'",
    }
    allowed_fields = []
    for key, value in expected.items():
        actual = f"body('Read_Restore_Page')?['{key}']"
        original_value = f"{original}?['{key}']"
        accepted = [flow.field_equal(actual, original_value, key, True),
                    flow.field_equal(actual, value, key, True)]
        allowed_fields.append("or(" + ",".join(accepted) + ")")
    allowed = ",".join(allowed_fields)
    web_keys = ("SiteLogoUrl", "HeaderLayout", "HeaderEmphasis", "HorizontalQuickLaunch", "QuickLaunchEnabled")
    applied_web = ("body('Restore_Backup')?['logo']", "2", "1", "true", "true")
    # v1.1.3-v1.1.6 applied Strong (3); later versions apply Neutral (1).
    historical_emphasis = ("and(equals(body('Read_Restore_Web')?['HeaderEmphasis'],3),contains(createArray(" +
                           ",".join(portal.lit(version) for version in STRONG_HEADER_VERSIONS) +
                           "),body('Restore_Backup')?['version']))")
    live_logo, saved_logo = "body('Read_Restore_Web')?['SiteLogoUrl']", "body('Restore_Backup')?['web']?['SiteLogoUrl']"
    web_allowed = ",".join(
        ("or(" + hardening.logo_matches(live_logo, saved_logo) + "," + flow.same_url(live_logo, value) + ")")
        if key == "SiteLogoUrl" else
        f"or(equals(body('Read_Restore_Web')?['{key}'],body('Restore_Backup')?['web']?['{key}']),"
        + f"equals(body('Read_Restore_Web')?['{key}'],{value})"
        + ("," + historical_emphasis if key == "HeaderEmphasis" else "") + ")"
        for key, value in zip(web_keys, applied_web))
    a = {
        "Backup_Path": compose("@triggerBody()?['text']"),
        "Require_Owner_Confirmation": portal.check(
            "@and(equals(triggerBody()?['boolean'],true),"
            "startsWith(outputs('Backup_Path'),'" + flow.BACKUP_ROOT + "/ERP-Facelift-'),"
            "not(contains(outputs('Backup_Path'),'''')),not(contains(outputs('Backup_Path'),'..')),"
            "equals(length(split(outputs('Backup_Path'),'/')),5))",
            "Restore_Not_Confirmed", "Confirm all portal and facelift runs are inactive; select the backup folder for this site.",
            after=("Backup_Path",)),
        "Read_Restore_Permissions": flow.http("GET",
            "_api/web/GetFolderByServerRelativeUrl('@{outputs('Backup_Path')}')/ListItemAllFields?"
            "$select=HasUniqueRoleAssignments", after=("Require_Owner_Confirmation",)),
        "Require_Private_Restore_Source": portal.check(
            "@equals(body('Read_Restore_Permissions')?['HasUniqueRoleAssignments'],true)",
            "Untrusted_Backup_Folder", "Restore source must be the private backup folder.",
            after=("Read_Restore_Permissions",)),
        "Read_Restore_File": flow.read_json_file("outputs('Backup_Path')", "presentation-before.json",
            after=("Require_Private_Restore_Source",)),
        "Decode_Restore_File": flow.parse_file("Read_Restore_File", after=("Read_Restore_File",)),
        "Restore_Backup": {"type": "ParseJson", "runAfter": run_after("Decode_Restore_File"),
            "inputs": {"content": "@outputs('Decode_Restore_File')", "schema": {
                "type": "object", "required": ["schema", "version", "site", "run", "web", "home",
                    "pages", "libraries", "directory", "logo", "formatter"],
                "properties": {
                    **{k: {"type": "string"} for k in
                       ("schema", "version", "site", "run", "directory", "logo", "formatter")},
                    "siteId": {"type": ["string", "null"]},
                    "webId": {"type": ["string", "null"]},
                    "pages": {"type": "array", "minItems": len(portal.pages()), "maxItems": len(portal.pages()),
                        "items": {"type": "object", "required": ["spec", "page", "list", "view", "etag"],
                            "properties": {"page": {"type": "object",
                                # SharePoint omits null Description/CustomFormatter; absent means empty.
                                "required": ["Id", "FileLeafRef", "Title", "CanvasContent1",
                                             "LayoutWebpartsContent", "PageLayoutType", "File"],
                                "properties": {"Id": {"type": "integer", "minimum": 1},
                                    "FileLeafRef": {"enum": [p["name"] for p in flow.facelift.contract()["pages"]]},
                                    **{k: {"type": ["string", "null"]} for k in flow.PAGE_FIELDS},
                                    "File": {"type": "object", "required": ["Level", "CheckOutType"]}}},
                                "spec": {"type": "object"}, "list": {"type": "object"},
                                "view": {"type": "object"}, "etag": {"type": "string"}}}},
                    "libraries": {"type": "array", "items": {"type": "object", "required": ["list", "view"],
                        "properties": {
                            "list": {"type": "object", "required": ["Id", "Title"], "properties": {
                                "Id": {"type": "string"},
                                "Title": {"type": "string"}}},
                            "view": {"type": "object", "required": ["Id"], "properties": {
                                "Id": {"type": "string"},
                                "CustomFormatter": {"type": ["string", "null"]}}},
                        }}},
                    "web": {"type": "object", "required": list(web_keys)},
                    "home": {"type": "object", "required": ["WelcomePage"]},
                },
            }}},
        "Require_Compatible_Backup": portal.check(
            "@and(equals(body('Restore_Backup')?['schema'],'nessco-facelift-presentation-1'),"
            "contains(createArray(" + ",".join(portal.lit(v) for v in (*HISTORICAL_VERSIONS, VERSION)) + "),body('Restore_Backup')?['version']),"
            "equals(body('Restore_Backup')?['site'],'" + portal.ERP_SITE + "'),"
            "equals(outputs('Backup_Path'),concat('" + flow.BACKUP_ROOT +
            "/ERP-Facelift-',body('Restore_Backup')?['run'])),"
            "equals(body('Restore_Backup')?['formatter']," +
            portal.lit(json.dumps(flow.facelift.contract()["rowFormat"], separators=(",", ":"))) + "))",
            "Incompatible_Restore_Backup", "Wrong site, schema, version or backup-folder owner.",
            after=("Restore_Backup",)),
        "Initialize_Restore_Pages": portal.init("RestorePages", "array", [],
            after=("Require_Compatible_Backup",)),
        "Initialize_Restore_Views": portal.init("RestoreViews", "array", [],
            after=("Initialize_Restore_Pages",)),
        "Initialize_Restore_Lock": portal.init("RestoreLock", "integer", 0,
            after=("Initialize_Restore_Views",)),
        "Initialize_Canonical_Directory": portal.init("CanonicalDirectory", "string",
            "@body('Restore_Backup')?['directory']", after=("Initialize_Restore_Lock",)),
        "Canonicalize_Backup_Directory": foreach("@body('Restore_Backup')?['libraries']", {
            "Canonical_Directory_Link": compose(
                "@if(empty(items('Canonicalize_Backup_Directory')?['view']?['ServerRelativeUrl']),"
                "variables('CanonicalDirectory'),replace(variables('CanonicalDirectory'),"
                "concat('href=\"',replace(replace(coalesce(items('Canonicalize_Backup_Directory')?['view']?"
                "['ServerRelativeUrl'],''),'&','&amp;'),'\"','&quot;'),'\"'),"
                "concat('href=\"',replace(replace(replace(coalesce(items('Canonicalize_Backup_Directory')?"
                "['view']?['ServerRelativeUrl'],''),' ','%20'),'&','&amp;'),'\"','&quot;'),'\"')))"),
            "Keep_Canonical_Directory": {"type": "SetVariable",
                "runAfter": run_after("Canonical_Directory_Link"),
                "inputs": {"name": "CanonicalDirectory", "value": "@outputs('Canonical_Directory_Link')"}},
        }, after=("Initialize_Canonical_Directory",)),
        "Read_Restore_Locks": portal.get(portal.CONTROL,
            "/items?$select=Id,RunOwner&$filter=Title eq 'PortalRunLock'&$top=2",
            after=("Canonicalize_Backup_Directory",)),
        "Require_Restore_Lock_Owner": portal.check(
            "@and(less(length(body('Read_Restore_Locks')?['value']),2),"
            "or(empty(body('Read_Restore_Locks')?['value']),"
            "equals(first(body('Read_Restore_Locks')?['value'])?['RunOwner'],body('Restore_Backup')?['run'])))",
            "Restore_Lock_Owned_By_Another_Run", "Never remove a lock belonging to another run.",
            after=("Read_Restore_Locks",)),
        "Read_Restore_Web": flow.http("GET",
            "_api/web?$select=SiteLogoUrl,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled",
            after=("Require_Restore_Lock_Owner",)),
        "Read_Restore_Home": flow.http("GET", "_api/web/RootFolder?$select=WelcomePage",
            after=("Read_Restore_Web",)),
        "Require_Unedited_Restore_Chrome": portal.check(
            "@and(" + web_allowed + ",or(equals(body('Read_Restore_Home')?['WelcomePage'],"
            "body('Restore_Backup')?['home']?['WelcomePage']),"
            "equals(body('Read_Restore_Home')?['WelcomePage'],'SitePages/ERP-Overview.aspx')))",
            "Restore_Chrome_Edited", "Site settings changed since deployment; owner reconciliation required.",
            after=("Read_Restore_Home",)),
        "Validate_Restore_Page_Set": foreach(
            flow.page_specs(), {
                "Find_Backup_Page": query("@body('Restore_Backup')?['pages']",
                        "@equals(item()?['spec']?['name'],items('Validate_Restore_Page_Set')?['name'])"),
                "Require_One_Backup_Page": portal.check(
                        "@and(equals(length(body('Find_Backup_Page')),1),"
                        + "and(" + ",".join(
                            "equals(first(body('Find_Backup_Page'))?['spec']?['" + key +
                            "'],items('Validate_Restore_Page_Set')?['" + key + "'])"
                            for key in STABLE_PAGE_FIELDS
                        ) + "))",
                        "Restore_Page_Contract_Mismatch", "Backup must contain each canonical workspace exactly once.",
                        after=("Find_Backup_Page",)),
                "Require_Backup_Companion_Contract": portal.check(
                    "@or(not(" + COMPANION_BACKUP + "),"
                    "equals(first(body('Find_Backup_Page'))?['spec']?['companion'],"
                    "items('Validate_Restore_Page_Set')?['companion']))",
                    "Restore_Companion_Contract_Mismatch",
                    "This version's companion destinations must match the canonical page contract.",
                    after=("Require_One_Backup_Page",)),
                "Require_Backup_Companion_Binding": portal.check(
                    "@or(not(" + COMPANION_BACKUP + "),"
                    "if(empty(items('Validate_Restore_Page_Set')?['companion']),"
                    "empty(first(body('Find_Backup_Page'))?['companion']),"
                    "and(equals(first(body('Find_Backup_Page'))?['companion']?['list']?['Title'],"
                    "items('Validate_Restore_Page_Set')?['companion']?['list']),"
                    "equals(first(body('Find_Backup_Page'))?['companion']?['view']?['Title'],"
                    "items('Validate_Restore_Page_Set')?['companion']?['view']),"
                    + safe_guid("coalesce(first(body('Find_Backup_Page'))?['companion']?['list']?['Id'],'')") + ","
                    + safe_guid("coalesce(first(body('Find_Backup_Page'))?['companion']?['view']?['Id'],'')") + ","
                    "not(equals(first(body('Find_Backup_Page'))?['companion']?['list']?['Id'],"
                    "first(body('Find_Backup_Page'))?['list']?['Id'])),"
                    "startsWith(coalesce(first(body('Find_Backup_Page'))?['companion']?['list']?"
                    "['RootFolder']?['ServerRelativeUrl'],''),'" + portal.SITE_PATH + "/'))))",
                    "Restore_Companion_Binding_Invalid",
                    "Companion list/view identifiers and the ERP list root are required for this backup version.",
                    after=("Require_Backup_Companion_Contract",)),
                "Find_Backup_Companion_View": query("@body('Restore_Backup')?['libraries']",
                    "@and(equals(item()?['list']?['Title'],"
                    "items('Validate_Restore_Page_Set')?['companion']?['list']),"
                    "equals(item()?['view']?['Title'],items('Validate_Restore_Page_Set')?['companion']?['view']))",
                    after=("Require_Backup_Companion_Binding",)),
                "Require_Consistent_Companion_View": portal.check(
                    "@or(not(" + COMPANION_BACKUP + "),"
                    "empty(items('Validate_Restore_Page_Set')?['companion']),"
                    "and(equals(length(body('Find_Backup_Companion_View')),1),"
                    "equals(first(body('Find_Backup_Companion_View'))?['list']?['Id'],"
                    "first(body('Find_Backup_Page'))?['companion']?['list']?['Id']),"
                    "equals(first(body('Find_Backup_Companion_View'))?['view']?['Id'],"
                    "first(body('Find_Backup_Page'))?['companion']?['view']?['Id'])))",
                    "Restore_Companion_View_Mismatch",
                    "The companion IDs must match the independently captured list/view backup.",
                    after=("Find_Backup_Companion_View",)),
                }, after=("Require_Unedited_Restore_Chrome",)),
        "Preflight_Restore_Pages": foreach("@body('Restore_Backup')?['pages']", {
            "Read_Restore_Page": portal.get("Site Pages",
                "/items(@{items('Preflight_Restore_Pages')?['page']?['Id']})?"
                "$select=Id,FileLeafRef,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
                "File/Level,File/CheckOutType&$expand=File"),
            "Expected_Restore_Canvas": compose("@" + target, after=("Read_Restore_Page",)),
            "Restore_Legacy_Canvas": compose("@" + flow.legacy_canvas(saved), after=("Expected_Restore_Canvas",)),
            "Prepared_Restore_Legacy": compose(flow.legacy_prepared("outputs('Restore_Legacy_Canvas')"),
                                               after=("Restore_Legacy_Canvas",)),
            "Restore_Legacy_Tails": flow.legacy_attribute_tails("Prepared_Restore_Legacy", "Prepared_Restore_Legacy"),
            "Prepared_Original_Canvas": compose(flow.legacy_prepared(original + "?['CanvasContent1']"),
                                                after=("Restore_Legacy_Tails",)),
            "Original_Canvas_Tails": flow.legacy_attribute_tails("Prepared_Original_Canvas",
                                                                 "Prepared_Original_Canvas"),
            "Require_Restore_Page_Unedited": portal.check(
                "@and(" + allowed + ",not(empty(" + flow.etag("Read_Restore_Page") + ")),"
                "equals(body('Read_Restore_Page')?['Description']," + original + "?['Description']),"
                "or(startsWith(coalesce(" + original + "?['Description'],''),'" + portal.OWNER_MARKER + "'),"
                + flow.legacy_matches(original, saved + "?['spec']", flow.legacy_canvas(saved)) + ","
                + flow.resaved_legacy_matches(original, saved + "?['spec']", "outputs('Restore_Legacy_Canvas')",
                                              ("Prepared_Original_Canvas", "Original_Canvas_Tails"),
                                              ("Prepared_Restore_Legacy", "Restore_Legacy_Tails"),
                                              saved + "?['list']?['Id']", saved + "?['view']?['Id']") + "),"
                "equals(body('Read_Restore_Page')?['FileLeafRef']," + saved + "?['spec']?['name']),"
                "equals(body('Read_Restore_Page')?['File']?['CheckOutType'],2),"
                "or(equals(body('Read_Restore_Page')?['File']?['Level'],1),"
                "equals(body('Read_Restore_Page')?['File']?['Level'],2)),"
                "equals(" + original + "?['File']?['Level'],1))",
                "Restore_Page_Edited", "Page is not an original/planned presentation; later edits will not be overwritten.",
                after=("Read_Restore_Page",)),
            "Collect_Restore_Page": {"type": "AppendToArrayVariable",
                "runAfter": run_after("Require_Restore_Page_Unedited"), "inputs": {
                    "name": "RestorePages", "value": {"saved": "@" + saved,
                        "current": "@body('Read_Restore_Page')", "etag": "@" + flow.etag("Read_Restore_Page")}}},
        }, after=("Validate_Restore_Page_Set",)),
        "Read_Restore_Lists": flow.http("GET",
            "_api/web/lists?$select=Id,Title,Hidden,BaseTemplate,RootFolder/ServerRelativeUrl"
            "&$expand=RootFolder&$filter=Hidden eq false&$top=500", after=("Preflight_Restore_Pages",)),
        "Require_Complete_Restore_Lists": flow.no_paging("Read_Restore_Lists", after=("Read_Restore_Lists",)),
        "Preflight_Restore_Views": foreach("@body('Restore_Backup')?['libraries']", {
            "Require_Restore_View_Identifiers": portal.check(
                "@and(" + safe_guid("items('Preflight_Restore_Views')?['list']?['Id']") + ","
                + safe_guid("items('Preflight_Restore_Views')?['view']?['Id']") + ")",
                "Restore_Invalid_Identifiers", "Backup list and view identifiers must contain only GUID characters."),
            "Find_Restore_View_List": query("@body('Read_Restore_Lists')?['value']",
                "@and(equals(item()?['Id'],items('Preflight_Restore_Views')?['list']?['Id']),"
                "equals(item()?['Title'],items('Preflight_Restore_Views')?['list']?['Title']))",
                after=("Require_Restore_View_Identifiers",)),
            "Require_Restore_View_List": portal.check("@equals(length(body('Find_Restore_View_List')),1)",
                "Restore_List_Mismatch", "Backup view list must still exist in this site.",
                after=("Find_Restore_View_List",)),
            "Read_Restore_View": flow.http("GET",
                "_api/web/lists(guid'@{items('Preflight_Restore_Views')?['list']?['Id']}')/"
                "views(guid'@{items('Preflight_Restore_Views')?['view']?['Id']}')?$select=CustomFormatter",
                after=("Require_Restore_View_List",)),
            "Require_Restore_View_Unedited": portal.check(
                "@or(equals(body('Read_Restore_View')?['CustomFormatter'],"
                "items('Preflight_Restore_Views')?['view']?['CustomFormatter']),"
                "and(empty(items('Preflight_Restore_Views')?['view']?['CustomFormatter']),"
                "equals(body('Read_Restore_View')?['CustomFormatter'],body('Restore_Backup')?['formatter'])))",
                "Restore_View_Edited", "Later custom formatting must be reconciled, not overwritten.",
                after=("Read_Restore_View",)),
            "Collect_Restore_View": {"type": "AppendToArrayVariable",
                "runAfter": run_after("Require_Restore_View_Unedited"), "inputs": {
                    "name": "RestoreViews", "value": {"saved": "@items('Preflight_Restore_Views')",
                                                   "current": "@body('Read_Restore_View')"}}},
        }, after=("Require_Complete_Restore_Lists",)),
        "Read_Restore_Navigation": flow.http("GET",
            "_api/web/Navigation/QuickLaunch?$select=Id,Title,Url", after=("Preflight_Restore_Views",)),
        "Require_Complete_Restore_Navigation": flow.no_paging("Read_Restore_Navigation",
            after=("Read_Restore_Navigation",)),
        "Find_Restore_Menu": query("@body('Read_Restore_Navigation')?['value']",
            "@equals(item()?['Title'],'ERP Workspaces')", after=("Require_Complete_Restore_Navigation",)),
    }
    a["Validate_Restore_Menu"] = condition("@not(empty(body('Find_Restore_Menu')))", {
        "Read_Created_Menu_File": flow.read_json_file("outputs('Backup_Path')", "created-menu.json"),
        "Decode_Created_Menu_File": flow.parse_file("Read_Created_Menu_File", after=("Read_Created_Menu_File",)),
        "Require_Created_Menu_Identity": portal.check(
            "@and(equals(length(body('Find_Restore_Menu')),1),"
            "equals(first(body('Find_Restore_Menu'))?['Id'],outputs('Decode_Created_Menu_File')?['Id']),"
            + flow.same_url("first(body('Find_Restore_Menu'))?['Url']",
                            portal.lit(portal.SITE_PATH + "/SitePages/ERP-Overview.aspx")) + ")",
            "Restore_Menu_Identity_Mismatch", "Navigation identity is ambiguous; do not remove it.",
            after=("Decode_Created_Menu_File",)),
        "Read_Restore_Menu_Children": flow.http("GET",
            "_api/web/Navigation/GetNodeById(@{first(body('Find_Restore_Menu'))?['Id']})/Children?"
            "$select=Id,Title,Url,Children/Id&$expand=Children",
            after=("Require_Created_Menu_Identity",)),
        "Require_Complete_Restore_Children": flow.no_paging("Read_Restore_Menu_Children",
            after=("Read_Restore_Menu_Children",)),
        "Check_Restore_Menu_Children": foreach("@body('Read_Restore_Menu_Children')?['value']", {
            "Find_Planned_Restore_Child": query(flow.facelift.contract()["navigation"],
                "@and(equals(item()?['title']," + flow.nav_title("items('Check_Restore_Menu_Children')?['Title']") + "),"
                + flow.same_url("items('Check_Restore_Menu_Children')?['Url']",
                                "concat('" + portal.SITE_PATH + "/SitePages/',item()?['page'])") + ")"),
            "Require_Planned_Restore_Child": portal.check(
                "@and(equals(length(body('Find_Planned_Restore_Child')),1),"
                "empty(items('Check_Restore_Menu_Children')?['Children']))",
                "Restore_Menu_Has_Later_Additions", "Navigation has later edits; it will not be deleted.",
                after=("Find_Planned_Restore_Child",)),
        }, after=("Require_Complete_Restore_Children",)),
    }, after=("Find_Restore_Menu",))
    a["Read_Restore_Lock_Key"] = portal.get(portal.CONTROL,
        "/fields/getbyinternalnameortitle('Title')?$select=Indexed,EnforceUniqueValues,Required",
        after=("Validate_Restore_Menu",))
    a["Require_Restore_Lock_Key"] = portal.check(
        "@and(equals(body('Read_Restore_Lock_Key')?['Indexed'],true),"
        "equals(body('Read_Restore_Lock_Key')?['Required'],true),"
        "equals(body('Read_Restore_Lock_Key')?['EnforceUniqueValues'],true))",
        "Restore_Lock_Key_Changed", "Required unique indexed lock key is missing.",
        after=("Read_Restore_Lock_Key",))
    a["Claim_Restore_Lock"] = condition("@empty(body('Read_Restore_Locks')?['value'])", {
        "Acquire_Restore_Lock": portal.post(portal.CONTROL, "/items", {
            "Title": "PortalRunLock", "RunOwner": "@workflow()?['run']?['name']",
            "StartedAt": "@utcNow()", "PortalVersion": VERSION}),
        "Keep_New_Restore_Lock": {"type": "SetVariable", "runAfter": run_after("Acquire_Restore_Lock"),
            "inputs": {"name": "RestoreLock", "value": "@body('Acquire_Restore_Lock')?['Id']"}},
    }, {
        "Keep_Failed_Deployment_Lock": {"type": "SetVariable", "runAfter": {},
            "inputs": {"name": "RestoreLock", "value": "@first(body('Read_Restore_Locks')?['value'])?['Id']"}},
    }, after=("Require_Restore_Lock_Key",))
    a["Recheck_Restore_Lock"] = portal.get(portal.CONTROL,
        "/items?$select=Id,RunOwner&$filter=Title eq 'PortalRunLock'&$top=2", after=("Claim_Restore_Lock",))
    a["Require_Claimed_Restore_Lock"] = portal.check(
        "@and(equals(length(body('Recheck_Restore_Lock')?['value']),1),"
        "equals(first(body('Recheck_Restore_Lock')?['value'])?['Id'],variables('RestoreLock')),"
        "or(equals(first(body('Recheck_Restore_Lock')?['value'])?['RunOwner'],body('Restore_Backup')?['run']),"
        "equals(first(body('Recheck_Restore_Lock')?['value'])?['RunOwner'],workflow()?['run']?['name'])))",
        "Restore_Lock_Changed", "Lock changed during restore preflight; no restoration applied.",
        after=("Recheck_Restore_Lock",))
    a["Restore_Workspaces"] = foreach("@variables('RestorePages')", {
        "Read_Restore_Current_Page": portal.get("Site Pages",
            "/items(@{items('Restore_Workspaces')?['saved']?['page']?['Id']})?"
            "$select=Id,Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
            "File/Level,File/CheckOutType&$expand=File"),
        "Require_Restore_Current_ETag": portal.check(
            "@and(equals(" + flow.etag("Read_Restore_Current_Page") + ",items('Restore_Workspaces')?['etag']),"
            + flow.snapshot_equal("Read_Restore_Current_Page", "items('Restore_Workspaces')?['current']") + ")",
            "Restore_Page_Raced", "Page changed during restore preflight; no overwrite.",
            after=("Read_Restore_Current_Page",)),
        "Write_Restore_Page": portal.post("Site Pages",
            "/items(@{items('Restore_Workspaces')?['saved']?['page']?['Id']})",
            body={key: "@items('Restore_Workspaces')?['saved']?['page']?['" + key + "']" for key in expected},
            headers=dict(MERGE_HEADERS, **{"IF-MATCH": "@" + flow.etag("Read_Restore_Current_Page")}),
            after=("Require_Restore_Current_ETag",)),
        "Publish_Restored_Page": flow.http("POST",
            "_api/web/GetFileByServerRelativeUrl('" + portal.SITE_PATH +
            "/SitePages/@{items('Restore_Workspaces')?['saved']?['spec']?['name']}')/"
            "Publish(comment='Restore native ERP presentation')", after=("Write_Restore_Page",)),
        "Read_Restored_Page": portal.get("Site Pages",
            "/items(@{items('Restore_Workspaces')?['saved']?['page']?['Id']})?"
            "$select=Title,Description,CanvasContent1,LayoutWebpartsContent,PageLayoutType,"
            "File/Level,File/CheckOutType&$expand=File",
            after=("Publish_Restored_Page",)),
        "Verify_Restored_Page": portal.check(
            "@and(" + flow.snapshot_equal("Read_Restored_Page", "items('Restore_Workspaces')?['saved']?['page']", True)
            + ",equals(body('Read_Restored_Page')?['File']?['Level'],1),"
            "equals(body('Read_Restored_Page')?['File']?['CheckOutType'],2))",
            "Restore_Page_Readback_Failed", "Restored page fields were not retained.",
            after=("Read_Restored_Page",)),
    }, after=("Require_Claimed_Restore_Lock",))
    page_actions = a["Restore_Workspaces"]["actions"]
    changed_page = {name: page_actions.pop(name) for name in (
        "Write_Restore_Page", "Publish_Restored_Page", "Read_Restored_Page", "Verify_Restored_Page")}
    changed_page["Write_Restore_Page"]["runAfter"] = {}
    page_actions["Restore_Changed_Page"] = condition(
        "@not(and(" + flow.snapshot_equal("Read_Restore_Current_Page",
                                          "items('Restore_Workspaces')?['saved']?['page']", True) +
        ",equals(body('Read_Restore_Current_Page')?['File']?['Level'],1)))",
        changed_page, {"Report_Unchanged_Restore_Page": compose("Already at original published presentation.")},
        after=("Require_Restore_Current_ETag",))
    a["Restore_View_Formats"] = foreach("@variables('RestoreViews')", {
        "Read_Restore_Current_View": flow.http("GET",
            "_api/web/lists(guid'@{items('Restore_View_Formats')?['saved']?['list']?['Id']}')/"
            "views(guid'@{items('Restore_View_Formats')?['saved']?['view']?['Id']}')?$select=CustomFormatter"),
        "Require_Restore_Current_View": portal.check(
            "@equals(body('Read_Restore_Current_View')?['CustomFormatter'],"
            "items('Restore_View_Formats')?['current']?['CustomFormatter'])",
            "Restore_View_Raced", "View changed during restore; no overwrite.",
            after=("Read_Restore_Current_View",)),
        "Write_Restore_View": flow.http("POST",
            "_api/web/lists(guid'@{items('Restore_View_Formats')?['saved']?['list']?['Id']}')/"
            "views(guid'@{items('Restore_View_Formats')?['saved']?['view']?['Id']}')",
            body={"CustomFormatter": "@items('Restore_View_Formats')?['saved']?['view']?['CustomFormatter']"},
            headers=MERGE_HEADERS, after=("Require_Restore_Current_View",)),
        "Read_Restored_View": flow.http("GET",
            "_api/web/lists(guid'@{items('Restore_View_Formats')?['saved']?['list']?['Id']}')/"
            "views(guid'@{items('Restore_View_Formats')?['saved']?['view']?['Id']}')?$select=CustomFormatter",
            after=("Write_Restore_View",)),
        "Verify_Restored_View": portal.check(
            "@equals(body('Read_Restored_View')?['CustomFormatter'],"
            "items('Restore_View_Formats')?['saved']?['view']?['CustomFormatter'])",
            "Restore_View_Readback_Failed", "Restored view formatting was not retained.",
            after=("Read_Restored_View",)),
    }, after=("Restore_Workspaces",))
    view_actions = a["Restore_View_Formats"]["actions"]
    changed_view = {name: view_actions.pop(name) for name in (
        "Write_Restore_View", "Read_Restored_View", "Verify_Restored_View")}
    changed_view["Write_Restore_View"]["runAfter"] = {}
    view_actions["Restore_Changed_View"] = condition(
        "@not(equals(body('Read_Restore_Current_View')?['CustomFormatter'],"
        "items('Restore_View_Formats')?['saved']?['view']?['CustomFormatter']))",
        changed_view, {"Report_Unchanged_Restore_View": compose("Already at original view formatting.")},
        after=("Require_Restore_Current_View",))
    a["Recheck_Restore_Web"] = flow.http("GET",
        "_api/web?$select=SiteLogoUrl,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled",
        after=("Restore_View_Formats",))
    a["Require_Restore_Web_Unchanged"] = portal.check(
        "@and(" + flow.fields_equal("body('Recheck_Restore_Web')", "body('Read_Restore_Web')", web_keys) + ")",
        "Restore_Web_Raced", "Site header changed during restoration; owner reconciliation required.",
        after=("Recheck_Restore_Web",))
    a["Write_Restore_Web"] = flow.http("POST", "_api/web",
        body={key: "@body('Restore_Backup')?['web']?['" + key + "']" for key in web_keys},
        headers=MERGE_HEADERS, after=("Require_Restore_Web_Unchanged",))
    a["Remove_Created_Menu"] = condition("@not(empty(body('Find_Restore_Menu')))", {
        "Read_Menu_Before_Removal": flow.http("GET",
            "_api/web/Navigation/GetNodeById(@{first(body('Find_Restore_Menu'))?['Id']})?"
            "$select=Id,Title,Url"),
        "Read_Children_Before_Removal": flow.http("GET",
            "_api/web/Navigation/GetNodeById(@{first(body('Find_Restore_Menu'))?['Id']})/Children?"
            "$select=Id,Title,Url,Children/Id&$expand=Children", after=("Read_Menu_Before_Removal",)),
        "Require_Menu_Unchanged_Before_Removal": portal.check(
            "@and(equals(body('Read_Menu_Before_Removal')?['Id'],first(body('Find_Restore_Menu'))?['Id']),"
            "equals(body('Read_Menu_Before_Removal')?['Title'],first(body('Find_Restore_Menu'))?['Title']),"
            "equals(body('Read_Menu_Before_Removal')?['Url'],first(body('Find_Restore_Menu'))?['Url']),"
            "equals(body('Read_Children_Before_Removal'),body('Read_Restore_Menu_Children')))",
            "Restore_Menu_Raced", "Navigation changed during restoration; it will not be removed.",
            after=("Read_Children_Before_Removal",)),
        "Delete_Restore_Menu": flow.http("POST",
            "_api/web/Navigation/GetNodeById(@{first(body('Find_Restore_Menu'))?['Id']})",
            headers={"Accept": "application/json;odata=nometadata", "X-HTTP-Method": "DELETE", "IF-MATCH": "*"},
            after=("Require_Menu_Unchanged_Before_Removal",)),
    }, after=("Write_Restore_Web",))
    a["Recheck_Restore_Home"] = flow.http("GET", "_api/web/RootFolder?$select=WelcomePage",
        after=("Remove_Created_Menu",))
    a["Require_Restore_Home_Unchanged"] = portal.check(
        "@equals(body('Recheck_Restore_Home')?['WelcomePage'],body('Read_Restore_Home')?['WelcomePage'])",
        "Restore_Home_Raced", "Homepage changed during restoration; no overwrite.",
        after=("Recheck_Restore_Home",))
    a["Write_Restore_Home"] = flow.http("POST", "_api/web/RootFolder",
        body={"WelcomePage": "@body('Restore_Backup')?['home']?['WelcomePage']"},
        headers=MERGE_HEADERS, after=("Require_Restore_Home_Unchanged",))
    a["Read_Restored_Home"] = flow.http("GET", "_api/web/RootFolder?$select=WelcomePage",
        after=("Write_Restore_Home",))
    a["Read_Restored_Web"] = flow.http("GET",
        "_api/web?$select=SiteLogoUrl,HeaderLayout,HeaderEmphasis,HorizontalQuickLaunch,QuickLaunchEnabled",
        after=("Read_Restored_Home",))
    a["Verify_Restored_Chrome"] = portal.check(
        "@and(equals(body('Read_Restored_Home')?['WelcomePage'],body('Restore_Backup')?['home']?['WelcomePage'])," +
        ",".join(f"equals(body('Read_Restored_Web')?['{k}'],body('Restore_Backup')?['web']?['{k}'])"
                 for k in web_keys) + ")",
        "Restore_Chrome_Readback_Failed", "Restored homepage/header not retained.",
        after=("Read_Restored_Web",))
    flow.journal(a, "Save_Restore_Complete", "restore-complete-@{workflow()?['run']?['name']}.json", {
        "status": "RESTORED", "run": "@workflow()?['run']?['name']", "occurred": "@utcNow()",
    }, after=("Verify_Restored_Chrome",))
    a["Read_Final_Restore_Lock"] = portal.get(portal.CONTROL,
        "/items?$select=Id,RunOwner&$filter=Title eq 'PortalRunLock'&$top=2", after=("Save_Restore_Complete",))
    a["Require_Final_Restore_Lock"] = portal.check(
        "@and(equals(length(body('Read_Final_Restore_Lock')?['value']),1),"
        "equals(first(body('Read_Final_Restore_Lock')?['value'])?['Id'],variables('RestoreLock')),"
        "equals(first(body('Read_Final_Restore_Lock')?['value'])?['RunOwner'],"
        "first(body('Recheck_Restore_Lock')?['value'])?['RunOwner']))",
        "Restore_Release_Lock_Changed", "Restored presentation, but lock ownership changed; inspect before releasing.",
        after=("Read_Final_Restore_Lock",))
    a["Release_Restore_Lock"] = portal.post(portal.CONTROL,
        "/items(@{variables('RestoreLock')})/recycle()", after=("Require_Final_Restore_Lock",))
    mutation_names = list(a)[list(a).index("Claim_Restore_Lock"):]
    mutations = {name: a.pop(name) for name in mutation_names}
    mutations["Claim_Restore_Lock"]["runAfter"] = {}
    a["Restore_Presentation"] = {"type": "Scope", "actions": mutations,
        "runAfter": run_after("Require_Restore_Lock_Key")}
    a["Read_Failed_Restore_Home"] = flow.http("GET", "_api/web/RootFolder?$select=WelcomePage")
    a["Read_Failed_Restore_Home"]["runAfter"] = {"Restore_Presentation": ["Failed", "TimedOut"]}
    a["Restore_Failure_Details"] = compose({
        "status": "RESTORE_FAILED_OR_PARTIAL", "backup": "@outputs('Backup_Path')",
        "restoreRun": "@workflow()?['run']?['name']",
        "actualHomepage": "@body('Read_Failed_Restore_Home')?['WelcomePage']",
        "instruction": "Inspect the first failed action. Retain the backup. Do not blindly release a lock or rerun. "
                       "If this restore acquired a new lock, its RunOwner is this restore run, not the deployment run.",
    }, after=("Read_Failed_Restore_Home",))
    a["Save_Restore_Failure"] = flow.backup("restore-failed-@{workflow()?['run']?['name']}.json",
        "@string(outputs('Restore_Failure_Details'))", after=("Restore_Failure_Details",))
    a["Fail_Restore_Explicitly"] = {"type": "Terminate",
        "runAfter": {"Save_Restore_Failure": ["Succeeded", "Failed", "TimedOut"]},
        "inputs": {"runStatus": "Failed", "runError": {
            "code": "RESTORE_PARTIAL_OR_FAILED", "message": "@string(outputs('Restore_Failure_Details'))"}}}
    hardening.harden(flow.finalize(a), description_in_merge=False)
    a["Preflight_Restore_Pages"]["actions"]["Restore_Page_Checks"]["runAfter"] = run_after(
        "Original_Canvas_Tails")
    contract = portal.manual(a)
    contract["triggers"]["manual"]["inputs"]["schema"] = {"type": "object", "properties": {
        "text": {"type": "string", "title": "Backup folder server-relative path"},
        "boolean": {"type": "boolean", "title": "I confirmed all portal/facelift runs are inactive", "default": False},
    }, "required": ["text", "boolean"]}
    return contract


def main():
    starter = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
    flow.package(starter, ROOT / "packages/releases" / f"ERP_Site_Facelift_Restore_v{VERSION}.zip", NAME, definition())


if __name__ == "__main__":
    main()
