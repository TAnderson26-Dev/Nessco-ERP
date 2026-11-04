"""Execute portal provisioning, publication and guarded housekeeping against a REST contract."""

import copy
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/harness"))
import build_erp_portal as portal
from flow4_simulator import ActionFailed, Simulator
from po_automation_simulator import PdfSimulator


def walk(actions):
    for name, action in actions.items():
        yield name, action
        yield from walk(action.get("actions", {}))
        yield from walk(action.get("else", {}).get("actions", {}))


def environment():
    result = {"lists": {}, "fields": {}, "meta": {}, "views": {}, "calls": [],
              "navigation": [], "published": set(), "now": "2026-10-20T13:00:00Z",
              "welcome": "SitePages/CollabHome.aspx"}
    for title, (identity, root) in portal.EXISTING.items():
        result["lists"][title] = []
        result["meta"][title] = {"Id": identity, "Title": title, "Description": "Existing ERP",
            "RootFolder": {"ServerRelativeUrl": portal.SITE_PATH + "/Lists/" + root}}
        result["fields"][title] = {}
    for contract in portal.view_contracts():
        title = contract["list"]
        if title in portal.EXISTING:
            result["fields"][title].update({n: {
                "InternalName": n, "TypeAsString": "Text", "Required": False,
                "ReadOnlyField": False} for n in contract["fields"]})
    for _, title, fields in portal.SOURCES:
        result["fields"][title].update({n: {
            "InternalName": n, "TypeAsString": portal.EXISTING_TYPES.get(n, "Text"),
            "Required": False, "ReadOnlyField": False} for n in fields})
    for fields in result["fields"].values():
        for name, spec in fields.items():
            spec["TypeAsString"] = portal.EXISTING_TYPES.get(name, "Text")
    result["lists"]["Site Pages"] = [{
        "Id": 1, "Title": "Home", "FileLeafRef": "CollabHome.aspx",
        "Description": "Original home", "CanvasContent1": "original", "LayoutWebpartsContent": "<div></div>"}]
    result["meta"]["Site Pages"] = {"Id": portal.gid("pages"), "Description": "Existing",
        "RootFolder": {"ServerRelativeUrl": portal.SITE_PATH + "/SitePages"}}
    return result


class PortalSimulator(PdfSimulator):
    def call(self, name, values):
        if name == "convertFromUtc":
            return Simulator.call(self, name, values)
        if name == "toUpper":
            return values[0].upper()
        if name == "decodeUriComponent":
            from urllib.parse import unquote
            return unquote(values[0])
        return super().call(name, values)

    def connector(self, name, inputs):
        params = self.evaluate(inputs["parameters"])
        if params["dataset"] != portal.ERP_SITE:
            raise AssertionError("Portal touched another site")
        method, url = params["parameters/method"], params["parameters/uri"]
        payload = params.get("parameters/body")
        s = self.store
        s["calls"].append((method, url, copy.deepcopy(payload)))
        if s.get("fail_action") == name:
            raise ActionFailed("Injected request failure")
        if url.startswith("_api/web/RootFolder"):
            return {"WelcomePage": s["welcome"]}
        if url.startswith("_api/web/GetFileByServerRelativeUrl("):
            if "/copyto(" in url:
                leaf = re.search(r"strnewurl='[^']+/([^/']+)'", url)[1]
                if any(r["FileLeafRef"] == leaf for r in self.lists["Site Pages"]):
                    raise ActionFailed("409 page exists")
                self.lists["Site Pages"].append({
                    "Id": max(r["Id"] for r in self.lists["Site Pages"]) + 1,
                    "FileLeafRef": leaf, "Title": "Home", "Description": "Original home",
                    "CanvasContent1": "original"})
                return {}
            leaf = re.search(r"ServerRelativeUrl\('[^']+/([^/']+)'\)", url)[1]
            row = next((r for r in self.lists["Site Pages"] if r["FileLeafRef"] == leaf), None)
            if row is None:
                raise ActionFailed("404 page")
            if "/Publish(" in url:
                s["published"].add(leaf)
                return {}
            return copy.deepcopy(row)
        if url.startswith("_api/web/Navigation/QuickLaunch"):
            if method == "POST":
                s["navigation"].append(dict(payload, Id=len(s["navigation"]) + 1))
                return {}
            return {"value": copy.deepcopy(s["navigation"])}
        if url == "_api/web/lists":
            title = payload["Title"]
            if title in self.lists:
                raise ActionFailed("409 list exists")
            self.lists[title] = []
            s["fields"][title] = {"Title": {"InternalName": "Title", "TypeAsString": "Text",
                "Required": True, "ReadOnlyField": False}}
            s["meta"][title] = dict(payload, Id=portal.gid(title), HasUniqueRoleAssignments=False,
                RootFolder={"ServerRelativeUrl": portal.SITE_PATH + "/Lists/" + title})
            return {}
        if url.startswith("_api/web/lists?"):
            title = re.search(r"Title eq '([^']+)'", url)[1]
            return {"value": [copy.deepcopy(s["meta"][title])] if title in s["meta"] else []}
        match = re.search(r"getbytitle\('([^']+)'\)", url)
        if not match:
            raise AssertionError("Unsupported REST URL " + url)
        title = match[1]
        if title not in self.lists:
            raise ActionFailed("404 list " + title)
        rows = self.lists[title]
        if "/fields" in url:
            if "/CreateFieldAsXml" in url:
                xml = ET.fromstring(payload["parameters"]["SchemaXml"])
                s["fields"][title][xml.attrib["Name"]] = {
                    "InternalName": xml.attrib["Name"], "TypeAsString": xml.attrib["Type"],
                    "Required": False, "ReadOnlyField": False,
                    "Indexed": xml.attrib.get("Indexed") == "TRUE"}
                return {}
            if method == "POST":
                s["fields"][title]["Title"].update(payload)
                return {}
            if "/getbyinternalnameortitle('Title')" in url:
                return copy.deepcopy(s["fields"][title]["Title"])
            return {"value": list(copy.deepcopy(s["fields"][title]).values())}
        if "/breakroleinheritance" in url:
            s["meta"][title]["HasUniqueRoleAssignments"] = True
            s["meta"][title]["CallerOnly"] = True
            return {}
        if "/RootFolder" in url:
            return copy.deepcopy(s["meta"][title]["RootFolder"])
        if "/views" in url:
            views = s["views"].setdefault(title, [])
            if "/views/add" in url:
                spec = payload["parameters"]
                if any(v["Title"] == spec["Title"] for v in views):
                    raise ActionFailed("409 view exists")
                views.append({"Id": portal.gid(title + spec["Title"]), "Title": spec["Title"],
                    "ViewQuery": spec["Query"], "ViewFields": spec["ViewFields"]})
                return {}
            if method == "POST":
                identity = re.search(r"guid'([^']+)'", url)[1]
                if "CustomFormatter" in payload:
                    try:
                        ET.fromstring("<CustomFormatter>" + payload["CustomFormatter"] +
                                      "</CustomFormatter>")
                    except ET.ParseError as exc:
                        raise ActionFailed("SharePoint formatter XML rejected: " + str(exc)) from exc
                next(v for v in views if v["Id"] == identity).update(payload)
                return {}
            found = copy.deepcopy(views)
            match = re.search(r"Title eq '([^']+)'", url)
            if match:
                found = [v for v in found if v["Title"] == match[1]]
            return {"value": found}
        if "/items" in url:
            ident = re.search(r"/items\((\d+)\)", url)
            if method == "POST":
                if ident:
                    row = next((r for r in rows if r["Id"] == int(ident[1])), None)
                    if row is None:
                        raise ActionFailed("404 row")
                    if "/recycle()" in url:
                        rows.remove(row)
                        return {}
                    row.update(copy.deepcopy(payload))
                    return {}
                if any(r.get("Title") == payload.get("Title") for r in rows):
                    raise ActionFailed("409 unique key")
                row = dict(copy.deepcopy(payload), Id=max([r["Id"] for r in rows] or [0]) + 1,
                           Created=s["now"])
                rows.append(row)
                return copy.deepcopy(row)
            found = copy.deepcopy(rows)
            for key in ("Title", "FileLeafRef", "SnapshotKey", "Decision", "ExecutionState"):
                m = re.search(r"(?:filter=| and )" + key + r" eq '([^']*)'", url)
                if m:
                    found = [r for r in found if r.get(key) == m[1]]
            if "Created lt datetime'" in url:
                cutoff = re.search(r"Created lt datetime'([^']+)'", url)[1]
                found = [r for r in found if r.get("Created", s["now"]) < cutoff]
            if "$orderby=Id asc" in url:
                offset = int(re.search(r"offset=(\d+)", url)[1]) if "offset=" in url else 0
                limit = s.get("page_size", 500)
                page = found[offset:offset + limit]
                response = {"value": page}
                if len(found) > offset + limit:
                    base = re.sub(r"&offset=\d+", "", url)
                    response["odata.nextLink"] = portal.ERP_SITE + "/" + base + "&offset=" + str(offset + limit)
                if s.get("external_next") and title == "ERP PO Lines":
                    response["odata.nextLink"] = "https://example.invalid/_api/web/lists/items"
                return response
            return {"value": found}
        if method == "POST":
            s["meta"][title].update(payload)
            return {}
        return copy.deepcopy(s["meta"][title])


def run(kind, data, name=None):
    sim = PortalSimulator(portal.FLOWS[kind](), data)
    if name:
        sim.run_name = name
    return sim.run()


def deployed():
    data = environment()
    sim = run("Deploy", data)
    if sim.failed:
        raise AssertionError(sim.failed[:8])
    return data


def po(index, **extra):
    row = {"Id": index, "Title": "line|" + str(index), "ProjectNumber": "625003",
        "PoNumber": "PO123", "IsActive": True, "Importable": True,
        "PoStatus": "OPEN", "LineStatus": "OPEN", "LineType": "MATERIAL",
        "PurchaseCurrency": "USD", "LineTotal": 100, "DueDate": None}
    return dict(row, **extra)


class PortalTests(unittest.TestCase):
    def test_gallery_formatters_survive_sharepoint_xml_storage(self):
        for contract in portal.view_contracts():
            if contract["format"]:
                with self.subTest(view=contract["title"]):
                    text = contract["format"]
                    stored = ET.fromstring("<CustomFormatter>" + text + "</CustomFormatter>")
                    self.assertEqual(json.loads(stored.text), json.loads(text))
        width = portal.metric_format()["formatter"]["children"][3]["children"][0]["style"]["width"]
        self.assertIn("if(0 > [$MetricValue], '0%'", width)
        self.assertIn("[$MetricValue] >= [$Denominator]", width)
        self.assertIn("if([$Denominator] > 0, [$Denominator], 1)", width)

    def test_failed_formatting_deploy_resumes_after_owner_review_without_duplicates(self):
        data = environment()
        data["fail_action"] = "Apply_Dashboard_Formatting"
        failed = run("Deploy", data, "failed-deploy")
        self.assertTrue(failed.failed)
        self.assertEqual(len(data["lists"]["Site Pages"]), 1)
        self.assertEqual(data["navigation"], [])
        self.assertEqual(len(data["lists"][portal.CONTROL]), 1)
        lock = data["lists"][portal.CONTROL][0]
        self.assertEqual(lock["Title"], "PortalRunLock")
        self.assertEqual(lock["RunOwner"], "failed-deploy")
        view_ids = {title: [v["Id"] for v in views] for title, views in data["views"].items()}
        data.pop("fail_action")
        blocked = run("Deploy", data, "blocked-deploy")
        self.assertTrue(blocked.failed)
        self.assertEqual(data["lists"][portal.CONTROL], [lock])
        # Model explicit owner recovery only after all portal runs have stopped.
        data["lists"][portal.CONTROL].remove(lock)
        resumed = run("Deploy", data, "resumed-deploy")
        self.assertFalse(resumed.failed, resumed.failed[:10])
        for title, identities in view_ids.items():
            self.assertEqual([v["Id"] for v in data["views"][title]][:len(identities)], identities)
        self.assertEqual(len(data["published"]), len(portal.pages()))
        self.assertEqual(len(data["navigation"]), 1)
        self.assertFalse(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))

    def test_deploy_is_idempotent_and_preserves_existing_data_schemas_and_home(self):
        data = environment()
        data["lists"]["ERP PO Lines"] = [po(1)]
        existing_rows = copy.deepcopy({k: data["lists"][k] for k in portal.EXISTING})
        existing_fields = copy.deepcopy({k: data["fields"][k] for k in portal.EXISTING})
        first = run("Deploy", data, "deploy1")
        self.assertFalse(first.failed, first.failed[:10])
        pages_before = copy.deepcopy(data["lists"]["Site Pages"])
        second = run("Deploy", data, "deploy2")
        self.assertFalse(second.failed, second.failed[:10])
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
        self.assertEqual({k: data["lists"][k] for k in portal.EXISTING}, existing_rows)
        self.assertEqual({k: data["fields"][k] for k in portal.EXISTING}, existing_fields)
        self.assertEqual(data["lists"]["Site Pages"], pages_before)
        self.assertEqual(len(data["navigation"]), 1)
        self.assertEqual(len(data["lists"][portal.MODULES]), len(portal.register_rows()))
        self.assertTrue(all(r["DestinationUrl"].startswith(portal.SITE_PATH + "/Lists/")
                            for r in data["lists"][portal.MODULES]))
        self.assertEqual(len(data["published"]), len(portal.pages()))
        for title in (portal.METRICS, portal.MODULES):
            self.assertEqual(data["views"][title][0]["ViewType2"], "TILES")
            formatter = json.loads(data["views"][title][0]["CustomFormatter"])
            self.assertIn("formatter", formatter)
            self.assertTrue(formatter["$schema"].endswith("tile-formatting.schema.json"))
        for title in portal.PRIVATE:
            self.assertTrue(data["meta"][title]["CallerOnly"])
        for row in data["lists"]["Site Pages"][1:]:
            self.assertNotIn("__PORTAL_", row["CanvasContent1"])
            self.assertNotIn("@{", row["CanvasContent1"])
            self.assertIn(portal.LOGO_PATH, row["CanvasContent1"])
            text = unescape(row["CanvasContent1"])
            self.assertIn(portal.LIST_WEBPART, text)
            self.assertRegex(text, r'"selectedViewId": "[0-9a-f-]{36}"')

    def test_schema_contract_includes_all_requested_destinations_and_safe_keys(self):
        data = deployed()
        for spec in portal.schema():
            self.assertIn(spec["title"], data["lists"])
            self.assertTrue(data["fields"][spec["title"]]["Title"]["EnforceUniqueValues"])
        for title in portal.DESTINATIONS:
            self.assertTrue(all(name in data["fields"][title] for name, _ in portal.COMMON))
        self.assertEqual(len(data["lists"]["ERP Financial Transactions"]), 0)
        self.assertEqual(len(data["lists"]["ERP Employee Directory"]), 0)
        serialized = json.dumps(portal.deploy_definition())
        self.assertNotIn("SetAsDefaultView\": true", serialized)
        self.assertNotIn("ERP Staging/PO Automation", serialized)

    def test_unowned_list_and_unowned_page_conflicts_stop(self):
        data = environment()
        title = portal.schema()[0]["title"]
        data["lists"][title] = []
        data["meta"][title] = {"Id": portal.gid(title), "Description": "Not yours"}
        sim = run("Deploy", data)
        self.assertTrue(sim.failed)
        self.assertFalse(data["navigation"])
        data = deployed()
        row = next(r for r in data["lists"]["Site Pages"] if r["FileLeafRef"] == "ERP-Overview.aspx")
        row["Description"] = "Custom user page"
        sim = run("Deploy", data, "deploy-conflict")
        self.assertTrue(sim.failed)
        self.assertEqual(row["Description"], "Custom user page")

    def test_existing_field_type_mismatch_stops_without_retyping(self):
        data = deployed()
        data["fields"]["ERP Bids"]["Amount"]["TypeAsString"] = "Text"
        sim = run("Deploy", data, "mismatch")
        self.assertTrue(sim.failed)
        self.assertEqual(data["fields"]["ERP Bids"]["Amount"]["TypeAsString"], "Text")

    def test_existing_flow_dependency_type_change_stops_before_provisioning(self):
        data = environment()
        data["fields"]["ERP PO Lines"]["LineTotal"]["TypeAsString"] = "Text"
        sim = run("Deploy", data, "bad-existing-contract")
        self.assertTrue(sim.failed)
        self.assertNotIn(portal.CONTROL, data["lists"])
        self.assertFalse(any(method == "POST" for method, _, _ in data["calls"]))

    def test_private_permissions_are_not_reset_after_explicit_delegation(self):
        data = deployed()
        data["meta"]["ERP Employee Directory"]["CallerOnly"] = False
        sim = run("Deploy", data, "permissions-preserved")
        self.assertFalse(sim.failed, sim.failed)
        self.assertFalse(data["meta"]["ERP Employee Directory"]["CallerOnly"])

    def test_real_inventory_matches_read_dependencies(self):
        path = ROOT / "packages/exports/ERP-Inventory-20261020T132253Z-08584091043119514282563404079CU15.zip"
        if not path.exists():
            self.skipTest("Private inventory unavailable")
        contracts = portal.deploy_definition()["actions"]["Verify_Existing_Dependencies"]["foreach"]
        with zipfile.ZipFile(path) as archive:
            files = {n.rsplit("/", 1)[-1]: n for n in archive.namelist() if not n.endswith("/")}
            for spec in contracts:
                metadata = json.loads(archive.read(files[spec["id"] + "-fields-1.json"]))["value"]
                types = {r["InternalName"]: r["TypeAsString"] for r in metadata}
                for field in spec["fields"]:
                    self.assertEqual(types.get(field["name"]), field["type"],
                                     spec["title"] + ":" + field["name"])

    def test_refresh_pages_counts_currency_cancellation_and_houston_dates(self):
        data = deployed()
        data["page_size"] = 2
        data["lists"]["ERP Projects"] = [{"Id": 1, "ProjectNumber": "625003"},
                                          {"Id": 2, "ProjectNumber": "526008"}]
        data["lists"]["ERP PO Lines"] = [
            po(1, DueDate="2026-10-20T12:00:00Z"),
            po(2, PurchaseCurrency="EUR", LineTotal=200, DueDate="2026-10-19T12:00:00Z"),
            po(3, PurchaseCurrency=None, LineTotal=30), po(4, PoStatus="CANCELLED", LineTotal=9999),
            po(5, Importable=False, LineTotal=9999), po(6, IsActive=False, LineTotal=9999),
            po(7, LineStatus="CANCELLED", LineTotal=9999), po(8, LineStatus="RECEIVED", LineTotal=50),
        ]
        data["lists"]["ERP Source Documents"] = [{"Id": 1, "DocumentFamily": "OTHER"},
            {"Id": 2, "DocumentFamily": "DRAWING"}, {"Id": 3, "DocumentFamily": None}]
        sim = run("Refresh", data, "snapshot1")
        self.assertFalse(sim.failed, sim.failed[:10])
        metrics = {r["Title"].split("|", 1)[1]: r for r in data["lists"][portal.METRICS]}
        self.assertEqual(metrics["currency|USD"]["MetricValue"], 150)
        self.assertEqual(metrics["currency|EUR"]["MetricValue"], 200)
        self.assertEqual(metrics["currency|UNKNOWN"]["MetricValue"], 30)
        self.assertEqual(metrics["po-lines"]["MetricValue"], 4)
        self.assertEqual(metrics["outstanding"]["MetricValue"], 3)
        self.assertEqual(metrics["overdue"]["MetricValue"], 1)
        self.assertEqual(metrics["other"]["MetricValue"], 2)
        self.assertEqual(metrics["po-projects"]["MetricValue"], 1)
        view = data["views"][portal.METRICS][0]
        self.assertIn("snapshot1", view["ViewQuery"])
        self.assertTrue(any("offset=" in url for _, url, _ in data["calls"]))
        old = copy.deepcopy(data["lists"]["ERP PO Lines"])
        sim = run("Refresh", data, "snapshot2")
        self.assertFalse(sim.failed, sim.failed[:10])
        pointer = next(r for r in data["lists"][portal.CONTROL] if r["Title"] == "ActiveDashboard")
        self.assertEqual(pointer["PreviousSnapshot"], "snapshot1")
        self.assertEqual(data["lists"]["ERP PO Lines"], old)

    def test_failed_refresh_retains_visible_snapshot_and_lock(self):
        data = deployed()
        self.assertFalse(run("Refresh", data, "old").failed)
        view = copy.deepcopy(data["views"][portal.METRICS])
        data["fail_action"] = "Create_Metric"
        self.assertTrue(run("Refresh", data, "new").failed)
        self.assertEqual(data["views"][portal.METRICS], view)
        lock = next(r for r in data["lists"][portal.CONTROL] if r["Title"] == "PortalRunLock")
        self.assertEqual(lock["RunOwner"], "new")
        self.assertTrue(run("Maintenance", data, "conflicting").failed)
        before = len(data["calls"])
        self.assertTrue(run("Deploy", data, "conflicting-deploy").failed)
        attempted_writes = [(url, payload) for method, url, payload in data["calls"][before:]
                            if method == "POST"]
        self.assertEqual(len(attempted_writes), 1)
        self.assertEqual(attempted_writes[0][1]["Title"], "PortalRunLock")

    def test_missing_source_and_external_continuation_fail_without_publishing(self):
        for mode in ("missing", "external"):
            with self.subTest(mode=mode):
                data = deployed()
                if mode == "missing":
                    del data["lists"]["ERP Source Documents"]
                else:
                    data["external_next"] = True
                sim = run("Refresh", data, mode)
                self.assertTrue(sim.failed)
                self.assertEqual(data["lists"][portal.METRICS], [])
                self.assertNotIn(mode, data["views"][portal.METRICS][0]["ViewQuery"])

    def test_null_amount_and_project_are_not_silently_claimed_as_complete(self):
        data = deployed()
        data["lists"]["ERP PO Lines"] = [po(1, ProjectNumber=None, LineTotal=None)]
        sim = run("Refresh", data, "missing-fields")
        self.assertFalse(sim.failed, sim.failed)
        metrics = {r["Title"].split("|", 1)[1]: r for r in data["lists"][portal.METRICS]}
        self.assertEqual(metrics["po-projects"]["MetricValue"], 0)
        self.assertEqual(metrics["missing-project"]["MetricValue"], 1)
        self.assertEqual(metrics["missing-amounts"]["MetricValue"], 1)
        self.assertIn("never silently assumed", metrics["missing-amounts"]["Coverage"])

    def test_page_limit_does_not_publish_a_partial_source(self):
        data = deployed()
        data["page_size"] = 1
        data["lists"]["ERP PO Lines"] = [po(i) for i in range(1, 42)]
        sim = run("Refresh", data, "too-large")
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"][portal.METRICS], [])
        self.assertNotIn("too-large", data["views"][portal.METRICS][0]["ViewQuery"])

    def test_housekeeping_recycles_only_approved_retired_old_metric_rows(self):
        data = deployed()
        self.assertFalse(run("Refresh", data, "active").failed)
        data["lists"][portal.METRICS].append({
            "Id": 100, "Title": "retired|test", "SnapshotKey": "retired", "Created": "2025-01-01T00:00:00Z"})
        data["lists"][portal.MAINTENANCE].append({
            "Id": 1, "Title": "cleanup1", "SnapshotKey": "retired",
            "ProposedAction": "RECYCLE_RETIRED_METRICS", "Decision": "APPROVED", "ExecutionState": "READY"})
        original_lists = copy.deepcopy({k: data["lists"][k] for k in portal.EXISTING})
        sim = run("Maintenance", data, "cleanup1")
        self.assertFalse(sim.failed, sim.failed[:10])
        self.assertFalse(any(r["SnapshotKey"] == "retired" for r in data["lists"][portal.METRICS]))
        self.assertEqual(data["lists"][portal.MAINTENANCE][0]["ExecutionState"], "COMPLETE")
        self.assertEqual({k: data["lists"][k] for k in portal.EXISTING}, original_lists)
        self.assertEqual(data["lists"][portal.AUDIT][-1]["Outcome"], "COMPLETE")

    def test_housekeeping_protects_active_previous_recent_and_arbitrary_actions(self):
        for mode in ("active", "previous", "recent", "action"):
            with self.subTest(mode=mode):
                data = deployed()
                self.assertFalse(run("Refresh", data, "previous").failed)
                self.assertFalse(run("Refresh", data, "active").failed)
                key = mode if mode in ("active", "previous") else "retired"
                data["lists"][portal.METRICS].append({
                    "Id": 100, "Title": key + "|test", "SnapshotKey": key,
                    "Created": data["now"] if mode == "recent" else "2025-01-01T00:00:00Z"})
                data["lists"][portal.MAINTENANCE].append({
                    "Id": 1, "Title": "cleanup1", "SnapshotKey": key,
                    "ProposedAction": "DELETE_PDF_JOBS" if mode == "action" else "RECYCLE_RETIRED_METRICS",
                    "Decision": "APPROVED", "ExecutionState": "READY"})
                before = copy.deepcopy(data["lists"][portal.METRICS])
                self.assertTrue(run("Maintenance", data, mode).failed)
                self.assertEqual(data["lists"][portal.METRICS], before)

    def test_housekeeping_proposes_without_approval_and_replays_without_duplicates(self):
        data = deployed()
        self.assertFalse(run("Refresh", data, "active").failed)
        data["lists"][portal.METRICS].append({
            "Id": 100, "Title": "old|test", "SnapshotKey": "old", "Created": "2025-01-01T00:00:00Z"})
        for attempt in ("propose1", "propose2"):
            sim = run("Maintenance", data, attempt)
            self.assertFalse(sim.failed, sim.failed)
        self.assertEqual(len(data["lists"][portal.MAINTENANCE]), 1)
        self.assertEqual(data["lists"][portal.MAINTENANCE][0]["Decision"], "REVIEW")
        self.assertTrue(any(r["Title"] == "old|test" for r in data["lists"][portal.METRICS]))

    def test_global_names_expressions_dependencies_and_site_boundaries(self):
        for kind, build in portal.FLOWS.items():
            contract = build()
            pairs = list(walk(contract["actions"]))
            names = [name for name, _ in pairs]
            self.assertEqual(len(names), len(set(n.lower() for n in names)), kind)
            for ref in re.findall(r"\b(?:body|outputs|items)\('([^']+)'\)", json.dumps(contract)):
                self.assertIn(ref, names)
            def validate_group(actions):
                for action in actions.values():
                    self.assertTrue(set(action.get("runAfter", {})) <= set(actions))
                    validate_group(action.get("actions", {}))
                    validate_group(action.get("else", {}).get("actions", {}))
            validate_group(contract["actions"])
            for _, action in pairs:
                if action["type"] == "OpenApiConnection":
                    self.assertEqual(action["inputs"]["parameters"]["dataset"], portal.ERP_SITE)
                if action["type"] == "Foreach":
                    self.assertEqual(action["runtimeConfiguration"]["concurrency"]["repetitions"], 1)
            sim = PortalSimulator(contract, environment())
            # Parse all expressions without executing branches that require current loop items.
            from flow4_simulator import Expression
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
            parse(contract)

    def test_generated_contracts_and_prepared_packages(self):
        self.assertEqual((ROOT / "powershell" / "ERP Portal.ps1").read_text(encoding="utf-8-sig"), portal.installer())
        self.assertEqual((ROOT / "mockups/ERP_Portal_Preview.html").read_text(), portal.preview())
        schema = json.loads((ROOT / "schema/ERP_Portal_Schema.json").read_text())
        self.assertEqual(schema["lists"], portal.schema())
        for kind, build in portal.FLOWS.items():
            with zipfile.ZipFile(ROOT / "packages/releases" / f"ERP_Portal_{kind}_v{portal.VERSION}.zip") as archive:
                path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                flow = json.loads(archive.read(path))
                self.assertEqual(flow["properties"]["definition"], build())
                self.assertEqual(flow["properties"]["displayName"], "ERP Portal " + kind)
                self.assertEqual(set(flow["properties"]["connectionReferences"]), {portal.SP})
                manifest = json.loads(archive.read("manifest.json"))
                self.assertEqual(manifest["resources"][flow["name"]]["suggestedCreationType"], "New")

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell unavailable")
    def test_self_contained_windows_builder(self):
        starter = sorted((ROOT / "packages/exports").glob("ERPProcurement_*.zip"))[-1]
        with tempfile.TemporaryDirectory() as tmp:
            run_result = subprocess.run(["pwsh", "-NoProfile", "-File", str(ROOT / "powershell" / "ERP Portal.ps1"),
                "-StarterPackage", str(starter), "-OutputDirectory", tmp, "-PythonPath", sys.executable],
                capture_output=True, text=True, timeout=60)
            self.assertEqual(run_result.returncode, 0, run_result.stdout + run_result.stderr)
            for kind, build in portal.FLOWS.items():
                with zipfile.ZipFile(next(Path(tmp).glob(f"ERP_Portal_{kind}_*.zip"))) as archive:
                    path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                    self.assertEqual(json.loads(archive.read(path))["properties"]["definition"], build())


if __name__ == "__main__":
    unittest.main()
