"""Execute the native facelift installer against a bounded PnP presentation mock."""

import base64
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import build_erp_site_facelift as facelift
import build_erp_portal as portal


class FaceliftContractTests(unittest.TestCase):
    def test_installer_is_self_contained_and_matches_source(self):
        script = (ROOT / "powershell" / "ERP Site Facelift.ps1").read_text()
        self.assertEqual(script, facelift.installer())
        self.assertNotIn("__CONTRACT__", script)
        spec = facelift.contract()
        self.assertEqual(spec["site"], portal.ERP_SITE)
        self.assertEqual(len(spec["pages"]), len(portal.pages()))
        self.assertEqual({p["name"] for p in spec["pages"]},
                         {f"ERP-{p['slug']}.aspx" for p in portal.pages()})
        for link in spec["navigation"]:
            self.assertIn(link["page"], {p["name"] for p in spec["pages"]})
        self.assertEqual(spec["theme"]["palette"]["themePrimary"], portal.NAVY)
        self.assertNotIn("rowFormatter", spec["rowFormat"])
        private_page = next(p for p in spec["pages"] if p["list"] == "ERP Employee Directory")
        self.assertIn("Restricted holding area", private_page["description"])
        self.assertIn("no importer is connected", private_page["description"])


@unittest.skipUnless(shutil.which("pwsh"), "PowerShell unavailable")
class FaceliftExecutionTests(unittest.TestCase):
    def execute(self, scenario):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "logo.png").write_bytes(base64.b64decode(
                "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jRZkAAAAASUVORK5CYII="))
            result = subprocess.run([
                "pwsh", "-NoProfile", "-File", str(ROOT / "tests/harness/site_facelift_simulator.ps1"),
                "-Installer", str(ROOT / "powershell" / "ERP Site Facelift.ps1"),
                "-WorkingDirectory", tmp, "-Scenario", scenario,
            ], text=True, capture_output=True, timeout=90)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            data = json.loads((directory / "result.json").read_text(encoding="utf-8-sig"))
            backups = list(directory.glob("*/before.json"))
            data["backups"] = [json.loads(p.read_text(encoding="utf-8-sig")) for p in backups]
            return data

    def test_success_backups_before_activation_and_preserves_library_semantics(self):
        data = self.execute("success")
        self.assertIsNone(data["Error"], data["Error"])
        self.assertEqual(data["Homepage"], facelift.contract()["homepage"])
        self.assertIsNone(data["Lock"])
        self.assertEqual(data["Logo"], portal.LOGO_PATH)
        self.assertEqual(data["Writes"][-2:], ["homepage", "lock-release"])
        views = data["LibraryViews"]
        self.assertEqual(len(views), 1)
        self.assertTrue(views[0]["DefaultView"])
        self.assertEqual(views[0]["ViewFields"], ["DocIcon", "LinkFilename", "Modified"])
        self.assertEqual(views[0]["ViewQuery"], "<OrderBy><FieldRef Name='Modified'/></OrderBy>")
        self.assertEqual(views[0]["Scope"], "DefaultValue")
        self.assertEqual(views[0]["RowLimit"], 30)
        self.assertTrue(views[0]["Paged"])
        self.assertEqual(json.loads(views[0]["CustomFormatter"]), facelift.contract()["rowFormat"])
        self.assertEqual(len(data["Page"]["Sections"]), 4)
        self.assertEqual(data["Page"]["Sections"][0]["Emphasis"], 3)
        self.assertEqual(len(data["Page"]["Controls"]), 7)
        self.assertEqual(data["backups"][0]["WelcomePage"], "SitePages/CollabHome.aspx")
        self.assertTrue(all(p["CanvasContent1"] == "prior-canvas" for p in data["backups"][0]["Pages"]))

    def test_whatif_has_no_tenant_writes_and_no_backup_creation(self):
        data = self.execute("whatif")
        self.assertIsNone(data["Error"], data["Error"])
        self.assertEqual(data["Writes"], [])
        self.assertEqual(data["backups"], [])
        self.assertEqual(data["Homepage"], "SitePages/CollabHome.aspx")

    def test_preflight_conflicts_do_not_change_site(self):
        for scenario in ("locked", "conflict", "wrong-site", "approval", "draft", "checkout"):
            with self.subTest(scenario=scenario):
                data = self.execute(scenario)
                self.assertIsNotNone(data["Error"])
                self.assertEqual(data["Writes"], [])
                self.assertEqual(data["backups"], [])

    def test_page_failure_retains_lock_and_does_not_switch_homepage(self):
        data = self.execute("fail-page")
        self.assertIn("Injected publishing failure", data["Error"])
        self.assertIsNotNone(data["Lock"])
        self.assertNotIn("homepage", data["Writes"])
        self.assertEqual(data["Homepage"], "SitePages/CollabHome.aspx")
        self.assertEqual(len(data["backups"]), 1)

    def test_restore_resets_homepage_header_defaults_and_only_created_navigation(self):
        data = self.execute("restore")
        self.assertIsNone(data["Error"], data["Error"])
        self.assertEqual(data["Homepage"], "SitePages/CollabHome.aspx")
        self.assertEqual(data["Logo"], "old-logo")
        self.assertIsNone(data["Lock"])
        self.assertEqual(data["Nodes"], [])
        self.assertEqual(len(data["LibraryViews"]), 1)
        self.assertTrue(data["LibraryViews"][0]["DefaultView"])
        self.assertEqual(data["LibraryViews"][0]["CustomFormatter"], "")

    def test_backup_failure_prevents_branding_and_retains_visible_lock(self):
        data = self.execute("fail-backup")
        self.assertIn("Injected backup failure", data["Error"])
        self.assertEqual(data["Writes"], ["lock-acquire"])
        self.assertIsNotNone(data["Lock"])

    def test_custom_library_presentation_is_not_overwritten(self):
        data = self.execute("custom-library")
        self.assertIsNone(data["Error"], data["Error"])
        self.assertEqual(json.loads(data["LibraryViews"][0]["CustomFormatter"]),
                         {"additionalRowClass": "custom-owner-style"})

    def test_repeated_deployment_stops_without_duplicating_menu_or_writing(self):
        data = self.execute("repeat")
        self.assertIn("ERP Workspaces navigation already exists", data["Error"])
        self.assertEqual(len(data["Writes"]), data["FirstRunWrites"])
        self.assertEqual(len(data["Nodes"]), 1)

    def test_restore_refuses_another_runs_lock_before_writes(self):
        data = self.execute("restore-other-lock")
        self.assertIn("different run owns", data["Error"])
        self.assertEqual(len(data["Writes"]), data["FirstRunWrites"])
        self.assertEqual(data["Lock"]["RunOwner"], "different-run")


if __name__ == "__main__":
    unittest.main()
