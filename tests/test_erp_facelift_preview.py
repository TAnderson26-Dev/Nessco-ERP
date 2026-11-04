"""Validate package-derived previews without importing a flow or reading tenant data."""

import copy
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import build_erp_facelift_flow as flow
import build_erp_facelift_preview as preview


class NativePreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.package = Path(cls.directory.name) / "preview-test.zip"
        definition = flow.definition()
        with ZipFile(cls.package, "w") as archive:
            archive.writestr("manifest.json", json.dumps({"details": {
                "description": f"ERP Site Facelift {flow.VERSION} - presentation only"}}))
            archive.writestr("Microsoft.Flow/flows/test/definition.json",
                             json.dumps({"properties": {"definition": definition}}))

    def test_all_pages_render_their_packaged_list_and_view_contracts(self):
        with patch.object(preview, "PACKAGE", self.package):
            contract = preview.shipped_contract()
            self.assertEqual(len(contract["pages"]), 26)
            for spec in contract["pages"]:
                with self.subTest(page=spec["name"]):
                    markup = preview.build(spec["name"])
                    self.assertIn(f"built v{flow.VERSION} package", markup)
                    self.assertNotIn("__FACELIFT_", markup)
                    if spec["list"] in preview.portal.PRIVATE:
                        self.assertNotIn('class="list-part"', markup)
                    else:
                        self.assertIn('data-list="' + spec["list"] + '"', markup)
                        self.assertIn('data-view="' + spec["view"] + '"', markup)
                    if spec["companion"]:
                        self.assertIn('data-list="' + spec["companion"]["list"] + '"', markup)
                        self.assertIn('data-view="' + spec["companion"]["view"] + '"', markup)
                    self.assertIn("does not set a theme", markup)

    def test_primary_token_reuse_cannot_hide_behind_a_companion_label(self):
        spec = next(p for p in flow.page_specs() if p["name"] == "ERP-Procurement.aspx")
        part = next(c["webpart"] for c in preview.parse_controls(spec["canvas"])
                    if c["webpart"] and c["webpart"].get("properties", {}).get("selectedListId")
                    == "__FACELIFT_COMPANION_LIST_ID__")
        for key, token in (("selectedListId", "LIST_ID"), ("selectedViewId", "VIEW_ID"),
                           ("selectedListUrl", "LIST_ROOT")):
            with self.subTest(property=key):
                invalid = copy.deepcopy(part)
                invalid["properties"][key] = "__PORTAL_" + token + "__"
                with self.assertRaisesRegex(ValueError, "does not match"):
                    preview.list_binding(invalid, spec)

    def test_preview_refuses_builder_drift(self):
        with patch.object(preview, "PACKAGE", self.package), patch.object(flow, "definition", return_value={}):
            with self.assertRaisesRegex(ValueError, "differs"):
                preview.shipped_contract()

    @unittest.skipUnless(importlib.util.find_spec("playwright"), "Optional local browser checks need Playwright")
    def test_mobile_overflow_with_menu_open(self):
        from playwright.sync_api import sync_playwright

        with patch.object(preview, "PACKAGE", self.package):
            native = Path(self.directory.name) / "native.html"
            native.write_text(preview.build(), encoding="utf-8")
        with sync_playwright() as engine:
            if not Path(engine.chromium.executable_path).is_file():
                self.skipTest("Optional local browser checks need the Chromium executable")
            browser = engine.chromium.launch(headless=True)
            try:
                context = browser.new_context()
                context.route("**/*", lambda route: route.abort()
                              if route.request.url.startswith(("http:", "https:")) else route.continue_())
                page = context.new_page()
                for path in (native, ROOT / "mockups/ERP_Command_Center_Mockup_v2.html"):
                    for width in (320, 360, 390, 480, 600, 760, 768, 820, 1024, 1440):
                        with self.subTest(page=path.name, width=width):
                            page.set_viewport_size({"width": width, "height": 844})
                            page.goto(path.as_uri())
                            page.locator(".nav-menu > span").focus()
                            geometry = page.evaluate("""() => {
                                const menu = document.querySelector('.nav-dropdown').getBoundingClientRect();
                                const last = document.querySelector('.nav-dropdown a:last-child').getBoundingClientRect();
                                return {width: document.documentElement.scrollWidth,
                                        left: menu.left, right: menu.right,
                                        visible: !!document.elementFromPoint(last.x + last.width / 2,
                                                                            last.y + last.height / 2)?.closest('.nav-dropdown')};
                            }""")
                            self.assertEqual(geometry["width"], width)
                            self.assertGreaterEqual(geometry["left"], 0)
                            self.assertLessEqual(geometry["right"], width)
                            self.assertTrue(geometry["visible"], "The open menu must not be clipped by its header")
            finally:
                browser.close()


if __name__ == "__main__":
    unittest.main()
