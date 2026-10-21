"""Exercise connector-based site migration without Microsoft 365 credentials."""

import copy
import base64
from html import unescape
import json
from pathlib import Path
import re
import sys
import unittest
import zipfile
import jsonschema

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests"))
import build_erp_facelift_flow as flow
import build_erp_facelift_restore as restore
import build_erp_portal as portal
from test_erp_portal import PortalSimulator, deployed, walk
from flow4_simulator import ActionFailed, Expression


def environment():
    data = deployed()
    data["calls"] = []
    data["web"] = {"Url": portal.ERP_SITE, "Title": "Houston Operations ERP",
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
    def call(self, name, values):
        if name == "triggerBody":
            return self.payload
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
        if state.get("fail_action") == name:
            state["calls"].append((method, url, copy.deepcopy(body)))
            raise ActionFailed("Injected connector failure")
        if name == "Read_Current_Workspace" and state.get("concurrent_edit"):
            row = state["lists"]["Site Pages"][1]
            row["CanvasContent1"] = "new human edit"
            row["odata.etag"] = '"99"'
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
            else:
                result = copy.deepcopy(state["web"])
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
                    view.update(body)
                else:
                    result = copy.deepcopy(view)
        elif "/Navigation/GetNodeById(" in url:
            if params.get("parameters/headers", {}).get("X-HTTP-Method") == "DELETE":
                identity = int(re.search(r"GetNodeById\((\d+)\)", url)[1])
                state["navigation"] = [n for n in state["navigation"] if n["Id"] != identity]
                state["child_links"] = []
            elif method == "POST":
                state["child_links"].append(dict(body, Id=len(state["child_links"]) + 100))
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
                    return {k: v for k, v in row.items()
                            if k in keys or k in ("odata.nextLink", "@odata.nextLink", "@odata.etag")}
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
            if state.get("publish_normalizes"):
                page["CanvasContent1"] = page["CanvasContent1"].replace(
                    'style="color:#f26d32"', 'style="color:#f26d32;"').replace(
                    'style="color:#10335e"', 'style="color:#10335e;"').replace(
                    ":", "&#58;").replace("{", "&#123;").replace("}", "&#125;")
            if state.get("publish_corrupts"):
                page[state["publish_corrupts"]] = "unexpected published content"
        if method == "POST" and "getbytitle('Site Pages')/items(" in url:
            row["odata.etag"] = '"' + str(int(row["odata.etag"].strip('"')) + 1) + '"'
        return result


def run(data, name="facelift1", payload=None, restoring=False):
    sim = FaceliftSimulator(restore.definition() if restoring else flow.definition(), data)
    sim.run_name = name
    sim.payload = payload if payload is not None else {"boolean": False}
    return sim.run()


class ConnectorFaceliftTests(unittest.TestCase):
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
        self.assertEqual(data["web"]["HeaderEmphasis"], 3)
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
            self.assertIn("Explore your ERP", page["CanvasContent1"])
            self.assertEqual(page["PageLayoutType"], "Home")
        overview = next(p for p in data["lists"]["Site Pages"] if p["FileLeafRef"] == "ERP-Overview.aspx")
        self.assertIn("/Documents/Forms/AllItems.aspx", overview["CanvasContent1"])
        self.assertNotIn("/ERP Staging/Forms", overview["CanvasContent1"])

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
            for column in (1, 2, 3):
                self.assertIn(f'"sectionIndex": {column}, "sectionFactor": 4', text)

    def test_prepared_package_matches_generator(self):
        with zipfile.ZipFile(ROOT / f"ERP_Site_Facelift_v{flow.VERSION}.zip") as archive:
            path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
            packaged = json.loads(archive.read(path))
            self.assertEqual(packaged["properties"]["definition"], flow.definition())
            self.assertEqual(packaged["properties"]["displayName"], flow.NAME)
            self.assertEqual(set(packaged["properties"]["connectionReferences"]), {portal.SP})


if __name__ == "__main__":
    unittest.main()
