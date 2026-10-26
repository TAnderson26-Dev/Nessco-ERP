"""Regression cases for read-only preflight, realistic responses and recovery."""

import copy
import json
import unittest
import zipfile

from test_erp_facelift_flow import (
    ROOT, FaceliftSimulator, environment, flow, portal, restore, run, walk,
)


def blank_formatters(views):
    return {name: [{**view, "CustomFormatter": view.get("CustomFormatter") or ""} for view in items]
            for name, items in views.items()}


class FaceliftRecoveryTests(unittest.TestCase):
    def test_restore_accepts_supported_backup_versions_only(self):
        actions = restore.definition()["actions"]
        compatibility_check = json.dumps(actions["Require_Compatible_Backup"])
        for version in ("1.1.3", "1.1.4", "1.1.5", "1.1.6", flow.VERSION):
            with self.subTest(version=version):
                self.assertIn(version, compatibility_check)
        self.assertNotIn("1.1.2", compatibility_check)

    def test_restore_reverts_historical_release_deployments(self):
        for version in ("1.1.3", "1.1.4", "1.1.5", "1.1.6"):
            with self.subTest(version=version):
                package = ROOT / "packages/releases" / f"ERP_Site_Facelift_v{version}.zip"
                with zipfile.ZipFile(package) as archive:
                    definition_path = next(
                        name for name in archive.namelist() if name.endswith("/definition.json"))
                    definition = json.loads(archive.read(definition_path))["properties"]["definition"]
                data = environment()
                before_pages = copy.deepcopy(data["lists"]["Site Pages"])
                deployment = FaceliftSimulator(definition, data)
                deployment.run_name = "facelift1"
                deployment.payload = {"boolean": False}
                deployed_result = deployment.run()
                self.assertFalse(deployed_result.failed, deployed_result.failed[:12])

                restored = self.restore(data)
                self.assertFalse(restored.failed, restored.failed[:12])
                self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
                for actual, before in zip(data["lists"]["Site Pages"], before_pages):
                    for field in flow.PAGE_FIELDS:
                        self.assertEqual(actual.get(field), before.get(field))

    def test_parse_json_schema_excludes_power_automate_unsupported_keywords(self):
        for _, action in walk(restore.definition()["actions"]):
            if action["type"] == "ParseJson":
                def check(schema):
                    if isinstance(schema, dict):
                        self.assertFalse({"pattern", "patternProperties"} & schema.keys())
                        for value in schema.values():
                            check(value)
                    elif isinstance(schema, list):
                        for value in schema:
                            check(value)
                check(action["inputs"]["schema"])

    def test_restore_rejects_unsafe_identifiers_before_requests_or_writes(self):
        for field in ("list", "view"):
            with self.subTest(field=field):
                data = environment()
                self.assertFalse(run(data).failed)
                path = next(k for k in data["backup_files"] if k.endswith("presentation-before.json"))
                saved = json.loads(data["backup_files"][path])
                saved["libraries"][0][field]["Id"] = "a" * 35 + "'"
                data["backup_files"][path] = json.dumps(saved)
                data["calls"] = []
                sim = self.restore(data)
                self.assertTrue(sim.failed)
                self.assertTrue(any("Restore_Invalid_Identifiers" in failure for failure in sim.failed))
                self.assertFalse(any(c[0] == "POST" for c in data["calls"]))

    def restore(self, data, name="restore1", confirmed=True):
        return run(data, name, {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1",
                               "boolean": confirmed}, restoring=True)

    def test_default_preflight_is_read_only_and_all_conditions_are_designer_objects(self):
        data = environment()
        sim = run(data, payload={})
        self.assertFalse(sim.failed, sim.failed[:10])
        self.assertIn("Preflight_Report", sim.results)
        self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
        self.assertFalse(data["folders"])
        for definition in (flow.definition(), restore.definition()):
            for _, action in walk(definition["actions"]):
                if action["type"] == "If":
                    self.assertIsInstance(action["expression"], dict)
                    self.assertIn("and", action["expression"])

    def test_header_and_body_etags_and_json_text_binary_backups(self):
        for mode in ("ETag", "Etag", "etag", "body"):
            with self.subTest(mode=mode):
                data = environment()
                data["etag_header"] = mode
                data["body_etag"] = mode == "body"
                data["backup_response"] = {"ETag": "json", "Etag": "binary"}.get(mode, "text")
                sim = run(data)
                self.assertFalse(sim.failed, sim.failed[:10])
                self.assertEqual(data["web"]["SiteLogoUrl"], flow.LOGO_DEFAULT)
                self.assertNotIn("theme", data)

    def test_missing_etag_and_invalid_logo_leave_no_lock_or_writes(self):
        for payload, missing in (({}, True), ({"text": "/other/logo.png"}, False),
                                 ({"text": flow.LOGO_DEFAULT + "'/bad"}, False)):
            with self.subTest(payload=payload, missing=missing):
                data = environment()
                data["missing_etag"] = missing
                sim = run(data, payload={"boolean": False, **payload})
                self.assertTrue(sim.failed)
                self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
                self.assertFalse(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))

    def test_single_logo_input_is_used_for_read_write_and_verification(self):
        data = environment()
        path = portal.SITE_PATH + "/SiteAssets/CustomLogo.png"
        sim = run(data, payload={"text": path, "boolean": False})
        self.assertFalse(sim.failed, sim.failed[:10])
        self.assertEqual(data["web"]["SiteLogoUrl"], path)
        self.assertTrue(any(path in c[1] for c in data["calls"] if c[0] == "GET"))

    def test_title_layout_races_and_412_never_overwrite_human_edit(self):
        for action, field in (("Read_Locked_Page", "Title"),
                              ("Read_Current_Workspace", "Title"),
                              ("Read_Current_Workspace", "PageLayoutType"),
                              ("Read_Current_Workspace", "LayoutWebpartsContent")):
            with self.subTest(action=action, field=field):
                data = environment()
                data.update(edit_action=action, edit_field=field)
                sim = run(data)
                self.assertTrue(sim.failed)
                self.assertEqual(data["lists"]["Site Pages"][1][field], "human edit")
                self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
                if action == "Read_Locked_Page":
                    self.assertFalse(any(c[:2] == ("POST", "_api/web") for c in data["calls"]))
        data = environment()
        data["race_after_read"] = True
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"]["Site Pages"][1]["Title"], "racing human edit")

    def test_wrong_navigation_url_blocks_homepage_switch(self):
        data = environment()
        data["bad_nav_url"] = True
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")

    def test_late_failure_reports_actual_homepage_and_keeps_recovery_record(self):
        for action in ("Save_Activation_Observed", "Log_Facelift", "Release_Portal_Lock"):
            with self.subTest(action=action):
                data = environment()
                data["fail_action"] = action
                sim = run(data)
                self.assertTrue(sim.failed)
                details = sim.results["Failure_Recovery_Details"]["outputs"]
                self.assertEqual(details["actualHomepage"], "SitePages/ERP-Overview.aspx")
                self.assertEqual(details["status"], "FAILED_OR_PARTIAL_NOT_ROLLED_BACK")
                self.assertTrue(any(k.endswith("activation-ready.json") for k in data["backup_files"]))
                self.assertTrue(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))
                self.assertEqual(sim.terminated["runStatus"], "Failed")

    def test_restore_successfully_reverts_completed_or_partial_deployments(self):
        for stage in (None, "Apply_Site_Header", "Publish_Facelift_Page", "Create_Workspace_Navigation",
                      "Activate_New_Homepage", "Log_Facelift", "Release_Portal_Lock"):
            with self.subTest(stage=stage):
                data = environment()
                before = copy.deepcopy(data)
                if stage:
                    data["fail_action"] = stage
                deployment = run(data)
                self.assertEqual(bool(deployment.failed), bool(stage), deployment.failed[:8])
                data.pop("fail_action", None)
                restored = self.restore(data)
                self.assertFalse(restored.failed, restored.failed[:12])
                self.assertEqual(data["welcome"], before["welcome"])
                self.assertEqual(data["web"], before["web"])
                for actual, expected in zip(data["lists"]["Site Pages"], before["lists"]["Site Pages"]):
                    for key in flow.PAGE_FIELDS:
                        self.assertEqual(actual.get(key), expected.get(key))
                self.assertEqual(data["views"], before["views"])
                self.assertEqual(data["navigation"], before["navigation"])
                self.assertFalse(data["child_links"])
                self.assertFalse(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))
                for title in portal.EXISTING:
                    self.assertEqual(data["lists"][title], before["lists"][title])

    def test_restore_refuses_wrong_site_schema_folder_confirmation_or_lock_owner(self):
        for mode in ("site", "schema", "folder", "confirmation", "lock", "duplicate", "malformed"):
            with self.subTest(mode=mode):
                data = environment()
                self.assertFalse(run(data).failed)
                path = flow.BACKUP_ROOT + "/ERP-Facelift-facelift1/presentation-before.json"
                saved = json.loads(data["backup_files"][path])
                if mode in ("site", "schema"):
                    saved[mode] = "not this deployment"
                elif mode == "folder":
                    saved["run"] = "different-run"
                elif mode == "lock":
                    data["lists"][portal.CONTROL].append(
                        {"Id": 90, "Title": "PortalRunLock", "RunOwner": "other-run"})
                elif mode == "duplicate":
                    saved["pages"][0] = saved["pages"][1]
                elif mode == "malformed":
                    del saved["pages"][0]["page"]["Id"]
                data["backup_files"][path] = json.dumps(saved)
                data["calls"] = []
                sim = self.restore(data, confirmed=mode != "confirmation")
                self.assertTrue(sim.failed, mode)
                self.assertFalse(any(c[0] == "POST" for c in data["calls"]))

    def test_restore_preserves_later_human_edits_and_navigation_additions(self):
        for mode in ("page", "view", "web", "home", "menu", "nested-menu"):
            with self.subTest(mode=mode):
                data = environment()
                # Like the live workspace pages, this one is owned by its legacy canvas, not the
                # portal Description marker (marker pages hold only generated content).
                data["lists"]["Site Pages"][2]["Description"] = None
                self.assertFalse(run(data).failed)
                if mode == "page":
                    # A real human edit always advances the list-item version.
                    data["lists"]["Site Pages"][2].update(Title="new title", **{"odata.etag": '"99"'})
                elif mode == "view":
                    data["views"]["Documents"][0]["CustomFormatter"] = "new formatter"
                elif mode == "web":
                    data["web"]["HeaderLayout"] = 4
                elif mode == "home":
                    data["welcome"] = "SitePages/Other.aspx"
                elif mode == "menu":
                    data["child_links"].append({"Id": 987, "Title": "My new link", "Url": "/mine"})
                else:
                    data["child_links"][0]["Children"] = [{"Id": 987}]
                before = copy.deepcopy(data)
                data["calls"] = []
                sim = self.restore(data)
                self.assertTrue(sim.failed, mode)
                self.assertFalse(any(c[0] == "POST" for c in data["calls"]))
                self.assertEqual(data["web"], before["web"])
                self.assertEqual(data["lists"], before["lists"])
                self.assertEqual(data["child_links"], before["child_links"])

    def test_restore_page_race_uses_fresh_etag(self):
        data = environment()
        self.assertFalse(run(data).failed)
        data.update(edit_action="Read_Restore_Current_Page", edit_field="Title")
        sim = self.restore(data)
        self.assertTrue(sim.failed)
        self.assertEqual(data["lists"]["Site Pages"][1]["Title"], "human edit")
        self.assertTrue(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))

    def test_ambiguous_menu_create_stops_restore_before_any_writes(self):
        data = environment()
        data["ambiguous_action"] = "Create_Workspaces_Menu"
        self.assertTrue(run(data).failed)
        self.assertTrue(any(n["Title"] == "ERP Workspaces" for n in data["navigation"]))
        data.pop("ambiguous_action")
        data["calls"] = []
        sim = self.restore(data)
        self.assertTrue(sim.failed)
        self.assertFalse(any(c[0] == "POST" for c in data["calls"]))

    def test_restore_does_not_rewrite_unchanged_pages_or_views(self):
        data = environment()
        data["fail_action"] = "Apply_Site_Header"
        self.assertTrue(run(data).failed)
        data.pop("fail_action")
        data["calls"] = []
        sim = self.restore(data)
        self.assertFalse(sim.failed, sim.failed[:10])
        self.assertFalse(any(c[0] == "POST" and (
            "getbytitle('Site Pages')/items(" in c[1] or "/views(guid" in c[1]
        ) for c in data["calls"]))

    def test_failed_restore_persists_failure_details_and_can_be_rerun(self):
        data = environment()
        self.assertFalse(run(data).failed)
        data["fail_action"] = "Write_Restore_View"
        sim = self.restore(data)
        self.assertTrue(sim.failed)
        details = sim.results["Restore_Failure_Details"]["outputs"]
        self.assertEqual(details["actualHomepage"], "SitePages/ERP-Overview.aspx")
        self.assertTrue(any(k.endswith("restore-failed-restore1.json") for k in data["backup_files"]))
        self.assertEqual(sim.terminated["runStatus"], "Failed")
        self.assertEqual(next(r for r in data["lists"][portal.CONTROL]
                              if r["Title"] == "PortalRunLock")["RunOwner"], "facelift1")
        data.pop("fail_action")
        rerun = self.restore(data, name="restore2")
        self.assertFalse(rerun.failed, rerun.failed[:12])
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
        self.assertFalse(any(r["Title"] == "PortalRunLock" for r in data["lists"][portal.CONTROL]))

    def test_both_packages_have_unique_actions_and_guarded_page_writes(self):
        for definition in (flow.definition(), restore.definition()):
            pairs = list(walk(definition["actions"]))
            names = {n for n, _ in pairs}
            self.assertEqual(len(names), len(pairs))
            for name, action in pairs:
                if action["type"] != "OpenApiConnection":
                    continue
                params = action["inputs"]["parameters"]
                self.assertEqual(params["dataset"], portal.ERP_SITE)
                if params["parameters/method"] == "POST":
                    self.assertEqual(action["inputs"]["retryPolicy"], {"type": "none"})
                    if params["parameters/uri"].endswith("/ValidateUpdateListItem"):
                        # Description-only system update after a verified write (no ETag, no new version).
                        body = params["parameters/body"]
                        self.assertTrue(body["bNewDocumentUpdate"], name)
                        self.assertEqual([v["FieldName"] for v in body["formValues"]], ["Description"], name)
                    elif "getbytitle('Site Pages')/items(" in params["parameters/uri"]:
                        self.assertNotEqual(params["parameters/headers"]["IF-MATCH"], "*", name)

    def test_restore_accepts_backups_where_sharepoint_omits_null_fields(self):
        # Tenant v1.1.2 backup: pages without Description and views without CustomFormatter.
        import build_erp_facelift_restore_v113r1 as r1
        r1_path = r1.build()

        def load(path):
            with zipfile.ZipFile(path) as archive:
                name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                return json.loads(archive.read(name))["properties"]["definition"]

        cases = (("current", flow.definition(), restore.definition()),
                 ("1.1.3-r1", load(ROOT / "packages/releases/ERP_Site_Facelift_v1.1.3.zip"), load(r1_path)))
        for label, deploy_definition, restore_definition in cases:
            for stage in (None, "Publish_Facelift_Page"):
                with self.subTest(restore=label, stage=stage):
                    data = environment()
                    data["omit_nulls"] = True
                    for row in data["lists"]["Site Pages"][1:]:
                        row["Description"] = None
                    for views in data["views"].values():
                        for view in views:
                            if view.get("CustomFormatter") == "":
                                view["CustomFormatter"] = None
                    before = copy.deepcopy(data)
                    if stage:
                        data["fail_action"] = stage
                    deployment = FaceliftSimulator(deploy_definition, data)
                    deployment.run_name = "facelift1"
                    deployment.payload = {"boolean": False}
                    self.assertEqual(bool(deployment.run().failed), bool(stage))
                    data.pop("fail_action", None)
                    backup = json.loads(next(
                        v for k, v in data["backup_files"].items() if k.endswith("presentation-before.json")))
                    self.assertNotIn("Description", backup["pages"][1]["page"])
                    self.assertTrue(any("CustomFormatter" not in item["view"] for item in backup["libraries"]))
                    restoring = FaceliftSimulator(restore_definition, data)
                    restoring.run_name = "restore1"
                    restoring.payload = {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1", "boolean": True}
                    restored = restoring.run()
                    self.assertFalse(restored.failed, restored.failed[:12])
                    self.assertEqual(data["welcome"], before["welcome"])
                    self.assertEqual(data["web"], before["web"])
                    # A missing formatter is restored as "" (no formatting); SharePoint treats both alike.
                    self.assertEqual(blank_formatters(data["views"]), blank_formatters(before["views"]))
                    for actual, expected in zip(data["lists"]["Site Pages"], before["lists"]["Site Pages"]):
                        for key in flow.PAGE_FIELDS:
                            self.assertEqual(actual.get(key), expected.get(key))

    def test_restore_v113_r1_changes_only_null_field_requirements(self):
        import build_erp_facelift_restore_v113r1 as r1
        r1.build()
        with zipfile.ZipFile(ROOT / "packages/releases/ERP_Site_Facelift_Restore_v1.1.3.zip") as original, \
                zipfile.ZipFile(r1.TARGET) as patched:
            self.assertEqual(original.namelist(), patched.namelist())
            for name in original.namelist():
                expected = json.loads(original.read(name))
                if name.endswith("/definition.json"):
                    expected = r1.patch_definition(expected)
                elif name == "manifest.json":
                    expected["details"]["description"] = "ERP Site Facelift Restore 1.1.3-r1 - presentation only"
                self.assertEqual(json.loads(patched.read(name)), expected, name)

    def tenant_restore(self, deploy_definition, restore_definition, stage=None, human=False, restore_fail=None,
                       legacy=False, restore_modes=None):
        """Deploy then restore with SharePoint's publish-time re-encoding, ETag bumps and omitted nulls."""
        modes = ("publish_normalizes", "publish_encodes_urls", "publish_bumps_etag", "publish_reserializes",
                 "publish_regenerates_description")
        data = environment()
        data["omit_nulls"] = True
        for index, row in enumerate(data["lists"]["Site Pages"]):
            row["odata.etag"] = f'"guid-{index},2"'
            row["CanvasContent1"] = row["CanvasContent1"].replace(":", "&#58;").replace(
                "{", "&#123;").replace("}", "&#125;")
            # As in the real backup, only the portal-generated Overview keeps a Description.
            if index > 1:
                row["Description"] = None
        for views in data["views"].values():
            for view in views:
                if view.get("CustomFormatter") == "":
                    view["CustomFormatter"] = None
        data.update(dict.fromkeys(modes, True))
        # As live on 2025-10-20/21: publish puts back SharePoint's stored page description, discarding
        # a Description sent with the canvas MERGE.
        data["publish_resyncs_description"] = "NESSCO | HOUSTON OPERATIONS ERP Command Center (auto text)"
        before = copy.deepcopy(data)
        if stage:
            data["fail_action"] = stage
        deployment = FaceliftSimulator(deploy_definition, data)
        deployment.run_name = "facelift1"
        deployment.payload = {"boolean": False}
        # Pre-v1.1.7 deployments stop at canvas verification when SharePoint URL-encodes spaces,
        # leaving the partial apply the restore must undo.
        self.assertEqual(bool(deployment.run().failed), bool(stage) or legacy)
        data.pop("fail_action", None)
        data.update(restore_modes or {})
        if human:
            row = data["lists"]["Site Pages"][2]
            head, _, count = row["odata.etag"].strip('"').rpartition(",")
            row.update(Title="Human title", **{"odata.etag": f'"{head},{int(count) + 3}"'})
        payload = {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1", "boolean": True}
        if restore_fail:
            data["fail_action"] = restore_fail
            first = FaceliftSimulator(restore_definition, data)
            first.run_name, first.payload = "restore0", payload
            self.assertTrue(first.run().failed)
            data.pop("fail_action")
        start = len(data["calls"])
        restoring = FaceliftSimulator(restore_definition, data)
        restoring.run_name, restoring.payload = "restore1", payload
        return before, data, restoring.run(), [c for c in data["calls"][start:] if c[0] == "POST"]

    def assert_restored(self, before, data, result):
        self.assertFalse(result.failed, result.failed[:12])
        self.assertEqual(data["welcome"], before["welcome"])
        self.assertEqual(data["web"], before["web"])
        self.assertEqual(data["navigation"], before["navigation"])
        self.assertEqual(blank_formatters(data["views"]), blank_formatters(before["views"]))
        # SharePoint stores an empty Description as blank (null); "%20" and " " are the same URL.
        canon = lambda value: (value or None) if not isinstance(value, str) else value.replace("%20", " ") or None
        for actual, expected in zip(data["lists"]["Site Pages"], before["lists"]["Site Pages"]):
            for key in flow.PAGE_FIELDS:
                self.assertEqual(canon(actual.get(key)), canon(expected.get(key)), (expected["Title"], key))

    def hardened_cases(self):
        import build_erp_facelift_restore_v113r2 as r2
        r2.build()

        def load(path):
            with zipfile.ZipFile(path) as archive:
                name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
                return json.loads(archive.read(name))["properties"]["definition"]

        return (("1.1.3-r2", load(ROOT / "packages/releases/ERP_Site_Facelift_v1.1.3.zip"), load(r2.TARGET), True),
                ("current", flow.definition(), restore.definition(), False))

    def test_hardened_restores_undo_tenant_transformed_deployments_and_reruns(self):
        for label, deploy_definition, restore_definition, legacy in self.hardened_cases():
            for stage in (None, "Publish_Facelift_Page", "Activate_New_Homepage"):
                with self.subTest(restore=label, stage=stage):
                    self.assert_restored(*self.tenant_restore(deploy_definition, restore_definition, stage, legacy=legacy)[:3])
            # The legacy partial apply stops before formatting views, so it has no view to restore.
            # Read_Restored_Page: the live failure, a page restored except its Description, then rerun.
            for fail in ("Publish_Restored_Page", "Read_Restored_Page", "Write_Restore_Web") + (
                    () if legacy else ("Write_Restore_View",)):
                with self.subTest(restore=label, rerun_after=fail):
                    self.assert_restored(*self.tenant_restore(
                        deploy_definition, restore_definition, restore_fail=fail, legacy=legacy)[:3])

    def test_hardened_restores_list_every_preflight_problem_before_any_write(self):
        for label, deploy_definition, restore_definition, legacy in self.hardened_cases():
            with self.subTest(restore=label):
                _, data, result, writes = self.tenant_restore(
                    deploy_definition, restore_definition, human=True, legacy=legacy)
                self.assertTrue(result.failed)
                self.assertEqual(writes, [])
                problems = result.results["Restore_Preflight_Problems"]["outputs"]
                page = data["lists"]["Site Pages"][2]["FileLeafRef"]
                self.assertEqual(len(problems), 1, problems)
                self.assertIn(page, problems[0])
                self.assertIn("title", problems[0])

    def test_hardened_packages_sync_description_after_publish_and_stop_readably(self):
        import build_erp_facelift_restore_v113r2 as r2
        r2.build()
        with zipfile.ZipFile(r2.TARGET) as archive:
            name = next(n for n in archive.namelist() if n.endswith("/definition.json"))
            archived = json.loads(archive.read(name))["properties"]["definition"]
        for label, definition in (("1.1.3-r2", archived), ("restore", restore.definition()),
                                  ("facelift", flow.definition())):
            with self.subTest(package=label):
                text = json.dumps(definition)
                self.assertNotIn("@int('PORTAL STOP", text)
                self.assertNotIn("@int(concat('PORTAL STOP", text)
                self.assertIn("ValidateUpdateListItem", text)
                self.assertIn('"bNewDocumentUpdate": true', text)
                names = [name for name, _ in walk(definition["actions"])]
                self.assertEqual(len(names), len(set(names)))

                def check_structure(actions, depth=1):
                    self.assertLessEqual(depth, 8)
                    for name, action in actions.items():
                        self.assertLessEqual(len(name), 80)
                        self.assertLessEqual(set(action.get("runAfter", {})), set(actions))
                        if action["type"] == "If":
                            self.assertIsInstance(action["expression"], dict)
                        if isinstance(action.get("inputs"), str) and action["inputs"].startswith("@json(outputs("):
                            details = name + "_Details"
                            self.assertIn(details, actions)
                            self.assertEqual(action["runAfter"].get(details), ["Succeeded"])
                        for nested in (action.get("actions"), action.get("else", {}).get("actions")):
                            if nested:
                                check_structure(nested, depth + 1)

                check_structure(definition["actions"])
        pages = archived["actions"]["Restore_Presentation"]["actions"]["Restore_Workspaces"]["actions"]
        changed = pages["Restore_Changed_Page"]
        for action in (changed, changed["actions"]["Verify_Restored_Page"]):
            self.assertNotIn("Description", action["expression"]["and"][0]["equals"][0])
        self.assertEqual(pages["Restore_Page_Description"]["runAfter"], {"Restore_Changed_Page": ["Succeeded"]})
        def find(actions, wanted):
            for key, action in actions.items():
                if key == wanted:
                    return action
                for nested in (action.get("actions"), action.get("else", {}).get("actions")):
                    found = nested and find(nested, wanted)
                    if found:
                        return found

        verify = find(flow.definition()["actions"], "Verify_Migrated_Canvas")
        self.assertNotIn("Description", verify["expression"]["and"][0]["equals"][0])

    def test_description_repair_failures_are_warnings_but_page_state_remains_mandatory(self):
        prefix = "Metadata_Repair"
        readback = prefix + "_Readback"
        verify = (f"@and(equals(body('{readback}')?['Title'],'Home'),"
                  f"equals(body('{readback}')?['CanvasContent1'],'original'),"
                  f"equals(body('{readback}')?['File']?['Level'],1),"
                  f"equals(body('{readback}')?['File']?['CheckOutType'],2))")
        actions = {
            "Initialize_Warnings": portal.init("PresentationWarnings", "array", []),
            "Ready": flow.compose("Verified presentation", after=("Initialize_Warnings",)),
        }
        flow.sync_description(actions, prefix, "Ready", "1", "'Saved description'",
                              "'CollabHome.aspx'", verify)
        actions["Continue"] = flow.compose("Done", after=(prefix,))
        definition = portal.manual(flow.finalize(actions))
        cases = (
            ({}, True, False),
            ({"fail_action": prefix + "_Read"}, True, True),
            ({"fail_action": prefix + "_Update"}, True, True),
            ({"timeout_action": prefix + "_Read"}, True, True),
            ({"timeout_action": prefix + "_Update"}, True, True),
            ({"description_field_error": True}, True, True),
            ({"description_update_ignored": True}, True, True),
            ({"description_response_missing": True}, True, True),
            ({"description_response_verbose": True}, True, False),
            ({"description_update_drafts": True}, False, False),
            ({"description_update_checkout": True}, False, False),
            ({"description_update_corrupts": True}, False, False),
            ({"fail_action": readback}, False, False),
        )
        for modes, proceeds, warns in cases:
            with self.subTest(modes=modes):
                data = environment()
                data.update(modes)
                sim = FaceliftSimulator(definition, data).run()
                self.assertEqual(sim.results[prefix]["status"], "Succeeded" if proceeds else "Failed")
                self.assertEqual("Continue" in sim.results, proceeds)
                self.assertEqual(bool(sim.variables["PresentationWarnings"]), warns)
                for warning in sim.variables["PresentationWarnings"]:
                    self.assertEqual(warning["page"], "CollabHome.aspx")
                if modes.get("description_field_error"):
                    warning = next(w for w in sim.variables["PresentationWarnings"] if "response" in w)
                    self.assertTrue(warning["response"]["value"][0]["HasException"])
                if modes.get("description_update_ignored"):
                    self.assertTrue(any("did not retain" in w["message"]
                                        for w in sim.variables["PresentationWarnings"]))
                if not proceeds:
                    self.assertEqual(sim.results[prefix]["status"], "Failed")

    def test_shipped_restores_persist_metadata_warnings_and_finish_safely(self):
        for label, deploy_definition, restore_definition, legacy in self.hardened_cases():
            with self.subTest(package=label):
                _, data, result, _ = self.tenant_restore(
                    deploy_definition, restore_definition, legacy=legacy,
                    restore_modes={"fail_action": "Restore_Page_Description_Read"})
                self.assertEqual(result.results["Restore_Presentation"]["status"], "Succeeded", result.failed)
                self.assertIn("Release_Restore_Lock", result.results)
                complete = next(json.loads(content) for path, content in data["backup_files"].items()
                                if "/restore-complete-" in path)
                self.assertTrue(complete["warnings"])
                self.assertEqual(complete["status"], "RESTORED_WITH_WARNINGS")
                self.assertTrue(any(w["stage"] == "Restore_Page_Description" for w in complete["warnings"]))
                self.assertEqual(data["lists"]["Site Pages"][1]["File"]["Level"], 1)

    def test_shipped_restores_block_nonstandard_publishing_before_any_write(self):
        for label, deploy_definition, restore_definition, legacy in self.hardened_cases():
            for field in ("EnableModeration", "ForceCheckout"):
                with self.subTest(package=label, field=field):
                    # Deploy normally, then change the publishing policy before the restore.
                    data = environment()
                    deployment = FaceliftSimulator(deploy_definition, data)
                    deployment.run_name, deployment.payload = "facelift1", {"boolean": False}
                    deployment.run()
                    data["meta"]["Site Pages"][field] = True
                    start = len(data["calls"])
                    sim = FaceliftSimulator(restore_definition, data)
                    sim.run_name = "restore1"
                    sim.payload = {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1", "boolean": True}
                    sim.run()
                    self.assertEqual(sim.results["Require_Restore_Standard_Publishing"]["status"], "Failed")
                    self.assertFalse(any(method == "POST" for method, _, _ in data["calls"][start:]))

    def test_shipped_restores_can_rerun_after_journal_or_lock_release_failure(self):
        for label, deploy_definition, restore_definition, legacy in self.hardened_cases():
            for failure in ("Save_Restore_Complete", "Release_Restore_Lock"):
                with self.subTest(package=label, failure=failure):
                    self.assert_restored(*self.tenant_restore(
                        deploy_definition, restore_definition, legacy=legacy, restore_fail=failure)[:3])

    def test_failure_logging_still_terminates_when_recovery_home_read_fails(self):
        for label, deploy_definition, restore_definition, legacy in self.hardened_cases():
            with self.subTest(package=label):
                _, _, result, _ = self.tenant_restore(
                    deploy_definition, restore_definition, legacy=legacy,
                    restore_modes={"fail_actions": ("Write_Restore_Web", "Read_Failed_Restore_Home",
                                                   "Save_Restore_Failure")})
                self.assertEqual(result.terminated["runStatus"], "Failed")
                self.assertIn("RESTORE_FAILED_OR_PARTIAL", result.terminated["runError"]["message"])

    def test_restore_v113_r2_is_r1_plus_shared_hardening(self):
        import build_erp_facelift_restore_v113r2 as r2
        r2.build()
        with zipfile.ZipFile(ROOT / "packages/releases/ERP_Site_Facelift_Restore_v1.1.3.zip") as original, \
                zipfile.ZipFile(r2.TARGET) as patched:
            self.assertEqual(original.namelist(), patched.namelist())
            for name in original.namelist():
                expected = json.loads(original.read(name))
                if name.endswith("/definition.json"):
                    expected = r2.patch_definition(expected)
                elif name == "manifest.json":
                    expected["details"]["description"] = "ERP Site Facelift Restore 1.1.3-r2 - presentation only"
                self.assertEqual(json.loads(patched.read(name)), expected, name)

    def test_restore_package_matches_generator(self):
        with zipfile.ZipFile(ROOT / "packages/releases" / f"ERP_Site_Facelift_Restore_v{flow.VERSION}.zip") as archive:
            path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
            packaged = json.loads(archive.read(path))
            self.assertEqual(packaged["properties"]["definition"], restore.definition())
            self.assertEqual(packaged["properties"]["displayName"], restore.NAME)
            self.assertEqual(len(packaged["properties"]["connectionReferences"]), 1)
            self.assertIn(flow.VERSION, json.loads(archive.read("manifest.json"))["details"]["description"])


if __name__ == "__main__":
    unittest.main()
