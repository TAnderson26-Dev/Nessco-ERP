"""Tenant-shaped publishing, response projection, and late-stage regressions."""

import json
import unittest

from test_erp_facelift_flow import environment, flow, run


class DownstreamFaceliftTests(unittest.TestCase):
    def restore(self, data):
        return run(data, "restore1", {"text": flow.BACKUP_ROOT + "/ERP-Facelift-facelift1",
                                     "boolean": True}, restoring=True)

    def test_publish_normalization_and_projected_metadata_responses_restore_successfully(self):
        data = environment()
        data.update(publish_normalizes=True, response_metadata=True)
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:12])
        sim = self.restore(data)
        self.assertFalse(sim.failed, sim.failed[:12])
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")

    def test_journals_are_serialized_json_file_content(self):
        data = environment()
        self.assertFalse(run(data).failed)
        self.assertFalse(self.restore(data).failed)
        self.assertGreaterEqual(len(data["backup_files"]), 5)
        for path, content in data["backup_files"].items():
            self.assertIsInstance(content, str, path)
            self.assertIsInstance(json.loads(content), dict, path)

    def test_publish_200_without_published_state_blocks_homepage(self):
        data = environment()
        data["publish_stays_draft"] = True
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
        self.assertTrue(any("Migrated_Canvas_Mismatch" in failure for failure in sim.failed))

    def test_publish_field_loss_or_content_edit_is_not_hidden_by_normalization(self):
        for key in ("Title", "CanvasContent1", "LayoutWebpartsContent", "PageLayoutType"):
            with self.subTest(key=key):
                data = environment()
                data["publish_corrupts"] = key
                sim = run(data)
                self.assertTrue(sim.failed)
                self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")

    def test_publish_description_loss_is_repaired_not_fatal(self):
        # Publish re-syncs Description from SharePoint's stored page description; the facelift
        # re-applies the saved one as a no-version system update instead of stopping part way.
        data = environment()
        before = {row["Id"]: row["Description"] for row in data["lists"]["Site Pages"]}
        data["publish_corrupts"] = "Description"
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:5])
        for row in data["lists"]["Site Pages"]:
            if row["Description"] != before[row["Id"]]:
                self.assertEqual(row["Description"], "unexpected published content")
                self.assertFalse(before[row["Id"]])
        self.assertTrue(any(c[1].endswith("/ValidateUpdateListItem") for c in data["calls"]))

    def test_restore_allows_generated_description_on_previously_blank_pages(self):
        data = environment()
        for page in data["lists"]["Site Pages"]:
            if page["FileLeafRef"].startswith("ERP-"):
                page["Description"] = None
        data["publish_corrupts"] = "Description"
        self.assertFalse(run(data).failed)
        sim = self.restore(data)
        self.assertFalse(sim.failed, sim.failed[:5])
        self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")
        complete = sim.results["Save_Restore_Complete_Content"]["outputs"]
        self.assertTrue(any(w["stage"] == "Restore_Description_Preflight" for w in complete["warnings"]))

    def test_tenant_url_readback_variants_do_not_stop_after_migration(self):
        for mode, warned in (({"logo_readback": "lower", "nav_readback_lower": True}, False),
                             ({"logo_readback": "group"}, True)):
            with self.subTest(mode=mode):
                data = environment()
                data.update(mode)
                if mode.get("logo_readback") == "group":
                    # The live group-connected site reports its original logo as the group image.
                    data["web"]["SiteLogoUrl"] = ("/sites/houstonoperationserp/_api/groupservice/"
                                                  "getgroupimage?id='1b657069'&hash=0")
                sim = run(data)
                self.assertEqual(sim.results["Apply_Or_Preflight"]["status"], "Succeeded", sim.failed)
                self.assertEqual(data["welcome"], "SitePages/ERP-Overview.aspx")
                observed = next(json.loads(text) for path, text in data["backup_files"].items()
                                if path.endswith("/activation-observed.json"))
                stages = [w.get("stage") for w in observed["warnings"]]
                self.assertEqual("Check_Site_Logo" in stages, warned, observed["warnings"])
                self.assertEqual(observed["state"],
                                 "HOMEPAGE_VERIFIED_WITH_WARNINGS" if warned else "HOMEPAGE_VERIFIED")
                sim = self.restore(data)
                self.assertFalse(sim.failed, sim.failed[:8])
                self.assertEqual(data["welcome"], "SitePages/CollabHome.aspx")

    def test_facelift_continues_with_persisted_description_warnings(self):
        for mode in ({"fail_action": "Keep_Workspace_Description_Read"},
                     {"description_field_error": True}):
            with self.subTest(mode=mode):
                data = environment()
                data.update(mode, publish_resyncs_description="SharePoint auto text")
                sim = run(data)
                self.assertEqual(sim.results["Apply_Or_Preflight"]["status"], "Succeeded", sim.failed)
                self.assertIn("Release_Portal_Lock", sim.results)
                observed = next(json.loads(text) for path, text in data["backup_files"].items()
                                if path.endswith("/activation-observed.json"))
                self.assertEqual(observed["state"], "HOMEPAGE_VERIFIED_WITH_WARNINGS")
                self.assertTrue(observed["warnings"])

    def test_metadata_state_changes_block_facelift_and_restore_completion(self):
        for restoring in (False, True):
            with self.subTest(restoring=restoring):
                data = environment()
                if restoring:
                    self.assertFalse(run(data).failed)
                data.update(description_update_drafts=True, publish_resyncs_description="SharePoint auto text")
                sim = self.restore(data) if restoring else run(data)
                self.assertTrue(sim.failed)
                self.assertNotIn("Save_Restore_Complete" if restoring else "Activate_New_Homepage", sim.results)
                self.assertNotIn("Release_Restore_Lock" if restoring else "Release_Portal_Lock", sim.results)

    def test_facelift_failure_details_survive_recovery_read_failure(self):
        data = environment()
        data["fail_actions"] = ("Apply_Site_Header", "Failure_Live_Homepage")
        sim = run(data)
        self.assertEqual(sim.terminated["runStatus"], "Failed")
        self.assertIn("FAILED_OR_PARTIAL_NOT_ROLLED_BACK", sim.terminated["runError"]["message"])

    def test_homepage_changed_late_is_not_overwritten(self):
        data = environment()
        data["edit_home_action"] = "Read_Home_Before_Activation"
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertEqual(data["welcome"], "SitePages/OwnerSelected.aspx")
        self.assertFalse(any(c[:2] == ("POST", "_api/web/RootFolder") for c in data["calls"]))

    def test_stale_view_preflight_blocks_branding(self):
        data = environment()
        data["edit_view_action"] = "Read_Locked_View_Format"
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertFalse(any(c[:2] == ("POST", "_api/web") for c in data["calls"]))
        self.assertEqual(data["views"]["Documents"][0]["CustomFormatter"], "later owner formatter")

    def test_late_navigation_change_cannot_create_duplicate_menu(self):
        data = environment()
        data["edit_navigation_action"] = "Read_Navigation_Before_Menu"
        sim = run(data)
        self.assertTrue(sim.failed)
        self.assertEqual(len([n for n in data["navigation"] if n["Title"] == "ERP Workspaces"]), 1)
        self.assertFalse(any(c[:2] == ("POST", "_api/web/Navigation/QuickLaunch") for c in data["calls"]))

    def test_directory_urls_are_encoded_before_publish_without_encoding_link_text(self):
        data = environment()
        data["publish_encodes_links"] = True
        data["meta"]["Documents"]["RootFolder"]["ServerRelativeUrl"] = flow.portal.SITE_PATH + "/Shared Documents"
        data["views"]["Documents"][0]["ServerRelativeUrl"] = (
            flow.portal.SITE_PATH + "/Shared Documents/Forms/All Items.aspx")
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:12])
        canvas = data["lists"]["Site Pages"][1]["CanvasContent1"]
        self.assertIn("/Shared%20Documents/Forms/All%20Items.aspx", canvas)
        self.assertIn(">Documents</a>", canvas)
        self.assertFalse(self.restore(data).failed)

    def test_current_restore_rejects_v112_backup_before_writes(self):
        data = environment()
        data["views"]["Documents"][0]["ServerRelativeUrl"] = (
            flow.portal.SITE_PATH + "/Shared Documents/Forms/All Items.aspx")
        data["publish_encodes_links"] = True
        sim = run(data)
        self.assertFalse(sim.failed, sim.failed[:12])
        path = next(k for k in data["backup_files"] if k.endswith("presentation-before.json"))
        backup = json.loads(data["backup_files"][path])
        backup["version"] = "1.1.2"
        backup["directory"] = backup["directory"].replace("%20", " ")
        data["backup_files"][path] = json.dumps(backup)
        data["calls"] = []
        restored = self.restore(data)
        self.assertTrue(restored.failed)
        self.assertTrue(any("Incompatible_Restore_Backup" in failure for failure in restored.failed))
        self.assertFalse(any(call[0] == "POST" for call in data["calls"]))

    def test_restore_also_rejects_success_shaped_draft_publish(self):
        data = environment()
        self.assertFalse(run(data).failed)
        data["publish_stays_draft"] = True
        sim = self.restore(data)
        self.assertTrue(sim.failed)
        self.assertTrue(any("Restore_Page_Readback_Failed" in failure for failure in sim.failed))


if __name__ == "__main__":
    unittest.main()
