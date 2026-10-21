"""Regression cases for read-only preflight, realistic responses and recovery."""

import copy
import json
import unittest
import zipfile

from test_erp_facelift_flow import ROOT, environment, flow, portal, restore, run, walk


class FaceliftRecoveryTests(unittest.TestCase):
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
                self.assertFalse(run(data).failed)
                if mode == "page":
                    data["lists"]["Site Pages"][1]["Title"] = "new title"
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

    def test_failed_restore_persists_failure_details_and_protects_its_new_lock(self):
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
                              if r["Title"] == "PortalRunLock")["RunOwner"], "restore1")
        data.pop("fail_action")
        data["calls"] = []
        self.assertTrue(self.restore(data, name="restore2").failed)
        self.assertFalse(any(c[0] == "POST" for c in data["calls"]))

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
                    if "getbytitle('Site Pages')/items(" in params["parameters/uri"]:
                        self.assertNotEqual(params["parameters/headers"]["IF-MATCH"], "*", name)

    def test_restore_package_matches_generator(self):
        with zipfile.ZipFile(ROOT / f"ERP_Site_Facelift_Restore_v{flow.VERSION}.zip") as archive:
            path = next(n for n in archive.namelist() if n.endswith("/definition.json"))
            packaged = json.loads(archive.read(path))
            self.assertEqual(packaged["properties"]["definition"], restore.definition())
            self.assertEqual(packaged["properties"]["displayName"], restore.NAME)
            self.assertEqual(len(packaged["properties"]["connectionReferences"]), 1)
            self.assertIn(flow.VERSION, json.loads(archive.read("manifest.json"))["details"]["description"])


if __name__ == "__main__":
    unittest.main()
