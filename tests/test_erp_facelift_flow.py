"""Exercise connector-based site migration without Microsoft 365 credentials."""

import copy
import base64
from html import unescape
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import jsonschema

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import build_erp_facelift_flow as flow
import build_erp_facelift_restore as restore
import build_erp_portal as portal
from test_erp_portal import PortalSimulator, deployed, walk
from flow4_simulator import ActionFailed, Expression, wdl_substring


def sharepoint_published_canvas(canvas):
    # SharePoint ends every inline style value with ";" on publish (portal colours seen live
    # 2026-10-20; the Overview hero image 2026-11-02, ERR-0056) and entity-encodes ":", "{" and "}".
    return re.sub(r'style="([^"]*[^;"])"', r'style="\1;"', canvas).replace(
        ":", "&#58;").replace("{", "&#123;").replace("}", "&#125;")


def environment():
    data = deployed()
    data["calls"] = []
    data["site_id"] = portal.gid("facelift-site")
    data["web"] = {"Id": portal.gid("facelift-web"), "Url": portal.ERP_SITE, "Title": "Houston Operations ERP",
        "SiteLogoUrl": "old-logo", "HeaderLayout": 1, "HeaderEmphasis": 0,
        "HorizontalQuickLaunch": False, "QuickLaunchEnabled": True}
    data["backup_files"] = {}
    data["backup_private"] = False
    data["logo_exists"] = True
    data["folders"] = set()
    data["child_links"] = []
    for title, meta in data["meta"].items():
        meta.update(Hidden=False, BaseTemplate=100, EnableModeration=False, ForceCheckout=False)
        meta["Title"] = title
        views = data["views"].setdefault(title, [])
        for view in views:
            view.setdefault("CustomFormatter", "")
            view.setdefault("DefaultView", False)
        views.append({"Id": portal.gid(title + "ordinary-default"), "Title": "All Items",
                      "CustomFormatter": "", "DefaultView": True, "ViewQuery": "",
                      "RowLimit": 30, "Paged": True, "Scope": 0})
    for row in data["lists"]["Site Pages"]:
        row.update(File={"Level": 1, "CheckOutType": 2}, PageLayoutType="Article", **{"odata.etag": '"1"'})
    for index, title in enumerate(("Documents", "ERP Staging", "SiteAssets", "Hidden Library")):
        data["lists"][title] = []
        data["meta"][title] = {"Id": portal.gid(title), "Title": title,
            "Hidden": title == "Hidden Library", "BaseTemplate": 101,
            "RootFolder": {"ServerRelativeUrl": portal.SITE_PATH + "/" + title}}
        data["views"][title] = [{"Id": portal.gid(title + "default"), "Title": "All Documents",
            "CustomFormatter": "", "ViewQuery": "<OrderBy><FieldRef Name='Modified'/></OrderBy>",
            "ViewFields": ["DocIcon", "LinkFilename", "Modified"], "RowLimit": 30, "Paged": True,
            "Scope": 0, "DefaultView": True,
            "ServerRelativeUrl": portal.SITE_PATH + "/" + title + "/Forms/AllItems.aspx"}]
    return data


class FaceliftSimulator(PortalSimulator):
    STRICT_PROPERTIES = True

    def run_group(self, actions):
        pending, status = dict(actions), {}
        while pending:
            ready = [name for name, action in pending.items()
                     if all(dependency in status for dependency in action.get("runAfter", {}))]
            if not ready:
                raise RuntimeError(f"Unresolvable runAfter: {sorted(pending)}")
            for name in ready:
                action = pending.pop(name)
                allowed = all(status[dependency] in states
                              for dependency, states in action.get("runAfter", {}).items())
                status[name] = self.run_action(name, action) if allowed else "Skipped"
        # A successful failure-handler completes its branch; retain failed actions in the
        # diagnostic history, but do not fail a scope solely for a handled exception.
        unhandled = [name for name, outcome in status.items() if outcome in ("Failed", "TimedOut") and not any(
            status[successor] == "Succeeded" and outcome in action.get("runAfter", {}).get(name, [])
            for successor, action in actions.items())]
        return "Failed" if unhandled else "Succeeded"

    def call(self, name, values):
        if name == "triggerBody":
            return self.payload
        if name in ("contains", "first", "last") and values and values[0] is None:
            raise ActionFailed(f"{name}() expects an array, string or object; the provided value is null")
        if name == "substring":
            return wdl_substring(*values)
        if name == "indexOf":
            return values[0].lower().find(values[1].lower())
        return super().call(name, values)

    def condition_value(self, expression):
        if not isinstance(expression, dict):
            return self.evaluate(expression)
        key, values = next(iter(expression.items()))
        if key == "and":
            return all(self.condition_value(v) for v in values)
        if key == "or":
            return any(self.condition_value(v) for v in values)
        if key == "equals":
            return self.evaluate(values[0]) == self.evaluate(values[1])
        raise AssertionError("Unsupported condition operator " + key)

    def run_if(self, name, action):
        branch = action["actions"] if self.condition_value(action["expression"]) else action["else"]["actions"]
        return self.run_group(branch)

    def run_action(self, name, action):
        if self.store.get("timeout_action") == name:
            self.results[name] = {"outputs": None, "body": None, "status": "TimedOut"}
            self.failed.append(name + ": injected timeout")
            return "TimedOut"
        if action["type"] == "ParseJson":
            try:
                jsonschema.validate(self.evaluate(action["inputs"]["content"]), action["inputs"]["schema"])
            except jsonschema.ValidationError as error:
                self.failed.append(name + ": " + error.message)
                self.results[name] = {"outputs": None, "body": None, "status": "Failed"}
                return "Failed"
        outcome = super().run_action(name, action)
        if action["type"] == "OpenApiConnection" and outcome == "Succeeded":
            result = self.results[name]
            result["outputs"] = {"statusCode": 200, "headers": self.response_headers, "body": result["body"]}
            if self.store.get("ambiguous_action") == name:
                self.results[name] = {"outputs": None, "body": None, "status": "Failed"}
                self.failed.append(name + ": response lost after write")
                return "Failed"
        return outcome

    def connector(self, name, inputs):
        self.response_headers = {}
        params = self.evaluate(inputs["parameters"])
        method, url = params["parameters/method"], params["parameters/uri"]
        body = params.get("parameters/body")
        state = self.store
        if state.get("edit_home_action") == name:
            state["welcome"] = "SitePages/OwnerSelected.aspx"
        if state.get("edit_view_action") == name:
            state["views"]["Documents"][0]["CustomFormatter"] = "later owner formatter"
        if state.get("edit_navigation_action") == name:
            state["navigation"].append({"Id": 987, "Title": "ERP Workspaces", "Url": "/owner-menu"})
        if state.get("edit_action") == name:
            row = state["lists"]["Site Pages"][1]
            row[state.get("edit_field", "Title")] = "human edit"
            row["odata.etag"] = '"99"'
        if state.get("fail_action") == name or name in state.get("fail_actions", ()):
            state["calls"].append((method, url, copy.deepcopy(body)))
            raise ActionFailed("Injected connector failure")
        if name == "Read_Current_Workspace" and state.get("concurrent_edit"):
            row = state["lists"]["Site Pages"][1]
            row["CanvasContent1"] = "new human edit"
            row["odata.etag"] = '"99"'
        if method == "POST" and url.endswith("/ValidateUpdateListItem"):
            identity = int(re.search(r"items\((\d+)\)", url)[1])
            row = next(r for r in state["lists"]["Site Pages"] if r["Id"] == identity)
            state["calls"].append((method, url, copy.deepcopy(body)))
            if not body.get("bNewDocumentUpdate"):
                raise AssertionError("Description sync must be a no-version system update")
            if state.get("description_field_error"):
                return {"value": [dict(value, HasException=True, ErrorMessage="Field update refused")
                                  for value in body["formValues"]]}
            if not state.get("description_update_ignored"):
                for value in body["formValues"]:
                    row[value["FieldName"]] = value["FieldValue"]
            if state.get("description_update_drafts"):
                row["File"]["Level"] = 2
            if state.get("description_update_checkout"):
                row["File"]["CheckOutType"] = 0
            if state.get("description_update_corrupts"):
                row["CanvasContent1"] = "unexpected content after metadata repair"
            head, _, count = row["odata.etag"].strip('"').rpartition(",")
            row["odata.etag"] = '"' + (head + "," if head else "") + str(int(count) + 1) + '"'
            values = [dict(value, HasException=False, ErrorMessage=None) for value in body["formValues"]]
            if state.get("description_response_verbose"):
                return {"d": {"ValidateUpdateListItem": {"results": values}}}
            if state.get("description_response_missing"):
                return {}
            return {"value": values}
        if method == "POST" and "getbytitle('Site Pages')/items(" in url:
            identity = int(re.search(r"items\((\d+)\)", url)[1])
            row = next(r for r in state["lists"]["Site Pages"] if r["Id"] == identity)
            if params["parameters/headers"]["IF-MATCH"] != row["odata.etag"]:
                raise ActionFailed("412 etag mismatch")
            if state.get("race_after_read"):
                row["Title"] = "racing human edit"
                row["odata.etag"] = '"99"'
                raise ActionFailed("412 etag mismatch")
        handled = True
        result = {}
        if url.startswith("_api/web/RootFolder"):
            if method == "POST":
                state["welcome"] = body["WelcomePage"]
            else:
                result = {"WelcomePage": state["welcome"]}
        elif url == "_api/web" or url.startswith("_api/web?$select="):
            if method == "POST":
                state["web"].update(body)
                # Tenant readback variants: lowercased path or a group-site image URL.
                if state.get("logo_readback") == "lower" and "SiteLogoUrl" in body:
                    state["web"]["SiteLogoUrl"] = flow.SITE_ORIGIN.lower() + body["SiteLogoUrl"].lower()
                elif state.get("logo_readback") == "group" and "SiteLogoUrl" in body:
                    state["web"]["SiteLogoUrl"] = ("/sites/houstonoperationserp/_api/groupservice/"
                                                   "getgroupimage?id='1b657069'&hash=1")
            else:
                result = copy.deepcopy(state["web"])
        elif url == "_api/site?$select=Id":
            result = {"Id": state["site_id"]}
        elif url == "_api/thememanager/ApplyTheme":
            state["theme"] = json.loads(body["themeJson"])
        elif method == "GET" and "getbytitle('Site Pages')/items(" in url:
            identity = int(re.search(r"items\((\d+)\)", url)[1])
            result = copy.deepcopy(next(r for r in state["lists"]["Site Pages"] if r["Id"] == identity))
            tag = result.pop("odata.etag")
            if not state.get("missing_etag"):
                if state.get("body_etag"):
                    result["@odata.etag"] = tag
                else:
                    self.response_headers = {state.get("etag_header", "ETag"): tag}
        elif name == "Read_Logo_Asset":
            if not state["logo_exists"]:
                raise ActionFailed("404 logo")
            result = {"Exists": True}
        elif url.startswith("_api/web/lists?$select=Id,Title,Hidden"):
            result = {"value": [copy.deepcopy(v) for v in state["meta"].values() if not v["Hidden"]]}
            if state.get("paged_lists"):
                result["odata.nextLink"] = "next-page"
        elif url.startswith("_api/web/folders/add("):
            path = re.search(r"add\('([^']+)'\)", url)[1]
            if path in state["folders"]:
                raise ActionFailed("Folder exists")
            state["folders"].add(path)
        elif url.startswith("_api/web/GetFolderByServerRelativeUrl("):
            path = re.search(r"Url\('([^']+)'\)", url)[1]
            if path not in state["folders"]:
                raise ActionFailed("404 folder")
            if "breakroleinheritance" in url:
                state["backup_private"] = True
            elif "HasUniqueRoleAssignments" in url:
                result = {"HasUniqueRoleAssignments": state["backup_private"]}
            elif "/Files/add(" in url:
                filename = re.search(r"add\(url='([^']+)'", url)[1]
                if not state["backup_private"]:
                    raise AssertionError("Public backup")
                if not isinstance(body, str):
                    raise AssertionError("File upload body must be serialized content")
                if path + "/" + filename in state["backup_files"]:
                    raise ActionFailed("Duplicate backup")
                state["backup_files"][path + "/" + filename] = body
            elif "/Files/getbyurl(" in url:
                filename = re.search(r"getbyurl\('([^']+)'\)", url)[1]
                if path + "/" + filename not in state["backup_files"]:
                    raise ActionFailed("404 backup file")
                result = state["backup_files"][path + "/" + filename]
                if state.get("corrupt_backup"):
                    result = "{}"
                elif state.get("backup_response") == "json":
                    result = json.loads(result) if isinstance(result, str) else result
                elif state.get("backup_response") == "binary":
                    text = result if isinstance(result, str) else json.dumps(result)
                    result = {"$content-type": "application/octet-stream",
                              "$content": base64.b64encode(text.encode()).decode()}
            else:
                raise AssertionError("Unexpected backup request")
        elif url.startswith("_api/web/lists(guid'"):
            identity = re.search(r"lists\(guid'([^']+)'\)", url)[1]
            title = next(k for k, v in state["meta"].items() if v["Id"] == identity)
            views = state["views"][title]
            if "/DefaultView" in url:
                result = copy.deepcopy(next(v for v in views if v["DefaultView"]))
            else:
                view_id = re.search(r"views\(guid'([^']+)'\)", url)[1]
                view = next(v for v in views if v["Id"] == view_id)
                if method == "POST":
                    update = dict(body)
                    if state.get("formatter_encodes_html") and isinstance(update.get("CustomFormatter"), str):
                        # Tenant inventory 2026-10-28: the Portal Dashboard formatter was stored with
                        # ">" as "&gt;"; quotes, "%" and "==" were kept.
                        update["CustomFormatter"] = update["CustomFormatter"].replace("&", "&amp;").replace(
                            "<", "&lt;").replace(">", "&gt;")
                    view.update(update)
                else:
                    result = copy.deepcopy(view)
        elif "/Navigation/GetNodeById(" in url:
            if params.get("parameters/headers", {}).get("X-HTTP-Method") == "DELETE":
                identity = int(re.search(r"GetNodeById\((\d+)\)", url)[1])
                state["navigation"] = [n for n in state["navigation"] if n["Id"] != identity]
                state["child_links"] = []
            elif method == "POST":
                link = dict(body, Id=len(state["child_links"]) + 100)
                if state.get("nav_readback_lower"):
                    link["Url"] = link["Url"].lower().replace(" ", "%20")
                if state.get("nav_title_encodes_html"):
                    # Precaution, not observed live: titles read back with "&" as "&amp;".
                    link["Title"] = link["Title"].replace("&", "&amp;")
                state["child_links"].append(link)
            elif "/Children" in url:
                result = {"value": copy.deepcopy(state["child_links"])}
                if state.get("bad_nav_url"):
                    result["value"][0]["Url"] = "/wrong"
            else:
                identity = int(re.search(r"GetNodeById\((\d+)\)", url)[1])
                result = copy.deepcopy(next(n for n in state["navigation"] if n["Id"] == identity))
        elif url.startswith("_api/web/Navigation/QuickLaunch") and method == "POST":
            result = dict(body, Id=max([n["Id"] for n in state["navigation"]] or [0]) + 1)
            state["navigation"].append(copy.deepcopy(result))
        else:
            handled = False
        if handled:
            state["calls"].append((method, url, copy.deepcopy(body)))
            if method == "GET" and isinstance(result, dict) and "$select=" in url:
                selected = re.search(r"\$select=([^&]+)", url)[1].split(",")
                keys = {s.split("/")[0] for s in selected}
                def project(row):
                    # SharePoint's nometadata responses omit selected fields whose value is null.
                    return {k: v for k, v in row.items()
                            if (k in keys or k in ("odata.nextLink", "@odata.nextLink", "@odata.etag"))
                            and not (state.get("omit_nulls") and v is None)}
                if "value" in result:
                    result["value"] = [project(r) for r in result["value"]]
                else:
                    result = project(result)
            if state.get("response_metadata") and method == "GET" and (
                url.startswith("_api/web?$select=") or url.startswith("_api/web/RootFolder")
            ):
                result["@odata.context"] = "response-context-" + name
            return result
        result = super().connector(name, inputs)
        if method == "POST" and "/Publish(" in url:
            leaf = re.search(r"ServerRelativeUrl\('[^']+/([^/']+)'\)", url)[1]
            page = next(r for r in state["lists"]["Site Pages"] if r["FileLeafRef"] == leaf)
            page["File"]["Level"] = 2 if state.get("publish_stays_draft") else 1
            if state.get("publish_encodes_links"):
                page["CanvasContent1"] = re.sub(
                    r'href="([^"]*)"', lambda match: 'href="' + match[1].replace(" ", "%20") + '"',
                    page["CanvasContent1"])
            if state.get("publish_encodes_urls"):
                # SharePoint also %20-encodes site URLs stored inside web-part JSON.
                page["CanvasContent1"] = re.sub(
                    r"/sites/[^\"&<]*", lambda match: match[0].replace(" ", "%20"), page["CanvasContent1"])
            if state.get("publish_reserializes") and 'data-sp-rte=""' not in page["CanvasContent1"]:
                page["CanvasContent1"] = page["CanvasContent1"].replace("<div", '<div data-sp-rte=""', 1)
            if state.get("publish_bumps_etag"):
                row_etag = page["odata.etag"].strip('"')
                head, _, count = row_etag.rpartition(",")
                page["odata.etag"] = '"' + (head + "," if head else "") + str(int(count) + 1) + '"'
            if state.get("publish_normalizes"):
                page["CanvasContent1"] = sharepoint_published_canvas(page["CanvasContent1"])
            if state.get("publish_respells_apostrophes"):
                # No live readback has an apostrophe yet (ERR-0056), so tests choose the stored spelling.
                page["CanvasContent1"] = page["CanvasContent1"].replace("'", state["publish_respells_apostrophes"])
            if state.get("publish_corrupts"):
                page[state["publish_corrupts"]] = "unexpected published content"
            if page.pop("_description_stale", False):
                # SharePoint re-derives a set Description from page text when the canvas changed
                # without one, as a separate system update.
                page["Description"] = "Derived from page text"
                head, _, count = page["odata.etag"].strip('"').rpartition(",")
                page["odata.etag"] = '"' + (head + "," if head else "") + str(int(count) + 1) + '"'
            if "_page_description" in page:
                # Live tenant: publish re-syncs Description from the stored page description,
                # discarding a Description sent in the list-item MERGE.
                page["Description"] = page.pop("_page_description")
        if method == "POST" and "getbytitle('Site Pages')/items(" in url:
            if (state.get("publish_resyncs_description") and row.get("Description") and isinstance(body, dict)
                    and "CanvasContent1" in body and "_page_description" not in row):
                row["_page_description"] = state["publish_resyncs_description"]
            if isinstance(body, dict) and "Description" in body:
                row.pop("_description_stale", None)
            elif (state.get("publish_regenerates_description") and isinstance(body, dict)
                    and "CanvasContent1" in body and row.get("Description")):
                row["_description_stale"] = True
            head, _, count = row["odata.etag"].strip('"').rpartition(",")
            row["odata.etag"] = '"' + (head + "," if head else "") + str(int(count) + 1) + '"'
        return result


def run(data, name="facelift1", payload=None, restoring=False):
    sim = FaceliftSimulator(restore.definition() if restoring else flow.definition(), data)
    sim.run_name = name
    sim.payload = payload if payload is not None else {"boolean": False}
    return sim.run()


class ConnectorFaceliftTests(unittest.TestCase):
    def test_every_list_part_binds_its_own_list_view_and_root(self):
        data = environment()
        self.assertFalse(run(data).failed)
        expected_views = {p["name"]: {p["list"]: p["view"]} for p in flow.page_specs()}
        companions = {
            "ERP-Procurement.aspx": ("ERP Import Exceptions", "ERP Portal - Exceptions"),
            "ERP-Receiving.aspx": ("ERP Receipts", "ERP Portal - Workspace"),
            "ERP-Requisitions.aspx": ("ERP Material Demand Lines", "ERP Portal - Demand"),
            "ERP-Documents.aspx": ("ERP Document Register", "ERP Portal - Workspace"),
        }
        for name, (title, view) in companions.items():
            expected_views[name][title] = view
        for page in data["lists"]["Site Pages"]:
            if page["FileLeafRef"] not in expected_views:
                continue
            parts = [json.loads(unescape(raw)) for raw in
                     re.findall(r'data-sp-webpartdata="([^"]+)"', page["CanvasContent1"])]
            for part in (part for part in parts if part["id"] == portal.LIST_WEBPART):
                title = part["serverProcessedContent"]["searchablePlainTexts"]["listTitle"]
                with self.subTest(page=page["FileLeafRef"], list=title):
                    view = next(v for v in data["views"][title]
                                if v["Title"] == expected_views[page["FileLeafRef"]][title])
                    self.assertEqual(part["properties"]["selectedListId"], data["meta"][title]["Id"])
                    self.assertEqual(part["properties"]["selectedViewId"], view["Id"])
                    self.assertEqual(part["properties"]["selectedListUrl"],
                                     data["meta"][title]["RootFolder"]["ServerRelativeUrl"])
        saved = next(json.loads(v) for k, v in data["backup_files"].items()
                     if k.endswith("presentation-before.json"))
        self.assertEqual(sum(bool(page["companion"]) for page in saved["pages"]), 4)

    def test_invalid_companion_preflight_makes_no_writes(self):
        for mode in ("read-failure", "missing-view", "duplicate-view", "foreign-root"):
            with self.subTest(mode=mode):
                data = environment()
                if mode == "read-failure":
                    data["fail_action"] = "Read_Companion_List"
                elif mode == "foreign-root":
                    data["meta"]["ERP Import Exceptions"]["RootFolder"]["ServerRelativeUrl"] = "/sites/other/List"
                else:
                    views = data["views"]["ERP Import Exceptions"]
                    target = next(v for v in views if v["Title"] == "ERP Portal - Exceptions")
                    if mode == "missing-view":
                        views.remove(target)
                    else:
                        views.append(dict(target, Id=portal.gid("duplicate-companion-view")))
                self.assertTrue(run(data).failed)
                self.assertFalse([call for call in data["calls"] if call[0] != "GET"])
                self.assertFalse(data["backup_files"])

    def test_invalid_current_companion_backup_stops_restore_before_writes(self):
        initial = environment()
        self.assertFalse(run(initial).failed)
        path = next(k for k in initial["backup_files"] if k.endswith("presentation-before.json"))
        self.assertEqual(restore.COMPANION_VERSIONS, ("1.1.8", "1.1.9", flow.VERSION))
        for version in restore.COMPANION_VERSIONS:
            for mode in ("valid", "missing", "wrong-list", "invalid-id", "wrong-view", "wrong-spec"):
                with self.subTest(version=version, mode=mode):
                    data = copy.deepcopy(initial)
                    backup = json.loads(data["backup_files"][path])
                    backup["version"] = version
                    saved = next(p for p in backup["pages"] if p["spec"]["name"] == "ERP-Procurement.aspx")
                    if mode == "missing":
                        saved.pop("companion")
                    elif mode == "wrong-list":
                        saved["companion"]["list"]["Title"] = "ERP PO Lines"
                    elif mode == "invalid-id":
                        saved["companion"]["view"]["Id"] = "not-a-guid"
                    elif mode == "wrong-view":
                        saved["companion"]["view"]["Id"] = saved["view"]["Id"]
                    elif mode == "wrong-spec":
                        saved["spec"]["companion"]["list"] = "ERP PO Lines"
                    data["backup_files"][path] = json.dumps(backup)
                    data["calls"] = []
                    sim = run(data, "restore1", {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1",
                                                 "boolean": True}, restoring=True)
                    if mode == "valid":
                        self.assertFalse(sim.failed, sim.failed[:5])
                        continue
                    self.assertTrue(sim.failed)
                    self.assertFalse([call for call in data["calls"] if call[0] != "GET"])

    def test_description_option_b_keeps_only_warning_scoped_updates(self):
        for definition in (flow.definition(), restore.definition()):
            updates = []
            for name, action in walk(definition["actions"]):
                if action["type"] != "OpenApiConnection":
                    continue
                params = action.get("inputs", {}).get("parameters", {})
                if params.get("parameters/method") != "POST":
                    continue
                body = params.get("parameters/body")
                if isinstance(body, dict):
                    self.assertNotIn("Description", body, name)
                    if any(field.get("FieldName") == "Description" for field in body.get("formValues", [])):
                        updates.append(name)
            self.assertEqual(len(updates), 1)

    def test_package_build_never_overwrites_or_exposes_a_failed_build(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "facelift-build-test.zip"
            output.write_bytes(b"preserve")
            with patch.object(portal, "package") as build:
                with self.assertRaises(FileExistsError):
                    flow.package("unused-starter", output, flow.NAME, {})
                build.assert_not_called()
            self.assertEqual(output.read_bytes(), b"preserve")
            output.unlink()
            with patch.object(portal, "package", side_effect=ValueError("invalid starter")):
                with self.assertRaisesRegex(ValueError, "invalid starter"):
                    flow.package("unused-starter", output, flow.NAME, {})
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_success_migrates_owned_pages_and_preserves_records_library_semantics(self):
        data = environment()
        rows = copy.deepcopy({t: data["lists"][t] for t in portal.EXISTING})
        home = copy.deepcopy(data["lists"]["Site Pages"][0])
        original = copy.deepcopy(data["views"]["Documents"][0])
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:12])
        self.assertEqual(data["welcome"], "SitePages/ERP-Overview.aspx")
        self.assertEqual(data["lists"]["Site Pages"][0], home)
        self.assertEqual({t: data["lists"][t] for t in portal.EXISTING}, rows)
        self.assertFalse(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))
        self.assertEqual(len(data["child_links"]), 6)
        self.assertEqual(data["web"]["HeaderEmphasis"], 1)
        self.assertTrue(data["web"]["HorizontalQuickLaunch"])
        view = copy.deepcopy(data["views"]["Documents"][0])
        self.assertTrue(view.pop("CustomFormatter"))
        original.pop("CustomFormatter")
        self.assertEqual(view, original)
        self.assertEqual(data["views"]["ERP Staging"][0]["CustomFormatter"], "")
        self.assertEqual(data["views"]["Hidden Library"][0]["CustomFormatter"], "")
        backups = [v for k, v in data["backup_files"].items() if k.endswith("presentation-before.json")]
        saved = json.loads(backups[0])
        self.assertEqual(len(saved["pages"]), len(portal.pages()))
        self.assertEqual(saved["home"]["WelcomePage"], "SitePages/CollabHome.aspx")
        self.assertTrue(data["backup_private"])
        calls = data["calls"]
        first_presentation = next(i for i, c in enumerate(calls) if c[:2] == ("POST", "_api/web"))
        backup_read = next(i for i, c in enumerate(calls) if "presentation-before.json')/$value" in c[1])
        self.assertGreater(first_presentation, backup_read)
        for page in data["lists"]["Site Pages"][1:]:
            self.assertNotIn("__PORTAL_", page["CanvasContent1"])
            self.assertNotIn("__FACELIFT_", page["CanvasContent1"])
            self.assertNotIn("<script", page["CanvasContent1"].lower())
            self.assertEqual(page["PageLayoutType"], "Home")
        overview = next(p for p in data["lists"]["Site Pages"] if p["FileLeafRef"] == "ERP-Overview.aspx")
        self.assertIn("/Documents/Forms/AllItems.aspx", overview["CanvasContent1"])
        self.assertNotIn("/ERP Staging/Forms", overview["CanvasContent1"])
        overview_parts = [json.loads(unescape(raw)) for raw in
            re.findall(r'data-sp-webpartdata="([^"]+)"', overview["CanvasContent1"])]
        quick_links = [part for part in overview_parts if part.get("id") == flow.QUICK_LINKS_ID]
        self.assertEqual(len(quick_links), 9)
        for part in quick_links:
            self.assertEqual(part["properties"]["siteId"], data["site_id"])
            self.assertEqual(part["properties"]["webId"], data["web"]["Id"])
            self.assertNotIn("__FACELIFT_", json.dumps(part))
            self.assertTrue(part["serverProcessedContent"]["links"])

    def test_preflight_failures_never_change_presentation(self):
        for mode in ("logo", "draft", "checkout", "ownership", "approval", "paging", "lock"):
            with self.subTest(mode=mode):
                data = environment()
                row = data["lists"]["Site Pages"][1]
                if mode == "logo":
                    data["logo_exists"] = False
                elif mode == "draft":
                    row["File"]["Level"] = 2
                elif mode == "checkout":
                    row["File"]["CheckOutType"] = 0
                elif mode == "ownership":
                    row["Description"] = "not owned"
                    row["CanvasContent1"] = "<div>Unrelated authored page</div>"
                elif mode == "approval":
                    data["meta"]["Site Pages"]["EnableModeration"] = True
                elif mode == "paging":
                    data["paged_lists"] = True
                else:
                    data["lists"][portal.CONTROL].append({"Id": 90, "Title": "PortalRunLock", "RunOwner": "other"})
                sim = run(data)
                self.assertTrue(sim.failed)
                self.assertNotIn("theme", data)
                self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
                self.assertEqual(data["backup_files"], {})

    def test_failed_backup_and_header_are_explicit_and_do_not_activate_homepage(self):
        for mode in ("Save_Presentation_Backup", "Apply_Site_Header", "Publish_Facelift_Page", "corrupt"):
            with self.subTest(mode=mode):
                data = environment()
                if mode == "corrupt":
                    data["corrupt_backup"] = True
                else:
                    data["fail_action"] = mode
                sim = run(data)
                self.assertTrue(sim.failed, mode)
                self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
                self.assertTrue(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))
                self.assertFalse(any(r.get("Operation") == "SITE_FACELIFT" for r in data["lists"][portal.AUDIT]))
                if mode in ("corrupt", "Save_Presentation_Backup"):
                    self.assertNotIn("theme", data)

    def test_custom_format_is_preserved_and_rerun_stops(self):
        data = environment()
        data["views"]["Documents"][0]["CustomFormatter"] = '{"additionalRowClass":"owner-style"}'
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:10])
        self.assertEqual(data["views"]["Documents"][0]["CustomFormatter"], '{"additionalRowClass":"owner-style"}')
        before = copy.deepcopy(data["lists"]["Site Pages"])
        sim = run(data, "repeat")
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"]["Site Pages"], before)

    def test_concurrent_page_edit_is_not_overwritten(self):
        data = environment()
        data["concurrent_edit"] = True
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"]["Site Pages"][1]["CanvasContent1"], "new human edit")
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")

    def test_every_canvas_comparison_treats_apostrophe_spellings_as_one(self):
        # ERR-0056 open risk: how SharePoint stores "'" is unknown, so each normalized comparison in
        # both packages must accept every HTML spelling and still tell different text apart.
        sim = FaceliftSimulator(flow.definition(), environment())
        normalize = lambda text: sim.evaluate("@" + flow.normalized_canvas(portal.lit(text)))
        spellings = ("'", "&#39;", "&#x27;", "&apos;")
        self.assertEqual({normalize(f"<p>Owner{s}s Files</p>") for s in spellings}, {"<p>Owner's Files</p>"})
        self.assertNotEqual(normalize("<p>Owners Files</p>"), normalize("<p>Owner's Files</p>"))
        pair = lambda encoded, decoded: portal.lit(encoded) + "," + portal.lit(decoded)
        for label, definition in (("facelift", flow.definition()), ("restore", restore.definition())):
            text = json.dumps(definition, ensure_ascii=False)
            chains = text.count(pair("&#58;", ":"))
            with self.subTest(definition=label):
                self.assertGreater(chains, 0)
                for spelling in spellings[1:]:
                    self.assertEqual(text.count(pair(spelling, "'")), chains, spelling)
                self.assertEqual(text.count(pair(";\"", "\"").replace('"', '\\"')), chains)

    def test_names_dependencies_expressions_and_write_boundaries(self):
        definition = flow.definition()
        pairs = list(walk(definition["actions"]))
        names = [n for n, _ in pairs]
        self.assertEqual(len(names), len(set(n.lower() for n in names)))
        def validate(actions):
            for action in actions.values():
                self.assertTrue(set(action.get("runAfter", {})) <= set(actions))
                validate(action.get("actions", {}))
                validate(action.get("else", {}).get("actions", {}))
        validate(definition["actions"])
        validate(restore.definition()["actions"])
        def parse(value):
            if isinstance(value, str):
                if value.startswith("@") and not value.startswith("@{"):
                    Expression(value[1:]).complete()
                else:
                    for expr in re.findall(r"@\{(.*?)\}", value):
                        Expression(expr).complete()
            elif isinstance(value, dict):
                for child in value.values():
                    parse(child)
            elif isinstance(value, list):
                for child in value:
                    parse(child)
        parse(definition)
        parse(restore.definition())
        for _, action in pairs:
            if action["type"] == "OpenApiConnection":
                params = action["inputs"]["parameters"]
                self.assertEqual(params["dataset"], portal.ERP_SITE)
                if params["parameters/method"] == "POST":
                    self.assertEqual(action["inputs"]["retryPolicy"], {"type": "none"})
        for spec in flow.facelift.contract()["pages"]:
            text = unescape(flow.canvas(spec))
            markup = flow.canvas(spec)
            controls = [json.loads(unescape(raw)) for raw in
                        re.findall(r'data-sp-controldata="([^"]+)"', markup)]
            self.assertEqual(controls[0]["emphasis"], {"zoneEmphasis": 3})
            self.assertNotIn("zoneEmphasis", controls[0]["position"])
            self.assertNotIn("<script", text.lower())
            webparts = [json.loads(unescape(raw)) for raw in
                re.findall(r'data-sp-webpartdata="([^"]+)"', markup)]
            self.assertTrue(all(part["id"] in {flow.QUICK_LINKS_ID, portal.LIST_WEBPART}
                                for part in webparts))
            if spec["list"] in portal.PRIVATE:
                self.assertFalse(any(part["id"] == portal.LIST_WEBPART for part in webparts))
                self.assertIn("does not enforce separate restrictions", text)
            quick_links = [part for part in webparts if part["id"] == flow.QUICK_LINKS_ID]
            directory_page = spec["name"] in {"ERP-Documents.aspx", "ERP-Readiness.aspx"}
            self.assertEqual(len(quick_links), 9 if spec["overview"] else 2 if directory_page else 1)
            self.assertTrue(all(part["properties"]["layoutId"] in flow.QUICK_LINKS_LAYOUTS
                                for part in quick_links))
            icons = flow.facelift.contract()["icons"]
            for part in quick_links:
                for item in part["properties"]["items"]:
                    self.assertTrue(item["fabricReactIcon"]["iconName"])
            zone_emphasis = {}
            for control in controls:
                zone_emphasis.setdefault(control["position"]["zoneIndex"], set()).add(
                    control.get("emphasis", {}).get("zoneEmphasis", 0))
            self.assertTrue(all(len(values) == 1 for values in zone_emphasis.values()), zone_emphasis)
            self.assertTrue(set(icons) >= {page["name"] for page in flow.facelift.contract()["pages"]
                                           if not page["overview"]})
            if spec["overview"]:
                self.assertTrue(all(part["properties"]["webId"] == "__FACELIFT_WEB_ID__"
                    and part["properties"]["siteId"] == "__FACELIFT_SITE_ID__"
                    for part in quick_links))
            else:
                positions = [json.loads(unescape(raw))["position"] for raw in
                    re.findall(r'data-sp-controldata="([^"]+)"', markup)]
                self.assertIn({"layoutIndex": 1, "zoneIndex": 2, "sectionIndex": 1,
                               "sectionFactor": 8, "controlIndex": 4}, positions)
                self.assertTrue(any(position["zoneIndex"] == 2 and position["sectionIndex"] == 2
                                    and position["sectionFactor"] == 4 for position in positions))
                list_parts = [part for part in webparts if part["id"] == portal.LIST_WEBPART]
                slug = spec["name"].removeprefix("ERP-").removesuffix(".aspx")
                companion = slug in {"Requisitions", "Receiving", "Documents", "Procurement"}
                self.assertEqual(len(list_parts), 0 if spec["list"] in portal.PRIVATE else 1 + companion)
                if list_parts:
                    self.assertTrue(any(position["zoneIndex"] == 2 and position["sectionIndex"] == 1
                                        and position["sectionFactor"] == 8 for position in positions))
                if spec["name"].removeprefix("ERP-").removesuffix(".aspx") in {
                    "Requisitions", "Receiving", "Documents", "Procurement"
                }:
                    self.assertTrue(any(position["zoneIndex"] == 3 and position["sectionIndex"] == 1
                                        and position["sectionFactor"] == 12 for position in positions))
            for part in quick_links:
                self.assertTrue(part["serverProcessedContent"]["links"])
                for key, url in part["serverProcessedContent"]["links"].items():
                    if key.endswith("sourceItem.url") and "/SitePages/" in url:
                        self.assertIn(url.rsplit("/", 1)[-1],
                            {page["name"] for page in flow.facelift.contract()["pages"]})

    def test_definitions_respect_power_automate_limits(self):
        # https://learn.microsoft.com/power-automate/limits-and-config (flow definition limits)
        def expressions(text):
            if text.startswith("@@"):
                return []
            if text.startswith("@") and not text.startswith("@{"):
                return [text[1:]]
            found, start = [], 0
            while (begin := text.find("@{", start)) >= 0:
                index, depth, quoted = begin + 2, 1, False
                while index < len(text) and depth:
                    char = text[index]
                    if quoted:
                        if char == "'":
                            if text[index + 1:index + 2] == "'":
                                index += 1
                            else:
                                quoted = False
                    elif char == "'":
                        quoted = True
                    elif char == "{":
                        depth += 1
                    elif char == "}":
                        depth -= 1
                    index += 1
                self.assertEqual(depth, 0, text[begin:begin + 80])
                found.append(text[begin + 2:index - 1])
                start = index
            return found

        def strings(value):
            if isinstance(value, str):
                yield value
            elif isinstance(value, dict):
                for key, item in value.items():
                    yield key
                    yield from strings(item)
            elif isinstance(value, list):
                for item in value:
                    yield from strings(item)

        def actions(block, depth):
            for name, action in block.items():
                yield name, action, depth
                nested = [action.get("actions"), (action.get("else") or {}).get("actions"),
                          (action.get("default") or {}).get("actions")]
                nested += [case.get("actions") for case in (action.get("cases") or {}).values()]
                for child in nested:
                    if isinstance(child, dict):
                        yield from actions(child, depth + 1)

        active = re.compile(r"<\s*(script|iframe|object|embed|style)\b|javascript\s*:|<[^>]+\son[a-z]+\s*=", re.I)
        for label, definition in (("facelift", flow.definition()), ("restore", restore.definition())):
            with self.subTest(definition=label):
                listed = list(actions(definition["actions"], 1))
                self.assertLessEqual(len(listed), 500)
                self.assertLessEqual(max(depth for _, _, depth in listed), 8)
                self.assertLessEqual(sum(a.get("type") == "InitializeVariable" for _, a, _ in listed), 250)
                self.assertTrue(all(len(name) <= 80 for name, _, _ in listed))
                for text in strings(definition):
                    self.assertIsNone(active.search(text), text[:120])
                    for expression in expressions(text):
                        self.assertLessEqual(len(expression), 8192, expression[:120])

    def test_prepared_package_matches_generator(self):
        with zipfile.ZipFile(ROOT / "packages/releases" / f"ERP_Site_Facelift_v{flow.VERSION}.zip") as archive:
            path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
            packaged = json.loads(archive.read(path))
            self.assertEqual(packaged["properties"]["definition"], flow.definition())
            self.assertEqual(packaged["properties"]["displayName"], flow.NAME)
            self.assertEqual(set(packaged["properties"]["connectionReferences"]), {portal.SP})


if __name__ == "__main__":
    unittest.main()
